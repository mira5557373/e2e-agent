"""Read test file contents with PathPolicy enforcement."""

from __future__ import annotations

from pathlib import Path

from e2e_agent.policies import PathPolicy


def read_test_file(path: Path, *, path_policy: PathPolicy) -> str:
    """Read a test file after verifying it is within readable_paths."""
    path_policy.assert_readable(path)
    return path.read_text(encoding="utf-8")
