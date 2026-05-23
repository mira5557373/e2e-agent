# P2.M2 Dimensions Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Activate the three test dimensions (multiple viewports, visual regression, a11y assertions) that are currently scaffolded but dormant in P1. Add the `audit.*` tool group, wire dimension flags through Coordinator -> Author -> Debugger, implement post-green audit analysis with structured result types and events, and update budgets for all-3-dims mode.

**Architecture:** The Author already generates viewport-parameterized tests, a11y assertions, and visual snapshot assertions via `template.py` -- but the dimension config flags (`visual_regression`, `a11y`) are never passed from `CoordinatorConfig` to `AuthorConfig`. This milestone: (1) creates an `e2e_agent/audit/` package with structured result types and parsers for axe-core and Playwright visual diff output, (2) adds `A11yReport`, `VisualRegression`, and `LighthouseReport` events per spec section 7.2, (3) registers audit tool stubs and makes `tools_for_role` dimension-aware, (4) wires dimension flags through the full Coordinator -> Author -> Debugger pipeline, (5) adds a post-green audit phase to the Debugger, (6) surfaces audit results through CLI output, skill digest, and RunReport artifacts, and (7) updates `default_config_dict` to P2 all-3-dims defaults per spec section 12.

**Known architectural limitations (deferred beyond P2.M2):**
- Visual assertion failures (`toHaveScreenshot()` diffs) are classified as ASSERTION_MISMATCH in the Debugger loop. A dedicated visual-regression classifier signal and short-circuit (report as VisualRegression event rather than attempting fix) requires Debugger classifier changes deferred to P2 integration.
- First-run baseline creation (`--update-snapshots`) is not yet wired into the runner. The runner executor needs a baseline creation mode for visual regression tests.
- Viewport-specific failure retry (spec section 5.3: "try alternate selectors at the failing viewport") requires per-viewport classifier context, deferred to P2 integration.
- A11y `disableRules` insertion for known false positives (spec section 5.3) requires configurable strictness, deferred to P2 integration.

**Tech Stack:** Python 3.11+, dataclasses (stdlib), re (stdlib), existing e2e_agent types/enums/events/config/tools/author/debugger/coordinator/cli.

---

## File Structure

```
e2e_agent/
  audit/
    __init__.py                  -- CREATE: package exports
    types.py                     -- CREATE: A11yViolation, A11yResult, VisualDiff, VisualResult, AuditSummary
    a11y.py                      -- CREATE: parse_axe_results, extract_axe_json, count_by_impact
    visual.py                    -- CREATE: parse_visual_output, detect regressions
    lighthouse.py                -- CREATE: stub LighthouseResult, parse_lighthouse (noop)
  events.py                      -- MODIFY: add A11yReport, VisualRegression, LighthouseReport events
  types.py                       -- MODIFY: add audit URL fields to RunArtifacts
  tools/
    stubs.py                     -- MODIFY: add audit tool stubs, register_audit_tools()
    permissions.py               -- MODIFY: add P2_ACTIVE_GROUPS including AUDIT
  debugger/
    types.py                     -- MODIFY: add a11y/visual_regression flags to DebuggerConfig, audit_results to DebuggerResult
    session.py                   -- MODIFY: post-green audit phase
  coordinator/
    types.py                     -- MODIFY: add visual_regression, a11y to CoordinatorConfig
    session.py                   -- MODIFY: pass dimension flags to _build_author, _build_debugger
    results.py                   -- MODIFY: include audit fields in RunReport artifacts
  cli/
    run_cmd.py                   -- MODIFY: pass visual_regression, a11y in build_coordinator_config
    output.py                    -- MODIFY: format A11yReport, VisualRegression events
  skill/
    digest.py                    -- MODIFY: add audit events to CHAT_VISIBLE_TYPES + format_for_chat
  config.py                      -- MODIFY: update default_config_dict for P2 dims-on, add all_dims_budget_defaults
  __init__.py                    -- MODIFY: export new audit types

tests/
  test_audit_types.py            -- CREATE: audit result type tests
  test_audit_a11y.py             -- CREATE: a11y parser tests
  test_audit_visual.py           -- CREATE: visual parser tests
  test_audit_lighthouse.py       -- CREATE: lighthouse stub tests
  test_audit_events.py           -- CREATE: audit event tests
  test_audit_tools.py            -- CREATE: audit tool stub + permissions tests
  test_dimensions_debugger.py    -- CREATE: debugger audit phase tests
  test_dimensions_coordinator.py -- CREATE: coordinator dimension wiring tests
  test_dimensions_cli.py         -- CREATE: CLI dimension config wiring tests
  test_dimensions_integration.py -- CREATE: end-to-end audit pipeline tests
```

---

### Task 1: Audit result types

**Files:**
- Create: `e2e_agent/audit/__init__.py`
- Create: `e2e_agent/audit/types.py`
- Create: `tests/test_audit_types.py`

Defines the structured result types for all three audit dimensions. These are internal dataclasses (not pydantic) per project convention.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_audit_types.py`:

```python
"""Tests for audit result types."""

from dataclasses import fields

from e2e_agent.audit.types import (
    A11yResult,
    A11yViolation,
    AuditSummary,
    LighthouseResult,
    VisualDiff,
    VisualResult,
)


# --- A11yViolation ---


def test_a11y_violation_fields():
    v = A11yViolation(
        rule_id="color-contrast",
        impact="serious",
        description="Elements must have sufficient color contrast",
        help_url="https://dequeuniversity.com/rules/axe/4.4/color-contrast",
        target_selectors=["#header > h1"],
        html_snippet="<h1>Title</h1>",
    )
    assert v.rule_id == "color-contrast"
    assert v.impact == "serious"
    assert v.target_selectors == ["#header > h1"]


def test_a11y_violation_defaults():
    v = A11yViolation(
        rule_id="image-alt",
        impact="critical",
        description="Images must have alt text",
    )
    assert v.help_url == ""
    assert v.target_selectors == []
    assert v.html_snippet == ""


# --- A11yResult ---


def test_a11y_result_fields():
    r = A11yResult(
        violations=[
            A11yViolation(
                rule_id="color-contrast",
                impact="serious",
                description="contrast",
            )
        ],
        passes=10,
        incomplete=1,
        inapplicable=5,
        url="http://localhost:3000/",
    )
    assert len(r.violations) == 1
    assert r.passes == 10
    assert r.url == "http://localhost:3000/"
    assert r.timestamp == 0.0


def test_a11y_result_critical_count():
    r = A11yResult(
        violations=[
            A11yViolation(rule_id="a", impact="critical", description="d1"),
            A11yViolation(rule_id="b", impact="serious", description="d2"),
            A11yViolation(rule_id="c", impact="critical", description="d3"),
        ],
    )
    assert r.critical_count == 2


def test_a11y_result_empty():
    r = A11yResult()
    assert r.violations == []
    assert r.passes == 0
    assert r.critical_count == 0


# --- VisualDiff ---


def test_visual_diff_fields():
    d = VisualDiff(
        snapshot_name="homepage-desktop",
        actual_path="/tmp/actual.png",
        diff_percentage=2.5,
    )
    assert d.snapshot_name == "homepage-desktop"
    assert d.expected_path is None
    assert d.diff_path is None
    assert d.is_new_baseline is False


def test_visual_diff_new_baseline():
    d = VisualDiff(
        snapshot_name="login-mobile",
        actual_path="/tmp/actual.png",
        diff_percentage=0.0,
        is_new_baseline=True,
    )
    assert d.is_new_baseline is True


# --- VisualResult ---


def test_visual_result_fields():
    r = VisualResult(
        diffs=[
            VisualDiff(
                snapshot_name="home",
                actual_path="/tmp/a.png",
                diff_percentage=1.0,
            ),
            VisualDiff(
                snapshot_name="new",
                actual_path="/tmp/b.png",
                diff_percentage=0.0,
                is_new_baseline=True,
            ),
        ],
    )
    assert r.baselines_created == 1
    assert r.regressions_found == 1


def test_visual_result_empty():
    r = VisualResult()
    assert r.diffs == []
    assert r.baselines_created == 0
    assert r.regressions_found == 0


# --- LighthouseResult ---


def test_lighthouse_result_fields():
    r = LighthouseResult(
        performance_score=95.0,
        accessibility_score=88.0,
        best_practices_score=100.0,
        seo_score=92.0,
        url="http://localhost:3000/",
    )
    assert r.performance_score == 95.0
    assert r.url == "http://localhost:3000/"


def test_lighthouse_result_defaults():
    r = LighthouseResult()
    assert r.performance_score is None
    assert r.url == ""


# --- AuditSummary ---


def test_audit_summary_defaults():
    s = AuditSummary()
    assert s.a11y is None
    assert s.visual is None
    assert s.lighthouse is None


def test_audit_summary_has_results():
    s = AuditSummary(a11y=A11yResult(), visual=VisualResult())
    assert s.a11y is not None
    assert s.visual is not None
    assert s.lighthouse is None


def test_audit_summary_has_findings_empty():
    s = AuditSummary()
    assert s.has_findings is False


def test_audit_summary_has_findings_with_a11y():
    s = AuditSummary(
        a11y=A11yResult(
            violations=[A11yViolation(rule_id="x", impact="minor", description="d")]
        ),
    )
    assert s.has_findings is True


def test_audit_summary_has_findings_with_visual():
    s = AuditSummary(
        visual=VisualResult(
            diffs=[
                VisualDiff(
                    snapshot_name="s", actual_path="/tmp/a.png", diff_percentage=1.0
                )
            ],
        ),
    )
    assert s.has_findings is True
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_audit_types.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'e2e_agent.audit'`

- [ ] **Step 3: Write minimal implementation**

Create `e2e_agent/audit/__init__.py`:

```python
"""Audit tools: a11y, visual regression, lighthouse (spec section 6.3)."""
```

Create `e2e_agent/audit/types.py`:

```python
"""Structured result types for audit dimensions (spec section 6.3, 7.2)."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class A11yViolation:
    rule_id: str
    impact: str
    description: str
    help_url: str = ""
    target_selectors: list[str] = field(default_factory=list)
    html_snippet: str = ""


@dataclass
class A11yResult:
    violations: list[A11yViolation] = field(default_factory=list)
    passes: int = 0
    incomplete: int = 0
    inapplicable: int = 0
    url: str = ""
    timestamp: float = 0.0

    @property
    def critical_count(self) -> int:
        return sum(1 for v in self.violations if v.impact == "critical")


@dataclass
class VisualDiff:
    snapshot_name: str
    actual_path: str
    diff_percentage: float
    expected_path: str | None = None
    diff_path: str | None = None
    is_new_baseline: bool = False


@dataclass
class VisualResult:
    diffs: list[VisualDiff] = field(default_factory=list)

    @property
    def baselines_created(self) -> int:
        return sum(1 for d in self.diffs if d.is_new_baseline)

    @property
    def regressions_found(self) -> int:
        return sum(1 for d in self.diffs if not d.is_new_baseline and d.diff_percentage > 0)


@dataclass
class LighthouseResult:
    performance_score: float | None = None
    accessibility_score: float | None = None
    best_practices_score: float | None = None
    seo_score: float | None = None
    url: str = ""


@dataclass
class AuditSummary:
    a11y: A11yResult | None = None
    visual: VisualResult | None = None
    lighthouse: LighthouseResult | None = None

    @property
    def has_findings(self) -> bool:
        if self.a11y and self.a11y.violations:
            return True
        if self.visual and self.visual.regressions_found > 0:
            return True
        return False
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_audit_types.py -v`
Expected: all PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/audit/ tests/test_audit_types.py && ruff format --check e2e_agent/audit/ tests/test_audit_types.py
git add e2e_agent/audit/__init__.py e2e_agent/audit/types.py tests/test_audit_types.py
git commit -m "feat(p2-m2): add audit result types for a11y, visual regression, lighthouse"
```

---

### Task 2: Audit events

**Files:**
- Modify: `e2e_agent/events.py`
- Create: `tests/test_audit_events.py`

Add the three audit events from spec section 7.2: `A11yReport`, `VisualRegression`, `LighthouseReport`. These are emitted by the Debugger after post-green audit analysis.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_audit_events.py`:

```python
"""Tests for audit event types (spec section 7.2)."""

from e2e_agent.events import (
    A11yReport,
    Event,
    EventBus,
    LighthouseReport,
    VisualRegression,
)


def _bus() -> EventBus:
    return EventBus(job_id="test-job")


# --- A11yReport ---


def test_a11y_report_is_event():
    assert issubclass(A11yReport, Event)


def test_a11y_report_fields():
    e = A11yReport(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id="f1",
        subagent="debugger",
        timestamp=0.0,
        level="info",
        violations=3,
        critical=1,
        link="https://example.com/report",
    )
    assert e.violations == 3
    assert e.critical == 1
    assert e.link == "https://example.com/report"


def test_a11y_report_defaults():
    e = A11yReport(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id=None,
        subagent=None,
        timestamp=0.0,
        level="info",
    )
    assert e.violations == 0
    assert e.critical == 0
    assert e.link == ""


def test_a11y_report_emittable():
    bus = _bus()
    events = []
    bus.subscribe(events.append)
    e = bus.emit(
        A11yReport(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id="f1",
            subagent="debugger",
            timestamp=0.0,
            level="info",
            violations=2,
            critical=0,
        )
    )
    assert len(events) == 1
    assert isinstance(events[0], A11yReport)
    assert e.seq == 1


# --- VisualRegression ---


def test_visual_regression_is_event():
    assert issubclass(VisualRegression, Event)


def test_visual_regression_fields():
    e = VisualRegression(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id="f1",
        subagent="debugger",
        timestamp=0.0,
        level="warn",
        new=2,
        changed=1,
        link="https://example.com/diffs",
    )
    assert e.new == 2
    assert e.changed == 1
    assert e.link == "https://example.com/diffs"


def test_visual_regression_defaults():
    e = VisualRegression(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id=None,
        subagent=None,
        timestamp=0.0,
        level="info",
    )
    assert e.new == 0
    assert e.changed == 0
    assert e.link == ""


def test_visual_regression_emittable():
    bus = _bus()
    events = []
    bus.subscribe(events.append)
    bus.emit(
        VisualRegression(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id="f1",
            subagent="debugger",
            timestamp=0.0,
            level="warn",
            new=1,
            changed=0,
        )
    )
    assert len(events) == 1
    assert isinstance(events[0], VisualRegression)


# --- LighthouseReport ---


def test_lighthouse_report_is_event():
    assert issubclass(LighthouseReport, Event)


def test_lighthouse_report_fields():
    e = LighthouseReport(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id="f1",
        subagent="debugger",
        timestamp=0.0,
        level="info",
        summary="perf=95, a11y=88",
        link="https://example.com/lh",
    )
    assert e.summary == "perf=95, a11y=88"
    assert e.link == "https://example.com/lh"


def test_lighthouse_report_defaults():
    e = LighthouseReport(
        event_id="",
        seq=0,
        parent_event_id=None,
        job_id="",
        flow_id=None,
        subagent=None,
        timestamp=0.0,
        level="info",
    )
    assert e.summary == ""
    assert e.link == ""
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_audit_events.py -v`
Expected: FAIL with `ImportError: cannot import name 'A11yReport' from 'e2e_agent.events'`

- [ ] **Step 3: Write minimal implementation**

Add to `e2e_agent/events.py` after the `ConfirmationRequired` class (before the `logger` line):

```python
@dataclass
class A11yReport(Event):
    """Emitted after a11y audit with axe-core results (spec section 7.2)."""

    violations: int = 0
    critical: int = 0
    link: str = ""


@dataclass
class VisualRegression(Event):
    """Emitted after visual baseline comparison (spec section 7.2)."""

    new: int = 0
    changed: int = 0
    link: str = ""


@dataclass
class LighthouseReport(Event):
    """Emitted after Lighthouse audit (spec section 7.2, off by default)."""

    summary: str = ""
    link: str = ""
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_audit_events.py -v`
Expected: all PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/events.py tests/test_audit_events.py && ruff format --check e2e_agent/events.py tests/test_audit_events.py
git add e2e_agent/events.py tests/test_audit_events.py
git commit -m "feat(p2-m2): add A11yReport, VisualRegression, LighthouseReport events"
```

---

### Task 3: A11y result parser

**Files:**
- Create: `e2e_agent/audit/a11y.py`
- Create: `tests/test_audit_a11y.py`

Parses axe-core JSON output (as extracted from Playwright test stdout) into structured `A11yResult`. Includes `extract_axe_json` that attempts to find axe-core JSON in test output. Used by the Debugger audit phase.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_audit_a11y.py`:

```python
"""Tests for a11y result parser."""

from e2e_agent.audit.a11y import extract_axe_json, parse_axe_results
from e2e_agent.audit.types import A11yResult, A11yViolation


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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_audit_a11y.py -v`
Expected: FAIL with `ImportError: cannot import name 'parse_axe_results' from 'e2e_agent.audit.a11y'`

- [ ] **Step 3: Write minimal implementation**

Create `e2e_agent/audit/a11y.py`:

```python
"""Parse axe-core results into structured A11yResult."""

from __future__ import annotations

import json
import re
from typing import Any

from e2e_agent.audit.types import A11yResult, A11yViolation

_AXE_JSON_RE = re.compile(r'\{[^{}]*"violations"\s*:\s*\[.*?\]\s*[,}]', re.DOTALL)


def extract_axe_json(output: str) -> dict[str, Any]:
    """Best-effort extraction of axe-core JSON from test output."""
    for match in _AXE_JSON_RE.finditer(output):
        start = match.start()
        depth = 0
        for i in range(start, len(output)):
            if output[i] == "{":
                depth += 1
            elif output[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(output[start : i + 1])
                    except (json.JSONDecodeError, ValueError):
                        break
    return {}


def parse_axe_results(raw: dict[str, Any]) -> A11yResult:
    """Parse an axe-core results dict into an A11yResult."""
    violations = [_parse_violation(v) for v in raw.get("violations", [])]
    return A11yResult(
        violations=violations,
        passes=len(raw.get("passes", [])),
        incomplete=len(raw.get("incomplete", [])),
        inapplicable=len(raw.get("inapplicable", [])),
        url=raw.get("url", ""),
    )


def _parse_violation(raw: dict[str, Any]) -> A11yViolation:
    nodes = raw.get("nodes", [])
    targets: list[str] = []
    first_html = ""
    for node in nodes:
        for selector in node.get("target", []):
            if isinstance(selector, str):
                targets.append(selector)
        if not first_html and "html" in node:
            first_html = node["html"]
    return A11yViolation(
        rule_id=raw.get("id", ""),
        impact=raw.get("impact", ""),
        description=raw.get("description", ""),
        help_url=raw.get("helpUrl", ""),
        target_selectors=targets,
        html_snippet=first_html,
    )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_audit_a11y.py -v`
Expected: all PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/audit/a11y.py tests/test_audit_a11y.py && ruff format --check e2e_agent/audit/a11y.py tests/test_audit_a11y.py
git add e2e_agent/audit/a11y.py tests/test_audit_a11y.py
git commit -m "feat(p2-m2): add a11y result parser for axe-core output"
```

---

### Task 4: Visual diff parser

**Files:**
- Create: `e2e_agent/audit/visual.py`
- Create: `tests/test_audit_visual.py`

Parses Playwright visual comparison output (from `toHaveScreenshot` assertions) into structured `VisualResult`. Extracts snapshot names, diff percentages, and detects new baselines vs regressions.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_audit_visual.py`:

```python
"""Tests for visual diff parser."""

from e2e_agent.audit.types import VisualDiff, VisualResult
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
    output = (
        "Error: A snapshot doesn't exist at "
        "homepage-desktop.png, writing actual.\n"
    )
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_audit_visual.py -v`
Expected: FAIL with `ImportError: cannot import name 'parse_visual_output' from 'e2e_agent.audit.visual'`

- [ ] **Step 3: Write minimal implementation**

Create `e2e_agent/audit/visual.py`:

```python
"""Parse Playwright visual comparison output into structured VisualResult."""

from __future__ import annotations

import re

from e2e_agent.audit.types import VisualDiff, VisualResult

_NEW_BASELINE_RE = re.compile(
    r"snapshot doesn't exist at (\S+?)\.png, writing actual"
)
_COMPARISON_BLOCK_RE = re.compile(
    r"Screenshot comparison failed:\s*\n"
    r"\s*Expected:\s*(\S+)\s*\n"
    r"\s*Received:\s*(\S+)\s*\n"
    r"\s*Diff:\s*(\S+)\s*\n"
    r"\s*\d+ pixels \(ratio ([\d.]+) of all image pixels\)",
    re.MULTILINE,
)


def parse_visual_output(output: str) -> VisualResult:
    """Parse Playwright toHaveScreenshot output into a VisualResult."""
    diffs: list[VisualDiff] = []

    for m in _NEW_BASELINE_RE.finditer(output):
        name = m.group(1).rsplit("/", 1)[-1]
        diffs.append(
            VisualDiff(
                snapshot_name=name,
                actual_path="",
                diff_percentage=0.0,
                is_new_baseline=True,
            )
        )

    for m in _COMPARISON_BLOCK_RE.finditer(output):
        expected, actual, diff_path, ratio_str = m.groups()
        name = _extract_snapshot_name(expected)
        diff_pct = float(ratio_str) * 100.0
        diffs.append(
            VisualDiff(
                snapshot_name=name,
                expected_path=expected,
                actual_path=actual,
                diff_path=diff_path,
                diff_percentage=diff_pct,
                is_new_baseline=False,
            )
        )

    return VisualResult(diffs=diffs)


def _extract_snapshot_name(path: str) -> str:
    """Extract the snapshot name from a path like tests/__screenshots__/name.png."""
    basename = path.rsplit("/", 1)[-1]
    if basename.endswith(".png"):
        basename = basename[:-4]
    return basename
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_audit_visual.py -v`
Expected: all PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/audit/visual.py tests/test_audit_visual.py && ruff format --check e2e_agent/audit/visual.py tests/test_audit_visual.py
git add e2e_agent/audit/visual.py tests/test_audit_visual.py
git commit -m "feat(p2-m2): add visual diff parser for Playwright screenshot output"
```

---

### Task 5: Lighthouse stub

**Files:**
- Create: `e2e_agent/audit/lighthouse.py`
- Create: `tests/test_audit_lighthouse.py`

Lighthouse is off by default in P2 (spec section 12). This task adds a stub parser that returns an empty result. The real implementation comes when the Chrome DevTools MCP tool is wired up.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_audit_lighthouse.py`:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_audit_lighthouse.py -v`
Expected: FAIL with `ImportError: cannot import name 'parse_lighthouse' from 'e2e_agent.audit.lighthouse'`

- [ ] **Step 3: Write minimal implementation**

Create `e2e_agent/audit/lighthouse.py`:

```python
"""Lighthouse audit stub (off by default in P2, spec section 12)."""

from __future__ import annotations

from typing import Any

from e2e_agent.audit.types import LighthouseResult


def parse_lighthouse(raw: dict[str, Any]) -> LighthouseResult:
    """Stub: returns an empty LighthouseResult. Real impl deferred."""
    return LighthouseResult()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_audit_lighthouse.py -v`
Expected: all PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/audit/lighthouse.py tests/test_audit_lighthouse.py && ruff format --check e2e_agent/audit/lighthouse.py tests/test_audit_lighthouse.py
git add e2e_agent/audit/lighthouse.py tests/test_audit_lighthouse.py
git commit -m "feat(p2-m2): add lighthouse audit stub parser"
```

---

### Task 6: Audit package exports

**Files:**
- Modify: `e2e_agent/audit/__init__.py`

Update the audit package init to export all public symbols from the submodules, following the pattern used by other packages (e.g., `e2e_agent/knowledge/__init__.py`).

- [ ] **Step 1: Write the failing test**

Add to `tests/test_audit_types.py` at the end:

```python
# --- Package exports ---


def test_audit_package_exports():
    from e2e_agent.audit import (
        A11yResult,
        A11yViolation,
        AuditSummary,
        LighthouseResult,
        VisualDiff,
        VisualResult,
        parse_axe_results,
        parse_lighthouse,
        parse_visual_output,
    )
    assert A11yViolation is not None
    assert A11yResult is not None
    assert VisualDiff is not None
    assert VisualResult is not None
    assert LighthouseResult is not None
    assert AuditSummary is not None
    assert parse_axe_results is not None
    assert parse_visual_output is not None
    assert parse_lighthouse is not None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_audit_types.py::test_audit_package_exports -v`
Expected: FAIL with `ImportError`

- [ ] **Step 3: Write minimal implementation**

Update `e2e_agent/audit/__init__.py`:

```python
"""Audit tools: a11y, visual regression, lighthouse (spec section 6.3)."""

from e2e_agent.audit.a11y import extract_axe_json, parse_axe_results
from e2e_agent.audit.lighthouse import parse_lighthouse
from e2e_agent.audit.types import (
    A11yResult,
    A11yViolation,
    AuditSummary,
    LighthouseResult,
    VisualDiff,
    VisualResult,
)
from e2e_agent.audit.visual import parse_visual_output

__all__ = [
    "A11yResult",
    "A11yViolation",
    "AuditSummary",
    "LighthouseResult",
    "VisualDiff",
    "VisualResult",
    "extract_axe_json",
    "parse_axe_results",
    "parse_lighthouse",
    "parse_visual_output",
]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_audit_types.py -v`
Expected: all PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/audit/__init__.py && ruff format --check e2e_agent/audit/__init__.py
git add e2e_agent/audit/__init__.py
git commit -m "feat(p2-m2): add audit package exports"
```

---

### Task 7: Audit tool stubs and P2 active groups

**Files:**
- Modify: `e2e_agent/tools/stubs.py`
- Modify: `e2e_agent/tools/permissions.py`
- Create: `tests/test_audit_tools.py`

Register `audit.a11y_axe`, `audit.visual_baseline`, `audit.lighthouse` as tool stubs. Add `P2_ACTIVE_GROUPS` that includes `ToolGroup.AUDIT`. The existing `tools_for_role` already accepts an `active_groups` parameter, so we just need to define the P2 group set.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_audit_tools.py`:

```python
"""Tests for audit tool stubs and P2 active groups."""

from e2e_agent.enums import SubagentRole, ToolGroup
from e2e_agent.tools.permissions import (
    P2_ACTIVE_GROUPS,
    is_tool_allowed,
    tools_for_role,
)
from e2e_agent.tools.registry import ToolRegistry
from e2e_agent.tools.stubs import AUDIT_TOOL_STUBS, register_audit_tools, register_p1_tools


# --- AUDIT_TOOL_STUBS ---


def test_audit_stubs_count():
    assert len(AUDIT_TOOL_STUBS) == 3


def test_audit_stubs_names():
    names = {s.name for s in AUDIT_TOOL_STUBS}
    assert names == {"a11y_axe", "visual_baseline", "lighthouse"}


def test_audit_stubs_group():
    for stub in AUDIT_TOOL_STUBS:
        assert stub.group == ToolGroup.AUDIT


def test_audit_stubs_timeout():
    for stub in AUDIT_TOOL_STUBS:
        assert stub.timeout_s == 120.0


def test_audit_stubs_not_implemented():
    import pytest

    for stub in AUDIT_TOOL_STUBS:
        with pytest.raises(NotImplementedError):
            stub.handler(None)


# --- register_audit_tools ---


def test_register_audit_tools():
    registry = ToolRegistry()
    register_audit_tools(registry)
    audit_tools = registry.list_group(ToolGroup.AUDIT)
    assert len(audit_tools) == 3


def test_register_audit_tools_with_p1():
    registry = ToolRegistry()
    register_p1_tools(registry)
    register_audit_tools(registry)
    all_tools = registry.list_all()
    audit_count = sum(1 for t in all_tools if t.group == ToolGroup.AUDIT)
    assert audit_count == 3


# --- P2_ACTIVE_GROUPS ---


def test_p2_active_groups_includes_audit():
    assert ToolGroup.AUDIT in P2_ACTIVE_GROUPS


def test_p2_active_groups_superset_of_p1():
    from e2e_agent.tools.permissions import P1_ACTIVE_GROUPS

    assert P1_ACTIVE_GROUPS.issubset(P2_ACTIVE_GROUPS)


# --- Debugger sees audit tools with P2 groups ---


def test_debugger_sees_audit_tools_with_p2_groups():
    registry = ToolRegistry()
    register_p1_tools(registry)
    register_audit_tools(registry)
    debugger_tools = tools_for_role(
        SubagentRole.DEBUGGER, registry, active_groups=P2_ACTIVE_GROUPS
    )
    audit_names = {t.name for t in debugger_tools if t.group == ToolGroup.AUDIT}
    assert audit_names == {"a11y_axe", "visual_baseline", "lighthouse"}


def test_debugger_no_audit_tools_with_p1_groups():
    from e2e_agent.tools.permissions import P1_ACTIVE_GROUPS

    registry = ToolRegistry()
    register_p1_tools(registry)
    register_audit_tools(registry)
    debugger_tools = tools_for_role(
        SubagentRole.DEBUGGER, registry, active_groups=P1_ACTIVE_GROUPS
    )
    audit_names = {t.name for t in debugger_tools if t.group == ToolGroup.AUDIT}
    assert audit_names == set()


def test_author_no_audit_tools():
    registry = ToolRegistry()
    register_p1_tools(registry)
    register_audit_tools(registry)
    author_tools = tools_for_role(
        SubagentRole.AUTHOR, registry, active_groups=P2_ACTIVE_GROUPS
    )
    audit_names = {t.name for t in author_tools if t.group == ToolGroup.AUDIT}
    assert audit_names == set()


def test_explorer_no_audit_tools():
    registry = ToolRegistry()
    register_p1_tools(registry)
    register_audit_tools(registry)
    explorer_tools = tools_for_role(
        SubagentRole.EXPLORER, registry, active_groups=P2_ACTIVE_GROUPS
    )
    audit_names = {t.name for t in explorer_tools if t.group == ToolGroup.AUDIT}
    assert audit_names == set()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_audit_tools.py -v`
Expected: FAIL with `ImportError: cannot import name 'AUDIT_TOOL_STUBS' from 'e2e_agent.tools.stubs'`

- [ ] **Step 3: Write minimal implementation**

Add to `e2e_agent/tools/stubs.py` after the `P1_TOOL_STUBS` list:

```python
AUDIT_TOOL_STUBS: list[ToolDef] = [
    _stub("a11y_axe", ToolGroup.AUDIT, read_only=True),
    _stub("visual_baseline", ToolGroup.AUDIT, read_only=True),
    _stub("lighthouse", ToolGroup.AUDIT, read_only=True),
]


def register_audit_tools(registry: ToolRegistry) -> None:
    """Register P2 audit tool stubs into a ToolRegistry."""
    for stub in AUDIT_TOOL_STUBS:
        registry.register(stub)
```

Add to `e2e_agent/tools/permissions.py` after `P1_ACTIVE_GROUPS`:

```python
P2_ACTIVE_GROUPS: frozenset[ToolGroup] = P1_ACTIVE_GROUPS | frozenset(
    {ToolGroup.AUDIT}
)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_audit_tools.py -v`
Expected: all PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/tools/stubs.py e2e_agent/tools/permissions.py tests/test_audit_tools.py && ruff format --check e2e_agent/tools/stubs.py e2e_agent/tools/permissions.py tests/test_audit_tools.py
git add e2e_agent/tools/stubs.py e2e_agent/tools/permissions.py tests/test_audit_tools.py
git commit -m "feat(p2-m2): add audit tool stubs and P2 active groups"
```

---

### Task 8: DebuggerConfig and DebuggerResult dimension fields

**Files:**
- Modify: `e2e_agent/debugger/types.py`
- Create: `tests/test_dimensions_debugger.py`

Add `visual_regression` and `a11y` flags to `DebuggerConfig`, and `audit_results` field to `DebuggerResult`. The `AuditSummary` is attached post-green when audits are enabled.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_dimensions_debugger.py`:

```python
"""Tests for debugger dimension config and result fields."""

from e2e_agent.audit.types import A11yResult, A11yViolation, AuditSummary, VisualResult
from e2e_agent.debugger.types import DebuggerConfig, DebuggerResult


# --- DebuggerConfig dimension fields ---


def test_debugger_config_dimensions_default_off():
    cfg = DebuggerConfig()
    assert cfg.a11y is False
    assert cfg.visual_regression is False


def test_debugger_config_dimensions_enabled():
    cfg = DebuggerConfig(a11y=True, visual_regression=True)
    assert cfg.a11y is True
    assert cfg.visual_regression is True


# --- DebuggerResult audit_results ---


def test_debugger_result_audit_results_default_none():
    r = DebuggerResult(ok=True, status="green", iterations=1)
    assert r.audit_results is None


def test_debugger_result_with_audit_results():
    audit = AuditSummary(
        a11y=A11yResult(
            violations=[A11yViolation(rule_id="x", impact="minor", description="d")]
        ),
    )
    r = DebuggerResult(ok=True, status="green", iterations=1, audit_results=audit)
    assert r.audit_results is not None
    assert r.audit_results.a11y is not None
    assert len(r.audit_results.a11y.violations) == 1


def test_debugger_result_audit_results_with_visual():
    audit = AuditSummary(visual=VisualResult())
    r = DebuggerResult(ok=True, status="green", iterations=1, audit_results=audit)
    assert r.audit_results is not None
    assert r.audit_results.visual is not None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_dimensions_debugger.py -v`
Expected: FAIL — `DebuggerConfig` doesn't have `a11y` or `visual_regression` fields.

- [ ] **Step 3: Write minimal implementation**

Modify `e2e_agent/debugger/types.py`:

Add import at top:

```python
from e2e_agent.audit.types import AuditSummary
```

Add to `DebuggerConfig` (after `per_spec_timeout_s`):

```python
    a11y: bool = False
    visual_regression: bool = False
```

Add to `DebuggerResult` (after `duration_ms`):

```python
    audit_results: AuditSummary | None = None
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_dimensions_debugger.py -v`
Expected: all PASS

- [ ] **Step 5: Run existing debugger tests for regression**

Run: `pytest tests/test_debugger_types.py tests/test_debugger_session.py -v`
Expected: all PASS (new fields have defaults)

- [ ] **Step 6: Lint and commit**

```bash
ruff check e2e_agent/debugger/types.py tests/test_dimensions_debugger.py && ruff format --check e2e_agent/debugger/types.py tests/test_dimensions_debugger.py
git add e2e_agent/debugger/types.py tests/test_dimensions_debugger.py
git commit -m "feat(p2-m2): add dimension flags to DebuggerConfig and audit results to DebuggerResult"
```

---

### Task 9: Debugger post-green audit phase

**Files:**
- Modify: `e2e_agent/debugger/session.py`
- Modify: `tests/test_dimensions_debugger.py`

After a test goes green + passes flake check, the DebuggerSession runs audit analysis if `a11y` or `visual_regression` is enabled. It parses the test output, builds an `AuditSummary`, emits audit events, and attaches results to the `DebuggerResult`.

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_dimensions_debugger.py`:

```python
import pytest

from e2e_agent.debugger.session import DebuggerSession
from e2e_agent.debugger.types import DebuggerConfig, RunResult
from e2e_agent.events import A11yReport, EventBus, VisualRegression


def _make_passed_run(stdout: str = "", stderr: str = "") -> RunResult:
    return RunResult(
        exit_code=0, stdout=stdout, stderr=stderr, duration_ms=1000, status="passed"
    )


def _make_failed_run() -> RunResult:
    return RunResult(
        exit_code=1,
        stdout="",
        stderr="Error: locator not found",
        duration_ms=1000,
        status="failed",
    )


def _bus() -> EventBus:
    return EventBus(job_id="test-job")


# --- Post-green audit: a11y ---


async def test_audit_a11y_emits_event_when_enabled():
    bus = _bus()
    events = []
    bus.subscribe(events.append)

    call_count = 0

    async def runner(path: str, content: str) -> RunResult:
        nonlocal call_count
        call_count += 1
        return _make_passed_run()

    session = DebuggerSession(
        config=DebuggerConfig(a11y=True, flake_runs=1),
        bus=bus,
        runner=runner,
    )
    result = await session.debug_flow("test.spec.ts", "content", "flow-1")
    assert result.ok is True
    assert result.status == "green"
    assert result.audit_results is not None
    assert result.audit_results.a11y is not None
    a11y_events = [e for e in events if isinstance(e, A11yReport)]
    assert len(a11y_events) == 1


async def test_audit_visual_emits_event_when_enabled():
    bus = _bus()
    events = []
    bus.subscribe(events.append)

    async def runner(path: str, content: str) -> RunResult:
        return _make_passed_run()

    session = DebuggerSession(
        config=DebuggerConfig(visual_regression=True, flake_runs=1),
        bus=bus,
        runner=runner,
    )
    result = await session.debug_flow("test.spec.ts", "content", "flow-1")
    assert result.ok is True
    assert result.audit_results is not None
    assert result.audit_results.visual is not None
    vis_events = [e for e in events if isinstance(e, VisualRegression)]
    assert len(vis_events) == 1


async def test_no_audit_when_dimensions_disabled():
    bus = _bus()
    events = []
    bus.subscribe(events.append)

    async def runner(path: str, content: str) -> RunResult:
        return _make_passed_run()

    session = DebuggerSession(
        config=DebuggerConfig(flake_runs=1),
        bus=bus,
        runner=runner,
    )
    result = await session.debug_flow("test.spec.ts", "content", "flow-1")
    assert result.ok is True
    assert result.audit_results is None
    a11y_events = [e for e in events if isinstance(e, A11yReport)]
    vis_events = [e for e in events if isinstance(e, VisualRegression)]
    assert len(a11y_events) == 0
    assert len(vis_events) == 0


async def test_no_audit_when_test_not_green():
    bus = _bus()
    events = []
    bus.subscribe(events.append)

    async def runner(path: str, content: str) -> RunResult:
        return _make_failed_run()

    session = DebuggerSession(
        config=DebuggerConfig(a11y=True, visual_regression=True, max_iterations=1, flake_runs=1),
        bus=bus,
        runner=runner,
    )
    result = await session.debug_flow("test.spec.ts", "content", "flow-1")
    assert result.ok is False
    assert result.audit_results is None


async def test_audit_both_dimensions():
    bus = _bus()
    events = []
    bus.subscribe(events.append)

    async def runner(path: str, content: str) -> RunResult:
        return _make_passed_run()

    session = DebuggerSession(
        config=DebuggerConfig(a11y=True, visual_regression=True, flake_runs=1),
        bus=bus,
        runner=runner,
    )
    result = await session.debug_flow("test.spec.ts", "content", "flow-1")
    assert result.ok is True
    assert result.audit_results is not None
    assert result.audit_results.a11y is not None
    assert result.audit_results.visual is not None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_dimensions_debugger.py::test_audit_a11y_emits_event_when_enabled -v`
Expected: FAIL — audit phase not yet implemented in session.

- [ ] **Step 3: Write minimal implementation**

Modify `e2e_agent/debugger/session.py`:

Add imports at top (alongside existing imports):

```python
from e2e_agent.audit.a11y import extract_axe_json, parse_axe_results
from e2e_agent.audit.types import A11yResult, AuditSummary, VisualResult
from e2e_agent.audit.visual import parse_visual_output
from e2e_agent.events import (
    A11yReport,
    VisualRegression,
    # ... keep existing imports
)
```

Add a `_run_audit` method to `DebuggerSession`:

```python
    def _run_audit(self, flow_id: str, history: list[IterationRecord]) -> AuditSummary:
        """Run post-green audit analysis on test output."""
        combined_stdout = ""
        combined_stderr = ""
        for rec in history:
            combined_stdout += rec.run_result.stdout + "\n"
            combined_stderr += rec.run_result.stderr + "\n"
        combined = combined_stdout + combined_stderr

        a11y_result: A11yResult | None = None
        visual_result: VisualResult | None = None

        if self._config.a11y:
            axe_data = extract_axe_json(combined)
            a11y_result = parse_axe_results(axe_data)
            self._emit_a11y_report(flow_id, a11y_result)

        if self._config.visual_regression:
            visual_result = parse_visual_output(combined)
            self._emit_visual_regression(flow_id, visual_result)

        return AuditSummary(a11y=a11y_result, visual=visual_result)
```

Add event emission helpers:

```python
    def _emit_a11y_report(self, flow_id: str, result: A11yResult) -> None:
        self._bus.emit(
            A11yReport(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=flow_id,
                subagent="debugger",
                timestamp=0.0,
                level="warn" if result.violations else "info",
                violations=len(result.violations),
                critical=result.critical_count,
            )
        )

    def _emit_visual_regression(self, flow_id: str, result: VisualResult) -> None:
        self._bus.emit(
            VisualRegression(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=flow_id,
                subagent="debugger",
                timestamp=0.0,
                level="warn" if result.regressions_found > 0 else "info",
                new=result.baselines_created,
                changed=result.regressions_found,
            )
        )
```

Modify `_finalize_green` to call `_run_audit` when dimensions are enabled. Update the method signature to accept `history`:

Replace the `_finalize_green` return path to wire in audit. In `debug_flow`, after `flake_result.passed == flake_result.total_runs` check succeeds, add audit call:

```python
                    audit = self._maybe_audit(flow_id, history)
                    return self._finalize_green(
                        spec_path, content, history, flake_result.passed, start_time, audit
                    )
```

Add `_maybe_audit`:

```python
    def _maybe_audit(
        self, flow_id: str, history: list[IterationRecord]
    ) -> AuditSummary | None:
        if not self._config.a11y and not self._config.visual_regression:
            return None
        return self._run_audit(flow_id, history)
```

Update `_finalize_green` to accept and store audit:

```python
    def _finalize_green(
        self,
        spec_path: str,
        content: str,
        history: list[IterationRecord],
        flake_passed: int,
        start_time: float,
        audit_results: AuditSummary | None = None,
    ) -> DebuggerResult:
        elapsed = int((time.monotonic() - start_time) * 1000)
        return DebuggerResult(
            ok=True,
            status="green",
            iterations=len(history),
            flake_runs_passed=flake_passed,
            final_content=content,
            final_path=spec_path,
            iteration_history=history,
            duration_ms=elapsed,
            audit_results=audit_results,
        )
```

Also update `_attempt_flake_fix`'s call to `_finalize_green` to pass `audit_results=None` or run audit:

```python
        if recheck_flake.passed == recheck_flake.total_runs:
            audit = self._maybe_audit(flow_id, history)
            return self._finalize_green(
                spec_path, content, history, recheck_flake.passed, start_time, audit
            )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_dimensions_debugger.py -v`
Expected: all PASS

- [ ] **Step 5: Run existing debugger tests for regression**

Run: `pytest tests/test_debugger_session.py -v`
Expected: all PASS (audit_results defaults to None)

- [ ] **Step 6: Lint and commit**

```bash
ruff check e2e_agent/debugger/session.py tests/test_dimensions_debugger.py && ruff format --check e2e_agent/debugger/session.py tests/test_dimensions_debugger.py
git add e2e_agent/debugger/session.py tests/test_dimensions_debugger.py
git commit -m "feat(p2-m2): add post-green audit phase to debugger session"
```

---

### Task 10: CoordinatorConfig dimension flags

**Files:**
- Modify: `e2e_agent/coordinator/types.py`
- Create: `tests/test_dimensions_coordinator.py`

Add `visual_regression` and `a11y` flags to `CoordinatorConfig`. These control whether dimensions are active for Author template generation and Debugger audit phase.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_dimensions_coordinator.py`:

```python
"""Tests for coordinator dimension config and wiring."""

from e2e_agent.coordinator.types import CoordinatorConfig


# --- CoordinatorConfig dimension fields ---


def test_coordinator_config_dimensions_default_off():
    cfg = CoordinatorConfig(project_root=".", test_dir="tests", base_url="http://localhost:3000")
    assert cfg.visual_regression is False
    assert cfg.a11y is False


def test_coordinator_config_dimensions_enabled():
    cfg = CoordinatorConfig(
        project_root=".",
        test_dir="tests",
        base_url="http://localhost:3000",
        visual_regression=True,
        a11y=True,
    )
    assert cfg.visual_regression is True
    assert cfg.a11y is True
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_dimensions_coordinator.py -v`
Expected: FAIL — `CoordinatorConfig` doesn't have `visual_regression` or `a11y` fields.

- [ ] **Step 3: Write minimal implementation**

Add to `e2e_agent/coordinator/types.py` `CoordinatorConfig` class (after `force_overwrite`):

```python
    visual_regression: bool = False
    a11y: bool = False
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_dimensions_coordinator.py -v`
Expected: all PASS

- [ ] **Step 5: Run existing coordinator tests for regression**

Run: `pytest tests/test_coordinator_types.py tests/test_coordinator_session.py -v`
Expected: all PASS (new fields have defaults)

- [ ] **Step 6: Lint and commit**

```bash
ruff check e2e_agent/coordinator/types.py tests/test_dimensions_coordinator.py && ruff format --check e2e_agent/coordinator/types.py tests/test_dimensions_coordinator.py
git add e2e_agent/coordinator/types.py tests/test_dimensions_coordinator.py
git commit -m "feat(p2-m2): add dimension flags to CoordinatorConfig"
```

---

### Task 11: CoordinatorSession dimension wiring

**Files:**
- Modify: `e2e_agent/coordinator/session.py`
- Modify: `tests/test_dimensions_coordinator.py`

Wire `visual_regression` and `a11y` flags from `CoordinatorConfig` through to `_build_author` (into `AuthorConfig`) and `_build_debugger` (into `DebuggerConfig`).

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_dimensions_coordinator.py`:

```python
from unittest.mock import AsyncMock

from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.types import RunResult
from e2e_agent.events import A11yReport, EventBus, VisualRegression
from e2e_agent.types import JobSpec


def _make_config(**overrides) -> CoordinatorConfig:
    defaults = dict(
        project_root="/tmp/proj",
        test_dir="tests",
        base_url="http://localhost:3000",
    )
    defaults.update(overrides)
    return CoordinatorConfig(**defaults)


def _make_passed_run() -> RunResult:
    return RunResult(
        exit_code=0, stdout="", stderr="", duration_ms=100, status="passed"
    )


# --- _build_author passes dimensions ---


def test_build_author_passes_a11y():
    cfg = _make_config(a11y=True)
    session = CoordinatorSession(config=cfg, bus=EventBus(job_id="j1"))
    author = session._build_author()
    assert author._config.a11y is True


def test_build_author_passes_visual_regression():
    cfg = _make_config(visual_regression=True)
    session = CoordinatorSession(config=cfg, bus=EventBus(job_id="j1"))
    author = session._build_author()
    assert author._config.visual_regression is True


def test_build_author_dimensions_off_by_default():
    cfg = _make_config()
    session = CoordinatorSession(config=cfg, bus=EventBus(job_id="j1"))
    author = session._build_author()
    assert author._config.a11y is False
    assert author._config.visual_regression is False


# --- _build_debugger passes dimensions ---


def test_build_debugger_passes_a11y():
    from e2e_agent.coordinator.budgets import BudgetLedger
    from e2e_agent.types import BudgetConfig

    cfg = _make_config(a11y=True)
    session = CoordinatorSession(config=cfg, bus=EventBus(job_id="j1"))
    ledger = BudgetLedger(BudgetConfig())
    debugger = session._build_debugger(ledger)
    assert debugger._config.a11y is True


def test_build_debugger_passes_visual_regression():
    from e2e_agent.coordinator.budgets import BudgetLedger
    from e2e_agent.types import BudgetConfig

    cfg = _make_config(visual_regression=True)
    session = CoordinatorSession(config=cfg, bus=EventBus(job_id="j1"))
    ledger = BudgetLedger(BudgetConfig())
    debugger = session._build_debugger(ledger)
    assert debugger._config.visual_regression is True
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_dimensions_coordinator.py::test_build_author_passes_a11y -v`
Expected: FAIL — `_build_author` doesn't pass dimension flags.

- [ ] **Step 3: Write minimal implementation**

Modify `e2e_agent/coordinator/session.py` `_build_author`:

```python
    def _build_author(self) -> AuthorSession:
        return AuthorSession(
            config=AuthorConfig(
                test_dir=self._config.test_dir,
                base_url=self._config.base_url,
                selector_strategy=self._config.selector_strategy,
                viewports=self._config.viewports,
                a11y=self._config.a11y,
                visual_regression=self._config.visual_regression,
            ),
            bus=self._bus,
            validator=self._validator,
        )
```

Modify `_build_debugger`:

```python
    def _build_debugger(self, ledger: BudgetLedger) -> DebuggerSession:
        async def noop_runner(path: str, content: str) -> RunResult:
            return RunResult(
                exit_code=1,
                stdout="",
                stderr="no runner configured",
                duration_ms=0,
                status="error",
            )

        return DebuggerSession(
            config=DebuggerConfig(
                max_iterations=self._config.budgets.iterations_per_flow,
                flake_runs=self._config.budgets.flake_runs,
                per_spec_timeout_s=self._config.budgets.per_spec_exec_timeout_s,
                a11y=self._config.a11y,
                visual_regression=self._config.visual_regression,
            ),
            bus=self._bus,
            runner=self._runner or noop_runner,
            store=self._store,
        )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_dimensions_coordinator.py -v`
Expected: all PASS

- [ ] **Step 5: Run existing coordinator tests for regression**

Run: `pytest tests/test_coordinator_session.py -v`
Expected: all PASS

- [ ] **Step 6: Lint and commit**

```bash
ruff check e2e_agent/coordinator/session.py tests/test_dimensions_coordinator.py && ruff format --check e2e_agent/coordinator/session.py tests/test_dimensions_coordinator.py
git add e2e_agent/coordinator/session.py tests/test_dimensions_coordinator.py
git commit -m "feat(p2-m2): wire dimension flags through coordinator to author and debugger"
```

---

### Task 12: CLI config wiring

**Files:**
- Modify: `e2e_agent/cli/run_cmd.py`
- Create: `tests/test_dimensions_cli.py`

Pass `visual_regression` and `a11y` from `ProjectConfig` through `build_coordinator_config` into `CoordinatorConfig`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_dimensions_cli.py`:

```python
"""Tests for CLI dimension config wiring."""

from pathlib import Path

from e2e_agent.cli.run_cmd import build_coordinator_config
from e2e_agent.config import ProjectConfig


def _make_project_config(**overrides) -> ProjectConfig:
    defaults = {
        "version": 1,
        "project_root": ".",
        "test_dir": "tests",
        "base_url": "http://localhost:3000",
        "viewports": [{"name": "desktop", "width": 1280, "height": 800}],
        "selector_strategy": "role_text_then_testid",
        "visual_regression": False,
        "a11y": False,
        "credentials_env": ".env.e2e",
        "network_policy": {
            "base_url": "http://localhost:3000",
        },
    }
    defaults.update(overrides)
    return ProjectConfig.model_validate(defaults)


def test_build_coordinator_config_a11y_off():
    cfg = _make_project_config()
    coord = build_coordinator_config(cfg, Path("."))
    assert coord.a11y is False
    assert coord.visual_regression is False


def test_build_coordinator_config_a11y_on():
    cfg = _make_project_config(a11y=True)
    coord = build_coordinator_config(cfg, Path("."))
    assert coord.a11y is True


def test_build_coordinator_config_visual_on():
    cfg = _make_project_config(visual_regression=True)
    coord = build_coordinator_config(cfg, Path("."))
    assert coord.visual_regression is True


def test_build_coordinator_config_both_on():
    cfg = _make_project_config(visual_regression=True, a11y=True)
    coord = build_coordinator_config(cfg, Path("."))
    assert coord.visual_regression is True
    assert coord.a11y is True
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_dimensions_cli.py -v`
Expected: FAIL — `build_coordinator_config` doesn't pass dimension flags, so `coord.a11y` will be `False` even when the ProjectConfig has `a11y=True`.

- [ ] **Step 3: Write minimal implementation**

Modify `e2e_agent/cli/run_cmd.py` `build_coordinator_config`. Add `visual_regression` and `a11y` to the `CoordinatorConfig(...)` call:

```python
    return CoordinatorConfig(
        project_root=str(project_root),
        test_dir=cfg.test_dir,
        base_url=cfg.base_url,
        selector_strategy=cfg.selector_strategy,
        viewports=viewports,
        budgets=budgets,
        auth_roles=auth_roles,
        concurrency=1,
        visual_regression=cfg.visual_regression,
        a11y=cfg.a11y,
    )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_dimensions_cli.py -v`
Expected: all PASS

- [ ] **Step 5: Run existing CLI tests for regression**

Run: `pytest tests/test_cli_run.py -v`
Expected: all PASS

- [ ] **Step 6: Lint and commit**

```bash
ruff check e2e_agent/cli/run_cmd.py tests/test_dimensions_cli.py && ruff format --check e2e_agent/cli/run_cmd.py tests/test_dimensions_cli.py
git add e2e_agent/cli/run_cmd.py tests/test_dimensions_cli.py
git commit -m "feat(p2-m2): pass dimension flags from ProjectConfig through CLI to coordinator"
```

---

### Task 13: Budget all-3-dims defaults

**Files:**
- Modify: `e2e_agent/config.py`
- Modify: `tests/test_dimensions_cli.py`

Update `default_config_dict()` to P2 all-3-dims defaults per spec section 12 Phase 2 ("All 3 dimensions on by default") and section 4.6 (all-dims budget values). Also add `all_dims_budget_defaults()` as a standalone reference helper.

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_dimensions_cli.py`:

```python
from e2e_agent.config import all_dims_budget_defaults, default_config_dict


def test_default_config_has_dims_on():
    """Spec section 12 Phase 2: all 3 dimensions on by default."""
    d = default_config_dict()
    assert d["visual_regression"] is True
    assert d["a11y"] is True


def test_default_config_budget_all_dims():
    """Spec section 4.6: all-3-dims budget defaults."""
    d = default_config_dict()
    assert d["budgets"]["tokens_per_job"] == 800_000
    assert d["budgets"]["wall_time_min"] == 45
    assert d["budgets"]["iterations_per_flow"] == 10


def test_all_dims_budget_defaults_tokens():
    defaults = all_dims_budget_defaults()
    assert defaults["tokens_per_job"] == 800_000


def test_all_dims_budget_defaults_wall_time():
    defaults = all_dims_budget_defaults()
    assert defaults["wall_time_min"] == 45


def test_all_dims_budget_defaults_iterations():
    defaults = all_dims_budget_defaults()
    assert defaults["iterations_per_flow"] == 10


def test_all_dims_budget_defaults_preserves_other_keys():
    defaults = all_dims_budget_defaults()
    assert defaults["flake_runs"] == 3
    assert defaults["per_spec_exec_timeout_s"] == 300
    assert defaults["concurrency"] == 3
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_dimensions_cli.py::test_default_config_has_dims_on -v`
Expected: FAIL — current default has `visual_regression: False`

- [ ] **Step 3: Write minimal implementation**

Modify `e2e_agent/config.py` `default_config_dict` to return P2 defaults:

```python
def default_config_dict() -> dict[str, Any]:
    """Return a dict for a brand-new P2 default config (all 3 dimensions on).

    Used by `e2e-agent init` to scaffold .e2e-agent/config.yaml.
    Budget defaults are the all-3-dims values per spec section 4.6.
    """
    return {
        "version": 1,
        "project_root": ".",
        "test_dir": "tests",
        "base_url": "http://localhost:3000",
        "viewports": [
            {"name": "desktop", "width": 1280, "height": 800},
            {"name": "mobile", "width": 375, "height": 812, "is_mobile": True},
        ],
        "selector_strategy": "role_text_then_testid",
        "visual_regression": True,
        "a11y": True,
        "budgets": {
            "tokens_per_job": 800_000,
            "wall_time_min": 45,
            "iterations_per_flow": 10,
        },
        "auth_roles": [],
        "credentials_env": ".env.e2e",
        "network_policy": {
            "base_url": "http://localhost:3000",
            "allow_domains": [],
            "deny_domains": [],
        },
        "runner": {},
    }
```

Add `all_dims_budget_defaults` after `default_config_dict`:

```python
def all_dims_budget_defaults() -> dict[str, Any]:
    """Return budget defaults for all-3-dimensions mode (spec section 4.6)."""
    return {
        "tokens_per_job": 800_000,
        "usd_per_job_soft": None,
        "wall_time_min": 45,
        "iterations_per_flow": 10,
        "concurrency": 3,
        "flake_runs": 3,
        "per_spec_exec_timeout_s": 300,
        "pricing_overrides": {},
    }
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_dimensions_cli.py -v`
Expected: all PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/config.py tests/test_dimensions_cli.py && ruff format --check e2e_agent/config.py tests/test_dimensions_cli.py
git add e2e_agent/config.py tests/test_dimensions_cli.py
git commit -m "feat(p2-m2): add all-3-dims budget defaults per spec section 4.6"
```

---

### Task 14: RunReport audit artifacts

**Files:**
- Modify: `e2e_agent/types.py`
- Modify: `e2e_agent/coordinator/results.py`
- Modify: `tests/test_dimensions_coordinator.py`

Add audit URL fields to `RunArtifacts` and wire `DebuggerResult.audit_results` into the `RunReport` via `build_run_report`.

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_dimensions_coordinator.py`:

```python
from e2e_agent.audit.types import A11yResult, A11yViolation, AuditSummary, VisualResult
from e2e_agent.coordinator.results import build_run_report
from e2e_agent.debugger.types import DebuggerResult
from e2e_agent.types import BudgetUsage, FlowSpec, RunArtifacts


def _make_flow() -> FlowSpec:
    return FlowSpec(
        id="flow-1",
        title="Login",
        start_url="http://localhost:3000/login",
        role=None,
        priority="p0",
        prerequisites=[],
        required_data={},
        required_fixtures=[],
        must_assert=["page loads"],
        related_routes=["/login"],
        related_files=[],
        estimated_tokens=1000,
        tags=[],
    )


def _make_budget() -> BudgetUsage:
    return BudgetUsage(tokens={}, usd={}, wall_seconds=0.0, iterations=0)


def test_run_artifacts_a11y_report_url_default():
    a = RunArtifacts(
        trace_zip_url=None,
        video_url=None,
        html_report_url=None,
        screenshots=[],
        har_url=None,
        raw_logs_url=None,
    )
    assert a.a11y_report_url is None
    assert a.visual_diffs_url is None


def test_build_run_report_includes_audit_summary():
    audit = AuditSummary(
        a11y=A11yResult(
            violations=[A11yViolation(rule_id="r", impact="minor", description="d")]
        ),
        visual=VisualResult(),
    )
    debugger_result = DebuggerResult(
        ok=True,
        status="green",
        iterations=1,
        flake_runs_passed=3,
        final_path="tests/login.spec.ts",
        final_content="content",
        audit_results=audit,
    )
    report = build_run_report(_make_flow(), debugger_result, _make_budget())
    assert report.audit_summary is not None
    assert report.audit_summary.a11y is not None


def test_build_run_report_no_audit_when_none():
    debugger_result = DebuggerResult(
        ok=True,
        status="green",
        iterations=1,
        flake_runs_passed=3,
        final_path="tests/login.spec.ts",
        final_content="content",
    )
    report = build_run_report(_make_flow(), debugger_result, _make_budget())
    assert report.audit_summary is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_dimensions_coordinator.py::test_run_artifacts_a11y_report_url_default -v`
Expected: FAIL — `RunArtifacts` doesn't have `a11y_report_url` field.

- [ ] **Step 3: Write minimal implementation**

Add to `e2e_agent/types.py` `RunArtifacts` (after `raw_logs_url`):

```python
    a11y_report_url: str | None = None
    visual_diffs_url: str | None = None
```

Add to `e2e_agent/types.py` `RunReport` (after `diff_vs_prior_green`, before `version`):

```python
    audit_summary: AuditSummary | None = None
```

Add import at top of `e2e_agent/types.py`:

```python
from e2e_agent.audit.types import AuditSummary
```

Modify `e2e_agent/coordinator/results.py` `build_run_report` to include audit:

```python
    return RunReport(
        flow_id=flow.id,
        test_id=test_id,
        status=result.status,
        iterations=result.iterations,
        flake_runs_passed=result.flake_runs_passed,
        duration_ms=result.duration_ms,
        playwright_version="unknown",
        final_path=result.final_path,
        failure=failure,
        artifacts=RunArtifacts(
            trace_zip_url=None,
            video_url=None,
            html_report_url=None,
            screenshots=[],
            har_url=None,
            raw_logs_url=None,
        ),
        cost=budget,
        diff_vs_prior_green=None,
        audit_summary=result.audit_results,
    )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_dimensions_coordinator.py -v`
Expected: all PASS

- [ ] **Step 5: Run existing tests for regression**

Run: `pytest tests/test_coordinator_results.py tests/test_types.py -v`
Expected: all PASS (new fields have defaults)

- [ ] **Step 6: Lint and commit**

```bash
ruff check e2e_agent/types.py e2e_agent/coordinator/results.py tests/test_dimensions_coordinator.py && ruff format --check e2e_agent/types.py e2e_agent/coordinator/results.py tests/test_dimensions_coordinator.py
git add e2e_agent/types.py e2e_agent/coordinator/results.py tests/test_dimensions_coordinator.py
git commit -m "feat(p2-m2): add audit fields to RunArtifacts and RunReport, wire through build_run_report"
```

---

### Task 15: CLI output for audit events

**Files:**
- Modify: `e2e_agent/cli/output.py`
- Modify: `tests/test_dimensions_cli.py`

Add human-readable formatting for `A11yReport`, `VisualRegression`, and `LighthouseReport` events. Add them to `SURFACE_TYPES`.

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_dimensions_cli.py`:

```python
from e2e_agent.cli.output import format_event_human, is_surface_event
from e2e_agent.events import A11yReport, LighthouseReport, VisualRegression


def _make_a11y_event(**kwargs) -> A11yReport:
    defaults = dict(
        event_id="ev1",
        seq=1,
        parent_event_id=None,
        job_id="j1",
        flow_id="f1",
        subagent="debugger",
        timestamp=1716480000.0,
        level="info",
    )
    defaults.update(kwargs)
    return A11yReport(**defaults)


def _make_visual_event(**kwargs) -> VisualRegression:
    defaults = dict(
        event_id="ev2",
        seq=2,
        parent_event_id=None,
        job_id="j1",
        flow_id="f1",
        subagent="debugger",
        timestamp=1716480000.0,
        level="info",
    )
    defaults.update(kwargs)
    return VisualRegression(**defaults)


def test_a11y_report_is_surface_event():
    assert is_surface_event(_make_a11y_event()) is True


def test_visual_regression_is_surface_event():
    assert is_surface_event(_make_visual_event()) is True


def test_lighthouse_report_is_surface_event():
    e = LighthouseReport(
        event_id="ev3",
        seq=3,
        parent_event_id=None,
        job_id="j1",
        flow_id="f1",
        subagent="debugger",
        timestamp=1716480000.0,
        level="info",
    )
    assert is_surface_event(e) is True


def test_format_a11y_report_clean():
    e = _make_a11y_event(violations=0, critical=0)
    text = format_event_human(e)
    assert "a11y" in text.lower() or "A11y" in text
    assert "0 violations" in text


def test_format_a11y_report_with_violations():
    e = _make_a11y_event(violations=5, critical=2)
    text = format_event_human(e)
    assert "5 violations" in text
    assert "2 critical" in text


def test_format_visual_regression_new_baselines():
    e = _make_visual_event(new=3, changed=0)
    text = format_event_human(e)
    assert "3 new" in text or "3 baseline" in text


def test_format_visual_regression_changed():
    e = _make_visual_event(new=0, changed=2)
    text = format_event_human(e)
    assert "2 changed" in text or "2 regression" in text


def test_format_lighthouse_report():
    e = LighthouseReport(
        event_id="ev3",
        seq=3,
        parent_event_id=None,
        job_id="j1",
        flow_id="f1",
        subagent="debugger",
        timestamp=1716480000.0,
        level="info",
        summary="perf=95, a11y=88",
    )
    text = format_event_human(e)
    assert "Lighthouse" in text
    assert "perf=95" in text
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_dimensions_cli.py::test_a11y_report_is_surface_event -v`
Expected: FAIL — `A11yReport` not in `SURFACE_TYPES`.

- [ ] **Step 3: Write minimal implementation**

Modify `e2e_agent/cli/output.py`:

Add imports:

```python
from e2e_agent.events import (
    A11yReport,
    LighthouseReport,
    VisualRegression,
    # ... keep existing imports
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
    A11yReport,
    VisualRegression,
    LighthouseReport,
)
```

Add match arms in `format_event_human` (before the `case _:` fallback):

```python
        case A11yReport(violations=v, critical=c):
            return f"[{ts}] A11y audit: {v} violations ({c} critical)"
        case VisualRegression(new=n, changed=ch):
            return f"[{ts}] Visual regression: {n} new baselines, {ch} changed"
        case LighthouseReport(summary=s):
            return f"[{ts}] Lighthouse: {s}"
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_dimensions_cli.py -v`
Expected: all PASS

- [ ] **Step 5: Run existing CLI output tests for regression**

Run: `pytest tests/test_cli_output.py -v`
Expected: all PASS

- [ ] **Step 6: Lint and commit**

```bash
ruff check e2e_agent/cli/output.py tests/test_dimensions_cli.py && ruff format --check e2e_agent/cli/output.py tests/test_dimensions_cli.py
git add e2e_agent/cli/output.py tests/test_dimensions_cli.py
git commit -m "feat(p2-m2): add CLI formatting for audit events (A11yReport, VisualRegression, LighthouseReport)"
```

---

### Task 16: Root package exports

**Files:**
- Modify: `e2e_agent/__init__.py`
- Modify: `tests/test_dimensions_cli.py`

Export the new audit types and events from the root package, export `all_dims_budget_defaults` from config, update skill adapter for audit events, and ensure `e2e_agent.audit` is included in subpackage completeness tests.

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_dimensions_cli.py`:

```python
def test_root_exports_audit_types():
    from e2e_agent import AuditSummary

    assert AuditSummary is not None


def test_root_exports_audit_events():
    from e2e_agent.events import A11yReport, LighthouseReport, VisualRegression

    assert A11yReport is not None
    assert VisualRegression is not None
    assert LighthouseReport is not None


def test_root_exports_all_dims_budget():
    from e2e_agent import all_dims_budget_defaults

    assert callable(all_dims_budget_defaults)


def test_skill_digest_handles_a11y_report():
    from e2e_agent.events import A11yReport
    from e2e_agent.skill.digest import format_for_chat, is_chat_visible

    e = A11yReport(
        event_id="ev1", seq=1, parent_event_id=None, job_id="j1",
        flow_id="f1", subagent="debugger", timestamp=0.0, level="info",
        violations=3, critical=1,
    )
    assert is_chat_visible(e) is True
    text = format_for_chat(e)
    assert text is not None
    assert "3" in text


def test_skill_digest_handles_visual_regression():
    from e2e_agent.events import VisualRegression
    from e2e_agent.skill.digest import format_for_chat, is_chat_visible

    e = VisualRegression(
        event_id="ev2", seq=2, parent_event_id=None, job_id="j1",
        flow_id="f1", subagent="debugger", timestamp=0.0, level="warn",
        new=1, changed=2,
    )
    assert is_chat_visible(e) is True
    text = format_for_chat(e)
    assert text is not None
    assert "2" in text
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_dimensions_cli.py::test_root_exports_audit_types -v`
Expected: FAIL — `AuditSummary` not in `e2e_agent.__init__`

- [ ] **Step 3: Write minimal implementation**

Modify `e2e_agent/__init__.py`:

Add to imports:

```python
from e2e_agent.audit.types import AuditSummary
from e2e_agent.config import ProjectConfig, all_dims_budget_defaults, default_config_dict, load_config
```

Add to `__all__`:

```python
    "AuditSummary",
    "all_dims_budget_defaults",
```

Modify `e2e_agent/skill/digest.py`:

Add imports:

```python
from e2e_agent.events import (
    A11yReport,
    VisualRegression,
    # ... keep existing imports
)
```

Add to `CHAT_VISIBLE_TYPES`:

```python
CHAT_VISIBLE_TYPES: tuple[type[Event], ...] = (
    FlowDiscovered,
    FlowCompleted,
    FlowAbandoned,
    TestRunCompleted,
    FailureClassified,
    BudgetWarning,
    ConfirmationRequired,
    JobCompleted,
    A11yReport,
    VisualRegression,
)
```

Add match arms to `format_for_chat` (before `case _:`):

```python
        case A11yReport(violations=v, critical=c):
            return f"A11y: {v} violations ({c} critical)"
        case VisualRegression(new=n, changed=ch):
            return f"Visual: {n} new baselines, {ch} changed"
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_dimensions_cli.py -v`
Expected: all PASS

- [ ] **Step 5: Run package and skill tests for regression**

Run: `pytest tests/test_package.py tests/test_skill_digest.py -v`
Expected: all PASS

- [ ] **Step 6: Lint and commit**

```bash
ruff check e2e_agent/__init__.py e2e_agent/skill/digest.py && ruff format --check e2e_agent/__init__.py e2e_agent/skill/digest.py
git add e2e_agent/__init__.py e2e_agent/skill/digest.py
git commit -m "feat(p2-m2): export audit types, update skill digest for audit events"
```

---

### Task 17: Integration tests

**Files:**
- Create: `tests/test_dimensions_integration.py`

End-to-end tests verifying the full dimensions pipeline: config -> coordinator -> author (template generates viewport/a11y/visual code) -> debugger (post-green audit) -> events -> RunReport.

- [ ] **Step 1: Write the integration tests**

Create `tests/test_dimensions_integration.py`:

```python
"""Integration tests for the full dimensions pipeline."""

from pathlib import Path

from e2e_agent.author.session import AuthorSession
from e2e_agent.author.types import AuthorConfig
from e2e_agent.audit.types import AuditSummary
from e2e_agent.cli.output import format_event_human, is_surface_event
from e2e_agent.cli.run_cmd import build_coordinator_config
from e2e_agent.config import ProjectConfig
from e2e_agent.coordinator.dispatch import run_one_flow
from e2e_agent.coordinator.budgets import BudgetLedger
from e2e_agent.coordinator.session import CoordinatorSession
from e2e_agent.coordinator.types import CoordinatorConfig
from e2e_agent.debugger.session import DebuggerSession
from e2e_agent.debugger.types import DebuggerConfig, RunResult
from e2e_agent.events import A11yReport, EventBus, VisualRegression
from e2e_agent.types import BudgetConfig, FlowSpec, JobSpec, Viewport


def _make_flow(**overrides) -> FlowSpec:
    defaults = dict(
        id="flow-1",
        title="Login test",
        start_url="http://localhost:3000/login",
        role=None,
        priority="p0",
        prerequisites=[],
        required_data={"email": "test@example.com", "password": "secret"},
        required_fixtures=[],
        must_assert=["page loads"],
        related_routes=["/login"],
        related_files=[],
        estimated_tokens=1000,
        tags=[],
    )
    defaults.update(overrides)
    return FlowSpec(**defaults)


def _make_passed_run() -> RunResult:
    return RunResult(
        exit_code=0, stdout="", stderr="", duration_ms=100, status="passed"
    )


def _make_project_config(**overrides) -> ProjectConfig:
    defaults = {
        "version": 1,
        "project_root": ".",
        "test_dir": "tests",
        "base_url": "http://localhost:3000",
        "viewports": [
            {"name": "desktop", "width": 1280, "height": 800},
            {"name": "mobile", "width": 375, "height": 812, "is_mobile": True},
        ],
        "selector_strategy": "role_text_then_testid",
        "visual_regression": False,
        "a11y": False,
        "credentials_env": ".env.e2e",
        "network_policy": {"base_url": "http://localhost:3000"},
    }
    defaults.update(overrides)
    return ProjectConfig.model_validate(defaults)


# --- Author template generates dimension code ---


async def test_author_generates_a11y_test_when_enabled():
    config = AuthorConfig(
        test_dir="tests",
        base_url="http://localhost:3000",
        a11y=True,
    )
    session = AuthorSession(config=config, bus=EventBus(job_id="j1"))
    result = await session.author_flow(_make_flow())
    assert result.ok
    assert "AxeBuilder" in result.draft.content
    assert "accessibility violations" in result.draft.content


async def test_author_generates_visual_test_when_enabled():
    config = AuthorConfig(
        test_dir="tests",
        base_url="http://localhost:3000",
        visual_regression=True,
    )
    session = AuthorSession(config=config, bus=EventBus(job_id="j1"))
    result = await session.author_flow(_make_flow())
    assert result.ok
    assert "toHaveScreenshot" in result.draft.content


async def test_author_generates_viewport_parameterized_tests():
    config = AuthorConfig(
        test_dir="tests",
        base_url="http://localhost:3000",
        viewports=[
            Viewport(name="desktop", width=1280, height=800),
            Viewport(name="mobile", width=375, height=812, is_mobile=True),
        ],
    )
    session = AuthorSession(config=config, bus=EventBus(job_id="j1"))
    result = await session.author_flow(_make_flow())
    assert result.ok
    assert "VIEWPORTS" in result.draft.content
    assert "desktop" in result.draft.content
    assert "mobile" in result.draft.content


async def test_author_no_a11y_or_visual_when_disabled():
    config = AuthorConfig(
        test_dir="tests",
        base_url="http://localhost:3000",
        a11y=False,
        visual_regression=False,
    )
    session = AuthorSession(config=config, bus=EventBus(job_id="j1"))
    result = await session.author_flow(_make_flow())
    assert result.ok
    assert "AxeBuilder" not in result.draft.content
    assert "toHaveScreenshot" not in result.draft.content


# --- Full pipeline: config -> coordinator -> audit events ---


async def test_full_pipeline_with_dimensions():
    bus = EventBus(job_id="j1")
    events = []
    bus.subscribe(events.append)

    async def runner(path: str, content: str) -> RunResult:
        return _make_passed_run()

    flow = _make_flow()
    author = AuthorSession(
        config=AuthorConfig(
            test_dir="tests",
            base_url="http://localhost:3000",
            a11y=True,
            visual_regression=True,
        ),
        bus=bus,
    )
    debugger = DebuggerSession(
        config=DebuggerConfig(
            max_iterations=8,
            flake_runs=1,
            a11y=True,
            visual_regression=True,
        ),
        bus=bus,
        runner=runner,
    )
    ledger = BudgetLedger(BudgetConfig())

    report, outcome = await run_one_flow(
        flow, author=author, debugger=debugger, bus=bus, budgets=ledger
    )

    assert outcome == "completed"
    assert report is not None
    assert report.status == "green"
    assert report.audit_summary is not None
    assert report.audit_summary.a11y is not None
    assert report.audit_summary.visual is not None

    a11y_events = [e for e in events if isinstance(e, A11yReport)]
    vis_events = [e for e in events if isinstance(e, VisualRegression)]
    assert len(a11y_events) == 1
    assert len(vis_events) == 1


async def test_full_pipeline_no_dimensions():
    bus = EventBus(job_id="j1")
    events = []
    bus.subscribe(events.append)

    async def runner(path: str, content: str) -> RunResult:
        return _make_passed_run()

    flow = _make_flow()
    author = AuthorSession(
        config=AuthorConfig(
            test_dir="tests",
            base_url="http://localhost:3000",
        ),
        bus=bus,
    )
    debugger = DebuggerSession(
        config=DebuggerConfig(flake_runs=1),
        bus=bus,
        runner=runner,
    )
    ledger = BudgetLedger(BudgetConfig())

    report, outcome = await run_one_flow(
        flow, author=author, debugger=debugger, bus=bus, budgets=ledger
    )

    assert outcome == "completed"
    assert report is not None
    assert report.audit_summary is None
    a11y_events = [e for e in events if isinstance(e, A11yReport)]
    assert len(a11y_events) == 0


# --- Config end-to-end wiring ---


def test_config_to_coordinator_dimensions():
    cfg = _make_project_config(visual_regression=True, a11y=True)
    coord = build_coordinator_config(cfg, Path("."))
    assert coord.visual_regression is True
    assert coord.a11y is True
    assert len(coord.viewports) == 2


# --- Subpackage completeness ---


def test_audit_in_subpackage_list():
    """Ensure e2e_agent.audit has __all__ and all exports are importable."""
    import importlib

    mod = importlib.import_module("e2e_agent.audit")
    assert hasattr(mod, "__all__")
    for name in mod.__all__:
        assert hasattr(mod, name), f"e2e_agent.audit.{name} in __all__ but not importable"


# --- Audit event formatting ---


def test_all_audit_events_are_surface_events():
    bus = EventBus(job_id="j1")
    events = []
    bus.subscribe(events.append)

    async def runner(path: str, content: str) -> RunResult:
        return _make_passed_run()

    # We already tested the event emission; just verify formatting
    e1 = A11yReport(
        event_id="ev1",
        seq=1,
        parent_event_id=None,
        job_id="j1",
        flow_id="f1",
        subagent="debugger",
        timestamp=1716480000.0,
        level="info",
        violations=3,
        critical=1,
    )
    e2 = VisualRegression(
        event_id="ev2",
        seq=2,
        parent_event_id=None,
        job_id="j1",
        flow_id="f1",
        subagent="debugger",
        timestamp=1716480000.0,
        level="warn",
        new=1,
        changed=2,
    )
    assert is_surface_event(e1)
    assert is_surface_event(e2)
    text1 = format_event_human(e1)
    text2 = format_event_human(e2)
    assert "3 violations" in text1
    assert "2 changed" in text2
```

- [ ] **Step 2: Run integration tests**

Run: `pytest tests/test_dimensions_integration.py -v`
Expected: all PASS (depends on all previous tasks being complete)

- [ ] **Step 3: Run full test suite**

Run: `pytest -q`
Expected: all tests pass, no regressions

- [ ] **Step 4: Lint check**

Run: `ruff check . && ruff format --check .`
Expected: clean

- [ ] **Step 5: Commit**

```bash
git add tests/test_dimensions_integration.py
git commit -m "test(p2-m2): add end-to-end integration tests for dimensions pipeline"
```

---

### Task 18: Final verification and full regression

**Files:** none (verification only)

- [ ] **Step 1: Run full test suite**

```bash
pytest -q
```

Expected: all tests pass including all new audit/dimensions tests.

- [ ] **Step 2: Run linter**

```bash
ruff check . && ruff format --check .
```

Expected: clean

- [ ] **Step 3: Verify test count increase**

The milestone should add approximately 80-100 new tests across:
- `test_audit_types.py` (~16 tests)
- `test_audit_events.py` (~12 tests)
- `test_audit_a11y.py` (~9 tests, including extract_axe_json)
- `test_audit_visual.py` (~6 tests)
- `test_audit_lighthouse.py` (~2 tests)
- `test_audit_tools.py` (~12 tests)
- `test_dimensions_debugger.py` (~8 tests)
- `test_dimensions_coordinator.py` (~12 tests)
- `test_dimensions_cli.py` (~16 tests, including default_config, skill digest)
- `test_dimensions_integration.py` (~10 tests, including subpackage check)

- [ ] **Step 4: Verify no circular imports**

```bash
python -c "import e2e_agent; print('OK')"
python -c "import e2e_agent.audit; print('OK')"
```

Expected: both print OK with no import errors.
