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
    IndexerWarning,
    IndexReady,
    JobCompleted,
    JobFailed,
    JobStarted,
    KnowledgeUpdated,
    TestRunCompleted,
    TestRunStarted,
)
from e2e_agent.skill.digest import (
    CHAT_VISIBLE_TYPES,
    format_confirmation_prompt,
    format_for_chat,
    is_chat_visible,
)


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
