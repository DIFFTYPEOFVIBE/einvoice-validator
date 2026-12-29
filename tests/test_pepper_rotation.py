import pytest

import app.auth as auth_mod
from app.pepper_keyring import PepperKeyring
import app.webhooks as webhooks_mod


class _FakeCursor:
    def __init__(self, state: dict, fetch_one_row: dict | None = None) -> None:
        self._state = state
        self._fetch_one_row = fetch_one_row
        self.rowcount = 0

    def __enter__(self) -> "_FakeCursor":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def execute(self, sql: str, params=None) -> None:
        normalized = " ".join(sql.split()).upper()
        self._state["queries"].append((normalized, params))

        if "SELECT ID, KEY_PREFIX" in normalized:
            hashes = params[0] if params else []
            matched = next(
                (r for r in self._state["rows"] if r["key_hash"] in hashes and r["status"] == "active"),
                None,
            )
            self._fetch_one_row = dict(matched) if matched else None

        elif "UPDATE API_KEYS" in normalized and "KEY_HASH = ANY(%S)" in normalized:
            hashes = params[0] if params else []
            count = 0
            for row in self._state["rows"]:
                if row["key_hash"] in hashes and row["status"] != "revoked":
                    row["status"] = "revoked"
                    count += 1
            self.rowcount = count

        elif "UPDATE API_KEYS" in normalized and "STRIPE_CUSTOMER_ID = %S" in normalized:
            customer_id = params[0] if params else None
            count = 0
            for row in self._state["rows"]:
                if row.get("stripe_customer_id") == customer_id and row["status"] != "revoked":
                    row["status"] = "revoked"
                    count += 1
            self.rowcount = count

    def fetchone(self):
        return self._fetch_one_row


class _FakeConn:
    def __init__(self, state: dict) -> None:
        self._state = state

    def __enter__(self) -> "_FakeConn":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def cursor(self, *args, **kwargs) -> _FakeCursor:
        return _FakeCursor(self._state)


@pytest.fixture
def keyring() -> PepperKeyring:
    return PepperKeyring(
        active_version="v2",
        peppers={
            "v2": "pepper-secret-v2",
            "v1": "pepper-secret-v1",
        },
    )


def test_keyring_from_env_parses_versions_and_legacy_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("API_KEY_PEPPERS", "v2:secret_two,v1:secret_one")
    monkeypatch.setenv("API_KEY_PEPPER_ACTIVE_VERSION", "v2")
    ring = PepperKeyring.from_env()
    assert ring.active_version == "v2"
    assert set(ring.peppers.keys()) == {"v1", "v2"}

    monkeypatch.delenv("API_KEY_PEPPERS", raising=False)
    monkeypatch.delenv("API_KEY_PEPPER_ACTIVE_VERSION", raising=False)
    monkeypatch.setenv("API_KEY_PEPPER", "legacy_secret")
    legacy_ring = PepperKeyring.from_env()
    assert legacy_ring.active_version == "v1"
    assert legacy_ring.peppers == {"v1": "legacy_secret"}


def test_hashes_differ_across_versions_and_order_active_first(keyring: PepperKeyring) -> None:
    raw_key = "einv_live_sample_token_123"
    ver_v1, hash_v1 = keyring.hash_key(raw_key, "v1")
    ver_v2, hash_v2 = keyring.hash_key(raw_key, "v2")

    assert (ver_v1, ver_v2) == ("v1", "v2")
    assert hash_v1 != hash_v2

    candidates = keyring.candidate_hashes(raw_key)
    assert candidates == [("v2", hash_v2), ("v1", hash_v1)]


def test_mint_api_key_record_uses_active_pepper(keyring: PepperKeyring) -> None:
    record = webhooks_mod.mint_api_key_record(keyring=keyring)
    assert record["pepper_version"] == "v2"
    assert record["key_prefix"] == record["raw_key"][:16]

    _, expected_hash = keyring.hash_key(record["raw_key"], "v2")
    assert record["key_hash"] == expected_hash


def test_auth_lookup_matches_v1_and_v2_and_flags_repepper(
    monkeypatch: pytest.MonkeyPatch,
    keyring: PepperKeyring,
) -> None:
    key_v1 = "einv_live_old_customer_key"
    key_v2 = "einv_live_new_customer_key"

    state = {
        "queries": [],
        "rows": [
            {
                "id": "k-1",
                "key_prefix": key_v1[:16],
                "key_hash": keyring.hash_key(key_v1, "v1")[1],
                "pepper_version": "v1",
                "tier": "starter",
                "rpm_limit": 120,
                "allow_autofix": True,
                "stripe_customer_id": "cus_old",
                "status": "active",
            },
            {
                "id": "k-2",
                "key_prefix": key_v2[:16],
                "key_hash": keyring.hash_key(key_v2, "v2")[1],
                "pepper_version": "v2",
                "tier": "growth",
                "rpm_limit": 600,
                "allow_autofix": True,
                "stripe_customer_id": "cus_new",
                "status": "active",
            },
        ],
    }

    monkeypatch.setattr(auth_mod.psycopg, "connect", lambda *a, **kw: _FakeConn(state))

    hit_v1 = auth_mod.lookup_active_api_key("postgresql://fake", key_v1, keyring=keyring)
    assert hit_v1 is not None
    assert hit_v1["id"] == "k-1"
    assert hit_v1["needs_repepper"] is True

    hit_v2 = auth_mod.lookup_active_api_key("postgresql://fake", key_v2, keyring=keyring)
    assert hit_v2 is not None
    assert hit_v2["id"] == "k-2"
    assert hit_v2["needs_repepper"] is False


def test_webhook_revocation_matches_both_v1_and_v2_hashes(keyring: PepperKeyring) -> None:
    raw_key = "einv_live_shared_secret"
    unrelated_key = "einv_live_keep_me_active"

    state = {
        "queries": [],
        "rows": [
            {
                "id": "k-v1",
                "key_hash": keyring.hash_key(raw_key, "v1")[1],
                "pepper_version": "v1",
                "stripe_customer_id": "cus_1",
                "status": "active",
            },
            {
                "id": "k-v2",
                "key_hash": keyring.hash_key(raw_key, "v2")[1],
                "pepper_version": "v2",
                "stripe_customer_id": "cus_1",
                "status": "active",
            },
            {
                "id": "k-other",
                "key_hash": keyring.hash_key(unrelated_key, "v2")[1],
                "pepper_version": "v2",
                "stripe_customer_id": "cus_2",
                "status": "active",
            },
        ],
    }

    conn = _FakeConn(state)
    revoked_count = webhooks_mod.revoke_keys_by_raw_or_customer(
        conn,
        raw_key=raw_key,
        keyring=keyring,
    )

    assert revoked_count == 2
    statuses = {r["id"]: r["status"] for r in state["rows"]}
    assert statuses == {
        "k-v1": "revoked",
        "k-v2": "revoked",
        "k-other": "active",
    }

