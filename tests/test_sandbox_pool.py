"""Tests for WarmPool sandbox management (spec §9.5)."""

import pytest

from e2e_agent.service.orchestrator.pool import WarmPool
from e2e_agent.service.orchestrator.types import SandboxState


@pytest.fixture
def pool(stub_backend, sandbox_config, pool_config):
    return WarmPool(
        backend=stub_backend,
        sandbox_config=sandbox_config,
        pool_config=pool_config,
    )


class TestAcquire:
    async def test_acquire_creates_on_demand(self, pool, stub_backend):
        info = await pool.acquire("job-1")
        assert info.sandbox_id == "sb-job-1"
        assert info.state == SandboxState.RUNNING
        assert info.job_id == "job-1"
        assert info.allocated_at is not None
        assert pool.active_count == 1

    async def test_acquire_from_warm_pool(self, pool, stub_backend):
        await pool.fill()
        assert pool.warm_count == 2  # min_size default
        info = await pool.acquire("job-1")
        assert info.state == SandboxState.RUNNING
        assert info.job_id == "job-1"
        assert pool.warm_count == 1
        assert pool.active_count == 1

    async def test_acquire_drains_warm_first(self, pool):
        await pool.fill()
        await pool.acquire("job-1")
        await pool.acquire("job-2")
        assert pool.warm_count == 0
        assert pool.active_count == 2
        # Third acquire creates on demand
        await pool.acquire("job-3")
        assert pool.active_count == 3


class TestRelease:
    async def test_release_destroys_sandbox(self, pool, stub_backend):
        info = await pool.acquire("job-1")
        await pool.release(info.sandbox_id)
        assert pool.active_count == 0
        assert info.sandbox_id in stub_backend.destroy_calls

    async def test_release_nonexistent_is_safe(self, pool):
        await pool.release("nonexistent")
        assert pool.active_count == 0


class TestFill:
    async def test_fill_to_min_size(self, pool):
        created = await pool.fill()
        assert created == 2  # min_size default
        assert pool.warm_count == 2

    async def test_fill_noop_when_full(self, pool):
        await pool.fill()
        created = await pool.fill()
        assert created == 0

    async def test_fill_tops_up(self, pool):
        await pool.fill()
        await pool.acquire("job-1")  # drains one
        created = await pool.fill()
        assert created == 1
        assert pool.warm_count == 2


class TestDesiredSize:
    def test_scale_factor(self, pool):
        assert pool.desired_size(5) == 10  # 2 * 5

    def test_capped_at_max(self, pool):
        assert pool.desired_size(100) == 32  # max_size default

    def test_zero_peak(self, pool):
        assert pool.desired_size(0) == 0


class TestDrain:
    async def test_drain_destroys_all_warm(self, pool, stub_backend):
        await pool.fill()
        assert pool.warm_count == 2
        destroyed = await pool.drain()
        assert destroyed == 2
        assert pool.warm_count == 0

    async def test_drain_empty_pool(self, pool):
        destroyed = await pool.drain()
        assert destroyed == 0


class TestActiveSandboxes:
    async def test_returns_snapshot(self, pool):
        info = await pool.acquire("job-1")
        active = pool.active_sandboxes
        assert info.sandbox_id in active
        assert active[info.sandbox_id].job_id == "job-1"

    async def test_snapshot_is_copy(self, pool):
        await pool.acquire("job-1")
        snapshot = pool.active_sandboxes
        await pool.acquire("job-2")
        assert len(snapshot) == 1
        assert pool.active_count == 2


class TestCounts:
    async def test_initial_counts(self, pool):
        assert pool.warm_count == 0
        assert pool.active_count == 0

    async def test_after_fill_and_acquire(self, pool):
        await pool.fill()
        await pool.acquire("job-1")
        assert pool.warm_count == 1
        assert pool.active_count == 1
