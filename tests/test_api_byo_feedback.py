# tests/test_api_byo_feedback.py
"""Tests for enhanced BYO feedback endpoint (spec §9.6)."""

from __future__ import annotations

import hashlib
import hmac
import json
import time

import pytest
from sqlalchemy import select

from e2e_agent.service.enums import JobStatus
from e2e_agent.service.models import PAT, EventRow, Job, Project


@pytest.fixture
async def byo_awaiting_job(api_app, api_user):
    """A BYO job in awaiting_feedback state with a signing key."""
    user, token = api_user
    signing_key = "aa" * 32
    async with api_app.state.session_factory() as session:
        project = Project(
            user_id=user.id,
            git_url="https://github.com/acme/webapp.git",
            base_url="https://webapp.example.com",
            runner_mode="byo",
        )
        session.add(project)
        await session.flush()
        from e2e_agent.service.auth.vault import PATVault

        vault = PATVault(api_app.state.config.secret_key)
        ct, kid = vault.encrypt("ghp_test")
        pat = PAT(user_id=user.id, project_id=project.id, ciphertext=ct, key_id=kid)
        session.add(pat)
        job = Job(
            project_id=project.id,
            mode="run",
            status=JobStatus.AWAITING_FEEDBACK,
            feedback_signing_key=signing_key,
        )
        session.add(job)
        await session.commit()
        await session.refresh(job)
    return job, signing_key, api_app


def _sign(body: bytes, key: str, ts: int | None = None) -> str:
    ts = ts or int(time.time())
    mac = hmac.new(key.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={ts},v={mac}"


class TestFeedbackEndpoint:
    @pytest.mark.asyncio
    async def test_passed_feedback_completes_job(self, api_client, byo_awaiting_job):
        job, key, app = byo_awaiting_job
        body = json.dumps({"status": "passed"}).encode()
        sig = _sign(body, key)
        resp = await api_client.post(
            f"/api/jobs/{job.id}/feedback",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-E2E-Agent-Signature": sig,
            },
        )
        assert resp.status_code == 200
        async with app.state.session_factory() as session:
            j = await session.get(Job, job.id)
            assert j.status == JobStatus.COMPLETED

    @pytest.mark.asyncio
    async def test_failed_feedback_keeps_awaiting(self, api_client, byo_awaiting_job):
        job, key, app = byo_awaiting_job
        body = json.dumps({"status": "failed", "report": {"errors": 2}}).encode()
        sig = _sign(body, key)
        resp = await api_client.post(
            f"/api/jobs/{job.id}/feedback",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-E2E-Agent-Signature": sig,
            },
        )
        assert resp.status_code == 200
        async with app.state.session_factory() as session:
            j = await session.get(Job, job.id)
            assert j.status == JobStatus.AWAITING_FEEDBACK

    @pytest.mark.asyncio
    async def test_feedback_persists_event(self, api_client, byo_awaiting_job):
        job, key, app = byo_awaiting_job
        body = json.dumps({"status": "passed"}).encode()
        sig = _sign(body, key)
        await api_client.post(
            f"/api/jobs/{job.id}/feedback",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-E2E-Agent-Signature": sig,
            },
        )
        async with app.state.session_factory() as session:
            result = await session.execute(
                select(EventRow).where(
                    EventRow.job_id == job.id,
                    EventRow.type == "FeedbackReceived",
                )
            )
            event = result.scalar_one_or_none()
            assert event is not None
            assert event.payload_json["feedback_status"] == "passed"

    @pytest.mark.asyncio
    async def test_passed_feedback_persists_job_completed_event(self, api_client, byo_awaiting_job):
        job, key, app = byo_awaiting_job
        body = json.dumps({"status": "passed"}).encode()
        sig = _sign(body, key)
        await api_client.post(
            f"/api/jobs/{job.id}/feedback",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-E2E-Agent-Signature": sig,
            },
        )
        async with app.state.session_factory() as session:
            result = await session.execute(
                select(EventRow).where(
                    EventRow.job_id == job.id,
                    EventRow.type == "JobCompleted",
                )
            )
            event = result.scalar_one_or_none()
            assert event is not None

    @pytest.mark.asyncio
    async def test_missing_signature_rejected(self, api_client, byo_awaiting_job):
        job, _, _ = byo_awaiting_job
        resp = await api_client.post(
            f"/api/jobs/{job.id}/feedback",
            content=json.dumps({"status": "passed"}).encode(),
            headers={"Content-Type": "application/json"},
        )
        assert resp.status_code in (401, 403)

    @pytest.mark.asyncio
    async def test_expired_signature_rejected(self, api_client, byo_awaiting_job):
        job, key, _ = byo_awaiting_job
        body = json.dumps({"status": "passed"}).encode()
        sig = _sign(body, key, ts=int(time.time()) - 700)
        resp = await api_client.post(
            f"/api/jobs/{job.id}/feedback",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-E2E-Agent-Signature": sig,
            },
        )
        assert resp.status_code == 401
