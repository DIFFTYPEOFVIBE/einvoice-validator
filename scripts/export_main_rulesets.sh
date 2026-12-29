#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/lib/ruleset_slug.sh
source "${SCRIPT_DIR}/lib/ruleset_slug.sh"
# shellcheck source=scripts/lib/ruleset_normalize.sh
source "${SCRIPT_DIR}/lib/ruleset_normalize.sh"

REPO="${1:-${GITHUB_REPOSITORY:-}}"
OUT_DIR="${RULESETS_DIR:-config/rulesets}"

if [ -z "$REPO" ]; then
  REPO="$(gh repo view --json nameWithOwner -q .nameWithOwner)"
fi

command -v gh >/dev/null 2>&1 || { echo "ERROR: gh CLI is required" >&2; exit 1; }
command -v jq >/dev/null 2>&1 || { echo "ERROR: jq is required" >&2; exit 1; }
gh auth status >/dev/null

mkdir -p "$OUT_DIR"
WORK_DIR="$(mktemp -d)"
trap 'rm -rf "$WORK_DIR"' EXIT

gh api --paginate \
  -H "Accept: application/vnd.github+json" \
  -H "X-GitHub-Api-Version: 2022-11-28" \
  "/repos/${REPO}/rulesets?includes_parents=true&targets=branch" \
  --jq '[.[] | select(.enforcement == "active" and .source_type == "Repository") | .id]' \
  | jq -s 'add // [] | unique | .[]' \
  | while read -r ruleset_id; do
      [ -n "$ruleset_id" ] || continue

      raw_file="${WORK_DIR}/ruleset_${ruleset_id}.json"
      gh api \
        -H "Accept: application/vnd.github+json" \
        -H "X-GitHub-Api-Version: 2022-11-28" \
        "/repos/${REPO}/rulesets/${ruleset_id}" > "$raw_file"

      targets_main="$(jq -r '
        ((.conditions.ref_name.include // []) | any(. == "main" or . == "refs/heads/main" or . == "~DEFAULT_BRANCH"))
        and (((.conditions.ref_name.exclude // []) | any(. == "main" or . == "refs/heads/main")) | not)
      ' "$raw_file")"

      [ "$targets_main" = "true" ] || continue

      name="$(jq -r '.name' "$raw_file")"
      slug="$(ruleset_slugify "$name")"
      out_file="${OUT_DIR}/${slug}.json"

      jq -S "$RULESET_NORMALIZE_FILTER" "$raw_file" > "$out_file"
      echo "$slug" >> "${WORK_DIR}/exported_slugs.txt"
      echo "Exported ${name} (id=${ruleset_id}) -> ${out_file}"
    done

if [ ! -s "${WORK_DIR}/exported_slugs.txt" ]; then
  echo "WARN: No active repository rulesets targeting main found for ${REPO}." >&2
  exit 1
fi

for existing in "${OUT_DIR}"/*.json; do
  [ -e "$existing" ] || continue
  existing_slug="$(basename "$existing" .json)"
  if ! grep -qx "$existing_slug" "${WORK_DIR}/exported_slugs.txt" 2>/dev/null; then
    echo "WARN: Orphaned baseline file ${existing} (not in active main rulesets)" >&2
  fi
done

