"""Output formatting for CLI: JSON-lines events, human-readable events, job summaries."""

from __future__ import annotations

import dataclasses
import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from e2e_agent.events import Event


def format_event_json(event: Event) -> str:
    """Serialize an Event dataclass to a single JSON line with a ``type`` field."""
    d = dataclasses.asdict(event)
    d["type"] = type(event).__name__
    return json.dumps(d, default=str, separators=(",", ":"))


__all__ = ["format_event_json"]
