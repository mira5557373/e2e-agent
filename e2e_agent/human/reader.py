"""Async stdin reader for human.choose responses (CLI and skill modes)."""

from __future__ import annotations

import asyncio
import json
import sys
from typing import TextIO

from e2e_agent.human.manager import ChoiceManager

__all__ = ["run_stdin_reader"]


async def run_stdin_reader(
    manager: ChoiceManager,
    *,
    stream: TextIO | None = None,
    json_mode: bool = False,
) -> None:
    """Read choice responses from stdin until EOF.

    In json_mode (--json-events / skill), expects:
      {"type": "ChoiceResponse", "choice_id": "...", "selected": "..."}

    In interactive mode, expects a 1-based index number selecting from
    the oldest pending choice's options list.
    """
    _stream = stream or sys.stdin
    loop = asyncio.get_running_loop()

    while True:
        line = await loop.run_in_executor(None, _stream.readline)
        if not line:
            break
        line = line.strip()
        if not line:
            continue

        if json_mode:
            _handle_json_line(manager, line)
        else:
            _handle_interactive_line(manager, line)


def _handle_json_line(manager: ChoiceManager, line: str) -> None:
    try:
        data = json.loads(line)
        if not isinstance(data, dict):
            return
        if data.get("type") != "ChoiceResponse":
            return
        choice_id = data.get("choice_id", "")
        selected = data.get("selected", "")
        if choice_id and selected:
            manager.submit_response(choice_id, selected)
    except (json.JSONDecodeError, TypeError):
        pass


def _handle_interactive_line(manager: ChoiceManager, line: str) -> None:
    try:
        index = int(line) - 1
    except ValueError:
        return

    pending = manager.get_oldest_pending()
    if pending is None:
        return

    choice_id, request = pending
    if 0 <= index < len(request.options):
        manager.submit_response(choice_id, request.options[index])
