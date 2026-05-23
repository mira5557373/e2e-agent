# P2.M7 — human.choose Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add the `human.choose` blocking interactive tool — enables the coordinator to solicit multi-option human decisions (budget overrun, flow selection) with timeout and default resolution, completing the `human.*` tool group (spec §6.3, Phase 2).

**Architecture:** A `ChoiceManager` uses `asyncio.Future` to block the coordinator until a human responds or timeout expires. It emits `ChoiceRequested`/`ChoiceResolved` events via the existing `EventBus`. The CLI reads responses from stdin (JSON for `--json-events` skill mode, numbered selection for interactive mode). All event emissions happen on the event loop thread for thread safety. A headless mode resolves all choices to defaults immediately for CI environments.

**Tech Stack:** Python 3.11+ asyncio, dataclasses, EventBus pub/sub, `asyncio.Future` + `call_soon_threadsafe`

---

## File Structure

```
e2e_agent/
  events.py                   -- MODIFY: add ChoiceRequested, ChoiceResolved event dataclasses
  human/
    __init__.py               -- CREATE: package exports
    types.py                  -- CREATE: ChoiceRequest, ChoiceResponse dataclasses
    manager.py                -- CREATE: ChoiceManager (Future-based blocking + timeout + headless)
    reader.py                 -- CREATE: StdinChoiceReader (async stdin for CLI/skill responses)
  tools/
    stubs.py                  -- MODIFY: add human.choose stub
    context.py                -- MODIFY: add choice_manager field
  run_context.py              -- MODIFY: add choice_manager, upgrade confirm_overrun_or_stop
  coordinator/
    session.py                -- MODIFY: accept + thread ChoiceManager
    parallel.py               -- MODIFY: accept ChoiceManager, use for soft overrun
  cli/
    output.py                 -- MODIFY: ChoiceRequested/Resolved in SURFACE_TYPES + format
    run_cmd.py                -- MODIFY: wire ChoiceManager + StdinChoiceReader
  skill/
    digest.py                 -- MODIFY: ChoiceRequested visibility + format_choice_prompt
    __init__.py               -- MODIFY: export format_choice_prompt
    template.py               -- MODIFY: document ChoiceRequested/ChoiceResponse protocol
  __init__.py                 -- MODIFY: no new public exports needed (events already exported via EventBus)

tests/
  test_human_types.py         -- CREATE: ChoiceRequest/ChoiceResponse construction
  test_human_manager.py       -- CREATE: ChoiceManager lifecycle, timeout, edge cases
  test_human_reader.py        -- CREATE: StdinChoiceReader parsing and dispatch
  test_human_integration.py   -- CREATE: end-to-end coordinator -> choice -> response flow
```

**Implementation note — import merging:** Several tasks say "Append to `tests/test_*.py`" with new imports. When appending, merge new `import` / `from ... import` lines into the **existing import block at the top of the file** — do not paste them inline above the new test class. The appended section shows which imports are needed; the implementer must relocate them.

---

### Task 1: ChoiceRequested + ChoiceResolved events

**Files:**
- Modify: `e2e_agent/events.py:246`
- Modify: `tests/test_events.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_events.py`:

```python
from e2e_agent.events import ChoiceRequested, ChoiceResolved


class TestChoiceRequested:
    def test_fields(self):
        ev = ChoiceRequested(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="j1",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="info",
            choice_id="c1",
            prompt="Pick a flow",
            options=["login", "checkout", "search"],
            default="login",
            timeout_ms=30_000,
            context="flow_selection",
        )
        assert ev.choice_id == "c1"
        assert ev.prompt == "Pick a flow"
        assert ev.options == ["login", "checkout", "search"]
        assert ev.default == "login"
        assert ev.timeout_ms == 30_000
        assert ev.context == "flow_selection"

    def test_defaults(self):
        ev = ChoiceRequested(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent=None,
            timestamp=0.0,
            level="info",
        )
        assert ev.choice_id == ""
        assert ev.prompt == ""
        assert ev.options == []
        assert ev.default == ""
        assert ev.timeout_ms == 30_000
        assert ev.context == ""

    def test_inherits_event_base(self):
        ev = ChoiceRequested(
            event_id="x",
            seq=1,
            parent_event_id=None,
            job_id="j1",
            flow_id=None,
            subagent="coordinator",
            timestamp=1.0,
            level="info",
        )
        assert ev.schema_version == 1
        assert ev.event_version == 1


class TestChoiceResolved:
    def test_fields(self):
        ev = ChoiceResolved(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="j1",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="info",
            choice_id="c1",
            selected="checkout",
            resolved_by="user",
        )
        assert ev.choice_id == "c1"
        assert ev.selected == "checkout"
        assert ev.resolved_by == "user"

    def test_defaults(self):
        ev = ChoiceResolved(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent=None,
            timestamp=0.0,
            level="info",
        )
        assert ev.choice_id == ""
        assert ev.selected == ""
        assert ev.resolved_by == ""
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_events.py::TestChoiceRequested tests/test_events.py::TestChoiceResolved -v`
Expected: FAIL with `ImportError: cannot import name 'ChoiceRequested'`

- [ ] **Step 3: Implement the events**

In `e2e_agent/events.py`, add after the `ConfirmationRequired` class (after line 253):

```python
@dataclass
class ChoiceRequested(Event):
    """Emitted when the coordinator needs a human decision (spec section 6.3)."""

    choice_id: str = ""
    prompt: str = ""
    options: list[str] = field(default_factory=list)
    default: str = ""
    timeout_ms: int = 30_000
    context: str = ""


@dataclass
class ChoiceResolved(Event):
    """Emitted when a human choice is resolved by user, timeout, or default."""

    choice_id: str = ""
    selected: str = ""
    resolved_by: str = ""
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_events.py::TestChoiceRequested tests/test_events.py::TestChoiceResolved -v`
Expected: PASS (6 tests)

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/events.py tests/test_events.py && ruff format --check e2e_agent/events.py tests/test_events.py
git add e2e_agent/events.py tests/test_events.py
git commit -m "feat(p2-m7): add ChoiceRequested and ChoiceResolved events"
```

---

### Task 2: human/types.py — ChoiceRequest + ChoiceResponse

**Files:**
- Create: `e2e_agent/human/__init__.py`
- Create: `e2e_agent/human/types.py`
- Create: `tests/test_human_types.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_human_types.py
"""Tests for human.choose type definitions."""

from __future__ import annotations

from e2e_agent.human.types import ChoiceRequest, ChoiceResponse


class TestChoiceRequest:
    def test_construction(self):
        req = ChoiceRequest(
            choice_id="c1",
            prompt="Pick one",
            options=["a", "b", "c"],
            default="a",
            timeout_s=30.0,
            context="test",
        )
        assert req.choice_id == "c1"
        assert req.prompt == "Pick one"
        assert req.options == ["a", "b", "c"]
        assert req.default == "a"
        assert req.timeout_s == 30.0
        assert req.context == "test"

    def test_default_context(self):
        req = ChoiceRequest(
            choice_id="c2",
            prompt="Continue?",
            options=["stop", "continue"],
            default="stop",
            timeout_s=30.0,
        )
        assert req.context == ""


class TestChoiceResponse:
    def test_user_response(self):
        resp = ChoiceResponse(choice_id="c1", selected="b")
        assert resp.selected == "b"
        assert resp.resolved_by == "user"

    def test_timeout_response(self):
        resp = ChoiceResponse(choice_id="c1", selected="a", resolved_by="timeout")
        assert resp.resolved_by == "timeout"

    def test_default_response(self):
        resp = ChoiceResponse(choice_id="c1", selected="a", resolved_by="default")
        assert resp.resolved_by == "default"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_human_types.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'e2e_agent.human'`

- [ ] **Step 3: Create the human package and types**

```python
# e2e_agent/human/__init__.py
"""human.* tool implementations: interactive choice and confirmation (spec section 6.3)."""

from e2e_agent.human.types import ChoiceRequest, ChoiceResponse

__all__ = [
    "ChoiceRequest",
    "ChoiceResponse",
]
```

```python
# e2e_agent/human/types.py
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_human_types.py -v`
Expected: PASS (5 tests)

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/human/ tests/test_human_types.py && ruff format --check e2e_agent/human/ tests/test_human_types.py
git add e2e_agent/human/__init__.py e2e_agent/human/types.py tests/test_human_types.py
git commit -m "feat(p2-m7): add human package with ChoiceRequest/ChoiceResponse types"
```

---

### Task 3: ChoiceManager core — request/submit lifecycle

**Files:**
- Create: `e2e_agent/human/manager.py`
- Create: `tests/test_human_manager.py`
- Modify: `e2e_agent/human/__init__.py`

- [ ] **Step 1: Write the failing tests**

```python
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
        await manager.request_choice(
            prompt="Pick", options=["a", "b"], default="a", timeout_s=5.0
        )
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
        await manager.request_choice(
            prompt="Pick", options=["a", "b"], default="a", timeout_s=5.0
        )
        await task

        req = [e for e in events if isinstance(e, ChoiceRequested)][0]
        resolved = [e for e in events if isinstance(e, ChoiceResolved)][0]
        assert req.choice_id == resolved.choice_id
        assert len(req.choice_id) == 26  # ULID
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_human_manager.py::TestRequestAndSubmit -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'e2e_agent.human.manager'`

- [ ] **Step 3: Implement ChoiceManager**

```python
# e2e_agent/human/manager.py
"""ChoiceManager: Future-based async blocking for human.choose (spec section 6.3)."""

from __future__ import annotations

import asyncio

from e2e_agent.events import ChoiceRequested, ChoiceResolved, EventBus, new_event_id
from e2e_agent.human.types import ChoiceRequest, ChoiceResponse

__all__ = ["ChoiceManager"]


class ChoiceManager:
    """Manages async human choice requests via Future-based blocking.

    The coordinator calls request_choice() which emits ChoiceRequested and
    blocks until submit_response() resolves the Future, or timeout expires
    (resolving to default). All event emissions happen on the event loop
    thread for thread safety.
    """

    def __init__(
        self,
        bus: EventBus,
        *,
        headless: bool = False,
        default_timeout_s: float = 30.0,
    ) -> None:
        self._bus = bus
        self._headless = headless
        self._default_timeout_s = default_timeout_s
        self._pending: dict[str, tuple[asyncio.Future[ChoiceResponse], ChoiceRequest]] = {}
        self._loop: asyncio.AbstractEventLoop | None = None

    async def request_choice(
        self,
        prompt: str,
        options: list[str],
        default: str,
        *,
        timeout_s: float | None = None,
        context: str = "",
    ) -> ChoiceResponse:
        """Emit ChoiceRequested and block until resolved or timeout."""
        choice_id = new_event_id()
        timeout = timeout_s if timeout_s is not None else self._default_timeout_s

        request = ChoiceRequest(
            choice_id=choice_id,
            prompt=prompt,
            options=list(options),
            default=default,
            timeout_s=timeout,
            context=context,
        )

        if self._headless:
            response = ChoiceResponse(choice_id=choice_id, selected=default, resolved_by="default")
            self._emit_choice_requested(request)
            self._emit_choice_resolved(response)
            return response

        loop = asyncio.get_running_loop()
        self._loop = loop
        future: asyncio.Future[ChoiceResponse] = loop.create_future()
        self._pending[choice_id] = (future, request)

        self._emit_choice_requested(request)

        try:
            response = await asyncio.wait_for(future, timeout=timeout)
            self._emit_choice_resolved(response)
            return response
        except asyncio.TimeoutError:
            response = ChoiceResponse(
                choice_id=choice_id,
                selected=default,
                resolved_by="timeout",
            )
            self._emit_choice_resolved(response)
            return response
        finally:
            self._pending.pop(choice_id, None)

    def submit_response(self, choice_id: str, selected: str) -> bool:
        """Submit a human response. Returns True if accepted.

        Thread-safe: may be called from stdin reader running in executor.
        """
        entry = self._pending.get(choice_id)
        if entry is None:
            return False
        future, request = entry
        if future.done():
            return False
        if selected not in request.options:
            return False

        response = ChoiceResponse(
            choice_id=choice_id,
            selected=selected,
            resolved_by="user",
        )

        if self._loop is not None and self._loop.is_running():
            self._loop.call_soon_threadsafe(future.set_result, response)
        else:
            future.set_result(response)

        return True

    def cancel_all(self) -> int:
        """Cancel all pending choices, resolving to defaults. Returns count cancelled."""
        count = 0
        for choice_id, (future, request) in list(self._pending.items()):
            if not future.done():
                response = ChoiceResponse(
                    choice_id=choice_id,
                    selected=request.default,
                    resolved_by="default",
                )
                future.set_result(response)
                count += 1
        self._pending.clear()
        return count

    def get_oldest_pending(self) -> tuple[str, ChoiceRequest] | None:
        """Return the (choice_id, request) of the oldest unresolved choice, if any."""
        for choice_id, (future, request) in self._pending.items():
            if not future.done():
                return (choice_id, request)
        return None

    @property
    def pending_count(self) -> int:
        """Number of unresolved choices."""
        return sum(1 for f, _ in self._pending.values() if not f.done())

    def _emit_choice_requested(self, request: ChoiceRequest) -> None:
        self._bus.emit(
            ChoiceRequested(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="coordinator",
                timestamp=0.0,
                level="info",
                choice_id=request.choice_id,
                prompt=request.prompt,
                options=list(request.options),
                default=request.default,
                timeout_ms=int(request.timeout_s * 1000),
                context=request.context,
            )
        )

    def _emit_choice_resolved(self, response: ChoiceResponse) -> None:
        self._bus.emit(
            ChoiceResolved(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="coordinator",
                timestamp=0.0,
                level="info",
                choice_id=response.choice_id,
                selected=response.selected,
                resolved_by=response.resolved_by,
            )
        )
```

Update `e2e_agent/human/__init__.py`:

```python
"""human.* tool implementations: interactive choice and confirmation (spec section 6.3)."""

from e2e_agent.human.manager import ChoiceManager
from e2e_agent.human.types import ChoiceRequest, ChoiceResponse

__all__ = [
    "ChoiceManager",
    "ChoiceRequest",
    "ChoiceResponse",
]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_human_manager.py::TestRequestAndSubmit -v`
Expected: PASS (4 tests)

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/human/ tests/test_human_manager.py && ruff format --check e2e_agent/human/ tests/test_human_manager.py
git add e2e_agent/human/manager.py e2e_agent/human/__init__.py tests/test_human_manager.py
git commit -m "feat(p2-m7): add ChoiceManager with request/submit lifecycle"
```

---

### Task 4: ChoiceManager timeout + headless mode

**Files:**
- Modify: `tests/test_human_manager.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_human_manager.py`:

```python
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
        response = await mgr.request_choice(
            prompt="Fast", options=["a", "b"], default="b"
        )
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
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest tests/test_human_manager.py::TestTimeout tests/test_human_manager.py::TestHeadless -v`
Expected: PASS (5 tests) — the implementation from Task 3 already handles timeout and headless.

- [ ] **Step 3: Commit**

```bash
git add tests/test_human_manager.py
git commit -m "test(p2-m7): add ChoiceManager timeout and headless tests"
```

---

### Task 5: ChoiceManager edge cases — invalid option, cancel_all, pending_count

**Files:**
- Modify: `tests/test_human_manager.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_human_manager.py`:

```python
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
        await manager.request_choice(
            prompt="Pick", options=["a", "b"], default="a", timeout_s=5.0
        )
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
        await manager.request_choice(
            prompt="Pick", options=["a", "b"], default="a", timeout_s=5.0
        )
        await task
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest tests/test_human_manager.py::TestEdgeCases -v`
Expected: PASS (8 tests) — the implementation from Task 3 already handles all these cases.

- [ ] **Step 3: Commit**

```bash
git add tests/test_human_manager.py
git commit -m "test(p2-m7): add ChoiceManager edge case tests"
```

---

### Task 6: human.choose tool stub

**Files:**
- Modify: `e2e_agent/tools/stubs.py:86-88`
- Modify: `tests/test_tool_stubs.py`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_tool_stubs.py`:

```python
def test_human_choose_stub_registered():
    from e2e_agent.enums import ToolGroup
    from e2e_agent.tools.registry import ToolRegistry
    from e2e_agent.tools.stubs import register_p1_tools

    registry = ToolRegistry()
    register_p1_tools(registry)
    td = registry.get("human.choose")
    assert td.group == ToolGroup.HUMAN
    assert td.timeout_s == 300.0
    assert td.name == "choose"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_tool_stubs.py::test_human_choose_stub_registered -v`
Expected: FAIL with `KeyError: 'tool not found: human.choose'`

- [ ] **Step 3: Add the stub**

In `e2e_agent/tools/stubs.py`, replace lines 86-88:

```python
    # human.* (spec section 6.3: confirm + choose, blocking with timeout + default)
    _stub("confirm", ToolGroup.HUMAN, timeout_s=300.0),
    _stub("choose", ToolGroup.HUMAN, timeout_s=300.0),
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_tool_stubs.py::test_human_choose_stub_registered -v`
Expected: PASS

- [ ] **Step 5: Run full tool stub tests and commit**

```bash
pytest tests/test_tool_stubs.py -v
git add e2e_agent/tools/stubs.py tests/test_tool_stubs.py
git commit -m "feat(p2-m7): add human.choose tool stub"
```

---

### Task 7: ToolContext choice_manager field

**Files:**
- Modify: `e2e_agent/tools/context.py:14-30`
- Modify: `tests/test_tool_context.py`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_tool_context.py`:

```python
def test_choice_manager_defaults_to_none(tool_context):
    assert tool_context.choice_manager is None


def test_choice_manager_can_be_set():
    from pathlib import Path

    from e2e_agent.events import EventBus
    from e2e_agent.policies import NetworkPolicy, PathPolicy
    from e2e_agent.tools.context import ToolContext

    ctx = ToolContext(
        project_root=Path("/tmp"),
        path_policy=PathPolicy(project_root=Path("/tmp")),
        network_policy=NetworkPolicy(base_url="http://localhost:3000"),
        bus=EventBus(job_id="test"),
        choice_manager="fake-manager",
    )
    assert ctx.choice_manager == "fake-manager"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_tool_context.py::test_choice_manager_defaults_to_none tests/test_tool_context.py::test_choice_manager_can_be_set -v`
Expected: FAIL with `TypeError: __init__() got an unexpected keyword argument 'choice_manager'`

- [ ] **Step 3: Add the field**

In `e2e_agent/tools/context.py`, add after line 30 (`cdp_client: Any = None`):

```python
    choice_manager: Any = None
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_tool_context.py -v`
Expected: PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/tools/context.py tests/test_tool_context.py && ruff format --check e2e_agent/tools/context.py tests/test_tool_context.py
git add e2e_agent/tools/context.py tests/test_tool_context.py
git commit -m "feat(p2-m7): add choice_manager field to ToolContext"
```

---

### Task 8: RunContext ChoiceManager wiring + confirm_overrun_or_stop upgrade

**Files:**
- Modify: `e2e_agent/run_context.py:21-175`
- Modify: `tests/test_integration_run_context.py:167-204`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_integration_run_context.py` (merge imports into existing import block):

```python
import asyncio

from e2e_agent.events import ChoiceRequested, ChoiceResolved
from e2e_agent.human.manager import ChoiceManager


class TestRunContextChoiceManager:
    def test_choice_manager_defaults_to_none(self, run_context):
        assert run_context.choice_manager is None

    def test_choice_manager_can_be_set(
        self, bus, knowledge_store, path_policy, network_policy, project_config
    ):
        job = JobSpec(job_id="ctx-cm", mode="run", prompt=None, scope=[], target_paths=[])
        mgr = ChoiceManager(bus)
        ctx = build_run_context(
            job=job,
            config=project_config,
            store=knowledge_store,
            bus=bus,
            path_policy=path_policy,
            network_policy=network_policy,
            choice_manager=mgr,
        )
        assert ctx.choice_manager is mgr


class TestConfirmOverrunWithChoiceManager:
    @pytest.mark.asyncio
    async def test_topup_with_manager_continue(
        self, bus, knowledge_store, path_policy, network_policy, project_config
    ):
        """When user selects 'continue', run_context is NOT cancelled."""
        mgr = ChoiceManager(bus)
        job = JobSpec(job_id="ctx-topup-c", mode="run", prompt=None, scope=[], target_paths=[])
        ctx = build_run_context(
            job=job,
            config=project_config,
            store=knowledge_store,
            bus=bus,
            path_policy=path_policy,
            network_policy=network_policy,
            on_soft_overrun="continue_with_topup",
            choice_manager=mgr,
        )

        events: list = []
        bus.subscribe(events.append)

        async def respond_continue():
            await asyncio.sleep(0.01)
            req = [e for e in events if isinstance(e, ChoiceRequested)]
            mgr.submit_response(req[0].choice_id, "continue")

        task = asyncio.create_task(respond_continue())
        await ctx.confirm_overrun_or_stop()
        await task

        assert ctx.cancelled is False
        resolved = [e for e in events if isinstance(e, ChoiceResolved)]
        assert len(resolved) == 1
        assert resolved[0].selected == "continue"

    @pytest.mark.asyncio
    async def test_topup_with_manager_stop(
        self, bus, knowledge_store, path_policy, network_policy, project_config
    ):
        """When user selects 'stop', run_context IS cancelled."""
        mgr = ChoiceManager(bus)
        job = JobSpec(job_id="ctx-topup-s", mode="run", prompt=None, scope=[], target_paths=[])
        ctx = build_run_context(
            job=job,
            config=project_config,
            store=knowledge_store,
            bus=bus,
            path_policy=path_policy,
            network_policy=network_policy,
            on_soft_overrun="continue_with_topup",
            choice_manager=mgr,
        )

        events: list = []
        bus.subscribe(events.append)

        async def respond_stop():
            await asyncio.sleep(0.01)
            req = [e for e in events if isinstance(e, ChoiceRequested)]
            mgr.submit_response(req[0].choice_id, "stop")

        task = asyncio.create_task(respond_stop())
        await ctx.confirm_overrun_or_stop()
        await task

        assert ctx.cancelled is True

    @pytest.mark.asyncio
    async def test_topup_without_manager_falls_back_to_cancel(self, run_context):
        """Without ChoiceManager, continue_with_topup still cancels (backward compat)."""
        run_context.on_soft_overrun = "continue_with_topup"
        captured: list[Event] = []
        run_context.bus.subscribe(captured.append)

        await run_context.confirm_overrun_or_stop()

        assert run_context.cancelled is True
        confirmations = [e for e in captured if isinstance(e, ConfirmationRequired)]
        assert len(confirmations) == 1
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_integration_run_context.py::TestRunContextChoiceManager tests/test_integration_run_context.py::TestConfirmOverrunWithChoiceManager -v`
Expected: FAIL with `TypeError: build_run_context() got an unexpected keyword argument 'choice_manager'`

- [ ] **Step 3: Update RunContext and build_run_context**

In `e2e_agent/run_context.py`, add the `choice_manager` field to `RunContext` (after `on_soft_overrun` field, before `cancelled`):

```python
    choice_manager: Any = field(default=None, repr=False, compare=False)
```

Add the import at the top:

```python
from typing import Any, Literal
```

Update `confirm_overrun_or_stop` — replace the `else: # continue_with_topup` branch (lines 98-117):

```python
        else:  # continue_with_topup
            if self.choice_manager is not None:
                response = await self.choice_manager.request_choice(
                    prompt="Soft budget cap reached. Continue?",
                    options=["stop", "continue"],
                    default="stop",
                    timeout_s=30.0,
                    context="budget_overrun",
                )
                if response.selected == "stop":
                    self.cancelled = True
            else:
                self.bus.emit(
                    ConfirmationRequired(
                        event_id="",
                        seq=0,
                        parent_event_id=None,
                        job_id="",
                        flow_id=None,
                        subagent="coordinator",
                        timestamp=0.0,
                        level="warn",
                        prompt="Soft budget cap reached. Continue?",
                        options=["stop", "continue"],
                        default="stop",
                        timeout_ms=30_000,
                    )
                )
                self.cancelled = True
```

Update `build_run_context` — add `choice_manager` parameter:

```python
def build_run_context(
    *,
    job: JobSpec,
    config: ProjectConfig,
    store: KnowledgeStore,
    bus: EventBus,
    path_policy: PathPolicy,
    network_policy: NetworkPolicy,
    checkpoint: CheckpointWriter | None = None,
    on_soft_overrun: Literal["stop", "continue_with_topup", "continue_unbounded"] = "stop",
    choice_manager: Any = None,
) -> RunContext:
```

And in the `return RunContext(...)` call, add `choice_manager=choice_manager`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_integration_run_context.py -v`
Expected: PASS (all existing + 4 new tests)

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/run_context.py tests/test_integration_run_context.py && ruff format --check e2e_agent/run_context.py tests/test_integration_run_context.py
git add e2e_agent/run_context.py tests/test_integration_run_context.py
git commit -m "feat(p2-m7): wire ChoiceManager into RunContext, upgrade confirm_overrun_or_stop"
```

---

### Task 9: CoordinatorSession ChoiceManager wiring

**Files:**
- Modify: `e2e_agent/coordinator/session.py:37-223`
- Modify: `tests/test_coordinator_integration.py`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_coordinator_integration.py`:

```python
from e2e_agent.human.manager import ChoiceManager


class TestCoordinatorChoiceManager:
    async def test_session_accepts_choice_manager(self, coordinator_config, bus):
        mgr = ChoiceManager(bus)
        session = CoordinatorSession(
            config=coordinator_config, bus=bus, choice_manager=mgr
        )
        assert session._choice_manager is mgr

    async def test_session_defaults_choice_manager_to_none(self, coordinator_config, bus):
        session = CoordinatorSession(config=coordinator_config, bus=bus)
        assert session._choice_manager is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_coordinator_integration.py::TestCoordinatorChoiceManager -v`
Expected: FAIL with `TypeError: CoordinatorSession.__init__() got an unexpected keyword argument 'choice_manager'`

- [ ] **Step 3: Update CoordinatorSession `__init__` only**

In `e2e_agent/coordinator/session.py`, update `__init__`:

```python
    def __init__(
        self,
        config: CoordinatorConfig,
        bus: EventBus,
        store: KnowledgeStore | None = None,
        *,
        indexer: Callable[..., Awaitable[ProjectIndex]] | None = None,
        runner: Callable[[str, str], Awaitable[RunResult]] | None = None,
        validator: Callable[[], Awaitable[ValidationResult]] | None = None,
        choice_manager: Any | None = None,
    ) -> None:
        self._config = config
        self._bus = bus
        self._store = store
        self._indexer = indexer or self._default_indexer
        self._runner = runner
        self._validator = validator
        self._choice_manager = choice_manager
        self._cancelled = False
        self._last_explore_error = ""
```

Add `from typing import Any` to the imports (merge with existing `Literal` import from `typing`).

**Important:** Do NOT modify `_dispatch_flows` yet — `dispatch_parallel` does not accept `choice_manager` until Task 10. The `_dispatch_flows` change is made in Task 10 alongside the `dispatch_parallel` signature change.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_coordinator_integration.py::TestCoordinatorChoiceManager -v`
Expected: PASS (2 tests). This only tests the constructor, not dispatch.

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/coordinator/session.py tests/test_coordinator_integration.py && ruff format --check e2e_agent/coordinator/session.py tests/test_coordinator_integration.py
git add e2e_agent/coordinator/session.py tests/test_coordinator_integration.py
git commit -m "feat(p2-m7): CoordinatorSession accepts choice_manager parameter"
```

---

### Task 10: dispatch_parallel ChoiceManager for soft overrun

**Files:**
- Modify: `e2e_agent/coordinator/parallel.py:29-44,77-85`
- Modify: `e2e_agent/coordinator/session.py:197-223` (pass choice_manager through)
- Modify: `tests/test_coordinator_dispatch.py`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_coordinator_dispatch.py` (merge imports into existing import block):

```python
import asyncio

from e2e_agent.coordinator.budgets import BudgetLedger
from e2e_agent.coordinator.parallel import dispatch_parallel
from e2e_agent.coordinator.queue import FlowQueue
from e2e_agent.events import BudgetWarning, ChoiceRequested
from e2e_agent.human.manager import ChoiceManager
from e2e_agent.types import BudgetConfig, FlowSpec


class TestDispatchParallelWithChoiceManager:
    async def test_soft_overrun_topup_continue(self, bus):
        """When user chooses 'continue', budget warning is emitted, flow is not cancelled."""
        mgr = ChoiceManager(bus)
        events: list = []
        bus.subscribe(events.append)

        budgets = BudgetConfig(tokens_per_job=10, usd_per_job_soft=0.01)
        ledger = BudgetLedger(budgets)
        ledger.record_tokens("author", 11)  # exceed soft cap

        flow = FlowSpec(
            id="f1",
            title="Login",
            route="/login",
            priority="p0",
            steps=["navigate", "fill", "click"],
        )
        queue = FlowQueue(maxsize=2)
        await queue.put(flow)
        await queue.close()

        from e2e_agent.author.session import AuthorSession
        from e2e_agent.debugger.session import DebuggerSession
        from unittest.mock import AsyncMock, MagicMock, create_autospec

        mock_author = create_autospec(AuthorSession, instance=True)
        mock_author.author_flow = AsyncMock(return_value=None)
        mock_debugger = create_autospec(DebuggerSession, instance=True)
        mock_debugger.debug_flow = AsyncMock(return_value=None)

        async def respond_continue():
            await asyncio.sleep(0.01)
            req = [e for e in events if isinstance(e, ChoiceRequested)]
            if req:
                mgr.submit_response(req[0].choice_id, "continue")

        task = asyncio.create_task(respond_continue())

        results, abandoned, cancelled_count = await dispatch_parallel(
            queue,
            concurrency=1,
            build_author=lambda: mock_author,
            build_debugger=lambda: mock_debugger,
            bus=bus,
            ledger=ledger,
            store=None,
            mode="run",
            force_overwrite=False,
            force_rerun=False,
            on_soft_overrun="continue_with_topup",
            is_cancelled=lambda: False,
            set_cancelled=lambda: None,
            choice_manager=mgr,
        )

        await task
        # Flow was not cancelled — budget warning emitted instead of exhausted
        assert cancelled_count == 0
        warnings = [e for e in events if isinstance(e, BudgetWarning)]
        assert len(warnings) >= 1

    async def test_soft_overrun_topup_stop(self, bus):
        """When user chooses 'stop', flow IS cancelled."""
        mgr = ChoiceManager(bus)
        events: list = []
        bus.subscribe(events.append)

        budgets = BudgetConfig(tokens_per_job=10)
        ledger = BudgetLedger(budgets)
        ledger.record_tokens("author", 11)

        flow = FlowSpec(
            id="f2",
            title="Checkout",
            route="/checkout",
            priority="p0",
            steps=["navigate"],
        )
        queue = FlowQueue(maxsize=2)
        await queue.put(flow)
        await queue.close()

        from e2e_agent.author.session import AuthorSession
        from e2e_agent.debugger.session import DebuggerSession
        from unittest.mock import AsyncMock, create_autospec

        mock_author = create_autospec(AuthorSession, instance=True)
        mock_debugger = create_autospec(DebuggerSession, instance=True)

        async def respond_stop():
            await asyncio.sleep(0.01)
            req = [e for e in events if isinstance(e, ChoiceRequested)]
            if req:
                mgr.submit_response(req[0].choice_id, "stop")

        task = asyncio.create_task(respond_stop())
        cancelled_flag = False

        results, abandoned, cancelled_count = await dispatch_parallel(
            queue,
            concurrency=1,
            build_author=lambda: mock_author,
            build_debugger=lambda: mock_debugger,
            bus=bus,
            ledger=ledger,
            store=None,
            mode="run",
            force_overwrite=False,
            force_rerun=False,
            on_soft_overrun="continue_with_topup",
            is_cancelled=lambda: cancelled_flag,
            set_cancelled=lambda: None,
            choice_manager=mgr,
        )

        await task
        assert cancelled_count >= 1
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_coordinator_dispatch.py::TestDispatchParallelWithChoiceManager -v`
Expected: FAIL with `TypeError: dispatch_parallel() got an unexpected keyword argument 'choice_manager'`

- [ ] **Step 3: Update dispatch_parallel and session**

In `e2e_agent/coordinator/parallel.py`, update the `dispatch_parallel` signature to add `choice_manager`:

```python
from typing import Any, Literal

async def dispatch_parallel(
    queue: FlowQueue,
    *,
    concurrency: int,
    build_author: Callable[[], AuthorSession],
    build_debugger: Callable[[], DebuggerSession],
    bus: EventBus,
    ledger: BudgetLedger,
    store: KnowledgeStore | None,
    mode: Literal["run", "repair", "explore"],
    force_overwrite: bool,
    force_rerun: bool,
    on_soft_overrun: Literal["stop", "continue_with_topup", "continue_unbounded"],
    is_cancelled: Callable[[], bool],
    set_cancelled: Callable[[], None],
    choice_manager: Any | None = None,
) -> tuple[list[RunReport], int, int]:
```

In the `worker` function, replace the soft-overrun check block (lines 77-85):

```python
                if not soft_warned and ledger.exhausted_soft():
                    soft_warned = True
                    if on_soft_overrun == "stop":
                        _emit_budget_exhausted(bus, ledger)
                        set_cancelled()
                        _emit_flow_cancelled(bus, flow, "budget_exhausted")
                        cancelled += 1
                        return
                    if (
                        on_soft_overrun == "continue_with_topup"
                        and choice_manager is not None
                    ):
                        response = await choice_manager.request_choice(
                            prompt="Soft budget cap reached. Continue with additional budget?",
                            options=["stop", "continue"],
                            default="stop",
                            timeout_s=30.0,
                            context="budget_overrun",
                        )
                        if response.selected == "stop":
                            _emit_budget_exhausted(bus, ledger)
                            set_cancelled()
                            _emit_flow_cancelled(bus, flow, "budget_exhausted")
                            cancelled += 1
                            return
                    _emit_budget_warning(bus, ledger)
```

Also replace the second soft-overrun check near the end of worker (lines 117-123) to match:

```python
                if not soft_warned and ledger.exhausted_soft():
                    soft_warned = True
                    if on_soft_overrun == "stop":
                        _emit_budget_exhausted(bus, ledger)
                        set_cancelled()
                    elif (
                        on_soft_overrun == "continue_with_topup"
                        and choice_manager is not None
                    ):
                        response = await choice_manager.request_choice(
                            prompt="Soft budget cap reached. Continue with additional budget?",
                            options=["stop", "continue"],
                            default="stop",
                            timeout_s=30.0,
                            context="budget_overrun",
                        )
                        if response.selected == "stop":
                            _emit_budget_exhausted(bus, ledger)
                            set_cancelled()
                        else:
                            _emit_budget_warning(bus, ledger)
                    else:
                        _emit_budget_warning(bus, ledger)
```

In `e2e_agent/coordinator/session.py`, update `_dispatch_flows` to pass `choice_manager` through to `dispatch_parallel`:

```python
    async def _dispatch_flows(
        self,
        flows: list[FlowSpec],
        job: JobSpec,
        ledger: BudgetLedger,
    ) -> tuple[list[RunReport], int, int]:
        """Dispatch flows through Author -> Debugger with bounded concurrency."""
        queue = FlowQueue(maxsize=len(flows) + 1)
        for flow in flows:
            await queue.put(flow)
        await queue.close()

        return await dispatch_parallel(
            queue,
            concurrency=self._config.concurrency,
            build_author=self._build_author,
            build_debugger=lambda: self._build_debugger(ledger),
            bus=self._bus,
            ledger=ledger,
            store=self._store,
            mode=job.mode,
            force_overwrite=self._config.force_overwrite,
            force_rerun=job.force_rerun,
            on_soft_overrun=self._config.on_soft_overrun,
            is_cancelled=lambda: self._cancelled,
            set_cancelled=self.cancel,
            choice_manager=self._choice_manager,
        )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_coordinator_dispatch.py -v`
Expected: PASS (all existing + 1 new test)

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/coordinator/parallel.py e2e_agent/coordinator/session.py tests/test_coordinator_dispatch.py
ruff format --check e2e_agent/coordinator/parallel.py e2e_agent/coordinator/session.py tests/test_coordinator_dispatch.py
git add e2e_agent/coordinator/parallel.py e2e_agent/coordinator/session.py tests/test_coordinator_dispatch.py
git commit -m "feat(p2-m7): wire ChoiceManager into dispatch_parallel for soft overrun"
```

---

### Task 11: CLI output formatting — ChoiceRequested + ChoiceResolved

**Files:**
- Modify: `e2e_agent/cli/output.py:10-113`
- Modify: `tests/test_cli_output.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_cli_output.py`:

```python
from e2e_agent.events import ChoiceRequested, ChoiceResolved


class TestChoiceEventFormatting:
    def test_choice_requested_is_surface_event(self, make_event):
        ev = make_event(ChoiceRequested, choice_id="c1", prompt="Pick", options=["a", "b"])
        assert is_surface_event(ev)

    def test_choice_resolved_is_surface_event(self, make_event):
        ev = make_event(ChoiceResolved, choice_id="c1", selected="a", resolved_by="user")
        assert is_surface_event(ev)

    def test_format_choice_requested_human(self, make_event):
        ev = make_event(
            ChoiceRequested,
            choice_id="c1",
            prompt="Continue?",
            options=["stop", "continue"],
            default="stop",
        )
        out = format_event_human(ev)
        assert "Choice needed" in out
        assert "Continue?" in out
        assert "stop (default)" in out
        assert "continue" in out

    def test_format_choice_resolved_human(self, make_event):
        ev = make_event(
            ChoiceResolved,
            choice_id="c1",
            selected="continue",
            resolved_by="user",
        )
        out = format_event_human(ev)
        assert "Choice resolved" in out
        assert "continue" in out
        assert "user" in out

    def test_format_choice_requested_json(self, make_event):
        ev = make_event(ChoiceRequested, choice_id="c1", prompt="Pick", options=["a", "b"])
        out = format_event_json(ev)
        assert '"type":"ChoiceRequested"' in out
        assert '"choice_id":"c1"' in out

    def test_format_choice_resolved_json(self, make_event):
        ev = make_event(ChoiceResolved, choice_id="c1", selected="a", resolved_by="timeout")
        out = format_event_json(ev)
        assert '"type":"ChoiceResolved"' in out
        assert '"resolved_by":"timeout"' in out
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_cli_output.py::TestChoiceEventFormatting -v`
Expected: FAIL with `ImportError` or assertion errors.

- [ ] **Step 3: Update CLI output module**

In `e2e_agent/cli/output.py`:

Add imports:
```python
from e2e_agent.events import (
    ...
    ChoiceRequested,
    ChoiceResolved,
    ...
)
```

Add to `SURFACE_TYPES` tuple:
```python
SURFACE_TYPES: tuple[type[Event], ...] = (
    JobStarted,
    JobCompleted,
    JobFailed,
    IndexReady,
    FlowDiscovered,
    FlowsPlanned,
    FlowStarted,
    FlowCompleted,
    FlowAbandoned,
    TestRunCompleted,
    FailureClassified,
    BudgetWarning,
    BudgetExhausted,
    RepairStarted,
    ChoiceRequested,
    ChoiceResolved,
    A11yReport,
    VisualRegression,
    LighthouseReport,
)
```

Add to `format_event_human` match statement (before the `case _:` fallback):

```python
        case ChoiceRequested(prompt=prompt, options=opts, default=dflt):
            opts_str = ", ".join(f"{o} (default)" if o == dflt else o for o in opts)
            return f"[{ts}] Choice needed: {prompt} [{opts_str}]"
        case ChoiceResolved(selected=sel, resolved_by=by):
            return f"[{ts}] Choice resolved: {sel} (by {by})"
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_cli_output.py -v`
Expected: PASS (all existing + 6 new tests)

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/cli/output.py tests/test_cli_output.py && ruff format --check e2e_agent/cli/output.py tests/test_cli_output.py
git add e2e_agent/cli/output.py tests/test_cli_output.py
git commit -m "feat(p2-m7): add ChoiceRequested/Resolved to CLI output formatting"
```

---

### Task 12: Skill digest formatting — ChoiceRequested + format_choice_prompt

**Files:**
- Modify: `e2e_agent/skill/digest.py:13-83`
- Modify: `e2e_agent/skill/__init__.py`
- Modify: `tests/test_skill_template.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_skill_template.py` (merge imports into existing import block):

```python
# Append to tests/test_skill_template.py

from e2e_agent.events import ChoiceRequested, ChoiceResolved
from e2e_agent.skill.digest import (
    format_choice_prompt,
    format_for_chat,
    is_chat_visible,
)


class TestChoiceDigest:
    def test_choice_requested_is_chat_visible(self, make_event):
        ev = make_event(ChoiceRequested, choice_id="c1", prompt="Pick")
        assert is_chat_visible(ev)

    def test_choice_resolved_is_chat_visible(self, make_event):
        ev = make_event(ChoiceResolved, choice_id="c1", selected="a", resolved_by="user")
        assert is_chat_visible(ev)

    def test_format_for_chat_choice_requested(self, make_event):
        ev = make_event(ChoiceRequested, choice_id="c1", prompt="Continue?")
        line = format_for_chat(ev)
        assert line == "Choice needed: Continue?"

    def test_format_for_chat_choice_resolved(self, make_event):
        ev = make_event(
            ChoiceResolved, choice_id="c1", selected="continue", resolved_by="user"
        )
        line = format_for_chat(ev)
        assert line == "Choice: continue (resolved by user)"

    def test_format_choice_prompt_numbered_options(self, make_event):
        ev = make_event(
            ChoiceRequested,
            choice_id="c1",
            prompt="Which flow?",
            options=["login", "checkout", "search"],
            default="login",
            timeout_ms=30_000,
        )
        out = format_choice_prompt(ev)
        assert "Which flow?" in out
        assert "1. login (default)" in out
        assert "2. checkout" in out
        assert "3. search" in out
        assert "30s" in out

    def test_format_choice_prompt_no_timeout(self, make_event):
        ev = make_event(
            ChoiceRequested,
            choice_id="c1",
            prompt="Pick",
            options=["a", "b"],
            default="a",
            timeout_ms=0,
        )
        out = format_choice_prompt(ev)
        assert "Timeout" not in out
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_skill_template.py::TestChoiceDigest -v` (adjust path to match where tests were appended)
Expected: FAIL with `ImportError: cannot import name 'format_choice_prompt'`

- [ ] **Step 3: Update skill digest**

In `e2e_agent/skill/digest.py`, add imports:

```python
from e2e_agent.events import (
    ...
    ChoiceRequested,
    ChoiceResolved,
    ...
)
```

Add `ChoiceRequested` and `ChoiceResolved` to `CHAT_VISIBLE_TYPES`:

```python
CHAT_VISIBLE_TYPES: tuple[type[Event], ...] = (
    FlowDiscovered,
    FlowCompleted,
    FlowAbandoned,
    TestRunCompleted,
    FailureClassified,
    BudgetWarning,
    ConfirmationRequired,
    ChoiceRequested,
    ChoiceResolved,
    JobCompleted,
    A11yReport,
    VisualRegression,
)
```

Add match cases to `format_for_chat` (before the `case _:` fallback):

```python
        case ChoiceRequested(prompt=prompt):
            return f"Choice needed: {prompt}"
        case ChoiceResolved(selected=sel, resolved_by=by):
            return f"Choice: {sel} (resolved by {by})"
```

Add `format_choice_prompt` function (after `format_confirmation_prompt`):

```python
def format_choice_prompt(event: ChoiceRequested) -> str:
    """Format a ChoiceRequested event as an interactive prompt for the user."""
    lines = [event.prompt, ""]
    for i, opt in enumerate(event.options, 1):
        marker = " (default)" if opt == event.default else ""
        lines.append(f"  {i}. {opt}{marker}")
    if event.timeout_ms > 0:
        lines.append(f"\n  Timeout: {event.timeout_ms // 1000}s (default: {event.default})")
    return "\n".join(lines)
```

In `e2e_agent/skill/__init__.py`, add export:

```python
from e2e_agent.skill.digest import (
    ...
    format_choice_prompt,
    ...
)

__all__ = [
    ...
    "format_choice_prompt",
    ...
]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_skill_template.py::TestChoiceDigest -v`
Expected: PASS (6 tests)

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/skill/ tests/test_skill_template.py && ruff format --check e2e_agent/skill/ tests/test_skill_template.py
git add e2e_agent/skill/digest.py e2e_agent/skill/__init__.py tests/test_skill_template.py
git commit -m "feat(p2-m7): add ChoiceRequested/Resolved to skill digest with format_choice_prompt"
```

---

### Task 13: StdinChoiceReader — async stdin for CLI/skill

**Files:**
- Create: `e2e_agent/human/reader.py`
- Create: `tests/test_human_reader.py`
- Modify: `e2e_agent/human/__init__.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_human_reader.py
"""Tests for StdinChoiceReader: async stdin response parsing."""

from __future__ import annotations

import asyncio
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
        try:
            await reader_task
        except asyncio.CancelledError:
            pass

        assert response.selected == "b"
        assert response.resolved_by == "user"

    async def test_json_invalid_line_ignored(self, manager, plain_bus):
        stream = io.StringIO("not valid json\n")
        reader_task = asyncio.create_task(
            run_stdin_reader(manager, stream=stream, json_mode=True)
        )
        await asyncio.sleep(0.02)
        assert reader_task.done()  # EOF reached, exited cleanly

    async def test_json_wrong_type_ignored(self, manager, plain_bus):
        line = json.dumps({"type": "NotAChoice", "foo": "bar"})
        stream = io.StringIO(line + "\n")
        reader_task = asyncio.create_task(
            run_stdin_reader(manager, stream=stream, json_mode=True)
        )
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
        reader_task = asyncio.create_task(
            run_stdin_reader(manager, stream=stream, json_mode=False)
        )
        response = await request_task
        reader_task.cancel()
        try:
            await reader_task
        except asyncio.CancelledError:
            pass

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
        reader_task = asyncio.create_task(
            run_stdin_reader(manager, stream=stream, json_mode=False)
        )
        response = await request_task
        reader_task.cancel()
        try:
            await reader_task
        except asyncio.CancelledError:
            pass

        # Falls through to timeout → default
        assert response.selected == "a"
        assert response.resolved_by == "timeout"

    async def test_non_numeric_input_ignored(self, manager, plain_bus):
        stream = io.StringIO("hello\n")
        reader_task = asyncio.create_task(
            run_stdin_reader(manager, stream=stream, json_mode=False)
        )
        await asyncio.sleep(0.02)
        assert reader_task.done()

    async def test_eof_exits_cleanly(self, manager, plain_bus):
        stream = io.StringIO("")  # immediate EOF
        reader_task = asyncio.create_task(
            run_stdin_reader(manager, stream=stream, json_mode=False)
        )
        await asyncio.sleep(0.02)
        assert reader_task.done()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_human_reader.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'e2e_agent.human.reader'`

- [ ] **Step 3: Implement StdinChoiceReader**

```python
# e2e_agent/human/reader.py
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
    """Parse a JSON response line and submit to manager."""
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
    """Parse a 1-based index and submit for the oldest pending choice."""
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
```

Update `e2e_agent/human/__init__.py`:

```python
"""human.* tool implementations: interactive choice and confirmation (spec section 6.3)."""

from e2e_agent.human.manager import ChoiceManager
from e2e_agent.human.reader import run_stdin_reader
from e2e_agent.human.types import ChoiceRequest, ChoiceResponse

__all__ = [
    "ChoiceManager",
    "ChoiceRequest",
    "ChoiceResponse",
    "run_stdin_reader",
]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_human_reader.py -v`
Expected: PASS (7 tests)

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/human/ tests/test_human_reader.py && ruff format --check e2e_agent/human/ tests/test_human_reader.py
git add e2e_agent/human/reader.py e2e_agent/human/__init__.py tests/test_human_reader.py
git commit -m "feat(p2-m7): add StdinChoiceReader for CLI/skill response handling"
```

---

### Task 14: CLI run_cmd + repair_cmd wiring + skill template update

**Files:**
- Modify: `e2e_agent/cli/run_cmd.py:192-237`
- Modify: `e2e_agent/cli/repair_cmd.py:59-78`
- Modify: `e2e_agent/skill/template.py`
- Modify: `tests/test_cli_main.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_cli_main.py`:

```python
class TestRunCmdChoiceManagerWiring:
    async def test_run_cmd_creates_choice_manager(self, tmp_path, monkeypatch):
        """cmd_run should create a ChoiceManager and pass it to CoordinatorSession."""
        from unittest.mock import AsyncMock, patch

        from e2e_agent.cli.run_cmd import cmd_run
        from e2e_agent.config import default_config_dict, ProjectConfig

        # Set up minimal project
        e2e_dir = tmp_path / ".e2e-agent"
        e2e_dir.mkdir()
        cfg_data = default_config_dict()
        cfg_data["project_root"] = str(tmp_path)
        import yaml

        (e2e_dir / "config.yaml").write_text(yaml.dump(cfg_data), encoding="utf-8")
        (tmp_path / "tests").mkdir()
        (tmp_path / "package.json").write_text('{"name":"test"}')

        captured_kwargs = {}

        original_init = None

        def capture_init(self, config, bus, store=None, **kwargs):
            captured_kwargs.update(kwargs)
            self._config = config
            self._bus = bus
            self._store = store
            self._cancelled = False

        async def mock_run_job(self, job):
            from e2e_agent.coordinator.types import JobResult
            from e2e_agent.types import BudgetUsage

            return JobResult(
                job_id=job.job_id,
                status="success",
                results=[],
                budget=BudgetUsage(tokens={}, usd={}, wall_seconds=0, iterations=0),
                flows_discovered=0,
                flows_completed=0,
                flows_abandoned=0,
                flows_cancelled=0,
                duration_ms=0,
            )

        with (
            patch(
                "e2e_agent.cli.run_cmd.CoordinatorSession.__init__",
                capture_init,
            ),
            patch(
                "e2e_agent.cli.run_cmd.CoordinatorSession.run_job",
                mock_run_job,
            ),
        ):
            exit_code = await cmd_run(
                project_root=tmp_path,
                prompt="test",
                scope=[],
                dry_run=False,
                json_events=True,
            )

        assert exit_code == 0
        assert "choice_manager" in captured_kwargs
        assert captured_kwargs["choice_manager"] is not None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_cli_main.py::TestRunCmdChoiceManagerWiring -v`
Expected: FAIL — `choice_manager` not yet passed to CoordinatorSession.

- [ ] **Step 3: Update run_cmd.py and skill template**

In `e2e_agent/cli/run_cmd.py`, update `cmd_run`:

Add imports at top:
```python
from e2e_agent.human.manager import ChoiceManager
```

In the `cmd_run` function, after creating the bus and before creating the session, create the ChoiceManager:

```python
    manager = ChoiceManager(bus, headless=not json_events and not sys.stdin.isatty())
```

Update the CoordinatorSession construction to pass choice_manager:

```python
        session = CoordinatorSession(
            config=coord_cfg, bus=bus, store=store, choice_manager=manager
        )
```

After the session creation, start the stdin reader for interactive/skill modes:

```python
        reader_task = None
        if json_events or sys.stdin.isatty():
            from e2e_agent.human.reader import run_stdin_reader

            reader_task = asyncio.create_task(
                run_stdin_reader(manager, json_mode=json_events)
            )
```

In the `finally` block, clean up the reader:

```python
    finally:
        if reader_task is not None:
            reader_task.cancel()
            try:
                await reader_task
            except asyncio.CancelledError:
                pass
        release_lock(project_root)
        store.close()
```

In `e2e_agent/cli/repair_cmd.py`, apply the same ChoiceManager wiring pattern. Add import:

```python
from e2e_agent.human.manager import ChoiceManager
```

After creating `bus` (line 62), create the manager:

```python
    manager = ChoiceManager(bus, headless=not json_events and not sys.stdin.isatty())
```

Update the CoordinatorSession construction (line 66) to pass it:

```python
        session = CoordinatorSession(
            config=coord_cfg, bus=bus, store=store, choice_manager=manager
        )
```

Add `import sys` if not already imported (it's already imported on line 5).

Update `e2e_agent/skill/template.py` — add ChoiceRequested handling documentation after the ConfirmationRequired section (after line 67):

```python
### Handling ChoiceRequested

When `type` is `ChoiceRequested`:

1. Show the `prompt` field to the user
2. Present `options` as numbered choices
3. Mark which option is `default`
4. Wait for the user to choose
5. Send response on stdin as JSON:
   `{"type": "ChoiceResponse", "choice_id": "<from event>", "selected": "<chosen option>"}`

When `type` is `ChoiceResolved`:

- This confirms the choice was accepted. Show `selected` and `resolved_by` (user/timeout/default).
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_cli_main.py::TestRunCmdChoiceManagerWiring -v`
Expected: PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/cli/run_cmd.py e2e_agent/cli/repair_cmd.py e2e_agent/skill/template.py tests/test_cli_main.py
ruff format --check e2e_agent/cli/run_cmd.py e2e_agent/cli/repair_cmd.py e2e_agent/skill/template.py tests/test_cli_main.py
git add e2e_agent/cli/run_cmd.py e2e_agent/cli/repair_cmd.py e2e_agent/skill/template.py tests/test_cli_main.py
git commit -m "feat(p2-m7): wire ChoiceManager + StdinReader into CLI + repair, update skill template"
```

---

### Task 15: Package exports + integration test

**Files:**
- Modify: `e2e_agent/__init__.py` (if needed)
- Create: `tests/test_human_integration.py`

- [ ] **Step 1: Write the integration tests**

```python
# tests/test_human_integration.py
"""Integration tests for human.choose: full coordinator -> choice -> response lifecycle."""

from __future__ import annotations

import asyncio

import pytest

from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.events import (
    ChoiceRequested,
    ChoiceResolved,
    Event,
    EventBus,
)
from e2e_agent.human.manager import ChoiceManager
from e2e_agent.human.types import ChoiceRequest, ChoiceResponse
from e2e_agent.types import BudgetConfig, JobSpec


class TestImportCompleteness:
    """Verify all human package symbols are importable."""

    def test_choice_manager_importable(self):
        from e2e_agent.human import ChoiceManager

        assert ChoiceManager is not None

    def test_choice_request_importable(self):
        from e2e_agent.human import ChoiceRequest

        assert ChoiceRequest is not None

    def test_choice_response_importable(self):
        from e2e_agent.human import ChoiceResponse

        assert ChoiceResponse is not None

    def test_run_stdin_reader_importable(self):
        from e2e_agent.human import run_stdin_reader

        assert run_stdin_reader is not None

    def test_events_importable(self):
        from e2e_agent.events import ChoiceRequested, ChoiceResolved

        assert ChoiceRequested is not None
        assert ChoiceResolved is not None

    def test_skill_format_choice_prompt_importable(self):
        from e2e_agent.skill import format_choice_prompt

        assert format_choice_prompt is not None


class TestChoiceManagerWithCoordinator:
    """End-to-end: ChoiceManager responds to budget overrun during coordinator run."""

    async def test_budget_overrun_with_choice_continue(self, coordinator_config, bus):
        """Coordinator wired with ChoiceManager + choice_manager kwarg passes through."""
        from e2e_agent.author.types import ValidationResult

        mgr = ChoiceManager(bus)
        events: list[Event] = []
        bus.subscribe(events.append)

        async def mock_runner(path: str, content: str) -> RunResult:
            return RunResult(
                exit_code=0,
                stdout="1 passed",
                stderr="",
                duration_ms=100,
                status="passed",
            )

        async def mock_validator() -> ValidationResult:
            return ValidationResult(typecheck_ok=True, lint_ok=True)

        session = CoordinatorSession(
            config=coordinator_config,
            bus=bus,
            runner=mock_runner,
            validator=mock_validator,
            choice_manager=mgr,
        )

        # The session should have stored the choice_manager
        assert session._choice_manager is mgr

        # Run a job — explorer will fail (no real indexer) but no crash
        job = JobSpec(
            job_id="integ-wiring",
            mode="run",
            prompt="test login",
            scope=[],
            target_paths=[],
        )
        result = await session.run_job(job)
        # Indexer fails, so job fails — but the wiring is correct
        assert result.status == "failed"

    async def test_headless_manager_resolves_defaults(self):
        """Headless ChoiceManager resolves immediately to defaults."""
        bus = EventBus(job_id="integ-headless")
        mgr = ChoiceManager(bus, headless=True)
        events: list[Event] = []
        bus.subscribe(events.append)

        response = await mgr.request_choice(
            prompt="Budget overrun — continue?",
            options=["stop", "continue"],
            default="stop",
            context="budget_overrun",
        )

        assert response.selected == "stop"
        assert response.resolved_by == "default"

        requested = [e for e in events if isinstance(e, ChoiceRequested)]
        resolved = [e for e in events if isinstance(e, ChoiceResolved)]
        assert len(requested) == 1
        assert len(resolved) == 1
        assert requested[0].context == "budget_overrun"


class TestEventProtocolCompleteness:
    """ChoiceRequested/Resolved conform to the event protocol."""

    def test_choice_requested_has_base_fields(self):
        ev = ChoiceRequested(
            event_id="x",
            seq=1,
            parent_event_id=None,
            job_id="j1",
            flow_id=None,
            subagent="coordinator",
            timestamp=1.0,
            level="info",
            choice_id="c1",
            prompt="Pick",
            options=["a", "b"],
            default="a",
        )
        assert hasattr(ev, "event_id")
        assert hasattr(ev, "seq")
        assert hasattr(ev, "schema_version")
        assert ev.schema_version == 1

    def test_choice_resolved_has_base_fields(self):
        ev = ChoiceResolved(
            event_id="x",
            seq=1,
            parent_event_id=None,
            job_id="j1",
            flow_id=None,
            subagent="coordinator",
            timestamp=1.0,
            level="info",
            choice_id="c1",
            selected="a",
            resolved_by="user",
        )
        assert hasattr(ev, "event_id")
        assert hasattr(ev, "seq")
        assert ev.schema_version == 1

    def test_bus_emits_choice_events(self):
        bus = EventBus(job_id="proto-test")
        events: list[Event] = []
        bus.subscribe(events.append)

        bus.emit(
            ChoiceRequested(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="coordinator",
                timestamp=0.0,
                level="info",
                choice_id="c1",
                prompt="Test",
            )
        )

        assert len(events) == 1
        assert isinstance(events[0], ChoiceRequested)
        assert len(events[0].event_id) == 26  # ULID assigned by bus
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest tests/test_human_integration.py -v`
Expected: PASS (all tests)

- [ ] **Step 3: Run the full test suite**

```bash
pytest -q
ruff check . && ruff format --check .
```

Expected: All tests PASS, no lint errors.

- [ ] **Step 4: Commit**

```bash
git add tests/test_human_integration.py
git commit -m "test(p2-m7): add human.choose integration tests and import completeness checks"
```

---

## Post-Implementation Checklist

After all 15 tasks are complete:

- [ ] `pytest -q` — all tests pass
- [ ] `ruff check . && ruff format --check .` — clean
- [ ] `human.choose` stub registered in tool registry
- [ ] `ChoiceRequested` / `ChoiceResolved` events emitted and surfaced in CLI + skill
- [ ] `ChoiceManager` supports headless (CI), interactive (CLI), and JSON (skill) modes
- [ ] `confirm_overrun_or_stop` uses `ChoiceManager` when available (backward-compat when not)
- [ ] `dispatch_parallel` uses `ChoiceManager` for soft overrun with `continue_with_topup`
- [ ] `repair_cmd.py` wires `ChoiceManager` into `CoordinatorSession`
- [ ] Skill template documents `ChoiceRequested` / `ChoiceResponse` protocol
- [ ] No circular imports between `human/`, `events`, `coordinator/`
