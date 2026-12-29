#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/lib/ruleset_slug.sh
source "${SCRIPT_DIR}/lib/ruleset_slug.sh"

failures=0

assert_slug() {
  local input="$1"
  local expected="$2"
  local actual
  actual="$(ruleset_slugify "$input")"

  if [ "$actual" != "$expected" ]; then
    echo "FAIL: input='${input}' -> expected='${expected}', got='${actual}'" >&2
    failures=$((failures + 1))
  else
    echo "PASS: '${input}' -> '${actual}'"
  fi
}

# Standard & casing
assert_slug "Protect main" "protect-main"
assert_slug "MAIN_RULESET" "main-ruleset"

# Leading & trailing hyphens / separators
assert_slug "---Protect main---" "protect-main"
assert_slug " - leading and trailing - " "leading-and-trailing"

# Punctuation & collapsing runs
assert_slug "Main: Branch / Protection (v2)!" "main-branch-protection-v2"
assert_slug "a...b___c---d" "a-b-c-d"
assert_slug "release/v1.0.0+build.5" "release-v1-0-0-build-5"

# Non-ASCII / symbols & empty/punctuation-only inputs
assert_slug "Café Main — Ruleset" "caf-main-ruleset"
assert_slug "---" ""
assert_slug "" ""

if [ "$failures" -gt 0 ]; then
  echo "ERROR: ${failures} ruleset_slugify test(s) failed." >&2
  exit 1
fi

echo "All ruleset_slugify tests passed."
