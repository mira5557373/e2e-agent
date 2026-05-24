"""SQLAlchemy models for all spec §9.1 database tables."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func
from sqlalchemy.types import JSON

from e2e_agent.service.database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(Text)
    mfa_secret: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    status: Mapped[str] = mapped_column(String(20), default="active")
    telemetry_opt_in: Mapped[bool] = mapped_column(default=False)
    is_admin: Mapped[bool] = mapped_column(default=False)

    projects: Mapped[list[Project]] = relationship(back_populates="user")
    pats: Mapped[list[PAT]] = relationship(back_populates="user")
    templates: Mapped[list[ProjectTemplate]] = relationship(back_populates="user")


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    git_url: Mapped[str] = mapped_column(Text)
    base_url: Mapped[str] = mapped_column(Text)
    runner_mode: Mapped[str] = mapped_column(String(20), default="managed")
    network_policy: Mapped[dict | None] = mapped_column(JSON, default=None)
    redaction_policy: Mapped[dict | None] = mapped_column(JSON, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    user: Mapped[User] = relationship(back_populates="projects")
    pats: Mapped[list[PAT]] = relationship(back_populates="project")
    jobs: Mapped[list[Job]] = relationship(back_populates="project")
    knowledge_entries: Mapped[list[KnowledgeEntryRow]] = relationship(back_populates="project")


class PAT(Base):
    __tablename__ = "pats"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id"), index=True)
    ciphertext: Mapped[str] = mapped_column(Text)
    key_id: Mapped[str] = mapped_column(String(64))
    scope_validated: Mapped[bool] = mapped_column(default=False)
    last_probed: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    status: Mapped[str] = mapped_column(String(20), default="valid")

    user: Mapped[User] = relationship(back_populates="pats")
    project: Mapped[Project] = relationship(back_populates="pats")


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id"), index=True)
    mode: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="queued")
    prompt: Mapped[str | None] = mapped_column(Text, default=None)
    scope: Mapped[dict | None] = mapped_column(JSON, default=None)
    force_rerun: Mapped[bool] = mapped_column(default=False)
    sandbox_id: Mapped[str | None] = mapped_column(String(64), default=None)
    feedback_signing_key: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)

    project: Mapped[Project] = relationship(back_populates="jobs")
    runs: Mapped[list[Run]] = relationship(back_populates="job")
    flows: Mapped[list[Flow]] = relationship(back_populates="job")
    events: Mapped[list[EventRow]] = relationship(back_populates="job")
    artifacts: Mapped[list[ArtifactMeta]] = relationship(back_populates="job")
    cost_events: Mapped[list[CostEvent]] = relationship(back_populates="job")


class Flow(Base):
    __tablename__ = "flows"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id"), index=True)
    priority: Mapped[int] = mapped_column(default=0)
    role: Mapped[str] = mapped_column(String(20))
    route: Mapped[str] = mapped_column(Text)
    intent_hash: Mapped[str] = mapped_column(String(64))
    payload_json: Mapped[dict | None] = mapped_column(JSON, default=None)

    job: Mapped[Job] = relationship(back_populates="flows")


class Run(Base):
    __tablename__ = "runs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id"), index=True)
    flow_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("flows.id"), default=None)
    status: Mapped[str] = mapped_column(String(20), default="running")
    iterations: Mapped[int] = mapped_column(default=0)
    cost_tokens: Mapped[int] = mapped_column(default=0)
    cost_usd: Mapped[float] = mapped_column(default=0.0)
    final_path: Mapped[str | None] = mapped_column(Text, default=None)
    started_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)

    job: Mapped[Job] = relationship(back_populates="runs")


class EventRow(Base):
    __tablename__ = "events"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id"), index=True)
    seq: Mapped[int] = mapped_column()
    event_id: Mapped[str] = mapped_column(String(26), unique=True)
    parent_event_id: Mapped[str | None] = mapped_column(String(26), default=None)
    type: Mapped[str] = mapped_column(String(50))
    payload_json: Mapped[dict | None] = mapped_column(JSON, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    job: Mapped[Job] = relationship(back_populates="events")


class KnowledgeEntryRow(Base):
    __tablename__ = "knowledge_entries"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.id"), index=True)
    kind: Mapped[str] = mapped_column(String(40))
    file_path: Mapped[str] = mapped_column(Text)
    sha: Mapped[str] = mapped_column(String(64))
    version_counter: Mapped[int] = mapped_column(default=1)
    payload_json: Mapped[dict | None] = mapped_column(JSON, default=None)
    encrypted: Mapped[bool] = mapped_column(default=False)

    project: Mapped[Project] = relationship(back_populates="knowledge_entries")

    __table_args__ = (
        Index("ix_ke_project_kind_path", "project_id", "kind", "file_path", unique=True),
    )


class ArtifactMeta(Base):
    __tablename__ = "artifacts_meta"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    s3_key: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column()
    content_type: Mapped[str] = mapped_column(String(128))
    retention_until: Mapped[datetime | None] = mapped_column(DateTime, default=None)

    job: Mapped[Job] = relationship(back_populates="artifacts")


class CostEvent(Base):
    __tablename__ = "cost_events"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id"), index=True)
    tokens: Mapped[int] = mapped_column(default=0)
    usd: Mapped[float] = mapped_column(default=0.0)
    sandbox_cpu_seconds: Mapped[float] = mapped_column(default=0.0)
    storage_bytes: Mapped[int] = mapped_column(default=0)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    job: Mapped[Job] = relationship(back_populates="cost_events")


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id"), index=True, nullable=True, default=None
    )
    action: Mapped[str] = mapped_column(String(50))
    target_id: Mapped[str] = mapped_column(String(64))
    payload_json: Mapped[dict | None] = mapped_column(JSON, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class ProjectTemplate(Base):
    __tablename__ = "project_templates"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    git_url: Mapped[str] = mapped_column(Text)
    base_url: Mapped[str] = mapped_column(Text)
    runner_mode: Mapped[str] = mapped_column(String(20), default="managed")
    network_policy: Mapped[dict | None] = mapped_column(JSON, default=None)
    redaction_policy: Mapped[dict | None] = mapped_column(JSON, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    user: Mapped[User] = relationship(back_populates="templates")
