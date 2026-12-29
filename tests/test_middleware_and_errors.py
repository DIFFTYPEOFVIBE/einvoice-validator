import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.errors import register_exception_handlers
from app.logging_middleware import RequestIdLatencyMiddleware
from app.robots_middleware import PrivateRouteNoIndexMiddleware


def _build_app() -> FastAPI:
    app = FastAPI()
    # Outer-to-inner execution: RequestIdLatencyMiddleware -> PrivateRouteNoIndexMiddleware
    app.add_middleware(PrivateRouteNoIndexMiddleware)
    app.add_middleware(RequestIdLatencyMiddleware)
    register_exception_handlers(app)

    @app.post("/v1/validate")
    def validate_boom():
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded.",
            headers={"Retry-After": "15"},
        )

    @app.get("/billing/portal")
    def billing_forbidden():
        raise HTTPException(status_code=403, detail="Forbidden.")

    @app.post("/webhooks/stripe")
    def webhook_boom():
        raise RuntimeError("sensitive stripe secret detail")

    @app.get("/errors")
    def public_errors_boom():
        raise HTTPException(status_code=404, detail="Not found.")

    return app


@pytest.mark.parametrize(
    ("method", "path", "expected_status", "request_id"),
    [
        ("post", "/v1/validate", 429, "req-v1-429"),
        ("get", "/billing/portal", 403, "req-billing-403"),
        ("post", "/webhooks/stripe", 500, "req-webhook-500"),
    ],
)
def test_private_4xx_5xx_include_request_id_and_noindex(
    method: str,
    path: str,
    expected_status: int,
    request_id: str,
) -> None:
    client = TestClient(_build_app(), raise_server_exceptions=False)
    res = getattr(client, method)(path, headers={"X-Request-ID": request_id})

    assert res.status_code == expected_status
    assert res.headers.get("X-Request-ID") == request_id
    assert res.headers.get("X-Robots-Tag") == "noindex, nofollow"

    body = res.json()
    assert body["request_id"] == request_id
    assert body["error"]["request_id"] == request_id

    if expected_status == 429:
        assert res.headers.get("Retry-After") == "15"
    if expected_status == 500:
        assert "sensitive stripe secret detail" not in res.text


def test_public_error_keeps_request_id_without_noindex() -> None:
    client = TestClient(_build_app(), raise_server_exceptions=False)
    res = client.get("/errors", headers={"X-Request-ID": "req-pub-404"})

    assert res.status_code == 404
    assert res.headers.get("X-Request-ID") == "req-pub-404"
    assert "X-Robots-Tag" not in res.headers
