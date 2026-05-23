# tests/test_api_editor_endpoints.py
"""Tests for editor support endpoints (P4-M1 spec §10.1)."""

from __future__ import annotations

import uuid

from e2e_agent.service.models import Job, Project
from tests.conftest import auth_headers


class TestWsToken:
    """POST /jobs/{job_id}/ws-token — issue a WebSocket JWT."""

    async def test_returns_ws_token(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://g.com/ws",
                base_url="https://ws.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="running")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)

        resp = await api_client.post(
            f"/api/jobs/{job_id}/ws-token",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "token" in data
        assert isinstance(data["token"], str)
        assert len(data["token"]) > 0

    async def test_ws_token_is_valid_jwt(self, api_app, api_client, api_user):
        """The returned token should decode as a ws-scoped JWT for the right job."""
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://g.com/ws2",
                base_url="https://ws2.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="running")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)

        resp = await api_client.post(
            f"/api/jobs/{job_id}/ws-token",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        ws_token = resp.json()["token"]

        from e2e_agent.service.auth.tokens import decode_token

        payload = decode_token(ws_token, api_app.state.config.secret_key)
        assert payload.type == "ws"
        assert payload.job_id == job_id
        assert payload.sub == str(user.id)

    async def test_ws_token_404_for_missing_job(self, api_client, api_user):
        _, token = api_user
        resp = await api_client.post(
            f"/api/jobs/{uuid.uuid4()}/ws-token",
            headers=auth_headers(token),
        )
        assert resp.status_code == 404

    async def test_ws_token_404_for_other_users_job(self, api_app, api_client, api_user):
        _, token = api_user
        other_user_id = uuid.uuid4()
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=other_user_id,
                git_url="https://g.com/other",
                base_url="https://other.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)

        resp = await api_client.post(
            f"/api/jobs/{job_id}/ws-token",
            headers=auth_headers(token),
        )
        assert resp.status_code == 404

    async def test_ws_token_rejects_unauthenticated(self, api_client):
        resp = await api_client.post(f"/api/jobs/{uuid.uuid4()}/ws-token")
        assert resp.status_code in (401, 403)


class TestFileContent:
    """GET /jobs/{job_id}/files/{path} — serve sandbox file content."""

    async def test_returns_404_no_sandbox(self, api_app, api_client, api_user):
        """Job without sandbox_id should return 404."""
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://g.com/fc",
                base_url="https://fc.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", sandbox_id=None)
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)

        resp = await api_client.get(
            f"/api/jobs/{job_id}/files/tests/login.spec.ts",
            headers=auth_headers(token),
        )
        assert resp.status_code == 404
        assert "no active sandbox" in resp.json()["detail"]

    async def test_returns_404_sandbox_stub(self, api_app, api_client, api_user):
        """Job with sandbox_id should still return 404 (proxy not wired)."""
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://g.com/fc2",
                base_url="https://fc2.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", sandbox_id="sbx-123")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)

        resp = await api_client.get(
            f"/api/jobs/{job_id}/files/tests/login.spec.ts",
            headers=auth_headers(token),
        )
        assert resp.status_code == 404
        assert "sandbox file proxy not wired" in resp.json()["detail"]

    async def test_file_404_for_missing_job(self, api_client, api_user):
        _, token = api_user
        resp = await api_client.get(
            f"/api/jobs/{uuid.uuid4()}/files/some/path.ts",
            headers=auth_headers(token),
        )
        assert resp.status_code == 404

    async def test_file_rejects_unauthenticated(self, api_client):
        resp = await api_client.get(f"/api/jobs/{uuid.uuid4()}/files/a.ts")
        assert resp.status_code in (401, 403)


class TestHints:
    """POST /jobs/{job_id}/hints — accept hint arrays."""

    async def test_accepts_valid_hints(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://g.com/hints",
                base_url="https://hints.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="running")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)

        resp = await api_client.post(
            f"/api/jobs/{job_id}/hints",
            headers=auth_headers(token),
            json={"hints": ["use data-testid for buttons", "login form has email field"]},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "accepted"

    async def test_rejects_empty_hints(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://g.com/hints2",
                base_url="https://hints2.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="running")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)

        resp = await api_client.post(
            f"/api/jobs/{job_id}/hints",
            headers=auth_headers(token),
            json={"hints": []},
        )
        assert resp.status_code == 422

    async def test_rejects_missing_hints_field(self, api_client, api_user):
        _, token = api_user
        # Create job first (even though validation should fail before job loading)
        resp = await api_client.post(
            f"/api/jobs/{uuid.uuid4()}/hints",
            headers=auth_headers(token),
            json={},
        )
        assert resp.status_code == 422

    async def test_hints_404_for_missing_job(self, api_client, api_user):
        _, token = api_user
        resp = await api_client.post(
            f"/api/jobs/{uuid.uuid4()}/hints",
            headers=auth_headers(token),
            json={"hints": ["some hint"]},
        )
        assert resp.status_code == 404

    async def test_hints_404_for_other_users_job(self, api_app, api_client, api_user):
        _, token = api_user
        other_user_id = uuid.uuid4()
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=other_user_id,
                git_url="https://g.com/hother",
                base_url="https://hother.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)

        resp = await api_client.post(
            f"/api/jobs/{job_id}/hints",
            headers=auth_headers(token),
            json={"hints": ["a hint"]},
        )
        assert resp.status_code == 404

    async def test_hints_rejects_unauthenticated(self, api_client):
        resp = await api_client.post(
            f"/api/jobs/{uuid.uuid4()}/hints",
            json={"hints": ["hint"]},
        )
        assert resp.status_code in (401, 403)

    async def test_single_hint_accepted(self, api_app, api_client, api_user):
        """A single-element hints list should be accepted."""
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://g.com/hints3",
                base_url="https://hints3.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="running")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)

        resp = await api_client.post(
            f"/api/jobs/{job_id}/hints",
            headers=auth_headers(token),
            json={"hints": ["just one hint"]},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "accepted"
