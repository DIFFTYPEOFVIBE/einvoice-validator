"""Backward-compatible alias for app.portal."""

from app.portal import (
    ALLOWED_RETURN_ORIGINS,
    CreatePortalRequest,
    CreatePortalResponse,
    _lookup_subscriber_customer,
    _validate_return_url,
    create_portal_session,
    router,
    stripe,
)

__all__ = [
    "router",
    "create_portal_session",
    "CreatePortalRequest",
    "CreatePortalResponse",
    "ALLOWED_RETURN_ORIGINS",
    "_validate_return_url",
    "_lookup_subscriber_customer",
    "stripe",
]
