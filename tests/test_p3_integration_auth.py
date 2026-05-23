"""P3 Integration: authentication flow across API endpoints.

Validates spec §12: zero PAT/secret leaks + auth correctness.
"""

from httpx import ASGITransport, AsyncClient

from tests.conftest import FakeRedis, auth_headers


class TestRegistrationLoginFlow:
    async def test_register_returns_token(self, api_client: AsyncClient):
        resp = await api_client.post(
            "/api/auth/register",
            json={
                "email": "reg@example.com",
                "password": "strongpassword123",
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert "token" in data
        assert data["user"]["email"] == "reg@example.com"

    async def test_login_returns_token(self, api_client: AsyncClient):
        await api_client.post(
            "/api/auth/register",
            json={
                "email": "login@example.com",
                "password": "strongpassword123",
            },
        )
        resp = await api_client.post(
            "/api/auth/login",
            json={
                "email": "login@example.com",
                "password": "strongpassword123",
            },
        )
        assert resp.status_code == 200
        assert "token" in resp.json()

    async def test_token_grants_protected_access(self, api_client: AsyncClient):
        resp = await api_client.post(
            "/api/auth/register",
            json={
                "email": "protected@example.com",
                "password": "strongpassword123",
            },
        )
        token = resp.json()["token"]
        resp = await api_client.get("/api/me/quotas", headers=auth_headers(token))
        assert resp.status_code == 200

    async def test_wrong_password_rejected(self, api_client: AsyncClient):
        await api_client.post(
            "/api/auth/register",
            json={
                "email": "wrongpw@example.com",
                "password": "correctpassword",
            },
        )
        resp = await api_client.post(
            "/api/auth/login",
            json={
                "email": "wrongpw@example.com",
                "password": "wrongpassword!!",
            },
        )
        assert resp.status_code in (401, 403)

    async def test_unauthenticated_request_blocked(self, api_client: AsyncClient):
        resp = await api_client.get("/api/me/quotas")
        assert resp.status_code in (401, 403)

    async def test_duplicate_email_rejected(self, api_client: AsyncClient):
        await api_client.post(
            "/api/auth/register",
            json={
                "email": "dupe@example.com",
                "password": "strongpassword123",
            },
        )
        resp = await api_client.post(
            "/api/auth/register",
            json={
                "email": "dupe@example.com",
                "password": "differentpassword",
            },
        )
        assert resp.status_code == 409


class TestAdminAccessControl:
    async def test_admin_accesses_admin_endpoint(
        self,
        api_client: AsyncClient,
        api_admin,
        p3_job,
    ):
        _, token = api_admin
        resp = await api_client.get(
            f"/api/admin/jobs/{p3_job.id}",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200

    async def test_regular_user_blocked_from_admin(
        self,
        api_client: AsyncClient,
        api_user,
        p3_job,
    ):
        _, token = api_user
        resp = await api_client.get(
            f"/api/admin/jobs/{p3_job.id}",
            headers=auth_headers(token),
        )
        assert resp.status_code == 403

    async def test_admin_views_other_users_job(
        self,
        api_client: AsyncClient,
        api_admin,
        p3_job,
    ):
        """Admin can see a job belonging to a different user."""
        _, token = api_admin
        resp = await api_client.get(
            f"/api/admin/jobs/{p3_job.id}",
            headers=auth_headers(token),
        )
        assert resp.status_code == 200
        assert resp.json()["id"] == str(p3_job.id)


class TestSingleTenantMode:
    async def test_single_tenant_token_grants_access(self):
        from e2e_agent.service import ServiceConfig, create_app
        from e2e_agent.service.auth.single_tenant import ensure_single_tenant_user
        from e2e_agent.service.database import (
            Base,
            create_engine_from_url,
            create_session_factory,
        )

        config = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="single-tenant-secret-key-32-chars!!",
            single_tenant=True,
            single_tenant_token="my-st-token",
        )
        app = create_app(config)
        engine = create_engine_from_url(config.database_url, echo=False)
        sf = create_session_factory(engine)
        app.state.engine = engine
        app.state.session_factory = sf
        app.state.redis = FakeRedis()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with sf() as session:
            await ensure_single_tenant_user(session)

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            resp = await client.get(
                "/api/me/quotas",
                headers={"Authorization": "Bearer my-st-token"},
            )
            assert resp.status_code == 200
        await engine.dispose()
