"""Integration tests for the existing_tests pipeline: scan -> read -> coverage -> conventions."""

from pathlib import Path

from e2e_agent.enums import EntryKind, ToolGroup
from e2e_agent.events import EventBus
from e2e_agent.existing_tests import (
    ConventionReport,
    CoverageEntry,
    extract_conventions,
    list_test_files,
    load_coverage,
    read_test_file,
    register_existing_tests_tools,
)
from e2e_agent.existing_tests.handlers import et_conventions, et_list, et_read
from e2e_agent.policies import NetworkPolicy, PathPolicy
from e2e_agent.tools.context import ToolContext
from e2e_agent.tools.registry import ToolRegistry, call_tool
from e2e_agent.tools.stubs import register_p1_tools


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


FULL_TEST_FILE = """\
import { test, expect } from '@playwright/test';

test.describe('login flow', () => {
  test('should login with valid credentials', async ({ page }) => {
    await page.goto('/login');
    await page.getByLabel('Email').fill('user@example.com');
    await page.getByLabel('Password').fill('password123');
    await page.getByRole('button', { name: 'Sign in' }).click();
    await expect(page).toHaveURL('/dashboard');
    await expect(page.getByText('Welcome back')).toBeVisible();
  });

  test('should show error for invalid credentials', async ({ page }) => {
    await page.goto('/login');
    await page.getByLabel('Email').fill('bad@example.com');
    await page.getByRole('button', { name: 'Sign in' }).click();
    await expect(page.getByText('Invalid credentials')).toBeVisible();
  });
});
"""


def test_scan_read_pipeline(tmp_path):
    """Scan for files, then read each one -- full pipeline."""
    test_dir = tmp_path / "tests"
    _write(test_dir / "login.spec.ts", FULL_TEST_FILE)
    _write(test_dir / "signup.spec.ts", 'test("signup", () => {});\n')

    files = list_test_files(test_dir)
    assert len(files) == 2

    policy = PathPolicy(
        project_root=tmp_path,
        test_dirs=[test_dir],
        patchable_paths=[],
        readable_paths=[test_dir],
    )
    for info in files:
        content = read_test_file(Path(info.path), path_policy=policy)
        assert len(content) > 0


def test_conventions_pipeline(tmp_path):
    """Convention extraction from realistic test files."""
    test_dir = tmp_path / "tests"
    _write(test_dir / "login-flow.spec.ts", FULL_TEST_FILE)
    _write(test_dir / "checkout-flow.spec.ts", FULL_TEST_FILE)

    report = extract_conventions(test_dir)
    assert isinstance(report, ConventionReport)
    assert report.sample_count == 2
    assert report.naming_pattern == "kebab-case"
    assert "@playwright/test" in report.import_patterns
    assert "getByRole" in report.selector_patterns
    assert "getByLabel" in report.selector_patterns
    assert "getByText" in report.selector_patterns
    assert "toHaveURL" in report.assertion_styles
    assert "toBeVisible" in report.assertion_styles


def test_coverage_pipeline(knowledge_store):
    """Coverage loading from a populated KnowledgeStore."""
    knowledge_store.put(
        EntryKind.COVERAGE_MAP,
        "coverage_map",
        "test123",
        {
            "routes": [
                {"route": "/login", "test_files": ["tests/login.spec.ts"], "assertions": 8},
                {"route": "/signup", "test_files": ["tests/signup.spec.ts"], "assertions": 4},
            ]
        },
    )

    entries = load_coverage(knowledge_store)
    assert len(entries) == 2
    assert all(isinstance(e, CoverageEntry) for e in entries)
    total_assertions = sum(e.assertions for e in entries)
    assert total_assertions == 12


def test_registry_with_real_existing_tests_tools():
    """Real existing_tests tools + stubs coexist."""
    registry = ToolRegistry()
    register_existing_tests_tools(registry)
    register_p1_tools(registry, skip_groups={ToolGroup.EXISTING_TESTS})

    et_tools = registry.list_group(ToolGroup.EXISTING_TESTS)
    assert len(et_tools) == 4
    names = sorted(t.name for t in et_tools)
    assert names == ["conventions", "coverage", "list", "read"]

    source_tools = registry.list_group(ToolGroup.SOURCE)
    assert len(source_tools) > 0


async def test_call_tool_et_list(tmp_path):
    """call_tool with a real et_list ToolDef works end-to-end."""
    test_dir = tmp_path / "tests"
    _write(test_dir / "a.spec.ts", 'test("a", () => {});\n')

    ctx = ToolContext(
        project_root=tmp_path,
        path_policy=PathPolicy(
            project_root=tmp_path,
            test_dirs=[test_dir],
            patchable_paths=[],
            readable_paths=[tmp_path],
        ),
        network_policy=NetworkPolicy(
            base_url="http://localhost:3000", allow_domains=[], deny_domains=[]
        ),
        bus=EventBus(job_id="test"),
    )

    result = await call_tool(et_list._tool_def, ctx)
    assert result.ok is True
    assert len(result.value) == 1
    assert result.duration_ms >= 0


async def test_full_tool_pipeline(sample_test_dir):
    """List -> read -> conventions through tool handlers."""
    ctx = ToolContext(
        project_root=sample_test_dir.parent,
        path_policy=PathPolicy(
            project_root=sample_test_dir.parent,
            test_dirs=[sample_test_dir],
            patchable_paths=[],
            readable_paths=[sample_test_dir.parent],
        ),
        network_policy=NetworkPolicy(
            base_url="http://localhost:3000", allow_domains=[], deny_domains=[]
        ),
        bus=EventBus(job_id="test"),
    )

    list_result = await call_tool(et_list._tool_def, ctx)
    assert list_result.ok is True
    assert len(list_result.value) == 2

    for info in list_result.value:
        # relative_path from et_list is relative to test_dir;
        # et_read resolves from project_root, so we need tests/filename
        full_rel_path = f"tests/{info.relative_path}"
        read_result = await call_tool(et_read._tool_def, ctx, path=full_rel_path)
        assert read_result.ok is True
        assert len(read_result.value) > 0

    conv_result = await call_tool(et_conventions._tool_def, ctx)
    assert conv_result.ok is True
    assert conv_result.value.sample_count == 2
