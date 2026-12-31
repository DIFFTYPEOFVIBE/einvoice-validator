from unittest.mock import AsyncMock, MagicMock
from fastapi.testclient import TestClient
import pytest

import app.checkout as checkout_mod
import app.main as main_mod


def test_pricing_page_renders_plans_and_discounts():
    client = TestClient(main_mod.app)
    res = client.get("/pricing")
    assert res.status_code == 200
    assert "text/html" in res.headers["content-type"]
    html = res.text

    # Verify plan names and pricing elements
    assert "24-Hour Emergency Pass" in html
    assert "Starter Pre-Flight" in html
    assert "Growth Automated" in html
    assert "Enterprise Clearing" in html
    assert "$29" in html
    assert "$49" in html
    assert "$199" in html
    assert "$499" in html

    # Verify annual toggle options
    assert "Annual (Save 20%)" in html
    assert "$470" in html
    assert "$1,890" in html

    # Verify security & guarantees
    assert "Zero-Retention Guarantees" in html
    assert "Volatile In-Memory Processing" in html


def test_checkout_session_emergency_pass_is_one_time_payment(monkeypatch):
    captured = {}

    def fake_create(**kwargs):
        captured.update(kwargs)
        return {"id": "cs_test_emergency123", "url": "https://checkout.stripe.com/c/pay/cs_test_emergency123"}

    monkeypatch.setattr(checkout_mod.stripe, "api_key", "sk_test_123")
    monkeypatch.setattr(checkout_mod.stripe.checkout.Session, "create", fake_create)
    monkeypatch.setattr(checkout_mod, "ALLOWED_RETURN_ORIGINS", {"https://invoicerepair.com"})
    monkeypatch.setattr(
        checkout_mod,
        "enforce_rate_limit",
        AsyncMock(return_value=MagicMock(tier="public", rpm=10, allow_autofix=True)),
    )

    client = TestClient(main_mod.app)
    res = client.post(
        "/v1/billing/checkout-session",
        json={
            "tier": "emergency",
            "success_url": "https://invoicerepair.com/v1/billing/claim?session_id={CHECKOUT_SESSION_ID}",
            "cancel_url": "https://invoicerepair.com/pricing",
            "customer_email": "urgent@company.eu",
        },
    )

    assert res.status_code == 201
    data = res.json()
    assert data["tier"] == "emergency"
    assert data["session_id"] == "cs_test_emergency123"

    # Emergency pass must use one-time payment mode, NOT subscription
    assert captured["mode"] == "payment"
    assert "subscription_data" not in captured


def test_error_page_contains_post_fix_cta():
    client = TestClient(main_mod.app)
    res = client.get("/errors/en16931/br-co-15-fix")
    assert res.status_code == 200
    assert "/pricing" in res.text


def test_checkout_session_annual_billing(monkeypatch):
    captured = {}

    def fake_create(**kwargs):
        captured.update(kwargs)
        return {"id": "cs_test_annual_growth", "url": "https://checkout.stripe.com/c/pay/cs_test_annual_growth"}

    monkeypatch.setattr(checkout_mod.stripe, "api_key", "sk_test_123")
    monkeypatch.setattr(checkout_mod.stripe.checkout.Session, "create", fake_create)
    monkeypatch.setattr(checkout_mod, "ALLOWED_RETURN_ORIGINS", {"https://invoicerepair.com"})
    monkeypatch.setattr(
        checkout_mod,
        "enforce_rate_limit",
        AsyncMock(return_value=MagicMock(tier="public", rpm=10, allow_autofix=True)),
    )

    client = TestClient(main_mod.app)
    res = client.post(
        "/v1/billing/checkout-session",
        json={
            "tier": "growth",
            "billing_cycle": "annual",
            "success_url": "https://invoicerepair.com/v1/billing/claim?session_id={CHECKOUT_SESSION_ID}",
            "cancel_url": "https://invoicerepair.com/pricing",
            "customer_email": "enterprise@corp.eu",
        },
    )

    assert res.status_code == 201
    data = res.json()
    assert data["tier"] == "growth"
    assert data["session_id"] == "cs_test_annual_growth"
    assert captured["mode"] == "subscription"
    assert captured["metadata"]["billing_cycle"] == "annual"


def test_ui_contains_daily_auto_repair_cap():
    client = TestClient(main_mod.app)
    res_error = client.get("/errors/en16931/br-05-fix")
    assert res_error.status_code == 200
    assert "Daily Free Auto-Repair Limit Reached" in res_error.text
    assert "einvoice_autofix_count" in res_error.text

    res_hub = client.get("/errors")
    assert res_hub.status_code == 200
    assert "Daily Free Auto-Repair Limit Reached" in res_hub.text

