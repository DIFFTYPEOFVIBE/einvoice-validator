from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.robots_middleware import PrivateRouteNoIndexMiddleware


def _build_app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(PrivateRouteNoIndexMiddleware)

    @app.get("/errors")
    def errors_hub() -> dict:
        return {"ok": True}

    @app.post("/v1/validate")
    def validate() -> dict:
        return {"ok": True}

    @app.post("/webhooks/stripe")
    def stripe_webhook() -> dict:
        return {"ok": True}

    @app.get("/billing/success")
    def billing_success() -> dict:
        return {"ok": True}

    return app


def test_private_routes_receive_noindex_header() -> None:
    client = TestClient(_build_app())

    for path, method in [
        ("/v1/validate", "post"),
        ("/webhooks/stripe", "post"),
        ("/billing/success", "get"),
    ]:
        res = getattr(client, method)(path)
        assert res.status_code == 200
        assert res.headers.get("X-Robots-Tag") == "noindex, nofollow"


def test_public_hub_routes_do_not_receive_noindex_header() -> None:
    client = TestClient(_build_app())

    res = client.get("/errors")
    assert res.status_code == 200
    assert "X-Robots-Tag" not in res.headers
