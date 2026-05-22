"""Enums used across the agent — failure taxonomy, tool error kinds, selector strategies."""

from enum import StrEnum


class FailureKind(StrEnum):
    """16-class failure taxonomy per spec §4.4. `visual_regression` and
    `a11y_violation` are audit results, NOT failure classes — not present here."""

    SELECTOR_NOT_FOUND = "selector_not_found"
    SELECTOR_AMBIGUOUS = "selector_ambiguous"
    SELECTOR_OBSOLETE = "selector_obsolete"
    ROUTE_NOT_FOUND = "route_not_found"
    NETWORK_FAILURE = "network_failure"
    NETWORK_TIMEOUT = "network_timeout"
    AUTH_INVALID = "auth_invalid"
    PERMISSION_DENIED = "permission_denied"
    TIMING = "timing"
    TIMEOUT = "timeout"
    ASSERTION_MISMATCH = "assertion_mismatch"
    COMPILE_ERROR = "compile_error"
    BROWSER_CRASH = "browser_crash"
    INFINITE_LOOP = "infinite_loop"
    APP_ERROR = "app_error"
    UNKNOWN = "unknown"


class ErrorKind(StrEnum):
    """ToolResult.error_kind values per spec §6.1."""

    TIMEOUT = "TIMEOUT"
    NOT_FOUND = "NOT_FOUND"
    FORBIDDEN = "FORBIDDEN"
    TRANSIENT = "TRANSIENT"
    INVALID = "INVALID"
    UNKNOWN = "UNKNOWN"


class SelectorStrategy(StrEnum):
    """Per-project selector preference. Default = ROLE_TEXT_THEN_TESTID."""

    ROLE_TEXT_THEN_TESTID = "role_text_then_testid"
    TESTID_STRICT = "testid_strict"
    CSS_FALLBACK = "css_fallback"


class EntryKind(StrEnum):
    """KnowledgeStore entry kinds (spec section 4.5)."""

    ROUTES_INDEX = "routes_index"
    SELECTOR_MAP = "selector_map"
    LOGIN_RECIPES = "login_recipes"
    COVERAGE_MAP = "coverage_map"
    FLAKY_NOTES = "flaky_notes"
    CODE_SUMMARY = "code_summary"


class ToolGroup(StrEnum):
    """Tool group identifiers per spec section 6.3."""

    BROWSER = "browser"
    CDP = "cdp"
    SOURCE = "source"
    EXISTING_TESTS = "existing_tests"
    FS = "fs"
    PLAYWRIGHT_RUNNER = "playwright_runner"
    SELECTORS = "selectors"
    VISION = "vision"
    HUMAN = "human"
    VALIDATION = "validation"
    AUDIT = "audit"


class SubagentRole(StrEnum):
    """Subagent roles per spec section 5."""

    COORDINATOR = "coordinator"
    EXPLORER = "explorer"
    AUTHOR = "author"
    DEBUGGER = "debugger"
