from datetime import datetime, timedelta, timezone
import importlib.util
import os
from pathlib import Path
import uuid

import psycopg
import pytest

from app.pepper_keyring import PepperKeyring

pytestmark = [pytest.mark.integration]


def _load_rotation_script():
    script_path = Path(__file__).resolve().parents[1] / "scripts" / "rotate_api_keys_v2.py"
    spec = importlib.util.spec_from_file_location("rotate_api_keys_v2", script_path)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)
    return module


rot_mod = _load_rotation_script()

DDL_SQL = """
CREATE TABLE api_keys (
    id                      BIGSERIAL PRIMARY KEY,
    key_prefix              TEXT NOT NULL,
    key_hash                TEXT NOT NULL,
    pepper_version          TEXT NOT NULL DEFAULT 'v1',
    tier                    TEXT NOT NULL DEFAULT 'starter',
    rpm_limit               INT NOT NULL DEFAULT 120,
    allow_autofix           BOOLEAN NOT NULL DEFAULT TRUE,
    stripe_customer_id      TEXT,
    stripe_subscription_id  TEXT,
    customer_email          TEXT,
    status                  TEXT NOT NULL DEFAULT 'active',
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    rotated_at              TIMESTAMPTZ,
    grace_expires_at        TIMESTAMPTZ
);

CREATE TABLE pending_key_deliveries (
    id                  BIGSERIAL PRIMARY KEY,
    checkout_session_id TEXT UNIQUE NOT NULL,
    stripe_customer_id  TEXT NOT NULL,
    api_key_id          BIGINT NOT NULL REFERENCES api_keys(id),
    one_time_secret     TEXT NOT NULL,
    expires_at          TIMESTAMPTZ NOT NULL,
    claimed_at          TIMESTAMPTZ
);
"""


@pytest.fixture(scope="module")
def pg_dsn():
    if os.environ.get("RUN_INTEGRATION_TESTS") != "1" and not os.environ.get("TEST_DATABASE_URL"):
        pytest.skip("Set RUN_INTEGRATION_TESTS=1 or TEST_DATABASE_URL to run DB integration tests.")

    dsn = (
        os.environ.get("TEST_DATABASE_URL")
        or os.environ.get("INTEGRATION_DATABASE_URL")
        or os.environ.get("DATABASE_URL")
    )
    if dsn:
        try:
            with psycopg.connect(dsn, connect_timeout=3):
                pass
            yield dsn
            return
        except Exception as exc:
            pytest.skip(f"Postgres database at {dsn} unreachable: {exc}")

    try:
        from testcontainers.postgres import PostgresContainer
    except ImportError:
        pytest.skip("Set TEST_DATABASE_URL or install testcontainers[postgres] to run DB integration tests.")

    try:
        container = PostgresContainer("postgres:16-alpine")
        container.start()
    except Exception as exc:  # pragma: no cover - environment dependent
        pytest.skip(f"Postgres testcontainer unavailable: {exc}")

    try:
        yield container.get_connection_url().replace("postgresql+psycopg2://", "postgresql://")
    finally:
        container.stop()



@pytest.fixture
def isolated_db_url(pg_dsn: str) -> str:
    """Creates a unique schema per test, sets search_path via options, and drops it on teardown."""
    schema = f"rot_test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(pg_dsn, autocommit=True) as admin_conn:
        with admin_conn.cursor() as cur:
            cur.execute(f'CREATE SCHEMA "{schema}";')

    sep = "&" if "?" in pg_dsn else "?"
    scoped_dsn = f"{pg_dsn}{sep}options=-c%20search_path%3D{schema}%2Cpublic"

    with psycopg.connect(scoped_dsn) as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(DDL_SQL)

    try:
        yield scoped_dsn
    finally:
        with psycopg.connect(pg_dsn, autocommit=True) as admin_conn:
            with admin_conn.cursor() as cur:
                cur.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE;')


@pytest.fixture
def keyring_v2() -> PepperKeyring:
    return PepperKeyring(
        active_version="v2",
        peppers={"v2": "integration-pepper-v2", "v1": "integration-pepper-v1"},
    )


def test_rotate_batch_and_revoke_expired_real_postgres(
    isolated_db_url: str,
    keyring_v2: PepperKeyring,
) -> None:
    t0 = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 12, 2, 0, 0, tzinfo=timezone.utc)

    with psycopg.connect(isolated_db_url) as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO api_keys (
                        key_prefix, key_hash, pepper_version, tier, rpm_limit,
                        stripe_customer_id, stripe_subscription_id, customer_email,
                        status, created_at
                    )
                    VALUES
                        ('einv_live_old_01', 'hash_v1_a', 'v1', 'growth', 600,
                         'cus_a', 'sub_a', 'a@example.com', 'active', %s),
                        ('einv_live_old_02', 'hash_v1_b', 'v1', 'starter', 120,
                         'cus_b', 'sub_b', 'b@example.com', 'active', %s);
                    """,
                    (t0, t1),
                )

    # 1. Dry-run leaves DB untouched
    dry_count = rot_mod.rotate_batch(isolated_db_url, keyring_v2, batch_size=10, grace_days=14, dry_run=True)
    assert dry_count == 2

    with psycopg.connect(isolated_db_url) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM api_keys;")
            assert cur.fetchone()[0] == 2
            cur.execute("SELECT COUNT(*) FROM pending_key_deliveries;")
            assert cur.fetchone()[0] == 0

    # 2. Apply batch of 1 rotates oldest v1 key and sets grace_expires_at
    rotated = rot_mod.rotate_batch(isolated_db_url, keyring_v2, batch_size=1, grace_days=14, dry_run=False)
    assert rotated == 1

    with psycopg.connect(isolated_db_url) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT pepper_version, status, grace_expires_at FROM api_keys WHERE stripe_customer_id = 'cus_a' ORDER BY id;"
            )
            rows = cur.fetchall()
            assert len(rows) == 2
            assert [(r[0], r[1]) for r in rows] == [("v1", "active"), ("v2", "active")]
            assert rows[0][2] is not None

            cur.execute("SELECT COUNT(*) FROM pending_key_deliveries WHERE stripe_customer_id = 'cus_a';")
            assert cur.fetchone()[0] == 1

            # Force cus_a's v1 key grace window into the past to verify revocation
            past = datetime.now(timezone.utc) - timedelta(minutes=5)
            cur.execute(
                "UPDATE api_keys SET grace_expires_at = %s WHERE stripe_customer_id = 'cus_a' AND pepper_version = 'v1';",
                (past,),
            )

    # 3. Revoke expired v1 key; keep v2 key and unrotated v1 key active
    revoked = rot_mod.revoke_expired_v1(isolated_db_url, dry_run=False)
    assert revoked == 1

    with psycopg.connect(isolated_db_url) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT stripe_customer_id, pepper_version, status
                FROM api_keys
                ORDER BY stripe_customer_id, pepper_version, id;
                """
            )
            assert cur.fetchall() == [
                ("cus_a", "v1", "revoked"),
                ("cus_a", "v2", "active"),
                ("cus_b", "v1", "active"),
            ]
