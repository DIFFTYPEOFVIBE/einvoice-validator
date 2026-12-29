import asyncio
import hashlib
import os
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

import psycopg
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

import app.billing_claim as claim_mod


def _integration_db_url() -> str | None:
    if os.environ.get("RUN_INTEGRATION_TESTS") != "1":
        return None
    return os.environ.get("INTEGRATION_DATABASE_URL") or os.environ.get("DATABASE_URL")


DB_URL = _integration_db_url()

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not DB_URL,
        reason="Set RUN_INTEGRATION_TESTS=1 and INTEGRATION_DATABASE_URL (or DATABASE_URL) to run Postgres integration tests.",
    ),
]


def _seed_pending_delivery(
    conn: psycopg.Connection,
    *,
    session_id: str,
    customer_id: str,
    raw_secret: str,
    expires_at: datetime,
    claimed_at: datetime | None = None,
) -> uuid.UUID:
    key_hash = hashlib.sha256(raw_secret.encode("utf-8")).hexdigest()
    key_prefix = raw_secret[:16]

    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO api_keys (
                key_prefix, key_hash, tier, rpm_limit, allow_autofix,
                stripe_customer_id, stripe_subscription_id, customer_email, status
            )
            VALUES (%s, %s, 'starter', 120, TRUE, %s, %s, 'ops@example.com', 'active')
            RETURNING id;
            """,
            (key_prefix, key_hash, customer_id, f"sub_{uuid.uuid4().hex[:12]}"),
        )
        key_id = cur.fetchone()[0]

        cur.execute(
            """
            INSERT INTO pending_key_deliveries (
                checkout_session_id, stripe_customer_id, api_key_id, one_time_secret, expires_at, claimed_at
            )
            VALUES (%s, %s, %s, %s, %s, %s);
            """,
            (session_id, customer_id, key_id, raw_secret, expires_at, claimed_at),
        )
    return key_id


def _cleanup_session(conn: psycopg.Connection, session_id: str, customer_id: str) -> None:
    with conn.cursor() as cur:
        cur.execute("DELETE FROM pending_key_deliveries WHERE checkout_session_id = %s;", (session_id,))
        cur.execute("DELETE FROM api_keys WHERE stripe_customer_id = %s;", (customer_id,))


@pytest.fixture
def claim_app(monkeypatch: pytest.MonkeyPatch) -> FastAPI:
    assert DB_URL is not None
    monkeypatch.setattr(claim_mod, "DATABASE_URL", DB_URL)
    monkeypatch.setattr(
        claim_mod,
        "enforce_rate_limit",
        AsyncMock(return_value=MagicMock(tier="public", rpm=10, allow_autofix=True)),
    )

    app = FastAPI()
    app.include_router(claim_mod.router)
    return app


def test_real_postgres_concurrent_claims_burn_once_and_wipe_secret(
    claim_app: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert DB_URL is not None
    suffix = uuid.uuid4().hex[:12]
    session_id = f"cs_test_{suffix}"
    customer_id = f"cus_{suffix}"
    raw_secret = f"einv_live_{uuid.uuid4().hex}"

    monkeypatch.setattr(
        claim_mod.stripe.checkout.Session,
        "retrieve",
        lambda _sid: {
            "id": session_id,
            "status": "complete",
            "payment_status": "paid",
            "customer": customer_id,
        },
    )

    with psycopg.connect(DB_URL, autocommit=True, connect_timeout=3) as conn:
        _seed_pending_delivery(
            conn,
            session_id=session_id,
            customer_id=customer_id,
            raw_secret=raw_secret,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        )
        try:
            async def run_race():
                transport = ASGITransport(app=claim_app)
                async with AsyncClient(transport=transport, base_url="http://test") as client:
                    req_a = client.post("/v1/billing/claim-key", json={"session_id": session_id})
                    req_b = client.post("/v1/billing/claim-key", json={"session_id": session_id})
                    return await asyncio.gather(req_a, req_b)

            res_a, res_b = asyncio.run(run_race())
            statuses = sorted([res_a.status_code, res_b.status_code])
            assert statuses == [200, 410]

            winner = res_a if res_a.status_code == 200 else res_b
            assert winner.json()["api_key"] == raw_secret
            assert winner.json()["claimed"] is True

            # Verify DB state: claimed_at populated and one_time_secret wiped
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT claimed_at, one_time_secret
                    FROM pending_key_deliveries
                    WHERE checkout_session_id = %s;
                    """,
                    (session_id,),
                )
                claimed_at, stored_secret = cur.fetchone()
                assert claimed_at is not None
                assert stored_secret == ""
        finally:
            _cleanup_session(conn, session_id, customer_id)
