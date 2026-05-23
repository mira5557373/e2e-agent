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
