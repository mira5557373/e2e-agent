# P3.M8 BYO Runner + Self-Host Deploy Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement BYO-runner mode (spec §9.6) where tests run in the user's CI via a generated GitHub Actions workflow with HMAC-authenticated callbacks, and self-host deployment support (spec §9.8) with Dockerfile, docker-compose.yml, Helm chart, and single-tenant auth mode.

**Architecture:** BYO mode reuses the managed sandbox for test authoring, but instead of running tests inside the sandbox, pushes a branch with a GitHub Actions workflow that runs Playwright in the user's CI. CI results POST back to `/jobs/:id/feedback` using HMAC-SHA256 signatures. A background timeout task marks stale BYO jobs as failed. Self-host ships as `docker-compose.yml` (PostgreSQL + Redis + API + worker) with `--single-tenant` mode that accepts a single env-configured API token, skipping email auth. Helm chart provides k8s deployment.

**Tech Stack:** Python 3.11, FastAPI, SQLAlchemy async, httpx (GitHub API), Jinja2-style string templates, Docker, Helm, pytest + pytest-asyncio

---

## File Structure

### New files

| File | Responsibility |
|------|---------------|
| `e2e_agent/service/byo/__init__.py` | Package exports |
| `e2e_agent/service/byo/keys.py` | Signing key generation (256-bit HMAC keys) |
| `e2e_agent/service/byo/workflow.py` | GitHub Actions workflow YAML generation |
| `e2e_agent/service/byo/github_client.py` | GitHub REST API client protocol + httpx impl + stub |
| `e2e_agent/service/byo/dispatch.py` | BYO job dispatch: author tests, push PR with workflow |
| `e2e_agent/service/byo/timeout.py` | Background task: expire stale `awaiting_feedback` jobs |
| `e2e_agent/service/auth/single_tenant.py` | Single-tenant auth: token validation + default user bootstrap |
| `Dockerfile` | Multi-stage service image (frontend build + Python backend) |
| `Dockerfile.sandbox` | Sandbox image: Node 22 + Playwright + browsers + e2e-agent CLI |
| `docker-compose.yml` | Single-node self-host stack |
| `.env.example` | Environment variable template for self-host |
| `deploy/helm/Chart.yaml` | Helm chart metadata |
| `deploy/helm/values.yaml` | Default Helm values |
| `deploy/helm/templates/deployment.yaml` | API server + worker Deployments |
| `deploy/helm/templates/service.yaml` | k8s Service for API |
| `deploy/helm/templates/configmap.yaml` | Non-secret config |
| `deploy/helm/templates/secrets.yaml` | Secret references |
| `tests/test_byo_keys.py` | Signing key tests |
| `tests/test_byo_workflow.py` | Workflow template tests |
| `tests/test_byo_github_client.py` | GitHub client tests |
| `tests/test_byo_dispatch.py` | BYO dispatch tests |
| `tests/test_byo_timeout.py` | Feedback timeout tests |
| `tests/test_single_tenant_auth.py` | Single-tenant auth tests |
| `tests/test_deploy_configs.py` | Docker + Compose + Helm validation tests |

### Modified files

| File | Changes |
|------|---------|
| `e2e_agent/service/config.py` | Add `byo_feedback_timeout_s`, `byo_callback_base_url` fields |
| `e2e_agent/service/routers/projects.py` | Generate signing key for BYO project jobs |
| `e2e_agent/service/routers/jobs.py` | Store feedback report payload, emit FeedbackReceived event |
| `e2e_agent/service/workers/actors.py` | BYO dispatch branch in `execute_job` |
| `e2e_agent/service/auth/deps.py` | Single-tenant bypass in `get_current_user` |
| `e2e_agent/service/app.py` | Bootstrap single-tenant user in lifespan |
| `e2e_agent/service/enums.py` | Add `FeedbackStatus` enum |
| `e2e_agent/events.py` | Add `FeedbackReceived` event |

---

## Tasks

### Task 1: BYO signing key generation

**Files:**
- Create: `e2e_agent/service/byo/__init__.py`
- Create: `e2e_agent/service/byo/keys.py`
- Test: `tests/test_byo_keys.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_byo_keys.py
"""Tests for BYO signing key generation (spec §9.6)."""

from __future__ import annotations

import hashlib
import hmac
import time


class TestGenerateSigningKey:
    def test_returns_hex_string(self):
        from e2e_agent.service.byo.keys import generate_signing_key

        key = generate_signing_key()
        assert isinstance(key, str)
        bytes.fromhex(key)

    def test_length_is_64_hex_chars(self):
        from e2e_agent.service.byo.keys import generate_signing_key

        key = generate_signing_key()
        assert len(key) == 64  # 32 bytes = 64 hex chars

    def test_keys_are_unique(self):
        from e2e_agent.service.byo.keys import generate_signing_key

        keys = {generate_signing_key() for _ in range(10)}
        assert len(keys) == 10


class TestComputeSignature:
    def test_produces_valid_format(self):
        from e2e_agent.service.byo.keys import compute_signature

        sig = compute_signature(b'{"status":"passed"}', "aa" * 32)
        assert sig.startswith("t=")
        assert ",v=" in sig

    def test_timestamp_is_recent(self):
        from e2e_agent.service.byo.keys import compute_signature

        before = int(time.time())
        sig = compute_signature(b"body", "bb" * 32)
        after = int(time.time())
        parts = dict(p.split("=", 1) for p in sig.split(","))
        ts = int(parts["t"])
        assert before <= ts <= after

    def test_hmac_is_correct(self):
        from e2e_agent.service.byo.keys import compute_signature

        key = "cc" * 32
        body = b'{"status":"passed"}'
        sig = compute_signature(body, key)
        parts = dict(p.split("=", 1) for p in sig.split(","))
        ts = parts["t"]
        expected = hmac.new(
            key.encode(), f"{ts}.".encode() + body, hashlib.sha256
        ).hexdigest()
        assert parts["v"] == expected

    def test_with_explicit_timestamp(self):
        from e2e_agent.service.byo.keys import compute_signature

        sig = compute_signature(b"body", "dd" * 32, timestamp=1700000000)
        assert sig.startswith("t=1700000000,v=")
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_byo_keys.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'e2e_agent.service.byo'`

- [ ] **Step 3: Create BYO package and implement keys module**

```python
# e2e_agent/service/byo/__init__.py
"""BYO runner mode: test execution in user CI with HMAC callbacks (spec §9.6)."""

from __future__ import annotations

from e2e_agent.service.byo.keys import compute_signature, generate_signing_key

__all__ = [
    "compute_signature",
    "generate_signing_key",
]
```

```python
# e2e_agent/service/byo/keys.py
"""HMAC signing key generation for BYO runner callbacks (spec §9.6)."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time


def generate_signing_key() -> str:
    """Generate a 256-bit (32-byte) hex signing key for HMAC-SHA256."""
    return secrets.token_hex(32)


def compute_signature(body: bytes, key: str, *, timestamp: int | None = None) -> str:
    """Compute ``X-E2E-Agent-Signature`` header value.

    Format: ``t=<unix_ts>,v=<hex_hmac>``
    """
    ts = timestamp if timestamp is not None else int(time.time())
    mac = hmac.new(key.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={ts},v={mac}"
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_byo_keys.py -v`
Expected: All 6 tests PASS

- [ ] **Step 5: Lint**

Run: `ruff check e2e_agent/service/byo/ tests/test_byo_keys.py && ruff format --check e2e_agent/service/byo/ tests/test_byo_keys.py`
Expected: clean

- [ ] **Step 6: Commit**

```bash
git add e2e_agent/service/byo/__init__.py e2e_agent/service/byo/keys.py tests/test_byo_keys.py
git commit -m "feat(p3-m8): add BYO signing key generation"
```

---

### Task 2: ServiceConfig BYO fields + FeedbackReceived event

**Files:**
- Modify: `e2e_agent/service/config.py`
- Modify: `e2e_agent/events.py`
- Modify: `e2e_agent/service/enums.py`
- Test: `tests/test_service_config.py` (existing, add tests)

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_service_config.py`:

```python
class TestByoConfigFields:
    def test_byo_feedback_timeout_default(self):
        config = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="x" * 32,
        )
        assert config.byo_feedback_timeout_s == 1800

    def test_byo_callback_base_url_default_none(self):
        config = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="x" * 32,
        )
        assert config.byo_callback_base_url is None

    def test_byo_callback_base_url_validation(self):
        config = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="x" * 32,
            byo_callback_base_url="https://api.example.com",
        )
        assert config.byo_callback_base_url == "https://api.example.com"

    def test_byo_callback_base_url_rejects_non_https(self):
        import pytest

        with pytest.raises(Exception):
            ServiceConfig(
                database_url="sqlite+aiosqlite:///:memory:",
                secret_key="x" * 32,
                byo_callback_base_url="ftp://bad.example.com",
            )
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_service_config.py::TestByoConfigFields -v`
Expected: FAIL — missing fields

- [ ] **Step 3: Add BYO fields to ServiceConfig**

In `e2e_agent/service/config.py`, add after `sandbox_pool_scale_factor`:

```python
    byo_feedback_timeout_s: int = 1800
    byo_callback_base_url: str | None = None

    @field_validator("byo_callback_base_url")
    @classmethod
    def _validate_byo_callback_url(cls, v: str | None) -> str | None:
        if v is not None and not v.startswith(("http://", "https://")):
            raise ValueError("byo_callback_base_url must use http:// or https:// scheme")
        return v
```

- [ ] **Step 4: Add FeedbackReceived event to events.py**

In `e2e_agent/events.py`, add after `PullRequestOpened`:

```python
@dataclass
class FeedbackReceived(Event):
    """Emitted when a BYO runner callback delivers test results (spec §9.6)."""

    feedback_status: str = ""
    has_report: bool = False
```

- [ ] **Step 5: Add FeedbackStatus enum to service/enums.py and export FeedbackReceived**

In `e2e_agent/service/enums.py`, add:

Also in `e2e_agent/__init__.py`, add `FeedbackReceived` to the import from `e2e_agent.events` and to `__all__`:

```python
from e2e_agent.events import Event, EventBus, FeedbackReceived
```

And in `__all__`, add `"FeedbackReceived"` (alphabetically after `"FailureSummary"`).

In `e2e_agent/service/enums.py`, add:

```python
class FeedbackStatus(StrEnum):
    """BYO runner feedback status."""

    PASSED = "passed"
    FAILED = "failed"
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `pytest tests/test_service_config.py -v`
Expected: All PASS

- [ ] **Step 7: Lint and commit**

Run: `ruff check e2e_agent/service/config.py e2e_agent/events.py e2e_agent/service/enums.py && ruff format --check e2e_agent/service/config.py e2e_agent/events.py e2e_agent/service/enums.py`

```bash
git add e2e_agent/service/config.py e2e_agent/events.py e2e_agent/service/enums.py tests/test_service_config.py
git commit -m "feat(p3-m8): add BYO config fields, FeedbackReceived event, FeedbackStatus enum"
```

---

### Task 3: GitHub Actions workflow template

**Files:**
- Create: `e2e_agent/service/byo/workflow.py`
- Test: `tests/test_byo_workflow.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_byo_workflow.py
"""Tests for BYO GitHub Actions workflow generation (spec §9.6)."""

from __future__ import annotations

import yaml


class TestGenerateWorkflow:
    def test_returns_valid_yaml(self):
        from e2e_agent.service.byo.workflow import generate_workflow

        content = generate_workflow(
            job_id="abc-123",
            callback_url="https://api.example.com/api/jobs/abc-123/feedback",
            branch="e2e-agent/abc-123",
        )
        parsed = yaml.safe_load(content)
        assert isinstance(parsed, dict)

    def test_triggers_on_push_to_branch(self):
        from e2e_agent.service.byo.workflow import generate_workflow

        content = generate_workflow(
            job_id="abc-123",
            callback_url="https://api.example.com/api/jobs/abc-123/feedback",
            branch="e2e-agent/abc-123",
        )
        parsed = yaml.safe_load(content)
        assert "e2e-agent/abc-123" in parsed["on"]["push"]["branches"]

    def test_has_playwright_run_step(self):
        from e2e_agent.service.byo.workflow import generate_workflow

        content = generate_workflow(
            job_id="j1",
            callback_url="https://api.example.com/api/jobs/j1/feedback",
            branch="e2e-agent/j1",
        )
        parsed = yaml.safe_load(content)
        steps = parsed["jobs"]["e2e-tests"]["steps"]
        step_names = [s.get("name", "") for s in steps]
        assert any("Playwright" in n or "playwright" in n for n in step_names)

    def test_has_callback_step_with_url(self):
        from e2e_agent.service.byo.workflow import generate_workflow

        url = "https://api.example.com/api/jobs/j1/feedback"
        content = generate_workflow(
            job_id="j1",
            callback_url=url,
            branch="e2e-agent/j1",
        )
        assert url in content

    def test_references_signing_secret(self):
        from e2e_agent.service.byo.workflow import generate_workflow

        content = generate_workflow(
            job_id="j1",
            callback_url="https://example.com/api/jobs/j1/feedback",
            branch="e2e-agent/j1",
        )
        assert "E2E_AGENT_SIGNING_KEY" in content

    def test_workflow_name_includes_job_id(self):
        from e2e_agent.service.byo.workflow import generate_workflow

        content = generate_workflow(
            job_id="job-42",
            callback_url="https://example.com/api/jobs/job-42/feedback",
            branch="e2e-agent/job-42",
        )
        parsed = yaml.safe_load(content)
        assert "job-42" in parsed["name"]

    def test_custom_test_command(self):
        from e2e_agent.service.byo.workflow import generate_workflow

        content = generate_workflow(
            job_id="j1",
            callback_url="https://example.com/api/jobs/j1/feedback",
            branch="e2e-agent/j1",
            test_command="pnpm exec playwright test --reporter=json",
        )
        assert "pnpm exec playwright test --reporter=json" in content
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_byo_workflow.py -v`
Expected: FAIL — `ModuleNotFoundError` or `ImportError`

- [ ] **Step 3: Implement workflow template generator**

```python
# e2e_agent/service/byo/workflow.py
"""GitHub Actions workflow template for BYO runner mode (spec §9.6)."""

from __future__ import annotations

_WORKFLOW_TEMPLATE = """\
name: "e2e-agent tests ({job_id})"
on:
  push:
    branches:
      - "{branch}"

permissions:
  contents: read

jobs:
  e2e-tests:
    runs-on: ubuntu-latest
    timeout-minutes: 30
    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-node@v4
        with:
          node-version: "22"

      - name: Install dependencies
        run: |
          if [ -f pnpm-lock.yaml ]; then
            corepack enable && pnpm install
          else
            npm ci
          fi

      - name: Install Playwright browsers
        run: npx playwright install --with-deps chromium

      - name: Run Playwright tests
        id: tests
        continue-on-error: true
        run: {test_command}

      - name: Report results to e2e-agent
        if: always()
        env:
          E2E_AGENT_SIGNING_KEY: ${{{{ secrets.E2E_AGENT_SIGNING_KEY }}}}
          CALLBACK_URL: "{callback_url}"
        run: |
          if [ "${{{{ steps.tests.outcome }}}}" = "success" ]; then
            STATUS="passed"
          else
            STATUS="failed"
          fi
          BODY='{{"status":"'"$STATUS"'","report":{{}}}}'
          TIMESTAMP=$(date +%s)
          SIGNATURE=$(echo -n "$TIMESTAMP.$BODY" | openssl dgst -sha256 -hmac "$E2E_AGENT_SIGNING_KEY" | sed 's/^.* //')
          curl -s -X POST "$CALLBACK_URL" \\
            -H "Content-Type: application/json" \\
            -H "X-E2E-Agent-Signature: t=$TIMESTAMP,v=$SIGNATURE" \\
            -d "$BODY"
"""


def generate_workflow(
    *,
    job_id: str,
    callback_url: str,
    branch: str,
    test_command: str = "npx playwright test --reporter=json",
) -> str:
    """Generate a GitHub Actions workflow YAML for BYO runner mode."""
    return _WORKFLOW_TEMPLATE.format(
        job_id=job_id,
        callback_url=callback_url,
        branch=branch,
        test_command=test_command,
    )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_byo_workflow.py -v`
Expected: All 7 tests PASS

- [ ] **Step 5: Lint and commit**

Run: `ruff check e2e_agent/service/byo/workflow.py tests/test_byo_workflow.py && ruff format --check e2e_agent/service/byo/workflow.py tests/test_byo_workflow.py`

```bash
git add e2e_agent/service/byo/workflow.py tests/test_byo_workflow.py
git commit -m "feat(p3-m8): add BYO GitHub Actions workflow template"
```

---

### Task 4: GitHub API client protocol + stub

**Files:**
- Create: `e2e_agent/service/byo/github_client.py`
- Test: `tests/test_byo_github_client.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_byo_github_client.py
"""Tests for GitHub API client (spec §9.6 — repo secrets + PR creation)."""

from __future__ import annotations

import pytest


class TestGitHubClientProtocol:
    def test_stub_satisfies_protocol(self):
        from e2e_agent.service.byo.github_client import GitHubClient, StubGitHubClient

        client = StubGitHubClient()
        assert isinstance(client, GitHubClient)


class TestStubGitHubClient:
    @pytest.mark.asyncio
    async def test_create_repo_secret(self):
        from e2e_agent.service.byo.github_client import StubGitHubClient

        client = StubGitHubClient()
        await client.create_repo_secret(
            owner="acme",
            repo="webapp",
            secret_name="E2E_AGENT_SIGNING_KEY",
            secret_value="deadbeef" * 8,
            pat="ghp_test",
        )
        assert len(client.secrets) == 1
        assert client.secrets[0]["owner"] == "acme"
        assert client.secrets[0]["repo"] == "webapp"
        assert client.secrets[0]["secret_name"] == "E2E_AGENT_SIGNING_KEY"

    @pytest.mark.asyncio
    async def test_create_pull_request(self):
        from e2e_agent.service.byo.github_client import StubGitHubClient

        client = StubGitHubClient()
        result = await client.create_pull_request(
            owner="acme",
            repo="webapp",
            title="test: add e2e tests",
            body="Generated by e2e-agent",
            head="e2e-agent/job-1",
            base="main",
            pat="ghp_test",
        )
        assert result["number"] == 1
        assert "url" in result
        assert len(client.pull_requests) == 1

    @pytest.mark.asyncio
    async def test_multiple_prs_increment_number(self):
        from e2e_agent.service.byo.github_client import StubGitHubClient

        client = StubGitHubClient()
        r1 = await client.create_pull_request(
            owner="a", repo="b", title="t1", body="", head="h1", base="main", pat="p"
        )
        r2 = await client.create_pull_request(
            owner="a", repo="b", title="t2", body="", head="h2", base="main", pat="p"
        )
        assert r1["number"] == 1
        assert r2["number"] == 2

    @pytest.mark.asyncio
    async def test_get_default_branch(self):
        from e2e_agent.service.byo.github_client import StubGitHubClient

        client = StubGitHubClient()
        branch = await client.get_default_branch(owner="acme", repo="webapp", pat="ghp_test")
        assert branch == "main"


class TestParseGitUrl:
    def test_https_url(self):
        from e2e_agent.service.byo.github_client import parse_github_url

        owner, repo = parse_github_url("https://github.com/acme/webapp.git")
        assert owner == "acme"
        assert repo == "webapp"

    def test_https_url_no_git_suffix(self):
        from e2e_agent.service.byo.github_client import parse_github_url

        owner, repo = parse_github_url("https://github.com/acme/webapp")
        assert owner == "acme"
        assert repo == "webapp"

    def test_ssh_url(self):
        from e2e_agent.service.byo.github_client import parse_github_url

        owner, repo = parse_github_url("git@github.com:acme/webapp.git")
        assert owner == "acme"
        assert repo == "webapp"

    def test_invalid_url_raises(self):
        from e2e_agent.service.byo.github_client import parse_github_url

        with pytest.raises(ValueError, match="Cannot parse"):
            parse_github_url("not-a-git-url")
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_byo_github_client.py -v`
Expected: FAIL — `ImportError`

- [ ] **Step 3: Implement GitHub client**

```python
# e2e_agent/service/byo/github_client.py
"""GitHub REST API client for BYO runner mode (spec §9.6)."""

from __future__ import annotations

import re
from typing import Protocol, runtime_checkable


@runtime_checkable
class GitHubClient(Protocol):
    """Contract for GitHub API operations needed by BYO runner."""

    async def create_repo_secret(
        self,
        owner: str,
        repo: str,
        secret_name: str,
        secret_value: str,
        pat: str,
    ) -> None: ...

    async def create_pull_request(
        self,
        owner: str,
        repo: str,
        title: str,
        body: str,
        head: str,
        base: str,
        pat: str,
    ) -> dict: ...

    async def get_default_branch(
        self,
        owner: str,
        repo: str,
        pat: str,
    ) -> str: ...


class StubGitHubClient:
    """In-memory stub for testing. Records calls; returns synthetic responses."""

    def __init__(self) -> None:
        self.secrets: list[dict] = []
        self.pull_requests: list[dict] = []
        self._pr_counter = 0

    async def create_repo_secret(
        self,
        owner: str,
        repo: str,
        secret_name: str,
        secret_value: str,
        pat: str,
    ) -> None:
        self.secrets.append(
            {"owner": owner, "repo": repo, "secret_name": secret_name}
        )

    async def create_pull_request(
        self,
        owner: str,
        repo: str,
        title: str,
        body: str,
        head: str,
        base: str,
        pat: str,
    ) -> dict:
        self._pr_counter += 1
        pr = {
            "number": self._pr_counter,
            "url": f"https://github.com/{owner}/{repo}/pull/{self._pr_counter}",
            "title": title,
            "head": head,
            "base": base,
        }
        self.pull_requests.append(pr)
        return pr

    async def get_default_branch(
        self,
        owner: str,
        repo: str,
        pat: str,
    ) -> str:
        return "main"


_HTTPS_RE = re.compile(r"https?://github\.com/([^/]+)/([^/.]+?)(?:\.git)?/?$")
_SSH_RE = re.compile(r"git@github\.com:([^/]+)/([^/.]+?)(?:\.git)?$")


def parse_github_url(git_url: str) -> tuple[str, str]:
    """Extract (owner, repo) from a GitHub HTTPS or SSH URL."""
    for pattern in (_HTTPS_RE, _SSH_RE):
        m = pattern.match(git_url)
        if m:
            return m.group(1), m.group(2)
    raise ValueError(f"Cannot parse GitHub URL: {git_url}")
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_byo_github_client.py -v`
Expected: All 8 tests PASS

- [ ] **Step 5: Lint and commit**

Run: `ruff check e2e_agent/service/byo/github_client.py tests/test_byo_github_client.py && ruff format --check e2e_agent/service/byo/github_client.py tests/test_byo_github_client.py`

```bash
git add e2e_agent/service/byo/github_client.py tests/test_byo_github_client.py
git commit -m "feat(p3-m8): add GitHub API client protocol and stub for BYO mode"
```

---

### Task 5: BYO job creation wiring (signing key on job create)

**Files:**
- Modify: `e2e_agent/service/routers/projects.py`
- Test: `tests/test_api_byo_jobs.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_api_byo_jobs.py
"""Tests for BYO-specific job creation (spec §9.6 — signing key generation)."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from e2e_agent.service.models import Job, PAT, Project


@pytest.fixture
async def byo_project(api_app, api_user):
    """Create a project with runner_mode=byo."""
    user, token = api_user
    async with api_app.state.session_factory() as session:
        project = Project(
            user_id=user.id,
            git_url="https://github.com/acme/webapp.git",
            base_url="https://webapp.example.com",
            runner_mode="byo",
        )
        session.add(project)
        await session.flush()
        from e2e_agent.service.auth.vault import PATVault

        vault = PATVault(api_app.state.config.secret_key)
        ct, kid = vault.encrypt("ghp_test_pat")
        pat = PAT(
            user_id=user.id,
            project_id=project.id,
            ciphertext=ct,
            key_id=kid,
        )
        session.add(pat)
        await session.commit()
        await session.refresh(project)
    return project, token


@pytest.fixture
async def managed_project(api_app, api_user):
    """Create a project with runner_mode=managed."""
    user, token = api_user
    async with api_app.state.session_factory() as session:
        project = Project(
            user_id=user.id,
            git_url="https://github.com/acme/other.git",
            base_url="https://other.example.com",
            runner_mode="managed",
        )
        session.add(project)
        await session.flush()
        from e2e_agent.service.auth.vault import PATVault

        vault = PATVault(api_app.state.config.secret_key)
        ct, kid = vault.encrypt("ghp_managed_pat")
        pat = PAT(
            user_id=user.id,
            project_id=project.id,
            ciphertext=ct,
            key_id=kid,
        )
        session.add(pat)
        await session.commit()
        await session.refresh(project)
    return project, token


class TestByoJobCreation:
    @pytest.mark.asyncio
    async def test_byo_job_gets_signing_key(self, api_app, api_client, byo_project):
        project, token = byo_project
        from tests.conftest import auth_headers

        resp = await api_client.post(
            f"/api/projects/{project.id}/jobs",
            json={"mode": "run"},
            headers=auth_headers(token),
        )
        assert resp.status_code == 201
        job_id = resp.json()["id"]
        async with api_app.state.session_factory() as session:
            job = await session.get(Job, uuid.UUID(job_id))
            assert job is not None
            assert job.feedback_signing_key is not None
            assert len(job.feedback_signing_key) == 64

    @pytest.mark.asyncio
    async def test_managed_job_no_signing_key(self, api_app, api_client, managed_project):
        project, token = managed_project
        from tests.conftest import auth_headers

        resp = await api_client.post(
            f"/api/projects/{project.id}/jobs",
            json={"mode": "run"},
            headers=auth_headers(token),
        )
        assert resp.status_code == 201
        job_id = resp.json()["id"]
        async with api_app.state.session_factory() as session:
            job = await session.get(Job, uuid.UUID(job_id))
            assert job is not None
            assert job.feedback_signing_key is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_api_byo_jobs.py -v`
Expected: FAIL — BYO job has no signing key

- [ ] **Step 3: Modify projects router to generate signing key for BYO jobs**

In `e2e_agent/service/routers/projects.py`, modify the `create_job` function. After `job = Job(...)` and before `db.add(job)`, add:

```python
    if project.runner_mode == "byo":
        from e2e_agent.service.byo.keys import generate_signing_key

        job.feedback_signing_key = generate_signing_key()
```

The full modified block (lines ~116-123 of projects.py):

```python
    job = Job(
        project_id=project.id,
        mode=body.mode,
        prompt=body.prompt,
        scope=body.scope,
        force_rerun=body.force_rerun,
    )
    if project.runner_mode == "byo":
        from e2e_agent.service.byo.keys import generate_signing_key

        job.feedback_signing_key = generate_signing_key()
    db.add(job)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_api_byo_jobs.py -v`
Expected: All 2 tests PASS

- [ ] **Step 5: Run full test suite to check for regressions**

Run: `pytest tests/test_api_*.py -v --tb=short`
Expected: All PASS

- [ ] **Step 6: Lint and commit**

Run: `ruff check e2e_agent/service/routers/projects.py tests/test_api_byo_jobs.py && ruff format --check e2e_agent/service/routers/projects.py tests/test_api_byo_jobs.py`

```bash
git add e2e_agent/service/routers/projects.py tests/test_api_byo_jobs.py
git commit -m "feat(p3-m8): generate signing key for BYO project jobs"
```

---

### Task 6: BYO dispatch logic

**Files:**
- Create: `e2e_agent/service/byo/dispatch.py`
- Test: `tests/test_byo_dispatch.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_byo_dispatch.py
"""Tests for BYO dispatch: author tests in sandbox, push PR with workflow (spec §9.6)."""

from __future__ import annotations

import pytest

from e2e_agent.events import EventBus, FeedbackReceived, PullRequestOpened
from e2e_agent.service.byo.github_client import StubGitHubClient
from e2e_agent.service.orchestrator.stub_backend import StubSandboxBackend
from e2e_agent.service.orchestrator.types import SandboxConfig


@pytest.fixture
def byo_deps():
    """Common dependencies for BYO dispatch tests."""
    return {
        "backend": StubSandboxBackend(),
        "sandbox_config": SandboxConfig(),
        "github_client": StubGitHubClient(),
        "bus": EventBus(job_id="byo-job-1"),
    }


class TestByoDispatch:
    @pytest.mark.asyncio
    async def test_creates_pr(self, byo_deps):
        from e2e_agent.service.byo.dispatch import byo_dispatch

        events = []
        byo_deps["bus"].subscribe(lambda e: events.append(e))

        await byo_dispatch(
            job_id="byo-job-1",
            bus=byo_deps["bus"],
            backend=byo_deps["backend"],
            sandbox_config=byo_deps["sandbox_config"],
            github_client=byo_deps["github_client"],
            git_url="https://github.com/acme/webapp.git",
            signing_key="aa" * 32,
            callback_url="https://api.example.com/api/jobs/byo-job-1/feedback",
        )
        gh = byo_deps["github_client"]
        assert len(gh.pull_requests) == 1
        assert gh.pull_requests[0]["head"] == "e2e-agent/byo-job-1"

    @pytest.mark.asyncio
    async def test_creates_repo_secret(self, byo_deps):
        from e2e_agent.service.byo.dispatch import byo_dispatch

        await byo_dispatch(
            job_id="byo-job-1",
            bus=byo_deps["bus"],
            backend=byo_deps["backend"],
            sandbox_config=byo_deps["sandbox_config"],
            github_client=byo_deps["github_client"],
            git_url="https://github.com/acme/webapp.git",
            signing_key="bb" * 32,
            callback_url="https://api.example.com/api/jobs/byo-job-1/feedback",
        )
        gh = byo_deps["github_client"]
        assert len(gh.secrets) == 1
        assert gh.secrets[0]["secret_name"] == "E2E_AGENT_SIGNING_KEY"

    @pytest.mark.asyncio
    async def test_emits_pull_request_opened(self, byo_deps):
        from e2e_agent.service.byo.dispatch import byo_dispatch

        events = []
        byo_deps["bus"].subscribe(lambda e: events.append(e))

        await byo_dispatch(
            job_id="byo-job-1",
            bus=byo_deps["bus"],
            backend=byo_deps["backend"],
            sandbox_config=byo_deps["sandbox_config"],
            github_client=byo_deps["github_client"],
            git_url="https://github.com/acme/webapp.git",
            signing_key="cc" * 32,
            callback_url="https://api.example.com/api/jobs/byo-job-1/feedback",
        )
        pr_events = [e for e in events if isinstance(e, PullRequestOpened)]
        assert len(pr_events) == 1
        assert pr_events[0].number == 1

    @pytest.mark.asyncio
    async def test_sandbox_teardown_on_success(self, byo_deps):
        from e2e_agent.service.byo.dispatch import byo_dispatch

        await byo_dispatch(
            job_id="byo-job-1",
            bus=byo_deps["bus"],
            backend=byo_deps["backend"],
            sandbox_config=byo_deps["sandbox_config"],
            github_client=byo_deps["github_client"],
            git_url="https://github.com/acme/webapp.git",
            signing_key="dd" * 32,
            callback_url="https://api.example.com/api/jobs/byo-job-1/feedback",
        )
        assert len(byo_deps["backend"]._sandboxes) == 0  # cleaned up

    @pytest.mark.asyncio
    async def test_with_custom_mode_and_prompt(self, byo_deps):
        from e2e_agent.service.byo.dispatch import byo_dispatch

        await byo_dispatch(
            job_id="byo-job-2",
            bus=byo_deps["bus"],
            backend=byo_deps["backend"],
            sandbox_config=byo_deps["sandbox_config"],
            github_client=byo_deps["github_client"],
            git_url="https://github.com/acme/webapp.git",
            signing_key="ee" * 32,
            callback_url="https://api.example.com/api/jobs/byo-job-2/feedback",
            mode="repair",
            prompt="Fix the login test",
        )
        gh = byo_deps["github_client"]
        assert len(gh.pull_requests) == 1
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_byo_dispatch.py -v`
Expected: FAIL — `ImportError`

- [ ] **Step 3: Implement BYO dispatch**

```python
# e2e_agent/service/byo/dispatch.py
"""BYO job dispatch: author tests in sandbox, push PR with workflow (spec §9.6)."""

from __future__ import annotations

import time

from e2e_agent.events import EventBus, PullRequestOpened
from e2e_agent.service.byo.github_client import GitHubClient, parse_github_url
from e2e_agent.service.byo.workflow import generate_workflow
from e2e_agent.service.orchestrator.backend import SandboxBackend
from e2e_agent.service.orchestrator.lifecycle import SandboxLifecycle
from e2e_agent.service.orchestrator.types import SandboxConfig


async def byo_dispatch(
    *,
    job_id: str,
    bus: EventBus,
    backend: SandboxBackend,
    sandbox_config: SandboxConfig,
    github_client: GitHubClient,
    git_url: str,
    signing_key: str,
    callback_url: str,
    pat: str | None = None,
    mode: str = "run",
    prompt: str | None = None,
    scope: list[str] | None = None,
    env_vars: dict[str, str] | None = None,
) -> dict:
    """Run BYO dispatch: author tests in sandbox, push branch with workflow, open PR.

    Returns the PR metadata dict (number, url).
    """
    owner, repo = parse_github_url(git_url)
    branch = f"e2e-agent/{job_id}"
    lifecycle = SandboxLifecycle(backend=backend, config=sandbox_config)

    info = await lifecycle.allocate(job_id, bus)
    sandbox_id = info.sandbox_id
    try:
        await lifecycle.clone_repo(sandbox_id, git_url, pat=pat)
        await lifecycle.install_deps(sandbox_id)
        if env_vars:
            await lifecycle.write_env(sandbox_id, env_vars)

        await lifecycle.run_agent(sandbox_id, mode=mode, prompt=prompt, scope=scope)

        workflow_content = generate_workflow(
            job_id=job_id,
            callback_url=callback_url,
            branch=branch,
        )
        await backend.exec_command(
            sandbox_id,
            ["mkdir", "-p", "/workspace/.github/workflows"],
            cwd="/workspace",
        )
        await backend.write_file(
            sandbox_id,
            "/workspace/.github/workflows/e2e-agent.yml",
            workflow_content.encode(),
        )

        await lifecycle.create_branch_and_push(sandbox_id, job_id)
    finally:
        await lifecycle.teardown(sandbox_id, bus)

    default_branch = await github_client.get_default_branch(
        owner=owner, repo=repo, pat=pat or ""
    )

    await github_client.create_repo_secret(
        owner=owner,
        repo=repo,
        secret_name="E2E_AGENT_SIGNING_KEY",
        secret_value=signing_key,
        pat=pat or "",
    )

    pr = await github_client.create_pull_request(
        owner=owner,
        repo=repo,
        title=f"test: add e2e tests (job {job_id})",
        body=f"Generated by e2e-agent (job `{job_id}`).\n\nCI will run tests and report back.",
        head=branch,
        base=default_branch,
        pat=pat or "",
    )

    bus.emit(
        PullRequestOpened(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent="coordinator",
            timestamp=time.time(),
            level="info",
            url=pr["url"],
            number=pr["number"],
        )
    )

    return pr
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_byo_dispatch.py -v`
Expected: All 5 tests PASS

- [ ] **Step 5: Lint and commit**

Run: `ruff check e2e_agent/service/byo/dispatch.py tests/test_byo_dispatch.py && ruff format --check e2e_agent/service/byo/dispatch.py tests/test_byo_dispatch.py`

```bash
git add e2e_agent/service/byo/dispatch.py tests/test_byo_dispatch.py
git commit -m "feat(p3-m8): add BYO dispatch logic with sandbox + PR + workflow"
```

---

### Task 7: Wire BYO dispatch into workers

**Files:**
- Modify: `e2e_agent/service/workers/actors.py`
- Test: `tests/test_byo_worker_dispatch.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_byo_worker_dispatch.py
"""Tests for BYO path in execute_job (spec §9.6)."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from e2e_agent.service.enums import JobStatus
from e2e_agent.service.models import Job, PAT, Project


@pytest.fixture
async def byo_job_setup(api_app, api_user):
    """Create a BYO project and job in the database."""
    user, _ = api_user
    async with api_app.state.session_factory() as session:
        project = Project(
            user_id=user.id,
            git_url="https://github.com/acme/webapp.git",
            base_url="https://webapp.example.com",
            runner_mode="byo",
        )
        session.add(project)
        await session.flush()
        from e2e_agent.service.auth.vault import PATVault

        vault = PATVault(api_app.state.config.secret_key)
        ct, kid = vault.encrypt("ghp_test")
        pat = PAT(
            user_id=user.id,
            project_id=project.id,
            ciphertext=ct,
            key_id=kid,
        )
        session.add(pat)
        job = Job(
            project_id=project.id,
            mode="run",
            status="queued",
            feedback_signing_key="aa" * 32,
        )
        session.add(job)
        await session.commit()
        await session.refresh(job)
        await session.refresh(project)
    return str(job.id), api_app


class TestByoWorkerDispatch:
    @pytest.mark.asyncio
    async def test_byo_job_marked_awaiting_feedback(self, byo_job_setup):
        from e2e_agent.service.byo.github_client import StubGitHubClient
        from e2e_agent.service.orchestrator.stub_backend import StubSandboxBackend
        from e2e_agent.service.workers.actors import execute_job

        job_id, app = byo_job_setup
        await execute_job(
            job_id,
            session_factory=app.state.session_factory,
            redis=app.state.redis,
            config=app.state.config,
            github_client=StubGitHubClient(),
            sandbox_backend=StubSandboxBackend(),
        )
        async with app.state.session_factory() as session:
            job = await session.get(Job, uuid.UUID(job_id))
            assert job.status == JobStatus.AWAITING_FEEDBACK

    @pytest.mark.asyncio
    async def test_managed_job_not_affected(self, api_app, api_user):
        """Managed jobs still use the default run_fn path."""
        user, _ = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://github.com/acme/managed.git",
                base_url="https://managed.example.com",
                runner_mode="managed",
            )
            session.add(project)
            await session.flush()
            from e2e_agent.service.auth.vault import PATVault

            vault = PATVault(api_app.state.config.secret_key)
            ct, kid = vault.encrypt("ghp_managed")
            pat = PAT(
                user_id=user.id,
                project_id=project.id,
                ciphertext=ct,
                key_id=kid,
            )
            session.add(pat)
            job = Job(project_id=project.id, mode="run", status="queued")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)

        from e2e_agent.service.workers.actors import execute_job

        await execute_job(
            job_id,
            session_factory=api_app.state.session_factory,
            redis=api_app.state.redis,
            config=api_app.state.config,
        )
        async with api_app.state.session_factory() as session:
            job = await session.get(Job, uuid.UUID(job_id))
            assert job.status == JobStatus.COMPLETED
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_byo_worker_dispatch.py -v`
Expected: FAIL — `execute_job` doesn't accept `github_client` or handle BYO

- [ ] **Step 3: Modify execute_job to handle BYO dispatch**

In `e2e_agent/service/workers/actors.py`, modify `execute_job` signature and body:

Add `github_client` and `sandbox_backend` parameters:

```python
async def execute_job(
    job_id: str,
    *,
    session_factory: async_sessionmaker[AsyncSession],
    redis: AsyncRedis,
    config: ServiceConfig,
    run_fn: RunFn | None = None,
    github_client: object | None = None,
    sandbox_backend: object | None = None,
) -> None:
```

After the `mark_running` call and before `bus = EventBus(...)`, load the runner_mode:

```python
        await mark_running(session, job_id)
        mode = job_row.mode
        runner_mode = project_row.runner_mode
        signing_key = job_row.feedback_signing_key
        git_url = project_row.git_url
```

In the `try` block, after `bus.emit(JobStarted(...))`, replace the `if run_fn is not None: await run_fn(bus)` section with:

```python
        if runner_mode == "byo" and signing_key:
            from datetime import UTC, datetime

            from e2e_agent.service.byo.dispatch import byo_dispatch
            from e2e_agent.service.orchestrator.wiring import sandbox_config_from_service

            sb_config = sandbox_config_from_service(config)
            callback_url = (
                f"{config.byo_callback_base_url}/api/jobs/{job_id}/feedback"
                if config.byo_callback_base_url
                else f"http://localhost:8000/api/jobs/{job_id}/feedback"
            )

            # Load PAT for GitHub API calls
            pat_value: str | None = None
            async with session_factory() as session:
                from e2e_agent.service.auth.vault import PATVault
                from e2e_agent.service.models import PAT

                pat_stmt = select(PAT).where(PAT.project_id == uuid.UUID(str(project_row.id)))
                pat_result = await session.execute(pat_stmt)
                pat_row = pat_result.scalar_one_or_none()
                if pat_row:
                    vault = PATVault(config.secret_key)
                    pat_value = vault.decrypt(pat_row.ciphertext, pat_row.key_id)

            # NOTE: In production, replace sandbox_backend with DockerBackend
            # from e2e_agent.service.orchestrator.docker_backend import DockerBackend
            # For now, accept injected backend or fall back to stub for testing.
            from e2e_agent.service.orchestrator.stub_backend import StubSandboxBackend

            effective_backend = sandbox_backend if sandbox_backend is not None else StubSandboxBackend()

            from e2e_agent.service.byo.github_client import StubGitHubClient

            effective_gh = github_client if github_client is not None else StubGitHubClient()

            await byo_dispatch(
                job_id=job_id,
                bus=bus,
                backend=effective_backend,
                sandbox_config=sb_config,
                github_client=effective_gh,
                git_url=git_url,
                signing_key=signing_key,
                callback_url=callback_url,
                pat=pat_value,
                mode=mode,
                prompt=job_row.prompt,
            )

            async with session_factory() as session:
                from e2e_agent.service.enums import JobStatus as _JS

                stmt = select(Job).where(Job.id == uuid.UUID(job_id))
                result = await session.execute(stmt)
                j = result.scalar_one()
                j.status = _JS.AWAITING_FEEDBACK
                j.completed_at = datetime.now(UTC)
                await session.commit()
        elif run_fn is not None:
            await run_fn(bus)
```

Also remove the unconditional `mark_completed` after the run block — move it inside the `elif` and the default `else`:

The full try block becomes:

```python
    try:
        bus.emit(JobStarted(...))

        if runner_mode == "byo" and signing_key:
            # BYO path: author tests, push PR, await feedback
            ...
            # Mark awaiting_feedback instead of completed
            async with session_factory() as session:
                ...
        elif run_fn is not None:
            await run_fn(bus)
            async with session_factory() as session:
                await mark_completed(session, job_id)
        else:
            async with session_factory() as session:
                await mark_completed(session, job_id)

        if runner_mode != "byo":
            bus.emit(JobCompleted(...))
```

Add the necessary import at the top:

```python
import uuid

from sqlalchemy import select
from e2e_agent.service.models import Job
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_byo_worker_dispatch.py -v`
Expected: All 2 tests PASS

- [ ] **Step 5: Run existing worker tests for regressions**

Run: `pytest tests/ -k "worker or actors" -v --tb=short`
Expected: All PASS

- [ ] **Step 6: Lint and commit**

Run: `ruff check e2e_agent/service/workers/actors.py tests/test_byo_worker_dispatch.py && ruff format --check e2e_agent/service/workers/actors.py tests/test_byo_worker_dispatch.py`

```bash
git add e2e_agent/service/workers/actors.py tests/test_byo_worker_dispatch.py
git commit -m "feat(p3-m8): wire BYO dispatch into execute_job worker"
```

---

### Task 8: Enhanced feedback endpoint + FeedbackReceived event

**Files:**
- Modify: `e2e_agent/service/routers/jobs.py`
- Test: `tests/test_api_byo_feedback.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_api_byo_feedback.py
"""Tests for enhanced BYO feedback endpoint (spec §9.6)."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import uuid

import pytest
from sqlalchemy import select

from e2e_agent.service.enums import JobStatus
from e2e_agent.service.models import EventRow, Job, PAT, Project


@pytest.fixture
async def byo_awaiting_job(api_app, api_user):
    """A BYO job in awaiting_feedback state with a signing key."""
    user, token = api_user
    signing_key = "aa" * 32
    async with api_app.state.session_factory() as session:
        project = Project(
            user_id=user.id,
            git_url="https://github.com/acme/webapp.git",
            base_url="https://webapp.example.com",
            runner_mode="byo",
        )
        session.add(project)
        await session.flush()
        from e2e_agent.service.auth.vault import PATVault

        vault = PATVault(api_app.state.config.secret_key)
        ct, kid = vault.encrypt("ghp_test")
        pat = PAT(user_id=user.id, project_id=project.id, ciphertext=ct, key_id=kid)
        session.add(pat)
        job = Job(
            project_id=project.id,
            mode="run",
            status=JobStatus.AWAITING_FEEDBACK,
            feedback_signing_key=signing_key,
        )
        session.add(job)
        await session.commit()
        await session.refresh(job)
    return job, signing_key, api_app


def _sign(body: bytes, key: str, ts: int | None = None) -> str:
    ts = ts or int(time.time())
    mac = hmac.new(key.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={ts},v={mac}"


class TestFeedbackEndpoint:
    @pytest.mark.asyncio
    async def test_passed_feedback_completes_job(self, api_client, byo_awaiting_job):
        job, key, app = byo_awaiting_job
        body = json.dumps({"status": "passed"}).encode()
        sig = _sign(body, key)
        resp = await api_client.post(
            f"/api/jobs/{job.id}/feedback",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-E2E-Agent-Signature": sig,
            },
        )
        assert resp.status_code == 200
        async with app.state.session_factory() as session:
            j = await session.get(Job, job.id)
            assert j.status == JobStatus.COMPLETED

    @pytest.mark.asyncio
    async def test_failed_feedback_keeps_awaiting(self, api_client, byo_awaiting_job):
        job, key, app = byo_awaiting_job
        body = json.dumps({"status": "failed", "report": {"errors": 2}}).encode()
        sig = _sign(body, key)
        resp = await api_client.post(
            f"/api/jobs/{job.id}/feedback",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-E2E-Agent-Signature": sig,
            },
        )
        assert resp.status_code == 200
        async with app.state.session_factory() as session:
            j = await session.get(Job, job.id)
            assert j.status == JobStatus.AWAITING_FEEDBACK

    @pytest.mark.asyncio
    async def test_feedback_persists_event(self, api_client, byo_awaiting_job):
        job, key, app = byo_awaiting_job
        body = json.dumps({"status": "passed"}).encode()
        sig = _sign(body, key)
        await api_client.post(
            f"/api/jobs/{job.id}/feedback",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-E2E-Agent-Signature": sig,
            },
        )
        async with app.state.session_factory() as session:
            result = await session.execute(
                select(EventRow).where(
                    EventRow.job_id == job.id,
                    EventRow.type == "FeedbackReceived",
                )
            )
            event = result.scalar_one_or_none()
            assert event is not None
            assert event.payload_json["feedback_status"] == "passed"

    @pytest.mark.asyncio
    async def test_passed_feedback_persists_job_completed_event(self, api_client, byo_awaiting_job):
        job, key, app = byo_awaiting_job
        body = json.dumps({"status": "passed"}).encode()
        sig = _sign(body, key)
        await api_client.post(
            f"/api/jobs/{job.id}/feedback",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-E2E-Agent-Signature": sig,
            },
        )
        async with app.state.session_factory() as session:
            result = await session.execute(
                select(EventRow).where(
                    EventRow.job_id == job.id,
                    EventRow.type == "JobCompleted",
                )
            )
            event = result.scalar_one_or_none()
            assert event is not None

    @pytest.mark.asyncio
    async def test_missing_signature_rejected(self, api_client, byo_awaiting_job):
        job, _, _ = byo_awaiting_job
        resp = await api_client.post(
            f"/api/jobs/{job.id}/feedback",
            content=json.dumps({"status": "passed"}).encode(),
            headers={"Content-Type": "application/json"},
        )
        assert resp.status_code == 401

    @pytest.mark.asyncio
    async def test_expired_signature_rejected(self, api_client, byo_awaiting_job):
        job, key, _ = byo_awaiting_job
        body = json.dumps({"status": "passed"}).encode()
        sig = _sign(body, key, ts=int(time.time()) - 700)
        resp = await api_client.post(
            f"/api/jobs/{job.id}/feedback",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-E2E-Agent-Signature": sig,
            },
        )
        assert resp.status_code == 401
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_api_byo_feedback.py -v`
Expected: Some fail — event persistence doesn't exist yet

- [ ] **Step 3: Enhance the feedback endpoint in jobs.py**

Replace the `submit_feedback` function in `e2e_agent/service/routers/jobs.py`:

```python
@jobs_router.post("/jobs/{job_id}/feedback")
async def submit_feedback(
    request: Request,
    job_id: uuid.UUID,
    db: DbDep,
) -> dict:
    body = await request.body()
    signature = request.headers.get("X-E2E-Agent-Signature")
    if not signature:
        raise HTTPException(status_code=401, detail="missing signature")
    job = await db.get(Job, job_id)
    if job is None or not job.feedback_signing_key:
        raise HTTPException(status_code=404, detail="job not found")
    if not _verify_hmac(body, signature, job.feedback_signing_key.encode()):
        raise HTTPException(status_code=401, detail="invalid signature")
    payload = FeedbackRequest.model_validate_json(body)
    if payload.status == "passed":
        job.status = JobStatus.COMPLETED
    else:
        job.status = JobStatus.AWAITING_FEEDBACK
    job.completed_at = datetime.now(UTC)

    from sqlalchemy import func as sa_func
    from ulid import ULID

    max_seq_result = await db.execute(
        select(sa_func.coalesce(sa_func.max(EventRow.seq), 0)).where(
            EventRow.job_id == job.id
        )
    )
    next_seq = max_seq_result.scalar() + 1

    event_row = EventRow(
        job_id=job.id,
        seq=next_seq,
        event_id=str(ULID()),
        type="FeedbackReceived",
        payload_json={
            "feedback_status": payload.status,
            "has_report": payload.report is not None,
        },
    )
    db.add(event_row)

    if payload.status == "passed":
        next_seq += 1
        completed_row = EventRow(
            job_id=job.id,
            seq=next_seq,
            event_id=str(ULID()),
            type="JobCompleted",
            payload_json={},
        )
        db.add(completed_row)

    await db.commit()

    redis = request.app.state.redis
    import json as _json

    await redis.publish(
        f"events:{job_id}",
        _json.dumps({"type": "FeedbackReceived", "feedback_status": payload.status}),
    )

    return {"status": "accepted"}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_api_byo_feedback.py -v`
Expected: All 5 tests PASS

- [ ] **Step 5: Lint and commit**

Run: `ruff check e2e_agent/service/routers/jobs.py tests/test_api_byo_feedback.py && ruff format --check e2e_agent/service/routers/jobs.py tests/test_api_byo_feedback.py`

```bash
git add e2e_agent/service/routers/jobs.py tests/test_api_byo_feedback.py
git commit -m "feat(p3-m8): enhance feedback endpoint with event persistence"
```

---

### Task 9: BYO feedback timeout background task

**Files:**
- Create: `e2e_agent/service/byo/timeout.py`
- Test: `tests/test_byo_timeout.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_byo_timeout.py
"""Tests for BYO feedback timeout task (spec §9.6 — 30 min default)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from e2e_agent.service.enums import JobStatus
from e2e_agent.service.models import Job, PAT, Project


@pytest.fixture
async def timeout_setup(api_app, api_user):
    """Create BYO jobs: one stale (awaiting > timeout), one fresh."""
    user, _ = api_user
    async with api_app.state.session_factory() as session:
        project = Project(
            user_id=user.id,
            git_url="https://github.com/acme/webapp.git",
            base_url="https://webapp.example.com",
            runner_mode="byo",
        )
        session.add(project)
        await session.flush()
        from e2e_agent.service.auth.vault import PATVault

        vault = PATVault(api_app.state.config.secret_key)
        ct, kid = vault.encrypt("ghp_test")
        session.add(
            PAT(user_id=user.id, project_id=project.id, ciphertext=ct, key_id=kid)
        )
        stale_job = Job(
            project_id=project.id,
            mode="run",
            status=JobStatus.AWAITING_FEEDBACK,
            feedback_signing_key="aa" * 32,
            completed_at=datetime.now(UTC) - timedelta(seconds=3600),
        )
        fresh_job = Job(
            project_id=project.id,
            mode="run",
            status=JobStatus.AWAITING_FEEDBACK,
            feedback_signing_key="bb" * 32,
            completed_at=datetime.now(UTC) - timedelta(seconds=60),
        )
        session.add_all([stale_job, fresh_job])
        await session.commit()
        await session.refresh(stale_job)
        await session.refresh(fresh_job)
    return stale_job.id, fresh_job.id, api_app


class TestExpireStaleByoJobs:
    @pytest.mark.asyncio
    async def test_stale_job_marked_failed(self, timeout_setup):
        from e2e_agent.service.byo.timeout import expire_stale_byo_jobs

        stale_id, _, app = timeout_setup
        count = await expire_stale_byo_jobs(
            session_factory=app.state.session_factory,
            timeout_s=1800,
        )
        assert count == 1
        async with app.state.session_factory() as session:
            job = await session.get(Job, stale_id)
            assert job.status == JobStatus.FAILED

    @pytest.mark.asyncio
    async def test_fresh_job_untouched(self, timeout_setup):
        from e2e_agent.service.byo.timeout import expire_stale_byo_jobs

        _, fresh_id, app = timeout_setup
        await expire_stale_byo_jobs(
            session_factory=app.state.session_factory,
            timeout_s=1800,
        )
        async with app.state.session_factory() as session:
            job = await session.get(Job, fresh_id)
            assert job.status == JobStatus.AWAITING_FEEDBACK

    @pytest.mark.asyncio
    async def test_returns_count_of_expired(self, timeout_setup):
        from e2e_agent.service.byo.timeout import expire_stale_byo_jobs

        _, _, app = timeout_setup
        count = await expire_stale_byo_jobs(
            session_factory=app.state.session_factory,
            timeout_s=1800,
        )
        assert count == 1

    @pytest.mark.asyncio
    async def test_no_stale_jobs(self, timeout_setup):
        from e2e_agent.service.byo.timeout import expire_stale_byo_jobs

        _, _, app = timeout_setup
        count = await expire_stale_byo_jobs(
            session_factory=app.state.session_factory,
            timeout_s=7200,  # 2 hours — nothing is stale
        )
        assert count == 0
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_byo_timeout.py -v`
Expected: FAIL — `ImportError`

- [ ] **Step 3: Implement feedback timeout**

```python
# e2e_agent/service/byo/timeout.py
"""Background task to expire stale BYO jobs awaiting feedback (spec §9.6)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from e2e_agent.service.enums import JobStatus
from e2e_agent.service.models import Job


async def expire_stale_byo_jobs(
    *,
    session_factory: async_sessionmaker[AsyncSession],
    timeout_s: int = 1800,
) -> int:
    """Mark BYO jobs stuck in awaiting_feedback past timeout as failed.

    Returns the number of jobs expired.
    """
    cutoff = datetime.now(UTC) - timedelta(seconds=timeout_s)
    async with session_factory() as session:
        stmt = (
            update(Job)
            .where(
                Job.status == JobStatus.AWAITING_FEEDBACK,
                Job.feedback_signing_key.isnot(None),
                Job.completed_at < cutoff,
            )
            .values(status=JobStatus.FAILED)
        )
        result = await session.execute(stmt)
        await session.commit()
        return result.rowcount
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_byo_timeout.py -v`
Expected: All 4 tests PASS

- [ ] **Step 5: Lint and commit**

Run: `ruff check e2e_agent/service/byo/timeout.py tests/test_byo_timeout.py && ruff format --check e2e_agent/service/byo/timeout.py tests/test_byo_timeout.py`

```bash
git add e2e_agent/service/byo/timeout.py tests/test_byo_timeout.py
git commit -m "feat(p3-m8): add BYO feedback timeout expiration task"
```

---

### Task 10: Single-tenant auth dependency

**Files:**
- Create: `e2e_agent/service/auth/single_tenant.py`
- Test: `tests/test_single_tenant_auth.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_single_tenant_auth.py
"""Tests for single-tenant auth mode (spec §9.8)."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from e2e_agent.service.models import User


class TestEnsureSingleTenantUser:
    @pytest.mark.asyncio
    async def test_creates_user_if_missing(self, api_app):
        from e2e_agent.service.auth.single_tenant import ensure_single_tenant_user

        async with api_app.state.session_factory() as session:
            user = await ensure_single_tenant_user(session)
            assert user.email == "admin@localhost"
            assert user.is_admin is True
            assert user.status == "active"

    @pytest.mark.asyncio
    async def test_returns_existing_user(self, api_app):
        from e2e_agent.service.auth.single_tenant import ensure_single_tenant_user

        async with api_app.state.session_factory() as session:
            u1 = await ensure_single_tenant_user(session)
        async with api_app.state.session_factory() as session:
            u2 = await ensure_single_tenant_user(session)
        assert u1.id == u2.id


class TestValidateSingleTenantToken:
    def test_valid_token(self):
        from e2e_agent.service.auth.single_tenant import validate_single_tenant_token

        assert validate_single_tenant_token("my-secret-token", "my-secret-token") is True

    def test_invalid_token(self):
        from e2e_agent.service.auth.single_tenant import validate_single_tenant_token

        assert validate_single_tenant_token("wrong-token", "my-secret-token") is False

    def test_empty_token(self):
        from e2e_agent.service.auth.single_tenant import validate_single_tenant_token

        assert validate_single_tenant_token("", "my-secret-token") is False


class TestSingleTenantApiAccess:
    @pytest.mark.asyncio
    async def test_single_tenant_token_grants_access(self):
        from httpx import ASGITransport, AsyncClient

        from e2e_agent.service.app import create_app
        from e2e_agent.service.config import ServiceConfig
        from e2e_agent.service.database import Base, create_engine_from_url, create_session_factory

        from tests.conftest import FakeRedis

        config = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="x" * 32,
            single_tenant=True,
            single_tenant_token="st-test-token-123",
        )
        app = create_app(config)
        engine = create_engine_from_url(config.database_url, echo=False)
        app.state.engine = engine
        app.state.session_factory = create_session_factory(engine)
        app.state.redis = FakeRedis()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        from e2e_agent.service.auth.single_tenant import ensure_single_tenant_user

        async with app.state.session_factory() as session:
            await ensure_single_tenant_user(session)

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get(
                "/api/projects",
                headers={"Authorization": "Bearer st-test-token-123"},
            )
            assert resp.status_code == 200

        await engine.dispose()

    @pytest.mark.asyncio
    async def test_wrong_single_tenant_token_rejected(self):
        from httpx import ASGITransport, AsyncClient

        from e2e_agent.service.app import create_app
        from e2e_agent.service.config import ServiceConfig
        from e2e_agent.service.database import Base, create_engine_from_url, create_session_factory

        from tests.conftest import FakeRedis

        config = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="x" * 32,
            single_tenant=True,
            single_tenant_token="st-test-token-123",
        )
        app = create_app(config)
        engine = create_engine_from_url(config.database_url, echo=False)
        app.state.engine = engine
        app.state.session_factory = create_session_factory(engine)
        app.state.redis = FakeRedis()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get(
                "/api/projects",
                headers={"Authorization": "Bearer wrong-token"},
            )
            assert resp.status_code == 401

        await engine.dispose()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_single_tenant_auth.py -v`
Expected: FAIL — `ImportError`

- [ ] **Step 3: Implement single-tenant auth**

```python
# e2e_agent/service/auth/single_tenant.py
"""Single-tenant auth: skip email auth, accept env-configured token (spec §9.8)."""

from __future__ import annotations

import hmac

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.models import User

SINGLE_TENANT_EMAIL = "admin@localhost"


def validate_single_tenant_token(provided: str, expected: str) -> bool:
    """Constant-time comparison of the provided token against the expected one."""
    if not provided or not expected:
        return False
    return hmac.compare_digest(provided, expected)


async def ensure_single_tenant_user(session: AsyncSession) -> User:
    """Return the single-tenant admin user, creating it if needed."""
    result = await session.execute(
        select(User).where(User.email == SINGLE_TENANT_EMAIL)
    )
    user = result.scalar_one_or_none()
    if user is not None:
        return user
    user = User(
        email=SINGLE_TENANT_EMAIL,
        password_hash="single-tenant-no-password",
        is_admin=True,
        status="active",
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user
```

- [ ] **Step 4: Run tests to verify the unit tests pass**

Run: `pytest tests/test_single_tenant_auth.py::TestEnsureSingleTenantUser tests/test_single_tenant_auth.py::TestValidateSingleTenantToken -v`
Expected: All 5 tests PASS

- [ ] **Step 5: Lint**

Run: `ruff check e2e_agent/service/auth/single_tenant.py tests/test_single_tenant_auth.py && ruff format --check e2e_agent/service/auth/single_tenant.py tests/test_single_tenant_auth.py`

- [ ] **Step 6: Commit**

```bash
git add e2e_agent/service/auth/single_tenant.py tests/test_single_tenant_auth.py
git commit -m "feat(p3-m8): add single-tenant auth module"
```

---

### Task 11: Wire single-tenant into auth deps and app lifespan

**Files:**
- Modify: `e2e_agent/service/auth/deps.py`
- Modify: `e2e_agent/service/app.py`

- [ ] **Step 1: The integration tests from Task 10 (TestSingleTenantApiAccess) serve as the failing tests here**

Run: `pytest tests/test_single_tenant_auth.py::TestSingleTenantApiAccess -v`
Expected: FAIL — single-tenant tokens are not recognized by `get_current_user`

- [ ] **Step 2: Modify auth deps to handle single-tenant mode**

In `e2e_agent/service/auth/deps.py`, modify `get_current_user`:

```python
async def get_current_user(
    credentials: BearerDep,
    db: DbDep,
    config: ConfigDep,
) -> User:
    """Decode bearer JWT and return the corresponding User row.

    In single-tenant mode, validates against the configured token instead.
    """
    if config.single_tenant and config.single_tenant_token:
        from e2e_agent.service.auth.single_tenant import (
            SINGLE_TENANT_EMAIL,
            validate_single_tenant_token,
        )

        if not validate_single_tenant_token(
            credentials.credentials, config.single_tenant_token
        ):
            raise HTTPException(status_code=401, detail="invalid single-tenant token")
        result = await db.execute(
            select(User).where(User.email == SINGLE_TENANT_EMAIL)
        )
        user = result.scalar_one_or_none()
        if user is None:
            raise HTTPException(status_code=401, detail="single-tenant user not bootstrapped")
        return user

    try:
        payload = decode_token(credentials.credentials, config.secret_key)
    except Exception:
        raise HTTPException(status_code=401, detail="invalid or expired token") from None
    if payload.type != "access":
        raise HTTPException(status_code=401, detail="invalid token type")
    result = await db.execute(select(User).where(User.id == uuid.UUID(payload.sub)))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=401, detail="user not found")
    return user
```

- [ ] **Step 3: Bootstrap single-tenant user in app lifespan**

In `e2e_agent/service/app.py`, modify `_lifespan` to bootstrap the single-tenant user:

```python
@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    config: ServiceConfig = app.state.config
    engine = create_engine_from_url(config.database_url, echo=config.debug)
    app.state.engine = engine
    app.state.session_factory = create_session_factory(engine)
    app.state.redis = AsyncRedis.from_url(config.redis_url)

    if config.single_tenant:
        from e2e_agent.service.auth.single_tenant import ensure_single_tenant_user

        async with app.state.session_factory() as session:
            await ensure_single_tenant_user(session)

    yield
    await app.state.redis.aclose()
    await engine.dispose()
```

- [ ] **Step 4: Run all single-tenant tests**

Run: `pytest tests/test_single_tenant_auth.py -v`
Expected: All 7 tests PASS

- [ ] **Step 5: Run existing auth tests for regressions**

Run: `pytest tests/test_api_auth*.py tests/test_service_app.py -v --tb=short`
Expected: All PASS

- [ ] **Step 6: Lint and commit**

Run: `ruff check e2e_agent/service/auth/deps.py e2e_agent/service/app.py && ruff format --check e2e_agent/service/auth/deps.py e2e_agent/service/app.py`

```bash
git add e2e_agent/service/auth/deps.py e2e_agent/service/app.py
git commit -m "feat(p3-m8): wire single-tenant auth into deps and app lifespan"
```

---

### Task 12: Dockerfile (multi-stage service image)

**Files:**
- Create: `Dockerfile`
- Test: `tests/test_deploy_configs.py` (create)

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_deploy_configs.py
"""Validate Dockerfile, docker-compose.yml, and Helm chart structure."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestDockerfile:
    def test_exists(self):
        assert (REPO_ROOT / "Dockerfile").is_file()

    def test_has_from_instruction(self):
        content = (REPO_ROOT / "Dockerfile").read_text()
        assert "FROM" in content

    def test_exposes_port_8000(self):
        content = (REPO_ROOT / "Dockerfile").read_text()
        assert "EXPOSE 8000" in content

    def test_has_cmd_or_entrypoint(self):
        content = (REPO_ROOT / "Dockerfile").read_text()
        assert "CMD" in content or "ENTRYPOINT" in content

    def test_installs_web_extras(self):
        content = (REPO_ROOT / "Dockerfile").read_text()
        assert "[web]" in content

    def test_multi_stage_build(self):
        content = (REPO_ROOT / "Dockerfile").read_text()
        assert content.count("FROM") >= 2
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_deploy_configs.py::TestDockerfile -v`
Expected: FAIL — Dockerfile doesn't exist

- [ ] **Step 3: Create the Dockerfile**

```dockerfile
# Dockerfile — multi-stage build for e2e-agent-service

# Stage 1: Build frontend
FROM node:22-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json* frontend/pnpm-lock.yaml* ./
RUN if [ -f pnpm-lock.yaml ]; then corepack enable && pnpm install --frozen-lockfile; \
    else npm ci; fi
COPY frontend/ ./
RUN npm run build

# Stage 2: Python service
FROM python:3.11-slim AS service
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev gcc && \
    rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md ./
COPY e2e_agent/ e2e_agent/
RUN pip install --no-cache-dir ".[web]"

COPY --from=frontend /app/frontend/dist /app/frontend-dist

ENV FRONTEND_DIST_DIR=/app/frontend-dist
EXPOSE 8000

CMD ["e2e-agent-service"]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_deploy_configs.py::TestDockerfile -v`
Expected: All 6 tests PASS

- [ ] **Step 5: Commit**

```bash
git add Dockerfile tests/test_deploy_configs.py
git commit -m "feat(p3-m8): add multi-stage Dockerfile for service"
```

---

### Task 13: Dockerfile.sandbox

**Files:**
- Create: `Dockerfile.sandbox`
- Test: `tests/test_deploy_configs.py` (append)

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_deploy_configs.py`:

```python
class TestDockerfileSandbox:
    def test_exists(self):
        assert (REPO_ROOT / "Dockerfile.sandbox").is_file()

    def test_based_on_node(self):
        content = (REPO_ROOT / "Dockerfile.sandbox").read_text()
        assert "node" in content.lower()

    def test_installs_playwright(self):
        content = (REPO_ROOT / "Dockerfile.sandbox").read_text()
        assert "playwright" in content.lower()

    def test_installs_e2e_agent(self):
        content = (REPO_ROOT / "Dockerfile.sandbox").read_text()
        assert "e2e-agent" in content or "pip install" in content
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_deploy_configs.py::TestDockerfileSandbox -v`
Expected: FAIL — file doesn't exist

- [ ] **Step 3: Create Dockerfile.sandbox**

```dockerfile
# Dockerfile.sandbox — sandbox image: Node 22 + Playwright + browsers + e2e-agent CLI
# Spec §4.1: "sandbox image: Node 22 + Playwright + browsers + this CLI"

FROM node:22-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-pip python3-venv git curl && \
    rm -rf /var/lib/apt/lists/*

RUN npx playwright install --with-deps chromium

RUN python3 -m venv /opt/e2e-agent && \
    /opt/e2e-agent/bin/pip install --no-cache-dir e2e-agent

ENV PATH="/opt/e2e-agent/bin:${PATH}"

WORKDIR /workspace
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_deploy_configs.py::TestDockerfileSandbox -v`
Expected: All 4 tests PASS

- [ ] **Step 5: Commit**

```bash
git add Dockerfile.sandbox tests/test_deploy_configs.py
git commit -m "feat(p3-m8): add Dockerfile.sandbox for sandbox image"
```

---

### Task 14: docker-compose.yml + .env.example

**Files:**
- Create: `docker-compose.yml`
- Create: `.env.example`
- Test: `tests/test_deploy_configs.py` (append)

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_deploy_configs.py`:

```python
import yaml


class TestDockerCompose:
    def test_exists(self):
        assert (REPO_ROOT / "docker-compose.yml").is_file()

    def test_valid_yaml(self):
        content = (REPO_ROOT / "docker-compose.yml").read_text()
        parsed = yaml.safe_load(content)
        assert isinstance(parsed, dict)

    def test_has_required_services(self):
        content = (REPO_ROOT / "docker-compose.yml").read_text()
        parsed = yaml.safe_load(content)
        services = set(parsed.get("services", {}).keys())
        assert {"api", "worker", "postgres", "redis", "init"}.issubset(services)

    def test_api_exposes_8000(self):
        content = (REPO_ROOT / "docker-compose.yml").read_text()
        parsed = yaml.safe_load(content)
        api = parsed["services"]["api"]
        ports = [str(p) for p in api.get("ports", [])]
        assert any("8000" in p for p in ports)

    def test_api_depends_on_postgres_and_redis(self):
        content = (REPO_ROOT / "docker-compose.yml").read_text()
        parsed = yaml.safe_load(content)
        api = parsed["services"]["api"]
        deps = api.get("depends_on", [])
        if isinstance(deps, dict):
            deps = list(deps.keys())
        assert "postgres" in deps
        assert "redis" in deps

    def test_api_uses_env_file(self):
        content = (REPO_ROOT / "docker-compose.yml").read_text()
        parsed = yaml.safe_load(content)
        api = parsed["services"]["api"]
        assert api.get("env_file") == ".env"


class TestEnvExample:
    def test_exists(self):
        assert (REPO_ROOT / ".env.example").is_file()

    def test_has_required_vars(self):
        content = (REPO_ROOT / ".env.example").read_text()
        assert "DATABASE_URL" in content
        assert "SECRET_KEY" in content
        assert "REDIS_URL" in content

    def test_has_single_tenant_vars(self):
        content = (REPO_ROOT / ".env.example").read_text()
        assert "SINGLE_TENANT" in content
        assert "SINGLE_TENANT_TOKEN" in content
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_deploy_configs.py::TestDockerCompose tests/test_deploy_configs.py::TestEnvExample -v`
Expected: FAIL — files don't exist

- [ ] **Step 3: Create docker-compose.yml**

```yaml
# docker-compose.yml — single-node self-host for e2e-agent-service (spec §9.8)
version: "3.8"

services:
  api:
    build:
      context: .
      dockerfile: Dockerfile
    ports:
      - "8000:8000"
    env_file: .env
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_started
      init:
        condition: service_completed_successfully
    restart: unless-stopped

  init:
    build:
      context: .
      dockerfile: Dockerfile
    command: ["python", "-c", "import asyncio; from e2e_agent.service.database import Base, create_engine_from_url; import os; engine = create_engine_from_url(os.environ['DATABASE_URL']); asyncio.run(Base.metadata.create_all_async(engine))"]
    env_file: .env
    depends_on:
      postgres:
        condition: service_healthy
    restart: "no"

  worker:
    build:
      context: .
      dockerfile: Dockerfile
    command: ["python", "-m", "dramatiq", "e2e_agent.service.workers.actors"]
    env_file: .env
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_started
      init:
        condition: service_completed_successfully
    restart: unless-stopped

  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_USER: e2e
      POSTGRES_PASSWORD: e2e
      POSTGRES_DB: e2e_agent
    volumes:
      - pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U e2e"]
      interval: 5s
      timeout: 5s
      retries: 5
    restart: unless-stopped

  redis:
    image: redis:7-alpine
    volumes:
      - redisdata:/data
    restart: unless-stopped

volumes:
  pgdata:
  redisdata:
```

- [ ] **Step 4: Create .env.example**

```
# e2e-agent-service environment — copy to .env and fill in values
# Usage: cp .env.example .env && $EDITOR .env && docker compose up

# Required — docker-compose defaults point at sibling services
DATABASE_URL=postgresql+asyncpg://e2e:e2e@postgres:5432/e2e_agent
SECRET_KEY=change-me-to-a-random-32-char-string-here!
REDIS_URL=redis://redis:6379/0

# Single-tenant mode (spec §9.8): skip email auth, accept one API token
# SINGLE_TENANT=true
# SINGLE_TENANT_TOKEN=your-api-token-here

# BYO runner callback URL (spec §9.6): public URL for CI to call back
# BYO_CALLBACK_BASE_URL=https://your-domain.example.com

# S3 artifact storage
# S3_BUCKET=e2e-agent-artifacts
# S3_REGION=us-east-1
# S3_ENDPOINT=http://minio:9000

# Sandbox image
# SANDBOX_IMAGE=e2e-agent-sandbox:latest
# SANDBOX_RUNTIME=runsc

# Frontend dist directory (set automatically in Dockerfile)
# FRONTEND_DIST_DIR=/app/frontend-dist
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest tests/test_deploy_configs.py::TestDockerCompose tests/test_deploy_configs.py::TestEnvExample -v`
Expected: All 8 tests PASS

- [ ] **Step 6: Commit**

```bash
git add docker-compose.yml .env.example tests/test_deploy_configs.py
git commit -m "feat(p3-m8): add docker-compose.yml and .env.example for self-host"
```

---

### Task 15: Helm chart

**Files:**
- Create: `deploy/helm/Chart.yaml`
- Create: `deploy/helm/values.yaml`
- Create: `deploy/helm/templates/deployment.yaml`
- Create: `deploy/helm/templates/service.yaml`
- Create: `deploy/helm/templates/configmap.yaml`
- Create: `deploy/helm/templates/secrets.yaml`
- Test: `tests/test_deploy_configs.py` (append)

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_deploy_configs.py`:

```python
class TestHelmChart:
    def test_chart_yaml_exists(self):
        assert (REPO_ROOT / "deploy" / "helm" / "Chart.yaml").is_file()

    def test_chart_yaml_valid(self):
        content = (REPO_ROOT / "deploy" / "helm" / "Chart.yaml").read_text()
        parsed = yaml.safe_load(content)
        assert parsed["name"] == "e2e-agent"
        assert "version" in parsed
        assert "appVersion" in parsed

    def test_values_yaml_exists(self):
        assert (REPO_ROOT / "deploy" / "helm" / "values.yaml").is_file()

    def test_values_has_image_config(self):
        content = (REPO_ROOT / "deploy" / "helm" / "values.yaml").read_text()
        parsed = yaml.safe_load(content)
        assert "image" in parsed
        assert "repository" in parsed["image"]

    def test_templates_exist(self):
        templates = REPO_ROOT / "deploy" / "helm" / "templates"
        assert (templates / "deployment.yaml").is_file()
        assert (templates / "service.yaml").is_file()
        assert (templates / "configmap.yaml").is_file()
        assert (templates / "secrets.yaml").is_file()

    def test_deployment_template_references_image(self):
        content = (REPO_ROOT / "deploy" / "helm" / "templates" / "deployment.yaml").read_text()
        assert ".Values.image" in content
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_deploy_configs.py::TestHelmChart -v`
Expected: FAIL — files don't exist

- [ ] **Step 3: Create Helm chart files**

```yaml
# deploy/helm/Chart.yaml
apiVersion: v2
name: e2e-agent
description: e2e-agent-service Helm chart for Kubernetes (spec §9.8)
version: 0.1.0
appVersion: "0.1.0"
type: application
```

```yaml
# deploy/helm/values.yaml
image:
  repository: e2e-agent-service
  tag: latest
  pullPolicy: IfNotPresent

replicaCount: 1
workerReplicaCount: 1

service:
  type: ClusterIP
  port: 8000

config:
  databaseUrl: postgresql+asyncpg://e2e:e2e@postgres:5432/e2e_agent
  redisUrl: redis://redis:6379/0
  singleTenant: false

secrets:
  # REQUIRED: must be at least 32 characters. Override via --set or values file.
  secretKey: "CHANGE-ME-set-to-random-32-chars!!"
  singleTenantToken: ""

resources:
  api:
    requests:
      cpu: 250m
      memory: 512Mi
    limits:
      cpu: "1"
      memory: 1Gi
  worker:
    requests:
      cpu: 500m
      memory: 1Gi
    limits:
      cpu: "2"
      memory: 2Gi
```

```yaml
# deploy/helm/templates/deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: {{ .Release.Name }}-api
  labels:
    app: e2e-agent
    component: api
spec:
  replicas: {{ .Values.replicaCount }}
  selector:
    matchLabels:
      app: e2e-agent
      component: api
  template:
    metadata:
      labels:
        app: e2e-agent
        component: api
    spec:
      containers:
        - name: api
          image: "{{ .Values.image.repository }}:{{ .Values.image.tag }}"
          imagePullPolicy: {{ .Values.image.pullPolicy }}
          ports:
            - containerPort: 8000
          envFrom:
            - configMapRef:
                name: {{ .Release.Name }}-config
            - secretRef:
                name: {{ .Release.Name }}-secrets
          resources:
            {{- toYaml .Values.resources.api | nindent 12 }}
          readinessProbe:
            httpGet:
              path: /ready
              port: 8000
            initialDelaySeconds: 5
            periodSeconds: 10
          livenessProbe:
            httpGet:
              path: /health
              port: 8000
            initialDelaySeconds: 10
            periodSeconds: 30
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: {{ .Release.Name }}-worker
  labels:
    app: e2e-agent
    component: worker
spec:
  replicas: {{ .Values.workerReplicaCount }}
  selector:
    matchLabels:
      app: e2e-agent
      component: worker
  template:
    metadata:
      labels:
        app: e2e-agent
        component: worker
    spec:
      containers:
        - name: worker
          image: "{{ .Values.image.repository }}:{{ .Values.image.tag }}"
          imagePullPolicy: {{ .Values.image.pullPolicy }}
          command: ["python", "-m", "dramatiq", "e2e_agent.service.workers.actors"]
          envFrom:
            - configMapRef:
                name: {{ .Release.Name }}-config
            - secretRef:
                name: {{ .Release.Name }}-secrets
          resources:
            {{- toYaml .Values.resources.worker | nindent 12 }}
```

```yaml
# deploy/helm/templates/service.yaml
apiVersion: v1
kind: Service
metadata:
  name: {{ .Release.Name }}-api
  labels:
    app: e2e-agent
    component: api
spec:
  type: {{ .Values.service.type }}
  ports:
    - port: {{ .Values.service.port }}
      targetPort: 8000
      protocol: TCP
  selector:
    app: e2e-agent
    component: api
```

```yaml
# deploy/helm/templates/configmap.yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: {{ .Release.Name }}-config
data:
  DATABASE_URL: {{ .Values.config.databaseUrl | quote }}
  REDIS_URL: {{ .Values.config.redisUrl | quote }}
  SINGLE_TENANT: {{ .Values.config.singleTenant | quote }}
```

```yaml
# deploy/helm/templates/secrets.yaml
apiVersion: v1
kind: Secret
metadata:
  name: {{ .Release.Name }}-secrets
type: Opaque
stringData:
  SECRET_KEY: {{ .Values.secrets.secretKey | quote }}
  SINGLE_TENANT_TOKEN: {{ .Values.secrets.singleTenantToken | quote }}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_deploy_configs.py::TestHelmChart -v`
Expected: All 6 tests PASS

- [ ] **Step 5: Commit**

```bash
git add deploy/helm/ tests/test_deploy_configs.py
git commit -m "feat(p3-m8): add Helm chart for k8s deployment"
```

---

### Task 16: BYO package exports + final validation

**Files:**
- Modify: `e2e_agent/service/byo/__init__.py`
- Test: `tests/test_byo_exports.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_byo_exports.py
"""Tests for BYO package completeness and exports."""

from __future__ import annotations


class TestByoExports:
    def test_all_exports_importable(self):
        from e2e_agent.service.byo import __all__

        import e2e_agent.service.byo as byo

        for name in __all__:
            assert hasattr(byo, name), f"{name} not importable from e2e_agent.service.byo"

    def test_expected_symbols(self):
        from e2e_agent.service.byo import __all__

        expected = {
            "generate_signing_key",
            "compute_signature",
            "generate_workflow",
            "GitHubClient",
            "StubGitHubClient",
            "parse_github_url",
            "byo_dispatch",
            "expire_stale_byo_jobs",
        }
        assert expected.issubset(set(__all__))

    def test_module_count(self):
        """BYO package should have exactly 5 submodules."""
        from pathlib import Path

        byo_dir = Path(__file__).resolve().parent.parent / "e2e_agent" / "service" / "byo"
        py_files = [f for f in byo_dir.glob("*.py") if f.name != "__init__.py"]
        assert len(py_files) == 5  # keys, workflow, github_client, dispatch, timeout


class TestFeedbackStatusExport:
    def test_importable(self):
        from e2e_agent.service.enums import FeedbackStatus

        assert FeedbackStatus.PASSED == "passed"
        assert FeedbackStatus.FAILED == "failed"


class TestFeedbackReceivedEvent:
    def test_importable(self):
        from e2e_agent.events import FeedbackReceived

        evt = FeedbackReceived(
            event_id="test",
            seq=1,
            parent_event_id=None,
            job_id="j1",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="info",
            feedback_status="passed",
            has_report=False,
        )
        assert evt.feedback_status == "passed"

    def test_in_root_all(self):
        from e2e_agent import __all__

        assert "FeedbackReceived" in __all__


class TestByoEndToEnd:
    """Integration: BYO project → job create → dispatch → feedback → complete."""

    @pytest.mark.asyncio
    async def test_byo_full_lifecycle(self, api_app, api_client, api_user):
        import hashlib
        import hmac
        import json
        import time
        import uuid

        from sqlalchemy import select

        from e2e_agent.service.enums import JobStatus
        from e2e_agent.service.models import EventRow, Job, PAT, Project
        from tests.conftest import auth_headers

        user, token = api_user

        # 1. Create BYO project
        resp = await api_client.post(
            "/api/projects",
            json={
                "git_url": "https://github.com/acme/webapp.git",
                "pat": "ghp_test_e2e",
                "base_url": "https://webapp.example.com",
                "runner_mode": "byo",
            },
            headers=auth_headers(token),
        )
        assert resp.status_code == 201
        project_id = resp.json()["id"]

        # 2. Create job (should get signing key)
        resp = await api_client.post(
            f"/api/projects/{project_id}/jobs",
            json={"mode": "run"},
            headers=auth_headers(token),
        )
        assert resp.status_code == 201
        job_data = resp.json()
        job_id = job_data["id"]

        async with api_app.state.session_factory() as session:
            job = await session.get(Job, uuid.UUID(job_id))
            assert job.feedback_signing_key is not None
            signing_key = job.feedback_signing_key

        # 3. Simulate BYO dispatch completing (mark awaiting_feedback)
        async with api_app.state.session_factory() as session:
            from datetime import UTC, datetime

            job = await session.get(Job, uuid.UUID(job_id))
            job.status = JobStatus.AWAITING_FEEDBACK
            job.completed_at = datetime.now(UTC)
            await session.commit()

        # 4. Submit feedback with valid HMAC
        body = json.dumps({"status": "passed"}).encode()
        ts = int(time.time())
        mac = hmac.new(
            signing_key.encode(), f"{ts}.".encode() + body, hashlib.sha256
        ).hexdigest()
        sig = f"t={ts},v={mac}"

        resp = await api_client.post(
            f"/api/jobs/{job_id}/feedback",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-E2E-Agent-Signature": sig,
            },
        )
        assert resp.status_code == 200

        # 5. Verify job completed + events persisted
        async with api_app.state.session_factory() as session:
            job = await session.get(Job, uuid.UUID(job_id))
            assert job.status == JobStatus.COMPLETED

            result = await session.execute(
                select(EventRow)
                .where(EventRow.job_id == uuid.UUID(job_id))
                .order_by(EventRow.seq)
            )
            events = result.scalars().all()
            event_types = [e.type for e in events]
            assert "FeedbackReceived" in event_types
            assert "JobCompleted" in event_types
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_byo_exports.py -v`
Expected: FAIL — `__all__` incomplete

- [ ] **Step 3: Update BYO __init__.py with complete exports**

```python
# e2e_agent/service/byo/__init__.py
"""BYO runner mode: test execution in user CI with HMAC callbacks (spec §9.6)."""

from __future__ import annotations

from e2e_agent.service.byo.dispatch import byo_dispatch
from e2e_agent.service.byo.github_client import (
    GitHubClient,
    StubGitHubClient,
    parse_github_url,
)
from e2e_agent.service.byo.keys import compute_signature, generate_signing_key
from e2e_agent.service.byo.timeout import expire_stale_byo_jobs
from e2e_agent.service.byo.workflow import generate_workflow

__all__ = [
    "byo_dispatch",
    "compute_signature",
    "expire_stale_byo_jobs",
    "generate_signing_key",
    "generate_workflow",
    "GitHubClient",
    "parse_github_url",
    "StubGitHubClient",
]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_byo_exports.py -v`
Expected: All 4 tests PASS

- [ ] **Step 5: Run full test suite**

Run: `pytest -q`
Expected: All tests PASS

- [ ] **Step 6: Lint entire milestone**

Run: `ruff check e2e_agent/service/byo/ e2e_agent/service/auth/single_tenant.py tests/test_byo_*.py tests/test_single_tenant_auth.py tests/test_deploy_configs.py && ruff format --check e2e_agent/service/byo/ e2e_agent/service/auth/single_tenant.py`
Expected: clean

- [ ] **Step 7: Commit**

```bash
git add e2e_agent/service/byo/__init__.py tests/test_byo_exports.py
git commit -m "feat(p3-m8): complete BYO package exports and validation"
```
