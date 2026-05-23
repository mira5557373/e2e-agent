# tests/test_api_schemas.py
"""Tests for API request/response schemas (spec §9.2)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError


class TestProjectCreateRequest:
    def test_valid_project(self):
        from e2e_agent.service.routers.schemas import ProjectCreateRequest

        req = ProjectCreateRequest(
            git_url="https://github.com/user/repo",
            pat="ghp_abc123",
            base_url="https://app.example.com",
        )
        assert req.runner_mode == "managed"

    def test_byo_runner_mode(self):
        from e2e_agent.service.routers.schemas import ProjectCreateRequest

        req = ProjectCreateRequest(
            git_url="https://github.com/user/repo",
            pat="ghp_abc123",
            base_url="https://app.example.com",
            runner_mode="byo",
        )
        assert req.runner_mode == "byo"

    def test_rejects_invalid_runner_mode(self):
        from e2e_agent.service.routers.schemas import ProjectCreateRequest

        with pytest.raises(ValidationError, match="runner_mode"):
            ProjectCreateRequest(
                git_url="https://github.com/user/repo",
                pat="ghp_abc123",
                base_url="https://app.example.com",
                runner_mode="invalid",
            )

    def test_rejects_invalid_base_url(self):
        from e2e_agent.service.routers.schemas import ProjectCreateRequest

        with pytest.raises(ValidationError, match="base_url"):
            ProjectCreateRequest(
                git_url="https://github.com/user/repo",
                pat="ghp_abc123",
                base_url="ftp://bad.example.com",
            )

    def test_rejects_extra_fields(self):
        from e2e_agent.service.routers.schemas import ProjectCreateRequest

        with pytest.raises(ValidationError):
            ProjectCreateRequest(
                git_url="https://github.com/user/repo",
                pat="ghp_abc123",
                base_url="https://app.example.com",
                extra_field="bad",
            )


class TestJobCreateRequest:
    def test_valid_run_job(self):
        from e2e_agent.service.routers.schemas import JobCreateRequest

        req = JobCreateRequest(mode="run", prompt="test the login flow")
        assert req.mode == "run"
        assert req.force_rerun is False

    def test_valid_repair_with_scope(self):
        from e2e_agent.service.routers.schemas import JobCreateRequest

        req = JobCreateRequest(mode="repair", scope=["/login", "/signup"])
        assert req.scope == ["/login", "/signup"]

    def test_rejects_invalid_mode(self):
        from e2e_agent.service.routers.schemas import JobCreateRequest

        with pytest.raises(ValidationError, match="mode"):
            JobCreateRequest(mode="invalid")


class TestFeedbackRequest:
    def test_valid_passed(self):
        from e2e_agent.service.routers.schemas import FeedbackRequest

        req = FeedbackRequest(status="passed")
        assert req.report is None

    def test_valid_failed_with_report(self):
        from e2e_agent.service.routers.schemas import FeedbackRequest

        req = FeedbackRequest(status="failed", report={"errors": ["timeout"]})
        assert req.report == {"errors": ["timeout"]}

    def test_rejects_invalid_status(self):
        from e2e_agent.service.routers.schemas import FeedbackRequest

        with pytest.raises(ValidationError, match="status"):
            FeedbackRequest(status="maybe")


class TestResponseModels:
    def test_project_response_fields(self):
        from e2e_agent.service.routers.schemas import ProjectResponse

        resp = ProjectResponse(
            id="abc",
            git_url="https://g.com/r",
            base_url="https://a.com",
            runner_mode="managed",
            created_at="2026-01-01T00:00:00",
        )
        assert resp.id == "abc"

    def test_job_response_optional_fields(self):
        from e2e_agent.service.routers.schemas import JobResponse

        resp = JobResponse(
            id="abc",
            project_id="def",
            mode="run",
            status="queued",
            prompt=None,
            scope=None,
            force_rerun=False,
            sandbox_id=None,
            created_at="2026-01-01T00:00:00",
            completed_at=None,
        )
        assert resp.completed_at is None

    def test_event_list_response(self):
        from e2e_agent.service.routers.schemas import EventListResponse, EventResponse

        events = EventListResponse(
            events=[
                EventResponse(
                    event_id="01ABC",
                    seq=1,
                    type="JobStarted",
                    parent_event_id=None,
                    payload={"mode": "run"},
                    created_at="2026-01-01T00:00:00",
                )
            ]
        )
        assert len(events.events) == 1

    def test_pr_response_pending(self):
        from e2e_agent.service.routers.schemas import PRResponse

        resp = PRResponse(status="pending")
        assert resp.url is None
        assert resp.number is None
