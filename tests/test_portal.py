from unittest.mock import AsyncMock, MagicMock
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

import app.portal as portal_mod


def _build_client(monkeypatch, key_ctx=None, db_row=None) -> TestClient:
    ctx = key_ctx or MagicMock(tier="starter", rpm=120, allow_autofix=True, key_id="key-1")
    monkeypatch.setattr(portal_mod, "enforce_rate_limit", AsyncMock(return_value=ctx))
    monkeypatch.setattr(portal_mod.stripe, "api_key", "sk_test_123")
    monkeypatch.setattr(portal_mod, "ALLOWED_RETURN_ORIGINS", {"https://invoicerepair.com"})
    monkeypatch.setattr(portal_mod, "hash_api_key", lambda _k: "hashed_key_abc")
    monkeypatch.setattr(portal_mod, "_lookup_subscriber_customer", lambda _h: db_row)

    app = FastAPI()
    app.include_router(portal_mod.router)
    return TestClient(app)


def test_portal_session_created_for_active_subscriber(monkeypatch) -> None:
    captured = {}

    def fake_create(**kwargs):
        captured.update(kwargs)
        return {"url": "https://billing.stripe.com/p/session/test_123"}

    monkeypatch.setattr(portal_mod.stripe.billing_portal.Session, "create", fake_create)
    client = _build_client(
        monkeypatch,
        db_row={"key_prefix": "einv_live_9f2a", "tier": "starter", "stripe_customer_id": "cus_123"},
    )

    res = client.post(
        "/v1/billing/portal-session",
        json={"return_url": "https://invoicerepair.com/errors"},
        headers={"X-API-Key": "einv_live_secret_token"},
    )

    assert res.status_code == 200
    assert res.json() == {
        "portal_url": "https://billing.stripe.com/p/session/test_123",
        "tier": "starter",
        "key_prefix": "einv_live_9f2a",
    }
    assert captured == {
        "customer": "cus_123",
        "return_url": "https://invoicerepair.com/errors",
    }


def test_portal_session_rejects_public_or_missing_key(monkeypatch) -> None:
    public_ctx = MagicMock(tier="public", rpm=10, allow_autofix=True, key_id=None)
    client = _build_client(monkeypatch, key_ctx=public_ctx)

    res = client.post("/v1/billing/portal-session", json={"return_url": "https://invoicerepair.com/errors"})
    assert res.status_code == 401


def test_create_portal_session_disallowed_origin(monkeypatch: pytest.MonkeyPatch):
    client = _build_client(
        monkeypatch,
        db_row={"key_prefix": "einv_live_9f2a", "tier": "starter", "stripe_customer_id": "cus_123"},
    )

    res = client.post(
        "/v1/billing/portal-session",
        json={"return_url": "https://malicious.example.com/phishing"},
        headers={"X-API-Key": "einv_live_test_subscriber_key"},
    )
    assert res.status_code == 400
    assert "Return origin not allowed" in res.text


def test_create_portal_session_no_subscriber_found(monkeypatch: pytest.MonkeyPatch):
    client = _build_client(monkeypatch, db_row=None)

    res = client.post(
        "/v1/billing/portal-session",
        json={"return_url": "https://invoicerepair.com/errors"},
        headers={"X-API-Key": "einv_live_non_existent_key"},
    )
    assert res.status_code == 403
    assert "No active Stripe customer linked" in res.text


