# Key Rotation Runbook

## Overview

This runbook documents procedures for rotating security credentials and keys used by e2e_agent:
- **HMAC audit-trail key** (`SW_AUDIT_KEY`) — signs all audit log entries; validated on read.
- **Personal Access Tokens (PATs)** — GitHub fine-grained tokens used by API to create PRs and read repos.
- **Postgres password** — database user credentials; rotated with zero-downtime via pgBouncer.
- **Sandbox image registry credentials** — Docker pull credentials; may be AWS ECR or Docker Hub.

**Rotation schedule:**
- HMAC audit key: Annually (Jan 1) or on-demand if compromised.
- PATs: Max age 180 days; warning at 150 days; forced rotation at 180 days.
- Postgres password: Annually or on-demand.
- Registry credentials: Every 12 months (cloud provider rotates) or on-demand.

## Trigger Conditions

- Scheduled rotation (annual).
- Key/credential suspected compromised (e.g., leaked in git commit, exposed in logs).
- Key/credential approaching expiry (automated alerts).
- Compliance audit requirement (SOC 2, GDPR, etc.).
- Team member with key access departing the company.

## Security: Protecting Credentials During Rotation

**NEVER hardcode credentials in shell scripts or log files.** Use these patterns:
```bash
# ✅ CORRECT: Retrieve from AWS Secrets Manager
OLD_PAT=$(aws secretsmanager get-secret-value --secret-id e2e-agent/pat-github-main \
  --query 'SecretString' --output text)

# ✅ CORRECT: Mask credentials in logs
echo "Rotating PAT: ${OLD_PAT:0:10}***" >> /tmp/rotation.log

# ❌ WRONG: Do not log the full credential
echo "Old PAT: $OLD_PAT" >> /tmp/rotation.log  # SECURITY ISSUE!

# ❌ WRONG: Do not hardcode
OLD_PAT="ghp_abc123xyz789"  # If script is checked in, credential is exposed!
```

**AUDIT:** Every rotation should be logged:
- Who: `$USER` (rotate-initiated-by)
- When: `$(date -u +%Y-%m-%dT%H:%M:%SZ)` (rotation-timestamp)
- What: Credential type (e.g., "GitHub PAT", "Postgres password")
- Log: Post to #incidents: `Credential rotation initiated by @${USER} for [credential-type].`

## Decision Tree

Four credential types; route based on which is being rotated:

```
Credential rotation needed
├─ HMAC audit-trail key (SW_AUDIT_KEY)
│  └─ Go to: Section 1 (24-hour grace period, dual-key validation)
│
├─ GitHub PAT (Personal Access Token)
│  └─ Go to: Section 2 (max 180 days, scope validation)
│
├─ Postgres password
│  └─ Go to: Section 3 (zero-downtime via pgBouncer)
│
└─ Sandbox image registry credentials (ECR or Docker Hub)
   └─ Go to: Section 4 (ImagePullSecret update + test)
```


---

## Section 1: HMAC Audit-Trail Key Rotation (`SW_AUDIT_KEY`)

**Objective:** Rotate the HMAC key used to sign audit log entries without losing the ability to verify existing signatures.

**Grace period:** Both old and new keys valid for 24 hours during transition. After 24 hours, old key is read-only (verification only, no signing).

### Step 1. Generate new HMAC key.
```bash
# Generate a random 32-byte (256-bit) key (sufficient for HMAC-SHA256)
openssl rand -base64 32 > /tmp/new_audit_key.txt
NEW_KEY=$(cat /tmp/new_audit_key.txt)

# Verify key format (should be base64, ~44 chars)
echo "Generated key: $NEW_KEY"
```

### Step 2. Store new key in AWS Secrets Manager (or KMS).
```bash
aws secretsmanager create-secret \
  --name e2e-agent/audit-key-new \
  --secret-string "$NEW_KEY" \
  --region ${AWS_REGION} \
  --tags Key=Environment,Value=production Key=Purpose,Value=audit-signing

# Verify
aws secretsmanager get-secret-value --secret-id e2e-agent/audit-key-new
```

### Step 3. Update Kubernetes secret with both old and new keys (grace period = 24 hours).
```bash
# Get current key
OLD_KEY=$(kubectl get secret e2e-agent-audit-key -n e2e-agent-service \
  -o jsonpath='{.data.current}' | base64 -d)

# Create new secret with both keys
kubectl create secret generic e2e-agent-audit-key \
  -n e2e-agent-service \
  --from-literal=current="$NEW_KEY" \
  --from-literal=previous="$OLD_KEY" \
  --from-literal=rotation_grace_until="$(date -u -d '+24 hours' +%Y-%m-%dT%H:%M:%SZ)" \
  --dry-run=client \
  -o yaml | kubectl apply -f -
```

### Step 4. Restart API pods to pick up new secret.
```bash
kubectl rollout restart deployment/e2e-agent-api -n e2e-agent-service

# Monitor rollout
kubectl rollout status deployment/e2e-agent-api -n e2e-agent-service --timeout=5m

# Verify API is healthy
curl http://e2e-agent-api.e2e-agent-service/health
# Expected: HTTP 200, `{"status": "healthy"}`
```

### Step 5. Verify audit logging with new key.
```bash
# Submit a test job and check if audit entry is signed with new key
curl -X POST http://e2e-agent-api.e2e-agent-service/jobs \
  -H "Authorization: Bearer ${PAT}" \
  -d '{"project_id": "test", "flow_count": 1}' \
  | jq .

# Query audit log to verify new key is signing entries
kubectl exec -it postgres-0 -n e2e-agent-service -- psql -U postgres -d e2e_agent -c \
  "SELECT audit_entry, hmac_signature FROM audit_log WHERE created_at > NOW() - INTERVAL '1 minute' LIMIT 1;"

# Manually verify signature (should match new key)
```

### Step 6. After 24-hour grace period, deprecate old key.
```bash
# Update secret to mark old key as deprecated
kubectl patch secret e2e-agent-audit-key -n e2e-agent-service \
  --type json -p '[{"op": "replace", "path": "/data/previous", "value": ""}, {"op": "replace", "path": "/data/rotation_grace_until", "value": ""}]'

# Restart API (optional; verification of old key will fail gracefully)
kubectl rollout restart deployment/e2e-agent-api -n e2e-agent-service
```

### Step 7. Archival: Store old key for 90 days (audit trail compliance).
```bash
# Keep old key in AWS Secrets Manager for audit purposes
aws secretsmanager create-secret \
  --name e2e-agent/audit-key-archived-${DATE} \
  --secret-string "$OLD_KEY" \
  --region ${AWS_REGION} \
  --tags Key=Archived,Value=true Key=ExpiresAt,Value=$(date -u -d '+90 days' +%Y-%m-%d)

# Set a lifecycle policy to auto-delete after 90 days (optional)
```

**Failure modes:**
- `API pod fails to start`: Old or new key is malformed. Revert to previous secret and retry.
- `Audit logging breaks`: Grace period may have expired. Verify both keys are valid; extend grace period if needed.

---

## Section 2: PAT (Personal Access Token) Rotation

**Objective:** Rotate GitHub fine-grained PAT used for PR creation and repo reading; validate scopes during rotation.

**Max age:** 180 days. Warning emails sent at 150 days. Rotation enforced at 180 days (old PAT disabled).

### Step 1. Identify PAT to rotate.
```bash
# List stored PATs in AWS Secrets Manager
aws secretsmanager list-secrets \
  --filters Key=name,Values=e2e-agent/pat \
  --region ${AWS_REGION}

# Get details of the current PAT
aws secretsmanager get-secret-value --secret-id e2e-agent/pat-github-main \
  --region ${AWS_REGION}

# Check creation date
aws secretsmanager describe-secret --secret-id e2e-agent/pat-github-main \
  --region ${AWS_REGION} \
  | jq '.CreatedDate'
```

### Step 2. Validate scopes of old PAT (before creating new one).

**Automated scope audit** (requires GitHub CLI: `gh`):
```bash
# List current PAT's scopes
gh api user/personal-access-tokens --jq '.[] | select(.name == "e2e-agent main") | .scopes'
# Expected output: ["repo", "read:repo", "workflow"]

# Check last-used date
gh api user/personal-access-tokens --jq '.[] | select(.name == "e2e-agent main") | {created_at, last_used_at}'

# Check for scope creep (scopes beyond expected set)
EXPECTED_SCOPES=("repo" "read:repo" "workflow")
ACTUAL_SCOPES=$(gh api user/personal-access-tokens --jq '.[] | select(.name == "e2e-agent main") | .scopes[]' | tr '\n' ' ')
echo "Expected: ${EXPECTED_SCOPES[@]}"
echo "Actual: $ACTUAL_SCOPES"
# If ACTUAL contains scopes NOT in EXPECTED, raise alert before rotation.
```

**Manual audit** (if `gh` CLI not available):
1. Log in to https://github.com/settings/personal-access-tokens
2. Find "e2e-agent main" token
3. Verify scopes: repo, read:repo, workflow (no additional scopes)
4. Note the token's "Last used" date (should be recent)

### Step 3. Generate new PAT on GitHub (fine-grained, narrowly scoped).
```bash
# Steps (manual on GitHub):
# 1. Go to https://github.com/settings/personal-access-tokens/new
# 2. Token name: "e2e-agent main v2" (increment version)
# 3. Expiration: 180 days (GitHub default)
# 4. Repository access: "Only select repositories"
#    - Select: anthropics/e2e-agent (your test repo)
# 5. Permissions:
#    - Repository > Contents: Read & write (for PR creation)
#    - Repository > Pull requests: Read & write
#    - Repository > Workflows: Read & write (optional; needed if using GH Actions)
# 6. Click "Generate token"
# 7. Copy token (only shown once; save temporarily)

# For testing: curl -H "Authorization: token ${NEW_PAT}" https://api.github.com/user
```

### Step 4. Store new PAT in AWS Secrets Manager.
```bash
NEW_PAT="ghp_..."  # Paste from GitHub

aws secretsmanager create-secret \
  --name e2e-agent/pat-github-main-v2 \
  --secret-string "$NEW_PAT" \
  --region ${AWS_REGION} \
  --tags Key=Scope,Value=repo-read-write Key=ExpiresAt,Value=$(date -u -d '+180 days' +%Y-%m-%d)

# Verify
aws secretsmanager get-secret-value --secret-id e2e-agent/pat-github-main-v2
```

### Step 5. Test new PAT (read and write operations).
```bash
# Test 1: Read repo
curl -H "Authorization: token ${NEW_PAT}" \
  https://api.github.com/repos/anthropics/e2e-agent \
  | jq '.name, .private'
# Expected: "e2e-agent", true|false

# Test 2: Create a test PR (or test PR draft)
curl -X POST \
  -H "Authorization: token ${NEW_PAT}" \
  -H "Accept: application/vnd.github+json" \
  https://api.github.com/repos/anthropics/e2e-agent/pulls \
  -d '{"title":"Test PR (do not merge)","head":"test-branch","base":"main","draft":true}' \
  | jq '.number, .state'
# Expected: PR number, "open" (or "draft")

# Test 3: Close the test PR (clean up)
curl -X PATCH \
  -H "Authorization: token ${NEW_PAT}" \
  https://api.github.com/repos/anthropics/e2e-agent/pulls/<pr-number> \
  -d '{"state":"closed"}'
```

### Step 6. Update API deployment to use new PAT.
```bash
# Update Kubernetes secret
kubectl patch secret e2e-agent-github-pat \
  -n e2e-agent-service \
  -p "{\"data\":{\"pat\":\"$(echo -n "$NEW_PAT" | base64 -w0)\"}}"

# Restart API pod
kubectl rollout restart deployment/e2e-agent-api -n e2e-agent-service
kubectl rollout status deployment/e2e-agent-api -n e2e-agent-service --timeout=5m
```

### Step 7. Verify API can still create PRs with new token.
```bash
# Submit a test job; verify PR is created successfully
curl -X POST \
  -H "Authorization: Bearer ${INTERNAL_API_TOKEN}" \
  https://api.e2e-agent.internal/jobs \
  -d '{"project_id": "anthropics/e2e-agent", "flow_count": 1}' \
  | jq '.job_id'

# Monitor: https://github.com/anthropics/e2e-agent/pulls
# Expected: New PR should appear within 5 minutes
```

### Step 8. Deprecate old PAT (after confirming new one works for 1 hour).
```bash
# After 1 hour of successful API operations with new PAT:

# Delete old PAT from GitHub
# (Manual: https://github.com/settings/personal-access-tokens -> "Delete")
# OR: Use gh CLI
gh api user/personal-access-tokens/<token-id> -X DELETE

# Archive old PAT in AWS Secrets Manager (for audit trail)
aws secretsmanager create-secret \
  --name e2e-agent/pat-github-main-archived-$(date +%Y-%m-%d) \
  --secret-string "$OLD_PAT" \
  --region ${AWS_REGION} \
  --tags Key=Archived,Value=true Key=ExpiresAt,Value=$(date -u -d '+30 days' +%Y-%m-%d)

# Delete from active secret
aws secretsmanager delete-secret \
  --secret-id e2e-agent/pat-github-main \
  --region ${AWS_REGION} \
  --force-delete-without-recovery  # If confident; otherwise schedule delete in 30 days
```

**Failure modes:**
- `New PAT returns 401 (Unauthorized)`: Token may not have correct scopes or may be malformed. Regenerate on GitHub.
- `PR creation fails after updating secret`: API pod may not have reloaded secret. Restart pod manually.
- `Old PAT still in use after deprecation`: Check for hardcoded tokens in code (anti-pattern) or other services with cached credentials.

---

## Section 3: Postgres Password Rotation

**Objective:** Rotate Postgres superuser password with zero-downtime (via pgBouncer connection pooling).

### Step 1. Generate new password.
```bash
# Generate a random password (32 chars, mixed case/digits/symbols)
NEW_PASS=$(openssl rand -base64 24 | sed 's/[+\/=]//g' && openssl rand -base64 4)
# Or use a password manager (e.g., 1Password, Vault)
# Ensure password meets Postgres requirements (printable ASCII, no newlines)

echo "New password: $NEW_PASS"  # Keep secure; don't log
```

### Step 2. Store new password in AWS Secrets Manager.
```bash
aws secretsmanager create-secret \
  --name e2e-agent/postgres-password-new \
  --secret-string "{\"password\":\"$NEW_PASS\",\"username\":\"postgres\",\"engine\":\"postgres\"}" \
  --region ${AWS_REGION} \
  --tags Key=Component,Value=database Key=ExpiresAt,Value=$(date -u -d '+365 days' +%Y-%m-%d)
```

### Step 3. Update Postgres password (old connections remain valid via pgBouncer).
```bash
# Connect to Postgres (using old credentials, via pgBouncer)
PGPASSWORD="${OLD_PASS}" psql -h pgbouncer.e2e-agent-service \
  -U postgres -d postgres -c \
  "ALTER USER postgres WITH PASSWORD '${NEW_PASS}';"

# Verify (optional; should succeed)
PGPASSWORD="${NEW_PASS}" psql -h pgbouncer.e2e-agent-service \
  -U postgres -d postgres -c "SELECT 1;"
```

### Step 4. Update pgBouncer configuration to accept new password.
```bash
# PgBouncer uses a user list file (userlist.txt); update it
# Connected via kubectl (assuming pgBouncer is in same cluster):

kubectl exec -it pgbouncer-0 -n e2e-agent-service -- bash

# Inside pod:
cat > /etc/pgbouncer/userlist.txt << EOF
"postgres" "$NEW_PASS"
"postgres_app" "${APP_DB_PASS}"
EOF

# Reload pgBouncer (SIGHUP reloads config without dropping connections)
pgbouncer -R -c /etc/pgbouncer/pgbouncer.ini
```

### Step 5. Update Kubernetes secret for API deployments.
```bash
# Update the secret that API pods read
kubectl patch secret postgres-credentials \
  -n e2e-agent-service \
  -p "{\"data\":{\"password\":\"$(echo -n "$NEW_PASS" | base64 -w0)\"}}"

# Pods will pick up new secret via mounted volume (or restart may be needed)
# Restart to ensure connection pool is cleared:
kubectl rollout restart deployment/e2e-agent-api -n e2e-agent-service
kubectl rollout status deployment/e2e-agent-api -n e2e-agent-service --timeout=5m
```

### Step 6. Verify connectivity with new password.
```bash
# Test from API pod
kubectl exec -it e2e-agent-api-<pod-id> -n e2e-agent-service -- bash

# Inside pod:
psql -h postgres.e2e-agent-service -U postgres -d e2e_agent -c "SELECT COUNT(*) FROM jobs;"

# Should return a count (query succeeds with new password)
```

### Step 7. Archive old password (for audit trail).
```bash
# Keep old password in Secrets Manager for 90 days (compliance)
aws secretsmanager create-secret \
  --name e2e-agent/postgres-password-archived-$(date +%Y-%m-%d) \
  --secret-string "{\"password\":\"$OLD_PASS\"}" \
  --region ${AWS_REGION} \
  --tags Key=Archived,Value=true Key=ExpiresAt,Value=$(date -u -d '+90 days' +%Y-%m-%d)
```

**Failure modes:**
- `pgBouncer fails to reload`: Config syntax error (check `/etc/pgbouncer/pgbouncer.ini`). Fix and retry: `pgbouncer -R -c ...`.
- `API pods cannot connect after restart`: Check if Kubernetes secret was updated correctly (`kubectl get secret postgres-credentials -o json`). Redeploy secret if needed.
- `Old connections still failing`: pgBouncer may still be using old password in its pool. Force disconnect and reconnect: `pgbouncer -k` (drains all connections).

---

## Section 4: Sandbox Image Registry Credentials Rotation

**Objective:** Rotate Docker credentials used to pull sandbox images from ECR (or Docker Hub).

### Step 1. Identify current registry and authentication method.
```bash
# Check Kubernetes ImagePullSecret
kubectl get secret regcred -n e2e-agent-service -o json \
  | jq '.data.".dockerconfigjson" | @base64d | fromjson'

# Output should show:
# {
#   "auths": {
#     "123456789.dkr.ecr.us-east-1.amazonaws.com": {
#       "username": "AWS",
#       "password": "<ECR_TOKEN>"
#     }
#   }
# }
```

### Step 2. Generate new credentials (ECR or Docker Hub).

**For AWS ECR:**
```bash
# Get new ECR auth token (valid for 12 hours)
ECR_TOKEN=$(aws ecr get-authorization-token --region ${AWS_REGION} \
  --query 'authorizationData[0].authorizationToken' \
  --output text)

# Decode to see username and password
echo "$ECR_TOKEN" | base64 -d
# Output: AWS:<password>
```

**For Docker Hub:**
```bash
# Generate a new access token on Docker Hub:
# 1. Log in to https://hub.docker.com/settings/security
# 2. Click "New Access Token"
# 3. Name: "e2e-agent-service v2" (increment version)
# 4. Permissions: "Read" (pull only)
# 5. Copy token

NEW_DOCKER_TOKEN="dckr_..."
```

### Step 3. Update Kubernetes ImagePullSecret.
```bash
# Create new secret with updated credentials
kubectl create secret docker-registry regcred \
  --docker-server=${REGISTRY_SERVER} \
  --docker-username=${REGISTRY_USER} \
  --docker-password=${NEW_TOKEN} \
  --docker-email=${REGISTRY_EMAIL} \
  -n e2e-agent-service \
  --dry-run=client \
  -o yaml | kubectl apply -f -

# Verify secret was updated
kubectl get secret regcred -n e2e-agent-service -o json \
  | jq '.data.".dockerconfigjson" | @base64d | fromjson'
```

### Step 4. Test image pull with new credentials.
```bash
# Create a temporary test pod to validate credentials
kubectl run test-pull \
  -n e2e-agent-service \
  --image=e2e-agent-sandbox:v1.2.3 \
  --restart=Never \
  --overrides='{"spec": {"imagePullSecrets": [{"name": "regcred"}]}}'

# Monitor pod startup
kubectl logs -f test-pull -n e2e-agent-service

# Should see: "Successfully pulled image" or pod in "Running" state
# If image pull fails: Check secret, verify registry credentials, review network access

# Clean up test pod
kubectl delete pod test-pull -n e2e-agent-service
```

### Step 5. Restart job dispatcher and sandbox pod templates.
```bash
# Redeploy job dispatcher (uses new ImagePullSecret)
kubectl rollout restart deployment/job-dispatcher -n e2e-agent-service
kubectl rollout status deployment/job-dispatcher -n e2e-agent-service --timeout=5m

# Jobs submitted after restart will use new credentials
```

### Step 6. Verify new credentials work in production.
```bash
# Submit a test job; monitor if sandbox image is pulled successfully
curl -X POST \
  -H "Authorization: Bearer ${INTERNAL_API_TOKEN}" \
  https://api.e2e-agent.internal/jobs \
  -d '{"project_id": "test", "flow_count": 1}' \
  | jq '.job_id'

# Monitor pod logs
kubectl logs -f job-<job-id> -n e2e-agent-service | grep -i "pulling\|pulling complete"
# Expected: "Successfully pulled image"
```

### Step 7. Revoke old credentials (ECR or Docker Hub).

**For AWS ECR:**
```bash
# ECR tokens are short-lived (12 hours); automatic expiry.
# No action needed; new token is already in use.
```

**For Docker Hub:**
```bash
# Revoke old token:
# 1. Go to https://hub.docker.com/settings/security
# 2. Find old token "e2e-agent-service v1"
# 3. Click "Delete" / "Revoke"
# 4. Confirm deletion
```

**Failure modes:**
- `Image pull fails with "401 Unauthorized"`: Credentials are invalid or have been revoked. Regenerate and update secret.
- `Job dispatcher still pulling old image`: Restart pod to pick up new ImagePullSecret from volume.
- `ECR token expired`: ECR tokens are short-lived. Regenerate per Step 2 (or use IAM role for long-lived auth).

---

## Worked Example: PAT Expiring in 7 Days

**Scenario:** On 2026-06-01, automated monitoring alerts: "GitHub PAT expires in 7 days (2026-06-08)".

**Action taken (2026-06-01):**

1. **Validate old PAT scopes** (Step 2):
   ```bash
   curl -H "Authorization: token ${OLD_PAT}" \
     https://api.github.com/user
   # Output: User data returned; token is still valid
   
   # Check scopes: https://github.com/settings/personal-access-tokens
   # Scopes: repo, read:repo, workflow ✓
   ```

2. **Generate new PAT** on GitHub (Step 3):
   - Name: "e2e-agent main v2"
   - Expiration: 180 days (default)
   - Repository: "anthropics/e2e-agent"
   - Permissions: contents read/write, pull requests read/write, workflows read/write
   - Generated PAT: `ghp_abc123...xyz789`

3. **Store in AWS Secrets Manager** (Step 4):
   ```bash
   aws secretsmanager create-secret \
     --name e2e-agent/pat-github-main-v2 \
     --secret-string "ghp_abc123...xyz789"
   ```

4. **Test new PAT** (Step 5):
   ```bash
   # Test read
   curl -H "Authorization: token ghp_abc123...xyz789" \
     https://api.github.com/repos/anthropics/e2e-agent | jq '.name'
   # Output: "e2e-agent" ✓
   
   # Test write (create draft PR, then close)
   # ... [PR creation/closure test succeeds] ...
   ```

5. **Update API deployment** (Step 6):
   ```bash
   kubectl patch secret e2e-agent-github-pat \
     -n e2e-agent-service \
     -p "{\"data\":{\"pat\":\"$(echo -n "ghp_abc123...xyz789" | base64 -w0)\"}}"
   
   kubectl rollout restart deployment/e2e-agent-api -n e2e-agent-service
   ```

6. **Verify API with new token** (Step 7):
   ```bash
   # Wait 1 hour; monitor job submissions and PR creations
   # After 1 hour: 5 test jobs submitted, 5 PRs created successfully ✓
   ```

7. **Deprecate old PAT** (Step 8):
   ```bash
   # Delete old token from GitHub
   gh api user/personal-access-tokens/<old-token-id> -X DELETE
   
   # Archive in Secrets Manager
   aws secretsmanager create-secret \
     --name e2e-agent/pat-github-main-archived-2026-06-01 \
     --secret-string "${OLD_PAT}"
   ```

**Completion:** PAT rotation finished by 2026-06-01 14:00 UTC (7 days before expiry). API is using new PAT; old token is revoked.

---

## Frequently Asked Questions

**Q: What if I lose the new key/credential before deploying it?**
- A: For PATs, generate a new one (old one is still valid). For passwords and HMAC keys, regenerate and retry. No rollback needed; keys are independent.

**Q: If rotation fails halfway, what's the rollback?**
- A: Revert the Kubernetes secret or API environment variable to the old credential and restart the pod. Then retry rotation.

**Q: Do I need to rotate keys if they are never exposed?**
- A: Yes. Scheduled rotation (e.g., annually) is a best practice to limit the blast radius if a key is later discovered to have been exposed. Set reminders via your team's calendar or ticketing system.

**Q: What if the old credential is still in use somewhere after I deprecate it?**
- A: Other services or CI/CD jobs may be caching credentials. Audit all uses: `grep -r "$(echo $OLD_PAT | cut -c1-10)" . --include="*.yaml" --include="*.json"`. Update all instances.

**Q: Can I rotate multiple keys at the same time?**
- A: Recommended to rotate one at a time (each takes ~30 min to 1 hour). Rotating multiple simultaneously increases risk if something breaks.

---

## See also

- incident-response.md — for responding to credential compromise incidents
- rollback.md — for reverting API deployments if rotation breaks the service
