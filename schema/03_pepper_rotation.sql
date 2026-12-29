BEGIN;

-- Enable UUID / crypto helpers if needed
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. Ensure api_keys table exists with baseline columns
CREATE TABLE IF NOT EXISTS api_keys (
    id                      BIGSERIAL PRIMARY KEY,
    key_prefix              TEXT NOT NULL,
    key_hash                TEXT NOT NULL UNIQUE,
    pepper_version          TEXT NOT NULL DEFAULT 'v1',
    tier                    TEXT NOT NULL DEFAULT 'starter' CHECK (tier IN ('starter', 'growth')),
    rpm_limit               INT NOT NULL DEFAULT 120,
    allow_autofix           BOOLEAN NOT NULL DEFAULT TRUE,
    stripe_customer_id      TEXT,
    stripe_subscription_id  TEXT,
    customer_email          TEXT,
    status                  TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'revoked')),
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    rotated_at              TIMESTAMPTZ,
    grace_expires_at        TIMESTAMPTZ,
    revoked_at              TIMESTAMPTZ
);

-- 2. Add zero-downtime pepper rotation columns if migrating existing schema
ALTER TABLE api_keys
    ADD COLUMN IF NOT EXISTS pepper_version TEXT NOT NULL DEFAULT 'v1',
    ADD COLUMN IF NOT EXISTS rotated_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS grace_expires_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now();

-- 3. Indexes for fast active version queries and customer lookups
CREATE INDEX IF NOT EXISTS idx_api_keys_customer ON api_keys (stripe_customer_id);

CREATE INDEX IF NOT EXISTS idx_api_keys_pepper_version_active
    ON api_keys (pepper_version)
    WHERE status = 'active';

CREATE INDEX IF NOT EXISTS idx_api_keys_active_v1_grace
    ON api_keys (created_at ASC)
    WHERE status = 'active' AND pepper_version = 'v1' AND grace_expires_at IS NULL;

-- 4. Pending deliveries table baseline
CREATE TABLE IF NOT EXISTS pending_key_deliveries (
    id                  BIGSERIAL PRIMARY KEY,
    checkout_session_id TEXT NOT NULL,
    stripe_customer_id  TEXT NOT NULL,
    api_key_id          BIGINT NOT NULL REFERENCES api_keys(id) ON DELETE CASCADE,
    one_time_secret     TEXT NOT NULL,
    expires_at          TIMESTAMPTZ NOT NULL,
    claimed_at          TIMESTAMPTZ,
    CONSTRAINT uq_pending_key_deliveries_checkout_session_id UNIQUE (checkout_session_id)
);

COMMIT;
