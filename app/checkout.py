import asyncio
import os
import sys
from typing import Literal
from urllib.parse import urlparse

import stripe
from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field

from app.auth import enforce_rate_limit

router = APIRouter(prefix="/v1/billing", tags=["billing"])

STRIPE_SECRET_KEY = os.environ.get("STRIPE_SECRET_KEY", "")
stripe.api_key = STRIPE_SECRET_KEY  # Server-side only; never expose to client

TIER_CONFIG: dict[str, tuple[str, int]] = {
    "emergency": (os.environ.get("STRIPE_PRICE_EMERGENCY", "price_emergency"), 120),
    "starter": (os.environ.get("STRIPE_PRICE_STARTER", "price_starter"), 120),
    "growth": (os.environ.get("STRIPE_PRICE_GROWTH", "price_growth"), 600),
    "enterprise": (os.environ.get("STRIPE_PRICE_ENTERPRISE", "price_enterprise"), 3000),
}

TIER_ANNUAL_CONFIG: dict[str, tuple[str, int]] = {
    "starter": (os.environ.get("STRIPE_PRICE_STARTER_ANNUAL", "price_starter_annual"), 120),
    "growth": (os.environ.get("STRIPE_PRICE_GROWTH_ANNUAL", "price_growth_annual"), 600),
    "enterprise": (os.environ.get("STRIPE_PRICE_ENTERPRISE_ANNUAL", "price_enterprise_annual"), 3000),
}

ALLOWED_RETURN_ORIGINS = {
    origin.strip().rstrip("/")
    for origin in os.environ.get(
        "BILLING_ALLOWED_ORIGINS",
        "https://invoicerepair.com,http://localhost:3000,http://127.0.0.1:8000",
    ).split(",")
    if origin.strip()
}


class CreateCheckoutRequest(BaseModel):
    tier: Literal["starter", "growth", "emergency", "enterprise"]
    billing_cycle: Literal["monthly", "annual"] = "monthly"
    success_url: str = Field(..., min_length=8, max_length=512)
    cancel_url: str = Field(..., min_length=8, max_length=512)
    customer_email: EmailStr | None = None
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=128)


class CreateCheckoutResponse(BaseModel):
    session_id: str
    checkout_url: str
    tier: Literal["starter", "growth", "emergency", "enterprise"]
    rpm_limit: int


def _get_active_allowed_origins() -> set[str]:
    mod_chk = sys.modules.get("app.checkout")
    if mod_chk and hasattr(mod_chk, "ALLOWED_RETURN_ORIGINS"):
        return getattr(mod_chk, "ALLOWED_RETURN_ORIGINS")
    mod_bchk = sys.modules.get("app.billing_checkout")
    if mod_bchk and hasattr(mod_bchk, "ALLOWED_RETURN_ORIGINS"):
        return getattr(mod_bchk, "ALLOWED_RETURN_ORIGINS")
    return ALLOWED_RETURN_ORIGINS


def _get_active_tier_config() -> dict[str, tuple[str, int]]:
    mod_chk = sys.modules.get("app.checkout")
    if mod_chk and hasattr(mod_chk, "TIER_CONFIG"):
        return getattr(mod_chk, "TIER_CONFIG")
    mod_bchk = sys.modules.get("app.billing_checkout")
    if mod_bchk and hasattr(mod_bchk, "TIER_CONFIG"):
        return getattr(mod_bchk, "TIER_CONFIG")
    return TIER_CONFIG


def _validate_return_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in ("https", "http") or not parsed.netloc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid redirect URL.")
    origin = f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
    allowed_origins = _get_active_allowed_origins()
    if origin not in allowed_origins:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Redirect origin not allowed.")
    return url


@router.post("/checkout-session", response_model=CreateCheckoutResponse, status_code=status.HTTP_201_CREATED)
async def create_checkout_session(
    request: Request,
    payload: CreateCheckoutRequest,
) -> CreateCheckoutResponse:
    mod_chk = sys.modules.get("app.checkout")
    limiter = getattr(mod_chk, "enforce_rate_limit", None) or getattr(sys.modules.get("app.billing_checkout"), "enforce_rate_limit", None) or enforce_rate_limit
    await limiter(request=request, x_api_key=None)

    active_stripe = getattr(mod_chk, "stripe", None) or getattr(sys.modules.get("app.billing_checkout"), "stripe", None) or stripe

    if not active_stripe.api_key:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Stripe not configured.")

    tier_cfg = _get_active_tier_config()
    is_annual = payload.billing_cycle == "annual" and payload.tier in TIER_ANNUAL_CONFIG
    if is_annual:
        annual_cfg = getattr(mod_chk, "TIER_ANNUAL_CONFIG", TIER_ANNUAL_CONFIG)
        price_id, rpm_limit = annual_cfg[payload.tier]
    else:
        price_id, rpm_limit = tier_cfg[payload.tier]

    if not price_id:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Tier price not configured.")

    success_url = _validate_return_url(payload.success_url)
    cancel_url = _validate_return_url(payload.cancel_url)

    # Ensure Stripe substitutes the session ID so /success can invoke /v1/billing/claim-key
    if "{CHECKOUT_SESSION_ID}" not in success_url:
        sep = "&" if "?" in success_url else "?"
        success_url = f"{success_url}{sep}session_id={{CHECKOUT_SESSION_ID}}"

    is_one_time = payload.tier == "emergency"
    params: dict = {
        "mode": "payment" if is_one_time else "subscription",
        "line_items": [{"price": price_id, "quantity": 1}],
        "success_url": success_url,
        "cancel_url": cancel_url,
        "allow_promotion_codes": True,
        "metadata": {
            "tier": payload.tier,
            "billing_cycle": payload.billing_cycle,
            "rpm_limit": str(rpm_limit),
        },
    }
    if not is_one_time:
        params["subscription_data"] = {
            "metadata": {
                "tier": payload.tier,
                "billing_cycle": payload.billing_cycle,
                "rpm_limit": str(rpm_limit),
            }
        }
    if payload.customer_email:
        params["customer_email"] = str(payload.customer_email)

    request_options = {"idempotency_key": payload.idempotency_key} if payload.idempotency_key else None

    try:
        session = await asyncio.to_thread(
            active_stripe.checkout.Session.create,
            **params,
            **(request_options or {}),
        )
    except active_stripe.error.StripeError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to create Stripe Checkout session.",
        ) from exc

    return CreateCheckoutResponse(
        session_id=session["id"],
        checkout_url=session["url"],
        tier=payload.tier,
        rpm_limit=rpm_limit,
    )

