"""Runner-specific types: subprocess output, parsed results, test suite."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import ClassVar, Literal


@dataclass
class PlaywrightOutput:
    """Raw output from a Playwright subprocess execution."""

    exit_code: int
    stdout: str
    stderr: str
    duration_ms: int
    timed_out: bool = False


@dataclass
class ParsedResult:
    """A single test result parsed from Playwright JSON reporter output."""

    title: str
    status: Literal["passed", "failed", "timedOut", "skipped", "interrupted"]
    duration_ms: int
    error_message: str | None = None
    error_stack: str | None = None
    location: str | None = None
    attachments: list[str] = field(default_factory=list)


@dataclass
class TestSuite:
    """Aggregated test suite results from a Playwright run."""

    __test__: ClassVar[bool] = False

    file: str
    results: list[ParsedResult]
    total: int = 0
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    duration_ms: int = 0
