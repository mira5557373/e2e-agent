"""Background task to expire stale BYO jobs awaiting feedback (spec §9.6)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from e2e_agent.service.enums import JobStatus
from e2e_agent.service.models import Job


async def expire_stale_byo_jobs(
    *,
    session_factory: async_sessionmaker[AsyncSession],
    timeout_s: int = 1800,
) -> int:
    """Mark BYO jobs stuck in awaiting_feedback past timeout as failed.

    Returns the number of jobs expired.
    """
    cutoff = datetime.now(UTC) - timedelta(seconds=timeout_s)
    async with session_factory() as session:
        stmt = (
            update(Job)
            .where(
                Job.status == JobStatus.AWAITING_FEEDBACK,
                Job.feedback_signing_key.isnot(None),
                Job.completed_at < cutoff,
            )
            .values(status=JobStatus.FAILED)
        )
        result = await session.execute(stmt)
        await session.commit()
        return result.rowcount
