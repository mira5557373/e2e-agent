# P2.M4 CDP Screencast Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement CDP screencast local capture — start/stop browser frame recording during test execution, emit `ScreencastFrame` events through the EventBus, and handle 32 KB payload overflow to disk artifacts. Prepared for web service streaming in P3/P4.

**Architecture:** A new `e2e_agent/cdp/` package owns all screencast logic. `CdpClient` is a typing.Protocol abstracting the Chrome DevTools Protocol session (playwright-python implements it; tests mock it). `ScreencastSession` wraps a `CdpClient` and a `FrameBuffer` (fps throttle + 32 KB overflow to disk). Tool handlers (`cdp.screencast_start`, `cdp.screencast_stop`) manage session lifecycle via closure-scoped state. Frame acknowledgments are queued and flushed asynchronously to maintain CDP flow control.

**Tech Stack:** Python 3.11+, asyncio, typing.Protocol, dataclasses, base64, python-ulid, existing e2e_agent types/events/tools infrastructure.

---

## File Structure

```
e2e_agent/
  cdp/
    __init__.py          -- CREATE: Package exports (CdpClient, ScreencastConfig, ScreencastSession, etc.)
    types.py             -- CREATE: CdpClient protocol, ScreencastConfig, ScreencastStartResult, ScreencastStopResult
    frames.py            -- CREATE: FrameBuffer (fps throttle, 32KB inline check, artifact overflow to disk)
    session.py           -- CREATE: ScreencastSession (start/stop screencast, frame handling, ack queue)
    handlers.py          -- CREATE: screencast_start, screencast_stop, perf stub, register_cdp_screencast_tools()
  events.py              -- MODIFY: add ScreencastFrame event dataclass
  tools/
    context.py           -- MODIFY: add cdp_client optional field

tests/
  conftest.py            -- MODIFY: add MockCdpClient class + mock_cdp fixture
  test_cdp_types.py      -- CREATE: CdpClient protocol compliance, ScreencastConfig defaults, result types
  test_cdp_frames.py     -- CREATE: FrameBuffer throttle, inline acceptance, artifact overflow
  test_cdp_session.py    -- CREATE: ScreencastSession start/stop/frame/ack/error tests
  test_cdp_handlers.py   -- CREATE: Tool handler tests via call_tool
  test_cdp_integration.py -- CREATE: Full screencast lifecycle integration test
```

**CRITICAL: Task ordering adjustment** — Task 11 (ToolContext `cdp_client` field) MUST be executed BEFORE Task 9 (screencast_start handler), since the handler tests create a `ToolContext` with `cdp_client=mock_cdp`. Execute in this order: 1-8, **11**, 9-10, 12-14.

---

### Task 1: CDP types — CdpClient protocol, ScreencastConfig, result dataclasses

**Files:**
- Create: `e2e_agent/cdp/__init__.py` (empty for now)
- Create: `e2e_agent/cdp/types.py`
- Create: `tests/test_cdp_types.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_cdp_types.py
"""Tests for CDP type definitions and CdpClient protocol compliance."""

from __future__ import annotations

from typing import Any
from collections.abc import Callable

from e2e_agent.cdp.types import (
    CdpClient,
    ScreencastConfig,
    ScreencastStartResult,
    ScreencastStopResult,
)


class TestScreencastConfig:
    def test_defaults(self):
        cfg = ScreencastConfig()
        assert cfg.format == "jpeg"
        assert cfg.quality == 60
        assert cfg.max_width == 1280
        assert cfg.max_height == 720
        assert cfg.every_nth_frame == 1
        assert cfg.max_fps == 2.0
        assert cfg.max_inline_bytes == 32_768
        assert cfg.artifact_dir is None

    def test_custom_values(self):
        cfg = ScreencastConfig(
            format="png",
            quality=80,
            max_width=800,
            max_height=600,
            every_nth_frame=2,
            max_fps=5.0,
            max_inline_bytes=16_384,
            artifact_dir="/tmp/frames",
        )
        assert cfg.format == "png"
        assert cfg.quality == 80
        assert cfg.max_width == 800
        assert cfg.max_height == 600
        assert cfg.every_nth_frame == 2
        assert cfg.max_fps == 5.0
        assert cfg.max_inline_bytes == 16_384
        assert cfg.artifact_dir == "/tmp/frames"


class TestScreencastStartResult:
    def test_construction(self):
        cfg = ScreencastConfig()
        result = ScreencastStartResult(page_id="page-1", config=cfg)
        assert result.page_id == "page-1"
        assert result.config is cfg


class TestScreencastStopResult:
    def test_construction(self):
        result = ScreencastStopResult(
            page_id="page-1", frames_captured=42, frames_dropped=3
        )
        assert result.page_id == "page-1"
        assert result.frames_captured == 42
        assert result.frames_dropped == 3


class TestCdpClientProtocol:
    def test_mock_satisfies_protocol(self):
        """A minimal mock must satisfy CdpClient structural typing."""

        class _MinimalClient:
            async def send(
                self, method: str, params: dict[str, Any] | None = None
            ) -> dict[str, Any]:
                return {}

            def on(self, event: str, handler: Callable[..., Any]) -> None:
                pass

            def off(self, event: str, handler: Callable[..., Any]) -> None:
                pass

        client: CdpClient = _MinimalClient()
        assert isinstance(client, _MinimalClient)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_cdp_types.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'e2e_agent.cdp'`

- [ ] **Step 3: Create the cdp package and types module**

```python
# e2e_agent/cdp/__init__.py
"""CDP screencast: local capture of browser frames (spec section 6.3, 12 Phase 2)."""
```

```python
# e2e_agent/cdp/types.py
"""CDP type definitions: CdpClient protocol, screencast configuration and result types."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal, Protocol

__all__ = [
    "CdpClient",
    "ScreencastConfig",
    "ScreencastStartResult",
    "ScreencastStopResult",
]


class CdpClient(Protocol):
    """Abstract CDP session interface (spec section 6.3).

    Implemented by playwright-python CDPSession in production; mocked in tests.
    """

    async def send(
        self, method: str, params: dict[str, Any] | None = None
    ) -> dict[str, Any]: ...

    def on(self, event: str, handler: Callable[..., Any]) -> None: ...

    def off(self, event: str, handler: Callable[..., Any]) -> None: ...


@dataclass
class ScreencastConfig:
    format: Literal["jpeg", "png"] = "jpeg"
    quality: int = 60
    max_width: int = 1280
    max_height: int = 720
    every_nth_frame: int = 1
    max_fps: float = 2.0
    max_inline_bytes: int = 32_768
    artifact_dir: str | None = None


@dataclass
class ScreencastStartResult:
    page_id: str
    config: ScreencastConfig


@dataclass
class ScreencastStopResult:
    page_id: str
    frames_captured: int
    frames_dropped: int
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_cdp_types.py -v`
Expected: all PASSED

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/cdp/__init__.py e2e_agent/cdp/types.py tests/test_cdp_types.py
git commit -m "feat(p2-m4): add CDP types — CdpClient protocol, ScreencastConfig, result dataclasses"
```

---

### Task 2: MockCdpClient test helper + conftest fixture

**Files:**
- Modify: `tests/conftest.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_cdp_types.py`:

```python
import pytest


class TestMockCdpClient:
    @pytest.mark.asyncio
    async def test_send_records_calls(self, mock_cdp):
        await mock_cdp.send("Page.startScreencast", {"format": "jpeg"})
        assert len(mock_cdp.calls) == 1
        assert mock_cdp.calls[0] == ("Page.startScreencast", {"format": "jpeg"})

    @pytest.mark.asyncio
    async def test_send_without_params(self, mock_cdp):
        await mock_cdp.send("Page.stopScreencast")
        assert mock_cdp.calls[0] == ("Page.stopScreencast", {})

    def test_on_registers_handler(self, mock_cdp):
        handler = lambda params: None
        mock_cdp.on("Page.screencastFrame", handler)
        mock_cdp.simulate_frame()
        # Handler was called (no assertion error = success)

    def test_off_removes_handler(self, mock_cdp):
        called = []
        handler = lambda params: called.append(params)
        mock_cdp.on("Page.screencastFrame", handler)
        mock_cdp.off("Page.screencastFrame", handler)
        mock_cdp.simulate_frame()
        assert called == []

    def test_simulate_frame_calls_handlers(self, mock_cdp):
        received = []
        mock_cdp.on("Page.screencastFrame", received.append)
        mock_cdp.simulate_frame(data_b64="AQID", session_id=5)
        assert len(received) == 1
        assert received[0]["data"] == "AQID"
        assert received[0]["sessionId"] == 5
        assert received[0]["metadata"]["deviceWidth"] == 1280
        assert received[0]["metadata"]["deviceHeight"] == 720
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_cdp_types.py::TestMockCdpClient -v`
Expected: FAIL — `fixture 'mock_cdp' not found`

- [ ] **Step 3: Add MockCdpClient and mock_cdp fixture to conftest.py**

Merge `Callable` into the existing `from collections.abc import Generator` import (line 3) at the top of `tests/conftest.py`, and add a new `from typing import Any` import after it (conftest.py has no existing `typing` import). Then add the class and fixture at the end of the file:

```python
# At top of conftest.py, change:
#   from collections.abc import Generator
# to:
#   from collections.abc import Callable, Generator
# and add after it:
#   from typing import Any


class MockCdpClient:
    """Mock CDP session for testing (satisfies CdpClient protocol)."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self._handlers: dict[str, list[Callable[..., Any]]] = {}

    async def send(
        self, method: str, params: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        self.calls.append((method, params or {}))
        return {}

    def on(self, event: str, handler: Callable[..., Any]) -> None:
        self._handlers.setdefault(event, []).append(handler)

    def off(self, event: str, handler: Callable[..., Any]) -> None:
        if event in self._handlers:
            self._handlers[event] = [
                h for h in self._handlers[event] if h != handler
            ]

    def simulate_frame(
        self,
        data_b64: str = "AAAA",
        session_id: int = 1,
        device_width: int = 1280,
        device_height: int = 720,
        timestamp: float = 0.0,
    ) -> None:
        """Test helper: fire a Page.screencastFrame CDP event."""
        params: dict[str, Any] = {
            "data": data_b64,
            "metadata": {
                "deviceWidth": device_width,
                "deviceHeight": device_height,
                "timestamp": timestamp,
            },
            "sessionId": session_id,
        }
        for handler in self._handlers.get("Page.screencastFrame", []):
            handler(params)


@pytest.fixture
def mock_cdp() -> MockCdpClient:
    return MockCdpClient()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_cdp_types.py -v`
Expected: all PASSED

- [ ] **Step 5: Commit**

```bash
git add tests/conftest.py tests/test_cdp_types.py
git commit -m "test(p2-m4): add MockCdpClient test helper and mock_cdp fixture"
```

---

### Task 3: ScreencastFrame event

**Files:**
- Modify: `e2e_agent/events.py`
- Create: `tests/test_cdp_frames.py` (ScreencastFrame event tests only; FrameBuffer tests come in Task 4)

- [ ] **Step 1: Write the failing test**

```python
# tests/test_cdp_frames.py (first section — ScreencastFrame event tests)
"""Tests for ScreencastFrame event and FrameBuffer."""

from __future__ import annotations

import pytest

from e2e_agent.events import Event, EventBus, ScreencastFrame
from e2e_agent.policies import RedactionPolicy, Redactor


class TestScreencastFrameEvent:
    def test_inherits_event_base(self):
        assert issubclass(ScreencastFrame, Event)

    def test_construction_with_inline_data(self, make_event):
        frame = make_event(
            ScreencastFrame,
            page_id="page-1",
            jpeg_base64="AAAA",
            width=1280,
            height=720,
        )
        assert frame.page_id == "page-1"
        assert frame.jpeg_base64 == "AAAA"
        assert frame.artifact_url is None
        assert frame.width == 1280
        assert frame.height == 720

    def test_construction_with_artifact_url(self, make_event):
        frame = make_event(
            ScreencastFrame,
            page_id="page-1",
            artifact_url="/artifacts/frame-001.jpg",
        )
        assert frame.jpeg_base64 is None
        assert frame.artifact_url == "/artifacts/frame-001.jpg"

    def test_defaults(self, make_event):
        frame = make_event(ScreencastFrame)
        assert frame.page_id == ""
        assert frame.jpeg_base64 is None
        assert frame.artifact_url is None
        assert frame.width == 0
        assert frame.height == 0
        assert frame.timestamp_cdp == 0.0

    def test_emitted_via_event_bus(self, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        captured: list[Event] = []
        bus.subscribe(captured.append)

        bus.emit(
            ScreencastFrame(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id="flow-1",
                subagent=None,
                timestamp=0.0,
                level="debug",
                page_id="page-1",
                jpeg_base64="AAAA",
                width=1280,
                height=720,
            )
        )

        assert len(captured) == 1
        assert isinstance(captured[0], ScreencastFrame)
        assert captured[0].page_id == "page-1"
        assert captured[0].seq > 0

    def test_not_in_skill_chat_visible_types(self):
        from e2e_agent.skill.digest import CHAT_VISIBLE_TYPES

        assert ScreencastFrame not in CHAT_VISIBLE_TYPES

    def test_not_in_cli_surface_types(self):
        from e2e_agent.cli.output import SURFACE_TYPES

        assert ScreencastFrame not in SURFACE_TYPES
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_cdp_frames.py::TestScreencastFrameEvent -v`
Expected: FAIL — `ImportError: cannot import name 'ScreencastFrame' from 'e2e_agent.events'`

- [ ] **Step 3: Add ScreencastFrame to events.py**

Add after the `LighthouseReport` class (before the `logger` line) in `e2e_agent/events.py`:

```python
@dataclass
class ScreencastFrame(Event):
    """Emitted per captured CDP screencast frame (spec section 7.2, subscribed only)."""

    page_id: str = ""
    jpeg_base64: str | None = None
    artifact_url: str | None = None
    width: int = 0
    height: int = 0
    timestamp_cdp: float = 0.0
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_cdp_frames.py::TestScreencastFrameEvent -v`
Expected: all PASSED

- [ ] **Step 5: Run existing event tests to check for regressions**

Run: `pytest tests/test_package.py::TestEventProtocol -v`
Expected: all PASSED (ScreencastFrame inherits all base fields)

- [ ] **Step 6: Commit**

```bash
git add e2e_agent/events.py tests/test_cdp_frames.py
git commit -m "feat(p2-m4): add ScreencastFrame event to events.py"
```

---

### Task 4: FrameBuffer — fps throttle, inline/artifact frame processing

**Files:**
- Create: `e2e_agent/cdp/frames.py`
- Modify: `tests/test_cdp_frames.py`

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_cdp_frames.py`:

```python
import base64
import time
from pathlib import Path

from e2e_agent.cdp.frames import FrameBuffer


class TestFrameBufferThrottle:
    def test_first_frame_always_accepted(self):
        buf = FrameBuffer(max_fps=2.0)
        assert buf.should_accept(now=0.0) is True

    def test_second_frame_within_interval_rejected(self):
        buf = FrameBuffer(max_fps=2.0)
        buf.accept("AA", now=0.0)
        assert buf.should_accept(now=0.1) is False

    def test_frame_after_interval_accepted(self):
        buf = FrameBuffer(max_fps=2.0)
        buf.accept("AA", now=0.0)
        assert buf.should_accept(now=0.5) is True

    def test_zero_fps_accepts_all(self):
        buf = FrameBuffer(max_fps=0.0)
        buf.accept("AA", now=0.0)
        assert buf.should_accept(now=0.001) is True

    def test_high_fps_short_interval(self):
        buf = FrameBuffer(max_fps=30.0)
        buf.accept("AA", now=0.0)
        assert buf.should_accept(now=0.03) is False
        assert buf.should_accept(now=0.04) is True


class TestFrameBufferInline:
    def test_small_frame_returned_inline(self):
        buf = FrameBuffer(max_inline_bytes=100)
        short_data = "AAAA"  # 4 bytes, well under limit
        jpeg_b64, artifact_url = buf.accept(short_data, now=0.0)
        assert jpeg_b64 == short_data
        assert artifact_url is None

    def test_exact_limit_returned_inline(self):
        buf = FrameBuffer(max_inline_bytes=10)
        data = "A" * 10
        jpeg_b64, artifact_url = buf.accept(data, now=0.0)
        assert jpeg_b64 == data
        assert artifact_url is None


class TestFrameBufferArtifact:
    def test_large_frame_saved_to_disk(self, tmp_path: Path):
        buf = FrameBuffer(
            max_inline_bytes=10, artifact_dir=tmp_path / "screencast"
        )
        raw_jpeg = b"\xff\xd8\xff\xe0" + b"\x00" * 20
        large_data = base64.b64encode(raw_jpeg).decode()
        jpeg_b64, artifact_url = buf.accept(large_data, now=0.0)

        assert jpeg_b64 is None
        assert artifact_url is not None
        saved = Path(artifact_url)
        assert saved.exists()
        assert saved.read_bytes() == raw_jpeg
        assert saved.suffix == ".jpg"

    def test_large_frame_without_artifact_dir_still_inline(self):
        buf = FrameBuffer(max_inline_bytes=10, artifact_dir=None)
        large_data = "A" * 20
        jpeg_b64, artifact_url = buf.accept(large_data, now=0.0)
        assert jpeg_b64 == large_data
        assert artifact_url is None

    def test_artifact_dir_created_on_demand(self, tmp_path: Path):
        artifact_dir = tmp_path / "nested" / "screencast"
        buf = FrameBuffer(max_inline_bytes=5, artifact_dir=artifact_dir)
        raw = b"\x00" * 10
        buf.accept(base64.b64encode(raw).decode(), now=0.0)
        assert artifact_dir.exists()


class TestFrameBufferCounters:
    def test_initial_counters_zero(self):
        buf = FrameBuffer()
        assert buf.frames_accepted == 0
        assert buf.frames_dropped == 0

    def test_accept_increments_accepted(self):
        buf = FrameBuffer()
        buf.accept("AA", now=0.0)
        buf.accept("BB", now=1.0)
        assert buf.frames_accepted == 2
        assert buf.frames_dropped == 0

    def test_drop_increments_dropped(self):
        buf = FrameBuffer()
        buf.drop()
        buf.drop()
        assert buf.frames_dropped == 2
        assert buf.frames_accepted == 0

    def test_mixed_accept_and_drop(self):
        buf = FrameBuffer()
        buf.accept("AA", now=0.0)
        buf.drop()
        buf.accept("BB", now=1.0)
        buf.drop()
        buf.drop()
        assert buf.frames_accepted == 2
        assert buf.frames_dropped == 3
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_cdp_frames.py::TestFrameBufferThrottle -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'e2e_agent.cdp.frames'`

- [ ] **Step 3: Implement FrameBuffer**

```python
# e2e_agent/cdp/frames.py
"""FrameBuffer: fps throttle, 32KB inline check, artifact overflow to disk."""

from __future__ import annotations

import base64
import time
from pathlib import Path

from ulid import ULID

__all__ = ["FrameBuffer"]


class FrameBuffer:
    """Manages frame acceptance rate and 32KB payload overflow (spec section 7.3)."""

    def __init__(
        self,
        max_fps: float = 2.0,
        max_inline_bytes: int = 32_768,
        artifact_dir: Path | None = None,
    ) -> None:
        self._min_interval = 1.0 / max_fps if max_fps > 0 else 0.0
        self._last_accepted: float = float("-inf")
        self._max_inline = max_inline_bytes
        self._artifact_dir = artifact_dir
        self._accepted = 0
        self._dropped = 0

    def should_accept(self, now: float | None = None) -> bool:
        t = now if now is not None else time.monotonic()
        return (t - self._last_accepted) >= self._min_interval

    def accept(
        self, data_b64: str, now: float | None = None
    ) -> tuple[str | None, str | None]:
        """Process an accepted frame. Returns (jpeg_base64, artifact_url)."""
        t = now if now is not None else time.monotonic()
        self._last_accepted = t
        self._accepted += 1

        if len(data_b64) <= self._max_inline:
            return data_b64, None

        if self._artifact_dir is None:
            return data_b64, None

        raw = base64.b64decode(data_b64)
        self._artifact_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{ULID()}.jpg"
        path = self._artifact_dir / filename
        path.write_bytes(raw)
        return None, str(path)

    def drop(self) -> None:
        self._dropped += 1

    @property
    def frames_accepted(self) -> int:
        return self._accepted

    @property
    def frames_dropped(self) -> int:
        return self._dropped
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_cdp_frames.py -v`
Expected: all PASSED

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/cdp/frames.py tests/test_cdp_frames.py
git commit -m "feat(p2-m4): add FrameBuffer with fps throttle and artifact overflow"
```

---

### Task 5: ScreencastSession — start screencast

**Files:**
- Create: `e2e_agent/cdp/session.py`
- Create: `tests/test_cdp_session.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_cdp_session.py
"""Tests for ScreencastSession start/stop/frame handling."""

from __future__ import annotations

from collections import deque

import pytest

from e2e_agent.cdp.session import ScreencastSession
from e2e_agent.cdp.types import ScreencastConfig
from e2e_agent.events import EventBus, ScreencastFrame


class TestScreencastSessionStart:
    @pytest.mark.asyncio
    async def test_start_sends_cdp_command(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(quality=50, max_width=800, max_height=600),
            bus=bus,
            page_id="page-1",
        )

        result = await session.start()

        assert result.ok is True
        assert result.value.page_id == "page-1"
        assert result.value.config.quality == 50
        cdp_calls = [c for c in mock_cdp.calls if c[0] == "Page.startScreencast"]
        assert len(cdp_calls) == 1
        params = cdp_calls[0][1]
        assert params["format"] == "jpeg"
        assert params["quality"] == 50
        assert params["maxWidth"] == 800
        assert params["maxHeight"] == 600
        assert params["everyNthFrame"] == 1

    @pytest.mark.asyncio
    async def test_start_registers_frame_handler(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(),
            bus=bus,
            page_id="page-1",
        )

        await session.start()
        assert "Page.screencastFrame" in mock_cdp._handlers
        assert len(mock_cdp._handlers["Page.screencastFrame"]) == 1

    @pytest.mark.asyncio
    async def test_start_sets_active(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(),
            bus=bus,
            page_id="page-1",
        )
        assert session.active is False
        await session.start()
        assert session.active is True
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_cdp_session.py::TestScreencastSessionStart -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'e2e_agent.cdp.session'`

- [ ] **Step 3: Implement ScreencastSession.start()**

```python
# e2e_agent/cdp/session.py
"""ScreencastSession: manages CDP screencast lifecycle (spec section 6.3)."""

from __future__ import annotations

from collections import deque
from pathlib import Path
from typing import Any

from e2e_agent.cdp.frames import FrameBuffer
from e2e_agent.cdp.types import (
    CdpClient,
    ScreencastConfig,
    ScreencastStartResult,
    ScreencastStopResult,
)
from e2e_agent.enums import ErrorKind
from e2e_agent.events import EventBus, ScreencastFrame
from e2e_agent.types import ToolResult

__all__ = ["ScreencastSession"]


class ScreencastSession:
    """Wraps a CdpClient to capture screencast frames and emit events."""

    def __init__(
        self,
        client: CdpClient,
        config: ScreencastConfig,
        bus: EventBus,
        page_id: str,
        flow_id: str | None = None,
    ) -> None:
        self._client = client
        self._config = config
        self._bus = bus
        self._page_id = page_id
        self._flow_id = flow_id
        artifact_dir = Path(config.artifact_dir) if config.artifact_dir else None
        self._buffer = FrameBuffer(
            max_fps=config.max_fps,
            max_inline_bytes=config.max_inline_bytes,
            artifact_dir=artifact_dir,
        )
        self._pending_acks: deque[int] = deque()
        self._active = False

    @property
    def active(self) -> bool:
        return self._active

    @property
    def frames_captured(self) -> int:
        return self._buffer.frames_accepted

    @property
    def frames_dropped(self) -> int:
        return self._buffer.frames_dropped

    async def start(self) -> ToolResult[ScreencastStartResult]:
        if self._active:
            return ToolResult(
                ok=False,
                error="Screencast already active",
                error_kind=ErrorKind.INVALID,
            )
        self._frame_handler = self._on_frame
        self._client.on("Page.screencastFrame", self._frame_handler)
        await self._client.send(
            "Page.startScreencast",
            {
                "format": self._config.format,
                "quality": self._config.quality,
                "maxWidth": self._config.max_width,
                "maxHeight": self._config.max_height,
                "everyNthFrame": self._config.every_nth_frame,
            },
        )
        self._active = True
        return ToolResult(
            ok=True,
            value=ScreencastStartResult(
                page_id=self._page_id,
                config=self._config,
            ),
        )

    async def stop(self) -> ToolResult[ScreencastStopResult]:
        if not self._active:
            return ToolResult(
                ok=False,
                error="Screencast not active",
                error_kind=ErrorKind.INVALID,
            )
        await self._client.send("Page.stopScreencast")
        self._client.off("Page.screencastFrame", self._frame_handler)
        await self.flush_acks()
        self._active = False
        return ToolResult(
            ok=True,
            value=ScreencastStopResult(
                page_id=self._page_id,
                frames_captured=self._buffer.frames_accepted,
                frames_dropped=self._buffer.frames_dropped,
            ),
        )

    def _on_frame(self, params: dict[str, Any]) -> None:
        session_id = params.get("sessionId", 0)
        self._pending_acks.append(session_id)

        if not self._buffer.should_accept():
            self._buffer.drop()
            return

        data_b64 = params.get("data", "")
        metadata = params.get("metadata", {})
        jpeg_b64, artifact_url = self._buffer.accept(data_b64)

        self._bus.emit(
            ScreencastFrame(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=self._flow_id,
                subagent=None,
                timestamp=0.0,
                level="debug",
                page_id=self._page_id,
                jpeg_base64=jpeg_b64,
                artifact_url=artifact_url,
                width=metadata.get("deviceWidth", 0),
                height=metadata.get("deviceHeight", 0),
                timestamp_cdp=metadata.get("timestamp", 0.0),
            )
        )

    async def flush_acks(self) -> int:
        count = 0
        while self._pending_acks:
            sid = self._pending_acks.popleft()
            await self._client.send(
                "Page.screencastFrameAck", {"sessionId": sid}
            )
            count += 1
        return count
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_cdp_session.py::TestScreencastSessionStart -v`
Expected: all PASSED

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/cdp/session.py tests/test_cdp_session.py
git commit -m "feat(p2-m4): add ScreencastSession with start() and CDP frame handling"
```

---

### Task 6: ScreencastSession — frame handling + event emission

**Files:**
- Modify: `tests/test_cdp_session.py`

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_cdp_session.py`:

```python
from e2e_agent.events import Event


class TestScreencastSessionFrameHandling:
    @pytest.mark.asyncio
    async def test_frame_emits_screencast_event(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        captured: list[Event] = []
        bus.subscribe(captured.append)

        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(max_fps=0.0),
            bus=bus,
            page_id="page-1",
            flow_id="flow-1",
        )
        await session.start()
        mock_cdp.simulate_frame(data_b64="AQID", session_id=1)

        frames = [e for e in captured if isinstance(e, ScreencastFrame)]
        assert len(frames) == 1
        assert frames[0].page_id == "page-1"
        assert frames[0].flow_id == "flow-1"
        assert frames[0].jpeg_base64 == "AQID"
        assert frames[0].artifact_url is None
        assert frames[0].width == 1280
        assert frames[0].height == 720
        assert frames[0].level == "debug"

    @pytest.mark.asyncio
    async def test_frame_queues_ack(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(max_fps=0.0),
            bus=bus,
            page_id="page-1",
        )
        await session.start()
        mock_cdp.simulate_frame(session_id=7)

        assert len(session._pending_acks) == 1
        assert session._pending_acks[0] == 7

    @pytest.mark.asyncio
    async def test_throttled_frame_dropped_but_still_queues_ack(
        self, mock_cdp, redactor
    ):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        captured: list[Event] = []
        bus.subscribe(captured.append)

        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(max_fps=1.0),
            bus=bus,
            page_id="page-1",
        )
        await session.start()

        # First frame accepted (buffer._last_accepted = 0.0, monotonic ≥ 0)
        mock_cdp.simulate_frame(data_b64="AA", session_id=1)
        # Second frame immediately — should be throttled
        mock_cdp.simulate_frame(data_b64="BB", session_id=2)

        frames = [e for e in captured if isinstance(e, ScreencastFrame)]
        assert len(frames) == 1
        assert session.frames_captured == 1
        assert session.frames_dropped == 1
        # Both frames queued an ack
        assert len(session._pending_acks) == 2

    @pytest.mark.asyncio
    async def test_frame_metadata_extracted(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        captured: list[Event] = []
        bus.subscribe(captured.append)

        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(max_fps=0.0),
            bus=bus,
            page_id="page-1",
        )
        await session.start()
        mock_cdp.simulate_frame(
            device_width=800, device_height=600, timestamp=12345.678
        )

        frames = [e for e in captured if isinstance(e, ScreencastFrame)]
        assert frames[0].width == 800
        assert frames[0].height == 600
        assert frames[0].timestamp_cdp == 12345.678

    @pytest.mark.asyncio
    async def test_multiple_frames_accepted_at_rate(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        captured: list[Event] = []
        bus.subscribe(captured.append)

        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(max_fps=0.0),
            bus=bus,
            page_id="page-1",
        )
        await session.start()

        for i in range(5):
            mock_cdp.simulate_frame(data_b64=f"frame-{i}", session_id=i)

        frames = [e for e in captured if isinstance(e, ScreencastFrame)]
        assert len(frames) == 5
        assert session.frames_captured == 5
        assert session.frames_dropped == 0
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest tests/test_cdp_session.py::TestScreencastSessionFrameHandling -v`
Expected: all PASSED (implementation already in Task 5)

- [ ] **Step 3: Commit**

```bash
git add tests/test_cdp_session.py
git commit -m "test(p2-m4): add ScreencastSession frame handling tests"
```

---

### Task 7: ScreencastSession — stop, ack flush, cleanup

**Files:**
- Modify: `tests/test_cdp_session.py`

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_cdp_session.py`:

```python
class TestScreencastSessionStop:
    @pytest.mark.asyncio
    async def test_stop_sends_cdp_command(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(max_fps=0.0),
            bus=bus,
            page_id="page-1",
        )
        await session.start()
        mock_cdp.simulate_frame(session_id=1)
        mock_cdp.simulate_frame(session_id=2)

        result = await session.stop()

        assert result.ok is True
        assert result.value.page_id == "page-1"
        assert result.value.frames_captured == 2
        assert result.value.frames_dropped == 0
        stop_calls = [c for c in mock_cdp.calls if c[0] == "Page.stopScreencast"]
        assert len(stop_calls) == 1

    @pytest.mark.asyncio
    async def test_stop_flushes_pending_acks(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(max_fps=0.0),
            bus=bus,
            page_id="page-1",
        )
        await session.start()
        mock_cdp.simulate_frame(session_id=10)
        mock_cdp.simulate_frame(session_id=20)

        await session.stop()

        ack_calls = [
            c for c in mock_cdp.calls if c[0] == "Page.screencastFrameAck"
        ]
        assert len(ack_calls) == 2
        assert ack_calls[0][1] == {"sessionId": 10}
        assert ack_calls[1][1] == {"sessionId": 20}

    @pytest.mark.asyncio
    async def test_stop_unregisters_frame_handler(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(),
            bus=bus,
            page_id="page-1",
        )
        await session.start()
        await session.stop()

        handlers = mock_cdp._handlers.get("Page.screencastFrame", [])
        assert len(handlers) == 0

    @pytest.mark.asyncio
    async def test_stop_sets_inactive(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(),
            bus=bus,
            page_id="page-1",
        )
        await session.start()
        assert session.active is True
        await session.stop()
        assert session.active is False


class TestScreencastSessionFlushAcks:
    @pytest.mark.asyncio
    async def test_flush_sends_all_pending(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(max_fps=0.0),
            bus=bus,
            page_id="page-1",
        )
        await session.start()
        mock_cdp.simulate_frame(session_id=1)
        mock_cdp.simulate_frame(session_id=2)
        mock_cdp.simulate_frame(session_id=3)

        count = await session.flush_acks()

        assert count == 3
        assert len(session._pending_acks) == 0

    @pytest.mark.asyncio
    async def test_flush_empty_returns_zero(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(),
            bus=bus,
            page_id="page-1",
        )
        count = await session.flush_acks()
        assert count == 0
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest tests/test_cdp_session.py::TestScreencastSessionStop tests/test_cdp_session.py::TestScreencastSessionFlushAcks -v`
Expected: all PASSED (implementation already in Task 5)

- [ ] **Step 3: Commit**

```bash
git add tests/test_cdp_session.py
git commit -m "test(p2-m4): add ScreencastSession stop and ack flush tests"
```

---

### Task 8: ScreencastSession — error cases

**Files:**
- Modify: `tests/test_cdp_session.py`

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_cdp_session.py`:

```python
from e2e_agent.enums import ErrorKind


class TestScreencastSessionErrors:
    @pytest.mark.asyncio
    async def test_start_when_already_active(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(),
            bus=bus,
            page_id="page-1",
        )
        await session.start()
        result = await session.start()

        assert result.ok is False
        assert result.error_kind == ErrorKind.INVALID
        assert "already active" in result.error

    @pytest.mark.asyncio
    async def test_stop_when_not_active(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(),
            bus=bus,
            page_id="page-1",
        )
        result = await session.stop()

        assert result.ok is False
        assert result.error_kind == ErrorKind.INVALID
        assert "not active" in result.error

    @pytest.mark.asyncio
    async def test_start_stop_start_cycle(self, mock_cdp, redactor):
        bus = EventBus(job_id="sc-test", redactor=redactor)
        session = ScreencastSession(
            client=mock_cdp,
            config=ScreencastConfig(),
            bus=bus,
            page_id="page-1",
        )
        r1 = await session.start()
        assert r1.ok is True
        r2 = await session.stop()
        assert r2.ok is True
        r3 = await session.start()
        assert r3.ok is True
        assert session.active is True
        # Verify handler was re-registered after restart
        handlers = mock_cdp._handlers.get("Page.screencastFrame", [])
        assert len(handlers) == 1
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest tests/test_cdp_session.py::TestScreencastSessionErrors -v`
Expected: all PASSED

- [ ] **Step 3: Commit**

```bash
git add tests/test_cdp_session.py
git commit -m "test(p2-m4): add ScreencastSession error case tests"
```

---

### Task 9: screencast_start tool handler

**Files:**
- Create: `e2e_agent/cdp/handlers.py`
- Create: `tests/test_cdp_handlers.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_cdp_handlers.py
"""Tests for CDP tool handlers (screencast_start, screencast_stop, perf)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from e2e_agent.cdp.handlers import register_cdp_screencast_tools
from e2e_agent.enums import ErrorKind, ToolGroup
from e2e_agent.events import EventBus
from e2e_agent.tools.context import ToolContext
from e2e_agent.tools.registry import ToolRegistry, call_tool


@pytest.fixture
def cdp_registry() -> ToolRegistry:
    registry = ToolRegistry()
    register_cdp_screencast_tools(registry)
    return registry


@pytest.fixture
def cdp_context(
    tmp_project: Path, path_policy, network_policy, bus, mock_cdp
) -> ToolContext:
    return ToolContext(
        project_root=tmp_project,
        path_policy=path_policy,
        network_policy=network_policy,
        bus=bus,
        cdp_client=mock_cdp,
        correlation_id="cdp-test-001",
    )


class TestScreencastStartHandler:
    @pytest.mark.asyncio
    async def test_start_returns_ok(self, cdp_registry, cdp_context, mock_cdp):
        tool = cdp_registry.get("cdp.screencast_start")
        result = await call_tool(tool, cdp_context, page_id="page-1")

        assert result.ok is True
        assert result.value.page_id == "page-1"
        cdp_calls = [
            c for c in mock_cdp.calls if c[0] == "Page.startScreencast"
        ]
        assert len(cdp_calls) == 1

    @pytest.mark.asyncio
    async def test_start_custom_quality_and_fps(
        self, cdp_registry, cdp_context, mock_cdp
    ):
        tool = cdp_registry.get("cdp.screencast_start")
        result = await call_tool(
            tool, cdp_context, page_id="page-1", quality=80, max_fps=5.0
        )

        assert result.ok is True
        assert result.value.config.quality == 80
        assert result.value.config.max_fps == 5.0

    @pytest.mark.asyncio
    async def test_start_without_cdp_client_fails(
        self, cdp_registry, cdp_context
    ):
        cdp_context.cdp_client = None
        tool = cdp_registry.get("cdp.screencast_start")
        result = await call_tool(tool, cdp_context, page_id="page-1")

        assert result.ok is False
        assert result.error_kind == ErrorKind.INVALID
        assert "No CDP client" in result.error

    @pytest.mark.asyncio
    async def test_start_duplicate_page_id_fails(
        self, cdp_registry, cdp_context
    ):
        tool = cdp_registry.get("cdp.screencast_start")
        r1 = await call_tool(tool, cdp_context, page_id="page-1")
        assert r1.ok is True
        r2 = await call_tool(tool, cdp_context, page_id="page-1")
        assert r2.ok is False
        assert "already active" in r2.error
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_cdp_handlers.py::TestScreencastStartHandler -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'e2e_agent.cdp.handlers'`

- [ ] **Step 3: Implement handlers.py with screencast_start**

```python
# e2e_agent/cdp/handlers.py
"""CDP tool handlers: screencast_start, screencast_stop, perf (spec section 6.3)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from e2e_agent.cdp.session import ScreencastSession
from e2e_agent.cdp.types import ScreencastConfig
from e2e_agent.enums import ErrorKind, ToolGroup
from e2e_agent.tools.registry import ToolRegistry, tool_def
from e2e_agent.types import ToolResult

__all__ = ["register_cdp_screencast_tools"]


def register_cdp_screencast_tools(registry: ToolRegistry) -> None:
    """Register CDP screencast tools (P2) into a ToolRegistry."""
    sessions: dict[str, ScreencastSession] = {}

    @tool_def(
        "screencast_start",
        ToolGroup.CDP,
        timeout_s=30.0,
        description="Start CDP screencast capture for a browser page",
    )
    async def screencast_start(
        ctx: Any,
        *,
        page_id: str,
        quality: int = 60,
        max_fps: float = 2.0,
    ) -> ToolResult:
        if ctx.cdp_client is None:
            return ToolResult(
                ok=False,
                error="No CDP client available",
                error_kind=ErrorKind.INVALID,
            )
        if page_id in sessions:
            return ToolResult(
                ok=False,
                error=f"Screencast already active for {page_id}",
                error_kind=ErrorKind.INVALID,
            )

        artifact_dir = str(
            Path(ctx.project_root) / ".e2e-agent" / "screencast"
        )
        config = ScreencastConfig(
            quality=quality,
            max_fps=max_fps,
            artifact_dir=artifact_dir,
        )
        session = ScreencastSession(
            client=ctx.cdp_client,
            config=config,
            bus=ctx.bus,
            page_id=page_id,
        )
        result = await session.start()
        if result.ok:
            sessions[page_id] = session
        return result

    @tool_def(
        "screencast_stop",
        ToolGroup.CDP,
        timeout_s=30.0,
        description="Stop CDP screencast capture for a browser page",
        read_only=True,
    )
    async def screencast_stop(ctx: Any, *, page_id: str) -> ToolResult:
        session = sessions.pop(page_id, None)
        if session is None:
            return ToolResult(
                ok=False,
                error=f"No active screencast for {page_id}",
                error_kind=ErrorKind.INVALID,
            )
        return await session.stop()

    @tool_def(
        "perf",
        ToolGroup.CDP,
        timeout_s=30.0,
        description="CDP performance metrics (stub)",
        read_only=True,
    )
    async def cdp_perf(ctx: Any) -> ToolResult:
        return ToolResult(
            ok=False,
            error="cdp.perf not yet implemented",
            error_kind=ErrorKind.UNKNOWN,
        )

    for fn in [screencast_start, screencast_stop, cdp_perf]:
        registry.register(fn._tool_def)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_cdp_handlers.py::TestScreencastStartHandler -v`
Expected: all PASSED

- [ ] **Step 5: Commit**

```bash
git add e2e_agent/cdp/handlers.py tests/test_cdp_handlers.py
git commit -m "feat(p2-m4): add screencast_start tool handler"
```

---

### Task 10: screencast_stop tool handler + perf stub

**Files:**
- Modify: `tests/test_cdp_handlers.py`

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_cdp_handlers.py`:

```python
class TestScreencastStopHandler:
    @pytest.mark.asyncio
    async def test_stop_returns_ok(self, cdp_registry, cdp_context, mock_cdp):
        start_tool = cdp_registry.get("cdp.screencast_start")
        await call_tool(start_tool, cdp_context, page_id="page-1")

        mock_cdp.simulate_frame(data_b64="AA", session_id=1)
        mock_cdp.simulate_frame(data_b64="BB", session_id=2)

        stop_tool = cdp_registry.get("cdp.screencast_stop")
        result = await call_tool(stop_tool, cdp_context, page_id="page-1")

        assert result.ok is True
        assert result.value.page_id == "page-1"
        assert result.value.frames_captured == 2
        assert result.value.frames_dropped == 0

    @pytest.mark.asyncio
    async def test_stop_without_start_fails(self, cdp_registry, cdp_context):
        tool = cdp_registry.get("cdp.screencast_stop")
        result = await call_tool(tool, cdp_context, page_id="page-1")

        assert result.ok is False
        assert result.error_kind == ErrorKind.INVALID
        assert "No active screencast" in result.error

    @pytest.mark.asyncio
    async def test_stop_flushes_acks(self, cdp_registry, cdp_context, mock_cdp):
        start_tool = cdp_registry.get("cdp.screencast_start")
        await call_tool(start_tool, cdp_context, page_id="page-1")
        mock_cdp.simulate_frame(session_id=10)

        stop_tool = cdp_registry.get("cdp.screencast_stop")
        await call_tool(stop_tool, cdp_context, page_id="page-1")

        ack_calls = [
            c for c in mock_cdp.calls if c[0] == "Page.screencastFrameAck"
        ]
        assert len(ack_calls) == 1
        assert ack_calls[0][1] == {"sessionId": 10}

    @pytest.mark.asyncio
    async def test_stop_allows_restart(self, cdp_registry, cdp_context):
        start_tool = cdp_registry.get("cdp.screencast_start")
        stop_tool = cdp_registry.get("cdp.screencast_stop")

        r1 = await call_tool(start_tool, cdp_context, page_id="page-1")
        assert r1.ok is True
        r2 = await call_tool(stop_tool, cdp_context, page_id="page-1")
        assert r2.ok is True
        r3 = await call_tool(start_tool, cdp_context, page_id="page-1")
        assert r3.ok is True


class TestCdpPerfStub:
    @pytest.mark.asyncio
    async def test_perf_returns_not_implemented(self, cdp_registry, cdp_context):
        tool = cdp_registry.get("cdp.perf")
        result = await call_tool(tool, cdp_context)

        assert result.ok is False
        assert "not yet implemented" in result.error


class TestCdpToolRegistration:
    def test_all_three_tools_registered(self, cdp_registry):
        tools = cdp_registry.list_group(ToolGroup.CDP)
        names = {t.name for t in tools}
        assert names == {"screencast_start", "screencast_stop", "perf"}

    def test_all_tools_are_cdp_group(self, cdp_registry):
        for tool in cdp_registry.list_group(ToolGroup.CDP):
            assert tool.group == ToolGroup.CDP

    def test_screencast_tools_have_30s_timeout(self, cdp_registry):
        for name in ("screencast_start", "screencast_stop", "perf"):
            tool = cdp_registry.get(f"cdp.{name}")
            assert tool.timeout_s == 30.0

    def test_stop_and_perf_are_read_only(self, cdp_registry):
        assert cdp_registry.get("cdp.screencast_stop").read_only is True
        assert cdp_registry.get("cdp.perf").read_only is True

    def test_start_is_not_read_only(self, cdp_registry):
        assert cdp_registry.get("cdp.screencast_start").read_only is False
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest tests/test_cdp_handlers.py -v`
Expected: all PASSED

- [ ] **Step 3: Commit**

```bash
git add tests/test_cdp_handlers.py
git commit -m "test(p2-m4): add screencast_stop, perf, and registration tests"
```

---

### Task 11: ToolContext — add cdp_client field

**Files:**
- Modify: `e2e_agent/tools/context.py`
- Modify: `tests/conftest.py` (update tool_context fixture)

- [ ] **Step 1: Write the failing test**

Add to `tests/test_cdp_handlers.py` (at the top level, not inside a class):

```python
class TestToolContextCdpClient:
    def test_tool_context_has_cdp_client_field(self):
        import dataclasses

        fields = {f.name for f in dataclasses.fields(ToolContext)}
        assert "cdp_client" in fields

    def test_cdp_client_defaults_to_none(
        self, tmp_project, path_policy, network_policy, bus
    ):
        ctx = ToolContext(
            project_root=tmp_project,
            path_policy=path_policy,
            network_policy=network_policy,
            bus=bus,
        )
        assert ctx.cdp_client is None

    def test_cdp_client_set_to_mock(
        self, tmp_project, path_policy, network_policy, bus, mock_cdp
    ):
        ctx = ToolContext(
            project_root=tmp_project,
            path_policy=path_policy,
            network_policy=network_policy,
            bus=bus,
            cdp_client=mock_cdp,
        )
        assert ctx.cdp_client is mock_cdp
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_cdp_handlers.py::TestToolContextCdpClient -v`
Expected: FAIL — `TypeError: ToolContext.__init__() got an unexpected keyword argument 'cdp_client'`

- [ ] **Step 3: Add cdp_client field to ToolContext**

In `e2e_agent/tools/context.py`, add the new field after `correlation_id`:

```python
    cdp_client: Any = None
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_cdp_handlers.py::TestToolContextCdpClient -v`
Expected: all PASSED

- [ ] **Step 5: Run full test suite to check for regressions**

Run: `pytest tests/test_tool_registry.py tests/test_tool_permissions.py tests/test_tool_stubs.py -v`
Expected: all PASSED (cdp_client defaults to None, no existing code affected)

- [ ] **Step 6: Commit**

```bash
git add e2e_agent/tools/context.py tests/test_cdp_handlers.py
git commit -m "feat(p2-m4): add cdp_client field to ToolContext"
```

---

### Task 12: CDP tool permissions — Explorer + Debugger access verification

**Files:**
- Modify: `tests/test_cdp_handlers.py`

- [ ] **Step 1: Write the tests**

Add to `tests/test_cdp_handlers.py`:

```python
from e2e_agent.enums import SubagentRole
from e2e_agent.tools.permissions import is_tool_allowed, tools_for_role, P2_ACTIVE_GROUPS
from e2e_agent.tools.stubs import register_p1_tools


class TestCdpToolPermissions:
    @pytest.fixture
    def full_registry(self) -> ToolRegistry:
        registry = ToolRegistry()
        register_p1_tools(registry)
        register_cdp_screencast_tools(registry)
        return registry

    def test_explorer_can_access_all_cdp_tools(self, full_registry):
        explorer_tools = tools_for_role(
            SubagentRole.EXPLORER, full_registry, active_groups=P2_ACTIVE_GROUPS
        )
        cdp_tools = [t for t in explorer_tools if t.group == ToolGroup.CDP]
        names = {t.name for t in cdp_tools}
        assert "screencast_start" in names
        assert "screencast_stop" in names
        assert "perf" in names

    def test_debugger_can_access_all_cdp_tools(self, full_registry):
        debugger_tools = tools_for_role(
            SubagentRole.DEBUGGER, full_registry, active_groups=P2_ACTIVE_GROUPS
        )
        cdp_tools = [t for t in debugger_tools if t.group == ToolGroup.CDP]
        names = {t.name for t in cdp_tools}
        assert "screencast_start" in names
        assert "screencast_stop" in names
        assert "perf" in names

    def test_author_cannot_access_cdp_tools(self, full_registry):
        author_tools = tools_for_role(
            SubagentRole.AUTHOR, full_registry, active_groups=P2_ACTIVE_GROUPS
        )
        cdp_tools = [t for t in author_tools if t.group == ToolGroup.CDP]
        assert cdp_tools == []

    def test_coordinator_cannot_access_cdp_tools(self, full_registry):
        coord_tools = tools_for_role(
            SubagentRole.COORDINATOR,
            full_registry,
            active_groups=P2_ACTIVE_GROUPS,
        )
        cdp_tools = [t for t in coord_tools if t.group == ToolGroup.CDP]
        assert cdp_tools == []

    def test_p1_and_p2_cdp_tools_coexist(self, full_registry):
        """P1 CDP stubs (console, network, exceptions) coexist with P2 screencast tools."""
        cdp_tools = full_registry.list_group(ToolGroup.CDP)
        names = {t.name for t in cdp_tools}
        assert names == {
            "console", "network", "exceptions",
            "screencast_start", "screencast_stop", "perf",
        }
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest tests/test_cdp_handlers.py::TestCdpToolPermissions -v`
Expected: all PASSED (Explorer and Debugger have `ToolGroup.CDP: None` in ROLE_TOOL_MATRIX)

- [ ] **Step 3: Commit**

```bash
git add tests/test_cdp_handlers.py
git commit -m "test(p2-m4): verify CDP tool permissions for Explorer and Debugger"
```

---

### Task 13: Package exports + __init__.py updates

**Files:**
- Modify: `e2e_agent/cdp/__init__.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_cdp_types.py`:

```python
class TestCdpPackageExports:
    def test_all_public_symbols_importable(self):
        from e2e_agent.cdp import (
            CdpClient,
            FrameBuffer,
            ScreencastConfig,
            ScreencastSession,
            ScreencastStartResult,
            ScreencastStopResult,
            register_cdp_screencast_tools,
        )

        assert CdpClient is not None
        assert FrameBuffer is not None
        assert ScreencastConfig is not None
        assert ScreencastSession is not None
        assert ScreencastStartResult is not None
        assert ScreencastStopResult is not None
        assert register_cdp_screencast_tools is not None

    def test_all_matches_exports(self):
        import e2e_agent.cdp as cdp_mod

        assert hasattr(cdp_mod, "__all__")
        for name in cdp_mod.__all__:
            assert hasattr(cdp_mod, name), f"Missing export: {name}"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_cdp_types.py::TestCdpPackageExports -v`
Expected: FAIL — `ImportError: cannot import name 'FrameBuffer' from 'e2e_agent.cdp'`

- [ ] **Step 3: Update cdp/__init__.py with all exports**

```python
# e2e_agent/cdp/__init__.py
"""CDP screencast: local capture of browser frames (spec section 6.3, 12 Phase 2)."""

from e2e_agent.cdp.frames import FrameBuffer
from e2e_agent.cdp.handlers import register_cdp_screencast_tools
from e2e_agent.cdp.session import ScreencastSession
from e2e_agent.cdp.types import (
    CdpClient,
    ScreencastConfig,
    ScreencastStartResult,
    ScreencastStopResult,
)

__all__ = [
    "CdpClient",
    "FrameBuffer",
    "ScreencastConfig",
    "ScreencastSession",
    "ScreencastStartResult",
    "ScreencastStopResult",
    "register_cdp_screencast_tools",
]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_cdp_types.py::TestCdpPackageExports -v`
Expected: all PASSED

- [ ] **Step 5: Run linter**

Run: `ruff check e2e_agent/cdp/ && ruff format --check e2e_agent/cdp/`
Expected: clean

- [ ] **Step 6: Commit**

```bash
git add e2e_agent/cdp/__init__.py tests/test_cdp_types.py
git commit -m "feat(p2-m4): add CDP package exports"
```

---

### Task 14: Integration test — full screencast lifecycle

**Files:**
- Create: `tests/test_cdp_integration.py`

- [ ] **Step 1: Write the integration test**

```python
# tests/test_cdp_integration.py
"""Integration tests for the CDP screencast lifecycle."""

from __future__ import annotations

import base64
from pathlib import Path

import pytest

from e2e_agent.cdp.handlers import register_cdp_screencast_tools
from e2e_agent.cdp.types import ScreencastConfig
from e2e_agent.enums import ToolGroup
from e2e_agent.events import Event, EventBus, ScreencastFrame
from e2e_agent.tools.context import ToolContext
from e2e_agent.tools.registry import ToolRegistry, call_tool
from e2e_agent.tools.stubs import register_p1_tools


class TestScreencastLifecycle:
    @pytest.mark.asyncio
    async def test_start_capture_frames_stop(
        self, tmp_project, path_policy, network_policy, redactor, mock_cdp
    ):
        """Full lifecycle: start → receive frames → stop → verify events + acks."""
        bus = EventBus(job_id="lifecycle-test", redactor=redactor)
        captured: list[Event] = []
        bus.subscribe(captured.append)

        registry = ToolRegistry()
        register_cdp_screencast_tools(registry)

        ctx = ToolContext(
            project_root=tmp_project,
            path_policy=path_policy,
            network_policy=network_policy,
            bus=bus,
            cdp_client=mock_cdp,
        )

        # Start
        start_tool = registry.get("cdp.screencast_start")
        r_start = await call_tool(
            start_tool, ctx, page_id="page-1", quality=50, max_fps=0.0
        )
        assert r_start.ok is True

        # Simulate 3 frames
        for i in range(3):
            mock_cdp.simulate_frame(
                data_b64=f"frame-{i}",
                session_id=i + 1,
                device_width=800,
                device_height=600,
            )

        # Stop
        stop_tool = registry.get("cdp.screencast_stop")
        r_stop = await call_tool(stop_tool, ctx, page_id="page-1")
        assert r_stop.ok is True
        assert r_stop.value.frames_captured == 3
        assert r_stop.value.frames_dropped == 0

        # Verify events
        frames = [e for e in captured if isinstance(e, ScreencastFrame)]
        assert len(frames) == 3
        assert all(f.page_id == "page-1" for f in frames)
        assert all(f.width == 800 for f in frames)
        assert all(f.height == 600 for f in frames)
        assert all(f.seq > 0 for f in frames)

        # Verify acks sent
        ack_calls = [
            c for c in mock_cdp.calls if c[0] == "Page.screencastFrameAck"
        ]
        assert len(ack_calls) == 3
        assert [c[1]["sessionId"] for c in ack_calls] == [1, 2, 3]

    @pytest.mark.asyncio
    async def test_large_frame_artifact_overflow(
        self, tmp_project, path_policy, network_policy, redactor, mock_cdp
    ):
        """Frames exceeding 32KB are saved to disk artifacts."""
        bus = EventBus(job_id="artifact-test", redactor=redactor)
        captured: list[Event] = []
        bus.subscribe(captured.append)

        registry = ToolRegistry()
        register_cdp_screencast_tools(registry)

        ctx = ToolContext(
            project_root=tmp_project,
            path_policy=path_policy,
            network_policy=network_policy,
            bus=bus,
            cdp_client=mock_cdp,
        )

        start_tool = registry.get("cdp.screencast_start")
        await call_tool(
            start_tool, ctx, page_id="page-1", max_fps=0.0
        )

        # Create a large frame (> 32KB in base64)
        raw_jpeg = b"\xff\xd8\xff\xe0" + b"\x00" * 40_000
        large_b64 = base64.b64encode(raw_jpeg).decode()
        mock_cdp.simulate_frame(data_b64=large_b64, session_id=1)

        # Also send a small frame
        mock_cdp.simulate_frame(data_b64="small", session_id=2)

        stop_tool = registry.get("cdp.screencast_stop")
        await call_tool(stop_tool, ctx, page_id="page-1")

        frames = [e for e in captured if isinstance(e, ScreencastFrame)]
        assert len(frames) == 2

        # Large frame → artifact
        large_frame = frames[0]
        assert large_frame.jpeg_base64 is None
        assert large_frame.artifact_url is not None
        saved = Path(large_frame.artifact_url)
        assert saved.exists()
        assert saved.read_bytes() == raw_jpeg

        # Small frame → inline
        small_frame = frames[1]
        assert small_frame.jpeg_base64 == "small"
        assert small_frame.artifact_url is None

    @pytest.mark.asyncio
    async def test_throttled_frames_dropped(
        self, tmp_project, path_policy, network_policy, redactor, mock_cdp
    ):
        """With max_fps=1, rapid frames should be throttled."""
        bus = EventBus(job_id="throttle-test", redactor=redactor)
        captured: list[Event] = []
        bus.subscribe(captured.append)

        registry = ToolRegistry()
        register_cdp_screencast_tools(registry)

        ctx = ToolContext(
            project_root=tmp_project,
            path_policy=path_policy,
            network_policy=network_policy,
            bus=bus,
            cdp_client=mock_cdp,
        )

        start_tool = registry.get("cdp.screencast_start")
        await call_tool(
            start_tool, ctx, page_id="page-1", max_fps=1.0
        )

        # Rapid-fire 5 frames — only the first should be accepted
        for i in range(5):
            mock_cdp.simulate_frame(data_b64=f"f{i}", session_id=i + 1)

        stop_tool = registry.get("cdp.screencast_stop")
        r = await call_tool(stop_tool, ctx, page_id="page-1")

        assert r.value.frames_captured == 1
        assert r.value.frames_dropped == 4

        frames = [e for e in captured if isinstance(e, ScreencastFrame)]
        assert len(frames) == 1
        assert frames[0].jpeg_base64 == "f0"

    @pytest.mark.asyncio
    async def test_full_registry_with_p1_stubs_and_p2_screencast(
        self, tmp_project, path_policy, network_policy, redactor, mock_cdp
    ):
        """Verify P1 stubs + P2 CDP tools coexist in a full registry."""
        bus = EventBus(job_id="full-reg-test", redactor=redactor)
        registry = ToolRegistry()
        register_p1_tools(registry)
        register_cdp_screencast_tools(registry)

        cdp_tools = registry.list_group(ToolGroup.CDP)
        assert {t.name for t in cdp_tools} == {
            "console",
            "network",
            "exceptions",
            "screencast_start",
            "screencast_stop",
            "perf",
        }

        # P1 tools still registered
        assert registry.get("browser.navigate") is not None
        assert registry.get("source.routes") is not None
        assert registry.get("playwright_runner.run") is not None

    @pytest.mark.asyncio
    async def test_multiple_pages_independent(
        self, tmp_project, path_policy, network_policy, redactor, mock_cdp
    ):
        """Two different page_ids can have independent screencast sessions."""
        bus = EventBus(job_id="multi-page", redactor=redactor)
        captured: list[Event] = []
        bus.subscribe(captured.append)

        cdp1 = mock_cdp  # first page uses the fixture instance
        cdp2 = type(mock_cdp)()  # second page gets a fresh instance

        registry = ToolRegistry()
        register_cdp_screencast_tools(registry)

        ctx1 = ToolContext(
            project_root=tmp_project,
            path_policy=path_policy,
            network_policy=network_policy,
            bus=bus,
            cdp_client=cdp1,
        )
        ctx2 = ToolContext(
            project_root=tmp_project,
            path_policy=path_policy,
            network_policy=network_policy,
            bus=bus,
            cdp_client=cdp2,
        )

        start = registry.get("cdp.screencast_start")
        stop = registry.get("cdp.screencast_stop")

        await call_tool(start, ctx1, page_id="page-A", max_fps=0.0)
        await call_tool(start, ctx2, page_id="page-B", max_fps=0.0)

        cdp1.simulate_frame(data_b64="A-frame")
        cdp2.simulate_frame(data_b64="B-frame")
        cdp2.simulate_frame(data_b64="B-frame-2")

        r_a = await call_tool(stop, ctx1, page_id="page-A")
        r_b = await call_tool(stop, ctx2, page_id="page-B")

        assert r_a.value.frames_captured == 1
        assert r_b.value.frames_captured == 2

        frames = [e for e in captured if isinstance(e, ScreencastFrame)]
        page_a = [f for f in frames if f.page_id == "page-A"]
        page_b = [f for f in frames if f.page_id == "page-B"]
        assert len(page_a) == 1
        assert len(page_b) == 2
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest tests/test_cdp_integration.py -v`
Expected: all PASSED

- [ ] **Step 3: Run full test suite**

Run: `pytest -q`
Expected: all PASSED

- [ ] **Step 4: Run linter**

Run: `ruff check . && ruff format --check .`
Expected: clean

- [ ] **Step 5: Commit**

```bash
git add tests/test_cdp_integration.py
git commit -m "test(p2-m4): add CDP screencast integration tests"
```
