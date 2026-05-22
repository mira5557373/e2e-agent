"""Explorer-specific types: config, internal candidates, stopping criteria."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal


@dataclass
class ExplorerConfig:
    """Configuration for an Explorer run."""

    base_url: str
    prompt: str | None = None
    route_coverage_pct: float = 0.6
    max_flows: int = 20
    budget_tokens: int = 100_000
    auth_roles: list[str] = field(default_factory=list)


@dataclass
class CandidateFlow:
    """A discovered flow candidate the Explorer proposes for test authoring."""

    route: str
    title: str
    intent: str
    priority: Literal["p0", "p1", "p2"]
    role: str | None = None
    related_routes: list[str] = field(default_factory=list)
    related_files: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    prerequisites: list[str] = field(default_factory=list)
    required_data: dict[str, Any] = field(default_factory=dict)
    required_fixtures: list[str] = field(default_factory=list)
    must_assert: list[str] = field(default_factory=list)
    human_hints: list[str] = field(default_factory=list)


@dataclass
class StoppingResult:
    """Result of the stopping-criteria check for the Explorer loop."""

    should_stop: bool
    reason: str
    routes_explored_pct: float
    flows_discovered: int
    budget_remaining_pct: float
