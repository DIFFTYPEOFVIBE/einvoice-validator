import hashlib
import json
import os
import secrets
import time
from dataclasses import dataclass
from typing import Optional

import psycopg
import redis.asyncio as redis
from fastapi import Header, HTTPException, Request, Security, status
from fastapi.security import APIKeyHeader
from psycopg.rows import dict_row
from app.pepper_keyring import PepperKeyring, lookup_active_api_key

API_KEY_HEADER_NAME = "X-API-Key"
api_key_header = APIKeyHeader(name=API_KEY_HEADER_NAME, auto_error=False)

DATABASE_URL = os.environ.get("DATABASE_URL", "")
REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
WINDOW_SECONDS = 60
MASTER_KEY = os.environ.get("EINVOICE_API_KEY", "")

# Atomic fixed-window counter in Redis (avoids race between INCR and EXPIRE)
RATE_LIMIT_LUA = """
local current = redis.call("INCR", KEYS[1])
if current == 1 then
  redis.call("EXPIRE", KEYS[1], tonumber(ARGV[1]))
end
local ttl = redis.call("TTL", KEYS[1])
return {current, ttl}
"""

_redis_client: Optional[redis.Redis] = None
_redis_disabled: bool = False


def get_redis() -> redis.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = redis.Redis.from_url(REDIS_URL, decode_responses=True, socket_timeout=0.1)
    return _redis_client


async def close_redis() -> None:
    global _redis_client, _redis_disabled
    if _redis_client is not None:
        await _redis_client.aclose()
        _redis_client = None
    _redis_disabled = False


@dataclass(frozen=True)
class KeyContext:
    tier: str
    rpm: int
    allow_autofix: bool
    key_id: Optional[str] = None

    @property
    def rate_limit_per_minute(self) -> int:
        return self.rpm

    @property
    def is_active(self) -> bool:
        return True


KeyTier = KeyContext
ApiKeyInfo = KeyContext


def hash_api_key(raw_key: str) -> str:
    try:
        ring = PepperKeyring.from_env()
        _, digest = ring.hash_key(raw_key)
        return digest
    except Exception:
        pepper = os.environ.get("API_KEY_PEPPER", "")
        return hashlib.sha256(f"{pepper}:{raw_key}".encode("utf-8")).hexdigest()


_DEV_KEYS: dict[str, dict] = {
    hash_api_key("key_starter_1"): {"id": "dev_starter_1", "tier": "starter", "rpm_limit": 120, "allow_autofix": True},
    hash_api_key("key_growth_1"): {"id": "dev_growth_1", "tier": "growth", "rpm_limit": 600, "allow_autofix": True},
    hash_api_key("key_free_1"): {"id": "dev_free_1", "tier": "free", "rpm_limit": 10, "allow_autofix": False},
    hash_api_key("sk_test_free_12345"): {"id": "dev_free_test", "tier": "free", "rpm_limit": 10, "allow_autofix": False},
    hash_api_key("sk_live_pro_998877"): {"id": "dev_pro_test", "tier": "pro", "rpm_limit": 600, "allow_autofix": True},
}


def _lookup_active_key_db(key_hash: str) -> Optional[dict]:
    if not DATABASE_URL:
        return _DEV_KEYS.get(key_hash)
    sql = """
        SELECT id::text, tier, rpm_limit, allow_autofix
        FROM api_keys
        WHERE key_hash = %s AND status = 'active'
        LIMIT 1;
    """
    try:
        with psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=1) as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (key_hash,))
                row = cur.fetchone()
                return row if row else _DEV_KEYS.get(key_hash)
    except Exception:
        return _DEV_KEYS.get(key_hash)


async def resolve_api_key(raw_key: Optional[str]) -> Optional[KeyContext]:
    global _redis_disabled
    if not raw_key:
        return None
    try:
        ring = PepperKeyring.from_env()
        candidate_hashes = [digest for _, digest in ring.candidate_hashes(raw_key)]
    except Exception:
        candidate_hashes = [hash_api_key(raw_key)]

    r = get_redis()

    for key_hash in candidate_hashes:
        cache_key = f"apikey_meta:{key_hash}"

        if not _redis_disabled:
            try:
                cached = await r.get(cache_key)
                if cached:
                    data = json.loads(cached)
                    if not data.get("active"):
                        continue
                    return KeyContext(
                        tier=data["tier"],
                        rpm=int(data["rpm_limit"]),
                        allow_autofix=bool(data["allow_autofix"]),
                        key_id=data["id"],
                    )
            except Exception:
                _redis_disabled = True

        row = _lookup_active_key_db(key_hash)
        if not row:
            if not _redis_disabled:
                try:
                    await r.set(cache_key, json.dumps({"active": False}), ex=30)
                except Exception:
                    _redis_disabled = True
            continue

        payload = {
            "active": True,
            "id": str(row["id"]),
            "tier": row["tier"],
            "rpm_limit": row["rpm_limit"],
            "allow_autofix": row["allow_autofix"],
        }
        if not _redis_disabled:
            try:
                await r.set(cache_key, json.dumps(payload), ex=60)
            except Exception:
                _redis_disabled = True

        return KeyContext(
            tier=row["tier"],
            rpm=int(row["rpm_limit"]),
            allow_autofix=bool(row["allow_autofix"]),
            key_id=str(row["id"]),
        )

    return None


_LOCAL_BUCKETS: dict[str, int] = {}
_LOCAL_EXPIRATIONS: dict[str, float] = {}
_BUCKETS = _LOCAL_BUCKETS


async def enforce_rate_limit(
    request: Request,
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
) -> KeyContext:
    global _redis_disabled
    ctx = await resolve_api_key(x_api_key)
    if ctx is not None:
        bucket_id = f"key:{ctx.key_id}"
        limit = ctx.rpm
    else:
        forwarded = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
        client_ip = forwarded or (request.client.host if request.client else "unknown")
        bucket_id = f"ip:{client_ip}"
        limit = 10
        ctx = KeyContext(tier="public", rpm=limit, allow_autofix=True)

    window_bucket = int(time.time()) // WINDOW_SECONDS
    redis_key = f"rl:{bucket_id}:{window_bucket}"

    count = 1
    ttl = WINDOW_SECONDS
    if not _redis_disabled:
        try:
            r = get_redis()
            c_val, t_val = await r.eval(RATE_LIMIT_LUA, 1, redis_key, WINDOW_SECONDS)
            count = int(c_val)
            ttl = int(t_val)
        except Exception:
            _redis_disabled = True

    if _redis_disabled:
        now = time.time()
        exp = _LOCAL_EXPIRATIONS.get(redis_key, 0)
        if now > exp:
            _LOCAL_BUCKETS[redis_key] = 1
            _LOCAL_EXPIRATIONS[redis_key] = now + WINDOW_SECONDS
            count, ttl = 1, WINDOW_SECONDS
        else:
            _LOCAL_BUCKETS[redis_key] = _LOCAL_BUCKETS.get(redis_key, 0) + 1
            count = _LOCAL_BUCKETS[redis_key]
            ttl = max(1, int(exp - now))

    if count > limit:
        retry_after = max(1, int(ttl))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded.",
            headers={"Retry-After": str(retry_after)},
        )
    return ctx


def generate_api_key(prefix: str = "sk_live_") -> str:
    """Generates a secure random API key."""
    return f"{prefix}{secrets.token_urlsafe(24)}"


def get_api_key_info(api_key: Optional[str]) -> Optional[KeyContext]:
    """Retrieves metadata for an API key."""
    if not api_key:
        return None
    master_key = os.environ.get("EINVOICE_API_KEY", "")
    if master_key and api_key == master_key:
        return KeyContext(tier="enterprise", rpm=10000, allow_autofix=True, key_id="master")
    key_hash = hash_api_key(api_key)
    row = _lookup_active_key_db(key_hash)
    if not row:
        return None
    return KeyContext(
        tier=row["tier"],
        rpm=int(row["rpm_limit"]),
        allow_autofix=bool(row["allow_autofix"]),
        key_id=str(row["id"]),
    )


def verify_api_key(
    api_key: Optional[str] = Security(api_key_header),
) -> KeyContext:
    """FastAPI dependency for verifying API keys."""
    require_auth = os.environ.get("REQUIRE_API_KEY", "").lower() in ("true", "1", "yes")
    master_key = os.environ.get("EINVOICE_API_KEY", "")

    if not api_key:
        if require_auth:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Missing {API_KEY_HEADER_NAME} header.",
            )
        return KeyContext(tier="anonymous", rpm=20, allow_autofix=True)

    if master_key and api_key == master_key:
        return KeyContext(tier="enterprise", rpm=10000, allow_autofix=True, key_id="master")

    ctx = get_api_key_info(api_key)
    if not ctx:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or inactive API key.",
        )
    return ctx

