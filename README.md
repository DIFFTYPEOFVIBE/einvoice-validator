# InvoiceRepair — EU E-Invoice Validator & Auto-Repair Engine

High-performance, hardened EU e-invoice validator, auto-repair engine, programmatic SEO knowledge hub, and Stripe billing service supporting **EN 16931**, **Peppol BIS 3.0**, and **XRechnung (UBL / CII)**. Live at [invoicerepair.com](https://invoicerepair.com).

## Core Capabilities

- **Validation & Auto-Repair Engine**:
  - Validates XML invoices against EN 16931, Peppol BIS 3.0, and XRechnung specifications.
  - Auto-recovers recoverable mathematical mismatches, missing totals, buyer references, and tax breakdown discrepancies (`/v1/validate`).
  - Hardened XML parsing with defense-in-depth AST guards rejecting external entity expansion (XXE), DTD loading, and network access (`resolve_entities=False`, `no_network=True`, `recover=False`).
- **Programmatic SEO Directory & Sitemap**:
  - Serves indexable rule error hubs (`/errors`, `/errors/{standard_slug}`, `/errors/{standard_slug}/{rule_code}-fix`).
  - Dynamic XML sitemap generator with priority, change frequency, and caching headers (`/sitemap.xml`).
  - Protected API, billing, and webhook routes with `PrivateRouteNoIndexMiddleware` injecting `X-Robots-Tag: noindex, nofollow` on both success and error responses.
- **Stripe Billing & Token Lifecycle**:
  - Checkout session provisioning with strict origin validation (`POST /v1/billing/checkout-session`).
  - Idempotent Stripe webhook handling (`POST /webhooks/stripe`) with deduplication log and key provisioning.
  - One-time secure key redemption (`POST /v1/billing/claim-key`) with atomic race-condition guarantees and secret burning.
  - Stripe Customer Portal session generation (`POST /v1/billing/portal-session`).
- **Zero-Downtime Keyring Rotation**:
  - `PepperKeyring` HMAC-SHA256 candidate hashing across multiple pepper versions (`API_KEY_PEPPERS`).
  - Migration script (`scripts/rotate_api_keys_v2.py`) with 14-day grace periods and background revocation of expired legacy peppers.

---

## Staging Deployment & Migration Runbook

The deployment pipeline is orchestrated via `scripts/deploy_staging.sh` with PostgreSQL advisory locking to serialize concurrent deploys:

### 0. Staging Environment Secrets & Peppers
Create a local `.env.staging` copy from the template and generate secure 64-character hexadecimal peppers:
```bash
# 1. Create a local, gitignored copy from your template
cp .env.staging.example .env.staging

# 2. Generate 64-hex peppers for API_KEY_PEPPERS (paste into .env.staging)
openssl rand -hex 32   # v2 active pepper
openssl rand -hex 32   # v1 legacy pepper (if keeping existing keys valid)
```


### 1. Make the Script Executable
```bash
chmod +x scripts/deploy_staging.sh
```

### 2. Dry-Run Verification
Verifies database connectivity, acquires advisory lock `847291045`, executes `scripts/verify_schema.sql`, and exits without modifying schema or triggering application deployment:
```bash
DRY_RUN=true DATABASE_URL="postgresql://user:pass@ep-staging.example.com:5432/staging_db" ./scripts/deploy_staging.sh
```

### 3. Deploy to Railway
Acquires advisory lock, applies migrations (`schema/03_pepper_rotation.sql`, `schema/04_webhook_idempotency.sql`), verifies post-migration schema integrity with `scripts/verify_schema.sql`, and deploys via Railway CLI:
```bash
DATABASE_URL="postgresql://user:pass@ep-staging.example.com:5432/staging_db" \
  DEPLOY_TARGET=railway \
  ./scripts/deploy_staging.sh
```

#### Railway Staging Variable Provisioning
Link your local project and bulk-set staging environment variables from `.env.staging` without triggering intermediate redeploys:
```bash
# 1. Authenticate & link to the staging environment
railway login
railway link
railway environment staging

# 2. Bulk-set variables from .env.staging (skips comments, blank lines, and empty values)
grep -Ev '^\s*(#|$)' .env.staging | grep -Ev '^[A-Za-z_][A-Za-z0-9_]*=\s*$' | while IFS='=' read -r key val; do
  railway variables --set "${key}=${val}" --skip-deploys
done

# 3. Verify keys exist (values masked/listed) and trigger a single clean deploy
railway variables
railway up --detach
```


### 4. Deploy to Fly.io
```bash
DATABASE_URL="postgresql://user:pass@ep-staging.example.com:5432/staging_db" \
  DEPLOY_TARGET=fly \
  ./scripts/deploy_staging.sh
```

#### Fly.io Staging Secret Provisioning
Import all secrets from `.env.staging` into your Fly.io staging app (`eu-einvoice-validator-staging`) in a single atomic deploy:
```bash
# 1. Authenticate
flyctl auth login

# 2. Import all populated KEY=VALUE lines from .env.staging in a single atomic deploy
grep -Ev '^\s*(#|$)' .env.staging \
  | grep -Ev '^[A-Za-z_][A-Za-z0-9_]*=\s*$' \
  | flyctl secrets import -a eu-einvoice-validator-staging

# 3. Confirm secret names (Fly only displays digests, never plaintext values)
flyctl secrets list -a eu-einvoice-validator-staging
```

### 5. GitHub Actions Environment Provisioning (`gh` CLI)
Configure the GitHub Actions `staging` and `production` environment secrets and variables.

#### Automated Sync Script (`scripts/sync_github_envs.sh`)
An automated POSIX script is provided to read `.env.staging` and `.env.production` and sync configured variables and secrets into GitHub Actions environments with validation:
```bash
chmod +x scripts/sync_github_envs.sh

# Validate locally with zero GitHub writes
./scripts/sync_github_envs.sh --dry-run

# Apply after dry-run passes
./scripts/sync_github_envs.sh
```

#### Manual / Selective Setup
```bash
# --- Staging Environment ---
# Set staging database connection secret from .env.staging
gh secret set STAGING_DATABASE_URL --env staging < <(grep '^DATABASE_URL=' .env.staging | cut -d= -f2-)

# Configure deployment target ("railway", "fly", or "none")
gh variable set STAGING_DEPLOY_TARGET --env staging --body "railway"   # or "fly"

# Configure public staging URL for automated smoke checks
gh variable set STAGING_URL --env staging --body "https://staging-invoice.example.com"

# Optional: Set staging API key and provider auth tokens
gh secret set STAGING_API_KEY --env staging < <(grep '^STAGING_API_KEY=' .env.staging | cut -d= -f2-)
# gh secret set RAILWAY_TOKEN --env staging    # if deploying to Railway
# gh secret set FLY_API_TOKEN --env staging    # if deploying to Fly.io

# --- Production Environment ---
# Set production database connection secret
gh secret set PROD_DATABASE_URL --env production < <(grep '^DATABASE_URL=' .env.production | cut -d= -f2-)

# Configure public production URL and API key
gh variable set PROD_URL --env production --body "https://invoice.example.com"
gh secret set PROD_API_KEY --env production < <(grep '^PROD_API_KEY=' .env.production | cut -d= -f2-)

# Configure main branch ruleset drift gate variable (ID from /rulesets list)
# gh variable set MAIN_RULESET_ID --env production --body "<id>"
# gh secret set RULESET_AUDIT_TOKEN --env production    # if custom token required for ruleset read

# Provider tokens for production rollouts
# gh secret set PROD_RAILWAY_TOKEN --env production
# gh secret set PROD_FLY_API_TOKEN --env production

# --- Inspect configured names (values are never returned) ---
gh secret list --env staging
gh variable list --env staging
gh secret list --env production
gh variable list --env production

# --- Inspect production environment protection rules (reviewers, timers, branch policies) ---
gh api \
  -H "Accept: application/vnd.github+json" \
  -H "X-GitHub-Api-Version: 2022-11-28" \
  "/repos/{owner}/{repo}/environments/production" \
  --jq '{
    name: .name,
    wait_timers: [.protection_rules[]? | select(.type == "wait_timer") | .wait_timer],
    prevent_self_review: [.protection_rules[]? | select(.type == "branch_policy" | not) | .prevent_self_review],
    reviewers: [
      .protection_rules[]?
      | select(.type == "required_reviewers")
      | .reviewers[]?
      | {type: .type, id: .reviewer.id, login: (.reviewer.login // .reviewer.slug // .reviewer.name)}
    ],
    deployment_branch_policy: .deployment_branch_policy
  }'

# --- Inspect deployment branch policies (allowed branch/tag patterns) ---
gh api \
  -H "Accept: application/vnd.github+json" \
  -H "X-GitHub-Api-Version: 2022-11-28" \
  "/repos/{owner}/{repo}/environments/production/deployment-branch-policies" \
  --jq '.branch_policies[] | {id, type, name}'

# --- Inspect branch protection rules on main (status checks, admin enforcement, PR reviews) ---
gh api \
  -H "Accept: application/vnd.github+json" \
  -H "X-GitHub-Api-Version: 2022-11-28" \
  "/repos/{owner}/{repo}/branches/main/protection" \
  --jq '{
    required_status_checks: .required_status_checks.contexts,
    enforce_admins: .enforce_admins.enabled,
    required_pull_request_reviews: (.required_pull_request_reviews != null)
  }'

# --- Inspect active repository ruleset rules evaluated on main ---
gh api \
  -H "Accept: application/vnd.github+json" \
  -H "X-GitHub-Api-Version: 2022-11-28" \
  "/repos/{owner}/{repo}/rules/branches/main" \
  --jq '[.[] | {ruleset_id, ruleset_source_type, ruleset_source, type, parameters}]'

# --- List all branch rulesets (including organization-level parents) ---
gh api \
  -H "Accept: application/vnd.github+json" \
  -H "X-GitHub-Api-Version: 2022-11-28" \
  "/repos/{owner}/{repo}/rulesets?includes_parents=true&targets=branch" \
  --jq '.[] | {id, name, source_type, source, enforcement}'

# --- Inspect a specific ruleset by ID (conditions, bypass actors, rule parameters) ---
RULESET_ID="<id>"
gh api \
  -H "Accept: application/vnd.github+json" \
  -H "X-GitHub-Api-Version: 2022-11-28" \
  "/repos/{owner}/{repo}/rulesets/${RULESET_ID}" \
  --jq '{
    id,
    name,
    enforcement,
    target,
    conditions: .conditions.ref_name,
    bypass_actors,
    rules: [.rules[] | {type, parameters}]
  }'

# --- Automated Export of all active rulesets protecting main to config/rulesets/*.json ---
chmod +x scripts/export_main_rulesets.sh
./scripts/export_main_rulesets.sh                # uses current gh repo or GITHUB_REPOSITORY
./scripts/export_main_rulesets.sh owner/repo     # explicit override

# --- Export single ruleset definition to config/ruleset-main.json (stripping read-only server fields) ---
mkdir -p config
RULESET_ID="<id>"

gh api \
  -H "Accept: application/vnd.github+json" \
  -H "X-GitHub-Api-Version: 2022-11-28" \
  "/repos/{owner}/{repo}/rulesets/${RULESET_ID}" \
  --jq 'del(.id, .node_id, .source_type, .source, ._links, .created_at, .updated_at)' \
  > config/ruleset-main.json

# --- Automated Ruleset Drift Check (local CLI or CI verification) ---
chmod +x scripts/check_main_rulesets.sh
./scripts/check_main_rulesets.sh                 # uses current gh repo or GITHUB_REPOSITORY
REPO="owner/repo" ./scripts/check_main_rulesets.sh # explicit repository target override

# --- Run Ruleset Governance Unit & Baseline Integrity Tests ---
chmod +x scripts/test_ruleset_slug.sh scripts/test_ruleset_normalize.sh scripts/test_ruleset_slug_collision.sh scripts/check_ruleset_baselines_normalized.sh
./scripts/test_ruleset_slug.sh
./scripts/test_ruleset_normalize.sh
./scripts/test_ruleset_slug_collision.sh
./scripts/check_ruleset_baselines_normalized.sh

# --- Detect configuration drift between local config/ruleset-main.json and live GitHub ruleset ---
RULESET_ID="<id>"

diff -u \
  <(jq -S 'del(.id, .node_id, .source_type, .source, ._links, .created_at, .updated_at)' config/ruleset-main.json) \
  <(gh api \
      -H "Accept: application/vnd.github+json" \
      -H "X-GitHub-Api-Version: 2022-11-28" \
      "/repos/{owner}/{repo}/rulesets/${RULESET_ID}" \
      --jq -S 'del(.id, .node_id, .source_type, .source, ._links, .created_at, .updated_at)')

# --- Audit active rulesets targeting main and inspect bypass actors ---
OWNER="<owner>"
REPO="<repo>"

gh api \
  -H "Accept: application/vnd.github+json" \
  -H "X-GitHub-Api-Version: 2022-11-28" \
  "/repos/${OWNER}/${REPO}/rulesets?includes_parents=true&targets=branch" \
  --jq '[.[] | select(.enforcement == "active" and .source_type == "Repository") | .id]' \
  | jq -r '.[]' \
  | while read -r ruleset_id; do
      gh api \
        -H "Accept: application/vnd.github+json" \
        -H "X-GitHub-Api-Version: 2022-11-28" \
        "/repos/${OWNER}/${REPO}/rulesets/${ruleset_id}" \
        --jq '
          select(
            ((.conditions.ref_name.include // []) | any(. == "main" or . == "refs/heads/main" or . == "~DEFAULT_BRANCH"))
            and (((.conditions.ref_name.exclude // []) | any(. == "main" or . == "refs/heads/main")) | not)
          )
          | {
              ruleset_id: .id,
              ruleset_name: .name,
              bypass_mode: .bypass_actors
            }
        '
    done | jq -s '.'

# --- Tabular report of bypass actors for active rulesets protecting main (empty if zero bypass) ---
OWNER="<owner>"
REPO="<repo>"

gh api \
  -H "Accept: application/vnd.github+json" \
  -H "X-GitHub-Api-Version: 2022-11-28" \
  "/repos/${OWNER}/${REPO}/rulesets?includes_parents=true&targets=branch" \
  --jq '[.[] | select(.enforcement == "active" and .source_type == "Repository") | .id]' \
  | jq -r '.[]' \
  | while read -r ruleset_id; do
      gh api \
        -H "Accept: application/vnd.github+json" \
        -H "X-GitHub-Api-Version: 2022-11-28" \
        "/repos/${OWNER}/${REPO}/rulesets/${ruleset_id}" \
        --jq -r '
          select(
            ((.conditions.ref_name.include // []) | any(. == "main" or . == "refs/heads/main" or . == "~DEFAULT_BRANCH"))
            and (((.conditions.ref_name.exclude // []) | any(. == "main" or . == "refs/heads/main")) | not)
          )
          | . as $r
          | ($r.bypass_actors // [])[]
          | [$r.id, $r.name, .actor_type, (.actor_id // "all"), (.bypass_mode // "always")]
          | @tsv
        '
    done | column -t -s $'\t'
```

### 6. Manual Production Rollout & Pinpoint Rollbacks (`.github/workflows/deploy-production.yml`)
Production deployments are manually triggered, gated by required `DEPLOY_PROD` confirmation, and serialized per target under `concurrency: group: deploy-production-${{ inputs.deploy_target }}`:
```bash
# 1. Standard production deployment (HEAD of main)
gh workflow run "Deploy Production" \
  -f deploy_target="railway" \
  -f confirm_production="DEPLOY_PROD" \
  -f run_migrations="true"

# 2. Pinpoint rollback or tagged release deployment (e.g., git SHA or tag)
gh workflow run "Deploy Production" \
  -f deploy_target="railway" \
  -f git_ref="v0.2.8" \
  -f confirm_production="DEPLOY_PROD" \
  -f run_migrations="false"
```
Workflow execution steps:
1. Validates `confirm_production == 'DEPLOY_PROD'`.
2. Checks out repository at `git_ref` (or `main`) with full history (`fetch-depth: 0`).
3. Logs resolved commit SHA and audits ancestor provenance against `origin/main`.
4. Verifies all live active repository branch rulesets targeting `main` match baseline files in `config/rulesets/*.json` with bidirectional drift and orphan detection.
5. Connects to `PROD_DATABASE_URL` under advisory lock `847291045` and runs migrations + `scripts/verify_schema.sql` (if `run_migrations == true`).
6. Rolls out the container image via Railway (`railway up --detach`) or Fly.io (`flyctl deploy --remote-only`).
7. Executes live post-deployment smoke suite on `${PROD_URL}` (`/health`, XXE probe, missing/invalid webhook signatures, payload validation).
8. Performs a read-only audit on `public.stripe_webhook_events` and `public.pending_key_deliveries` verifying zero `evt_smoke_%` rows leaked and no orphaned delivery records exist.
9. Writes a GitHub Step Summary displaying target, release mode (`main HEAD` or `PINNED / ROLLBACK`), resolved SHA, origin/main HEAD, ruleset drift check, and audit outcomes.




---

## Container Build & Local Run

A hardened, multi-stage, non-root `Dockerfile` is provided for production deployments:

### 1. Build Production Image
```bash
docker build -t einvoice-validator:latest .
```

### 2. Run Container Locally
```bash
docker run -d --rm \
  --name einvoice-validator \
  -p 8000:8000 \
  -e PORT=8000 \
  -e WEB_CONCURRENCY=2 \
  -e DATABASE_URL="postgresql://user:pass@host:5432/db" \
  -e API_KEY_PEPPERS="v2:live-pepper-v2,v1:legacy-pepper-v1" \
  -e API_KEY_PEPPER_ACTIVE_VERSION="v2" \
  einvoice-validator:latest
```

### 3. Container Healthcheck
The image includes an automated Docker `HEALTHCHECK` probing `GET /health` with an `X-Request-ID` header:
```bash
docker inspect --format='{{json .State.Health}}' einvoice-validator
```



### 6. Post-Deployment Verification & Telemetry
Inspect live key migration progress, pending deliveries, and webhook deduplication journal status:
```bash
psql "$DATABASE_URL" -f scripts/check_staging_status.sql
```
Queries executed:
```sql
-- 1. Check v2 keys and grace windows
SELECT pepper_version, status, COUNT(*) AS row_count,
       COUNT(grace_expires_at) AS with_grace_window
FROM public.api_keys
GROUP BY 1, 2
ORDER BY 1, 2;

-- 2. Check unclaimed one-time deliveries
SELECT COUNT(*) AS unclaimed_deliveries
FROM public.pending_key_deliveries
WHERE claimed_at IS NULL AND expires_at > NOW();

-- 3. Check recorded Stripe webhook deduplication events
SELECT COUNT(*) AS recorded_events, MAX(received_at) AS latest_event_at
FROM public.stripe_webhook_events;
```

#### Smoke Webhook Leakage Audit (`scripts/audit_smoke_leakage.sql`)
Run a read-only audit verifying that synthetic smoke probes (`evt_smoke_%`) with invalid/missing signatures were rejected prior to recording in `public.stripe_webhook_events`:
```bash
psql "$DATABASE_URL" -f scripts/audit_smoke_leakage.sql
```
Expected output: 0 rows returned for `evt_smoke_%`.


#### Orphaned Deliveries Audit (`scripts/audit_orphaned_deliveries.sql`)
Run a read-only audit detecting any delivery rows unlinked to a recorded webhook event, referencing smoke-prefixed identifiers (`evt_smoke_%`, `cs_smoke_%`), or unlinked to valid API keys:
```bash
psql "$DATABASE_URL" -f scripts/audit_orphaned_deliveries.sql
```
Expected output: `orphaned_deliveries_count = 0`.


Scalar CLI assertion (exits non-zero if orphaned deliveries exist):
```bash
psql "$STAGING_DATABASE_URL" \
  -v ON_ERROR_STOP=1 \
  -X \
  --set=default_transaction_read_only=on \
  -At -c "
    SELECT COUNT(*)
    FROM public.pending_key_deliveries d
    LEFT JOIN public.stripe_webhook_events e
      ON (d.stripe_event_id IS NOT NULL AND d.stripe_event_id = e.event_id)
      OR (d.checkout_session_id IS NOT NULL AND d.checkout_session_id = e.checkout_session_id)
    WHERE e.event_id IS NULL
       OR d.stripe_event_id LIKE 'evt_smoke_%'
       OR d.checkout_session_id LIKE 'cs_smoke_%';
  " | awk '{
    count = $0 + 0;
    printf "Orphaned pending_key_deliveries rows: %d\n", count;
    if (count != 0) exit 1;
  }'
```


#### Guarded Synthetic Probe Purge (`cleanup_smoke_webhooks.sql`)
In the event that synthetic smoke probes need to be safely purged from staging or test environments:
```bash
# Non-interactive execution (previews, validates foreign keys, caps at 25 rows, and commits):
psql "$STAGING_DATABASE_URL" -v ON_ERROR_STOP=1 -X -f cleanup_smoke_webhooks.sql

# Interactive preview/review runbook (leaves transaction open for review):
psql "$DATABASE_URL" -f scripts/purge_smoke_webhooks.sql
```

# Verify zero rows remain post-cleanup (exits non-zero if count != 0):
psql "$STAGING_DATABASE_URL" \
  -v ON_ERROR_STOP=1 \
  -X \
  --set=default_transaction_read_only=on \
  -At -c "
    SELECT COUNT(*)
    FROM public.stripe_webhook_events
    WHERE event_id LIKE 'evt_smoke_%';
  " | awk '{
    count = $0 + 0;
    printf "Remaining evt_smoke_%% rows: %d\n", count;
    if (count != 0) exit 1;
  }'

Guards enforced:
- `lock_timeout = '5s'`, `statement_timeout = '15s'`.
- Preview query displaying all matching candidate rows before delete.
- Max deletion cap (`v_max_allowed = 25`) preventing accidental mass purge.
- Foreign key reference guard: aborts if referenced by `pending_key_deliveries` or `api_keys`.


### 7. Emergency Rollback Runbook (`03_pepper_rotation.sql`)
If the application needs to be reverted to the legacy authentication pipeline:
1. Roll back the application container to the previous release.
2. Confirm zero live `v2` keys are in use using `scripts/check_staging_status.sql`.
3. Execute the non-blocking rollback script:
   ```bash
   psql "$DATABASE_URL" -f scripts/revert_03_pepper_rotation.sql
   ```
   - **Step A**: Clears `grace_expires_at` on `v1` keys so older auth code will not mark them expired.
   - **Step B**: Drops rotation-specific indexes concurrently (`idx_api_keys_pepper_version_active`, `idx_api_keys_stripe_subscription_id`).
   - **Step C**: (Optional/Destructive) Drop rotation columns only if verified safe with 0 `v2` keys.


### 8. Emergency Rollback Runbook (`04_webhook_idempotency.sql`)
If the webhook deduplication journal or unique checkout constraints need to be reverted:
1. Temporarily pause Stripe webhook retries from the Stripe Dashboard.
2. Execute the non-blocking index drop:
   ```bash
   psql "$DATABASE_URL" -f scripts/revert_04_webhook_idempotency.sql
   ```
   - **Step A**: Drops `idx_stripe_webhook_events_received_at` concurrently without locking webhook traffic.
   - **Step B**: (Optional) Remove unique constraint `uq_pending_key_deliveries_checkout_session_id`.
   - **Step C**: (Destructive) Drop table `stripe_webhook_events` only after archiving event replay histories.




---

## Testing & CI Gating

### Offline Unit Test Suite
Runs all 132 unit tests without needing external PostgreSQL or Redis services:
```bash
pytest -v -m "not integration"
```

### Live PostgreSQL Integration Suite
Targeted live PostgreSQL integration tests marked `@pytest.mark.integration`:
```bash
# Rotation & grace revocation against Postgres 16
TEST_DATABASE_URL="postgresql://postgres:postgres@127.0.0.1:5432/postgres" \
  API_KEY_PEPPERS="v2:dev-v2,v1:dev-v1" \
  API_KEY_PEPPER_ACTIVE_VERSION="v2" \
  pytest tests/test_rotate_api_keys_v2_integration.py -v

# Concurrent claim race-condition burning test
RUN_INTEGRATION_TESTS="1" \
  INTEGRATION_DATABASE_URL="postgresql://postgres:postgres@127.0.0.1:5432/postgres" \
  pytest tests/test_claim_key_integration.py -v
```

### CI Pipeline & Branch Governance
- **CI Gating Workflow**: `.github/workflows/ci.yml` runs two required status checks:
  1. `unit-tests`: Ruleset AST checks, actionlint workflow audit (`.github/actionlint.yaml`), Bandit SAST, marker checks, pepper rotation tests, and 132 unit tests.
  2. `integration-tests`: PostgreSQL 16 container, migrations, schema drift verification (`scripts/verify_schema.sql`), and rotation integration tests.
- **Ruleset Drift Gate**: `.github/workflows/ruleset-drift.yml` runs on PRs modifying rulesets/workflows to verify live active GitHub rulesets match `config/rulesets/*.json` with bidirectional drift, missing baseline, and orphan detection.
- **Ruleset Baseline**: `config/ruleset-main.json` and `config/rulesets/protect-main-ci-gates.json` guard `refs/heads/main` requiring checks `unit-tests` and `integration-tests` before merging.
- **Ruleset Sync**: `.github/workflows/sync-ruleset.yml` allows automated, idempotent synchronization of the branch ruleset.
- **Production Deployment**: `.github/workflows/deploy-production.yml` manual release workflow with rollback mode detection, ruleset drift check, advisory lock `847291045`, zero-downtime container rollout, and synthetic smoke audits.

### 5. Migration-Only Gate (No App Deploy)
```bash
DATABASE_URL="postgresql://user:pass@ep-staging.example.com:5432/staging_db" \
  DEPLOY_TARGET=none \
  ./scripts/deploy_staging.sh
```
