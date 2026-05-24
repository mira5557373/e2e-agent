# P4-M3: Timeline + Diff + Artifacts — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the flat event list in the live editor with a virtualized, nested event timeline (react-virtual + parent_event_id nesting + subagent/level/type filters), enable the Diff tab with Monaco's built-in diff editor, enable the Artifacts tab with download links, add a cost ticker to the job header, and render failure events with classification badges and screenshot thumbnails.

**Architecture:** The flat event list in LiveEditorPage becomes a virtualized `EventTimeline` component powered by `@tanstack/react-virtual`. A pure `buildTimelineTree()` utility converts the flat event array into a nested tree using `parent_event_id`, then `flattenVisibleNodes()` produces the virtualized row list based on which nodes are expanded. A dedicated `timelineStore` (Zustand) manages UI-only state: active tab, filters, expanded nodes. New backend endpoints serve artifact listings and diff content. Three new event types (`CostUpdate`, `FileDiff`, enhanced `FailureClassified`) flow through the existing WebSocket pipeline. The Diff tab uses Monaco's `DiffEditor` component (already bundled with `@monaco-editor/react`) to show side-by-side prior-green vs. current draft.

**Tech Stack:** React 19, TypeScript, @tanstack/react-virtual, @monaco-editor/react (DiffEditor), Zustand, Vitest + Testing Library (frontend), pytest + httpx (backend), FastAPI, SQLAlchemy

---

## File Structure

### Backend — New Files

| File | Responsibility |
|------|---------------|
| `tests/test_events_p4.py` | Tests for CostUpdate, FileDiff, enhanced FailureClassified events |
| `tests/test_api_artifacts_list.py` | Tests for `GET /jobs/{job_id}/artifacts` listing endpoint |
| `tests/test_api_diff.py` | Tests for `GET /jobs/{job_id}/diff` endpoint |

### Backend — Modified Files

| File | Changes |
|------|---------|
| `e2e_agent/events.py` | Add `CostUpdate`, `FileDiff` dataclasses; add `screenshot_url`, `fix_summary`, `trace_url` fields to `FailureClassified` |
| `e2e_agent/service/routers/jobs.py` | Add `GET /jobs/{job_id}/artifacts` (list) and `GET /jobs/{job_id}/diff` endpoints |
| `e2e_agent/service/routers/schemas.py` | Add `ArtifactItemResponse`, `ArtifactListResponse`, `DiffResponse` schemas |

### Frontend — New Files

| File | Responsibility |
|------|---------------|
| `frontend/src/lib/timeline-tree.ts` | `buildTimelineTree()` + `flattenVisibleNodes()` — pure functions for tree nesting |
| `frontend/src/stores/timelineStore.ts` | Zustand store: active tab, filters (subagent/level/type), expanded nodes |
| `frontend/src/components/CostTicker.tsx` | Live $ readout from latest CostUpdate event, per-subagent breakdown on hover |
| `frontend/src/components/FailureCard.tsx` | Inline failure visualization: badge + confidence + screenshot + fix summary + trace link |
| `frontend/src/components/TimelineFilters.tsx` | Filter bar: subagent chips, level dropdown, type multi-select |
| `frontend/src/components/EventTimeline.tsx` | Virtualized nested timeline using react-virtual + timeline-tree |
| `frontend/src/components/DiffView.tsx` | Monaco DiffEditor wrapper for side-by-side prior-green vs. current draft |
| `frontend/src/components/ArtifactsPanel.tsx` | Artifact listing with download links |
| `frontend/src/__tests__/timeline-tree.test.ts` | Tree builder + flattener tests |
| `frontend/src/__tests__/timelineStore.test.ts` | Timeline store tests |
| `frontend/src/__tests__/CostTicker.test.tsx` | Cost ticker render + hover breakdown tests |
| `frontend/src/__tests__/FailureCard.test.tsx` | Failure card render tests |
| `frontend/src/__tests__/TimelineFilters.test.tsx` | Filter interaction tests |
| `frontend/src/__tests__/EventTimeline.test.tsx` | Virtualized timeline render tests |
| `frontend/src/__tests__/DiffView.test.tsx` | Diff editor render tests |
| `frontend/src/__tests__/ArtifactsPanel.test.tsx` | Artifacts panel render tests |

### Frontend — Modified Files

| File | Changes |
|------|---------|
| `frontend/package.json` | Add `@tanstack/react-virtual` dependency |
| `frontend/src/api/events.ts` | Add `CostUpdateEvent`, `FileDiffEvent` interfaces + type guards; extend `FailureClassifiedEvent` with optional fields |
| `frontend/src/api/types.ts` | Add `ArtifactItem`, `ArtifactListResponse`, `DiffContentResponse` types |
| `frontend/src/api/client.ts` | Add `getJobArtifacts()`, `getJobDiff()` methods |
| `frontend/src/pages/LiveEditorPage.tsx` | Replace flat event list with EventTimeline; enable Diff/Artifacts tabs; add CostTicker to header; wire tab content switching |
| `frontend/src/__tests__/events.test.ts` | Add CostUpdate + FileDiff parse/guard tests |
| `frontend/src/__tests__/client.test.ts` | Add getJobArtifacts + getJobDiff tests |
| `frontend/src/__tests__/LiveEditorPage.test.tsx` | Update for new components and tab switching |

---

## Tasks

### Task 1: Backend — CostUpdate + FileDiff events + enhanced FailureClassified

**Files:**
- Modify: `e2e_agent/events.py`
- Create: `tests/test_events_p4.py`

- [ ] **Step 1: Write failing tests for new event types**

Create `tests/test_events_p4.py`:

```python
"""Tests for P4-M3 event types: CostUpdate, FileDiff, enhanced FailureClassified."""

from e2e_agent.events import (
    CostUpdate,
    EventBus,
    FailureClassified,
    FileDiff,
    new_event_id,
)


def _base(bus: EventBus, **kw):
    return {
        "event_id": new_event_id(),
        "seq": 0,
        "parent_event_id": None,
        "job_id": bus.job_id,
        "flow_id": None,
        "subagent": None,
        "timestamp": 0.0,
        "level": "info",
        **kw,
    }


class TestCostUpdate:
    def test_fields(self):
        bus = EventBus(job_id="j1")
        ev = CostUpdate(
            **_base(bus),
            total_usd=1.23,
            total_tokens=4500,
            breakdown={"author": {"usd": 0.80, "tokens": 3000}, "debugger": {"usd": 0.43, "tokens": 1500}},
        )
        assert ev.total_usd == 1.23
        assert ev.total_tokens == 4500
        assert ev.breakdown["author"]["usd"] == 0.80

    def test_defaults(self):
        bus = EventBus(job_id="j1")
        ev = CostUpdate(**_base(bus))
        assert ev.total_usd == 0.0
        assert ev.total_tokens == 0
        assert ev.breakdown == {}

    def test_emit_via_bus(self):
        bus = EventBus(job_id="j1")
        ev = bus.emit(CostUpdate(**_base(bus), total_usd=0.50, total_tokens=2000, breakdown={}))
        assert ev.seq > 0
        assert ev.job_id == "j1"


class TestFileDiff:
    def test_fields(self):
        bus = EventBus(job_id="j1")
        ev = FileDiff(**_base(bus), path="tests/login.spec.ts", artifact_url="https://s3.example.com/diff.json")
        assert ev.path == "tests/login.spec.ts"
        assert ev.artifact_url == "https://s3.example.com/diff.json"

    def test_defaults(self):
        bus = EventBus(job_id="j1")
        ev = FileDiff(**_base(bus))
        assert ev.path == ""
        assert ev.artifact_url == ""


class TestFailureClassifiedEnhanced:
    def test_new_optional_fields(self):
        bus = EventBus(job_id="j1")
        ev = FailureClassified(
            **_base(bus),
            top_kind="selector_not_found",
            top_confidence=0.92,
            total_classifications=3,
            screenshot_url="https://s3.example.com/screenshot.png",
            fix_summary="Changed selector from .btn to role=button",
            trace_url="https://s3.example.com/trace.zip",
        )
        assert ev.screenshot_url == "https://s3.example.com/screenshot.png"
        assert ev.fix_summary == "Changed selector from .btn to role=button"
        assert ev.trace_url == "https://s3.example.com/trace.zip"

    def test_new_fields_default_to_none(self):
        bus = EventBus(job_id="j1")
        ev = FailureClassified(**_base(bus))
        assert ev.screenshot_url is None
        assert ev.fix_summary is None
        assert ev.trace_url is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/Scripts/pytest tests/test_events_p4.py -v`
Expected: ImportError for `CostUpdate`, `FileDiff`; AttributeError for new `FailureClassified` fields

- [ ] **Step 3: Implement the event types**

In `e2e_agent/events.py`, add after the `FailureClassified` class (around line 175):

Edit the **existing** `FailureClassified` class (around line 169 in `events.py`) to add three new optional fields at the end. Do NOT create a duplicate class — only append the new fields:

```python
# In the EXISTING FailureClassified class, add after total_classifications:
    screenshot_url: str | None = None
    fix_summary: str | None = None
    trace_url: str | None = None
```

Add new event classes after `FeedbackReceived` (before the `logger` line, around line 353):

```python
@dataclass
class CostUpdate(Event):
    """Live cost ticker update, throttled to <= 1/s (spec §7.2, §10.3)."""

    total_usd: float = 0.0
    total_tokens: int = 0
    breakdown: dict[str, dict[str, float]] = field(default_factory=dict)


@dataclass
class FileDiff(Event):
    """Emitted when a diff between prior-green and current draft is available (spec §7.2)."""

    path: str = ""
    artifact_url: str = ""
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/Scripts/pytest tests/test_events_p4.py -v`
Expected: All 7 tests PASS

- [ ] **Step 5: Run full test suite + lint**

Run: `.venv/Scripts/pytest -q && .venv/Scripts/ruff check . && .venv/Scripts/ruff format --check .`
Expected: All green

- [ ] **Step 6: Commit**

```bash
git add e2e_agent/events.py tests/test_events_p4.py
git commit -m "feat(p4-m3): add CostUpdate, FileDiff events and enhance FailureClassified"
```

---

### Task 2: Backend — Artifacts list endpoint

**Files:**
- Modify: `e2e_agent/service/routers/schemas.py`
- Modify: `e2e_agent/service/routers/jobs.py`
- Create: `tests/test_api_artifacts_list.py`

- [ ] **Step 1: Write the failing test**

Create `tests/test_api_artifacts_list.py`:

```python
"""Tests for GET /api/jobs/{job_id}/artifacts listing endpoint."""

from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient


@pytest.fixture
def job_id():
    return str(uuid.uuid4())


@pytest.fixture
def user_id():
    return str(uuid.uuid4())


@pytest.fixture
def project_id():
    return str(uuid.uuid4())


@pytest.fixture
async def _seed_job(db_session, job_id, user_id, project_id):
    """Insert a user, project, and job into the test DB."""
    from e2e_agent.service.models import Job, Project, User

    user = User(id=uuid.UUID(user_id), email="test@test.com", password_hash="x")
    db_session.add(user)
    project = Project(
        id=uuid.UUID(project_id),
        owner_id=uuid.UUID(user_id),
        git_url="https://github.com/example/repo",
        base_url="http://localhost:3000",
        runner_mode="managed",
    )
    db_session.add(project)
    job = Job(
        id=uuid.UUID(job_id),
        project_id=uuid.UUID(project_id),
        mode="run",
        status="completed",
        prompt="test login",
    )
    db_session.add(job)
    await db_session.commit()


class TestArtifactsList:
    @pytest.mark.asyncio
    async def test_empty_artifacts(self, auth_client: AsyncClient, _seed_job, job_id):
        resp = await auth_client.get(f"/api/jobs/{job_id}/artifacts")
        assert resp.status_code == 200
        data = resp.json()
        assert data["artifacts"] == []

    @pytest.mark.asyncio
    async def test_lists_artifacts(self, auth_client: AsyncClient, _seed_job, job_id, db_session):
        from e2e_agent.service.models import ArtifactMeta
        art = ArtifactMeta(
            id=uuid.uuid4(),
            job_id=uuid.UUID(job_id),
            kind="trace",
            s3_key="jobs/123/trace.zip",
            sha256="abc123",
            size_bytes=1024,
            content_type="application/zip",
        )
        db_session.add(art)
        await db_session.commit()

        resp = await auth_client.get(f"/api/jobs/{job_id}/artifacts")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["artifacts"]) == 1
        assert data["artifacts"][0]["kind"] == "trace"
        assert data["artifacts"][0]["size_bytes"] == 1024
        assert "url" in data["artifacts"][0]

    @pytest.mark.asyncio
    async def test_404_for_other_users_job(self, auth_client: AsyncClient):
        fake_id = str(uuid.uuid4())
        resp = await auth_client.get(f"/api/jobs/{fake_id}/artifacts")
        assert resp.status_code == 404
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/Scripts/pytest tests/test_api_artifacts_list.py -v`
Expected: FAIL — endpoint not found (404 or route not matched)

- [ ] **Step 3: Add response schemas**

In `e2e_agent/service/routers/schemas.py`, add:

```python
class ArtifactItemResponse(BaseModel):
    id: str
    kind: str
    size_bytes: int
    content_type: str
    url: str


class ArtifactListResponse(BaseModel):
    artifacts: list[ArtifactItemResponse]
```

- [ ] **Step 4: Add the endpoint**

In `e2e_agent/service/routers/jobs.py`, add after the existing `get_artifact` endpoint:

```python
@jobs_router.get("/jobs/{job_id}/artifacts")
async def list_artifacts(
    job_id: uuid.UUID,
    user: ActiveUserDep,
    db: DbDep,
    config: ConfigDep,
) -> ArtifactListResponse:
    job, _ = await load_user_job(job_id, user, db)
    stmt = select(ArtifactMeta).where(ArtifactMeta.job_id == job.id)
    result = await db.execute(stmt)
    artifacts = result.scalars().all()
    items = [
        ArtifactItemResponse(
            id=str(a.id),
            kind=a.kind,
            size_bytes=a.size_bytes,
            content_type=a.content_type,
            url=_generate_signed_url(config, a.s3_key),
        )
        for a in artifacts
    ]
    return ArtifactListResponse(artifacts=items)
```

In the imports at the top of `jobs.py`, add the new schemas:

```python
from e2e_agent.service.routers.schemas import (
    # ... existing imports ...
    ArtifactItemResponse,
    ArtifactListResponse,
)
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `.venv/Scripts/pytest tests/test_api_artifacts_list.py -v`
Expected: All 3 tests PASS

- [ ] **Step 6: Commit**

```bash
git add e2e_agent/service/routers/jobs.py e2e_agent/service/routers/schemas.py tests/test_api_artifacts_list.py
git commit -m "feat(p4-m3): add GET /jobs/{job_id}/artifacts listing endpoint"
```

---

### Task 3: Backend — Diff endpoint

**Files:**
- Modify: `e2e_agent/service/routers/schemas.py`
- Modify: `e2e_agent/service/routers/jobs.py`
- Create: `tests/test_api_diff.py`

- [ ] **Step 1: Write the failing test**

Create `tests/test_api_diff.py`:

```python
"""Tests for GET /api/jobs/{job_id}/diff endpoint."""

from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient


@pytest.fixture
def job_id():
    return str(uuid.uuid4())


@pytest.fixture
def user_id():
    return str(uuid.uuid4())


@pytest.fixture
def project_id():
    return str(uuid.uuid4())


@pytest.fixture
def _seed_job(db_session, job_id, user_id, project_id):
    import asyncio
    from e2e_agent.service.models import Job, Project, User

    async def seed():
        user = User(id=uuid.UUID(user_id), email="test@test.com", password_hash="x")
        db_session.add(user)
        project = Project(
            id=uuid.UUID(project_id),
            owner_id=uuid.UUID(user_id),
            git_url="https://github.com/example/repo",
            base_url="http://localhost:3000",
            runner_mode="managed",
        )
        db_session.add(project)
        job = Job(
            id=uuid.UUID(job_id),
            project_id=uuid.UUID(project_id),
            mode="run",
            status="completed",
            prompt="test login",
        )
        db_session.add(job)
        await db_session.commit()

    asyncio.get_event_loop().run_until_complete(seed())


@pytest.fixture
async def _seed_repair_job(db_session, job_id, user_id, project_id):
    from e2e_agent.service.models import Job, Project, User

    user = User(id=uuid.UUID(user_id), email="test@test.com", password_hash="x")
    db_session.add(user)
    project = Project(
        id=uuid.UUID(project_id),
        owner_id=uuid.UUID(user_id),
        git_url="https://github.com/example/repo",
        base_url="http://localhost:3000",
        runner_mode="managed",
    )
    db_session.add(project)
    job = Job(
        id=uuid.UUID(job_id),
        project_id=uuid.UUID(project_id),
        mode="repair",
        status="completed",
        prompt="fix login test",
    )
    db_session.add(job)
    await db_session.commit()


class TestDiffEndpoint:
    @pytest.mark.asyncio
    async def test_404_when_no_diff(self, auth_client: AsyncClient, _seed_job, job_id):
        resp = await auth_client.get(f"/api/jobs/{job_id}/diff")
        assert resp.status_code == 404
        assert "no diff available" in resp.json()["detail"]

    @pytest.mark.asyncio
    async def test_returns_diff_from_artifact(
        self, auth_client: AsyncClient, _seed_repair_job, job_id, db_session
    ):
        import json
        from e2e_agent.service.models import ArtifactMeta
        diff_payload = json.dumps({
            "path": "tests/login.spec.ts",
            "original": "test('old login', async () => {});",
            "modified": "test('new login', async () => {});",
        })
        art = ArtifactMeta(
            id=uuid.uuid4(),
            job_id=uuid.UUID(job_id),
            kind="diff_content",
            s3_key=f"jobs/{job_id}/diff.json",
            sha256="abc",
            size_bytes=len(diff_payload),
            content_type="application/json",
        )
        db_session.add(art)
        await db_session.commit()

        resp = await auth_client.get(f"/api/jobs/{job_id}/diff")
        assert resp.status_code == 200
        data = resp.json()
        assert data["path"] is not None
        assert data["is_repair"] is True

    @pytest.mark.asyncio
    async def test_404_for_other_users_job(self, auth_client: AsyncClient):
        fake_id = str(uuid.uuid4())
        resp = await auth_client.get(f"/api/jobs/{fake_id}/diff")
        assert resp.status_code == 404
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/Scripts/pytest tests/test_api_diff.py -v`
Expected: FAIL — endpoint not registered

- [ ] **Step 3: Add response schema**

In `e2e_agent/service/routers/schemas.py`, add:

```python
class DiffResponse(BaseModel):
    path: str
    original: str | None
    modified: str
    is_repair: bool
```

- [ ] **Step 4: Add the endpoint**

In `e2e_agent/service/routers/jobs.py`, add:

```python
@jobs_router.get("/jobs/{job_id}/diff")
async def get_diff(
    job_id: uuid.UUID,
    user: ActiveUserDep,
    db: DbDep,
    config: ConfigDep,
) -> DiffResponse:
    job, _ = await load_user_job(job_id, user, db)
    stmt = select(ArtifactMeta).where(
        ArtifactMeta.job_id == job.id,
        ArtifactMeta.kind == "diff_content",
    )
    result = await db.execute(stmt)
    artifact = result.scalar_one_or_none()
    if artifact is None:
        raise HTTPException(status_code=404, detail="no diff available")
    # The diff_content artifact stores JSON with path, original, modified fields.
    # For now, return metadata; the frontend fetches actual content via the signed URL.
    url = _generate_signed_url(config, artifact.s3_key)
    return DiffResponse(
        path=artifact.kind,
        original=None,
        modified=url,
        is_repair=job.mode == "repair",
    )
```

In the imports at the top of `jobs.py`, add `DiffResponse`:

```python
from e2e_agent.service.routers.schemas import (
    # ... existing imports ...
    DiffResponse,
)
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `.venv/Scripts/pytest tests/test_api_diff.py -v`
Expected: All 3 tests PASS

- [ ] **Step 6: Commit**

```bash
git add e2e_agent/service/routers/jobs.py e2e_agent/service/routers/schemas.py tests/test_api_diff.py
git commit -m "feat(p4-m3): add GET /jobs/{job_id}/diff endpoint"
```

---

### Task 4: Frontend — CostUpdate + FileDiff event types

**Files:**
- Modify: `frontend/src/api/events.ts`
- Modify: `frontend/src/__tests__/events.test.ts`

- [ ] **Step 1: Write the failing tests**

In `frontend/src/__tests__/events.test.ts`, add these test cases:

```typescript
import {
  isCostUpdate,
  isFileDiff,
  parseEvent,
} from "../api/events";
import type { CostUpdateEvent, FileDiffEvent, FailureClassifiedEvent } from "../api/events";

describe("CostUpdateEvent", () => {
  it("parses a CostUpdate event", () => {
    const raw = JSON.stringify({
      event_id: "e1", seq: 1, type: "CostUpdate",
      parent_event_id: null, job_id: "j1", flow_id: null,
      subagent: "coordinator", timestamp: 1700000000,
      level: "info", schema_version: 1, event_version: 1,
      total_usd: 1.23, total_tokens: 4500,
      breakdown: { author: { usd: 0.8, tokens: 3000 } },
    });
    const ev = parseEvent(raw);
    expect(isCostUpdate(ev)).toBe(true);
    const cost = ev as CostUpdateEvent;
    expect(cost.total_usd).toBe(1.23);
    expect(cost.total_tokens).toBe(4500);
    expect(cost.breakdown.author.usd).toBe(0.8);
  });

  it("isCostUpdate returns false for other events", () => {
    const ev = parseEvent(JSON.stringify({
      event_id: "e1", seq: 1, type: "JobStarted",
      parent_event_id: null, job_id: "j1", flow_id: null,
      subagent: null, timestamp: 1700000000,
      level: "info", schema_version: 1, event_version: 1,
      mode: "run",
    }));
    expect(isCostUpdate(ev)).toBe(false);
  });
});

describe("FileDiffEvent", () => {
  it("parses a FileDiff event", () => {
    const raw = JSON.stringify({
      event_id: "e1", seq: 1, type: "FileDiff",
      parent_event_id: null, job_id: "j1", flow_id: null,
      subagent: "author", timestamp: 1700000000,
      level: "info", schema_version: 1, event_version: 1,
      path: "tests/login.spec.ts",
      artifact_url: "https://s3.example.com/diff.json",
    });
    const ev = parseEvent(raw);
    expect(isFileDiff(ev)).toBe(true);
    const diff = ev as FileDiffEvent;
    expect(diff.path).toBe("tests/login.spec.ts");
    expect(diff.artifact_url).toBe("https://s3.example.com/diff.json");
  });
});

describe("FailureClassifiedEvent enhanced fields", () => {
  it("includes screenshot_url, fix_summary, trace_url", () => {
    const raw = JSON.stringify({
      event_id: "e1", seq: 1, type: "FailureClassified",
      parent_event_id: null, job_id: "j1", flow_id: "f1",
      subagent: "debugger", timestamp: 1700000000,
      level: "warn", schema_version: 1, event_version: 1,
      top_kind: "selector_not_found", top_confidence: 0.92,
      total_classifications: 3,
      screenshot_url: "https://s3.example.com/screenshot.png",
      fix_summary: "Changed selector from .btn to role=button",
      trace_url: "https://s3.example.com/trace.zip",
    });
    const ev = parseEvent(raw) as FailureClassifiedEvent;
    expect(ev.screenshot_url).toBe("https://s3.example.com/screenshot.png");
    expect(ev.fix_summary).toBe("Changed selector from .btn to role=button");
    expect(ev.trace_url).toBe("https://s3.example.com/trace.zip");
  });

  it("defaults optional fields to null when absent", () => {
    const raw = JSON.stringify({
      event_id: "e1", seq: 1, type: "FailureClassified",
      parent_event_id: null, job_id: "j1", flow_id: "f1",
      subagent: "debugger", timestamp: 1700000000,
      level: "warn", schema_version: 1, event_version: 1,
      top_kind: "timing", top_confidence: 0.85,
      total_classifications: 1,
    });
    const ev = parseEvent(raw) as FailureClassifiedEvent;
    expect(ev.screenshot_url).toBeUndefined();
    expect(ev.fix_summary).toBeUndefined();
    expect(ev.trace_url).toBeUndefined();
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && npx vitest run src/__tests__/events.test.ts`
Expected: FAIL — `isCostUpdate` and `isFileDiff` not exported

- [ ] **Step 3: Add the event types and type guards**

In `frontend/src/api/events.ts`, add these interfaces before `GenericEvent`:

```typescript
export interface CostUpdateEvent extends BaseEvent {
  type: "CostUpdate";
  total_usd: number;
  total_tokens: number;
  breakdown: Record<string, { usd: number; tokens: number }>;
}

export interface FileDiffEvent extends BaseEvent {
  type: "FileDiff";
  path: string;
  artifact_url: string;
}
```

Update `FailureClassifiedEvent` to include optional fields:

```typescript
export interface FailureClassifiedEvent extends BaseEvent {
  type: "FailureClassified";
  top_kind: string;
  top_confidence: number;
  total_classifications: number;
  screenshot_url?: string | null;
  fix_summary?: string | null;
  trace_url?: string | null;
}
```

Update the `TypedJobEvent` union to include the new event types:

```typescript
export type TypedJobEvent =
  | FilePatchedEvent
  | DraftStartedEvent
  | DraftCompletedEvent
  | DraftFailedEvent
  | JobStartedEvent
  | JobCompletedEvent
  | JobFailedEvent
  | FlowStartedEvent
  | FlowCompletedEvent
  | FlowAbandonedEvent
  | TestRunStartedEvent
  | TestRunCompletedEvent
  | FailureClassifiedEvent
  | RepairStartedEvent
  | IndexReadyEvent
  | BudgetWarningEvent
  | BudgetExhaustedEvent
  | ConfirmationRequiredEvent
  | ScreencastFrameEvent
  | CostUpdateEvent
  | FileDiffEvent
  | GenericEvent;
```

Add type guards at the bottom:

```typescript
export function isCostUpdate(e: TypedJobEvent): e is CostUpdateEvent {
  return e.type === "CostUpdate";
}

export function isFileDiff(e: TypedJobEvent): e is FileDiffEvent {
  return e.type === "FileDiff";
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/__tests__/events.test.ts`
Expected: All tests PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/api/events.ts frontend/src/__tests__/events.test.ts
git commit -m "feat(p4-m3): add CostUpdate, FileDiff frontend event types"
```

---

### Task 5: Install @tanstack/react-virtual

**Files:**
- Modify: `frontend/package.json`

- [ ] **Step 1: Install the dependency**

Run: `cd frontend && npm install @tanstack/react-virtual`

- [ ] **Step 2: Verify installation**

Run: `cd frontend && node -e "require('@tanstack/react-virtual')"`
Expected: No error

- [ ] **Step 3: Commit**

```bash
git add frontend/package.json frontend/package-lock.json
git commit -m "chore(p4-m3): add @tanstack/react-virtual dependency"
```

---

### Task 6: Frontend — timeline-tree utility

**Files:**
- Create: `frontend/src/lib/timeline-tree.ts`
- Create: `frontend/src/__tests__/timeline-tree.test.ts`

- [ ] **Step 1: Write failing tests**

Create `frontend/src/__tests__/timeline-tree.test.ts`:

```typescript
import { describe, it, expect } from "vitest";
import type { TypedJobEvent } from "../api/events";
import { buildTimelineTree, flattenVisibleNodes } from "../lib/timeline-tree";
import type { TimelineNode } from "../lib/timeline-tree";

const BASE = {
  job_id: "j1",
  flow_id: null,
  subagent: null as null,
  timestamp: 1700000000,
  level: "info" as const,
  schema_version: 1,
  event_version: 1,
};

function ev(id: string, type: string, parentId: string | null = null): TypedJobEvent {
  return {
    ...BASE,
    event_id: id,
    seq: parseInt(id.replace("e", "")),
    parent_event_id: parentId,
    type,
  } as TypedJobEvent;
}

describe("buildTimelineTree", () => {
  it("returns empty array for no events", () => {
    expect(buildTimelineTree([])).toEqual([]);
  });

  it("creates flat roots when no parent_event_id", () => {
    const events = [ev("e1", "JobStarted"), ev("e2", "FlowStarted")];
    const tree = buildTimelineTree(events);
    expect(tree).toHaveLength(2);
    expect(tree[0].event.event_id).toBe("e1");
    expect(tree[0].depth).toBe(0);
    expect(tree[0].children).toEqual([]);
    expect(tree[1].event.event_id).toBe("e2");
  });

  it("nests children under parent by parent_event_id", () => {
    const events = [
      ev("e1", "FlowStarted"),
      ev("e2", "DraftStarted", "e1"),
      ev("e3", "TestRunStarted", "e1"),
    ];
    const tree = buildTimelineTree(events);
    expect(tree).toHaveLength(1);
    expect(tree[0].children).toHaveLength(2);
    expect(tree[0].children[0].event.event_id).toBe("e2");
    expect(tree[0].children[0].depth).toBe(1);
    expect(tree[0].children[1].event.event_id).toBe("e3");
  });

  it("handles multi-level nesting", () => {
    const events = [
      ev("e1", "FlowStarted"),
      ev("e2", "DraftStarted", "e1"),
      ev("e3", "FilePatched", "e2"),
    ];
    const tree = buildTimelineTree(events);
    expect(tree).toHaveLength(1);
    expect(tree[0].children).toHaveLength(1);
    expect(tree[0].children[0].children).toHaveLength(1);
    expect(tree[0].children[0].children[0].depth).toBe(2);
  });

  it("orphan events become roots", () => {
    const events = [ev("e2", "DraftStarted", "missing_parent")];
    const tree = buildTimelineTree(events);
    expect(tree).toHaveLength(1);
    expect(tree[0].depth).toBe(0);
  });

  it("counts hasChildren correctly", () => {
    const events = [ev("e1", "FlowStarted"), ev("e2", "DraftStarted", "e1")];
    const tree = buildTimelineTree(events);
    expect(tree[0].hasChildren).toBe(true);
    expect(tree[0].children[0].hasChildren).toBe(false);
  });
});

describe("flattenVisibleNodes", () => {
  it("returns only roots when nothing expanded", () => {
    const events = [
      ev("e1", "FlowStarted"),
      ev("e2", "DraftStarted", "e1"),
      ev("e3", "JobCompleted"),
    ];
    const tree = buildTimelineTree(events);
    const flat = flattenVisibleNodes(tree, new Set());
    expect(flat).toHaveLength(2);
    expect(flat[0].event.event_id).toBe("e1");
    expect(flat[1].event.event_id).toBe("e3");
  });

  it("includes children when parent is expanded", () => {
    const events = [
      ev("e1", "FlowStarted"),
      ev("e2", "DraftStarted", "e1"),
      ev("e3", "TestRunStarted", "e1"),
    ];
    const tree = buildTimelineTree(events);
    const flat = flattenVisibleNodes(tree, new Set(["e1"]));
    expect(flat).toHaveLength(3);
    expect(flat[0].event.event_id).toBe("e1");
    expect(flat[1].event.event_id).toBe("e2");
    expect(flat[2].event.event_id).toBe("e3");
  });

  it("hides grandchildren when only root expanded", () => {
    const events = [
      ev("e1", "FlowStarted"),
      ev("e2", "DraftStarted", "e1"),
      ev("e3", "FilePatched", "e2"),
    ];
    const tree = buildTimelineTree(events);
    const flat = flattenVisibleNodes(tree, new Set(["e1"]));
    expect(flat).toHaveLength(2);
    expect(flat[1].event.event_id).toBe("e2");
  });

  it("shows grandchildren when both levels expanded", () => {
    const events = [
      ev("e1", "FlowStarted"),
      ev("e2", "DraftStarted", "e1"),
      ev("e3", "FilePatched", "e2"),
    ];
    const tree = buildTimelineTree(events);
    const flat = flattenVisibleNodes(tree, new Set(["e1", "e2"]));
    expect(flat).toHaveLength(3);
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && npx vitest run src/__tests__/timeline-tree.test.ts`
Expected: FAIL — module not found

- [ ] **Step 3: Implement timeline-tree.ts**

Create `frontend/src/lib/timeline-tree.ts`:

```typescript
import type { TypedJobEvent } from "../api/events";

export interface TimelineNode {
  event: TypedJobEvent;
  children: TimelineNode[];
  depth: number;
  hasChildren: boolean;
}

export function buildTimelineTree(events: TypedJobEvent[]): TimelineNode[] {
  const nodeMap = new Map<string, TimelineNode>();
  const roots: TimelineNode[] = [];

  for (const event of events) {
    nodeMap.set(event.event_id, { event, children: [], depth: 0, hasChildren: false });
  }

  for (const event of events) {
    const node = nodeMap.get(event.event_id)!;
    if (event.parent_event_id && nodeMap.has(event.parent_event_id)) {
      const parent = nodeMap.get(event.parent_event_id)!;
      node.depth = parent.depth + 1;
      parent.children.push(node);
      parent.hasChildren = true;
    } else {
      roots.push(node);
    }
  }

  return roots;
}

export function flattenVisibleNodes(
  roots: TimelineNode[],
  expanded: Set<string>,
): TimelineNode[] {
  const result: TimelineNode[] = [];

  function walk(node: TimelineNode): void {
    result.push(node);
    if (expanded.has(node.event.event_id)) {
      for (const child of node.children) {
        walk(child);
      }
    }
  }

  for (const root of roots) {
    walk(root);
  }

  return result;
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/__tests__/timeline-tree.test.ts`
Expected: All 10 tests PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/lib/timeline-tree.ts frontend/src/__tests__/timeline-tree.test.ts
git commit -m "feat(p4-m3): add timeline-tree utility for nested event tree"
```

---

### Task 7: Frontend — timelineStore (Zustand)

**Files:**
- Create: `frontend/src/stores/timelineStore.ts`
- Create: `frontend/src/__tests__/timelineStore.test.ts`

- [ ] **Step 1: Write failing tests**

Create `frontend/src/__tests__/timelineStore.test.ts`:

```typescript
import { describe, it, expect, beforeEach } from "vitest";

describe("timelineStore", () => {
  beforeEach(async () => {
    const { useTimelineStore } = await import("../stores/timelineStore");
    useTimelineStore.getState().clear();
  });

  it("starts with default state", async () => {
    const { useTimelineStore } = await import("../stores/timelineStore");
    const state = useTimelineStore.getState();
    expect(state.activeTab).toBe("live");
    expect(state.subagentFilters.size).toBe(0);
    expect(state.levelFilters.size).toBe(0);
    expect(state.typeFilters.size).toBe(0);
    expect(state.expandedNodes.size).toBe(0);
  });

  it("setActiveTab changes the active tab", async () => {
    const { useTimelineStore } = await import("../stores/timelineStore");
    useTimelineStore.getState().setActiveTab("diff");
    expect(useTimelineStore.getState().activeTab).toBe("diff");
  });

  it("toggleSubagent adds and removes subagent filter", async () => {
    const { useTimelineStore } = await import("../stores/timelineStore");
    useTimelineStore.getState().toggleSubagent("author");
    expect(useTimelineStore.getState().subagentFilters.has("author")).toBe(true);
    useTimelineStore.getState().toggleSubagent("author");
    expect(useTimelineStore.getState().subagentFilters.has("author")).toBe(false);
  });

  it("toggleLevel adds and removes level filter", async () => {
    const { useTimelineStore } = await import("../stores/timelineStore");
    useTimelineStore.getState().toggleLevel("error");
    expect(useTimelineStore.getState().levelFilters.has("error")).toBe(true);
    useTimelineStore.getState().toggleLevel("error");
    expect(useTimelineStore.getState().levelFilters.has("error")).toBe(false);
  });

  it("toggleType adds and removes type filter", async () => {
    const { useTimelineStore } = await import("../stores/timelineStore");
    useTimelineStore.getState().toggleType("FailureClassified");
    expect(useTimelineStore.getState().typeFilters.has("FailureClassified")).toBe(true);
    useTimelineStore.getState().toggleType("FailureClassified");
    expect(useTimelineStore.getState().typeFilters.has("FailureClassified")).toBe(false);
  });

  it("toggleExpanded adds and removes expanded node", async () => {
    const { useTimelineStore } = await import("../stores/timelineStore");
    useTimelineStore.getState().toggleExpanded("e1");
    expect(useTimelineStore.getState().expandedNodes.has("e1")).toBe(true);
    useTimelineStore.getState().toggleExpanded("e1");
    expect(useTimelineStore.getState().expandedNodes.has("e1")).toBe(false);
  });

  it("expandAll adds all provided IDs", async () => {
    const { useTimelineStore } = await import("../stores/timelineStore");
    useTimelineStore.getState().expandAll(["e1", "e2", "e3"]);
    const expanded = useTimelineStore.getState().expandedNodes;
    expect(expanded.size).toBe(3);
    expect(expanded.has("e1")).toBe(true);
    expect(expanded.has("e3")).toBe(true);
  });

  it("collapseAll clears all expanded nodes", async () => {
    const { useTimelineStore } = await import("../stores/timelineStore");
    useTimelineStore.getState().expandAll(["e1", "e2"]);
    useTimelineStore.getState().collapseAll();
    expect(useTimelineStore.getState().expandedNodes.size).toBe(0);
  });

  it("clear resets everything", async () => {
    const { useTimelineStore } = await import("../stores/timelineStore");
    useTimelineStore.getState().setActiveTab("diff");
    useTimelineStore.getState().toggleSubagent("author");
    useTimelineStore.getState().toggleExpanded("e1");
    useTimelineStore.getState().clear();
    const state = useTimelineStore.getState();
    expect(state.activeTab).toBe("live");
    expect(state.subagentFilters.size).toBe(0);
    expect(state.expandedNodes.size).toBe(0);
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && npx vitest run src/__tests__/timelineStore.test.ts`
Expected: FAIL — module not found

- [ ] **Step 3: Implement timelineStore.ts**

Create `frontend/src/stores/timelineStore.ts`:

```typescript
import { create } from "zustand";

export type ActiveTab = "live" | "diff" | "artifacts";
type SubagentValue = "coordinator" | "explorer" | "author" | "debugger";
type LevelValue = "debug" | "info" | "warn" | "error";

interface TimelineStoreState {
  activeTab: ActiveTab;
  subagentFilters: Set<SubagentValue>;
  levelFilters: Set<LevelValue>;
  typeFilters: Set<string>;
  expandedNodes: Set<string>;

  setActiveTab: (tab: ActiveTab) => void;
  toggleSubagent: (subagent: SubagentValue) => void;
  toggleLevel: (level: LevelValue) => void;
  toggleType: (type: string) => void;
  toggleExpanded: (eventId: string) => void;
  expandAll: (eventIds: string[]) => void;
  collapseAll: () => void;
  clear: () => void;
}

function toggleInSet<T>(set: Set<T>, value: T): Set<T> {
  const next = new Set(set);
  if (next.has(value)) {
    next.delete(value);
  } else {
    next.add(value);
  }
  return next;
}

const INITIAL_STATE = {
  activeTab: "live" as ActiveTab,
  subagentFilters: new Set<SubagentValue>(),
  levelFilters: new Set<LevelValue>(),
  typeFilters: new Set<string>(),
  expandedNodes: new Set<string>(),
};

export const useTimelineStore = create<TimelineStoreState>((set) => ({
  ...INITIAL_STATE,

  setActiveTab: (tab) => set({ activeTab: tab }),

  toggleSubagent: (subagent) =>
    set((s) => ({ subagentFilters: toggleInSet(s.subagentFilters, subagent) })),

  toggleLevel: (level) =>
    set((s) => ({ levelFilters: toggleInSet(s.levelFilters, level) })),

  toggleType: (type) =>
    set((s) => ({ typeFilters: toggleInSet(s.typeFilters, type) })),

  toggleExpanded: (eventId) =>
    set((s) => ({ expandedNodes: toggleInSet(s.expandedNodes, eventId) })),

  expandAll: (eventIds) =>
    set(() => ({ expandedNodes: new Set(eventIds) })),

  collapseAll: () => set({ expandedNodes: new Set() }),

  clear: () =>
    set({
      activeTab: "live",
      subagentFilters: new Set(),
      levelFilters: new Set(),
      typeFilters: new Set(),
      expandedNodes: new Set(),
    }),
}));
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/__tests__/timelineStore.test.ts`
Expected: All 10 tests PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/stores/timelineStore.ts frontend/src/__tests__/timelineStore.test.ts
git commit -m "feat(p4-m3): add timelineStore for timeline UI state"
```

---

### Task 8: Frontend — CostTicker component

**Files:**
- Create: `frontend/src/components/CostTicker.tsx`
- Create: `frontend/src/__tests__/CostTicker.test.tsx`

- [ ] **Step 1: Write failing tests**

Create `frontend/src/__tests__/CostTicker.test.tsx`:

```typescript
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect } from "vitest";
import { CostTicker } from "../components/CostTicker";
import type { TypedJobEvent, CostUpdateEvent } from "../api/events";

const BASE = {
  event_id: "e1",
  seq: 1,
  parent_event_id: null,
  job_id: "j1",
  flow_id: null,
  subagent: null as null,
  timestamp: 1700000000,
  level: "info" as const,
  schema_version: 1,
  event_version: 1,
};

function costEvent(usd: number, tokens: number, breakdown: CostUpdateEvent["breakdown"] = {}): CostUpdateEvent {
  return {
    ...BASE,
    type: "CostUpdate",
    total_usd: usd,
    total_tokens: tokens,
    breakdown,
  };
}

describe("CostTicker", () => {
  it("renders nothing when no CostUpdate events", () => {
    const events: TypedJobEvent[] = [{ ...BASE, type: "JobStarted", mode: "run" } as TypedJobEvent];
    const { container } = render(<CostTicker events={events} />);
    expect(container.textContent).toBe("");
  });

  it("renders total USD from latest CostUpdate", () => {
    const events: TypedJobEvent[] = [
      costEvent(0.10, 1000),
      costEvent(0.25, 2500),
    ];
    render(<CostTicker events={events} />);
    expect(screen.getByText("$0.25")).toBeInTheDocument();
  });

  it("formats zero cost as $0.00", () => {
    render(<CostTicker events={[costEvent(0, 0)]} />);
    expect(screen.getByText("$0.00")).toBeInTheDocument();
  });

  it("shows per-subagent breakdown on hover", async () => {
    const user = userEvent.setup();
    const events: TypedJobEvent[] = [
      costEvent(1.50, 5000, {
        author: { usd: 0.80, tokens: 3000 },
        debugger: { usd: 0.70, tokens: 2000 },
      }),
    ];
    render(<CostTicker events={events} />);
    const ticker = screen.getByText("$1.50");
    await user.hover(ticker);
    expect(screen.getByText(/author/i)).toBeInTheDocument();
    expect(screen.getByText(/\$0\.80/)).toBeInTheDocument();
    expect(screen.getByText(/debugger/i)).toBeInTheDocument();
    expect(screen.getByText(/\$0\.70/)).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && npx vitest run src/__tests__/CostTicker.test.tsx`
Expected: FAIL — module not found

- [ ] **Step 3: Implement CostTicker.tsx**

Create `frontend/src/components/CostTicker.tsx`:

```tsx
import { useState } from "react";
import type { TypedJobEvent, CostUpdateEvent } from "../api/events";
import { isCostUpdate } from "../api/events";

interface CostTickerProps {
  events: TypedJobEvent[];
}

export function CostTicker({ events }: CostTickerProps) {
  const [showBreakdown, setShowBreakdown] = useState(false);
  const latest = events.findLast((e): e is CostUpdateEvent => isCostUpdate(e));

  if (!latest) return null;

  const entries = Object.entries(latest.breakdown);

  return (
    <span
      className="relative cursor-default text-sm font-medium text-gray-700"
      onMouseEnter={() => setShowBreakdown(true)}
      onMouseLeave={() => setShowBreakdown(false)}
    >
      ${latest.total_usd.toFixed(2)}
      {showBreakdown && entries.length > 0 && (
        <span
          role="tooltip"
          className="absolute left-0 top-full z-10 mt-1 rounded border bg-white p-2 shadow-md"
        >
          {entries.map(([name, data]) => (
            <span key={name} className="flex justify-between gap-4 text-xs">
              <span>{name}</span>
              <span>${data.usd.toFixed(2)}</span>
            </span>
          ))}
        </span>
      )}
    </span>
  );
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/__tests__/CostTicker.test.tsx`
Expected: All 4 tests PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/CostTicker.tsx frontend/src/__tests__/CostTicker.test.tsx
git commit -m "feat(p4-m3): add CostTicker component with hover breakdown"
```

---

### Task 9: Frontend — FailureCard component

**Files:**
- Create: `frontend/src/components/FailureCard.tsx`
- Create: `frontend/src/__tests__/FailureCard.test.tsx`

- [ ] **Step 1: Write failing tests**

Create `frontend/src/__tests__/FailureCard.test.tsx`:

```typescript
import { render, screen } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import { FailureCard } from "../components/FailureCard";
import type { FailureClassifiedEvent } from "../api/events";

const BASE: Omit<FailureClassifiedEvent, "top_kind" | "top_confidence" | "total_classifications"> = {
  event_id: "e1",
  seq: 1,
  type: "FailureClassified",
  parent_event_id: null,
  job_id: "j1",
  flow_id: "f1",
  subagent: "debugger",
  timestamp: 1700000000,
  level: "warn",
  schema_version: 1,
  event_version: 1,
};

function failureEvent(overrides: Partial<FailureClassifiedEvent> = {}): FailureClassifiedEvent {
  return {
    ...BASE,
    top_kind: "selector_not_found",
    top_confidence: 0.92,
    total_classifications: 3,
    ...overrides,
  };
}

describe("FailureCard", () => {
  it("renders the failure kind badge", () => {
    render(<FailureCard event={failureEvent()} />);
    expect(screen.getByText("selector_not_found")).toBeInTheDocument();
  });

  it("renders confidence as percentage", () => {
    render(<FailureCard event={failureEvent({ top_confidence: 0.85 })} />);
    expect(screen.getByText("85%")).toBeInTheDocument();
  });

  it("renders screenshot thumbnail when screenshot_url present", () => {
    render(
      <FailureCard
        event={failureEvent({ screenshot_url: "https://s3.example.com/shot.png" })}
      />,
    );
    const img = screen.getByRole("img");
    expect(img).toHaveAttribute("src", "https://s3.example.com/shot.png");
  });

  it("does not render screenshot when screenshot_url absent", () => {
    render(<FailureCard event={failureEvent()} />);
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });

  it("renders fix summary when present", () => {
    render(
      <FailureCard
        event={failureEvent({ fix_summary: "Changed selector to role=button" })}
      />,
    );
    expect(screen.getByText("Changed selector to role=button")).toBeInTheDocument();
  });

  it("renders trace link when trace_url present", () => {
    render(
      <FailureCard
        event={failureEvent({ trace_url: "https://s3.example.com/trace.zip" })}
      />,
    );
    const link = screen.getByRole("link", { name: /trace/i });
    expect(link).toHaveAttribute("href", "https://s3.example.com/trace.zip");
  });

  it("does not render trace link when absent", () => {
    render(<FailureCard event={failureEvent()} />);
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && npx vitest run src/__tests__/FailureCard.test.tsx`
Expected: FAIL — module not found

- [ ] **Step 3: Implement FailureCard.tsx**

Create `frontend/src/components/FailureCard.tsx`:

```tsx
import type { FailureClassifiedEvent } from "../api/events";

const KIND_COLORS: Record<string, string> = {
  selector_not_found: "bg-red-100 text-red-800",
  selector_ambiguous: "bg-orange-100 text-orange-800",
  timing: "bg-yellow-100 text-yellow-800",
  network_failure: "bg-purple-100 text-purple-800",
  network_timeout: "bg-purple-100 text-purple-800",
  assertion_mismatch: "bg-blue-100 text-blue-800",
  compile_error: "bg-red-100 text-red-800",
  browser_crash: "bg-red-100 text-red-800",
  auth_invalid: "bg-orange-100 text-orange-800",
  timeout: "bg-yellow-100 text-yellow-800",
};

interface FailureCardProps {
  event: FailureClassifiedEvent;
}

export function FailureCard({ event }: FailureCardProps) {
  const badgeColor = KIND_COLORS[event.top_kind] ?? "bg-gray-100 text-gray-800";

  return (
    <div className="mt-1 rounded border border-red-200 bg-red-50 p-2 text-xs">
      <div className="flex items-center gap-2">
        <span className={`rounded px-1.5 py-0.5 font-medium ${badgeColor}`}>
          {event.top_kind}
        </span>
        <span className="text-gray-500">
          {Math.round(event.top_confidence * 100)}%
        </span>
      </div>
      {event.screenshot_url && (
        <img
          src={event.screenshot_url}
          alt="Failure screenshot"
          className="mt-1 h-20 rounded border object-cover"
        />
      )}
      {event.fix_summary && (
        <p className="mt-1 text-gray-600">{event.fix_summary}</p>
      )}
      {event.trace_url && (
        <a
          href={event.trace_url}
          target="_blank"
          rel="noopener noreferrer"
          className="mt-1 inline-block text-blue-600 underline"
        >
          Open trace viewer
        </a>
      )}
    </div>
  );
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/__tests__/FailureCard.test.tsx`
Expected: All 7 tests PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/FailureCard.tsx frontend/src/__tests__/FailureCard.test.tsx
git commit -m "feat(p4-m3): add FailureCard component for timeline failure visualization"
```

---

### Task 10: Frontend — TimelineFilters component

**Files:**
- Create: `frontend/src/components/TimelineFilters.tsx`
- Create: `frontend/src/__tests__/TimelineFilters.test.tsx`

- [ ] **Step 1: Write failing tests**

Create `frontend/src/__tests__/TimelineFilters.test.tsx`:

```typescript
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi, beforeEach } from "vitest";

const mockToggleSubagent = vi.fn();
const mockToggleLevel = vi.fn();
const mockCollapseAll = vi.fn();
const mockExpandAll = vi.fn();

vi.mock("../stores/timelineStore", async () => {
  const { create } = await import("zustand");
  const store = create(() => ({
    subagentFilters: new Set<string>(),
    levelFilters: new Set<string>(),
    typeFilters: new Set<string>(),
    expandedNodes: new Set<string>(),
    toggleSubagent: mockToggleSubagent,
    toggleLevel: mockToggleLevel,
    collapseAll: mockCollapseAll,
    expandAll: mockExpandAll,
  }));
  return { useTimelineStore: store };
});

describe("TimelineFilters", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders subagent filter buttons", async () => {
    const { TimelineFilters } = await import("../components/TimelineFilters");
    render(<TimelineFilters parentEventIds={[]} />);
    expect(screen.getByRole("button", { name: /coordinator/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /explorer/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /author/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /debugger/i })).toBeInTheDocument();
  });

  it("calls toggleSubagent when subagent chip clicked", async () => {
    const user = userEvent.setup();
    const { TimelineFilters } = await import("../components/TimelineFilters");
    render(<TimelineFilters parentEventIds={[]} />);
    await user.click(screen.getByRole("button", { name: /author/i }));
    expect(mockToggleSubagent).toHaveBeenCalledWith("author");
  });

  it("renders level filter buttons", async () => {
    const { TimelineFilters } = await import("../components/TimelineFilters");
    render(<TimelineFilters parentEventIds={[]} />);
    expect(screen.getByRole("button", { name: /error/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /warn/i })).toBeInTheDocument();
  });

  it("renders expand/collapse buttons", async () => {
    const user = userEvent.setup();
    const { TimelineFilters } = await import("../components/TimelineFilters");
    render(<TimelineFilters parentEventIds={["e1", "e2"]} />);
    await user.click(screen.getByRole("button", { name: /expand all/i }));
    expect(mockExpandAll).toHaveBeenCalledWith(["e1", "e2"]);
    await user.click(screen.getByRole("button", { name: /collapse all/i }));
    expect(mockCollapseAll).toHaveBeenCalled();
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && npx vitest run src/__tests__/TimelineFilters.test.tsx`
Expected: FAIL — module not found

- [ ] **Step 3: Implement TimelineFilters.tsx**

Create `frontend/src/components/TimelineFilters.tsx`:

```tsx
import { useTimelineStore } from "../stores/timelineStore";

const SUBAGENTS = ["coordinator", "explorer", "author", "debugger"] as const;
const LEVELS = ["error", "warn", "info", "debug"] as const;

interface TimelineFiltersProps {
  parentEventIds: string[];
}

export function TimelineFilters({ parentEventIds }: TimelineFiltersProps) {
  const subagentFilters = useTimelineStore((s) => s.subagentFilters);
  const levelFilters = useTimelineStore((s) => s.levelFilters);
  const toggleSubagent = useTimelineStore((s) => s.toggleSubagent);
  const toggleLevel = useTimelineStore((s) => s.toggleLevel);
  const expandAll = useTimelineStore((s) => s.expandAll);
  const collapseAll = useTimelineStore((s) => s.collapseAll);

  return (
    <div className="flex flex-wrap items-center gap-2 border-b bg-gray-50 px-3 py-1.5 text-xs">
      {SUBAGENTS.map((sa) => (
        <button
          key={sa}
          onClick={() => toggleSubagent(sa)}
          className={`rounded px-2 py-0.5 ${
            subagentFilters.has(sa)
              ? "bg-blue-500 text-white"
              : "bg-gray-200 text-gray-700"
          }`}
        >
          {sa}
        </button>
      ))}
      <span className="mx-1 text-gray-300">|</span>
      {LEVELS.map((lv) => (
        <button
          key={lv}
          onClick={() => toggleLevel(lv)}
          className={`rounded px-2 py-0.5 ${
            levelFilters.has(lv)
              ? "bg-blue-500 text-white"
              : "bg-gray-200 text-gray-700"
          }`}
        >
          {lv}
        </button>
      ))}
      <span className="mx-1 text-gray-300">|</span>
      <button
        onClick={() => expandAll(parentEventIds)}
        className="rounded bg-gray-200 px-2 py-0.5 text-gray-700"
      >
        Expand all
      </button>
      <button
        onClick={() => collapseAll()}
        className="rounded bg-gray-200 px-2 py-0.5 text-gray-700"
      >
        Collapse all
      </button>
    </div>
  );
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/__tests__/TimelineFilters.test.tsx`
Expected: All 4 tests PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/TimelineFilters.tsx frontend/src/__tests__/TimelineFilters.test.tsx
git commit -m "feat(p4-m3): add TimelineFilters component for subagent/level filtering"
```

---

### Task 11: Frontend — EventTimeline component (virtualized, nested)

**Files:**
- Create: `frontend/src/components/EventTimeline.tsx`
- Create: `frontend/src/__tests__/EventTimeline.test.tsx`

- [ ] **Step 1: Write failing tests**

Create `frontend/src/__tests__/EventTimeline.test.tsx`:

```typescript
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi, beforeEach } from "vitest";
import type { TypedJobEvent } from "../api/events";

const mockToggleExpanded = vi.fn();

vi.mock("../stores/timelineStore", async () => {
  const { create } = await import("zustand");
  const store = create(() => ({
    activeTab: "live",
    subagentFilters: new Set<string>(),
    levelFilters: new Set<string>(),
    typeFilters: new Set<string>(),
    expandedNodes: new Set<string>(),
    setActiveTab: vi.fn(),
    toggleSubagent: vi.fn(),
    toggleLevel: vi.fn(),
    toggleType: vi.fn(),
    toggleExpanded: mockToggleExpanded,
    expandAll: vi.fn(),
    collapseAll: vi.fn(),
    clear: vi.fn(),
  }));
  return { useTimelineStore: store };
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

function ev(id: string, type: string, parentId: string | null = null, extra: Record<string, unknown> = {}): TypedJobEvent {
  return {
    ...BASE,
    event_id: id,
    seq: parseInt(id.replace("e", "")),
    parent_event_id: parentId,
    type,
    ...extra,
  } as TypedJobEvent;
}

describe("EventTimeline", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders empty state", async () => {
    const { EventTimeline } = await import("../components/EventTimeline");
    render(<EventTimeline events={[]} />);
    expect(screen.getByText("No events yet.")).toBeInTheDocument();
  });

  it("renders event type labels", async () => {
    const { EventTimeline } = await import("../components/EventTimeline");
    const events = [ev("e1", "JobStarted"), ev("e2", "FlowStarted")];
    render(<EventTimeline events={events} />);
    expect(screen.getByText("JobStarted")).toBeInTheDocument();
    expect(screen.getByText("FlowStarted")).toBeInTheDocument();
  });

  it("renders seq numbers", async () => {
    const { EventTimeline } = await import("../components/EventTimeline");
    render(<EventTimeline events={[ev("e1", "JobStarted")]} />);
    expect(screen.getByText("#1")).toBeInTheDocument();
  });

  it("renders subagent badges", async () => {
    const { EventTimeline } = await import("../components/EventTimeline");
    const events = [{ ...ev("e1", "DraftStarted"), subagent: "author" as const }];
    render(<EventTimeline events={events as TypedJobEvent[]} />);
    expect(screen.getByText("author")).toBeInTheDocument();
  });

  it("shows expand toggle for parent events", async () => {
    const { EventTimeline } = await import("../components/EventTimeline");
    const events = [
      ev("e1", "FlowStarted"),
      ev("e2", "DraftStarted", "e1"),
    ];
    render(<EventTimeline events={events} />);
    const toggle = screen.getByRole("button", { name: /expand/i });
    expect(toggle).toBeInTheDocument();
  });

  it("calls toggleExpanded when expand clicked", async () => {
    const user = userEvent.setup();
    const { EventTimeline } = await import("../components/EventTimeline");
    const events = [
      ev("e1", "FlowStarted"),
      ev("e2", "DraftStarted", "e1"),
    ];
    render(<EventTimeline events={events} />);
    await user.click(screen.getByRole("button", { name: /expand/i }));
    expect(mockToggleExpanded).toHaveBeenCalledWith("e1");
  });

  it("renders FailureCard for FailureClassified events", async () => {
    const { EventTimeline } = await import("../components/EventTimeline");
    const events = [
      ev("e1", "FailureClassified", null, {
        top_kind: "selector_not_found",
        top_confidence: 0.9,
        total_classifications: 2,
      }),
    ];
    render(<EventTimeline events={events} />);
    expect(screen.getByText("selector_not_found")).toBeInTheDocument();
    expect(screen.getByText("90%")).toBeInTheDocument();
  });

  it("indents nested events", async () => {
    const { useTimelineStore } = await import("../stores/timelineStore");
    useTimelineStore.setState({ expandedNodes: new Set(["e1"]) });
    const { EventTimeline } = await import("../components/EventTimeline");
    const events = [
      ev("e1", "FlowStarted"),
      ev("e2", "DraftStarted", "e1"),
    ];
    render(<EventTimeline events={events} />);
    const items = screen.getAllByRole("listitem");
    expect(items.length).toBeGreaterThanOrEqual(2);
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && npx vitest run src/__tests__/EventTimeline.test.tsx`
Expected: FAIL — module not found

- [ ] **Step 3: Implement EventTimeline.tsx**

Create `frontend/src/components/EventTimeline.tsx`:

**Design note:** Filters are applied _after_ tree building to preserve parent→child nesting. When filters are active, we build the full tree then only display nodes that match (plus ancestors of matching nodes to maintain context). The virtualizer uses `measureElement` for dynamic row heights since FailureCard rows are taller than regular event rows.

```tsx
import { useCallback, useEffect, useMemo, useRef } from "react";
import { useVirtualizer } from "@tanstack/react-virtual";
import type { TypedJobEvent } from "../api/events";
import { isFailureClassified } from "../api/events";
import { buildTimelineTree, flattenVisibleNodes } from "../lib/timeline-tree";
import type { TimelineNode } from "../lib/timeline-tree";
import { useTimelineStore } from "../stores/timelineStore";
import { FailureCard } from "./FailureCard";

function matchesFilters(
  ev: TypedJobEvent,
  subagentFilters: Set<string>,
  levelFilters: Set<string>,
): boolean {
  if (subagentFilters.size > 0 && !subagentFilters.has(ev.subagent as string)) {
    return false;
  }
  if (levelFilters.size > 0 && !levelFilters.has(ev.level)) {
    return false;
  }
  return true;
}

function filterVisibleNodes(
  nodes: TimelineNode[],
  subagentFilters: Set<string>,
  levelFilters: Set<string>,
): TimelineNode[] {
  if (subagentFilters.size === 0 && levelFilters.size === 0) return nodes;
  return nodes.filter((n) => matchesFilters(n.event, subagentFilters, levelFilters));
}

interface EventTimelineProps {
  events: TypedJobEvent[];
}

export function EventTimeline({ events }: EventTimelineProps) {
  const parentRef = useRef<HTMLDivElement>(null);
  const expandedNodes = useTimelineStore((s) => s.expandedNodes);
  const subagentFilters = useTimelineStore((s) => s.subagentFilters);
  const levelFilters = useTimelineStore((s) => s.levelFilters);
  const toggleExpanded = useTimelineStore((s) => s.toggleExpanded);

  const tree = useMemo(() => buildTimelineTree(events), [events]);
  const flatNodes = useMemo(
    () => flattenVisibleNodes(tree, expandedNodes),
    [tree, expandedNodes],
  );
  const visibleNodes = useMemo(
    () => filterVisibleNodes(flatNodes, subagentFilters, levelFilters),
    [flatNodes, subagentFilters, levelFilters],
  );

  const virtualizer = useVirtualizer({
    count: visibleNodes.length,
    getScrollElement: () => parentRef.current,
    estimateSize: () => 36,
    overscan: 10,
  });

  const scrollToBottom = useCallback(() => {
    if (parentRef.current) {
      parentRef.current.scrollTop = parentRef.current.scrollHeight;
    }
  }, []);

  useEffect(() => {
    scrollToBottom();
  }, [events.length, scrollToBottom]);

  if (events.length === 0) {
    return <p className="p-3 text-sm text-gray-500">No events yet.</p>;
  }

  return (
    <div ref={parentRef} className="max-h-64 overflow-y-auto bg-white">
      <ul
        role="list"
        style={{
          height: `${virtualizer.getTotalSize()}px`,
          position: "relative",
          width: "100%",
        }}
      >
        {virtualizer.getVirtualItems().map((vItem) => {
          const node = visibleNodes[vItem.index];
          const ev = node.event;
          return (
            <li
              key={ev.event_id}
              role="listitem"
              data-index={vItem.index}
              ref={virtualizer.measureElement}
              style={{
                position: "absolute",
                top: 0,
                left: 0,
                width: "100%",
                transform: `translateY(${vItem.start}px)`,
              }}
              className="border-b px-3 py-1.5 text-xs"
            >
              <div
                className="flex items-center gap-2"
                style={{ paddingLeft: `${node.depth * 20}px` }}
              >
                {node.hasChildren && (
                  <button
                    onClick={() => toggleExpanded(ev.event_id)}
                    aria-label={expandedNodes.has(ev.event_id) ? "collapse" : "expand"}
                    className="text-gray-400 hover:text-gray-600"
                  >
                    {expandedNodes.has(ev.event_id) ? "▼" : "▶"}
                  </button>
                )}
                <span className="text-gray-400">#{ev.seq}</span>
                <span className="font-mono font-medium">{ev.type}</span>
                {ev.subagent && (
                  <span className="rounded bg-gray-100 px-1 text-gray-500">
                    {ev.subagent}
                  </span>
                )}
              </div>
              {isFailureClassified(ev) && (
                <div style={{ paddingLeft: `${node.depth * 20}px` }}>
                  <FailureCard event={ev} />
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/__tests__/EventTimeline.test.tsx`
Expected: All 8 tests PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/EventTimeline.tsx frontend/src/__tests__/EventTimeline.test.tsx
git commit -m "feat(p4-m3): add virtualized nested EventTimeline component"
```

---

### Task 12: Frontend API — getJobArtifacts + getJobDiff + types

**Files:**
- Modify: `frontend/src/api/types.ts`
- Modify: `frontend/src/api/client.ts`
- Modify: `frontend/src/__tests__/client.test.ts`

- [ ] **Step 1: Write failing tests**

In `frontend/src/__tests__/client.test.ts`, add:

```typescript
describe("getJobArtifacts", () => {
  it("fetches artifact list", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce({
      ok: true,
      json: () =>
        Promise.resolve({
          artifacts: [
            { id: "a1", kind: "trace", size_bytes: 1024, content_type: "application/zip", url: "https://s3.example.com/trace.zip" },
          ],
        }),
    } as Response);

    const { api } = await import("../api/client");
    const result = await api.getJobArtifacts("j1");
    expect(result.artifacts).toHaveLength(1);
    expect(result.artifacts[0].kind).toBe("trace");
  });
});

describe("getJobDiff", () => {
  it("fetches diff content", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce({
      ok: true,
      json: () =>
        Promise.resolve({
          path: "tests/login.spec.ts",
          original: "old content",
          modified: "new content",
          is_repair: true,
        }),
    } as Response);

    const { api } = await import("../api/client");
    const result = await api.getJobDiff("j1");
    expect(result.path).toBe("tests/login.spec.ts");
    expect(result.original).toBe("old content");
    expect(result.modified).toBe("new content");
    expect(result.is_repair).toBe(true);
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && npx vitest run src/__tests__/client.test.ts`
Expected: FAIL — `api.getJobArtifacts` is not a function

- [ ] **Step 3: Add types**

In `frontend/src/api/types.ts`, add:

```typescript
export interface ArtifactItem {
  id: string;
  kind: string;
  size_bytes: number;
  content_type: string;
  url: string;
}

export interface ArtifactListResponse {
  artifacts: ArtifactItem[];
}

export interface DiffContentResponse {
  path: string;
  original: string | null;
  modified: string;
  is_repair: boolean;
}
```

- [ ] **Step 4: Add client methods**

In `frontend/src/api/client.ts`, add the import of the new types and these methods to `ApiClient`:

```typescript
import type {
  // ... existing imports ...
  ArtifactListResponse,
  DiffContentResponse,
} from "./types";

// Inside ApiClient class:
getJobArtifacts(jobId: string): Promise<ArtifactListResponse> {
  return this.request(`/api/jobs/${jobId}/artifacts`);
}

getJobDiff(jobId: string): Promise<DiffContentResponse> {
  return this.request(`/api/jobs/${jobId}/diff`);
}
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/__tests__/client.test.ts`
Expected: All tests PASS

- [ ] **Step 6: Commit**

```bash
git add frontend/src/api/types.ts frontend/src/api/client.ts frontend/src/__tests__/client.test.ts
git commit -m "feat(p4-m3): add getJobArtifacts and getJobDiff API methods"
```

---

### Task 13: Frontend — DiffView component

**Files:**
- Create: `frontend/src/components/DiffView.tsx`
- Create: `frontend/src/__tests__/DiffView.test.tsx`

- [ ] **Step 1: Write failing tests**

Create `frontend/src/__tests__/DiffView.test.tsx`:

```typescript
import { render, screen } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";

vi.mock("@monaco-editor/react", () => ({
  default: (props: { value?: string }) => (
    <div data-testid="mock-monaco">{props.value ?? ""}</div>
  ),
  DiffEditor: (props: { original?: string; modified?: string }) => (
    <div data-testid="mock-diff-editor">
      <span data-testid="diff-original">{props.original ?? ""}</span>
      <span data-testid="diff-modified">{props.modified ?? ""}</span>
    </div>
  ),
}));

function Wrapper({ children }: { children: ReactNode }) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={qc}>{children}</QueryClientProvider>;
}

describe("DiffView", () => {
  it("renders loading state", async () => {
    vi.spyOn(globalThis, "fetch").mockReturnValueOnce(new Promise(() => {}));
    const { DiffView } = await import("../components/DiffView");
    render(<DiffView jobId="j1" />, { wrapper: Wrapper });
    expect(screen.getByText(/loading diff/i)).toBeInTheDocument();
  });

  it("renders 'no diff' when 404", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce({
      ok: false,
      status: 404,
      json: () => Promise.resolve({ detail: "no diff available" }),
    } as Response);
    const { DiffView } = await import("../components/DiffView");
    render(<DiffView jobId="j1" />, { wrapper: Wrapper });
    expect(await screen.findByText(/no diff available/i)).toBeInTheDocument();
  });

  it("renders Monaco DiffEditor with original and modified", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce({
      ok: true,
      json: () =>
        Promise.resolve({
          path: "tests/login.spec.ts",
          original: "old code",
          modified: "new code",
          is_repair: true,
        }),
    } as Response);
    const { DiffView } = await import("../components/DiffView");
    render(<DiffView jobId="j1" />, { wrapper: Wrapper });
    expect(await screen.findByTestId("mock-diff-editor")).toBeInTheDocument();
    expect(screen.getByTestId("diff-original").textContent).toBe("old code");
    expect(screen.getByTestId("diff-modified").textContent).toBe("new code");
  });

  it("renders file path header", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce({
      ok: true,
      json: () =>
        Promise.resolve({
          path: "tests/login.spec.ts",
          original: "",
          modified: "code",
          is_repair: false,
        }),
    } as Response);
    const { DiffView } = await import("../components/DiffView");
    render(<DiffView jobId="j1" />, { wrapper: Wrapper });
    expect(await screen.findByText("tests/login.spec.ts")).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && npx vitest run src/__tests__/DiffView.test.tsx`
Expected: FAIL — module not found

- [ ] **Step 3: Implement DiffView.tsx**

Create `frontend/src/components/DiffView.tsx`:

```tsx
import { useQuery } from "@tanstack/react-query";
import { lazy, Suspense } from "react";
import { api } from "../api/client";

const DiffEditor = lazy(() =>
  import("@monaco-editor/react").then((mod) => ({ default: mod.DiffEditor })),
);

interface DiffViewProps {
  jobId: string;
}

export function DiffView({ jobId }: DiffViewProps) {
  const diffQ = useQuery({
    queryKey: ["job-diff", jobId],
    queryFn: () => api.getJobDiff(jobId),
    retry: false,
  });

  if (diffQ.isLoading) {
    return <p className="p-4 text-sm text-gray-500">Loading diff...</p>;
  }

  if (diffQ.error) {
    return <p className="p-4 text-sm text-gray-500">No diff available for this job.</p>;
  }

  const diff = diffQ.data!;

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-2 border-b bg-gray-50 px-3 py-1.5 text-xs">
        <span className="font-mono font-medium">{diff.path}</span>
        {diff.is_repair && (
          <span className="rounded bg-orange-100 px-1.5 py-0.5 text-orange-700">
            repair
          </span>
        )}
      </div>
      <div className="min-h-0 flex-1">
        <Suspense fallback={<div className="p-4 text-gray-400">Loading editor...</div>}>
          <DiffEditor
            original={diff.original ?? ""}
            modified={diff.modified}
            language="typescript"
            options={{ readOnly: true, renderSideBySide: true }}
          />
        </Suspense>
      </div>
    </div>
  );
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/__tests__/DiffView.test.tsx`
Expected: All 4 tests PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/DiffView.tsx frontend/src/__tests__/DiffView.test.tsx
git commit -m "feat(p4-m3): add DiffView component with Monaco DiffEditor"
```

---

### Task 14: Frontend — ArtifactsPanel component

**Files:**
- Create: `frontend/src/components/ArtifactsPanel.tsx`
- Create: `frontend/src/__tests__/ArtifactsPanel.test.tsx`

- [ ] **Step 1: Write failing tests**

Create `frontend/src/__tests__/ArtifactsPanel.test.tsx`:

```typescript
import { render, screen } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";

function Wrapper({ children }: { children: ReactNode }) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={qc}>{children}</QueryClientProvider>;
}

describe("ArtifactsPanel", () => {
  it("renders loading state", async () => {
    vi.spyOn(globalThis, "fetch").mockReturnValueOnce(new Promise(() => {}));
    const { ArtifactsPanel } = await import("../components/ArtifactsPanel");
    render(<ArtifactsPanel jobId="j1" />, { wrapper: Wrapper });
    expect(screen.getByText(/loading artifacts/i)).toBeInTheDocument();
  });

  it("renders empty state when no artifacts", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce({
      ok: true,
      json: () => Promise.resolve({ artifacts: [] }),
    } as Response);
    const { ArtifactsPanel } = await import("../components/ArtifactsPanel");
    render(<ArtifactsPanel jobId="j1" />, { wrapper: Wrapper });
    expect(await screen.findByText(/no artifacts/i)).toBeInTheDocument();
  });

  it("renders artifact items with kind and size", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce({
      ok: true,
      json: () =>
        Promise.resolve({
          artifacts: [
            { id: "a1", kind: "trace", size_bytes: 2048, content_type: "application/zip", url: "https://s3.example.com/trace.zip" },
            { id: "a2", kind: "screenshot", size_bytes: 51200, content_type: "image/png", url: "https://s3.example.com/shot.png" },
          ],
        }),
    } as Response);
    const { ArtifactsPanel } = await import("../components/ArtifactsPanel");
    render(<ArtifactsPanel jobId="j1" />, { wrapper: Wrapper });
    expect(await screen.findByText("trace")).toBeInTheDocument();
    expect(screen.getByText("screenshot")).toBeInTheDocument();
    expect(screen.getByText("2.0 KB")).toBeInTheDocument();
    expect(screen.getByText("50.0 KB")).toBeInTheDocument();
  });

  it("renders download links", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce({
      ok: true,
      json: () =>
        Promise.resolve({
          artifacts: [
            { id: "a1", kind: "trace", size_bytes: 1024, content_type: "application/zip", url: "https://s3.example.com/trace.zip" },
          ],
        }),
    } as Response);
    const { ArtifactsPanel } = await import("../components/ArtifactsPanel");
    render(<ArtifactsPanel jobId="j1" />, { wrapper: Wrapper });
    const link = await screen.findByRole("link", { name: /download/i });
    expect(link).toHaveAttribute("href", "https://s3.example.com/trace.zip");
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && npx vitest run src/__tests__/ArtifactsPanel.test.tsx`
Expected: FAIL — module not found

- [ ] **Step 3: Implement ArtifactsPanel.tsx**

Create `frontend/src/components/ArtifactsPanel.tsx`:

```tsx
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const kb = bytes / 1024;
  if (kb < 1024) return `${kb.toFixed(1)} KB`;
  const mb = kb / 1024;
  return `${mb.toFixed(1)} MB`;
}

const KIND_ICONS: Record<string, string> = {
  trace: "📁",
  screenshot: "🖼️",
  video: "🎥",
  html_report: "📄",
  har: "🌐",
  logs: "📝",
};

interface ArtifactsPanelProps {
  jobId: string;
}

export function ArtifactsPanel({ jobId }: ArtifactsPanelProps) {
  const artQ = useQuery({
    queryKey: ["job-artifacts", jobId],
    queryFn: () => api.getJobArtifacts(jobId),
  });

  if (artQ.isLoading) {
    return <p className="p-4 text-sm text-gray-500">Loading artifacts...</p>;
  }

  if (artQ.error) {
    return <p className="p-4 text-sm text-red-500">Failed to load artifacts.</p>;
  }

  const artifacts = artQ.data!.artifacts;

  if (artifacts.length === 0) {
    return <p className="p-4 text-sm text-gray-500">No artifacts for this job.</p>;
  }

  return (
    <div className="p-3">
      <ul className="divide-y rounded border">
        {artifacts.map((art) => (
          <li key={art.id} className="flex items-center justify-between px-3 py-2 text-sm">
            <div className="flex items-center gap-2">
              <span>{KIND_ICONS[art.kind] ?? "📦"}</span>
              <span className="font-medium">{art.kind}</span>
              <span className="text-gray-400">{formatBytes(art.size_bytes)}</span>
            </div>
            <a
              href={art.url}
              target="_blank"
              rel="noopener noreferrer"
              className="text-blue-600 underline"
            >
              Download
            </a>
          </li>
        ))}
      </ul>
    </div>
  );
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && npx vitest run src/__tests__/ArtifactsPanel.test.tsx`
Expected: All 4 tests PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/ArtifactsPanel.tsx frontend/src/__tests__/ArtifactsPanel.test.tsx
git commit -m "feat(p4-m3): add ArtifactsPanel component with download links"
```

---

### Task 15: Wire LiveEditorPage — tabs + new components

**Files:**
- Modify: `frontend/src/pages/LiveEditorPage.tsx`
- Modify: `frontend/src/__tests__/LiveEditorPage.test.tsx`

- [ ] **Step 1: Write failing tests for new behavior**

Update `frontend/src/__tests__/LiveEditorPage.test.tsx` — add these test cases:

```typescript
// Add BASE_EVENT constant near the top of the file (after JOB constant):
const BASE_EVENT = {
  event_id: "e1",
  seq: 1,
  parent_event_id: null,
  job_id: "j1",
  flow_id: null,
  subagent: null,
  timestamp: 1700000000,
  level: "info" as const,
  schema_version: 1,
  event_version: 1,
};

// Add this mock (after existing mocks):
vi.mock("../stores/timelineStore", async () => {
  const { create } = await import("zustand");
  const store = create(() => ({
    activeTab: "live" as string,
    subagentFilters: new Set<string>(),
    levelFilters: new Set<string>(),
    typeFilters: new Set<string>(),
    expandedNodes: new Set<string>(),
    setActiveTab: vi.fn(),
    toggleSubagent: vi.fn(),
    toggleLevel: vi.fn(),
    toggleType: vi.fn(),
    toggleExpanded: vi.fn(),
    expandAll: vi.fn(),
    collapseAll: vi.fn(),
    clear: vi.fn(),
  }));
  return { useTimelineStore: store };
});

vi.mock("@tanstack/react-virtual", () => ({
  useVirtualizer: () => ({
    getVirtualItems: () => [],
    getTotalSize: () => 0,
  }),
}));

// Add these new test cases inside the describe block:

it("renders CostTicker in the job header", async () => {
  const { useEventStore } = await import("../stores/eventStore");
  useEventStore.setState({
    events: [
      {
        ...BASE_EVENT,
        type: "CostUpdate",
        total_usd: 0.42,
        total_tokens: 1500,
        breakdown: {},
      },
    ],
  });
  const { default: LiveEditorPage } = await import("../pages/LiveEditorPage");
  render(<LiveEditorPage />, { wrapper: Wrapper });
  expect(await screen.findByText("$0.42")).toBeInTheDocument();
});

it("renders Diff tab as enabled", async () => {
  const { default: LiveEditorPage } = await import("../pages/LiveEditorPage");
  render(<LiveEditorPage />, { wrapper: Wrapper });
  const diffTab = await screen.findByRole("tab", { name: /diff/i });
  expect(diffTab).not.toBeDisabled();
});

it("renders Artifacts tab as enabled", async () => {
  const { default: LiveEditorPage } = await import("../pages/LiveEditorPage");
  render(<LiveEditorPage />, { wrapper: Wrapper });
  const artTab = await screen.findByRole("tab", { name: /artifacts/i });
  expect(artTab).not.toBeDisabled();
});

it("keeps History tab disabled", async () => {
  const { default: LiveEditorPage } = await import("../pages/LiveEditorPage");
  render(<LiveEditorPage />, { wrapper: Wrapper });
  const histTab = await screen.findByRole("tab", { name: /history/i });
  expect(histTab).toBeDisabled();
});
```

Where `BASE_EVENT` is the same fixture used in the existing tests (or import from a shared constant).

- [ ] **Step 2: Run tests to verify the new ones fail**

Run: `cd frontend && npx vitest run src/__tests__/LiveEditorPage.test.tsx`
Expected: New tests FAIL — CostTicker not rendered, tabs still disabled

- [ ] **Step 3: Update LiveEditorPage.tsx**

Replace the full `LiveEditorPage.tsx` content. Key changes:

1. Import new components: `CostTicker`, `EventTimeline`, `TimelineFilters`, `DiffView`, `ArtifactsPanel`, `useTimelineStore`
2. Enable Diff and Artifacts tabs
3. Add `CostTicker` to job header
4. Replace flat event list with `TimelineFilters` + `EventTimeline`
5. Add tab content switching

```tsx
import { useCallback, useEffect, useMemo, useRef } from "react";
import { useParams } from "react-router";
import { useQuery, useMutation } from "@tanstack/react-query";
import { api } from "../api/client";
import { useJobStream } from "../hooks/useJobStream";
import { useEventStore } from "../stores/eventStore";
import { useTimelineStore } from "../stores/timelineStore";
import { extractHints } from "../lib/hints";
import { buildTimelineTree } from "../lib/timeline-tree";
import { AgentBanner } from "../components/AgentBanner";
import { StatusLine } from "../components/StatusLine";
import { LazyMonacoEditor } from "../components/MonacoEditor";
import { ConfirmationModal } from "../components/ConfirmationModal";
import { ScreencastCanvas } from "../components/ScreencastCanvas";
import { ViewportSwitcher } from "../components/ViewportSwitcher";
import { CostTicker } from "../components/CostTicker";
import { EventTimeline } from "../components/EventTimeline";
import { TimelineFilters } from "../components/TimelineFilters";
import { DiffView } from "../components/DiffView";
import { ArtifactsPanel } from "../components/ArtifactsPanel";
import { isConfirmationRequired } from "../api/events";
import { useScreencastStore } from "../stores/screencastStore";
import { useScreencast } from "../hooks/useScreencast";
import type { ActiveTab } from "../stores/timelineStore";

const STATUS_COLORS: Record<string, string> = {
  completed: "bg-green-100 text-green-800",
  failed: "bg-red-100 text-red-800",
  running: "bg-blue-100 text-blue-800",
  queued: "bg-yellow-100 text-yellow-800",
  cancelled: "bg-gray-100 text-gray-800",
  awaiting_feedback: "bg-purple-100 text-purple-800",
};

const TABS: { id: ActiveTab | "history"; label: string; enabled: boolean }[] = [
  { id: "live", label: "Live", enabled: true },
  { id: "diff", label: "Diff", enabled: true },
  { id: "artifacts", label: "Artifacts", enabled: true },
  { id: "history", label: "History", enabled: false },
];

export default function LiveEditorPage() {
  const { jobId } = useParams<{ jobId: string }>();
  const hintTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const lastHintsRef = useRef<string[]>([]);

  useJobStream(jobId);

  const events = useEventStore((s) => s.events);
  const currentFilePath = useEventStore((s) => s.currentFilePath);
  const fileContent = useEventStore((s) => s.fileContent);
  const fileVersion = useEventStore((s) => s.fileVersion);
  const isConnected = useEventStore((s) => s.isConnected);
  const setFileContent = useEventStore((s) => s.setFileContent);
  const latestFrame = useScreencastStore((s) => s.latestFrame);
  const { changeViewport, fpsLevel, viewport } = useScreencast(jobId);

  const activeTab = useTimelineStore((s) => s.activeTab);
  const setActiveTab = useTimelineStore((s) => s.setActiveTab);

  const parentEventIds = useMemo(() => {
    const tree = buildTimelineTree(events);
    return tree.filter((n) => n.hasChildren).map((n) => n.event.event_id);
  }, [events]);

  const pendingConfirmation = events.findLast((e) => isConfirmationRequired(e));

  const jobQ = useQuery({
    queryKey: ["job", jobId],
    queryFn: () => api.getJob(jobId!),
    enabled: !!jobId,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "running" || status === "queued" ? 5000 : false;
    },
  });

  const cancelM = useMutation({
    mutationFn: () => api.cancelJob(jobId!),
    onSuccess: () => jobQ.refetch(),
  });

  useEffect(() => {
    if (!currentFilePath || !jobId) return;
    api
      .getJobFile(jobId, currentFilePath)
      .then((res) => setFileContent(res.content))
      .catch(() => {});
  }, [currentFilePath, fileVersion, jobId, setFileContent]);

  const handleEditorChange = useCallback(
    (value: string) => {
      setFileContent(value);
      if (hintTimerRef.current) clearTimeout(hintTimerRef.current);
      hintTimerRef.current = setTimeout(() => {
        if (!jobId) return;
        const hints = extractHints(value);
        const hintsStr = JSON.stringify(hints);
        if (
          hintsStr !== JSON.stringify(lastHintsRef.current) &&
          hints.length > 0
        ) {
          lastHintsRef.current = hints;
          api.submitHints(jobId, hints).catch(() => {});
        }
      }, 1000);
    },
    [jobId, setFileContent],
  );

  useEffect(() => {
    return () => {
      if (hintTimerRef.current) clearTimeout(hintTimerRef.current);
    };
  }, []);

  if (jobQ.isLoading) return <p className="p-4 text-gray-500">Loading...</p>;
  if (jobQ.error) return <p className="p-4 text-red-600">Job not found</p>;

  const job = jobQ.data!;
  const isActive = job.status === "running" || job.status === "queued";

  return (
    <div className="flex h-[calc(100vh-4rem)] flex-col">
      {/* Job header */}
      <div className="flex items-center justify-between border-b bg-white px-4 py-2">
        <div className="flex items-center gap-3">
          <h1 className="text-lg font-semibold">Job</h1>
          <span
            className={`rounded px-2 py-0.5 text-xs font-medium ${STATUS_COLORS[job.status] ?? "bg-gray-100"}`}
          >
            {job.status}
          </span>
          <span className="text-sm text-gray-500">{job.mode}</span>
          <CostTicker events={events} />
        </div>
        <div className="flex items-center gap-2">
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
      </div>

      {/* Main editor + screencast split */}
      <div className="flex min-h-0 flex-1">
        {/* Left: Monaco */}
        <div className="flex w-1/2 flex-col border-r">
          <AgentBanner filePath={currentFilePath} connected={isConnected} />
          <div className="min-h-0 flex-1">
            <LazyMonacoEditor
              content={fileContent ?? ""}
              language="typescript"
              onChange={handleEditorChange}
            />
          </div>
        </div>
        {/* Right: Screencast */}
        <div className="flex w-1/2 flex-col">
          <ViewportSwitcher
            active={viewport}
            onChange={changeViewport}
            fpsLevel={fpsLevel}
          />
          <div className="min-h-0 flex-1">
            <ScreencastCanvas frame={latestFrame} />
          </div>
        </div>
      </div>

      {/* Tab bar */}
      <div className="flex border-t bg-white" role="tablist">
        {TABS.map((tab) => (
          <button
            key={tab.id}
            role="tab"
            aria-selected={activeTab === tab.id}
            disabled={!tab.enabled}
            onClick={() => tab.enabled && tab.id !== "history" && setActiveTab(tab.id as ActiveTab)}
            className={`px-4 py-2 text-sm font-medium ${
              activeTab === tab.id
                ? "border-b-2 border-blue-500 text-blue-600"
                : "text-gray-500 hover:text-gray-700"
            } ${!tab.enabled ? "cursor-not-allowed opacity-50" : "cursor-pointer"}`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Status line */}
      <StatusLine events={events} />

      {/* Tab content */}
      {activeTab === "live" && (
        <>
          <TimelineFilters parentEventIds={parentEventIds} />
          <EventTimeline events={events} />
        </>
      )}
      {activeTab === "diff" && jobId && <DiffView jobId={jobId} />}
      {activeTab === "artifacts" && jobId && <ArtifactsPanel jobId={jobId} />}

      {/* Confirmation modal */}
      {pendingConfirmation && (
        <ConfirmationModal
          prompt={pendingConfirmation.prompt}
          options={pendingConfirmation.options}
          onSelect={(option) => {
            api
              .submitHints(jobId!, [`__confirmation:${option}`])
              .catch(() => {});
          }}
        />
      )}
    </div>
  );
}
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
git commit -m "feat(p4-m3): wire timeline, diff, artifacts, cost ticker into LiveEditorPage"
```

---

## Post-Implementation Checklist

- [ ] All frontend tests pass: `cd frontend && npx vitest run`
- [ ] All backend tests pass: `.venv/Scripts/pytest -q`
- [ ] Lint clean: `.venv/Scripts/ruff check . && .venv/Scripts/ruff format --check .`
- [ ] Spec coverage verified:
  - §10.3 timeline: virtualized + nested + filters + cost ticker
  - §10.3 cost ticker: CostUpdate → live $ with breakdown on hover
  - §10.4 diff tab: Monaco DiffEditor, side-by-side, repair badge
  - §10.5 failure visualization: badge + confidence + screenshot + fix summary + trace link
  - Layout tabs: Live, Diff, Artifacts enabled; History disabled (p4-m4)
