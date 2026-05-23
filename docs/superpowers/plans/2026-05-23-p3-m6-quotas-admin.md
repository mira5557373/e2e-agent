# P3.M6 Quotas & Admin Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Complete quota enforcement (artifact storage, configurable limits, per-endpoint rate limits), admin observability (audit log query, user quota view, job listing, cost ledger), user quota visibility, and heartbeat reaper crash handling per spec sections 9.5, 9.7, and 11.

**Architecture:** Extends existing quota functions in `routers/quotas.py` with count helpers, artifact storage check, and usage aggregation. Adds per-path rate limiting rules to the existing `RateLimitMiddleware`. New `me_router` for user-facing quota endpoint. Extends `admin_router` with audit log query, user quota view, job listing, and cost summary endpoints. Wires SandboxReaper crash callback to mark jobs failed and log to audit. All quota limits configurable via `ServiceConfig`.

**Tech Stack:** FastAPI routers, SQLAlchemy async queries, Pydantic v2 schemas, Redis sliding-window rate limiter, existing audit log infrastructure

---

## File Structure

### New files

| File | Responsibility |
|------|---------------|
| `e2e_agent/service/routers/me.py` | User-facing `GET /me/quotas` endpoint |
| `e2e_agent/service/workers/crash_handler.py` | Factory for reaper crash callback (mark_failed + audit) |
| `tests/test_rate_limit_rules.py` | Tests for per-endpoint rate limit rule matching |
| `tests/test_api_me.py` | Tests for `GET /me/quotas` |
| `tests/test_api_admin_extended.py` | Tests for admin audit log, user quotas, job list, cost |
| `tests/test_crash_handler.py` | Tests for mark_job_crashed + create_crash_handler |

### Modified files

| File | Changes |
|------|---------|
| `e2e_agent/service/config.py` | Add `monthly_job_limit`, `daily_walltime_limit_s`, `artifact_storage_limit_bytes` fields |
| `e2e_agent/service/models.py:188` | Make `AuditLog.actor_id` nullable for system-initiated actions |
| `e2e_agent/service/auth/audit.py:18` | Update `log_action` signature: `actor_id: uuid.UUID \| None` |
| `e2e_agent/service/routers/quotas.py` | Add `count_concurrent_jobs`, `count_monthly_jobs`, `sum_daily_walltime`, `sum_artifact_storage`, `check_artifact_storage`, `get_quota_usage` |
| `e2e_agent/service/routers/schemas.py` | Add `QuotaUsageResponse`, `AuditLogEntryResponse`, `AuditLogListResponse`, `AdminJobListResponse`, `CostSummaryResponse` |
| `e2e_agent/service/auth/rate_limit.py` | Add `RateLimitRule`, `match_rule`, `DEFAULT_RULES`; refactor middleware to be rule-aware |
| `e2e_agent/service/routers/projects.py:86-91` | Wire configurable limits from config, add artifact storage check, audit quota violations |
| `e2e_agent/service/routers/admin.py` | Add `GET /admin/audit`, `GET /admin/users/{id}/quotas`, `GET /admin/jobs`, `GET /admin/jobs/{id}/cost` |
| `e2e_agent/service/workers/lifecycle.py` | Add `mark_job_crashed` |
| `e2e_agent/service/routers/__init__.py` | Add new exports |
| `e2e_agent/service/__init__.py` | Add `me_router` to `__all__` |
| `e2e_agent/service/app.py:66` | Include `me_router` |
| `tests/test_api_quotas.py` | Add `TestCheckArtifactStorage`, `TestCountHelpers`, `TestGetQuotaUsage` |
| `tests/test_api_admin.py` | Add `TestAuditLogNullableActor` |

### Test files (new)

| File | Covers |
|------|--------|
| `tests/test_rate_limit_rules.py` | `match_rule` pure function: path matching, method filtering, fallback |
| `tests/test_api_me.py` | `GET /me/quotas`: success, unauthenticated, correct usage values |
| `tests/test_api_admin_extended.py` | Admin audit query, user quotas, job list, cost summary, access control |
| `tests/test_crash_handler.py` | `mark_job_crashed` lifecycle + `create_crash_handler` factory |

---

## Tasks

### Task 1: ServiceConfig quota fields

**Files:**
- Modify: `e2e_agent/service/config.py`
- Test: `tests/test_api_quotas.py`

- [ ] **Step 1: Write the failing test**

```python
# Append to tests/test_api_quotas.py

class TestQuotaConfig:
    def test_default_monthly_limit(self):
        from e2e_agent.service.config import ServiceConfig

        cfg = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="x" * 32,
        )
        assert cfg.monthly_job_limit == 50

    def test_default_daily_walltime_limit(self):
        from e2e_agent.service.config import ServiceConfig

        cfg = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="x" * 32,
        )
        assert cfg.daily_walltime_limit_s == 14400

    def test_default_artifact_storage_limit(self):
        from e2e_agent.service.config import ServiceConfig

        cfg = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="x" * 32,
        )
        assert cfg.artifact_storage_limit_bytes == 21_474_836_480

    def test_custom_monthly_limit(self):
        from e2e_agent.service.config import ServiceConfig

        cfg = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="x" * 32,
            monthly_job_limit=100,
        )
        assert cfg.monthly_job_limit == 100
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_api_quotas.py::TestQuotaConfig -v`
Expected: FAIL — `monthly_job_limit` field does not exist on ServiceConfig

- [ ] **Step 3: Write minimal implementation**

```python
# e2e_agent/service/config.py — add three fields after max_concurrent_jobs_per_user (line 18)

    monthly_job_limit: int = 50
    daily_walltime_limit_s: int = 14400
    artifact_storage_limit_bytes: int = 21_474_836_480  # 20 GB
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_api_quotas.py::TestQuotaConfig -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/config.py tests/test_api_quotas.py
git commit -m "feat(p3-m6): add configurable quota limits to ServiceConfig"
```

---

### Task 2: Quota count helpers + artifact storage check + get_quota_usage

**Files:**
- Modify: `e2e_agent/service/routers/quotas.py`
- Test: `tests/test_api_quotas.py`

- [ ] **Step 1: Write the failing tests**

```python
# Append to tests/test_api_quotas.py
# NOTE: The existing file already has `from e2e_agent.service.models import Job, Project`
# on line 8. Update that import to also include ArtifactMeta:
#   from e2e_agent.service.models import ArtifactMeta, Job, Project


class TestCountConcurrentJobs:
    async def test_returns_zero_with_no_jobs(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import count_concurrent_jobs

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            result = await count_concurrent_jobs(session, user.id)
            assert result == 0

    async def test_counts_running_jobs(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import count_concurrent_jobs

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://github.com/u/r",
                base_url="https://a.test",
            )
            session.add(project)
            await session.flush()
            session.add(Job(project_id=project.id, mode="run", status="running"))
            session.add(Job(project_id=project.id, mode="run", status="completed"))
            await session.commit()
            result = await count_concurrent_jobs(session, user.id)
            assert result == 1


class TestCountMonthlyJobs:
    async def test_returns_zero_with_no_jobs(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import count_monthly_jobs

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            result = await count_monthly_jobs(session, user.id)
            assert result == 0

    async def test_counts_jobs_this_month(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import count_monthly_jobs

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://github.com/u/r",
                base_url="https://a.test",
            )
            session.add(project)
            await session.flush()
            for _ in range(3):
                session.add(Job(project_id=project.id, mode="run"))
            await session.commit()
            result = await count_monthly_jobs(session, user.id)
            assert result == 3


class TestSumDailyWalltime:
    async def test_returns_zero_with_no_jobs(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import sum_daily_walltime

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            result = await sum_daily_walltime(session, user.id)
            assert result == 0.0

    async def test_sums_walltime(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import sum_daily_walltime

        user, _ = api_user
        now = datetime.now(UTC)
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://github.com/u/r",
                base_url="https://a.test",
            )
            session.add(project)
            await session.flush()
            session.add(
                Job(
                    project_id=project.id,
                    mode="run",
                    status="completed",
                    created_at=now - timedelta(hours=2),
                    completed_at=now - timedelta(hours=1),
                )
            )
            await session.commit()
            result = await sum_daily_walltime(session, user.id)
            assert result >= 3500.0


class TestSumArtifactStorage:
    async def test_returns_zero_with_no_artifacts(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import sum_artifact_storage

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            result = await sum_artifact_storage(session, user.id)
            assert result == 0

    async def test_sums_artifact_bytes(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import sum_artifact_storage

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://github.com/u/r",
                base_url="https://a.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run")
            session.add(job)
            await session.flush()
            session.add(
                ArtifactMeta(
                    job_id=job.id,
                    kind="trace",
                    s3_key="traces/t1.zip",
                    sha256="a" * 64,
                    size_bytes=5000,
                    content_type="application/zip",
                )
            )
            session.add(
                ArtifactMeta(
                    job_id=job.id,
                    kind="screenshot",
                    s3_key="screenshots/s1.png",
                    sha256="b" * 64,
                    size_bytes=3000,
                    content_type="image/png",
                )
            )
            await session.commit()
            result = await sum_artifact_storage(session, user.id)
            assert result == 8000


class TestCheckArtifactStorage:
    async def test_allows_under_limit(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import check_artifact_storage

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            result = await check_artifact_storage(session, user.id)
            assert result is True

    async def test_blocks_over_limit(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import check_artifact_storage

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://github.com/u/r",
                base_url="https://a.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run")
            session.add(job)
            await session.flush()
            session.add(
                ArtifactMeta(
                    job_id=job.id,
                    kind="trace",
                    s3_key="traces/t1.zip",
                    sha256="a" * 64,
                    size_bytes=2000,
                    content_type="application/zip",
                )
            )
            await session.commit()
            result = await check_artifact_storage(session, user.id, limit_bytes=1000)
            assert result is False


class TestGetQuotaUsage:
    async def test_returns_all_fields(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import get_quota_usage

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            usage = await get_quota_usage(session, user.id)
            assert usage["concurrent_jobs"] == 0
            assert usage["monthly_jobs"] == 0
            assert usage["daily_walltime_s"] == 0.0
            assert usage["artifact_storage_bytes"] == 0

    async def test_reflects_actual_usage(self, api_app, api_user):
        from e2e_agent.service.routers.quotas import get_quota_usage

        user, _ = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://github.com/u/r",
                base_url="https://a.test",
            )
            session.add(project)
            await session.flush()
            session.add(Job(project_id=project.id, mode="run", status="running"))
            session.add(Job(project_id=project.id, mode="run"))
            await session.commit()
            usage = await get_quota_usage(session, user.id)
            assert usage["concurrent_jobs"] == 1
            assert usage["monthly_jobs"] == 2
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_api_quotas.py::TestCountConcurrentJobs tests/test_api_quotas.py::TestSumArtifactStorage tests/test_api_quotas.py::TestCheckArtifactStorage tests/test_api_quotas.py::TestGetQuotaUsage -v`
Expected: FAIL — functions not defined

- [ ] **Step 3: Write minimal implementation**

```python
# e2e_agent/service/routers/quotas.py — full replacement
"""Quota enforcement functions (spec §9.5)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.enums import JobStatus
from e2e_agent.service.models import ArtifactMeta, Job, Project

CONCURRENT_LIMIT = 2
MONTHLY_LIMIT = 50
DAILY_WALLTIME_LIMIT = 14400
ARTIFACT_STORAGE_LIMIT = 21_474_836_480  # 20 GB
EVENTS_PAGE_LIMIT = 500


async def count_concurrent_jobs(
    session: AsyncSession,
    user_id: uuid.UUID,
) -> int:
    stmt = (
        select(func.count())
        .select_from(Job)
        .join(Project, Job.project_id == Project.id)
        .where(Project.user_id == user_id, Job.status == JobStatus.RUNNING)
    )
    result = await session.execute(stmt)
    return result.scalar_one()


async def check_concurrent_jobs(
    session: AsyncSession,
    user_id: uuid.UUID,
    limit: int = CONCURRENT_LIMIT,
) -> bool:
    return await count_concurrent_jobs(session, user_id) < limit


async def count_monthly_jobs(
    session: AsyncSession,
    user_id: uuid.UUID,
) -> int:
    now = datetime.now(UTC)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    stmt = (
        select(func.count())
        .select_from(Job)
        .join(Project, Job.project_id == Project.id)
        .where(Project.user_id == user_id, Job.created_at >= month_start)
    )
    result = await session.execute(stmt)
    return result.scalar_one()


async def check_monthly_jobs(
    session: AsyncSession,
    user_id: uuid.UUID,
    limit: int = MONTHLY_LIMIT,
) -> bool:
    return await count_monthly_jobs(session, user_id) < limit


async def sum_daily_walltime(
    session: AsyncSession,
    user_id: uuid.UUID,
) -> float:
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
    return sum((row.completed_at - row.created_at).total_seconds() for row in result)


async def check_daily_walltime(
    session: AsyncSession,
    user_id: uuid.UUID,
    limit_seconds: int = DAILY_WALLTIME_LIMIT,
) -> bool:
    return await sum_daily_walltime(session, user_id) < limit_seconds


async def sum_artifact_storage(
    session: AsyncSession,
    user_id: uuid.UUID,
) -> int:
    stmt = (
        select(func.coalesce(func.sum(ArtifactMeta.size_bytes), 0))
        .select_from(ArtifactMeta)
        .join(Job, ArtifactMeta.job_id == Job.id)
        .join(Project, Job.project_id == Project.id)
        .where(Project.user_id == user_id)
    )
    result = await session.execute(stmt)
    return result.scalar_one()


async def check_artifact_storage(
    session: AsyncSession,
    user_id: uuid.UUID,
    limit_bytes: int = ARTIFACT_STORAGE_LIMIT,
) -> bool:
    return await sum_artifact_storage(session, user_id) < limit_bytes


async def get_quota_usage(
    session: AsyncSession,
    user_id: uuid.UUID,
) -> dict:
    return {
        "concurrent_jobs": await count_concurrent_jobs(session, user_id),
        "monthly_jobs": await count_monthly_jobs(session, user_id),
        "daily_walltime_s": await sum_daily_walltime(session, user_id),
        "artifact_storage_bytes": await sum_artifact_storage(session, user_id),
    }
```

- [ ] **Step 4: Run all quota tests to verify green**

Run: `pytest tests/test_api_quotas.py -v`
Expected: PASS (all tests including the existing ones)

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/routers/quotas.py tests/test_api_quotas.py
git commit -m "feat(p3-m6): add quota count helpers, artifact storage check, get_quota_usage"
```

---

### Task 3: AuditLog nullable actor_id

**Files:**
- Modify: `e2e_agent/service/models.py`
- Modify: `e2e_agent/service/auth/audit.py`
- Test: `tests/test_api_admin.py`

- [ ] **Step 1: Write the failing test**

```python
# Append to tests/test_api_admin.py

class TestAuditLogNullableActor:
    async def test_log_action_with_null_actor(self, api_app):
        from e2e_agent.service.auth.audit import log_action

        async with api_app.state.session_factory() as session:
            entry = await log_action(
                session,
                actor_id=None,
                action="sandbox_crashed",
                target_id="job-123",
                payload={"sandbox_id": "sb-1"},
            )
            await session.commit()
            assert entry.actor_id is None
            assert entry.action == "sandbox_crashed"

    async def test_log_action_still_works_with_actor(self, api_app, api_admin):
        from e2e_agent.service.auth.audit import log_action

        admin, _ = api_admin
        async with api_app.state.session_factory() as session:
            entry = await log_action(
                session,
                actor_id=admin.id,
                action="admin_action",
                target_id="target-1",
            )
            await session.commit()
            assert entry.actor_id == admin.id
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_api_admin.py::TestAuditLogNullableActor -v`
Expected: FAIL — NOT NULL constraint on actor_id or type error

- [ ] **Step 3: Write minimal implementation**

In `e2e_agent/service/models.py`, change line 188:

```python
# Before:
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
# After:
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id"), index=True, nullable=True, default=None
    )
```

In `e2e_agent/service/auth/audit.py`, update the signature:

```python
async def log_action(
    session: AsyncSession,
    *,
    actor_id: uuid.UUID | None,
    action: str,
    target_id: str,
    payload: dict | None = None,
) -> AuditLog:
    entry = AuditLog(
        actor_id=actor_id,
        action=action,
        target_id=target_id,
        payload_json=payload,
    )
    session.add(entry)
    await session.flush()
    return entry
```

- [ ] **Step 4: Run tests to verify green**

Run: `pytest tests/test_api_admin.py -v`
Expected: PASS (all existing admin tests + new nullable actor tests)

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/models.py e2e_agent/service/auth/audit.py tests/test_api_admin.py
git commit -m "feat(p3-m6): make AuditLog.actor_id nullable for system-initiated actions"
```

---

### Task 4: Response schemas

**Files:**
- Modify: `e2e_agent/service/routers/schemas.py`
- Test: `tests/test_api_schemas.py` (extend existing)

- [ ] **Step 1: Write the failing tests**

```python
# Append to tests/test_api_schemas.py

class TestQuotaUsageResponse:
    def test_all_fields(self):
        from e2e_agent.service.routers.schemas import QuotaUsageResponse

        resp = QuotaUsageResponse(
            concurrent_jobs=1,
            concurrent_limit=2,
            monthly_jobs=10,
            monthly_limit=50,
            daily_walltime_s=3600.0,
            daily_walltime_limit_s=14400,
            artifact_storage_bytes=1000,
            artifact_storage_limit_bytes=21_474_836_480,
        )
        assert resp.concurrent_jobs == 1
        assert resp.concurrent_limit == 2
        assert resp.artifact_storage_limit_bytes == 21_474_836_480


class TestAuditLogEntryResponse:
    def test_with_actor(self):
        from e2e_agent.service.routers.schemas import AuditLogEntryResponse

        resp = AuditLogEntryResponse(
            id="abc",
            actor_id="user-1",
            action="admin_kill_job",
            target_id="job-1",
            payload={"reason": "test"},
            created_at="2026-01-01T00:00:00",
        )
        assert resp.action == "admin_kill_job"

    def test_with_null_actor(self):
        from e2e_agent.service.routers.schemas import AuditLogEntryResponse

        resp = AuditLogEntryResponse(
            id="abc",
            actor_id=None,
            action="sandbox_crashed",
            target_id="job-1",
            payload=None,
            created_at="2026-01-01T00:00:00",
        )
        assert resp.actor_id is None


class TestAuditLogListResponse:
    def test_structure(self):
        from e2e_agent.service.routers.schemas import (
            AuditLogEntryResponse,
            AuditLogListResponse,
        )

        resp = AuditLogListResponse(
            entries=[
                AuditLogEntryResponse(
                    id="a",
                    actor_id=None,
                    action="x",
                    target_id="t",
                    payload=None,
                    created_at="2026-01-01T00:00:00",
                )
            ],
            total=1,
        )
        assert resp.total == 1
        assert len(resp.entries) == 1


class TestAdminJobListResponse:
    def test_structure(self):
        from e2e_agent.service.routers.schemas import (
            AdminJobListResponse,
            JobResponse,
        )

        resp = AdminJobListResponse(
            jobs=[
                JobResponse(
                    id="j1",
                    project_id="p1",
                    mode="run",
                    status="queued",
                    prompt=None,
                    scope=None,
                    force_rerun=False,
                    sandbox_id=None,
                    created_at="2026-01-01T00:00:00",
                    completed_at=None,
                )
            ],
            total=1,
        )
        assert resp.total == 1


class TestCostSummaryResponse:
    def test_all_fields(self):
        from e2e_agent.service.routers.schemas import CostSummaryResponse

        resp = CostSummaryResponse(
            job_id="j1",
            total_tokens=1000,
            total_usd=0.50,
            total_sandbox_cpu_seconds=120.5,
            total_storage_bytes=5000,
            event_count=3,
        )
        assert resp.total_usd == 0.50
        assert resp.event_count == 3
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_api_schemas.py::TestQuotaUsageResponse tests/test_api_schemas.py::TestAuditLogEntryResponse tests/test_api_schemas.py::TestAuditLogListResponse tests/test_api_schemas.py::TestAdminJobListResponse tests/test_api_schemas.py::TestCostSummaryResponse -v`
Expected: FAIL — schemas not defined

- [ ] **Step 3: Write minimal implementation**

```python
# Append to e2e_agent/service/routers/schemas.py


class QuotaUsageResponse(BaseModel):
    concurrent_jobs: int
    concurrent_limit: int
    monthly_jobs: int
    monthly_limit: int
    daily_walltime_s: float
    daily_walltime_limit_s: int
    artifact_storage_bytes: int
    artifact_storage_limit_bytes: int


class AuditLogEntryResponse(BaseModel):
    id: str
    actor_id: str | None
    action: str
    target_id: str
    payload: dict | None
    created_at: str


class AuditLogListResponse(BaseModel):
    entries: list[AuditLogEntryResponse]
    total: int


class AdminJobListResponse(BaseModel):
    jobs: list[JobResponse]
    total: int


class CostSummaryResponse(BaseModel):
    job_id: str
    total_tokens: int
    total_usd: float
    total_sandbox_cpu_seconds: float
    total_storage_bytes: int
    event_count: int
```

- [ ] **Step 4: Run tests to verify green**

Run: `pytest tests/test_api_schemas.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/routers/schemas.py tests/test_api_schemas.py
git commit -m "feat(p3-m6): add quota, audit, job list, and cost response schemas"
```

---

### Task 5: Per-endpoint rate limit rules

**Files:**
- Modify: `e2e_agent/service/auth/rate_limit.py`
- Create: `tests/test_rate_limit_rules.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_rate_limit_rules.py
"""Tests for per-endpoint rate limit rule matching (spec §9.5)."""

from __future__ import annotations

import pytest


class TestMatchRule:
    def test_matches_auth_endpoint(self):
        from e2e_agent.service.auth.rate_limit import DEFAULT_RULES, FALLBACK_RULE, match_rule

        rule = match_rule("/auth/login", "POST", DEFAULT_RULES, FALLBACK_RULE)
        assert rule is not None
        assert rule.name == "auth"
        assert rule.max_requests == 10
        assert rule.window_seconds == 60

    def test_matches_project_create(self):
        from e2e_agent.service.auth.rate_limit import DEFAULT_RULES, FALLBACK_RULE, match_rule

        rule = match_rule("/projects", "POST", DEFAULT_RULES, FALLBACK_RULE)
        assert rule is not None
        assert rule.name == "project-create"
        assert rule.max_requests == 5
        assert rule.window_seconds == 3600

    def test_fallback_for_other_post(self):
        from e2e_agent.service.auth.rate_limit import DEFAULT_RULES, FALLBACK_RULE, match_rule

        rule = match_rule("/jobs/123/cancel", "POST", DEFAULT_RULES, FALLBACK_RULE)
        assert rule is not None
        assert rule.name == "default"
        assert rule.max_requests == 60

    def test_returns_none_for_get(self):
        from e2e_agent.service.auth.rate_limit import DEFAULT_RULES, FALLBACK_RULE, match_rule

        rule = match_rule("/projects", "GET", DEFAULT_RULES, FALLBACK_RULE)
        assert rule is None

    def test_most_specific_prefix_wins(self):
        from e2e_agent.service.auth.rate_limit import FALLBACK_RULE, RateLimitRule, match_rule

        rules = [
            RateLimitRule(path_prefix="/api", max_requests=100, window_seconds=60, name="api"),
            RateLimitRule(
                path_prefix="/api/admin",
                max_requests=10,
                window_seconds=60,
                name="api-admin",
            ),
        ]
        rule = match_rule("/api/admin/jobs", "POST", rules, FALLBACK_RULE)
        assert rule is not None
        assert rule.name == "api-admin"

    def test_project_create_does_not_match_job_create(self):
        from e2e_agent.service.auth.rate_limit import DEFAULT_RULES, FALLBACK_RULE, match_rule

        rule = match_rule("/projects/abc-123/jobs", "POST", DEFAULT_RULES, FALLBACK_RULE)
        assert rule is not None
        assert rule.name != "project-create"
        assert rule.name == "default"


class TestRateLimitRule:
    def test_defaults(self):
        from e2e_agent.service.auth.rate_limit import RateLimitRule

        rule = RateLimitRule(path_prefix="/test", max_requests=10, window_seconds=60, name="test")
        assert "POST" in rule.methods
        assert "GET" not in rule.methods

    def test_custom_methods(self):
        from e2e_agent.service.auth.rate_limit import RateLimitRule

        rule = RateLimitRule(
            path_prefix="/test",
            max_requests=10,
            window_seconds=60,
            methods=frozenset({"GET"}),
            name="test",
        )
        assert "GET" in rule.methods
        assert "POST" not in rule.methods
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_rate_limit_rules.py -v`
Expected: FAIL — `RateLimitRule`, `match_rule`, `DEFAULT_RULES`, `FALLBACK_RULE` not defined

- [ ] **Step 3: Write minimal implementation**

```python
# e2e_agent/service/auth/rate_limit.py — full replacement
"""Redis sliding-window rate limiter with per-endpoint rules (spec §9.5, §11)."""

from __future__ import annotations

import logging
import time
import uuid as _uuid
from dataclasses import dataclass

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

_log = logging.getLogger(__name__)

_MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


class RateLimiter:
    def __init__(self, redis, *, max_requests: int = 60, window_seconds: int = 60) -> None:
        self._redis = redis
        self._max_requests = max_requests
        self._window = window_seconds

    async def check(self, key: str) -> tuple[bool, int]:
        now = time.time()
        window_start = now - self._window
        member = f"{now}:{_uuid.uuid4().hex[:8]}"
        pipe = self._redis.pipeline()
        pipe.zremrangebyscore(key, 0, window_start)
        pipe.zadd(key, {member: now})
        pipe.zcard(key)
        pipe.expire(key, self._window)
        results = await pipe.execute()
        count = results[2]
        allowed = count <= self._max_requests
        remaining = max(0, self._max_requests - count)
        return allowed, remaining


@dataclass(frozen=True)
class RateLimitRule:
    path_prefix: str
    max_requests: int
    window_seconds: int
    methods: frozenset[str] = _MUTATING_METHODS
    name: str = ""


DEFAULT_RULES: list[RateLimitRule] = [
    RateLimitRule(
        path_prefix="/auth",
        max_requests=10,
        window_seconds=60,
        methods=frozenset({"POST"}),
        name="auth",
    ),
    RateLimitRule(
        path_prefix="/projects",
        max_requests=5,
        window_seconds=3600,
        methods=frozenset({"POST"}),
        name="project-create",
    ),
]

FALLBACK_RULE = RateLimitRule(
    path_prefix="",
    max_requests=60,
    window_seconds=60,
    name="default",
)


def _path_matches(path: str, prefix: str) -> bool:
    """Match path prefix as a path segment boundary (not a substring)."""
    if not path.startswith(prefix):
        return False
    rest = path[len(prefix) :]
    return rest == "" or rest.startswith("/")


def match_rule(
    path: str,
    method: str,
    rules: list[RateLimitRule],
    fallback: RateLimitRule = FALLBACK_RULE,
) -> RateLimitRule | None:
    candidates = [r for r in rules if method in r.methods and _path_matches(path, r.path_prefix)]
    if candidates:
        return max(candidates, key=lambda r: len(r.path_prefix))
    if method in fallback.methods:
        return fallback
    return None


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app,
        *,
        rules: list[RateLimitRule] | None = None,
        fallback: RateLimitRule = FALLBACK_RULE,
    ) -> None:
        super().__init__(app)
        self._rules = rules if rules is not None else list(DEFAULT_RULES)
        self._fallback = fallback

    async def dispatch(self, request: Request, call_next) -> Response:  # type: ignore[override]
        rule = match_rule(request.url.path, request.method, self._rules, self._fallback)
        if rule is None:
            return await call_next(request)
        try:
            redis = request.app.state.redis
            limiter = RateLimiter(
                redis, max_requests=rule.max_requests, window_seconds=rule.window_seconds
            )
            client_ip = request.client.host if request.client else "unknown"
            allowed, remaining = await limiter.check(f"rate:{client_ip}:{rule.name}")
            if not allowed:
                return JSONResponse(
                    status_code=429,
                    content={"error": "rate limit exceeded"},
                )
            response = await call_next(request)
            response.headers["X-RateLimit-Remaining"] = str(remaining)
            return response
        except Exception:
            _log.warning("rate limiter unavailable, failing open")
            return await call_next(request)
```

- [ ] **Step 4: Run tests to verify green**

Run: `pytest tests/test_rate_limit_rules.py -v && pytest tests/ -q --tb=short`
Expected: PASS (new tests + all existing tests still pass)

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/auth/rate_limit.py tests/test_rate_limit_rules.py
git commit -m "feat(p3-m6): add per-endpoint rate limit rules with path matching"
```

---

### Task 6: Wire configurable limits + artifact storage into job creation

**Files:**
- Modify: `e2e_agent/service/routers/projects.py`
- Test: `tests/test_api_quotas.py`

- [ ] **Step 1: Write the failing test**

```python
# Append to tests/test_api_quotas.py

class TestArtifactStorageEnforcedOnJobCreate:
    async def test_blocks_when_storage_exceeded(self, api_app, api_user, api_client):
        from tests.conftest import auth_headers

        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://github.com/u/storage-test",
                base_url="https://s.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="completed")
            session.add(job)
            await session.flush()
            session.add(
                ArtifactMeta(
                    job_id=job.id,
                    kind="trace",
                    s3_key="traces/huge.zip",
                    sha256="a" * 64,
                    size_bytes=22_000_000_000,
                    content_type="application/zip",
                )
            )
            await session.commit()
            project_id = str(project.id)

        api_app.state.config.artifact_storage_limit_bytes = 21_474_836_480
        resp = await api_client.post(
            f"/projects/{project_id}/jobs",
            json={"mode": "run"},
            headers=auth_headers(token),
        )
        assert resp.status_code == 429
        assert "artifact storage" in resp.json()["detail"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_api_quotas.py::TestArtifactStorageEnforcedOnJobCreate -v`
Expected: FAIL — artifact storage not checked in job creation, returns 201

- [ ] **Step 3: Write minimal implementation**

Update `e2e_agent/service/routers/projects.py` imports and the `create_job` function:

```python
# Replace the existing quotas import block (lines 17-21) with this expanded version
# that covers both Task 6 (artifact check) and Task 7 (audit logging):
from e2e_agent.service.auth.audit import log_action
from e2e_agent.service.routers.quotas import (
    check_artifact_storage,
    check_concurrent_jobs,
    check_daily_walltime,
    check_monthly_jobs,
)

# Replace the quota check block in create_job (lines 86-91) with:
    if not await check_concurrent_jobs(db, user.id, config.max_concurrent_jobs_per_user):
        raise HTTPException(status_code=429, detail="concurrent job limit reached")
    if not await check_monthly_jobs(db, user.id, config.monthly_job_limit):
        raise HTTPException(status_code=429, detail="monthly job limit reached")
    if not await check_daily_walltime(db, user.id, config.daily_walltime_limit_s):
        raise HTTPException(status_code=429, detail="daily walltime limit reached")
    if not await check_artifact_storage(db, user.id, config.artifact_storage_limit_bytes):
        raise HTTPException(status_code=429, detail="artifact storage limit reached")
```

- [ ] **Step 4: Run tests to verify green**

Run: `pytest tests/test_api_quotas.py -v && pytest tests/test_api_projects.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/routers/projects.py tests/test_api_quotas.py
git commit -m "feat(p3-m6): wire configurable limits and artifact storage check into job creation"
```

---

### Task 7: Quota violation audit logging

**Files:**
- Modify: `e2e_agent/service/routers/projects.py`
- Test: `tests/test_api_quotas.py`

- [ ] **Step 1: Write the failing test**

```python
# Append to tests/test_api_quotas.py

class TestQuotaViolationAudit:
    async def test_audit_entry_on_concurrent_limit(self, api_app, api_user, api_client):
        from sqlalchemy import select

        from e2e_agent.service.models import AuditLog
        from tests.conftest import auth_headers

        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://github.com/u/audit-test",
                base_url="https://au.test",
            )
            session.add(project)
            await session.flush()
            for _ in range(2):
                session.add(Job(project_id=project.id, mode="run", status="running"))
            await session.commit()
            project_id = str(project.id)

        resp = await api_client.post(
            f"/projects/{project_id}/jobs",
            json={"mode": "run"},
            headers=auth_headers(token),
        )
        assert resp.status_code == 429

        async with api_app.state.session_factory() as session:
            result = await session.execute(
                select(AuditLog).where(AuditLog.action == "quota_concurrent_blocked")
            )
            entry = result.scalar_one()
            assert entry.actor_id == user.id
            assert entry.target_id == project_id

    async def test_audit_entry_on_monthly_limit(self, api_app, api_user, api_client):
        from sqlalchemy import select

        from e2e_agent.service.models import AuditLog
        from tests.conftest import auth_headers

        user, token = api_user
        api_app.state.config.monthly_job_limit = 1
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://github.com/u/audit-m",
                base_url="https://aum.test",
            )
            session.add(project)
            await session.flush()
            session.add(Job(project_id=project.id, mode="run"))
            await session.commit()
            project_id = str(project.id)

        resp = await api_client.post(
            f"/projects/{project_id}/jobs",
            json={"mode": "run"},
            headers=auth_headers(token),
        )
        assert resp.status_code == 429

        async with api_app.state.session_factory() as session:
            result = await session.execute(
                select(AuditLog).where(AuditLog.action == "quota_monthly_blocked")
            )
            entry = result.scalar_one()
            assert entry.actor_id == user.id
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_api_quotas.py::TestQuotaViolationAudit -v`
Expected: FAIL — no audit entry created

- [ ] **Step 3: Write minimal implementation**

Update `e2e_agent/service/routers/projects.py`:

```python
# log_action import was already added in Task 6.
# Replace the quota check block in create_job with this audit-aware version:
    if not await check_concurrent_jobs(db, user.id, config.max_concurrent_jobs_per_user):
        await log_action(
            db, actor_id=user.id, action="quota_concurrent_blocked", target_id=str(project_id)
        )
        await db.commit()
        raise HTTPException(status_code=429, detail="concurrent job limit reached")
    if not await check_monthly_jobs(db, user.id, config.monthly_job_limit):
        await log_action(
            db, actor_id=user.id, action="quota_monthly_blocked", target_id=str(project_id)
        )
        await db.commit()
        raise HTTPException(status_code=429, detail="monthly job limit reached")
    if not await check_daily_walltime(db, user.id, config.daily_walltime_limit_s):
        await log_action(
            db, actor_id=user.id, action="quota_walltime_blocked", target_id=str(project_id)
        )
        await db.commit()
        raise HTTPException(status_code=429, detail="daily walltime limit reached")
    if not await check_artifact_storage(db, user.id, config.artifact_storage_limit_bytes):
        await log_action(
            db, actor_id=user.id, action="quota_storage_blocked", target_id=str(project_id)
        )
        await db.commit()
        raise HTTPException(status_code=429, detail="artifact storage limit reached")
```

- [ ] **Step 4: Run tests to verify green**

Run: `pytest tests/test_api_quotas.py -v && pytest tests/test_api_projects.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/routers/projects.py tests/test_api_quotas.py
git commit -m "feat(p3-m6): add audit logging on quota violation"
```

---

### Task 8: me_router + GET /me/quotas endpoint

**Files:**
- Create: `e2e_agent/service/routers/me.py`
- Create: `tests/test_api_me.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_api_me.py
"""Tests for user-facing /me endpoints (spec §9.5)."""

from __future__ import annotations

from e2e_agent.service.models import Job, Project
from tests.conftest import auth_headers


class TestGetMyQuotas:
    async def test_returns_quota_usage(self, api_app, api_client, api_user):
        user, token = api_user
        resp = await api_client.get("/me/quotas", headers=auth_headers(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["concurrent_jobs"] == 0
        assert data["concurrent_limit"] == 2
        assert data["monthly_jobs"] == 0
        assert data["monthly_limit"] == 50
        assert data["daily_walltime_s"] == 0.0
        assert data["daily_walltime_limit_s"] == 14400
        assert data["artifact_storage_bytes"] == 0
        assert data["artifact_storage_limit_bytes"] == 21_474_836_480

    async def test_reflects_running_jobs(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://github.com/u/me",
                base_url="https://me.test",
            )
            session.add(project)
            await session.flush()
            session.add(Job(project_id=project.id, mode="run", status="running"))
            await session.commit()
        resp = await api_client.get("/me/quotas", headers=auth_headers(token))
        assert resp.status_code == 200
        assert resp.json()["concurrent_jobs"] == 1

    async def test_rejects_unauthenticated(self, api_client):
        resp = await api_client.get("/me/quotas")
        assert resp.status_code in (401, 403)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_api_me.py -v`
Expected: FAIL — 404 (route not found)

- [ ] **Step 3: Write minimal implementation**

```python
# e2e_agent/service/routers/me.py
"""User-facing endpoints (spec §9.5)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.auth.deps import ActiveUserDep
from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.deps import get_config, get_db
from e2e_agent.service.routers.quotas import get_quota_usage
from e2e_agent.service.routers.schemas import QuotaUsageResponse

me_router = APIRouter(prefix="/me", tags=["me"])
DbDep = Annotated[AsyncSession, Depends(get_db)]
ConfigDep = Annotated[ServiceConfig, Depends(get_config)]


@me_router.get("/quotas")
async def get_my_quotas(
    user: ActiveUserDep,
    db: DbDep,
    config: ConfigDep,
) -> QuotaUsageResponse:
    usage = await get_quota_usage(db, user.id)
    return QuotaUsageResponse(
        concurrent_jobs=usage["concurrent_jobs"],
        concurrent_limit=config.max_concurrent_jobs_per_user,
        monthly_jobs=usage["monthly_jobs"],
        monthly_limit=config.monthly_job_limit,
        daily_walltime_s=usage["daily_walltime_s"],
        daily_walltime_limit_s=config.daily_walltime_limit_s,
        artifact_storage_bytes=usage["artifact_storage_bytes"],
        artifact_storage_limit_bytes=config.artifact_storage_limit_bytes,
    )
```

Wire into app — add to `e2e_agent/service/app.py` after the admin_router include:

```python
    from e2e_agent.service.routers.me import me_router

    app.include_router(me_router)
```

- [ ] **Step 4: Run tests to verify green**

Run: `pytest tests/test_api_me.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/routers/me.py e2e_agent/service/app.py tests/test_api_me.py
git commit -m "feat(p3-m6): add GET /me/quotas user-facing quota usage endpoint"
```

---

### Task 9: GET /admin/audit endpoint

**Files:**
- Modify: `e2e_agent/service/routers/admin.py`
- Create: `tests/test_api_admin_extended.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_api_admin_extended.py
"""Tests for extended admin endpoints (spec §9.5, §9.7, §11)."""

from __future__ import annotations

import uuid

from e2e_agent.service.models import AuditLog, Job, Project
from tests.conftest import auth_headers


class TestAdminListAudit:
    async def test_returns_audit_entries(self, api_app, api_client, api_admin):
        admin, token = api_admin
        async with api_app.state.session_factory() as session:
            session.add(
                AuditLog(
                    actor_id=admin.id,
                    action="admin_kill_job",
                    target_id="job-1",
                )
            )
            session.add(
                AuditLog(
                    actor_id=admin.id,
                    action="admin_kill_job",
                    target_id="job-2",
                )
            )
            await session.commit()
        resp = await api_client.get("/admin/audit", headers=auth_headers(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2
        assert len(data["entries"]) == 2

    async def test_filters_by_action(self, api_app, api_client, api_admin):
        admin, token = api_admin
        async with api_app.state.session_factory() as session:
            session.add(
                AuditLog(actor_id=admin.id, action="admin_kill_job", target_id="j1")
            )
            session.add(
                AuditLog(actor_id=admin.id, action="quota_blocked", target_id="j2")
            )
            await session.commit()
        resp = await api_client.get(
            "/admin/audit",
            params={"action": "admin_kill_job"},
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["entries"][0]["action"] == "admin_kill_job"

    async def test_pagination(self, api_app, api_client, api_admin):
        admin, token = api_admin
        async with api_app.state.session_factory() as session:
            for i in range(5):
                session.add(
                    AuditLog(actor_id=admin.id, action="test", target_id=f"t-{i}")
                )
            await session.commit()
        resp = await api_client.get(
            "/admin/audit",
            params={"limit": 2, "offset": 0},
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 5
        assert len(data["entries"]) == 2

    async def test_rejects_non_admin(self, api_app, api_client, api_user):
        _, token = api_user
        resp = await api_client.get("/admin/audit", headers=auth_headers(token))
        assert resp.status_code == 403

    async def test_includes_null_actor_entries(self, api_app, api_client, api_admin):
        admin, token = api_admin
        async with api_app.state.session_factory() as session:
            session.add(
                AuditLog(actor_id=None, action="sandbox_crashed", target_id="j1")
            )
            await session.commit()
        resp = await api_client.get("/admin/audit", headers=auth_headers(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["entries"][0]["actor_id"] is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_api_admin_extended.py::TestAdminListAudit -v`
Expected: FAIL — 405 or 404 (endpoint does not exist)

- [ ] **Step 3: Write minimal implementation**

```python
# Update e2e_agent/service/routers/admin.py imports.
# The file already has: from datetime import UTC, datetime
# The file already has: from e2e_agent.service.models import Job, User
# The file already has: from e2e_agent.service.routers.schemas import JobResponse, job_response_from_model
#
# ADD these new imports (consolidates needs for Tasks 9-12):
from fastapi import Query
from sqlalchemy import func, select
from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.deps import get_config
from e2e_agent.service.models import AuditLog, CostEvent, Project  # extend existing import
from e2e_agent.service.routers.quotas import get_quota_usage
from e2e_agent.service.routers.schemas import (  # extend existing import
    AdminJobListResponse,
    AuditLogEntryResponse,
    AuditLogListResponse,
    CostSummaryResponse,
    QuotaUsageResponse,
)
ConfigDep = Annotated[ServiceConfig, Depends(get_config)]

# Add this endpoint BEFORE the existing admin_get_job endpoint.
# All new admin endpoints (Tasks 9-11) must come before the parametric
# GET /admin/jobs/{job_id} route to avoid path matching conflicts.

@admin_router.get("/audit")
async def admin_list_audit(
    admin: AdminDep,
    db: DbDep,
    action: str | None = None,
    actor_id: uuid.UUID | None = None,
    target_id: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> AuditLogListResponse:
    stmt = select(AuditLog)
    count_stmt = select(func.count(AuditLog.id))

    if action is not None:
        stmt = stmt.where(AuditLog.action == action)
        count_stmt = count_stmt.where(AuditLog.action == action)
    if actor_id is not None:
        stmt = stmt.where(AuditLog.actor_id == actor_id)
        count_stmt = count_stmt.where(AuditLog.actor_id == actor_id)
    if target_id is not None:
        stmt = stmt.where(AuditLog.target_id == target_id)
        count_stmt = count_stmt.where(AuditLog.target_id == target_id)
    if since is not None:
        stmt = stmt.where(AuditLog.created_at >= since)
        count_stmt = count_stmt.where(AuditLog.created_at >= since)
    if until is not None:
        stmt = stmt.where(AuditLog.created_at <= until)
        count_stmt = count_stmt.where(AuditLog.created_at <= until)

    total = (await db.execute(count_stmt)).scalar_one()
    stmt = stmt.order_by(AuditLog.created_at.desc()).offset(offset).limit(limit)
    result = await db.execute(stmt)
    entries = result.scalars().all()

    return AuditLogListResponse(
        entries=[
            AuditLogEntryResponse(
                id=str(e.id),
                actor_id=str(e.actor_id) if e.actor_id else None,
                action=e.action,
                target_id=e.target_id,
                payload=e.payload_json,
                created_at=e.created_at.isoformat(),
            )
            for e in entries
        ],
        total=total,
    )
```

- [ ] **Step 4: Run tests to verify green**

Run: `pytest tests/test_api_admin_extended.py::TestAdminListAudit -v`
Expected: PASS (5 passed)

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/routers/admin.py tests/test_api_admin_extended.py
git commit -m "feat(p3-m6): add GET /admin/audit endpoint with filtering and pagination"
```

---

### Task 10: GET /admin/users/{id}/quotas endpoint

**Files:**
- Modify: `e2e_agent/service/routers/admin.py`
- Test: `tests/test_api_admin_extended.py`

- [ ] **Step 1: Write the failing tests**

```python
# Append to tests/test_api_admin_extended.py

class TestAdminGetUserQuotas:
    async def test_returns_user_quotas(self, api_app, api_client, api_admin, api_user):
        admin, admin_token = api_admin
        user, _ = api_user
        resp = await api_client.get(
            f"/admin/users/{user.id}/quotas",
            headers=auth_headers(admin_token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["concurrent_jobs"] == 0
        assert data["concurrent_limit"] == 2
        assert data["monthly_limit"] == 50

    async def test_returns_404_for_nonexistent_user(self, api_app, api_client, api_admin):
        _, token = api_admin
        fake_id = uuid.uuid4()
        resp = await api_client.get(
            f"/admin/users/{fake_id}/quotas",
            headers=auth_headers(token),
        )
        assert resp.status_code == 404

    async def test_rejects_non_admin(self, api_app, api_client, api_user):
        user, token = api_user
        resp = await api_client.get(
            f"/admin/users/{user.id}/quotas",
            headers=auth_headers(token),
        )
        assert resp.status_code == 403
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_api_admin_extended.py::TestAdminGetUserQuotas -v`
Expected: FAIL — 405 or 404 (endpoint does not exist)

- [ ] **Step 3: Write minimal implementation**

```python
# All needed imports were already added in Task 9.
# Add endpoint:

@admin_router.get("/users/{user_id}/quotas")
async def admin_get_user_quotas(
    user_id: uuid.UUID,
    admin: AdminDep,
    db: DbDep,
    config: ConfigDep,
) -> QuotaUsageResponse:
    target_user = await db.get(User, user_id)
    if target_user is None:
        raise HTTPException(status_code=404, detail="user not found")
    usage = await get_quota_usage(db, user_id)
    return QuotaUsageResponse(
        concurrent_jobs=usage["concurrent_jobs"],
        concurrent_limit=config.max_concurrent_jobs_per_user,
        monthly_jobs=usage["monthly_jobs"],
        monthly_limit=config.monthly_job_limit,
        daily_walltime_s=usage["daily_walltime_s"],
        daily_walltime_limit_s=config.daily_walltime_limit_s,
        artifact_storage_bytes=usage["artifact_storage_bytes"],
        artifact_storage_limit_bytes=config.artifact_storage_limit_bytes,
    )
```

- [ ] **Step 4: Run tests to verify green**

Run: `pytest tests/test_api_admin_extended.py::TestAdminGetUserQuotas -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/routers/admin.py tests/test_api_admin_extended.py
git commit -m "feat(p3-m6): add GET /admin/users/{id}/quotas endpoint"
```

---

### Task 11: GET /admin/jobs list + GET /admin/jobs/{id}/cost endpoints

**Files:**
- Modify: `e2e_agent/service/routers/admin.py`
- Test: `tests/test_api_admin_extended.py`

- [ ] **Step 1: Write the failing tests**

```python
# Append to tests/test_api_admin_extended.py

from e2e_agent.service.models import CostEvent


class TestAdminListJobs:
    async def test_returns_all_jobs(self, api_app, api_client, api_admin):
        admin, token = api_admin
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=admin.id,
                git_url="https://g.com/list",
                base_url="https://list.test",
            )
            session.add(project)
            await session.flush()
            session.add(Job(project_id=project.id, mode="run"))
            session.add(Job(project_id=project.id, mode="repair"))
            await session.commit()
        resp = await api_client.get("/admin/jobs", headers=auth_headers(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2
        assert len(data["jobs"]) == 2

    async def test_filters_by_status(self, api_app, api_client, api_admin):
        admin, token = api_admin
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=admin.id,
                git_url="https://g.com/filt",
                base_url="https://filt.test",
            )
            session.add(project)
            await session.flush()
            session.add(Job(project_id=project.id, mode="run", status="running"))
            session.add(Job(project_id=project.id, mode="run", status="completed"))
            await session.commit()
        resp = await api_client.get(
            "/admin/jobs",
            params={"status": "running"},
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["jobs"][0]["status"] == "running"

    async def test_filters_by_user_id(self, api_app, api_client, api_admin, api_user):
        admin, token = api_admin
        user, _ = api_user
        async with api_app.state.session_factory() as session:
            p1 = Project(
                user_id=admin.id,
                git_url="https://g.com/adm2",
                base_url="https://adm2.test",
            )
            p2 = Project(
                user_id=user.id,
                git_url="https://g.com/usr2",
                base_url="https://usr2.test",
            )
            session.add_all([p1, p2])
            await session.flush()
            session.add(Job(project_id=p1.id, mode="run"))
            session.add(Job(project_id=p2.id, mode="run"))
            await session.commit()
        resp = await api_client.get(
            "/admin/jobs",
            params={"user_id": str(user.id)},
            headers=auth_headers(token),
        )
        data = resp.json()
        assert data["total"] == 1

    async def test_pagination(self, api_app, api_client, api_admin):
        admin, token = api_admin
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=admin.id,
                git_url="https://g.com/page",
                base_url="https://page.test",
            )
            session.add(project)
            await session.flush()
            for _ in range(5):
                session.add(Job(project_id=project.id, mode="run"))
            await session.commit()
        resp = await api_client.get(
            "/admin/jobs",
            params={"limit": 2, "offset": 0},
            headers=auth_headers(token),
        )
        data = resp.json()
        assert data["total"] == 5
        assert len(data["jobs"]) == 2

    async def test_rejects_non_admin(self, api_app, api_client, api_user):
        _, token = api_user
        resp = await api_client.get("/admin/jobs", headers=auth_headers(token))
        assert resp.status_code == 403


class TestAdminGetJobCost:
    async def test_returns_cost_summary(self, api_app, api_client, api_admin):
        admin, token = api_admin
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=admin.id,
                git_url="https://g.com/cost",
                base_url="https://cost.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run")
            session.add(job)
            await session.flush()
            session.add(CostEvent(job_id=job.id, tokens=500, usd=0.25, sandbox_cpu_seconds=60.0))
            session.add(CostEvent(job_id=job.id, tokens=300, usd=0.15, sandbox_cpu_seconds=30.0))
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.get(
            f"/admin/jobs/{job_id}/cost",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_tokens"] == 800
        assert data["total_usd"] == 0.40
        assert data["total_sandbox_cpu_seconds"] == 90.0
        assert data["event_count"] == 2

    async def test_returns_404_for_nonexistent_job(self, api_app, api_client, api_admin):
        _, token = api_admin
        fake_id = uuid.uuid4()
        resp = await api_client.get(
            f"/admin/jobs/{fake_id}/cost",
            headers=auth_headers(token),
        )
        assert resp.status_code == 404

    async def test_returns_zeroes_for_no_cost_events(self, api_app, api_client, api_admin):
        admin, token = api_admin
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=admin.id,
                git_url="https://g.com/noc",
                base_url="https://noc.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run")
            session.add(job)
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.get(
            f"/admin/jobs/{job_id}/cost",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_tokens"] == 0
        assert data["event_count"] == 0
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_api_admin_extended.py::TestAdminListJobs tests/test_api_admin_extended.py::TestAdminGetJobCost -v`
Expected: FAIL — endpoints do not exist

- [ ] **Step 3: Write minimal implementation**

```python
# All needed imports were already added in Task 9.
# IMPORTANT: Add these endpoints BEFORE admin_get_job (so /admin/jobs is matched before
# /admin/jobs/{id}). The final endpoint order in admin.py should be:
#   1. GET /admin/audit (Task 9)
#   2. GET /admin/users/{user_id}/quotas (Task 10)
#   3. GET /admin/jobs (this task)
#   4. GET /admin/jobs/{job_id}/cost (this task)
#   5. GET /admin/jobs/{job_id} (existing)
#   6. POST /admin/jobs/{job_id}/kill (existing)

@admin_router.get("/jobs", response_model=AdminJobListResponse)
async def admin_list_jobs(
    admin: AdminDep,
    db: DbDep,
    status: str | None = None,
    user_id: uuid.UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> AdminJobListResponse:
    stmt = select(Job)
    count_stmt = select(func.count(Job.id))

    if status is not None:
        stmt = stmt.where(Job.status == status)
        count_stmt = count_stmt.where(Job.status == status)
    if user_id is not None:
        stmt = stmt.join(Project, Job.project_id == Project.id).where(
            Project.user_id == user_id
        )
        count_stmt = count_stmt.join(Project, Job.project_id == Project.id).where(
            Project.user_id == user_id
        )

    total = (await db.execute(count_stmt)).scalar_one()
    stmt = stmt.order_by(Job.created_at.desc()).offset(offset).limit(limit)
    result = await db.execute(stmt)
    jobs = result.scalars().all()

    return AdminJobListResponse(
        jobs=[job_response_from_model(j) for j in jobs],
        total=total,
    )


@admin_router.get("/jobs/{job_id}/cost")
async def admin_get_job_cost(
    job_id: uuid.UUID,
    admin: AdminDep,
    db: DbDep,
) -> CostSummaryResponse:
    job = await db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    stmt = select(
        func.coalesce(func.sum(CostEvent.tokens), 0),
        func.coalesce(func.sum(CostEvent.usd), 0.0),
        func.coalesce(func.sum(CostEvent.sandbox_cpu_seconds), 0.0),
        func.coalesce(func.sum(CostEvent.storage_bytes), 0),
        func.count(CostEvent.id),
    ).where(CostEvent.job_id == job_id)
    result = await db.execute(stmt)
    row = result.one()
    return CostSummaryResponse(
        job_id=str(job_id),
        total_tokens=row[0],
        total_usd=float(row[1]),
        total_sandbox_cpu_seconds=float(row[2]),
        total_storage_bytes=row[3],
        event_count=row[4],
    )
```

- [ ] **Step 4: Run tests to verify green**

Run: `pytest tests/test_api_admin_extended.py -v && pytest tests/test_api_admin.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/routers/admin.py tests/test_api_admin_extended.py
git commit -m "feat(p3-m6): add admin job list and cost summary endpoints"
```

---

### Task 12: mark_job_crashed + crash handler

**Files:**
- Modify: `e2e_agent/service/workers/lifecycle.py`
- Create: `e2e_agent/service/workers/crash_handler.py`
- Create: `tests/test_crash_handler.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_crash_handler.py
"""Tests for sandbox crash handling (spec §9.7)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from e2e_agent.service.models import Job, Project


class TestMarkJobCrashed:
    async def test_marks_running_job_as_failed(self, api_app):
        from e2e_agent.service.workers.lifecycle import mark_job_crashed

        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=uuid.uuid4(),
                git_url="https://g.com/crash",
                base_url="https://c.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="running")
            session.add(job)
            await session.commit()
            job_id = str(job.id)

            changed = await mark_job_crashed(session, job_id)
            assert changed is True
            assert job.status == "failed"
            assert job.completed_at is not None

    async def test_ignores_completed_job(self, api_app):
        from e2e_agent.service.workers.lifecycle import mark_job_crashed

        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=uuid.uuid4(),
                git_url="https://g.com/crash2",
                base_url="https://c2.test",
            )
            session.add(project)
            await session.flush()
            job = Job(
                project_id=project.id,
                mode="run",
                status="completed",
                completed_at=datetime.now(UTC),
            )
            session.add(job)
            await session.commit()
            job_id = str(job.id)

            changed = await mark_job_crashed(session, job_id)
            assert changed is False

    async def test_returns_false_for_nonexistent_job(self, api_app):
        from e2e_agent.service.workers.lifecycle import mark_job_crashed

        async with api_app.state.session_factory() as session:
            changed = await mark_job_crashed(session, str(uuid.uuid4()))
            assert changed is False


class TestCreateCrashHandler:
    async def test_marks_job_and_creates_audit_entry(self, api_app):
        from sqlalchemy import select

        from e2e_agent.service.models import AuditLog
        from e2e_agent.service.workers.crash_handler import create_crash_handler

        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=uuid.uuid4(),
                git_url="https://g.com/handler",
                base_url="https://h.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="running")
            session.add(job)
            await session.commit()
            job_id = str(job.id)

        handler = create_crash_handler(api_app.state.session_factory)
        await handler("sb-1", job_id)

        async with api_app.state.session_factory() as session:
            job = await session.get(Job, uuid.UUID(job_id))
            assert job.status == "failed"

            result = await session.execute(
                select(AuditLog).where(AuditLog.action == "sandbox_crashed")
            )
            entry = result.scalar_one()
            assert entry.target_id == job_id
            assert entry.actor_id is None
            assert entry.payload_json["sandbox_id"] == "sb-1"

    async def test_skips_audit_for_terminal_job(self, api_app):
        from sqlalchemy import select

        from e2e_agent.service.models import AuditLog
        from e2e_agent.service.workers.crash_handler import create_crash_handler

        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=uuid.uuid4(),
                git_url="https://g.com/handler2",
                base_url="https://h2.test",
            )
            session.add(project)
            await session.flush()
            job = Job(
                project_id=project.id,
                mode="run",
                status="completed",
                completed_at=datetime.now(UTC),
            )
            session.add(job)
            await session.commit()
            job_id = str(job.id)

        handler = create_crash_handler(api_app.state.session_factory)
        await handler("sb-1", job_id)

        async with api_app.state.session_factory() as session:
            result = await session.execute(
                select(AuditLog).where(AuditLog.action == "sandbox_crashed")
            )
            assert result.scalar_one_or_none() is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_crash_handler.py -v`
Expected: FAIL — `mark_job_crashed` and `create_crash_handler` not defined

- [ ] **Step 3: Write minimal implementation**

```python
# Add to e2e_agent/service/workers/lifecycle.py:

async def mark_job_crashed(session: AsyncSession, job_id: str) -> bool:
    job = await session.get(Job, uuid.UUID(job_id))
    if job is not None and job.status in (JobStatus.QUEUED, JobStatus.RUNNING):
        job.status = JobStatus.FAILED
        job.completed_at = datetime.now(UTC)
        return True
    return False
```

```python
# e2e_agent/service/workers/crash_handler.py
"""Factory for SandboxReaper crash callback (spec §9.7)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from e2e_agent.service.auth.audit import log_action
from e2e_agent.service.workers.lifecycle import mark_job_crashed


def create_crash_handler(
    session_factory: async_sessionmaker[AsyncSession],
) -> Callable[[str, str], Awaitable[None]]:
    async def handler(sandbox_id: str, job_id: str) -> None:
        async with session_factory() as session:
            changed = await mark_job_crashed(session, job_id)
            if changed:
                await log_action(
                    session,
                    actor_id=None,
                    action="sandbox_crashed",
                    target_id=job_id,
                    payload={"sandbox_id": sandbox_id},
                )
            await session.commit()

    return handler
```

- [ ] **Step 4: Run tests to verify green**

Run: `pytest tests/test_crash_handler.py -v`
Expected: PASS (5 passed)

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/workers/lifecycle.py e2e_agent/service/workers/crash_handler.py tests/test_crash_handler.py
git commit -m "feat(p3-m6): add mark_job_crashed and reaper crash handler with audit logging"
```

---

### Task 13: Package exports + wiring

**Files:**
- Modify: `e2e_agent/service/routers/__init__.py`
- Modify: `e2e_agent/service/__init__.py`
- Test: `tests/test_api_admin_extended.py` (extend)

- [ ] **Step 1: Write the failing tests**

```python
# Append to tests/test_api_admin_extended.py

class TestRouterExports:
    def test_me_router_exported(self):
        from e2e_agent.service.routers import me_router

        assert me_router is not None

    def test_new_schemas_exported(self):
        from e2e_agent.service.routers import (
            AdminJobListResponse,
            AuditLogEntryResponse,
            AuditLogListResponse,
            CostSummaryResponse,
            QuotaUsageResponse,
        )

        assert QuotaUsageResponse is not None
        assert AuditLogEntryResponse is not None
        assert AuditLogListResponse is not None
        assert AdminJobListResponse is not None
        assert CostSummaryResponse is not None

    def test_new_quota_functions_exported(self):
        from e2e_agent.service.routers import (
            ARTIFACT_STORAGE_LIMIT,
            check_artifact_storage,
            count_concurrent_jobs,
            count_monthly_jobs,
            get_quota_usage,
            sum_artifact_storage,
            sum_daily_walltime,
        )

        assert ARTIFACT_STORAGE_LIMIT == 21_474_836_480
        assert callable(check_artifact_storage)
        assert callable(count_concurrent_jobs)
        assert callable(count_monthly_jobs)
        assert callable(sum_daily_walltime)
        assert callable(sum_artifact_storage)
        assert callable(get_quota_usage)

    def test_me_router_in_service_exports(self):
        from e2e_agent.service import me_router

        assert me_router is not None

    def test_crash_handler_importable(self):
        from e2e_agent.service.workers.crash_handler import create_crash_handler

        assert callable(create_crash_handler)


class TestRouterWiring:
    async def test_me_quotas_in_openapi(self, api_app):
        openapi = api_app.openapi()
        assert "/me/quotas" in openapi["paths"]

    async def test_admin_audit_in_openapi(self, api_app):
        openapi = api_app.openapi()
        assert "/admin/audit" in openapi["paths"]

    async def test_admin_jobs_in_openapi(self, api_app):
        openapi = api_app.openapi()
        paths = openapi["paths"]
        assert "/admin/jobs" in paths
        assert "/admin/jobs/{job_id}/cost" in paths

    async def test_admin_user_quotas_in_openapi(self, api_app):
        openapi = api_app.openapi()
        assert "/admin/users/{user_id}/quotas" in openapi["paths"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_api_admin_extended.py::TestRouterExports tests/test_api_admin_extended.py::TestRouterWiring -v`
Expected: FAIL — imports not found

- [ ] **Step 3: Write minimal implementation**

Update `e2e_agent/service/routers/__init__.py`:

```python
"""API routers for the e2e-agent web service (spec §9.2)."""

from e2e_agent.service.routers.admin import admin_router
from e2e_agent.service.routers.deps import load_user_job, load_user_project
from e2e_agent.service.routers.jobs import jobs_router
from e2e_agent.service.routers.me import me_router
from e2e_agent.service.routers.projects import project_router
from e2e_agent.service.routers.quotas import (
    ARTIFACT_STORAGE_LIMIT,
    CONCURRENT_LIMIT,
    DAILY_WALLTIME_LIMIT,
    MONTHLY_LIMIT,
    check_artifact_storage,
    check_concurrent_jobs,
    check_daily_walltime,
    check_monthly_jobs,
    count_concurrent_jobs,
    count_monthly_jobs,
    get_quota_usage,
    sum_artifact_storage,
    sum_daily_walltime,
)
from e2e_agent.service.routers.schemas import (
    AdminJobListResponse,
    AuditLogEntryResponse,
    AuditLogListResponse,
    CancelResponse,
    CostSummaryResponse,
    EventListResponse,
    EventResponse,
    FeedbackRequest,
    JobCreateRequest,
    JobResponse,
    PRResponse,
    ProjectCreateRequest,
    ProjectResponse,
    QuotaUsageResponse,
    ResumeResponse,
    job_response_from_model,
    project_response_from_model,
)
from e2e_agent.service.routers.stream import stream_router

__all__ = [
    "ARTIFACT_STORAGE_LIMIT",
    "AdminJobListResponse",
    "AuditLogEntryResponse",
    "AuditLogListResponse",
    "CONCURRENT_LIMIT",
    "CancelResponse",
    "CostSummaryResponse",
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
    "QuotaUsageResponse",
    "ResumeResponse",
    "admin_router",
    "check_artifact_storage",
    "check_concurrent_jobs",
    "check_daily_walltime",
    "check_monthly_jobs",
    "count_concurrent_jobs",
    "count_monthly_jobs",
    "get_quota_usage",
    "job_response_from_model",
    "jobs_router",
    "load_user_job",
    "load_user_project",
    "me_router",
    "project_router",
    "project_response_from_model",
    "stream_router",
    "sum_artifact_storage",
    "sum_daily_walltime",
]
```

Update `e2e_agent/service/__init__.py` — add `me_router` import and to `__all__`:

```python
from e2e_agent.service.routers import (
    admin_router,
    jobs_router,
    me_router,
    project_router,
    stream_router,
)

# Add to __all__:
    "me_router",
```

Update `e2e_agent/service/workers/__init__.py` — add crash handler exports:

```python
# Add to imports:
from e2e_agent.service.workers.crash_handler import create_crash_handler
from e2e_agent.service.workers.lifecycle import mark_job_crashed  # alongside existing imports

# Add to __all__:
    "create_crash_handler",
    "mark_job_crashed",
```

- [ ] **Step 4: Run tests to verify green**

Run: `pytest tests/test_api_admin_extended.py -v && pytest tests/ -q --tb=short`
Expected: PASS (all tests)

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/routers/__init__.py e2e_agent/service/__init__.py tests/test_api_admin_extended.py
git commit -m "feat(p3-m6): wire package exports for quotas, admin, me_router"
```

---

### Task 14: Integration test — full quota lifecycle

**Files:**
- Test: `tests/test_api_admin_extended.py` (extend)

- [ ] **Step 1: Write the integration test**

```python
# Append to tests/test_api_admin_extended.py

class TestQuotaLifecycleIntegration:
    async def test_full_quota_enforcement_and_observability(
        self, api_app, api_client, api_user, api_admin
    ):
        """End-to-end: create jobs until blocked, verify audit + quota endpoints."""
        user, user_token = api_user
        admin, admin_token = api_admin

        # Create a project
        resp = await api_client.post(
            "/projects",
            json={
                "git_url": "https://github.com/u/integ",
                "pat": "ghp_test",
                "base_url": "https://integ.test",
            },
            headers=auth_headers(user_token),
        )
        assert resp.status_code == 201
        project_id = resp.json()["id"]

        # Set a low monthly limit for test speed
        api_app.state.config.monthly_job_limit = 2

        # Create 2 jobs (should succeed)
        for _ in range(2):
            resp = await api_client.post(
                f"/projects/{project_id}/jobs",
                json={"mode": "run"},
                headers=auth_headers(user_token),
            )
            assert resp.status_code == 201

        # Third job should be blocked
        resp = await api_client.post(
            f"/projects/{project_id}/jobs",
            json={"mode": "run"},
            headers=auth_headers(user_token),
        )
        assert resp.status_code == 429
        assert "monthly" in resp.json()["detail"]

        # User can see their quota usage
        resp = await api_client.get(
            "/me/quotas", headers=auth_headers(user_token)
        )
        assert resp.status_code == 200
        usage = resp.json()
        assert usage["monthly_jobs"] == 2
        assert usage["monthly_limit"] == 2

        # Admin can see the user's quota usage
        resp = await api_client.get(
            f"/admin/users/{user.id}/quotas",
            headers=auth_headers(admin_token),
        )
        assert resp.status_code == 200
        assert resp.json()["monthly_jobs"] == 2

        # Admin can see the audit log entry for the quota violation
        resp = await api_client.get(
            "/admin/audit",
            params={"action": "quota_monthly_blocked"},
            headers=auth_headers(admin_token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 1
        assert data["entries"][0]["target_id"] == project_id

        # Admin can list all jobs
        resp = await api_client.get(
            "/admin/jobs",
            headers=auth_headers(admin_token),
        )
        assert resp.status_code == 200
        assert resp.json()["total"] >= 2
```

- [ ] **Step 2: Run test to verify it passes**

Run: `pytest tests/test_api_admin_extended.py::TestQuotaLifecycleIntegration -v`
Expected: PASS

- [ ] **Step 3: Run full test suite**

Run: `pytest tests/ -q --tb=short && ruff check . && ruff format --check .`
Expected: All tests PASS, no lint issues

- [ ] **Step 4: Commit**

```bash
git add tests/test_api_admin_extended.py
git commit -m "test(p3-m6): add full quota lifecycle integration test"
```

- [ ] **Step 5: Final lint + full test run**

Run: `pytest -q && ruff check . && ruff format --check .`
Expected: All green
