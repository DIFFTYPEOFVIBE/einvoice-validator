#!/usr/bin/env bash
set -euo pipefail

# Shared ruleset slugification and normalization helpers

ruleset_slugify() {
  local raw_name="${1:-}"
  printf '%s' "$raw_name" \
    | tr '[:upper:]' '[:lower:]' \
    | sed -E 's/[^a-z0-9]+/-/g; s/^-+//; s/-+$//'
}

# shellcheck disable=SC2034
RULESET_NORMALIZE_FILTER='
  del(.id, .node_id, .source_type, .source, ._links, .created_at, .updated_at)
  | .bypass_actors = (
      (.bypass_actors // [])
      | sort_by(
          (.actor_type // ""),
          (.actor_id // 0),
          (.bypass_mode // "")
        )
    )
  | if .conditions?.ref_name? then
      .conditions.ref_name.include = ((.conditions.ref_name.include // []) | unique | sort)
      | .conditions.ref_name.exclude = ((.conditions.ref_name.exclude // []) | unique | sort)
    else . end
  | .rules = (
      (.rules // [])
      | map(
          if .type == "required_status_checks" and (.parameters?.required_status_checks? != null) then
            .parameters.required_status_checks = (
              .parameters.required_status_checks
              | map(
                  .context = (.context // "")
                  | .integration_id = (.integration_id // 0)
                )
              | sort_by(.context, .integration_id)
            )
          else . end
        )
      | sort_by(.type, (.parameters? | tojson))
    )
'

# shellcheck disable=SC2034
RULESET_JQ_FILTER="$RULESET_NORMALIZE_FILTER"


