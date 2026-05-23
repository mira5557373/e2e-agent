# P3.M1 — FastAPI Scaffold Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Scaffold the FastAPI web service backend (`e2e_agent/service/`) with configuration, database models for all 11 spec §9.1 tables, app factory with lifespan, error handling, middleware, dependency injection, and health endpoints.

**Architecture:** New `e2e_agent/service/` subpackage following existing codebase patterns (coordinator, recipes). `ServiceConfig` uses pydantic v2 `ConfigDict(extra="forbid")` for user-facing config. SQLAlchemy 2.0 async ORM with declarative mapped columns for all 11 database tables. FastAPI app factory with lifespan-managed database connections, exception-to-HTTP mapping, request ID middleware, and health/readiness endpoints. Tests use `aiosqlite` in-memory database and `httpx.AsyncClient` with `ASGITransport`.

**Tech Stack:** Python 3.11+, FastAPI ≥0.111, SQLAlchemy 2.0 async, uvicorn, asyncpg (prod), aiosqlite (test), httpx (test), pydantic v2, existing e2e_agent exception/enum infrastructure.

---

## File Structure

```
e2e_agent/
  service/
    __init__.py      -- CREATE: Package exports (ServiceConfig, models, create_app, enums)
    config.py        -- CREATE: ServiceConfig pydantic model with validators
    enums.py         -- CREATE: UserStatus, PATStatus, JobStatus, JobMode, RunStatus,
                        ArtifactKind, RunnerMode (StrEnum)
    database.py      -- CREATE: Base (DeclarativeBase), create_engine_from_url,
                        create_session_factory
    models.py        -- CREATE: All 11 SQLAlchemy models matching spec §9.1
    app.py           -- CREATE: create_app() factory, _lifespan context, run() entry point
    errors.py        -- CREATE: e2e_agent_error_handler, validation_error_handler
    middleware.py     -- CREATE: RequestIDMiddleware (Starlette BaseHTTPMiddleware)
    deps.py          -- CREATE: get_db, get_config FastAPI dependency functions
    health.py        -- CREATE: health_router with /health and /ready endpoints
  exceptions.py      -- MODIFY: add ServiceError

pyproject.toml       -- MODIFY: add [web] optional deps, update [dev] deps

tests/
  test_service_config.py    -- CREATE: ServiceConfig validation tests
  test_service_enums.py     -- CREATE: Service enum value tests
  test_service_database.py  -- CREATE: Engine, session, Base tests
  test_service_models.py    -- CREATE: Schema tests for all 11 models + CRUD + relationships
  test_service_app.py       -- CREATE: App factory + lifespan tests
  test_service_middleware.py -- CREATE: Error handlers + request ID middleware tests
  test_service_health.py    -- CREATE: Health/ready endpoint tests
  test_service_exports.py   -- CREATE: Package __all__ completeness test
```

**Implementation note — import merging:** Several tasks say "Append to `tests/test_*.py`" with new imports. When appending, merge new `import` / `from … import` lines into the **existing import block at the top of the file** — do not paste them inline above the new test class. The appended section shows which imports are needed; the implementer must relocate them.

---

### Task 1: pyproject.toml web extras + test deps

**Files:**
- Modify: `pyproject.toml:22-27`

- [ ] **Step 1: Add web optional dependency group and update dev deps**

Add a `web` extra with FastAPI/SQLAlchemy/Redis dependencies, and add `httpx` + `aiosqlite` to `dev` for testing:

```toml
[project.optional-dependencies]
web = [
    "fastapi>=0.111,<1",
    "uvicorn[standard]>=0.30,<1",
    "sqlalchemy[asyncio]>=2.0,<3",
    "asyncpg>=0.29,<1",
    "redis>=5.0,<6",
]
dev = [
    "pytest>=8.0",
    "pytest-asyncio>=0.23",
    "ruff>=0.5",
    "httpx>=0.27",
    "aiosqlite>=0.20",
]
```

Also add the service entry point to `[project.scripts]`:

```toml
[project.scripts]
e2e-agent = "e2e_agent.cli.main:main"
e2e-agent-service = "e2e_agent.service.app:run"
```

- [ ] **Step 2: Install updated dependencies**

Run: `pip install -e ".[web,dev]"`
Expected: Successful installation of fastapi, uvicorn, sqlalchemy, asyncpg, redis, httpx, aiosqlite

- [ ] **Step 3: Verify imports**

Run: `python -c "import fastapi; import sqlalchemy; import httpx; import aiosqlite; print('OK')"`
Expected: `OK`

- [ ] **Step 4: Commit**

```bash
git add pyproject.toml
git commit -m "chore(p3-m1): add web optional deps and service entry point"
```

---

### Task 2: Service package skeleton + ServiceConfig

**Files:**
- Create: `e2e_agent/service/__init__.py`
- Create: `e2e_agent/service/config.py`
- Create: `tests/test_service_config.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_service_config.py
"""Tests for ServiceConfig validation."""

from __future__ import annotations

import pytest

from e2e_agent.service.config import ServiceConfig


class TestServiceConfigValid:
    def test_minimal_valid_postgres(self):
        cfg = ServiceConfig(
            database_url="postgresql+asyncpg://user:pass@localhost/db",
            secret_key="a" * 32,
        )
        assert cfg.database_url == "postgresql+asyncpg://user:pass@localhost/db"

    def test_minimal_valid_sqlite(self):
        cfg = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="b" * 32,
        )
        assert "sqlite" in cfg.database_url

    def test_defaults(self):
        cfg = ServiceConfig(
            database_url="postgresql+asyncpg://u:p@h/d",
            secret_key="c" * 32,
        )
        assert cfg.redis_url == "redis://localhost:6379/0"
        assert cfg.s3_bucket == "e2e-agent-artifacts"
        assert cfg.s3_region == "us-east-1"
        assert cfg.s3_endpoint is None
        assert cfg.cors_origins == ["http://localhost:3000"]
        assert cfg.max_concurrent_jobs_per_user == 2
        assert cfg.single_tenant is False
        assert cfg.single_tenant_token is None
        assert cfg.debug is False

    def test_single_tenant_with_token(self):
        cfg = ServiceConfig(
            database_url="postgresql+asyncpg://u:p@h/d",
            secret_key="d" * 32,
            single_tenant=True,
            single_tenant_token="my-token",
        )
        assert cfg.single_tenant is True
        assert cfg.single_tenant_token == "my-token"

    def test_custom_cors_origins(self):
        cfg = ServiceConfig(
            database_url="postgresql+asyncpg://u:p@h/d",
            secret_key="e" * 32,
            cors_origins=["https://app.example.com"],
        )
        assert cfg.cors_origins == ["https://app.example.com"]


class TestServiceConfigInvalid:
    def test_database_url_bad_scheme(self):
        with pytest.raises(ValueError, match="scheme"):
            ServiceConfig(database_url="mysql://u:p@h/d", secret_key="a" * 32)

    def test_database_url_missing(self):
        with pytest.raises(ValueError):
            ServiceConfig(secret_key="a" * 32)  # type: ignore[call-arg]

    def test_secret_key_too_short(self):
        with pytest.raises(ValueError, match="32"):
            ServiceConfig(
                database_url="postgresql+asyncpg://u:p@h/d",
                secret_key="short",
            )

    def test_secret_key_missing(self):
        with pytest.raises(ValueError):
            ServiceConfig(database_url="postgresql+asyncpg://u:p@h/d")  # type: ignore[call-arg]

    def test_single_tenant_without_token(self):
        with pytest.raises(ValueError, match="single_tenant_token"):
            ServiceConfig(
                database_url="postgresql+asyncpg://u:p@h/d",
                secret_key="f" * 32,
                single_tenant=True,
            )

    def test_extra_fields_forbidden(self):
        with pytest.raises(ValueError):
            ServiceConfig(
                database_url="postgresql+asyncpg://u:p@h/d",
                secret_key="g" * 32,
                unknown_field="bad",  # type: ignore[call-arg]
            )
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_service_config.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'e2e_agent.service'`

- [ ] **Step 3: Create service package and implement ServiceConfig**

```python
# e2e_agent/service/__init__.py
"""Web service backend for e2e_agent (spec §9)."""
```

```python
# e2e_agent/service/config.py
"""ServiceConfig pydantic model for the web service backend (spec §9.1)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ServiceConfig(BaseModel):
    """Configuration for the e2e-agent web service.

    Validated at startup; loaded from environment or passed directly.
    """

    model_config = ConfigDict(extra="forbid", validate_default=True)

    database_url: str
    redis_url: str = "redis://localhost:6379/0"
    secret_key: str
    s3_bucket: str = "e2e-agent-artifacts"
    s3_region: str = "us-east-1"
    s3_endpoint: str | None = None
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])
    max_concurrent_jobs_per_user: int = 2
    single_tenant: bool = False
    single_tenant_token: str | None = None
    debug: bool = False

    @field_validator("database_url")
    @classmethod
    def _validate_database_url(cls, v: str) -> str:
        allowed_prefixes = ("postgresql+asyncpg://", "sqlite+aiosqlite://")
        if not any(v.startswith(p) for p in allowed_prefixes):
            raise ValueError(
                "database_url must use postgresql+asyncpg:// or sqlite+aiosqlite:// scheme"
            )
        return v

    @field_validator("secret_key")
    @classmethod
    def _validate_secret_key(cls, v: str) -> str:
        if len(v) < 32:
            raise ValueError("secret_key must be at least 32 characters")
        return v

    @model_validator(mode="after")
    def _validate_single_tenant(self) -> ServiceConfig:
        if self.single_tenant and not self.single_tenant_token:
            raise ValueError("single_tenant_token is required when single_tenant=True")
        return self
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_service_config.py -v`
Expected: All 11 tests PASS

- [ ] **Step 5: Lint**

Run: `ruff check e2e_agent/service/ tests/test_service_config.py && ruff format --check e2e_agent/service/ tests/test_service_config.py`
Expected: Clean

- [ ] **Step 6: Commit**

```bash
git add e2e_agent/service/__init__.py e2e_agent/service/config.py tests/test_service_config.py
git commit -m "feat(p3-m1): add ServiceConfig pydantic model"
```

---

### Task 3: ServiceError exception

**Files:**
- Modify: `e2e_agent/exceptions.py`
- Modify: `e2e_agent/__init__.py`
- Create: `tests/test_service_errors.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_service_errors.py
"""Tests for ServiceError exception."""

from __future__ import annotations

from e2e_agent.exceptions import E2eAgentError, ServiceError


class TestServiceError:
    def test_is_e2e_agent_error_subclass(self):
        assert issubclass(ServiceError, E2eAgentError)

    def test_default_status_code(self):
        err = ServiceError("something went wrong")
        assert err.status_code == 500
        assert str(err) == "something went wrong"

    def test_custom_status_code(self):
        err = ServiceError("not found", status_code=404)
        assert err.status_code == 404

    def test_importable_from_root(self):
        from e2e_agent import ServiceError as RootServiceError

        assert RootServiceError is ServiceError
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_service_errors.py -v`
Expected: FAIL — `ImportError: cannot import name 'ServiceError'`

- [ ] **Step 3: Add ServiceError to exceptions.py**

Append to `e2e_agent/exceptions.py` after the `RecipeError` class:

```python
class ServiceError(E2eAgentError):
    """Raised when the web service encounters a request-scoped error."""

    def __init__(self, message: str, status_code: int = 500):
        super().__init__(message)
        self.status_code = status_code
```

- [ ] **Step 4: Add ServiceError to root __init__.py exports**

In `e2e_agent/__init__.py`, add `ServiceError` to the import from `e2e_agent.exceptions` and to `__all__`.

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest tests/test_service_errors.py -v`
Expected: All 4 tests PASS

- [ ] **Step 6: Commit**

```bash
git add e2e_agent/exceptions.py e2e_agent/__init__.py tests/test_service_errors.py
git commit -m "feat(p3-m1): add ServiceError exception with status_code"
```

---

### Task 4: Service enums

**Files:**
- Create: `e2e_agent/service/enums.py`
- Create: `tests/test_service_enums.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_service_enums.py
"""Tests for service-specific enums."""

from __future__ import annotations

from e2e_agent.service.enums import (
    ArtifactKind,
    JobMode,
    JobStatus,
    PATStatus,
    RunStatus,
    RunnerMode,
    UserStatus,
)


class TestUserStatus:
    def test_values(self):
        assert UserStatus.ACTIVE == "active"
        assert UserStatus.SUSPENDED == "suspended"
        assert UserStatus.DELETED == "deleted"

    def test_is_str(self):
        assert isinstance(UserStatus.ACTIVE, str)

    def test_member_count(self):
        assert len(UserStatus) == 3


class TestPATStatus:
    def test_values(self):
        assert PATStatus.VALID == "valid"
        assert PATStatus.INVALID == "invalid"
        assert PATStatus.EXPIRED == "expired"

    def test_member_count(self):
        assert len(PATStatus) == 3


class TestJobStatus:
    def test_values(self):
        assert JobStatus.QUEUED == "queued"
        assert JobStatus.RUNNING == "running"
        assert JobStatus.COMPLETED == "completed"
        assert JobStatus.FAILED == "failed"
        assert JobStatus.CANCELLED == "cancelled"
        assert JobStatus.AWAITING_FEEDBACK == "awaiting_feedback"

    def test_member_count(self):
        assert len(JobStatus) == 6


class TestJobMode:
    def test_values(self):
        assert JobMode.RUN == "run"
        assert JobMode.REPAIR == "repair"
        assert JobMode.EXPLORE == "explore"

    def test_member_count(self):
        assert len(JobMode) == 3


class TestRunStatus:
    def test_values(self):
        assert RunStatus.RUNNING == "running"
        assert RunStatus.PASSED == "passed"
        assert RunStatus.FAILED == "failed"

    def test_member_count(self):
        assert len(RunStatus) == 3


class TestArtifactKind:
    def test_values(self):
        assert ArtifactKind.TRACE == "trace"
        assert ArtifactKind.VIDEO == "video"
        assert ArtifactKind.SCREENSHOT == "screenshot"
        assert ArtifactKind.REPORT == "report"
        assert ArtifactKind.SCREENCAST == "screencast"

    def test_member_count(self):
        assert len(ArtifactKind) == 5


class TestRunnerMode:
    def test_values(self):
        assert RunnerMode.MANAGED == "managed"
        assert RunnerMode.BYO == "byo"

    def test_member_count(self):
        assert len(RunnerMode) == 2
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_service_enums.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'e2e_agent.service.enums'`

- [ ] **Step 3: Implement service enums**

```python
# e2e_agent/service/enums.py
"""Service-specific enums for web service models (spec §9.1)."""

from enum import StrEnum


class UserStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DELETED = "deleted"


class PATStatus(StrEnum):
    VALID = "valid"
    INVALID = "invalid"
    EXPIRED = "expired"


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    AWAITING_FEEDBACK = "awaiting_feedback"


class JobMode(StrEnum):
    RUN = "run"
    REPAIR = "repair"
    EXPLORE = "explore"


class RunStatus(StrEnum):
    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"


class ArtifactKind(StrEnum):
    TRACE = "trace"
    VIDEO = "video"
    SCREENSHOT = "screenshot"
    REPORT = "report"
    SCREENCAST = "screencast"


class RunnerMode(StrEnum):
    MANAGED = "managed"
    BYO = "byo"
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_service_enums.py -v`
Expected: All 21 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/enums.py tests/test_service_enums.py
git commit -m "feat(p3-m1): add service enums for DB models"
```

---

### Task 5: Database foundation

**Files:**
- Create: `e2e_agent/service/database.py`
- Create: `tests/test_service_database.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_service_database.py
"""Tests for database engine and session infrastructure."""

from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from e2e_agent.service.database import Base, create_engine_from_url, create_session_factory


class TestBase:
    def test_has_metadata(self):
        assert hasattr(Base, "metadata")

    def test_is_declarative(self):
        from sqlalchemy.orm import DeclarativeBase

        assert issubclass(Base, DeclarativeBase)


class TestCreateEngineFromUrl:
    async def test_returns_async_engine(self):
        engine = create_engine_from_url("sqlite+aiosqlite:///:memory:")
        assert isinstance(engine, AsyncEngine)
        await engine.dispose()

    async def test_echo_flag(self):
        engine = create_engine_from_url("sqlite+aiosqlite:///:memory:", echo=True)
        assert engine.echo is True
        await engine.dispose()


class TestCreateSessionFactory:
    async def test_produces_async_sessions(self):
        engine = create_engine_from_url("sqlite+aiosqlite:///:memory:")
        factory = create_session_factory(engine)
        async with factory() as session:
            assert isinstance(session, AsyncSession)
        await engine.dispose()

    async def test_expire_on_commit_false(self):
        engine = create_engine_from_url("sqlite+aiosqlite:///:memory:")
        factory = create_session_factory(engine)
        async with factory() as session:
            assert session.expire_on_commit is False
        await engine.dispose()


class TestCreateAll:
    async def test_metadata_create_all_runs(self):
        engine = create_engine_from_url("sqlite+aiosqlite:///:memory:")
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        await engine.dispose()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_service_database.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'e2e_agent.service.database'`

- [ ] **Step 3: Implement database foundation**

```python
# e2e_agent/service/database.py
"""Async SQLAlchemy engine, session factory, and declarative Base (spec §9.1)."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


def create_engine_from_url(url: str, *, echo: bool = False) -> AsyncEngine:
    return create_async_engine(url, echo=echo)


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_service_database.py -v`
Expected: All 6 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/database.py tests/test_service_database.py
git commit -m "feat(p3-m1): add async database engine and session factory"
```

---

### Task 6: Database models — User, PAT, Project

**Files:**
- Create: `e2e_agent/service/models.py`
- Create: `tests/test_service_models.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_service_models.py
"""Tests for SQLAlchemy database models (spec §9.1 schema)."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from e2e_agent.service.database import Base
from e2e_agent.service.models import PAT, Project, User


@pytest.fixture
async def model_engine():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
async def model_session(model_engine):
    factory = async_sessionmaker(model_engine, expire_on_commit=False)
    async with factory() as session:
        yield session


class TestUserSchema:
    def test_table_name(self):
        assert User.__tablename__ == "users"

    def test_columns(self):
        cols = {c.name for c in User.__table__.columns}
        assert cols == {
            "id", "email", "password_hash", "mfa_secret",
            "created_at", "status", "telemetry_opt_in",
        }

    def test_email_unique(self):
        assert User.__table__.c.email.unique

    def test_email_indexed(self):
        assert User.__table__.c.email.index

    async def test_create_user(self, model_session):
        user = User(email="test@example.com", password_hash="hashed")
        model_session.add(user)
        await model_session.commit()
        result = await model_session.execute(select(User))
        fetched = result.scalar_one()
        assert fetched.email == "test@example.com"
        assert isinstance(fetched.id, uuid.UUID)
        assert fetched.status == "active"
        assert fetched.telemetry_opt_in is False
        assert fetched.mfa_secret is None


class TestProjectSchema:
    def test_table_name(self):
        assert Project.__tablename__ == "projects"

    def test_columns(self):
        cols = {c.name for c in Project.__table__.columns}
        assert cols == {
            "id", "user_id", "git_url", "base_url",
            "runner_mode", "network_policy", "redaction_policy", "created_at",
        }

    def test_user_fk(self):
        fks = {fk.column.table.name for fk in Project.__table__.c.user_id.foreign_keys}
        assert "users" in fks

    async def test_create_project(self, model_session):
        user = User(email="owner@example.com", password_hash="hashed")
        model_session.add(user)
        await model_session.flush()
        project = Project(
            user_id=user.id,
            git_url="https://github.com/test/repo",
            base_url="http://localhost:3000",
        )
        model_session.add(project)
        await model_session.commit()
        result = await model_session.execute(select(Project))
        fetched = result.scalar_one()
        assert fetched.runner_mode == "managed"


class TestPATSchema:
    def test_table_name(self):
        assert PAT.__tablename__ == "pats"

    def test_columns(self):
        cols = {c.name for c in PAT.__table__.columns}
        assert cols == {
            "id", "user_id", "project_id", "ciphertext", "key_id",
            "scope_validated", "last_probed", "expires_at", "status",
        }

    def test_user_fk(self):
        fks = {fk.column.table.name for fk in PAT.__table__.c.user_id.foreign_keys}
        assert "users" in fks

    def test_project_fk(self):
        fks = {fk.column.table.name for fk in PAT.__table__.c.project_id.foreign_keys}
        assert "projects" in fks

    async def test_create_pat(self, model_session):
        user = User(email="pat@example.com", password_hash="h")
        model_session.add(user)
        await model_session.flush()
        project = Project(
            user_id=user.id,
            git_url="https://github.com/t/r",
            base_url="http://localhost:3000",
        )
        model_session.add(project)
        await model_session.flush()
        pat = PAT(
            user_id=user.id,
            project_id=project.id,
            ciphertext="encrypted-data",
            key_id="key-001",
        )
        model_session.add(pat)
        await model_session.commit()
        result = await model_session.execute(select(PAT))
        fetched = result.scalar_one()
        assert fetched.status == "valid"
        assert fetched.scope_validated is False
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_service_models.py::TestUserSchema -v`
Expected: FAIL — `ImportError: cannot import name 'User' from 'e2e_agent.service.models'`

- [ ] **Step 3: Implement User, Project, PAT models**

```python
# e2e_agent/service/models.py
"""SQLAlchemy models for all spec §9.1 database tables."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func
from sqlalchemy.types import JSON

from e2e_agent.service.database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(Text)
    mfa_secret: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    status: Mapped[str] = mapped_column(String(20), default="active")
    telemetry_opt_in: Mapped[bool] = mapped_column(default=False)

    projects: Mapped[list[Project]] = relationship(back_populates="user")
    pats: Mapped[list[PAT]] = relationship(back_populates="user")


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    git_url: Mapped[str] = mapped_column(Text)
    base_url: Mapped[str] = mapped_column(Text)
    runner_mode: Mapped[str] = mapped_column(String(20), default="managed")
    network_policy: Mapped[dict | None] = mapped_column(JSON, default=None)
    redaction_policy: Mapped[dict | None] = mapped_column(JSON, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    user: Mapped[User] = relationship(back_populates="projects")
    pats: Mapped[list[PAT]] = relationship(back_populates="project")


class PAT(Base):
    __tablename__ = "pats"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id"), index=True)
    ciphertext: Mapped[str] = mapped_column(Text)
    key_id: Mapped[str] = mapped_column(String(64))
    scope_validated: Mapped[bool] = mapped_column(default=False)
    last_probed: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    status: Mapped[str] = mapped_column(String(20), default="valid")

    user: Mapped[User] = relationship(back_populates="pats")
    project: Mapped[Project] = relationship(back_populates="pats")
```

**Note:** Relationships to models defined in later tasks (Job, KnowledgeEntryRow) are intentionally omitted here and added in the task that defines the target model. This avoids SQLAlchemy mapper configuration errors from undefined forward references.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_service_models.py -v`
Expected: All 14 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/models.py tests/test_service_models.py
git commit -m "feat(p3-m1): add User, Project, PAT database models"
```

---

### Task 7: Database models — Job, Flow, Run

**Files:**
- Modify: `e2e_agent/service/models.py`
- Modify: `tests/test_service_models.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_service_models.py`:

```python
from e2e_agent.service.models import Flow, Job, Run


class TestJobSchema:
    def test_table_name(self):
        assert Job.__tablename__ == "jobs"

    def test_columns(self):
        cols = {c.name for c in Job.__table__.columns}
        assert cols == {
            "id", "project_id", "mode", "status", "prompt", "scope",
            "force_rerun", "sandbox_id", "created_at", "completed_at",
        }

    def test_project_fk(self):
        fks = {fk.column.table.name for fk in Job.__table__.c.project_id.foreign_keys}
        assert "projects" in fks

    async def test_create_job(self, model_session):
        user = User(email="job-owner@example.com", password_hash="h")
        model_session.add(user)
        await model_session.flush()
        project = Project(
            user_id=user.id,
            git_url="https://github.com/t/r",
            base_url="http://localhost:3000",
        )
        model_session.add(project)
        await model_session.flush()
        job = Job(project_id=project.id, mode="run")
        model_session.add(job)
        await model_session.commit()
        result = await model_session.execute(select(Job))
        fetched = result.scalar_one()
        assert fetched.status == "queued"
        assert fetched.force_rerun is False


class TestFlowSchema:
    def test_table_name(self):
        assert Flow.__tablename__ == "flows"

    def test_columns(self):
        cols = {c.name for c in Flow.__table__.columns}
        assert cols == {
            "id", "job_id", "priority", "role", "route",
            "intent_hash", "payload_json",
        }

    def test_job_fk(self):
        fks = {fk.column.table.name for fk in Flow.__table__.c.job_id.foreign_keys}
        assert "jobs" in fks


class TestRunSchema:
    def test_table_name(self):
        assert Run.__tablename__ == "runs"

    def test_columns(self):
        cols = {c.name for c in Run.__table__.columns}
        assert cols == {
            "id", "job_id", "flow_id", "status", "iterations",
            "cost_tokens", "cost_usd", "final_path", "started_at", "completed_at",
        }

    def test_job_fk(self):
        fks = {fk.column.table.name for fk in Run.__table__.c.job_id.foreign_keys}
        assert "jobs" in fks

    def test_flow_fk(self):
        fks = {fk.column.table.name for fk in Run.__table__.c.flow_id.foreign_keys}
        assert "flows" in fks
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_service_models.py::TestJobSchema::test_table_name -v`
Expected: FAIL — `ImportError: cannot import name 'Job'`

- [ ] **Step 3: Append Job, Flow, Run models to models.py**

Append to `e2e_agent/service/models.py`:

```python
class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id"), index=True)
    mode: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="queued")
    prompt: Mapped[str | None] = mapped_column(Text, default=None)
    scope: Mapped[dict | None] = mapped_column(JSON, default=None)
    force_rerun: Mapped[bool] = mapped_column(default=False)
    sandbox_id: Mapped[str | None] = mapped_column(String(64), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)

    project: Mapped[Project] = relationship(back_populates="jobs")
    runs: Mapped[list[Run]] = relationship(back_populates="job")
    flows: Mapped[list[Flow]] = relationship(back_populates="job")


class Flow(Base):
    __tablename__ = "flows"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id"), index=True)
    priority: Mapped[int] = mapped_column(default=0)
    role: Mapped[str] = mapped_column(String(20))
    route: Mapped[str] = mapped_column(Text)
    intent_hash: Mapped[str] = mapped_column(String(64))
    payload_json: Mapped[dict | None] = mapped_column(JSON, default=None)

    job: Mapped[Job] = relationship(back_populates="flows")


class Run(Base):
    __tablename__ = "runs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id"), index=True)
    flow_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("flows.id"), default=None
    )
    status: Mapped[str] = mapped_column(String(20), default="running")
    iterations: Mapped[int] = mapped_column(default=0)
    cost_tokens: Mapped[int] = mapped_column(default=0)
    cost_usd: Mapped[float] = mapped_column(default=0.0)
    final_path: Mapped[str | None] = mapped_column(Text, default=None)
    started_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)

    job: Mapped[Job] = relationship(back_populates="runs")
```

Also add the `Project.jobs` relationship to the existing `Project` class in `models.py`. Insert after `Project.pats`:

```python
    jobs: Mapped[list[Job]] = relationship(back_populates="project")
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_service_models.py -v -k "Job or Flow or Run"`
Expected: All 10 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/models.py tests/test_service_models.py
git commit -m "feat(p3-m1): add Job, Flow, Run database models"
```

---

### Task 8: Database models — EventRow, KnowledgeEntryRow, ArtifactMeta, CostEvent, AuditLog

**Files:**
- Modify: `e2e_agent/service/models.py`
- Modify: `tests/test_service_models.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_service_models.py`:

```python
from e2e_agent.service.models import (
    ArtifactMeta,
    AuditLog,
    CostEvent,
    EventRow,
    KnowledgeEntryRow,
)


class TestEventRowSchema:
    def test_table_name(self):
        assert EventRow.__tablename__ == "events"

    def test_columns(self):
        cols = {c.name for c in EventRow.__table__.columns}
        assert cols == {
            "id", "job_id", "seq", "event_id", "parent_event_id",
            "type", "payload_json", "created_at",
        }

    def test_job_fk(self):
        fks = {fk.column.table.name for fk in EventRow.__table__.c.job_id.foreign_keys}
        assert "jobs" in fks

    def test_event_id_unique(self):
        assert EventRow.__table__.c.event_id.unique


class TestKnowledgeEntryRowSchema:
    def test_table_name(self):
        assert KnowledgeEntryRow.__tablename__ == "knowledge_entries"

    def test_columns(self):
        cols = {c.name for c in KnowledgeEntryRow.__table__.columns}
        assert cols == {
            "id", "project_id", "kind", "file_path", "sha",
            "version_counter", "payload_json", "encrypted",
        }

    def test_project_fk(self):
        fks = {
            fk.column.table.name
            for fk in KnowledgeEntryRow.__table__.c.project_id.foreign_keys
        }
        assert "projects" in fks

    def test_composite_unique_index(self):
        idx_names = {idx.name for idx in KnowledgeEntryRow.__table__.indexes}
        assert "ix_ke_project_kind_path" in idx_names


class TestArtifactMetaSchema:
    def test_table_name(self):
        assert ArtifactMeta.__tablename__ == "artifacts_meta"

    def test_columns(self):
        cols = {c.name for c in ArtifactMeta.__table__.columns}
        assert cols == {
            "id", "job_id", "kind", "s3_key", "sha256",
            "size_bytes", "content_type", "retention_until",
        }

    def test_job_fk(self):
        fks = {fk.column.table.name for fk in ArtifactMeta.__table__.c.job_id.foreign_keys}
        assert "jobs" in fks


class TestCostEventSchema:
    def test_table_name(self):
        assert CostEvent.__tablename__ == "cost_events"

    def test_columns(self):
        cols = {c.name for c in CostEvent.__table__.columns}
        assert cols == {
            "id", "job_id", "tokens", "usd",
            "sandbox_cpu_seconds", "storage_bytes", "recorded_at",
        }

    def test_job_fk(self):
        fks = {fk.column.table.name for fk in CostEvent.__table__.c.job_id.foreign_keys}
        assert "jobs" in fks


class TestAuditLogSchema:
    def test_table_name(self):
        assert AuditLog.__tablename__ == "audit_log"

    def test_columns(self):
        cols = {c.name for c in AuditLog.__table__.columns}
        assert cols == {
            "id", "actor_id", "action", "target_id",
            "payload_json", "created_at",
        }

    def test_actor_fk(self):
        fks = {fk.column.table.name for fk in AuditLog.__table__.c.actor_id.foreign_keys}
        assert "users" in fks


class TestAllTablesComplete:
    EXPECTED_TABLES = {
        "users", "pats", "projects", "jobs", "runs", "flows",
        "events", "knowledge_entries", "artifacts_meta", "cost_events", "audit_log",
    }

    def test_table_count(self):
        assert len(Base.metadata.tables) == 11

    def test_all_table_names(self):
        assert set(Base.metadata.tables.keys()) == self.EXPECTED_TABLES

    async def test_create_all_tables(self, model_engine):
        from sqlalchemy import text

        async with model_engine.connect() as conn:
            result = await conn.execute(
                text("SELECT name FROM sqlite_master WHERE type='table'")
            )
            tables = {row[0] for row in result.fetchall()}
        assert self.EXPECTED_TABLES.issubset(tables)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_service_models.py::TestEventRowSchema::test_table_name -v`
Expected: FAIL — `ImportError: cannot import name 'EventRow'`

- [ ] **Step 3: Append remaining 5 models to models.py**

Append to `e2e_agent/service/models.py`:

```python
class EventRow(Base):
    __tablename__ = "events"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id"), index=True)
    seq: Mapped[int] = mapped_column()
    event_id: Mapped[str] = mapped_column(String(26), unique=True)
    parent_event_id: Mapped[str | None] = mapped_column(String(26), default=None)
    type: Mapped[str] = mapped_column(String(50))
    payload_json: Mapped[dict | None] = mapped_column(JSON, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    job: Mapped[Job] = relationship(back_populates="events")


class KnowledgeEntryRow(Base):
    __tablename__ = "knowledge_entries"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id"), index=True)
    kind: Mapped[str] = mapped_column(String(40))
    file_path: Mapped[str] = mapped_column(Text)
    sha: Mapped[str] = mapped_column(String(64))
    version_counter: Mapped[int] = mapped_column(default=1)
    payload_json: Mapped[dict | None] = mapped_column(JSON, default=None)
    encrypted: Mapped[bool] = mapped_column(default=False)

    project: Mapped[Project] = relationship(back_populates="knowledge_entries")

    __table_args__ = (
        Index("ix_ke_project_kind_path", "project_id", "kind", "file_path", unique=True),
    )


class ArtifactMeta(Base):
    __tablename__ = "artifacts_meta"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    s3_key: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column()
    content_type: Mapped[str] = mapped_column(String(128))
    retention_until: Mapped[datetime | None] = mapped_column(DateTime, default=None)

    job: Mapped[Job] = relationship(back_populates="artifacts")


class CostEvent(Base):
    __tablename__ = "cost_events"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id"), index=True)
    tokens: Mapped[int] = mapped_column(default=0)
    usd: Mapped[float] = mapped_column(default=0.0)
    sandbox_cpu_seconds: Mapped[float] = mapped_column(default=0.0)
    storage_bytes: Mapped[int] = mapped_column(default=0)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    job: Mapped[Job] = relationship(back_populates="cost_events")


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    action: Mapped[str] = mapped_column(String(50))
    target_id: Mapped[str] = mapped_column(String(64))
    payload_json: Mapped[dict | None] = mapped_column(JSON, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
```

Also add `Index` to the imports at the top of `models.py` (needed by `KnowledgeEntryRow.__table_args__`):

```python
from sqlalchemy import DateTime, ForeignKey, Index, String, Text
```

Also add the deferred relationships to existing model classes in `models.py`:

1. Add to `Project` (after `jobs`): `knowledge_entries: Mapped[list[KnowledgeEntryRow]] = relationship(back_populates="project")`
2. Add to `Job` (after `flows`): `events: Mapped[list[EventRow]] = relationship(back_populates="job")`
3. Add to `Job`: `artifacts: Mapped[list[ArtifactMeta]] = relationship(back_populates="job")`
4. Add to `Job`: `cost_events: Mapped[list[CostEvent]] = relationship(back_populates="job")`

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_service_models.py -v`
Expected: All model tests PASS (schema + CRUD + completeness)

- [ ] **Step 5: Lint**

Run: `ruff check e2e_agent/service/models.py && ruff format --check e2e_agent/service/models.py`
Expected: Clean

- [ ] **Step 6: Commit**

```bash
git add e2e_agent/service/models.py tests/test_service_models.py
git commit -m "feat(p3-m1): add EventRow, KnowledgeEntryRow, ArtifactMeta, CostEvent, AuditLog models"
```

---

### Task 9: Model relationship navigation tests

**Files:**
- Modify: `tests/test_service_models.py`

- [ ] **Step 1: Write relationship navigation tests**

Append to `tests/test_service_models.py`:

```python
class TestRelationshipNavigation:
    async def test_user_to_projects(self, model_session):
        user = User(email="nav-user@example.com", password_hash="h")
        model_session.add(user)
        await model_session.flush()
        p1 = Project(
            user_id=user.id, git_url="https://github.com/a/b", base_url="http://localhost:3000"
        )
        p2 = Project(
            user_id=user.id, git_url="https://github.com/c/d", base_url="http://localhost:3001"
        )
        model_session.add_all([p1, p2])
        await model_session.commit()
        await model_session.refresh(user, ["projects"])
        assert len(user.projects) == 2

    async def test_project_to_user(self, model_session):
        user = User(email="nav-owner@example.com", password_hash="h")
        model_session.add(user)
        await model_session.flush()
        project = Project(
            user_id=user.id, git_url="https://github.com/e/f", base_url="http://localhost:3000"
        )
        model_session.add(project)
        await model_session.commit()
        await model_session.refresh(project, ["user"])
        assert project.user.email == "nav-owner@example.com"

    async def test_job_to_runs(self, model_session):
        user = User(email="nav-job@example.com", password_hash="h")
        model_session.add(user)
        await model_session.flush()
        project = Project(
            user_id=user.id, git_url="https://github.com/g/h", base_url="http://localhost:3000"
        )
        model_session.add(project)
        await model_session.flush()
        job = Job(project_id=project.id, mode="run")
        model_session.add(job)
        await model_session.flush()
        run = Run(job_id=job.id)
        model_session.add(run)
        await model_session.commit()
        await model_session.refresh(job, ["runs"])
        assert len(job.runs) == 1

    async def test_job_to_events(self, model_session):
        user = User(email="nav-evt@example.com", password_hash="h")
        model_session.add(user)
        await model_session.flush()
        project = Project(
            user_id=user.id, git_url="https://github.com/i/j", base_url="http://localhost:3000"
        )
        model_session.add(project)
        await model_session.flush()
        job = Job(project_id=project.id, mode="run")
        model_session.add(job)
        await model_session.flush()
        evt = EventRow(
            job_id=job.id, seq=1, event_id="01ABCDEFGHIJKLMNOPQRSTUVWX", type="JobStarted"
        )
        model_session.add(evt)
        await model_session.commit()
        await model_session.refresh(job, ["events"])
        assert len(job.events) == 1
        assert job.events[0].type == "JobStarted"
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest tests/test_service_models.py::TestRelationshipNavigation -v`
Expected: All 4 tests PASS

- [ ] **Step 3: Commit**

```bash
git add tests/test_service_models.py
git commit -m "test(p3-m1): add model relationship navigation tests"
```

---

### Task 10: App factory + lifespan

**Files:**
- Create: `e2e_agent/service/app.py`
- Create: `tests/test_service_app.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_service_app.py
"""Tests for FastAPI app factory and lifespan."""

from __future__ import annotations

import pytest
from fastapi import FastAPI

from e2e_agent.service.app import create_app
from e2e_agent.service.config import ServiceConfig


def _test_config() -> ServiceConfig:
    return ServiceConfig(
        database_url="sqlite+aiosqlite:///:memory:",
        secret_key="test-secret-key-for-unit-tests-only!",
    )


class TestCreateApp:
    def test_returns_fastapi_instance(self):
        app = create_app(_test_config())
        assert isinstance(app, FastAPI)

    def test_app_title(self):
        app = create_app(_test_config())
        assert app.title == "e2e-agent-service"

    def test_config_stored_on_state(self):
        config = _test_config()
        app = create_app(config)
        assert app.state.config is config

    def test_health_routes_registered(self):
        app = create_app(_test_config())
        paths = {route.path for route in app.routes}
        assert "/health" in paths
        assert "/ready" in paths

    def test_openapi_schema_generated(self):
        app = create_app(_test_config())
        schema = app.openapi()
        assert "/health" in schema["paths"]
        assert "/ready" in schema["paths"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_service_app.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'e2e_agent.service.app'`

- [ ] **Step 3: Implement app factory**

```python
# e2e_agent/service/app.py
"""FastAPI application factory and lifespan management (spec §9)."""

from __future__ import annotations

from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware

from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.database import create_engine_from_url, create_session_factory
from e2e_agent.service.errors import register_error_handlers
from e2e_agent.service.health import health_router
from e2e_agent.service.middleware import RequestIDMiddleware


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    config: ServiceConfig = app.state.config
    engine = create_engine_from_url(config.database_url, echo=config.debug)
    app.state.engine = engine
    app.state.session_factory = create_session_factory(engine)
    yield
    await engine.dispose()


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
    register_error_handlers(app)
    app.include_router(health_router)
    return app


def run() -> None:
    """Entry point for ``e2e-agent-service`` console script."""
    import uvicorn

    uvicorn.run(
        "e2e_agent.service.app:create_app",
        factory=True,
        host="0.0.0.0",
        port=8000,
    )
```

**Note:** This imports `errors`, `health`, and `middleware` modules that are created in Tasks 11–12. Create stub versions first so this file parses cleanly:

Stub `e2e_agent/service/errors.py`:
```python
def register_error_handlers(app):
    pass
```

Stub `e2e_agent/service/health.py`:
```python
from fastapi import APIRouter
health_router = APIRouter(tags=["health"])

@health_router.get("/health")
async def health():
    return {"status": "ok"}

@health_router.get("/ready")
async def ready():
    return {"status": "ready"}
```

Stub `e2e_agent/service/middleware.py`:
```python
from starlette.middleware.base import BaseHTTPMiddleware

class RequestIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        return await call_next(request)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_service_app.py -v`
Expected: All 5 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/app.py e2e_agent/service/errors.py e2e_agent/service/health.py e2e_agent/service/middleware.py tests/test_service_app.py
git commit -m "feat(p3-m1): add FastAPI app factory with lifespan"
```

---

### Task 11: Error handlers

**Files:**
- Modify: `e2e_agent/service/errors.py` (replace stub)
- Create: `tests/test_service_middleware.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_service_middleware.py
"""Tests for error handlers and request ID middleware."""

from __future__ import annotations

import pytest
import httpx
from fastapi import FastAPI, APIRouter

from e2e_agent.exceptions import ConfigError, E2eAgentError, ServiceError
from e2e_agent.service.errors import register_error_handlers


def _make_app_with_error_routes() -> FastAPI:
    app = FastAPI()
    register_error_handlers(app)
    router = APIRouter()

    @router.get("/raise-service-error")
    async def raise_service_error():
        raise ServiceError("not found", status_code=404)

    @router.get("/raise-config-error")
    async def raise_config_error():
        raise ConfigError("bad config")

    @router.get("/raise-base-error")
    async def raise_base_error():
        raise E2eAgentError("generic agent error")

    @router.get("/raise-validation-error")
    async def raise_validation_error():
        from pydantic import BaseModel

        class M(BaseModel):
            x: int

        M.model_validate({"x": "not-an-int"})

    app.include_router(router)
    return app


@pytest.fixture
async def error_client():
    app = _make_app_with_error_routes()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


class TestServiceErrorHandler:
    async def test_service_error_status_code(self, error_client):
        resp = await error_client.get("/raise-service-error")
        assert resp.status_code == 404

    async def test_service_error_body(self, error_client):
        resp = await error_client.get("/raise-service-error")
        body = resp.json()
        assert body["error"] == "not found"
        assert body["type"] == "ServiceError"

    async def test_config_error_422(self, error_client):
        resp = await error_client.get("/raise-config-error")
        assert resp.status_code == 422
        assert resp.json()["type"] == "ConfigError"

    async def test_base_error_500(self, error_client):
        resp = await error_client.get("/raise-base-error")
        assert resp.status_code == 500
        assert resp.json()["type"] == "E2eAgentError"

    async def test_validation_error_422(self, error_client):
        resp = await error_client.get("/raise-validation-error")
        assert resp.status_code == 422
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_service_middleware.py::TestServiceErrorHandler -v`
Expected: FAIL — error handlers are stubs, status codes default to 500

- [ ] **Step 3: Implement error handlers**

Replace `e2e_agent/service/errors.py`:

```python
# e2e_agent/service/errors.py
"""FastAPI exception handlers mapping e2e_agent errors to HTTP responses."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from e2e_agent.exceptions import ConfigError, E2eAgentError, ServiceError


async def _service_error_handler(request: Request, exc: ServiceError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": str(exc), "type": type(exc).__name__},
    )


async def _config_error_handler(request: Request, exc: ConfigError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={"error": str(exc), "type": "ConfigError"},
    )


async def _e2e_agent_error_handler(
    request: Request, exc: E2eAgentError
) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"error": str(exc), "type": type(exc).__name__},
    )


async def _validation_error_handler(
    request: Request, exc: ValidationError
) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={"error": str(exc), "type": "ValidationError"},
    )


def register_error_handlers(app: FastAPI) -> None:
    # Specific subclasses first — Starlette matches in registration order via isinstance.
    app.add_exception_handler(ServiceError, _service_error_handler)
    app.add_exception_handler(ConfigError, _config_error_handler)
    app.add_exception_handler(E2eAgentError, _e2e_agent_error_handler)
    app.add_exception_handler(ValidationError, _validation_error_handler)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_service_middleware.py::TestServiceErrorHandler -v`
Expected: All 5 tests PASS

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/errors.py tests/test_service_middleware.py
git commit -m "feat(p3-m1): add error handlers mapping exceptions to HTTP responses"
```

---

### Task 12: Request ID middleware

**Files:**
- Modify: `e2e_agent/service/middleware.py` (replace stub)
- Modify: `tests/test_service_middleware.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_service_middleware.py`:

```python
from e2e_agent.service.middleware import RequestIDMiddleware


def _make_echo_app() -> FastAPI:
    from e2e_agent.service.middleware import RequestIDMiddleware
    from fastapi import Request

    app = FastAPI()
    app.add_middleware(RequestIDMiddleware)

    @app.get("/echo-request-id")
    async def echo(request: Request):
        return {"request_id": request.state.request_id}

    return app


@pytest.fixture
async def middleware_client():
    transport = httpx.ASGITransport(app=_make_echo_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


class TestRequestIDMiddleware:
    async def test_generates_request_id(self, middleware_client):
        resp = await middleware_client.get("/echo-request-id")
        assert resp.status_code == 200
        assert "X-Request-ID" in resp.headers
        assert len(resp.headers["X-Request-ID"]) > 0

    async def test_preserves_provided_request_id(self, middleware_client):
        resp = await middleware_client.get(
            "/echo-request-id", headers={"X-Request-ID": "my-custom-id"}
        )
        assert resp.headers["X-Request-ID"] == "my-custom-id"
        assert resp.json()["request_id"] == "my-custom-id"

    async def test_request_id_on_state(self, middleware_client):
        resp = await middleware_client.get("/echo-request-id")
        body = resp.json()
        assert body["request_id"] == resp.headers["X-Request-ID"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_service_middleware.py::TestRequestIDMiddleware -v`
Expected: FAIL — stub middleware doesn't set request_id or headers

- [ ] **Step 3: Implement RequestIDMiddleware**

Replace `e2e_agent/service/middleware.py`:

```python
# e2e_agent/service/middleware.py
"""Request ID middleware for tracing and logging."""

from __future__ import annotations

import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response


class RequestIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:  # type: ignore[override]
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_service_middleware.py -v`
Expected: All 8 tests PASS (5 error handler + 3 middleware)

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/service/middleware.py tests/test_service_middleware.py
git commit -m "feat(p3-m1): add RequestIDMiddleware for request tracing"
```

---

### Task 13: Dependency injection + health endpoints

**Files:**
- Create: `e2e_agent/service/deps.py`
- Modify: `e2e_agent/service/health.py` (replace stub)
- Create: `tests/test_service_health.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_service_health.py
"""Tests for health and readiness endpoints."""

from __future__ import annotations

import pytest
import httpx
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from e2e_agent.service.app import create_app
from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.database import Base, create_session_factory


@pytest.fixture
async def health_engine():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
async def health_app(health_engine):
    config = ServiceConfig(
        database_url="sqlite+aiosqlite:///:memory:",
        secret_key="health-test-secret-key-32-chars!!",
    )
    app = create_app(config)
    app.state.engine = health_engine
    app.state.session_factory = create_session_factory(health_engine)
    return app


@pytest.fixture
async def health_client(health_app):
    transport = httpx.ASGITransport(app=health_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


class TestHealthEndpoint:
    async def test_health_ok(self, health_client):
        resp = await health_client.get("/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}

    async def test_health_no_db_required(self, health_client):
        resp = await health_client.get("/health")
        assert resp.status_code == 200


class TestReadyEndpoint:
    async def test_ready_ok(self, health_client):
        resp = await health_client.get("/ready")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ready"

    async def test_ready_checks_db(self, health_client):
        resp = await health_client.get("/ready")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ready"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_service_health.py -v`
Expected: FAIL — stub health router doesn't have DB dependency

- [ ] **Step 3: Implement dependency injection**

```python
# e2e_agent/service/deps.py
"""FastAPI dependency injection functions."""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.config import ServiceConfig


async def get_config(request: Request) -> ServiceConfig:
    return request.app.state.config


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.session_factory() as session:
        yield session
```

- [ ] **Step 4: Implement health endpoints with DB dependency**

Replace `e2e_agent/service/health.py`:

```python
# e2e_agent/service/health.py
"""Health and readiness endpoints (spec §9.2 operational)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.deps import get_db

health_router = APIRouter(tags=["health"])


@health_router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@health_router.get("/ready")
async def ready(db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    await db.execute(text("SELECT 1"))
    return {"status": "ready"}
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest tests/test_service_health.py -v`
Expected: All 4 tests PASS

- [ ] **Step 6: Commit**

```bash
git add e2e_agent/service/deps.py e2e_agent/service/health.py tests/test_service_health.py
git commit -m "feat(p3-m1): add dependency injection and health/ready endpoints"
```

---

### Task 14: Package exports + integration smoke test

**Files:**
- Modify: `e2e_agent/service/__init__.py`
- Create: `tests/test_service_exports.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_service_exports.py
"""Tests for service package exports and integration smoke."""

from __future__ import annotations

import pytest
import httpx
from sqlalchemy.ext.asyncio import create_async_engine

from e2e_agent.service.database import Base, create_session_factory


class TestPackageExports:
    def test_all_config_exports(self):
        from e2e_agent.service import ServiceConfig

        assert ServiceConfig is not None

    def test_all_enum_exports(self):
        from e2e_agent.service import (
            ArtifactKind,
            JobMode,
            JobStatus,
            PATStatus,
            RunStatus,
            RunnerMode,
            UserStatus,
        )

        assert len(JobStatus) == 6

    def test_all_model_exports(self):
        from e2e_agent.service import (
            ArtifactMeta,
            AuditLog,
            CostEvent,
            EventRow,
            Flow,
            Job,
            KnowledgeEntryRow,
            PAT,
            Project,
            Run,
            User,
        )

        assert User.__tablename__ == "users"

    def test_app_factory_exports(self):
        from e2e_agent.service import create_app

        assert callable(create_app)

    def test_database_exports(self):
        from e2e_agent.service import Base, create_engine_from_url, create_session_factory

        assert Base is not None

    def test_all_list_complete(self):
        import e2e_agent.service as svc

        assert hasattr(svc, "__all__")
        expected = {
            "ServiceConfig",
            "UserStatus", "PATStatus", "JobStatus", "JobMode", "RunStatus",
            "ArtifactKind", "RunnerMode",
            "Base", "create_engine_from_url", "create_session_factory",
            "User", "Project", "PAT", "Job", "Flow", "Run",
            "EventRow", "KnowledgeEntryRow", "ArtifactMeta", "CostEvent", "AuditLog",
            "create_app",
        }
        assert expected == set(svc.__all__)


class TestIntegrationSmoke:
    async def test_full_app_health_check(self):
        from e2e_agent.service import ServiceConfig, create_app

        config = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="integration-test-secret-key-32ch!",
        )
        app = create_app(config)
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        app.state.engine = engine
        app.state.session_factory = create_session_factory(engine)

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            health = await client.get("/health")
            assert health.status_code == 200
            assert health.json()["status"] == "ok"

            ready = await client.get("/ready")
            assert ready.status_code == 200
            assert ready.json()["status"] == "ready"

            assert "X-Request-ID" in health.headers

        await engine.dispose()

    async def test_error_handling_wired(self):
        from e2e_agent.service import ServiceConfig, create_app

        config = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="integration-test-secret-key-32ch!",
        )
        app = create_app(config)

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/nonexistent")
            assert resp.status_code == 404
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_service_exports.py -v`
Expected: FAIL — `e2e_agent.service.__all__` not defined yet

- [ ] **Step 3: Implement package exports**

Replace `e2e_agent/service/__init__.py`:

```python
# e2e_agent/service/__init__.py
"""Web service backend for e2e_agent (spec §9)."""

from e2e_agent.service.app import create_app
from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.database import Base, create_engine_from_url, create_session_factory
from e2e_agent.service.enums import (
    ArtifactKind,
    JobMode,
    JobStatus,
    PATStatus,
    RunStatus,
    RunnerMode,
    UserStatus,
)
from e2e_agent.service.models import (
    ArtifactMeta,
    AuditLog,
    CostEvent,
    EventRow,
    Flow,
    Job,
    KnowledgeEntryRow,
    PAT,
    Project,
    Run,
    User,
)

__all__ = [
    "ArtifactKind",
    "ArtifactMeta",
    "AuditLog",
    "Base",
    "CostEvent",
    "EventRow",
    "Flow",
    "Job",
    "JobMode",
    "JobStatus",
    "KnowledgeEntryRow",
    "PAT",
    "PATStatus",
    "Project",
    "Run",
    "RunStatus",
    "RunnerMode",
    "ServiceConfig",
    "User",
    "UserStatus",
    "create_app",
    "create_engine_from_url",
    "create_session_factory",
]
```

- [ ] **Step 4: Run all service tests to verify everything passes**

Run: `pytest tests/test_service_*.py -v`
Expected: ALL service tests PASS

- [ ] **Step 5: Run full test suite**

Run: `pytest -q`
Expected: All tests PASS (existing + new service tests)

- [ ] **Step 6: Lint**

Run: `ruff check e2e_agent/service/ tests/test_service_*.py && ruff format --check e2e_agent/service/ tests/test_service_*.py`
Expected: Clean

- [ ] **Step 7: Commit**

```bash
git add e2e_agent/service/__init__.py tests/test_service_exports.py
git commit -m "feat(p3-m1): add service package exports and integration smoke test"
```
