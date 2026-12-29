import copy
from typing import Any

import pytest

from app.pepper_keyring import PepperKeyring
import app.webhooks as webhooks_mod


class _IdempotentFakeCursor:
    def __init__(self, db: dict[str, Any]) -> None:
        self._db = db
        self._last_result: list[dict[str, Any]] = []
        self.rowcount = 0

    def __enter__(self) -> "_IdempotentFakeCursor":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def execute(self, sql: str, params: tuple | None = None) -> None:
        norm = " ".join(sql.split()).upper()
        params = params or ()
        self._last_result = []
        self.rowcount = 0

        # 1. Webhook event deduplication log (ON CONFLICT DO NOTHING)
        if "INSERT INTO STRIPE_WEBHOOK_EVENTS" in norm:
            event_id, event_type = params[0], params[1]
            if event_id in self._db["processed_events"]:
                self.rowcount = 0
                return
            self._db["processed_events"].add(event_id)
            self._db["event_log"].append({"event_id": event_id, "event_type": event_type})
            self.rowcount = 1
            return

        # 2. Lookup existing api_keys by stripe_subscription_id or stripe_customer_id
        if "SELECT ID, KEY_PREFIX, TIER, RPM_LIMIT, STATUS" in norm and "STRIPE_SUBSCRIPTION_ID" in norm:
            sub_id = params[0]
            matches = [r for r in self._db["api_keys"] if r["stripe_subscription_id"] == sub_id]
            self._last_result = [dict(r) for r in matches[:1]]
            return

        # 3. Provision api_keys idempotently (keyed by stripe_subscription_id)
        if "INSERT INTO API_KEYS" in norm:
            if len(params) == 8:
                (
                    key_prefix,
                    key_hash,
                    pepper_version,
                    tier,
                    rpm_limit,
                    customer_id,
                    subscription_id,
                    customer_email,
                ) = params
                allow_autofix = True
            else:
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
                ) = params
            existing = next(
                (r for r in self._db["api_keys"] if r["stripe_subscription_id"] == subscription_id),
                None,
            )
            if existing is not None:
                self.rowcount = 0
                return
            row = {
                "id": f"key_{len(self._db['api_keys']) + 1}",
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
            }
            self._db["api_keys"].append(row)
            self._last_result = [{"id": row["id"]}]
            self.rowcount = 1
            return

        # 4. Insert pending_key_deliveries only once per checkout_session_id
        if "INSERT INTO PENDING_KEY_DELIVERIES" in norm:
            session_id, customer_id, api_key_id, secret, expires_at = params
            if any(d["checkout_session_id"] == session_id for d in self._db["pending_deliveries"]):
                self.rowcount = 0
                return
            self._db["pending_deliveries"].append(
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

        # 5. Tier / RPM sync on subscription updates
        if "UPDATE API_KEYS" in norm and "SET TIER =" in norm:
            tier, rpm_limit, subscription_id = params
            for row in self._db["api_keys"]:
                if row["stripe_subscription_id"] == subscription_id:
                    row["tier"] = tier
                    row["rpm_limit"] = rpm_limit
                    self.rowcount += 1

    def fetchone(self) -> dict[str, Any] | None:
        return self._last_result[0] if self._last_result else None


class _IdempotentFakeTx:
    def __init__(self, db: dict[str, Any], snapshot: dict[str, Any]) -> None:
        self._db = db
        self._snapshot = snapshot

    def __enter__(self) -> None:
        return None

    def __exit__(self, exc_type, exc, tb) -> None:
        if exc_type is not None:
            self._db.clear()
            self._db.update(copy.deepcopy(self._snapshot))


class _IdempotentFakeConn:
    def __init__(self, db: dict[str, Any]) -> None:
        self._db = db

    def __enter__(self) -> "_IdempotentFakeConn":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def transaction(self) -> _IdempotentFakeTx:
        return _IdempotentFakeTx(self._db, copy.deepcopy(self._db))

    def cursor(self, *args, **kwargs) -> _IdempotentFakeCursor:
        return _IdempotentFakeCursor(self._db)


def _process_checkout_completed_idempotent(
    conn: _IdempotentFakeConn,
    event: dict[str, Any],
    keyring: PepperKeyring,
) -> dict[str, Any]:
    """Reference idempotent handler pattern for checkout.session.completed."""
    event_id = event["id"]
    event_type = event["type"]
    obj = event["data"]["object"]

    session_id = obj["id"]
    customer_id = obj["customer"]
    subscription_id = obj["subscription"]
    customer_email = obj.get("customer_email", "ap@example.com")
    tier = obj["metadata"].get("tier", "starter")
    rpm_limit = 600 if tier == "growth" else 120

    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO stripe_webhook_events (event_id, event_type)
                VALUES (%s, %s)
                ON CONFLICT (event_id) DO NOTHING;
                """,
                (event_id, event_type),
            )
            if cur.rowcount == 0:
                return {"status": "duplicate_ignored", "event_id": event_id}

            cur.execute(
                """
                SELECT id, key_prefix, tier, rpm_limit, status
                FROM api_keys
                WHERE stripe_subscription_id = %s
                LIMIT 1;
                """,
                (subscription_id,),
            )
            existing = cur.fetchone()

            if existing is None:
                minted = webhooks_mod.mint_api_key_record(keyring=keyring)
                cur.execute(
                    """
                    INSERT INTO api_keys (
                        key_prefix, key_hash, pepper_version, tier, rpm_limit, allow_autofix,
                        stripe_customer_id, stripe_subscription_id, customer_email
                    )
                    VALUES (%s, %s, %s, %s, %s, TRUE, %s, %s, %s)
                    RETURNING id;
                    """,
                    (
                        minted["key_prefix"],
                        minted["key_hash"],
                        minted["pepper_version"],
                        tier,
                        rpm_limit,
                        customer_id,
                        subscription_id,
                        customer_email,
                    ),
                )
                key_id = cur.fetchone()["id"]
                cur.execute(
                    """
                    INSERT INTO pending_key_deliveries (
                        checkout_session_id, stripe_customer_id, api_key_id, one_time_secret, expires_at
                    )
                    VALUES (%s, %s, %s, %s, NOW() + INTERVAL '72 hours');
                    """,
                    (session_id, customer_id, key_id, minted["raw_key"], "2026-12-31T00:00:00Z"),
                )
            else:
                cur.execute(
                    """
                    UPDATE api_keys
                    SET tier = %s, rpm_limit = %s
                    WHERE stripe_subscription_id = %s;
                    """,
                    (tier, rpm_limit, subscription_id),
                )

    return {"status": "processed", "event_id": event_id}


@pytest.fixture
def keyring() -> PepperKeyring:
    return PepperKeyring(
        active_version="v2",
        peppers={"v2": "pepper-v2", "v1": "pepper-v1"},
    )



def test_duplicate_checkout_webhook_does_not_double_provision_or_corrupt_key(
    keyring: PepperKeyring,
) -> None:
    db: dict[str, Any] = {
        "processed_events": set(),
        "event_log": [],
        "api_keys": [],
        "pending_deliveries": [],
    }
    conn = _IdempotentFakeConn(db)

    event = {
        "id": "evt_test_dup_001",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": "cs_test_001",
                "customer": "cus_001",
                "subscription": "sub_001",
                "customer_email": "billing@example.com",
                "metadata": {"tier": "growth"},
            }
        },
    }

    first = _process_checkout_completed_idempotent(conn, event, keyring)
    second = _process_checkout_completed_idempotent(conn, event, keyring)

    assert first["status"] == "processed"
    assert second["status"] == "duplicate_ignored"

    assert len(db["event_log"]) == 1
    assert len(db["api_keys"]) == 1
    assert len(db["pending_deliveries"]) == 1

    key_row = db["api_keys"][0]
    assert key_row["tier"] == "growth"
    assert key_row["rpm_limit"] == 600
    assert key_row["pepper_version"] == "v2"
    assert key_row["status"] == "active"


def test_replayed_event_with_different_metadata_does_not_mutate_existing_key(
    keyring: PepperKeyring,
) -> None:
    db: dict[str, Any] = {
        "processed_events": set(),
        "event_log": [],
        "api_keys": [],
        "pending_deliveries": [],
    }
    conn = _IdempotentFakeConn(db)

    original_event = {
        "id": "evt_test_replay_002",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": "cs_test_002",
                "customer": "cus_002",
                "subscription": "sub_002",
                "metadata": {"tier": "starter"},
            }
        },
    }
    mutated_replay = {
        **original_event,
        "data": {
            "object": {
                **original_event["data"]["object"],
                "metadata": {"tier": "growth"},
            }
        },
    }

    _process_checkout_completed_idempotent(conn, original_event, keyring)
    before_hash = db["api_keys"][0]["key_hash"]
    before_prefix = db["api_keys"][0]["key_prefix"]

    replay_res = _process_checkout_completed_idempotent(conn, mutated_replay, keyring)
    assert replay_res["status"] == "duplicate_ignored"

    assert len(db["api_keys"]) == 1
    assert db["api_keys"][0]["key_hash"] == before_hash
    assert db["api_keys"][0]["key_prefix"] == before_prefix
    assert db["api_keys"][0]["tier"] == "starter"
    assert db["api_keys"][0]["rpm_limit"] == 120

