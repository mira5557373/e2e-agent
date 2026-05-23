# e2e_agent/service/routers/deps.py
"""Ownership verification dependencies for API endpoints (spec §9.2)."""

from __future__ import annotations

import uuid

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.models import Job, Project, User


async def load_user_project(
    project_id: uuid.UUID,
    user: User,
    db: AsyncSession,
) -> Project:
    project = await db.get(Project, project_id)
    if project is None or project.user_id != user.id:
        raise HTTPException(status_code=404, detail="project not found")
    return project


async def load_user_job(
    job_id: uuid.UUID,
    user: User,
    db: AsyncSession,
) -> tuple[Job, Project]:
    job = await db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    project = await db.get(Project, job.project_id)
    if project is None or project.user_id != user.id:
        raise HTTPException(status_code=404, detail="job not found")
    return job, project
