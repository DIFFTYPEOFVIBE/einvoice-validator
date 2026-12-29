from unittest.mock import AsyncMock, MagicMock
from fastapi import FastAPI
from fastapi.testclient import TestClient

import app.health as health_mod


def test_healthz_ok(monkeypatch) -> None:
    monkeypatch.setattr(health_mod, "_ping_postgres_sync", lambda: None)
    fake_redis = MagicMock()
    fake_redis.ping = AsyncMock(return_value=True)
    monkeypatch.setattr(health_mod, "get_redis", lambda: fake_redis)

    app = FastAPI()
    app.include_router(health_mod.router)
    client = TestClient(app)

    res = client.get("/healthz")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"
    assert res.json()["checks"]["postgres"]["status"] == "ok"
    assert res.json()["checks"]["redis"]["status"] == "ok"


def test_healthz_503_when_redis_down(monkeypatch) -> None:
    monkeypatch.setattr(health_mod, "_ping_postgres_sync", lambda: None)
    fake_redis = MagicMock()
    fake_redis.ping = AsyncMock(side_effect=ConnectionError("redis down"))
    monkeypatch.setattr(health_mod, "get_redis", lambda: fake_redis)

    app = FastAPI()
    app.include_router(health_mod.router)
    client = TestClient(app)

    res = client.get("/healthz")
    assert res.status_code == 503
    assert res.json()["status"] == "degraded"
    assert res.json()["checks"]["redis"]["status"] == "error"
