"""Tests for visual diff parser."""

from e2e_agent.audit.types import VisualResult
from e2e_agent.audit.visual import parse_visual_output

# --- parse_visual_output ---


def test_parse_empty_string():
    result = parse_visual_output("")
    assert isinstance(result, VisualResult)
    assert result.diffs == []


def test_parse_no_visual_output():
    result = parse_visual_output("1 passed (3s)\nno screenshot assertions")
    assert result.diffs == []


def test_parse_new_baseline():
    output = "Error: A snapshot doesn't exist at homepage-desktop.png, writing actual.\n"
    result = parse_visual_output(output)
    assert len(result.diffs) == 1
    assert result.diffs[0].snapshot_name == "homepage-desktop"
    assert result.diffs[0].is_new_baseline is True
    assert result.baselines_created == 1
    assert result.regressions_found == 0


def test_parse_regression():
    output = (
        "Error: Screenshot comparison failed:\n"
        "  Expected: tests/__screenshots__/login-mobile.png\n"
        "  Received: test-results/login-mobile-actual.png\n"
        "  Diff: test-results/login-mobile-diff.png\n"
        "  12345 pixels (ratio 0.0350 of all image pixels) are different.\n"
    )
    result = parse_visual_output(output)
    assert len(result.diffs) == 1
    d = result.diffs[0]
    assert d.snapshot_name == "login-mobile"
    assert d.expected_path == "tests/__screenshots__/login-mobile.png"
    assert d.actual_path == "test-results/login-mobile-actual.png"
    assert d.diff_path == "test-results/login-mobile-diff.png"
    assert d.diff_percentage > 0
    assert d.is_new_baseline is False
    assert result.regressions_found == 1


def test_parse_multiple_diffs():
    output = (
        "Error: A snapshot doesn't exist at new-page.png, writing actual.\n"
        "Error: Screenshot comparison failed:\n"
        "  Expected: tests/__screenshots__/home.png\n"
        "  Received: test-results/home-actual.png\n"
        "  Diff: test-results/home-diff.png\n"
        "  500 pixels (ratio 0.0100 of all image pixels) are different.\n"
    )
    result = parse_visual_output(output)
    assert len(result.diffs) == 2
    assert result.baselines_created == 1
    assert result.regressions_found == 1


def test_parse_ratio_to_percentage():
    output = (
        "Error: Screenshot comparison failed:\n"
        "  Expected: tests/__screenshots__/page.png\n"
        "  Received: test-results/page-actual.png\n"
        "  Diff: test-results/page-diff.png\n"
        "  100 pixels (ratio 0.1500 of all image pixels) are different.\n"
    )
    result = parse_visual_output(output)
    assert abs(result.diffs[0].diff_percentage - 15.0) < 0.01
