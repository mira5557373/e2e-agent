"""Job lifecycle database operations (spec §9.2, §9.5)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.enums import JobStatus
from e2e_agent.service.models import Job, Project


async def mark_running(session: AsyncSession, job_id: str) -> None:
    job = await session.get(Job, uuid.UUID(job_id))
    if job is not None and job.status == JobStatus.QUEUED:
        job.status = JobStatus.RUNNING
        await session.commit()


async def mark_completed(session: AsyncSession, job_id: str) -> None:
    job = await session.get(Job, uuid.UUID(job_id))
    if job is not None and job.status == JobStatus.RUNNING:
        job.status = JobStatus.COMPLETED
        job.completed_at = datetime.now(UTC)
        await session.commit()


async def mark_failed(session: AsyncSession, job_id: str) -> None:
    job = await session.get(Job, uuid.UUID(job_id))
    if job is not None and job.status in (JobStatus.QUEUED, JobStatus.RUNNING):
        job.status = JobStatus.FAILED
        job.completed_at = datetime.now(UTC)
        await session.commit()


async def mark_cancelled(session: AsyncSession, job_id: str) -> None:
    job = await session.get(Job, uuid.UUID(job_id))
    if job is not None and job.status in (JobStatus.QUEUED, JobStatus.RUNNING):
        job.status = JobStatus.CANCELLED
        job.completed_at = datetime.now(UTC)
        await session.commit()


async def load_job_with_project(session: AsyncSession, job_id: str) -> tuple[Job, Project] | None:
    job = await session.get(Job, uuid.UUID(job_id))
    if job is None:
        return None
    project = await session.get(Project, job.project_id)
    if project is None:
        return None
    return (job, project)


async def check_user_concurrency(session: AsyncSession, user_id: uuid.UUID, limit: int) -> bool:
    stmt = (
        select(func.count())
        .select_from(Job)
        .join(Project, Job.project_id == Project.id)
        .where(
            Project.user_id == user_id,
            Job.status == JobStatus.RUNNING,
        )
    )
    result = await session.execute(stmt)
    count = result.scalar_one()
    return count < limit


async def mark_job_crashed(session: AsyncSession, job_id: str) -> bool:
    job = await session.get(Job, uuid.UUID(job_id))
    if job is not None and job.status in (JobStatus.QUEUED, JobStatus.RUNNING):
        job.status = JobStatus.FAILED
        job.completed_at = datetime.now(UTC)
        return True
    return False
