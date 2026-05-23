"""API routers for the e2e-agent web service (spec §9.2)."""

from e2e_agent.service.routers.admin import admin_router
from e2e_agent.service.routers.deps import load_user_job, load_user_project
from e2e_agent.service.routers.jobs import jobs_router
from e2e_agent.service.routers.me import me_router
from e2e_agent.service.routers.projects import project_router
from e2e_agent.service.routers.quotas import (
    CONCURRENT_LIMIT,
    DAILY_WALLTIME_LIMIT,
    MONTHLY_LIMIT,
    check_concurrent_jobs,
    check_daily_walltime,
    check_monthly_jobs,
)
from e2e_agent.service.routers.schemas import (
    CancelResponse,
    EventListResponse,
    EventResponse,
    FeedbackRequest,
    JobCreateRequest,
    JobResponse,
    ProjectCreateRequest,
    ProjectResponse,
    PRResponse,
    ResumeResponse,
    job_response_from_model,
    project_response_from_model,
)
from e2e_agent.service.routers.stream import stream_router

__all__ = [
    "CONCURRENT_LIMIT",
    "CancelResponse",
    "DAILY_WALLTIME_LIMIT",
    "EventListResponse",
    "EventResponse",
    "FeedbackRequest",
    "JobCreateRequest",
    "JobResponse",
    "MONTHLY_LIMIT",
    "PRResponse",
    "ProjectCreateRequest",
    "ProjectResponse",
    "ResumeResponse",
    "admin_router",
    "check_concurrent_jobs",
    "check_daily_walltime",
    "check_monthly_jobs",
    "job_response_from_model",
    "jobs_router",
    "load_user_job",
    "load_user_project",
    "me_router",
    "project_router",
    "project_response_from_model",
    "stream_router",
]
