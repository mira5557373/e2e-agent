"""Tests for EventRelay: EventBus → Redis pubsub + DB persistence."""

from __future__ import annotations

import asyncio
import json
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine

from e2e_agent.events import Event, EventBus, JobStarted, ScreencastFrame
from e2e_agent.service.database import Base, create_session_factory
from e2e_agent.service.models import EventRow
from e2e_agent.service.workers.relay import EVENTS_CHANNEL_PREFIX, EventRelay, serialize_event

JOB_ID = "01234567-89ab-cdef-0123-456789abcdef"


@pytest.fixture
async def relay_engine():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
def relay_sf(relay_engine):
    return create_session_factory(relay_engine)


@pytest.fixture
def mock_redis():
    r = AsyncMock()
    r.publish = AsyncMock(return_value=1)
    return r


class TestSerializeEvent:
    def test_includes_type_field(self):
        event = Event(
            event_id="abc",
            seq=1,
            parent_event_id=None,
            job_id="j1",
            flow_id=None,
            subagent=None,
            timestamp=1.0,
            level="info",
        )
        data = serialize_event(event)
        assert data["type"] == "Event"
        assert data["event_id"] == "abc"

    def test_subclass_type(self):
        event = JobStarted(
            event_id="abc",
            seq=1,
            parent_event_id=None,
            job_id="j1",
            flow_id=None,
            subagent="coordinator",
            timestamp=1.0,
            level="info",
            mode="run",
        )
        data = serialize_event(event)
        assert data["type"] == "JobStarted"
        assert data["mode"] == "run"


class TestEventRelayPublish:
    async def test_publishes_event_to_redis_channel(self, mock_redis, relay_sf):
        relay = EventRelay(redis=mock_redis, job_id=JOB_ID, session_factory=relay_sf)
        bus = EventBus(job_id=JOB_ID)
        bus.subscribe(relay.handler)

        task = asyncio.create_task(relay.run())
        bus.emit(
            Event(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="coordinator",
                timestamp=0.0,
                level="info",
            )
        )
        await relay.stop()
        await task

        mock_redis.publish.assert_called_once()
        channel = mock_redis.publish.call_args[0][0]
        assert channel == f"{EVENTS_CHANNEL_PREFIX}{JOB_ID}"

    async def test_payload_is_valid_json(self, mock_redis, relay_sf):
        relay = EventRelay(redis=mock_redis, job_id=JOB_ID, session_factory=relay_sf)
        bus = EventBus(job_id=JOB_ID)
        bus.subscribe(relay.handler)

        task = asyncio.create_task(relay.run())
        bus.emit(
            Event(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="coordinator",
                timestamp=0.0,
                level="info",
            )
        )
        await relay.stop()
        await task

        raw_payload = mock_redis.publish.call_args[0][1]
        data = json.loads(raw_payload)
        assert data["type"] == "Event"
        assert "seq" in data


class TestEventRelayPersist:
    async def test_persists_event_to_db(self, mock_redis, relay_engine, relay_sf):
        relay = EventRelay(redis=mock_redis, job_id=JOB_ID, session_factory=relay_sf)
        bus = EventBus(job_id=JOB_ID)
        bus.subscribe(relay.handler)

        task = asyncio.create_task(relay.run())
        bus.emit(
            Event(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="coordinator",
                timestamp=0.0,
                level="info",
            )
        )
        await relay.stop()
        await task

        async with relay_sf() as session:
            rows = (await session.execute(select(EventRow))).scalars().all()
            assert len(rows) == 1
            assert rows[0].type == "Event"
            assert rows[0].event_id is not None

    async def test_multiple_events_persisted(self, mock_redis, relay_engine, relay_sf):
        relay = EventRelay(redis=mock_redis, job_id=JOB_ID, session_factory=relay_sf)
        bus = EventBus(job_id=JOB_ID)
        bus.subscribe(relay.handler)

        task = asyncio.create_task(relay.run())
        for _ in range(3):
            bus.emit(
                Event(
                    event_id="",
                    seq=0,
                    parent_event_id=None,
                    job_id="",
                    flow_id=None,
                    subagent="coordinator",
                    timestamp=0.0,
                    level="info",
                )
            )
        await relay.stop()
        await task

        async with relay_sf() as session:
            rows = (await session.execute(select(EventRow))).scalars().all()
            assert len(rows) == 3


class TestEventRelayStop:
    async def test_stop_drains_queue(self, mock_redis, relay_sf):
        relay = EventRelay(redis=mock_redis, job_id=JOB_ID, session_factory=relay_sf)
        bus = EventBus(job_id=JOB_ID)
        bus.subscribe(relay.handler)

        task = asyncio.create_task(relay.run())
        bus.emit(
            Event(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="coordinator",
                timestamp=0.0,
                level="info",
            )
        )
        await relay.stop()
        await task

        assert mock_redis.publish.call_count == 1


class TestEventRelayErrorHandling:
    async def test_survives_publish_failure(self, mock_redis, relay_sf):
        mock_redis.publish = AsyncMock(side_effect=ConnectionError("Redis down"))
        relay = EventRelay(redis=mock_redis, job_id=JOB_ID, session_factory=relay_sf)
        bus = EventBus(job_id=JOB_ID)
        bus.subscribe(relay.handler)

        task = asyncio.create_task(relay.run())
        bus.emit(
            Event(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="coordinator",
                timestamp=0.0,
                level="info",
            )
        )
        await relay.stop()
        await task  # Should complete without raising

    async def test_survives_persist_failure(self, mock_redis, relay_sf):
        relay = EventRelay(
            redis=mock_redis,
            job_id="not-a-uuid",
            session_factory=relay_sf,
        )
        bus = EventBus(job_id="not-a-uuid")
        bus.subscribe(relay.handler)

        task = asyncio.create_task(relay.run())
        bus.emit(
            Event(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="coordinator",
                timestamp=0.0,
                level="info",
            )
        )
        await relay.stop()
        await task  # Should complete despite uuid.UUID() ValueError


class TestScreencastFrameFiltering:
    async def test_screencast_frame_published_but_not_persisted(
        self, mock_redis, relay_engine, relay_sf
    ):
        """ScreencastFrame events are published to Redis but NOT persisted to DB."""
        relay = EventRelay(redis=mock_redis, job_id=JOB_ID, session_factory=relay_sf)
        bus = EventBus(job_id=JOB_ID)
        bus.subscribe(relay.handler)

        task = asyncio.create_task(relay.run())

        # Emit a ScreencastFrame
        bus.emit(
            ScreencastFrame(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent=None,
                timestamp=0.0,
                level="debug",
                page_id="page-1",
                jpeg_base64="/9j/4AAQ",
                width=1280,
                height=720,
                timestamp_cdp=1000.0,
            )
        )

        # Also emit a regular event to verify it IS persisted
        bus.emit(
            Event(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="coordinator",
                timestamp=0.0,
                level="info",
            )
        )

        await relay.stop()
        await task

        # Both events should be published to Redis
        assert mock_redis.publish.call_count == 2

        # Only the regular Event should be persisted to DB (not ScreencastFrame)
        async with relay_sf() as session:
            rows = (await session.execute(select(EventRow))).scalars().all()
            assert len(rows) == 1
            assert rows[0].type == "Event"
