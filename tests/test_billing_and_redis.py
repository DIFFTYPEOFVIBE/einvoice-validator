"""Unit tests for billing, Stripe webhooks, API key provisioning, and Redis rate limiting."""

import time
import pytest

from app.billing import (
    PLANS,
    BillingPlan,
    check_distributed_rate_limit,
    create_checkout_session,
    handle_stripe_webhook_event,
    provision_api_key,
    record_api_key_usage,
)


def test_billing_plans_registry():
    assert "free" in PLANS
    assert "starter" in PLANS
    assert "growth" in PLANS
    assert "enterprise" in PLANS

    free_plan = PLANS["free"]
    assert free_plan.monthly_price_cents == 0
    assert free_plan.allow_autofix is False
    assert free_plan.rpm_limit == 10

    starter_plan = PLANS["starter"]
    assert starter_plan.monthly_price_cents == 4900
    assert starter_plan.allow_autofix is True
    assert starter_plan.rpm_limit == 120

    growth_plan = PLANS["growth"]
    assert growth_plan.monthly_price_cents == 19900
    assert growth_plan.monthly_quota == 25000


def test_distributed_rate_limiting_sliding_window():
    bucket_id = f"test_user_{int(time.time() * 1000)}"

    # Allow up to 5 requests in a 10s window
    for _ in range(5):
        allowed, retry_after = check_distributed_rate_limit(
            identifier=bucket_id,
            limit=5,
            window_seconds=10.0,
            redis_client=None,  # Tests memory fallback
        )
        assert allowed is True
        assert retry_after == 0

    # 6th request is blocked
    allowed, retry_after = check_distributed_rate_limit(
        identifier=bucket_id,
        limit=5,
        window_seconds=10.0,
        redis_client=None,
    )
    assert allowed is False
    assert retry_after >= 1


def test_provision_api_key():
    cust_email = "cfo@enterprise-corp.de"
    res = provision_api_key(customer_email=cust_email, tier="growth", key_name="ERP Gateway")

    assert res["api_key"].startswith("einv_live_")
    assert res["tier"] == "growth"
    assert res["monthly_quota"] == 25000
    assert res["rpm_limit"] == 600
    assert res["allow_autofix"] is True
    assert res["customer_email"] == cust_email

    # Record usage
    record_api_key_usage(res["api_key"], autofix_used=True)


def test_create_checkout_session():
    res = create_checkout_session(
        tier="starter",
        customer_email="billing@agency.eu",
    )
    assert "session_id" in res
    assert "checkout_url" in res
    assert "stripe.com" in res["checkout_url"]


def test_stripe_webhook_checkout_completed():
    event = {
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "customer_email": "accounting@firm.at",
                "metadata": {"tier": "starter", "customer_email": "accounting@firm.at"},
            }
        },
    }
    res = handle_stripe_webhook_event(event)
    assert res["status"] == "provisioned"
    assert res["key_info"]["customer_email"] == "accounting@firm.at"
    assert res["key_info"]["tier"] == "starter"


def test_stripe_webhook_subscription_deleted():
    event = {
        "type": "customer.subscription.deleted",
        "data": {
            "object": {
                "id": "sub_1Nxyz123456",
            }
        },
    }
    res = handle_stripe_webhook_event(event)
    assert res["status"] == "deactivated"
    assert res["subscription_id"] == "sub_1Nxyz123456"


def test_stripe_webhook_unhandled_event():
    event = {
        "type": "payment_intent.created",
        "data": {"object": {}},
    }
    res = handle_stripe_webhook_event(event)
    assert res["status"] == "ignored"


def test_stripe_webhook_endpoint_router():
    import json
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)

    # 1. Missing header
    res_no_sig = client.post("/webhooks/stripe", content=b"{}")
    assert res_no_sig.status_code == 400
    assert "Missing Stripe-Signature" in res_no_sig.json()["detail"]

    # 2. Valid checkout event
    evt_id = f"evt_checkout_{int(time.time() * 1000)}"
    evt_data = {
        "id": evt_id,
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": f"cs_test_{int(time.time() * 1000)}",
                "customer": "cus_test_123",
                "customer_details": {"email": "buyer@test.de"},
                "metadata": {"tier": "growth"},
            }
        },
    }
    res_ok = client.post(
        "/webhooks/stripe",
        content=json.dumps(evt_data).encode("utf-8"),
        headers={"Stripe-Signature": "t=123,v1=test_sig"},
    )
    assert res_ok.status_code == 200
    assert res_ok.json()["received"] is True
    assert res_ok.json()["event_id"] == evt_id

    # 3. Duplicate event (idempotency)
    res_dup = client.post(
        "/webhooks/stripe",
        content=json.dumps(evt_data).encode("utf-8"),
        headers={"Stripe-Signature": "t=123,v1=test_sig"},
    )
    assert res_dup.status_code == 200
    assert res_dup.json()["duplicate"] is True


def test_claim_key_endpoint():
    import secrets
    from datetime import datetime, timedelta, timezone
    from fastapi.testclient import TestClient
    from app.billing import _PENDING_DELIVERIES, _provision_key_for_checkout
    from app.main import app

    client = TestClient(app)

    # 1. Invalid session_id regex
    res_bad = client.post("/v1/billing/claim-key", json={"session_id": "not_a_session_id"})
    assert res_bad.status_code == 400
    assert "Invalid session_id format" in res_bad.json()["detail"]

    # 2. Session ID not yet completed / webhook in progress
    sess_id = f"cs_test_{secrets.token_hex(12)}"
    res_pending = client.post("/v1/billing/claim-key", json={"session_id": sess_id})
    assert res_pending.status_code == 202

    # 3. Successful key provisioning & claim
    test_session_id = f"cs_test_{secrets.token_hex(12)}"
    _provision_key_for_checkout(
        session_id=test_session_id,
        customer_id="cus_test_12345",
        subscription_id="sub_test_12345",
        email="dev@agency.de",
        tier="starter",
        rpm_limit=120,
    )

    res_claim = client.post("/v1/billing/claim-key", json={"session_id": test_session_id})
    assert res_claim.status_code == 200
    claim_body = res_claim.json()
    assert claim_body["claimed"] is True
    assert claim_body["api_key"].startswith("einv_live_")
    assert claim_body["tier"] == "starter"
    assert claim_body["rpm_limit"] == 120

    # 4. Attempting to claim a second time returns 410 Gone
    res_again = client.post("/v1/billing/claim-key", json={"session_id": test_session_id})
    assert res_again.status_code == 410
    assert "already claimed" in res_again.json()["detail"]

    # 5. Expired delivery window
    expired_sess_id = f"cs_test_{secrets.token_hex(12)}"
    _PENDING_DELIVERIES[expired_sess_id] = {
        "secret": "einv_live_expired",
        "key_prefix": "einv_live_exp1",
        "tier": "starter",
        "rpm_limit": 120,
        "stripe_customer_id": "cus_expired",
        "claimed_at": None,
        "expires_at": datetime.now(timezone.utc) - timedelta(hours=1),
    }
    res_expired = client.post("/v1/billing/claim-key", json={"session_id": expired_sess_id})
    assert res_expired.status_code == 410
    assert "expired" in res_expired.json()["detail"]


