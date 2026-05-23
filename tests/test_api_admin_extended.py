"""Tests for extended admin endpoints (spec §9.5, §9.7, §11)."""

from __future__ import annotations

import uuid

from e2e_agent.service.models import AuditLog, CostEvent, Job, Project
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
        resp = await api_client.get("/api/admin/audit", headers=auth_headers(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2
        assert len(data["entries"]) == 2

    async def test_filters_by_action(self, api_app, api_client, api_admin):
        admin, token = api_admin
        async with api_app.state.session_factory() as session:
            session.add(AuditLog(actor_id=admin.id, action="admin_kill_job", target_id="j1"))
            session.add(AuditLog(actor_id=admin.id, action="quota_blocked", target_id="j2"))
            await session.commit()
        resp = await api_client.get(
            "/api/admin/audit",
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
                session.add(AuditLog(actor_id=admin.id, action="test", target_id=f"t-{i}"))
            await session.commit()
        resp = await api_client.get(
            "/api/admin/audit",
            params={"limit": 2, "offset": 0},
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 5
        assert len(data["entries"]) == 2

    async def test_rejects_non_admin(self, api_app, api_client, api_user):
        _, token = api_user
        resp = await api_client.get("/api/admin/audit", headers=auth_headers(token))
        assert resp.status_code == 403

    async def test_includes_null_actor_entries(self, api_app, api_client, api_admin):
        admin, token = api_admin
        async with api_app.state.session_factory() as session:
            session.add(AuditLog(actor_id=None, action="sandbox_crashed", target_id="j1"))
            await session.commit()
        resp = await api_client.get("/api/admin/audit", headers=auth_headers(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["entries"][0]["actor_id"] is None


class TestAdminGetUserQuotas:
    async def test_returns_user_quotas(self, api_app, api_client, api_admin, api_user):
        admin, admin_token = api_admin
        user, _ = api_user
        resp = await api_client.get(
            f"/api/admin/users/{user.id}/quotas",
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
            f"/api/admin/users/{fake_id}/quotas",
            headers=auth_headers(token),
        )
        assert resp.status_code == 404

    async def test_rejects_non_admin(self, api_app, api_client, api_user):
        user, token = api_user
        resp = await api_client.get(
            f"/api/admin/users/{user.id}/quotas",
            headers=auth_headers(token),
        )
        assert resp.status_code == 403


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
        resp = await api_client.get("/api/admin/jobs", headers=auth_headers(token))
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
            "/api/admin/jobs",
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
            "/api/admin/jobs",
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
            "/api/admin/jobs",
            params={"limit": 2, "offset": 0},
            headers=auth_headers(token),
        )
        data = resp.json()
        assert data["total"] == 5
        assert len(data["jobs"]) == 2

    async def test_rejects_non_admin(self, api_app, api_client, api_user):
        _, token = api_user
        resp = await api_client.get("/api/admin/jobs", headers=auth_headers(token))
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
            f"/api/admin/jobs/{job_id}/cost",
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
            f"/api/admin/jobs/{fake_id}/cost",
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
            f"/api/admin/jobs/{job_id}/cost",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_tokens"] == 0
        assert data["event_count"] == 0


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
        assert "/api/me/quotas" in openapi["paths"]

    async def test_admin_audit_in_openapi(self, api_app):
        openapi = api_app.openapi()
        assert "/api/admin/audit" in openapi["paths"]

    async def test_admin_jobs_in_openapi(self, api_app):
        openapi = api_app.openapi()
        paths = openapi["paths"]
        assert "/api/admin/jobs" in paths
        assert "/api/admin/jobs/{job_id}/cost" in paths

    async def test_admin_user_quotas_in_openapi(self, api_app):
        openapi = api_app.openapi()
        assert "/api/admin/users/{user_id}/quotas" in openapi["paths"]


class TestQuotaLifecycleIntegration:
    async def test_full_quota_enforcement_and_observability(
        self, api_app, api_client, api_user, api_admin
    ):
        """End-to-end: create jobs until blocked, verify audit + quota endpoints."""
        user, user_token = api_user
        admin, admin_token = api_admin

        # Create a project
        resp = await api_client.post(
            "/api/projects",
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
                f"/api/projects/{project_id}/jobs",
                json={"mode": "run"},
                headers=auth_headers(user_token),
            )
            assert resp.status_code == 201

        # Third job should be blocked
        resp = await api_client.post(
            f"/api/projects/{project_id}/jobs",
            json={"mode": "run"},
            headers=auth_headers(user_token),
        )
        assert resp.status_code == 429
        assert "monthly" in resp.json()["detail"]

        # User can see their quota usage
        resp = await api_client.get("/api/me/quotas", headers=auth_headers(user_token))
        assert resp.status_code == 200
        usage = resp.json()
        assert usage["monthly_jobs"] == 2
        assert usage["monthly_limit"] == 2

        # Admin can see the user's quota usage
        resp = await api_client.get(
            f"/api/admin/users/{user.id}/quotas",
            headers=auth_headers(admin_token),
        )
        assert resp.status_code == 200
        assert resp.json()["monthly_jobs"] == 2

        # Admin can see the audit log entry for the quota violation
        resp = await api_client.get(
            "/api/admin/audit",
            params={"action": "quota_monthly_blocked"},
            headers=auth_headers(admin_token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 1
        assert data["entries"][0]["target_id"] == project_id

        # Admin can list all jobs
        resp = await api_client.get(
            "/api/admin/jobs",
            headers=auth_headers(admin_token),
        )
        assert resp.status_code == 200
        assert resp.json()["total"] >= 2
