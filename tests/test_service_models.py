"""Tests for SQLAlchemy database models (spec §9.1 schema)."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from e2e_agent.service.database import Base
from e2e_agent.service.models import PAT, Flow, Job, Project, Run, User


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
