#!/usr/bin/env bash
set -euo pipefail

STAGING_ENV_FILE="${STAGING_ENV_FILE:-.env.staging}"
PROD_ENV_FILE="${PROD_ENV_FILE:-.env.production}"
DRY_RUN=0
STRICT_MISSING=0

usage() {
  cat <<'EOF'
Usage: ./scripts/sync_github_envs.sh [--dry-run] [--strict] [--help]

Options:
  --dry-run   Check env files/variables and report present/missing keys without mutating GitHub.
  --strict    Exit non-zero if any required key is missing (default in --dry-run unless overridden).
  --help      Show this help message.
EOF
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --dry-run)
      DRY_RUN=1
      STRICT_MISSING=1
      ;;
    --strict)
      STRICT_MISSING=1
      ;;
    --help|-h)
      usage
      exit 0
      ;;
    *)
      echo "ERROR: Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
  shift
done

MISSING_REQUIRED=0

require_cmd() {
  command -v "$1" >/dev/null 2>&1 || {
    echo "ERROR: Missing required CLI: $1" >&2
    exit 1
  }
}

read_env_val() {
  local file="$1"
  local key="$2"
  [ -f "$file" ] || return 1
  local line
  line="$(grep -E "^${key}=" "$file" | head -n 1 || true)"
  [ -n "$line" ] || return 1
  local val="${line#*=}"
  val="${val%\"}"
  val="${val#\"}"
  val="${val%\'}"
  val="${val#\'}"
  printf '%s' "$val"
}

sync_env_var() {
  local env_name="$1"
  local name="$2"
  local value="$3"
  local required="${4:-1}"

  if [ -z "$value" ]; then
    if [ "$required" -eq 1 ]; then
      echo "  [missing] ${env_name}.${name} (required var)" >&2
      MISSING_REQUIRED=$((MISSING_REQUIRED + 1))
    else
      echo "  [skip]    ${env_name}.${name} (optional var empty)"
    fi
    return 0
  fi

  if [ "$DRY_RUN" -eq 1 ]; then
    echo "  [dry-run] ${env_name}.${name} (var) = ${value}"
    return 0
  fi

  gh variable set "$name" --env "$env_name" --body "$value"
  echo "  [var]     ${env_name}.${name} = ${value}"
}

sync_env_secret() {
  local env_name="$1"
  local name="$2"
  local value="$3"
  local required="${4:-1}"

  if [ -z "$value" ]; then
    if [ "$required" -eq 1 ]; then
      echo "  [missing] ${env_name}.${name} (required secret)" >&2
      MISSING_REQUIRED=$((MISSING_REQUIRED + 1))
    else
      echo "  [skip]    ${env_name}.${name} (optional secret empty)"
    fi
    return 0
  fi

  if [ "$DRY_RUN" -eq 1 ]; then
    echo "  [dry-run] ${env_name}.${name} (secret) = <present>"
    return 0
  fi

  printf '%s' "$value" | gh secret set "$name" --env "$env_name"
  echo "  [secret]  ${env_name}.${name} = <set>"
}

require_cmd gh

if [ "$DRY_RUN" -eq 0 ]; then
  gh auth status >/dev/null
else
  if ! gh auth status >/dev/null 2>&1; then
    echo "WARN: gh auth status failed; skipping remote list check in --dry-run." >&2
  fi
fi

echo "==> Checking/syncing GitHub 'staging' environment (dry_run=${DRY_RUN})..."
STAGING_URL_VAL="${STAGING_URL:-$(read_env_val "$STAGING_ENV_FILE" "STAGING_URL" || true)}"
STAGING_TARGET_VAL="${STAGING_DEPLOY_TARGET:-$(read_env_val "$STAGING_ENV_FILE" "STAGING_DEPLOY_TARGET" || true)}"
STAGING_DB_VAL="${STAGING_DATABASE_URL:-$(read_env_val "$STAGING_ENV_FILE" "STAGING_DATABASE_URL" || read_env_val "$STAGING_ENV_FILE" "DATABASE_URL" || true)}"
STAGING_KEY_VAL="${STAGING_API_KEY:-$(read_env_val "$STAGING_ENV_FILE" "STAGING_API_KEY" || true)}"

sync_env_var    "staging" "STAGING_URL"          "$STAGING_URL_VAL"    1
sync_env_var    "staging" "STAGING_DEPLOY_TARGET" "$STAGING_TARGET_VAL" 0
sync_env_secret "staging" "STAGING_DATABASE_URL" "$STAGING_DB_VAL"     1
sync_env_secret "staging" "STAGING_API_KEY"      "$STAGING_KEY_VAL"    0

echo ""
echo "==> Checking/syncing GitHub 'production' environment (dry_run=${DRY_RUN})..."
PROD_URL_VAL="${PROD_URL:-$(read_env_val "$PROD_ENV_FILE" "PROD_URL" || true)}"
PROD_DB_VAL="${PROD_DATABASE_URL:-$(read_env_val "$PROD_ENV_FILE" "PROD_DATABASE_URL" || read_env_val "$PROD_ENV_FILE" "DATABASE_URL" || true)}"
PROD_KEY_VAL="${PROD_API_KEY:-$(read_env_val "$PROD_ENV_FILE" "PROD_API_KEY" || true)}"
PROD_RAILWAY_VAL="${PROD_RAILWAY_TOKEN:-$(read_env_val "$PROD_ENV_FILE" "PROD_RAILWAY_TOKEN" || read_env_val "$PROD_ENV_FILE" "RAILWAY_TOKEN" || true)}"
PROD_FLY_VAL="${PROD_FLY_API_TOKEN:-$(read_env_val "$PROD_ENV_FILE" "PROD_FLY_API_TOKEN" || read_env_val "$PROD_ENV_FILE" "FLY_API_TOKEN" || true)}"
MAIN_RULESET_ID_VAL="${MAIN_RULESET_ID:-$(read_env_val "$PROD_ENV_FILE" "MAIN_RULESET_ID" || true)}"
RULESET_AUDIT_TOKEN_VAL="${RULESET_AUDIT_TOKEN:-$(read_env_val "$PROD_ENV_FILE" "RULESET_AUDIT_TOKEN" || true)}"

sync_env_var    "production" "PROD_URL"            "$PROD_URL_VAL"            1
sync_env_var    "production" "MAIN_RULESET_ID"      "$MAIN_RULESET_ID_VAL"     0
sync_env_secret "production" "PROD_DATABASE_URL"   "$PROD_DB_VAL"             1
sync_env_secret "production" "PROD_API_KEY"        "$PROD_KEY_VAL"            1
sync_env_secret "production" "PROD_RAILWAY_TOKEN"  "$PROD_RAILWAY_VAL"        0
sync_env_secret "production" "PROD_FLY_API_TOKEN"  "$PROD_FLY_VAL"            0
sync_env_secret "production" "RULESET_AUDIT_TOKEN" "$RULESET_AUDIT_TOKEN_VAL" 0

if [ "$MISSING_REQUIRED" -gt 0 ] && [ "$STRICT_MISSING" -eq 1 ]; then
  echo "" >&2
  echo "ERROR: ${MISSING_REQUIRED} required variable(s)/secret(s) are missing." >&2
  exit 1
fi

if [ "$DRY_RUN" -eq 0 ]; then
  echo ""
  echo "==> Verifying configured names (values masked by GitHub)..."
  echo "--- staging variables ---"
  gh variable list --env staging
  echo "--- staging secrets ---"
  gh secret list --env staging
  echo "--- production variables ---"
  gh variable list --env production
  echo "--- production secrets ---"
  gh secret list --env production
else
  echo ""
  echo "==> Dry run complete. No mutations performed."
fi

