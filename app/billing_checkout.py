"""Backward-compatible alias for app.checkout."""

from app.checkout import (
    ALLOWED_RETURN_ORIGINS,
    CreateCheckoutRequest,
    CreateCheckoutResponse,
    TIER_CONFIG,
    _validate_return_url,
    create_checkout_session,
    enforce_rate_limit,
    router,
    stripe,
)

__all__ = [
    "router",
    "create_checkout_session",
    "CreateCheckoutRequest",
    "CreateCheckoutResponse",
    "TIER_CONFIG",
    "ALLOWED_RETURN_ORIGINS",
    "_validate_return_url",
    "stripe",
    "enforce_rate_limit",
]

