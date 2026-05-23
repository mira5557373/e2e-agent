"""P3 Integration: BYO runner dispatch, HMAC feedback, and timeout.

Validates spec §9.6: BYO-runner mode v1.
"""

import json
import time

from httpx import AsyncClient

from e2e_agent.events import Event, EventBus, PullRequestOpened
from e2e_agent.policies import RedactionPolicy, Redactor
from e2e_agent.service.byo import (
    StubGitHubClient,
    byo_dispatch,
    compute_signature,
    expire_stale_byo_jobs,
    generate_signing_key,
    generate_workflow,
)
from e2e_agent.service.models import Job
from e2e_agent.service.orchestrator import SandboxConfig
from e2e_agent.service.orchestrator.stub_backend import StubSandboxBackend
from tests.conftest import auth_headers


def _sandbox_config() -> SandboxConfig:
    return SandboxConfig()


class TestByoDispatch:
    async def test_full_dispatch_creates_pr(self):
        bus = EventBus(job_id="byo-001", redactor=Redactor(RedactionPolicy()))
        captured: list[Event] = []
        bus.subscribe(captured.append)

        result = await byo_dispatch(
            job_id="byo-001",
            bus=bus,
            backend=StubSandboxBackend(),
            sandbox_config=_sandbox_config(),
            github_client=StubGitHubClient(),
            git_url="https://github.com/test-org/byo-repo",
            signing_key=generate_signing_key(),
            callback_url="https://api.example.com/jobs/byo-001/feedback",
            pat="ghp_test",
            mode="run",
            prompt="test flow",
        )
        assert "url" in result
        assert "number" in result
        pr_events = [e for e in captured if isinstance(e, PullRequestOpened)]
        assert len(pr_events) == 1

    async def test_workflow_generated(self):
        wf = generate_workflow(
            job_id="wf-test",
            callback_url="https://api.example.com/jobs/wf-test/feedback",
            branch="e2e-agent/wf-test",
        )
        assert "e2e-agent" in wf
        assert "wf-test" in wf

    def test_signing_key_generated(self):
        key = generate_signing_key()
        assert len(key) >= 32


class TestByoFeedback:
    async def test_valid_hmac_accepted(
        self,
        api_app,
        api_client: AsyncClient,
        api_user,
        p3_byo_project,
    ):
        signing_key = generate_signing_key()
        async with api_app.state.session_factory() as session:
            job = Job(
                project_id=p3_byo_project.id,
                mode="run",
                status="running",
                feedback_signing_key=signing_key,
            )
            session.add(job)
            await session.commit()
            await session.refresh(job)

        body = json.dumps({"status": "passed"}).encode()
        sig = compute_signature(body, signing_key)
        resp = await api_client.post(
            f"/api/jobs/{job.id}/feedback",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-E2E-Agent-Signature": sig,
            },
        )
        assert resp.status_code == 200

    async def test_invalid_hmac_rejected(
        self,
        api_app,
        api_client: AsyncClient,
        api_user,
        p3_byo_project,
    ):
        signing_key = generate_signing_key()
        async with api_app.state.session_factory() as session:
            job = Job(
                project_id=p3_byo_project.id,
                mode="run",
                status="running",
                feedback_signing_key=signing_key,
            )
            session.add(job)
            await session.commit()
            await session.refresh(job)

        body = json.dumps({"status": "passed"}).encode()
        bad_sig = compute_signature(body, "wrong-key-entirely-different-value")
        resp = await api_client.post(
            f"/api/jobs/{job.id}/feedback",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-E2E-Agent-Signature": bad_sig,
            },
        )
        assert resp.status_code == 401

    async def test_expired_timestamp_rejected(
        self,
        api_app,
        api_client: AsyncClient,
        api_user,
        p3_byo_project,
    ):
        signing_key = generate_signing_key()
        async with api_app.state.session_factory() as session:
            job = Job(
                project_id=p3_byo_project.id,
                mode="run",
                status="running",
                feedback_signing_key=signing_key,
            )
            session.add(job)
            await session.commit()
            await session.refresh(job)

        body = json.dumps({"status": "passed"}).encode()
        old_ts = int(time.time()) - 700
        sig = compute_signature(body, signing_key, timestamp=old_ts)
        resp = await api_client.post(
            f"/api/jobs/{job.id}/feedback",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-E2E-Agent-Signature": sig,
            },
        )
        assert resp.status_code == 401

    async def test_passed_feedback_updates_status(
        self,
        api_app,
        api_client: AsyncClient,
        api_user,
        p3_byo_project,
    ):
        signing_key = generate_signing_key()
        async with api_app.state.session_factory() as session:
            job = Job(
                project_id=p3_byo_project.id,
                mode="run",
                status="running",
                feedback_signing_key=signing_key,
            )
            session.add(job)
            await session.commit()
            await session.refresh(job)

        body = json.dumps({"status": "passed"}).encode()
        sig = compute_signature(body, signing_key)
        await api_client.post(
            f"/api/jobs/{job.id}/feedback",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-E2E-Agent-Signature": sig,
            },
        )
        _, token = api_user
        resp = await api_client.get(
            f"/api/jobs/{job.id}",
            headers=auth_headers(token),
        )
        assert resp.json()["status"] in ("completed", "awaiting_feedback")


class TestByoTimeout:
    async def test_stale_jobs_expired(self, api_app, p3_byo_project):
        from datetime import UTC, datetime, timedelta

        async with api_app.state.session_factory() as session:
            job = Job(
                project_id=p3_byo_project.id,
                mode="run",
                status="awaiting_feedback",
                feedback_signing_key=generate_signing_key(),
                completed_at=datetime.now(UTC) - timedelta(hours=2),
            )
            session.add(job)
            await session.commit()

        count = await expire_stale_byo_jobs(
            session_factory=api_app.state.session_factory,
            timeout_s=3600,
        )
        assert count >= 1

    async def test_fresh_jobs_preserved(self, api_app, p3_byo_project):
        from datetime import UTC, datetime

        async with api_app.state.session_factory() as session:
            session.add(
                Job(
                    project_id=p3_byo_project.id,
                    mode="run",
                    status="awaiting_feedback",
                    feedback_signing_key=generate_signing_key(),
                    completed_at=datetime.now(UTC),
                )
            )
            await session.commit()

        count = await expire_stale_byo_jobs(
            session_factory=api_app.state.session_factory,
            timeout_s=3600,
        )
        assert count == 0


class TestByoManagedCoexistence:
    async def test_both_modes_work(
        self,
        api_client: AsyncClient,
        api_user,
        p3_project,
        p3_byo_project,
    ):
        _, token = api_user
        resp = await api_client.get(
            f"/api/projects/{p3_project.id}",
            headers=auth_headers(token),
        )
        assert resp.json()["runner_mode"] == "managed"
        resp = await api_client.get(
            f"/api/projects/{p3_byo_project.id}",
            headers=auth_headers(token),
        )
        assert resp.json()["runner_mode"] == "byo"
