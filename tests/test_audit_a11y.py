"""Tests for a11y result parser."""

from __future__ import annotations

from e2e_agent.audit.a11y import extract_axe_json, parse_axe_results
from e2e_agent.audit.types import A11yResult

# --- extract_axe_json ---


def test_extract_axe_json_from_empty():
    assert extract_axe_json("") == {}


def test_extract_axe_json_no_axe_output():
    assert extract_axe_json("1 passed (3s)\nall good") == {}


def test_extract_axe_json_finds_violations_key():
    output = 'some prefix {"violations":[],"passes":[{"id":"a"}],"incomplete":[],"inapplicable":[]} more text'
    result = extract_axe_json(output)
    assert "violations" in result
    assert result["passes"] == [{"id": "a"}]


def test_extract_axe_json_malformed_json():
    output = '{"violations": [broken'
    assert extract_axe_json(output) == {}


# --- parse_axe_results ---


def test_parse_empty_dict():
    result = parse_axe_results({})
    assert isinstance(result, A11yResult)
    assert result.violations == []
    assert result.passes == 0


def test_parse_clean_result():
    raw = {
        "violations": [],
        "passes": [{"id": "a"}, {"id": "b"}],
        "incomplete": [{"id": "c"}],
        "inapplicable": [],
        "url": "http://localhost:3000/",
        "timestamp": "2026-05-23T10:00:00.000Z",
    }
    result = parse_axe_results(raw)
    assert result.violations == []
    assert result.passes == 2
    assert result.incomplete == 1
    assert result.inapplicable == 0
    assert result.url == "http://localhost:3000/"


def test_parse_with_violations():
    raw = {
        "violations": [
            {
                "id": "color-contrast",
                "impact": "serious",
                "description": "Elements must have sufficient color contrast",
                "helpUrl": "https://example.com/help",
                "nodes": [
                    {"target": ["#header > h1"], "html": "<h1>Title</h1>"},
                    {"target": [".subtitle"], "html": "<p class='subtitle'>Sub</p>"},
                ],
            },
            {
                "id": "image-alt",
                "impact": "critical",
                "description": "Images must have alt text",
                "helpUrl": "https://example.com/img-help",
                "nodes": [{"target": ["img.logo"], "html": "<img class='logo'>"}],
            },
        ],
        "passes": [],
        "incomplete": [],
        "inapplicable": [],
        "url": "http://localhost:3000/login",
    }
    result = parse_axe_results(raw)
    assert len(result.violations) == 2
    assert result.violations[0].rule_id == "color-contrast"
    assert result.violations[0].impact == "serious"
    assert result.violations[0].target_selectors == ["#header > h1", ".subtitle"]
    assert result.violations[0].html_snippet == "<h1>Title</h1>"
    assert result.violations[1].rule_id == "image-alt"
    assert result.violations[1].impact == "critical"
    assert result.critical_count == 1


def test_parse_violation_missing_optional_fields():
    raw = {
        "violations": [
            {
                "id": "link-name",
                "impact": "minor",
                "description": "Links must have discernible text",
                "nodes": [],
            },
        ],
        "passes": [],
        "incomplete": [],
        "inapplicable": [],
    }
    result = parse_axe_results(raw)
    assert len(result.violations) == 1
    assert result.violations[0].help_url == ""
    assert result.violations[0].target_selectors == []
    assert result.violations[0].html_snippet == ""


def test_parse_counts_only():
    raw = {
        "violations": [],
        "passes": [{"id": "a"}] * 15,
        "incomplete": [{"id": "b"}] * 3,
        "inapplicable": [{"id": "c"}] * 7,
    }
    result = parse_axe_results(raw)
    assert result.passes == 15
    assert result.incomplete == 3
    assert result.inapplicable == 7
