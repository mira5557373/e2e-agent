# tests/test_ws_resume.py
"""Tests for WebSocket resume protocol (Hello / EventBatch / EventStreamReset)."""

from __future__ import annotations

import uuid

import pytest
from starlette.testclient import TestClient
from ulid import ULID

from e2e_agent.service.auth.tokens import create_ws_token
from e2e_agent.service.models import EventRow, Job, Project
from tests.conftest import FakeRedis


@pytest.fixture
async def ws_job(api_app, api_user):
    """Pre-seed a project + running job; return (job_id, ws_token)."""
    user, _ = api_user
    async with api_app.state.session_factory() as session:
        project = Project(
            user_id=user.id,
            git_url="https://g.com/ws-resume",
            base_url="https://ws-resume.test",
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


@pytest.fixture
async def ws_job_with_events(api_app, ws_job):
    """Job with 5 events at seq 1,2,3,5,8."""
    job_id, token = ws_job
    async with api_app.state.session_factory() as session:
        for seq in (1, 2, 3, 5, 8):
            session.add(
                EventRow(
                    job_id=uuid.UUID(job_id),
                    seq=seq,
                    event_id=str(ULID()),
                    type="FlowStarted",
                    payload_json={"flow_title": f"flow-{seq}"},
                )
            )
        await session.commit()
    return job_id, token


@pytest.fixture
async def ws_job_past_end(api_app, ws_job):
    """Job with a single event at seq 1."""
    job_id, token = ws_job
    async with api_app.state.session_factory() as session:
        session.add(
            EventRow(
                job_id=uuid.UUID(job_id),
                seq=1,
                event_id=str(ULID()),
                type="FlowStarted",
                payload_json={"flow_title": "only-flow"},
            )
        )
        await session.commit()
    return job_id, token


@pytest.fixture
async def ws_job_many_events(api_app, ws_job):
    """Job with 1100 events (exceeds MAX_BATCH_SIZE of 1000)."""
    job_id, token = ws_job
    async with api_app.state.session_factory() as session:
        for seq in range(1, 1101):
            session.add(
                EventRow(
                    job_id=uuid.UUID(job_id),
                    seq=seq,
                    event_id=str(ULID()),
                    type="FlowStarted",
                    payload_json={"flow_title": f"flow-{seq}"},
                )
            )
        await session.commit()
    return job_id, token


@pytest.fixture
async def ws_job_with_screencast(api_app, ws_job):
    """Job with mixed event types including ScreencastFrame."""
    job_id, token = ws_job
    async with api_app.state.session_factory() as session:
        session.add(
            EventRow(
                job_id=uuid.UUID(job_id),
                seq=1,
                event_id=str(ULID()),
                type="JobStarted",
                payload_json={"mode": "run"},
            )
        )
        session.add(
            EventRow(
                job_id=uuid.UUID(job_id),
                seq=2,
                event_id=str(ULID()),
                type="ScreencastFrame",
                payload_json={"jpeg_base64": "abc"},
            )
        )
        session.add(
            EventRow(
                job_id=uuid.UUID(job_id),
                seq=3,
                event_id=str(ULID()),
                type="FlowStarted",
                payload_json={"flow_title": "login"},
            )
        )
        await session.commit()
    return job_id, token


def _enter_test_client(api_app):
    """Enter TestClient context and restore FakeRedis + session_factory after lifespan."""
    fake_redis = FakeRedis()
    # Save the session_factory/engine created by the api_app fixture (has seeded data)
    saved_session_factory = api_app.state.session_factory
    saved_engine = api_app.state.engine
    client = TestClient(api_app, raise_server_exceptions=False)
    client.__enter__()
    # Lifespan replaces everything; restore what the fixture set up
    api_app.state.redis = fake_redis
    api_app.state.session_factory = saved_session_factory
    api_app.state.engine = saved_engine
    return client, fake_redis


class TestWebSocketResume:
    def test_hello_zero_receives_empty_batch(self, api_app, ws_job):
        """Hello with last_seq=0 and no events in DB yields empty EventBatch."""
        job_id, token = ws_job
        client, _ = _enter_test_client(api_app)
        try:
            with client.websocket_connect(
                f"/api/jobs/{job_id}/stream?token={token}"
            ) as ws:
                ws.send_json({"type": "Hello", "last_seq": 0})
                data = ws.receive_json()
                assert data["type"] == "EventBatch"
                assert data["events"] == []
        finally:
            client.__exit__(None, None, None)

    def test_hello_with_last_seq_gets_missed_events(self, api_app, ws_job_with_events):
        """Hello with last_seq=2 returns only events with seq > 2."""
        job_id, token = ws_job_with_events
        client, _ = _enter_test_client(api_app)
        try:
            with client.websocket_connect(
                f"/api/jobs/{job_id}/stream?token={token}"
            ) as ws:
                ws.send_json({"type": "Hello", "last_seq": 2})
                data = ws.receive_json()
                assert data["type"] == "EventBatch"
                seqs = [e["seq"] for e in data["events"]]
                assert seqs == [3, 5, 8]
        finally:
            client.__exit__(None, None, None)

    def test_hello_past_end_receives_empty_batch(self, api_app, ws_job_past_end):
        """Hello with last_seq beyond all stored events yields empty EventBatch."""
        job_id, token = ws_job_past_end
        client, _ = _enter_test_client(api_app)
        try:
            with client.websocket_connect(
                f"/api/jobs/{job_id}/stream?token={token}"
            ) as ws:
                ws.send_json({"type": "Hello", "last_seq": 999})
                data = ws.receive_json()
                assert data["type"] == "EventBatch"
                assert data["events"] == []
        finally:
            client.__exit__(None, None, None)

    def test_too_many_events_sends_stream_reset(self, api_app, ws_job_many_events):
        """When missed events exceed MAX_BATCH_SIZE, server sends EventStreamReset."""
        job_id, token = ws_job_many_events
        client, _ = _enter_test_client(api_app)
        try:
            with client.websocket_connect(
                f"/api/jobs/{job_id}/stream?token={token}"
            ) as ws:
                ws.send_json({"type": "Hello", "last_seq": 0})
                data = ws.receive_json()
                assert data["type"] == "EventStreamReset"
                assert data["reason"] == "too_many_events"
                assert f"/api/jobs/{job_id}/events" in data["snapshot_url"]
        finally:
            client.__exit__(None, None, None)

    def test_screencast_frames_excluded_from_batch(
        self, api_app, ws_job_with_screencast
    ):
        """ScreencastFrame events are excluded from the EventBatch replay."""
        job_id, token = ws_job_with_screencast
        client, _ = _enter_test_client(api_app)
        try:
            with client.websocket_connect(
                f"/api/jobs/{job_id}/stream?token={token}"
            ) as ws:
                ws.send_json({"type": "Hello", "last_seq": 0})
                data = ws.receive_json()
                assert data["type"] == "EventBatch"
                types = [e["type"] for e in data["events"]]
                assert "ScreencastFrame" not in types
                assert "JobStarted" in types
                assert "FlowStarted" in types
                assert len(data["events"]) == 2
        finally:
            client.__exit__(None, None, None)
