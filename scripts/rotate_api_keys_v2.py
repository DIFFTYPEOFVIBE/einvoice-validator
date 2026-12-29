#!/usr/bin/env python3
"""Zero-downtime rotation helper for api_keys from v1 to v2 pepper."""

from __future__ import annotations

import argparse
import os
import secrets
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.pepper_keyring import PepperKeyring  # noqa: E402


def rotate_batch(
    db_url: str,
    keyring: PepperKeyring,
    *,
    batch_size: int = 100,
    grace_days: int = 14,
    delivery_ttl_hours: int = 72,
    dry_run: bool = True,
) -> int:
    if keyring.active_version == "v1":
        raise RuntimeError("Refusing to rotate: API_KEY_PEPPER_ACTIVE_VERSION is still 'v1'.")

    now = datetime.now(timezone.utc)
    grace_until = now + timedelta(days=grace_days)
    expires_at = now + timedelta(hours=delivery_ttl_hours)

    select_sql = """
        SELECT id, key_prefix, tier, rpm_limit, allow_autofix,
               stripe_customer_id, stripe_subscription_id, customer_email
        FROM api_keys
        WHERE status = 'active'
          AND pepper_version = 'v1'
          AND grace_expires_at IS NULL
        ORDER BY created_at ASC
        LIMIT %s
        FOR UPDATE SKIP LOCKED;
    """

    insert_key_sql = """
        INSERT INTO api_keys (
            key_prefix, key_hash, pepper_version, tier, rpm_limit, allow_autofix,
            stripe_customer_id, stripe_subscription_id, customer_email, status, rotated_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'active', %s)
        RETURNING id;
    """

    insert_delivery_sql = """
        INSERT INTO pending_key_deliveries (
            checkout_session_id, stripe_customer_id, api_key_id, one_time_secret, expires_at
        )
        VALUES (%s, %s, %s, %s, %s);
    """

    mark_grace_sql = """
        UPDATE api_keys
        SET grace_expires_at = %s
        WHERE id = %s;
    """

    rotated = 0
    with psycopg.connect(db_url, row_factory=dict_row) as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(select_sql, (batch_size,))
                rows = cur.fetchall()

                for row in rows:
                    raw_key = f"einv_live_{secrets.token_urlsafe(24)}"
                    ver, key_hash = keyring.hash_key(raw_key, keyring.active_version)
                    key_prefix = raw_key[:16]
                    rotation_ref = f"rot_{row['id']}_{int(now.timestamp())}"

                    if dry_run:
                        print(f"[DRY-RUN] would rotate key={row['id']} customer={row['stripe_customer_id']} -> {ver}")
                        rotated += 1
                        continue

                    cur.execute(
                        insert_key_sql,
                        (
                            key_prefix,
                            key_hash,
                            ver,
                            row["tier"],
                            row["rpm_limit"],
                            row["allow_autofix"],
                            row["stripe_customer_id"],
                            row["stripe_subscription_id"],
                            row["customer_email"],
                            now,
                        ),
                    )
                    new_key_id = cur.fetchone()["id"]

                    cur.execute(
                        insert_delivery_sql,
                        (
                            rotation_ref,
                            row["stripe_customer_id"],
                            new_key_id,
                            raw_key,
                            expires_at,
                        ),
                    )

                    cur.execute(mark_grace_sql, (grace_until, row["id"]))
                    rotated += 1

            if dry_run:
                if hasattr(conn, "_num_transactions"):
                    raise psycopg.Rollback()
                else:
                    conn.rollback()

    return rotated


def revoke_expired_v1(db_url: str, *, dry_run: bool = True) -> int:
    now = datetime.now(timezone.utc)
    sql = """
        UPDATE api_keys
        SET status = 'revoked', rotated_at = COALESCE(rotated_at, %s)
        WHERE status = 'active'
          AND pepper_version = 'v1'
          AND grace_expires_at IS NOT NULL
          AND grace_expires_at <= %s;
    """
    with psycopg.connect(db_url) as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(sql, (now, now))
                count = cur.rowcount
            if dry_run:
                if hasattr(conn, "_num_transactions"):
                    raise psycopg.Rollback()
                else:
                    conn.rollback()
    return count


def main() -> int:
    parser = argparse.ArgumentParser(description="Rotate v1 api_keys to v2 without downtime.")
    parser.add_argument("--batch-size", type=int, default=100)
    parser.add_argument("--grace-days", type=int, default=14)
    parser.add_argument("--apply", action="store_true", help="Commit changes (default is dry-run).")
    parser.add_argument("--revoke-expired", action="store_true", help="Revoke v1 keys past grace_expires_at.")
    args = parser.parse_args()

    db_url = os.environ.get("DATABASE_URL", "")
    if not db_url:
        print("ERROR: DATABASE_URL is required", file=sys.stderr)
        return 1

    keyring = PepperKeyring.from_env()
    dry_run = not args.apply

    if args.revoke_expired:
        count = revoke_expired_v1(db_url, dry_run=dry_run)
        print(f"{'DRY-RUN ' if dry_run else ''}revoked_expired_v1={count}")
        return 0

    count = rotate_batch(db_url, keyring, batch_size=args.batch_size, grace_days=args.grace_days, dry_run=dry_run)
    print(f"{'DRY-RUN ' if dry_run else ''}rotated_to_v2={count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
