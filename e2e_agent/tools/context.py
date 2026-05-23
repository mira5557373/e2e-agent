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
    """Execution context passed to every tool call.

    The config field carries the ProjectConfig (or None before the Coordinator wires it).
    Typed as Any to avoid coupling this module to the pydantic config layer; tool
    implementations import ProjectConfig themselves when they need specific fields.
    """

    project_root: Path
    path_policy: PathPolicy
    network_policy: NetworkPolicy
    bus: EventBus
    store: KnowledgeStore | None = None
    config: Any = None
    correlation_id: str = ""
    cdp_client: Any = None
    choice_manager: Any = None
