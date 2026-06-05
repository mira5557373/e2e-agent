# Incident Response Runbook

## Overview

This runbook provides structured response procedures for e2e_agent service incidents. Use severity classification to triage, escalate, and communicate; follow the decision tree to route to appropriate recovery runbooks.

## Trigger Conditions

| Level | Name | Error Rate | P99 Latency | Customer Impact | SLO | Page On-Call |
|-------|------|------------|-------------|-----------------|-----|--------------|
| **SEV-1** | Critical | >10% OR p99 >30s | OR service down | All users impacted, no workaround | 15 min to triage | YES, immediately |
| **SEV-2** | High | 5–10% OR p99 15–30s | Specific feature degraded | Some users affected, workaround exists | 1 hour to mitigation | YES, within 15 min |
| **SEV-3** | Medium | 1–5% OR p99 5–15s | Intermittent errors | Minority of users, most unaffected | 4 hours to mitigation | No; next business day standup |
| **SEV-4** | Low | <1% AND p99 <5s | Single user or cosmetic | No production impact | No SLO | No; backlog |

**Thresholds are measured over 5-minute rolling windows** using Prometheus metrics (see §Monitoring Integration).

## Monitoring Integration

**PREREQUISITE:** Prometheus scrape targets and Grafana dashboards must be configured (see setup guide in README.md). If dashboards do not exist, manually query metrics via curl or integrate with observability vendor.

### Key dashboards and metrics

- **Service health dashboard:** `https://grafana.internal/d/e2e-agent-service` (Prometheus targets: `e2e_agent_service:8080/metrics`)
  - `http_request_duration_seconds_bucket{le="+Inf"}` → p99 latency
  - `http_requests_total{status=~"5.."}` → error rate
  - `sandbox_pool_utilization` → warm pool capacity
  
- **Database dashboard:** `https://grafana.internal/d/postgres-monitoring`
  - `pg_stat_statements` for slow query detection
  - `pg_database_size_bytes` for disk usage (alert at >95%)
  
- **Object store dashboard:** `https://grafana.internal/d/s3-monitoring`
  - S3 request latency and error counts
  
- **Log aggregation:** `https://loki.internal/explore` (Loki instance)
  - Query: `{job="e2e_agent_service"} | json | level="ERROR"`

### Example alert payloads

**Alert: API Error Rate High** (Prometheus AlertManager)
```json
{
  "status": "firing",
  "alerts": [{
    "status": "firing",
    "labels": {
      "alertname": "APIErrorRateHigh",
      "severity": "critical",
      "job": "e2e_agent_service"
    },
    "annotations": {
      "summary": "Error rate 12% (threshold: 10%)",
      "dashboard": "https://grafana.internal/d/e2e-agent-service"
    }
  }]
}
```

**Alert: Postgres Disk Space** (Prometheus AlertManager)
```json
{
  "status": "firing",
  "alerts": [{
    "status": "firing",
    "labels": {
      "alertname": "PGDiskSpaceHigh",
      "severity": "warning",
      "instance": "postgres.prod.internal:5432"
    },
    "annotations": {
      "summary": "Disk usage 96% (~950 GB of 1 TB)"
    }
  }]
}
```

## Decision Tree

```
Incident reported
├─ Service not responding (no HTTP responses, timeout) → SEV-1
│  └─ Go to: Disaster Recovery (§DR)
│
├─ Error rate >10% or p99 >30s → SEV-1
│  ├─ Check API error logs: loki.internal/explore
│  │  └─ "5xx errors" (server error) → Go to: API Crash (§1.1)
│  │  └─ "4xx errors" spike (client errors) → Go to: Client Error (§1.2)
│  └─ If logs empty → Likely networking → Go to: Network/Load Balancer (§1.3)
│
├─ Error rate 5–10% → SEV-2
│  ├─ Specific endpoint failing? 
│  │  └─ Job dispatch failing → Go to: Job Queue (§2.1)
│  │  └─ PR creation failing → Go to: GitHub API (§2.2)
│  │  └─ Project list slow → Go to: Postgres (§2.3)
│  └─ Intermittent errors → Go to: Flaky Endpoint (§2.4)
│
├─ P99 latency 15–30s → SEV-2
│  ├─ Check: Is Postgres slow? (`pg_stat_statements` in Grafana)
│  │  └─ Slow query detected → Go to: Postgres (§2.3)
│  ├─ Check: Sandbox pool full?
│  │  └─ Sandbox utilization >90% → Go to: Sandbox Pool (§2.5)
│  └─ Otherwise → Check S3 / network hops
│
└─ Single-user error or cosmetic → SEV-3/4 (backlog)
```

## Detailed Procedure

### SEV-1: API Crash

**Trigger:** Server returning 500/502/503; p99 latency >30s; multiple error types in logs.

**Step 1. Declare incident start time (ISO 8601 UTC).**
- Record: `INCIDENT_START = 2026-06-02T15:47:00Z`
- Notify on-call incident commander (IC) via Slack `#oncall`; IC assigns roles (see §Roles & Handoff).

**Step 2. Check Kubernetes pod status.**
```bash
kubectl get pods -n e2e-agent-service
kubectl logs -n e2e-agent-service deployment/e2e-agent-api -f --timestamps=true
```
- If pods are crashing (CrashLoopBackOff, OOMKilled), go to Step 3a.
- If pods are running but returning 500, go to Step 3b.

**Step 3a. Pod is crashing — check resource limits.**
- Run: `kubectl describe pod -n e2e-agent-service <pod-name>`
- If `OOMKilled`: Postgres memory leak or runaway query.
  - Action: Scale Postgres memory temporarily (Helm: `postgres.resources.memory.requests=8Gi` → `12Gi`).
  - Verify: `kubectl rollout status sts/postgres -n e2e-agent-service`.
  - If still crashing → Go to Disaster Recovery (Postgres restore).
- If `CrashLoopBackOff` with exit code 1: Check logs for startup error (e.g., DB connection timeout).
  - Action: Verify Postgres is healthy: `kubectl port-forward svc/postgres 5432 &` and `psql -U postgres -h localhost -c "SELECT 1;"`.
  - If DB unreachable → Go to Disaster Recovery.
- If exit code 137 (SIGKILL): Pod evicted due to node resource pressure.
  - Action: Check node status: `kubectl get nodes` and `kubectl top nodes`.
  - If multiple nodes at >90% CPU/memory: Scale cluster up (increase `kubelets` count in Terraform or cloud provider).

**Step 3b. Pods running but returning 500 — analyze error logs.**
- Run: `kubectl logs -n e2e-agent-service deployment/e2e-agent-api --since=5m | grep "ERROR\|traceback"`
- Common patterns:
  - `"Database connection timeout"` → Postgres connectivity issue.
    - Action: Check Postgres pod status (Step 3a) and network policies (Check step 4).
  - `"S3 access denied"` → AWS credential rotation or bucket policy changed.
    - Action: Verify S3 IAM role has `s3:GetObject`, `s3:PutObject`, `s3:ListBucket` on `${S3_BUCKET}`.
    - Re-run IAM sync: `terraform apply -target='aws_iam_role_policy.e2e_agent_s3' -auto-approve`.
  - `"Sandbox failed to launch"` → Firecracker or Docker daemon unhealthy.
    - Action: SSH into node; `systemctl status firecracker` or `docker ps -a | grep e2e_agent_sandbox`.
    - If daemon dead: `systemctl restart docker` (may cause temporary job drops).
  - `"Timeout waiting for Claude API"` → Anthropic API rate limit or outage.
    - Action: Check https://status.anthropic.com. If healthy, check local rate-limiting: `curl -H "Authorization: Bearer $ANTHROPIC_API_KEY" https://api.anthropic.com/v1/messages -w "%{http_code}\n"`.

**Step 4. If logs don't pinpoint the issue, check network / load balancer.**
- Verify ingress is routing to healthy backends:
  ```bash
  kubectl get svc e2e-agent-api -n e2e-agent-service
  kubectl get endpoints e2e-agent-api -n e2e-agent-service
  ```
- If endpoint list is empty: Service selector may have drifted.
  - Action: `kubectl patch svc e2e-agent-api -p '{"spec":{"selector":{"app":"e2e-agent-api"}}}'`.
- Check load balancer health checks: AWS ELB → Target Groups → check "Unhealthy targets" count.
  - If all targets unhealthy: Health check may be too strict.
  - Action: Increase timeout in Terraform: `health_check.timeout_seconds = 10` (was 5) and re-apply.

**Step 5. If pod logs are clean but customers report 500s — possible layer-7 issue (CDN/proxy).**
- Check WAF rules (AWS WAF → Web ACLs → "e2e-agent-api"):
  - Any rule blocking legitimate traffic? (False positive rate >0.1%?)
  - Action: Temporarily disable suspect rule and monitor error rate drop.
- Check Cloudflare or CDN cache status (headers: `cf-cache-status: HIT|MISS|BYPASS`).
  - If cache stale, purge: Cloudflare dashboard → Caching → Purge Cache (select "Purge everything").

**Step 6. Verify recovery: Error rate should drop below 5% within 5 minutes.**
- Monitor: https://grafana.internal/d/e2e-agent-service (set dashboard to 5-min window).
- If error rate still >5%: Escalate to on-call engineering lead (Step 7).

**Step 7. Auto-recovery failed — execute rollback.**
- If the incident is traced to a recent deployment:
  - **CONFIRMATION REQUIRED:** Verify with IC and TL before proceeding with rollback.
    ```bash
    read -p "Are you sure you want to ROLLBACK the deployment? Type YES to continue: " confirm
    if [[ "$confirm" != "YES" ]]; then echo "Rollback cancelled"; exit 1; fi
    ```
  - **AUDIT:** Log to #incidents: `Rollback initiated by @${USER} at $(date -u +%Y-%m-%dT%H:%M:%SZ). Reverting from $(helm status e2e-agent-service -n e2e-agent-service | grep 'APP VERSION') to previous release.`
  - Run: `helm rollback e2e-agent-service -n e2e-agent-service --wait --timeout 5m`
  - Verify: `helm status e2e-agent-service -n e2e-agent-service` should show `STATUS: deployed`.
  - Monitor error rate post-rollback (5 min).
- If rollback succeeds: Go to Communication (§Communication). Root-cause analysis begins post-incident.
- If rollback fails (pods still crashing): Go to Disaster Recovery (Postgres restore or S3 recovery).

### SEV-2: Postgres Disk Full (95%+)

**Trigger:** Alert "PGDiskSpaceHigh"; disk usage >95%; `pg_database_size_bytes > 950 GB`.

**Step 1. Declare incident.**
- Record: `INCIDENT_START = <now>`.
- Page on-call DBA (or engineer if no DBA on rotation).

**Step 2. Check current disk usage and WAL size.**
```bash
# Connect to Postgres pod
kubectl port-forward svc/postgres 5432 -n e2e-agent-service &
psql -U postgres -h localhost -c "SELECT datname, pg_size_pretty(pg_database_size(datname)) FROM pg_database ORDER BY pg_database_size(datname) DESC;"
psql -U postgres -h localhost -c "SELECT pg_size_pretty(SUM(size)) FROM pg_wal_file_size();" # or: ls -lh /var/lib/postgresql/data/pg_wal/ | tail -20
```

**Step 3. Auto-recovery: Clean old WAL files (PITR window may shrink).**
- WAL files older than 7 days can be safely deleted (retention window is 7 days).
  - Run: `psql -U postgres -h localhost -c "SELECT pg_wal_keep_size();"` (returns bytes of WAL we must keep).
  - Action: Delete WAL files beyond the keep window.
    ```bash
    # Inside Postgres pod or via psql
    psql -U postgres -h localhost -c "SELECT pg_current_wal_lsn();" # Note the current LSN
    # Manually delete WAL files in /var/lib/postgresql/data/pg_wal/ that are older than pg_wal_keep_size threshold
    ```
  - Or: Run `VACUUM FULL;` on large tables to reclaim space (will lock tables for 10–60 min).

**Step 4. If disk still >98%, escalate: Perform emergency backup + expansion.**
- Take immediate backup (Step 5 in disaster-recovery.md): `pg_basebackup -D /tmp/backup_emergency -F tar -z`.
- Expand Postgres PVC: Change Helm value `postgres.storage.size: 1Gi` → `2Gi` and re-apply.
  - Note: This may require statefulset restart; coordinate with IC.
- Resume normal VACUUM and monitoring after expansion.

**Step 5. Verify recovery.**
- Disk should drop below 90% within 10 minutes.
- If still >95%: Go to Disaster Recovery (consider restore from snapshot to fresh node).

### Roles & Responsibilities

| Role | Assigned By | Duties | Duration |
|------|-------------|--------|----------|
| **Incident Commander (IC)** | On-call manager | Triage severity, declare start/end, escalate, authorize rollback, communicate status | Until handed off or incident closed |
| **Technical Lead (TL)** | IC | Execute runbook steps, collect diagnostics, recommend fixes | For technical work |
| **Communications Lead (COMMS)** | IC | Update status page, notify stakeholders, send updates every 15 min (SEV-1) or 60 min (SEV-2) | Until incident closed |
| **Scribe (optional for SEV-1)** | IC | Record timeline, decisions, and actions in shared doc (for post-mortem) | For SEV-1 incidents |

## Shift Handoff Procedure

**When to hand off:** Typically at 2-hour mark (per on-call SLA) or when incident duration exceeds IC's shift, OR when management arrives to assume command.

**What to transfer:**
1. **Current status:** Last error rate, p99 latency, actions taken so far (link to Scribe doc).
2. **Next steps:** Which runbook section IC should execute next (e.g., "resume Postgres recovery steps 6–8").
3. **Stakeholder comms:** Last status sent to `#incidents` and `#engineering-leadership`; next update due at <time>.
4. **Decision authority:** Who can authorize rollback / resource scaling (usually the incoming IC has same authority).

**How to update status page during transition:**
- Slack `#incidents`: `IC handoff: @incoming-ic now leading response. Previous IC summary: [1-line status]. ETA to resolution: [time].`
- Status page (statuspage.io): Edit incident → "Investigating" → "We are transitioning incident command. Resolution remains on track. Next update: <time>."`

**Escalation decision at handoff:**
- Did the first IC identify a root cause?
  - Yes → Proceed with fix (Helm rollback, Postgres restore, etc.) under new IC.
  - No → Has incident been running >2 hours? If yes, escalate to VP Engineering and consider external help (Anthropic support, managed database vendor, etc.).

## Communication Template

### Audience & Cadence

- **Internal team** (`#incidents` Slack channel): Every incident (all severities).
- **Stakeholders** (`#engineering-leadership`): SEV-1 and SEV-2 only.
- **Customers** (status page + email): SEV-1 only, and only after confirming customer impact is real.
- **Update frequency:**
  - SEV-1: Every 15 minutes (or sooner if significant change).
  - SEV-2: Every 60 minutes.
  - SEV-3: Once (incident declared) + once (resolved).

### Initial notification (sent by COMMS)

**For SEV-1:**
```
🚨 INCIDENT DECLARED: SEV-1 (Critical)
Severity: API returning 500s, error rate 12%, affecting all users
Start time: 2026-06-02T15:47:00Z
Impact: Job submissions failing, no workaround
Incident Commander: @alice
Updates every 15 minutes in this thread.
Dashboard: https://grafana.internal/d/e2e-agent-service
```

**For SEV-2:**
```
⚠️ INCIDENT DECLARED: SEV-2 (High)
Severity: Postgres disk 96%, job dispatch latency 25s
Start time: 2026-06-02T14:30:00Z
Impact: Feature degradation, ~30% of jobs queuing
Incident Commander: @bob
Updates every 60 minutes in this thread.
```

### Status update (every 15 min for SEV-1; 60 min for SEV-2)

```
[15:52 UTC] Status: INVESTIGATING (5 min in)
Last action: Checked Postgres pod health; confirmed healthy, disk >95%
Current error rate: 11% (no improvement yet)
Next: Executing WAL cleanup (Step 3 in incident-response.md)
ETA to resolution: 45 minutes
```

```
[16:07 UTC] Status: IN PROGRESS (20 min in)
Last action: WAL cleanup freed 150 GB; disk now 85%
Current error rate: 2% (recovering!)
Next: Monitor for 10 min to confirm stable
ETA to resolution: 30 minutes
```

```
[16:15 UTC] Status: RECOVERY CONFIRMED
Error rate: 0.5% (recovered)
Customer impact ended: ~2026-06-02T16:07:00Z
Root cause: Postgres WAL not archived to S3 due to IAM permission rotation (separate incident)
Next: Incident command and post-mortem to begin at 17:00 UTC.
```

### Closure (sent by IC)

```
INCIDENT CLOSED: SEV-2
Duration: 48 minutes (15:47 → 16:35 UTC)
Root cause: S3 bucket ACL reverted by Terraform during deploy; WAL archiving broke.
Impact summary: 28 jobs queued, 4 timed out; customers retried and succeeded.
Post-mortem: https://docs.internal/incident-2026-06-02-postgres-wal
Follow-up items: [link to Jira epic]
```

## Post-Mortem Template

**Objective:** Understand what happened, why, and prevent recurrence — not to blame individuals.

### 1. Timeline (blameless, chronological)

```
15:47:00 UTC — Monitoring alert: "PGDiskSpaceHigh 96%"
15:47:15 UTC — On-call DBA paged via PagerDuty
15:48:30 UTC — IC @alice declared SEV-2 incident
15:50:00 UTC — TL connected to Postgres pod; confirmed 950 GB of 1 TB used
15:52:00 UTC — WAL archiving to S3 not running for ~6 hours (backlog grew to 150 GB)
15:55:00 UTC — Checked Postgres IAM role; S3 permissions were revoked
16:01:00 UTC — Root cause identified: Terraform deploy 12 hours prior rolled back IAM policy edit
16:07:00 UTC — Fixed Terraform state; re-applied IAM policy; WAL archiving resumed
16:15:00 UTC — Disk usage dropped to 85%; error rate normalized; incident recovered
```

### 2. Contributing factors (5 Whys)

**Question:** Why was WAL archiving broken for 6 hours without alerting?

- Why 1: S3 IAM permissions were revoked.
  - Root: Terraform deploy rolled back a partial merge.
- Why 2: The rollback was unplanned.
  - Root: Merge-conflict resolution was manual and incomplete.
- Why 3: No pre-deploy dry-run checked for IAM drift.
  - Root: CI/CD pipeline does not include `terraform plan` for IAM policies.
- Why 4: No monitoring alert exists for "S3 archiving stalled >1 hour."
  - Root: Monitoring config only alerts on disk space, not archiving health.

**Action items:**
1. Add Prometheus alert: `pg_archive_status_failed_count > 0 for 60m` → page on-call.
2. Add pre-deploy `terraform plan` output to PR; require review of IAM changes.
3. Review on-call runbook: add "check Postgres WAL archiving status" to Step 2 of this runbook.

### 3. What went well

- Fast detection (Prometheus alert within 1 min of disk reaching 95%).
- Clear triage decision tree led TL to root cause in 10 min.
- Rollback was straightforward (Terraform re-apply).

### 4. What did not go well

- No secondary alert for "WAL archiving stalled"; disk alert was the only signal.
- Post-mortem should happen within 24 hours; schedule it during the incident (not days later).
- On-call runbook did not include "check WAL archiving health" — TL had to reverse-engineer it.

### 5. Preventive measures (before next incident)

- **Immediate (within 1 week):**
  - Add WAL archiving health check to this runbook Step 2.
  - Merge Prometheus alert config for archive stall.
  
- **Short-term (within 1 month):**
  - Add `terraform plan` review to CI/CD for prod deployments.
  - Schedule quarterly DR drills (restore from WAL archive backup).

---

## Worked Example: SEV-2 Postgres Disk Incident

**Scenario:** "Postgres Disk 95% — Detection to Resolution"

**Start: 2026-06-02T15:47:00Z**

**15:47:00** — Prometheus alert fires: "PGDiskSpaceHigh" (disk 96%).
- Grafana shows: `pg_database_size_bytes = 950 GB` (of 1 TB limit).
- Page on-call DBA @carol.

**15:47:30** — Carol acknowledges alert. Slack: `🚨 Starting incident response. Checking Postgres health.`

**15:50:00** — Carol kubectl port-forwards to Postgres and runs:
```bash
psql -U postgres -h localhost -c "SELECT datname, pg_size_pretty(pg_database_size(datname)) FROM pg_database ORDER BY pg_database_size DESC LIMIT 5;"
```
Output:
```
         datname          │ pg_size_pretty 
───────────────────────┼────────────────
 e2e_agent_service    │ 920 GB         
 postgres             │ 8 MB           
 template1            │ 8 MB           
```

**15:52:00** — Carol checks WAL backlog:
```bash
ls -lh /var/lib/postgresql/data/pg_wal/ | wc -l  # ~40 files
du -sh /var/lib/postgresql/data/pg_wal/           # 150 GB
```
WAL files are not being archived to S3. Last successful archive was 6 hours ago (08:00 UTC).

**15:54:00** — Carol checks S3 archiving logs:
```bash
kubectl logs -n e2e-agent-service deployment/postgres-wal-archiver -f --since=6h | grep "ERROR"
```
Output: `ERROR: S3 put_object failed: AccessDenied (Code: AccessDenied)`

**15:55:00** — Root cause identified: S3 bucket IAM policy is denying `e2e-agent-service` role.
- Carol checks Terraform state: "IAM policy for S3 was reverted in a merge conflict 12 hours ago."

**15:57:00** — Carol fixes Terraform:
```bash
git log --oneline -5  # Find the merge commit
git show <commit-hash>  # Review the IAM policy changes
# Edit terraform/iam.tf to restore the policy
terraform plan -out=/tmp/tfplan
# Output shows: "aws_iam_role_policy.e2e_agent_s3 will be updated"
terraform apply /tmp/tfplan
# IAM policy applied; S3 permissions restored
```

**16:01:00** — Carol manually triggers WAL archiving:
```bash
# Restart postgres-wal-archiver pod
kubectl rollout restart deployment/postgres-wal-archiver -n e2e-agent-service
# Check logs: "Successfully archived 150 GB of WAL to S3"
```

**16:07:00** — Monitoring confirms recovery:
- Disk usage: 950 GB → 920 GB (WAL deleted after successful archive) → 820 GB (after VACUUM).
- Disk percentage: 96% → 82%.
- pg_wal directory: 150 GB → 0 GB (archived files auto-removed).

**16:15:00** — Incident declared RESOLVED.
- Status page updated: "Issue resolved; all systems nominal."
- Carol sends closure message to `#incidents`: "SEV-2 closed. Root cause: Terraform IAM policy rollback. WAL archiving restored. Post-mortem: link-to-doc."

**Post-mortem scheduled for 2026-06-03T10:00 UTC** (next business day).
- Action items: Add WAL archiving health check to monitoring (new Prometheus alert), update runbook, improve Terraform merge-conflict handling.

---

## Frequently Asked Questions

**Q: What if the incident command role needs to hand off during a still-ongoing SEV-1?**
- A: Follow the Shift Handoff Procedure (§Shift Handoff). Ensure incoming IC has the previous status + next steps. Outgoing IC stays available for 15 min as a backup / advisor.

**Q: The runbook says "page on-call DBA" but we don't have a DBA. Who do I page?**
- TODO: Integrate with your on-call tool (PagerDuty / OpsGenie / Opsgenie). Define on-call rotation and escalation policy in your tool's configuration; link the escalation policy here.

**Q: What if Anthropic API is down (status.anthropic.com shows RED)?**
- A: e2e_agent service degrades gracefully:
  - Job submissions return 503 (Service Unavailable) with `X-Retry-After: 120` header.
  - Customers should retry in 2+ minutes.
  - Declare SEV-2 to notify customers of degradation.
  - Root cause is external (not our infrastructure); no action except wait.

**Q: Can I roll back the database schema (not just Helm)?**
- A: Yes, see disaster-recovery.md (§Database Schema Rollback). Requires identifying the migration to revert and running `alembic downgrade -1` (or to a specific revision). Test the downgrade on a backup first.

---

## See also

- disaster-recovery.md — procedures for restoring from backups
- key-rotation.md — PAT, audit key, Postgres password rotation
- rollback.md — Helm and feature-flag rollback
