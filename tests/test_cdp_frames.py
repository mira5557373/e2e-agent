# tests/test_cdp_frames.py (first section — ScreencastFrame event tests)
"""Tests for ScreencastFrame event and FrameBuffer."""

from __future__ import annotations

import base64
from pathlib import Path

import pytest

from e2e_agent.cdp.frames import FrameBuffer
from e2e_agent.events import Event, EventBus, ScreencastFrame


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


# ---------------------------------------------------------------------------
# FrameBuffer tests
# ---------------------------------------------------------------------------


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
        buf = FrameBuffer(max_inline_bytes=10, artifact_dir=tmp_path / "screencast")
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

    def test_png_extension_used_when_configured(self, tmp_path: Path):
        buf = FrameBuffer(max_inline_bytes=5, artifact_dir=tmp_path, file_ext=".png")
        raw = b"\x89PNG" + b"\x00" * 10
        buf.accept(base64.b64encode(raw).decode(), now=0.0)
        saved = list(tmp_path.iterdir())
        assert len(saved) == 1
        assert saved[0].suffix == ".png"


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


class TestFrameBufferDynamicFps:
    def test_set_max_fps_changes_throttle_interval(self):
        """set_max_fps updates the minimum interval between accepted frames."""
        buf = FrameBuffer(max_fps=2.0)
        assert buf._min_interval == pytest.approx(0.5)

        buf.set_max_fps(10.0)
        assert buf._min_interval == pytest.approx(0.1)

    def test_set_max_fps_zero_disables_throttle(self):
        """set_max_fps(0) sets interval to 0, accepting all frames."""
        buf = FrameBuffer(max_fps=10.0)
        buf.set_max_fps(0)
        assert buf._min_interval == 0.0

    def test_set_max_fps_affects_should_accept(self):
        """After set_max_fps, should_accept uses the new interval."""
        buf = FrameBuffer(max_fps=1.0)  # 1 FPS = 1.0s interval
        buf.accept("AAAA", now=0.0)

        # At 0.5s: too early for 1 FPS
        assert not buf.should_accept(now=0.5)

        # Change to 5 FPS = 0.2s interval
        buf.set_max_fps(5.0)

        # At 0.5s: now OK for 5 FPS (0.5 > 0.2)
        assert buf.should_accept(now=0.5)
