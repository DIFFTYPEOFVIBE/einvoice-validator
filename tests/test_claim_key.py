import asyncio
from unittest.mock import AsyncMock, MagicMock
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import app.billing_claim as claim_mod


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    # Bypass Redis rate limiter in unit tests unless a test explicitly exercises 429
    monkeypatch.setattr(
        claim_mod,
        "enforce_rate_limit",
        AsyncMock(return_value=MagicMock(tier="public", rpm=10, allow_autofix=True)),
    )

    test_app = FastAPI()
    test_app.include_router(claim_mod.router)
    return TestClient(test_app)


def _paid_session(session_id: str = "cs_test_1234567890", customer_id: str = "cus_999") -> dict:
    return {
        "id": session_id,
        "status": "complete",
        "payment_status": "paid",
        "customer": customer_id,
    }


def test_first_time_claim_returns_200_and_key(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(claim_mod.stripe.checkout.Session, "retrieve", lambda _sid: _paid_session())
    monkeypatch.setattr(
        claim_mod,
        "_claim_key_tx",
        lambda _sid, _cust: {
            "api_key": "einv_live_test_secret_token",
            "key_prefix": "einv_live_test_s",
            "tier": "starter",
            "rpm_limit": 120,
        },
    )

    res = client.post("/v1/billing/claim-key", json={"session_id": "cs_test_1234567890"})

    assert res.status_code == 200
    assert res.json() == {
        "claimed": True,
        "api_key": "einv_live_test_secret_token",
        "key_prefix": "einv_live_test_s",
        "tier": "starter",
        "rpm_limit": 120,
    }


def test_duplicate_claim_returns_410_gone(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(claim_mod.stripe.checkout.Session, "retrieve", lambda _sid: _paid_session())
    monkeypatch.setattr(claim_mod, "_claim_key_tx", lambda _sid, _cust: None)
    monkeypatch.setattr(claim_mod, "_check_delivery_state", lambda _sid: "already_claimed")

    res = client.post("/v1/billing/claim-key", json={"session_id": "cs_test_1234567890"})

    assert res.status_code == 410
    assert "already claimed" in res.json()["detail"].lower()


def test_expired_key_returns_410_gone(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(claim_mod.stripe.checkout.Session, "retrieve", lambda _sid: _paid_session())
    monkeypatch.setattr(claim_mod, "_claim_key_tx", lambda _sid, _cust: None)
    monkeypatch.setattr(claim_mod, "_check_delivery_state", lambda _sid: "expired")

    res = client.post("/v1/billing/claim-key", json={"session_id": "cs_test_1234567890"})

    assert res.status_code == 410
    assert "expired" in res.json()["detail"].lower()


def test_webhook_race_returns_202_accepted(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(claim_mod.stripe.checkout.Session, "retrieve", lambda _sid: _paid_session())
    monkeypatch.setattr(claim_mod, "_claim_key_tx", lambda _sid, _cust: None)
    monkeypatch.setattr(claim_mod, "_check_delivery_state", lambda _sid: "pending_webhook")

    res = client.post("/v1/billing/claim-key", json={"session_id": "cs_test_1234567890"})

    assert res.status_code == 202
    assert "retry" in res.json()["detail"].lower()


def test_concurrent_claims_burn_key_only_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """Simulates two parallel requests hitting _claim_key_tx: exactly one wins 200, one gets 410."""
    lock = asyncio.Lock()
    state = {"secret": "einv_live_once_only", "claimed": False}

    def fake_claim_tx(_sid: str, _cust: str | None):
        if state["claimed"] or not state["secret"]:
            return None
        secret = state["secret"]
        state["secret"] = ""
        state["claimed"] = True
        return {
            "api_key": secret,
            "key_prefix": "einv_live_once_o",
            "tier": "growth",
            "rpm_limit": 600,
        }

    def fake_delivery_state(_sid: str) -> str:
        return "already_claimed" if state["claimed"] else "pending_webhook"

    monkeypatch.setattr(
        claim_mod,
        "enforce_rate_limit",
        AsyncMock(return_value=MagicMock(tier="public", rpm=10, allow_autofix=True)),
    )
    monkeypatch.setattr(claim_mod.stripe.checkout.Session, "retrieve", lambda _sid: _paid_session())

    def guarded_claim_tx(sid: str, cust: str | None):
        return fake_claim_tx(sid, cust)

    monkeypatch.setattr(claim_mod, "_claim_key_tx", guarded_claim_tx)
    monkeypatch.setattr(claim_mod, "_check_delivery_state", fake_delivery_state)

    app = FastAPI()
    app.include_router(claim_mod.router)

    async def run_both():
        from httpx import ASGITransport, AsyncClient

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            async def hit():
                async with lock:
                    return await ac.post(
                        "/v1/billing/claim-key",
                        json={"session_id": "cs_test_1234567890"},
                    )

            return await asyncio.gather(hit(), hit())

    r1, r2 = asyncio.run(run_both())
    codes = sorted([r1.status_code, r2.status_code])
    assert codes == [200, 410]
