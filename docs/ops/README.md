# Operations Runbooks

This directory contains runbooks for operating e2e_agent in production: incident response, disaster recovery, key rotation, and rollback procedures.

**Start here:** If you're responding to an alert or incident, begin with [incident-response.md](incident-response.md) to triage severity and route to the appropriate runbook.

---

## Runbooks

### [incident-response.md](incident-response.md)
**Purpose:** Classify and respond to live incidents (service degradation, errors, latency spikes).

**When to use:** API returning 500s, error rate above threshold, customers reporting issues, alerts firing in Grafana.

**Key sections:**
- Severity classification (SEV-1 through SEV-4) with quantitative thresholds
- Triage decision tree (error rate → severity → specific procedure)
- Detailed procedures for API crash and Postgres disk full scenarios
- Incident command roles and shift handoff procedures
- Post-mortem template with 5-whys analysis
- RTO: 15 minutes to triage (SEV-1), 30 minutes to resolution estimate

---

### [disaster-recovery.md](disaster-recovery.md)
**Purpose:** Restore e2e_agent from unplanned data/infrastructure loss (corrupted database, deleted S3 bucket, lost cluster).

**When to use:** Postgres node failed, S3 bucket accidentally deleted, cluster unreachable, data corruption detected, need to restore from backups.

**Key sections:**
- RTO/RPO targets (Postgres: 30 min RTO / 5 min RPO; S3: 1 hour RTO / 0 RPO)
- Postgres PITR restore (point-in-time recovery with target time specification)
- S3 bucket restoration using versioning (full bucket + object-level restores)
- Sandbox image re-pull procedures (fallback strategies if registry unavailable)
- Full cluster recovery using Terraform + Helm
- Monthly DR drill checklist for validating backup integrity

---

### [key-rotation.md](key-rotation.md)
**Purpose:** Safely rotate security credentials and keys without service disruption.

**When to use:** Scheduled rotation (annual), credential approaching expiry, suspected compromise, compliance audit requirement.

**Key sections:**
- HMAC audit-trail key rotation (24-hour grace period for dual validation)
- PAT (GitHub token) rotation with scope validation (max 180 days)
- Postgres password rotation with zero-downtime via pgBouncer
- Sandbox image registry credentials rotation (ECR and Docker Hub)
- Step-by-step procedures for each credential type with testing
- Rotation schedules and automated expiry warnings

---

### [rollback.md](rollback.md)
**Purpose:** Undo a bad deployment or configuration change (code rollback, schema downgrade, feature-flag toggle).

**When to use:** API crashing after deploy, database queries broken, data corruption introduced by migration, feature degradation after release.

**Key sections:**
- Three rollback strategies (Helm chart, database schema, feature-flag)
- Decision tree routing failure types to correct rollback method
- Helm rollback with monitoring and health verification (5–10 min)
- Database schema rollback using Alembic with reversibility requirements
- Feature-flag rollback for disabling features without redeploy (5 min)
- Conditional decision table for choosing between strategies

---

## Quick Reference

### By Symptom

| Symptom | Runbook | Severity |
|---------|---------|----------|
| API returning 500s | incident-response → if recent deploy → rollback | SEV-1 |
| Error rate >10%, all users affected | incident-response (triage) | SEV-1 |
| Error rate 5–10%, specific feature down | incident-response (triage) | SEV-2 |
| Postgres cannot start, data lost | disaster-recovery | SEV-1 |
| S3 bucket deleted, objects missing | disaster-recovery | SEV-1 |
| Query timing out after deploy | rollback → schema downgrade | SEV-2 |
| Feature working but slow (post-deploy) | rollback → feature-flag | SEV-2 |
| PAT approaching expiry | key-rotation | routine |
| Credential suspected compromised | key-rotation + incident-response | SEV-2 |

### By Procedure Type

| Procedure | Duration | Impact | Runbook |
|-----------|----------|--------|---------|
| Helm rollback (revert deploy) | 5–10 min | Pods restart, brief downtime | rollback.md §1 |
| Schema downgrade (revert migration) | 20–30 min | Pause API, downgrade schema, redeploy | rollback.md §2 |
| Feature-flag toggle | 1–2 min | No downtime | rollback.md §3 |
| Postgres PITR restore | 30 min–1 hour | Database unavailable during recovery | disaster-recovery.md §1 |
| S3 bucket restore from versioning | 1–2 hours | Brief API downtime during restore | disaster-recovery.md §2 |
| PAT rotation | 30 min | No downtime (async secret update) | key-rotation.md §2 |
| Postgres password rotation | 15 min | No downtime (pgBouncer handles pooling) | key-rotation.md §3 |
| HMAC audit key rotation | 20 min | 24-hour grace period for dual validation | key-rotation.md §1 |

### By Urgency

**Immediate (minute 0):**
- incident-response.md — triage severity and route
- rollback.md §3 (feature-flag toggle) — fastest mitigation for feature-specific issues

**Within 5–10 minutes:**
- rollback.md §1 (Helm rollback) — for code-based failures
- key-rotation.md §4 (registry credential rotation) — if registry is down

**Within 30 minutes:**
- rollback.md §2 (schema downgrade) — for migration failures
- key-rotation.md §1 (HMAC key rotation) — for credential compromise
- key-rotation.md §3 (Postgres password) — if password leaked

**Within 1 hour:**
- disaster-recovery.md §3 (sandbox image re-pull) — if registry still down
- key-rotation.md §2 (PAT rotation) — for scheduled maintenance

**Within 2+ hours:**
- disaster-recovery.md §1 (Postgres PITR) — data restoration
- disaster-recovery.md §2 (S3 bucket restore) — full data recovery
- disaster-recovery.md §4 (full cluster recovery) — cluster-level failure

---

## Monitoring & Alerting Integration

All runbooks reference specific monitoring dashboards and alerts (see sections on "Monitoring Integration" in each runbook).

**Key dashboards:**
- **Service health:** https://grafana.internal/d/e2e-agent-service (error rate, latency, pod status)
- **Database:** https://grafana.internal/d/postgres-monitoring (disk usage, query latency, replication lag)
- **Object store:** https://grafana.internal/d/s3-monitoring (request latency, error rates)
- **Log aggregation:** https://loki.internal/explore (JSON logs, error tracing)

**Alert routing:**
- AlertManager → Slack `#incidents` channel
- SEV-1 alerts → Page on-call immediately
- SEV-2 alerts → Notify via Slack + assign to on-call engineer
- SEV-3 alerts → Backlog (addressed in next standup)

---

## Runbook Maintenance

### Monthly

- [ ] Review incident-response.md for accuracy (check Grafana dashboard URLs, alert thresholds).
- [ ] Run disaster-recovery.md monthly DR drill (restore Postgres to test VM, validate data).
- [ ] Audit key-rotation.md schedules (check PAT expiry dates, confirm rotation cadences).
- [ ] Review rollback.md decision tree against recent incidents (add new patterns if discovered).

### Quarterly

- [ ] Simulate a SEV-1 incident (tabletop exercise): triage → execute incident-response.md → verify communication.
- [ ] Validate Postgres PITR backup is restorable (restore to separate VM, run integration tests).
- [ ] Test S3 versioning restore (delete test objects, restore from version history).
- [ ] Verify Kubernetes cluster can be recreated via Terraform (test infra-as-code).

### Annually

- [ ] Review and rotate all credentials referenced in key-rotation.md.
- [ ] Audit runbooks for outdated tools / commands (e.g., Kubernetes APIs, Helm versions).
- [ ] Update RTO/RPO targets based on SLA changes.
- [ ] Solicit feedback from on-call team on runbook clarity and usefulness.

---

## Common Questions

**Q: When should I use rollback vs. incident-response?**
- A: Use **incident-response.md** first to triage and understand what's broken. If the failure is traced to a recent deploy, use **rollback.md**. If data is lost or infrastructure is damaged, use **disaster-recovery.md**.

**Q: What if a runbook procedure doesn't work?**
- A: Document the failure in the runbook (add a note under "Failure modes"). Escalate to on-call engineering lead. After the incident, schedule a post-mortem to update the runbook.

**Q: Can I skip the "verification" steps in a runbook?**
- A: No. Verification confirms the fix actually worked. Skipping verification risks extending the incident if the fix didn't apply correctly.

**Q: Who maintains these runbooks?**
- A: The on-call rotation and infrastructure team. Changes should be code-reviewed and tested in staging before merging.

**Q: Where is the on-call rotation?**
- TODO: Integrate with your on-call tool (PagerDuty / OpsGenie / etc.). Link the rotation here: `https://pagerduty.com/schedules/...`.

**Q: What if I disagree with a procedure in the runbook?**
- A: During or after an incident, document the issue (create a GitHub issue or PR comment). The runbook evolves based on real-world operational experience.

---

## Related Documentation

- **Architecture & Design:** docs/superpowers/specs/2026-05-21-e2e-agent-design.md (§11 Security and Operational Concerns)
- **Deployment:** helm/e2e-agent-service/README.md (Helm chart values, cluster setup)
- **Monitoring:** docs/ops/monitoring.md (if it exists; TODO: link here when available)
- **Security policies:** docs/security/policies.md (authentication, encryption, audit trail)

---

## Glossary (for runbooks)

- **SEV-1, SEV-2, SEV-3, SEV-4:** Severity levels (1 = critical, 4 = low). See incident-response.md for thresholds.
- **RTO / RPO:** Recovery Time Objective (how long until service is back up) / Recovery Point Objective (how much data can be lost).
- **IC (Incident Commander):** Person leading the incident response; owns triage, escalation, communication.
- **Kubernetes pod / deployment / statefulset:** Kubernetes abstractions (pod = single container instance, deployment = managed replicas, statefulset = stateful replicas like Postgres).
- **Helm / Helm release / Helm rollback:** Package manager for Kubernetes; releases are versioned deployments; rollback reverts to previous release.
- **Alembic:** Database migration tool (used by e2e_agent for schema versioning).
- **pgBouncer:** Connection pooling proxy for Postgres (enables zero-downtime password rotation).
- **PITR (Point-in-Time Recovery):** Restoring database to a specific past moment using WAL (Write-Ahead Log) archiving.
- **Versioning (S3):** S3 feature that retains all object versions (including deleted); enables restore from deletion.
- **Feature flag / feature gate:** Runtime toggle to enable/disable features without redeployment.

---

## Emergency Contact

**On-call rotation:** [TODO: Link to PagerDuty / OpsGenie schedule]

**Escalation:** If you're stuck on a runbook step for >5 minutes, page the on-call engineering lead.

---

---

## Infrastructure Requirements

**Before using these runbooks, ensure the following are deployed and configured:**

- **AWS**: Region (default: us-east-1), S3 buckets for backups and artifacts, Secrets Manager, KMS for encryption
- **Kubernetes**: v1.24+, cluster size ≥3 nodes (2 vCPU min), namespace: `e2e-agent-service` (or adjust in runbook commands)
- **Database**: Postgres 15.x, WAL archiving to S3 (enabled: `archive_mode = on`), retention ≥7 days, backups enabled
- **Monitoring**: Prometheus (scrape e2e_agent_service:8080/metrics), Grafana dashboards, AlertManager, Slack integration
- **On-call**: PagerDuty, OpsGenie, or similar on-call tool with escalation policy configured
- **GitHub**: Fine-grained PATs with repo read/write scope (if PR creation is enabled)

**Environment variables** (set before running runbook procedures):
```bash
export AWS_REGION=us-east-1                           # AWS region
export BACKUP_BUCKET=e2e-agent-backups-prod          # S3 bucket for DB backups
export APP_BUCKET=e2e-agent-artifacts-prod           # S3 bucket for job artifacts
export SECONDARY_REGION=us-west-2                     # Cross-region replication target
export K8S_NAMESPACE=e2e-agent-service               # Kubernetes namespace
```

**Verify prerequisites:**
```bash
# Check Kubernetes cluster
kubectl cluster-info
kubectl get nodes

# Check Postgres
kubectl exec -it postgres-0 -n ${K8S_NAMESPACE} -- psql -U postgres -c "SELECT version();"

# Check Prometheus
curl http://prometheus.internal:9090/-/healthy

# Check Grafana
curl http://grafana.internal:3000/api/health
```

---

## Monitoring & Alerting Setup

If Grafana/Prometheus is not yet configured, use the following as a template:

**Prometheus AlertManager config** (prometheus.yml):
```yaml
global:
  resolve_timeout: 5m

alerting:
  alertmanagers:
    - static_configs:
        - targets:
            - alertmanager.internal:9093

rule_files:
  - '/etc/prometheus/rules/*.yml'
```

**Alert rules** (e2e-agent-alerts.yml):
```yaml
groups:
  - name: e2e_agent_service
    rules:
      - alert: APIErrorRateHigh
        expr: rate(http_requests_total{status=~"5.."}[5m]) > 0.1
        for: 1m
        labels:
          severity: critical
        annotations:
          summary: "Error rate {{ $value | humanizePercentage }}"

      - alert: PGDiskSpaceHigh
        expr: pg_database_size_bytes > 950000000000
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "Postgres disk usage {{ $value | humanize1024 }}B"
```

---

## On-Call Integration Setup

**PagerDuty integration** (if using PagerDuty):
1. Create escalation policy: Engineering Team → On-call engineer
2. Create service: "e2e-agent-service" with escalation policy
3. Configure AlertManager webhook:
   ```yaml
   receivers:
     - name: pagerduty
       pagerduty_configs:
         - service_key: <YOUR_PAGERDUTY_SERVICE_KEY>
           description: 'e2e_agent incident: {{ .GroupLabels.alertname }}'
   ```

**Slack integration** (post incident updates to #incidents):
```bash
# Incoming Webhook URL (configure in PagerDuty → Integrations → Slack)
# OR configure AlertManager directly:
receivers:
  - name: slack
    slack_configs:
      - api_url: https://hooks.slack.com/services/YOUR/WEBHOOK/URL
        channel: '#incidents'
        title: 'Alert: {{ .GroupLabels.alertname }}'
        text: '{{ range .Alerts }}{{ .Annotations.summary }}{{ end }}'
```

---

**Last updated:** 2026-06-02  
**Next review:** 2026-07-02
