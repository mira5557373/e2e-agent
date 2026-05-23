# tests/test_human_reader.py
"""Tests for StdinChoiceReader: async stdin response parsing."""

from __future__ import annotations

import asyncio
import contextlib
import io
import json

import pytest

from e2e_agent.events import ChoiceRequested, EventBus
from e2e_agent.human.manager import ChoiceManager
from e2e_agent.human.reader import run_stdin_reader


@pytest.fixture
def plain_bus():
    return EventBus(job_id="reader-test")


@pytest.fixture
def manager(plain_bus):
    return ChoiceManager(plain_bus)


class TestJsonMode:
    async def test_json_response_submits(self, manager, plain_bus):
        events: list = []
        plain_bus.subscribe(events.append)

        async def request():
            return await manager.request_choice(
                prompt="Pick", options=["a", "b"], default="a", timeout_s=5.0
            )

        request_task = asyncio.create_task(request())
        await asyncio.sleep(0.02)

        req = [e for e in events if isinstance(e, ChoiceRequested)]
        assert len(req) == 1
        cid = req[0].choice_id

        line = json.dumps({"type": "ChoiceResponse", "choice_id": cid, "selected": "b"})
        stream = io.StringIO(line + "\n")

        reader_task = asyncio.create_task(run_stdin_reader(manager, stream=stream, json_mode=True))
        response = await request_task
        reader_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await reader_task

        assert response.selected == "b"
        assert response.resolved_by == "user"

    async def test_json_invalid_line_ignored(self, manager, plain_bus):
        stream = io.StringIO("not valid json\n")
        reader_task = asyncio.create_task(run_stdin_reader(manager, stream=stream, json_mode=True))
        await asyncio.sleep(0.02)
        assert reader_task.done()

    async def test_json_wrong_type_ignored(self, manager, plain_bus):
        line = json.dumps({"type": "NotAChoice", "foo": "bar"})
        stream = io.StringIO(line + "\n")
        reader_task = asyncio.create_task(run_stdin_reader(manager, stream=stream, json_mode=True))
        await asyncio.sleep(0.02)
        assert reader_task.done()


class TestInteractiveMode:
    async def test_number_selects_option(self, manager, plain_bus):
        events: list = []
        plain_bus.subscribe(events.append)

        async def request():
            return await manager.request_choice(
                prompt="Pick", options=["alpha", "beta", "gamma"], default="alpha", timeout_s=5.0
            )

        request_task = asyncio.create_task(request())
        await asyncio.sleep(0.02)

        stream = io.StringIO("2\n")  # select "beta" (1-based)
        reader_task = asyncio.create_task(run_stdin_reader(manager, stream=stream, json_mode=False))
        response = await request_task
        reader_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await reader_task

        assert response.selected == "beta"

    async def test_invalid_number_ignored(self, manager, plain_bus):
        events: list = []
        plain_bus.subscribe(events.append)

        async def request():
            return await manager.request_choice(
                prompt="Pick", options=["a", "b"], default="a", timeout_s=0.1
            )

        request_task = asyncio.create_task(request())
        await asyncio.sleep(0.02)

        stream = io.StringIO("99\n")  # out of range
        reader_task = asyncio.create_task(run_stdin_reader(manager, stream=stream, json_mode=False))
        response = await request_task
        reader_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await reader_task

        # Falls through to timeout -> default
        assert response.selected == "a"
        assert response.resolved_by == "timeout"

    async def test_non_numeric_input_ignored(self, manager, plain_bus):
        stream = io.StringIO("hello\n")
        reader_task = asyncio.create_task(run_stdin_reader(manager, stream=stream, json_mode=False))
        await asyncio.sleep(0.02)
        assert reader_task.done()

    async def test_eof_exits_cleanly(self, manager, plain_bus):
        stream = io.StringIO("")  # immediate EOF
        reader_task = asyncio.create_task(run_stdin_reader(manager, stream=stream, json_mode=False))
        await asyncio.sleep(0.02)
        assert reader_task.done()
