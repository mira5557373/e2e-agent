# e2e_agent/service/routers/stream.py
"""WebSocket event streaming endpoint with resume protocol (spec §9.2, §10.7)."""

from __future__ import annotations

import asyncio
import json
import uuid

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from e2e_agent.service.auth.deps import ws_authenticate
from e2e_agent.service.models import EventRow
from e2e_agent.service.workers.relay import EVENTS_CHANNEL_PREFIX

stream_router = APIRouter(tags=["stream"])

MAX_BATCH_SIZE = 1000


async def _send_missed_events(
    websocket: WebSocket, db: AsyncSession, job_id: str, last_seq: int
) -> None:
    job_uuid = uuid.UUID(job_id)
    count_stmt = (
        select(func.count())
        .select_from(EventRow)
        .where(
            EventRow.job_id == job_uuid,
            EventRow.seq > last_seq,
            EventRow.type != "ScreencastFrame",
        )
    )
    count_result = await db.execute(count_stmt)
    total = count_result.scalar() or 0

    if total > MAX_BATCH_SIZE:
        await websocket.send_json(
            {
                "type": "EventStreamReset",
                "reason": "too_many_events",
                "snapshot_url": f"/api/jobs/{job_id}/events",
            }
        )
        return

    stmt = (
        select(EventRow)
        .where(
            EventRow.job_id == job_uuid,
            EventRow.seq > last_seq,
            EventRow.type != "ScreencastFrame",
        )
        .order_by(EventRow.seq)
        .limit(MAX_BATCH_SIZE)
    )
    result = await db.execute(stmt)
    rows = result.scalars().all()

    events = []
    for row in rows:
        payload = row.payload_json or {}
        events.append(
            {
                "event_id": row.event_id,
                "seq": row.seq,
                "type": row.type,
                "parent_event_id": row.parent_event_id,
                "job_id": str(row.job_id),
                **payload,
            }
        )

    await websocket.send_json({"type": "EventBatch", "events": events})


@stream_router.websocket("/jobs/{job_id}/stream")
async def job_stream(websocket: WebSocket, job_id: str) -> None:
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=4001, reason="missing token")
        return

    config = websocket.app.state.config
    try:
        ws_authenticate(token, job_id, config.secret_key)
    except ValueError:
        await websocket.close(code=4001, reason="invalid token")
        return

    await websocket.accept()

    try:
        hello_raw = await asyncio.wait_for(websocket.receive_text(), timeout=5.0)
        hello = json.loads(hello_raw)
        if hello.get("type") == "Hello":
            last_seq = hello.get("last_seq", 0)
            session_factory = websocket.app.state.session_factory
            async with session_factory() as db:
                await _send_missed_events(websocket, db, job_id, last_seq)
    except (TimeoutError, json.JSONDecodeError, KeyError):
        pass
    except WebSocketDisconnect:
        return

    redis = websocket.app.state.redis
    pubsub = redis.pubsub()
    channel = f"{EVENTS_CHANNEL_PREFIX}{job_id}"
    await pubsub.subscribe(channel)

    try:
        async for message in pubsub.listen():
            if message["type"] == "message":
                data = message["data"]
                if isinstance(data, bytes):
                    data = data.decode()
                await websocket.send_text(data)
    except (WebSocketDisconnect, asyncio.CancelledError):
        pass
    finally:
        await pubsub.unsubscribe(channel)
        await pubsub.aclose()
