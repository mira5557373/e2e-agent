# tests/test_api_jobs.py
"""Tests for job endpoints (spec §9.2)."""

from __future__ import annotations

import hashlib
import hmac as _hmac_mod
import time as _time
import uuid

from e2e_agent.service.models import Job, Project
from tests.conftest import auth_headers


class TestGetJob:
    async def test_returns_job(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://g.com/r",
                base_url="https://a.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", prompt="test it")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)
        resp = await api_client.get(f"/api/jobs/{job_id}", headers=auth_headers(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["mode"] == "run"
        assert data["prompt"] == "test it"
        assert data["status"] == "queued"

    async def test_returns_404_for_missing_job(self, api_client, api_user):
        _, token = api_user
        resp = await api_client.get(
            f"/api/jobs/{uuid.uuid4()}",
            headers=auth_headers(token),
        )
        assert resp.status_code == 404

    async def test_returns_404_for_other_users_job(self, api_app, api_client, api_user):
        _, token = api_user
        other_user_id = uuid.uuid4()
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=other_user_id,
                git_url="https://g.com/x",
                base_url="https://x.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)
        resp = await api_client.get(f"/api/jobs/{job_id}", headers=auth_headers(token))
        assert resp.status_code == 404

    async def test_rejects_unauthenticated(self, api_client):
        resp = await api_client.get(f"/api/jobs/{uuid.uuid4()}")
        assert resp.status_code in (401, 403)


class TestGetEvents:
    async def test_returns_events(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://g.com/ev",
                base_url="https://e.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run")
            session.add(job)
            await session.flush()
            from e2e_agent.service.models import EventRow

            for i in range(3):
                session.add(
                    EventRow(
                        job_id=job.id,
                        seq=i + 1,
                        event_id=f"EVT{i:024d}",
                        type="StepStarted",
                        payload_json={"step": i},
                    )
                )
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.get(
            f"/api/jobs/{job_id}/events",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["events"]) == 3

    async def test_filters_by_since(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://g.com/since",
                base_url="https://s.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run")
            session.add(job)
            await session.flush()
            from e2e_agent.service.models import EventRow

            for i in range(5):
                session.add(
                    EventRow(
                        job_id=job.id,
                        seq=i + 1,
                        event_id=f"SNC{i:024d}",
                        type="StepStarted",
                    )
                )
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.get(
            f"/api/jobs/{job_id}/events?since=3",
            headers=auth_headers(token),
        )
        data = resp.json()
        assert len(data["events"]) == 2
        assert data["events"][0]["seq"] == 4

    async def test_returns_empty_list(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://g.com/empty",
                base_url="https://em.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run")
            session.add(job)
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.get(
            f"/api/jobs/{job_id}/events",
            headers=auth_headers(token),
        )
        assert resp.json()["events"] == []


class TestCancelJob:
    async def test_cancels_running_job(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://g.com/cancel",
                base_url="https://c.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="running")
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)
        resp = await api_client.post(
            f"/api/jobs/{job_id}/cancel",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "cancelled"

    async def test_rejects_completed_job(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://g.com/canc2",
                base_url="https://c2.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="completed")
            session.add(job)
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.post(
            f"/api/jobs/{job_id}/cancel",
            headers=auth_headers(token),
        )
        assert resp.status_code == 409


class TestResumeJob:
    async def test_resumes_awaiting_job(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://g.com/resume",
                base_url="https://r.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="awaiting_feedback")
            session.add(job)
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.post(
            f"/api/jobs/{job_id}/resume",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "resumed"

    async def test_rejects_non_awaiting_job(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://g.com/res2",
                base_url="https://r2.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="running")
            session.add(job)
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.post(
            f"/api/jobs/{job_id}/resume",
            headers=auth_headers(token),
        )
        assert resp.status_code == 409


class TestCreatePR:
    async def test_returns_pending_when_no_pr(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://g.com/pr1",
                base_url="https://pr.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="completed")
            session.add(job)
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.post(
            f"/api/jobs/{job_id}/pr",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "pending"

    async def test_returns_existing_pr(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://g.com/pr2",
                base_url="https://pr2.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="completed")
            session.add(job)
            await session.flush()
            from e2e_agent.service.models import EventRow

            session.add(
                EventRow(
                    job_id=job.id,
                    seq=99,
                    event_id="PR_OPENED_001234567890123",
                    type="PullRequestOpened",
                    payload_json={"url": "https://github.com/u/r/pull/42", "number": 42},
                )
            )
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.post(
            f"/api/jobs/{job_id}/pr",
            headers=auth_headers(token),
        )
        data = resp.json()
        assert data["status"] == "already_exists"
        assert data["url"] == "https://github.com/u/r/pull/42"
        assert data["number"] == 42

    async def test_rejects_non_terminal_job(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://g.com/pr3",
                base_url="https://pr3.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="running")
            session.add(job)
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.post(
            f"/api/jobs/{job_id}/pr",
            headers=auth_headers(token),
        )
        assert resp.status_code == 409


def _make_signature(body: bytes, key: str, ts: int | None = None) -> str:
    """Build an HMAC-SHA256 signature header value for testing."""
    if ts is None:
        ts = int(_time.time())
    sig = _hmac_mod.new(key.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={ts},v={sig}"


class TestSubmitFeedback:
    async def test_accepts_valid_feedback(self, api_app, api_client, api_user):
        user, _ = api_user
        signing_key = "test-signing-key-256bit-xxxxxxx"
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://g.com/fb1",
                base_url="https://fb.test",
            )
            session.add(project)
            await session.flush()
            job = Job(
                project_id=project.id,
                mode="run",
                status="running",
                feedback_signing_key=signing_key,
            )
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)
        body = b'{"status": "passed"}'
        sig = _make_signature(body, signing_key)
        resp = await api_client.post(
            f"/api/jobs/{job_id}/feedback",
            content=body,
            headers={"X-E2E-Agent-Signature": sig, "Content-Type": "application/json"},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "accepted"

    async def test_rejects_missing_signature(self, api_app, api_client, api_user):
        user, _ = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://g.com/fb2",
                base_url="https://fb2.test",
            )
            session.add(project)
            await session.flush()
            job = Job(
                project_id=project.id,
                mode="run",
                status="running",
                feedback_signing_key="somekey-32-chars-long-xxxxxxxxxx",
            )
            session.add(job)
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.post(
            f"/api/jobs/{job_id}/feedback",
            content=b'{"status": "passed"}',
            headers={"Content-Type": "application/json"},
        )
        # 401 from endpoint or 403 from CSRF middleware (no auth header present)
        assert resp.status_code in (401, 403)

    async def test_rejects_bad_hmac(self, api_app, api_client, api_user):
        user, _ = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://g.com/fb3",
                base_url="https://fb3.test",
            )
            session.add(project)
            await session.flush()
            job = Job(
                project_id=project.id,
                mode="run",
                status="running",
                feedback_signing_key="correct-key-32-chars-xxxxxxxxxx",
            )
            session.add(job)
            await session.commit()
            job_id = str(job.id)
        body = b'{"status": "passed"}'
        sig = _make_signature(body, "wrong-key-32-chars-xxxxxxxxxxxxx")
        resp = await api_client.post(
            f"/api/jobs/{job_id}/feedback",
            content=body,
            headers={"X-E2E-Agent-Signature": sig, "Content-Type": "application/json"},
        )
        assert resp.status_code == 401

    async def test_rejects_expired_timestamp(self, api_app, api_client, api_user):
        user, _ = api_user
        signing_key = "expire-key-32-chars-xxxxxxxxxxxx"
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://g.com/fb5",
                base_url="https://fb5.test",
            )
            session.add(project)
            await session.flush()
            job = Job(
                project_id=project.id,
                mode="run",
                status="running",
                feedback_signing_key=signing_key,
            )
            session.add(job)
            await session.commit()
            job_id = str(job.id)
        body = b'{"status": "passed"}'
        old_ts = int(_time.time()) - 700
        sig = _make_signature(body, signing_key, ts=old_ts)
        resp = await api_client.post(
            f"/api/jobs/{job_id}/feedback",
            content=body,
            headers={"X-E2E-Agent-Signature": sig, "Content-Type": "application/json"},
        )
        assert resp.status_code == 401

    async def test_updates_status_on_passed(self, api_app, api_client, api_user):
        user, _ = api_user
        key = "pass-key-32-chars-xxxxxxxxxxxxxx"
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://g.com/fb4",
                base_url="https://fb4.test",
            )
            session.add(project)
            await session.flush()
            job = Job(
                project_id=project.id,
                mode="run",
                status="running",
                feedback_signing_key=key,
            )
            session.add(job)
            await session.commit()
            await session.refresh(job)
            job_id = str(job.id)
        body = b'{"status": "passed"}'
        sig = _make_signature(body, key)
        await api_client.post(
            f"/api/jobs/{job_id}/feedback",
            content=body,
            headers={"X-E2E-Agent-Signature": sig, "Content-Type": "application/json"},
        )
        async with api_app.state.session_factory() as session:
            import uuid as _uuid

            refreshed = await session.get(Job, _uuid.UUID(job_id))
            assert refreshed.status == "completed"


class TestGetArtifact:
    async def test_redirects_to_signed_url(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://g.com/art",
                base_url="https://a.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="completed")
            session.add(job)
            await session.flush()
            from e2e_agent.service.models import ArtifactMeta

            session.add(
                ArtifactMeta(
                    job_id=job.id,
                    kind="trace",
                    s3_key="jobs/123/trace.zip",
                    sha256="abc123",
                    size_bytes=1024,
                    content_type="application/zip",
                )
            )
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.get(
            f"/api/jobs/{job_id}/artifacts/trace",
            headers=auth_headers(token),
            follow_redirects=False,
        )
        assert resp.status_code == 307
        assert "trace.zip" in resp.headers["location"]

    async def test_returns_404_for_missing_artifact(self, api_app, api_client, api_user):
        user, token = api_user
        async with api_app.state.session_factory() as session:
            project = Project(
                user_id=user.id,
                git_url="https://g.com/art2",
                base_url="https://a2.test",
            )
            session.add(project)
            await session.flush()
            job = Job(project_id=project.id, mode="run", status="completed")
            session.add(job)
            await session.commit()
            job_id = str(job.id)
        resp = await api_client.get(
            f"/api/jobs/{job_id}/artifacts/nonexistent",
            headers=auth_headers(token),
            follow_redirects=False,
        )
        assert resp.status_code == 404
