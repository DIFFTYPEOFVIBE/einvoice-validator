import pytest
from app.keyring import PepperKeyring


def test_pepper_keyring_versioned_from_env(monkeypatch):
    monkeypatch.setenv("API_KEY_PEPPERS", "v2:pepper_two,v1:pepper_one")
    monkeypatch.setenv("API_KEY_PEPPER_ACTIVE_VERSION", "v2")

    ring = PepperKeyring.from_env()
    assert ring.active_version == "v2"
    assert ring.peppers == {"v2": "pepper_two", "v1": "pepper_one"}

    ver, digest = ring.hash_key("sk_live_test_123")
    assert ver == "v2"
    assert len(digest) == 64

    # Specific version hash
    ver1, digest1 = ring.hash_key("sk_live_test_123", version="v1")
    assert ver1 == "v1"
    assert digest1 != digest

    # Candidate hashes (active first, then v1)
    candidates = ring.candidate_hashes("sk_live_test_123")
    assert len(candidates) == 2
    assert candidates[0] == ("v2", digest)
    assert candidates[1] == ("v1", digest1)


def test_pepper_keyring_legacy_fallback(monkeypatch):
    monkeypatch.delenv("API_KEY_PEPPERS", raising=False)
    monkeypatch.setenv("API_KEY_PEPPER", "legacy_single_pepper")

    ring = PepperKeyring.from_env()
    assert ring.active_version == "v1"
    assert ring.peppers == {"v1": "legacy_single_pepper"}


def test_pepper_keyring_missing_raises_runtime_error(monkeypatch):
    monkeypatch.delenv("API_KEY_PEPPERS", raising=False)
    monkeypatch.delenv("API_KEY_PEPPER", raising=False)

    with pytest.raises(RuntimeError) as exc_info:
        PepperKeyring.from_env()
    assert "No API key pepper configured" in str(exc_info.value)



def test_lookup_active_api_key_needs_repepper(monkeypatch):
    from unittest.mock import MagicMock
    import app.pepper_keyring as pk_mod
    from app.pepper_keyring import lookup_active_api_key

    ring = PepperKeyring(active_version="v2", peppers={"v2": "sec2", "v1": "sec1"})

    mock_row_v1 = {
        "id": "key-id-1",
        "key_prefix": "einv_live_test",
        "key_hash": ring.hash_key("test_key", "v1")[1],
        "pepper_version": "v1",
        "tier": "starter",
        "rpm_limit": 120,
        "allow_autofix": True,
        "stripe_customer_id": "cus_123",
        "status": "active",
    }

    mock_conn = MagicMock()
    mock_cur = MagicMock()
    mock_cur.fetchone.return_value = dict(mock_row_v1)
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur
    mock_conn.__enter__.return_value = mock_conn

    monkeypatch.setattr(pk_mod.psycopg, "connect", lambda *args, **kwargs: mock_conn)

    res = lookup_active_api_key("postgresql://dummy", "test_key", keyring=ring)
    assert res is not None
    assert res["id"] == "key-id-1"
    assert res["needs_repepper"] is True  # v1 != v2

    # When row is already on active pepper
    mock_cur.fetchone.return_value = dict(mock_row_v1, pepper_version="v2")
    res2 = lookup_active_api_key("postgresql://dummy", "test_key", keyring=ring)
    assert res2 is not None
    assert res2["needs_repepper"] is False  # v2 == v2



def test_mint_api_key_record():
    from app.pepper_keyring import mint_api_key_record

    ring = PepperKeyring(active_version="v3", peppers={"v3": "sec3", "v2": "sec2"})
    rec = mint_api_key_record(keyring=ring)

    assert rec["raw_key"].startswith("einv_live_")
    assert rec["key_prefix"] == rec["raw_key"][:16]
    assert rec["pepper_version"] == "v3"
    assert len(rec["key_hash"]) == 64
    assert rec["key_hash"] == ring.hash_key(rec["raw_key"])[1]


def test_revoke_keys_by_raw_or_customer():
    from unittest.mock import MagicMock
    from app.pepper_keyring import revoke_keys_by_raw_or_customer

    ring = PepperKeyring(active_version="v2", peppers={"v2": "sec2", "v1": "sec1"})

    mock_conn = MagicMock()
    mock_cur = MagicMock()
    mock_cur.rowcount = 1
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur

    # 1. Revoke by customer ID
    count1 = revoke_keys_by_raw_or_customer(mock_conn, stripe_customer_id="cus_abc", keyring=ring)
    assert count1 == 1

    # 2. Revoke by raw key
    count2 = revoke_keys_by_raw_or_customer(mock_conn, raw_key="einv_live_test_raw_key", keyring=ring)
    assert count2 == 1
