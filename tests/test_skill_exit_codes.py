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
