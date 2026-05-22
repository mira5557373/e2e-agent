"""Spec file path derivation (spec section 5.2 file location policy).

New specs live under <test_dir>/<flow_group>/<flow_slug>.spec.ts where
flow_group is derived from the top-level route segment.
"""

from __future__ import annotations

import re
from urllib.parse import urlparse

from e2e_agent.types import FlowSpec


def flow_group(start_url: str) -> str:
    """Derive the flow group from the start URL's top-level route segment."""
    path = urlparse(start_url).path
    parts = [p for p in path.strip("/").split("/") if p and not p.startswith("[")]
    if not parts:
        return "home"
    return parts[0].lower()


def flow_slug(title: str) -> str:
    """Derive a file-safe slug from a flow title."""
    slug = title.lower()
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    slug = slug.strip("-")
    return slug or "untitled"


def derive_spec_path(flow: FlowSpec, test_dir: str) -> str:
    """Derive the full spec file path: <test_dir>/<flow_group>/<flow_slug>.spec.ts."""
    group = flow_group(flow.start_url)
    slug = flow_slug(flow.title)
    return f"{test_dir}/{group}/{slug}.spec.ts"
