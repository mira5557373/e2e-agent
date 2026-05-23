"""Tests for repair mode in dispatcher."""

from collections.abc import Awaitable, Callable

from e2e_agent.author.session import AuthorSession
from e2e_agent.author.types import AuthorConfig, AuthorResult, RepairContext
from e2e_agent.coordinator.dispatch import run_one_flow
from e2e_agent.debugger.session import DebuggerSession
from e2e_agent.debugger.types import DebuggerConfig, RunResult
from e2e_agent.types import DraftSpec, FlowSpec


def _make_flow(flow_id: str = "repair-flow-1") -> FlowSpec:
    return FlowSpec(
        id=flow_id,
        title="repair: login.spec.ts",
        start_url="http://localhost:3000",
        role=None,
        priority="p0",
        prerequisites=[],
        required_data={},
        required_fixtures=[],
        must_assert=[],
        related_routes=[],
        related_files=["tests/e2e/login/login.spec.ts"],
        estimated_tokens=10_000,
        tags=["repair"],
    )


def _make_run(status: str = "passed", stderr: str = "") -> RunResult:
    return RunResult(
        exit_code=0 if status == "passed" else 1,
        stdout="",
        stderr=stderr,
        duration_ms=1000,
        status=status,
    )


def _make_runner(results: list[RunResult]) -> Callable[[str, str], Awaitable[RunResult]]:
    calls: list[int] = [0]

    async def runner(spec_path: str, spec_content: str) -> RunResult:
        idx = min(calls[0], len(results) - 1)
        calls[0] += 1
        return results[idx]

    return runner


def _make_budgets():
    from e2e_agent.coordinator.budgets import BudgetLedger
    from e2e_agent.types import BudgetConfig

    return BudgetLedger(BudgetConfig())


SAMPLE_SPEC_CONTENT = (
    "import { test, expect } from '@playwright/test';\n"
    "test('login', async ({ page }) => {\n"
    "  await page.goto('/login');\n"
    "  await page.getByLabel(/email/i).fill('user@test.com');\n"
    "  await page.getByRole('button', { name: /submit/i }).click();\n"
    "  await expect(page).toHaveURL(/dashboard/);\n"
    "});\n"
)


async def test_repair_mode_passes_repair_ctx_to_author(bus):
    """In repair mode, the Author should receive a RepairContext."""
    captured_ctx: list[RepairContext | None] = []

    class TrackingAuthor(AuthorSession):
        async def author_flow(self, flow, *, mode="new", repair_ctx=None, force_overwrite=False):
            captured_ctx.append(repair_ctx)
            return AuthorResult(
                ok=True,
                draft=DraftSpec(
                    path="tests/login.spec.ts",
                    content=SAMPLE_SPEC_CONTENT,
                    imports=[],
                    fixtures_used=[],
                    page_object_deps=[],
                    selectors_used={},
                    assertion_plan=[],
                ),
            )

    runner = _make_runner([_make_run("passed")] * 10)
    author = TrackingAuthor(
        AuthorConfig(test_dir="tests", base_url="http://localhost:3000"),
        bus,
    )
    debugger = DebuggerSession(DebuggerConfig(), bus, runner=runner)

    await run_one_flow(
        _make_flow(),
        author=author,
        debugger=debugger,
        bus=bus,
        budgets=_make_budgets(),
        mode="repair",
        existing_content=SAMPLE_SPEC_CONTENT,
    )
    assert len(captured_ctx) >= 1
    assert captured_ctx[0] is not None
    assert isinstance(captured_ctx[0], RepairContext)


async def test_repair_mode_runs_initial_classification(bus):
    """In repair mode, the spec should be run through the debugger."""
    run_calls: list[int] = [0]

    async def counting_runner(spec_path: str, spec_content: str) -> RunResult:
        run_calls[0] += 1
        if run_calls[0] == 1:
            return _make_run("failed", stderr="Error: locator resolved to 0 elements")
        return _make_run("passed")

    class StubAuthor(AuthorSession):
        async def author_flow(self, flow, *, mode="new", repair_ctx=None, force_overwrite=False):
            return AuthorResult(
                ok=True,
                draft=DraftSpec(
                    path="tests/login.spec.ts",
                    content=SAMPLE_SPEC_CONTENT,
                    imports=[],
                    fixtures_used=[],
                    page_object_deps=[],
                    selectors_used={},
                    assertion_plan=[],
                ),
            )

    author = StubAuthor(
        AuthorConfig(test_dir="tests", base_url="http://localhost:3000"),
        bus,
    )
    debugger = DebuggerSession(DebuggerConfig(flake_runs=1), bus, runner=counting_runner)

    report, outcome = await run_one_flow(
        _make_flow(),
        author=author,
        debugger=debugger,
        bus=bus,
        budgets=_make_budgets(),
        mode="repair",
        existing_content=SAMPLE_SPEC_CONTENT,
    )
    assert run_calls[0] >= 1


async def test_run_mode_does_not_pass_repair_ctx(bus):
    """In run mode, no RepairContext should be passed."""
    captured_ctx: list[RepairContext | None] = []

    class TrackingAuthor(AuthorSession):
        async def author_flow(self, flow, *, mode="new", repair_ctx=None, force_overwrite=False):
            captured_ctx.append(repair_ctx)
            return AuthorResult(
                ok=True,
                draft=DraftSpec(
                    path="tests/login.spec.ts",
                    content="content",
                    imports=[],
                    fixtures_used=[],
                    page_object_deps=[],
                    selectors_used={},
                    assertion_plan=[],
                ),
            )

    runner = _make_runner([_make_run("passed")] * 10)
    author = TrackingAuthor(
        AuthorConfig(test_dir="tests", base_url="http://localhost:3000"),
        bus,
    )
    debugger = DebuggerSession(DebuggerConfig(), bus, runner=runner)

    await run_one_flow(
        _make_flow(),
        author=author,
        debugger=debugger,
        bus=bus,
        budgets=_make_budgets(),
        mode="run",
    )
    assert captured_ctx[0] is None
