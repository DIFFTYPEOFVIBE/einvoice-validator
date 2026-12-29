import json
import logging
import re
import time
import uuid
from typing import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")

# Paths whose request/response bodies may carry invoice XML or secrets
SENSITIVE_BODY_PATHS = {
    "/v1/validate",
    "/v1/billing/claim-key",
    "/webhooks/stripe",
}


class JsonLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": self.formatTime(record, self.datefmt),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        for key in (
            "request_id",
            "method",
            "path",
            "status_code",
            "latency_ms",
            "client_ip",
            "key_prefix",
        ):
            val = getattr(record, key, None)
            if val is not None:
                payload[key] = val
        return json.dumps(payload, separators=(",", ":"))


def configure_json_logging(level: str = "INFO") -> logging.Logger:
    logger = logging.getLogger("einvoice.access")
    logger.setLevel(level.upper())
    logger.propagate = False

    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonLogFormatter())
        logger.addHandler(handler)
    return logger


def _safe_request_id(incoming: str | None) -> str:
    if incoming and REQUEST_ID_RE.match(incoming.strip()):
        return incoming.strip()
    return str(uuid.uuid4())


def _safe_key_prefix(raw_key: str | None) -> str | None:
    if not raw_key:
        return None
    cleaned = raw_key.strip()
    if len(cleaned) < 8:
        return "invalid"
    return f"{cleaned[:12]}..."


def _extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    if forwarded:
        return forwarded
    return request.client.host if request.client else "unknown"


class RequestIdLatencyMiddleware(BaseHTTPMiddleware):
    """Logs single-line JSON access records without reading or logging XML bodies."""

    def __init__(self, app, logger: logging.Logger | None = None) -> None:
        super().__init__(app)
        self.logger = logger or configure_json_logging()

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        request_id = _safe_request_id(request.headers.get("X-Request-ID"))
        request.state.request_id = request_id

        start = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
        except Exception:
            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            self.logger.error(
                "request_failed",
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": status_code,
                    "latency_ms": latency_ms,
                    "client_ip": _extract_client_ip(request),
                    "key_prefix": _safe_key_prefix(request.headers.get("X-API-Key")),
                },
            )
            raise

        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        response.headers["X-Request-ID"] = request_id

        # Never inspect or buffer request.body() here; keeps validation zero-copy
        # and guarantees XML/webhook payloads never enter logs.
        self.logger.info(
            "request_completed",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": status_code,
                "latency_ms": latency_ms,
                "client_ip": _extract_client_ip(request),
                "key_prefix": _safe_key_prefix(request.headers.get("X-API-Key")),
            },
        )
        return response


NOINDEX_PATH_PREFIXES = (
    "/v1/",
    "/webhooks/",
    "/billing/",
)

X_ROBOTS_TAG_VALUE = "noindex, nofollow"


class PrivateRouteNoIndexMiddleware(BaseHTTPMiddleware):
    """Adds X-Robots-Tag noindex, nofollow to non-public API and billing routes."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        response = await call_next(request)
        path = request.url.path

        if path.startswith(NOINDEX_PATH_PREFIXES) and "X-Robots-Tag" not in response.headers:
            response.headers["X-Robots-Tag"] = X_ROBOTS_TAG_VALUE

        return response

