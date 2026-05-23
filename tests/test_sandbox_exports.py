"""Tests for sandbox orchestrator package exports (spec §9.4)."""


class TestOrchestratorExports:
    def test_all_types_exported(self):
        from e2e_agent.service.orchestrator import (
            ExecResult,
            PoolConfig,
            SandboxConfig,
            SandboxInfo,
            SandboxState,
        )

        assert SandboxState.WARM == "warm"
        # Verify all imported names are real classes/types
        for cls in (ExecResult, PoolConfig, SandboxConfig, SandboxInfo):
            assert cls is not None

    def test_backend_exported(self):
        from e2e_agent.service.orchestrator import SandboxBackend

        assert hasattr(SandboxBackend, "create")

    def test_stub_backend_exported(self):
        from e2e_agent.service.orchestrator import StubSandboxBackend

        backend = StubSandboxBackend()
        assert isinstance(backend, object)

    def test_docker_backend_exported(self):
        from e2e_agent.service.orchestrator import DockerSandboxBackend

        assert DockerSandboxBackend is not None

    def test_lifecycle_exported(self):
        from e2e_agent.service.orchestrator import SandboxLifecycle

        assert hasattr(SandboxLifecycle, "run_job")

    def test_pool_exported(self):
        from e2e_agent.service.orchestrator import WarmPool

        assert hasattr(WarmPool, "acquire")

    def test_reaper_exported(self):
        from e2e_agent.service.orchestrator import SandboxReaper

        assert hasattr(SandboxReaper, "check_once")

    def test_wiring_exported(self):
        from e2e_agent.service.orchestrator import (
            build_sandbox_run_fn,
            sandbox_config_from_service,
        )

        assert callable(build_sandbox_run_fn)
        assert callable(sandbox_config_from_service)

    def test_all_list_completeness(self):
        import e2e_agent.service.orchestrator as pkg

        expected = {
            "DockerSandboxBackend",
            "ExecResult",
            "PoolConfig",
            "SandboxBackend",
            "SandboxConfig",
            "SandboxInfo",
            "SandboxLifecycle",
            "SandboxReaper",
            "SandboxState",
            "StubSandboxBackend",
            "WarmPool",
            "build_sandbox_run_fn",
            "sandbox_config_from_service",
        }
        assert set(pkg.__all__) == expected


class TestEventsExportCompleteness:
    def test_sandbox_events_importable(self):
        from e2e_agent.events import (
            PullRequestOpened,
            SandboxAllocated,
            SandboxCrashed,
            SandboxReleased,
        )

        assert SandboxAllocated is not None
        assert SandboxReleased is not None
        assert SandboxCrashed is not None
        assert PullRequestOpened is not None


class TestExceptionExportCompleteness:
    def test_sandbox_lifecycle_error_importable(self):
        from e2e_agent.exceptions import SandboxLifecycleError

        err = SandboxLifecycleError("msg", step="test", sandbox_id="sb-1")
        assert err.step == "test"
