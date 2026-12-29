from unittest.mock import MagicMock
import pytest

from scripts.prune_webhook_events import prune_webhook_events


def test_prune_webhook_events_dry_run(monkeypatch):
    import scripts.prune_webhook_events as prune_mod

    mock_conn = MagicMock()
    mock_cur = MagicMock()
    mock_cur.fetchone.return_value = [42]
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur
    mock_conn.__enter__.return_value = mock_conn

    monkeypatch.setattr(prune_mod.psycopg, "connect", lambda *a, **kw: mock_conn)

    count = prune_webhook_events("postgresql://fake", retention_days=90, dry_run=True)
    assert count == 42
    mock_cur.execute.assert_called_once()
    assert "COUNT(*)" in mock_cur.execute.call_args[0][0]


def test_prune_webhook_events_apply(monkeypatch):
    import scripts.prune_webhook_events as prune_mod

    mock_conn = MagicMock()
    mock_cur = MagicMock()
    # First batch returns 10, second batch returns 0 (loop terminates)
    mock_cur.fetchone.side_effect = [[10], [0]]
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur
    mock_conn.transaction.return_value.__enter__.return_value = mock_conn
    mock_conn.__enter__.return_value = mock_conn

    monkeypatch.setattr(prune_mod.psycopg, "connect", lambda *a, **kw: mock_conn)
    monkeypatch.setattr(prune_mod.time, "sleep", lambda _s: None)

    count = prune_webhook_events("postgresql://fake", retention_days=90, batch_size=500, dry_run=False)
    assert count == 10


def test_prune_webhook_events_scripts_exist():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]

    sh_script = root / "scripts" / "prune_webhook_events.sh"
    assert sh_script.exists()
    sh_content = sh_script.read_text(encoding="utf-8")
    assert "stripe_webhook_events" in sh_content
    assert "LIMIT 5000" in sh_content
    assert "sleep 0.2" in sh_content

    sql_script = root / "scripts" / "prune_webhook_events.sql"
    assert sql_script.exists()
    sql_content = sql_script.read_text(encoding="utf-8")
    assert "prune_stripe_webhook_events_batch" in sql_content

