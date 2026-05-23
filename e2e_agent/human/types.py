"""Type definitions for human.choose interactive tool."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass
class ChoiceRequest:
    """Pending choice request state tracked by ChoiceManager."""

    choice_id: str
    prompt: str
    options: list[str]
    default: str
    timeout_s: float
    context: str = ""


@dataclass
class ChoiceResponse:
    """Response to a choice request."""

    choice_id: str
    selected: str
    resolved_by: Literal["user", "timeout", "default"] = "user"
