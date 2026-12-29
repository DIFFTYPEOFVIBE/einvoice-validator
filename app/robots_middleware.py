"""Robots header middleware for private routes."""

from app.logging_middleware import (
    NOINDEX_PATH_PREFIXES,
    X_ROBOTS_TAG_VALUE,
    PrivateRouteNoIndexMiddleware,
)

__all__ = [
    "PrivateRouteNoIndexMiddleware",
    "NOINDEX_PATH_PREFIXES",
    "X_ROBOTS_TAG_VALUE",
]
