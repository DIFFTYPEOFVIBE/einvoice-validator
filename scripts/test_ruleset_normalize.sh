#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/lib/ruleset_normalize.sh
source "${SCRIPT_DIR}/lib/ruleset_normalize.sh"

command -v jq >/dev/null 2>&1 || { echo "ERROR: jq is required" >&2; exit 1; }

WORK_DIR="$(mktemp -d)"
trap 'rm -rf "$WORK_DIR"' EXIT

cat > "${WORK_DIR}/fixture_a.json" <<'EOF'
{
  "id": 9001,
  "node_id": "RS_kwDOAAA",
  "name": "Protect main",
  "enforcement": "active",
  "source_type": "Repository",
  "source": "owner/repo",
  "_links": { "self": { "href": "https://api.github.com/repos/owner/repo/rulesets/9001" } },
  "created_at": "2026-01-01T00:00:00Z",
  "updated_at": "2026-05-01T00:00:00Z",
  "bypass_actors": [
    { "actor_id": 20, "actor_type": "Integration", "bypass_mode": "always" },
    { "actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "pull_request" },
    { "actor_type": "OrganizationAdmin", "bypass_mode": "always" }
  ],
  "conditions": {
    "ref_name": {
      "include": ["refs/heads/main", "main"],
      "exclude": ["refs/heads/release", "refs/heads/hotfix"]
    }
  },
  "rules": [
    {
      "type": "required_status_checks",
      "parameters": {
        "strict_required_status_checks_policy": true,
        "required_status_checks": [
          { "context": "unit-tests", "integration_id": 100 },
          { "context": "lint", "integration_id": 100 },
          { "context": "alpha-check" }
        ]
      }
    },
    {
      "type": "pull_request",
      "parameters": {
        "required_approving_review_count": 1
      }
    }
  ]
}
EOF

cat > "${WORK_DIR}/fixture_b.json" <<'EOF'
{
  "id": 4242,
  "node_id": "RS_kwDOBBB",
  "name": "Protect main",
  "enforcement": "active",
  "source_type": "Repository",
  "source": "owner/repo",
  "_links": { "self": { "href": "https://api.github.com/repos/owner/repo/rulesets/4242" } },
  "created_at": "2026-09-01T00:00:00Z",
  "updated_at": "2026-12-28T00:00:00Z",
  "bypass_actors": [
    { "bypass_mode": "always", "actor_type": "OrganizationAdmin" },
    { "bypass_mode": "always", "actor_id": 20, "actor_type": "Integration" },
    { "bypass_mode": "pull_request", "actor_id": 5, "actor_type": "RepositoryRole" }
  ],
  "conditions": {
    "ref_name": {
      "include": ["main", "refs/heads/main", "main"],
      "exclude": ["refs/heads/hotfix", "refs/heads/release"]
    }
  },
  "rules": [
    {
      "type": "pull_request",
      "parameters": {
        "required_approving_review_count": 1
      }
    },
    {
      "type": "required_status_checks",
      "parameters": {
        "strict_required_status_checks_policy": true,
        "required_status_checks": [
          { "integration_id": 100, "context": "lint" },
          { "context": "alpha-check", "integration_id": 0 },
          { "integration_id": 100, "context": "unit-tests" }
        ]
      }
    }
  ]
}
EOF

jq -S "$RULESET_NORMALIZE_FILTER" "${WORK_DIR}/fixture_a.json" > "${WORK_DIR}/norm_a.json"
jq -S "$RULESET_NORMALIZE_FILTER" "${WORK_DIR}/fixture_b.json" > "${WORK_DIR}/norm_b.json"

# 1. Reordered fixtures with different metadata must normalize identically
if ! diff -u "${WORK_DIR}/norm_a.json" "${WORK_DIR}/norm_b.json"; then
  echo "FAIL: Normalized fixtures differed." >&2
  exit 1
fi

# 2. Verify bypass_actors order (Integration -> OrganizationAdmin -> RepositoryRole)
actor_order="$(jq -r '[.bypass_actors[] | "\(.actor_type):\(.actor_id // 0)"] | join(",")' "${WORK_DIR}/norm_a.json")"
expected_actors="Integration:20,OrganizationAdmin:0,RepositoryRole:5"
if [ "$actor_order" != "$expected_actors" ]; then
  echo "FAIL: bypass_actors order='${actor_order}', expected='${expected_actors}'" >&2
  exit 1
fi

# 3. Verify required_status_checks context order and integration_id normalization
check_order="$(jq -r '
  [
    .rules[]
    | select(.type == "required_status_checks")
    | .parameters.required_status_checks[]
    | "\(.context):\(.integration_id)"
  ] | join(",")
' "${WORK_DIR}/norm_a.json")"
expected_checks="alpha-check:0,lint:100,unit-tests:100"
if [ "$check_order" != "$expected_checks" ]; then
  echo "FAIL: status check order='${check_order}', expected='${expected_checks}'" >&2
  exit 1
fi

# 4. Verify semantic drift still fails (changed required_approving_review_count)
jq '.rules |= map(if .type == "pull_request" then .parameters.required_approving_review_count = 2 else . end)' \
  "${WORK_DIR}/fixture_b.json" \
  | jq -S "$RULESET_NORMALIZE_FILTER" > "${WORK_DIR}/norm_drifted.json"

if diff -u "${WORK_DIR}/norm_a.json" "${WORK_DIR}/norm_drifted.json" >/dev/null; then
  echo "FAIL: Expected semantic drift in required_approving_review_count to be detected." >&2
  exit 1
fi

echo "PASS: RULESET_NORMALIZE_FILTER determinism, ordering, and drift detection verified."
