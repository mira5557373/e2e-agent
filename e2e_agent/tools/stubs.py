"""P1 tool stub definitions (spec section 6.3, 12).

Each stub is a ToolDef with a _not_implemented handler. Actual implementations
replace these in later milestones. register_p1_tools() bulk-registers all stubs
into a ToolRegistry.
"""

from __future__ import annotations

from typing import Any

from e2e_agent.enums import ToolGroup
from e2e_agent.tools.permissions import DEFAULT_TIMEOUTS
from e2e_agent.tools.registry import ToolDef, ToolRegistry


def _make_not_implemented(qualified_name: str) -> Any:
    def handler(ctx: Any, **kwargs: Any) -> None:
        raise NotImplementedError(f"{qualified_name} not yet implemented")

    return handler


def _stub(
    name: str,
    group: ToolGroup,
    *,
    read_only: bool = False,
    timeout_s: float | None = None,
) -> ToolDef:
    return ToolDef(
        name=name,
        group=group,
        handler=_make_not_implemented(f"{group}.{name}"),
        timeout_s=timeout_s if timeout_s is not None else DEFAULT_TIMEOUTS.get(group, 5.0),
        description=f"{group}.{name} (stub)",
        read_only=read_only,
        version=1,
    )


P1_TOOL_STUBS: list[ToolDef] = [
    # browser.* (spec section 6.3)
    _stub("navigate", ToolGroup.BROWSER),
    _stub("click", ToolGroup.BROWSER),
    _stub("fill", ToolGroup.BROWSER),
    _stub("press_key", ToolGroup.BROWSER),
    _stub("select_option", ToolGroup.BROWSER),
    _stub("snapshot", ToolGroup.BROWSER, read_only=True),
    _stub("screenshot", ToolGroup.BROWSER, read_only=True),
    _stub("wait", ToolGroup.BROWSER, read_only=True),
    _stub("evaluate", ToolGroup.BROWSER),
    # cdp.* P1 subset (spec section 12: console + network + exceptions)
    _stub("console", ToolGroup.CDP, read_only=True),
    _stub("network", ToolGroup.CDP, read_only=True),
    _stub("exceptions", ToolGroup.CDP, read_only=True),
    # source.*
    _stub("routes", ToolGroup.SOURCE, read_only=True),
    _stub("components", ToolGroup.SOURCE, read_only=True),
    _stub("endpoints", ToolGroup.SOURCE, read_only=True),
    _stub("schemas", ToolGroup.SOURCE, read_only=True),
    _stub("read", ToolGroup.SOURCE, read_only=True),
    _stub("grep", ToolGroup.SOURCE, read_only=True),
    # existing_tests.*
    _stub("list", ToolGroup.EXISTING_TESTS, read_only=True),
    _stub("read", ToolGroup.EXISTING_TESTS, read_only=True),
    _stub("coverage", ToolGroup.EXISTING_TESTS, read_only=True),
    _stub("conventions", ToolGroup.EXISTING_TESTS, read_only=True),
    # fs.*
    _stub("write_spec", ToolGroup.FS),
    _stub("patch", ToolGroup.FS),
    _stub("diff", ToolGroup.FS, read_only=True),
    _stub("read", ToolGroup.FS, read_only=True),
    # playwright_runner.*
    _stub("run", ToolGroup.PLAYWRIGHT_RUNNER, timeout_s=60.0),
    _stub("parse_result", ToolGroup.PLAYWRIGHT_RUNNER, read_only=True),
    _stub("update_snapshots", ToolGroup.PLAYWRIGHT_RUNNER),
    # selectors.*
    _stub("resolve", ToolGroup.SELECTORS, read_only=True),
    _stub("prefer_role", ToolGroup.SELECTORS),
    _stub("prefer_testid", ToolGroup.SELECTORS),
    _stub("score", ToolGroup.SELECTORS, read_only=True),
    # validation.*
    _stub("typecheck", ToolGroup.VALIDATION),
    _stub("lint", ToolGroup.VALIDATION),
    # human.* (spec section 6.3: confirm + choose, blocking with timeout + default)
    _stub("confirm", ToolGroup.HUMAN, timeout_s=300.0),
    _stub("choose", ToolGroup.HUMAN, timeout_s=300.0),
]


def register_p1_tools(
    registry: ToolRegistry,
    *,
    skip_groups: set[ToolGroup] | None = None,
) -> None:
    """Register P1 tool stubs into a ToolRegistry.

    Tools whose group is in skip_groups are skipped, allowing callers
    to register real implementations for those groups separately.
    """
    for stub in P1_TOOL_STUBS:
        if skip_groups and stub.group in skip_groups:
            continue
        registry.register(stub)


AUDIT_TOOL_STUBS: list[ToolDef] = [
    _stub("a11y_axe", ToolGroup.AUDIT, read_only=True),
    _stub("visual_baseline", ToolGroup.AUDIT, read_only=True),
    _stub("lighthouse", ToolGroup.AUDIT, read_only=True),
]


def register_audit_tools(registry: ToolRegistry) -> None:
    """Register P2 audit tool stubs into a ToolRegistry."""
    for stub in AUDIT_TOOL_STUBS:
        registry.register(stub)
