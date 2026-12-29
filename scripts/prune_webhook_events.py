#!/usr/bin/env python3
"""Prunes and archives older stripe_webhook_events in bounded batches."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import os
import sys
import time

import psycopg


def prune_webhook_events(
    db_url: str,
    *,
    retention_days: int = 90,
    batch_size: int = 5000,
    archive: bool = True,
    dry_run: bool = True,
    max_batches: int = 200,
) -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)

    if dry_run:
        with psycopg.connect(db_url) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT COUNT(*) FROM stripe_webhook_events WHERE received_at < %s;",
                    (cutoff,),
                )
                count = cur.fetchone()[0]
                print(f"[DRY-RUN] Found {count} stripe_webhook_events older than {retention_days} days to archive/prune.")
                return count

    archive_delete_sql = """
        WITH batch AS (
            SELECT ctid
            FROM stripe_webhook_events
            WHERE received_at < %s
            LIMIT %s
        ),
        deleted AS (
            DELETE FROM stripe_webhook_events e
            USING batch b
            WHERE e.ctid = b.ctid
            RETURNING
                e.event_id,
                e.event_type,
                e.livemode,
                e.status,
                e.received_at,
                e.processed_at
        ),
        archived AS (
            INSERT INTO stripe_webhook_events_archive (
                event_id, event_type, livemode, status, received_at, processed_at
            )
            SELECT
                event_id, event_type, livemode, status, received_at, processed_at
            FROM deleted
            ON CONFLICT (event_id) DO NOTHING
            RETURNING 1
        )
        SELECT COUNT(*) FROM archived;
    """

    delete_only_sql = """
        WITH batch AS (
            SELECT ctid
            FROM stripe_webhook_events
            WHERE received_at < %s
            LIMIT %s
        ),
        deleted AS (
            DELETE FROM stripe_webhook_events e
            USING batch b
            WHERE e.ctid = b.ctid
            RETURNING 1
        )
        SELECT COUNT(*) FROM deleted;
    """

    sql = archive_delete_sql if archive else delete_only_sql
    total_pruned = 0
    iteration = 0

    with psycopg.connect(db_url) as conn:
        while iteration < max_batches:
            iteration += 1
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(sql, (cutoff, batch_size))
                    batch_count = cur.fetchone()[0]

            total_pruned += batch_count
            if batch_count == 0:
                break
            time.sleep(0.15)

    return total_pruned


def main() -> int:
    parser = argparse.ArgumentParser(description="Prune old stripe_webhook_events in bounded batches.")
    parser.add_argument("--retention-days", type=int, default=90)
    parser.add_argument("--batch-size", type=int, default=5000)
    parser.add_argument("--no-archive", action="store_true", help="Delete without archiving.")
    parser.add_argument("--apply", action="store_true", help="Commit changes (default is dry-run).")
    args = parser.parse_args()

    db_url = os.environ.get("DATABASE_URL", "")
    if not db_url:
        print("ERROR: DATABASE_URL is required", file=sys.stderr)
        return 1

    dry_run = not args.apply
    count = prune_webhook_events(
        db_url,
        retention_days=args.retention_days,
        batch_size=args.batch_size,
        archive=not args.no_archive,
        dry_run=dry_run,
    )
    print(f"{'DRY-RUN ' if dry_run else ''}total_pruned={count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
