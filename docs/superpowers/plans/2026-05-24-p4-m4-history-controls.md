# P4-M4: History + Controls + Templates — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Enable the History tab with a timeline scrubber that freezes Monaco and screencast at any past point, add restart/re-run controls to the job header, and implement project templates (save/reuse project configurations).

**Architecture:** The History tab is powered by a new `historyStore` (Zustand) that tracks `frozenSeq` — when non-null, LiveEditorPage reads frozen file content and screencast frame instead of live state. A `HistoryScrubber` component provides a range slider over the event timeline with play/pause/step controls. A `useHistoryPlayback` hook manages auto-advance timing. Two new backend endpoints support this: `POST /jobs/{job_id}/restart` creates a clone job, and `GET /jobs/{job_id}/file-at` returns file content at a historical seq. Project templates use a new `ProjectTemplate` model with CRUD endpoints and frontend components for save/list/apply.

**Tech Stack:** React 19, TypeScript, Zustand, @tanstack/react-query, Vitest + Testing Library (frontend), pytest + httpx (backend), FastAPI, SQLAlchemy

---

## File Structure

### Backend — New Files

| File | Responsibility |
|------|---------------|
| `tests/test_api_restart.py` | Tests for `POST /jobs/{job_id}/restart` endpoint |
| `tests/test_api_file_at.py` | Tests for `GET /jobs/{job_id}/file-at` endpoint |
| `tests/test_api_templates.py` | Tests for template CRUD endpoints |
| `e2e_agent/service/routers/templates.py` | Template CRUD router |

### Backend — Modified Files

| File | Changes |
|------|---------|
| `e2e_agent/service/models.py` | Add `ProjectTemplate` model |
| `e2e_agent/service/routers/jobs.py` | Add `restart` and `file-at` endpoints |
| `e2e_agent/service/routers/schemas.py` | Add `RestartResponse`, `FileAtResponse`, template schemas |
| `e2e_agent/service/app.py` | Register `template_router` |

### Frontend — New Files

| File | Responsibility |
|------|---------------|
| `frontend/src/stores/historyStore.ts` | Zustand store: frozenSeq, playing, speed, frozen content |
| `frontend/src/components/HistoryScrubber.tsx` | Range slider + play/pause/step controls over event timeline |
| `frontend/src/components/RestartButton.tsx` | Restart/re-run button for completed/failed jobs |
| `frontend/src/components/TemplateList.tsx` | List saved project templates |
| `frontend/src/components/TemplateSaveModal.tsx` | Modal to save project config as a template |
| `frontend/src/hooks/useHistoryPlayback.ts` | Auto-advance hook for history playback |
| `frontend/src/__tests__/historyStore.test.ts` | History store tests |
| `frontend/src/__tests__/HistoryScrubber.test.tsx` | Scrubber component tests |
| `frontend/src/__tests__/useHistoryPlayback.test.ts` | Playback hook tests |
| `frontend/src/__tests__/RestartButton.test.tsx` | Restart button tests |
| `frontend/src/__tests__/TemplateList.test.tsx` | Template list tests |
| `frontend/src/__tests__/TemplateSaveModal.test.tsx` | Template save modal tests |

### Frontend — Modified Files

| File | Changes |
|------|---------|
| `frontend/src/stores/timelineStore.ts` | Add `"history"` to `ActiveTab` union |
| `frontend/src/api/types.ts` | Add `FileAtResponse`, `RestartResponse`, `ProjectTemplate`, template request/response types |
| `frontend/src/api/client.ts` | Add `restartJob()`, `getFileAt()`, template CRUD methods |
| `frontend/src/pages/LiveEditorPage.tsx` | Enable History tab, wire frozen state, add RestartButton |
| `frontend/src/pages/ProjectDetailPage.tsx` | Add "Save as template" button, template list section |
| `frontend/src/__tests__/client.test.ts` | Tests for new API client methods |
| `frontend/src/__tests__/LiveEditorPage.test.tsx` | Tests for History tab + restart |

---

## Tasks

### Task 1: Backend — `POST /jobs/{job_id}/restart` endpoint

**Files:**
- Modify: `e2e_agent/service/routers/schemas.py`
- Modify: `e2e_agent/service/routers/jobs.py`
- Create: `tests/test_api_restart.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_api_restart.py`:

```python
"""Tests for POST /api/jobs/{job_id}/restart endpoint."""

from __future__ import annotations

import pytest

from tests.conftest import auth_headers


class TestRestartJob:
    @pytest.mark.asyncio
    async def test_restart_creates_new_job(self, api_client, api_user, p3_project, p3_job):
        _, token = api_user
        # Complete the original job first
        async with api_client._transport.app.state.session_factory() as session:
            from e2e_agent.service.models import Job

            job = await session.get(Job, p3_job.id)
            job.status = "completed"
            await session.commit()

        resp = await api_client.post(
            f"/api/jobs/{p3_job.id}/restart",
            headers=auth_headers(token),
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["id"] != str(p3_job.id)
        assert data["project_id"] == str(p3_project.id)
        assert data["mode"] == "run"
        assert data["prompt"] == "Test the login flow"
        assert data["status"] == "queued"
        assert data["force_rerun"] is True

    @pytest.mark.asyncio
    async def test_restart_fails_on_running_job(self, api_client, api_user, p3_project, p3_job):
        _, token = api_user
        async with api_client._transport.app.state.session_factory() as session:
            from e2e_agent.service.models import Job

            job = await session.get(Job, p3_job.id)
            job.status = "running"
            await session.commit()

        resp = await api_client.post(
            f"/api/jobs/{p3_job.id}/restart",
            headers=auth_headers(token),
        )
        assert resp.status_code == 409

    @pytest.mark.asyncio
    async def test_restart_fails_for_other_users_job(self, api_client, api_admin, p3_job):
        _, admin_token = api_admin
        resp = await api_client.post(
            f"/api/jobs/{p3_job.id}/restart",
            headers=auth_headers(admin_token),
        )
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_restart_preserves_scope(self, api_client, api_user, p3_project):
        _, token = api_user
        async with api_client._transport.app.state.session_factory() as session:
            from e2e_agent.service.models import Job

            job = Job(
                project_id=p3_project.id,
                mode="repair",
                status="failed",
                prompt="fix login",
                scope={"paths": ["tests/login.spec.ts"]},
            )
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = job.id

        resp = await api_client.post(
            f"/api/jobs/{job_id}/restart",
            headers=auth_headers(token),
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["mode"] == "repair"
        assert data["scope"] == {"paths": ["tests/login.spec.ts"]}
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/Scripts/pytest tests/test_api_restart.py -v`
Expected: FAIL — 404 because endpoint not registered

- [ ] **Step 3: Add RestartResponse schema**

In `e2e_agent/service/routers/schemas.py`, the restart endpoint returns a `JobResponse` (the new job), so no new schema is needed. The endpoint itself is new.

- [ ] **Step 4: Add the restart endpoint**

In `e2e_agent/service/routers/jobs.py`, add after the `resume_job` endpoint:

```python
@jobs_router.post("/jobs/{job_id}/restart", status_code=201)
async def restart_job(
    job_id: uuid.UUID,
    user: ActiveUserDep,
    db: DbDep,
) -> JobResponse:
    job, project = await load_user_job(job_id, user, db)
    terminal = (JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED)
    if job.status not in terminal:
        raise HTTPException(status_code=409, detail="only terminal jobs can be restarted")
    new_job = Job(
        project_id=project.id,
        mode=job.mode,
        prompt=job.prompt,
        scope=job.scope,
        force_rerun=True,
    )
    if project.runner_mode == "byo":
        from e2e_agent.service.byo.keys import generate_signing_key

        new_job.feedback_signing_key = generate_signing_key()
    db.add(new_job)
    await db.commit()
    await db.refresh(new_job)

    from e2e_agent.service.workers.actors import dispatch_job

    dispatch_job.send(str(new_job.id))
    return job_response_from_model(new_job)
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `.venv/Scripts/pytest tests/test_api_restart.py -v`
Expected: All 4 tests PASS

- [ ] **Step 6: Run full backend test suite + lint**

Run: `.venv/Scripts/pytest -q && .venv/Scripts/ruff check . && .venv/Scripts/ruff format --check .`
Expected: All green

- [ ] **Step 7: Commit**

```bash
git add e2e_agent/service/routers/jobs.py tests/test_api_restart.py
git commit -m "feat(p4-m4): add POST /jobs/{job_id}/restart endpoint"
```

---

### Task 2: Backend — `GET /jobs/{job_id}/file-at` endpoint

**Files:**
- Modify: `e2e_agent/service/routers/schemas.py`
- Modify: `e2e_agent/service/routers/jobs.py`
- Create: `tests/test_api_file_at.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_api_file_at.py`:

```python
"""Tests for GET /api/jobs/{job_id}/file-at endpoint."""

from __future__ import annotations

import pytest
from ulid import ULID

from tests.conftest import auth_headers


class TestFileAt:
    @pytest.mark.asyncio
    async def test_returns_snapshot_at_seq(self, api_client, api_user, p3_project, p3_job):
        _, token = api_user
        # Seed file-changing events
        async with api_client._transport.app.state.session_factory() as session:
            from e2e_agent.service.models import EventRow

            session.add(
                EventRow(
                    job_id=p3_job.id,
                    seq=1,
                    event_id=str(ULID()),
                    type="JobStarted",
                    payload_json={"mode": "run"},
                )
            )
            session.add(
                EventRow(
                    job_id=p3_job.id,
                    seq=5,
                    event_id=str(ULID()),
                    type="DraftCompleted",
                    payload_json={"path": "tests/login.spec.ts"},
                )
            )
            session.add(
                EventRow(
                    job_id=p3_job.id,
                    seq=10,
                    event_id=str(ULID()),
                    type="FilePatched",
                    payload_json={"path": "tests/login.spec.ts", "description": "fix selector"},
                )
            )
            session.add(
                EventRow(
                    job_id=p3_job.id,
                    seq=15,
                    event_id=str(ULID()),
                    type="DraftCompleted",
                    payload_json={"path": "tests/checkout.spec.ts"},
                )
            )
            await session.commit()

        resp = await api_client.get(
            f"/api/jobs/{p3_job.id}/file-at?seq=12",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["path"] == "tests/login.spec.ts"
        assert data["event_seq"] == 10
        assert data["event_type"] == "FilePatched"

    @pytest.mark.asyncio
    async def test_returns_earliest_file_at_seq_1(self, api_client, api_user, p3_project, p3_job):
        _, token = api_user
        async with api_client._transport.app.state.session_factory() as session:
            from e2e_agent.service.models import EventRow

            session.add(
                EventRow(
                    job_id=p3_job.id,
                    seq=5,
                    event_id=str(ULID()),
                    type="DraftCompleted",
                    payload_json={"path": "tests/login.spec.ts"},
                )
            )
            await session.commit()

        resp = await api_client.get(
            f"/api/jobs/{p3_job.id}/file-at?seq=3",
            headers=auth_headers(token),
        )
        assert resp.status_code == 404
        assert "no file state" in resp.json()["detail"]

    @pytest.mark.asyncio
    async def test_returns_latest_file_when_seq_past_end(
        self, api_client, api_user, p3_project, p3_job
    ):
        _, token = api_user
        async with api_client._transport.app.state.session_factory() as session:
            from e2e_agent.service.models import EventRow

            session.add(
                EventRow(
                    job_id=p3_job.id,
                    seq=5,
                    event_id=str(ULID()),
                    type="DraftCompleted",
                    payload_json={"path": "tests/login.spec.ts"},
                )
            )
            await session.commit()

        resp = await api_client.get(
            f"/api/jobs/{p3_job.id}/file-at?seq=999",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["path"] == "tests/login.spec.ts"
        assert data["event_seq"] == 5

    @pytest.mark.asyncio
    async def test_404_for_other_users_job(self, api_client, api_admin, p3_job):
        _, admin_token = api_admin
        resp = await api_client.get(
            f"/api/jobs/{p3_job.id}/file-at?seq=1",
            headers=auth_headers(admin_token),
        )
        assert resp.status_code == 404

```

> **Note:** Screencast frame lookup is handled on the frontend from local
> events (see Task 8). No frame fields in this endpoint.

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/Scripts/pytest tests/test_api_file_at.py -v`
Expected: FAIL — endpoint not registered

- [ ] **Step 3: Add FileAtResponse schema**

In `e2e_agent/service/routers/schemas.py`, add after the `DiffResponse` class:

```python
class FileAtResponse(BaseModel):
    path: str
    event_seq: int
    event_type: str
```

> **Note:** Screencast frame lookup is handled entirely on the frontend from
> the local events store (ScreencastFrame events have dual modes —
> `jpeg_base64` for inline frames, `artifact_url` for large frames).
> Including frame data in this REST response would be wasteful and fragile.

- [ ] **Step 4: Add the file-at endpoint**

In `e2e_agent/service/routers/jobs.py`, add after the `get_diff` endpoint. Also add `FileAtResponse` to the imports from `schemas`:

```python
@jobs_router.get("/jobs/{job_id}/file-at")
async def get_file_at(
    job_id: uuid.UUID,
    seq: int,
    user: ActiveUserDep,
    db: DbDep,
) -> FileAtResponse:
    job, _ = await load_user_job(job_id, user, db)
    file_stmt = (
        select(EventRow)
        .where(
            EventRow.job_id == job.id,
            EventRow.seq <= seq,
            EventRow.type.in_(["DraftCompleted", "FilePatched"]),
        )
        .order_by(EventRow.seq.desc())
        .limit(1)
    )
    file_result = await db.execute(file_stmt)
    file_event = file_result.scalar_one_or_none()
    if file_event is None:
        raise HTTPException(status_code=404, detail="no file state at this point")

    payload = file_event.payload_json or {}
    path = payload.get("path", "")

    return FileAtResponse(
        path=path,
        event_seq=file_event.seq,
        event_type=file_event.type,
    )
```

Also import `FileAtResponse` at the top of `jobs.py`:

```python
from e2e_agent.service.routers.schemas import (
    # ... existing imports ...
    FileAtResponse,
)
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `.venv/Scripts/pytest tests/test_api_file_at.py -v`
Expected: All 5 tests PASS

- [ ] **Step 6: Run full backend test suite + lint**

Run: `.venv/Scripts/pytest -q && .venv/Scripts/ruff check . && .venv/Scripts/ruff format --check .`
Expected: All green

- [ ] **Step 7: Commit**

```bash
git add e2e_agent/service/routers/jobs.py e2e_agent/service/routers/schemas.py tests/test_api_file_at.py
git commit -m "feat(p4-m4): add GET /jobs/{job_id}/file-at endpoint"
```

---

### Task 3: Backend — `ProjectTemplate` model

**Files:**
- Modify: `e2e_agent/service/models.py`

- [ ] **Step 1: Add ProjectTemplate model**

In `e2e_agent/service/models.py`, add after the `AuditLog` class:

```python
class ProjectTemplate(Base):
    __tablename__ = "project_templates"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    git_url: Mapped[str] = mapped_column(Text)
    base_url: Mapped[str] = mapped_column(Text)
    runner_mode: Mapped[str] = mapped_column(String(20), default="managed")
    network_policy: Mapped[dict | None] = mapped_column(JSON, default=None)
    redaction_policy: Mapped[dict | None] = mapped_column(JSON, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    user: Mapped[User] = relationship()
```

Also add `templates` relationship to the `User` class:

```python
# In User class, after the pats relationship:
    templates: Mapped[list[ProjectTemplate]] = relationship(back_populates="user")
```

And update `ProjectTemplate` to use `back_populates`:

```python
    user: Mapped[User] = relationship(back_populates="templates")
```

- [ ] **Step 2: Verify model is importable**

Run: `.venv/Scripts/python -c "from e2e_agent.service.models import ProjectTemplate; print('OK')"`
Expected: `OK`

- [ ] **Step 3: Run full backend test suite + lint**

Run: `.venv/Scripts/pytest -q && .venv/Scripts/ruff check . && .venv/Scripts/ruff format --check .`
Expected: All green

- [ ] **Step 4: Commit**

```bash
git add e2e_agent/service/models.py
git commit -m "feat(p4-m4): add ProjectTemplate model"
```

---

### Task 4: Backend — Template CRUD endpoints

**Files:**
- Modify: `e2e_agent/service/routers/schemas.py`
- Create: `e2e_agent/service/routers/templates.py`
- Modify: `e2e_agent/service/app.py`
- Create: `tests/test_api_templates.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_api_templates.py`:

```python
"""Tests for template CRUD endpoints (spec §10.9)."""

from __future__ import annotations

import pytest

from tests.conftest import auth_headers


class TestTemplateCreate:
    @pytest.mark.asyncio
    async def test_create_template(self, api_client, api_user):
        _, token = api_user
        resp = await api_client.post(
            "/api/templates",
            headers=auth_headers(token),
            json={
                "name": "My Next.js Template",
                "git_url": "https://github.com/example/repo",
                "base_url": "http://localhost:3000",
                "runner_mode": "managed",
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "My Next.js Template"
        assert data["git_url"] == "https://github.com/example/repo"
        assert data["base_url"] == "http://localhost:3000"
        assert data["runner_mode"] == "managed"
        assert "id" in data

    @pytest.mark.asyncio
    async def test_create_template_validates_runner_mode(self, api_client, api_user):
        _, token = api_user
        resp = await api_client.post(
            "/api/templates",
            headers=auth_headers(token),
            json={
                "name": "Bad",
                "git_url": "https://github.com/example/repo",
                "base_url": "http://localhost:3000",
                "runner_mode": "invalid",
            },
        )
        assert resp.status_code == 422


class TestTemplateList:
    @pytest.mark.asyncio
    async def test_list_empty(self, api_client, api_user):
        _, token = api_user
        resp = await api_client.get(
            "/api/templates",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        assert resp.json()["templates"] == []

    @pytest.mark.asyncio
    async def test_list_returns_own_templates(self, api_client, api_user):
        _, token = api_user
        await api_client.post(
            "/api/templates",
            headers=auth_headers(token),
            json={
                "name": "Template A",
                "git_url": "https://github.com/a/repo",
                "base_url": "http://localhost:3000",
            },
        )
        await api_client.post(
            "/api/templates",
            headers=auth_headers(token),
            json={
                "name": "Template B",
                "git_url": "https://github.com/b/repo",
                "base_url": "http://localhost:4000",
            },
        )
        resp = await api_client.get(
            "/api/templates",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["templates"]) == 2

    @pytest.mark.asyncio
    async def test_list_does_not_return_other_users(self, api_client, api_user, api_admin):
        _, user_token = api_user
        _, admin_token = api_admin
        await api_client.post(
            "/api/templates",
            headers=auth_headers(user_token),
            json={
                "name": "User Template",
                "git_url": "https://github.com/user/repo",
                "base_url": "http://localhost:3000",
            },
        )
        resp = await api_client.get(
            "/api/templates",
            headers=auth_headers(admin_token),
        )
        assert resp.status_code == 200
        assert resp.json()["templates"] == []


class TestTemplateDelete:
    @pytest.mark.asyncio
    async def test_delete_own_template(self, api_client, api_user):
        _, token = api_user
        create_resp = await api_client.post(
            "/api/templates",
            headers=auth_headers(token),
            json={
                "name": "To Delete",
                "git_url": "https://github.com/x/repo",
                "base_url": "http://localhost:3000",
            },
        )
        tid = create_resp.json()["id"]
        del_resp = await api_client.delete(
            f"/api/templates/{tid}",
            headers=auth_headers(token),
        )
        assert del_resp.status_code == 200
        assert del_resp.json()["status"] == "deleted"

        list_resp = await api_client.get(
            "/api/templates",
            headers=auth_headers(token),
        )
        assert list_resp.json()["templates"] == []

    @pytest.mark.asyncio
    async def test_delete_other_users_template_404(self, api_client, api_user, api_admin):
        _, user_token = api_user
        _, admin_token = api_admin
        create_resp = await api_client.post(
            "/api/templates",
            headers=auth_headers(user_token),
            json={
                "name": "Mine",
                "git_url": "https://github.com/x/repo",
                "base_url": "http://localhost:3000",
            },
        )
        tid = create_resp.json()["id"]
        resp = await api_client.delete(
            f"/api/templates/{tid}",
            headers=auth_headers(admin_token),
        )
        assert resp.status_code == 404


class TestTemplateCreateProject:
    @pytest.mark.asyncio
    async def test_create_project_from_template(self, api_client, api_user):
        _, token = api_user
        create_resp = await api_client.post(
            "/api/templates",
            headers=auth_headers(token),
            json={
                "name": "Starter",
                "git_url": "https://github.com/tpl/repo",
                "base_url": "http://localhost:5000",
                "runner_mode": "managed",
            },
        )
        tid = create_resp.json()["id"]
        resp = await api_client.post(
            f"/api/templates/{tid}/create-project",
            headers=auth_headers(token),
            json={"pat": "ghp_test_token"},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["git_url"] == "https://github.com/tpl/repo"
        assert data["base_url"] == "http://localhost:5000"
        assert data["runner_mode"] == "managed"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/Scripts/pytest tests/test_api_templates.py -v`
Expected: FAIL — 404/405 because endpoints not registered

- [ ] **Step 3: Add template schemas**

In `e2e_agent/service/routers/schemas.py`, add after the `DiffResponse` class (before `FileAtResponse`):

```python
class TemplateCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    git_url: str
    base_url: str
    runner_mode: str = "managed"
    network_policy: dict | None = None
    redaction_policy: dict | None = None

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


class TemplateResponse(BaseModel):
    id: str
    name: str
    git_url: str
    base_url: str
    runner_mode: str
    network_policy: dict | None
    redaction_policy: dict | None
    created_at: str


class TemplateListResponse(BaseModel):
    templates: list[TemplateResponse]
    total: int


class TemplateCreateProjectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pat: str
```

- [ ] **Step 4: Create the template router**

Create `e2e_agent/service/routers/templates.py`:

```python
"""Template CRUD endpoints (spec §10.9)."""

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
from e2e_agent.service.models import PAT, Project, ProjectTemplate
from e2e_agent.service.routers.schemas import (
    ProjectResponse,
    TemplateCreateProjectRequest,
    TemplateCreateRequest,
    TemplateListResponse,
    TemplateResponse,
    project_response_from_model,
)

template_router = APIRouter(tags=["templates"])
DbDep = Annotated[AsyncSession, Depends(get_db)]
ConfigDep = Annotated[ServiceConfig, Depends(get_config)]


def _template_response(t: ProjectTemplate) -> TemplateResponse:
    return TemplateResponse(
        id=str(t.id),
        name=t.name,
        git_url=t.git_url,
        base_url=t.base_url,
        runner_mode=t.runner_mode,
        network_policy=t.network_policy,
        redaction_policy=t.redaction_policy,
        created_at=t.created_at.isoformat(),
    )


@template_router.post("/templates", status_code=201)
async def create_template(
    body: TemplateCreateRequest,
    user: ActiveUserDep,
    db: DbDep,
) -> TemplateResponse:
    template = ProjectTemplate(
        user_id=user.id,
        name=body.name,
        git_url=body.git_url,
        base_url=body.base_url,
        runner_mode=body.runner_mode,
        network_policy=body.network_policy,
        redaction_policy=body.redaction_policy,
    )
    db.add(template)
    await db.commit()
    await db.refresh(template)
    return _template_response(template)


@template_router.get("/templates")
async def list_templates(
    user: ActiveUserDep,
    db: DbDep,
) -> TemplateListResponse:
    stmt = (
        select(ProjectTemplate)
        .where(ProjectTemplate.user_id == user.id)
        .order_by(ProjectTemplate.created_at.desc())
    )
    result = await db.execute(stmt)
    templates = result.scalars().all()
    return TemplateListResponse(
        templates=[_template_response(t) for t in templates],
        total=len(templates),
    )


@template_router.delete("/templates/{template_id}")
async def delete_template(
    template_id: uuid.UUID,
    user: ActiveUserDep,
    db: DbDep,
) -> dict:
    template = await db.get(ProjectTemplate, template_id)
    if template is None or template.user_id != user.id:
        raise HTTPException(status_code=404, detail="template not found")
    await db.delete(template)
    await db.commit()
    return {"status": "deleted"}


@template_router.post("/templates/{template_id}/create-project", status_code=201)
async def create_project_from_template(
    template_id: uuid.UUID,
    body: TemplateCreateProjectRequest,
    user: ActiveUserDep,
    db: DbDep,
    config: ConfigDep,
) -> ProjectResponse:
    template = await db.get(ProjectTemplate, template_id)
    if template is None or template.user_id != user.id:
        raise HTTPException(status_code=404, detail="template not found")
    project = Project(
        user_id=user.id,
        git_url=template.git_url,
        base_url=template.base_url,
        runner_mode=template.runner_mode,
        network_policy=template.network_policy,
        redaction_policy=template.redaction_policy,
    )
    db.add(project)
    await db.flush()

    vault = PATVault(config.secret_key)
    ciphertext, key_id = vault.encrypt(body.pat)
    pat = PAT(
        user_id=user.id,
        project_id=project.id,
        ciphertext=ciphertext,
        key_id=key_id,
    )
    db.add(pat)
    await db.commit()
    await db.refresh(project)
    return project_response_from_model(project)
```

- [ ] **Step 5: Register the template router**

In `e2e_agent/service/app.py`, add after the screencast router registration (line ~91):

```python
    from e2e_agent.service.routers.templates import template_router

    app.include_router(template_router, prefix="/api")
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `.venv/Scripts/pytest tests/test_api_templates.py -v`
Expected: All 7 tests PASS

- [ ] **Step 7: Run full backend test suite + lint**

Run: `.venv/Scripts/pytest -q && .venv/Scripts/ruff check . && .venv/Scripts/ruff format --check .`
Expected: All green

- [ ] **Step 8: Commit**

```bash
git add e2e_agent/service/models.py e2e_agent/service/routers/schemas.py e2e_agent/service/routers/templates.py e2e_agent/service/app.py tests/test_api_templates.py
git commit -m "feat(p4-m4): add ProjectTemplate model and CRUD endpoints"
```

---

### Task 5: Frontend — historyStore (Zustand)

**Files:**
- Create: `frontend/src/stores/historyStore.ts`
- Create: `frontend/src/__tests__/historyStore.test.ts`

- [ ] **Step 1: Write failing tests**

Create `frontend/src/__tests__/historyStore.test.ts`:

```typescript
import { describe, it, expect, beforeEach } from "vitest";

describe("historyStore", () => {
  beforeEach(async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    useHistoryStore.getState().exitHistory();
  });

  it("starts in live mode (frozenSeq is null)", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    const state = useHistoryStore.getState();
    expect(state.frozenSeq).toBeNull();
    expect(state.isPlaying).toBe(false);
    expect(state.playbackSpeed).toBe(1);
    expect(state.frozenFilePath).toBeNull();
    expect(state.frozenFileContent).toBeNull();
    expect(state.frozenFrameUrl).toBeNull();
  });

  it("seekTo sets frozenSeq", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    useHistoryStore.getState().seekTo(42);
    expect(useHistoryStore.getState().frozenSeq).toBe(42);
  });

  it("play sets isPlaying to true", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    useHistoryStore.getState().seekTo(1);
    useHistoryStore.getState().play();
    expect(useHistoryStore.getState().isPlaying).toBe(true);
  });

  it("play is no-op when not frozen", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    useHistoryStore.getState().play();
    expect(useHistoryStore.getState().isPlaying).toBe(false);
  });

  it("pause sets isPlaying to false", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    useHistoryStore.getState().seekTo(1);
    useHistoryStore.getState().play();
    useHistoryStore.getState().pause();
    expect(useHistoryStore.getState().isPlaying).toBe(false);
  });

  it("setSpeed changes playbackSpeed", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    useHistoryStore.getState().setSpeed(4);
    expect(useHistoryStore.getState().playbackSpeed).toBe(4);
  });

  it("setFrozenFile updates path and content", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    useHistoryStore.getState().setFrozenFile("tests/login.spec.ts", "code here");
    expect(useHistoryStore.getState().frozenFilePath).toBe("tests/login.spec.ts");
    expect(useHistoryStore.getState().frozenFileContent).toBe("code here");
  });

  it("setFrozenFrame updates frame URL and seq", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    useHistoryStore.getState().setFrozenFrame("https://s3.example.com/frame.jpg", 10);
    expect(useHistoryStore.getState().frozenFrameUrl).toBe("https://s3.example.com/frame.jpg");
    expect(useHistoryStore.getState().frozenFrameSeq).toBe(10);
  });

  it("exitHistory resets everything", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    useHistoryStore.getState().seekTo(42);
    useHistoryStore.getState().play();
    useHistoryStore.getState().setFrozenFile("test.ts", "code");
    useHistoryStore.getState().setFrozenFrame("url", 5);
    useHistoryStore.getState().setSpeed(2);
    useHistoryStore.getState().exitHistory();
    const state = useHistoryStore.getState();
    expect(state.frozenSeq).toBeNull();
    expect(state.isPlaying).toBe(false);
    expect(state.playbackSpeed).toBe(1);
    expect(state.frozenFilePath).toBeNull();
    expect(state.frozenFileContent).toBeNull();
    expect(state.frozenFrameUrl).toBeNull();
    expect(state.frozenFrameSeq).toBeNull();
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && npx vitest run src/__tests__/historyStore.test.ts`
Expected: FAIL — module not found

- [ ] **Step 3: Implement historyStore.ts**

Create `frontend/src/stores/historyStore.ts`:

```typescript
import { create } from "zustand";

interface HistoryStoreState {
  frozenSeq: number | null;
  isPlaying: boolean;
  playbackSpeed: number;
  frozenFilePath: string | null;
  frozenFileContent: string | null;
  frozenFrameUrl: string | null;
  frozenFrameSeq: number | null;

  seekTo: (seq: number) => void;
  play: () => void;
  pause: () => void;
  setSpeed: (speed: number) => void;
  setFrozenFile: (path: string | null, content: string | null) => void;
  setFrozenFrame: (url: string | null, seq: number | null) => void;
  exitHistory: () => void;
}

const INITIAL_STATE = {
  frozenSeq: null as number | null,
  isPlaying: false,
  playbackSpeed: 1,
  frozenFilePath: null as string | null,
  frozenFileContent: null as string | null,
  frozenFrameUrl: null as string | null,
  frozenFrameSeq: null as number | null,
};

export const useHistoryStore = create<HistoryStoreState>((set, get) => ({
  ...INITIAL_STATE,

  seekTo: (seq) => set({ frozenSeq: seq, isPlaying: false }),

  play: () => {
    if (get().frozenSeq !== null) {
      set({ isPlaying: true });
    }
  },

  pause: () => set({ isPlaying: false }),

  setSpeed: (speed) => set({ playbackSpeed: speed }),

  setFrozenFile: (path, content) =>
    set({ frozenFilePath: path, frozenFileContent: content }),

  setFrozenFrame: (url, seq) =>
    set({ frozenFrameUrl: url, frozenFrameSeq: seq }),

  exitHistory: () => set({ ...INITIAL_STATE }),
}));
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/__tests__/historyStore.test.ts`
Expected: All 10 tests PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/stores/historyStore.ts frontend/src/__tests__/historyStore.test.ts
git commit -m "feat(p4-m4): add historyStore for timeline scrubber state"
```

---

### Task 6: Frontend — Update ActiveTab + new API types + client methods

**Files:**
- Modify: `frontend/src/stores/timelineStore.ts`
- Modify: `frontend/src/api/types.ts`
- Modify: `frontend/src/api/client.ts`
- Modify: `frontend/src/__tests__/client.test.ts`

- [ ] **Step 1: Write failing tests for new client methods**

In `frontend/src/__tests__/client.test.ts`, add these test cases:

```typescript
describe("restartJob", () => {
  it("posts to restart endpoint", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce({
      ok: true,
      json: () =>
        Promise.resolve({
          id: "new-job-id",
          project_id: "p1",
          mode: "run",
          status: "queued",
          prompt: "test login",
          scope: null,
          force_rerun: true,
          sandbox_id: null,
          created_at: "2026-05-24T00:00:00Z",
          completed_at: null,
        }),
    } as Response);

    const { api } = await import("../api/client");
    const result = await api.restartJob("j1");
    expect(result.id).toBe("new-job-id");
    expect(result.status).toBe("queued");
    expect(result.force_rerun).toBe(true);
  });
});

describe("getFileAt", () => {
  it("fetches file state at seq", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce({
      ok: true,
      json: () =>
        Promise.resolve({
          path: "tests/login.spec.ts",
          event_seq: 10,
          event_type: "FilePatched",
        }),
    } as Response);

    const { api } = await import("../api/client");
    const result = await api.getFileAt("j1", 12);
    expect(result.path).toBe("tests/login.spec.ts");
    expect(result.event_seq).toBe(10);
    expect(result.event_type).toBe("FilePatched");
  });
});

describe("templates", () => {
  it("lists templates", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce({
      ok: true,
      json: () =>
        Promise.resolve({
          templates: [
            {
              id: "t1",
              name: "Starter",
              git_url: "https://github.com/x/y",
              base_url: "http://localhost:3000",
              runner_mode: "managed",
              network_policy: null,
              redaction_policy: null,
              created_at: "2026-05-24T00:00:00Z",
            },
          ],
          total: 1,
        }),
    } as Response);

    const { api } = await import("../api/client");
    const result = await api.getTemplates();
    expect(result.templates).toHaveLength(1);
    expect(result.templates[0].name).toBe("Starter");
  });

  it("creates a template", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce({
      ok: true,
      json: () =>
        Promise.resolve({
          id: "t1",
          name: "New",
          git_url: "https://github.com/x/y",
          base_url: "http://localhost:3000",
          runner_mode: "managed",
          network_policy: null,
          redaction_policy: null,
          created_at: "2026-05-24T00:00:00Z",
        }),
    } as Response);

    const { api } = await import("../api/client");
    const result = await api.createTemplate({
      name: "New",
      git_url: "https://github.com/x/y",
      base_url: "http://localhost:3000",
    });
    expect(result.id).toBe("t1");
  });

  it("deletes a template", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce({
      ok: true,
      json: () => Promise.resolve({ status: "deleted" }),
    } as Response);

    const { api } = await import("../api/client");
    const result = await api.deleteTemplate("t1");
    expect(result.status).toBe("deleted");
  });

  it("creates a project from a template", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce({
      ok: true,
      json: () =>
        Promise.resolve({
          id: "p1",
          git_url: "https://github.com/x/y",
          base_url: "http://localhost:3000",
          runner_mode: "managed",
          created_at: "2026-05-24T00:00:00Z",
        }),
    } as Response);

    const { api } = await import("../api/client");
    const result = await api.createProjectFromTemplate("t1", "ghp_test");
    expect(result.id).toBe("p1");
    expect(result.git_url).toBe("https://github.com/x/y");
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && npx vitest run src/__tests__/client.test.ts`
Expected: FAIL — `api.restartJob` is not a function

- [ ] **Step 3: Update ActiveTab in timelineStore**

In `frontend/src/stores/timelineStore.ts`, change line 3:

From: `export type ActiveTab = "live" | "diff" | "artifacts";`
To: `export type ActiveTab = "live" | "diff" | "artifacts" | "history";`

- [ ] **Step 4: Add new types**

In `frontend/src/api/types.ts`, add at the end:

```typescript
export interface FileAtResponse {
  path: string;
  event_seq: number;
  event_type: string;
}

export interface ProjectTemplate {
  id: string;
  name: string;
  git_url: string;
  base_url: string;
  runner_mode: string;
  network_policy: Record<string, unknown> | null;
  redaction_policy: Record<string, unknown> | null;
  created_at: string;
}

export interface TemplateListResponse {
  templates: ProjectTemplate[];
  total: number;
}

export interface TemplateCreateRequest {
  name: string;
  git_url: string;
  base_url: string;
  runner_mode?: string;
  network_policy?: Record<string, unknown> | null;
  redaction_policy?: Record<string, unknown> | null;
}
```

- [ ] **Step 5: Add new client methods**

In `frontend/src/api/client.ts`, add the import of new types and new methods to `ApiClient`.

Add to imports:

```typescript
import type {
  // ... existing imports ...
  FileAtResponse,
  ProjectTemplate,
  TemplateCreateRequest,
  TemplateListResponse,
} from "./types";
```

Add these methods to the `ApiClient` class (after `getJobDiff`):

```typescript
  restartJob(jobId: string): Promise<Job> {
    return this.request(`/api/jobs/${jobId}/restart`, { method: "POST" });
  }

  getFileAt(jobId: string, seq: number): Promise<FileAtResponse> {
    return this.request(`/api/jobs/${jobId}/file-at?seq=${seq}`);
  }

  getTemplates(): Promise<TemplateListResponse> {
    return this.request("/api/templates");
  }

  createTemplate(data: TemplateCreateRequest): Promise<ProjectTemplate> {
    return this.request("/api/templates", {
      method: "POST",
      body: JSON.stringify(data),
    });
  }

  deleteTemplate(templateId: string): Promise<{ status: string }> {
    return this.request(`/api/templates/${templateId}`, { method: "DELETE" });
  }

  createProjectFromTemplate(templateId: string, pat: string): Promise<Project> {
    return this.request(`/api/templates/${templateId}/create-project`, {
      method: "POST",
      body: JSON.stringify({ pat }),
    });
  }
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/__tests__/client.test.ts`
Expected: All tests PASS

- [ ] **Step 7: Commit**

```bash
git add frontend/src/stores/timelineStore.ts frontend/src/api/types.ts frontend/src/api/client.ts frontend/src/__tests__/client.test.ts
git commit -m "feat(p4-m4): add history/restart/template API types and client methods"
```

---

### Task 7: Frontend — HistoryScrubber component

**Files:**
- Create: `frontend/src/components/HistoryScrubber.tsx`
- Create: `frontend/src/__tests__/HistoryScrubber.test.tsx`

- [ ] **Step 1: Write failing tests**

Create `frontend/src/__tests__/HistoryScrubber.test.tsx`:

```typescript
import { render, screen, fireEvent } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi, beforeEach } from "vitest";
import type { TypedJobEvent } from "../api/events";

const mockSeekTo = vi.fn();
const mockPlay = vi.fn();
const mockPause = vi.fn();
const mockSetSpeed = vi.fn();

vi.mock("../stores/historyStore", async () => {
  const { create } = await import("zustand");
  const store = create(() => ({
    frozenSeq: null as number | null,
    isPlaying: false,
    playbackSpeed: 1,
    seekTo: mockSeekTo,
    play: mockPlay,
    pause: mockPause,
    setSpeed: mockSetSpeed,
    exitHistory: vi.fn(),
    frozenFilePath: null,
    frozenFileContent: null,
    frozenFrameUrl: null,
    frozenFrameSeq: null,
    setFrozenFile: vi.fn(),
    setFrozenFrame: vi.fn(),
  }));
  return { useHistoryStore: store };
});

const BASE = {
  job_id: "j1",
  flow_id: null,
  subagent: null as null,
  timestamp: 1700000000,
  level: "info" as const,
  schema_version: 1,
  event_version: 1,
};

function ev(id: string, seq: number, type: string): TypedJobEvent {
  return {
    ...BASE,
    event_id: id,
    seq,
    parent_event_id: null,
    type,
  } as TypedJobEvent;
}

describe("HistoryScrubber", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders with min and max from events", async () => {
    const { HistoryScrubber } = await import("../components/HistoryScrubber");
    const events = [ev("e1", 1, "JobStarted"), ev("e2", 10, "JobCompleted")];
    render(<HistoryScrubber events={events} />);
    const slider = screen.getByRole("slider");
    expect(slider).toHaveAttribute("min", "1");
    expect(slider).toHaveAttribute("max", "10");
  });

  it("renders empty state when no events", async () => {
    const { HistoryScrubber } = await import("../components/HistoryScrubber");
    render(<HistoryScrubber events={[]} />);
    expect(screen.getByText(/no events/i)).toBeInTheDocument();
  });

  it("calls seekTo when slider changes", async () => {
    const { HistoryScrubber } = await import("../components/HistoryScrubber");
    const events = [ev("e1", 1, "JobStarted"), ev("e2", 10, "JobCompleted")];
    render(<HistoryScrubber events={events} />);
    const slider = screen.getByRole("slider");
    fireEvent.change(slider, { target: { value: "5" } });
    expect(mockSeekTo).toHaveBeenCalledWith(5);
  });

  it("renders play button", async () => {
    const user = userEvent.setup();
    const { HistoryScrubber } = await import("../components/HistoryScrubber");
    const events = [ev("e1", 1, "JobStarted"), ev("e2", 10, "JobCompleted")];
    render(<HistoryScrubber events={events} />);
    const playBtn = screen.getByRole("button", { name: /play/i });
    await user.click(playBtn);
    expect(mockPlay).toHaveBeenCalled();
  });

  it("renders step forward and step backward buttons", async () => {
    const { HistoryScrubber } = await import("../components/HistoryScrubber");
    const events = [ev("e1", 1, "JobStarted"), ev("e2", 5, "FlowStarted"), ev("e3", 10, "JobCompleted")];
    render(<HistoryScrubber events={events} />);
    expect(screen.getByRole("button", { name: /step forward/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /step backward/i })).toBeInTheDocument();
  });

  it("step forward calls seekTo with next event seq", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    useHistoryStore.setState({ frozenSeq: 1 });
    const user = userEvent.setup();
    const { HistoryScrubber } = await import("../components/HistoryScrubber");
    const events = [ev("e1", 1, "JobStarted"), ev("e2", 5, "FlowStarted"), ev("e3", 10, "JobCompleted")];
    render(<HistoryScrubber events={events} />);
    await user.click(screen.getByRole("button", { name: /step forward/i }));
    expect(mockSeekTo).toHaveBeenCalledWith(5);
  });

  it("renders speed selector", async () => {
    const { HistoryScrubber } = await import("../components/HistoryScrubber");
    const events = [ev("e1", 1, "JobStarted"), ev("e2", 10, "JobCompleted")];
    render(<HistoryScrubber events={events} />);
    expect(screen.getByText("1x")).toBeInTheDocument();
  });

  it("displays seq label", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    useHistoryStore.setState({ frozenSeq: 7 });
    const { HistoryScrubber } = await import("../components/HistoryScrubber");
    const events = [ev("e1", 1, "JobStarted"), ev("e2", 10, "JobCompleted")];
    render(<HistoryScrubber events={events} />);
    expect(screen.getByText("#7")).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && npx vitest run src/__tests__/HistoryScrubber.test.tsx`
Expected: FAIL — module not found

- [ ] **Step 3: Implement HistoryScrubber.tsx**

Create `frontend/src/components/HistoryScrubber.tsx`:

```tsx
import { useCallback, useMemo } from "react";
import type { TypedJobEvent } from "../api/events";
import { useHistoryStore } from "../stores/historyStore";

const SPEEDS = [1, 2, 4] as const;

interface HistoryScrubberProps {
  events: TypedJobEvent[];
}

export function HistoryScrubber({ events }: HistoryScrubberProps) {
  const frozenSeq = useHistoryStore((s) => s.frozenSeq);
  const isPlaying = useHistoryStore((s) => s.isPlaying);
  const playbackSpeed = useHistoryStore((s) => s.playbackSpeed);
  const seekTo = useHistoryStore((s) => s.seekTo);
  const play = useHistoryStore((s) => s.play);
  const pause = useHistoryStore((s) => s.pause);
  const setSpeed = useHistoryStore((s) => s.setSpeed);

  const seqs = useMemo(() => events.map((e) => e.seq).sort((a, b) => a - b), [events]);
  const minSeq = seqs[0] ?? 0;
  const maxSeq = seqs[seqs.length - 1] ?? 0;

  const stepForward = useCallback(() => {
    const current = frozenSeq ?? minSeq;
    const next = seqs.find((s) => s > current);
    if (next !== undefined) seekTo(next);
  }, [frozenSeq, minSeq, seqs, seekTo]);

  const stepBackward = useCallback(() => {
    const current = frozenSeq ?? maxSeq;
    const prev = [...seqs].reverse().find((s) => s < current);
    if (prev !== undefined) seekTo(prev);
  }, [frozenSeq, maxSeq, seqs, seekTo]);

  const handleSliderChange = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      seekTo(Number(e.target.value));
    },
    [seekTo],
  );

  const cycleSpeed = useCallback(() => {
    const idx = SPEEDS.indexOf(playbackSpeed as (typeof SPEEDS)[number]);
    const next = SPEEDS[(idx + 1) % SPEEDS.length];
    setSpeed(next);
  }, [playbackSpeed, setSpeed]);

  if (events.length === 0) {
    return <p className="p-3 text-sm text-gray-500">No events to scrub.</p>;
  }

  return (
    <div className="flex flex-col gap-2 border-b bg-gray-50 px-3 py-2">
      <div className="flex items-center gap-2">
        <button
          onClick={stepBackward}
          aria-label="step backward"
          className="rounded bg-gray-200 px-2 py-1 text-xs hover:bg-gray-300"
        >
          &#x23EE;
        </button>
        <button
          onClick={isPlaying ? pause : play}
          aria-label={isPlaying ? "pause" : "play"}
          className="rounded bg-blue-500 px-2 py-1 text-xs text-white hover:bg-blue-600"
        >
          {isPlaying ? "⏸" : "▶"}
        </button>
        <button
          onClick={stepForward}
          aria-label="step forward"
          className="rounded bg-gray-200 px-2 py-1 text-xs hover:bg-gray-300"
        >
          &#x23ED;
        </button>
        <input
          type="range"
          role="slider"
          min={minSeq}
          max={maxSeq}
          value={frozenSeq ?? minSeq}
          onChange={handleSliderChange}
          className="flex-1"
        />
        <span className="min-w-[3rem] text-center text-xs font-mono text-gray-600">
          {frozenSeq !== null ? `#${frozenSeq}` : `#${minSeq}`}
        </span>
        <button
          onClick={cycleSpeed}
          aria-label="change speed"
          className="rounded bg-gray-200 px-2 py-1 text-xs hover:bg-gray-300"
        >
          {playbackSpeed}x
        </button>
      </div>
    </div>
  );
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/__tests__/HistoryScrubber.test.tsx`
Expected: All 8 tests PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/HistoryScrubber.tsx frontend/src/__tests__/HistoryScrubber.test.tsx
git commit -m "feat(p4-m4): add HistoryScrubber component with play/step controls"
```

---

### Task 8: Frontend — useHistoryPlayback hook

**Files:**
- Create: `frontend/src/hooks/useHistoryPlayback.ts`
- Create: `frontend/src/__tests__/useHistoryPlayback.test.ts`

- [ ] **Step 1: Write failing tests**

Create `frontend/src/__tests__/useHistoryPlayback.test.ts`:

```typescript
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { renderHook, act } from "@testing-library/react";

const mockSeekTo = vi.fn();
const mockPause = vi.fn();
const mockSetFrozenFile = vi.fn();
const mockSetFrozenFrame = vi.fn();

vi.mock("../stores/historyStore", async () => {
  const { create } = await import("zustand");
  const store = create(() => ({
    frozenSeq: null as number | null,
    isPlaying: false,
    playbackSpeed: 1,
    frozenFilePath: null,
    frozenFileContent: null,
    frozenFrameUrl: null,
    frozenFrameSeq: null,
    seekTo: mockSeekTo,
    play: vi.fn(),
    pause: mockPause,
    setSpeed: vi.fn(),
    setFrozenFile: mockSetFrozenFile,
    setFrozenFrame: mockSetFrozenFrame,
    exitHistory: vi.fn(),
  }));
  return { useHistoryStore: store };
});

vi.mock("../api/client", () => ({
  api: {
    getFileAt: vi.fn().mockResolvedValue({
      path: "tests/login.spec.ts",
      event_seq: 5,
      event_type: "DraftCompleted",
    }),
    getJobFile: vi.fn().mockResolvedValue({
      path: "tests/login.spec.ts",
      content: "test('login', async () => {});",
      language: "typescript",
    }),
  },
}));

describe("useHistoryPlayback", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("fetches file-at when frozenSeq changes", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    const { useHistoryPlayback } = await import("../hooks/useHistoryPlayback");
    const { api } = await import("../api/client");

    useHistoryStore.setState({ frozenSeq: 5 });

    renderHook(() => useHistoryPlayback("j1", [{ seq: 1 }, { seq: 5 }, { seq: 10 }] as any));

    await vi.waitFor(() => {
      expect(api.getFileAt).toHaveBeenCalledWith("j1", 5);
    });
  });

  it("advances seq on interval when playing", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    const { useHistoryPlayback } = await import("../hooks/useHistoryPlayback");

    const events = [
      { seq: 1, event_id: "e1", type: "JobStarted" },
      { seq: 5, event_id: "e2", type: "FlowStarted" },
      { seq: 10, event_id: "e3", type: "JobCompleted" },
    ] as any;

    useHistoryStore.setState({ frozenSeq: 1, isPlaying: true, playbackSpeed: 1 });
    renderHook(() => useHistoryPlayback("j1", events));

    act(() => {
      vi.advanceTimersByTime(1000);
    });
    expect(mockSeekTo).toHaveBeenCalledWith(5);
  });

  it("pauses at last event", async () => {
    const { useHistoryStore } = await import("../stores/historyStore");
    const { useHistoryPlayback } = await import("../hooks/useHistoryPlayback");

    const events = [
      { seq: 1, event_id: "e1", type: "JobStarted" },
      { seq: 5, event_id: "e2", type: "JobCompleted" },
    ] as any;

    useHistoryStore.setState({ frozenSeq: 5, isPlaying: true, playbackSpeed: 1 });
    renderHook(() => useHistoryPlayback("j1", events));

    act(() => {
      vi.advanceTimersByTime(1000);
    });
    expect(mockPause).toHaveBeenCalled();
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && npx vitest run src/__tests__/useHistoryPlayback.test.ts`
Expected: FAIL — module not found

- [ ] **Step 3: Implement useHistoryPlayback.ts**

Create `frontend/src/hooks/useHistoryPlayback.ts`:

```typescript
import { useEffect, useMemo, useRef } from "react";
import type { TypedJobEvent } from "../api/events";
import { api } from "../api/client";
import { useHistoryStore } from "../stores/historyStore";

export function useHistoryPlayback(jobId: string | undefined, events: TypedJobEvent[]) {
  const frozenSeq = useHistoryStore((s) => s.frozenSeq);
  const isPlaying = useHistoryStore((s) => s.isPlaying);
  const playbackSpeed = useHistoryStore((s) => s.playbackSpeed);
  const seekTo = useHistoryStore((s) => s.seekTo);
  const pause = useHistoryStore((s) => s.pause);
  const setFrozenFile = useHistoryStore((s) => s.setFrozenFile);
  const setFrozenFrame = useHistoryStore((s) => s.setFrozenFrame);

  const seqs = useMemo(() => events.map((e) => e.seq).sort((a, b) => a - b), [events]);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    if (!jobId || frozenSeq === null) return;
    let cancelled = false;
    api
      .getFileAt(jobId, frozenSeq)
      .then((res) => {
        if (cancelled) return;
        setFrozenFile(res.path, null);
        return api.getJobFile(jobId, res.path);
      })
      .then((fileRes) => {
        if (cancelled || !fileRes) return;
        setFrozenFile(fileRes.path, fileRes.content);
      })
      .catch(() => {
        if (!cancelled) setFrozenFile(null, null);
      });

    const nearestFrame = [...events]
      .filter(
        (e): e is import("../api/events").ScreencastFrameEvent =>
          e.type === "ScreencastFrame" && e.seq <= frozenSeq,
      )
      .sort((a, b) => b.seq - a.seq)[0];
    if (nearestFrame) {
      const url =
        nearestFrame.artifact_url ??
        (nearestFrame.jpeg_base64
          ? `data:image/jpeg;base64,${nearestFrame.jpeg_base64}`
          : null);
      setFrozenFrame(url, nearestFrame.seq);
    } else {
      setFrozenFrame(null, null);
    }
    return () => {
      cancelled = true;
    };
  }, [jobId, frozenSeq, events, setFrozenFile, setFrozenFrame]);

  useEffect(() => {
    if (intervalRef.current) {
      clearInterval(intervalRef.current);
      intervalRef.current = null;
    }
    if (!isPlaying || frozenSeq === null) return;

    const intervalMs = 1000 / playbackSpeed;
    intervalRef.current = setInterval(() => {
      const currentSeq = useHistoryStore.getState().frozenSeq;
      if (currentSeq === null) {
        pause();
        return;
      }
      const nextSeq = seqs.find((s) => s > currentSeq);
      if (nextSeq !== undefined) {
        seekTo(nextSeq);
      } else {
        pause();
      }
    }, intervalMs);

    return () => {
      if (intervalRef.current) {
        clearInterval(intervalRef.current);
        intervalRef.current = null;
      }
    };
  }, [isPlaying, frozenSeq, playbackSpeed, seqs, seekTo, pause]);
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/__tests__/useHistoryPlayback.test.ts`
Expected: All 3 tests PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/hooks/useHistoryPlayback.ts frontend/src/__tests__/useHistoryPlayback.test.ts
git commit -m "feat(p4-m4): add useHistoryPlayback hook for auto-advance"
```

---

### Task 9: Frontend — Enable History tab + wire frozen state in LiveEditorPage

**Files:**
- Modify: `frontend/src/pages/LiveEditorPage.tsx`
- Modify: `frontend/src/__tests__/LiveEditorPage.test.tsx`

- [ ] **Step 1: Write failing tests for new behavior**

In `frontend/src/__tests__/LiveEditorPage.test.tsx`, add these test cases. First, add the historyStore mock alongside existing mocks:

```typescript
const mockSeekTo = vi.fn();
const mockExitHistory = vi.fn();

vi.mock("../stores/historyStore", async () => {
  const { create } = await import("zustand");
  const store = create(() => ({
    frozenSeq: null as number | null,
    isPlaying: false,
    playbackSpeed: 1,
    frozenFilePath: null,
    frozenFileContent: null,
    frozenFrameUrl: null,
    frozenFrameSeq: null,
    seekTo: mockSeekTo,
    play: vi.fn(),
    pause: vi.fn(),
    setSpeed: vi.fn(),
    setFrozenFile: vi.fn(),
    setFrozenFrame: vi.fn(),
    exitHistory: mockExitHistory,
  }));
  return { useHistoryStore: store };
});

vi.mock("../hooks/useHistoryPlayback", () => ({
  useHistoryPlayback: vi.fn(),
}));
```

Add these test cases:

```typescript
it("renders History tab as enabled", async () => {
  const { default: LiveEditorPage } = await import("../pages/LiveEditorPage");
  render(<LiveEditorPage />, { wrapper: Wrapper });
  const histTab = await screen.findByRole("tab", { name: /history/i });
  expect(histTab).not.toBeDisabled();
});

it("shows HistoryScrubber when History tab is active", async () => {
  const { useTimelineStore } = await import("../stores/timelineStore");
  useTimelineStore.setState({ activeTab: "history" });
  const { default: LiveEditorPage } = await import("../pages/LiveEditorPage");
  render(<LiveEditorPage />, { wrapper: Wrapper });
  expect(await screen.findByRole("slider")).toBeInTheDocument();
});

it("calls exitHistory when switching away from History tab", async () => {
  const { useTimelineStore } = await import("../stores/timelineStore");
  useTimelineStore.setState({ activeTab: "history" });
  const user = userEvent.setup();
  const { default: LiveEditorPage } = await import("../pages/LiveEditorPage");
  render(<LiveEditorPage />, { wrapper: Wrapper });
  const liveTab = await screen.findByRole("tab", { name: /^live$/i });
  await user.click(liveTab);
  expect(mockExitHistory).toHaveBeenCalled();
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && npx vitest run src/__tests__/LiveEditorPage.test.tsx`
Expected: New tests FAIL — History tab still disabled, no HistoryScrubber rendered

- [ ] **Step 3: Update LiveEditorPage.tsx**

Apply these changes to `frontend/src/pages/LiveEditorPage.tsx`:

1. Add new imports at the top:

```typescript
import { useHistoryStore } from "../stores/historyStore";
import { useHistoryPlayback } from "../hooks/useHistoryPlayback";
import { HistoryScrubber } from "../components/HistoryScrubber";
```

2. Change the TABS array to enable the History tab:

```typescript
const TABS: { id: ActiveTab; label: string }[] = [
  { id: "live", label: "Live" },
  { id: "diff", label: "Diff" },
  { id: "artifacts", label: "Artifacts" },
  { id: "history", label: "History" },
];
```

3. Inside the component function, add history store subscriptions and the playback hook:

```typescript
  const frozenSeq = useHistoryStore((s) => s.frozenSeq);
  const frozenFileContent = useHistoryStore((s) => s.frozenFileContent);
  const frozenFrameUrl = useHistoryStore((s) => s.frozenFrameUrl);
  const exitHistory = useHistoryStore((s) => s.exitHistory);

  useHistoryPlayback(jobId, events);
```

4. Wrap `setActiveTab` to call `exitHistory()` when leaving the history tab:

```typescript
  const handleTabChange = useCallback(
    (tab: ActiveTab) => {
      if (activeTab === "history" && tab !== "history") {
        exitHistory();
      }
      setActiveTab(tab);
    },
    [activeTab, exitHistory, setActiveTab],
  );
```

5. Update the tab bar to use `handleTabChange` and remove the `disabled`/`enabled` logic:

```typescript
      <div className="flex border-t bg-white" role="tablist">
        {TABS.map((tab) => (
          <button
            key={tab.id}
            role="tab"
            aria-selected={activeTab === tab.id}
            onClick={() => handleTabChange(tab.id)}
            className={`px-4 py-2 text-sm font-medium ${
              activeTab === tab.id
                ? "border-b-2 border-blue-500 text-blue-600"
                : "text-gray-400"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>
```

6. Compute the effective editor content and frame based on frozen state:

```typescript
  const effectiveContent = frozenSeq !== null ? (frozenFileContent ?? "") : (fileContent ?? "");
  const isReadOnly = frozenSeq !== null;
```

7. Make `onChange` optional in `MonacoEditor.tsx` (it is currently required — passing `undefined` would cause a TS error):

In `frontend/src/components/MonacoEditor.tsx`, change line 8:

From: `onChange: (value: string) => void;`
To: `onChange?: (value: string) => void;`

Then update the Monaco editor in LiveEditorPage to use `effectiveContent` and disable onChange when frozen:

```typescript
            <LazyMonacoEditor
              content={effectiveContent}
              language="typescript"
              onChange={isReadOnly ? undefined : handleEditorChange}
            />
```

8. For the screencast, show a frozen frame image when in history mode, otherwise the live canvas:

```typescript
        <div className="flex w-1/2 flex-col">
          <ViewportSwitcher
            active={viewport}
            onChange={changeViewport}
            fpsLevel={fpsLevel}
          />
          <div className="min-h-0 flex-1">
            {frozenFrameUrl ? (
              <div className="flex h-full w-full items-center justify-center bg-gray-900">
                <img
                  src={frozenFrameUrl}
                  alt="Frozen screencast frame"
                  className="max-h-full max-w-full object-contain"
                />
              </div>
            ) : (
              <ScreencastCanvas frame={latestFrame} />
            )}
          </div>
        </div>
```

9. Add the History tab content after the artifacts tab:

```typescript
      {activeTab === "history" && <HistoryScrubber events={events} />}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/__tests__/LiveEditorPage.test.tsx`
Expected: All tests PASS (old and new)

- [ ] **Step 5: Run the full frontend test suite**

Run: `cd frontend && npx vitest run`
Expected: All tests PASS

- [ ] **Step 6: Commit**

```bash
git add frontend/src/pages/LiveEditorPage.tsx frontend/src/__tests__/LiveEditorPage.test.tsx
git commit -m "feat(p4-m4): enable History tab with frozen state in LiveEditorPage"
```

---

### Task 10: Frontend — RestartButton component + wire into LiveEditorPage

**Files:**
- Create: `frontend/src/components/RestartButton.tsx`
- Create: `frontend/src/__tests__/RestartButton.test.tsx`
- Modify: `frontend/src/pages/LiveEditorPage.tsx`

- [ ] **Step 1: Write failing tests**

Create `frontend/src/__tests__/RestartButton.test.tsx`:

```typescript
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router";
import type { ReactNode } from "react";

function Wrapper({ children }: { children: ReactNode }) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return (
    <QueryClientProvider client={qc}>
      <MemoryRouter>{children}</MemoryRouter>
    </QueryClientProvider>
  );
}

vi.mock("../api/client", () => ({
  api: {
    restartJob: vi.fn().mockResolvedValue({
      id: "new-job-id",
      project_id: "p1",
      mode: "run",
      status: "queued",
      prompt: "test login",
      scope: null,
      force_rerun: true,
      sandbox_id: null,
      created_at: "2026-05-24T00:00:00Z",
      completed_at: null,
    }),
  },
}));

describe("RestartButton", () => {
  it("renders nothing when job is running", async () => {
    const { RestartButton } = await import("../components/RestartButton");
    const { container } = render(
      <RestartButton jobId="j1" jobStatus="running" />,
      { wrapper: Wrapper },
    );
    expect(container.textContent).toBe("");
  });

  it("renders nothing when job is queued", async () => {
    const { RestartButton } = await import("../components/RestartButton");
    const { container } = render(
      <RestartButton jobId="j1" jobStatus="queued" />,
      { wrapper: Wrapper },
    );
    expect(container.textContent).toBe("");
  });

  it("renders restart button for completed job", async () => {
    const { RestartButton } = await import("../components/RestartButton");
    render(<RestartButton jobId="j1" jobStatus="completed" />, { wrapper: Wrapper });
    expect(screen.getByRole("button", { name: /restart/i })).toBeInTheDocument();
  });

  it("renders restart button for failed job", async () => {
    const { RestartButton } = await import("../components/RestartButton");
    render(<RestartButton jobId="j1" jobStatus="failed" />, { wrapper: Wrapper });
    expect(screen.getByRole("button", { name: /restart/i })).toBeInTheDocument();
  });

  it("calls restartJob and navigates on click", async () => {
    const user = userEvent.setup();
    const { RestartButton } = await import("../components/RestartButton");
    const { api } = await import("../api/client");
    render(<RestartButton jobId="j1" jobStatus="completed" />, { wrapper: Wrapper });
    await user.click(screen.getByRole("button", { name: /restart/i }));
    expect(api.restartJob).toHaveBeenCalledWith("j1");
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && npx vitest run src/__tests__/RestartButton.test.tsx`
Expected: FAIL — module not found

- [ ] **Step 3: Implement RestartButton.tsx**

Create `frontend/src/components/RestartButton.tsx`:

```tsx
import { useMutation } from "@tanstack/react-query";
import { useNavigate } from "react-router";
import { api } from "../api/client";

const TERMINAL_STATUSES = new Set(["completed", "failed", "cancelled"]);

interface RestartButtonProps {
  jobId: string;
  jobStatus: string;
}

export function RestartButton({ jobId, jobStatus }: RestartButtonProps) {
  const navigate = useNavigate();
  const restartM = useMutation({
    mutationFn: () => api.restartJob(jobId),
    onSuccess: (newJob) => {
      navigate(`/jobs/${newJob.id}/live`);
    },
  });

  if (!TERMINAL_STATUSES.has(jobStatus)) return null;

  return (
    <button
      className="rounded bg-blue-100 px-3 py-1 text-sm text-blue-700 hover:bg-blue-200"
      onClick={() => restartM.mutate()}
      disabled={restartM.isPending}
    >
      {restartM.isPending ? "Restarting..." : "Restart"}
    </button>
  );
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/__tests__/RestartButton.test.tsx`
Expected: All 5 tests PASS

- [ ] **Step 5: Wire RestartButton into LiveEditorPage**

In `frontend/src/pages/LiveEditorPage.tsx`, add the import:

```typescript
import { RestartButton } from "../components/RestartButton";
```

In the job header's right-side `<div>`, add the RestartButton next to the Cancel button:

```typescript
        <div className="flex items-center gap-2">
          <RestartButton jobId={jobId!} jobStatus={job.status} />
          {isActive && (
            <button
              className="rounded bg-red-100 px-3 py-1 text-sm text-red-700 hover:bg-red-200"
              onClick={() => cancelM.mutate()}
              disabled={cancelM.isPending}
            >
              Cancel
            </button>
          )}
        </div>
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/__tests__/LiveEditorPage.test.tsx src/__tests__/RestartButton.test.tsx`
Expected: All tests PASS

- [ ] **Step 7: Commit**

```bash
git add frontend/src/components/RestartButton.tsx frontend/src/__tests__/RestartButton.test.tsx frontend/src/pages/LiveEditorPage.tsx
git commit -m "feat(p4-m4): add RestartButton and wire into LiveEditorPage header"
```

---

### Task 11: Frontend — TemplateList component

**Files:**
- Create: `frontend/src/components/TemplateList.tsx`
- Create: `frontend/src/__tests__/TemplateList.test.tsx`

- [ ] **Step 1: Write failing tests**

Create `frontend/src/__tests__/TemplateList.test.tsx`:

```typescript
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";

function Wrapper({ children }: { children: ReactNode }) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={qc}>{children}</QueryClientProvider>;
}

describe("TemplateList", () => {
  it("renders loading state", async () => {
    vi.spyOn(globalThis, "fetch").mockReturnValueOnce(new Promise(() => {}));
    const { TemplateList } = await import("../components/TemplateList");
    render(<TemplateList onApply={vi.fn()} />, { wrapper: Wrapper });
    expect(screen.getByText(/loading templates/i)).toBeInTheDocument();
  });

  it("renders empty state", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce({
      ok: true,
      json: () => Promise.resolve({ templates: [], total: 0 }),
    } as Response);
    const { TemplateList } = await import("../components/TemplateList");
    render(<TemplateList onApply={vi.fn()} />, { wrapper: Wrapper });
    expect(await screen.findByText(/no templates/i)).toBeInTheDocument();
  });

  it("renders template items", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce({
      ok: true,
      json: () =>
        Promise.resolve({
          templates: [
            {
              id: "t1",
              name: "My Template",
              git_url: "https://github.com/x/y",
              base_url: "http://localhost:3000",
              runner_mode: "managed",
              network_policy: null,
              redaction_policy: null,
              created_at: "2026-05-24T00:00:00Z",
            },
          ],
          total: 1,
        }),
    } as Response);
    const { TemplateList } = await import("../components/TemplateList");
    render(<TemplateList onApply={vi.fn()} />, { wrapper: Wrapper });
    expect(await screen.findByText("My Template")).toBeInTheDocument();
    expect(screen.getByText("managed")).toBeInTheDocument();
  });

  it("calls onApply when Use button clicked", async () => {
    const onApply = vi.fn();
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce({
      ok: true,
      json: () =>
        Promise.resolve({
          templates: [
            {
              id: "t1",
              name: "Starter",
              git_url: "https://github.com/x/y",
              base_url: "http://localhost:3000",
              runner_mode: "managed",
              network_policy: null,
              redaction_policy: null,
              created_at: "2026-05-24T00:00:00Z",
            },
          ],
          total: 1,
        }),
    } as Response);
    const { TemplateList } = await import("../components/TemplateList");
    render(<TemplateList onApply={onApply} />, { wrapper: Wrapper });
    const useBtn = await screen.findByRole("button", { name: /use/i });
    await user.click(useBtn);
    expect(onApply).toHaveBeenCalledWith("t1");
  });

  it("deletes a template", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce({
        ok: true,
        json: () =>
          Promise.resolve({
            templates: [
              {
                id: "t1",
                name: "ToDelete",
                git_url: "https://github.com/x/y",
                base_url: "http://localhost:3000",
                runner_mode: "managed",
                network_policy: null,
                redaction_policy: null,
                created_at: "2026-05-24T00:00:00Z",
              },
            ],
            total: 1,
          }),
      } as Response)
      .mockResolvedValueOnce({
        ok: true,
        json: () => Promise.resolve({ status: "deleted" }),
      } as Response);
    const { TemplateList } = await import("../components/TemplateList");
    render(<TemplateList onApply={vi.fn()} />, { wrapper: Wrapper });
    const deleteBtn = await screen.findByRole("button", { name: /delete/i });
    await user.click(deleteBtn);
    expect(globalThis.fetch).toHaveBeenCalledTimes(2);
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && npx vitest run src/__tests__/TemplateList.test.tsx`
Expected: FAIL — module not found

- [ ] **Step 3: Implement TemplateList.tsx**

Create `frontend/src/components/TemplateList.tsx`:

```tsx
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";

interface TemplateListProps {
  onApply: (templateId: string) => void;
}

export function TemplateList({ onApply }: TemplateListProps) {
  const queryClient = useQueryClient();
  const templatesQ = useQuery({
    queryKey: ["templates"],
    queryFn: () => api.getTemplates(),
  });

  const deleteM = useMutation({
    mutationFn: (id: string) => api.deleteTemplate(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["templates"] }),
  });

  if (templatesQ.isLoading) {
    return <p className="text-sm text-gray-500">Loading templates...</p>;
  }

  const templates = templatesQ.data?.templates ?? [];

  if (templates.length === 0) {
    return <p className="text-sm text-gray-500">No templates saved.</p>;
  }

  return (
    <ul className="divide-y rounded border">
      {templates.map((t) => (
        <li key={t.id} className="flex items-center justify-between px-3 py-2 text-sm">
          <div>
            <span className="font-medium">{t.name}</span>
            <span className="ml-2 text-xs text-gray-400">{t.runner_mode}</span>
          </div>
          <div className="flex gap-2">
            <button
              onClick={() => onApply(t.id)}
              className="rounded bg-blue-100 px-2 py-0.5 text-xs text-blue-700 hover:bg-blue-200"
            >
              Use
            </button>
            <button
              onClick={() => deleteM.mutate(t.id)}
              disabled={deleteM.isPending}
              className="rounded bg-red-100 px-2 py-0.5 text-xs text-red-700 hover:bg-red-200"
            >
              Delete
            </button>
          </div>
        </li>
      ))}
    </ul>
  );
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/__tests__/TemplateList.test.tsx`
Expected: All 5 tests PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/TemplateList.tsx frontend/src/__tests__/TemplateList.test.tsx
git commit -m "feat(p4-m4): add TemplateList component"
```

---

### Task 12: Frontend — TemplateSaveModal component

**Files:**
- Create: `frontend/src/components/TemplateSaveModal.tsx`
- Create: `frontend/src/__tests__/TemplateSaveModal.test.tsx`

- [ ] **Step 1: Write failing tests**

Create `frontend/src/__tests__/TemplateSaveModal.test.tsx`:

```typescript
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";

function Wrapper({ children }: { children: ReactNode }) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={qc}>{children}</QueryClientProvider>;
}

vi.mock("../api/client", () => ({
  api: {
    createTemplate: vi.fn().mockResolvedValue({
      id: "t1",
      name: "My Template",
      git_url: "https://github.com/x/y",
      base_url: "http://localhost:3000",
      runner_mode: "managed",
      network_policy: null,
      redaction_policy: null,
      created_at: "2026-05-24T00:00:00Z",
    }),
  },
}));

const PROJECT = {
  id: "p1",
  git_url: "https://github.com/x/y",
  base_url: "http://localhost:3000",
  runner_mode: "managed",
  created_at: "2026-05-24T00:00:00Z",
};

describe("TemplateSaveModal", () => {
  it("renders form with project fields pre-filled", async () => {
    const { TemplateSaveModal } = await import("../components/TemplateSaveModal");
    render(
      <TemplateSaveModal project={PROJECT} onClose={vi.fn()} />,
      { wrapper: Wrapper },
    );
    expect(screen.getByLabelText(/name/i)).toBeInTheDocument();
    expect(screen.getByText(PROJECT.git_url)).toBeInTheDocument();
    expect(screen.getByText(PROJECT.base_url)).toBeInTheDocument();
  });

  it("calls createTemplate on submit", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    const { TemplateSaveModal } = await import("../components/TemplateSaveModal");
    const { api } = await import("../api/client");
    render(
      <TemplateSaveModal project={PROJECT} onClose={onClose} />,
      { wrapper: Wrapper },
    );
    const nameInput = screen.getByLabelText(/name/i);
    await user.clear(nameInput);
    await user.type(nameInput, "My Template");
    await user.click(screen.getByRole("button", { name: /save/i }));
    expect(api.createTemplate).toHaveBeenCalledWith({
      name: "My Template",
      git_url: PROJECT.git_url,
      base_url: PROJECT.base_url,
      runner_mode: PROJECT.runner_mode,
    });
  });

  it("calls onClose when cancel clicked", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();
    const { TemplateSaveModal } = await import("../components/TemplateSaveModal");
    render(
      <TemplateSaveModal project={PROJECT} onClose={onClose} />,
      { wrapper: Wrapper },
    );
    await user.click(screen.getByRole("button", { name: /cancel/i }));
    expect(onClose).toHaveBeenCalled();
  });

  it("disables save when name is empty", async () => {
    const user = userEvent.setup();
    const { TemplateSaveModal } = await import("../components/TemplateSaveModal");
    render(
      <TemplateSaveModal project={PROJECT} onClose={vi.fn()} />,
      { wrapper: Wrapper },
    );
    const nameInput = screen.getByLabelText(/name/i);
    const saveBtn = screen.getByRole("button", { name: /save/i });
    await user.clear(nameInput);
    expect(saveBtn).toBeDisabled();
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && npx vitest run src/__tests__/TemplateSaveModal.test.tsx`
Expected: FAIL — module not found

- [ ] **Step 3: Implement TemplateSaveModal.tsx**

Create `frontend/src/components/TemplateSaveModal.tsx`:

```tsx
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import type { Project } from "../api/types";

interface TemplateSaveModalProps {
  project: Project;
  onClose: () => void;
}

export function TemplateSaveModal({ project, onClose }: TemplateSaveModalProps) {
  const [name, setName] = useState("");
  const queryClient = useQueryClient();

  const saveM = useMutation({
    mutationFn: () =>
      api.createTemplate({
        name,
        git_url: project.git_url,
        base_url: project.base_url,
        runner_mode: project.runner_mode,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["templates"] });
      onClose();
    },
  });

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
      <div className="w-full max-w-md rounded-lg bg-white p-6 shadow-xl">
        <h2 className="mb-4 text-lg font-semibold">Save as Template</h2>
        <div className="space-y-3">
          <div>
            <label htmlFor="template-name" className="block text-sm font-medium text-gray-700">
              Name
            </label>
            <input
              id="template-name"
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="mt-1 w-full rounded border px-3 py-1.5 text-sm"
              placeholder="e.g., Next.js Commerce"
            />
          </div>
          <dl className="grid grid-cols-2 gap-1 text-sm">
            <dt className="text-gray-500">Git URL</dt>
            <dd>{project.git_url}</dd>
            <dt className="text-gray-500">Base URL</dt>
            <dd>{project.base_url}</dd>
            <dt className="text-gray-500">Runner</dt>
            <dd>{project.runner_mode}</dd>
          </dl>
        </div>
        <div className="mt-6 flex justify-end gap-2">
          <button
            onClick={onClose}
            className="rounded px-4 py-1.5 text-sm text-gray-600 hover:bg-gray-100"
          >
            Cancel
          </button>
          <button
            onClick={() => saveM.mutate()}
            disabled={!name.trim() || saveM.isPending}
            className="rounded bg-blue-600 px-4 py-1.5 text-sm text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {saveM.isPending ? "Saving..." : "Save"}
          </button>
        </div>
      </div>
    </div>
  );
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/__tests__/TemplateSaveModal.test.tsx`
Expected: All 4 tests PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/TemplateSaveModal.tsx frontend/src/__tests__/TemplateSaveModal.test.tsx
git commit -m "feat(p4-m4): add TemplateSaveModal component"
```

---

### Task 13: Frontend — Wire templates into ProjectDetailPage

**Files:**
- Modify: `frontend/src/pages/ProjectDetailPage.tsx`

- [ ] **Step 1: Update ProjectDetailPage**

In `frontend/src/pages/ProjectDetailPage.tsx`, add imports:

```typescript
import { useState } from "react";
import { TemplateSaveModal } from "../components/TemplateSaveModal";
import { TemplateList } from "../components/TemplateList";
import { useNavigate } from "react-router";
import { api } from "../api/client";
```

Note: `Link`, `useParams`, and `api` are already imported. Replace the existing import line to combine them:

```typescript
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router";
import { api } from "../api/client";
import { TemplateSaveModal } from "../components/TemplateSaveModal";
import { TemplateList } from "../components/TemplateList";
```

Inside the component, add state for the modal and the navigate hook:

```typescript
  const [showSaveModal, setShowSaveModal] = useState(false);
  const navigate = useNavigate();
```

Add a "Save as template" button next to the "New job" button:

```typescript
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold">{project.git_url}</h1>
          <p className="mt-1 text-sm text-gray-500">{project.base_url}</p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() => setShowSaveModal(true)}
            className="rounded border border-gray-300 px-4 py-2 text-sm text-gray-700 hover:bg-gray-50"
          >
            Save as template
          </button>
          <Link
            to={`/projects/${projectId}/submit`}
            className="rounded bg-blue-600 px-4 py-2 text-sm text-white hover:bg-blue-700"
          >
            New job
          </Link>
        </div>
      </div>
```

Add state for the "apply template" PAT form:

```typescript
  const [applyTemplateId, setApplyTemplateId] = useState<string | null>(null);
  const [applyPat, setApplyPat] = useState("");
```

Add a Templates section after the Configuration section:

```typescript
      <section>
        <h2 className="mb-3 text-lg font-semibold">Templates</h2>
        <TemplateList onApply={(tid) => setApplyTemplateId(tid)} />
      </section>
```

Add both modals at the end of the return (before the closing `</div>`):

```typescript
      {showSaveModal && (
        <TemplateSaveModal
          project={project}
          onClose={() => setShowSaveModal(false)}
        />
      )}
      {applyTemplateId && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
          <div className="w-full max-w-sm rounded-lg bg-white p-6 shadow-xl">
            <h2 className="mb-3 text-lg font-semibold">Create Project from Template</h2>
            <label htmlFor="apply-pat" className="block text-sm font-medium text-gray-700">
              PAT (Personal Access Token)
            </label>
            <input
              id="apply-pat"
              type="password"
              value={applyPat}
              onChange={(e) => setApplyPat(e.target.value)}
              className="mt-1 w-full rounded border px-3 py-1.5 text-sm"
            />
            <div className="mt-4 flex justify-end gap-2">
              <button
                onClick={() => { setApplyTemplateId(null); setApplyPat(""); }}
                className="rounded px-3 py-1.5 text-sm text-gray-600 hover:bg-gray-100"
              >
                Cancel
              </button>
              <button
                disabled={!applyPat.trim()}
                onClick={() => {
                  api
                    .createProjectFromTemplate(applyTemplateId, applyPat)
                    .then((p) => navigate(`/projects/${p.id}`))
                    .catch(() => {})
                    .finally(() => { setApplyTemplateId(null); setApplyPat(""); });
                }}
                className="rounded bg-blue-600 px-3 py-1.5 text-sm text-white hover:bg-blue-700 disabled:opacity-50"
              >
                Create
              </button>
            </div>
          </div>
        </div>
      )}
```

- [ ] **Step 2: Run the full frontend test suite**

Run: `cd frontend && npx vitest run`
Expected: All tests PASS

- [ ] **Step 3: Commit**

```bash
git add frontend/src/pages/ProjectDetailPage.tsx
git commit -m "feat(p4-m4): wire template save/list/apply into ProjectDetailPage"
```

---

## Post-Implementation Checklist

- [ ] All frontend tests pass: `cd frontend && npx vitest run`
- [ ] All backend tests pass: `.venv/Scripts/pytest -q`
- [ ] Lint clean: `.venv/Scripts/ruff check . && .venv/Scripts/ruff format --check .`
- [ ] Spec coverage verified:
  - §10.4 history tab: scrubber across timeline, clicking freezes Monaco + screencast + highlights events
  - §10.9 project templates: save project config as template, reuse across projects
  - §12 P4 run controls: restart/re-run completed/failed/cancelled jobs
  - History tab enabled (was disabled in p4-m3)
  - Frozen state: read-only Monaco + static frame image when scrubbing history
  - Playback: auto-advance through events with configurable speed
  - Backend: restart endpoint, file-at endpoint, template CRUD
  - Frontend: historyStore, HistoryScrubber, useHistoryPlayback, RestartButton, TemplateList, TemplateSaveModal

---

## Gap Analysis — Fixes Applied (Pass 1)

### Critical gaps fixed

| ID | Task | Gap | Fix |
|----|------|-----|-----|
| C1 | 9 | `LazyMonacoEditor.onChange` is required, not optional — passing `undefined` causes TS error | Added step to make `onChange` optional in `MonacoEditorProps` interface |
| C2 | 8 | `useHistoryPlayback` called `setFrozenFile(path, null)` — frozen content always null, editor shows empty | Hook now chains `getFileAt` → `getJobFile` to fetch actual file content |
| C3 | 2,6,8 | Backend file-at returned `artifact_url` from ScreencastFrame, but frames can be inline (jpeg_base64) — inline frames return null | Removed frame fields from file-at endpoint; frontend scans local events for nearest ScreencastFrame, handles both inline (data URI) and artifact URL modes |

### Important gaps fixed

| ID | Task | Gap | Fix |
|----|------|-----|-----|
| I1 | 13 | Used `window.prompt()` for PAT input — poor UX, breaks tests | Replaced with proper modal form with password input |
| I3 | 10 | `RestartButton` navigated to `/jobs/{id}` (detail page) instead of live editor | Changed to `/jobs/{id}/live` |
| I4 | 12 | `userEvent.clear()` called without `userEvent.setup()` | Added setup call |

### Remaining gaps (not fixed — track during implementation)

| Category | ID | Description |
|----------|----|-------------|
| Architectural | A1 | Spec §10.4 says "highlights the relevant events" when scrubbing — no highlighting mechanism in EventTimeline. Add `highlightedSeq` prop in implementation. |
| Architectural | A2 | No Alembic migration for `project_templates` table. Tests auto-create. Production needs migration before deploy. |
| Important | I2 | Task 13 has no dedicated tests for ProjectDetailPage template wiring. Add render tests during implementation. |
| Important | I5 | Task 2 tests share `p3_job` fixture across test methods — event rows from one test may leak. Verify DB isolation or use unique jobs. |
| Minor | M1 | Task 7 uses `fireEvent.change` for range slider — `userEvent` more reliable. |
| Minor | M2 | Task 7 test helper `ev()` casts minimal objects as `TypedJobEvent` — fragile if component accesses missing BaseEvent fields. |
| Minor | M3 | Task 8 playback timer test: mock `seekTo` doesn't update `frozenSeq` — second tick repeats same advance. Only first tick tested. |
| Minor | M4 | No "Back to Live" button in HistoryScrubber — user must click another tab to exit history mode. |
| Minor | M5 | Template name uniqueness not enforced — duplicate names allowed. |
| Minor | M6 | Task 11 mocks `globalThis.fetch` while Task 12 mocks `../api/client` — inconsistent mock strategy. |
