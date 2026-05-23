"""Lighthouse audit stub (off by default in P2, spec section 12)."""

from __future__ import annotations

from typing import Any

from e2e_agent.audit.types import LighthouseResult


def parse_lighthouse(raw: dict[str, Any]) -> LighthouseResult:
    """Stub: returns an empty LighthouseResult. Real impl deferred."""
    return LighthouseResult()
