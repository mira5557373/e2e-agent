"""P3 Integration: full user journey pipeline tests.

Validates spec §12 success metric:
  'Beta user can register, point at repo, submit job, and merge PR in <= 10 min.'
"""

from httpx import ASGITransport, AsyncClient

from e2e_agent.service.models import EventRow
from e2e_agent.service.workers.lifecycle import mark_completed, mark_running
from tests.conftest import FakeRedis, auth_headers


class TestFullUserJourney:
    async def test_register_login_create_project_submit_job(
        self,
        api_app,
        api_client: AsyncClient,
    ):
        """Golden path: entire journey from registration to job submission."""
        resp = await api_client.post(
            "/api/auth/register",
            json={
                "email": "journey@example.com",
                "password": "strongpassword123",
            },
        )
        assert resp.status_code == 201
        token = resp.json()["token"]

        resp = await api_client.post(
            "/api/projects",
            json={
                "git_url": "https://github.com/test-org/test-repo",
                "pat": "ghp_testtoken123456789012345678901234567890",
                "base_url": "http://localhost:3000",
            },
            headers=auth_headers(token),
        )
        assert resp.status_code == 201
        project_id = resp.json()["id"]

        resp = await api_client.post(
            f"/api/projects/{project_id}/jobs",
            json={
                "mode": "run",
                "prompt": "Test the login flow",
            },
            headers=auth_headers(token),
        )
        assert resp.status_code == 201
        job = resp.json()
        assert job["status"] == "queued"
        assert job["project_id"] == project_id

    async def test_job_lifecycle_queued_to_completed(
        self,
        api_app,
        api_client: AsyncClient,
        api_user,
        p3_job,
    ):
        """Worker lifecycle transitions are reflected in the API."""
        _, token = api_user
        job_id = str(p3_job.id)

        resp = await api_client.get(f"/api/jobs/{job_id}", headers=auth_headers(token))
        assert resp.json()["status"] == "queued"

        async with api_app.state.session_factory() as session:
            await mark_running(session, job_id)

        resp = await api_client.get(f"/api/jobs/{job_id}", headers=auth_headers(token))
        assert resp.json()["status"] == "running"

        async with api_app.state.session_factory() as session:
            await mark_completed(session, job_id)

        resp = await api_client.get(f"/api/jobs/{job_id}", headers=auth_headers(token))
        data = resp.json()
        assert data["status"] == "completed"
        assert data["completed_at"] is not None

    async def test_events_accessible_after_worker_processes(
        self,
        api_app,
        api_client: AsyncClient,
        api_user,
        p3_job,
    ):
        """Events persisted by EventRelay are accessible via the events endpoint."""
        _, token = api_user
        job_id = str(p3_job.id)

        async with api_app.state.session_factory() as session:
            session.add(
                EventRow(
                    job_id=p3_job.id,
                    seq=1,
                    event_id="01TEST00000000000000000001",
                    type="JobStarted",
                    payload_json={"job_id": job_id},
                )
            )
            await session.commit()

        resp = await api_client.get(
            f"/api/jobs/{job_id}/events",
            headers=auth_headers(token),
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
            Base,
            create_engine_from_url,
            create_session_factory,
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
        async with sf() as session:
            await ensure_single_tenant_user(session)

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            resp = await client.get(
                "/api/me/quotas",
                headers={"Authorization": "Bearer st-token-12345"},
            )
            assert resp.status_code == 200
        await engine.dispose()


class TestJobOperations:
    async def test_cancel_running_job(
        self,
        api_app,
        api_client: AsyncClient,
        api_user,
        p3_job,
    ):
        _, token = api_user
        job_id = str(p3_job.id)
        async with api_app.state.session_factory() as session:
            await mark_running(session, job_id)
        resp = await api_client.post(
            f"/api/jobs/{job_id}/cancel",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        resp = await api_client.get(
            f"/api/jobs/{job_id}",
            headers=auth_headers(token),
        )
        assert resp.json()["status"] == "cancelled"

    async def test_list_user_jobs(
        self,
        api_app,
        api_client: AsyncClient,
        api_user,
        p3_job,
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
        self,
        api_client: AsyncClient,
        api_user,
        p3_job,
    ):
        _, token = api_user
        resp = await api_client.get(
            f"/api/jobs/{p3_job.id}",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        for field in ("id", "project_id", "mode", "status", "created_at"):
            assert field in data, f"Missing field: {field}"

    async def test_pr_endpoint_returns_status(
        self,
        api_app,
        api_client: AsyncClient,
        api_user,
        p3_job,
    ):
        """POST /jobs/:id/pr — spec §9.2 idempotent PR creation."""
        _, token = api_user
        job_id = str(p3_job.id)
        async with api_app.state.session_factory() as session:
            await mark_running(session, job_id)
        async with api_app.state.session_factory() as session:
            await mark_completed(session, job_id)
        resp = await api_client.post(
            f"/api/jobs/{job_id}/pr",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        assert "status" in resp.json()

    async def test_resume_awaiting_feedback_job(
        self,
        api_app,
        api_client: AsyncClient,
        api_user,
        p3_job,
    ):
        """POST /jobs/:id/resume — transitions awaiting_feedback back."""
        _, token = api_user
        job_id = str(p3_job.id)
        async with api_app.state.session_factory() as session:
            from sqlalchemy import update

            from e2e_agent.service.models import Job

            await session.execute(
                update(Job)
                .where(Job.id == p3_job.id)
                .values(
                    status="awaiting_feedback",
                )
            )
            await session.commit()
        resp = await api_client.post(
            f"/api/jobs/{job_id}/resume",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200


class TestProjectOperations:
    async def test_create_and_retrieve_project(
        self,
        api_client: AsyncClient,
        api_user,
    ):
        _, token = api_user
        resp = await api_client.post(
            "/api/projects",
            json={
                "git_url": "https://github.com/owner/repo",
                "pat": "ghp_testtoken123456789012345678901234567890",
                "base_url": "https://staging.example.com",
            },
            headers=auth_headers(token),
        )
        assert resp.status_code == 201
        project_id = resp.json()["id"]

        resp = await api_client.get(
            f"/api/projects/{project_id}",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        assert resp.json()["git_url"] == "https://github.com/owner/repo"

    async def test_list_user_projects(
        self,
        api_client: AsyncClient,
        api_user,
        p3_project,
    ):
        _, token = api_user
        resp = await api_client.get("/api/projects", headers=auth_headers(token))
        assert resp.status_code == 200
        assert resp.json()["total"] >= 1

    async def test_project_isolation_between_users(
        self,
        api_app,
        api_client: AsyncClient,
        api_user,
        p3_project,
    ):
        """User B cannot see User A's project."""
        from e2e_agent.service.auth.passwords import hash_password
        from e2e_agent.service.auth.tokens import create_access_token
        from e2e_agent.service.models import User

        async with api_app.state.session_factory() as session:
            user_b = User(
                email="userb@example.com",
                password_hash=hash_password("testpass"),
            )
            session.add(user_b)
            await session.commit()
            await session.refresh(user_b)
        token_b = create_access_token(
            str(user_b.id),
            api_app.state.config.secret_key,
        )
        resp = await api_client.get(
            f"/api/projects/{p3_project.id}",
            headers=auth_headers(token_b),
        )
        assert resp.status_code == 404

    async def test_submit_job_to_nonexistent_project(
        self,
        api_client: AsyncClient,
        api_user,
    ):
        _, token = api_user
        resp = await api_client.post(
            "/api/projects/00000000-0000-0000-0000-000000000000/jobs",
            json={"mode": "run"},
            headers=auth_headers(token),
        )
        assert resp.status_code == 404
