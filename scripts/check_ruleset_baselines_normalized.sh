#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/lib/ruleset_normalize.sh
source "${SCRIPT_DIR}/lib/ruleset_normalize.sh"

command -v jq >/dev/null 2>&1 || { echo "ERROR: jq is required" >&2; exit 1; }

RULESETS_DIR="${RULESETS_DIR:-config/rulesets}"
failures=0

for file in "${RULESETS_DIR}"/*.json; do
  [ -e "$file" ] || continue
  tmp="$(mktemp)"
  jq -S "$RULESET_NORMALIZE_FILTER" "$file" | tr -d '\r' > "$tmp"
  if ! diff -u --strip-trailing-cr "$file" "$tmp"; then
    echo "ERROR: Baseline ${file} is not normalized." >&2
    failures=$((failures + 1))
  else
    echo "OK: ${file} is normalized."
  fi
  rm -f "$tmp"
done

if [ "$failures" -gt 0 ]; then
  echo "ERROR: ${failures} baseline file(s) failed normalization check." >&2
  exit 1
fi

echo "All ruleset baselines are normalized."
