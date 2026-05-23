# e2e_agent/service/routers/jobs.py
"""Job lifecycle endpoints (spec §9.2)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.auth.deps import ActiveUserDep
from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.deps import get_config, get_db
from e2e_agent.service.models import Job, Project
from e2e_agent.service.routers.schemas import (
    JobResponse,
    job_response_from_model,
)

jobs_router = APIRouter(tags=["jobs"])
DbDep = Annotated[AsyncSession, Depends(get_db)]
ConfigDep = Annotated[ServiceConfig, Depends(get_config)]


async def _load_user_job(
    job_id: uuid.UUID,
    user: ActiveUserDep,
    db: DbDep,
) -> tuple[Job, Project]:
    job = await db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    project = await db.get(Project, job.project_id)
    if project is None or project.user_id != user.id:
        raise HTTPException(status_code=404, detail="job not found")
    return job, project


@jobs_router.get("/jobs/{job_id}")
async def get_job(
    job_id: uuid.UUID,
    user: ActiveUserDep,
    db: DbDep,
) -> JobResponse:
    job, _ = await _load_user_job(job_id, user, db)
    return job_response_from_model(job)
