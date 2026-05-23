"""Tests for audit logging (spec §11)."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from e2e_agent.service.database import Base
from e2e_agent.service.models import AuditLog, User


@pytest.fixture
async def audit_engine():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
async def audit_session(audit_engine):
    factory = async_sessionmaker(audit_engine, expire_on_commit=False)
    async with factory() as session:
        yield session


@pytest.fixture
async def actor(audit_session):
    user = User(email="auditor@example.com", password_hash="h")
    audit_session.add(user)
    await audit_session.flush()
    return user


class TestLogAction:
    async def test_creates_audit_entry(self, audit_session, actor):
        from e2e_agent.service.auth.audit import log_action

        target = str(uuid.uuid4())
        entry = await log_action(
            audit_session, actor_id=actor.id, action="pat.create", target_id=target
        )
        assert entry.action == "pat.create"
        assert entry.actor_id == actor.id
        assert entry.target_id == target

    async def test_entry_persisted(self, audit_session, actor):
        from e2e_agent.service.auth.audit import log_action

        await log_action(audit_session, actor_id=actor.id, action="pat.rotate", target_id="tid")
        result = await audit_session.execute(select(AuditLog))
        entry = result.scalar_one()
        assert entry.action == "pat.rotate"

    async def test_with_payload(self, audit_session, actor):
        from e2e_agent.service.auth.audit import log_action

        entry = await log_action(
            audit_session,
            actor_id=actor.id,
            action="pat.delete",
            target_id="tid",
            payload={"reason": "expired"},
        )
        assert entry.payload_json == {"reason": "expired"}

    async def test_without_payload(self, audit_session, actor):
        from e2e_agent.service.auth.audit import log_action

        entry = await log_action(
            audit_session, actor_id=actor.id, action="user.login", target_id="tid"
        )
        assert entry.payload_json is None

    async def test_returns_audit_log_instance(self, audit_session, actor):
        from e2e_agent.service.auth.audit import log_action

        entry = await log_action(audit_session, actor_id=actor.id, action="test", target_id="tid")
        assert isinstance(entry, AuditLog)
        assert isinstance(entry.id, uuid.UUID)
