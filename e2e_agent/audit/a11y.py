"""Parse axe-core results into structured A11yResult."""

from __future__ import annotations

import json
import re
from typing import Any

from e2e_agent.audit.types import A11yResult, A11yViolation

_AXE_JSON_RE = re.compile(r'\{[^{}]*"violations"\s*:\s*\[.*?\]\s*[,}]', re.DOTALL)


def extract_axe_json(output: str) -> dict[str, Any]:
    """Best-effort extraction of axe-core JSON from test output."""
    for match in _AXE_JSON_RE.finditer(output):
        start = match.start()
        depth = 0
        for i in range(start, len(output)):
            if output[i] == "{":
                depth += 1
            elif output[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(output[start : i + 1])
                    except (json.JSONDecodeError, ValueError):
                        break
    return {}


def parse_axe_results(raw: dict[str, Any]) -> A11yResult:
    """Parse an axe-core results dict into an A11yResult."""
    violations = [_parse_violation(v) for v in raw.get("violations", [])]
    return A11yResult(
        violations=violations,
        passes=len(raw.get("passes", [])),
        incomplete=len(raw.get("incomplete", [])),
        inapplicable=len(raw.get("inapplicable", [])),
        url=raw.get("url", ""),
    )


def _parse_violation(raw: dict[str, Any]) -> A11yViolation:
    nodes = raw.get("nodes", [])
    targets: list[str] = []
    first_html = ""
    for node in nodes:
        for selector in node.get("target", []):
            if isinstance(selector, str):
                targets.append(selector)
        if not first_html and "html" in node:
            first_html = node["html"]
    return A11yViolation(
        rule_id=raw.get("id", ""),
        impact=raw.get("impact", ""),
        description=raw.get("description", ""),
        help_url=raw.get("helpUrl", ""),
        target_selectors=targets,
        html_snippet=first_html,
    )
