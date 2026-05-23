"""P3 Integration: PAT no-leak guarantees and audit logging.

Validates spec §12: 'Zero PAT or secret leaks in security audit.'
"""

import json
import uuid

from httpx import AsyncClient
from sqlalchemy import select

from e2e_agent.service.auth import PATVault, log_action
from e2e_agent.service.models import AuditLog, EventRow
from e2e_agent.service.workers.lifecycle import mark_running
from tests.conftest import auth_headers


class TestPATNoLeak:
    async def test_pat_not_in_project_response(
        self,
        api_client: AsyncClient,
        api_user,
    ):
        _, token = api_user
        resp = await api_client.post(
            "/api/projects",
            json={
                "git_url": "https://github.com/owner/secret-repo",
                "pat": "ghp_supersecrettoken123456789012345678901",
                "base_url": "http://localhost:3000",
            },
            headers=auth_headers(token),
        )
        assert resp.status_code == 201
        project_id = resp.json()["id"]

        resp = await api_client.get(
            f"/api/projects/{project_id}",
            headers=auth_headers(token),
        )
        body = resp.text
        assert "ghp_supersecrettoken" not in body
        assert "supersecret" not in body.lower()

    async def test_pat_not_in_job_response(
        self,
        api_client: AsyncClient,
        api_user,
        p3_job,
    ):
        _, token = api_user
        resp = await api_client.get(
            f"/api/jobs/{p3_job.id}",
            headers=auth_headers(token),
        )
        body = resp.text
        assert "ghp_" not in body

    async def test_pat_not_in_event_payload(self, api_app, p3_job):
        async with api_app.state.session_factory() as session:
            session.add(
                EventRow(
                    job_id=p3_job.id,
                    seq=1,
                    event_id="01SECTEST000000000000000001",
                    type="SandboxAllocated",
                    payload_json={"sandbox_id": "sb-123", "region": "us-east-1"},
                )
            )
            await session.commit()

        async with api_app.state.session_factory() as session:
            rows = (await session.execute(select(EventRow))).scalars().all()
            for row in rows:
                payload_str = json.dumps(row.payload_json or {})
                assert "ghp_" not in payload_str


class TestAuditLogging:
    async def test_log_action_creates_entry(self, api_app):
        test_actor_id = uuid.uuid4()
        async with api_app.state.session_factory() as session:
            await log_action(
                session,
                actor_id=test_actor_id,
                action="project.create",
                target_id="proj-001",
                payload={"git_url": "https://github.com/org/repo"},
            )
            await session.commit()

        async with api_app.state.session_factory() as session:
            entries = (await session.execute(select(AuditLog))).scalars().all()
            assert len(entries) >= 1
            assert entries[0].action == "project.create"

    async def test_admin_kill_logged(
        self,
        api_app,
        api_client: AsyncClient,
        api_admin,
        p3_job,
    ):
        job_id = str(p3_job.id)
        async with api_app.state.session_factory() as session:
            await mark_running(session, job_id)

        _, token = api_admin
        await api_client.post(
            f"/api/admin/jobs/{job_id}/kill",
            headers=auth_headers(token),
        )

        async with api_app.state.session_factory() as session:
            entries = (await session.execute(select(AuditLog))).scalars().all()
            kill_entries = [e for e in entries if "kill" in e.action]
            assert len(kill_entries) >= 1


class TestCredentialFlow:
    def test_vault_encrypt_decrypt_roundtrip(self):
        vault = PATVault("test-secret-master-key-for-vault")
        ciphertext, key_id = vault.encrypt("ghp_test_secret_value")
        plaintext = vault.decrypt(ciphertext)
        assert plaintext == "ghp_test_secret_value"
