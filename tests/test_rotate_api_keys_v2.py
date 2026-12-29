import copy
from datetime import datetime, timedelta, timezone
import importlib.util
from pathlib import Path
import sys
from typing import Any

import pytest

from app.pepper_keyring import PepperKeyring


def _load_rotation_script():
    script_path = Path(__file__).resolve().parents[1] / "scripts" / "rotate_api_keys_v2.py"
    spec = importlib.util.spec_from_file_location("rotate_api_keys_v2", script_path)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)
    return module


rot_mod = _load_rotation_script()


class _FakeTx:
    def __init__(self, db: dict[str, Any], snapshot: dict[str, Any], state: dict[str, Any]) -> None:
        self._db = db
        self._snapshot = snapshot
        self._state = state

    def __enter__(self) -> None:
        return None

    def __exit__(self, exc_type, exc, tb) -> None:
        if exc_type is not None or self._state.get("rolled_back"):
            self._db.clear()
            self._db.update(copy.deepcopy(self._snapshot))


class _FakeCursor:
    def __init__(self, db: dict[str, Any], state: dict[str, Any]) -> None:
        self._db = db
        self._state = state
        self._last_result: list[dict[str, Any]] = []
        self.rowcount = 0

    def __enter__(self) -> "_FakeCursor":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def execute(self, sql: str, params: tuple | None = None) -> None:
        norm = " ".join(sql.split()).upper()
        params = params or ()
        self._last_result = []
        self.rowcount = 0
        self._state["queries"].append((norm, params))

        if "SELECT ID, KEY_PREFIX, TIER" in norm and "FOR UPDATE SKIP LOCKED" in norm:
            limit = params[0]
            candidates = [
                r
                for r in self._db["api_keys"]
                if r["status"] == "active"
                and r["pepper_version"] == "v1"
                and r.get("grace_expires_at") is None
            ]
            candidates.sort(key=lambda r: r["created_at"])
            selected = candidates[:limit]
            self._state["locked_ids"].extend(r["id"] for r in selected)
            self._last_result = [dict(r) for r in selected]
            return

        if "INSERT INTO API_KEYS" in norm:
            (
                key_prefix,
                key_hash,
                pepper_version,
                tier,
                rpm_limit,
                allow_autofix,
                customer_id,
                subscription_id,
                customer_email,
                rotated_at,
            ) = params
            new_id = f"key_v2_{len(self._db['api_keys']) + 1}"
            self._db["api_keys"].append(
                {
                    "id": new_id,
                    "key_prefix": key_prefix,
                    "key_hash": key_hash,
                    "pepper_version": pepper_version,
                    "tier": tier,
                    "rpm_limit": rpm_limit,
                    "allow_autofix": allow_autofix,
                    "stripe_customer_id": customer_id,
                    "stripe_subscription_id": subscription_id,
                    "customer_email": customer_email,
                    "status": "active",
                    "rotated_at": rotated_at,
                    "grace_expires_at": None,
                    "created_at": rotated_at,
                }
            )
            self._last_result = [{"id": new_id}]
            self.rowcount = 1
            return

        if "INSERT INTO PENDING_KEY_DELIVERIES" in norm:
            session_id, customer_id, api_key_id, secret, expires_at = params
            self._db["pending_key_deliveries"].append(
                {
                    "checkout_session_id": session_id,
                    "stripe_customer_id": customer_id,
                    "api_key_id": api_key_id,
                    "one_time_secret": secret,
                    "expires_at": expires_at,
                    "claimed_at": None,
                }
            )
            self.rowcount = 1
            return

        if "UPDATE API_KEYS" in norm and "SET GRACE_EXPIRES_AT = %S" in norm:
            grace_until, key_id = params
            for row in self._db["api_keys"]:
                if row["id"] == key_id:
                    row["grace_expires_at"] = grace_until
                    self.rowcount = 1
            return

        if "UPDATE API_KEYS" in norm and "SET STATUS = 'REVOKED'" in norm:
            now_ts = params[1]
            count = 0
            for row in self._db["api_keys"]:
                grace_at = row.get("grace_expires_at")
                if (
                    row["status"] == "active"
                    and row["pepper_version"] == "v1"
                    and grace_at is not None
                    and grace_at <= now_ts
                ):
                    row["status"] = "revoked"
                    row["rotated_at"] = row.get("rotated_at") or now_ts
                    count += 1
            self.rowcount = count
            return

    def fetchone(self) -> dict[str, Any] | None:
        return self._last_result[0] if self._last_result else None

    def fetchall(self) -> list[dict[str, Any]]:
        return list(self._last_result)


class _FakeConn:
    def __init__(self, db: dict[str, Any], state: dict[str, Any]) -> None:
        self._db = db
        self._state = state

    def __enter__(self) -> "_FakeConn":
        self._state["rolled_back"] = False
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def rollback(self) -> None:
        self._state["rolled_back"] = True

    def transaction(self) -> _FakeTx:
        return _FakeTx(self._db, copy.deepcopy(self._db), self._state)

    def cursor(self, *args, **kwargs) -> _FakeCursor:
        return _FakeCursor(self._db, self._state)


@pytest.fixture
def keyring_v2() -> PepperKeyring:
    return PepperKeyring(
        active_version="v2",
        peppers={"v2": "pepper-v2", "v1": "pepper-v1"},
    )


def test_rotate_batch_refuses_when_active_version_is_v1(monkeypatch: pytest.MonkeyPatch) -> None:
    ring_v1 = PepperKeyring(active_version="v1", peppers={"v1": "pepper-v1"})
    monkeypatch.setattr(rot_mod.psycopg, "connect", lambda *a, **kw: pytest.fail("DB should not connect"))

    with pytest.raises(RuntimeError, match="still 'v1'"):
        rot_mod.rotate_batch("postgresql://fake", ring_v1, dry_run=True)


def test_rotate_batch_dry_run_rolls_back_mutations(
    monkeypatch: pytest.MonkeyPatch,
    keyring_v2: PepperKeyring,
) -> None:
    t0 = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
    db = {
        "api_keys": [
            {
                "id": "key_v1_1",
                "key_prefix": "einv_live_old_01",
                "key_hash": "hash_old_1",
                "pepper_version": "v1",
                "tier": "starter",
                "rpm_limit": 120,
                "allow_autofix": True,
                "stripe_customer_id": "cus_1",
                "stripe_subscription_id": "sub_1",
                "customer_email": "ap@example.com",
                "status": "active",
                "grace_expires_at": None,
                "created_at": t0,
            }
        ],
        "pending_key_deliveries": [],
    }
    state: dict[str, Any] = {"queries": [], "locked_ids": [], "rolled_back": False}
    monkeypatch.setattr(rot_mod.psycopg, "connect", lambda *a, **kw: _FakeConn(db, state))

    count = rot_mod.rotate_batch("postgresql://fake", keyring_v2, batch_size=10, dry_run=True)

    assert count == 1
    assert state["rolled_back"] is True
    assert len(db["api_keys"]) == 1
    assert db["api_keys"][0]["grace_expires_at"] is None
    assert db["pending_key_deliveries"] == []


def test_rotate_batch_empty_queue_returns_zero(
    monkeypatch: pytest.MonkeyPatch,
    keyring_v2: PepperKeyring,
) -> None:
    db = {"api_keys": [], "pending_key_deliveries": []}
    state: dict[str, Any] = {"queries": [], "locked_ids": [], "rolled_back": False}
    monkeypatch.setattr(rot_mod.psycopg, "connect", lambda *a, **kw: _FakeConn(db, state))

    count = rot_mod.rotate_batch("postgresql://fake", keyring_v2, batch_size=50, dry_run=False)
    assert count == 0
    assert db["pending_key_deliveries"] == []


def test_rotate_batch_apply_mints_v2_key_queues_delivery_and_sets_grace(
    monkeypatch: pytest.MonkeyPatch,
    keyring_v2: PepperKeyring,
) -> None:
    t0 = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 12, 2, 0, 0, tzinfo=timezone.utc)
    db = {
        "api_keys": [
            {
                "id": "key_v1_1",
                "key_prefix": "einv_live_old_01",
                "key_hash": "hash_old_1",
                "pepper_version": "v1",
                "tier": "growth",
                "rpm_limit": 600,
                "allow_autofix": True,
                "stripe_customer_id": "cus_1",
                "stripe_subscription_id": "sub_1",
                "customer_email": "billing@example.com",
                "status": "active",
                "grace_expires_at": None,
                "created_at": t0,
            },
            {
                "id": "key_v1_2",
                "key_prefix": "einv_live_old_02",
                "key_hash": "hash_old_2",
                "pepper_version": "v1",
                "tier": "starter",
                "rpm_limit": 120,
                "allow_autofix": True,
                "stripe_customer_id": "cus_2",
                "stripe_subscription_id": "sub_2",
                "customer_email": "ops@example.com",
                "status": "active",
                "grace_expires_at": None,
                "created_at": t1,
            },
        ],
        "pending_key_deliveries": [],
    }
    state: dict[str, Any] = {"queries": [], "locked_ids": [], "rolled_back": False}
    monkeypatch.setattr(rot_mod.psycopg, "connect", lambda *a, **kw: _FakeConn(db, state))

    rotated = rot_mod.rotate_batch(
        "postgresql://fake",
        keyring_v2,
        batch_size=1,
        grace_days=14,
        dry_run=False,
    )

    assert rotated == 1
    assert state["locked_ids"] == ["key_v1_1"]
    assert len(db["api_keys"]) == 3

    v2_rows = [r for r in db["api_keys"] if r["pepper_version"] == "v2"]
    assert len(v2_rows) == 1
    assert v2_rows[0]["stripe_customer_id"] == "cus_1"
    assert v2_rows[0]["tier"] == "growth"
    assert v2_rows[0]["rpm_limit"] == 600

    old_key_1 = next(r for r in db["api_keys"] if r["id"] == "key_v1_1")
    assert old_key_1["status"] == "active"
    assert old_key_1["grace_expires_at"] is not None

    assert len(db["pending_key_deliveries"]) == 1
    delivery = db["pending_key_deliveries"][0]
    assert delivery["stripe_customer_id"] == "cus_1"
    assert delivery["api_key_id"] == v2_rows[0]["id"]
    assert delivery["one_time_secret"].startswith("einv_live_")


def test_revoke_expired_v1_only_revokes_past_grace_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    now = datetime.now(timezone.utc)
    db = {
        "api_keys": [
            {
                "id": "expired_v1",
                "pepper_version": "v1",
                "status": "active",
                "grace_expires_at": now - timedelta(hours=1),
                "rotated_at": None,
            },
            {
                "id": "still_in_grace_v1",
                "pepper_version": "v1",
                "status": "active",
                "grace_expires_at": now + timedelta(days=5),
                "rotated_at": None,
            },
            {
                "id": "active_v2",
                "pepper_version": "v2",
                "status": "active",
                "grace_expires_at": now - timedelta(days=1),
                "rotated_at": None,
            },
        ],
        "pending_key_deliveries": [],
    }
    state: dict[str, Any] = {"queries": [], "locked_ids": [], "rolled_back": False}
    monkeypatch.setattr(rot_mod.psycopg, "connect", lambda *a, **kw: _FakeConn(db, state))

    dry_count = rot_mod.revoke_expired_v1("postgresql://fake", dry_run=True)
    assert dry_count == 1
    assert db["api_keys"][0]["status"] == "active"

    applied_count = rot_mod.revoke_expired_v1("postgresql://fake", dry_run=False)
    assert applied_count == 1

    statuses = {r["id"]: r["status"] for r in db["api_keys"]}
    assert statuses == {
        "expired_v1": "revoked",
        "still_in_grace_v1": "active",
        "active_v2": "active",
    }

    assert db["pending_key_deliveries"] == []

