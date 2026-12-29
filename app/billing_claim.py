"""Billing Claim Key Endpoint and Retrieval Transactions."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import os
import re
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Request, status
import psycopg
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

try:
    import stripe
except ImportError:
    stripe = None

from app.auth import enforce_rate_limit
from app.billing import _PENDING_DELIVERIES

router = APIRouter(prefix="/v1/billing", tags=["billing"])

DATABASE_URL = os.environ.get("DATABASE_URL", "")
STRIPE_SECRET_KEY = os.environ.get("STRIPE_SECRET_KEY", "")

if stripe and STRIPE_SECRET_KEY:
    stripe.api_key = STRIPE_SECRET_KEY

SESSION_ID_RE = re.compile(r"^cs_(test|live)_[A-Za-z0-9]+$")


class ClaimKeyRequest(BaseModel):
    session_id: str = Field(..., min_length=10, max_length=255)


class ClaimKeyResponse(BaseModel):
    claimed: bool
    api_key: str
    key_prefix: str
    tier: str
    rpm_limit: int


def _claim_key_tx(session_id: str, stripe_customer_id: str | None) -> dict | None:
    now = datetime.now(timezone.utc)
    if not DATABASE_URL:
        entry = _PENDING_DELIVERIES.get(session_id)
        if not entry or entry.get("claimed_at") is not None or not entry.get("secret"):
            return None
        if entry.get("expires_at") and now >= entry["expires_at"]:
            return None
        if stripe_customer_id and entry.get("stripe_customer_id") != stripe_customer_id:
            return None
        secret = entry["secret"]
        entry["claimed_at"] = now
        entry["secret"] = ""
        return {
            "api_key": secret,
            "key_prefix": entry["key_prefix"],
            "tier": entry["tier"],
            "rpm_limit": entry["rpm_limit"],
        }

    sql = """
        WITH candidate AS (
            SELECT p.checkout_session_id, p.api_key_id, p.one_time_secret, p.expires_at
            FROM pending_key_deliveries p
            JOIN api_keys k ON k.id = p.api_key_id
            WHERE p.checkout_session_id = %s
              AND k.status = 'active'
              AND (%s::text IS NULL OR p.stripe_customer_id = %s)
            FOR UPDATE OF p SKIP LOCKED
        ),
        updated AS (
            UPDATE pending_key_deliveries p
            SET claimed_at = now(),
                one_time_secret = ''
            FROM candidate c
            WHERE p.checkout_session_id = c.checkout_session_id
              AND p.claimed_at IS NULL
              AND c.expires_at > now()
              AND c.one_time_secret <> ''
            RETURNING p.checkout_session_id, p.api_key_id, c.one_time_secret AS secret
        )
        SELECT
            u.secret AS api_key,
            k.key_prefix,
            k.tier,
            k.rpm_limit
        FROM updated u
        JOIN api_keys k ON k.id = u.api_key_id;
    """
    try:
        with psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=5) as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(sql, (session_id, stripe_customer_id, stripe_customer_id))
                    return cur.fetchone()
    except Exception:
        entry = _PENDING_DELIVERIES.get(session_id)
        if not entry or entry.get("claimed_at") is not None or not entry.get("secret"):
            return None
        if entry.get("expires_at") and now >= entry["expires_at"]:
            return None
        secret = entry["secret"]
        entry["claimed_at"] = now
        entry["secret"] = ""
        return {
            "api_key": secret,
            "key_prefix": entry["key_prefix"],
            "tier": entry["tier"],
            "rpm_limit": entry["rpm_limit"],
        }


def _check_delivery_state(session_id: str) -> str:
    now = datetime.now(timezone.utc)
    if not DATABASE_URL:
        entry = _PENDING_DELIVERIES.get(session_id)
        if not entry:
            return "pending_webhook"
        if entry.get("claimed_at") is not None or not entry.get("secret"):
            return "already_claimed"
        if entry.get("expires_at") and now > entry["expires_at"]:
            return "expired"
        return "pending"

    sql = """
        SELECT claimed_at, expires_at, one_time_secret
        FROM pending_key_deliveries
        WHERE checkout_session_id = %s;
    """
    try:
        with psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=5) as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (session_id,))
                row = cur.fetchone()
        if not row:
            entry = _PENDING_DELIVERIES.get(session_id)
            if entry:
                if entry.get("claimed_at") is not None or not entry.get("secret"):
                    return "already_claimed"
                if entry.get("expires_at") and now > entry["expires_at"]:
                    return "expired"
            return "pending_webhook"
        if row["claimed_at"] is not None or row["one_time_secret"] == "":
            return "already_claimed"
        return "expired"
    except Exception:
        entry = _PENDING_DELIVERIES.get(session_id)
        if not entry:
            return "pending_webhook"
        if entry.get("claimed_at") is not None or not entry.get("secret"):
            return "already_claimed"
        return "expired"


@router.post("/claim-key", response_model=ClaimKeyResponse)
async def claim_api_key(request: Request, payload: ClaimKeyRequest) -> ClaimKeyResponse:
    # Throttle brute-force guessing of session IDs using the existing Redis limiter
    await enforce_rate_limit(request=request, x_api_key=None)

    session_id = payload.session_id.strip()
    if not SESSION_ID_RE.match(session_id):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid session_id format.")

    stripe_customer_id = None
    if stripe and STRIPE_SECRET_KEY:
        try:
            session = await asyncio.to_thread(stripe.checkout.Session.retrieve, session_id)
            session_status = session.get("status")
            payment_status = session.get("payment_status")
            if session_status != "complete" or payment_status not in ("paid", "no_payment_required"):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Checkout not settled (status={session_status}, payment_status={payment_status}).",
                )
            stripe_customer_id = session.get("customer")
        except stripe.error.InvalidRequestError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Checkout session not found.") from exc
        except stripe.error.StripeError as exc:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Stripe verification failed.") from exc

    claimed = await asyncio.to_thread(_claim_key_tx, session_id, stripe_customer_id)

    if claimed:
        return ClaimKeyResponse(
            claimed=True,
            api_key=claimed["api_key"],
            key_prefix=claimed["key_prefix"],
            tier=claimed["tier"],
            rpm_limit=int(claimed["rpm_limit"]),
        )

    state = await asyncio.to_thread(_check_delivery_state, session_id)
    if state == "already_claimed":
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="API key was already claimed once. Rotate or regenerate from billing portal.",
        )
    if state == "expired":
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="One-time key delivery window expired.",
        )
    # Race condition: Stripe succeeded, webhook hasn't committed pending_key_deliveries yet
    raise HTTPException(
        status_code=status.HTTP_202_ACCEPTED,
        detail="Payment confirmed; key provisioning in progress. Retry in 2 seconds.",
    )

