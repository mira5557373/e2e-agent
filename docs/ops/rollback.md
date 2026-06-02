# Rollback Runbook

## Overview

Rollback procedures undo a bad deployment or configuration change. Rollback is **not** disaster recovery (which restores lost data); rollback is for reverting code/config changes when the service is still running but broken.

**Three rollback strategies:**
1. **Helm chart rollback** — revert to a previous release (container image, ConfigMap, secrets).
2. **Database schema rollback** — downgrade database schema if migration broke functionality.
3. **Feature-flag rollback** — toggle a feature off to disable a problematic feature without redeploying.

---

## Trigger Conditions

**Immediate rollback (SEV-1):**
- API returning 500s after deploy (all requests fail).
- Database queries broken after migration (timeouts, column not found).
- Data corruption detected immediately after deploy (corrupt records written).
- Service unable to start (pod crash loop).

**Rollback within 1 hour (SEV-2):**
- Feature degradation (e.g., job submission latency >30s after deploy).
- Intermittent failures (5–10% error rate introduced by deploy).
- Security issue introduced by deploy (leaked secret, overpermissioned, RBAC broken).

**Do NOT rollback for (escalate instead):**
- Bugs in deployed code that existed in previous version (regression, not new).
- Non-critical cosmetic issues (use feature flags + gradual rollout for next release).
- External service outage (not caused by our deploy).

---

## Decision Tree

```
Bad behavior detected after recent deploy
├─ All requests returning 500 or timeout
│  ├─ Pod crashing (CrashLoopBackOff)?
│  │  └─ Yes → Go to: Helm Rollback (§1)
│  ├─ Pod running but returning 500?
│  │  ├─ Check logs for obvious error (e.g., "database migration failed")
│  │  │  └─ Migration failed → Go to: Database Schema Rollback (§2)
│  │  └─ Otherwise → Go to: Helm Rollback (§1) [safer than schema rollback]
│  └─ Service up but all requests timeout?
│     └─ Likely query or connection pool broken → Go to: Database Schema Rollback (§2)
│
├─ Feature working but degraded (latency or intermittent errors)
│  ├─ Can you identify the problematic feature?
│  │  └─ Yes, and is it controlled by feature flag?
│  │     └─ Yes → Go to: Feature-Flag Rollback (§3) [faster, no redeploy]
│  │  └─ No clear feature → Go to: Helm Rollback (§1)
│
├─ Security issue introduced (leaked secret, RBAC broken)
│  ├─ Can it be fixed without redeploying code?
│  │  └─ e.g., secret was in config file → Update secret, no rollback needed
│  └─ Otherwise → Go to: Helm Rollback (§1) [and audit what leaked]
│
└─ Data corruption detected
   ├─ Was a database migration involved?
   │  └─ Yes → Go to: Database Schema Rollback (§2), then verify data is not corrupted
   └─ Was application code involved?
      └─ Go to: Helm Rollback (§1), then go to: Disaster Recovery (if needed)
```

---

## Section 1: Helm Rollback

**Objective:** Revert to the previous Helm release (container image, ConfigMap, secrets).

**Impact:** All pods restart with previous image; brief downtime (~2–5 minutes for API pods).

### Step 1. Declare incident and assess whether rollback is appropriate.
```bash
# Check if deploy is recent (within last hour)
helm history e2e-agent-service -n e2e-agent-service \
  | head -5  # Show last 5 releases

# Expected output:
# REVISION  UPDATED     STATUS     CHART  APP VERSION  DESCRIPTION
# 3         2026-06-02  deployed   ...    v1.0.5       ...
# 2         2026-06-01  superseded ...    v1.0.4       ...
# 1         2026-05-31  superseded ...    v1.0.3       ...
```

### Step 2. Verify the previous release is healthy (from history).
```bash
# Inspect previous release (revision 2)
helm get values e2e-agent-service -n e2e-agent-service --revision 2 \
  | head -20  # Show config from revision 2

# Check if revision 2 was ever stable
kubectl rollout history deployment/e2e-agent-api -n e2e-agent-service \
  | grep "image=.*v1.0.4"  # Look for the image version of revision 2
```

### Step 3. Execute rollback to previous release.

**CONFIRMATION REQUIRED:** Before proceeding, confirm with IC that rollback is appropriate.
```bash
read -p "⚠️  ROLLBACK will revert to previous release. Type YES to confirm: " confirm
if [[ "$confirm" != "YES" ]]; then echo "Rollback cancelled"; exit 1; fi
```

```bash
# Perform rollback (atomically)
helm rollback e2e-agent-service \
  -n e2e-agent-service \
  --wait \
  --timeout 5m

# Output should show: "Rollback was a success."
```

**AUDIT:** Log to #incidents: `Helm rollback initiated by @${USER} at $(date -u +%Y-%m-%dT%H:%M:%SZ). Reverting from $(helm status e2e-agent-service -n e2e-agent-service | grep CHART) to previous release.`

### Step 4. Monitor rollback progress.
```bash
# Watch pod restart
kubectl rollout status deployment/e2e-agent-api -n e2e-agent-service --timeout=5m

# Check pod status (should transition from Terminating -> Running)
kubectl get pods -n e2e-agent-service | grep e2e-agent-api

# Watch logs for startup errors
kubectl logs -f deployment/e2e-agent-api -n e2e-agent-service \
  --max-log-requests=5 \
  --all-containers=true
```

### Step 5. Verify service is healthy after rollback.
```bash
# Health check endpoint
curl http://e2e-agent-api.e2e-agent-service/health
# Expected: HTTP 200, `{"status": "healthy"}`

# Sanity check: Submit a test job
curl -X POST \
  -H "Authorization: Bearer ${PAT}" \
  http://e2e-agent-api.e2e-agent-service/jobs \
  -d '{"project_id": "test", "flow_count": 1}' \
  | jq '.status'
# Expected: "created" or "pending"

# Monitor error rate AND latency in Grafana (should both improve within 5 min)
# https://grafana.internal/d/e2e-agent-service
# Verify:
#   - error_rate drops to <1%
#   - p99_latency drops to <5 seconds
#
# If error rate is low but p99 latency is still >10s, service is degraded (not fully recovered).
# Investigate further or escalate to TL.
```

### Step 6. Investigate what went wrong in the failed release.
```bash
# Compare failed release with working previous release
helm get values e2e-agent-service -n e2e-agent-service --revision 3 \
  > /tmp/failed-values.yaml
helm get values e2e-agent-service -n e2e-agent-service --revision 2 \
  > /tmp/working-values.yaml

diff /tmp/failed-values.yaml /tmp/working-values.yaml
# Look for changed image tag, resource limits, environment variables, etc.

# Also check Helm chart changelog
git log --oneline helm/e2e-agent-service/ --since="1 day ago"
```

**Failure modes:**
- `Rollback hangs`: Pod may not be starting. Check pod logs: `kubectl logs <pod-id> -n e2e-agent-service --previous`.
- `Service still broken after rollback`: Previous release may also be broken (or database state is corrupted). Go to Disaster Recovery.
- `Rollback cannot proceed (no previous release)`: This is the first deploy; cannot rollback. Fix the code and redeploy.

---

## Section 2: Database Schema Rollback

**Objective:** Downgrade database schema if a migration introduced breaking changes.

**Prerequisite:** The migration must be reversible (see §Reversibility requirements below).

### Reversibility requirements

Before deploying a migration, verify it is reversible:

- **Add column:** Reversible. Downgrade: `DROP COLUMN IF EXISTS` (safe if column is unused).
- **Drop column:** **Not reversible** (data is deleted). Downgrade: Fails.
- **Change column type (e.g., INT → VARCHAR):** Reversible only if no data exists. Downgrade: Fails if data is cast.
- **Add NOT NULL constraint:** Reversible only if all rows satisfy the constraint. Downgrade: Changes constraint to nullable (data unchanged).
- **Drop NOT NULL constraint:** Reversible. Downgrade: Adds constraint back.
- **Rename table / column:** Reversible. Downgrade: Rename back.
- **Create index:** Reversible. Downgrade: `DROP INDEX`.

**Rule:** If a migration drops data or makes non-reversible changes, do NOT deploy it to production. Use feature flags to deprecate old columns incrementally.

### Step 1. Identify the problematic migration.
```bash
# Check migration history (Alembic)
# Connect to Postgres pod
kubectl exec -it postgres-0 -n e2e-agent-service -- \
  psql -U postgres -d e2e_agent -c "SELECT * FROM alembic_version;"

# Output shows current version (e.g., "a1b2c3d4e5f6")

# List available migrations
ls -la migrations/versions/ | tail -10
# Should show migration file names like "001_initial_schema.py", etc.

# Identify the migration to revert (usually the most recent)
```

### Step 2. Verify the migration can be downgraded (is reversible).
```bash
# Inspect the migration file
cat migrations/versions/<migration-file>.py

# Look for:
# - downgrade() function (if missing, migration is NOT reversible)
# - Data loss warnings (comments like "WARNING: This migration deletes data")
# - Non-standard SQL (custom functions may not have downgrade logic)

# If downgrade() exists and looks safe, proceed.
# If downgrade() is missing or has "raise NotImplementedError", STOP — cannot rollback.
```

### Step 3. Backup database before attempting downgrade (safety first).
```bash
# Create on-demand backup
kubectl exec -it postgres-0 -n e2e-agent-service -- \
  pg_basebackup -D /tmp/backup_before_downgrade -F tar -z

# Or: Snapshot the PVC (AWS: `aws ec2 create-snapshot`)
aws ec2 create-snapshot \
  --volume-id ${PVC_VOLUME_ID} \
  --description "pre-downgrade-snapshot-$(date +%Y-%m-%d-%H%M%S)" \
  --region ${AWS_REGION}
```

### Step 4. Stop the API to prevent new writes during downgrade.
```bash
# Pause API deployments
kubectl scale deployment/e2e-agent-api -n e2e-agent-service --replicas=0

# Verify API is stopped
kubectl get deployment e2e-agent-api -n e2e-agent-service
# Should show 0/0 ready
```

### Step 5. Execute downgrade using Alembic.

First, identify which migration to revert. Query the current migration version:
```bash
kubectl exec -it postgres-0 -n e2e-agent-service -- \
  psql -U postgres -d e2e_agent -c "SELECT * FROM alembic_version;"
# Output shows current version, e.g., "a1b2c3d4e5f6"
```

Then, downgrade one migration at a time and test after each:
```bash
# Connect to Postgres and run downgrade
# Option A: From a migration pod
kubectl run alembic-migrate \
  -n e2e-agent-service \
  --image=e2e-agent-service:${PREV_VERSION} \
  --restart=Never \
  -- alembic downgrade -1  # Downgrade one migration

# Option B: From local machine (if you have `alembic` CLI installed)
cd e2e_agent/
alembic downgrade -1  # Downgrade one migration

# Expected output:
# INFO  [alembic.runtime.migration] Running downgrade a1b2c3d4e5f6 -> 9a8b7c6d5e4f, ...
# (migration details)
# INFO  [alembic.runtime.migration] Done.

# CRITICAL: After each downgrade, verify API still broken (Step 6).
# If API now works, you've identified the culprit migration.
# If API still broken, repeat: alembic downgrade -1 (go to Step 5 again)
# Stop when API is healthy or you've reverted all migrations since last known-good version.
```

### Step 6. Verify downgrade succeeded.
```bash
# Check current migration version
kubectl exec -it postgres-0 -n e2e-agent-service -- \
  psql -U postgres -d e2e_agent -c "SELECT * FROM alembic_version;"
# Version should have changed (e.g., from a1b2c3d4e5f6 to 9a8b7c6d5e4f)

# Verify schema is intact
kubectl exec -it postgres-0 -n e2e-agent-service -- \
  psql -U postgres -d e2e_agent -c "\d jobs LIMIT 5"
# Should list columns and indexes; if error, downgrade failed

# Check data integrity
kubectl exec -it postgres-0 -n e2e-agent-service -- \
  psql -U postgres -d e2e_agent -c "SELECT COUNT(*) FROM jobs;"
# Should return a row count (data should be intact)
```

### Step 7. Restart API with previous container image (matching schema version).
```bash
# Redeploy API with previous image
kubectl set image deployment/e2e-agent-api \
  -n e2e-agent-service \
  e2e-agent-api=e2e-agent-api:v1.0.4  # Previous working image

# Wait for rollout
kubectl rollout status deployment/e2e-agent-api -n e2e-agent-service --timeout=5m

# Restart API to clear connection pools (now using old schema)
kubectl scale deployment/e2e-agent-api -n e2e-agent-service --replicas=3
```

### Step 8. Verify API is healthy with downgraded schema.
```bash
# Health check
curl http://e2e-agent-api.e2e-agent-service/health

# Sanity check: Verify old queries still work
curl -X POST \
  -H "Authorization: Bearer ${PAT}" \
  http://e2e-agent-api.e2e-agent-service/jobs \
  -d '{"project_id": "test", "flow_count": 1}'
```

**Failure modes:**
- `Downgrade fails: "no such function"`: Migration depends on a Postgres function that doesn't exist. Downgrade manually: Create the function or restore from backup.
- `Data is corrupted after downgrade`: Migration may have deleted or transformed data. Restore from backup (Step 3).
- `API still crashes after downgrade and image revert`: Schema may still be incompatible. Investigate further or go to Disaster Recovery.

---

## Section 3: Feature-Flag Rollback

**Objective:** Disable a problematic feature at runtime (no redeploy or downgrade required).

**Advantages:** Faster (5 min) than Helm rollback (10 min) or schema rollback (30 min).

### Step 1. Identify the problematic feature.
```bash
# From monitoring or customer report, isolate the feature
# Examples:
# - Job submission latency spike → suspect job-dispatch feature
# - PR creation failing → suspect github-integration feature
# - Specific endpoint returning 500 → suspect feature guarding that endpoint

# Check feature-flag service (if you have one)
# OR: Check `FEATURE_FLAGS` environment variable
kubectl get configmap e2e-agent-config -n e2e-agent-service -o jsonpath='{.data.feature_flags}'
```

### Step 2. Identify the flag name and its scope.
```bash
# Feature flags should have clear names and scopes:
# - GLOBAL: Affects all users (e.g., ENABLE_PARALLEL_JOB_DISPATCH)
# - PER_USER: Affects a specific user/project (e.g., BETA_GITHUB_INTEGRATION)
# - PER_ENDPOINT: Affects specific endpoints (e.g., ENABLE_EXPERIMENTAL_SELECTOR)

# Query current flag state
curl -H "Authorization: Bearer ${ADMIN_TOKEN}" \
  http://e2e-agent-api.e2e-agent-service/admin/feature-flags \
  | jq '.parallel_job_dispatch'
# Expected: {"name": "ENABLE_PARALLEL_JOB_DISPATCH", "enabled": true, "scope": "GLOBAL"}
```

### Step 3. Disable the flag (GLOBAL scope).
```bash
# Global flag: Affects all jobs immediately (no pod restart)
curl -X POST \
  -H "Authorization: Bearer ${ADMIN_TOKEN}" \
  http://e2e-agent-api.e2e-agent-service/admin/feature-flags/parallel_job_dispatch \
  -d '{"enabled": false}'
# Expected: HTTP 200, `{"status": "updated"}`

# Verify
curl -H "Authorization: Bearer ${ADMIN_TOKEN}" \
  http://e2e-agent-api.e2e-agent-service/admin/feature-flags/parallel_job_dispatch \
  | jq '.enabled'
# Expected: false
```

### Step 4. For PER_USER flags, disable for affected users.
```bash
# Disable for a specific user
curl -X POST \
  -H "Authorization: Bearer ${ADMIN_TOKEN}" \
  http://e2e-agent-api.e2e-agent-service/admin/feature-flags/beta_github_integration/user/${USER_ID} \
  -d '{"enabled": false}'

# Verify
curl -H "Authorization: Bearer ${ADMIN_TOKEN}" \
  http://e2e-agent-api.e2e-agent-service/admin/feature-flags/beta_github_integration/user/${USER_ID}
# Expected: `{"enabled": false}`
```

### Step 5. Monitor error rate and latency for improvement.
```bash
# Error rate should drop within 5 minutes if the flag was the problem
# Watch Grafana: https://grafana.internal/d/e2e-agent-service
# Look for: error_rate, p99_latency, feature_flag_usage

# Also check logs for feature-specific errors
kubectl logs -f deployment/e2e-agent-api -n e2e-agent-service \
  | grep -i "parallel_job_dispatch\|github_integration" \
  | head -20
```

### Step 6. Validate with manual test.
```bash
# Submit a test job; confirm it completes without the disabled feature
curl -X POST \
  -H "Authorization: Bearer ${PAT}" \
  http://e2e-agent-api.e2e-agent-service/jobs \
  -d '{"project_id": "test", "flow_count": 1}' \
  | jq '.job_id'

# Monitor job: Should complete (possibly with fallback behavior if feature was critical)
```

**Failure modes:**
- `Feature flag does not exist`: Feature may not have a flag (hard-coded). Use Helm rollback or schema rollback instead.
- `Disabling flag breaks a dependency`: Other features may depend on this feature. Investigate before disabling; document dependencies.
- `Error rate does not improve`: Flag may not be the root cause. Investigate further or perform Helm rollback.

---

## Conditional Decision: Helm Rollback vs. Schema Rollback

Use this table to decide between the two:

| Situation | Helm Rollback | Schema Rollback | Notes |
|-----------|---------------|-----------------|-------|
| Pod crash loop after deploy | ✓ (recommended) | ✗ | Pod issue, not schema issue |
| API 500s on all requests | ✓ (faster) | ? (if migration broke queries) | Try Helm first; if still broken, try schema |
| Query timeout after deploy | ? (depends) | ✓ (recommended) | Likely bad migration; schema rollback is appropriate |
| Data visible/readable but wrong | ✗ | ✓ (if migration corrupted) | Schema rollback + manual data fix |
| Feature degraded (not broken) | ✗ | ✗ | Use feature-flag rollback instead |
| New column/index causing slowness | ✗ | ✓ (drop the index/column) | Schema rollback is surgical |

**Default:** If unsure, do **Helm rollback** first (safer, faster, no data assumptions). Then investigate. If Helm doesn't fix it and you confirm the migration broke queries, do schema rollback.

---

## Worked Example: API Deployment Breaks Job Submissions

**Scenario:** 2026-06-02 15:00 UTC, deploy of v1.0.5 completes. Within 5 minutes, job submissions fail:
```
curl -X POST http://api/jobs -d '...'
HTTP 500: Internal Server Error
```

**Detection:** 15:05 UTC
- Monitoring alert: "API error rate 100% (all 500s)".
- Customer reports in Slack: "Jobs are not being created."

**Triage decision (15:06 UTC):**
- Check: Did deploy include database migration? `helm history` shows image tag changed from v1.0.4 → v1.0.5.
- Check: Did migration happen? `kubectl logs postgres-0 | grep alembic` shows migration ran.
- Check: Did migration succeed? Postgres is healthy; no `ERROR` in logs.
- Check: Pods crashing? No; pods are running and accepting requests.
- **Decision:** → Helm Rollback (code change broke the API; not a schema issue).

**Execution (15:07 UTC):**

1. Declare incident and assess rollback safety:
   ```bash
   helm history e2e-agent-service -n e2e-agent-service
   # Revision 3 (current, v1.0.5, failed)
   # Revision 2 (v1.0.4, was stable yesterday)
   # Decide to rollback from 3 → 2
   ```

2. Execute rollback:
   ```bash
   helm rollback e2e-agent-service -n e2e-agent-service --wait --timeout 5m
   # Output: Rollback was a success.
   ```

3. Monitor rollback (15:08 UTC):
   ```bash
   kubectl rollout status deployment/e2e-agent-api -n e2e-agent-service --timeout=5m
   # Pods restarting: 3 old pods terminating, 3 new (old image) starting
   ```

4. Verify health (15:12 UTC):
   ```bash
   curl http://e2e-agent-api.e2e-agent-service/health
   # HTTP 200: {"status": "healthy"}
   
   # Test job submission:
   curl -X POST http://api/jobs \
     -H "Authorization: Bearer ${PAT}" \
     -d '{"project_id": "test", "flow_count": 1}'
   # HTTP 201: {"job_id": "job_abc123", "status": "created"}
   ```

5. Monitor error rate (15:13 UTC):
   - Grafana shows error rate dropping: 100% → 50% → 10% → 1% (within 5 min).
   - **Incident is recovered.**

**Post-rollback (15:20 UTC):**
- Investigate v1.0.5 failure. Check code diff: [GitHub compare v1.0.4...v1.0.5](https://github.com/anthropics/e2e-agent/compare/v1.0.4...v1.0.5).
- Root cause found: API updated job submission endpoint signature but forgot to update request validation; requests with old format are rejected.
- Fix committed to main; new release v1.0.6 includes the fix.
- Plan: Test v1.0.6 in staging before re-deploying to prod.

---

## Frequently Asked Questions

**Q: Can I rollback the database schema without redeploying the API image?**
- A: Yes, if you run Alembic directly against Postgres. However, the API image may still expect the new schema (if it uses new columns). After schema downgrade, always redeploy the API image matching the schema version.

**Q: What if I don't know which migration broke the API?**
- A: Downgrade one migration at a time: `alembic downgrade -1`, test API, if still broken, downgrade again. Once API is healthy, you've identified the culprit.

**Q: If rollback fails, what's my next step?**
- A: Go to Disaster Recovery (disaster-recovery.md). Restore Postgres from backup and re-deploy the service from scratch.

**Q: Can I use feature flags to hide a bad migration?**
- A: Partially. If the migration added columns and the API tries to use them, the feature flag won't help (the column is still queried). Feature flags work best for hiding new endpoints or features, not schema changes.

**Q: What if I need to rollback but the previous release was also broken?**
- A: You need to rollback multiple releases: `helm rollback e2e-agent-service -n e2e-agent-service 1` (go to revision 1). Or restore from Disaster Recovery if all recent releases are broken.

---

## See also

- incident-response.md — for managing the incident during rollback
- disaster-recovery.md — if rollback fails and you need to restore from backups
- key-rotation.md — if rollback involves credential/key changes
