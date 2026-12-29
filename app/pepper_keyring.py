import hashlib
import hmac
import os
from dataclasses import dataclass
import secrets
from typing import Any

import psycopg
from psycopg.rows import dict_row


@dataclass(frozen=True)
class PepperKeyring:
    active_version: str
    peppers: dict[str, str]  # version -> secret pepper

    @classmethod
    def from_env(cls) -> "PepperKeyring":
        """
        Reads versioned peppers from API_KEY_PEPPERS="v2:new_secret,v1:old_secret"
        and API_KEY_PEPPER_ACTIVE_VERSION="v2". Falls back to legacy API_KEY_PEPPER
        as "v1" for backward compatibility.
        """
        raw_ring = os.environ.get("API_KEY_PEPPERS", "").strip()
        peppers: dict[str, str] = {}

        if raw_ring:
            for entry in raw_ring.split(","):
                entry = entry.strip()
                if not entry or ":" not in entry:
                    continue
                version, secret = entry.split(":", 1)
                version = version.strip()
                secret = secret.strip()
                if version and secret:
                    peppers[version] = secret

        if not peppers:
            legacy = os.environ.get("API_KEY_PEPPER", "").strip()
            if legacy:
                peppers["v1"] = legacy

        if not peppers:
            raise RuntimeError("No API key pepper configured (set API_KEY_PEPPERS or API_KEY_PEPPER).")

        active = os.environ.get("API_KEY_PEPPER_ACTIVE_VERSION", "").strip()
        if active not in peppers:
            active = next(iter(peppers.keys()))

        return cls(active_version=active, peppers=peppers)

    def hash_key(self, raw_key: str, version: str | None = None) -> tuple[str, str]:
        ver = version or self.active_version
        secret = self.peppers[ver]
        digest = hmac.new(
            secret.encode("utf-8"),
            raw_key.strip().encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        return ver, digest

    def candidate_hashes(self, raw_key: str) -> list[tuple[str, str]]:
        """Active pepper first, then previous peppers in rotation order."""
        ordered_versions = [self.active_version] + [
            v for v in self.peppers.keys() if v != self.active_version
        ]
        return [self.hash_key(raw_key, ver) for ver in ordered_versions]


def lookup_active_api_key(db_url: str, raw_key: str, keyring: PepperKeyring | None = None) -> dict | None:
    ring = keyring or PepperKeyring.from_env()
    candidates = ring.candidate_hashes(raw_key)
    candidate_hashes = [h for _, h in candidates]

    sql = """
        SELECT id, key_prefix, key_hash, pepper_version, tier, rpm_limit,
               allow_autofix, stripe_customer_id, status
        FROM api_keys
        WHERE key_hash = ANY(%s)
          AND status = 'active'
        LIMIT 1;
    """
    with psycopg.connect(db_url, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (candidate_hashes,))
            row = cur.fetchone()
            if not row:
                return None

            row["needs_repepper"] = row.get("pepper_version") != ring.active_version
            return row


def mint_api_key_record(keyring: PepperKeyring | None = None) -> dict[str, str]:
    ring = keyring or PepperKeyring.from_env()
    raw_key = f"einv_live_{secrets.token_urlsafe(24)}"
    pepper_version, key_hash = ring.hash_key(raw_key)
    return {
        "raw_key": raw_key,
        "key_prefix": raw_key[:16],
        "key_hash": key_hash,
        "pepper_version": pepper_version,
    }


def revoke_keys_by_raw_or_customer(
    conn: Any,
    *,
    stripe_customer_id: str | None = None,
    raw_key: str | None = None,
    keyring: PepperKeyring | None = None,
) -> int:
    ring = keyring or PepperKeyring.from_env()
    updated = 0

    with conn.cursor() as cur:
        if stripe_customer_id:
            cur.execute(
                """
                UPDATE api_keys
                SET status = 'revoked', updated_at = NOW()
                WHERE stripe_customer_id = %s AND status != 'revoked';
                """,
                (stripe_customer_id,),
            )
            updated += cur.rowcount

        if raw_key:
            hashes = [h for _, h in ring.candidate_hashes(raw_key)]
            cur.execute(
                """
                UPDATE api_keys
                SET status = 'revoked', updated_at = NOW()
                WHERE key_hash = ANY(%s) AND status != 'revoked';
                """,
                (hashes,),
            )
            updated += cur.rowcount

    return updated

