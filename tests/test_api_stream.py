# tests/test_api_stream.py
"""Tests for WebSocket event streaming (spec §9.2)."""

from __future__ import annotations

import json

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from e2e_agent.service.auth.tokens import create_ws_token
from e2e_agent.service.models import Job, Project
from tests.conftest import FakeRedis


@pytest.fixture
async def ws_job(api_app, api_user):
    """Pre-seed a project + running job for WebSocket tests; return (job_id, ws_token)."""
    user, _ = api_user
    async with api_app.state.session_factory() as session:
        project = Project(
            user_id=user.id,
            git_url="https://g.com/ws",
            base_url="https://ws.test",
        )
        session.add(project)
        await session.flush()
        job = Job(project_id=project.id, mode="run", status="running")
        session.add(job)
        await session.commit()
        await session.refresh(job)
        job_id = str(job.id)
    token = create_ws_token(str(user.id), job_id, api_app.state.config.secret_key)
    return job_id, token


def _enter_test_client(api_app):
    """Enter TestClient context and restore FakeRedis after lifespan overwrites it."""
    fake_redis = FakeRedis()
    client = TestClient(api_app, raise_server_exceptions=False)
    client.__enter__()
    # Lifespan replaces redis with a real client; restore FakeRedis for tests
    api_app.state.redis = fake_redis
    return client, fake_redis


class TestJobStream:
    def test_rejects_missing_token(self, api_app, api_user):
        client, _ = _enter_test_client(api_app)
        try:
            with (
                pytest.raises(WebSocketDisconnect),
                client.websocket_connect("/api/jobs/some-job-id/stream"),
            ):
                pass
        finally:
            client.__exit__(None, None, None)

    def test_rejects_invalid_token(self, api_app, api_user):
        client, _ = _enter_test_client(api_app)
        try:
            with (
                pytest.raises(WebSocketDisconnect),
                client.websocket_connect("/api/jobs/some-job-id/stream?token=bad-token"),
            ):
                pass
        finally:
            client.__exit__(None, None, None)

    def test_connects_and_receives_event(self, api_app, ws_job):
        job_id, token = ws_job
        client, fake_redis = _enter_test_client(api_app)
        try:
            event_data = json.dumps({"type": "StepStarted", "seq": 1})
            fake_redis._pubsub_queue.put_nowait(
                {
                    "type": "message",
                    "channel": f"events:{job_id}".encode(),
                    "data": event_data.encode(),
                }
            )
            with client.websocket_connect(f"/api/jobs/{job_id}/stream?token={token}") as ws:
                data = ws.receive_text()
                parsed = json.loads(data)
                assert parsed["type"] == "StepStarted"
        finally:
            client.__exit__(None, None, None)
