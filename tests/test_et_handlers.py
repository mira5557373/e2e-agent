"""Tests for existing_tests tool handler functions and registration."""

from pathlib import Path

from e2e_agent.enums import EntryKind, ToolGroup
from e2e_agent.events import EventBus
from e2e_agent.existing_tests.handlers import (
    et_conventions,
    et_coverage,
    et_list,
    et_read,
    register_existing_tests_tools,
)
from e2e_agent.policies import NetworkPolicy, PathPolicy
from e2e_agent.tools.context import ToolContext
from e2e_agent.tools.registry import ToolRegistry


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _make_ctx(tmp_path: Path, *, store=None, config=None) -> ToolContext:
    test_dir = tmp_path / "tests"
    test_dir.mkdir(exist_ok=True)
    return ToolContext(
        project_root=tmp_path,
        path_policy=PathPolicy(
            project_root=tmp_path,
            test_dirs=[test_dir],
            patchable_paths=[],
            readable_paths=[tmp_path],
        ),
        network_policy=NetworkPolicy(
            base_url="http://localhost:3000",
            allow_domains=[],
            deny_domains=[],
        ),
        bus=EventBus(job_id="test-job"),
        store=store,
        config=config,
    )


async def test_et_list(tmp_path):
    _write(tmp_path / "tests" / "login.spec.ts", 'test("login", () => {});')
    _write(tmp_path / "tests" / "signup.spec.ts", 'test("signup", () => {});')

    ctx = _make_ctx(tmp_path)
    result = await et_list(ctx)
    assert result.ok is True
    assert len(result.value) == 2


async def test_et_list_empty(tmp_path):
    ctx = _make_ctx(tmp_path)
    result = await et_list(ctx)
    assert result.ok is True
    assert result.value == []


async def test_et_read(tmp_path):
    content = 'import { test } from "@playwright/test";\n'
    _write(tmp_path / "tests" / "a.spec.ts", content)

    ctx = _make_ctx(tmp_path)
    result = await et_read(ctx, path="tests/a.spec.ts")
    assert result.ok is True
    assert result.value == content


async def test_et_read_absolute_path(tmp_path):
    content = 'test("abs", () => {});\n'
    _write(tmp_path / "tests" / "abs.spec.ts", content)

    ctx = _make_ctx(tmp_path)
    result = await et_read(ctx, path=str(tmp_path / "tests" / "abs.spec.ts"))
    assert result.ok is True
    assert result.value == content


async def test_et_read_not_found(tmp_path):
    ctx = _make_ctx(tmp_path)
    result = await et_read(ctx, path="tests/missing.spec.ts")
    assert result.ok is False


async def test_et_coverage(tmp_path, knowledge_store):
    knowledge_store.put(
        EntryKind.COVERAGE_MAP,
        "coverage_map",
        "abc",
        {"routes": [{"route": "/login", "test_files": ["tests/login.spec.ts"], "assertions": 3}]},
    )

    ctx = _make_ctx(tmp_path, store=knowledge_store)
    result = await et_coverage(ctx)
    assert result.ok is True
    assert len(result.value) == 1


async def test_et_coverage_no_store(tmp_path):
    ctx = _make_ctx(tmp_path)
    result = await et_coverage(ctx)
    assert result.ok is True
    assert result.value == []


async def test_et_conventions(tmp_path):
    _write(
        tmp_path / "tests" / "login.spec.ts",
        "import { test, expect } from '@playwright/test';\n"
        'test("login", async ({ page }) => {\n'
        '  await page.getByRole("button").click();\n'
        '  await expect(page).toHaveURL("/dashboard");\n'
        "});\n",
    )

    ctx = _make_ctx(tmp_path)
    result = await et_conventions(ctx)
    assert result.ok is True
    assert result.value.sample_count == 1
    assert "@playwright/test" in result.value.import_patterns


def test_register_existing_tests_tools():
    registry = ToolRegistry()
    register_existing_tests_tools(registry)

    tools = registry.list_group(ToolGroup.EXISTING_TESTS)
    names = sorted(t.name for t in tools)
    assert names == ["conventions", "coverage", "list", "read"]


def test_et_list_read_only():
    td = et_list._tool_def
    assert td.read_only is True


def test_et_read_read_only():
    td = et_read._tool_def
    assert td.read_only is True
