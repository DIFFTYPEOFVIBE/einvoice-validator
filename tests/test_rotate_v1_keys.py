from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock
import pytest

from app.pepper_keyring import PepperKeyring
from scripts.rotate_v1_keys import revoke_expired_v1, rotate_batch


def test_rotate_batch_refuses_when_active_version_is_v1():
    keyring_v1 = PepperKeyring(active_version="v1", peppers={"v1": "sec1"})
    with pytest.raises(RuntimeError) as exc_info:
        rotate_batch("postgresql://fake", keyring_v1)
    assert "Refusing to rotate" in str(exc_info.value)


def test_rotate_batch_dry_run_and_apply(monkeypatch):
    import scripts.rotate_v1_keys as rot_mod

    keyring = PepperKeyring(active_version="v2", peppers={"v2": "sec2", "v1": "sec1"})

    mock_v1_row = {
        "id": "key-v1-uuid",
        "key_prefix": "einv_live_v1prefix",
        "tier": "starter",
        "rpm_limit": 120,
        "allow_autofix": True,
        "stripe_customer_id": "cus_123",
        "stripe_subscription_id": "sub_123",
        "customer_email": "ops@example.com",
    }

    mock_conn = MagicMock()
    mock_conn.__enter__.return_value = mock_conn
    mock_cur = MagicMock()
    mock_cur.fetchall.return_value = [mock_v1_row]
    mock_cur.fetchone.return_value = {"id": "key-v2-uuid"}
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur
    mock_conn.transaction.return_value.__enter__.return_value = mock_conn

    monkeypatch.setattr(rot_mod.psycopg, "connect", lambda *a, **kw: mock_conn)

    # 1. Dry run
    rotated_dry = rotate_batch("postgresql://fake", keyring, dry_run=True)
    assert rotated_dry == 1
    mock_conn.rollback.assert_called_once()
    mock_conn.commit.assert_not_called()

    # 2. Apply run
    mock_conn.reset_mock()
    mock_cur.fetchall.return_value = [mock_v1_row]
    mock_conn.__enter__.return_value = mock_conn
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur
    mock_conn.transaction.return_value.__enter__.return_value = mock_conn

    rotated_apply = rotate_batch("postgresql://fake", keyring, dry_run=False)
    assert rotated_apply == 1
    mock_conn.rollback.assert_not_called()


def test_revoke_expired_v1(monkeypatch):
    import scripts.rotate_v1_keys as rot_mod

    mock_conn = MagicMock()
    mock_conn.__enter__.return_value = mock_conn
    mock_cur = MagicMock()
    mock_cur.rowcount = 3
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur
    mock_conn.transaction.return_value.__enter__.return_value = mock_conn

    monkeypatch.setattr(rot_mod.psycopg, "connect", lambda *a, **kw: mock_conn)

    # Dry run
    revoked_dry = revoke_expired_v1("postgresql://fake", dry_run=True)
    assert revoked_dry == 3
    mock_conn.rollback.assert_called_once()

    # Apply run
    mock_conn.reset_mock()
    mock_cur.rowcount = 3
    mock_conn.__enter__.return_value = mock_conn
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur
    mock_conn.transaction.return_value.__enter__.return_value = mock_conn

    revoked_apply = revoke_expired_v1("postgresql://fake", dry_run=False)
    assert revoked_apply == 3
    mock_conn.rollback.assert_not_called()
