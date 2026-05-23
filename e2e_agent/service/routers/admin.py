# e2e_agent/service/routers/admin.py
"""Admin endpoints (spec §9.2, §9.5)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.auth.audit import log_action
from e2e_agent.service.auth.deps import require_admin
from e2e_agent.service.deps import get_db, get_redis
from e2e_agent.service.enums import JobStatus
from e2e_agent.service.models import Job, User
from e2e_agent.service.routers.schemas import JobResponse, job_response_from_model

admin_router = APIRouter(prefix="/admin", tags=["admin"])
DbDep = Annotated[AsyncSession, Depends(get_db)]
AdminDep = Annotated[User, Depends(require_admin)]
RedisDep = Annotated[object, Depends(get_redis)]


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
