"""ToolContext: per-call execution state passed to every tool (spec section 6.2)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from e2e_agent.events import EventBus
from e2e_agent.knowledge.store import KnowledgeStore
from e2e_agent.policies import NetworkPolicy, PathPolicy


@dataclass
class ToolContext:
    """Execution context passed to every tool call."""

    project_root: Path
    path_policy: PathPolicy
    network_policy: NetworkPolicy
    bus: EventBus
    store: KnowledgeStore | None = None
    config: Any = None
    correlation_id: str = ""
