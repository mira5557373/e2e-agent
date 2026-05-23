"""Tests for RunContext, ConfirmationRequired, and related components."""

from e2e_agent.events import ConfirmationRequired, EventBus


class TestConfirmationRequired:
    def test_default_fields(self):
        evt = ConfirmationRequired(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="warn",
        )
        assert evt.prompt == ""
        assert evt.options == ["stop", "continue"]
        assert evt.default == "stop"
        assert evt.timeout_ms == 30_000

    def test_custom_fields(self):
        evt = ConfirmationRequired(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="warn",
            prompt="Budget exceeded. Continue?",
            options=["stop", "continue", "topup"],
            default="continue",
            timeout_ms=60_000,
        )
        assert evt.prompt == "Budget exceeded. Continue?"
        assert evt.options == ["stop", "continue", "topup"]
        assert evt.default == "continue"
        assert evt.timeout_ms == 60_000

    def test_emitted_through_bus(self, bus: EventBus):
        captured = []
        bus.subscribe(lambda e: captured.append(e))

        bus.emit(
            ConfirmationRequired(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="coordinator",
                timestamp=0.0,
                level="warn",
                prompt="Continue?",
            )
        )

        assert len(captured) == 1
        assert isinstance(captured[0], ConfirmationRequired)
        assert captured[0].prompt == "Continue?"
        assert captured[0].job_id == "job_test"
