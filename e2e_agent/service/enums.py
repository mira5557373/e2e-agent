"""Service-specific enums for web service models (spec §9.1)."""

from enum import StrEnum


class UserStatus(StrEnum):
    """User account status."""

    ACTIVE = "active"
    SUSPENDED = "suspended"
    DELETED = "deleted"


class PATStatus(StrEnum):
    """Personal Access Token status."""

    VALID = "valid"
    INVALID = "invalid"
    EXPIRED = "expired"


class JobStatus(StrEnum):
    """Job execution status."""

    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    AWAITING_FEEDBACK = "awaiting_feedback"


class JobMode(StrEnum):
    """Job execution mode."""

    RUN = "run"
    REPAIR = "repair"
    EXPLORE = "explore"


class RunStatus(StrEnum):
    """Individual test run status."""

    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"


class ArtifactKind(StrEnum):
    """Type of artifact produced by a job."""

    TRACE = "trace"
    VIDEO = "video"
    SCREENSHOT = "screenshot"
    REPORT = "report"
    SCREENCAST = "screencast"


class RunnerMode(StrEnum):
    """Execution environment mode."""

    MANAGED = "managed"
    BYO = "byo"


class FeedbackStatus(StrEnum):
    """BYO runner feedback status."""

    PASSED = "passed"
    FAILED = "failed"
