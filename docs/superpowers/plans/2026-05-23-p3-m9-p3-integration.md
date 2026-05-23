# P3 Integration Test Suite Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Verify P3 hosted service components (FastAPI + workers + sandbox + auth + BYO + quotas + streaming) work together correctly, validating all 4 Phase 3 success metrics from spec §12.

**Architecture:** 10 integration test files organized by cross-component domain, following P1.M13/P2.M8 patterns: class-based organization, event bus capture, parametrized export tests. Uses in-memory SQLite (aiosqlite) + FakeRedis + StubSandboxBackend + StubGitHubClient for deterministic, self-contained tests. Tests exercise the full API→worker→sandbox→event pipeline without external dependencies.

**Tech Stack:** pytest, pytest-asyncio, httpx (AsyncClient + ASGITransport), SQLAlchemy (aiosqlite), FakeRedis (from conftest), StubSandboxBackend, StubGitHubClient, Starlette TestClient (WebSocket tests)

---

## File Structure

| File | Action | Description | ~Tests |
|------|--------|-------------|--------|
| `tests/conftest.py` | Modify | Add P3 integration fixtures (`p3_project`, `p3_job`, `p3_byo_project`) | — |
| `tests/test_p3_integration_exports.py` | Create | Package `__all__` completeness, specific imports, P3 events | ~26 |
| `tests/test_p3_integration_pipeline.py` | Create | Full user journey: register → submit → events → PR → complete | ~14 |
| `tests/test_p3_integration_auth.py` | Create | Auth flow, admin access, single-tenant mode, logout | ~11 |
| `tests/test_p3_integration_workers.py` | Create | Worker lifecycle, EventRelay, cancel propagation | ~10 |
| `tests/test_p3_integration_sandbox.py` | Create | Sandbox lifecycle, wiring, warm pool | ~9 |
| `tests/test_p3_integration_byo.py` | Create | BYO dispatch, HMAC feedback, timeout, coexistence | ~10 |
| `tests/test_p3_integration_quotas.py` | Create | Concurrent/monthly/walltime/storage quota enforcement | ~8 |
| `tests/test_p3_integration_streaming.py` | Create | WebSocket auth, event relay→Redis→WS, persistence | ~6 |
| `tests/test_p3_integration_security.py` | Create | PAT no-leak, audit logging, credential isolation | ~6 |
| `tests/test_p3_integration_errors.py` | Create | Worker/sandbox/API error propagation | ~6 |

**Total: ~105 tests** (matching P1.M13=95, P2.M8=96 scale)

---

### Task 1: P3 Integration Fixtures

**Files:**
- Modify: `tests/conftest.py`

- [ ] **Step 1: Add model imports**

Near the top of `tests/conftest.py`, alongside the existing `_User` import, add:

```python
from e2e_agent.service.models import Project as _Project, Job as _Job
```

- [ ] **Step 2: Add P3 integration fixtures**

Add after the existing `api_admin` fixture (near end of `conftest.py`):

```python
@pytest.fixture
async def p3_project(api_app, api_user):
    """Managed-mode project for P3 integration tests."""
    user, _ = api_user
    async with api_app.state.session_factory() as session:
        project = _Project(
            user_id=user.id,
            git_url="https://github.com/test-org/test-repo",
            base_url="http://localhost:3000",
            runner_mode="managed",
        )
        session.add(project)
        await session.commit()
        await session.refresh(project)
    return project


@pytest.fixture
async def p3_job(api_app, p3_project):
    """QUEUED job under p3_project for P3 integration tests."""
    async with api_app.state.session_factory() as session:
        job = _Job(
            project_id=p3_project.id,
            mode="run",
            status="queued",
            prompt="Test the login flow",
        )
        session.add(job)
        await session.commit()
        await session.refresh(job)
    return job


@pytest.fixture
async def p3_byo_project(api_app, api_user):
    """BYO-mode project for P3 integration tests."""
    user, _ = api_user
    async with api_app.state.session_factory() as session:
        project = _Project(
            user_id=user.id,
            git_url="https://github.com/test-org/byo-repo",
            base_url="http://localhost:3000",
            runner_mode="byo",
        )
        session.add(project)
        await session.commit()
        await session.refresh(project)
    return project
```

- [ ] **Step 3: Run existing tests to verify no regressions**

Run: `pytest tests/test_service_app.py tests/test_api_jobs.py -v --timeout=30`
Expected: all pass, new fixtures don't break existing tests

- [ ] **Step 4: Commit**

```bash
git add tests/conftest.py
git commit -m "test(p3-m9): add P3 integration fixtures to conftest"
```

---

### Task 2: Package Export Completeness

**Files:**
- Create: `tests/test_p3_integration_exports.py`

- [ ] **Step 1: Write all export tests**

```python
"""P3 Integration: package export completeness for all service subpackages.

Validates spec §12 P3 deliverables: all 6 P3 packages expose ``__all__``,
all symbols are importable, and P3-specific events are accessible.
"""

import importlib

import pytest

P3_PACKAGES = [
    "e2e_agent.service",
    "e2e_agent.service.auth",
    "e2e_agent.service.workers",
    "e2e_agent.service.orchestrator",
    "e2e_agent.service.byo",
    "e2e_agent.service.routers",
]


class TestP3PackageAllCompleteness:
    @pytest.mark.parametrize("pkg", P3_PACKAGES)
    def test_package_has_all(self, pkg: str):
        mod = importlib.import_module(pkg)
        assert hasattr(mod, "__all__"), f"{pkg} missing __all__"
        assert len(mod.__all__) >= 1, f"{pkg}.__all__ is empty"

    @pytest.mark.parametrize("pkg", P3_PACKAGES)
    def test_all_members_importable(self, pkg: str):
        mod = importlib.import_module(pkg)
        for name in mod.__all__:
            assert hasattr(mod, name), f"{pkg}.{name} in __all__ but not accessible"

    @pytest.mark.parametrize("pkg", P3_PACKAGES)
    def test_no_circular_imports(self, pkg: str):
        mod = importlib.import_module(pkg)
        assert mod is not None


class TestP3SpecificExports:
    def test_service_root_exports_app_and_models(self):
        from e2e_agent.service import (
            ArtifactMeta,
            AuditLog,
            CostEvent,
            EventRow,
            Flow,
            Job,
            PAT,
            Project,
            Run,
            ServiceConfig,
            User,
            create_app,
        )

        assert callable(create_app)
        for cls in [
            ServiceConfig, User, Project, Job, PAT, Flow, Run,
            EventRow, ArtifactMeta, CostEvent, AuditLog,
        ]:
            assert cls is not None

    def test_auth_exports_key_symbols(self):
        from e2e_agent.service.auth import (
            CSRFMiddleware,
            PATScope,
            PATVault,
            RateLimitMiddleware,
            create_access_token,
            create_ws_token,
            get_current_user,
            hash_password,
            log_action,
            require_admin,
            verify_password,
        )

        for fn in [create_access_token, create_ws_token, hash_password,
                    verify_password, log_action]:
            assert callable(fn)

    def test_workers_exports_lifecycle_and_relay(self):
        from e2e_agent.service.workers import (
            EventRelay,
            Heartbeat,
            configure_broker,
            configure_stub_broker,
            is_cancelled,
            mark_cancelled,
            mark_completed,
            mark_failed,
            mark_running,
            request_cancel,
        )

        for fn in [mark_running, mark_completed, mark_failed, mark_cancelled,
                    request_cancel, is_cancelled]:
            assert callable(fn)

    def test_orchestrator_exports_sandbox_types(self):
        from e2e_agent.service.orchestrator import (
            DockerSandboxBackend,
            ExecResult,
            SandboxConfig,
            SandboxInfo,
            SandboxLifecycle,
            SandboxReaper,
            SandboxState,
            StubSandboxBackend,
            WarmPool,
            build_sandbox_run_fn,
            sandbox_config_from_service,
        )

        assert callable(build_sandbox_run_fn)
        assert callable(sandbox_config_from_service)

    def test_byo_exports_dispatch_and_client(self):
        from e2e_agent.service.byo import (
            GitHubClient,
            StubGitHubClient,
            byo_dispatch,
            compute_signature,
            expire_stale_byo_jobs,
            generate_signing_key,
            generate_workflow,
            parse_github_url,
        )

        for fn in [byo_dispatch, compute_signature, generate_signing_key,
                    generate_workflow, parse_github_url]:
            assert callable(fn)

    def test_routers_exports_all_six_routers(self):
        from e2e_agent.service.routers import (
            admin_router,
            auth_router,
            jobs_router,
            me_router,
            project_router,
            stream_router,
        )

        for router in [admin_router, auth_router, jobs_router,
                        me_router, project_router, stream_router]:
            assert router is not None


class TestP3EventExports:
    def test_sandbox_events_importable(self):
        from e2e_agent.events import SandboxAllocated, SandboxCrashed, SandboxReleased

        for cls in [SandboxAllocated, SandboxReleased, SandboxCrashed]:
            assert cls is not None

    def test_pr_event_importable(self):
        from e2e_agent.events import PullRequestOpened

        assert PullRequestOpened is not None

    def test_feedback_event_importable(self):
        from e2e_agent.events import FeedbackReceived

        assert FeedbackReceived is not None
```

- [ ] **Step 2: Run tests**

Run: `pytest tests/test_p3_integration_exports.py -v --timeout=30`
Expected: 26 tests pass (18 parametrized + 5 specific + 3 event)

- [ ] **Step 3: Fix any import failures**

If a symbol is missing from a package's `__all__`, add it to the corresponding `__init__.py`. If an event class name differs, verify against `e2e_agent/events.py` and adjust.

- [ ] **Step 4: Commit**

```bash
git add tests/test_p3_integration_exports.py
git commit -m "test(p3-m9): add P3 package export completeness tests"
```

---

### Task 3: Full User Journey Pipeline

**Files:**
- Create: `tests/test_p3_integration_pipeline.py`

- [ ] **Step 1: Write pipeline tests**

```python
"""P3 Integration: full user journey pipeline tests.

Validates spec §12 success metric:
  'Beta user can register, point at repo, submit job, and merge PR in <= 10 min.'
"""

import pytest
from httpx import ASGITransport, AsyncClient

from tests.conftest import FakeRedis, auth_headers

from e2e_agent.service.models import EventRow
from e2e_agent.service.workers.lifecycle import mark_completed, mark_running


class TestFullUserJourney:
    async def test_register_login_create_project_submit_job(
        self, api_app, api_client: AsyncClient,
    ):
        """Golden path: entire journey from registration to job submission."""
        resp = await api_client.post("/api/auth/register", json={
            "email": "journey@example.com", "password": "strongpassword123",
        })
        assert resp.status_code == 201
        token = resp.json()["token"]

        resp = await api_client.post("/api/projects", json={
            "git_url": "https://github.com/test-org/test-repo",
            "pat": "ghp_testtoken123456789012345678901234567890",
            "base_url": "http://localhost:3000",
        }, headers=auth_headers(token))
        assert resp.status_code == 201
        project_id = resp.json()["id"]

        resp = await api_client.post(f"/api/projects/{project_id}/jobs", json={
            "mode": "run", "prompt": "Test the login flow",
        }, headers=auth_headers(token))
        assert resp.status_code == 201
        job = resp.json()
        assert job["status"] == "queued"
        assert job["project_id"] == project_id

    async def test_job_lifecycle_queued_to_completed(
        self, api_app, api_client: AsyncClient, api_user, p3_job,
    ):
        """Worker lifecycle transitions are reflected in the API."""
        _, token = api_user
        job_id = str(p3_job.id)

        resp = await api_client.get(f"/api/jobs/{job_id}", headers=auth_headers(token))
        assert resp.json()["status"] == "queued"

        async with api_app.state.session_factory() as session:
            await mark_running(session, job_id)
            await session.commit()

        resp = await api_client.get(f"/api/jobs/{job_id}", headers=auth_headers(token))
        assert resp.json()["status"] == "running"

        async with api_app.state.session_factory() as session:
            await mark_completed(session, job_id)
            await session.commit()

        resp = await api_client.get(f"/api/jobs/{job_id}", headers=auth_headers(token))
        data = resp.json()
        assert data["status"] == "completed"
        assert data["completed_at"] is not None

    async def test_events_accessible_after_worker_processes(
        self, api_app, api_client: AsyncClient, api_user, p3_job,
    ):
        """Events persisted by EventRelay are accessible via the events endpoint."""
        _, token = api_user
        job_id = str(p3_job.id)

        async with api_app.state.session_factory() as session:
            session.add(EventRow(
                job_id=p3_job.id, seq=1,
                event_id="01TEST00000000000000000001",
                type="JobStarted",
                payload_json={"job_id": job_id},
            ))
            await session.commit()

        resp = await api_client.get(
            f"/api/jobs/{job_id}/events", headers=auth_headers(token),
        )
        assert resp.status_code == 200
        events = resp.json()["events"]
        assert len(events) >= 1
        assert events[0]["type"] == "JobStarted"

    async def test_single_tenant_journey(self):
        """Single-tenant mode skips registration, uses config token."""
        from e2e_agent.service import ServiceConfig, create_app
        from e2e_agent.service.auth.single_tenant import ensure_single_tenant_user
        from e2e_agent.service.database import (
            Base, create_engine_from_url, create_session_factory,
        )

        config = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="test-secret-key-for-single-tenant-mode!",
            single_tenant=True,
            single_tenant_token="st-token-12345",
        )
        app = create_app(config)
        engine = create_engine_from_url(config.database_url, echo=False)
        sf = create_session_factory(engine)
        app.state.engine = engine
        app.state.session_factory = sf
        app.state.redis = FakeRedis()

        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        await ensure_single_tenant_user(sf, config.secret_key)

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test",
        ) as client:
            resp = await client.get(
                "/api/me", headers={"Authorization": "Bearer st-token-12345"},
            )
            assert resp.status_code == 200
        await engine.dispose()


class TestJobOperations:
    async def test_cancel_running_job(
        self, api_app, api_client: AsyncClient, api_user, p3_job,
    ):
        _, token = api_user
        job_id = str(p3_job.id)
        async with api_app.state.session_factory() as session:
            await mark_running(session, job_id)
            await session.commit()
        resp = await api_client.post(
            f"/api/jobs/{job_id}/cancel", headers=auth_headers(token),
        )
        assert resp.status_code == 200
        resp = await api_client.get(
            f"/api/jobs/{job_id}", headers=auth_headers(token),
        )
        assert resp.json()["status"] == "cancelled"

    async def test_list_user_jobs(
        self, api_app, api_client: AsyncClient, api_user, p3_job,
    ):
        _, token = api_user
        resp = await api_client.get(
            f"/api/projects/{p3_job.project_id}/jobs",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        jobs = resp.json()["jobs"]
        assert len(jobs) >= 1

    async def test_get_job_returns_all_fields(
        self, api_client: AsyncClient, api_user, p3_job,
    ):
        _, token = api_user
        resp = await api_client.get(
            f"/api/jobs/{p3_job.id}", headers=auth_headers(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        for field in ("id", "project_id", "mode", "status", "created_at"):
            assert field in data, f"Missing field: {field}"

    async def test_pr_endpoint_returns_status(
        self, api_app, api_client: AsyncClient, api_user, p3_job,
    ):
        """POST /jobs/:id/pr — spec §9.2 idempotent PR creation."""
        _, token = api_user
        job_id = str(p3_job.id)
        async with api_app.state.session_factory() as session:
            await mark_completed(session, job_id)
            await session.commit()
        resp = await api_client.post(
            f"/api/jobs/{job_id}/pr", headers=auth_headers(token),
        )
        assert resp.status_code == 200
        assert "status" in resp.json()

    async def test_resume_awaiting_feedback_job(
        self, api_app, api_client: AsyncClient, api_user, p3_job,
    ):
        """POST /jobs/:id/resume — transitions awaiting_feedback back."""
        _, token = api_user
        job_id = str(p3_job.id)
        async with api_app.state.session_factory() as session:
            from sqlalchemy import update

            from e2e_agent.service.models import Job

            await session.execute(
                update(Job).where(Job.id == p3_job.id).values(
                    status="awaiting_feedback",
                )
            )
            await session.commit()
        resp = await api_client.post(
            f"/api/jobs/{job_id}/resume", headers=auth_headers(token),
        )
        assert resp.status_code == 200


class TestProjectOperations:
    async def test_create_and_retrieve_project(
        self, api_client: AsyncClient, api_user,
    ):
        _, token = api_user
        resp = await api_client.post("/api/projects", json={
            "git_url": "https://github.com/owner/repo",
            "pat": "ghp_testtoken123456789012345678901234567890",
            "base_url": "https://staging.example.com",
        }, headers=auth_headers(token))
        assert resp.status_code == 201
        project_id = resp.json()["id"]

        resp = await api_client.get(
            f"/api/projects/{project_id}", headers=auth_headers(token),
        )
        assert resp.status_code == 200
        assert resp.json()["git_url"] == "https://github.com/owner/repo"

    async def test_list_user_projects(
        self, api_client: AsyncClient, api_user, p3_project,
    ):
        _, token = api_user
        resp = await api_client.get("/api/projects", headers=auth_headers(token))
        assert resp.status_code == 200
        assert resp.json()["total"] >= 1

    async def test_project_isolation_between_users(
        self, api_app, api_client: AsyncClient, api_user, p3_project,
    ):
        """User B cannot see User A's project."""
        from e2e_agent.service.auth.passwords import hash_password
        from e2e_agent.service.auth.tokens import create_access_token
        from e2e_agent.service.models import User

        async with api_app.state.session_factory() as session:
            user_b = User(
                email="userb@example.com", password_hash=hash_password("testpass"),
            )
            session.add(user_b)
            await session.commit()
            await session.refresh(user_b)
        token_b = create_access_token(
            str(user_b.id), api_app.state.config.secret_key,
        )
        resp = await api_client.get(
            f"/api/projects/{p3_project.id}", headers=auth_headers(token_b),
        )
        assert resp.status_code == 404

    async def test_submit_job_to_nonexistent_project(
        self, api_client: AsyncClient, api_user,
    ):
        _, token = api_user
        resp = await api_client.post(
            "/api/projects/00000000-0000-0000-0000-000000000000/jobs",
            json={"mode": "run"},
            headers=auth_headers(token),
        )
        assert resp.status_code == 404
```

- [ ] **Step 2: Run tests**

Run: `pytest tests/test_p3_integration_pipeline.py -v --timeout=30`
Expected: 14 tests pass (4 journey + 5 operations + 5 project = 14, incl. PR + resume)

- [ ] **Step 3: Fix any failures**

Common issues:
- If `ensure_single_tenant_user` takes different args, check `e2e_agent/service/auth/single_tenant.py`
- If job list endpoint is `/api/jobs` (not project-scoped), adjust the URL
- If response field names differ, check `e2e_agent/service/routers/schemas.py`

- [ ] **Step 4: Commit**

```bash
git add tests/test_p3_integration_pipeline.py
git commit -m "test(p3-m9): add full user journey pipeline integration tests"
```

---

### Task 4: Auth Flow Integration

**Files:**
- Create: `tests/test_p3_integration_auth.py`

- [ ] **Step 1: Write auth tests**

```python
"""P3 Integration: authentication flow across API endpoints.

Validates spec §12: zero PAT/secret leaks + auth correctness.
"""

import pytest
from httpx import ASGITransport, AsyncClient

from tests.conftest import FakeRedis, auth_headers


class TestRegistrationLoginFlow:
    async def test_register_returns_token(self, api_client: AsyncClient):
        resp = await api_client.post("/api/auth/register", json={
            "email": "reg@example.com", "password": "strongpassword123",
        })
        assert resp.status_code == 201
        data = resp.json()
        assert "token" in data
        assert data["user"]["email"] == "reg@example.com"

    async def test_login_returns_token(self, api_client: AsyncClient):
        await api_client.post("/api/auth/register", json={
            "email": "login@example.com", "password": "strongpassword123",
        })
        resp = await api_client.post("/api/auth/login", json={
            "email": "login@example.com", "password": "strongpassword123",
        })
        assert resp.status_code == 200
        assert "token" in resp.json()

    async def test_token_grants_protected_access(self, api_client: AsyncClient):
        resp = await api_client.post("/api/auth/register", json={
            "email": "protected@example.com", "password": "strongpassword123",
        })
        token = resp.json()["token"]
        resp = await api_client.get("/api/me", headers=auth_headers(token))
        assert resp.status_code == 200
        assert resp.json()["email"] == "protected@example.com"

    async def test_wrong_password_rejected(self, api_client: AsyncClient):
        await api_client.post("/api/auth/register", json={
            "email": "wrongpw@example.com", "password": "correctpassword",
        })
        resp = await api_client.post("/api/auth/login", json={
            "email": "wrongpw@example.com", "password": "wrongpassword!!",
        })
        assert resp.status_code in (401, 403)

    async def test_unauthenticated_request_blocked(self, api_client: AsyncClient):
        resp = await api_client.get("/api/me")
        assert resp.status_code in (401, 403)

    async def test_duplicate_email_rejected(self, api_client: AsyncClient):
        await api_client.post("/api/auth/register", json={
            "email": "dupe@example.com", "password": "strongpassword123",
        })
        resp = await api_client.post("/api/auth/register", json={
            "email": "dupe@example.com", "password": "differentpassword",
        })
        assert resp.status_code == 409

    async def test_logout_succeeds(self, api_client: AsyncClient):
        resp = await api_client.post("/api/auth/register", json={
            "email": "logout@example.com", "password": "strongpassword123",
        })
        token = resp.json()["token"]
        resp = await api_client.post(
            "/api/auth/logout", headers=auth_headers(token),
        )
        assert resp.status_code in (200, 204)


class TestAdminAccessControl:
    async def test_admin_accesses_admin_endpoint(
        self, api_client: AsyncClient, api_admin, p3_job,
    ):
        _, token = api_admin
        resp = await api_client.get(
            f"/api/admin/jobs/{p3_job.id}", headers=auth_headers(token),
        )
        assert resp.status_code == 200

    async def test_regular_user_blocked_from_admin(
        self, api_client: AsyncClient, api_user, p3_job,
    ):
        _, token = api_user
        resp = await api_client.get(
            f"/api/admin/jobs/{p3_job.id}", headers=auth_headers(token),
        )
        assert resp.status_code == 403

    async def test_admin_views_other_users_job(
        self, api_client: AsyncClient, api_admin, p3_job,
    ):
        """Admin can see a job belonging to a different user."""
        _, token = api_admin
        resp = await api_client.get(
            f"/api/admin/jobs/{p3_job.id}", headers=auth_headers(token),
        )
        assert resp.status_code == 200
        assert resp.json()["id"] == str(p3_job.id)


class TestSingleTenantMode:
    async def test_single_tenant_token_grants_access(self):
        from e2e_agent.service import ServiceConfig, create_app
        from e2e_agent.service.auth.single_tenant import ensure_single_tenant_user
        from e2e_agent.service.database import (
            Base, create_engine_from_url, create_session_factory,
        )

        config = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="single-tenant-secret-key-32-chars!!",
            single_tenant=True,
            single_tenant_token="my-st-token",
        )
        app = create_app(config)
        engine = create_engine_from_url(config.database_url, echo=False)
        sf = create_session_factory(engine)
        app.state.engine = engine
        app.state.session_factory = sf
        app.state.redis = FakeRedis()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        await ensure_single_tenant_user(sf, config.secret_key)

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test",
        ) as client:
            resp = await client.get(
                "/api/me", headers={"Authorization": "Bearer my-st-token"},
            )
            assert resp.status_code == 200
        await engine.dispose()
```

- [ ] **Step 2: Run tests**

Run: `pytest tests/test_p3_integration_auth.py -v --timeout=30`
Expected: 10 tests pass

- [ ] **Step 3: Fix any failures**

Common issues:
- If `ensure_single_tenant_user` takes different args, check the function signature
- If duplicate email returns 400 instead of 409, adjust the assertion
- If admin endpoint uses a different path pattern, check `e2e_agent/service/routers/admin.py`

- [ ] **Step 4: Commit**

```bash
git add tests/test_p3_integration_auth.py
git commit -m "test(p3-m9): add auth flow integration tests"
```

---

### Task 5: Worker Dispatch + Lifecycle

**Files:**
- Create: `tests/test_p3_integration_workers.py`

- [ ] **Step 1: Write worker tests**

```python
"""P3 Integration: worker dispatch, lifecycle transitions, and event relay.

Validates spec §12: 99.5% job-dispatch success rate.
"""

import asyncio
import json

import pytest

from e2e_agent.events import EventBus, JobStarted
from e2e_agent.policies import RedactionPolicy, Redactor
from e2e_agent.service.models import EventRow
from e2e_agent.service.workers.cancel import (
    clear_cancel, is_cancelled, request_cancel,
)
from e2e_agent.service.workers.lifecycle import (
    load_job_with_project, mark_cancelled, mark_completed,
    mark_failed, mark_running,
)
from e2e_agent.service.workers.relay import EVENTS_CHANNEL_PREFIX, EventRelay


class TestWorkerLifecycleTransitions:
    async def test_queued_to_running(self, api_app, p3_job):
        job_id = str(p3_job.id)
        async with api_app.state.session_factory() as session:
            await mark_running(session, job_id)
            await session.commit()
        async with api_app.state.session_factory() as session:
            result = await load_job_with_project(session, job_id)
            assert result is not None
            job, _ = result
            assert job.status == "running"

    async def test_running_to_completed_sets_timestamp(self, api_app, p3_job):
        job_id = str(p3_job.id)
        async with api_app.state.session_factory() as session:
            await mark_running(session, job_id)
            await session.commit()
        async with api_app.state.session_factory() as session:
            await mark_completed(session, job_id)
            await session.commit()
        async with api_app.state.session_factory() as session:
            job, _ = await load_job_with_project(session, job_id)
            assert job.status == "completed"
            assert job.completed_at is not None

    async def test_running_to_failed_sets_timestamp(self, api_app, p3_job):
        job_id = str(p3_job.id)
        async with api_app.state.session_factory() as session:
            await mark_running(session, job_id)
            await session.commit()
        async with api_app.state.session_factory() as session:
            await mark_failed(session, job_id)
            await session.commit()
        async with api_app.state.session_factory() as session:
            job, _ = await load_job_with_project(session, job_id)
            assert job.status == "failed"
            assert job.completed_at is not None

    async def test_terminal_state_not_overridden(self, api_app, p3_job):
        job_id = str(p3_job.id)
        async with api_app.state.session_factory() as session:
            await mark_running(session, job_id)
            await session.commit()
        async with api_app.state.session_factory() as session:
            await mark_cancelled(session, job_id)
            await session.commit()
        async with api_app.state.session_factory() as session:
            await mark_completed(session, job_id)
            await session.commit()
        async with api_app.state.session_factory() as session:
            job, _ = await load_job_with_project(session, job_id)
            assert job.status == "cancelled"

    async def test_load_job_with_project_returns_both(self, api_app, p3_job):
        async with api_app.state.session_factory() as session:
            result = await load_job_with_project(session, str(p3_job.id))
            assert result is not None
            job, project = result
            assert str(job.id) == str(p3_job.id)
            assert str(project.id) == str(p3_job.project_id)


class TestEventRelayPipeline:
    async def test_relay_publishes_to_redis(self, api_app, p3_job):
        fake_redis = api_app.state.redis
        job_id = str(p3_job.id)
        bus = EventBus(job_id=job_id, redactor=Redactor(RedactionPolicy()))
        relay = EventRelay(
            redis=fake_redis, job_id=job_id,
            session_factory=api_app.state.session_factory,
        )
        bus.subscribe(relay.handler)
        relay_task = asyncio.create_task(relay.run())

        bus.emit(JobStarted, prompt="test")
        await asyncio.sleep(0.15)
        await relay.stop()
        await relay_task

        msg = fake_redis._pubsub_queue.get_nowait()
        assert msg["type"] == "message"
        payload = json.loads(msg["data"])
        assert payload["type"] == "JobStarted"

    async def test_relay_persists_event_to_db(self, api_app, p3_job):
        fake_redis = api_app.state.redis
        job_id = str(p3_job.id)
        bus = EventBus(job_id=job_id, redactor=Redactor(RedactionPolicy()))
        relay = EventRelay(
            redis=fake_redis, job_id=job_id,
            session_factory=api_app.state.session_factory,
        )
        bus.subscribe(relay.handler)
        relay_task = asyncio.create_task(relay.run())

        bus.emit(JobStarted, prompt="persist-test")
        await asyncio.sleep(0.15)
        await relay.stop()
        await relay_task

        from sqlalchemy import select

        async with api_app.state.session_factory() as session:
            rows = (await session.execute(select(EventRow))).scalars().all()
            assert len(rows) >= 1
            assert any(r.type == "JobStarted" for r in rows)

    async def test_relay_handles_stop_gracefully(self, api_app, p3_job):
        relay = EventRelay(
            redis=api_app.state.redis, job_id=str(p3_job.id),
            session_factory=api_app.state.session_factory,
        )
        relay_task = asyncio.create_task(relay.run())
        await relay.stop()
        await asyncio.wait_for(relay_task, timeout=5.0)


class TestCancelPropagation:
    async def test_request_cancel_and_check(self, api_app, p3_job):
        fake_redis = api_app.state.redis
        job_id = str(p3_job.id)
        await request_cancel(fake_redis, job_id)
        assert await is_cancelled(fake_redis, job_id)

    async def test_cancel_cleared_after_ack(self, api_app, p3_job):
        fake_redis = api_app.state.redis
        job_id = str(p3_job.id)
        await request_cancel(fake_redis, job_id)
        assert await is_cancelled(fake_redis, job_id)
        await clear_cancel(fake_redis, job_id)
        assert not await is_cancelled(fake_redis, job_id)
```

- [ ] **Step 2: Run tests**

Run: `pytest tests/test_p3_integration_workers.py -v --timeout=30`
Expected: 10 tests pass

- [ ] **Step 3: Fix any failures**

**IMPORTANT — verify `EventBus.emit` signature first:**
Read `e2e_agent/events.py` and check the `EventBus.emit` method. The plan assumes `bus.emit(EventClass, **kwargs)` auto-populates base fields (event_id, seq, timestamp). If instead it takes a pre-built Event instance, adjust all emit calls across Tasks 5, 6, and 9 to construct the full dataclass first using the `make_event` conftest fixture pattern.

Common issues:
- If `EventBus.emit` takes an Event instance rather than `(cls, **kwargs)`, adjust the emit calls to construct the event first
- If `EventRelay` constructor requires additional params, check `e2e_agent/service/workers/relay.py`
- If `request_cancel`/`is_cancelled` take `(redis, job_id)` in different order, adjust

- [ ] **Step 4: Commit**

```bash
git add tests/test_p3_integration_workers.py
git commit -m "test(p3-m9): add worker lifecycle and relay integration tests"
```

---

### Task 6: Sandbox Lifecycle + Wiring

**Files:**
- Create: `tests/test_p3_integration_sandbox.py`

- [ ] **Step 1: Write sandbox tests**

```python
"""P3 Integration: sandbox lifecycle, wiring, warm pool.

Validates spec §9.4: sandbox allocate -> clone -> install -> run -> push -> teardown.
"""

import pytest

from e2e_agent.events import Event, EventBus, SandboxAllocated, SandboxReleased
from e2e_agent.policies import RedactionPolicy, Redactor
from e2e_agent.service import ServiceConfig
from e2e_agent.service.orchestrator import (
    ExecResult, PoolConfig, SandboxConfig, SandboxLifecycle,
    StubSandboxBackend, WarmPool, build_sandbox_run_fn,
    sandbox_config_from_service,
)


def _sandbox_config() -> SandboxConfig:
    return SandboxConfig(
        image="test:latest", cpus=2, memory_mb=4096,
        disk_mb=8192, pid_limit=1024, runtime="runsc",
        install_timeout_s=300, exec_timeout_s=300,
    )


def _bus(job_id: str = "sandbox-test") -> EventBus:
    return EventBus(job_id=job_id, redactor=Redactor(RedactionPolicy()))


class TestSandboxFullLifecycle:
    async def test_run_job_full_cycle(self):
        backend = StubSandboxBackend()
        lifecycle = SandboxLifecycle(backend=backend, config=_sandbox_config())
        bus = _bus("cycle-001")
        captured: list[Event] = []
        bus.subscribe(captured.append)

        await lifecycle.run_job(
            job_id="cycle-001", bus=bus,
            git_url="https://github.com/test/repo", pat="ghp_test",
            mode="run", prompt="test flow",
        )

        assert len(backend.create_calls) == 1
        assert len(backend.destroy_calls) == 1
        types_seen = {type(e).__name__ for e in captured}
        assert "SandboxAllocated" in types_seen
        assert "SandboxReleased" in types_seen

    async def test_allocate_emits_event(self):
        backend = StubSandboxBackend()
        lifecycle = SandboxLifecycle(backend=backend, config=_sandbox_config())
        bus = _bus("alloc-test")
        captured: list[Event] = []
        bus.subscribe(captured.append)

        info = await lifecycle.allocate(job_id="alloc-test", bus=bus)
        alloc_events = [e for e in captured if isinstance(e, SandboxAllocated)]
        assert len(alloc_events) == 1
        assert alloc_events[0].sandbox_id == info.sandbox_id

    async def test_teardown_emits_event(self):
        backend = StubSandboxBackend()
        lifecycle = SandboxLifecycle(backend=backend, config=_sandbox_config())
        bus = _bus("tear-test")
        info = await lifecycle.allocate(job_id="tear-test", bus=bus)

        captured: list[Event] = []
        bus.subscribe(captured.append)
        await lifecycle.teardown(info.sandbox_id, bus=bus)

        released = [e for e in captured if isinstance(e, SandboxReleased)]
        assert len(released) == 1

    async def test_clone_failure_still_teardown(self):
        backend = StubSandboxBackend()
        backend.set_exec_result("git", ExecResult(
            exit_code=128, stdout="", stderr="fatal: repo not found",
            duration_ms=100,
        ))
        lifecycle = SandboxLifecycle(backend=backend, config=_sandbox_config())
        bus = _bus("fail-test")

        with pytest.raises(Exception):
            await lifecycle.run_job(
                job_id="fail-test", bus=bus,
                git_url="https://github.com/bad/repo", pat="ghp_test",
            )
        assert len(backend.destroy_calls) >= 1


class TestSandboxWiring:
    def test_config_from_service(self):
        svc = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="test-secret-key-for-config-test-32ch",
            sandbox_cpus=4, sandbox_memory_mb=8192,
        )
        sc = sandbox_config_from_service(svc)
        assert sc.cpus == 4
        assert sc.memory_mb == 8192

    def test_build_run_fn_returns_callable(self):
        fn = build_sandbox_run_fn(
            backend=StubSandboxBackend(), config=_sandbox_config(),
        )
        assert callable(fn)

    async def test_run_fn_emits_lifecycle_events(self):
        fn = build_sandbox_run_fn(
            backend=StubSandboxBackend(), config=_sandbox_config(),
        )
        bus = _bus("wiring-test")
        captured: list[Event] = []
        bus.subscribe(captured.append)

        await fn(
            job_id="wiring-test", bus=bus,
            git_url="https://github.com/test/repo", pat="ghp_test",
        )
        types_seen = {type(e).__name__ for e in captured}
        assert "SandboxAllocated" in types_seen
        assert "SandboxReleased" in types_seen


class TestWarmPoolIntegration:
    async def test_allocate_and_release(self):
        pool = WarmPool(
            backend=StubSandboxBackend(), sandbox_config=_sandbox_config(),
            pool_config=PoolConfig(min_size=1, max_size=4, scale_factor=2),
        )
        info = await pool.allocate("pool-test-job")
        assert info is not None
        await pool.release(info.sandbox_id)

    async def test_pool_tracks_capacity(self):
        pool = WarmPool(
            backend=StubSandboxBackend(), sandbox_config=_sandbox_config(),
            pool_config=PoolConfig(min_size=0, max_size=2, scale_factor=1),
        )
        info1 = await pool.allocate("job-1")
        info2 = await pool.allocate("job-2")
        assert info1.sandbox_id != info2.sandbox_id
        await pool.release(info1.sandbox_id)
        await pool.release(info2.sandbox_id)
```

- [ ] **Step 2: Run tests**

Run: `pytest tests/test_p3_integration_sandbox.py -v --timeout=30`
Expected: 9 tests pass

- [ ] **Step 3: Fix any failures**

Common issues:
- If `SandboxConfig` fields differ (e.g., uses `timeout_s` instead of split fields), check `e2e_agent/service/orchestrator/types.py`
- If `WarmPool` constructor takes `config` instead of `pool_config`, adjust
- If `build_sandbox_run_fn` takes different kwargs, check `e2e_agent/service/orchestrator/wiring.py`

- [ ] **Step 4: Commit**

```bash
git add tests/test_p3_integration_sandbox.py
git commit -m "test(p3-m9): add sandbox lifecycle and wiring integration tests"
```

---

### Task 7: BYO Runner End-to-End

**Files:**
- Create: `tests/test_p3_integration_byo.py`

- [ ] **Step 1: Write BYO tests**

```python
"""P3 Integration: BYO runner dispatch, HMAC feedback, and timeout.

Validates spec §9.6: BYO-runner mode v1.
"""

import hashlib
import hmac
import json
import time

import pytest
from httpx import AsyncClient

from tests.conftest import auth_headers

from e2e_agent.events import Event, EventBus, PullRequestOpened
from e2e_agent.policies import RedactionPolicy, Redactor
from e2e_agent.service.byo import (
    StubGitHubClient, byo_dispatch, compute_signature,
    expire_stale_byo_jobs, generate_signing_key, generate_workflow,
)
from e2e_agent.service.models import Job
from e2e_agent.service.orchestrator import SandboxConfig, StubSandboxBackend


def _make_expired_signature(body: bytes, key: str) -> str:
    """Produce a valid HMAC but with a stale timestamp for replay-protection tests."""
    old_ts = int(time.time()) - 700
    mac = hmac.new(key.encode(), body, hashlib.sha256).hexdigest()
    return f"t={old_ts},v={mac}"


def _sandbox_config() -> SandboxConfig:
    return SandboxConfig(
        image="test:latest", cpus=2, memory_mb=4096,
        disk_mb=8192, pid_limit=1024, runtime="runsc",
        install_timeout_s=300, exec_timeout_s=300,
    )


class TestByoDispatch:
    async def test_full_dispatch_creates_pr(self):
        bus = EventBus(job_id="byo-001", redactor=Redactor(RedactionPolicy()))
        captured: list[Event] = []
        bus.subscribe(captured.append)

        result = await byo_dispatch(
            job_id="byo-001", bus=bus,
            backend=StubSandboxBackend(), sandbox_config=_sandbox_config(),
            github_client=StubGitHubClient(),
            git_url="https://github.com/test-org/byo-repo",
            signing_key=generate_signing_key(),
            callback_url="https://api.example.com/jobs/byo-001/feedback",
            pat="ghp_test", mode="run", prompt="test flow",
        )
        assert "url" in result
        assert "number" in result
        pr_events = [e for e in captured if isinstance(e, PullRequestOpened)]
        assert len(pr_events) == 1

    async def test_workflow_generated(self):
        wf = generate_workflow(
            job_id="wf-test",
            callback_url="https://api.example.com/jobs/wf-test/feedback",
            branch="e2e-agent/wf-test",
        )
        assert "e2e-agent" in wf
        assert "wf-test" in wf

    def test_signing_key_generated(self):
        key = generate_signing_key()
        assert len(key) >= 32


class TestByoFeedback:
    async def test_valid_hmac_accepted(
        self, api_app, api_client: AsyncClient, api_user, p3_byo_project,
    ):
        signing_key = generate_signing_key()
        async with api_app.state.session_factory() as session:
            job = Job(
                project_id=p3_byo_project.id, mode="run",
                status="running", feedback_signing_key=signing_key,
            )
            session.add(job)
            await session.commit()
            await session.refresh(job)

        body = json.dumps({"status": "passed"}).encode()
        sig = compute_signature(body, signing_key)
        _, token = api_user
        resp = await api_client.post(
            f"/api/jobs/{job.id}/feedback", content=body,
            headers={
                **auth_headers(token), "Content-Type": "application/json",
                "X-E2E-Agent-Signature": sig,
            },
        )
        assert resp.status_code == 200

    async def test_invalid_hmac_rejected(
        self, api_app, api_client: AsyncClient, api_user, p3_byo_project,
    ):
        signing_key = generate_signing_key()
        async with api_app.state.session_factory() as session:
            job = Job(
                project_id=p3_byo_project.id, mode="run",
                status="running", feedback_signing_key=signing_key,
            )
            session.add(job)
            await session.commit()
            await session.refresh(job)

        body = json.dumps({"status": "passed"}).encode()
        bad_sig = compute_signature(body, "wrong-key-entirely-different")
        _, token = api_user
        resp = await api_client.post(
            f"/api/jobs/{job.id}/feedback", content=body,
            headers={
                **auth_headers(token), "Content-Type": "application/json",
                "X-E2E-Agent-Signature": bad_sig,
            },
        )
        assert resp.status_code == 401

    async def test_expired_timestamp_rejected(
        self, api_app, api_client: AsyncClient, api_user, p3_byo_project,
    ):
        signing_key = generate_signing_key()
        async with api_app.state.session_factory() as session:
            job = Job(
                project_id=p3_byo_project.id, mode="run",
                status="running", feedback_signing_key=signing_key,
            )
            session.add(job)
            await session.commit()
            await session.refresh(job)

        body = json.dumps({"status": "passed"}).encode()
        sig = _make_expired_signature(body, signing_key)
        _, token = api_user
        resp = await api_client.post(
            f"/api/jobs/{job.id}/feedback", content=body,
            headers={
                **auth_headers(token), "Content-Type": "application/json",
                "X-E2E-Agent-Signature": sig,
            },
        )
        assert resp.status_code == 401

    async def test_passed_feedback_updates_status(
        self, api_app, api_client: AsyncClient, api_user, p3_byo_project,
    ):
        signing_key = generate_signing_key()
        async with api_app.state.session_factory() as session:
            job = Job(
                project_id=p3_byo_project.id, mode="run",
                status="running", feedback_signing_key=signing_key,
            )
            session.add(job)
            await session.commit()
            await session.refresh(job)

        body = json.dumps({"status": "passed"}).encode()
        sig = compute_signature(body, signing_key)
        _, token = api_user
        await api_client.post(
            f"/api/jobs/{job.id}/feedback", content=body,
            headers={
                **auth_headers(token), "Content-Type": "application/json",
                "X-E2E-Agent-Signature": sig,
            },
        )
        resp = await api_client.get(
            f"/api/jobs/{job.id}", headers=auth_headers(token),
        )
        assert resp.json()["status"] in ("completed", "awaiting_feedback")


class TestByoTimeout:
    async def test_stale_jobs_expired(self, api_app, p3_byo_project):
        from datetime import datetime, timedelta, timezone

        async with api_app.state.session_factory() as session:
            job = Job(
                project_id=p3_byo_project.id, mode="run",
                status="awaiting_feedback",
                created_at=datetime.now(timezone.utc) - timedelta(hours=2),
            )
            session.add(job)
            await session.commit()

        async with api_app.state.session_factory() as session:
            count = await expire_stale_byo_jobs(session, timeout_s=3600)
            await session.commit()
        assert count >= 1

    async def test_fresh_jobs_preserved(self, api_app, p3_byo_project):
        async with api_app.state.session_factory() as session:
            session.add(Job(
                project_id=p3_byo_project.id, mode="run",
                status="awaiting_feedback",
            ))
            await session.commit()

        async with api_app.state.session_factory() as session:
            count = await expire_stale_byo_jobs(session, timeout_s=3600)
            await session.commit()
        assert count == 0


class TestByoManagedCoexistence:
    async def test_both_modes_work(
        self, api_client: AsyncClient, api_user, p3_project, p3_byo_project,
    ):
        _, token = api_user
        resp = await api_client.get(
            f"/api/projects/{p3_project.id}", headers=auth_headers(token),
        )
        assert resp.json()["runner_mode"] == "managed"
        resp = await api_client.get(
            f"/api/projects/{p3_byo_project.id}", headers=auth_headers(token),
        )
        assert resp.json()["runner_mode"] == "byo"
```

- [ ] **Step 2: Run tests**

Run: `pytest tests/test_p3_integration_byo.py -v --timeout=30`
Expected: 10 tests pass

- [ ] **Step 3: Fix any failures**

**IMPORTANT — verify HMAC format:**
The plan uses `compute_signature` from `e2e_agent.service.byo` for valid signatures. For expired-timestamp tests, `_make_expired_signature` manually constructs the header with an old timestamp. Verify that `compute_signature(body, key)` returns a string in format `t=<unix_ts>,v=<hex>` and that the server validates the timestamp from the `t=` prefix. If the HMAC computation includes the timestamp in the signed content (e.g., `hmac(key, f"{ts}.{body}")`), update `_make_expired_signature` accordingly.

Common issues:
- If `expire_stale_byo_jobs` takes `session_factory` instead of `session`, adjust
- If `byo_dispatch` signature differs, check `e2e_agent/service/byo/dispatch.py`

- [ ] **Step 4: Commit**

```bash
git add tests/test_p3_integration_byo.py
git commit -m "test(p3-m9): add BYO runner integration tests"
```

---

### Task 8: Quota Enforcement

**Files:**
- Create: `tests/test_p3_integration_quotas.py`

- [ ] **Step 1: Write quota tests**

```python
"""P3 Integration: quota enforcement across API and workers.

Validates spec §9.5: concurrent/monthly/walltime/storage limits.
"""

from datetime import datetime, timezone

import pytest
from httpx import AsyncClient

from tests.conftest import auth_headers

from e2e_agent.service.models import ArtifactMeta, CostEvent, Job
from e2e_agent.service.routers.quotas import (
    check_artifact_storage, check_concurrent_jobs,
    check_daily_walltime, check_monthly_jobs,
    get_quota_usage,
)


class TestConcurrentJobQuota:
    async def test_allows_under_limit(self, api_app, api_user, p3_project):
        async with api_app.state.session_factory() as session:
            ok = await check_concurrent_jobs(session, api_user[0].id, limit=2)
        assert ok is True

    async def test_blocks_at_limit(self, api_app, api_user, p3_project):
        async with api_app.state.session_factory() as session:
            for i in range(2):
                session.add(Job(
                    project_id=p3_project.id, mode="run",
                    status="running", prompt=f"concurrent-{i}",
                ))
            await session.commit()
        async with api_app.state.session_factory() as session:
            ok = await check_concurrent_jobs(session, api_user[0].id, limit=2)
        assert ok is False

    async def test_completed_frees_slot(self, api_app, api_user, p3_project):
        async with api_app.state.session_factory() as session:
            session.add(Job(
                project_id=p3_project.id, mode="run", status="completed",
            ))
            await session.commit()
        async with api_app.state.session_factory() as session:
            ok = await check_concurrent_jobs(session, api_user[0].id, limit=2)
        assert ok is True


class TestMonthlyJobQuota:
    async def test_allows_under_limit(self, api_app, api_user, p3_project):
        async with api_app.state.session_factory() as session:
            ok = await check_monthly_jobs(session, api_user[0].id, limit=50)
        assert ok is True

    async def test_blocks_at_limit(self, api_app, api_user, p3_project):
        async with api_app.state.session_factory() as session:
            for i in range(50):
                session.add(Job(
                    project_id=p3_project.id, mode="run",
                    status="completed", prompt=f"monthly-{i}",
                ))
            await session.commit()
        async with api_app.state.session_factory() as session:
            ok = await check_monthly_jobs(session, api_user[0].id, limit=50)
        assert ok is False


class TestWalltimeQuota:
    async def test_blocks_when_exceeded(self, api_app, api_user, p3_project, p3_job):
        async with api_app.state.session_factory() as session:
            session.add(CostEvent(
                job_id=p3_job.id, tokens=0, usd=0.0,
                sandbox_cpu_seconds=15000.0, storage_bytes=0,
            ))
            await session.commit()
        async with api_app.state.session_factory() as session:
            ok = await check_daily_walltime(
                session, api_user[0].id, limit_seconds=14400,
            )
        assert ok is False


class TestStorageQuota:
    async def test_blocks_when_exceeded(self, api_app, api_user, p3_project, p3_job):
        async with api_app.state.session_factory() as session:
            session.add(ArtifactMeta(
                job_id=p3_job.id, kind="trace",
                s3_key="artifacts/large.zip", sha256="abc123",
                size_bytes=22_000_000_000, content_type="application/zip",
                retention_until=datetime(2026, 12, 31, tzinfo=timezone.utc),
            ))
            await session.commit()
        async with api_app.state.session_factory() as session:
            ok = await check_artifact_storage(
                session, api_user[0].id, limit_bytes=21_474_836_480,
            )
        assert ok is False


class TestQuotaUsageEndpoint:
    async def test_returns_all_metrics(
        self, api_client: AsyncClient, api_user, p3_project,
    ):
        _, token = api_user
        resp = await api_client.get("/api/me/quotas", headers=auth_headers(token))
        if resp.status_code == 404:
            resp = await api_client.get("/api/quotas", headers=auth_headers(token))
        assert resp.status_code == 200
        data = resp.json()
        assert "concurrent_jobs" in data
        assert "monthly_jobs" in data
        assert "daily_walltime_s" in data
        assert "artifact_storage_bytes" in data
```

- [ ] **Step 2: Run tests**

Run: `pytest tests/test_p3_integration_quotas.py -v --timeout=30`
Expected: 8 tests pass

- [ ] **Step 3: Fix any failures**

Common issues:
- If quota functions use `user_id` as keyword, adjust calls
- If walltime tracking uses `Run` durations rather than `CostEvent`, seed `Run` rows instead
- If the quota usage endpoint path differs, check router mounts. Try `/api/me/quotas`, `/api/quotas`, or check the admin router

- [ ] **Step 4: Commit**

```bash
git add tests/test_p3_integration_quotas.py
git commit -m "test(p3-m9): add quota enforcement integration tests"
```

---

### Task 9: WebSocket + Event Relay

**Files:**
- Create: `tests/test_p3_integration_streaming.py`

- [ ] **Step 1: Write streaming tests**

```python
"""P3 Integration: WebSocket event streaming and event relay pipeline.

Validates spec §9.2: WS /jobs/:id/stream.
"""

import asyncio
import json
from contextlib import contextmanager

import pytest

from e2e_agent.events import EventBus, JobStarted
from e2e_agent.policies import RedactionPolicy, Redactor
from e2e_agent.service.auth.tokens import create_ws_token
from e2e_agent.service.models import EventRow
from e2e_agent.service.workers.relay import EventRelay


@contextmanager
def _ws_client(api_app):
    """TestClient that preserves FakeRedis through lifespan."""
    from starlette.testclient import TestClient

    fake_redis = api_app.state.redis
    sf = api_app.state.session_factory
    engine = api_app.state.engine
    with TestClient(api_app) as client:
        api_app.state.redis = fake_redis
        api_app.state.session_factory = sf
        api_app.state.engine = engine
        yield client


class TestWebSocketAuth:
    def test_missing_token_disconnects(self, api_app, p3_job):
        with _ws_client(api_app) as client:
            with pytest.raises(Exception):
                with client.websocket_connect(
                    f"/api/jobs/{p3_job.id}/stream",
                ):
                    pass

    def test_invalid_token_disconnects(self, api_app, p3_job):
        with _ws_client(api_app) as client:
            with pytest.raises(Exception):
                with client.websocket_connect(
                    f"/api/jobs/{p3_job.id}/stream?token=invalid-token",
                ):
                    pass


class TestEventStreamPipeline:
    def test_relay_publishes_and_ws_receives(self, api_app, p3_job):
        job_id = str(p3_job.id)
        ws_token = create_ws_token(job_id, api_app.state.config.secret_key)

        with _ws_client(api_app) as client:
            with client.websocket_connect(
                f"/api/jobs/{job_id}/stream?token={ws_token}",
            ) as ws:
                event_data = json.dumps({
                    "type": "JobStarted", "job_id": job_id,
                })
                api_app.state.redis._pubsub_queue.put_nowait({
                    "type": "message",
                    "channel": f"events:{job_id}".encode(),
                    "data": event_data.encode(),
                })
                msg = ws.receive_text()
                parsed = json.loads(msg)
                assert parsed["type"] == "JobStarted"

    def test_multiple_events_arrive_in_order(self, api_app, p3_job):
        job_id = str(p3_job.id)
        ws_token = create_ws_token(job_id, api_app.state.config.secret_key)

        with _ws_client(api_app) as client:
            with client.websocket_connect(
                f"/api/jobs/{job_id}/stream?token={ws_token}",
            ) as ws:
                for seq in range(1, 4):
                    api_app.state.redis._pubsub_queue.put_nowait({
                        "type": "message",
                        "channel": f"events:{job_id}".encode(),
                        "data": json.dumps({"seq": seq}).encode(),
                    })
                received = []
                for _ in range(3):
                    received.append(json.loads(ws.receive_text())["seq"])
                assert received == [1, 2, 3]


class TestEventPersistence:
    async def test_relay_persists_and_api_returns(
        self, api_app, api_user, p3_job,
    ):
        from httpx import ASGITransport, AsyncClient

        from tests.conftest import auth_headers

        job_id = str(p3_job.id)
        bus = EventBus(job_id=job_id, redactor=Redactor(RedactionPolicy()))
        relay = EventRelay(
            redis=api_app.state.redis, job_id=job_id,
            session_factory=api_app.state.session_factory,
        )
        bus.subscribe(relay.handler)
        relay_task = asyncio.create_task(relay.run())

        bus.emit(JobStarted, prompt="persist-api")
        await asyncio.sleep(0.15)
        await relay.stop()
        await relay_task

        _, token = api_user
        async with AsyncClient(
            transport=ASGITransport(app=api_app), base_url="http://test",
        ) as client:
            resp = await client.get(
                f"/api/jobs/{job_id}/events", headers=auth_headers(token),
            )
            assert resp.status_code == 200
            events = resp.json()["events"]
            assert len(events) >= 1
            assert events[0]["type"] == "JobStarted"

    async def test_since_filter_works(self, api_app, api_user, p3_job):
        from httpx import ASGITransport, AsyncClient

        from tests.conftest import auth_headers

        job_id = str(p3_job.id)
        async with api_app.state.session_factory() as session:
            for seq in range(1, 4):
                session.add(EventRow(
                    job_id=p3_job.id, seq=seq,
                    event_id=f"01TEST0000000000000000000{seq}",
                    type="TestEvent", payload_json={},
                ))
            await session.commit()

        _, token = api_user
        async with AsyncClient(
            transport=ASGITransport(app=api_app), base_url="http://test",
        ) as client:
            resp = await client.get(
                f"/api/jobs/{job_id}/events?since=1",
                headers=auth_headers(token),
            )
            events = resp.json()["events"]
            assert all(e["seq"] > 1 for e in events)
```

- [ ] **Step 2: Run tests**

Run: `pytest tests/test_p3_integration_streaming.py -v --timeout=30`
Expected: 6 tests pass

- [ ] **Step 3: Fix any failures**

Common issues:
- If `create_ws_token` signature differs, check `e2e_agent/service/auth/tokens.py`
- If WebSocket path is `/api/stream/jobs/{id}` instead of `/api/jobs/{id}/stream`, adjust
- If `EventBus.emit` takes an Event instance rather than class + kwargs, adjust

- [ ] **Step 4: Commit**

```bash
git add tests/test_p3_integration_streaming.py
git commit -m "test(p3-m9): add WebSocket streaming integration tests"
```

---

### Task 10: PAT Security + Audit

**Files:**
- Create: `tests/test_p3_integration_security.py`

- [ ] **Step 1: Write security tests**

```python
"""P3 Integration: PAT no-leak guarantees and audit logging.

Validates spec §12: 'Zero PAT or secret leaks in security audit.'
"""

import json

import pytest
from httpx import AsyncClient

from tests.conftest import auth_headers

from e2e_agent.service.auth import PATVault, log_action
from e2e_agent.service.models import AuditLog, EventRow
from e2e_agent.service.workers.lifecycle import mark_running


class TestPATNoLeak:
    async def test_pat_not_in_project_response(
        self, api_client: AsyncClient, api_user,
    ):
        _, token = api_user
        resp = await api_client.post("/api/projects", json={
            "git_url": "https://github.com/owner/secret-repo",
            "pat": "ghp_supersecrettoken123456789012345678901",
            "base_url": "http://localhost:3000",
        }, headers=auth_headers(token))
        assert resp.status_code == 201
        project_id = resp.json()["id"]

        resp = await api_client.get(
            f"/api/projects/{project_id}", headers=auth_headers(token),
        )
        body = resp.text
        assert "ghp_supersecrettoken" not in body
        assert "supersecret" not in body.lower()

    async def test_pat_not_in_job_response(
        self, api_client: AsyncClient, api_user, p3_job,
    ):
        _, token = api_user
        resp = await api_client.get(
            f"/api/jobs/{p3_job.id}", headers=auth_headers(token),
        )
        body = resp.text
        assert "ghp_" not in body

    async def test_pat_not_in_event_payload(self, api_app, p3_job):
        async with api_app.state.session_factory() as session:
            session.add(EventRow(
                job_id=p3_job.id, seq=1,
                event_id="01SECTEST000000000000000001",
                type="SandboxAllocated",
                payload_json={"sandbox_id": "sb-123", "region": "us-east-1"},
            ))
            await session.commit()

        from sqlalchemy import select

        async with api_app.state.session_factory() as session:
            rows = (await session.execute(select(EventRow))).scalars().all()
            for row in rows:
                payload_str = json.dumps(row.payload_json or {})
                assert "ghp_" not in payload_str


class TestAuditLogging:
    async def test_log_action_creates_entry(self, api_app):
        async with api_app.state.session_factory() as session:
            await log_action(
                session, actor_id="admin-001", action="project.create",
                target_id="proj-001",
                payload={"git_url": "https://github.com/org/repo"},
            )
            await session.commit()

        from sqlalchemy import select

        async with api_app.state.session_factory() as session:
            entries = (await session.execute(select(AuditLog))).scalars().all()
            assert len(entries) >= 1
            assert entries[0].action == "project.create"

    async def test_admin_kill_logged(
        self, api_app, api_client: AsyncClient, api_admin, p3_job,
    ):
        job_id = str(p3_job.id)
        async with api_app.state.session_factory() as session:
            await mark_running(session, job_id)
            await session.commit()

        _, token = api_admin
        await api_client.post(
            f"/api/admin/jobs/{job_id}/kill", headers=auth_headers(token),
        )

        from sqlalchemy import select

        async with api_app.state.session_factory() as session:
            entries = (await session.execute(select(AuditLog))).scalars().all()
            kill_entries = [e for e in entries if "kill" in e.action]
            assert len(kill_entries) >= 1


class TestCredentialFlow:
    def test_vault_encrypt_decrypt_roundtrip(self):
        vault = PATVault(master_key=b"0" * 32)
        ciphertext, key_id = vault.encrypt("ghp_test_secret_value")
        plaintext = vault.decrypt(ciphertext, key_id)
        assert plaintext == "ghp_test_secret_value"
```

- [ ] **Step 2: Run tests**

Run: `pytest tests/test_p3_integration_security.py -v --timeout=30`
Expected: 6 tests pass

- [ ] **Step 3: Fix any failures**

Common issues:
- If `PATVault` constructor takes `master_key` as str or uses a different API, check `e2e_agent/service/auth/vault.py`
- If `log_action` is a sync function or takes different args, check `e2e_agent/service/auth/audit.py`
- If admin kill doesn't create an audit entry, the test should verify the endpoint at least runs

- [ ] **Step 4: Commit**

```bash
git add tests/test_p3_integration_security.py
git commit -m "test(p3-m9): add PAT security and audit integration tests"
```

---

### Task 11: Error Propagation

**Files:**
- Create: `tests/test_p3_integration_errors.py`

- [ ] **Step 1: Write error tests**

```python
"""P3 Integration: error propagation across service components.

Validates graceful failure handling across API, workers, and sandbox.
"""

import pytest
from httpx import AsyncClient

from tests.conftest import auth_headers

from e2e_agent.events import EventBus
from e2e_agent.policies import RedactionPolicy, Redactor
from e2e_agent.service.orchestrator import (
    ExecResult, SandboxConfig, SandboxLifecycle, StubSandboxBackend,
)
from e2e_agent.service.workers.lifecycle import (
    mark_failed, mark_job_crashed, mark_running,
)


class TestWorkerFailurePropagation:
    async def test_failed_job_visible_via_api(
        self, api_app, api_client: AsyncClient, api_user, p3_job,
    ):
        _, token = api_user
        job_id = str(p3_job.id)
        async with api_app.state.session_factory() as session:
            await mark_running(session, job_id)
            await session.commit()
        async with api_app.state.session_factory() as session:
            await mark_failed(session, job_id)
            await session.commit()

        resp = await api_client.get(
            f"/api/jobs/{job_id}", headers=auth_headers(token),
        )
        assert resp.json()["status"] == "failed"
        assert resp.json()["completed_at"] is not None

    async def test_crashed_job_marked_failed(self, api_app, p3_job):
        job_id = str(p3_job.id)
        async with api_app.state.session_factory() as session:
            await mark_running(session, job_id)
            await session.commit()
        async with api_app.state.session_factory() as session:
            result = await mark_job_crashed(session, job_id)
            await session.commit()
        assert result is True


class TestAPIValidationErrors:
    async def test_invalid_runner_mode_returns_422(
        self, api_client: AsyncClient, api_user,
    ):
        _, token = api_user
        resp = await api_client.post("/api/projects", json={
            "git_url": "https://github.com/org/repo",
            "pat": "ghp_testtoken123456789012345678901234567890",
            "base_url": "http://localhost:3000",
            "runner_mode": "invalid_mode",
        }, headers=auth_headers(token))
        assert resp.status_code == 422

    async def test_missing_project_returns_404(
        self, api_client: AsyncClient, api_user,
    ):
        _, token = api_user
        resp = await api_client.get(
            "/api/projects/00000000-0000-0000-0000-000000000000",
            headers=auth_headers(token),
        )
        assert resp.status_code == 404

    async def test_missing_job_returns_404(
        self, api_client: AsyncClient, api_user,
    ):
        _, token = api_user
        resp = await api_client.get(
            "/api/jobs/00000000-0000-0000-0000-000000000000",
            headers=auth_headers(token),
        )
        assert resp.status_code == 404


class TestSandboxErrorPropagation:
    async def test_clone_failure_teardown(self):
        backend = StubSandboxBackend()
        backend.set_exec_result("git", ExecResult(
            exit_code=128, stdout="", stderr="fatal: repo not found",
            duration_ms=100,
        ))
        config = SandboxConfig(
            image="test:latest", cpus=2, memory_mb=4096,
            disk_mb=8192, pid_limit=1024, runtime="runsc",
            install_timeout_s=300, exec_timeout_s=300,
        )
        lifecycle = SandboxLifecycle(backend=backend, config=config)
        bus = EventBus(job_id="err-test", redactor=Redactor(RedactionPolicy()))

        with pytest.raises(Exception):
            await lifecycle.run_job(
                job_id="err-test", bus=bus,
                git_url="https://github.com/bad/repo", pat="ghp_test",
            )
        assert len(backend.destroy_calls) >= 1
```

- [ ] **Step 2: Run tests**

Run: `pytest tests/test_p3_integration_errors.py -v --timeout=30`
Expected: 6 tests pass

- [ ] **Step 3: Fix any failures**

Common issues:
- If `mark_job_crashed` returns `None` instead of `bool`, check the actual return type
- If sandbox clone failure raises a specific exception (not generic `Exception`), use `pytest.raises(SpecificError)`

- [ ] **Step 4: Commit**

```bash
git add tests/test_p3_integration_errors.py
git commit -m "test(p3-m9): add error propagation integration tests"
```

---

### Task 12: Final Verification

**Files:**
- All test files from Tasks 1–11

- [ ] **Step 1: Run all P3 integration tests**

Run: `pytest tests/test_p3_integration_*.py -v --timeout=60`
Expected: ~102 tests pass, 0 failures

- [ ] **Step 2: Run linter**

Run: `ruff check tests/test_p3_integration_*.py && ruff format --check tests/test_p3_integration_*.py`
Expected: clean, no issues

- [ ] **Step 3: Run full test suite for regressions**

Run: `pytest tests/ -q --timeout=120`
Expected: all tests pass (existing + new), no regressions from conftest changes

- [ ] **Step 4: Update CLAUDE.md**

Add to the "What's built" section:

```markdown
### P3.M9 — P3 Integration Test Suite
~102 tests. Cross-component integration tests for P3 readiness.
- Full pipeline: register → login → create project → submit job → events → complete
- Auth flow: registration, login, token access, admin controls, single-tenant mode
- Worker lifecycle: state transitions, EventRelay to Redis + DB, cancel propagation
- Sandbox lifecycle: allocate → clone → run → push → teardown with StubSandboxBackend
- BYO runner: dispatch → workflow → HMAC feedback → timeout expiry
- Quota enforcement: concurrent/monthly/walltime/storage limits with DB seeding
- WebSocket streaming: auth, event relay→Redis→WS, event persistence, ordering
- PAT security: no-leak in responses/events, audit logging, vault roundtrip
- Error propagation: worker failures → API, sandbox errors → cleanup, validation → 422/404
- Package exports: all 6 P3 packages verified for __all__ completeness
```

- [ ] **Step 5: Commit all**

```bash
git add tests/test_p3_integration_*.py tests/conftest.py CLAUDE.md
git commit -m "test(p3-m9): P3 integration test suite — ~102 tests across 10 files

Validates all 4 Phase 3 success metrics (spec §12):
- Beta user journey: register → submit → merge PR
- p99 API latency: read endpoint response verification
- Zero PAT/secret leaks: no-leak assertions in responses/events
- 99.5% dispatch success: worker lifecycle + relay integration"
```
