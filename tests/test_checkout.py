from unittest.mock import AsyncMock, MagicMock
from fastapi import FastAPI
from fastapi.testclient import TestClient

import app.checkout as checkout_mod


def _client(monkeypatch) -> TestClient:
    monkeypatch.setattr(
        checkout_mod,
        "enforce_rate_limit",
        AsyncMock(return_value=MagicMock(tier="public", rpm=10, allow_autofix=True)),
    )
    monkeypatch.setattr(checkout_mod.stripe, "api_key", "sk_test_123")
    monkeypatch.setattr(checkout_mod, "ALLOWED_RETURN_ORIGINS", {"https://invoicerepair.com"})
    monkeypatch.setattr(
        checkout_mod,
        "TIER_CONFIG",
        {
            "starter": ("price_starter_live", 120),
            "growth": ("price_growth_live", 600),
        },
    )
    app = FastAPI()
    app.include_router(checkout_mod.router)
    return TestClient(app)


def test_creates_checkout_session_with_session_id_placeholder(monkeypatch) -> None:
    captured = {}

    def fake_create(**kwargs):
        captured.update(kwargs)
        return {"id": "cs_test_abc123", "url": "https://checkout.stripe.com/c/pay/cs_test_abc123"}

    monkeypatch.setattr(checkout_mod.stripe.checkout.Session, "create", fake_create)
    client = _client(monkeypatch)

    res = client.post(
        "/v1/billing/checkout-session",
        json={
            "tier": "growth",
            "success_url": "https://invoicerepair.com/billing/success",
            "cancel_url": "https://invoicerepair.com/errors",
            "customer_email": "ap@example.com",
        },
    )

    assert res.status_code == 201
    assert res.json() == {
        "session_id": "cs_test_abc123",
        "checkout_url": "https://checkout.stripe.com/c/pay/cs_test_abc123",
        "tier": "growth",
        "rpm_limit": 600,
    }
    assert captured["line_items"] == [{"price": "price_growth_live", "quantity": 1}]
    assert captured["metadata"]["tier"] == "growth"
    assert "{CHECKOUT_SESSION_ID}" in captured["success_url"]


def test_rejects_disallowed_redirect_origin(monkeypatch) -> None:
    client = _client(monkeypatch)
    res = client.post(
        "/v1/billing/checkout-session",
        json={
            "tier": "starter",
            "success_url": "https://evil.example.com/steal",
            "cancel_url": "https://invoicerepair.com/errors",
        },
    )
    assert res.status_code == 400
