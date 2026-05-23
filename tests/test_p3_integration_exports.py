"""P3 Integration: package export completeness for all service subpackages.

Validates spec §12 P3 deliverables: all 6 P3 packages expose ``__all__``,
all symbols are importable, and P3-specific events are accessible.
"""

from __future__ import annotations

import importlib

import pytest

P3_PACKAGES = [
    "e2e_agent.service",
    "e2e_agent.service.auth",
    "e2e_agent.service.workers",
    "e2e_agent.service.orchestrator",
    "e2e_agent.service.byo",
    "e2e_agent.service.routers",
]


class TestP3PackageAllCompleteness:
    """Every P3 service package has __all__ and exports are importable."""

    @pytest.mark.parametrize("pkg", P3_PACKAGES)
    def test_package_has_all(self, pkg: str):
        mod = importlib.import_module(pkg)
        assert hasattr(mod, "__all__"), f"{pkg} missing __all__"
        assert len(mod.__all__) >= 1, f"{pkg}.__all__ is empty"

    @pytest.mark.parametrize("pkg", P3_PACKAGES)
    def test_all_members_importable(self, pkg: str):
        mod = importlib.import_module(pkg)
        for name in mod.__all__:
            assert hasattr(mod, name), f"{pkg}.{name} in __all__ but not accessible"

    @pytest.mark.parametrize("pkg", P3_PACKAGES)
    def test_no_circular_imports(self, pkg: str):
        mod = importlib.import_module(pkg)
        assert mod is not None


class TestP3SpecificExports:
    """Key P3 symbols are importable from their packages."""

    def test_service_root_exports_app_and_models(self):
        from e2e_agent.service import (
            PAT,
            ArtifactMeta,
            AuditLog,
            CostEvent,
            EventRow,
            Flow,
            Job,
            Project,
            Run,
            ServiceConfig,
            User,
            create_app,
        )

        assert callable(create_app)
        assert ServiceConfig is not None
        assert User is not None
        assert Project is not None
        assert Job is not None
        assert PAT is not None
        assert Flow is not None
        assert Run is not None
        assert EventRow is not None
        assert ArtifactMeta is not None
        assert CostEvent is not None
        assert AuditLog is not None

    def test_auth_exports_key_symbols(self):
        from e2e_agent.service.auth import (
            CSRFMiddleware,
            PATScope,
            PATVault,
            RateLimitMiddleware,
            create_access_token,
            create_ws_token,
            get_current_user,
            hash_password,
            log_action,
            require_admin,
            verify_password,
        )

        assert CSRFMiddleware is not None
        assert PATScope is not None
        assert PATVault is not None
        assert RateLimitMiddleware is not None
        assert callable(create_access_token)
        assert callable(create_ws_token)
        assert callable(get_current_user)
        assert callable(hash_password)
        assert callable(log_action)
        assert callable(require_admin)
        assert callable(verify_password)

    def test_workers_exports_lifecycle_and_relay(self):
        from e2e_agent.service.workers import (
            EventRelay,
            Heartbeat,
            configure_broker,
            configure_stub_broker,
            is_cancelled,
            mark_cancelled,
            mark_completed,
            mark_failed,
            mark_running,
            request_cancel,
        )

        assert EventRelay is not None
        assert Heartbeat is not None
        assert callable(configure_broker)
        assert callable(configure_stub_broker)
        assert callable(is_cancelled)
        assert callable(mark_cancelled)
        assert callable(mark_completed)
        assert callable(mark_failed)
        assert callable(mark_running)
        assert callable(request_cancel)

    def test_orchestrator_exports_sandbox_types(self):
        from e2e_agent.service.orchestrator import (
            DockerSandboxBackend,
            ExecResult,
            SandboxConfig,
            SandboxInfo,
            SandboxLifecycle,
            SandboxReaper,
            SandboxState,
            StubSandboxBackend,
            WarmPool,
            build_sandbox_run_fn,
            sandbox_config_from_service,
        )

        assert DockerSandboxBackend is not None
        assert ExecResult is not None
        assert SandboxConfig is not None
        assert SandboxInfo is not None
        assert SandboxLifecycle is not None
        assert SandboxReaper is not None
        assert SandboxState is not None
        assert StubSandboxBackend is not None
        assert WarmPool is not None
        assert callable(build_sandbox_run_fn)
        assert callable(sandbox_config_from_service)

    def test_byo_exports_dispatch_and_client(self):
        from e2e_agent.service.byo import (
            GitHubClient,
            StubGitHubClient,
            byo_dispatch,
            compute_signature,
            expire_stale_byo_jobs,
            generate_signing_key,
            generate_workflow,
            parse_github_url,
        )

        assert GitHubClient is not None
        assert StubGitHubClient is not None
        assert callable(byo_dispatch)
        assert callable(compute_signature)
        assert callable(expire_stale_byo_jobs)
        assert callable(generate_signing_key)
        assert callable(generate_workflow)
        assert callable(parse_github_url)

    def test_routers_exports_all_six_routers(self):
        from e2e_agent.service.routers import (
            admin_router,
            auth_router,
            jobs_router,
            me_router,
            project_router,
            stream_router,
        )

        assert admin_router is not None
        assert auth_router is not None
        assert jobs_router is not None
        assert me_router is not None
        assert project_router is not None
        assert stream_router is not None


class TestP3EventExports:
    """P3 event classes importable from e2e_agent.events."""

    def test_sandbox_events_importable(self):
        from e2e_agent.events import SandboxAllocated, SandboxCrashed, SandboxReleased

        assert SandboxAllocated is not None
        assert SandboxReleased is not None
        assert SandboxCrashed is not None

    def test_pr_event_importable(self):
        from e2e_agent.events import PullRequestOpened

        assert PullRequestOpened is not None

    def test_feedback_event_importable(self):
        from e2e_agent.events import FeedbackReceived

        assert FeedbackReceived is not None
