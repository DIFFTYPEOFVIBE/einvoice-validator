#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/lib/ruleset_slug.sh
source "${SCRIPT_DIR}/lib/ruleset_slug.sh"
# shellcheck source=scripts/lib/ruleset_normalize.sh
source "${SCRIPT_DIR}/lib/ruleset_normalize.sh"

REPO="${REPO:-${GITHUB_REPOSITORY:-}}"
RULESETS_DIR="${RULESETS_DIR:-config/rulesets}"

if [ -z "$REPO" ]; then
  REPO="$(gh repo view --json nameWithOwner -q .nameWithOwner)"
fi

command -v gh >/dev/null 2>&1 || { echo "ERROR: gh CLI is required" >&2; exit 1; }
command -v jq >/dev/null 2>&1 || { echo "ERROR: jq is required" >&2; exit 1; }

if [ ! -d "${RULESETS_DIR}" ]; then
  echo "ERROR: Baseline ruleset directory '${RULESETS_DIR}' is missing." >&2
  exit 1
fi

FILTER="${FILTER:-$RULESET_NORMALIZE_FILTER}"

WORK_DIR="$(mktemp -d)"
trap 'rm -rf "$WORK_DIR"' EXIT

# 1. Fetch active repository branch rulesets targeting main
gh api --paginate \
  -H "Accept: application/vnd.github+json" \
  -H "X-GitHub-Api-Version: 2022-11-28" \
  "/repos/${REPO}/rulesets?includes_parents=true&targets=branch" \
  --jq '[.[] | select(.enforcement == "active" and .source_type == "Repository") | .id]' \
  | jq -s 'add // [] | unique | .[]' \
  | while read -r ruleset_id; do
      [ -n "$ruleset_id" ] || continue

      live_raw="${WORK_DIR}/live_${ruleset_id}.json"
      gh api \
        -H "Accept: application/vnd.github+json" \
        -H "X-GitHub-Api-Version: 2022-11-28" \
        "/repos/${REPO}/rulesets/${ruleset_id}" > "$live_raw"

      targets_main="$(jq -r '
        ((.conditions.ref_name.include // []) | any(. == "main" or . == "refs/heads/main" or . == "~DEFAULT_BRANCH"))
        and (((.conditions.ref_name.exclude // []) | any(. == "main" or . == "refs/heads/main")) | not)
      ' "$live_raw")"

      [ "$targets_main" = "true" ] || continue

      ruleset_name="$(jq -r '.name' "$live_raw")"
      slug="$(ruleset_slugify "$ruleset_name")"
      expected_file="${RULESETS_DIR}/${slug}.json"

      echo "$ruleset_id" >> "${WORK_DIR}/matched_ids.txt"
      echo "$slug" >> "${WORK_DIR}/matched_slugs.txt"

      if [ ! -f "$expected_file" ]; then
        echo "ERROR: Missing baseline for active ruleset '${ruleset_name}' (id=${ruleset_id}); expected ${expected_file}." >&2
        echo "$slug" >> "${WORK_DIR}/drifted_slugs.txt"
        touch "${WORK_DIR}/failed"
        continue
      fi

      jq -S "$FILTER" "$expected_file" > "${WORK_DIR}/expected_${slug}.json"
      jq -S "$FILTER" "$live_raw" > "${WORK_DIR}/live_${slug}.json"

      if ! diff -u "${WORK_DIR}/expected_${slug}.json" "${WORK_DIR}/live_${slug}.json"; then
        echo "ERROR: Drift detected for ruleset '${ruleset_name}' (id=${ruleset_id}) vs ${expected_file}." >&2
        echo "$slug" >> "${WORK_DIR}/drifted_slugs.txt"
        touch "${WORK_DIR}/failed"
      else
        echo "OK: '${ruleset_name}' (id=${ruleset_id}) matches ${expected_file}."
      fi
    done

# 2. Fail if zero active repo rulesets targeted main
if [ ! -s "${WORK_DIR}/matched_ids.txt" ]; then
  echo "ERROR: No active repository rulesets targeting main were found." >&2
  exit 1
fi

# 3. Detect orphaned baseline files and include them in drifted_slugs
for baseline in "${RULESETS_DIR}"/*.json; do
  [ -e "$baseline" ] || continue
  base_slug="$(basename "$baseline" .json)"
  if ! grep -qx "$base_slug" "${WORK_DIR}/matched_slugs.txt" 2>/dev/null; then
    echo "ERROR: Orphaned baseline file ${baseline} does not match any active main ruleset." >&2
    echo "$base_slug" >> "${WORK_DIR}/drifted_slugs.txt"
    touch "${WORK_DIR}/failed"
  fi
done

VERIFIED_COUNT="$(wc -l < "${WORK_DIR}/matched_ids.txt" | tr -d ' ')"
VERIFIED_SLUGS="$(sort -u "${WORK_DIR}/matched_slugs.txt" | paste -sd ', ' -)"
DRIFTED_SLUGS=""
if [ -s "${WORK_DIR}/drifted_slugs.txt" ]; then
  DRIFTED_SLUGS="$(sort -u "${WORK_DIR}/drifted_slugs.txt" | paste -sd ', ' -)"
fi

if [ -n "${GITHUB_OUTPUT:-}" ]; then
  echo "verified_count=${VERIFIED_COUNT}" >> "$GITHUB_OUTPUT"
  {
    echo "verified_slugs<<EOF"
    echo "${VERIFIED_SLUGS}"
    echo "EOF"
    echo "drifted_slugs<<EOF"
    echo "${DRIFTED_SLUGS}"
    echo "EOF"
  } >> "$GITHUB_OUTPUT"
fi

echo "Verified rulesets (${VERIFIED_COUNT}): ${VERIFIED_SLUGS:-none}"
if [ -n "$DRIFTED_SLUGS" ]; then
  echo "Drifted/missing/orphaned slugs: ${DRIFTED_SLUGS}" >&2
fi

if [ -f "${WORK_DIR}/failed" ]; then
  exit 1
fi
