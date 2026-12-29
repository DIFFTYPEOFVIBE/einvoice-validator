from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel
import pytest

from app.errors import register_exception_handlers


class DummyItem(BaseModel):
    name: str
    count: int


def test_exception_handlers():
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/raise-400")
    def raise_400():
        raise HTTPException(status_code=400, detail="Custom bad request.")

    @app.post("/validate-body")
    def validate_body(item: DummyItem):
        return {"ok": True}

    @app.get("/raise-500")
    def raise_500():
        raise RuntimeError("Something exploded unexpectedly!")

    client = TestClient(app, raise_server_exceptions=False)

    # 1. HTTPException 400
    res400 = client.get("/raise-400", headers={"X-Request-ID": "custom-req-400"})
    assert res400.status_code == 400
    assert res400.headers["X-Request-ID"] == "custom-req-400"
    data400 = res400.json()
    assert data400["error"]["type"] == "http_error"
    assert data400["error"]["status_code"] == 400
    assert data400["error"]["detail"] == "Custom bad request."
    assert data400["error"]["request_id"] == "custom-req-400"
    assert data400["detail"] == "Custom bad request."
    assert data400["request_id"] == "custom-req-400"

    # 2. RequestValidationError 422
    res422 = client.post("/validate-body", json={"name": "test", "count": "not-an-integer"})
    assert res422.status_code == 422
    assert "X-Request-ID" in res422.headers
    data422 = res422.json()
    assert data422["error"]["type"] == "validation_error"
    assert data422["error"]["status_code"] == 422
    assert data422["error"]["detail"] == "Invalid request payload."
    assert data422["detail"] == "Invalid request payload."

    # 3. Unhandled Exception 500
    res500 = client.get("/raise-500")
    assert res500.status_code == 500
    assert "X-Request-ID" in res500.headers
    data500 = res500.json()
    assert data500["error"]["type"] == "internal_error"
    assert data500["error"]["status_code"] == 500
    assert data500["error"]["detail"] == "Internal server error."
    assert data500["detail"] == "Internal server error."


from app.logging_middleware import RequestIdLatencyMiddleware


def _build_app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(RequestIdLatencyMiddleware)
    register_exception_handlers(app)

    @app.get("/boom-429")
    def boom_429():
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded.",
            headers={"Retry-After": "12"},
        )

    @app.get("/boom-500")
    def boom_500():
        raise RuntimeError("sensitive internal detail")

    return app


def test_http_exception_echoes_request_id_and_preserves_headers() -> None:
    client = TestClient(_build_app(), raise_server_exceptions=False)
    res = client.get("/boom-429", headers={"X-Request-ID": "req-429-abc"})

    assert res.status_code == 429
    assert res.headers["X-Request-ID"] == "req-429-abc"
    assert res.headers["Retry-After"] == "12"
    body = res.json()
    assert body["request_id"] == "req-429-abc"
    assert body["error"]["request_id"] == "req-429-abc"
    assert body["error"]["detail"] == "Rate limit exceeded."


def test_unhandled_500_echoes_request_id_without_leaking_exc() -> None:
    client = TestClient(_build_app(), raise_server_exceptions=False)
    res = client.get("/boom-500", headers={"X-Request-ID": "req-500-xyz"})

    assert res.status_code == 500
    assert res.headers["X-Request-ID"] == "req-500-xyz"
    body = res.json()
    assert body["request_id"] == "req-500-xyz"
    assert body["error"]["type"] == "internal_error"
    assert "sensitive internal detail" not in res.text

