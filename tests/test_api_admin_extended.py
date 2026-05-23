"""Tests for extended admin endpoints (spec §9.5, §9.7, §11)."""

from __future__ import annotations

import uuid

from e2e_agent.service.models import AuditLog
from tests.conftest import auth_headers


class TestAdminListAudit:
    async def test_returns_audit_entries(self, api_app, api_client, api_admin):
        admin, token = api_admin
        async with api_app.state.session_factory() as session:
            session.add(
                AuditLog(
                    actor_id=admin.id,
                    action="admin_kill_job",
                    target_id="job-1",
                )
            )
            session.add(
                AuditLog(
                    actor_id=admin.id,
                    action="admin_kill_job",
                    target_id="job-2",
                )
            )
            await session.commit()
        resp = await api_client.get("/admin/audit", headers=auth_headers(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2
        assert len(data["entries"]) == 2

    async def test_filters_by_action(self, api_app, api_client, api_admin):
        admin, token = api_admin
        async with api_app.state.session_factory() as session:
            session.add(AuditLog(actor_id=admin.id, action="admin_kill_job", target_id="j1"))
            session.add(AuditLog(actor_id=admin.id, action="quota_blocked", target_id="j2"))
            await session.commit()
        resp = await api_client.get(
            "/admin/audit",
            params={"action": "admin_kill_job"},
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["entries"][0]["action"] == "admin_kill_job"

    async def test_pagination(self, api_app, api_client, api_admin):
        admin, token = api_admin
        async with api_app.state.session_factory() as session:
            for i in range(5):
                session.add(AuditLog(actor_id=admin.id, action="test", target_id=f"t-{i}"))
            await session.commit()
        resp = await api_client.get(
            "/admin/audit",
            params={"limit": 2, "offset": 0},
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 5
        assert len(data["entries"]) == 2

    async def test_rejects_non_admin(self, api_app, api_client, api_user):
        _, token = api_user
        resp = await api_client.get("/admin/audit", headers=auth_headers(token))
        assert resp.status_code == 403

    async def test_includes_null_actor_entries(self, api_app, api_client, api_admin):
        admin, token = api_admin
        async with api_app.state.session_factory() as session:
            session.add(AuditLog(actor_id=None, action="sandbox_crashed", target_id="j1"))
            await session.commit()
        resp = await api_client.get("/admin/audit", headers=auth_headers(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["entries"][0]["actor_id"] is None


class TestAdminGetUserQuotas:
    async def test_returns_user_quotas(self, api_app, api_client, api_admin, api_user):
        admin, admin_token = api_admin
        user, _ = api_user
        resp = await api_client.get(
            f"/admin/users/{user.id}/quotas",
            headers=auth_headers(admin_token),
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["concurrent_jobs"] == 0
        assert data["concurrent_limit"] == 2
        assert data["monthly_limit"] == 50

    async def test_returns_404_for_nonexistent_user(self, api_app, api_client, api_admin):
        _, token = api_admin
        fake_id = uuid.uuid4()
        resp = await api_client.get(
            f"/admin/users/{fake_id}/quotas",
            headers=auth_headers(token),
        )
        assert resp.status_code == 404

    async def test_rejects_non_admin(self, api_app, api_client, api_user):
        user, token = api_user
        resp = await api_client.get(
            f"/admin/users/{user.id}/quotas",
            headers=auth_headers(token),
        )
        assert resp.status_code == 403
