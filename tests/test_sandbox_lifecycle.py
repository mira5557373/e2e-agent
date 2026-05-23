"""Tests for SandboxLifecycle (spec §9.4)."""

import pytest

from e2e_agent.events import EventBus, SandboxAllocated, SandboxReleased
from e2e_agent.service.orchestrator.lifecycle import SandboxLifecycle
from e2e_agent.service.orchestrator.types import SandboxState


@pytest.fixture
def lifecycle(stub_backend, sandbox_config):
    return SandboxLifecycle(backend=stub_backend, config=sandbox_config)


@pytest.fixture
def bus():
    return EventBus(job_id="test-job-1")


class TestAllocate:
    async def test_creates_sandbox(self, lifecycle, bus, stub_backend):
        info = await lifecycle.allocate("job-1", bus)
        assert info.sandbox_id == "sb-job-1"
        assert info.state == SandboxState.RUNNING
        assert info.job_id == "job-1"
        assert info.allocated_at is not None
        assert "sb-job-1" in stub_backend.create_calls

    async def test_emits_sandbox_allocated(self, lifecycle, bus):
        collected = []
        bus.subscribe(collected.append)
        await lifecycle.allocate("job-1", bus)
        alloc_events = [e for e in collected if isinstance(e, SandboxAllocated)]
        assert len(alloc_events) == 1
        assert alloc_events[0].sandbox_id == "sb-job-1"
        assert alloc_events[0].region == "local"


class TestTeardown:
    async def test_destroys_sandbox(self, lifecycle, bus, stub_backend, sandbox_config):
        await stub_backend.create("sb-job-1", sandbox_config)
        await lifecycle.teardown("sb-job-1", bus)
        assert "sb-job-1" in stub_backend.destroy_calls
        assert await stub_backend.get_info("sb-job-1") is None

    async def test_emits_sandbox_released(self, lifecycle, bus, stub_backend, sandbox_config):
        await stub_backend.create("sb-job-1", sandbox_config)
        collected = []
        bus.subscribe(collected.append)
        await lifecycle.teardown("sb-job-1", bus)
        released = [e for e in collected if isinstance(e, SandboxReleased)]
        assert len(released) == 1
        assert released[0].sandbox_id == "sb-job-1"
