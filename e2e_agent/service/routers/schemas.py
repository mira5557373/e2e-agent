"""Pydantic v2 request/response schemas for all API endpoints (spec §9.2)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, field_validator

if TYPE_CHECKING:
    from e2e_agent.service.models import Job, Project


class ProjectCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    git_url: str
    pat: str
    base_url: str
    runner_mode: str = "managed"

    @field_validator("runner_mode")
    @classmethod
    def _validate_runner_mode(cls, v: str) -> str:
        if v not in ("managed", "byo"):
            raise ValueError("runner_mode must be 'managed' or 'byo'")
        return v

    @field_validator("base_url")
    @classmethod
    def _validate_base_url(cls, v: str) -> str:
        if not v.startswith(("http://", "https://")):
            raise ValueError("base_url must start with http:// or https://")
        return v


class ProjectResponse(BaseModel):
    id: str
    git_url: str
    base_url: str
    runner_mode: str
    created_at: str


class JobCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: str
    prompt: str | None = None
    scope: list[str] | None = None
    force_rerun: bool = False

    @field_validator("mode")
    @classmethod
    def _validate_mode(cls, v: str) -> str:
        if v not in ("run", "repair", "explore"):
            raise ValueError("mode must be 'run', 'repair', or 'explore'")
        return v


class JobResponse(BaseModel):
    id: str
    project_id: str
    mode: str
    status: str
    prompt: str | None
    scope: list[str] | dict | None
    force_rerun: bool
    sandbox_id: str | None
    created_at: str
    completed_at: str | None


class EventResponse(BaseModel):
    event_id: str
    seq: int
    type: str
    parent_event_id: str | None
    payload: dict | None
    created_at: str


class EventListResponse(BaseModel):
    events: list[EventResponse]


class FeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str
    report: dict | None = None

    @field_validator("status")
    @classmethod
    def _validate_status(cls, v: str) -> str:
        if v not in ("passed", "failed"):
            raise ValueError("status must be 'passed' or 'failed'")
        return v


class PRResponse(BaseModel):
    url: str | None = None
    number: int | None = None
    status: str


class CancelResponse(BaseModel):
    status: str


class ResumeResponse(BaseModel):
    status: str


class QuotaUsageResponse(BaseModel):
    concurrent_jobs: int
    concurrent_limit: int
    monthly_jobs: int
    monthly_limit: int
    daily_walltime_s: float
    daily_walltime_limit_s: int
    artifact_storage_bytes: int
    artifact_storage_limit_bytes: int


class AuditLogEntryResponse(BaseModel):
    id: str
    actor_id: str | None
    action: str
    target_id: str
    payload: dict | None
    created_at: str


class AuditLogListResponse(BaseModel):
    entries: list[AuditLogEntryResponse]
    total: int


class AdminJobListResponse(BaseModel):
    jobs: list[JobResponse]
    total: int


class CostSummaryResponse(BaseModel):
    job_id: str
    total_tokens: int
    total_usd: float
    total_sandbox_cpu_seconds: float
    total_storage_bytes: int
    event_count: int


class ProjectListResponse(BaseModel):
    projects: list[ProjectResponse]
    total: int


class JobListResponse(BaseModel):
    jobs: list[JobResponse]
    total: int


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str
    password: str

    @field_validator("email")
    @classmethod
    def _validate_email(cls, v: str) -> str:
        if "@" not in v or "." not in v.split("@")[-1]:
            raise ValueError("invalid email address")
        return v.lower().strip()

    @field_validator("password")
    @classmethod
    def _validate_password(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("password must be at least 8 characters")
        return v


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str
    password: str

    @field_validator("email")
    @classmethod
    def _validate_email(cls, v: str) -> str:
        return v.lower().strip()


class AuthUserResponse(BaseModel):
    id: str
    email: str


class AuthResponse(BaseModel):
    token: str
    user: AuthUserResponse


class ArtifactItemResponse(BaseModel):
    id: str
    kind: str
    size_bytes: int
    content_type: str
    url: str


class ArtifactListResponse(BaseModel):
    artifacts: list[ArtifactItemResponse]


class DiffResponse(BaseModel):
    path: str
    original: str | None
    modified: str
    is_repair: bool


class FileAtResponse(BaseModel):
    path: str
    event_seq: int
    event_type: str


class TemplateCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    git_url: str
    base_url: str
    runner_mode: str = "managed"
    network_policy: dict | None = None
    redaction_policy: dict | None = None

    @field_validator("runner_mode")
    @classmethod
    def _validate_runner_mode(cls, v: str) -> str:
        if v not in ("managed", "byo"):
            raise ValueError("runner_mode must be 'managed' or 'byo'")
        return v

    @field_validator("base_url")
    @classmethod
    def _validate_base_url(cls, v: str) -> str:
        if not v.startswith(("http://", "https://")):
            raise ValueError("base_url must start with http:// or https://")
        return v


class TemplateResponse(BaseModel):
    id: str
    name: str
    git_url: str
    base_url: str
    runner_mode: str
    network_policy: dict | None
    redaction_policy: dict | None
    created_at: str


class TemplateListResponse(BaseModel):
    templates: list[TemplateResponse]
    total: int


class TemplateCreateProjectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pat: str


def project_response_from_model(project: Project) -> ProjectResponse:
    """Convert a SQLAlchemy Project model to a ProjectResponse schema."""
    return ProjectResponse(
        id=str(project.id),
        git_url=project.git_url,
        base_url=project.base_url,
        runner_mode=project.runner_mode,
        created_at=project.created_at.isoformat(),
    )


def job_response_from_model(job: Job) -> JobResponse:
    """Convert a SQLAlchemy Job model to a JobResponse schema."""
    return JobResponse(
        id=str(job.id),
        project_id=str(job.project_id),
        mode=job.mode,
        status=job.status,
        prompt=job.prompt,
        scope=job.scope,
        force_rerun=job.force_rerun,
        sandbox_id=job.sandbox_id,
        created_at=job.created_at.isoformat(),
        completed_at=job.completed_at.isoformat() if job.completed_at else None,
    )
