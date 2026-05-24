"""Event relay: EventBus → Redis pubsub + DB persistence (spec §9.4)."""

from __future__ import annotations

import asyncio
import dataclasses
import json
import logging
import uuid

from redis.asyncio import Redis as AsyncRedis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from e2e_agent.events import Event, ScreencastFrame
from e2e_agent.service.models import EventRow

EVENTS_CHANNEL_PREFIX = "events:"

logger = logging.getLogger(__name__)


def serialize_event(event: Event) -> dict:
    """Convert an Event dataclass to a dict with an added 'type' field."""
    data = dataclasses.asdict(event)
    data["type"] = type(event).__name__
    return data


class EventRelay:
    """Bridges sync EventBus handler to async Redis publish + DB persist.

    Usage:
        relay = EventRelay(redis=redis, job_id=job_id, session_factory=sf)
        bus.subscribe(relay.handler)
        task = asyncio.create_task(relay.run())
        # ... emit events via bus ...
        await relay.stop()
        await task
    """

    def __init__(
        self,
        redis: AsyncRedis,
        job_id: str,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        self._redis = redis
        self._job_id = job_id
        self._session_factory = session_factory
        self._queue: asyncio.Queue[Event | None] = asyncio.Queue()

    def handler(self, event: Event) -> None:
        """Sync handler suitable for EventBus.subscribe(). Enqueues for async processing."""
        self._queue.put_nowait(event)

    async def run(self) -> None:
        """Process events from the queue until a None sentinel is received."""
        while True:
            event = await self._queue.get()
            if event is None:
                break
            try:
                await self._publish(event)
            except Exception:
                logger.exception("Failed to publish event %s", event.event_id)
            if not isinstance(event, ScreencastFrame):
                try:
                    await self._persist(event)
                except Exception:
                    logger.exception("Failed to persist event %s", event.event_id)

    async def stop(self) -> None:
        """Signal the run loop to drain remaining events and exit."""
        self._queue.put_nowait(None)

    async def _publish(self, event: Event) -> None:
        channel = f"{EVENTS_CHANNEL_PREFIX}{self._job_id}"
        payload = serialize_event(event)
        await self._redis.publish(channel, json.dumps(payload))

    async def _persist(self, event: Event) -> None:
        async with self._session_factory() as session:
            row = EventRow(
                job_id=uuid.UUID(event.job_id),
                seq=event.seq,
                event_id=event.event_id,
                parent_event_id=event.parent_event_id,
                type=type(event).__name__,
                payload_json=serialize_event(event),
            )
            session.add(row)
            await session.commit()
