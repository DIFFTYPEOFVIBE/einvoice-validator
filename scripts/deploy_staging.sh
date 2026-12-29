#!/usr/bin/env bash
set -euo pipefail

# Staging DB migration + schema drift gate for EU e-invoicing FastAPI service.
# Requires: DATABASE_URL, psql
# Optional: DEPLOY_TARGET (railway|fly|none), DRY_RUN (true|false), LOCK_TIMEOUT_MS

DATABASE_URL="${DATABASE_URL:?DATABASE_URL is required}"
DRY_RUN="${DRY_RUN:-false}"
DEPLOY_TARGET="${DEPLOY_TARGET:-none}"
LOCK_TIMEOUT_MS="${LOCK_TIMEOUT_MS:-5000}"
STATEMENT_TIMEOUT_MS="${STATEMENT_TIMEOUT_MS:-30000}"

VERIFY_SCRIPT="${VERIFY_SCRIPT:-scripts/verify_schema.sql}"
MIGRATIONS=(
  "schema/03_pepper_rotation.sql"
  "schema/04_webhook_idempotency.sql"
)

# Advisory lock key derived from a fixed namespace so concurrent deploys serialize.
LOCK_KEY="847291045"

log() {
  printf '[%s] %s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" "$*"
}

require_cmd() {
  command -v "$1" >/dev/null 2>&1 || {
    echo "Missing required command: $1" >&2
    exit 1
  }
}

run_psql_file() {
  local file="$1"
  if [ ! -f "$file" ]; then
    echo "SQL file not found: $file" >&2
    exit 1
  fi
  psql "$DATABASE_URL" \
    -v ON_ERROR_STOP=1 \
    -v lock_timeout="${LOCK_TIMEOUT_MS}" \
    -v statement_timeout="${STATEMENT_TIMEOUT_MS}" \
    -f "$file"
}

acquire_lock() {
  log "Acquiring Postgres advisory lock (${LOCK_KEY})..."
  psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -q -c "SELECT pg_advisory_lock(${LOCK_KEY});"
}

release_lock() {
  psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -q -c "SELECT pg_advisory_unlock(${LOCK_KEY});" >/dev/null 2>&1 || true
}

require_cmd psql
trap release_lock EXIT

acquire_lock

log "Pre-migration schema check: ${VERIFY_SCRIPT}"
if run_psql_file "$VERIFY_SCRIPT"; then
  log "Pre-migration schema check passed (no drift detected)."
else
  log "Pre-migration schema check reported drift (expected on first-time provisioning; continuing to migrations)."
fi

if [ "$DRY_RUN" = "true" ]; then
  log "DRY_RUN=true: skipping migration execution and deploy."
  exit 0
fi

for migration in "${MIGRATIONS[@]}"; do
  log "Applying migration: ${migration}"
  run_psql_file "$migration"
done

log "Post-migration schema check: ${VERIFY_SCRIPT}"
run_psql_file "$VERIFY_SCRIPT"
log "Post-migration schema check passed."

case "$DEPLOY_TARGET" in
  railway)
    require_cmd railway
    log "Deploying staging service to Railway..."
    railway up --detach
    ;;
  fly)
    require_cmd flyctl
    log "Deploying staging app to Fly.io..."
    flyctl deploy --remote-only
    ;;
  none)
    log "DEPLOY_TARGET=none: database migrations verified; skipping app deploy."
    ;;
  *)
    echo "Unsupported DEPLOY_TARGET: ${DEPLOY_TARGET} (use railway|fly|none)" >&2
    exit 1
    ;;
esac

log "Staging deploy script complete."
