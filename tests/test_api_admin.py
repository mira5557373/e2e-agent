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
                user_id=admin.id,
                git_url="https://g.com/adm",
                base_url="https://adm.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)
        resp = await api_client.get(
            f"/api/admin/jobs/{job_id}",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        assert resp.json()["mode"] == "run"

    async def test_returns_any_users_job(self, api_app, api_client, api_admin):
        admin, token = api_admin
        other_user_id = uuid.uuid4()
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=other_user_id,
                git_url="https://g.com/other",
                base_url="https://other.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="repair")
            session.add(job)
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.get(
            f"/api/admin/jobs/{job_id}",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200

    async def test_rejects_non_admin(self, api_app, api_client, api_user):
        _, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=uuid.uuid4(),
                git_url="https://g.com/na",
                base_url="https://na.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run")
            session.add(job)
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.get(
            f"/api/admin/jobs/{job_id}",
            headers=auth_headers(token),
        )
        assert resp.status_code == 403


class TestAdminKillJob:
    async def test_kills_running_job(self, api_app, api_client, api_admin):
        admin, token = api_admin
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=admin.id,
                git_url="https://g.com/kill",
                base_url="https://k.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="running")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)
        resp = await api_client.post(
            f"/api/admin/jobs/{job_id}/kill",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "killed"

    async def test_rejects_terminal_job(self, api_app, api_client, api_admin):
        admin, token = api_admin
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=admin.id,
                git_url="https://g.com/kil2",
                base_url="https://k2.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="completed")
            session.add(job)
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.post(
            f"/api/admin/jobs/{job_id}/kill",
            headers=auth_headers(token),
        )
        assert resp.status_code == 409

    async def test_creates_audit_log(self, api_app, api_client, api_admin):
        admin, token = api_admin
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=admin.id,
                git_url="https://g.com/kil3",
                base_url="https://k3.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="running")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)
        await api_client.post(
            f"/api/admin/jobs/{job_id}/kill",
            headers=auth_headers(token),
        )
        from sqlalchemy import select

        from e2e_agent.service.models import AuditLog

        async with api_app.state.session_factory() as session:
            result = await session.execute(
                select(AuditLog).where(AuditLog.action == "admin_kill_job")
            )
            entry = result.scalar_one()
            assert entry.target_id == job_id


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
