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
        "CLI version does not match the expected version. Update with `pipx upgrade e2e-agent`."
    ),
    INTERNAL_ERROR: "Internal error. Check stderr output for details.",
}


def exit_message(code: int) -> str:
    """Map a CLI exit code to a human-readable message for skill chat."""
    return _MESSAGES.get(code, f"Unknown exit code: {code}")
