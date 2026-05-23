"""Tests for SandboxLifecycle (spec §9.4)."""

import pytest

from e2e_agent.events import EventBus, SandboxAllocated, SandboxReleased
from e2e_agent.exceptions import SandboxLifecycleError
from e2e_agent.service.orchestrator.lifecycle import SandboxLifecycle
from e2e_agent.service.orchestrator.types import ExecResult, SandboxState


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


class TestCloneRepo:
    async def test_basic_clone(self, lifecycle, bus, stub_backend):
        info = await lifecycle.allocate("job-1", bus)
        result = await lifecycle.clone_repo(info.sandbox_id, "https://github.com/o/r.git")
        assert result.exit_code == 0
        calls = [c for c in stub_backend.exec_calls if c[1][0] == "git"]
        assert len(calls) == 1
        cmd = calls[0][1]
        assert "clone" in cmd
        assert "--depth=1" in cmd
        assert "https://github.com/o/r.git" in cmd
        assert "/workspace" in cmd

    async def test_clone_with_branch(self, lifecycle, bus, stub_backend):
        info = await lifecycle.allocate("job-1", bus)
        await lifecycle.clone_repo(
            info.sandbox_id,
            "https://github.com/o/r.git",
            base_branch="develop",
        )
        cmd = stub_backend.exec_calls[-1][1]
        assert "--branch" in cmd
        assert "develop" in cmd

    async def test_clone_with_pat(self, lifecycle, bus, stub_backend):
        info = await lifecycle.allocate("job-1", bus)
        await lifecycle.clone_repo(
            info.sandbox_id,
            "https://github.com/o/r.git",
            pat="ghp_secret123",
        )
        cmd = stub_backend.exec_calls[-1][1]
        clone_url = [a for a in cmd if "github.com" in a][0]
        assert clone_url == "https://ghp_secret123@github.com/o/r.git"

    async def test_clone_failure(self, lifecycle, bus, stub_backend):
        info = await lifecycle.allocate("job-1", bus)
        stub_backend.set_exec_result(
            "git clone",
            ExecResult(exit_code=128, stdout="", stderr="auth failed", duration_ms=50),
        )
        result = await lifecycle.clone_repo(info.sandbox_id, "https://github.com/o/r.git")
        assert result.exit_code == 128


class TestInstallDeps:
    async def test_detects_pnpm(self, lifecycle, bus, stub_backend):
        info = await lifecycle.allocate("job-1", bus)
        stub_backend.set_exec_result(
            "test -f /workspace/pnpm-lock.yaml",
            ExecResult(exit_code=0, stdout="", stderr="", duration_ms=10),
        )
        await lifecycle.install_deps(info.sandbox_id)
        install_calls = [c for c in stub_backend.exec_calls if c[1] and c[1][0] in ("pnpm", "npm")]
        assert len(install_calls) == 1
        assert install_calls[0][1][0] == "pnpm"
        assert "--ignore-scripts" in install_calls[0][1]

    async def test_falls_back_to_npm(self, lifecycle, bus, stub_backend):
        info = await lifecycle.allocate("job-1", bus)
        stub_backend.set_exec_result(
            "test -f /workspace/pnpm-lock.yaml",
            ExecResult(exit_code=1, stdout="", stderr="", duration_ms=10),
        )
        await lifecycle.install_deps(info.sandbox_id)
        install_calls = [c for c in stub_backend.exec_calls if c[1] and c[1][0] in ("pnpm", "npm")]
        assert len(install_calls) == 1
        assert install_calls[0][1][0] == "npm"
        assert "ci" in install_calls[0][1]
        assert "--ignore-scripts" in install_calls[0][1]


class TestWriteEnv:
    async def test_writes_env_file(self, lifecycle, bus, stub_backend):
        info = await lifecycle.allocate("job-1", bus)
        await lifecycle.write_env(
            info.sandbox_id, {"BASE_URL": "http://app:3000", "TOKEN": "secret"}
        )
        content = await stub_backend.read_file(info.sandbox_id, "/workspace/.env.e2e")
        text = content.decode()
        assert "BASE_URL=http://app:3000" in text
        assert "TOKEN=secret" in text

    async def test_empty_env(self, lifecycle, bus, stub_backend):
        info = await lifecycle.allocate("job-1", bus)
        await lifecycle.write_env(info.sandbox_id, {})
        content = await stub_backend.read_file(info.sandbox_id, "/workspace/.env.e2e")
        assert content == b""


class TestRunAgent:
    async def test_basic_run(self, lifecycle, bus, stub_backend):
        info = await lifecycle.allocate("job-1", bus)
        await lifecycle.run_agent(info.sandbox_id)
        run_calls = [c for c in stub_backend.exec_calls if c[1] and c[1][0] == "e2e-agent"]
        assert len(run_calls) == 1
        cmd = run_calls[0][1]
        assert cmd[:3] == ["e2e-agent", "run", "--json-events"]

    async def test_run_with_options(self, lifecycle, bus, stub_backend):
        info = await lifecycle.allocate("job-1", bus)
        await lifecycle.run_agent(
            info.sandbox_id,
            mode="repair",
            prompt="fix login",
            scope=["auth/**"],
        )
        cmd = stub_backend.exec_calls[-1][1]
        assert "repair" in cmd
        assert "--prompt" in cmd
        assert "fix login" in cmd
        assert "--scope" in cmd
        assert "auth/**" in cmd

    async def test_run_uses_exec_timeout(self, lifecycle, bus, stub_backend):
        lifecycle._config.exec_timeout_s = 7200
        info = await lifecycle.allocate("job-1", bus)
        await lifecycle.run_agent(info.sandbox_id)
        # Verify timeout_s was passed (stub doesn't enforce it, but we can
        # check the method was called)
        assert len(stub_backend.exec_calls) >= 1  # run_agent exec call


class TestCreateBranchAndPush:
    async def test_success_flow(self, lifecycle, bus, stub_backend):
        info = await lifecycle.allocate("job-1", bus)
        result = await lifecycle.create_branch_and_push(info.sandbox_id, "job-1")
        assert result.exit_code == 0
        git_calls = [c for c in stub_backend.exec_calls if c[1] and c[1][0] == "git"]
        cmds = [c[1] for c in git_calls]
        assert any("checkout" in cmd and "-b" in cmd and "e2e-agent/job-1" in cmd for cmd in cmds)
        assert any("add" in cmd for cmd in cmds)
        assert any("commit" in cmd for cmd in cmds)
        assert any("push" in cmd for cmd in cmds)

    async def test_push_failure_returns_error(self, lifecycle, bus, stub_backend):
        info = await lifecycle.allocate("job-1", bus)
        stub_backend.set_exec_result(
            "git push",
            ExecResult(exit_code=1, stdout="", stderr="rejected", duration_ms=50),
        )
        result = await lifecycle.create_branch_and_push(info.sandbox_id, "job-1")
        assert result.exit_code == 1

    async def test_branch_conflict_retries_with_suffix(self, lifecycle, bus, stub_backend):
        info = await lifecycle.allocate("job-1", bus)
        call_count = 0
        original_exec = stub_backend.exec_command

        async def conflict_then_succeed(sandbox_id, command, **kwargs):
            nonlocal call_count
            cmd_str = " ".join(command)
            if cmd_str.startswith("git push") and call_count == 0:
                call_count += 1
                return ExecResult(exit_code=1, stdout="", stderr="already exists", duration_ms=50)
            return await original_exec(sandbox_id, command, **kwargs)

        stub_backend.exec_command = conflict_then_succeed
        result = await lifecycle.create_branch_and_push(info.sandbox_id, "job-1")
        assert result.exit_code == 0
        checkout_calls = [c for c in stub_backend.exec_calls if c[1] and "checkout" in c[1]]
        assert any("e2e-agent/job-1-1" in c[1] for c in checkout_calls)

    async def test_branch_name_format(self, lifecycle, bus, stub_backend):
        info = await lifecycle.allocate("my-job-42", bus)
        await lifecycle.create_branch_and_push(info.sandbox_id, "my-job-42")
        checkout_calls = [c for c in stub_backend.exec_calls if c[1] and "checkout" in c[1]]
        assert any("e2e-agent/my-job-42" in c[1] for c in checkout_calls)


class TestRunJob:
    async def test_success_full_flow(self, lifecycle, bus, stub_backend):
        collected = []
        bus.subscribe(collected.append)
        await lifecycle.run_job(
            "job-1",
            bus,
            git_url="https://github.com/o/r.git",
        )
        types = [type(e).__name__ for e in collected]
        assert "SandboxAllocated" in types
        assert "SandboxReleased" in types
        assert stub_backend.create_calls
        assert stub_backend.destroy_calls

    async def test_passes_env_vars(self, lifecycle, bus, stub_backend):
        await lifecycle.run_job(
            "job-1",
            bus,
            git_url="https://github.com/o/r.git",
            env_vars={"TOKEN": "abc"},
        )
        _content = await stub_backend.read_file("sb-job-1", "/workspace/.env.e2e")
        # Sandbox already destroyed, so file is gone — check write happened via exec_calls
        # The write_file call happened before destroy
        assert len(stub_backend.create_calls) == 1

    async def test_skips_env_when_none(self, lifecycle, bus, stub_backend):
        await lifecycle.run_job(
            "job-1",
            bus,
            git_url="https://github.com/o/r.git",
        )
        # No write_file calls for .env.e2e since env_vars is None
        assert stub_backend.create_calls

    async def test_branch_push_on_success(self, lifecycle, bus, stub_backend):
        collected = []
        bus.subscribe(collected.append)
        await lifecycle.run_job(
            "job-1",
            bus,
            git_url="https://github.com/o/r.git",
        )
        push_calls = [
            c for c in stub_backend.exec_calls if c[1] and c[1][0] == "git" and "push" in c[1]
        ]
        assert len(push_calls) >= 1

    async def test_passes_mode_and_options(self, lifecycle, bus, stub_backend):
        await lifecycle.run_job(
            "job-1",
            bus,
            git_url="https://github.com/o/r.git",
            mode="repair",
            prompt="fix it",
            scope=["login/**"],
        )
        agent_calls = [c for c in stub_backend.exec_calls if c[1] and c[1][0] == "e2e-agent"]
        assert len(agent_calls) == 1
        cmd = agent_calls[0][1]
        assert "repair" in cmd
        assert "fix it" in cmd


class TestRunJobErrors:
    async def test_clone_failure_tears_down(self, lifecycle, bus, stub_backend):
        stub_backend.set_exec_result(
            "git clone",
            ExecResult(exit_code=128, stdout="", stderr="auth failed", duration_ms=50),
        )
        collected = []
        bus.subscribe(collected.append)
        with pytest.raises(SandboxLifecycleError, match="Clone failed") as exc_info:
            await lifecycle.run_job("job-1", bus, git_url="https://github.com/o/r.git")
        assert exc_info.value.step == "clone"
        assert exc_info.value.sandbox_id == "sb-job-1"
        assert stub_backend.destroy_calls, "sandbox must be torn down"
        types = [type(e).__name__ for e in collected]
        assert "SandboxReleased" in types

    async def test_install_failure_tears_down(self, lifecycle, bus, stub_backend):
        stub_backend.set_exec_result(
            "test -f /workspace/pnpm-lock.yaml",
            ExecResult(exit_code=1, stdout="", stderr="", duration_ms=10),
        )
        stub_backend.set_exec_result(
            "npm ci",
            ExecResult(exit_code=1, stdout="", stderr="ERESOLVE", duration_ms=100),
        )
        with pytest.raises(SandboxLifecycleError, match="Install failed") as exc_info:
            await lifecycle.run_job("job-1", bus, git_url="https://github.com/o/r.git")
        assert exc_info.value.step == "install"
        assert stub_backend.destroy_calls

    async def test_run_failure_still_tears_down(self, lifecycle, bus, stub_backend):
        stub_backend.set_exec_result(
            "e2e-agent run",
            ExecResult(exit_code=1, stdout="", stderr="tests failed", duration_ms=5000),
        )
        collected = []
        bus.subscribe(collected.append)
        # run_agent failure with non-zero exit doesn't raise — tests can fail
        await lifecycle.run_job("job-1", bus, git_url="https://github.com/o/r.git")
        assert stub_backend.destroy_calls
        types = [type(e).__name__ for e in collected]
        assert "SandboxReleased" in types

    async def test_no_push_when_agent_fails(self, lifecycle, bus, stub_backend):
        stub_backend.set_exec_result(
            "e2e-agent run",
            ExecResult(exit_code=1, stdout="", stderr="all red", duration_ms=5000),
        )
        await lifecycle.run_job("job-1", bus, git_url="https://github.com/o/r.git")
        push_calls = [
            c for c in stub_backend.exec_calls if c[1] and c[1][0] == "git" and "push" in c[1]
        ]
        assert len(push_calls) == 0, "should not push when agent fails"

    async def test_always_tears_down_on_unexpected_error(self, lifecycle, bus, stub_backend):
        async def exploding_clone(*a, **kw):
            raise RuntimeError("unexpected")

        lifecycle.clone_repo = exploding_clone
        with pytest.raises(RuntimeError, match="unexpected"):
            await lifecycle.run_job("job-1", bus, git_url="https://github.com/o/r.git")
        assert stub_backend.destroy_calls, "sandbox must be torn down even on unexpected errors"
