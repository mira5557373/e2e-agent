"""Tests for e2e_agent.skill.digest — chat digest functions."""

import pytest

from e2e_agent.coordinator.types import JobResult
from e2e_agent.events import (
    A11yReport,
    BudgetExhausted,
    BudgetWarning,
    ChoiceRequested,
    ChoiceResolved,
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
    IndexerWarning,
    IndexReady,
    JobCompleted,
    JobFailed,
    JobStarted,
    KnowledgeUpdated,
    TestRunCompleted,
    TestRunStarted,
    VisualRegression,
)
from e2e_agent.skill.digest import (
    CHAT_VISIBLE_TYPES,
    digest_events,
    format_choice_prompt,
    format_confirmation_prompt,
    format_for_chat,
    format_skill_report,
    is_chat_visible,
)
from e2e_agent.types import BudgetUsage, RunArtifacts, RunReport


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
            ChoiceRequested,
            ChoiceResolved,
            JobCompleted,
            A11yReport,
            VisualRegression,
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


class TestFormatForChatTestEvents:
    """format_for_chat for TestRunCompleted and FailureClassified."""

    def test_test_run_completed(self, make_event):
        e = make_event(
            TestRunCompleted, spec_path="tests/login.spec.ts", status="passed", duration_ms=1200
        )
        assert format_for_chat(e) == "Test passed (1200ms)"

    def test_test_run_failed(self, make_event):
        e = make_event(
            TestRunCompleted, spec_path="tests/x.spec.ts", status="failed", duration_ms=800
        )
        assert format_for_chat(e) == "Test failed (800ms)"

    def test_failure_classified_top_label_only(self, make_event):
        e = make_event(
            FailureClassified,
            top_kind="selector_not_found",
            top_confidence=0.92,
            total_classifications=3,
        )
        result = format_for_chat(e)
        assert result == "Failure: selector_not_found"
        assert "0.92" not in result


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
        e = make_event(ConfirmationRequired, prompt="Choose:", options=["a", "b", "c"], default="b")
        result = format_confirmation_prompt(e)
        assert "1. a\n" in result or "1. a" in result
        assert "2. b (default)" in result
        assert "3. c" in result
        assert "(default)" not in result.split("1. a")[0]

    def test_single_option(self, make_event):
        e = make_event(ConfirmationRequired, prompt="Proceed?", options=["ok"], default="ok")
        result = format_confirmation_prompt(e)
        assert "1. ok (default)" in result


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


class TestChoiceDigest:
    def test_choice_requested_is_chat_visible(self, make_event):
        ev = make_event(ChoiceRequested, choice_id="c1", prompt="Pick")
        assert is_chat_visible(ev)

    def test_choice_resolved_is_chat_visible(self, make_event):
        ev = make_event(ChoiceResolved, choice_id="c1", selected="a", resolved_by="user")
        assert is_chat_visible(ev)

    def test_format_for_chat_choice_requested(self, make_event):
        ev = make_event(ChoiceRequested, choice_id="c1", prompt="Continue?")
        line = format_for_chat(ev)
        assert line == "Choice needed: Continue?"

    def test_format_for_chat_choice_resolved(self, make_event):
        ev = make_event(ChoiceResolved, choice_id="c1", selected="continue", resolved_by="user")
        line = format_for_chat(ev)
        assert line == "Choice: continue (resolved by user)"

    def test_format_choice_prompt_numbered_options(self, make_event):
        ev = make_event(
            ChoiceRequested,
            choice_id="c1",
            prompt="Which flow?",
            options=["login", "checkout", "search"],
            default="login",
            timeout_ms=30_000,
        )
        out = format_choice_prompt(ev)
        assert "Which flow?" in out
        assert "1. login (default)" in out
        assert "2. checkout" in out
        assert "3. search" in out
        assert "30s" in out

    def test_format_choice_prompt_no_timeout(self, make_event):
        ev = make_event(
            ChoiceRequested,
            choice_id="c1",
            prompt="Pick",
            options=["a", "b"],
            default="a",
            timeout_ms=0,
        )
        out = format_choice_prompt(ev)
        assert "Timeout" not in out
