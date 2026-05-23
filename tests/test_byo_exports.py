# tests/test_byo_exports.py
"""Tests for BYO package completeness and exports."""

from __future__ import annotations

import pytest


class TestByoExports:
    def test_all_exports_importable(self):
        import e2e_agent.service.byo as byo
        from e2e_agent.service.byo import __all__

        for name in __all__:
            assert hasattr(byo, name), f"{name} not importable from e2e_agent.service.byo"

    def test_expected_symbols(self):
        from e2e_agent.service.byo import __all__

        expected = {
            "generate_signing_key",
            "compute_signature",
            "generate_workflow",
            "GitHubClient",
            "StubGitHubClient",
            "parse_github_url",
            "byo_dispatch",
            "expire_stale_byo_jobs",
        }
        assert expected.issubset(set(__all__))

    def test_module_count(self):
        """BYO package should have exactly 5 submodules."""
        from pathlib import Path

        byo_dir = Path(__file__).resolve().parent.parent / "e2e_agent" / "service" / "byo"
        py_files = [f for f in byo_dir.glob("*.py") if f.name != "__init__.py"]
        assert len(py_files) == 5  # keys, workflow, github_client, dispatch, timeout


class TestFeedbackStatusExport:
    def test_importable(self):
        from e2e_agent.service.enums import FeedbackStatus

        assert FeedbackStatus.PASSED == "passed"
        assert FeedbackStatus.FAILED == "failed"


class TestFeedbackReceivedEvent:
    def test_importable(self):
        from e2e_agent.events import FeedbackReceived

        evt = FeedbackReceived(
            event_id="test",
            seq=1,
            parent_event_id=None,
            job_id="j1",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="info",
            feedback_status="passed",
            has_report=False,
        )
        assert evt.feedback_status == "passed"

    def test_in_root_all(self):
        from e2e_agent import __all__

        assert "FeedbackReceived" in __all__


class TestByoEndToEnd:
    """Integration: BYO project -> job create -> dispatch -> feedback -> complete."""

    @pytest.mark.asyncio
    async def test_byo_full_lifecycle(self, api_app, api_client, api_user):
        import hashlib
        import hmac
        import json
        import time
        import uuid

        from sqlalchemy import select

        from e2e_agent.service.enums import JobStatus
        from e2e_agent.service.models import EventRow, Job
        from tests.conftest import auth_headers

        user, token = api_user

        # 1. Create BYO project
        resp = await api_client.post(
            "/api/projects",
            json={
                "git_url": "https://github.com/acme/webapp.git",
                "pat": "ghp_test_e2e",
                "base_url": "https://webapp.example.com",
                "runner_mode": "byo",
            },
            headers=auth_headers(token),
        )
        assert resp.status_code == 201
        project_id = resp.json()["id"]

        # 2. Create job (should get signing key)
        resp = await api_client.post(
            f"/api/projects/{project_id}/jobs",
            json={"mode": "run"},
            headers=auth_headers(token),
        )
        assert resp.status_code == 201
        job_data = resp.json()
        job_id = job_data["id"]

        async with api_app.state.session_factory() as session:
            job = await session.get(Job, uuid.UUID(job_id))
            assert job.feedback_signing_key is not None
            signing_key = job.feedback_signing_key

        # 3. Simulate BYO dispatch completing (mark awaiting_feedback)
        async with api_app.state.session_factory() as session:
            from datetime import UTC, datetime

            job = await session.get(Job, uuid.UUID(job_id))
            job.status = JobStatus.AWAITING_FEEDBACK
            job.completed_at = datetime.now(UTC)
            await session.commit()

        # 4. Submit feedback with valid HMAC
        body = json.dumps({"status": "passed"}).encode()
        ts = int(time.time())
        mac = hmac.new(signing_key.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
        sig = f"t={ts},v={mac}"

        resp = await api_client.post(
            f"/api/jobs/{job_id}/feedback",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-E2E-Agent-Signature": sig,
            },
        )
        assert resp.status_code == 200

        # 5. Verify job completed + events persisted
        async with api_app.state.session_factory() as session:
            job = await session.get(Job, uuid.UUID(job_id))
            assert job.status == JobStatus.COMPLETED

            result = await session.execute(
                select(EventRow).where(EventRow.job_id == uuid.UUID(job_id)).order_by(EventRow.seq)
            )
            events = result.scalars().all()
            event_types = [e.type for e in events]
            assert "FeedbackReceived" in event_types
            assert "JobCompleted" in event_types
