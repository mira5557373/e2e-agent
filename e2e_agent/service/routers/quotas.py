# e2e_agent/service/routers/quotas.py
"""Quota enforcement functions (spec §9.5)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.enums import JobStatus
from e2e_agent.service.models import Job, Project

CONCURRENT_LIMIT = 2
MONTHLY_LIMIT = 50
DAILY_WALLTIME_LIMIT = 14400
EVENTS_PAGE_LIMIT = 500


async def check_concurrent_jobs(
    session: AsyncSession,
    user_id: uuid.UUID,
    limit: int = CONCURRENT_LIMIT,
) -> bool:
    stmt = (
        select(func.count())
        .select_from(Job)
        .join(Project, Job.project_id == Project.id)
        .where(Project.user_id == user_id, Job.status == JobStatus.RUNNING)
    )
    result = await session.execute(stmt)
    return result.scalar_one() < limit


async def check_monthly_jobs(
    session: AsyncSession,
    user_id: uuid.UUID,
    limit: int = MONTHLY_LIMIT,
) -> bool:
    now = datetime.now(UTC)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    stmt = (
        select(func.count())
        .select_from(Job)
        .join(Project, Job.project_id == Project.id)
        .where(Project.user_id == user_id, Job.created_at >= month_start)
    )
    result = await session.execute(stmt)
    return result.scalar_one() < limit


async def check_daily_walltime(
    session: AsyncSession,
    user_id: uuid.UUID,
    limit_seconds: int = DAILY_WALLTIME_LIMIT,
) -> bool:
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
    total = sum((row.completed_at - row.created_at).total_seconds() for row in result)
    return total < limit_seconds
