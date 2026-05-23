"""Recipe types: concern taxonomy, match constraints, recipe definition."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class RecipeConcern(StrEnum):
    """Recipe concern categories (spec section 4.5)."""

    AUTH = "auth"
    PAYMENT = "payment"
    FILE_UPLOAD = "file_upload"


@dataclass
class DepConstraint:
    """A single dependency version constraint, e.g. 'next-auth@>=4'."""

    name: str
    op: str
    version: tuple[int, ...] | None = None


@dataclass
class RecipeMatch:
    """Match block declaring when a recipe applies. All constraints use AND logic."""

    dependencies: list[DepConstraint] = field(default_factory=list)
    config_files: list[str] = field(default_factory=list)
    framework: str | None = None


@dataclass
class Recipe:
    """A cross-project recipe (spec section 4.5 layer 3)."""

    name: str
    concern: RecipeConcern
    match: RecipeMatch
    login_template: str | None = None
    prompt_context: str = ""
    version: int = 1


@dataclass
class MatchResult:
    """Result of scoring a recipe against a FrameworkFingerprint."""

    recipe_name: str
    matched: bool
    score: int
    unmatched: list[str] = field(default_factory=list)
