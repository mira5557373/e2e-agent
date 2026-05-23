"""Existing-tests-specific types: file info, conventions, coverage."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import ClassVar


@dataclass
class TestFileInfo:
    """Metadata about a discovered test file."""

    __test__: ClassVar[bool] = False

    path: str
    relative_path: str
    size_bytes: int
    line_count: int


@dataclass
class ConventionReport:
    """Patterns extracted from existing test files."""

    import_patterns: list[str]
    fixture_names: list[str]
    naming_pattern: str
    assertion_styles: list[str]
    selector_patterns: list[str]
    sample_count: int
    has_support_dir: bool = False
    has_auth_setup: bool = False
    has_custom_fixtures: bool = False


@dataclass
class CoverageEntry:
    """Route-to-test-file mapping from the KnowledgeStore coverage_map."""

    route: str
    test_files: list[str] = field(default_factory=list)
    assertions: int = 0
