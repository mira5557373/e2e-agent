"""Scan test directories for existing Playwright/TypeScript test files."""

from __future__ import annotations

from pathlib import Path

from e2e_agent.existing_tests.types import TestFileInfo

DEFAULT_PATTERNS: list[str] = [
    "**/*.spec.ts",
    "**/*.spec.js",
    "**/*.test.ts",
    "**/*.test.js",
]


def list_test_files(
    test_dir: Path,
    *,
    patterns: list[str] | None = None,
) -> list[TestFileInfo]:
    """List test files matching glob patterns under test_dir."""
    use_patterns = patterns if patterns is not None else DEFAULT_PATTERNS

    seen: set[Path] = set()
    results: list[TestFileInfo] = []

    for pattern in use_patterns:
        for p in test_dir.glob(pattern):
            if not p.is_file() or p in seen:
                continue
            seen.add(p)
            content = p.read_bytes()
            line_count = content.count(b"\n")
            if content and not content.endswith(b"\n"):
                line_count += 1

            rel = p.relative_to(test_dir)
            results.append(
                TestFileInfo(
                    path=str(p),
                    relative_path=str(rel).replace("\\", "/"),
                    size_bytes=len(content),
                    line_count=line_count,
                )
            )

    return sorted(results, key=lambda f: f.relative_path)
