"""Event base envelope, concrete event subclasses (M1 subset), and the EventBus."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from ulid import ULID


def new_event_id() -> str:
    """Return a fresh ULID as a canonical 26-character string."""
    return str(ULID())


@dataclass
class Event:
    """Base envelope per spec §7.1. Concrete subclasses add payload fields."""

    event_id: str
    seq: int
    parent_event_id: str | None
    job_id: str
    flow_id: str | None
    subagent: Literal["coordinator", "explorer", "author", "debugger"] | None
    timestamp: float
    level: Literal["debug", "info", "warn", "error"]
    schema_version: int = 1
    event_version: int = 1


@dataclass
class JobStarted(Event):
    mode: Literal["run", "repair", "explore"] = "run"


@dataclass
class JobCompleted(Event):
    status: Literal["success", "partial"] = "success"
    result_count: int = 0
    total_usd: float = 0.0


@dataclass
class JobFailed(Event):
    reason: str = ""
    error: str = ""
