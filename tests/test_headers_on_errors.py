import pytest
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.errors import register_exception_handlers
from app.logging_middleware import RequestIdLatencyMiddleware
from app.robots_middleware import PrivateRouteNoIndexMiddleware


class PayloadModel(BaseModel):
    name: str
    count: int


def _build_test_app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(PrivateRouteNoIndexMiddleware)
    app.add_middleware(RequestIdLatencyMiddleware)
    register_exception_handlers(app)

    @app.post("/v1/validate")
    def validate_rate_limited():
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded.",
            headers={"Retry-After": "30"},
        )

    @app.post("/v1/payload")
    def validate_body(payload: PayloadModel):
        return {"status": "ok"}

    @app.get("/billing/portal")
    def billing_forbidden():
        raise HTTPException(status_code=403, detail="Forbidden.")

    @app.post("/webhooks/stripe")
    def webhook_internal_error():
        raise RuntimeError("sensitive stripe secret internal trace")

    @app.get("/errors")
    def public_errors_not_found():
        raise HTTPException(status_code=404, detail="Error page not found.")

    @app.get("/errors/crash")
    def public_errors_crash():
        raise RuntimeError("public route unexpected explosion")

    return app


@pytest.mark.parametrize(
    ("method", "path", "expected_status", "request_id"),
    [
        ("post", "/v1/validate", 429, "req-v1-rate-limit"),
        ("get", "/billing/portal", 403, "req-billing-denied"),
        ("post", "/webhooks/stripe", 500, "req-stripe-500"),
    ],
)
def test_private_routes_error_headers_and_noindex(
    method: str,
    path: str,
    expected_status: int,
    request_id: str,
) -> None:
    client = TestClient(_build_test_app(), raise_server_exceptions=False)
    response = getattr(client, method)(path, headers={"X-Request-ID": request_id})

    assert response.status_code == expected_status
    assert response.headers.get("X-Request-ID") == request_id
    assert response.headers.get("X-Robots-Tag") == "noindex, nofollow"

    body = response.json()
    assert body["request_id"] == request_id
    assert body["error"]["request_id"] == request_id

    if expected_status == 429:
        assert response.headers.get("Retry-After") == "30"
    if expected_status == 500:
        assert "sensitive stripe secret internal trace" not in response.text


def test_validation_error_on_private_route_has_headers() -> None:
    client = TestClient(_build_test_app(), raise_server_exceptions=False)
    response = client.post(
        "/v1/payload",
        json={"name": "test", "count": "not_an_int"},
        headers={"X-Request-ID": "req-val-422"},
    )

    assert response.status_code == 422
    assert response.headers.get("X-Request-ID") == "req-val-422"
    assert response.headers.get("X-Robots-Tag") == "noindex, nofollow"
    body = response.json()
    assert body["request_id"] == "req-val-422"
    assert body["error"]["type"] == "validation_error"


def test_public_routes_error_headers_exclude_noindex() -> None:
    client = TestClient(_build_test_app(), raise_server_exceptions=False)

    # 404 on public route
    res404 = client.get("/errors", headers={"X-Request-ID": "req-pub-404"})
    assert res404.status_code == 404
    assert res404.headers.get("X-Request-ID") == "req-pub-404"
    assert "X-Robots-Tag" not in res404.headers

    # 500 on public route
    res500 = client.get("/errors/crash", headers={"X-Request-ID": "req-pub-500"})
    assert res500.status_code == 500
    assert res500.headers.get("X-Request-ID") == "req-pub-500"
    assert "X-Robots-Tag" not in res500.headers
    assert "public route unexpected explosion" not in res500.text


def test_missing_request_id_generates_valid_uuid() -> None:
    client = TestClient(_build_test_app(), raise_server_exceptions=False)
    response = client.get("/billing/portal")

    assert response.status_code == 403
    req_id = response.headers.get("X-Request-ID")
    assert req_id is not None and len(req_id) >= 32
    body = response.json()
    assert body["request_id"] == req_id
    assert body["error"]["request_id"] == req_id
