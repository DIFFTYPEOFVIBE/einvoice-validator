-- Enable UUID / crypto helpers if needed
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. Secure API Keys
CREATE TABLE IF NOT EXISTS api_keys (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    key_prefix              TEXT NOT NULL,                 -- e.g. 'einv_live_9f2a' (for support lookup)
    key_hash                CHAR(64) NOT NULL UNIQUE,      -- sha256 hex digest; raw key is NEVER stored
    pepper_version          TEXT NOT NULL DEFAULT 'v1',
    tier                    TEXT NOT NULL CHECK (tier IN ('starter', 'growth')),
    rpm_limit               INT NOT NULL DEFAULT 120,
    allow_autofix           BOOLEAN NOT NULL DEFAULT TRUE,
    stripe_customer_id      TEXT NOT NULL,
    stripe_subscription_id  TEXT,
    customer_email          TEXT,
    status                  TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'revoked')),
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    rotated_at              TIMESTAMPTZ,
    grace_expires_at        TIMESTAMPTZ,
    revoked_at              TIMESTAMPTZ
);

ALTER TABLE api_keys
    ADD COLUMN IF NOT EXISTS pepper_version TEXT NOT NULL DEFAULT 'v1',
    ADD COLUMN IF NOT EXISTS rotated_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS grace_expires_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now();

CREATE INDEX IF NOT EXISTS idx_api_keys_customer ON api_keys (stripe_customer_id);

CREATE INDEX IF NOT EXISTS idx_api_keys_pepper_version_active
    ON api_keys (pepper_version)
    WHERE status = 'active';

CREATE INDEX IF NOT EXISTS idx_api_keys_stripe_subscription_id
    ON api_keys (stripe_subscription_id)
    WHERE stripe_subscription_id IS NOT NULL;

-- 2. Stripe Webhook Events (Idempotency Journal)
CREATE TABLE IF NOT EXISTS stripe_webhook_events (
    event_id        TEXT PRIMARY KEY,
    event_type      TEXT NOT NULL,
    livemode        BOOLEAN NOT NULL DEFAULT FALSE,
    status          TEXT NOT NULL DEFAULT 'processed',
    received_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    processed_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE stripe_webhook_events
    ADD COLUMN IF NOT EXISTS livemode BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'processed',
    ADD COLUMN IF NOT EXISTS received_at TIMESTAMPTZ NOT NULL DEFAULT NOW();

CREATE INDEX IF NOT EXISTS idx_stripe_webhook_events_received_at
    ON stripe_webhook_events (received_at DESC);

-- 3. Pending One-Time Key Deliveries for Checkout
CREATE TABLE IF NOT EXISTS pending_key_deliveries (
    checkout_session_id TEXT PRIMARY KEY,
    stripe_customer_id  TEXT NOT NULL,
    api_key_id          UUID NOT NULL REFERENCES api_keys(id) ON DELETE CASCADE,
    one_time_secret     TEXT NOT NULL,     -- encrypt at rest or purge immediately after retrieval
    expires_at          TIMESTAMPTZ NOT NULL,
    claimed_at          TIMESTAMPTZ
);

-- Deduplicate any legacy pending_key_deliveries rows before constraining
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

-- Enforce one pending/one-time key delivery record per Checkout Session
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


-- 4. Webhook Events Archive
CREATE TABLE IF NOT EXISTS stripe_webhook_events_archive (
    event_id      TEXT PRIMARY KEY,
    event_type    TEXT NOT NULL,
    livemode      BOOLEAN NOT NULL DEFAULT FALSE,
    status        TEXT NOT NULL DEFAULT 'processed',
    received_at   TIMESTAMPTZ NOT NULL,
    processed_at  TIMESTAMPTZ NOT NULL,
    archived_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_stripe_webhook_events_archive_received_at
    ON stripe_webhook_events_archive (received_at DESC);


