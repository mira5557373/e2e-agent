# e2e_agent/service/routers/admin.py
"""Admin endpoints (spec §9.2, §9.5)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.auth.audit import log_action
from e2e_agent.service.auth.deps import require_admin
from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.deps import get_config, get_db, get_redis
from e2e_agent.service.enums import JobStatus
from e2e_agent.service.models import AuditLog, CostEvent, Job, Project, User
from e2e_agent.service.routers.quotas import get_quota_usage
from e2e_agent.service.routers.schemas import (
    AdminJobListResponse,
    AuditLogEntryResponse,
    AuditLogListResponse,
    CostSummaryResponse,
    JobResponse,
    QuotaUsageResponse,
    job_response_from_model,
)

admin_router = APIRouter(prefix="/admin", tags=["admin"])
DbDep = Annotated[AsyncSession, Depends(get_db)]
AdminDep = Annotated[User, Depends(require_admin)]
RedisDep = Annotated[object, Depends(get_redis)]
ConfigDep = Annotated[ServiceConfig, Depends(get_config)]


@admin_router.get("/audit")
async def admin_list_audit(
    admin: AdminDep,
    db: DbDep,
    action: str | None = None,
    actor_id: uuid.UUID | None = None,
    target_id: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> AuditLogListResponse:
    stmt = select(AuditLog)
    count_stmt = select(func.count(AuditLog.id))

    if action is not None:
        stmt = stmt.where(AuditLog.action == action)
        count_stmt = count_stmt.where(AuditLog.action == action)
    if actor_id is not None:
        stmt = stmt.where(AuditLog.actor_id == actor_id)
        count_stmt = count_stmt.where(AuditLog.actor_id == actor_id)
    if target_id is not None:
        stmt = stmt.where(AuditLog.target_id == target_id)
        count_stmt = count_stmt.where(AuditLog.target_id == target_id)
    if since is not None:
        stmt = stmt.where(AuditLog.created_at >= since)
        count_stmt = count_stmt.where(AuditLog.created_at >= since)
    if until is not None:
        stmt = stmt.where(AuditLog.created_at <= until)
        count_stmt = count_stmt.where(AuditLog.created_at <= until)

    total = (await db.execute(count_stmt)).scalar_one()
    stmt = stmt.order_by(AuditLog.created_at.desc()).offset(offset).limit(limit)
    result = await db.execute(stmt)
    entries = result.scalars().all()

    return AuditLogListResponse(
        entries=[
            AuditLogEntryResponse(
                id=str(e.id),
                actor_id=str(e.actor_id) if e.actor_id else None,
                action=e.action,
                target_id=e.target_id,
                payload=e.payload_json,
                created_at=e.created_at.isoformat(),
            )
            for e in entries
        ],
        total=total,
    )


@admin_router.get("/users/{user_id}/quotas")
async def admin_get_user_quotas(
    user_id: uuid.UUID,
    admin: AdminDep,
    db: DbDep,
    config: ConfigDep,
) -> QuotaUsageResponse:
    target_user = await db.get(User, user_id)
    if target_user is None:
        raise HTTPException(status_code=404, detail="user not found")
    usage = await get_quota_usage(db, user_id)
    return QuotaUsageResponse(
        concurrent_jobs=usage["concurrent_jobs"],
        concurrent_limit=config.max_concurrent_jobs_per_user,
        monthly_jobs=usage["monthly_jobs"],
        monthly_limit=config.monthly_job_limit,
        daily_walltime_s=usage["daily_walltime_s"],
        daily_walltime_limit_s=config.daily_walltime_limit_s,
        artifact_storage_bytes=usage["artifact_storage_bytes"],
        artifact_storage_limit_bytes=config.artifact_storage_limit_bytes,
    )


@admin_router.get("/jobs", response_model=AdminJobListResponse)
async def admin_list_jobs(
    admin: AdminDep,
    db: DbDep,
    status: str | None = None,
    user_id: uuid.UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> AdminJobListResponse:
    stmt = select(Job)
    count_stmt = select(func.count(Job.id))

    if status is not None:
        stmt = stmt.where(Job.status == status)
        count_stmt = count_stmt.where(Job.status == status)
    if user_id is not None:
        stmt = stmt.join(Project, Job.project_id == Project.id).where(Project.user_id == user_id)
        count_stmt = count_stmt.join(Project, Job.project_id == Project.id).where(
            Project.user_id == user_id
        )

    total = (await db.execute(count_stmt)).scalar_one()
    stmt = stmt.order_by(Job.created_at.desc()).offset(offset).limit(limit)
    result = await db.execute(stmt)
    jobs = result.scalars().all()

    return AdminJobListResponse(
        jobs=[job_response_from_model(j) for j in jobs],
        total=total,
    )


@admin_router.get("/jobs/{job_id}/cost")
async def admin_get_job_cost(
    job_id: uuid.UUID,
    admin: AdminDep,
    db: DbDep,
) -> CostSummaryResponse:
    job = await db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    stmt = select(
        func.coalesce(func.sum(CostEvent.tokens), 0),
        func.coalesce(func.sum(CostEvent.usd), 0.0),
        func.coalesce(func.sum(CostEvent.sandbox_cpu_seconds), 0.0),
        func.coalesce(func.sum(CostEvent.storage_bytes), 0),
        func.count(CostEvent.id),
    ).where(CostEvent.job_id == job_id)
    result = await db.execute(stmt)
    row = result.one()
    return CostSummaryResponse(
        job_id=str(job_id),
        total_tokens=row[0],
        total_usd=float(row[1]),
        total_sandbox_cpu_seconds=float(row[2]),
        total_storage_bytes=row[3],
        event_count=row[4],
    )


@admin_router.get("/jobs/{job_id}")
async def admin_get_job(
    job_id: uuid.UUID,
    admin: AdminDep,
    db: DbDep,
) -> JobResponse:
    job = await db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return job_response_from_model(job)


@admin_router.post("/jobs/{job_id}/kill")
async def admin_kill_job(
    job_id: uuid.UUID,
    admin: AdminDep,
    db: DbDep,
    redis: RedisDep,
) -> dict:
    job = await db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    if job.status in (JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED):
        raise HTTPException(status_code=409, detail="job already in terminal state")
    from e2e_agent.service.workers.cancel import request_cancel

    await request_cancel(redis, str(job.id))
    job.status = JobStatus.CANCELLED
    job.completed_at = datetime.now(UTC)
    await log_action(db, actor_id=admin.id, action="admin_kill_job", target_id=str(job.id))
    await db.commit()
    return {"status": "killed"}
