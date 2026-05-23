"""CLI version checking for skill compatibility (spec §8.1)."""

from __future__ import annotations

import re

CLI_MIN_VERSION = "0.1.0"


def parse_version(version_str: str) -> tuple[int, ...]:
    """Extract numeric version tuple from a version string."""
    match = re.match(r"v?(\d+(?:\.\d+)*)", version_str)
    if not match:
        raise ValueError(f"Invalid version string: {version_str!r}")
    return tuple(int(p) for p in match.group(1).split("."))


def check_cli_version(version_str: str, *, min_version: str = CLI_MIN_VERSION) -> bool:
    """Return True if version_str >= min_version."""
    return parse_version(version_str) >= parse_version(min_version)
