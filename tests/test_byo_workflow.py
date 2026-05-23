"""Tests for BYO GitHub Actions workflow generation (spec §9.6)."""

from __future__ import annotations

import yaml


class TestGenerateWorkflow:
    def test_returns_valid_yaml(self):
        from e2e_agent.service.byo.workflow import generate_workflow

        content = generate_workflow(
            job_id="abc-123",
            callback_url="https://api.example.com/api/jobs/abc-123/feedback",
            branch="e2e-agent/abc-123",
        )
        parsed = yaml.safe_load(content)
        assert isinstance(parsed, dict)

    def test_triggers_on_push_to_branch(self):
        from e2e_agent.service.byo.workflow import generate_workflow

        content = generate_workflow(
            job_id="abc-123",
            callback_url="https://api.example.com/api/jobs/abc-123/feedback",
            branch="e2e-agent/abc-123",
        )
        parsed = yaml.safe_load(content)
        assert "e2e-agent/abc-123" in parsed["on"]["push"]["branches"]

    def test_has_playwright_run_step(self):
        from e2e_agent.service.byo.workflow import generate_workflow

        content = generate_workflow(
            job_id="j1",
            callback_url="https://api.example.com/api/jobs/j1/feedback",
            branch="e2e-agent/j1",
        )
        parsed = yaml.safe_load(content)
        steps = parsed["jobs"]["e2e-tests"]["steps"]
        step_names = [s.get("name", "") for s in steps]
        assert any("Playwright" in n or "playwright" in n for n in step_names)

    def test_has_callback_step_with_url(self):
        from e2e_agent.service.byo.workflow import generate_workflow

        url = "https://api.example.com/api/jobs/j1/feedback"
        content = generate_workflow(
            job_id="j1",
            callback_url=url,
            branch="e2e-agent/j1",
        )
        assert url in content

    def test_references_signing_secret(self):
        from e2e_agent.service.byo.workflow import generate_workflow

        content = generate_workflow(
            job_id="j1",
            callback_url="https://example.com/api/jobs/j1/feedback",
            branch="e2e-agent/j1",
        )
        assert "E2E_AGENT_SIGNING_KEY" in content

    def test_workflow_name_includes_job_id(self):
        from e2e_agent.service.byo.workflow import generate_workflow

        content = generate_workflow(
            job_id="job-42",
            callback_url="https://example.com/api/jobs/job-42/feedback",
            branch="e2e-agent/job-42",
        )
        parsed = yaml.safe_load(content)
        assert "job-42" in parsed["name"]

    def test_custom_test_command(self):
        from e2e_agent.service.byo.workflow import generate_workflow

        content = generate_workflow(
            job_id="j1",
            callback_url="https://example.com/api/jobs/j1/feedback",
            branch="e2e-agent/j1",
            test_command="pnpm exec playwright test --reporter=json",
        )
        assert "pnpm exec playwright test --reporter=json" in content
