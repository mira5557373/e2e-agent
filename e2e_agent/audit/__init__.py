"""Audit tools: a11y, visual regression, lighthouse (spec section 6.3)."""

from e2e_agent.audit.a11y import extract_axe_json, parse_axe_results
from e2e_agent.audit.lighthouse import parse_lighthouse
from e2e_agent.audit.types import (
    A11yResult,
    A11yViolation,
    AuditSummary,
    LighthouseResult,
    VisualDiff,
    VisualResult,
)
from e2e_agent.audit.visual import parse_visual_output

__all__ = [
    "A11yResult",
    "A11yViolation",
    "AuditSummary",
    "LighthouseResult",
    "VisualDiff",
    "VisualResult",
    "extract_axe_json",
    "parse_axe_results",
    "parse_lighthouse",
    "parse_visual_output",
]
