"""Dramatiq actors for job dispatch (spec §9.1, §9.2)."""

from __future__ import annotations

import asyncio
import contextlib
import os
import time
from collections.abc import Awaitable, Callable

import dramatiq
from redis.asyncio import Redis as AsyncRedis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from e2e_agent.events import EventBus, JobCompleted, JobFailed, JobStarted
from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.database import create_engine_from_url, create_session_factory
from e2e_agent.service.workers.broker import JOB_QUEUE
from e2e_agent.service.workers.cancel import clear_cancel, watch_cancel
from e2e_agent.service.workers.heartbeat import Heartbeat
from e2e_agent.service.workers.lifecycle import (
    check_user_concurrency,
    load_job_with_project,
    mark_completed,
    mark_failed,
    mark_running,
)
from e2e_agent.service.workers.relay import EventRelay

RunFn = Callable[[EventBus], Awaitable[None]]


async def execute_job(
    job_id: str,
    *,
    session_factory: async_sessionmaker[AsyncSession],
    redis: AsyncRedis,
    config: ServiceConfig,
    run_fn: RunFn | None = None,
) -> None:
    """Core async logic for executing a job.

    Loads the job from DB, checks concurrency, runs the pipeline (or ``run_fn``
    for testing), and marks the job completed or failed.  Along the way it
    maintains a heartbeat, watches for cancellation, and relays events to Redis
    pubsub + DB.
    """
    async with session_factory() as session:
        result = await load_job_with_project(session, job_id)
        if result is None:
            return
        job_row, project_row = result

        if not await check_user_concurrency(
            session, project_row.user_id, config.max_concurrent_jobs_per_user
        ):
            await mark_failed(session, job_id)
            return

        await mark_running(session, job_id)
        mode = job_row.mode

    bus = EventBus(job_id=job_id)
    relay = EventRelay(redis=redis, job_id=job_id, session_factory=session_factory)
    bus.subscribe(relay.handler)
    relay_task = asyncio.create_task(relay.run())

    heartbeat = Heartbeat(redis=redis, job_id=job_id)
    await heartbeat.start()

    cancel_task = asyncio.create_task(watch_cancel(redis, job_id, lambda: None, interval=5.0))

    try:
        bus.emit(
            JobStarted(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="coordinator",
                timestamp=time.time(),
                level="info",
                mode=mode,
            )
        )

        if run_fn is not None:
            await run_fn(bus)

        async with session_factory() as session:
            await mark_completed(session, job_id)

        bus.emit(
            JobCompleted(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="coordinator",
                timestamp=time.time(),
                level="info",
            )
        )

    except Exception as exc:
        async with session_factory() as session:
            await mark_failed(session, job_id)

        bus.emit(
            JobFailed(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="coordinator",
                timestamp=time.time(),
                level="error",
                reason=type(exc).__name__,
                error=str(exc),
            )
        )

    finally:
        cancel_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await cancel_task
        await heartbeat.stop()
        await relay.stop()
        with contextlib.suppress(Exception):
            await relay_task
        await clear_cancel(redis, job_id)


def _load_config() -> ServiceConfig:
    """Build ServiceConfig from environment variables."""
    return ServiceConfig(
        database_url=os.environ["DATABASE_URL"],
        secret_key=os.environ["SECRET_KEY"],
    )


@dramatiq.actor(max_retries=0, queue_name=JOB_QUEUE)
def dispatch_job(job_id: str) -> None:
    """Dramatiq actor entry point — bridges sync Dramatiq to async execute_job."""
    asyncio.run(_dispatch_job(job_id))


async def _dispatch_job(job_id: str) -> None:
    config = _load_config()
    engine = create_engine_from_url(config.database_url)
    session_factory = create_session_factory(engine)
    redis = AsyncRedis.from_url(config.redis_url)
    try:
        await execute_job(
            job_id,
            session_factory=session_factory,
            redis=redis,
            config=config,
        )
    finally:
        await redis.aclose()
        await engine.dispose()
