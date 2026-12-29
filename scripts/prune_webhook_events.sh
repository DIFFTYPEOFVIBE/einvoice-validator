#!/usr/bin/env bash
set -euo pipefail

# Batched hard-prune for stripe_webhook_events older than 90 days.
# Uses ctid-bounded CTE batches to minimize lock contention and table bloat.

if [ -z "${DATABASE_URL:-}" ]; then
  echo "ERROR: DATABASE_URL environment variable is required." >&2
  exit 1
fi

while true; do
  deleted=$(psql "$DATABASE_URL" -t -A -v ON_ERROR_STOP=1 -c "
    WITH batch AS (
      SELECT ctid
      FROM stripe_webhook_events
      WHERE received_at < NOW() - INTERVAL '90 days'
      LIMIT 5000
    ),
    del AS (
      DELETE FROM stripe_webhook_events e
      USING batch b
      WHERE e.ctid = b.ctid
      RETURNING 1
    )
    SELECT count(*) FROM del;
  ")
  echo "deleted=$deleted"
  [ "$deleted" -eq 0 ] && break
  sleep 0.2
done
