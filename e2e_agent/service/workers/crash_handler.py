"""Factory for SandboxReaper crash callback (spec §9.7)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from e2e_agent.service.auth.audit import log_action
from e2e_agent.service.workers.lifecycle import mark_job_crashed


def create_crash_handler(
    session_factory: async_sessionmaker[AsyncSession],
) -> Callable[[str, str], Awaitable[None]]:
    async def handler(sandbox_id: str, job_id: str) -> None:
        async with session_factory() as session:
            changed = await mark_job_crashed(session, job_id)
            if changed:
                await log_action(
                    session,
                    actor_id=None,
                    action="sandbox_crashed",
                    target_id=job_id,
                    payload={"sandbox_id": sandbox_id},
                )
            await session.commit()

    return handler
