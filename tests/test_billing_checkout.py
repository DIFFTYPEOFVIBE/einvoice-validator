from unittest.mock import AsyncMock, MagicMock
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

import app.billing_checkout as checkout_mod


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr(
        checkout_mod,
        "enforce_rate_limit",
        AsyncMock(return_value=MagicMock(tier="public", rpm=10, allow_autofix=True)),
    )
    test_app = FastAPI()
    test_app.include_router(checkout_mod.router)
    return TestClient(test_app)


def test_create_checkout_session_success(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(checkout_mod.stripe, "api_key", "sk_test_12345")
    mock_session = {
        "id": "cs_test_abc123",
        "url": "https://checkout.stripe.com/c/pay/cs_test_abc123",
    }
    monkeypatch.setattr(checkout_mod.stripe.checkout.Session, "create", lambda **_kwargs: mock_session)

    res = client.post(
        "/v1/billing/checkout-session",
        json={
            "tier": "starter",
            "success_url": "https://invoicerepair.com/dashboard",
            "cancel_url": "https://invoicerepair.com/pricing",
            "customer_email": "finance@corp.eu",
        },
    )

    assert res.status_code == 201
    data = res.json()
    assert data["session_id"] == "cs_test_abc123"
    assert data["checkout_url"] == "https://checkout.stripe.com/c/pay/cs_test_abc123"
    assert data["tier"] == "starter"
    assert data["rpm_limit"] == 120


def test_create_checkout_session_disallowed_origin(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(checkout_mod.stripe, "api_key", "sk_test_12345")

    res = client.post(
        "/v1/billing/checkout-session",
        json={
            "tier": "starter",
            "success_url": "https://malicious-site.com/steal-token",
            "cancel_url": "https://invoicerepair.com/pricing",
        },
    )
    assert res.status_code == 400
    assert "Redirect origin not allowed" in res.text


def test_create_checkout_session_stripe_not_configured(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(checkout_mod.stripe, "api_key", "")

    res = client.post(
        "/v1/billing/checkout-session",
        json={
            "tier": "growth",
            "success_url": "https://invoicerepair.com/success",
            "cancel_url": "https://invoicerepair.com/cancel",
        },
    )
    assert res.status_code == 503
    assert "Stripe not configured" in res.text


def test_create_checkout_appends_session_id_template(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(checkout_mod.stripe, "api_key", "sk_test_12345")
    captured_params = {}

    def fake_create(**kwargs):
        captured_params.update(kwargs)
        return {"id": "cs_test_capture", "url": "https://checkout.stripe.com/pay"}

    monkeypatch.setattr(checkout_mod.stripe.checkout.Session, "create", fake_create)

    res = client.post(
        "/v1/billing/checkout-session",
        json={
            "tier": "growth",
            "success_url": "https://invoicerepair.com/welcome",
            "cancel_url": "https://invoicerepair.com/cancel",
        },
    )
    assert res.status_code == 201
    assert "session_id={CHECKOUT_SESSION_ID}" in captured_params["success_url"]
    assert captured_params["metadata"]["tier"] == "growth"
    assert captured_params["metadata"]["rpm_limit"] == "600"


def test_checkout_router_alias():
    from app.checkout import router as chk_router
    assert chk_router is not None
    assert chk_router.prefix == "/v1/billing"
