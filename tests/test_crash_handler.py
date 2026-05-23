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
