"""P3 Integration: WebSocket event streaming and event relay pipeline.

Validates spec §9.2: WS /jobs/:id/stream.
"""

from __future__ import annotations

import asyncio
import json

import pytest
from httpx import ASGITransport, AsyncClient
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from e2e_agent.events import EventBus, JobStarted
from e2e_agent.policies import RedactionPolicy, Redactor
from e2e_agent.service.auth.tokens import create_ws_token
from e2e_agent.service.models import EventRow
from e2e_agent.service.workers.relay import EventRelay
from tests.conftest import FakeRedis, auth_headers


def _enter_test_client(api_app):
    """Enter TestClient context and restore FakeRedis after lifespan overwrites it."""
    fake_redis = FakeRedis()
    client = TestClient(api_app, raise_server_exceptions=False)
    client.__enter__()
    # Lifespan replaces redis with a real client; restore FakeRedis for tests
    api_app.state.redis = fake_redis
    return client, fake_redis


class TestWebSocketAuth:
    def test_missing_token_disconnects(self, api_app, api_user, p3_job):
        """WS connection without token is rejected with code 4001."""
        client, _ = _enter_test_client(api_app)
        try:
            with (
                pytest.raises(WebSocketDisconnect),
                client.websocket_connect(f"/api/jobs/{p3_job.id}/stream"),
            ):
                pass
        finally:
            client.__exit__(None, None, None)

    def test_invalid_token_disconnects(self, api_app, api_user, p3_job):
        """WS connection with invalid token is rejected with code 4001."""
        client, _ = _enter_test_client(api_app)
        try:
            with (
                pytest.raises(WebSocketDisconnect),
                client.websocket_connect(f"/api/jobs/{p3_job.id}/stream?token=invalid-token"),
            ):
                pass
        finally:
            client.__exit__(None, None, None)


class TestEventStreamPipeline:
    def test_valid_ws_token_connects_and_receives(self, api_app, api_user, p3_job):
        """WS connection with valid token is accepted; pre-enqueued event arrives."""
        user, _ = api_user
        job_id = str(p3_job.id)
        ws_token = create_ws_token(str(user.id), job_id, api_app.state.config.secret_key)
        client, fake_redis = _enter_test_client(api_app)
        try:
            event_data = json.dumps({"type": "JobStarted", "seq": 1})
            fake_redis._pubsub_queue.put_nowait(
                {
                    "type": "message",
                    "channel": f"events:{job_id}".encode(),
                    "data": event_data.encode(),
                }
            )
            with client.websocket_connect(f"/api/jobs/{job_id}/stream?token={ws_token}") as ws:
                data = ws.receive_text()
                parsed = json.loads(data)
                assert parsed["type"] == "JobStarted"
                assert parsed["seq"] == 1
        finally:
            client.__exit__(None, None, None)


class TestEventPersistence:
    async def test_relay_persists_and_api_returns(
        self,
        api_app,
        api_user,
        p3_job,
    ):
        """EventRelay persists events to DB, which are then accessible via API."""
        job_id = str(p3_job.id)
        bus = EventBus(job_id=job_id, redactor=Redactor(RedactionPolicy()))
        relay = EventRelay(
            redis=api_app.state.redis,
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

        _, token = api_user
        async with AsyncClient(
            transport=ASGITransport(app=api_app), base_url="http://test"
        ) as client:
            resp = await client.get(f"/api/jobs/{job_id}/events", headers=auth_headers(token))
            assert resp.status_code == 200
            events = resp.json()["events"]
            assert len(events) >= 1
            assert events[0]["type"] == "JobStarted"

    async def test_since_filter_works(self, api_app, api_user, p3_job):
        """Events endpoint ?since= filter returns only newer events."""
        async with api_app.state.session_factory() as session:
            for seq in range(1, 4):
                session.add(
                    EventRow(
                        job_id=p3_job.id,
                        seq=seq,
                        event_id=f"01TEST0000000000000000000{seq}",
                        type="TestEvent",
                        payload_json={},
                    )
                )
            await session.commit()

        _, token = api_user
        async with AsyncClient(
            transport=ASGITransport(app=api_app), base_url="http://test"
        ) as client:
            resp = await client.get(
                f"/api/jobs/{str(p3_job.id)}/events?since=1",
                headers=auth_headers(token),
            )
            assert resp.status_code == 200
            events = resp.json()["events"]
            assert len(events) >= 1
            assert all(e["seq"] > 1 for e in events)

    async def test_events_ordered_by_seq(self, api_app, api_user, p3_job):
        """Events are returned in seq order."""
        async with api_app.state.session_factory() as session:
            for seq in [3, 1, 2]:
                session.add(
                    EventRow(
                        job_id=p3_job.id,
                        seq=seq,
                        event_id=f"01ORDERTEST00000000000000{seq}",
                        type="OrderTest",
                        payload_json={},
                    )
                )
            await session.commit()

        _, token = api_user
        async with AsyncClient(
            transport=ASGITransport(app=api_app), base_url="http://test"
        ) as client:
            resp = await client.get(
                f"/api/jobs/{str(p3_job.id)}/events",
                headers=auth_headers(token),
            )
            assert resp.status_code == 200
            events = resp.json()["events"]
            seqs = [e["seq"] for e in events]
            assert seqs == sorted(seqs)
