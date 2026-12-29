import asyncio
import os
import time
from typing import Literal

import psycopg
from fastapi import APIRouter, Response, status
from pydantic import BaseModel

from app.auth import get_redis

router = APIRouter(tags=["health"])

DATABASE_URL = os.environ.get("DATABASE_URL", "")
CHECK_TIMEOUT_SECONDS = float(os.environ.get("HEALTHCHECK_TIMEOUT_SECONDS", "2.0"))


class DependencyStatus(BaseModel):
    status: Literal["ok", "error"]
    latency_ms: float
    detail: str | None = None


class HealthzResponse(BaseModel):
    status: Literal["ok", "degraded"]
    checks: dict[str, DependencyStatus]


def _ping_postgres_sync() -> None:
    db_url = os.environ.get("DATABASE_URL", DATABASE_URL)
    with psycopg.connect(db_url, connect_timeout=int(max(1, CHECK_TIMEOUT_SECONDS))) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1;")
            cur.fetchone()


async def _check_postgres() -> DependencyStatus:
    start = time.monotonic()
    try:
        await asyncio.wait_for(asyncio.to_thread(_ping_postgres_sync), timeout=CHECK_TIMEOUT_SECONDS)
        return DependencyStatus(
            status="ok",
            latency_ms=round((time.monotonic() - start) * 1000, 2),
        )
    except Exception as exc:
        return DependencyStatus(
            status="error",
            latency_ms=round((time.monotonic() - start) * 1000, 2),
            detail=type(exc).__name__,
        )


async def _check_redis() -> DependencyStatus:
    start = time.monotonic()
    try:
        client = get_redis()
        pong = await asyncio.wait_for(client.ping(), timeout=CHECK_TIMEOUT_SECONDS)
        if not pong:
            raise RuntimeError("Redis PING returned falsy response")
        return DependencyStatus(
            status="ok",
            latency_ms=round((time.monotonic() - start) * 1000, 2),
        )
    except Exception as exc:
        return DependencyStatus(
            status="error",
            latency_ms=round((time.monotonic() - start) * 1000, 2),
            detail=type(exc).__name__,
        )


@router.get("/healthz", response_model=HealthzResponse)
async def healthz(response: Response) -> HealthzResponse:
    postgres_check, redis_check = await asyncio.gather(
        _check_postgres(),
        _check_redis(),
    )
    checks = {
        "postgres": postgres_check,
        "redis": redis_check,
    }
    all_ok = all(item.status == "ok" for item in checks.values())
    if not all_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return HealthzResponse(status="degraded", checks=checks)

    return HealthzResponse(status="ok", checks=checks)
