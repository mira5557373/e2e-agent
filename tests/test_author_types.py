"""Tests for Author type construction and defaults."""

from e2e_agent.author.types import (
    AuthorConfig,
    AuthorResult,
    FixtureStatus,
    RepairContext,
    ValidationResult,
)
from e2e_agent.enums import ErrorKind, FailureKind, SelectorStrategy
from e2e_agent.types import ClassifiedFailure, DraftSpec


def test_author_config_defaults():
    cfg = AuthorConfig(test_dir="tests", base_url="http://localhost:3000")
    assert cfg.test_dir == "tests"
    assert cfg.base_url == "http://localhost:3000"
    assert cfg.selector_strategy == SelectorStrategy.ROLE_TEXT_THEN_TESTID
    assert cfg.viewports == []
    assert cfg.a11y is False
    assert cfg.visual_regression is False
    assert cfg.max_validation_attempts == 3
    assert cfg.force_overwrite is False


def test_author_config_custom():
    cfg = AuthorConfig(
        test_dir="e2e",
        base_url="http://localhost:8080",
        selector_strategy=SelectorStrategy.TESTID_STRICT,
        a11y=True,
        visual_regression=True,
        max_validation_attempts=5,
        force_overwrite=True,
    )
    assert cfg.selector_strategy == SelectorStrategy.TESTID_STRICT
    assert cfg.a11y is True
    assert cfg.visual_regression is True
    assert cfg.max_validation_attempts == 5
    assert cfg.force_overwrite is True


def test_author_result_success():
    draft = DraftSpec(
        path="tests/home/home.spec.ts",
        content="test content",
        imports=["import { test } from '@playwright/test';"],
        fixtures_used=[],
        page_object_deps=[],
        selectors_used={},
        assertion_plan=["page loads"],
    )
    result = AuthorResult(ok=True, draft=draft, validation_attempts=1)
    assert result.ok is True
    assert result.draft is not None
    assert result.error is None
    assert result.error_kind is None
    assert result.validation_attempts == 1
    assert result.scaffolded_fixtures == []
    assert result.diff is None


def test_author_result_failure():
    result = AuthorResult(
        ok=False,
        error="file_conflict",
        error_kind=ErrorKind.FORBIDDEN,
    )
    assert result.ok is False
    assert result.draft is None
    assert result.error == "file_conflict"
    assert result.error_kind == ErrorKind.FORBIDDEN
    assert result.diff is None


def test_validation_result_ok_true():
    vr = ValidationResult(typecheck_ok=True, lint_ok=True)
    assert vr.ok is True
    assert vr.typecheck_errors == []
    assert vr.lint_errors == []


def test_validation_result_ok_false_typecheck():
    vr = ValidationResult(
        typecheck_ok=False,
        lint_ok=True,
        typecheck_errors=["TS2304: Cannot find name 'x'"],
    )
    assert vr.ok is False


def test_validation_result_ok_false_lint():
    vr = ValidationResult(typecheck_ok=True, lint_ok=False, lint_errors=["no-unused-vars"])
    assert vr.ok is False


def test_fixture_status_defaults():
    fs = FixtureStatus()
    assert fs.has_auth is False
    assert fs.has_fixtures is False
    assert fs.auth_path is None
    assert fs.fixtures_path is None


def test_fixture_status_has_both():
    fs = FixtureStatus(
        has_auth=True,
        has_fixtures=True,
        auth_path="tests/support/auth.ts",
        fixtures_path="tests/support/fixtures.ts",
    )
    assert fs.has_auth is True
    assert fs.has_fixtures is True


def test_author_result_with_scaffold_content():
    result = AuthorResult(
        ok=True,
        scaffold_content={"support/auth.ts": "export function login() {}"},
    )
    assert result.scaffold_content["support/auth.ts"] == "export function login() {}"


def test_repair_context_minimal():
    rc = RepairContext(
        existing_content="old content",
        failure=ClassifiedFailure(
            kind=FailureKind.TIMING,
            confidence=0.9,
            rationale="element not ready",
            suggested_fix="add_wait",
        ),
    )
    assert rc.existing_content == "old content"
    assert rc.failure.kind == FailureKind.TIMING
    assert rc.feedback == []


def test_repair_context_with_feedback():
    rc = RepairContext(
        existing_content="old",
        failure=ClassifiedFailure(
            kind=FailureKind.COMPILE_ERROR,
            confidence=1.0,
            rationale="type error",
            suggested_fix="none",
        ),
        feedback=["TS2304: Cannot find name 'foo'"],
    )
    assert rc.feedback == ["TS2304: Cannot find name 'foo'"]
