BEGIN;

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

COMMIT;
