"""Tests for database engine and session infrastructure."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from e2e_agent.service.database import Base, create_engine_from_url, create_session_factory


class TestBase:
    def test_has_metadata(self):
        assert hasattr(Base, "metadata")

    def test_is_declarative(self):
        from sqlalchemy.orm import DeclarativeBase

        assert issubclass(Base, DeclarativeBase)


class TestCreateEngineFromUrl:
    async def test_returns_async_engine(self):
        engine = create_engine_from_url("sqlite+aiosqlite:///:memory:")
        assert isinstance(engine, AsyncEngine)
        await engine.dispose()

    async def test_echo_flag(self):
        engine = create_engine_from_url("sqlite+aiosqlite:///:memory:", echo=True)
        assert engine.echo is True
        await engine.dispose()


class TestCreateSessionFactory:
    async def test_produces_async_sessions(self):
        engine = create_engine_from_url("sqlite+aiosqlite:///:memory:")
        factory = create_session_factory(engine)
        async with factory() as session:
            assert isinstance(session, AsyncSession)
        await engine.dispose()

    async def test_expire_on_commit_false(self):
        engine = create_engine_from_url("sqlite+aiosqlite:///:memory:")
        factory = create_session_factory(engine)
        async with factory() as session:
            assert session.sync_session.expire_on_commit is False
        await engine.dispose()


class TestCreateAll:
    async def test_metadata_create_all_runs(self):
        engine = create_engine_from_url("sqlite+aiosqlite:///:memory:")
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        await engine.dispose()
