"""End-to-end integration tests for the Author pipeline."""

from e2e_agent.author import (
    AuthorConfig,
    AuthorResult,
    AuthorSession,
    FixtureStatus,
    RepairContext,
    ValidationResult,
    apply_failure_fix,
    build_selectors_used,
    derive_spec_path,
    detect_fixture_status,
    extract_imports,
    flow_group,
    flow_slug,
    generate_repair_diff,
    render_assertion,
    render_spec,
    run_validation_loop,
    scaffold_auth_fixture,
    scaffold_test_fixtures,
    selector_for_button,
    selector_for_field,
)
from e2e_agent.author.session import AuthorSession as SessionDirect
from e2e_agent.enums import ErrorKind, FailureKind
from e2e_agent.events import DraftCompleted, DraftFailed, DraftStarted
from e2e_agent.types import ClassifiedFailure, DraftSpec, FlowSpec, Viewport


def _make_flow(**overrides) -> FlowSpec:
    defaults = dict(
        id="FLOW0001",
        title="Login authentication",
        start_url="http://localhost:3000/login",
        role=None,
        priority="p0",
        prerequisites=["account_exists"],
        required_data={"email": "user@example.com", "password": "secret123"},
        required_fixtures=["auth_state"],
        must_assert=["page loads without error", "redirect to dashboard"],
        related_routes=["/login", "/dashboard"],
        related_files=["app/login/page.tsx"],
        estimated_tokens=5000,
        tags=["auth"],
    )
    defaults.update(overrides)
    return FlowSpec(**defaults)


async def test_full_pipeline(tmp_path, bus):
    """FlowSpec -> AuthorSession -> AuthorResult with correct DraftSpec."""
    config = AuthorConfig(test_dir="tests", base_url="http://localhost:3000")
    session = AuthorSession(config, bus, path_exists=lambda p: False)
    result = await session.author_flow(_make_flow())
    assert result.ok is True
    assert result.draft is not None
    assert isinstance(result.draft, DraftSpec)
    assert result.draft.path == "tests/login/login-authentication.spec.ts"
    assert "import { test, expect }" in result.draft.content
    assert "test.describe" in result.draft.content
    assert "page.goto('/login')" in result.draft.content
    assert "email" in result.draft.content
    assert "password" in result.draft.content
    assert "dashboard" in result.draft.content
    assert result.draft.imports
    assert result.draft.fixtures_used == ["auth_state"]
    assert "email_input" in result.draft.selectors_used
    assert result.draft.assertion_plan == [
        "page loads without error",
        "redirect to dashboard",
    ]


async def test_pipeline_with_multi_viewport(tmp_path, bus):
    """Author generates viewport-aware test when viewports configured."""
    config = AuthorConfig(
        test_dir=str(tmp_path / "tests"),
        base_url="http://localhost:3000",
        viewports=[
            Viewport(name="desktop", width=1280, height=800),
            Viewport(name="mobile", width=375, height=812, is_mobile=True),
        ],
    )
    session = AuthorSession(config, bus, path_exists=lambda p: False)
    result = await session.author_flow(
        _make_flow(
            title="About page",
            start_url="http://localhost:3000/about",
            required_data={},
            must_assert=["page loads without error"],
        )
    )
    assert result.ok is True
    assert "VIEWPORTS" in result.draft.content
    assert "desktop" in result.draft.content
    assert "mobile" in result.draft.content


async def test_pipeline_with_a11y(tmp_path, bus):
    """Author includes a11y test block when enabled."""
    config = AuthorConfig(
        test_dir=str(tmp_path / "tests"),
        base_url="http://localhost:3000",
        a11y=True,
    )
    session = AuthorSession(config, bus, path_exists=lambda p: False)
    result = await session.author_flow(
        _make_flow(
            title="About page",
            start_url="http://localhost:3000/about",
            required_data={},
            must_assert=[],
        )
    )
    assert result.ok is True
    assert "AxeBuilder" in result.draft.content
    assert "accessibility violations" in result.draft.content


async def test_pipeline_repair_mode(tmp_path, bus):
    """Author repair mode produces targeted diff."""
    existing = (
        "import { test, expect } from '@playwright/test';\n"
        "\n"
        "test.describe('Login', () => {\n"
        "  test('should login', async ({ page }) => {\n"
        "    await page.goto('/login');\n"
        "    await page.getByLabel(/email/i).fill('user@test.com');\n"
        "    await page.getByRole('button', { name: /submit/i }).click();\n"
        "  });\n"
        "});\n"
    )
    repair_ctx = RepairContext(
        existing_content=existing,
        failure=ClassifiedFailure(
            kind=FailureKind.SELECTOR_NOT_FOUND,
            confidence=0.85,
            rationale="email field not found",
            suggested_fix="selector_swap",
        ),
    )
    config = AuthorConfig(
        test_dir=str(tmp_path / "tests"),
        base_url="http://localhost:3000",
    )
    session = AuthorSession(config, bus, path_exists=lambda p: True)
    result = await session.author_flow(_make_flow(), mode="repair", repair_ctx=repair_ctx)
    assert result.ok is True
    assert result.diff is not None
    assert "getByTestId" in result.draft.content
    assert "getByLabel(/email/i)" not in result.draft.content


async def test_pipeline_file_conflict(tmp_path, bus):
    """Author rejects file_conflict with correct error kind."""
    events = []
    bus.subscribe(events.append)
    config = AuthorConfig(
        test_dir=str(tmp_path / "tests"),
        base_url="http://localhost:3000",
    )
    session = AuthorSession(config, bus, path_exists=lambda p: True)
    result = await session.author_flow(_make_flow())
    assert result.ok is False
    assert result.error == "file_conflict"
    assert result.error_kind == ErrorKind.FORBIDDEN
    failed = [e for e in events if isinstance(e, DraftFailed)]
    assert len(failed) == 1
    assert failed[0].reason == "file_conflict"


async def test_pipeline_events_lifecycle(tmp_path, bus):
    """Full event lifecycle: DraftStarted + DraftCompleted."""
    events = []
    bus.subscribe(events.append)
    config = AuthorConfig(
        test_dir=str(tmp_path / "tests"),
        base_url="http://localhost:3000",
    )
    session = AuthorSession(config, bus, path_exists=lambda p: False)
    await session.author_flow(_make_flow())
    started = [e for e in events if isinstance(e, DraftStarted)]
    completed = [e for e in events if isinstance(e, DraftCompleted)]
    assert len(started) == 1
    assert started[0].subagent == "author"
    assert len(completed) == 1
    assert completed[0].selectors_count > 0


def test_package_exports():
    """All public symbols importable from the package."""
    assert AuthorSession is SessionDirect
    assert AuthorConfig is not None
    assert AuthorResult is not None
    assert ValidationResult is not None
    assert FixtureStatus is not None
    assert RepairContext is not None
    assert callable(render_spec)
    assert callable(render_assertion)
    assert callable(derive_spec_path)
    assert callable(run_validation_loop)
    assert callable(apply_failure_fix)
    assert callable(generate_repair_diff)
    assert callable(build_selectors_used)
    assert callable(detect_fixture_status)
    assert callable(extract_imports)
    assert callable(flow_group)
    assert callable(flow_slug)
    assert callable(scaffold_auth_fixture)
    assert callable(scaffold_test_fixtures)
    assert callable(selector_for_button)
    assert callable(selector_for_field)
