"""Tests for lighthouse stub parser."""

from e2e_agent.audit.lighthouse import parse_lighthouse
from e2e_agent.audit.types import LighthouseResult


def test_parse_lighthouse_returns_empty():
    result = parse_lighthouse({})
    assert isinstance(result, LighthouseResult)
    assert result.performance_score is None
    assert result.url == ""


def test_parse_lighthouse_ignores_input():
    result = parse_lighthouse({"performance": 95, "url": "http://localhost:3000"})
    assert result.performance_score is None
