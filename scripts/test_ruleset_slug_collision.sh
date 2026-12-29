#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/lib/ruleset_slug.sh
source "${SCRIPT_DIR}/lib/ruleset_slug.sh"

command -v jq >/dev/null 2>&1 || { echo "ERROR: jq is required" >&2; exit 1; }

RULESETS_DIR="${RULESETS_DIR:-config/rulesets}"

failures=0
declare -A seen_slugs

for file in "${RULESETS_DIR}"/*.json; do
  [ -e "$file" ] || continue
  name="$(jq -r '.name // empty' "$file")"
  if [ -z "$name" ]; then
    echo "ERROR: Missing .name in ${file}" >&2
    failures=$((failures + 1))
    continue
  fi

  slug="$(ruleset_slugify "$name")"
  expected_filename="${slug}.json"
  actual_filename="$(basename "$file")"

  if [ "$actual_filename" != "$expected_filename" ]; then
    echo "ERROR: File name '${actual_filename}' does not match slug '${expected_filename}' (name='${name}')." >&2
    failures=$((failures + 1))
  fi

  if [ -n "${seen_slugs[$slug]:-}" ]; then
    echo "ERROR: Slug collision detected for '${slug}' between '${seen_slugs[$slug]}' and '${file}'." >&2
    failures=$((failures + 1))
  else
    seen_slugs[$slug]="$file"
    echo "PASS: Slug '${slug}' uniquely mapped to ${file}."
  fi
done

if [ "$failures" -gt 0 ]; then
  echo "ERROR: ${failures} ruleset slug collision check(s) failed." >&2
  exit 1
fi

echo "All ruleset slug collision checks passed."
