# P3.M5 API Endpoints Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement all REST and WebSocket API endpoints for the e2e-agent web service (spec §9.2), including project CRUD, job lifecycle, event streaming, BYO-runner feedback, artifact access, admin operations, and quota enforcement.

**Architecture:** FastAPI routers organized by resource (`projects`, `jobs`, `stream`, `admin`) under `e2e_agent/service/routers/`. Ownership verification via dependency injection. Quota enforcement (concurrent, monthly, daily walltime) before job creation. WebSocket event streaming via Redis pubsub subscription. BYO-runner feedback authenticated with HMAC-SHA256. Artifact access via S3 signed URL redirect. Admin endpoints behind `require_admin` dependency.

**Tech Stack:** FastAPI routers, Pydantic v2 request/response schemas, SQLAlchemy async queries, Redis pubsub (WebSocket streaming), Redis keys (cancellation), HMAC-SHA256 (BYO feedback auth), httpx AsyncClient (testing)

---

## File Structure

### New files

| File | Responsibility |
|------|---------------|
| `e2e_agent/service/routers/__init__.py` | Package exports with `__all__` |
| `e2e_agent/service/routers/schemas.py` | Pydantic v2 request/response models + model→response converters |
| `e2e_agent/service/routers/deps.py` | Ownership dependencies (`load_user_project`, `load_user_job`) |
| `e2e_agent/service/routers/quotas.py` | Quota checking (`check_concurrent_jobs`, `check_monthly_jobs`, `check_daily_walltime`) |
| `e2e_agent/service/routers/projects.py` | `project_router`: `POST /projects`, `POST /projects/{project_id}/jobs` |
| `e2e_agent/service/routers/jobs.py` | `jobs_router`: `GET /jobs/{job_id}`, events, cancel, resume, pr, feedback, artifacts |
| `e2e_agent/service/routers/stream.py` | `stream_router`: `WS /jobs/{job_id}/stream` |
| `e2e_agent/service/routers/admin.py` | `admin_router`: `GET /admin/jobs/{job_id}`, `POST /admin/jobs/{job_id}/kill` |

### Test files

| File | Covers |
|------|--------|
| `tests/test_api_schemas.py` | Schema validation, field validators, serialization |
| `tests/test_api_deps.py` | Ownership dep success + 404 deny paths |
| `tests/test_api_quotas.py` | Concurrent, monthly, daily walltime under/over limits |
| `tests/test_api_projects.py` | POST /projects: success, idempotent, validation |
| `tests/test_api_jobs.py` | All /jobs/* endpoints: CRUD, control, PR, feedback, artifacts |
| `tests/test_api_stream.py` | WebSocket: connect, receive events, auth rejection |
| `tests/test_api_admin.py` | Admin get/kill: access control, state transitions |
| `tests/test_api_wiring.py` | Routers registered in app, OpenAPI paths present |
| `tests/test_api_exports.py` | `__all__` completeness and importability |

### Modified files

| File | Changes |
|------|---------|
| `e2e_agent/service/models.py:67-87` | Add `feedback_signing_key` nullable column to Job |
| `e2e_agent/service/auth/csrf.py:46-63` | Exempt `X-E2E-Agent-Signature` header from CSRF check |
| `e2e_agent/service/app.py:34-53` | Include 4 new routers in `create_app` |
| `e2e_agent/service/__init__.py:1-56` | Add routers subpackage re-exports |
| `tests/conftest.py` | Add `FakeRedis`, `api_app`, `api_client`, `api_user`, `api_admin`, `auth_headers` |

---

## Tasks

### Task 1: Routers package + Pydantic request/response schemas

**Files:**
- Create: `e2e_agent/service/routers/__init__.py`
- Create: `e2e_agent/service/routers/schemas.py`
- Test: `tests/test_api_schemas.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_api_schemas.py
"""Tests for API request/response schemas (spec §9.2)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError


class TestProjectCreateRequest:
    def test_valid_project(self):
        from e2e_agent.service.routers.schemas import ProjectCreateRequest

        req = ProjectCreateRequest(
            git_url="https://github.com/user/repo",
            pat="ghp_abc123",
            base_url="https://app.example.com",
        )
        assert req.runner_mode == "managed"

    def test_byo_runner_mode(self):
        from e2e_agent.service.routers.schemas import ProjectCreateRequest

        req = ProjectCreateRequest(
            git_url="https://github.com/user/repo",
            pat="ghp_abc123",
            base_url="https://app.example.com",
            runner_mode="byo",
        )
        assert req.runner_mode == "byo"

    def test_rejects_invalid_runner_mode(self):
        from e2e_agent.service.routers.schemas import ProjectCreateRequest

        with pytest.raises(ValidationError, match="runner_mode"):
            ProjectCreateRequest(
                git_url="https://github.com/user/repo",
                pat="ghp_abc123",
                base_url="https://app.example.com",
                runner_mode="invalid",
            )

    def test_rejects_invalid_base_url(self):
        from e2e_agent.service.routers.schemas import ProjectCreateRequest

        with pytest.raises(ValidationError, match="base_url"):
            ProjectCreateRequest(
                git_url="https://github.com/user/repo",
                pat="ghp_abc123",
                base_url="ftp://bad.example.com",
            )

    def test_rejects_extra_fields(self):
        from e2e_agent.service.routers.schemas import ProjectCreateRequest

        with pytest.raises(ValidationError):
            ProjectCreateRequest(
                git_url="https://github.com/user/repo",
                pat="ghp_abc123",
                base_url="https://app.example.com",
                extra_field="bad",
            )


class TestJobCreateRequest:
    def test_valid_run_job(self):
        from e2e_agent.service.routers.schemas import JobCreateRequest

        req = JobCreateRequest(mode="run", prompt="test the login flow")
        assert req.mode == "run"
        assert req.force_rerun is False

    def test_valid_repair_with_scope(self):
        from e2e_agent.service.routers.schemas import JobCreateRequest

        req = JobCreateRequest(mode="repair", scope=["/login", "/signup"])
        assert req.scope == ["/login", "/signup"]

    def test_rejects_invalid_mode(self):
        from e2e_agent.service.routers.schemas import JobCreateRequest

        with pytest.raises(ValidationError, match="mode"):
            JobCreateRequest(mode="invalid")


class TestFeedbackRequest:
    def test_valid_passed(self):
        from e2e_agent.service.routers.schemas import FeedbackRequest

        req = FeedbackRequest(status="passed")
        assert req.report is None

    def test_valid_failed_with_report(self):
        from e2e_agent.service.routers.schemas import FeedbackRequest

        req = FeedbackRequest(status="failed", report={"errors": ["timeout"]})
        assert req.report == {"errors": ["timeout"]}

    def test_rejects_invalid_status(self):
        from e2e_agent.service.routers.schemas import FeedbackRequest

        with pytest.raises(ValidationError, match="status"):
            FeedbackRequest(status="maybe")


class TestResponseModels:
    def test_project_response_fields(self):
        from e2e_agent.service.routers.schemas import ProjectResponse

        resp = ProjectResponse(
            id="abc", git_url="https://g.com/r", base_url="https://a.com",
            runner_mode="managed", created_at="2026-01-01T00:00:00",
        )
        assert resp.id == "abc"

    def test_job_response_optional_fields(self):
        from e2e_agent.service.routers.schemas import JobResponse

        resp = JobResponse(
            id="abc", project_id="def", mode="run", status="queued",
            prompt=None, scope=None, force_rerun=False, sandbox_id=None,
            created_at="2026-01-01T00:00:00", completed_at=None,
        )
        assert resp.completed_at is None

    def test_event_list_response(self):
        from e2e_agent.service.routers.schemas import EventListResponse, EventResponse

        events = EventListResponse(events=[
            EventResponse(
                event_id="01ABC", seq=1, type="JobStarted",
                parent_event_id=None, payload={"mode": "run"},
                created_at="2026-01-01T00:00:00",
            )
        ])
        assert len(events.events) == 1

    def test_pr_response_pending(self):
        from e2e_agent.service.routers.schemas import PRResponse

        resp = PRResponse(status="pending")
        assert resp.url is None
        assert resp.number is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_api_schemas.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'e2e_agent.service.routers'`

- [ ] **Step 3: Write minimal implementation**

```python
# e2e_agent/service/routers/__init__.py
"""API routers for the e2e-agent web service (spec §9.2)."""

__all__: list[str] = []
```

```python
# e2e_agent/service/routers/schemas.py
"""Pydantic v2 request/response schemas for all API endpoints (spec §9.2)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, field_validator

if TYPE_CHECKING:
    from e2e_agent.service.models import Job, Project


class ProjectCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    git_url: str
    pat: str
    base_url: str
    runner_mode: str = "managed"

    @field_validator("runner_mode")
    @classmethod
    def _validate_runner_mode(cls, v: str) -> str:
        if v not in ("managed", "byo"):
            raise ValueError("runner_mode must be 'managed' or 'byo'")
        return v

    @field_validator("base_url")
    @classmethod
    def _validate_base_url(cls, v: str) -> str:
        if not v.startswith(("http://", "https://")):
            raise ValueError("base_url must start with http:// or https://")
        return v


class ProjectResponse(BaseModel):
    id: str
    git_url: str
    base_url: str
    runner_mode: str
    created_at: str


class JobCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: str
    prompt: str | None = None
    scope: list[str] | None = None
    force_rerun: bool = False

    @field_validator("mode")
    @classmethod
    def _validate_mode(cls, v: str) -> str:
        if v not in ("run", "repair", "explore"):
            raise ValueError("mode must be 'run', 'repair', or 'explore'")
        return v


class JobResponse(BaseModel):
    id: str
    project_id: str
    mode: str
    status: str
    prompt: str | None
    scope: list[str] | dict | None
    force_rerun: bool
    sandbox_id: str | None
    created_at: str
    completed_at: str | None


class EventResponse(BaseModel):
    event_id: str
    seq: int
    type: str
    parent_event_id: str | None
    payload: dict | None
    created_at: str


class EventListResponse(BaseModel):
    events: list[EventResponse]


class FeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str
    report: dict | None = None

    @field_validator("status")
    @classmethod
    def _validate_status(cls, v: str) -> str:
        if v not in ("passed", "failed"):
            raise ValueError("status must be 'passed' or 'failed'")
        return v


class PRResponse(BaseModel):
    url: str | None = None
    number: int | None = None
    status: str


class CancelResponse(BaseModel):
    status: str


class ResumeResponse(BaseModel):
    status: str


def project_response_from_model(project: Project) -> ProjectResponse:
    return ProjectResponse(
        id=str(project.id),
        git_url=project.git_url,
        base_url=project.base_url,
        runner_mode=project.runner_mode,
        created_at=project.created_at.isoformat(),
    )


def job_response_from_model(job: Job) -> JobResponse:
    return JobResponse(
        id=str(job.id),
        project_id=str(job.project_id),
        mode=job.mode,
        status=job.status,
        prompt=job.prompt,
        scope=job.scope,
        force_rerun=job.force_rerun,
        sandbox_id=job.sandbox_id,
        created_at=job.created_at.isoformat(),
        completed_at=job.completed_at.isoformat() if job.completed_at else None,
    )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_api_schemas.py -v`
Expected: all 16 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/routers/__init__.py e2e_agent/service/routers/schemas.py tests/test_api_schemas.py
git commit -m "feat(p3-m5): add routers package and Pydantic request/response schemas"
```

---

### Task 2: API test fixtures

**Files:**
- Modify: `tests/conftest.py`

- [ ] **Step 1: Write a test that needs the fixtures**

```python
# tests/test_api_deps.py  (temporary test to verify fixtures — will be expanded in Task 3)
"""Tests for API test fixtures."""

from __future__ import annotations


class TestApiFixtures:
    async def test_api_app_has_engine(self, api_app):
        assert api_app.state.engine is not None

    async def test_api_client_can_reach_health(self, api_client):
        resp = await api_client.get("/health")
        assert resp.status_code == 200

    async def test_api_user_has_token(self, api_user):
        user, token = api_user
        assert user.email == "test@example.com"
        assert isinstance(token, str)

    async def test_auth_headers_has_bearer(self):
        from tests.conftest import auth_headers

        headers = auth_headers("tok123")
        assert headers["Authorization"] == "Bearer tok123"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_api_deps.py::TestApiFixtures -v`
Expected: FAIL with `fixture 'api_app' not found`

- [ ] **Step 3: Add fixtures to conftest.py**

Append the following to `tests/conftest.py`:

```python
# --- API test fixtures (P3.M5) ---

import asyncio as _asyncio

from e2e_agent.service.app import create_app as _create_app
from e2e_agent.service.config import ServiceConfig as _ServiceConfig
from e2e_agent.service.database import (
    Base as _Base,
    create_engine_from_url as _create_engine,
    create_session_factory as _create_sf,
)
from e2e_agent.service.models import User as _User


class _FakePipeline:
    def __init__(self):
        self._results: list = []

    def zremrangebyscore(self, *a, **kw):
        self._results.append(0)
        return self

    def zadd(self, *a, **kw):
        self._results.append(1)
        return self

    def zcard(self, *a, **kw):
        self._results.append(0)
        return self

    def expire(self, *a, **kw):
        self._results.append(True)
        return self

    async def execute(self):
        return list(self._results)


class _FakePubSub:
    def __init__(self, queue: _asyncio.Queue):
        self._queue = queue

    async def subscribe(self, *channels):
        pass

    async def unsubscribe(self, *channels):
        pass

    async def listen(self):
        while True:
            try:
                msg = await _asyncio.wait_for(self._queue.get(), timeout=0.5)
            except _asyncio.TimeoutError:
                continue
            yield msg

    async def aclose(self):
        pass


class FakeRedis:
    """Minimal fake Redis for API tests. Rate limiter sees 0 count (always allows)."""

    def __init__(self):
        self._data: dict[str, str] = {}
        self._pubsub_queue: _asyncio.Queue = _asyncio.Queue()

    async def get(self, key):
        return self._data.get(key)

    async def set(self, key, value, **kw):
        self._data[key] = value

    async def exists(self, key):
        return 1 if key in self._data else 0

    async def delete(self, *keys):
        for k in keys:
            self._data.pop(k, None)

    async def publish(self, channel, message):
        await self._pubsub_queue.put({
            "type": "message",
            "channel": channel.encode() if isinstance(channel, str) else channel,
            "data": message.encode() if isinstance(message, str) else message,
        })
        return 1

    def pipeline(self):
        return _FakePipeline()

    def pubsub(self):
        return _FakePubSub(self._pubsub_queue)

    async def aclose(self):
        pass


_API_SECRET = "test-secret-key-for-api-tests-only!"


@pytest.fixture
async def api_app():
    """FastAPI test app with in-memory SQLite + FakeRedis."""
    config = _ServiceConfig(
        database_url="sqlite+aiosqlite:///:memory:",
        secret_key=_API_SECRET,
    )
    app = _create_app(config)
    engine = _create_engine(config.database_url, echo=False)
    app.state.engine = engine
    app.state.session_factory = _create_sf(engine)
    app.state.redis = FakeRedis()
    async with engine.begin() as conn:
        await conn.run_sync(_Base.metadata.create_all)
    yield app
    await engine.dispose()


@pytest.fixture
async def api_client(api_app):
    """httpx AsyncClient wired to the test app (no lifespan, no real Redis)."""
    from httpx import ASGITransport, AsyncClient

    async with AsyncClient(
        transport=ASGITransport(app=api_app), base_url="http://test"
    ) as ac:
        yield ac


@pytest.fixture
async def api_user(api_app):
    """Create a regular user; return ``(User, access_token)``."""
    from e2e_agent.service.auth.passwords import hash_password
    from e2e_agent.service.auth.tokens import create_access_token

    async with api_app.state.session_factory() as session:
        user = _User(email="test@example.com", password_hash=hash_password("testpass"))
        session.add(user)
        await session.commit()
        await session.refresh(user)
    token = create_access_token(str(user.id), api_app.state.config.secret_key)
    return user, token


@pytest.fixture
async def api_admin(api_app):
    """Create an admin user; return ``(User, access_token)``."""
    from e2e_agent.service.auth.passwords import hash_password
    from e2e_agent.service.auth.tokens import create_access_token

    async with api_app.state.session_factory() as session:
        admin = _User(
            email="admin@example.com",
            password_hash=hash_password("adminpass"),
            is_admin=True,
        )
        session.add(admin)
        await session.commit()
        await session.refresh(admin)
    token = create_access_token(str(admin.id), api_app.state.config.secret_key)
    return admin, token


def auth_headers(token: str) -> dict[str, str]:
    """Return Authorization header dict for Bearer token."""
    return {"Authorization": f"Bearer {token}"}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_api_deps.py::TestApiFixtures -v`
Expected: all 4 tests PASS

- [ ] **Step 5: Commit**

```bash
git add tests/conftest.py tests/test_api_deps.py
git commit -m "feat(p3-m5): add API test fixtures (FakeRedis, api_app, api_client, api_user)"
```

---

### Task 3: Ownership dependencies

**Files:**
- Create: `e2e_agent/service/routers/deps.py`
- Test: `tests/test_api_deps.py`

- [ ] **Step 1: Write the failing tests**

Replace `tests/test_api_deps.py` with full content:

```python
# tests/test_api_deps.py
"""Tests for API ownership dependencies and test fixtures."""

from __future__ import annotations

import uuid

import pytest

from e2e_agent.service.models import Job, Project
from tests.conftest import auth_headers


class TestApiFixtures:
    async def test_api_app_has_engine(self, api_app):
        assert api_app.state.engine is not None

    async def test_api_client_can_reach_health(self, api_client):
        resp = await api_client.get("/health")
        assert resp.status_code == 200

    async def test_api_user_has_token(self, api_user):
        user, token = api_user
        assert user.email == "test@example.com"
        assert isinstance(token, str)

    async def test_auth_headers_has_bearer(self):
        headers = auth_headers("tok123")
        assert headers["Authorization"] == "Bearer tok123"


class TestLoadUserProject:
    async def test_returns_owned_project(self, api_app, api_user):
        from e2e_agent.service.routers.deps import load_user_project

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id, git_url="https://github.com/u/r",
                base_url="https://app.test",
            )
            session.add(project)
            await session.commit()
            await session.refresh(project)
            result = await load_user_project(project.id, user, session)
            assert result.id == project.id

    async def test_raises_404_for_missing_project(self, api_app, api_user):
        from fastapi import HTTPException

        from e2e_agent.service.routers.deps import load_user_project

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            with pytest.raises(HTTPException) as exc_info:
                await load_user_project(uuid.uuid4(), user, session)
            assert exc_info.value.status_code == 404

    async def test_raises_404_for_other_users_project(self, api_app, api_user):
        from fastapi import HTTPException

        from e2e_agent.service.routers.deps import load_user_project

        user, _ = api_user
        other_user_id = uuid.uuid4()
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=other_user_id, git_url="https://github.com/other/r",
                base_url="https://other.test",
            )
            session.add(project)
            await session.commit()
            await session.refresh(project)
            with pytest.raises(HTTPException) as exc_info:
                await load_user_project(project.id, user, session)
            assert exc_info.value.status_code == 404


class TestLoadUserJob:
    async def test_returns_owned_job(self, api_app, api_user):
        from e2e_agent.service.routers.deps import load_user_job

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id, git_url="https://github.com/u/r",
                base_url="https://app.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            result_job, result_project = await load_user_job(job.id, user, session)
            assert result_job.id == job.id
            assert result_project.id == project.id

    async def test_raises_404_for_missing_job(self, api_app, api_user):
        from fastapi import HTTPException

        from e2e_agent.service.routers.deps import load_user_job

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            with pytest.raises(HTTPException) as exc_info:
                await load_user_job(uuid.uuid4(), user, session)
            assert exc_info.value.status_code == 404

    async def test_raises_404_for_other_users_job(self, api_app, api_user):
        from fastapi import HTTPException

        from e2e_agent.service.routers.deps import load_user_job

        user, _ = api_user
        other_user_id = uuid.uuid4()
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=other_user_id, git_url="https://github.com/x/y",
                base_url="https://x.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            with pytest.raises(HTTPException) as exc_info:
                await load_user_job(job.id, user, session)
            assert exc_info.value.status_code == 404
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_api_deps.py::TestLoadUserProject -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'e2e_agent.service.routers.deps'`

- [ ] **Step 3: Write minimal implementation**

```python
# e2e_agent/service/routers/deps.py
"""Ownership verification dependencies for API endpoints (spec §9.2)."""

from __future__ import annotations

import uuid

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.models import Job, Project, User


async def load_user_project(
    project_id: uuid.UUID,
    user: User,
    db: AsyncSession,
) -> Project:
    project = await db.get(Project, project_id)
    if project is None or project.user_id != user.id:
        raise HTTPException(status_code=404, detail="project not found")
    return project


async def load_user_job(
    job_id: uuid.UUID,
    user: User,
    db: AsyncSession,
) -> tuple[Job, Project]:
    job = await db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    project = await db.get(Project, job.project_id)
    if project is None or project.user_id != user.id:
        raise HTTPException(status_code=404, detail="job not found")
    return job, project
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_api_deps.py -v`
Expected: all 10 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/routers/deps.py tests/test_api_deps.py
git commit -m "feat(p3-m5): add project/job ownership verification dependencies"
```

---

### Task 4: Quota checking

**Files:**
- Create: `e2e_agent/service/routers/quotas.py`
- Test: `tests/test_api_quotas.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_api_quotas.py
"""Tests for quota enforcement functions (spec §9.5)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from e2e_agent.service.models import Job, Project


class TestCheckConcurrentJobs:
    async def test_allows_under_limit(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import check_concurrent_jobs

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            result = await check_concurrent_jobs(session, user.id)
            assert result is True

    async def test_blocks_at_limit(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import check_concurrent_jobs

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id, git_url="https://github.com/u/r",
                base_url="https://a.test",
            )
            session.add(project)
            await session.flush()
            for _ in range(2):
                session.add(Job(project_id=project.id, mode="run", status="running"))
            await session.commit()
            result = await check_concurrent_jobs(session, user.id, limit=2)
            assert result is False


class TestCheckMonthlyJobs:
    async def test_allows_under_limit(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import check_monthly_jobs

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            result = await check_monthly_jobs(session, user.id)
            assert result is True

    async def test_blocks_at_limit(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import check_monthly_jobs

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id, git_url="https://github.com/u/r",
                base_url="https://a.test",
            )
            session.add(project)
            await session.flush()
            for _ in range(3):
                session.add(Job(project_id=project.id, mode="run"))
            await session.commit()
            result = await check_monthly_jobs(session, user.id, limit=3)
            assert result is False


class TestCheckDailyWalltime:
    async def test_allows_under_limit(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import check_daily_walltime

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            result = await check_daily_walltime(session, user.id)
            assert result is True

    async def test_blocks_over_limit(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import check_daily_walltime

        user, _ = api_user
        now = datetime.now(UTC)
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id, git_url="https://github.com/u/r",
                base_url="https://a.test",
            )
            session.add(project)
            await session.flush()
            session.add(Job(
                project_id=project.id, mode="run", status="completed",
                created_at=now - timedelta(hours=3),
                completed_at=now - timedelta(hours=1),
            ))
            await session.commit()
            result = await check_daily_walltime(session, user.id, limit_seconds=3600)
            assert result is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_api_quotas.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'e2e_agent.service.routers.quotas'`

- [ ] **Step 3: Write minimal implementation**

```python
# e2e_agent/service/routers/quotas.py
"""Quota enforcement functions (spec §9.5)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.enums import JobStatus
from e2e_agent.service.models import Job, Project

CONCURRENT_LIMIT = 2
MONTHLY_LIMIT = 50
DAILY_WALLTIME_LIMIT = 14400
EVENTS_PAGE_LIMIT = 500


async def check_concurrent_jobs(
    session: AsyncSession,
    user_id: uuid.UUID,
    limit: int = CONCURRENT_LIMIT,
) -> bool:
    stmt = (
        select(func.count())
        .select_from(Job)
        .join(Project, Job.project_id == Project.id)
        .where(Project.user_id == user_id, Job.status == JobStatus.RUNNING)
    )
    result = await session.execute(stmt)
    return result.scalar_one() < limit


async def check_monthly_jobs(
    session: AsyncSession,
    user_id: uuid.UUID,
    limit: int = MONTHLY_LIMIT,
) -> bool:
    now = datetime.now(UTC)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    stmt = (
        select(func.count())
        .select_from(Job)
        .join(Project, Job.project_id == Project.id)
        .where(Project.user_id == user_id, Job.created_at >= month_start)
    )
    result = await session.execute(stmt)
    return result.scalar_one() < limit


async def check_daily_walltime(
    session: AsyncSession,
    user_id: uuid.UUID,
    limit_seconds: int = DAILY_WALLTIME_LIMIT,
) -> bool:
    now = datetime.now(UTC)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    stmt = (
        select(Job.created_at, Job.completed_at)
        .join(Project, Job.project_id == Project.id)
        .where(
            Project.user_id == user_id,
            Job.created_at >= day_start,
            Job.completed_at.is_not(None),
        )
    )
    result = await session.execute(stmt)
    total = sum((row.completed_at - row.created_at).total_seconds() for row in result)
    return total < limit_seconds
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_api_quotas.py -v`
Expected: all 6 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/routers/quotas.py tests/test_api_quotas.py
git commit -m "feat(p3-m5): add quota enforcement (concurrent, monthly, daily walltime)"
```

---

### Task 5: POST /projects endpoint

**Files:**
- Create: `e2e_agent/service/routers/projects.py`
- Modify: `e2e_agent/service/app.py`
- Test: `tests/test_api_projects.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_api_projects.py
"""Tests for project and job creation endpoints (spec §9.2)."""

from __future__ import annotations

import pytest

from tests.conftest import auth_headers


class TestCreateProject:
    async def test_creates_project(self, api_client, api_user):
        _, token = api_user
        resp = await api_client.post(
            "/projects",
            json={
                "git_url": "https://github.com/user/repo",
                "pat": "ghp_test123",
                "base_url": "https://app.example.com",
            },
            headers=auth_headers(token),
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["git_url"] == "https://github.com/user/repo"
        assert data["runner_mode"] == "managed"
        assert "id" in data

    async def test_idempotent_same_git_url(self, api_client, api_user):
        _, token = api_user
        body = {
            "git_url": "https://github.com/user/repo",
            "pat": "ghp_test123",
            "base_url": "https://app.example.com",
        }
        resp1 = await api_client.post("/projects", json=body, headers=auth_headers(token))
        resp2 = await api_client.post("/projects", json=body, headers=auth_headers(token))
        assert resp1.status_code == 201
        assert resp2.status_code == 201
        assert resp1.json()["id"] == resp2.json()["id"]

    async def test_rejects_invalid_base_url(self, api_client, api_user):
        _, token = api_user
        resp = await api_client.post(
            "/projects",
            json={
                "git_url": "https://github.com/user/repo",
                "pat": "ghp_test123",
                "base_url": "ftp://bad",
            },
            headers=auth_headers(token),
        )
        assert resp.status_code == 422

    async def test_rejects_unauthenticated(self, api_client):
        resp = await api_client.post(
            "/projects",
            json={
                "git_url": "https://github.com/user/repo",
                "pat": "ghp_test123",
                "base_url": "https://app.example.com",
            },
        )
        assert resp.status_code in (401, 403)

    async def test_encrypts_pat(self, api_app, api_client, api_user):
        _, token = api_user
        resp = await api_client.post(
            "/projects",
            json={
                "git_url": "https://github.com/user/enc",
                "pat": "ghp_secret_pat",
                "base_url": "https://app.example.com",
            },
            headers=auth_headers(token),
        )
        assert resp.status_code == 201
        project_id = resp.json()["id"]
        from e2e_agent.service.models import PAT
        from sqlalchemy import select
        async with api_app.state.session_factory() as session:
            import uuid
            stmt = select(PAT).where(PAT.project_id == uuid.UUID(project_id))
            result = await session.execute(stmt)
            pat_row = result.scalar_one()
            assert pat_row.ciphertext != "ghp_secret_pat"
            assert pat_row.key_id == "v1"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_api_projects.py::TestCreateProject -v`
Expected: FAIL (404 because router not registered or import error)

- [ ] **Step 3: Write implementation**

```python
# e2e_agent/service/routers/projects.py
"""Project and job creation endpoints (spec §9.2)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.auth.deps import ActiveUserDep
from e2e_agent.service.auth.vault import PATVault
from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.deps import get_config, get_db
from e2e_agent.service.models import Job, PAT, Project
from e2e_agent.service.routers.quotas import (
    check_concurrent_jobs,
    check_daily_walltime,
    check_monthly_jobs,
)
from e2e_agent.service.routers.schemas import (
    JobCreateRequest,
    JobResponse,
    ProjectCreateRequest,
    ProjectResponse,
    job_response_from_model,
    project_response_from_model,
)

project_router = APIRouter(tags=["projects"])
DbDep = Annotated[AsyncSession, Depends(get_db)]
ConfigDep = Annotated[ServiceConfig, Depends(get_config)]


@project_router.post("/projects", status_code=201)
async def create_project(
    body: ProjectCreateRequest,
    user: ActiveUserDep,
    db: DbDep,
    config: ConfigDep,
) -> ProjectResponse:
    existing = await db.execute(
        select(Project).where(Project.user_id == user.id, Project.git_url == body.git_url)
    )
    project = existing.scalar_one_or_none()
    if project is not None:
        return project_response_from_model(project)

    project = Project(
        user_id=user.id,
        git_url=body.git_url,
        base_url=body.base_url,
        runner_mode=body.runner_mode,
    )
    db.add(project)
    await db.flush()

    vault = PATVault(config.secret_key)
    ciphertext, key_id = vault.encrypt(body.pat)
    pat = PAT(
        user_id=user.id, project_id=project.id,
        ciphertext=ciphertext, key_id=key_id,
    )
    db.add(pat)
    await db.commit()
    await db.refresh(project)
    return project_response_from_model(project)


@project_router.post("/projects/{project_id}/jobs", status_code=201)
async def create_job(
    project_id: uuid.UUID,
    body: JobCreateRequest,
    user: ActiveUserDep,
    db: DbDep,
    config: ConfigDep,
) -> JobResponse:
    project = await db.get(Project, project_id)
    if project is None or project.user_id != user.id:
        raise HTTPException(status_code=404, detail="project not found")

    if not await check_concurrent_jobs(db, user.id, config.max_concurrent_jobs_per_user):
        raise HTTPException(status_code=429, detail="concurrent job limit reached")
    if not await check_monthly_jobs(db, user.id):
        raise HTTPException(status_code=429, detail="monthly job limit reached")
    if not await check_daily_walltime(db, user.id):
        raise HTTPException(status_code=429, detail="daily walltime limit reached")

    import secrets

    signing_key = secrets.token_hex(32) if project.runner_mode == "byo" else None
    job = Job(
        project_id=project.id,
        mode=body.mode,
        prompt=body.prompt,
        scope=body.scope,
        force_rerun=body.force_rerun,
        feedback_signing_key=signing_key,
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)

    from e2e_agent.service.workers.actors import dispatch_job

    dispatch_job.send(str(job.id))
    return job_response_from_model(job)
```

Then wire the router into the app — add to `e2e_agent/service/app.py`:

```python
# In create_app, after app.include_router(health_router), add:
from e2e_agent.service.routers.projects import project_router
app.include_router(project_router)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_api_projects.py::TestCreateProject -v`
Expected: all 5 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/routers/projects.py e2e_agent/service/app.py tests/test_api_projects.py
git commit -m "feat(p3-m5): add POST /projects endpoint with PAT encryption and idempotency"
```

---

### Task 6: POST /projects/:id/jobs endpoint

**Files:**
- Modify: `tests/test_api_projects.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_api_projects.py`:

```python
class TestCreateJob:
    async def test_creates_job(self, api_client, api_user, api_app):
        _, token = api_user
        proj_resp = await api_client.post(
            "/projects",
            json={
                "git_url": "https://github.com/u/r",
                "pat": "ghp_123",
                "base_url": "https://a.test",
            },
            headers=auth_headers(token),
        )
        project_id = proj_resp.json()["id"]
        resp = await api_client.post(
            f"/projects/{project_id}/jobs",
            json={"mode": "run", "prompt": "test login"},
            headers=auth_headers(token),
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["mode"] == "run"
        assert data["status"] == "queued"
        assert data["prompt"] == "test login"

    async def test_rejects_nonexistent_project(self, api_client, api_user):
        import uuid

        _, token = api_user
        fake_id = str(uuid.uuid4())
        resp = await api_client.post(
            f"/projects/{fake_id}/jobs",
            json={"mode": "run"},
            headers=auth_headers(token),
        )
        assert resp.status_code == 404

    async def test_rejects_concurrent_limit(self, api_app, api_client, api_user):
        _, token = api_user
        proj_resp = await api_client.post(
            "/projects",
            json={
                "git_url": "https://github.com/u/quota",
                "pat": "ghp_q",
                "base_url": "https://q.test",
            },
            headers=auth_headers(token),
        )
        project_id = proj_resp.json()["id"]
        import uuid
        from e2e_agent.service.models import Job
        async with api_app.state.session_factory() as session:
            for _ in range(2):
                session.add(Job(
                    project_id=uuid.UUID(project_id), mode="run", status="running",
                ))
            await session.commit()
        resp = await api_client.post(
            f"/projects/{project_id}/jobs",
            json={"mode": "run"},
            headers=auth_headers(token),
        )
        assert resp.status_code == 429

    async def test_rejects_invalid_mode(self, api_client, api_user):
        _, token = api_user
        proj_resp = await api_client.post(
            "/projects",
            json={
                "git_url": "https://github.com/u/mode",
                "pat": "ghp_m",
                "base_url": "https://m.test",
            },
            headers=auth_headers(token),
        )
        project_id = proj_resp.json()["id"]
        resp = await api_client.post(
            f"/projects/{project_id}/jobs",
            json={"mode": "invalid"},
            headers=auth_headers(token),
        )
        assert resp.status_code == 422
```

- [ ] **Step 2: Run test to verify it passes**

Run: `pytest tests/test_api_projects.py -v`
Expected: all 9 tests PASS (implementation already exists in Task 5)

- [ ] **Step 3: Commit**

```bash
git add tests/test_api_projects.py
git commit -m "test(p3-m5): add job creation endpoint tests with quota enforcement"
```

---

### Task 7: GET /jobs/:id endpoint

**Files:**
- Create: `e2e_agent/service/routers/jobs.py`
- Modify: `e2e_agent/service/app.py`
- Test: `tests/test_api_jobs.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_api_jobs.py
"""Tests for job endpoints (spec §9.2)."""

from __future__ import annotations

import uuid

import pytest

from e2e_agent.service.models import Job, Project
from tests.conftest import auth_headers


class TestGetJob:
    async def test_returns_job(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id, git_url="https://g.com/r", base_url="https://a.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", prompt="test it")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)
        resp = await api_client.get(f"/jobs/{job_id}", headers=auth_headers(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["mode"] == "run"
        assert data["prompt"] == "test it"
        assert data["status"] == "queued"

    async def test_returns_404_for_missing_job(self, api_client, api_user):
        _, token = api_user
        resp = await api_client.get(
            f"/jobs/{uuid.uuid4()}", headers=auth_headers(token),
        )
        assert resp.status_code == 404

    async def test_returns_404_for_other_users_job(self, api_app, api_client, api_user):
        _, token = api_user
        other_user_id = uuid.uuid4()
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=other_user_id, git_url="https://g.com/x", base_url="https://x.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)
        resp = await api_client.get(f"/jobs/{job_id}", headers=auth_headers(token))
        assert resp.status_code == 404

    async def test_rejects_unauthenticated(self, api_client):
        resp = await api_client.get(f"/jobs/{uuid.uuid4()}")
        assert resp.status_code in (401, 403)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_api_jobs.py::TestGetJob -v`
Expected: FAIL (404 because jobs router not registered)

- [ ] **Step 3: Write implementation**

```python
# e2e_agent/service/routers/jobs.py
"""Job lifecycle endpoints (spec §9.2)."""

from __future__ import annotations

import hashlib
import hmac as _hmac
import time
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.auth.deps import ActiveUserDep
from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.deps import get_config, get_db, get_redis
from e2e_agent.service.enums import JobStatus
from e2e_agent.service.models import ArtifactMeta, EventRow, Job, Project
from e2e_agent.service.routers.schemas import (
    CancelResponse,
    EventListResponse,
    EventResponse,
    FeedbackRequest,
    JobResponse,
    PRResponse,
    ResumeResponse,
    job_response_from_model,
)

jobs_router = APIRouter(tags=["jobs"])
DbDep = Annotated[AsyncSession, Depends(get_db)]
ConfigDep = Annotated[ServiceConfig, Depends(get_config)]


async def _load_user_job(
    job_id: uuid.UUID, user: ActiveUserDep, db: DbDep,
) -> tuple[Job, Project]:
    job = await db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    project = await db.get(Project, job.project_id)
    if project is None or project.user_id != user.id:
        raise HTTPException(status_code=404, detail="job not found")
    return job, project


@jobs_router.get("/jobs/{job_id}")
async def get_job(
    job_id: uuid.UUID, user: ActiveUserDep, db: DbDep,
) -> JobResponse:
    job, _ = await _load_user_job(job_id, user, db)
    return job_response_from_model(job)
```

Wire into app — add to `create_app` in `e2e_agent/service/app.py`:

```python
from e2e_agent.service.routers.jobs import jobs_router
app.include_router(jobs_router)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_api_jobs.py::TestGetJob -v`
Expected: all 4 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/routers/jobs.py e2e_agent/service/app.py tests/test_api_jobs.py
git commit -m "feat(p3-m5): add GET /jobs/{job_id} endpoint with ownership verification"
```

---

### Task 8: GET /jobs/:id/events endpoint

**Files:**
- Modify: `e2e_agent/service/routers/jobs.py`
- Modify: `tests/test_api_jobs.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_api_jobs.py`:

```python
class TestGetEvents:
    async def test_returns_events(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id, git_url="https://g.com/ev", base_url="https://e.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run")
            session.add(job)
            await session.flush()
            from e2e_agent.service.models import EventRow
            for i in range(3):
                session.add(EventRow(
                    job_id=job.id, seq=i + 1, event_id=f"EVT{i:024d}",
                    type="StepStarted", payload_json={"step": i},
                ))
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.get(
            f"/jobs/{job_id}/events", headers=auth_headers(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["events"]) == 3

    async def test_filters_by_since(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id, git_url="https://g.com/since", base_url="https://s.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run")
            session.add(job)
            await session.flush()
            from e2e_agent.service.models import EventRow
            for i in range(5):
                session.add(EventRow(
                    job_id=job.id, seq=i + 1, event_id=f"SNC{i:024d}",
                    type="StepStarted",
                ))
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.get(
            f"/jobs/{job_id}/events?since=3", headers=auth_headers(token),
        )
        data = resp.json()
        assert len(data["events"]) == 2
        assert data["events"][0]["seq"] == 4

    async def test_returns_empty_list(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id, git_url="https://g.com/empty", base_url="https://em.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run")
            session.add(job)
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.get(
            f"/jobs/{job_id}/events", headers=auth_headers(token),
        )
        assert resp.json()["events"] == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_api_jobs.py::TestGetEvents -v`
Expected: FAIL (404 because endpoint not defined)

- [ ] **Step 3: Add events endpoint to jobs.py**

Append to `e2e_agent/service/routers/jobs.py`:

```python
@jobs_router.get("/jobs/{job_id}/events")
async def get_events(
    job_id: uuid.UUID, user: ActiveUserDep, db: DbDep,
    since: int = 0, limit: int = 500,
) -> EventListResponse:
    job, _ = await _load_user_job(job_id, user, db)
    from e2e_agent.service.routers.quotas import EVENTS_PAGE_LIMIT

    capped = min(limit, EVENTS_PAGE_LIMIT)
    stmt = (
        select(EventRow)
        .where(EventRow.job_id == job.id, EventRow.seq > since)
        .order_by(EventRow.seq)
        .limit(capped)
    )
    result = await db.execute(stmt)
    rows = result.scalars().all()
    return EventListResponse(
        events=[
            EventResponse(
                event_id=row.event_id,
                seq=row.seq,
                type=row.type,
                parent_event_id=row.parent_event_id,
                payload=row.payload_json,
                created_at=row.created_at.isoformat(),
            )
            for row in rows
        ]
    )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_api_jobs.py -v`
Expected: all 7 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/routers/jobs.py tests/test_api_jobs.py
git commit -m "feat(p3-m5): add GET /jobs/{job_id}/events with since-seq filtering"
```

---

### Task 9: POST /jobs/:id/cancel + POST /jobs/:id/resume

**Files:**
- Modify: `e2e_agent/service/routers/jobs.py`
- Modify: `tests/test_api_jobs.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_api_jobs.py`:

```python
class TestCancelJob:
    async def test_cancels_running_job(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id, git_url="https://g.com/cancel", base_url="https://c.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="running")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)
        resp = await api_client.post(
            f"/jobs/{job_id}/cancel", headers=auth_headers(token),
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "cancelled"

    async def test_rejects_completed_job(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id, git_url="https://g.com/canc2", base_url="https://c2.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="completed")
            session.add(job)
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.post(
            f"/jobs/{job_id}/cancel", headers=auth_headers(token),
        )
        assert resp.status_code == 409


class TestResumeJob:
    async def test_resumes_awaiting_job(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id, git_url="https://g.com/resume", base_url="https://r.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="awaiting_feedback")
            session.add(job)
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.post(
            f"/jobs/{job_id}/resume", headers=auth_headers(token),
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "resumed"

    async def test_rejects_non_awaiting_job(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id, git_url="https://g.com/res2", base_url="https://r2.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="running")
            session.add(job)
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.post(
            f"/jobs/{job_id}/resume", headers=auth_headers(token),
        )
        assert resp.status_code == 409
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_api_jobs.py::TestCancelJob tests/test_api_jobs.py::TestResumeJob -v`
Expected: FAIL (404 or 405 because endpoints not defined)

- [ ] **Step 3: Add cancel/resume endpoints to jobs.py**

Append to `e2e_agent/service/routers/jobs.py`:

```python
@jobs_router.post("/jobs/{job_id}/cancel")
async def cancel_job(
    job_id: uuid.UUID, user: ActiveUserDep, db: DbDep,
    redis=Depends(get_redis),
) -> CancelResponse:
    job, _ = await _load_user_job(job_id, user, db)
    if job.status not in (JobStatus.QUEUED, JobStatus.RUNNING):
        raise HTTPException(status_code=409, detail="job cannot be cancelled")
    from e2e_agent.service.workers.cancel import request_cancel

    await request_cancel(redis, str(job.id))
    job.status = JobStatus.CANCELLED
    job.completed_at = datetime.now(UTC)
    await db.commit()
    return CancelResponse(status="cancelled")


@jobs_router.post("/jobs/{job_id}/resume")
async def resume_job(
    job_id: uuid.UUID, user: ActiveUserDep, db: DbDep,
) -> ResumeResponse:
    job, _ = await _load_user_job(job_id, user, db)
    if job.status != JobStatus.AWAITING_FEEDBACK:
        raise HTTPException(status_code=409, detail="job is not awaiting feedback")
    job.status = JobStatus.RUNNING
    await db.commit()
    return ResumeResponse(status="resumed")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_api_jobs.py -v`
Expected: all 11 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/routers/jobs.py tests/test_api_jobs.py
git commit -m "feat(p3-m5): add POST /jobs/{id}/cancel and /resume endpoints"
```

---

### Task 10: POST /jobs/:id/pr endpoint

**Files:**
- Modify: `e2e_agent/service/routers/jobs.py`
- Modify: `tests/test_api_jobs.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_api_jobs.py`:

```python
class TestCreatePR:
    async def test_returns_pending_when_no_pr(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id, git_url="https://g.com/pr1", base_url="https://pr.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="completed")
            session.add(job)
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.post(
            f"/jobs/{job_id}/pr", headers=auth_headers(token),
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "pending"

    async def test_returns_existing_pr(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id, git_url="https://g.com/pr2", base_url="https://pr2.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="completed")
            session.add(job)
            await session.flush()
            from e2e_agent.service.models import EventRow
            session.add(EventRow(
                job_id=job.id, seq=99, event_id="PR_OPENED_001234567890123",
                type="PullRequestOpened",
                payload_json={"url": "https://github.com/u/r/pull/42", "number": 42},
            ))
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.post(
            f"/jobs/{job_id}/pr", headers=auth_headers(token),
        )
        data = resp.json()
        assert data["status"] == "already_exists"
        assert data["url"] == "https://github.com/u/r/pull/42"
        assert data["number"] == 42

    async def test_rejects_non_terminal_job(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id, git_url="https://g.com/pr3", base_url="https://pr3.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="running")
            session.add(job)
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.post(
            f"/jobs/{job_id}/pr", headers=auth_headers(token),
        )
        assert resp.status_code == 409
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_api_jobs.py::TestCreatePR -v`
Expected: FAIL (404 or 405)

- [ ] **Step 3: Add PR endpoint to jobs.py**

Append to `e2e_agent/service/routers/jobs.py`:

```python
@jobs_router.post("/jobs/{job_id}/pr")
async def create_pr(
    job_id: uuid.UUID, user: ActiveUserDep, db: DbDep,
) -> PRResponse:
    job, _ = await _load_user_job(job_id, user, db)
    if job.status not in (JobStatus.COMPLETED, JobStatus.FAILED):
        raise HTTPException(status_code=409, detail="job not in terminal state")
    stmt = select(EventRow).where(
        EventRow.job_id == job.id, EventRow.type == "PullRequestOpened",
    )
    result = await db.execute(stmt)
    existing = result.scalar_one_or_none()
    if existing is not None:
        payload = existing.payload_json or {}
        return PRResponse(
            url=payload.get("url"), number=payload.get("number"),
            status="already_exists",
        )
    return PRResponse(status="pending")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_api_jobs.py -v`
Expected: all 14 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/routers/jobs.py tests/test_api_jobs.py
git commit -m "feat(p3-m5): add idempotent POST /jobs/{id}/pr endpoint"
```

---

### Task 11: POST /jobs/:id/feedback endpoint

**Files:**
- Modify: `e2e_agent/service/models.py`
- Modify: `e2e_agent/service/auth/csrf.py`
- Modify: `e2e_agent/service/routers/jobs.py`
- Modify: `tests/test_api_jobs.py`

> **Design note:** The CSRF middleware must exempt requests carrying `X-E2E-Agent-Signature` (HMAC-authenticated server-to-server callbacks). Without this, the feedback POST will be rejected with 403 before reaching the handler, because it has no Bearer token and no CSRF cookie.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_api_jobs.py`:

```python
import hashlib
import hmac as _hmac_mod
import time as _time


def _make_signature(body: bytes, key: str, ts: int | None = None) -> str:
    """Build an HMAC-SHA256 signature header value for testing."""
    if ts is None:
        ts = int(_time.time())
    sig = _hmac_mod.new(key.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={ts},v={sig}"


class TestSubmitFeedback:
    async def test_accepts_valid_feedback(self, api_app, api_client, api_user):
        user, _ = api_user
        signing_key = "test-signing-key-256bit-xxxxxxx"
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id, git_url="https://g.com/fb1", base_url="https://fb.test",
            )
            session.add(project)
            await session.flush()
            job = Job(
                project_id=project.id, mode="run", status="running",
                feedback_signing_key=signing_key,
            )
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)
        body = b'{"status": "passed"}'
        sig = _make_signature(body, signing_key)
        resp = await api_client.post(
            f"/jobs/{job_id}/feedback",
            content=body,
            headers={"X-E2E-Agent-Signature": sig, "Content-Type": "application/json"},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "accepted"

    async def test_rejects_missing_signature(self, api_app, api_client, api_user):
        user, _ = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id, git_url="https://g.com/fb2", base_url="https://fb2.test",
            )
            session.add(project)
            await session.flush()
            job = Job(
                project_id=project.id, mode="run", status="running",
                feedback_signing_key="somekey-32-chars-long-xxxxxxxxxx",
            )
            session.add(job)
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.post(
            f"/jobs/{job_id}/feedback",
            content=b'{"status": "passed"}',
            headers={"Content-Type": "application/json"},
        )
        assert resp.status_code == 401

    async def test_rejects_bad_hmac(self, api_app, api_client, api_user):
        user, _ = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id, git_url="https://g.com/fb3", base_url="https://fb3.test",
            )
            session.add(project)
            await session.flush()
            job = Job(
                project_id=project.id, mode="run", status="running",
                feedback_signing_key="correct-key-32-chars-xxxxxxxxxx",
            )
            session.add(job)
            await session.commit()
            job_id = str(job.id)
        body = b'{"status": "passed"}'
        sig = _make_signature(body, "wrong-key-32-chars-xxxxxxxxxxxxx")
        resp = await api_client.post(
            f"/jobs/{job_id}/feedback",
            content=body,
            headers={"X-E2E-Agent-Signature": sig, "Content-Type": "application/json"},
        )
        assert resp.status_code == 401

    async def test_rejects_expired_timestamp(self, api_app, api_client, api_user):
        user, _ = api_user
        signing_key = "expire-key-32-chars-xxxxxxxxxxxx"
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id, git_url="https://g.com/fb5", base_url="https://fb5.test",
            )
            session.add(project)
            await session.flush()
            job = Job(
                project_id=project.id, mode="run", status="running",
                feedback_signing_key=signing_key,
            )
            session.add(job)
            await session.commit()
            job_id = str(job.id)
        body = b'{"status": "passed"}'
        old_ts = int(_time.time()) - 700  # older than 600s max_age
        sig = _make_signature(body, signing_key, ts=old_ts)
        resp = await api_client.post(
            f"/jobs/{job_id}/feedback",
            content=body,
            headers={"X-E2E-Agent-Signature": sig, "Content-Type": "application/json"},
        )
        assert resp.status_code == 401

    async def test_updates_status_on_passed(self, api_app, api_client, api_user):
        user, _ = api_user
        key = "pass-key-32-chars-xxxxxxxxxxxxxx"
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id, git_url="https://g.com/fb4", base_url="https://fb4.test",
            )
            session.add(project)
            await session.flush()
            job = Job(
                project_id=project.id, mode="run", status="running",
                feedback_signing_key=key,
            )
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)
        body = b'{"status": "passed"}'
        sig = _make_signature(body, key)
        await api_client.post(
            f"/jobs/{job_id}/feedback",
            content=body,
            headers={"X-E2E-Agent-Signature": sig, "Content-Type": "application/json"},
        )
        async with api_app.state.session_factory() as session:
            import uuid as _uuid
            refreshed = await session.get(Job, _uuid.UUID(job_id))
            assert refreshed.status == "completed"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_api_jobs.py::TestSubmitFeedback -v`
Expected: FAIL (Job model has no `feedback_signing_key` attribute)

- [ ] **Step 3: Add model column + CSRF exemption + feedback endpoint**

Add to `e2e_agent/service/models.py` in the `Job` class, after `sandbox_id`:

```python
feedback_signing_key: Mapped[str | None] = mapped_column(Text, default=None)
```

Modify `e2e_agent/service/auth/csrf.py` — exempt HMAC-authenticated callbacks from CSRF. Change the dispatch method's mutating-method block to:

```python
if request.method in _MUTATING_METHODS:
    auth = request.headers.get("authorization", "")
    hmac_sig = request.headers.get("x-e2e-agent-signature", "")
    if not auth.lower().startswith("bearer ") and not hmac_sig:
        cookie_token = request.cookies.get(CSRF_COOKIE)
        header_token = request.headers.get(CSRF_HEADER)
        if (
            not cookie_token
            or not header_token
            or cookie_token != header_token
            or not validate_csrf_token(header_token, secret)
        ):
            return JSONResponse(
                status_code=403,
                content={"error": "CSRF validation failed"},
            )
```

Append to `e2e_agent/service/routers/jobs.py`:

```python
@jobs_router.post("/jobs/{job_id}/feedback")
async def submit_feedback(
    request: Request, job_id: uuid.UUID, db: DbDep,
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
    await db.commit()
    return {"status": "accepted"}


def _verify_hmac(body: bytes, signature: str, key: bytes, max_age: int = 600) -> bool:
    try:
        parts = dict(p.split("=", 1) for p in signature.split(","))
        ts = int(parts["t"])
        sig = parts["v"]
    except (KeyError, ValueError):
        return False
    if time.time() - ts > max_age:
        return False
    expected = _hmac.new(key, f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return _hmac.compare_digest(sig, expected)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_api_jobs.py -v`
Expected: all 18 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/models.py e2e_agent/service/routers/jobs.py tests/test_api_jobs.py
git commit -m "feat(p3-m5): add POST /jobs/{id}/feedback with HMAC-SHA256 verification"
```

---

### Task 12: GET /jobs/:id/artifacts/:name endpoint

**Files:**
- Modify: `e2e_agent/service/routers/jobs.py`
- Modify: `tests/test_api_jobs.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_api_jobs.py`:

```python
class TestGetArtifact:
    async def test_redirects_to_signed_url(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id, git_url="https://g.com/art", base_url="https://a.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="completed")
            session.add(job)
            await session.flush()
            from e2e_agent.service.models import ArtifactMeta
            session.add(ArtifactMeta(
                job_id=job.id, kind="trace", s3_key="jobs/123/trace.zip",
                sha256="abc123", size_bytes=1024, content_type="application/zip",
            ))
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.get(
            f"/jobs/{job_id}/artifacts/trace",
            headers=auth_headers(token),
            follow_redirects=False,
        )
        assert resp.status_code == 307
        assert "trace.zip" in resp.headers["location"]

    async def test_returns_404_for_missing_artifact(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id, git_url="https://g.com/art2", base_url="https://a2.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="completed")
            session.add(job)
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.get(
            f"/jobs/{job_id}/artifacts/nonexistent",
            headers=auth_headers(token),
            follow_redirects=False,
        )
        assert resp.status_code == 404
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_api_jobs.py::TestGetArtifact -v`
Expected: FAIL (404 or 405)

- [ ] **Step 3: Add artifact endpoint to jobs.py**

Append to `e2e_agent/service/routers/jobs.py`:

```python
@jobs_router.get("/jobs/{job_id}/artifacts/{name}")
async def get_artifact(
    job_id: uuid.UUID, name: str, user: ActiveUserDep, db: DbDep, config: ConfigDep,
) -> RedirectResponse:
    job, _ = await _load_user_job(job_id, user, db)
    stmt = select(ArtifactMeta).where(
        ArtifactMeta.job_id == job.id, ArtifactMeta.kind == name,
    )
    result = await db.execute(stmt)
    artifact = result.scalar_one_or_none()
    if artifact is None:
        raise HTTPException(status_code=404, detail="artifact not found")
    url = _generate_signed_url(config, artifact.s3_key)
    return RedirectResponse(url=url, status_code=307)


def _generate_signed_url(config: ServiceConfig, s3_key: str, ttl: int = 900) -> str:
    return f"https://{config.s3_bucket}.s3.{config.s3_region}.amazonaws.com/{s3_key}?ttl={ttl}"
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_api_jobs.py -v`
Expected: all 20 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/routers/jobs.py tests/test_api_jobs.py
git commit -m "feat(p3-m5): add GET /jobs/{id}/artifacts/{name} with signed URL redirect"
```

---

### Task 13: WS /jobs/:id/stream endpoint

**Files:**
- Create: `e2e_agent/service/routers/stream.py`
- Modify: `e2e_agent/service/app.py`
- Test: `tests/test_api_stream.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_api_stream.py
"""Tests for WebSocket event streaming (spec §9.2)."""

from __future__ import annotations

import json
import uuid

import pytest
from starlette.testclient import TestClient

from e2e_agent.service.auth.tokens import create_ws_token
from e2e_agent.service.models import Job, Project


@pytest.fixture
async def ws_job(api_app, api_user):
    """Pre-seed a project + running job for WebSocket tests; return (job_id, ws_token)."""
    user, _ = api_user
    async with api_app.state.session_factory() as session:
        project = Project(
            user_id=user.id, git_url="https://g.com/ws", base_url="https://ws.test",
        )
        session.add(project)
        await session.flush()
        job = Job(project_id=project.id, mode="run", status="running")
        session.add(job)
        await session.commit()
        await session.refresh(job)
        job_id = str(job.id)
    token = create_ws_token(str(user.id), job_id, api_app.state.config.secret_key)
    return job_id, token


class TestJobStream:
    def test_rejects_missing_token(self, api_app, api_user):
        with TestClient(api_app) as client:
            with pytest.raises(Exception):
                with client.websocket_connect("/jobs/some-job-id/stream"):
                    pass

    def test_rejects_invalid_token(self, api_app, api_user):
        with TestClient(api_app) as client:
            with pytest.raises(Exception):
                with client.websocket_connect(
                    "/jobs/some-job-id/stream?token=bad-token"
                ):
                    pass

    def test_connects_and_receives_event(self, api_app, ws_job):
        job_id, token = ws_job
        event_data = json.dumps({"type": "StepStarted", "seq": 1})
        # Pre-inject a message into FakeRedis pubsub queue (thread-safe put_nowait)
        api_app.state.redis._pubsub_queue.put_nowait({
            "type": "message",
            "channel": f"events:{job_id}".encode(),
            "data": event_data.encode(),
        })
        with TestClient(api_app) as client:
            with client.websocket_connect(
                f"/jobs/{job_id}/stream?token={token}"
            ) as ws:
                data = ws.receive_text()
                parsed = json.loads(data)
                assert parsed["type"] == "StepStarted"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_api_stream.py -v`
Expected: FAIL (endpoint not defined)

- [ ] **Step 3: Write implementation**

```python
# e2e_agent/service/routers/stream.py
"""WebSocket event streaming endpoint (spec §9.2)."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from e2e_agent.service.auth.deps import ws_authenticate
from e2e_agent.service.workers.relay import EVENTS_CHANNEL_PREFIX

stream_router = APIRouter(tags=["stream"])


@stream_router.websocket("/jobs/{job_id}/stream")
async def job_stream(websocket: WebSocket, job_id: str) -> None:
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=4001, reason="missing token")
        return

    config = websocket.app.state.config
    try:
        ws_authenticate(token, job_id, config.secret_key)
    except ValueError:
        await websocket.close(code=4001, reason="invalid token")
        return

    await websocket.accept()
    redis = websocket.app.state.redis
    pubsub = redis.pubsub()
    channel = f"{EVENTS_CHANNEL_PREFIX}{job_id}"
    await pubsub.subscribe(channel)

    try:
        async for message in pubsub.listen():
            if message["type"] == "message":
                data = message["data"]
                if isinstance(data, bytes):
                    data = data.decode()
                await websocket.send_text(data)
    except (WebSocketDisconnect, asyncio.CancelledError):
        pass
    finally:
        await pubsub.unsubscribe(channel)
        await pubsub.aclose()
```

Wire into app — add to `create_app` in `e2e_agent/service/app.py`:

```python
from e2e_agent.service.routers.stream import stream_router
app.include_router(stream_router)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_api_stream.py -v`
Expected: all 3 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/routers/stream.py e2e_agent/service/app.py tests/test_api_stream.py
git commit -m "feat(p3-m5): add WS /jobs/{id}/stream with JWT auth and Redis pubsub"
```

---

### Task 14: Admin endpoints

**Files:**
- Create: `e2e_agent/service/routers/admin.py`
- Modify: `e2e_agent/service/app.py`
- Test: `tests/test_api_admin.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_api_admin.py
"""Tests for admin endpoints (spec §9.2, §9.5)."""

from __future__ import annotations

import uuid

from e2e_agent.service.models import Job, Project
from tests.conftest import auth_headers


class TestAdminGetJob:
    async def test_returns_job_for_admin(self, api_app, api_client, api_admin):
        admin, token = api_admin
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=admin.id, git_url="https://g.com/adm", base_url="https://adm.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)
        resp = await api_client.get(
            f"/admin/jobs/{job_id}", headers=auth_headers(token),
        )
        assert resp.status_code == 200
        assert resp.json()["mode"] == "run"

    async def test_returns_any_users_job(self, api_app, api_client, api_admin):
        admin, token = api_admin
        other_user_id = uuid.uuid4()
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=other_user_id, git_url="https://g.com/other",
                base_url="https://other.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="repair")
            session.add(job)
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.get(
            f"/admin/jobs/{job_id}", headers=auth_headers(token),
        )
        assert resp.status_code == 200

    async def test_rejects_non_admin(self, api_app, api_client, api_user):
        _, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=uuid.uuid4(), git_url="https://g.com/na",
                base_url="https://na.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run")
            session.add(job)
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.get(
            f"/admin/jobs/{job_id}", headers=auth_headers(token),
        )
        assert resp.status_code == 403


class TestAdminKillJob:
    async def test_kills_running_job(self, api_app, api_client, api_admin):
        admin, token = api_admin
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=admin.id, git_url="https://g.com/kill", base_url="https://k.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="running")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)
        resp = await api_client.post(
            f"/admin/jobs/{job_id}/kill", headers=auth_headers(token),
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "killed"

    async def test_rejects_terminal_job(self, api_app, api_client, api_admin):
        admin, token = api_admin
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=admin.id, git_url="https://g.com/kil2", base_url="https://k2.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="completed")
            session.add(job)
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.post(
            f"/admin/jobs/{job_id}/kill", headers=auth_headers(token),
        )
        assert resp.status_code == 409

    async def test_creates_audit_log(self, api_app, api_client, api_admin):
        admin, token = api_admin
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=admin.id, git_url="https://g.com/kil3", base_url="https://k3.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="running")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)
        await api_client.post(
            f"/admin/jobs/{job_id}/kill", headers=auth_headers(token),
        )
        from e2e_agent.service.models import AuditLog
        from sqlalchemy import select
        async with api_app.state.session_factory() as session:
            result = await session.execute(
                select(AuditLog).where(AuditLog.action == "admin_kill_job")
            )
            entry = result.scalar_one()
            assert entry.target_id == job_id
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_api_admin.py -v`
Expected: FAIL (404 because admin router not registered)

- [ ] **Step 3: Write implementation**

```python
# e2e_agent/service/routers/admin.py
"""Admin endpoints (spec §9.2, §9.5)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.auth.audit import log_action
from e2e_agent.service.auth.deps import require_admin
from e2e_agent.service.deps import get_db, get_redis
from e2e_agent.service.enums import JobStatus
from e2e_agent.service.models import Job, User
from e2e_agent.service.routers.schemas import JobResponse, job_response_from_model

admin_router = APIRouter(prefix="/admin", tags=["admin"])
DbDep = Annotated[AsyncSession, Depends(get_db)]
AdminDep = Annotated[User, Depends(require_admin)]


@admin_router.get("/jobs/{job_id}")
async def admin_get_job(
    job_id: uuid.UUID, admin: AdminDep, db: DbDep,
) -> JobResponse:
    job = await db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return job_response_from_model(job)


@admin_router.post("/jobs/{job_id}/kill")
async def admin_kill_job(
    job_id: uuid.UUID, admin: AdminDep, db: DbDep,
    redis=Depends(get_redis),
) -> dict:
    job = await db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    if job.status in (JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED):
        raise HTTPException(status_code=409, detail="job already in terminal state")
    from e2e_agent.service.workers.cancel import request_cancel

    await request_cancel(redis, str(job.id))
    job.status = JobStatus.CANCELLED
    job.completed_at = datetime.now(UTC)
    await log_action(db, actor_id=admin.id, action="admin_kill_job", target_id=str(job.id))
    await db.commit()
    return {"status": "killed"}
```

Wire into app — add to `create_app` in `e2e_agent/service/app.py`:

```python
from e2e_agent.service.routers.admin import admin_router
app.include_router(admin_router)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_api_admin.py -v`
Expected: all 6 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/routers/admin.py e2e_agent/service/app.py tests/test_api_admin.py
git commit -m "feat(p3-m5): add admin GET/kill endpoints with audit logging"
```

---

### Task 15: Wire all routers + package exports

**Files:**
- Modify: `e2e_agent/service/app.py`
- Modify: `e2e_agent/service/routers/__init__.py`
- Modify: `e2e_agent/service/__init__.py`
- Test: `tests/test_api_wiring.py`
- Test: `tests/test_api_exports.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_api_wiring.py
"""Tests for router wiring into the FastAPI app."""

from __future__ import annotations

from e2e_agent.service.app import create_app
from e2e_agent.service.config import ServiceConfig


def _test_config() -> ServiceConfig:
    return ServiceConfig(
        database_url="sqlite+aiosqlite:///:memory:",
        secret_key="test-secret-key-for-wiring-tests!",
    )


class TestRouterWiring:
    def test_all_spec_paths_registered(self):
        app = create_app(_test_config())
        paths = {route.path for route in app.routes}
        assert "/projects" in paths
        assert "/projects/{project_id}/jobs" in paths
        assert "/jobs/{job_id}" in paths
        assert "/jobs/{job_id}/events" in paths
        assert "/jobs/{job_id}/cancel" in paths
        assert "/jobs/{job_id}/resume" in paths
        assert "/jobs/{job_id}/pr" in paths
        assert "/jobs/{job_id}/feedback" in paths
        assert "/jobs/{job_id}/artifacts/{name}" in paths
        assert "/jobs/{job_id}/stream" in paths
        assert "/admin/jobs/{job_id}" in paths
        assert "/admin/jobs/{job_id}/kill" in paths

    def test_openapi_contains_endpoints(self):
        app = create_app(_test_config())
        schema = app.openapi()
        assert "/projects" in schema["paths"]
        assert "/jobs/{job_id}" in schema["paths"]
        assert "/admin/jobs/{job_id}" in schema["paths"]

    def test_health_routes_still_registered(self):
        app = create_app(_test_config())
        paths = {route.path for route in app.routes}
        assert "/health" in paths
        assert "/ready" in paths
```

```python
# tests/test_api_exports.py
"""Tests for routers package __all__ completeness."""

from __future__ import annotations

import e2e_agent.service.routers as routers_pkg


class TestRoutersExports:
    def test_all_routers_in_all(self):
        expected = {
            "admin_router", "jobs_router", "project_router", "stream_router",
        }
        assert expected.issubset(set(routers_pkg.__all__))

    def test_schemas_importable(self):
        from e2e_agent.service.routers.schemas import (
            CancelResponse,
            EventListResponse,
            EventResponse,
            FeedbackRequest,
            JobCreateRequest,
            JobResponse,
            PRResponse,
            ProjectCreateRequest,
            ProjectResponse,
            ResumeResponse,
        )

        assert ProjectCreateRequest is not None
        assert JobResponse is not None

    def test_deps_importable(self):
        from e2e_agent.service.routers.deps import load_user_job, load_user_project

        assert load_user_project is not None
        assert load_user_job is not None

    def test_quotas_importable(self):
        from e2e_agent.service.routers.quotas import (
            CONCURRENT_LIMIT,
            DAILY_WALLTIME_LIMIT,
            MONTHLY_LIMIT,
            check_concurrent_jobs,
            check_daily_walltime,
            check_monthly_jobs,
        )

        assert CONCURRENT_LIMIT == 2
        assert MONTHLY_LIMIT == 50
        assert DAILY_WALLTIME_LIMIT == 14400

    def test_schema_converters_importable(self):
        from e2e_agent.service.routers.schemas import (
            job_response_from_model,
            project_response_from_model,
        )

        assert callable(job_response_from_model)
        assert callable(project_response_from_model)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_api_wiring.py tests/test_api_exports.py -v`
Expected: Some FAIL (missing exports in `__all__`, missing router includes)

- [ ] **Step 3: Finalize wiring and exports**

Update `e2e_agent/service/__init__.py` — add router imports to the service package. Append before the existing `__all__`:

```python
from e2e_agent.service.routers import (
    admin_router,
    jobs_router,
    project_router,
    stream_router,
)
```

And add to `__all__`:

```python
"admin_router",
"jobs_router",
"project_router",
"stream_router",
```

Update `e2e_agent/service/app.py` — ensure `create_app` includes all routers:

```python
def create_app(config: ServiceConfig) -> FastAPI:
    app = FastAPI(
        title="e2e-agent-service",
        version="0.1.0.dev0",
        lifespan=_lifespan,
    )
    app.state.config = config
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(CSRFMiddleware)
    app.add_middleware(RateLimitMiddleware)
    register_error_handlers(app)
    app.include_router(health_router)

    from e2e_agent.service.routers.admin import admin_router
    from e2e_agent.service.routers.jobs import jobs_router
    from e2e_agent.service.routers.projects import project_router
    from e2e_agent.service.routers.stream import stream_router

    app.include_router(project_router)
    app.include_router(jobs_router)
    app.include_router(stream_router)
    app.include_router(admin_router)
    return app
```

Update `e2e_agent/service/routers/__init__.py`:

```python
"""API routers for the e2e-agent web service (spec §9.2)."""

from e2e_agent.service.routers.admin import admin_router
from e2e_agent.service.routers.deps import load_user_job, load_user_project
from e2e_agent.service.routers.jobs import jobs_router
from e2e_agent.service.routers.projects import project_router
from e2e_agent.service.routers.quotas import (
    CONCURRENT_LIMIT,
    DAILY_WALLTIME_LIMIT,
    MONTHLY_LIMIT,
    check_concurrent_jobs,
    check_daily_walltime,
    check_monthly_jobs,
)
from e2e_agent.service.routers.schemas import (
    CancelResponse,
    EventListResponse,
    EventResponse,
    FeedbackRequest,
    JobCreateRequest,
    JobResponse,
    PRResponse,
    ProjectCreateRequest,
    ProjectResponse,
    ResumeResponse,
    job_response_from_model,
    project_response_from_model,
)
from e2e_agent.service.routers.stream import stream_router

__all__ = [
    "CONCURRENT_LIMIT",
    "CancelResponse",
    "DAILY_WALLTIME_LIMIT",
    "EventListResponse",
    "EventResponse",
    "FeedbackRequest",
    "JobCreateRequest",
    "JobResponse",
    "MONTHLY_LIMIT",
    "PRResponse",
    "ProjectCreateRequest",
    "ProjectResponse",
    "ResumeResponse",
    "admin_router",
    "check_concurrent_jobs",
    "check_daily_walltime",
    "check_monthly_jobs",
    "job_response_from_model",
    "jobs_router",
    "load_user_job",
    "load_user_project",
    "project_router",
    "project_response_from_model",
    "stream_router",
]
```

- [ ] **Step 4: Run ALL tests to verify everything passes**

Run: `pytest tests/test_api_*.py -v`
Expected: all tests PASS across all test files

Run: `ruff check e2e_agent/service/routers/ && ruff format --check e2e_agent/service/routers/`
Expected: clean

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/routers/__init__.py e2e_agent/service/app.py e2e_agent/service/__init__.py tests/test_api_wiring.py tests/test_api_exports.py
git commit -m "feat(p3-m5): wire all routers into app factory and finalize package exports"
```
