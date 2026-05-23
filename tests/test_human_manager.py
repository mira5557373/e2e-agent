# tests/test_human_manager.py
"""Tests for ChoiceManager: Future-based interactive choice lifecycle."""

from __future__ import annotations

import asyncio

import pytest

from e2e_agent.events import ChoiceRequested, ChoiceResolved, EventBus
from e2e_agent.human.manager import ChoiceManager


@pytest.fixture
def plain_bus():
    return EventBus(job_id="test-job")


@pytest.fixture
def manager(plain_bus):
    return ChoiceManager(plain_bus)


class TestRequestAndSubmit:
    async def test_submit_resolves_future(self, manager, plain_bus):
        events: list = []
        plain_bus.subscribe(events.append)

        async def respond_later():
            await asyncio.sleep(0.01)
            req_events = [e for e in events if isinstance(e, ChoiceRequested)]
            assert len(req_events) == 1
            choice_id = req_events[0].choice_id
            assert manager.submit_response(choice_id, "continue")

        task = asyncio.create_task(respond_later())
        response = await manager.request_choice(
            prompt="Continue?",
            options=["stop", "continue"],
            default="stop",
            timeout_s=5.0,
        )
        await task

        assert response.selected == "continue"
        assert response.resolved_by == "user"

    async def test_emits_choice_requested(self, manager, plain_bus):
        events: list = []
        plain_bus.subscribe(events.append)

        async def auto_respond():
            await asyncio.sleep(0.01)
            req = [e for e in events if isinstance(e, ChoiceRequested)]
            manager.submit_response(req[0].choice_id, "a")

        task = asyncio.create_task(auto_respond())
        await manager.request_choice(
            prompt="Pick",
            options=["a", "b"],
            default="a",
            timeout_s=5.0,
            context="test_ctx",
        )
        await task

        req = [e for e in events if isinstance(e, ChoiceRequested)]
        assert len(req) == 1
        assert req[0].prompt == "Pick"
        assert req[0].options == ["a", "b"]
        assert req[0].default == "a"
        assert req[0].context == "test_ctx"
        assert req[0].timeout_ms == 5000

    async def test_emits_choice_resolved_on_submit(self, manager, plain_bus):
        events: list = []
        plain_bus.subscribe(events.append)

        async def auto_respond():
            await asyncio.sleep(0.01)
            req = [e for e in events if isinstance(e, ChoiceRequested)]
            manager.submit_response(req[0].choice_id, "b")

        task = asyncio.create_task(auto_respond())
        await manager.request_choice(prompt="Pick", options=["a", "b"], default="a", timeout_s=5.0)
        await task

        resolved = [e for e in events if isinstance(e, ChoiceResolved)]
        assert len(resolved) == 1
        assert resolved[0].selected == "b"
        assert resolved[0].resolved_by == "user"

    async def test_choice_id_correlates_request_and_resolved(self, manager, plain_bus):
        events: list = []
        plain_bus.subscribe(events.append)

        async def auto_respond():
            await asyncio.sleep(0.01)
            req = [e for e in events if isinstance(e, ChoiceRequested)]
            manager.submit_response(req[0].choice_id, "a")

        task = asyncio.create_task(auto_respond())
        await manager.request_choice(prompt="Pick", options=["a", "b"], default="a", timeout_s=5.0)
        await task

        req = [e for e in events if isinstance(e, ChoiceRequested)][0]
        resolved = [e for e in events if isinstance(e, ChoiceResolved)][0]
        assert req.choice_id == resolved.choice_id
        assert len(req.choice_id) == 26  # ULID


class TestTimeout:
    async def test_timeout_resolves_to_default(self, manager, plain_bus):
        events: list = []
        plain_bus.subscribe(events.append)

        response = await manager.request_choice(
            prompt="Quick?",
            options=["yes", "no"],
            default="no",
            timeout_s=0.05,
        )

        assert response.selected == "no"
        assert response.resolved_by == "timeout"

        resolved = [e for e in events if isinstance(e, ChoiceResolved)]
        assert len(resolved) == 1
        assert resolved[0].resolved_by == "timeout"
        assert resolved[0].choice_id == response.choice_id

    async def test_timeout_cleans_up_pending(self, manager):
        assert manager.pending_count == 0
        await manager.request_choice(
            prompt="Expire", options=["a", "b"], default="a", timeout_s=0.05
        )
        assert manager.pending_count == 0

    async def test_default_timeout_from_constructor(self, plain_bus):
        mgr = ChoiceManager(plain_bus, default_timeout_s=0.05)
        response = await mgr.request_choice(prompt="Fast", options=["a", "b"], default="b")
        assert response.selected == "b"
        assert response.resolved_by == "timeout"


class TestHeadless:
    async def test_headless_resolves_immediately(self, plain_bus):
        mgr = ChoiceManager(plain_bus, headless=True)
        events: list = []
        plain_bus.subscribe(events.append)

        response = await mgr.request_choice(
            prompt="Headless pick",
            options=["a", "b", "c"],
            default="b",
        )

        assert response.selected == "b"
        assert response.resolved_by == "default"
        assert mgr.pending_count == 0

    async def test_headless_emits_both_events(self, plain_bus):
        mgr = ChoiceManager(plain_bus, headless=True)
        events: list = []
        plain_bus.subscribe(events.append)

        await mgr.request_choice(prompt="Pick", options=["a", "b"], default="a")

        requested = [e for e in events if isinstance(e, ChoiceRequested)]
        resolved = [e for e in events if isinstance(e, ChoiceResolved)]
        assert len(requested) == 1
        assert len(resolved) == 1
        assert requested[0].choice_id == resolved[0].choice_id


class TestEdgeCases:
    async def test_submit_unknown_choice_id_returns_false(self, manager):
        assert manager.submit_response("nonexistent", "x") is False

    async def test_submit_invalid_option_returns_false(self, manager, plain_bus):
        events: list = []
        plain_bus.subscribe(events.append)

        async def try_invalid_then_valid():
            await asyncio.sleep(0.01)
            req = [e for e in events if isinstance(e, ChoiceRequested)]
            cid = req[0].choice_id
            assert manager.submit_response(cid, "invalid") is False
            assert manager.submit_response(cid, "a") is True

        task = asyncio.create_task(try_invalid_then_valid())
        response = await manager.request_choice(
            prompt="Pick", options=["a", "b"], default="a", timeout_s=5.0
        )
        await task
        assert response.selected == "a"

    async def test_cancel_all_resolves_to_defaults(self, manager, plain_bus):
        events: list = []
        plain_bus.subscribe(events.append)

        async def do_cancel():
            await asyncio.sleep(0.01)
            count = manager.cancel_all()
            assert count == 1

        task = asyncio.create_task(do_cancel())
        response = await manager.request_choice(
            prompt="Pick", options=["a", "b"], default="a", timeout_s=5.0
        )
        await task
        assert response.selected == "a"
        assert response.resolved_by == "default"

    async def test_cancel_all_emits_choice_resolved(self, manager, plain_bus):
        events: list = []
        plain_bus.subscribe(events.append)

        async def do_cancel():
            await asyncio.sleep(0.01)
            manager.cancel_all()

        task = asyncio.create_task(do_cancel())
        await manager.request_choice(prompt="Pick", options=["a", "b"], default="a", timeout_s=5.0)
        await task

        resolved = [e for e in events if isinstance(e, ChoiceResolved)]
        assert len(resolved) >= 1
        assert resolved[0].resolved_by == "default"
        assert resolved[0].selected == "a"

    async def test_cancel_all_returns_zero_when_empty(self, manager):
        assert manager.cancel_all() == 0

    async def test_pending_count_tracks_active(self, manager, plain_bus):
        assert manager.pending_count == 0
        events: list = []
        plain_bus.subscribe(events.append)

        async def check_and_respond():
            await asyncio.sleep(0.01)
            assert manager.pending_count == 1
            req = [e for e in events if isinstance(e, ChoiceRequested)]
            manager.submit_response(req[0].choice_id, "a")

        task = asyncio.create_task(check_and_respond())
        await manager.request_choice(prompt="Pick", options=["a", "b"], default="a", timeout_s=5.0)
        await task
        assert manager.pending_count == 0

    async def test_get_oldest_pending_returns_none_when_empty(self, manager):
        assert manager.get_oldest_pending() is None

    async def test_get_oldest_pending_returns_request(self, manager, plain_bus):
        events: list = []
        plain_bus.subscribe(events.append)

        async def check_and_respond():
            await asyncio.sleep(0.01)
            pending = manager.get_oldest_pending()
            assert pending is not None
            cid, request = pending
            assert request.prompt == "Pick"
            assert request.options == ["a", "b"]
            manager.submit_response(cid, "b")

        task = asyncio.create_task(check_and_respond())
        response = await manager.request_choice(
            prompt="Pick", options=["a", "b"], default="a", timeout_s=5.0
        )
        await task
        assert response.selected == "b"

    async def test_double_submit_returns_false(self, manager, plain_bus):
        events: list = []
        plain_bus.subscribe(events.append)

        async def double_submit():
            await asyncio.sleep(0.01)
            req = [e for e in events if isinstance(e, ChoiceRequested)]
            cid = req[0].choice_id
            assert manager.submit_response(cid, "a") is True
            # Second submit on already-resolved future
            await asyncio.sleep(0.01)
            assert manager.submit_response(cid, "b") is False

        task = asyncio.create_task(double_submit())
        await manager.request_choice(prompt="Pick", options=["a", "b"], default="a", timeout_s=5.0)
        await task
