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
