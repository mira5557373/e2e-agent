# Disaster Recovery Runbook

## Overview

Disaster recovery (DR) procedures restore e2e_agent to a known-good state after unplanned loss of a critical component: Postgres database, S3 bucket, sandbox image repository, or entire cluster node. DR is distinct from incident response: DR handles "we lost state/data"; incident response handles "the service is slow/broken but data is safe."

**RTO/RPO Targets:**
- **Postgres database:** RTO 30–90 minutes*, RPO 5 minutes (latest WAL archive)
- **S3 object store:** RTO 1 hour, RPO 0 (versioned bucket; can restore any historical state)
- **Sandbox image registry:** RTO 15 minutes, RPO 0 (immutable images, tagged in Terraform)
- **Entire cluster:** RTO 2–3 hours*, RPO 30 minutes (Terraform + Helm charts + latest DB backup)

*Actual RTO depends on database size and WAL volume. Recovery time can exceed 1 hour for databases >100 GB or with >7 days of WAL files. **Verify RTO feasibility in monthly DR drills** (§Monthly DR Drill Checklist). If RTO is unachievable, consider multi-region replication or read-replicas.

## Trigger Conditions

- Postgres data corruption detected (pg_surgery diagnosis or fsck errors).
- Postgres storage node failure / disk unrecoverable.
- S3 bucket accidentally deleted (soft-delete possible via versioning).
- S3 bucket encryption key lost or inaccessible.
- Sandbox image registry unreachable for >30 minutes.
- Entire Kubernetes cluster node failed or network partitioned.
- Human error: accidental `DROP DATABASE`, `DELETE FROM jobs`, or `rm -rf` on S3 bucket prefix.

**Important distinction:** 
- **Data loss from accident or hardware failure** → Use recovery procedures in this runbook.
- **Data access loss due to credential compromise** → Use key-rotation.md + incident-response.md. Do NOT restore backups until attacker access is revoked (attacker can re-compromise during recovery). Coordinate with security team before proceeding.

**Note:** If only the Postgres pod is crashing (not corrupted), this is an incident, not a disaster. See incident-response.md (§SEV-1 Pod Crash).

## Cluster Topology

### Postgres

- **Primary:** Single-node Postgres 15.x (WAL level = replica; archiving enabled).
- **Read replicas:** Optional; for DR purposes, recovery uses primary backups only.
- **WAL archiving:** Enabled; all WAL segments copied to S3 bucket `${BACKUP_BUCKET}/postgres/wal/` within 60 seconds of segment completion.
- **Backups:** Weekly `pg_basebackup` (Sunday 02:00 UTC); stored as tarball in `${BACKUP_BUCKET}/postgres/backups/`.
- **PITR window:** 7 days of WAL (retention policy: keep WAL for min 7 days before deletion).
- **Connection pooling:** pgBouncer in front of Postgres; transparent to clients.

### S3

- **Bucket:** `${APP_BUCKET}` (for job artifacts, screenshots, etc.).
- **Versioning:** Enabled (all object versions retained; can restore from trash).
- **Cross-region replication:** To `${SECONDARY_REGION}` bucket (async, 15 min SLA).
- **Encryption:** KMS-managed; key rotation annual.

### Sandbox image registry

- **Docker Hub** or **private ECR** (depending on deployment).
- **Image:** `e2e-agent-sandbox:v<semver>`, tagged immutably by release version.
- **Fallback:** If registry unreachable, job dispatch fails with clear error message (no auto-retry).

---

## Decision Tree

```
Disaster reported
├─ Postgres node lost or disk unrecoverable
│  └─ Go to: Postgres PITR Restore (§1)
│
├─ S3 bucket deleted or corrupted (objects missing/modified)
│  ├─ Was versioning enabled?
│  │  └─ Yes → Go to: S3 Bucket Restore (§2)
│  │  └─ No  → Data loss permanent; notify stakeholders (go to Communication)
│  └─ Specific prefix deleted (e.g., /jobs/2026-06/)?
│     └─ Yes → Go to: S3 Prefix Restore (§2.2)
│
├─ Sandbox image registry unavailable (pull fails with 404 / timeout)
│  ├─ Is primary registry down?
│  │  └─ Check: docker pull e2e-agent-sandbox:latest
│  │  └─ If yes → Go to: Sandbox Image Re-pull (§3)
│  └─ Otherwise → Job dispatch hangs; manual fallback (§3.2)
│
└─ Entire Kubernetes cluster lost
   └─ Go to: Full Cluster Recovery (§4)
```

## Detailed Procedure

### Section 1: Postgres PITR Restore

**Objective:** Restore Postgres database to a specific point in time (e.g., "just before the DROP TABLE").

**Prerequisite:** You know the target recovery time (e.g., "2026-06-02 14:30 UTC" — 10 minutes before data loss). If not, pick the latest available (oldest backup + all WAL up to now).

**Step 1. Assess damage: Is data corruption localized or cluster-wide?**
- Try to query the affected table: `psql -U postgres -h postgres.e2e-agent-service -c "SELECT COUNT(*) FROM jobs LIMIT 1;"`
- If query returns error (e.g., `relation "jobs" does not exist`), the table was dropped; PITR is necessary.
- If query hangs or times out, the Postgres instance itself is corrupted; skip to Step 4 (restore from backup).

**Step 2. Stop all writers to Postgres.**
- Pause the e2e_agent-api deployment to prevent new writes during recovery:
  ```bash
  kubectl scale deployment/e2e-agent-api -n e2e-agent-service --replicas=0
  ```
- Verify: `kubectl get deployment e2e-agent-api -n e2e-agent-service` should show `0/0 ready`.
- This prevents write conflicts during restore.

**Step 3. Create a new backup directory and download latest backup + WAL files.**
```bash
# Create recovery directory on a non-Postgres node (e.g., jump host)
mkdir -p /mnt/recovery/postgres-restore
cd /mnt/recovery/postgres-restore

# Download the latest base backup (from Sunday)
aws s3 cp s3://${BACKUP_BUCKET}/postgres/backups/base-2026-06-01.tar.gz . \
  --region ${AWS_REGION} \
  --sse aws:kms

# Extract
tar -xzf base-2026-06-01.tar.gz -C /mnt/recovery/postgres-restore/

# Download all WAL files since the base backup (they archive to s3://.../wal/)
aws s3 cp s3://${BACKUP_BUCKET}/postgres/wal/ /mnt/recovery/postgres-restore/pg_wal/ \
  --region ${AWS_REGION} \
  --sse aws:kms \
  --recursive

# Count WAL files to confirm
ls -1 /mnt/recovery/postgres-restore/pg_wal/ | wc -l  # Should be >100
```

**Step 4. Create recovery.conf to specify target recovery time.**
```bash
cat > /mnt/recovery/postgres-restore/recovery.conf << 'EOF'
recovery_target_timeline = 'latest'
recovery_target_time = '2026-06-02 14:30:00 UTC'  # Adjust to desired recovery time
recovery_target_action = 'promote'  # Promote to read-write after recovery
EOF
```

**Step 5. Start Postgres with recovery mode (isolated environment first).**
- Option A: Spin up a temporary Postgres pod in the same cluster:
  ```bash
  kubectl run postgres-recovery \
    -n e2e-agent-service \
    --image=postgres:15-alpine \
    --restart=Never \
    -- postgres \
    -c recovery_target_time='2026-06-02 14:30:00 UTC' \
    -c recovery_target_action='promote'
  ```
- Option B: Restore to an isolated VM (safer for validation):
  ```bash
  # SSH into a separate VM or on-prem box
  mkdir -p /pg_restore_data
  cp -r /mnt/recovery/postgres-restore/* /pg_restore_data/
  # Start Postgres with recovery conf (see below)
  ```

**Step 6. Monitor recovery progress.**
```bash
# Watch logs for recovery start
kubectl logs -n e2e-agent-service postgres-recovery -f

# Expected output:
# "redo starts at 0/01000000"
# "consistent recovery state reached at 0/01ABCD00"
# "database system is ready to accept read-only connections"
```
- Recovery duration depends on WAL volume: typically 5–30 minutes.

**Step 7. Validate recovered data (before promoting to primary).**
```bash
# Connect to recovery instance
kubectl exec -it postgres-recovery -n e2e-agent-service -- psql -U postgres << 'EOF'
  -- Verify database integrity
  SELECT version();
  SELECT datname FROM pg_database WHERE datname = 'e2e_agent_service';
  
  -- Verify schema exists
  \dt jobs          -- Should list jobs table
  SELECT COUNT(*) FROM jobs;
  SELECT COUNT(*) FROM audit_log;
  
  -- Verify recent data (after recovery time)
  SELECT MAX(created_at) FROM jobs;
  SELECT MAX(created_at) FROM audit_log;
EOF

# If output shows:
# - "SELECT 1" succeeds (Postgres is responding)
# - All key tables exist (\dt jobs shows table)
# - Row counts are non-zero
# - MAX(created_at) is AFTER recovery_target_time
# Then schema is intact and recovery was successful; proceed to Step 8.

# If any query fails (e.g., "relation 'jobs' does not exist"), recovery is incomplete:
# Try an earlier recovery time: start over at Step 4 with an earlier `recovery_target_time`.
```

**Step 8. Stop the production Postgres pod and perform failover.**
```bash
# Stop current (corrupted) Postgres pod
kubectl delete pod -n e2e-agent-service postgres-0 --wait=false

# OR: Cordon the node to prevent rescheduling
kubectl cordon <node-name>

# Verify pod is gone
kubectl get pods -n e2e-agent-service | grep postgres
```

**Step 9. Promote the recovery instance to primary.**
```bash
# Inside the recovery pod, run:
psql -U postgres -c "SELECT pg_promote();"

# Confirm promotion:
psql -U postgres -c "SELECT pg_is_in_recovery();"  # Should return 'f' (false)
```

**Step 10. Restore Postgres StatefulSet from its helm chart (point to new data).**
- This depends on your backup strategy:
  - If recovery instance has access to original PVC: No action needed (instance becomes primary).
  - If recovery on separate VM: Snapshot the recovered `/pg_restore_data` volume and mount in Helm Postgres pod.

**Step 11. Restart the API pod to resume normal operations.**
```bash
kubectl scale deployment/e2e-agent-api -n e2e-agent-service --replicas=3
kubectl rollout status deployment/e2e-agent-api -n e2e-agent-service --timeout=5m

# Verify: API should be responding
curl http://e2e-agent-api.e2e-agent-service/health
# Expected: HTTP 200, `{"status": "healthy"}`
```

**Step 12. Verify recovery: Spot-check data and monitor error rates.**
```bash
# Query production data
psql -U postgres -h postgres.e2e-agent-service -c "SELECT MAX(created_at) FROM jobs;"

# Check for replication lag (if replicas exist)
psql -U postgres -h postgres.e2e-agent-service -c "SELECT * FROM pg_stat_replication;"

# Monitor error rates in Grafana for 5 min
# https://grafana.internal/d/e2e-agent-service
```
- If all checks pass, recovery is complete. Go to Communication section.
- If issues detected, rollback plan: restore from an even earlier backup or declare total data loss.

**Failure modes:**
- `pg_promote() fails / hangs`: Postgres recovery may still be in progress; wait 10 minutes and retry.
- `SELECT fails with "database corrupted"`: WAL recovery did not complete successfully; try earlier recovery time (Step 4).
- `API cannot connect to Postgres`: Connection string may be stale; verify `postgres.e2e-agent-service` DNS resolves and run `psql` from an API pod to test.

### Section 2: S3 Bucket Restore

**Objective:** Recover deleted or corrupted S3 objects using versioning.

#### 2.1 Full bucket restore

**Scenario:** Entire bucket (`${APP_BUCKET}`) was deleted by accident.

**Step 1. Check if bucket still exists (deletion may be soft).**
```bash
aws s3 ls s3://${APP_BUCKET} --region ${AWS_REGION}
# If "NoSuchBucket" error → bucket is deleted; proceed to Step 2.
# If bucket lists objects → bucket exists; go to Section 2.2 (prefix restore).
```

**Step 2. Check if versioning was enabled (check bucket metadata).**
```bash
aws s3api get-bucket-versioning --bucket ${APP_BUCKET} --region ${AWS_REGION}
# Output should show: "Status": "Enabled"
# If "Status" is missing → versioning was OFF; data is unrecoverable (notify stakeholders).
```

**Step 3. If versioning was enabled and bucket was deleted, restore from cross-region replica.**
```bash
# Secondary bucket (replicated from primary)
SECONDARY_BUCKET="${APP_BUCKET}-replica-${SECONDARY_REGION}"

# List available versions in secondary bucket
aws s3api list-object-versions --bucket ${SECONDARY_BUCKET} --region ${SECONDARY_REGION} \
  | head -20

# Copy all versions back to primary bucket (re-create it first)
aws s3api create-bucket \
  --bucket ${APP_BUCKET} \
  --region ${AWS_REGION} \
  --create-bucket-configuration LocationConstraint=${AWS_REGION}

# Enable versioning on recreated bucket
aws s3api put-bucket-versioning --bucket ${APP_BUCKET} --region ${AWS_REGION} \
  --versioning-configuration Status=Enabled

# Copy objects from secondary to primary (preserves versions)
aws s3 sync s3://${SECONDARY_BUCKET}/ s3://${APP_BUCKET}/ \
  --region ${SECONDARY_REGION} \
  --region-to-region  # (Requires AWS CLI v2)
# OR: use s3-batch-operations for large buckets (>1000 objects)
```

**Step 4. Restore bucket policy and encryption (if not replicated).**
```bash
# Restore KMS encryption
aws s3api put-bucket-encryption --bucket ${APP_BUCKET} --region ${AWS_REGION} \
  --server-side-encryption-configuration '{
    "Rules": [{
      "ApplyServerSideEncryptionByDefault": {
        "SSEAlgorithm": "aws:kms",
        "KMSMasterKeyID": "arn:aws:kms:..."
      }
    }]
  }'
```

**Step 5. Verify restore: List objects and confirm counts match pre-deletion state.**
```bash
# Check object count (should match before-deletion count from backups)
RESTORED_COUNT=$(aws s3 ls s3://${APP_BUCKET} --recursive --region ${AWS_REGION} | wc -l)
echo "Restored object count: $RESTORED_COUNT"

# Spot-check a known artifact (download and verify)
aws s3 cp s3://${APP_BUCKET}/jobs/2026-06/job-abc123.json /tmp/test-restore.json \
  --region ${AWS_REGION}
ls -lh /tmp/test-restore.json  # Verify file size is non-zero

# Verify object metadata (should match backup records)
aws s3api head-object --bucket ${APP_BUCKET} --key jobs/2026-06/job-abc123.json \
  --region ${AWS_REGION} | jq '.ContentLength, .LastModified'
```
- If object counts match, object sizes are non-zero, and metadata is present, restore is successful.
- If counts differ significantly or objects are empty, S3 restore may be incomplete. Check cross-region replica (Step 3) for data integrity.

#### 2.2 Prefix restore (specific objects deleted)

**Scenario:** Specific objects deleted (e.g., `s3://${APP_BUCKET}/jobs/2026-06/*` was cleared).

**Step 1. Identify the deletion timestamp.**
```bash
# Query the Audit Trail (if enabled) or S3 Access Logs
# OR: Check object versions and find the DeleteMarker
aws s3api list-object-versions --bucket ${APP_BUCKET} \
  --prefix jobs/2026-06/ \
  --region ${AWS_REGION} \
  | grep -A5 "DeleteMarkers"
```

**Step 2. Restore specific versions (before the DeleteMarker).**
```bash
# List all versions of objects with prefix jobs/2026-06/
aws s3api list-object-versions --bucket ${APP_BUCKET} \
  --prefix jobs/2026-06/ \
  --region ${AWS_REGION} \
  > /tmp/versions.json

# For each non-deleted version, copy it back to the current version
# (This is manual per-object unless using S3 Batch Operations)
for VERSION_ID in $(jq -r '.Versions[] | select(.IsLatest == false) | .VersionId' /tmp/versions.json); do
  KEY=$(jq -r ".Versions[] | select(.VersionId == \"$VERSION_ID\") | .Key" /tmp/versions.json)
  aws s3api copy-object \
    --copy-source ${APP_BUCKET}/${KEY}?versionId=${VERSION_ID} \
    --bucket ${APP_BUCKET} \
    --key ${KEY} \
    --region ${AWS_REGION}
done
```

**Step 3. Verify restoration.**
```bash
aws s3 ls s3://${APP_BUCKET}/jobs/2026-06/ --region ${AWS_REGION}
# Should show previously-deleted objects
```

### Section 3: Sandbox Image Re-pull

**Objective:** Restore access to sandbox images if registry becomes unavailable.

**Trigger:** Job dispatch fails with error: `docker pull e2e-agent-sandbox:latest: pull not possible (404)`

**Step 1. Verify registry is actually down.**
```bash
# Check Docker Hub or ECR
docker pull e2e-agent-sandbox:v1.2.3 --dry-run  # or actual pull

# If pull fails with 404, 503, or timeout:
# - Docker Hub status: https://www.dockerstatus.com/
# - ECR health: AWS console → ECR → repositories → e2e-agent-sandbox
```

**Step 2. If primary registry is down, use fallback.**

**Option A: Pull from local image cache (if node has been running).**
```bash
# Image may still be cached in Docker daemon on sandbox node
docker images | grep e2e-agent-sandbox
# If found, you can re-tag and use the cached image (no pull needed)
```

**Option B: Restore from image tarball backup.**
```bash
# If you regularly backup images: tar -cf e2e-agent-sandbox-v1.2.3.tar e2e-agent-sandbox:v1.2.3
# Restore: docker load < e2e-agent-sandbox-v1.2.3.tar

# If no backup, proceed to Step 3 (rebuild image).
```

**Step 3. If image is unavailable and registry is down, rebuild from source.**
```bash
# Clone e2e_agent source
git clone https://github.com/anthropics/e2e-agent.git /tmp/e2e-agent-rebuild
cd /tmp/e2e-agent-rebuild

# Build sandbox image
docker build -f docker/Dockerfile.sandbox -t e2e-agent-sandbox:v1.2.3 .

# Tag and verify
docker images | grep e2e-agent-sandbox
```

**Step 4. Update sandbox node / job dispatcher to use local image.**
```bash
# Edit deployment or job template to use local image (no registry pull)
kubectl set env deployment/job-dispatcher -n e2e-agent-service \
  IMAGE_PULL_POLICY=IfNotPresent \
  SANDBOX_IMAGE=e2e-agent-sandbox:v1.2.3

# Verify jobs dispatch with local image
```

**Step 5. Monitor and resume normal registry pulls once primary is back up.**
```bash
# Check registry status hourly
docker pull e2e-agent-sandbox:latest

# Once successful, revert ImagePullPolicy to "IfNotPresent" (or "Always" for fresh pulls)
```

### Section 4: Full Cluster Recovery

**Objective:** Recover entire Kubernetes cluster if node(s) are lost or network partitioned.

**Prerequisite:** You have Terraform state and Helm values backed up (typically in git).

**Step 1. Assess cluster state.**
```bash
# Check if cluster is partially down
kubectl get nodes
# Output: If >50% nodes NotReady → cluster is partially compromised.

# If all nodes are NotReady or cluster API unreachable → full cluster loss.
```

**Step 2. Recreate cluster from Terraform.**
```bash
# Assuming Terraform state is in git or S3 backend
cd infrastructure/terraform/

# Plan recreation
terraform plan -out=/tmp/cluster-plan \
  -target='aws_eks_cluster.e2e_agent' \
  -target='aws_eks_node_group.e2e_agent_nodes'

# Apply (will destroy and recreate)
terraform apply /tmp/cluster-plan --auto-approve
# ETA: 10–15 minutes

# Wait for cluster to be ready
aws eks wait cluster-active --name e2e-agent-service --region ${AWS_REGION}

# Configure kubeconfig
aws eks update-kubeconfig --name e2e-agent-service --region ${AWS_REGION}

# Verify cluster is responsive
kubectl cluster-info
kubectl get nodes
```

**Step 3. Restore Postgres data to new cluster.**
- Follow Section 1 (Postgres PITR Restore) on the new cluster.
- Postgres PVC will be recreated empty by Helm; restore the latest backup.

**Step 4. Redeploy e2e_agent service using Helm.**
```bash
helm repo add e2e-agent https://helm.anthropic.com/e2e-agent
helm repo update

helm upgrade --install e2e-agent-service e2e-agent/e2e-agent-service \
  --namespace e2e-agent-service \
  --create-namespace \
  --values values.prod.yaml \
  --wait \
  --timeout 10m

# Verify rollout
helm status e2e-agent-service -n e2e-agent-service
kubectl rollout status deployment/e2e-agent-api -n e2e-agent-service
```

**Step 5. Restore S3 permissions (if bucket policy was lost).**
```bash
# Reapply IAM roles and bucket policies
terraform apply -target='aws_iam_role.e2e_agent_service' \
  -target='aws_s3_bucket_policy.app_bucket'
```

**Step 6. Verify all systems are healthy.**
```bash
# Check API
curl https://api.e2e-agent.internal/health

# Check Postgres
kubectl exec -it postgres-0 -n e2e-agent-service -- psql -U postgres -c "SELECT 1;"

# Check job dispatch (submit a test job)
curl -X POST https://api.e2e-agent.internal/jobs \
  -H "Authorization: Bearer ${PAT}" \
  -d '{"project_id": "test", "flow_count": 1}'
```

---

## Monthly DR Drill Checklist

**Schedule:** First Tuesday of each month, 10:00 UTC. Duration: 1 hour.

- [ ] **Postgres PITR restore:** Restore to 24 hours ago on a separate VM; validate data integrity; estimate recovery time.
- [ ] **S3 versioning test:** Delete a test object; restore it; verify version history.
- [ ] **Sandbox image re-pull:** Simulate registry outage; verify fallback image works.
- [ ] **Backup integrity:** Verify latest backup file is readable and recent (`pg_basebackup` from this week).
- [ ] **WAL archiving:** Confirm latest WAL segments are in S3 (`ls s3://.../wal/ | tail -10`).
- [ ] **Documentation:** Review this runbook for any gaps or outdated commands; update as needed.
- [ ] **Communication:** Announce drill in `#infrastructure`; notify team of any blockers.

---

## Worked Example: S3 Bucket Accidentally Deleted

**Scenario:** On 2026-06-02 at 14:45 UTC, an engineer with `aws s3 rm` credentials accidentally ran:
```bash
aws s3 rm s3://${APP_BUCKET} --recursive
```
All job artifacts, screenshots, and audit files were deleted.

**Detection:** 14:47 UTC
- Monitoring alert fires: "S3 BucketSize dropped 50 GB in 5 minutes" (anomalous change).
- Engineer reports in Slack: "I think I just deleted the prod S3 bucket. I'm sorry."

**Immediate action (14:48 UTC):**
- Declare SEV-1 incident (data loss).
- Stop all writes to S3 (pause job submissions): `kubectl scale deployment/e2e-agent-api --replicas=0`.

**Recovery (14:50–15:30 UTC):**

1. Verify versioning was enabled:
   ```bash
   aws s3api get-bucket-versioning --bucket ${APP_BUCKET}
   # Output: "Status": "Enabled" ✓
   ```

2. Check secondary bucket (cross-region replication):
   ```bash
   aws s3 ls s3://${APP_BUCKET}-replica-us-west-2/ --recursive | wc -l
   # Output: 45,234 objects ✓
   ```

3. Recreate primary bucket and restore from secondary:
   ```bash
   # Create bucket
   aws s3api create-bucket --bucket ${APP_BUCKET}
   
   # Enable versioning
   aws s3api put-bucket-versioning --bucket ${APP_BUCKET} \
     --versioning-configuration Status=Enabled
   
   # Sync from secondary (all versions)
   aws s3 sync s3://${APP_BUCKET}-replica-us-west-2/ s3://${APP_BUCKET}/ \
     --recursive
   # Output: "copy: s3://.../job-1.json" x 45,234
   ```

4. Restore encryption:
   ```bash
   aws s3api put-bucket-encryption --bucket ${APP_BUCKET} \
     --server-side-encryption-configuration '...'
   ```

5. Verify restore (15:25 UTC):
   ```bash
   aws s3 ls s3://${APP_BUCKET} --recursive | wc -l
   # Output: 45,234 ✓ (matches secondary)
   ```

6. Resume normal operations (15:30 UTC):
   ```bash
   kubectl scale deployment/e2e-agent-api --replicas=3
   ```

**Recovery complete:** 45 minutes (well within 1-hour RTO target).

**Post-mortem actions:**
- Revoke `aws s3 rm` permissions from application service accounts (developers should use console or IAM policies with explicit allow-list).
- Enable S3 Object Lock (immutability) for backups; use MFA-required delete.

---

## Frequently Asked Questions

**Q: How often are Postgres backups taken?**
- A: Weekly full backup (Sunday 02:00 UTC). WAL archiving runs continuously (every 60 sec). So RPO is at most the age of the latest WAL segment (~1 minute old).

**Q: If I restore Postgres to time T, what about transactions after time T?**
- A: They are lost. That's why you need to be precise about `recovery_target_time` in Step 4. If unsure, consult logs or audit trail to identify the exact moment of data loss.

**Q: Can I restore S3 objects if versioning was OFF?**
- A: No. Deleted objects are gone permanently if versioning was not enabled. Enable versioning now as a preventive measure.

**Q: What if the S3 replication lag is >15 minutes (SLA)?**
- A: Secondary bucket may be missing recent objects. In that case, also check if primary bucket still has versions (before full delete); restore from primary versions instead.

**Q: If entire cluster is lost, how long does recovery take?**
- A: 2 hours: 15 min (Terraform cluster recreation) + 30 min (Postgres PITR) + 15 min (Helm re-deploy) + 10 min (smoke test).

**Q: Do we actually run the monthly DR drill?**
- A: TODO: Integrate with your on-call tool. Schedule the drill as a recurring event; assign a facilitator who verifies each step and documents findings.

---

## See also

- incident-response.md — for running incidents (service degraded but data intact)
- key-rotation.md — credential and key rotation procedures
- rollback.md — Helm and feature-flag rollback (for deployment issues, not data loss)
