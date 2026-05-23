"""Tests for service package exports and integration smoke."""

from __future__ import annotations

import httpx
from sqlalchemy.ext.asyncio import create_async_engine

from e2e_agent.service.database import Base, create_session_factory


class TestPackageExports:
    def test_all_config_exports(self):
        from e2e_agent.service import ServiceConfig  # noqa: F401

        assert ServiceConfig is not None

    def test_all_enum_exports(self):
        from e2e_agent.service import (  # noqa: F401
            ArtifactKind,
            JobMode,
            JobStatus,
            PATStatus,
            RunnerMode,
            RunStatus,
            UserStatus,
        )

        assert len(JobStatus) == 6

    def test_all_model_exports(self):
        from e2e_agent.service import (  # noqa: F401
            PAT,
            ArtifactMeta,
            AuditLog,
            CostEvent,
            EventRow,
            Flow,
            Job,
            KnowledgeEntryRow,
            Project,
            Run,
            User,
        )

        assert User.__tablename__ == "users"

    def test_app_factory_exports(self):
        from e2e_agent.service import create_app  # noqa: F401

        assert callable(create_app)

    def test_database_exports(self):
        from e2e_agent.service import (  # noqa: F401
            Base,
            create_engine_from_url,
            create_session_factory,
        )

        assert Base is not None

    def test_all_list_complete(self):
        import e2e_agent.service as svc

        assert hasattr(svc, "__all__")
        expected = {
            "ServiceConfig",
            "UserStatus",
            "PATStatus",
            "PATScope",
            "PATVault",
            "JobStatus",
            "JobMode",
            "RunStatus",
            "ArtifactKind",
            "RunnerMode",
            "Base",
            "create_engine_from_url",
            "create_session_factory",
            "User",
            "Project",
            "PAT",
            "Job",
            "Flow",
            "Run",
            "EventRow",
            "KnowledgeEntryRow",
            "ArtifactMeta",
            "CostEvent",
            "AuditLog",
            "create_app",
            "admin_router",
            "jobs_router",
            "me_router",
            "project_router",
            "stream_router",
            "auth_router",
            "mount_frontend",
        }
        assert expected == set(svc.__all__)


class TestIntegrationSmoke:
    async def test_full_app_health_check(self):
        from e2e_agent.service import ServiceConfig, create_app

        config = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="integration-test-secret-key-32ch!",
        )
        app = create_app(config)
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        app.state.engine = engine
        app.state.session_factory = create_session_factory(engine)

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            health = await client.get("/health")
            assert health.status_code == 200
            assert health.json()["status"] == "ok"

            ready = await client.get("/ready")
            assert ready.status_code == 200
            assert ready.json()["status"] == "ready"

            assert "X-Request-ID" in health.headers

        await engine.dispose()

    async def test_error_handling_wired(self):
        from e2e_agent.service import ServiceConfig, create_app

        config = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="integration-test-secret-key-32ch!",
        )
        app = create_app(config)

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/nonexistent")
            assert resp.status_code == 404
