"""Web service backend for e2e_agent (spec §9)."""

from e2e_agent.service.app import create_app
from e2e_agent.service.auth import PATScope, PATVault
from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.database import Base, create_engine_from_url, create_session_factory
from e2e_agent.service.enums import (
    ArtifactKind,
    JobMode,
    JobStatus,
    PATStatus,
    RunnerMode,
    RunStatus,
    UserStatus,
)
from e2e_agent.service.models import (
    PAT,
    ArtifactMeta,
    AuditLog,
    CostEvent,
    EventRow,
    Flow,
    Job,
    KnowledgeEntryRow,
    Project,
    Run,
    User,
)
from e2e_agent.service.routers import (
    admin_router,
    auth_router,
    jobs_router,
    me_router,
    project_router,
    stream_router,
)
from e2e_agent.service.static import mount_frontend

__all__ = [
    "ArtifactKind",
    "ArtifactMeta",
    "AuditLog",
    "Base",
    "CostEvent",
    "EventRow",
    "Flow",
    "Job",
    "JobMode",
    "JobStatus",
    "KnowledgeEntryRow",
    "PAT",
    "PATScope",
    "PATStatus",
    "PATVault",
    "Project",
    "Run",
    "RunStatus",
    "RunnerMode",
    "ServiceConfig",
    "User",
    "UserStatus",
    "admin_router",
    "auth_router",
    "create_app",
    "create_engine_from_url",
    "create_session_factory",
    "jobs_router",
    "me_router",
    "mount_frontend",
    "project_router",
    "stream_router",
]
