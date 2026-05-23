# P1.M12 — Skill Adapter Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the Claude Code skill adapter that bridges the `e2e-agent` CLI to Claude Code's skill system — chat-optimized event formatting, exit code messaging, version checking, and the SKILL.md template (spec §8).

**Architecture:** A thin Python package (`e2e_agent/skill/`) provides: (1) chat digest functions for skill-specific event visibility and formatting per §8.7, distinct from the broader CLI surface types in `cli/output.py`, (2) exit code → human-readable message mapping per §8.3, (3) CLI version compatibility checking per §8.1, and (4) the SKILL.md template content per §8.1. The existing `init` command is extended to scaffold the SKILL.md into the user's project at `.claude/skills/e2e-agent/SKILL.md` (§8.4).

**Tech Stack:** Python 3.11+, dataclasses, structural pattern matching, pytest

---

## File Structure

```
e2e_agent/
  skill/
    __init__.py           — CREATE: Package exports
    exit_codes.py         — CREATE: exit_message() mapping per §8.3
    digest.py             — CREATE: Chat digest — visibility + formatting per §8.7
    version.py            — CREATE: CLI version checking per §8.1
    template.py           — CREATE: SKILL_MD_TEMPLATE constant per §8.1
e2e_agent/cli/
    init_cmd.py           — MODIFY: Scaffold SKILL.md on init per §8.4
tests/
    conftest.py           — MODIFY: Add make_event factory fixture
    test_skill_exit_codes.py — CREATE: Exit code message tests
    test_skill_digest.py     — CREATE: Digest function tests
    test_skill_version.py    — CREATE: Version checking tests
    test_skill_template.py   — CREATE: SKILL.md template tests
    test_skill_init.py       — CREATE: Init SKILL.md scaffolding tests
```

---

### Task 1: Exit code message mapping

**Files:**
- Create: `e2e_agent/skill/__init__.py`
- Create: `e2e_agent/skill/exit_codes.py`
- Create: `tests/test_skill_exit_codes.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_skill_exit_codes.py
"""Tests for e2e_agent.skill.exit_codes — human-readable exit code messages."""

from e2e_agent.cli import exit_codes as codes
from e2e_agent.skill.exit_codes import exit_message


class TestExitMessage:
    """exit_message maps every CLI exit code to a human-readable string."""

    def test_success_message(self):
        assert exit_message(codes.SUCCESS) == "All flows completed successfully."

    def test_partial_mentions_abandoned(self):
        msg = exit_message(codes.PARTIAL)
        assert "abandoned" in msg.lower()

    def test_budget_exhausted_mentions_budget(self):
        msg = exit_message(codes.BUDGET_EXHAUSTED)
        assert "budget" in msg.lower()

    def test_user_cancelled(self):
        msg = exit_message(codes.USER_CANCELLED)
        assert "cancel" in msg.lower()

    def test_target_unreachable(self):
        msg = exit_message(codes.TARGET_UNREACHABLE)
        assert "reach" in msg.lower()

    def test_config_error_suggests_doctor(self):
        msg = exit_message(codes.CONFIG_ERROR)
        assert "doctor" in msg.lower()

    def test_auth_error_mentions_api_key(self):
        msg = exit_message(codes.AUTH_ERROR)
        assert "api key" in msg.lower()

    def test_version_mismatch_mentions_upgrade(self):
        msg = exit_message(codes.VERSION_MISMATCH)
        assert "version" in msg.lower()

    def test_internal_error(self):
        msg = exit_message(codes.INTERNAL_ERROR)
        assert "internal" in msg.lower()

    def test_unknown_code_includes_number(self):
        msg = exit_message(999)
        assert "999" in msg
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_skill_exit_codes.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'e2e_agent.skill'`

- [ ] **Step 3: Write minimal implementation**

Create an empty package init:

```python
# e2e_agent/skill/__init__.py
"""Claude Code skill adapter — chat digest, exit codes, version checking, template."""
```

Create the exit codes module:

```python
# e2e_agent/skill/exit_codes.py
"""Human-readable exit code messages for skill chat display (spec §8.3)."""

from __future__ import annotations

from e2e_agent.cli.exit_codes import (
    AUTH_ERROR,
    BUDGET_EXHAUSTED,
    CONFIG_ERROR,
    INTERNAL_ERROR,
    PARTIAL,
    SUCCESS,
    TARGET_UNREACHABLE,
    USER_CANCELLED,
    VERSION_MISMATCH,
)

_MESSAGES: dict[int, str] = {
    SUCCESS: "All flows completed successfully.",
    PARTIAL: "Some flows were abandoned. Check the report for details.",
    BUDGET_EXHAUSTED: "Budget cap reached before all flows completed.",
    USER_CANCELLED: "Job cancelled by user.",
    TARGET_UNREACHABLE: "Could not reach the target application. Is it running?",
    CONFIG_ERROR: "Configuration error. Run `e2e-agent doctor` to diagnose.",
    AUTH_ERROR: "Authentication error. Check your Anthropic API key.",
    VERSION_MISMATCH: (
        "CLI version does not match the expected version. "
        "Update with `pipx upgrade e2e-agent`."
    ),
    INTERNAL_ERROR: "Internal error. Check stderr output for details.",
}


def exit_message(code: int) -> str:
    """Map a CLI exit code to a human-readable message for skill chat."""
    return _MESSAGES.get(code, f"Unknown exit code: {code}")
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_skill_exit_codes.py -v`
Expected: 10 passed

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/skill/exit_codes.py e2e_agent/skill/__init__.py tests/test_skill_exit_codes.py && ruff format --check e2e_agent/skill/exit_codes.py e2e_agent/skill/__init__.py tests/test_skill_exit_codes.py
git add e2e_agent/skill/__init__.py e2e_agent/skill/exit_codes.py tests/test_skill_exit_codes.py
git commit -m "feat: add skill exit code message mapping (spec §8.3)"
```

---

### Task 2: make_event fixture and chat visibility filter

**Files:**
- Modify: `tests/conftest.py`
- Create: `e2e_agent/skill/digest.py`
- Create: `tests/test_skill_digest.py`

- [ ] **Step 1: Add the make_event fixture to conftest.py**

Append to `tests/conftest.py`:

```python
@pytest.fixture
def make_event():
    """Factory that builds Event subclass instances with sensible defaults for base fields."""

    def _make(cls, **overrides):
        base = {
            "event_id": "01TEST00000000000000000000",
            "seq": 1,
            "parent_event_id": None,
            "job_id": "test-job",
            "flow_id": None,
            "subagent": None,
            "timestamp": 1700000000.0,
            "level": "info",
        }
        base.update(overrides)
        return cls(**base)

    return _make
```

- [ ] **Step 2: Write the failing visibility tests**

```python
# tests/test_skill_digest.py
"""Tests for e2e_agent.skill.digest — chat digest functions."""

import pytest

from e2e_agent.events import (
    BudgetExhausted,
    BudgetWarning,
    ConfirmationRequired,
    DraftCompleted,
    DraftFailed,
    DraftStarted,
    DraftValidationRun,
    FailureClassified,
    FilePatched,
    FlakeCheckCompleted,
    FlowAbandoned,
    FlowCancelled,
    FlowCompleted,
    FlowDiscovered,
    FlowSkipped,
    FlowsPlanned,
    FlowStarted,
    IndexReady,
    IndexerWarning,
    JobCompleted,
    JobFailed,
    JobStarted,
    KnowledgeUpdated,
    TestRunCompleted,
    TestRunStarted,
)
from e2e_agent.skill.digest import CHAT_VISIBLE_TYPES, is_chat_visible


class TestChatVisibility:
    """is_chat_visible returns True only for §8.7 show-list events."""

    def test_visible_types_match_spec_section_8_7(self):
        expected = {
            FlowDiscovered,
            FlowCompleted,
            FlowAbandoned,
            TestRunCompleted,
            FailureClassified,
            BudgetWarning,
            ConfirmationRequired,
            JobCompleted,
        }
        assert set(CHAT_VISIBLE_TYPES) == expected

    @pytest.mark.parametrize(
        "cls",
        [
            FlowDiscovered,
            FlowCompleted,
            FlowAbandoned,
            TestRunCompleted,
            FailureClassified,
            BudgetWarning,
            ConfirmationRequired,
            JobCompleted,
        ],
    )
    def test_visible_events(self, make_event, cls):
        assert is_chat_visible(make_event(cls)) is True

    @pytest.mark.parametrize(
        "cls",
        [
            JobStarted,
            JobFailed,
            KnowledgeUpdated,
            IndexReady,
            IndexerWarning,
            FlowSkipped,
            FlowsPlanned,
            DraftStarted,
            DraftCompleted,
            DraftFailed,
            DraftValidationRun,
            TestRunStarted,
            FlakeCheckCompleted,
            FilePatched,
            FlowStarted,
            FlowCancelled,
            BudgetExhausted,
        ],
    )
    def test_non_visible_events(self, make_event, cls):
        assert is_chat_visible(make_event(cls)) is False
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `pytest tests/test_skill_digest.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'e2e_agent.skill.digest'`

- [ ] **Step 4: Write minimal implementation**

```python
# e2e_agent/skill/digest.py
"""Skill chat digest: event visibility and formatting per spec §8.7.

The skill shows a narrower set of events than the CLI's SURFACE_TYPES
(cli/output.py). This module defines the skill-specific visibility
filter and chat-optimized formatting.
"""

from __future__ import annotations

from e2e_agent.events import (
    BudgetWarning,
    ConfirmationRequired,
    Event,
    FailureClassified,
    FlowAbandoned,
    FlowCompleted,
    FlowDiscovered,
    JobCompleted,
    TestRunCompleted,
)

CHAT_VISIBLE_TYPES: tuple[type[Event], ...] = (
    FlowDiscovered,
    FlowCompleted,
    FlowAbandoned,
    TestRunCompleted,
    FailureClassified,
    BudgetWarning,
    ConfirmationRequired,
    JobCompleted,
)


def is_chat_visible(event: Event) -> bool:
    """Return True if the event should be surfaced in skill chat per §8.7."""
    return isinstance(event, CHAT_VISIBLE_TYPES)
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest tests/test_skill_digest.py -v`
Expected: 26 passed (1 set check + 8 visible + 17 non-visible)

- [ ] **Step 6: Lint and commit**

```bash
ruff check e2e_agent/skill/digest.py tests/test_skill_digest.py tests/conftest.py && ruff format --check e2e_agent/skill/digest.py tests/test_skill_digest.py tests/conftest.py
git add e2e_agent/skill/digest.py tests/test_skill_digest.py tests/conftest.py
git commit -m "feat: add skill chat visibility filter (spec §8.7)"
```

---

### Task 3: format_for_chat — flow events

**Files:**
- Modify: `tests/test_skill_digest.py`
- Modify: `e2e_agent/skill/digest.py`

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_skill_digest.py` — append a new import and test class. First, add `format_for_chat` to the import from `e2e_agent.skill.digest`:

```python
from e2e_agent.skill.digest import CHAT_VISIBLE_TYPES, format_for_chat, is_chat_visible
```

Then append the test class:

```python
class TestFormatForChatFlowEvents:
    """format_for_chat returns one-line strings for flow lifecycle events."""

    def test_flow_discovered(self, make_event):
        e = make_event(FlowDiscovered, title="Login flow", priority="p0", route="/login")
        assert format_for_chat(e) == "Discovered flow: Login flow [p0]"

    def test_flow_completed_green(self, make_event):
        e = make_event(FlowCompleted, status="green", iterations=3, duration_ms=5000)
        assert format_for_chat(e) == "Flow green: 3 iterations, 5000ms"

    def test_flow_completed_flaky(self, make_event):
        e = make_event(FlowCompleted, status="flaky", iterations=5, duration_ms=12000)
        assert format_for_chat(e) == "Flow flaky: 5 iterations, 12000ms"

    def test_flow_abandoned(self, make_event):
        e = make_event(FlowAbandoned, reason="selector_not_found after 8 iterations")
        assert format_for_chat(e) == "Flow abandoned: selector_not_found after 8 iterations"

    def test_non_visible_returns_none(self, make_event):
        e = make_event(JobStarted, mode="run")
        assert format_for_chat(e) is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_skill_digest.py::TestFormatForChatFlowEvents -v`
Expected: FAIL — `ImportError: cannot import name 'format_for_chat'`

- [ ] **Step 3: Write minimal implementation**

Add to `e2e_agent/skill/digest.py` after `is_chat_visible`:

```python
def format_for_chat(event: Event) -> str | None:
    """Format a visible event as a single chat line. Returns None for non-visible events."""
    match event:
        case FlowDiscovered(title=title, priority=pri):
            return f"Discovered flow: {title} [{pri}]"
        case FlowCompleted(status=st, iterations=it, duration_ms=ms):
            return f"Flow {st}: {it} iterations, {ms}ms"
        case FlowAbandoned(reason=reason):
            return f"Flow abandoned: {reason}"
        case _:
            return None
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_skill_digest.py -v`
Expected: 31 passed

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/skill/digest.py tests/test_skill_digest.py && ruff format --check e2e_agent/skill/digest.py tests/test_skill_digest.py
git add e2e_agent/skill/digest.py tests/test_skill_digest.py
git commit -m "feat: add format_for_chat flow event formatting (spec §8.7)"
```

---

### Task 4: format_for_chat — test and failure events

**Files:**
- Modify: `tests/test_skill_digest.py`
- Modify: `e2e_agent/skill/digest.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_skill_digest.py`:

```python
class TestFormatForChatTestEvents:
    """format_for_chat for TestRunCompleted and FailureClassified."""

    def test_test_run_completed(self, make_event):
        e = make_event(
            TestRunCompleted, spec_path="tests/login.spec.ts", status="passed", duration_ms=1200
        )
        assert format_for_chat(e) == "Test passed (1200ms)"

    def test_test_run_failed(self, make_event):
        e = make_event(TestRunCompleted, spec_path="tests/x.spec.ts", status="failed", duration_ms=800)
        assert format_for_chat(e) == "Test failed (800ms)"

    def test_failure_classified_top_label_only(self, make_event):
        e = make_event(
            FailureClassified, top_kind="selector_not_found", top_confidence=0.92, total_classifications=3
        )
        result = format_for_chat(e)
        assert result == "Failure: selector_not_found"
        assert "0.92" not in result
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_skill_digest.py::TestFormatForChatTestEvents -v`
Expected: FAIL — `AssertionError: assert None == 'Test passed (1200ms)'`

- [ ] **Step 3: Write minimal implementation**

In `e2e_agent/skill/digest.py`, add these match arms to `format_for_chat` **before** `case _`:

```python
        case TestRunCompleted(status=st, duration_ms=ms):
            return f"Test {st} ({ms}ms)"
        case FailureClassified(top_kind=kind):
            return f"Failure: {kind}"
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_skill_digest.py -v`
Expected: 34 passed

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/skill/digest.py tests/test_skill_digest.py && ruff format --check e2e_agent/skill/digest.py tests/test_skill_digest.py
git add e2e_agent/skill/digest.py tests/test_skill_digest.py
git commit -m "feat: add format_for_chat test and failure events (spec §8.7)"
```

---

### Task 5: format_for_chat — budget and lifecycle events

**Files:**
- Modify: `tests/test_skill_digest.py`
- Modify: `e2e_agent/skill/digest.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_skill_digest.py`:

```python
class TestFormatForChatBudgetEvents:
    """format_for_chat for BudgetWarning, ConfirmationRequired, JobCompleted."""

    def test_budget_warning(self, make_event):
        e = make_event(BudgetWarning, tokens_used=400_000, tokens_limit=500_000)
        assert format_for_chat(e) == "Budget warning: 80% tokens used (400000/500000)"

    def test_budget_warning_zero_limit(self, make_event):
        e = make_event(BudgetWarning, tokens_used=0, tokens_limit=0)
        assert "0%" in format_for_chat(e)

    def test_confirmation_required(self, make_event):
        e = make_event(ConfirmationRequired, prompt="Soft budget cap reached. Continue?")
        assert format_for_chat(e) == "Confirmation needed: Soft budget cap reached. Continue?"

    def test_job_completed_success(self, make_event):
        e = make_event(JobCompleted, status="success", result_count=5, total_usd=0.42)
        assert format_for_chat(e) == "Job success: 5 results ($0.42)"

    def test_job_completed_partial(self, make_event):
        e = make_event(JobCompleted, status="partial", result_count=2, total_usd=0.18)
        assert format_for_chat(e) == "Job partial: 2 results ($0.18)"

    @pytest.mark.parametrize("cls", list(CHAT_VISIBLE_TYPES))
    def test_every_visible_type_has_formatter(self, make_event, cls):
        """Every type in CHAT_VISIBLE_TYPES must return non-None from format_for_chat."""
        result = format_for_chat(make_event(cls))
        assert result is not None, f"format_for_chat returned None for {cls.__name__}"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_skill_digest.py::TestFormatForChatBudgetEvents -v`
Expected: FAIL — `AssertionError: assert None == 'Budget warning: ...'`

- [ ] **Step 3: Write minimal implementation**

In `e2e_agent/skill/digest.py`, add these match arms to `format_for_chat` **before** `case _`:

```python
        case BudgetWarning(tokens_used=used, tokens_limit=limit):
            pct = (used / limit * 100) if limit > 0 else 0
            return f"Budget warning: {pct:.0f}% tokens used ({used}/{limit})"
        case ConfirmationRequired(prompt=prompt):
            return f"Confirmation needed: {prompt}"
        case JobCompleted(status=st, result_count=n, total_usd=usd):
            return f"Job {st}: {n} results (${usd:.2f})"
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_skill_digest.py -v`
Expected: 47 passed (39 prior + 8 parametrized completeness checks)

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/skill/digest.py tests/test_skill_digest.py && ruff format --check e2e_agent/skill/digest.py tests/test_skill_digest.py
git add e2e_agent/skill/digest.py tests/test_skill_digest.py
git commit -m "feat: add format_for_chat budget and lifecycle events (spec §8.7)"
```

---

### Task 6: format_confirmation_prompt

**Files:**
- Modify: `tests/test_skill_digest.py`
- Modify: `e2e_agent/skill/digest.py`

- [ ] **Step 1: Write the failing tests**

Add `format_confirmation_prompt` to the import line in `tests/test_skill_digest.py`:

```python
from e2e_agent.skill.digest import (
    CHAT_VISIBLE_TYPES,
    format_confirmation_prompt,
    format_for_chat,
    is_chat_visible,
)
```

Append the test class:

```python
class TestFormatConfirmationPrompt:
    """format_confirmation_prompt returns a detailed prompt with numbered options."""

    def test_basic_prompt_with_options(self, make_event):
        e = make_event(
            ConfirmationRequired,
            prompt="Soft budget cap reached. Continue?",
            options=["stop", "continue"],
            default="stop",
        )
        result = format_confirmation_prompt(e)
        assert "Soft budget cap reached" in result
        assert "1. stop (default)" in result
        assert "2. continue" in result

    def test_default_marker_on_correct_option(self, make_event):
        e = make_event(
            ConfirmationRequired, prompt="Choose:", options=["a", "b", "c"], default="b"
        )
        result = format_confirmation_prompt(e)
        assert "1. a\n" in result or "1. a" in result
        assert "2. b (default)" in result
        assert "3. c" in result
        assert "(default)" not in result.split("1. a")[0]

    def test_single_option(self, make_event):
        e = make_event(
            ConfirmationRequired, prompt="Proceed?", options=["ok"], default="ok"
        )
        result = format_confirmation_prompt(e)
        assert "1. ok (default)" in result
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_skill_digest.py::TestFormatConfirmationPrompt -v`
Expected: FAIL — `ImportError: cannot import name 'format_confirmation_prompt'`

- [ ] **Step 3: Write minimal implementation**

Add to `e2e_agent/skill/digest.py` after `format_for_chat`:

```python
def format_confirmation_prompt(event: ConfirmationRequired) -> str:
    """Format a ConfirmationRequired event as an interactive prompt for the user."""
    lines = [event.prompt, ""]
    for i, opt in enumerate(event.options, 1):
        marker = " (default)" if opt == event.default else ""
        lines.append(f"  {i}. {opt}{marker}")
    return "\n".join(lines)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_skill_digest.py -v`
Expected: 42 passed

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/skill/digest.py tests/test_skill_digest.py && ruff format --check e2e_agent/skill/digest.py tests/test_skill_digest.py
git add e2e_agent/skill/digest.py tests/test_skill_digest.py
git commit -m "feat: add format_confirmation_prompt for skill bridging (spec §8.7)"
```

---

### Task 7: format_skill_report

**Files:**
- Modify: `tests/test_skill_digest.py`
- Modify: `e2e_agent/skill/digest.py`

- [ ] **Step 1: Write the failing tests**

Add `format_skill_report` to the import line and add new imports at the top of `tests/test_skill_digest.py`:

```python
from e2e_agent.coordinator.types import JobResult
from e2e_agent.types import BudgetUsage, RunArtifacts, RunReport
```

```python
from e2e_agent.skill.digest import (
    CHAT_VISIBLE_TYPES,
    format_confirmation_prompt,
    format_for_chat,
    format_skill_report,
    is_chat_visible,
)
```

Append the test class:

```python
class TestFormatSkillReport:
    """format_skill_report renders a markdown summary of a JobResult."""

    def _artifacts(self):
        return RunArtifacts(
            trace_zip_url=None,
            video_url=None,
            html_report_url=None,
            screenshots=[],
            har_url=None,
            raw_logs_url=None,
        )

    def _budget(self, **overrides):
        defaults = {"tokens": {}, "usd": {}, "wall_seconds": 0.0, "iterations": 0}
        defaults.update(overrides)
        return BudgetUsage(**defaults)

    def _report(self, **overrides):
        defaults = {
            "flow_id": "test-flow",
            "test_id": "t-001",
            "status": "green",
            "iterations": 1,
            "flake_runs_passed": 3,
            "duration_ms": 5000,
            "playwright_version": "1.40.0",
            "final_path": "tests/test.spec.ts",
            "failure": None,
            "artifacts": self._artifacts(),
            "cost": self._budget(),
            "diff_vs_prior_green": None,
        }
        defaults.update(overrides)
        return RunReport(**defaults)

    def test_success_report(self):
        result = JobResult(
            job_id="j1",
            status="success",
            results=[self._report(flow_id="login", final_path="tests/login.spec.ts")],
            budget=self._budget(usd={"author": 0.25}, wall_seconds=120.0),
            flows_discovered=3,
            flows_completed=1,
            flows_abandoned=0,
            flows_cancelled=0,
            duration_ms=120_000,
        )
        report = format_skill_report(result)
        assert "## E2E Agent Report" in report
        assert "**Status:** success" in report
        assert "3 discovered" in report
        assert "1 completed" in report
        assert "[PASS] login" in report
        assert "`tests/login.spec.ts`" in report
        assert "$0.25" in report
        assert "2m 0s" in report

    def test_partial_with_abandoned(self):
        result = JobResult(
            job_id="j2",
            status="partial",
            results=[self._report(flow_id="checkout", status="abandoned", final_path=None)],
            budget=self._budget(),
            flows_discovered=1,
            flows_completed=0,
            flows_abandoned=1,
            flows_cancelled=0,
            duration_ms=30_000,
        )
        report = format_skill_report(result)
        assert "partial" in report
        assert "1 abandoned" in report
        assert "[SKIP] checkout" in report
        assert "`" not in report.split("[SKIP] checkout")[1].split("\n")[0]

    def test_empty_results(self):
        result = JobResult(
            job_id="j3",
            status="failed",
            results=[],
            budget=self._budget(),
            flows_discovered=0,
            flows_completed=0,
            flows_abandoned=0,
            flows_cancelled=0,
            duration_ms=5000,
        )
        report = format_skill_report(result)
        assert "failed" in report
        assert "0 discovered" in report
        assert "5s" in report

    def test_short_duration_seconds(self):
        result = JobResult(
            job_id="j4",
            status="success",
            results=[],
            budget=self._budget(),
            flows_discovered=0,
            flows_completed=0,
            flows_abandoned=0,
            flows_cancelled=0,
            duration_ms=45_000,
        )
        report = format_skill_report(result)
        assert "45s" in report

    def test_no_cost_shown_when_zero(self):
        result = JobResult(
            job_id="j5",
            status="success",
            results=[],
            budget=self._budget(),
            flows_discovered=0,
            flows_completed=0,
            flows_abandoned=0,
            flows_cancelled=0,
            duration_ms=1000,
        )
        report = format_skill_report(result)
        assert "Cost" not in report

    def test_report_shows_failure_kind(self):
        from e2e_agent.enums import FailureKind
        from e2e_agent.types import ClassifiedFailure, FailureSummary

        failure = FailureSummary(
            classes=[
                ClassifiedFailure(
                    kind=FailureKind.SELECTOR_NOT_FOUND,
                    confidence=0.95,
                    rationale="element missing",
                    suggested_fix="selector_swap",
                )
            ],
            excerpt="button not found",
            suggested_owner="test",
            screenshot_url=None,
            trace_url=None,
            console_log_url=None,
            network_log_url=None,
            raw_report_url="http://example.com/report",
        )
        result = JobResult(
            job_id="j6",
            status="partial",
            results=[self._report(flow_id="checkout", status="red", failure=failure)],
            budget=self._budget(),
            flows_discovered=1,
            flows_completed=0,
            flows_abandoned=0,
            flows_cancelled=0,
            duration_ms=10_000,
        )
        report = format_skill_report(result)
        assert "[FAIL] checkout" in report
        assert "selector_not_found" in report
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_skill_digest.py::TestFormatSkillReport -v`
Expected: FAIL — `ImportError: cannot import name 'format_skill_report'`

- [ ] **Step 3: Write minimal implementation**

Add to `e2e_agent/skill/digest.py`. First update the imports at the top to add the `TYPE_CHECKING` guard for `JobResult`:

```python
from __future__ import annotations

from typing import TYPE_CHECKING

from e2e_agent.events import (
    BudgetWarning,
    ConfirmationRequired,
    Event,
    FailureClassified,
    FlowAbandoned,
    FlowCompleted,
    FlowDiscovered,
    JobCompleted,
    TestRunCompleted,
)

if TYPE_CHECKING:
    from e2e_agent.coordinator.types import JobResult
```

Then add the functions after `format_confirmation_prompt`:

```python
_STATUS_LABELS: dict[str, str] = {
    "green": "PASS",
    "flaky": "FLAKY",
    "red": "FAIL",
    "abandoned": "SKIP",
}


def _format_duration(ms: int) -> str:
    s = ms // 1000
    if s < 60:
        return f"{s}s"
    m, s = divmod(s, 60)
    return f"{m}m {s}s"


def format_skill_report(result: JobResult) -> str:
    """Format a JobResult as a markdown report for skill chat."""
    lines = [
        "## E2E Agent Report",
        "",
        f"**Status:** {result.status}",
        (
            f"**Flows:** {result.flows_discovered} discovered, "
            f"{result.flows_completed} completed, "
            f"{result.flows_abandoned} abandoned"
        ),
    ]
    if result.results:
        lines.append("")
        for r in result.results:
            label = _STATUS_LABELS.get(r.status, "?")
            path_part = f" → `{r.final_path}`" if r.final_path else ""
            fail_part = ""
            if r.failure and r.failure.classes:
                fail_part = f" ({r.failure.classes[0].kind.value})"
            lines.append(f"- [{label}] {r.flow_id}{fail_part}{path_part}")
    total_usd = sum(result.budget.usd.values()) if result.budget.usd else 0.0
    lines.append("")
    parts = []
    if total_usd > 0:
        parts.append(f"**Cost:** ${total_usd:.2f}")
    parts.append(f"**Duration:** {_format_duration(result.duration_ms)}")
    lines.append(" | ".join(parts))
    return "\n".join(lines)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_skill_digest.py -v`
Expected: 49 passed

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/skill/digest.py tests/test_skill_digest.py && ruff format --check e2e_agent/skill/digest.py tests/test_skill_digest.py
git add e2e_agent/skill/digest.py tests/test_skill_digest.py
git commit -m "feat: add format_skill_report markdown summary (spec §8.7)"
```

---

### Task 8: digest_events generator

**Files:**
- Modify: `tests/test_skill_digest.py`
- Modify: `e2e_agent/skill/digest.py`

- [ ] **Step 1: Write the failing tests**

Add `digest_events` to the import in `tests/test_skill_digest.py`:

```python
from e2e_agent.skill.digest import (
    CHAT_VISIBLE_TYPES,
    digest_events,
    format_confirmation_prompt,
    format_for_chat,
    format_skill_report,
    is_chat_visible,
)
```

Append the test class:

```python
class TestDigestEvents:
    """digest_events yields formatted lines for visible events only."""

    def test_filters_and_formats(self, make_event):
        events = [
            make_event(JobStarted, mode="run"),
            make_event(FlowDiscovered, title="Login", priority="p0", route="/login"),
            make_event(DraftStarted, mode="new"),
            make_event(FlowCompleted, status="green", iterations=3, duration_ms=5000),
        ]
        result = list(digest_events(events))
        assert len(result) == 2
        assert result[0] == "Discovered flow: Login [p0]"
        assert result[1] == "Flow green: 3 iterations, 5000ms"

    def test_empty_input(self):
        assert list(digest_events([])) == []

    def test_all_non_visible(self, make_event):
        events = [make_event(JobStarted, mode="run"), make_event(DraftStarted, mode="new")]
        assert list(digest_events(events)) == []

    def test_is_lazy_iterator(self, make_event):
        events = [make_event(FlowDiscovered, title="X", priority="p1", route="/x")]
        result = digest_events(events)
        assert hasattr(result, "__next__")
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_skill_digest.py::TestDigestEvents -v`
Expected: FAIL — `ImportError: cannot import name 'digest_events'`

- [ ] **Step 3: Write minimal implementation**

Add to `e2e_agent/skill/digest.py` after `format_skill_report`:

```python
def digest_events(events: Iterable[Event]) -> Iterator[str]:
    """Yield formatted chat lines for visible events in sequence."""
    for event in events:
        line = format_for_chat(event)
        if line is not None:
            yield line
```

Add the `Iterable` and `Iterator` imports to the top of `e2e_agent/skill/digest.py`:

```python
from collections.abc import Iterable, Iterator
```

Place this immediately after `from __future__ import annotations`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_skill_digest.py -v`
Expected: 51 passed

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/skill/digest.py tests/test_skill_digest.py && ruff format --check e2e_agent/skill/digest.py tests/test_skill_digest.py
git add e2e_agent/skill/digest.py tests/test_skill_digest.py
git commit -m "feat: add digest_events lazy stream processor (spec §8.7)"
```

---

### Task 9: CLI version checking

**Files:**
- Create: `e2e_agent/skill/version.py`
- Create: `tests/test_skill_version.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_skill_version.py
"""Tests for e2e_agent.skill.version — CLI version checking."""

import pytest

from e2e_agent.skill.version import CLI_MIN_VERSION, check_cli_version, parse_version


class TestParseVersion:
    """parse_version extracts a numeric tuple from version strings."""

    def test_three_part(self):
        assert parse_version("1.2.3") == (1, 2, 3)

    def test_two_part(self):
        assert parse_version("1.2") == (1, 2)

    def test_dev_suffix_stripped(self):
        assert parse_version("0.1.0.dev0") == (0, 1, 0)

    def test_rc_suffix_stripped(self):
        assert parse_version("1.0.0rc1") == (1, 0, 0)

    def test_v_prefix(self):
        assert parse_version("v1.2.3") == (1, 2, 3)

    def test_invalid_raises(self):
        with pytest.raises(ValueError, match="Invalid version"):
            parse_version("not-a-version")

    def test_empty_raises(self):
        with pytest.raises(ValueError, match="Invalid version"):
            parse_version("")


class TestCheckCliVersion:
    """check_cli_version returns True when version >= min_version."""

    def test_exact_match(self):
        assert check_cli_version("0.1.0") is True

    def test_newer_patch(self):
        assert check_cli_version("0.1.1") is True

    def test_newer_major(self):
        assert check_cli_version("1.0.0") is True

    def test_older_patch(self):
        assert check_cli_version("0.0.9", min_version="0.1.0") is False

    def test_dev_version_accepted(self):
        assert check_cli_version("0.1.0.dev0") is True

    def test_custom_min_newer(self):
        assert check_cli_version("2.0.0", min_version="1.5.0") is True

    def test_custom_min_older(self):
        assert check_cli_version("1.4.9", min_version="1.5.0") is False


class TestCliMinVersion:
    """CLI_MIN_VERSION is a valid parseable version string."""

    def test_is_parseable(self):
        parts = parse_version(CLI_MIN_VERSION)
        assert len(parts) >= 2

    def test_matches_package_version(self):
        import e2e_agent

        assert check_cli_version(e2e_agent.__version__)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_skill_version.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'e2e_agent.skill.version'`

- [ ] **Step 3: Write minimal implementation**

```python
# e2e_agent/skill/version.py
"""CLI version checking for skill compatibility (spec §8.1)."""

from __future__ import annotations

import re

CLI_MIN_VERSION = "0.1.0"


def parse_version(version_str: str) -> tuple[int, ...]:
    """Extract numeric version tuple from a version string.

    Strips suffixes like .dev0, rc1, etc.
    """
    match = re.match(r"v?(\d+(?:\.\d+)*)", version_str)
    if not match:
        raise ValueError(f"Invalid version string: {version_str!r}")
    return tuple(int(p) for p in match.group(1).split("."))


def check_cli_version(version_str: str, *, min_version: str = CLI_MIN_VERSION) -> bool:
    """Return True if version_str >= min_version."""
    return parse_version(version_str) >= parse_version(min_version)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_skill_version.py -v`
Expected: 12 passed

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/skill/version.py tests/test_skill_version.py && ruff format --check e2e_agent/skill/version.py tests/test_skill_version.py
git add e2e_agent/skill/version.py tests/test_skill_version.py
git commit -m "feat: add CLI version checking for skill compatibility (spec §8.1)"
```

---

### Task 10: SKILL_MD_TEMPLATE

**Files:**
- Create: `e2e_agent/skill/template.py`
- Create: `tests/test_skill_template.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_skill_template.py
"""Tests for e2e_agent.skill.template — SKILL.md template content."""

from e2e_agent.skill.template import SKILL_MD_TEMPLATE


class TestSkillMdTemplate:
    """SKILL_MD_TEMPLATE contains all required sections per spec §8.1."""

    def test_is_non_empty(self):
        assert len(SKILL_MD_TEMPLATE.strip()) > 100

    def test_has_yaml_frontmatter(self):
        assert SKILL_MD_TEMPLATE.startswith("---\n")
        assert "\nname: e2e-agent\n" in SKILL_MD_TEMPLATE

    def test_has_description_in_frontmatter(self):
        assert "description:" in SKILL_MD_TEMPLATE.split("---")[1]

    def test_mentions_when_to_invoke(self):
        lower = SKILL_MD_TEMPLATE.lower()
        assert "when to invoke" in lower or "when to use" in lower

    def test_has_prerequisites(self):
        assert "## Prerequisites" in SKILL_MD_TEMPLATE

    def test_has_run_command(self):
        assert "e2e-agent run" in SKILL_MD_TEMPLATE

    def test_has_json_events_flag(self):
        assert "--json-events" in SKILL_MD_TEMPLATE

    def test_lists_visible_event_types(self):
        assert "FlowDiscovered" in SKILL_MD_TEMPLATE
        assert "FlowCompleted" in SKILL_MD_TEMPLATE
        assert "JobCompleted" in SKILL_MD_TEMPLATE
        assert "FailureClassified" in SKILL_MD_TEMPLATE

    def test_has_confirmation_handling(self):
        assert "ConfirmationRequired" in SKILL_MD_TEMPLATE

    def test_has_exit_codes(self):
        assert "Exit code" in SKILL_MD_TEMPLATE or "exit code" in SKILL_MD_TEMPLATE

    def test_mentions_install_command(self):
        assert "pipx install e2e-agent" in SKILL_MD_TEMPLATE

    def test_mentions_init_command(self):
        assert "e2e-agent init" in SKILL_MD_TEMPLATE

    def test_mentions_doctor_for_config_errors(self):
        assert "e2e-agent doctor" in SKILL_MD_TEMPLATE

    def test_has_credentials_section(self):
        assert ".env.e2e" in SKILL_MD_TEMPLATE

    def test_has_lock_file_mention(self):
        lower = SKILL_MD_TEMPLATE.lower()
        assert "lock" in lower
        assert "another job" in lower or "already running" in lower

    def test_has_version_check(self):
        assert "e2e-agent --version" in SKILL_MD_TEMPLATE
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_skill_template.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'e2e_agent.skill.template'`

- [ ] **Step 3: Write minimal implementation**

```python
# e2e_agent/skill/template.py
"""SKILL.md template for Claude Code skill scaffolding (spec §8.1)."""

SKILL_MD_TEMPLATE = """\
---
name: e2e-agent
description: >
  Author end-to-end Playwright tests from natural language descriptions.
  Invoke when the user asks to write, generate, or create E2E tests for a web
  application, or to test a user flow in the browser.
---

# E2E Test Agent

Generates green, flake-checked Playwright TypeScript tests through a
self-correcting loop: discover flows, author tests, run, classify failures,
fix, and repeat until green or budget exhausted.

## When to invoke

- User asks to write, generate, or create E2E, end-to-end, or integration tests
- User asks to test a user flow or feature in the browser
- User mentions Playwright test authoring or generation

## Prerequisites

1. **CLI installed:** Run `e2e-agent --version`. If not found, tell the user:
   `pipx install e2e-agent`

2. **Project initialized:** Check for `.e2e-agent/config.yaml`. If missing:
   `e2e-agent init`

3. **App running:** The `base_url` in `.e2e-agent/config.yaml` must be reachable.

## Running the agent

Gather a natural-language prompt describing which flows to test, then run:

```bash
e2e-agent run --json-events --prompt "<prompt from user>" [--scope <route>]
```

## Reading output

The CLI emits one JSON object per line on stdout. Each has a `type` field.

### Events to show the user

| `type` | Format |
|--------|--------|
| `FlowDiscovered` | Discovered flow: {title} [{priority}] |
| `FlowCompleted` | Flow {status}: {iterations} iterations, {duration_ms}ms |
| `FlowAbandoned` | Flow abandoned: {reason} |
| `TestRunCompleted` | Test {status} ({duration_ms}ms) |
| `FailureClassified` | Failure: {top_kind} |
| `BudgetWarning` | Budget warning: {tokens_used}/{tokens_limit} tokens |
| `JobCompleted` | Job {status}: {result_count} results (${total_usd}) |

All other event types are internal. Do not display them.

### Handling ConfirmationRequired

When `type` is `ConfirmationRequired`:

1. Show the `prompt` field to the user
2. Present `options` as numbered choices
3. Mark which option is `default`
4. Wait for the user to choose

## Exit codes

| Code | Meaning | Action |
|------|---------|--------|
| 0 | All flows green | Report success |
| 2 | Some flows abandoned | Show failure reasons |
| 10 | Budget exhausted | Suggest increasing budget or narrowing scope |
| 20 | User cancelled | Acknowledge |
| 30 | Target unreachable | Ask user to start dev server |
| 40 | Config error | Run `e2e-agent doctor` |
| 50 | Auth error | Check Anthropic API key |
| 51 | Version mismatch | Run `pipx upgrade e2e-agent` |
| 60 | Internal error | Show stderr, suggest filing a bug |

## Credentials

The agent reads credentials from `.env.e2e` in the project root (not `.env`).
If the user needs auth roles, ensure `.env.e2e` contains the required
`E2E_EMAIL_*` and `E2E_PASSWORD_*` variables. This file should be in `.gitignore`.

## Concurrency

Only one agent job runs per project at a time. A lock file at
`.e2e-agent/lock` prevents concurrent runs. If the CLI reports "another job is
already running", check whether a previous run crashed and left a stale lock.
Delete `.e2e-agent/lock` manually to recover.

## After completion

Summarize: status, flows discovered/completed/abandoned, per-test status and
file paths, total cost and duration.
"""
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_skill_template.py -v`
Expected: 16 passed

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/skill/template.py tests/test_skill_template.py && ruff format --check e2e_agent/skill/template.py tests/test_skill_template.py
git add e2e_agent/skill/template.py tests/test_skill_template.py
git commit -m "feat: add SKILL_MD_TEMPLATE for Claude Code skill (spec §8.1)"
```

---

### Task 11: Init command scaffolds SKILL.md

**Files:**
- Modify: `e2e_agent/cli/init_cmd.py`
- Create: `tests/test_skill_init.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_skill_init.py
"""Tests for SKILL.md scaffolding during e2e-agent init."""

from pathlib import Path

import pytest

from e2e_agent.cli.init_cmd import cmd_init
from e2e_agent.skill.template import SKILL_MD_TEMPLATE


@pytest.fixture
def project_with_playwright(tmp_path: Path) -> Path:
    """A minimal project where Playwright is already installed."""
    (tmp_path / "package.json").write_text(
        '{"name":"test","devDependencies":{"@playwright/test":"1.40.0"}}'
    )
    (tmp_path / "playwright.config.ts").write_text("export default {}")
    return tmp_path


class TestInitSkillScaffolding:
    """cmd_init scaffolds .claude/skills/e2e-agent/SKILL.md."""

    async def test_init_creates_skill_md(self, project_with_playwright):
        await cmd_init(project_root=project_with_playwright, yes=True)
        skill_path = (
            project_with_playwright / ".claude" / "skills" / "e2e-agent" / "SKILL.md"
        )
        assert skill_path.exists()
        assert skill_path.read_text(encoding="utf-8") == SKILL_MD_TEMPLATE

    async def test_does_not_overwrite_existing_skill(self, project_with_playwright):
        skill_dir = project_with_playwright / ".claude" / "skills" / "e2e-agent"
        skill_dir.mkdir(parents=True)
        custom = "# Custom skill content"
        (skill_dir / "SKILL.md").write_text(custom, encoding="utf-8")
        await cmd_init(project_root=project_with_playwright, yes=True)
        assert (skill_dir / "SKILL.md").read_text(encoding="utf-8") == custom

    async def test_reinit_scaffolds_skill_if_missing(self, project_with_playwright):
        await cmd_init(project_root=project_with_playwright, yes=True)
        skill_path = (
            project_with_playwright / ".claude" / "skills" / "e2e-agent" / "SKILL.md"
        )
        assert skill_path.exists()
        skill_path.unlink()
        await cmd_init(project_root=project_with_playwright, yes=True)
        assert skill_path.exists()
        assert skill_path.read_text(encoding="utf-8") == SKILL_MD_TEMPLATE
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_skill_init.py -v`
Expected: FAIL — `AssertionError: assert False` (skill path does not exist because init doesn't create it yet)

- [ ] **Step 3: Write minimal implementation**

Modify `e2e_agent/cli/init_cmd.py`. Add a helper function and call it from both code paths in `cmd_init`:

Add this function before `cmd_init`:

```python
def _scaffold_skill_md(project_root: Path) -> None:
    """Write .claude/skills/e2e-agent/SKILL.md if it does not already exist."""
    from e2e_agent.skill.template import SKILL_MD_TEMPLATE

    skill_path = project_root / ".claude" / "skills" / "e2e-agent" / "SKILL.md"
    if skill_path.exists():
        return
    skill_path.parent.mkdir(parents=True, exist_ok=True)
    skill_path.write_text(SKILL_MD_TEMPLATE, encoding="utf-8")
```

In `cmd_init`, add `_scaffold_skill_md(project_root)` in both the early-return path (when config already exists) and the normal path (after writing .gitignore, before the final print). The early-return block becomes:

```python
    if config_path.exists():
        _scaffold_skill_md(project_root)
        print(f"Already initialized: {config_path}")
        return SUCCESS
```

And before the final print statements, add:

```python
    _scaffold_skill_md(project_root)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_skill_init.py -v`
Expected: 3 passed

Also verify existing init tests still pass:

Run: `pytest tests/test_cli_init.py -v`
Expected: all existing tests pass

- [ ] **Step 5: Lint and commit**

```bash
ruff check e2e_agent/cli/init_cmd.py tests/test_skill_init.py && ruff format --check e2e_agent/cli/init_cmd.py tests/test_skill_init.py
git add e2e_agent/cli/init_cmd.py tests/test_skill_init.py
git commit -m "feat: scaffold SKILL.md during e2e-agent init (spec §8.4)"
```

---

### Task 12: Package __init__.py exports and full test suite

**Files:**
- Modify: `e2e_agent/skill/__init__.py`
- Run full test suite

- [ ] **Step 1: Write the failing import test**

Add to the end of `tests/test_skill_exit_codes.py`:

```python
class TestPackageExports:
    """All public names are importable from e2e_agent.skill."""

    def test_all_exports(self):
        from e2e_agent.skill import (
            CHAT_VISIBLE_TYPES,
            CLI_MIN_VERSION,
            SKILL_MD_TEMPLATE,
            check_cli_version,
            digest_events,
            exit_message,
            format_confirmation_prompt,
            format_for_chat,
            format_skill_report,
            is_chat_visible,
            parse_version,
        )
        assert callable(exit_message)
        assert callable(is_chat_visible)
        assert callable(format_for_chat)
        assert callable(format_confirmation_prompt)
        assert callable(format_skill_report)
        assert callable(digest_events)
        assert callable(check_cli_version)
        assert callable(parse_version)
        assert isinstance(CHAT_VISIBLE_TYPES, tuple)
        assert isinstance(CLI_MIN_VERSION, str)
        assert isinstance(SKILL_MD_TEMPLATE, str)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_skill_exit_codes.py::TestPackageExports -v`
Expected: FAIL — `ImportError: cannot import name 'CHAT_VISIBLE_TYPES' from 'e2e_agent.skill'`

- [ ] **Step 3: Write the package init with all exports**

```python
# e2e_agent/skill/__init__.py
"""Claude Code skill adapter — chat digest, exit codes, version checking, template."""

from e2e_agent.skill.digest import (
    CHAT_VISIBLE_TYPES,
    digest_events,
    format_confirmation_prompt,
    format_for_chat,
    format_skill_report,
    is_chat_visible,
)
from e2e_agent.skill.exit_codes import exit_message
from e2e_agent.skill.template import SKILL_MD_TEMPLATE
from e2e_agent.skill.version import CLI_MIN_VERSION, check_cli_version, parse_version

__all__ = [
    "CHAT_VISIBLE_TYPES",
    "CLI_MIN_VERSION",
    "SKILL_MD_TEMPLATE",
    "check_cli_version",
    "digest_events",
    "exit_message",
    "format_confirmation_prompt",
    "format_for_chat",
    "format_skill_report",
    "is_chat_visible",
    "parse_version",
]
```

- [ ] **Step 4: Run full test suite**

Run: `pytest tests/test_skill_exit_codes.py tests/test_skill_digest.py tests/test_skill_version.py tests/test_skill_template.py tests/test_skill_init.py -v`
Expected: all tests pass

Run: `pytest -q`
Expected: all tests pass (no regressions)

- [ ] **Step 5: Lint everything and commit**

```bash
ruff check e2e_agent/skill/ tests/test_skill_*.py && ruff format --check e2e_agent/skill/ tests/test_skill_*.py
git add e2e_agent/skill/__init__.py tests/test_skill_exit_codes.py
git commit -m "chore: add __all__ exports for skill adapter package"
```
