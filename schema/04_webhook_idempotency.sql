BEGIN;

-- 1. Webhook event deduplication log
CREATE TABLE IF NOT EXISTS stripe_webhook_events (
    event_id      TEXT PRIMARY KEY,
    event_type    TEXT NOT NULL,
    livemode      BOOLEAN NOT NULL DEFAULT FALSE,
    status        TEXT NOT NULL DEFAULT 'processed',
    received_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    processed_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE stripe_webhook_events
    ADD COLUMN IF NOT EXISTS livemode BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'processed',
    ADD COLUMN IF NOT EXISTS received_at TIMESTAMPTZ NOT NULL DEFAULT NOW();

CREATE INDEX IF NOT EXISTS idx_stripe_webhook_events_received_at
    ON stripe_webhook_events (received_at DESC);

-- 2. Deduplicate any legacy pending_key_deliveries rows before constraining
WITH ranked_deliveries AS (
    SELECT
        ctid,
        ROW_NUMBER() OVER (
            PARTITION BY checkout_session_id
            ORDER BY claimed_at NULLS LAST, expires_at DESC, ctid ASC
        ) AS rn
    FROM pending_key_deliveries
    WHERE checkout_session_id IS NOT NULL
)
DELETE FROM pending_key_deliveries p
USING ranked_deliveries r
WHERE p.ctid = r.ctid
  AND r.rn > 1;

-- 3. Enforce one pending/one-time key delivery record per Checkout Session
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'uq_pending_key_deliveries_checkout_session_id'
          AND conrelid = 'pending_key_deliveries'::regclass
    ) THEN
        ALTER TABLE pending_key_deliveries
            ADD CONSTRAINT uq_pending_key_deliveries_checkout_session_id
            UNIQUE (checkout_session_id);
    END IF;
END
$$;

-- 4. Support idempotent subscription-key lookups during webhook replays
CREATE INDEX IF NOT EXISTS idx_api_keys_stripe_subscription_id
    ON api_keys (stripe_subscription_id)
    WHERE stripe_subscription_id IS NOT NULL;

COMMIT;
