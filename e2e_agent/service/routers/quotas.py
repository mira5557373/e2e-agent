# e2e_agent/service/routers/quotas.py
"""Quota enforcement functions (spec §9.5)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.enums import JobStatus
from e2e_agent.service.models import ArtifactMeta, Job, Project

CONCURRENT_LIMIT = 2
MONTHLY_LIMIT = 50
DAILY_WALLTIME_LIMIT = 14400
ARTIFACT_STORAGE_LIMIT = 21_474_836_480  # 20 GB
EVENTS_PAGE_LIMIT = 500


async def count_concurrent_jobs(
    session: AsyncSession,
    user_id: uuid.UUID,
) -> int:
    stmt = (
        select(func.count())
        .select_from(Job)
        .join(Project, Job.project_id == Project.id)
        .where(Project.user_id == user_id, Job.status == JobStatus.RUNNING)
    )
    result = await session.execute(stmt)
    return result.scalar_one()


async def check_concurrent_jobs(
    session: AsyncSession,
    user_id: uuid.UUID,
    limit: int = CONCURRENT_LIMIT,
) -> bool:
    return await count_concurrent_jobs(session, user_id) < limit


async def count_monthly_jobs(
    session: AsyncSession,
    user_id: uuid.UUID,
) -> int:
    now = datetime.now(UTC)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    stmt = (
        select(func.count())
        .select_from(Job)
        .join(Project, Job.project_id == Project.id)
        .where(Project.user_id == user_id, Job.created_at >= month_start)
    )
    result = await session.execute(stmt)
    return result.scalar_one()


async def check_monthly_jobs(
    session: AsyncSession,
    user_id: uuid.UUID,
    limit: int = MONTHLY_LIMIT,
) -> bool:
    return await count_monthly_jobs(session, user_id) < limit


async def sum_daily_walltime(
    session: AsyncSession,
    user_id: uuid.UUID,
) -> float:
    now = datetime.now(UTC)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    stmt = (
        select(Job.created_at, Job.completed_at)
        .join(Project, Job.project_id == Project.id)
        .where(
            Project.user_id == user_id,
            Job.created_at >= day_start,
            Job.completed_at.is_not(None),
        )
    )
    result = await session.execute(stmt)
    return sum((row.completed_at - row.created_at).total_seconds() for row in result)


async def check_daily_walltime(
    session: AsyncSession,
    user_id: uuid.UUID,
    limit_seconds: int = DAILY_WALLTIME_LIMIT,
) -> bool:
    return await sum_daily_walltime(session, user_id) < limit_seconds


async def sum_artifact_storage(
    session: AsyncSession,
    user_id: uuid.UUID,
) -> int:
    stmt = (
        select(func.coalesce(func.sum(ArtifactMeta.size_bytes), 0))
        .select_from(ArtifactMeta)
        .join(Job, ArtifactMeta.job_id == Job.id)
        .join(Project, Job.project_id == Project.id)
        .where(Project.user_id == user_id)
    )
    result = await session.execute(stmt)
    return result.scalar_one()


async def check_artifact_storage(
    session: AsyncSession,
    user_id: uuid.UUID,
    limit_bytes: int = ARTIFACT_STORAGE_LIMIT,
) -> bool:
    return await sum_artifact_storage(session, user_id) < limit_bytes


async def get_quota_usage(
    session: AsyncSession,
    user_id: uuid.UUID,
) -> dict:
    return {
        "concurrent_jobs": await count_concurrent_jobs(session, user_id),
        "monthly_jobs": await count_monthly_jobs(session, user_id),
        "daily_walltime_s": await sum_daily_walltime(session, user_id),
        "artifact_storage_bytes": await sum_artifact_storage(session, user_id),
    }
