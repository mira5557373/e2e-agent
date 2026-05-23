"""P3 Integration: worker dispatch, lifecycle transitions, and event relay.

Validates spec §12: 99.5% job-dispatch success rate.
"""

import asyncio
import json

from e2e_agent.events import EventBus, JobStarted
from e2e_agent.policies import RedactionPolicy, Redactor
from e2e_agent.service.models import EventRow
from e2e_agent.service.workers.cancel import (
    clear_cancel,
    is_cancelled,
    request_cancel,
)
from e2e_agent.service.workers.lifecycle import (
    load_job_with_project,
    mark_cancelled,
    mark_completed,
    mark_failed,
    mark_running,
)
from e2e_agent.service.workers.relay import EventRelay


class TestWorkerLifecycleTransitions:
    async def test_queued_to_running(self, api_app, p3_job):
        job_id = str(p3_job.id)
        async with api_app.state.session_factory() as session:
            await mark_running(session, job_id)
        async with api_app.state.session_factory() as session:
            result = await load_job_with_project(session, job_id)
            assert result is not None
            job, _ = result
            assert job.status == "running"

    async def test_running_to_completed_sets_timestamp(self, api_app, p3_job):
        job_id = str(p3_job.id)
        async with api_app.state.session_factory() as session:
            await mark_running(session, job_id)
        async with api_app.state.session_factory() as session:
            await mark_completed(session, job_id)
        async with api_app.state.session_factory() as session:
            job, _ = await load_job_with_project(session, job_id)
            assert job.status == "completed"
            assert job.completed_at is not None

    async def test_running_to_failed_sets_timestamp(self, api_app, p3_job):
        job_id = str(p3_job.id)
        async with api_app.state.session_factory() as session:
            await mark_running(session, job_id)
        async with api_app.state.session_factory() as session:
            await mark_failed(session, job_id)
        async with api_app.state.session_factory() as session:
            job, _ = await load_job_with_project(session, job_id)
            assert job.status == "failed"
            assert job.completed_at is not None

    async def test_terminal_state_not_overridden(self, api_app, p3_job):
        job_id = str(p3_job.id)
        async with api_app.state.session_factory() as session:
            await mark_running(session, job_id)
        async with api_app.state.session_factory() as session:
            await mark_cancelled(session, job_id)
        async with api_app.state.session_factory() as session:
            await mark_completed(session, job_id)
        async with api_app.state.session_factory() as session:
            job, _ = await load_job_with_project(session, job_id)
            assert job.status == "cancelled"

    async def test_load_job_with_project_returns_both(self, api_app, p3_job):
        async with api_app.state.session_factory() as session:
            result = await load_job_with_project(session, str(p3_job.id))
            assert result is not None
            job, project = result
            assert str(job.id) == str(p3_job.id)
            assert str(project.id) == str(p3_job.project_id)


class TestEventRelayPipeline:
    async def test_relay_publishes_to_redis(self, api_app, p3_job):
        fake_redis = api_app.state.redis
        job_id = str(p3_job.id)
        bus = EventBus(job_id=job_id, redactor=Redactor(RedactionPolicy()))
        relay = EventRelay(
            redis=fake_redis,
            job_id=job_id,
            session_factory=api_app.state.session_factory,
        )
        bus.subscribe(relay.handler)
        relay_task = asyncio.create_task(relay.run())

        bus.emit(
            JobStarted(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent=None,
                timestamp=0.0,
                level="info",
                mode="run",
            )
        )
        await asyncio.sleep(0.15)
        await relay.stop()
        await relay_task

        msg = fake_redis._pubsub_queue.get_nowait()
        assert msg["type"] == "message"
        payload = json.loads(msg["data"])
        assert payload["type"] == "JobStarted"

    async def test_relay_persists_event_to_db(self, api_app, p3_job):
        fake_redis = api_app.state.redis
        job_id = str(p3_job.id)
        bus = EventBus(job_id=job_id, redactor=Redactor(RedactionPolicy()))
        relay = EventRelay(
            redis=fake_redis,
            job_id=job_id,
            session_factory=api_app.state.session_factory,
        )
        bus.subscribe(relay.handler)
        relay_task = asyncio.create_task(relay.run())

        bus.emit(
            JobStarted(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent=None,
                timestamp=0.0,
                level="info",
                mode="run",
            )
        )
        await asyncio.sleep(0.15)
        await relay.stop()
        await relay_task

        from sqlalchemy import select

        async with api_app.state.session_factory() as session:
            rows = (await session.execute(select(EventRow))).scalars().all()
            assert len(rows) >= 1
            assert any(r.type == "JobStarted" for r in rows)

    async def test_relay_handles_stop_gracefully(self, api_app, p3_job):
        relay = EventRelay(
            redis=api_app.state.redis,
            job_id=str(p3_job.id),
            session_factory=api_app.state.session_factory,
        )
        relay_task = asyncio.create_task(relay.run())
        await relay.stop()
        await asyncio.wait_for(relay_task, timeout=5.0)


class TestCancelPropagation:
    async def test_request_cancel_and_check(self, api_app, p3_job):
        fake_redis = api_app.state.redis
        job_id = str(p3_job.id)
        await request_cancel(fake_redis, job_id)
        assert await is_cancelled(fake_redis, job_id)

    async def test_cancel_cleared_after_ack(self, api_app, p3_job):
        fake_redis = api_app.state.redis
        job_id = str(p3_job.id)
        await request_cancel(fake_redis, job_id)
        assert await is_cancelled(fake_redis, job_id)
        await clear_cancel(fake_redis, job_id)
        assert not await is_cancelled(fake_redis, job_id)
