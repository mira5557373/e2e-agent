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


class TestQuotaUsageResponse:
    def test_all_fields(self):
        from e2e_agent.service.routers.schemas import QuotaUsageResponse

        resp = QuotaUsageResponse(
            concurrent_jobs=1,
            concurrent_limit=2,
            monthly_jobs=10,
            monthly_limit=50,
            daily_walltime_s=3600.0,
            daily_walltime_limit_s=14400,
            artifact_storage_bytes=1000,
            artifact_storage_limit_bytes=21_474_836_480,
        )
        assert resp.concurrent_jobs == 1
        assert resp.concurrent_limit == 2
        assert resp.artifact_storage_limit_bytes == 21_474_836_480


class TestAuditLogEntryResponse:
    def test_with_actor(self):
        from e2e_agent.service.routers.schemas import AuditLogEntryResponse

        resp = AuditLogEntryResponse(
            id="abc",
            actor_id="user-1",
            action="admin_kill_job",
            target_id="job-1",
            payload={"reason": "test"},
            created_at="2026-01-01T00:00:00",
        )
        assert resp.action == "admin_kill_job"

    def test_with_null_actor(self):
        from e2e_agent.service.routers.schemas import AuditLogEntryResponse

        resp = AuditLogEntryResponse(
            id="abc",
            actor_id=None,
            action="sandbox_crashed",
            target_id="job-1",
            payload=None,
            created_at="2026-01-01T00:00:00",
        )
        assert resp.actor_id is None


class TestAuditLogListResponse:
    def test_structure(self):
        from e2e_agent.service.routers.schemas import (
            AuditLogEntryResponse,
            AuditLogListResponse,
        )

        resp = AuditLogListResponse(
            entries=[
                AuditLogEntryResponse(
                    id="a",
                    actor_id=None,
                    action="x",
                    target_id="t",
                    payload=None,
                    created_at="2026-01-01T00:00:00",
                )
            ],
            total=1,
        )
        assert resp.total == 1
        assert len(resp.entries) == 1


class TestAdminJobListResponse:
    def test_structure(self):
        from e2e_agent.service.routers.schemas import (
            AdminJobListResponse,
            JobResponse,
        )

        resp = AdminJobListResponse(
            jobs=[
                JobResponse(
                    id="j1",
                    project_id="p1",
                    mode="run",
                    status="queued",
                    prompt=None,
                    scope=None,
                    force_rerun=False,
                    sandbox_id=None,
                    created_at="2026-01-01T00:00:00",
                    completed_at=None,
                )
            ],
            total=1,
        )
        assert resp.total == 1


class TestCostSummaryResponse:
    def test_all_fields(self):
        from e2e_agent.service.routers.schemas import CostSummaryResponse

        resp = CostSummaryResponse(
            job_id="j1",
            total_tokens=1000,
            total_usd=0.50,
            total_sandbox_cpu_seconds=120.5,
            total_storage_bytes=5000,
            event_count=3,
        )
        assert resp.total_usd == 0.50
        assert resp.event_count == 3
