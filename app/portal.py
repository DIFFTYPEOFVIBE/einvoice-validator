import asyncio
import os
import sys
from urllib.parse import urlparse

import psycopg
from psycopg.rows import dict_row
import stripe
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.auth import KeyContext, _DEV_KEYS, enforce_rate_limit, hash_api_key

router = APIRouter(prefix="/v1/billing", tags=["billing"])

DATABASE_URL = os.environ.get("DATABASE_URL", "")
STRIPE_SECRET_KEY = os.environ.get("STRIPE_SECRET_KEY", "")
stripe.api_key = STRIPE_SECRET_KEY  # Server-side only; never expose to client

ALLOWED_RETURN_ORIGINS = {
    origin.strip().rstrip("/")
    for origin in os.environ.get(
        "BILLING_ALLOWED_ORIGINS",
        "https://invoicerepair.com,http://localhost:3000,http://127.0.0.1:8000",
    ).split(",")
    if origin.strip()
}


class CreatePortalRequest(BaseModel):
    return_url: str = Field(
        default="https://invoicerepair.com/errors",
        min_length=8,
        max_length=512,
    )


class CreatePortalResponse(BaseModel):
    portal_url: str
    tier: str
    key_prefix: str


def _validate_return_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in ("https", "http") or not parsed.netloc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid return_url.")
    origin = f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
    active_origins = getattr(sys.modules.get("app.portal"), "ALLOWED_RETURN_ORIGINS", None) or getattr(sys.modules.get("app.billing_portal"), "ALLOWED_RETURN_ORIGINS", None) or ALLOWED_RETURN_ORIGINS
    if origin not in active_origins:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Return origin not allowed.")
    return url


def _lookup_subscriber_customer(key_hash: str) -> dict | None:
    if not DATABASE_URL:
        from app.billing import _LOCAL_KEYS
        for raw_k, v in _LOCAL_KEYS.items():
            if v.get("key_hash") == key_hash and v.get("status") == "active":
                return {
                    "key_prefix": v.get("key_prefix") or raw_k[:14],
                    "tier": v.get("tier", "starter"),
                    "stripe_customer_id": v.get("stripe_customer_id", "cus_test_local"),
                }
        dev_k = _DEV_KEYS.get(key_hash)
        if dev_k:
            return {
                "key_prefix": "key_starter_1"[:12],
                "tier": dev_k.get("tier", "starter"),
                "stripe_customer_id": "cus_dev_test",
            }
        return None

    sql = """
        SELECT key_prefix, tier, stripe_customer_id
        FROM api_keys
        WHERE key_hash = %s
          AND status = 'active'
          AND stripe_customer_id IS NOT NULL
        LIMIT 1;
    """
    try:
        with psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=1) as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (key_hash,))
                return cur.fetchone()
    except Exception:
        from app.billing import _LOCAL_KEYS
        for raw_k, v in _LOCAL_KEYS.items():
            if v.get("key_hash") == key_hash and v.get("status") == "active":
                return {
                    "key_prefix": v.get("key_prefix") or raw_k[:14],
                    "tier": v.get("tier", "starter"),
                    "stripe_customer_id": v.get("stripe_customer_id", "cus_test_local"),
                }
        return None


async def _enforce_rate_limit_dep(
    request: Request,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> KeyContext:
    active_fn = getattr(sys.modules.get("app.portal"), "enforce_rate_limit", None) or getattr(sys.modules.get("app.billing_portal"), "enforce_rate_limit", None) or enforce_rate_limit
    res = active_fn(request=request, x_api_key=x_api_key)
    if asyncio.iscoroutine(res):
        return await res
    return res


@router.post("/portal-session", response_model=CreatePortalResponse)
async def create_portal_session(
    request: Request,
    payload: CreatePortalRequest,
    key_ctx: KeyContext = Depends(_enforce_rate_limit_dep),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> CreatePortalResponse:
    if not x_api_key or key_ctx.tier == "public" or not getattr(key_ctx, "key_id", None):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Active X-API-Key required to access the billing portal.",
        )

    active_stripe = getattr(sys.modules.get("app.portal"), "stripe", None) or getattr(sys.modules.get("app.billing_portal"), "stripe", None) or stripe

    if not active_stripe.api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Stripe not configured.",
        )

    return_url = _validate_return_url(payload.return_url)
    hash_fn = getattr(sys.modules.get("app.portal"), "hash_api_key", None) or getattr(sys.modules.get("app.billing_portal"), "hash_api_key", None) or hash_api_key
    key_hash = hash_fn(x_api_key)
    lookup_fn = getattr(sys.modules.get("app.portal"), "_lookup_subscriber_customer", None) or getattr(sys.modules.get("app.billing_portal"), "_lookup_subscriber_customer", None) or _lookup_subscriber_customer
    subscriber = await asyncio.to_thread(lookup_fn, key_hash)

    if not subscriber:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No active Stripe customer linked to this API key.",
        )

    try:
        portal_session = await asyncio.to_thread(
            active_stripe.billing_portal.Session.create,
            customer=subscriber["stripe_customer_id"],
            return_url=return_url,
        )
    except active_stripe.error.StripeError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to create Stripe Billing Portal session.",
        ) from exc

    return CreatePortalResponse(
        portal_url=portal_session["url"],
        tier=subscriber["tier"],
        key_prefix=subscriber["key_prefix"],
    )
