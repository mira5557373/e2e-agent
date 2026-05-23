"""Dramatiq actors for job dispatch (spec §9.1, §9.2, §9.6)."""

from __future__ import annotations

import asyncio
import contextlib
import os
import time
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

import dramatiq
from redis.asyncio import Redis as AsyncRedis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from e2e_agent.events import EventBus, JobCompleted, JobFailed, JobStarted
from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.database import create_engine_from_url, create_session_factory
from e2e_agent.service.enums import JobStatus
from e2e_agent.service.models import Job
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
    github_client: object | None = None,
    sandbox_backend: object | None = None,
) -> None:
    """Core async logic for executing a job.

    Loads the job from DB, checks concurrency, runs the pipeline (or ``run_fn``
    for testing), and marks the job completed or failed.  Along the way it
    maintains a heartbeat, watches for cancellation, and relays events to Redis
    pubsub + DB.

    For BYO runner projects (``runner_mode == "byo"``), delegates to
    :func:`~e2e_agent.service.byo.dispatch.byo_dispatch` and marks the job
    ``AWAITING_FEEDBACK`` instead of ``COMPLETED``.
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
        runner_mode = project_row.runner_mode
        signing_key = job_row.feedback_signing_key
        git_url = project_row.git_url
        scope = job_row.scope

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

        if runner_mode == "byo" and signing_key:
            from e2e_agent.service.auth.vault import PATVault
            from e2e_agent.service.byo.dispatch import byo_dispatch
            from e2e_agent.service.byo.github_client import StubGitHubClient
            from e2e_agent.service.models import PAT
            from e2e_agent.service.orchestrator.stub_backend import StubSandboxBackend
            from e2e_agent.service.orchestrator.wiring import sandbox_config_from_service

            sb_config = sandbox_config_from_service(config)
            callback_url = (
                f"{config.byo_callback_base_url}/api/jobs/{job_id}/feedback"
                if config.byo_callback_base_url
                else f"http://localhost:8000/api/jobs/{job_id}/feedback"
            )

            pat_value: str | None = None
            async with session_factory() as session:
                pat_stmt = select(PAT).where(PAT.project_id == project_row.id)
                pat_result = await session.execute(pat_stmt)
                pat_row = pat_result.scalar_one_or_none()
                if pat_row:
                    vault = PATVault(config.secret_key)
                    pat_value = vault.decrypt(pat_row.ciphertext)

            effective_backend = (
                sandbox_backend if sandbox_backend is not None else StubSandboxBackend()
            )
            effective_gh = github_client if github_client is not None else StubGitHubClient()

            await byo_dispatch(
                job_id=job_id,
                bus=bus,
                backend=effective_backend,
                sandbox_config=sb_config,
                github_client=effective_gh,
                git_url=git_url,
                signing_key=signing_key,
                callback_url=callback_url,
                pat=pat_value,
                mode=mode,
                prompt=job_row.prompt,
                scope=scope,
            )

            async with session_factory() as session:
                stmt = select(Job).where(Job.id == uuid.UUID(job_id))
                result = await session.execute(stmt)
                j = result.scalar_one()
                j.status = JobStatus.AWAITING_FEEDBACK
                j.completed_at = datetime.now(UTC)
                await session.commit()
        elif run_fn is not None:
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
        else:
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
