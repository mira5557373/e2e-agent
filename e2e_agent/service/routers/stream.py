# e2e_agent/service/routers/stream.py
"""WebSocket event streaming endpoint (spec §9.2)."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from e2e_agent.service.auth.deps import ws_authenticate
from e2e_agent.service.workers.relay import EVENTS_CHANNEL_PREFIX

stream_router = APIRouter(tags=["stream"])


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
