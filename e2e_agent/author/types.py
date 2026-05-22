"""Author-specific types: config, results, validation, fixtures, repair context."""

from __future__ import annotations

from dataclasses import dataclass, field

from e2e_agent.enums import ErrorKind, SelectorStrategy
from e2e_agent.types import ClassifiedFailure, DraftSpec, Viewport


@dataclass
class AuthorConfig:
    test_dir: str
    base_url: str
    selector_strategy: SelectorStrategy = SelectorStrategy.ROLE_TEXT_THEN_TESTID
    viewports: list[Viewport] = field(default_factory=list)
    a11y: bool = False
    visual_regression: bool = False
    max_validation_attempts: int = 3
    force_overwrite: bool = False


@dataclass
class AuthorResult:
    ok: bool
    draft: DraftSpec | None = None
    diff: str | None = None
    error: str | None = None
    error_kind: ErrorKind | None = None
    validation_attempts: int = 0
    scaffolded_fixtures: list[str] = field(default_factory=list)
    scaffold_content: dict[str, str] = field(default_factory=dict)


@dataclass
class ValidationResult:
    typecheck_ok: bool
    lint_ok: bool
    typecheck_errors: list[str] = field(default_factory=list)
    lint_errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.typecheck_ok and self.lint_ok


@dataclass
class FixtureStatus:
    has_auth: bool = False
    has_fixtures: bool = False
    auth_path: str | None = None
    fixtures_path: str | None = None


@dataclass
class RepairContext:
    existing_content: str
    failure: ClassifiedFailure
    feedback: list[str] = field(default_factory=list)
