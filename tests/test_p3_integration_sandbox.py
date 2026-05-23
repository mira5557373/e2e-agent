"""P3 Integration: sandbox lifecycle, wiring, warm pool.

Validates spec §9.4: sandbox allocate -> clone -> install -> run -> push -> teardown.
"""

import pytest

from e2e_agent.events import Event, EventBus, SandboxAllocated, SandboxReleased
from e2e_agent.exceptions import SandboxLifecycleError
from e2e_agent.policies import RedactionPolicy, Redactor
from e2e_agent.service import ServiceConfig
from e2e_agent.service.orchestrator import (
    ExecResult,
    PoolConfig,
    SandboxConfig,
    SandboxLifecycle,
    StubSandboxBackend,
    WarmPool,
    build_sandbox_run_fn,
    sandbox_config_from_service,
)


def _sandbox_config() -> SandboxConfig:
    return SandboxConfig()


def _bus(job_id: str = "sandbox-test") -> EventBus:
    return EventBus(job_id=job_id, redactor=Redactor(RedactionPolicy()))


class TestSandboxFullLifecycle:
    async def test_run_job_full_cycle(self):
        backend = StubSandboxBackend()
        lifecycle = SandboxLifecycle(backend=backend, config=_sandbox_config())
        bus = _bus("cycle-001")
        captured: list[Event] = []
        bus.subscribe(captured.append)

        await lifecycle.run_job(
            "cycle-001",
            bus,
            git_url="https://github.com/test/repo",
            pat="ghp_test",
            mode="run",
            prompt="test flow",
        )

        assert len(backend.create_calls) == 1
        assert len(backend.destroy_calls) == 1
        types_seen = {type(e).__name__ for e in captured}
        assert "SandboxAllocated" in types_seen
        assert "SandboxReleased" in types_seen

    async def test_allocate_emits_event(self):
        backend = StubSandboxBackend()
        lifecycle = SandboxLifecycle(backend=backend, config=_sandbox_config())
        bus = _bus("alloc-test")
        captured: list[Event] = []
        bus.subscribe(captured.append)

        info = await lifecycle.allocate("alloc-test", bus)
        alloc_events = [e for e in captured if isinstance(e, SandboxAllocated)]
        assert len(alloc_events) == 1
        assert alloc_events[0].sandbox_id == info.sandbox_id

    async def test_teardown_emits_event(self):
        backend = StubSandboxBackend()
        lifecycle = SandboxLifecycle(backend=backend, config=_sandbox_config())
        bus = _bus("tear-test")
        info = await lifecycle.allocate("tear-test", bus)

        captured: list[Event] = []
        bus.subscribe(captured.append)
        await lifecycle.teardown(info.sandbox_id, bus)

        released = [e for e in captured if isinstance(e, SandboxReleased)]
        assert len(released) == 1

    async def test_clone_failure_still_teardown(self):
        backend = StubSandboxBackend()
        backend.set_exec_result(
            "git",
            ExecResult(
                exit_code=128,
                stdout="",
                stderr="fatal: repo not found",
                duration_ms=100,
            ),
        )
        lifecycle = SandboxLifecycle(backend=backend, config=_sandbox_config())
        bus = _bus("fail-test")

        with pytest.raises(SandboxLifecycleError):
            await lifecycle.run_job(
                "fail-test",
                bus,
                git_url="https://github.com/bad/repo",
                pat="ghp_test",
            )
        assert len(backend.destroy_calls) >= 1


class TestSandboxWiring:
    def test_config_from_service(self):
        svc = ServiceConfig(
            database_url="sqlite+aiosqlite:///:memory:",
            secret_key="test-secret-key-for-config-test-32ch",
            sandbox_cpus=4,
            sandbox_memory_mb=8192,
        )
        sc = sandbox_config_from_service(svc)
        assert sc.cpus == 4
        assert sc.memory_mb == 8192

    def test_build_run_fn_returns_callable(self):
        fn = build_sandbox_run_fn(
            backend=StubSandboxBackend(),
            config=_sandbox_config(),
            job_id="build-test",
            git_url="https://github.com/test/repo",
        )
        assert callable(fn)

    async def test_run_fn_emits_lifecycle_events(self):
        fn = build_sandbox_run_fn(
            backend=StubSandboxBackend(),
            config=_sandbox_config(),
            job_id="wiring-test",
            git_url="https://github.com/test/repo",
            pat="ghp_test",
        )
        bus = _bus("wiring-test")
        captured: list[Event] = []
        bus.subscribe(captured.append)

        await fn(bus)
        types_seen = {type(e).__name__ for e in captured}
        assert "SandboxAllocated" in types_seen
        assert "SandboxReleased" in types_seen


class TestWarmPoolIntegration:
    async def test_acquire_and_release(self):
        pool = WarmPool(
            backend=StubSandboxBackend(),
            sandbox_config=_sandbox_config(),
            pool_config=PoolConfig(min_size=1, max_size=4, scale_factor=2),
        )
        info = await pool.acquire("pool-test-job")
        assert info is not None
        await pool.release(info.sandbox_id)

    async def test_pool_tracks_capacity(self):
        pool = WarmPool(
            backend=StubSandboxBackend(),
            sandbox_config=_sandbox_config(),
            pool_config=PoolConfig(min_size=0, max_size=2, scale_factor=1),
        )
        info1 = await pool.acquire("job-1")
        info2 = await pool.acquire("job-2")
        assert info1.sandbox_id != info2.sandbox_id
        await pool.release(info1.sandbox_id)
        await pool.release(info2.sandbox_id)
