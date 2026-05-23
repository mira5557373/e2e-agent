"""Repair target loading: resolve paths, read specs, build FlowSpecs (spec section 5.3)."""

from __future__ import annotations

import glob
import os
from hashlib import sha256

from e2e_agent.types import FlowSpec


def load_repair_targets(target_paths: list[str], project_root: str) -> list[str]:
    """Resolve target_paths (files or globs) to existing spec file paths.

    Returns deduplicated list of absolute paths to existing files that reside
    within project_root (defence-in-depth containment check).
    """
    resolved: list[str] = []
    seen: set[str] = set()
    abs_root = os.path.abspath(project_root)

    for pattern in target_paths:
        matches = glob.glob(pattern) if "*" in pattern or "?" in pattern else [pattern]

        for path in matches:
            abs_path = os.path.abspath(path)
            if not abs_path.startswith(abs_root + os.sep) and abs_path != abs_root:
                continue
            if abs_path not in seen and os.path.isfile(abs_path):
                seen.add(abs_path)
                resolved.append(abs_path)

    return resolved


def read_spec_content(spec_path: str) -> str | None:
    """Read the content of a spec file. Returns None if file does not exist."""
    try:
        with open(spec_path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def build_repair_flow(
    spec_path: str,
    base_url: str,
) -> FlowSpec:
    """Build a FlowSpec for a repair target.

    Repair flows are always p0 priority (the user explicitly asked to fix them).
    """
    basename = os.path.basename(spec_path)
    flow_id = sha256(f"repair|{spec_path}".encode()).hexdigest()[:16]

    return FlowSpec(
        id=flow_id,
        title=f"repair: {basename}",
        start_url=base_url,
        role=None,
        priority="p0",
        prerequisites=[],
        required_data={},
        required_fixtures=[],
        must_assert=[],
        related_routes=[],
        related_files=[spec_path],
        estimated_tokens=10_000,
        tags=["repair"],
    )
