"""Tests for SandboxReaper crash detection (spec §9.7)."""

import time
from unittest.mock import AsyncMock

import pytest

from e2e_agent.service.orchestrator.pool import WarmPool
from e2e_agent.service.orchestrator.reaper import SandboxReaper


@pytest.fixture
def pool(stub_backend, sandbox_config, pool_config):
    return WarmPool(
        backend=stub_backend,
        sandbox_config=sandbox_config,
        pool_config=pool_config,
    )


@pytest.fixture
def mock_redis():
    redis = AsyncMock()
    redis.get = AsyncMock(return_value=None)
    return redis


@pytest.fixture
def on_crash():
    return AsyncMock()


@pytest.fixture
def reaper(mock_redis, pool, on_crash):
    return SandboxReaper(
        redis=mock_redis,
        pool=pool,
        on_crash=on_crash,
        interval=1.0,
        crash_threshold_s=90,
    )


def _age_sandbox(info, seconds: float = 200) -> None:
    """Set allocated_at far enough in the past to exceed the crash threshold."""
    info.allocated_at = time.time() - seconds


class TestCheckOnce:
    async def test_detects_missing_heartbeat(self, reaper, pool, mock_redis, on_crash):
        mock_redis.get = AsyncMock(return_value=None)
        info = await pool.acquire("job-1")
        _age_sandbox(info)
        crashed = await reaper.check_once()
        assert info.sandbox_id in crashed
        assert pool.active_count == 0
        on_crash.assert_awaited_once_with(info.sandbox_id, "job-1")

    async def test_emits_sandbox_crashed_event(self, pool, mock_redis, on_crash):
        from e2e_agent.events import EventBus, SandboxCrashed

        bus = EventBus(job_id="j1")
        collected = []
        bus.subscribe(collected.append)
        reaper = SandboxReaper(
            redis=mock_redis,
            pool=pool,
            on_crash=on_crash,
            interval=1.0,
            crash_threshold_s=90,
            bus=bus,
        )
        mock_redis.get = AsyncMock(return_value=None)
        info = await pool.acquire("job-1")
        _age_sandbox(info)
        await reaper.check_once()
        crashed_events = [e for e in collected if isinstance(e, SandboxCrashed)]
        assert len(crashed_events) == 1
        assert crashed_events[0].sandbox_id == "sb-job-1"
        assert crashed_events[0].reason == "heartbeat timeout"

    async def test_ignores_healthy_sandbox(self, reaper, pool, mock_redis, on_crash):
        mock_redis.get = AsyncMock(return_value=b"1716500000.0")
        info = await pool.acquire("job-1")
        _age_sandbox(info)
        crashed = await reaper.check_once()
        assert crashed == []
        assert pool.active_count == 1
        on_crash.assert_not_awaited()

    async def test_no_active_sandboxes(self, reaper, on_crash):
        crashed = await reaper.check_once()
        assert crashed == []
        on_crash.assert_not_awaited()

    async def test_skips_sandbox_without_job_id(self, reaper, pool, mock_redis, on_crash):
        info = await pool.acquire("job-1")
        _age_sandbox(info)
        info.job_id = None
        crashed = await reaper.check_once()
        assert crashed == []
        on_crash.assert_not_awaited()

    async def test_skips_recently_allocated_sandbox(self, reaper, pool, mock_redis, on_crash):
        mock_redis.get = AsyncMock(return_value=None)
        await pool.acquire("job-1")
        crashed = await reaper.check_once()
        assert crashed == []
        on_crash.assert_not_awaited()
        assert pool.active_count == 1

    async def test_multiple_sandboxes_mixed(self, reaper, pool, mock_redis, on_crash):
        info1 = await pool.acquire("job-1")
        _age_sandbox(info1)
        info2 = await pool.acquire("job-2")
        _age_sandbox(info2)

        async def selective_get(key):
            if b"job-1" in key.encode() if isinstance(key, str) else b"job-1" in key:
                return None
            return b"1716500000.0"

        mock_redis.get = selective_get
        crashed = await reaper.check_once()
        assert len(crashed) == 1


class TestCrashedSandboxes:
    async def test_tracks_crashes(self, reaper, pool, mock_redis):
        info = await pool.acquire("job-1")
        _age_sandbox(info)
        await reaper.check_once()
        assert len(reaper.crashed_sandboxes) == 1
        sb_id, job_id = reaper.crashed_sandboxes[0]
        assert job_id == "job-1"


class TestStartStop:
    async def test_start_and_stop(self, reaper):
        await reaper.start()
        assert reaper._task is not None
        await reaper.stop()
        assert reaper._task is None

    async def test_stop_without_start(self, reaper):
        await reaper.stop()
        assert reaper._task is None
