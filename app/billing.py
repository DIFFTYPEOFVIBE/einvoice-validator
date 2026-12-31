"""Billing, Stripe Checkout, API Key Provisioning, and Redis Rate Limiting."""

from __future__ import annotations

import asyncio
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
import re
import secrets
import time
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, Header, HTTPException, Request, status
import psycopg
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

try:
    import redis
except ImportError:
    redis = None

try:
    import stripe
except ImportError:
    stripe = None

from app.auth import enforce_rate_limit, get_redis, hash_api_key

webhook_router = APIRouter(prefix="/webhooks", tags=["billing"])
billing_router = APIRouter(prefix="/v1/billing", tags=["billing"])
router = billing_router

REDIS_URL = os.environ.get("REDIS_URL", "")
DATABASE_URL = os.environ.get("DATABASE_URL", "")
STRIPE_SECRET_KEY = os.environ.get("STRIPE_SECRET_KEY", "")
STRIPE_WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET", "")

SESSION_ID_RE = re.compile(r"^cs_(test|live)_[A-Za-z0-9]+$")


class ClaimKeyRequest(BaseModel):
    session_id: str = Field(..., min_length=10, max_length=255)


class ClaimKeyResponse(BaseModel):
    claimed: bool
    api_key: str
    key_prefix: str
    tier: str
    rpm_limit: int


PRICE_TO_TIER = {
    os.environ.get("STRIPE_PRICE_STARTER", "price_starter"): ("starter", 120),
    os.environ.get("STRIPE_PRICE_GROWTH", "price_growth"): ("growth", 600),
}

_SEEN_EVENTS: set[str] = set()
_PENDING_DELIVERIES: Dict[str, Dict[str, Any]] = {}

if stripe and STRIPE_SECRET_KEY:
    stripe.api_key = STRIPE_SECRET_KEY


@dataclass(frozen=True)
class BillingPlan:
    tier: str
    display_name: str
    monthly_price_cents: int
    monthly_quota: int
    rpm_limit: int
    allow_autofix: bool


PLANS: Dict[str, BillingPlan] = {
    "free": BillingPlan("free", "Free Community", 0, 100, 10, False),
    "emergency": BillingPlan("emergency", "Emergency 24-Hour Pass", 2900, 500, 120, True),
    "starter": BillingPlan("starter", "Starter Pre-Flight", 4900, 2500, 120, True),
    "growth": BillingPlan("growth", "Growth Automated", 19900, 25000, 600, True),
    "enterprise": BillingPlan("enterprise", "Enterprise Custom", 49900, 250000, 3000, True),
}

# In-memory fallbacks when Redis/DB are unconfigured
_LOCAL_BUCKETS: Dict[str, deque[float]] = defaultdict(deque)
_LOCAL_KEYS: Dict[str, Dict[str, Any]] = {}


def get_redis_client() -> Optional[Any]:
    """Returns a connected Redis client if REDIS_URL is configured."""
    if not redis or not REDIS_URL:
        return None
    try:
        client = redis.from_url(REDIS_URL, decode_responses=True, socket_timeout=1.0)
        client.ping()
        return client
    except Exception:
        return None


def check_distributed_rate_limit(
    identifier: str,
    limit: int,
    window_seconds: float = 60.0,
    redis_client: Optional[Any] = None,
) -> Tuple[bool, int]:
    """
    Sliding window rate limit checker.
    Returns (allowed: bool, retry_after: int).
    """
    r = redis_client if redis_client is not None else get_redis_client()
    now = time.time()

    if r is not None:
        try:
            key = f"ratelimit:{identifier}"
            pipe = r.pipeline()
            pipe.zremrangebyscore(key, "-inf", now - window_seconds)
            pipe.zcard(key)
            pipe.zadd(key, {str(now): now})
            pipe.expire(key, int(window_seconds) + 1)
            results = pipe.execute()

            current_count = results[1]
            if current_count >= limit:
                r.zrem(key, str(now))
                retry_after = max(1, int(window_seconds))
                return False, retry_after

            return True, 0
        except Exception:
            pass

    q = _LOCAL_BUCKETS[identifier]
    while q and (now - q[0]) > window_seconds:
        q.popleft()

    if len(q) >= limit:
        retry_after = max(1, int(window_seconds - (now - q[0])))
        return False, retry_after

    q.append(now)
    return True, 0


def provision_api_key(
    customer_email: str,
    tier: str = "starter",
    key_name: str = "Default Key",
    stripe_customer_id: Optional[str] = None,
    stripe_subscription_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Provisions a new API key and returns credentials."""
    plan = PLANS.get(tier, PLANS["starter"])
    token = f"einv_live_{secrets.token_urlsafe(24)}"
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    prefix = token[:14]
    cust_id = stripe_customer_id or f"cus_{secrets.token_hex(8)}"

    if DATABASE_URL:
        try:
            with psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=1) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO api_keys (
                            key_prefix, key_hash, tier, rpm_limit, allow_autofix,
                            stripe_customer_id, stripe_subscription_id, customer_email, status
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'active')
                        RETURNING id;
                        """,
                        (prefix, token_hash, plan.tier, plan.rpm_limit, plan.allow_autofix,
                         cust_id, stripe_subscription_id, customer_email),
                    )
                    conn.commit()
        except Exception:
            pass

    _LOCAL_KEYS[token] = {
        "key_hash": token_hash,
        "key_prefix": prefix,
        "customer_email": customer_email,
        "stripe_customer_id": cust_id,
        "stripe_subscription_id": stripe_subscription_id,
        "tier": plan.tier,
        "is_active": True,
        "status": "active",
        "monthly_quota": plan.monthly_quota,
        "rpm_limit": plan.rpm_limit,
        "allow_autofix": plan.allow_autofix,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    return {
        "api_key": token,
        "key_prefix": prefix,
        "tier": plan.tier,
        "monthly_quota": plan.monthly_quota,
        "rpm_limit": plan.rpm_limit,
        "allow_autofix": plan.allow_autofix,
        "customer_email": customer_email,
        "stripe_customer_id": cust_id,
    }


def record_api_key_usage(api_key: str, autofix_used: bool = False) -> None:
    """Records daily usage per API key."""
    if not api_key:
        return

    if api_key in _LOCAL_KEYS:
        _LOCAL_KEYS[api_key]["usage_count"] = _LOCAL_KEYS[api_key].get("usage_count", 0) + 1

    r = get_redis_client()
    if r is not None:
        try:
            today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            key_hash = hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:16]
            pipe = r.pipeline()
            pipe.hincrby(f"usage:{today}:{key_hash}", "requests", 1)
            if autofix_used:
                pipe.hincrby(f"usage:{today}:{key_hash}", "autofix", 1)
            pipe.expire(f"usage:{today}:{key_hash}", 86400 * 35)
            pipe.execute()
        except Exception:
            pass


def create_checkout_session(
    tier: str,
    customer_email: str,
    success_url: str = "https://invoicerepair.com/dashboard?session_id={CHECKOUT_SESSION_ID}",
    cancel_url: str = "https://invoicerepair.com/pricing",
) -> Dict[str, Any]:
    """Creates a Stripe Checkout session for subscription tier upgrade."""
    plan = PLANS.get(tier, PLANS["starter"])
    is_one_time = plan.tier == "emergency"

    if stripe and STRIPE_SECRET_KEY:
        price_data = {
            "currency": "eur",
            "product_data": {
                "name": f"InvoiceRepair {plan.display_name}",
                "description": f"{plan.monthly_quota} validations with {plan.rpm_limit} RPM",
            },
            "unit_amount": plan.monthly_price_cents,
        }
        if not is_one_time:
            price_data["recurring"] = {"interval": "month"}

        session = stripe.checkout.Session.create(
            payment_method_types=["card"],
            mode="payment" if is_one_time else "subscription",
            customer_email=customer_email,
            line_items=[{"price_data": price_data, "quantity": 1}],
            metadata={"tier": plan.tier, "customer_email": customer_email},
            success_url=success_url,
            cancel_url=cancel_url,
        )
        return {"session_id": session.id, "checkout_url": session.url}

    mock_id = f"cs_test_{secrets.token_hex(12)}"
    return {
        "session_id": mock_id,
        "checkout_url": f"https://checkout.stripe.com/pay/{mock_id}",
        "tier": plan.tier,
        "simulated": True,
    }


def _generate_api_key() -> tuple[str, str, str]:
    token = secrets.token_urlsafe(24)
    raw_key = f"einv_live_{token}"
    prefix = raw_key[:16]
    return raw_key, prefix, hash_api_key(raw_key)


def _claim_event_idempotency(event_id: str, event_type: str) -> bool:
    """Returns True if this event has not yet been processed."""
    if not DATABASE_URL:
        if event_id in _SEEN_EVENTS:
            return False
        _SEEN_EVENTS.add(event_id)
        return True

    sql = """
        INSERT INTO stripe_webhook_events (event_id, event_type)
        VALUES (%s, %s)
        ON CONFLICT (event_id) DO NOTHING
        RETURNING event_id;
    """
    try:
        with psycopg.connect(DATABASE_URL, connect_timeout=1) as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (event_id, event_type))
                return cur.fetchone() is not None
    except Exception:
        if event_id in _SEEN_EVENTS:
            return False
        _SEEN_EVENTS.add(event_id)
        return True


def _provision_key_for_checkout(
    session_id: str,
    customer_id: str,
    subscription_id: str | None,
    email: str | None,
    tier: str,
    rpm_limit: int,
) -> None:
    raw_key, prefix, key_hash = _generate_api_key()
    expires_at = datetime.now(timezone.utc) + timedelta(hours=24)

    if DATABASE_URL:
        try:
            with psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=1) as conn:
                with conn.transaction():
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO api_keys (
                                key_prefix, key_hash, tier, rpm_limit, allow_autofix,
                                stripe_customer_id, stripe_subscription_id, customer_email, status
                            )
                            VALUES (%s, %s, %s, %s, TRUE, %s, %s, %s, 'active')
                            RETURNING id;
                            """,
                            (prefix, key_hash, tier, rpm_limit, customer_id, subscription_id, email),
                        )
                        key_row = cur.fetchone()
                        cur.execute(
                            """
                            INSERT INTO pending_key_deliveries (
                                checkout_session_id, stripe_customer_id, api_key_id, one_time_secret, expires_at
                            )
                            VALUES (%s, %s, %s, %s, %s)
                            ON CONFLICT (checkout_session_id) DO NOTHING;
                            """,
                            (session_id, customer_id, key_row["id"], raw_key, expires_at),
                        )
        except Exception:
            pass

    _LOCAL_KEYS[raw_key] = {
        "key_hash": key_hash,
        "key_prefix": prefix,
        "tier": tier,
        "rpm_limit": rpm_limit,
        "allow_autofix": True,
        "stripe_customer_id": customer_id,
        "stripe_subscription_id": subscription_id,
        "customer_email": email,
        "status": "active",
        "session_id": session_id,
    }
    _PENDING_DELIVERIES[session_id] = {
        "secret": raw_key,
        "key_prefix": prefix,
        "tier": tier,
        "rpm_limit": rpm_limit,
        "stripe_customer_id": customer_id,
        "claimed_at": None,
        "expires_at": expires_at,
    }


def _sync_subscription_tier(subscription_id: str, tier: str, rpm_limit: int) -> list[str]:
    if DATABASE_URL:
        try:
            with psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=1) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE api_keys
                        SET tier = %s, rpm_limit = %s
                        WHERE stripe_subscription_id = %s AND status = 'active'
                        RETURNING key_hash;
                        """,
                        (tier, rpm_limit, subscription_id),
                    )
                    return [r["key_hash"] for r in cur.fetchall()]
        except Exception:
            pass
    hashes = []
    for k, v in _LOCAL_KEYS.items():
        if v.get("stripe_subscription_id") == subscription_id:
            v["tier"] = tier
            v["rpm_limit"] = rpm_limit
            hashes.append(v["key_hash"])
    return hashes


def _revoke_subscription_keys(subscription_id: str) -> list[str]:
    if DATABASE_URL:
        try:
            with psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=1) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE api_keys
                        SET status = 'revoked', revoked_at = now()
                        WHERE stripe_subscription_id = %s AND status = 'active'
                        RETURNING key_hash;
                        """,
                        (subscription_id,),
                    )
                    return [r["key_hash"] for r in cur.fetchall()]
        except Exception:
            pass
    hashes = []
    for k, v in _LOCAL_KEYS.items():
        if v.get("stripe_subscription_id") == subscription_id:
            v["status"] = "revoked"
            hashes.append(v["key_hash"])
    return hashes


async def _invalidate_key_caches(key_hashes: list[str]) -> None:
    if not key_hashes:
        return
    try:
        r = get_redis()
        await r.delete(*[f"apikey_meta:{h}" for h in key_hashes])
    except Exception:
        pass


@webhook_router.post("/stripe", status_code=status.HTTP_200_OK)
@billing_router.post("/webhooks/stripe", status_code=status.HTTP_200_OK)
async def stripe_webhook(
    request: Request,
    stripe_signature: str | None = Header(default=None, alias="Stripe-Signature"),
) -> dict:
    if not stripe_signature:
        raise HTTPException(status_code=400, detail="Missing Stripe-Signature header")

    raw_body = await request.body()
    try:
        if stripe and STRIPE_WEBHOOK_SECRET:
            event = stripe.Webhook.construct_event(
                payload=raw_body,
                sig_header=stripe_signature,
                secret=STRIPE_WEBHOOK_SECRET,
            )
        else:
            event = json.loads(raw_body.decode("utf-8"))
    except (ValueError, Exception) as exc:
        raise HTTPException(status_code=400, detail="Invalid Stripe signature") from exc

    event_id = event["id"]
    event_type = event["type"]

    if not _claim_event_idempotency(event_id, event_type):
        return {"received": True, "duplicate": True}

    obj = event["data"]["object"]

    if event_type == "checkout.session.completed":
        customer_id = obj.get("customer")
        subscription_id = obj.get("subscription")
        session_id = obj["id"]
        email = (obj.get("customer_details") or {}).get("email") or obj.get("customer_email")
        meta_tier = (obj.get("metadata") or {}).get("tier", "starter")
        tier, rpm = ("growth", 600) if meta_tier == "growth" else ("starter", 120)
        if customer_id:
            _provision_key_for_checkout(
                session_id=session_id,
                customer_id=customer_id,
                subscription_id=subscription_id,
                email=email,
                tier=tier,
                rpm_limit=rpm,
            )

    elif event_type == "customer.subscription.updated":
        sub_id = obj["id"]
        sub_status = obj.get("status")
        items = ((obj.get("items") or {}).get("data")) or []
        price_id = ((items[0].get("price") or {}).get("id")) if items else None
        if sub_status in ("canceled", "unpaid"):
            hashes = _revoke_subscription_keys(sub_id)
            await _invalidate_key_caches(hashes)
        elif price_id in PRICE_TO_TIER:
            tier, rpm = PRICE_TO_TIER[price_id]
            hashes = _sync_subscription_tier(sub_id, tier, rpm)
            await _invalidate_key_caches(hashes)

    elif event_type == "customer.subscription.deleted":
        hashes = _revoke_subscription_keys(obj["id"])
        await _invalidate_key_caches(hashes)

    return {"received": True, "event_id": event_id}


def handle_stripe_webhook_event(event_payload: Dict[str, Any]) -> Dict[str, Any]:
    """Processes Stripe webhook events with idempotency and triggers automated provisioning."""
    event_id = event_payload.get("id") or f"evt_{secrets.token_hex(8)}"
    event_type = event_payload.get("type", "")
    data_object = event_payload.get("data", {}).get("object", {})

    # Check idempotency in Postgres if configured
    if DATABASE_URL:
        try:
            with psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=1) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1 FROM stripe_webhook_events WHERE event_id = %s;", (event_id,))
                    if cur.fetchone():
                        return {"status": "already_processed", "event_id": event_id}
                    cur.execute(
                        "INSERT INTO stripe_webhook_events (event_id, event_type) VALUES (%s, %s) ON CONFLICT DO NOTHING;",
                        (event_id, event_type),
                    )
                    conn.commit()
        except Exception:
            pass

    if event_type == "checkout.session.completed":
        session_id = data_object.get("id") or f"cs_live_{secrets.token_hex(8)}"
        email = data_object.get("customer_email") or data_object.get("metadata", {}).get("customer_email", "billing@example.com")
        tier = data_object.get("metadata", {}).get("tier", "starter")
        stripe_cust_id = data_object.get("customer") or f"cus_{secrets.token_hex(8)}"
        stripe_sub_id = data_object.get("subscription")

        key_info = provision_api_key(
            customer_email=email,
            tier=tier,
            key_name=f"Stripe {tier.capitalize()}",
            stripe_customer_id=stripe_cust_id,
            stripe_subscription_id=stripe_sub_id,
        )

        if DATABASE_URL:
            try:
                with psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=1) as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO pending_key_deliveries (
                                checkout_session_id, stripe_customer_id, api_key_id, one_time_secret, expires_at
                            )
                            SELECT %s, %s, id, %s, now() + interval '24 hours'
                            FROM api_keys WHERE key_hash = %s
                            ON CONFLICT (checkout_session_id) DO NOTHING;
                            """,
                            (session_id, stripe_cust_id, key_info["api_key"], hashlib.sha256(key_info["api_key"].encode("utf-8")).hexdigest()),
                        )
                        conn.commit()
            except Exception:
                pass

        return {"status": "provisioned", "event": event_type, "key_info": key_info}

    if event_type == "customer.subscription.deleted":
        sub_id = data_object.get("id")
        if DATABASE_URL and sub_id:
            try:
                with psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=1) as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "UPDATE api_keys SET status = 'revoked', revoked_at = now() WHERE stripe_subscription_id = %s;",
                            (sub_id,),
                        )
                        conn.commit()
            except Exception:
                pass
        return {"status": "deactivated", "event": event_type, "subscription_id": sub_id}

    return {"status": "ignored", "event": event_type}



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
        with psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=1) as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(sql, (session_id, stripe_customer_id, stripe_customer_id))
                    return cur.fetchone()
    except Exception:
        entry = _PENDING_DELIVERIES.get(session_id)
        if not entry or entry.get("claimed_at") is not None or not entry.get("secret"):
            return None
        secret = entry["secret"]
        entry["claimed_at"] = datetime.now(timezone.utc)
        entry["secret"] = ""
        return {
            "api_key": secret,
            "key_prefix": entry["key_prefix"],
            "tier": entry["tier"],
            "rpm_limit": entry["rpm_limit"],
        }


def _check_delivery_state(session_id: str) -> str:
    if not DATABASE_URL:
        entry = _PENDING_DELIVERIES.get(session_id)
        if not entry:
            return "pending_webhook"
        if entry.get("claimed_at") is not None or not entry.get("secret"):
            return "already_claimed"
        if entry.get("expires_at") and datetime.now(timezone.utc) > entry["expires_at"]:
            return "expired"
        return "pending"

    sql = """
        SELECT claimed_at, expires_at, one_time_secret
        FROM pending_key_deliveries
        WHERE checkout_session_id = %s;
    """
    try:
        with psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=1) as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (session_id,))
                row = cur.fetchone()
        if not row:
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



@router.post("/v1/billing/claim-key", response_model=ClaimKeyResponse)
@billing_router.post("/claim-key", response_model=ClaimKeyResponse)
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

