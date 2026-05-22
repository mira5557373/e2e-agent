"""Quick scan: derive candidate flows from ProjectIndex routes (spec section 5.1 step 1)."""

from __future__ import annotations

import re

from e2e_agent.explorer.priority import classify_priority
from e2e_agent.explorer.types import CandidateFlow
from e2e_agent.indexer.types import ProjectIndex, RouteInfo


def quick_scan(
    index: ProjectIndex,
    base_url: str,
    *,
    prompt: str | None = None,
) -> list[CandidateFlow]:
    """Derive candidate flows from routes without launching the browser."""
    candidates: list[CandidateFlow] = []
    for route in index.routes:
        if is_api_route(route.path):
            continue
        candidates.append(_route_to_candidate(route))
    if prompt:
        _apply_prompt_hints(candidates, prompt)
    return candidates


def is_api_route(path: str) -> bool:
    """Return True for API-only routes that should not generate UI test flows."""
    return path.startswith("/api/") or path == "/api"


def _route_to_candidate(route: RouteInfo) -> CandidateFlow:
    title = _route_to_title(route.path)
    intent = _route_to_intent(route.path)
    priority = classify_priority(route.path)
    tags: list[str] = []
    if route.dynamic_segments:
        tags.append("dynamic")
    if route.has_layout:
        tags.append("has_layout")
    must_assert = ["page loads without error"]
    if route.path == "/":
        must_assert.append("key content visible")
    return CandidateFlow(
        route=route.path,
        title=title,
        intent=intent,
        priority=priority,
        related_routes=[route.path],
        related_files=[route.file_path],
        tags=tags,
        must_assert=must_assert,
    )


def _route_to_title(route: str) -> str:
    if route == "/":
        return "Home page load"
    cleaned = re.sub(r"\[\.\.\.\w+\]", "dynamic", route)
    cleaned = re.sub(r"\[\w+\]", "detail", cleaned)
    parts = [p for p in cleaned.strip("/").split("/") if p]
    words = " ".join(parts).replace("-", " ").replace("_", " ")
    return f"{words.title()} page navigation"


def _route_to_intent(route: str) -> str:
    if route == "/":
        return "home_page_load"
    cleaned = re.sub(r"\[\.\.\.\w+\]", "dynamic", route)
    cleaned = re.sub(r"\[\w+\]", "item", cleaned)
    parts = [p for p in cleaned.strip("/").split("/") if p]
    return "_".join(parts).lower().replace("-", "_") + "_navigation"


def _apply_prompt_hints(candidates: list[CandidateFlow], prompt: str) -> None:
    prompt_lower = prompt.lower()
    words = set(re.findall(r"\b\w+\b", prompt_lower))
    for candidate in candidates:
        segments = [
            p for p in candidate.route.lower().strip("/").split("/") if p and not p.startswith("[")
        ]
        route_parts: set[str] = set()
        for seg in segments:
            route_parts.update(seg.split("-"))
        if route_parts & words:
            if candidate.priority == "p2":
                candidate.priority = "p1"
            elif candidate.priority == "p1":
                candidate.priority = "p0"
            candidate.tags.append("prompt_match")
