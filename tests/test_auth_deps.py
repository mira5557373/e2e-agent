"""Tests for FastAPI auth dependencies (spec §11)."""

from __future__ import annotations

import uuid

import pytest
from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from e2e_agent.service.config import ServiceConfig
from e2e_agent.service.database import Base
from e2e_agent.service.models import User

SECRET = "test-secret-key-that-is-at-least-32-chars"


@pytest.fixture
async def auth_engine():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
async def auth_session_factory(auth_engine):
    return async_sessionmaker(auth_engine, expire_on_commit=False)


@pytest.fixture
async def test_user(auth_session_factory):
    async with auth_session_factory() as session:
        user = User(
            id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
            email="testuser@example.com",
            password_hash="hashed",
        )
        session.add(user)
        await session.commit()
    return user


@pytest.fixture
async def suspended_user(auth_session_factory):
    async with auth_session_factory() as session:
        user = User(
            id=uuid.UUID("00000000-0000-0000-0000-000000000002"),
            email="suspended@example.com",
            password_hash="hashed",
            status="suspended",
        )
        session.add(user)
        await session.commit()
    return user


@pytest.fixture
async def admin_user(auth_session_factory):
    async with auth_session_factory() as session:
        user = User(
            id=uuid.UUID("00000000-0000-0000-0000-000000000003"),
            email="admin@example.com",
            password_hash="hashed",
            is_admin=True,
        )
        session.add(user)
        await session.commit()
    return user


@pytest.fixture
def auth_app(auth_session_factory):
    from e2e_agent.service.auth.deps import get_current_user, require_active_user

    config = ServiceConfig(
        database_url="sqlite+aiosqlite:///:memory:",
        secret_key=SECRET,
    )
    app = FastAPI()
    app.state.config = config
    app.state.session_factory = auth_session_factory

    @app.get("/me")
    async def me(user: User = Depends(get_current_user)):  # noqa: B008
        return {"email": user.email, "id": str(user.id)}

    @app.get("/active")
    async def active(user: User = Depends(require_active_user)):  # noqa: B008
        return {"email": user.email}

    return app


class TestGetCurrentUser:
    async def test_valid_token(self, auth_app, test_user):
        from e2e_agent.service.auth.tokens import create_access_token

        token = create_access_token(str(test_user.id), SECRET)
        async with AsyncClient(
            transport=ASGITransport(app=auth_app), base_url="http://test"
        ) as client:
            resp = await client.get("/me", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200
        assert resp.json()["email"] == "testuser@example.com"

    async def test_missing_token(self, auth_app):
        async with AsyncClient(
            transport=ASGITransport(app=auth_app), base_url="http://test"
        ) as client:
            resp = await client.get("/me")
        # HTTPBearer(auto_error=True) returns 401 in FastAPI >=0.109
        assert resp.status_code == 401

    async def test_invalid_token(self, auth_app):
        async with AsyncClient(
            transport=ASGITransport(app=auth_app), base_url="http://test"
        ) as client:
            resp = await client.get("/me", headers={"Authorization": "Bearer garbage"})
        assert resp.status_code == 401

    async def test_nonexistent_user(self, auth_app):
        from e2e_agent.service.auth.tokens import create_access_token

        token = create_access_token(str(uuid.uuid4()), SECRET)
        async with AsyncClient(
            transport=ASGITransport(app=auth_app), base_url="http://test"
        ) as client:
            resp = await client.get("/me", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 401

    async def test_ws_token_rejected_for_http(self, auth_app, test_user):
        from e2e_agent.service.auth.tokens import create_ws_token

        token = create_ws_token(str(test_user.id), "job-1", SECRET)
        async with AsyncClient(
            transport=ASGITransport(app=auth_app), base_url="http://test"
        ) as client:
            resp = await client.get("/me", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 401


class TestRequireActiveUser:
    async def test_active_user_passes(self, auth_app, test_user):
        from e2e_agent.service.auth.tokens import create_access_token

        token = create_access_token(str(test_user.id), SECRET)
        async with AsyncClient(
            transport=ASGITransport(app=auth_app), base_url="http://test"
        ) as client:
            resp = await client.get("/active", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200

    async def test_suspended_user_rejected(self, auth_app, suspended_user):
        from e2e_agent.service.auth.tokens import create_access_token

        token = create_access_token(str(suspended_user.id), SECRET)
        async with AsyncClient(
            transport=ASGITransport(app=auth_app), base_url="http://test"
        ) as client:
            resp = await client.get("/active", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 403
