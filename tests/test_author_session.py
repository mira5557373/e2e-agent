"""Tests for AuthorSession orchestrator."""

from e2e_agent.author.session import AuthorSession
from e2e_agent.author.types import AuthorConfig, RepairContext, ValidationResult
from e2e_agent.enums import ErrorKind, FailureKind
from e2e_agent.events import (
    DraftCompleted,
    DraftFailed,
    DraftStarted,
    DraftValidationRun,
)
from e2e_agent.types import ClassifiedFailure, DraftSpec, FlowSpec


def _make_flow(**overrides) -> FlowSpec:
    defaults = dict(
        id="FLOW0001",
        title="About page navigation",
        start_url="http://localhost:3000/about",
        role=None,
        priority="p2",
        prerequisites=[],
        required_data={},
        required_fixtures=[],
        must_assert=["page loads without error"],
        related_routes=["/about"],
        related_files=["app/about/page.tsx"],
        estimated_tokens=1500,
        tags=[],
    )
    defaults.update(overrides)
    return FlowSpec(**defaults)


def _make_config(test_dir: str, **overrides) -> AuthorConfig:
    defaults = dict(test_dir=test_dir, base_url="http://localhost:3000")
    defaults.update(overrides)
    return AuthorConfig(**defaults)


async def _passing_validator() -> ValidationResult:
    return ValidationResult(typecheck_ok=True, lint_ok=True)


async def _failing_validator() -> ValidationResult:
    return ValidationResult(
        typecheck_ok=False,
        lint_ok=False,
        typecheck_errors=["TS2304: Cannot find name 'x'"],
    )


# --- Happy path ---


async def test_author_flow_new_basic(tmp_path, bus):
    config = _make_config(str(tmp_path / "tests"))
    session = AuthorSession(config, bus, path_exists=lambda p: False)
    result = await session.author_flow(_make_flow())
    assert result.ok is True
    assert result.draft is not None
    assert isinstance(result.draft, DraftSpec)
    assert result.draft.path.endswith(".spec.ts")
    assert "test.describe" in result.draft.content
    assert result.error is None
    assert result.diff is None


async def test_author_flow_draft_fields(tmp_path, bus):
    flow = _make_flow(
        required_data={"email": "a@b.com"},
        must_assert=["page loads without error", "redirect to dashboard"],
        required_fixtures=["auth_state"],
    )
    config = _make_config(str(tmp_path / "tests"))
    session = AuthorSession(config, bus, path_exists=lambda p: False)
    result = await session.author_flow(flow)
    assert result.draft is not None
    assert result.draft.imports
    assert result.draft.fixtures_used == ["auth_state"]
    assert result.draft.assertion_plan == [
        "page loads without error",
        "redirect to dashboard",
    ]
    assert "email_input" in result.draft.selectors_used


# --- File conflict ---


async def test_author_flow_file_conflict(tmp_path, bus):
    config = _make_config(str(tmp_path / "tests"))
    session = AuthorSession(config, bus, path_exists=lambda p: True)
    result = await session.author_flow(_make_flow())
    assert result.ok is False
    assert result.error == "file_conflict"
    assert result.error_kind == ErrorKind.FORBIDDEN


async def test_author_flow_force_overwrite(tmp_path, bus):
    config = _make_config(str(tmp_path / "tests"), force_overwrite=True)
    session = AuthorSession(config, bus, path_exists=lambda p: True)
    result = await session.author_flow(_make_flow())
    assert result.ok is True
    assert result.draft is not None


async def test_author_flow_force_overwrite_param(tmp_path, bus):
    config = _make_config(str(tmp_path / "tests"))
    session = AuthorSession(config, bus, path_exists=lambda p: True)
    result = await session.author_flow(_make_flow(), force_overwrite=True)
    assert result.ok is True


# --- Repair mode ---


async def test_author_flow_repair_mode(tmp_path, bus):
    config = _make_config(str(tmp_path / "tests"))
    existing = (
        "import { test, expect } from '@playwright/test';\n"
        "\n"
        "test.describe('About', () => {\n"
        "  test('should load', async ({ page }) => {\n"
        "    await page.goto('/about');\n"
        "  });\n"
        "});\n"
    )
    repair_ctx = RepairContext(
        existing_content=existing,
        failure=ClassifiedFailure(
            kind=FailureKind.TIMING,
            confidence=0.9,
            rationale="timing issue",
            suggested_fix="add_wait",
        ),
    )
    session = AuthorSession(config, bus, path_exists=lambda p: True)
    result = await session.author_flow(_make_flow(), mode="repair", repair_ctx=repair_ctx)
    assert result.ok is True
    assert result.diff is not None
    assert "---" in result.diff
    assert "+++" in result.diff
    assert result.draft is not None
    assert "waitForLoadState" in result.draft.content


# --- Validation ---


async def test_author_flow_validation_passes(tmp_path, bus):
    config = _make_config(str(tmp_path / "tests"))
    session = AuthorSession(config, bus, path_exists=lambda p: False, validator=_passing_validator)
    result = await session.author_flow(_make_flow())
    assert result.ok is True
    assert result.validation_attempts == 1


async def test_author_flow_validation_fails(tmp_path, bus):
    config = _make_config(str(tmp_path / "tests"))
    session = AuthorSession(config, bus, path_exists=lambda p: False, validator=_failing_validator)
    result = await session.author_flow(_make_flow())
    assert result.ok is False
    assert result.error == "compile_error"
    assert result.validation_attempts == 3


# --- Events ---


async def test_author_flow_emits_started_and_completed(tmp_path, bus):
    events = []
    bus.subscribe(events.append)
    config = _make_config(str(tmp_path / "tests"))
    session = AuthorSession(config, bus, path_exists=lambda p: False)
    await session.author_flow(_make_flow())
    started = [e for e in events if isinstance(e, DraftStarted)]
    completed = [e for e in events if isinstance(e, DraftCompleted)]
    assert len(started) == 1
    assert started[0].mode == "new"
    assert started[0].subagent == "author"
    assert len(completed) == 1
    assert completed[0].path.endswith(".spec.ts")


async def test_author_flow_emits_failed_on_conflict(tmp_path, bus):
    events = []
    bus.subscribe(events.append)
    config = _make_config(str(tmp_path / "tests"))
    session = AuthorSession(config, bus, path_exists=lambda p: True)
    await session.author_flow(_make_flow())
    failed = [e for e in events if isinstance(e, DraftFailed)]
    assert len(failed) == 1
    assert failed[0].reason == "file_conflict"


async def test_author_flow_emits_validation_events(tmp_path, bus):
    events = []
    bus.subscribe(events.append)
    config = _make_config(str(tmp_path / "tests"))
    session = AuthorSession(config, bus, path_exists=lambda p: False, validator=_passing_validator)
    await session.author_flow(_make_flow())
    val_events = [e for e in events if isinstance(e, DraftValidationRun)]
    assert len(val_events) == 1
    assert val_events[0].attempt == 1
    assert val_events[0].typecheck_ok is True
    assert val_events[0].lint_ok is True


# --- Fixture scaffolding ---


async def test_author_flow_detects_fixture_needs(tmp_path, bus):
    config = _make_config(str(tmp_path / "tests"))
    (tmp_path / "tests").mkdir(exist_ok=True)
    flow = _make_flow(required_fixtures=["auth_state"])
    session = AuthorSession(config, bus, path_exists=lambda p: False)
    result = await session.author_flow(flow)
    assert result.ok is True
    assert "support/auth.ts" in result.scaffolded_fixtures
    assert "support/auth.ts" in result.scaffold_content
    assert "login" in result.scaffold_content["support/auth.ts"]


async def test_author_flow_no_scaffold_when_fixtures_exist(tmp_path, bus):
    test_dir = tmp_path / "tests"
    support = test_dir / "support"
    support.mkdir(parents=True)
    (support / "auth.ts").write_text("export function login() {}")
    (support / "fixtures.ts").write_text("export const test = {};")
    config = _make_config(str(test_dir))
    flow = _make_flow(required_fixtures=["auth_state"])
    session = AuthorSession(config, bus, path_exists=lambda p: False)
    result = await session.author_flow(flow)
    assert result.ok is True
    assert result.scaffolded_fixtures == []
    assert result.scaffold_content == {}
