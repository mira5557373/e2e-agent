# tests/test_api_exports.py
"""Tests for routers package __all__ completeness."""

from __future__ import annotations

import e2e_agent.service.routers as routers_pkg


class TestRoutersExports:
    def test_all_routers_in_all(self):
        expected = {
            "admin_router",
            "jobs_router",
            "project_router",
            "stream_router",
        }
        assert expected.issubset(set(routers_pkg.__all__))

    def test_schemas_importable(self):
        from e2e_agent.service.routers.schemas import (
            CancelResponse,
            EventListResponse,
            EventResponse,
            FeedbackRequest,
            JobCreateRequest,
            JobResponse,
            PRResponse,
            ProjectCreateRequest,
            ProjectResponse,
            ResumeResponse,
        )

        assert ProjectCreateRequest is not None
        assert JobResponse is not None

    def test_deps_importable(self):
        from e2e_agent.service.routers.deps import load_user_job, load_user_project

        assert load_user_project is not None
        assert load_user_job is not None

    def test_quotas_importable(self):
        from e2e_agent.service.routers.quotas import (
            CONCURRENT_LIMIT,
            DAILY_WALLTIME_LIMIT,
            MONTHLY_LIMIT,
            check_concurrent_jobs,
            check_daily_walltime,
            check_monthly_jobs,
        )

        assert CONCURRENT_LIMIT == 2
        assert MONTHLY_LIMIT == 50
        assert DAILY_WALLTIME_LIMIT == 14400

    def test_schema_converters_importable(self):
        from e2e_agent.service.routers.schemas import (
            job_response_from_model,
            project_response_from_model,
        )

        assert callable(job_response_from_model)
        assert callable(project_response_from_model)
