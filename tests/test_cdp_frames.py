# tests/test_cdp_frames.py (first section — ScreencastFrame event tests)
"""Tests for ScreencastFrame event and FrameBuffer."""

from __future__ import annotations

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
