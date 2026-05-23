"""Tests for BYO dispatch: author tests in sandbox, push PR with workflow (spec §9.6)."""

from __future__ import annotations

import pytest

from e2e_agent.events import EventBus, PullRequestOpened
from e2e_agent.service.byo.github_client import StubGitHubClient
from e2e_agent.service.orchestrator.stub_backend import StubSandboxBackend
from e2e_agent.service.orchestrator.types import SandboxConfig


@pytest.fixture
def byo_deps():
    """Common dependencies for BYO dispatch tests."""
    return {
        "backend": StubSandboxBackend(),
        "sandbox_config": SandboxConfig(),
        "github_client": StubGitHubClient(),
        "bus": EventBus(job_id="byo-job-1"),
    }


class TestByoDispatch:
    @pytest.mark.asyncio
    async def test_creates_pr(self, byo_deps):
        from e2e_agent.service.byo.dispatch import byo_dispatch

        events = []
        byo_deps["bus"].subscribe(lambda e: events.append(e))

        await byo_dispatch(
            job_id="byo-job-1",
            bus=byo_deps["bus"],
            backend=byo_deps["backend"],
            sandbox_config=byo_deps["sandbox_config"],
            github_client=byo_deps["github_client"],
            git_url="https://github.com/acme/webapp.git",
            signing_key="aa" * 32,
            callback_url="https://api.example.com/api/jobs/byo-job-1/feedback",
        )
        gh = byo_deps["github_client"]
        assert len(gh.pull_requests) == 1
        assert gh.pull_requests[0]["head"] == "e2e-agent/byo-job-1"

    @pytest.mark.asyncio
    async def test_creates_repo_secret(self, byo_deps):
        from e2e_agent.service.byo.dispatch import byo_dispatch

        await byo_dispatch(
            job_id="byo-job-1",
            bus=byo_deps["bus"],
            backend=byo_deps["backend"],
            sandbox_config=byo_deps["sandbox_config"],
            github_client=byo_deps["github_client"],
            git_url="https://github.com/acme/webapp.git",
            signing_key="bb" * 32,
            callback_url="https://api.example.com/api/jobs/byo-job-1/feedback",
        )
        gh = byo_deps["github_client"]
        assert len(gh.secrets) == 1
        assert gh.secrets[0]["secret_name"] == "E2E_AGENT_SIGNING_KEY"

    @pytest.mark.asyncio
    async def test_emits_pull_request_opened(self, byo_deps):
        from e2e_agent.service.byo.dispatch import byo_dispatch

        events = []
        byo_deps["bus"].subscribe(lambda e: events.append(e))

        await byo_dispatch(
            job_id="byo-job-1",
            bus=byo_deps["bus"],
            backend=byo_deps["backend"],
            sandbox_config=byo_deps["sandbox_config"],
            github_client=byo_deps["github_client"],
            git_url="https://github.com/acme/webapp.git",
            signing_key="cc" * 32,
            callback_url="https://api.example.com/api/jobs/byo-job-1/feedback",
        )
        pr_events = [e for e in events if isinstance(e, PullRequestOpened)]
        assert len(pr_events) == 1
        assert pr_events[0].number == 1

    @pytest.mark.asyncio
    async def test_sandbox_teardown_on_success(self, byo_deps):
        from e2e_agent.service.byo.dispatch import byo_dispatch

        await byo_dispatch(
            job_id="byo-job-1",
            bus=byo_deps["bus"],
            backend=byo_deps["backend"],
            sandbox_config=byo_deps["sandbox_config"],
            github_client=byo_deps["github_client"],
            git_url="https://github.com/acme/webapp.git",
            signing_key="dd" * 32,
            callback_url="https://api.example.com/api/jobs/byo-job-1/feedback",
        )
        assert len(byo_deps["backend"]._sandboxes) == 0  # cleaned up

    @pytest.mark.asyncio
    async def test_with_custom_mode_and_prompt(self, byo_deps):
        from e2e_agent.service.byo.dispatch import byo_dispatch

        await byo_dispatch(
            job_id="byo-job-2",
            bus=byo_deps["bus"],
            backend=byo_deps["backend"],
            sandbox_config=byo_deps["sandbox_config"],
            github_client=byo_deps["github_client"],
            git_url="https://github.com/acme/webapp.git",
            signing_key="ee" * 32,
            callback_url="https://api.example.com/api/jobs/byo-job-2/feedback",
            mode="repair",
            prompt="Fix the login test",
        )
        gh = byo_deps["github_client"]
        assert len(gh.pull_requests) == 1
