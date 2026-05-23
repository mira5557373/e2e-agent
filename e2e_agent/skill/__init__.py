"""Claude Code skill adapter — chat digest, exit codes, version checking, template."""

from e2e_agent.skill.digest import (
    CHAT_VISIBLE_TYPES,
    digest_events,
    format_choice_prompt,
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
    "format_choice_prompt",
    "format_confirmation_prompt",
    "format_for_chat",
    "format_skill_report",
    "is_chat_visible",
    "parse_version",
]
