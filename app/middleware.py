"""Re-export logging middleware for backward compatibility."""

from app.logging_middleware import (
    NOINDEX_PATH_PREFIXES,
    X_ROBOTS_TAG_VALUE,
    JsonLogFormatter,
    PrivateRouteNoIndexMiddleware,
    RequestIdLatencyMiddleware,
    _extract_client_ip,
    _safe_key_prefix,
    _safe_request_id,
    configure_json_logging,
)

__all__ = [
    "JsonLogFormatter",
    "RequestIdLatencyMiddleware",
    "PrivateRouteNoIndexMiddleware",
    "NOINDEX_PATH_PREFIXES",
    "X_ROBOTS_TAG_VALUE",
    "configure_json_logging",
    "_safe_request_id",
    "_safe_key_prefix",
    "_extract_client_ip",
]


