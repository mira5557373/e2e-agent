"""Tests for GET /api/jobs/{job_id}/file-at endpoint."""

from __future__ import annotations

import pytest
from ulid import ULID

from tests.conftest import auth_headers


class TestFileAt:
    @pytest.mark.asyncio
    async def test_returns_snapshot_at_seq(self, api_client, api_user, p3_project, p3_job):
        _, token = api_user
        # Seed file-changing events
        async with api_client._transport.app.state.session_factory() as session:
            from e2e_agent.service.models import EventRow

            session.add(
                EventRow(
                    job_id=p3_job.id,
                    seq=1,
                    event_id=str(ULID()),
                    type="JobStarted",
                    payload_json={"mode": "run"},
                )
            )
            session.add(
                EventRow(
                    job_id=p3_job.id,
                    seq=5,
                    event_id=str(ULID()),
                    type="DraftCompleted",
                    payload_json={"path": "tests/login.spec.ts"},
                )
            )
            session.add(
                EventRow(
                    job_id=p3_job.id,
                    seq=10,
                    event_id=str(ULID()),
                    type="FilePatched",
                    payload_json={"path": "tests/login.spec.ts", "description": "fix selector"},
                )
            )
            session.add(
                EventRow(
                    job_id=p3_job.id,
                    seq=15,
                    event_id=str(ULID()),
                    type="DraftCompleted",
                    payload_json={"path": "tests/checkout.spec.ts"},
                )
            )
            await session.commit()

        resp = await api_client.get(
            f"/api/jobs/{p3_job.id}/file-at?seq=12",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["path"] == "tests/login.spec.ts"
        assert data["event_seq"] == 10
        assert data["event_type"] == "FilePatched"

    @pytest.mark.asyncio
    async def test_returns_earliest_file_at_seq_1(self, api_client, api_user, p3_project, p3_job):
        _, token = api_user
        async with api_client._transport.app.state.session_factory() as session:
            from e2e_agent.service.models import EventRow

            session.add(
                EventRow(
                    job_id=p3_job.id,
                    seq=5,
                    event_id=str(ULID()),
                    type="DraftCompleted",
                    payload_json={"path": "tests/login.spec.ts"},
                )
            )
            await session.commit()

        resp = await api_client.get(
            f"/api/jobs/{p3_job.id}/file-at?seq=3",
            headers=auth_headers(token),
        )
        assert resp.status_code == 404
        assert "no file state" in resp.json()["detail"]

    @pytest.mark.asyncio
    async def test_returns_latest_file_when_seq_past_end(
        self, api_client, api_user, p3_project, p3_job
    ):
        _, token = api_user
        async with api_client._transport.app.state.session_factory() as session:
            from e2e_agent.service.models import EventRow

            session.add(
                EventRow(
                    job_id=p3_job.id,
                    seq=5,
                    event_id=str(ULID()),
                    type="DraftCompleted",
                    payload_json={"path": "tests/login.spec.ts"},
                )
            )
            await session.commit()

        resp = await api_client.get(
            f"/api/jobs/{p3_job.id}/file-at?seq=999",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["path"] == "tests/login.spec.ts"
        assert data["event_seq"] == 5

    @pytest.mark.asyncio
    async def test_404_for_other_users_job(self, api_client, api_admin, p3_job):
        _, admin_token = api_admin
        resp = await api_client.get(
            f"/api/jobs/{p3_job.id}/file-at?seq=1",
            headers=auth_headers(admin_token),
        )
        assert resp.status_code == 404
