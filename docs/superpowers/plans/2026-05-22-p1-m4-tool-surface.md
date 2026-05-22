# P1.M4 Tool Surface Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement the tool surface infrastructure — tool registration, role-based permissions, execution context, timeout-wrapped call dispatch, and P1 tool stubs — so that subagents can discover and invoke tools through a type-safe, policy-enforced API (spec §6).

**Architecture:** The tool surface is a Python package at `e2e_agent/tools/`. It defines a `ToolRegistry` that holds `ToolDef` metadata for each tool, a `ToolContext` that carries per-call execution state (policies, event bus, store), a `call_tool` async wrapper that enforces timeouts and wraps all returns in `ToolResult`, and a permission layer that encodes the spec §6.3 subagent × tool matrix. P1 registers 36 tool stubs (all tools listed in §12 Phase 1 scope); actual implementations come in later milestones. The `tools_for_role(role)` function intersects the permission matrix with the registry to produce the exact tool list for each subagent's MCP server (§6.4). Vision and audit groups are absent in P1 — the registry has no entries for them, so `tools_for_role` never returns them.

**Tech Stack:** Python 3.11+, asyncio (stdlib), time (stdlib), existing e2e_agent types/enums/policies/events/knowledge.

---

## File Structure

```
e2e_agent/
  enums.py                    -- MODIFY: add ToolGroup, SubagentRole enums
  tools/
    __init__.py               -- CREATE: package exports
    registry.py               -- CREATE: ToolDef, ToolRegistry, tool_def decorator, call_tool
    context.py                -- CREATE: ToolContext dataclass
    permissions.py            -- CREATE: ROLE_TOOL_MATRIX, P1_ACTIVE_GROUPS,
                                         DEFAULT_TIMEOUTS, is_tool_allowed, tools_for_role
    stubs.py                  -- CREATE: P1 tool stub definitions + register_p1_tools

tests/
  conftest.py                 -- MODIFY: add tool_registry, tool_context fixtures
  test_tool_enums.py          -- CREATE: ToolGroup, SubagentRole tests
  test_tool_registry.py       -- CREATE: ToolDef, ToolRegistry, decorator, call_tool tests
  test_tool_context.py        -- CREATE: ToolContext tests
  test_tool_permissions.py    -- CREATE: matrix, is_tool_allowed, tools_for_role tests
  test_tool_stubs.py          -- CREATE: P1 stub registration tests
  test_tool_integration.py    -- CREATE: end-to-end integration tests
```

---

### Task 1: ToolGroup + SubagentRole enums

**Files:**
- Modify: `e2e_agent/enums.py`
- Create: `tests/test_tool_enums.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_tool_enums.py`:

```python
"""Tests for ToolGroup and SubagentRole enums."""

from enum import StrEnum

from e2e_agent.enums import SubagentRole, ToolGroup


def test_tool_group_is_str_enum():
    assert issubclass(ToolGroup, StrEnum)


def test_tool_group_has_all_11_groups():
    expected = {
        "browser", "cdp", "source", "existing_tests", "fs",
        "playwright_runner", "selectors", "vision", "human",
        "validation", "audit",
    }
    assert {g.value for g in ToolGroup} == expected


def test_tool_group_string_value():
    assert ToolGroup.BROWSER == "browser"
    assert ToolGroup.PLAYWRIGHT_RUNNER == "playwright_runner"
    assert ToolGroup.EXISTING_TESTS == "existing_tests"


def test_subagent_role_is_str_enum():
    assert issubclass(SubagentRole, StrEnum)


def test_subagent_role_has_all_4_roles():
    expected = {"coordinator", "explorer", "author", "debugger"}
    assert {r.value for r in SubagentRole} == expected


def test_subagent_role_string_value():
    assert SubagentRole.COORDINATOR == "coordinator"
    assert SubagentRole.DEBUGGER == "debugger"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_tool_enums.py -v`
Expected: FAIL with `ImportError` (ToolGroup and SubagentRole don't exist yet)

- [ ] **Step 3: Implement the enums**

Add to the end of `e2e_agent/enums.py`:

```python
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_tool_enums.py -v`
Expected: all 6 tests PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/enums.py tests/test_tool_enums.py
git commit -m "feat: add ToolGroup and SubagentRole enums"
```

---

### Task 2: ToolDef dataclass + tools package scaffold

**Files:**
- Create: `e2e_agent/tools/__init__.py`
- Create: `e2e_agent/tools/registry.py`
- Create: `tests/test_tool_registry.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_tool_registry.py`:

```python
"""Tests for ToolDef, ToolRegistry, tool_def decorator, and call_tool."""

from e2e_agent.enums import ToolGroup
from e2e_agent.tools.registry import ToolDef


def _noop(ctx, **kwargs):
    return "ok"


def test_tool_def_construction():
    td = ToolDef(name="navigate", group=ToolGroup.BROWSER, handler=_noop)
    assert td.name == "navigate"
    assert td.group == ToolGroup.BROWSER
    assert td.handler is _noop
    assert td.version == 1
    assert td.timeout_s == 5.0
    assert td.description == ""
    assert td.read_only is False


def test_tool_def_qualified_name():
    td = ToolDef(name="navigate", group=ToolGroup.BROWSER, handler=_noop)
    assert td.qualified_name == "browser.navigate"


def test_tool_def_qualified_name_compound_group():
    td = ToolDef(name="run", group=ToolGroup.PLAYWRIGHT_RUNNER, handler=_noop)
    assert td.qualified_name == "playwright_runner.run"


def test_tool_def_custom_fields():
    td = ToolDef(
        name="snapshot",
        group=ToolGroup.BROWSER,
        handler=_noop,
        version=2,
        timeout_s=30.0,
        description="Condensed a11y tree + form schema",
        read_only=True,
    )
    assert td.version == 2
    assert td.timeout_s == 30.0
    assert td.description == "Condensed a11y tree + form schema"
    assert td.read_only is True
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_tool_registry.py -v`
Expected: FAIL with `ModuleNotFoundError` (tools package doesn't exist yet)

- [ ] **Step 3: Implement ToolDef and package scaffold**

Create `e2e_agent/tools/__init__.py`:

```python
"""Tool surface: registry, context, permissions, and P1 stubs (spec section 6)."""
```

Create `e2e_agent/tools/registry.py`:

```python
"""ToolDef, ToolRegistry, tool_def decorator, and call_tool (spec section 6.1, 6.4)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from e2e_agent.enums import ToolGroup


@dataclass
class ToolDef:
    """Metadata for a single registered tool."""

    name: str
    group: ToolGroup
    handler: Callable[..., Any]
    version: int = 1
    timeout_s: float = 5.0
    description: str = ""
    read_only: bool = False

    @property
    def qualified_name(self) -> str:
        return f"{self.group}.{self.name}"
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_tool_registry.py -v`
Expected: all 4 tests PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/tools/__init__.py e2e_agent/tools/registry.py tests/test_tool_registry.py
git commit -m "feat: add ToolDef dataclass and tools package scaffold"
```

---

### Task 3: ToolRegistry — register + lookup

**Files:**
- Modify: `e2e_agent/tools/registry.py`
- Modify: `tests/test_tool_registry.py`

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_tool_registry.py`:

```python
import pytest

from e2e_agent.tools.registry import ToolDef, ToolRegistry


def test_registry_register_and_get():
    reg = ToolRegistry()
    td = ToolDef(name="navigate", group=ToolGroup.BROWSER, handler=_noop)
    reg.register(td)
    assert reg.get("browser.navigate") is td


def test_registry_get_raises_on_unknown():
    reg = ToolRegistry()
    with pytest.raises(KeyError, match="browser.navigate"):
        reg.get("browser.navigate")


def test_registry_duplicate_raises():
    reg = ToolRegistry()
    td = ToolDef(name="navigate", group=ToolGroup.BROWSER, handler=_noop)
    reg.register(td)
    with pytest.raises(ValueError, match="already registered"):
        reg.register(td)


def test_registry_list_group():
    reg = ToolRegistry()
    t1 = ToolDef(name="navigate", group=ToolGroup.BROWSER, handler=_noop)
    t2 = ToolDef(name="click", group=ToolGroup.BROWSER, handler=_noop)
    t3 = ToolDef(name="console", group=ToolGroup.CDP, handler=_noop)
    reg.register(t1)
    reg.register(t2)
    reg.register(t3)
    browser_tools = reg.list_group(ToolGroup.BROWSER)
    assert len(browser_tools) == 2
    assert {t.name for t in browser_tools} == {"navigate", "click"}


def test_registry_list_group_empty():
    reg = ToolRegistry()
    assert reg.list_group(ToolGroup.VISION) == []


def test_registry_list_all():
    reg = ToolRegistry()
    t1 = ToolDef(name="navigate", group=ToolGroup.BROWSER, handler=_noop)
    t2 = ToolDef(name="console", group=ToolGroup.CDP, handler=_noop)
    reg.register(t1)
    reg.register(t2)
    assert len(reg.list_all()) == 2


def test_registry_same_name_different_groups():
    reg = ToolRegistry()
    t1 = ToolDef(name="read", group=ToolGroup.SOURCE, handler=_noop)
    t2 = ToolDef(name="read", group=ToolGroup.FS, handler=_noop)
    reg.register(t1)
    reg.register(t2)
    assert reg.get("source.read") is t1
    assert reg.get("fs.read") is t2
    assert len(reg.list_all()) == 2
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_tool_registry.py -v -k "registry"`
Expected: FAIL with `ImportError` (ToolRegistry doesn't exist yet)

- [ ] **Step 3: Implement ToolRegistry**

Add to `e2e_agent/tools/registry.py` after the `ToolDef` class:

```python
class ToolRegistry:
    """Central registry of tool definitions (spec section 6.4)."""

    def __init__(self) -> None:
        self._tools: dict[str, ToolDef] = {}

    def register(self, tool_def: ToolDef) -> None:
        qn = tool_def.qualified_name
        if qn in self._tools:
            raise ValueError(f"tool already registered: {qn}")
        self._tools[qn] = tool_def

    def get(self, qualified_name: str) -> ToolDef:
        try:
            return self._tools[qualified_name]
        except KeyError:
            raise KeyError(f"tool not found: {qualified_name}") from None

    def list_group(self, group: ToolGroup) -> list[ToolDef]:
        return [t for t in self._tools.values() if t.group == group]

    def list_all(self) -> list[ToolDef]:
        return list(self._tools.values())
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_tool_registry.py -v`
Expected: all 11 tests PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/tools/registry.py tests/test_tool_registry.py
git commit -m "feat: add ToolRegistry with register and lookup"
```

---

### Task 4: tool_def decorator

**Files:**
- Modify: `e2e_agent/tools/registry.py`
- Modify: `tests/test_tool_registry.py`

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_tool_registry.py`:

```python
from e2e_agent.tools.registry import tool_def


def test_tool_def_decorator_attaches_metadata():
    @tool_def(name="navigate", group=ToolGroup.BROWSER, timeout_s=30.0)
    def navigate(ctx, url: str):
        return url

    assert hasattr(navigate, "_tool_def")
    td = navigate._tool_def
    assert td.name == "navigate"
    assert td.group == ToolGroup.BROWSER
    assert td.timeout_s == 30.0
    assert td.handler is navigate


def test_tool_def_decorator_preserves_callable():
    @tool_def(name="read", group=ToolGroup.FS, read_only=True)
    def read_file(ctx, path: str):
        return f"contents of {path}"

    assert read_file(None, path="/tmp/x") == "contents of /tmp/x"


def test_tool_def_decorator_all_params():
    @tool_def(
        name="snapshot",
        group=ToolGroup.BROWSER,
        version=2,
        timeout_s=30.0,
        description="Condensed a11y tree",
        read_only=True,
    )
    def snapshot(ctx):
        return {}

    td = snapshot._tool_def
    assert td.version == 2
    assert td.description == "Condensed a11y tree"
    assert td.read_only is True
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_tool_registry.py -v -k "decorator"`
Expected: FAIL with `ImportError` (tool_def doesn't exist yet)

- [ ] **Step 3: Implement tool_def decorator**

Add to `e2e_agent/tools/registry.py` after the `ToolRegistry` class:

```python
def tool_def(
    name: str,
    group: ToolGroup,
    *,
    version: int = 1,
    timeout_s: float = 5.0,
    description: str = "",
    read_only: bool = False,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Decorator that attaches ToolDef metadata to a function."""

    def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        fn._tool_def = ToolDef(  # type: ignore[attr-defined]
            name=name,
            group=group,
            handler=fn,
            version=version,
            timeout_s=timeout_s,
            description=description,
            read_only=read_only,
        )
        return fn

    return decorator
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_tool_registry.py -v`
Expected: all 13 tests PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/tools/registry.py tests/test_tool_registry.py
git commit -m "feat: add tool_def decorator for metadata attachment"
```

---

### Task 5: ToolContext dataclass + conftest fixtures

**Files:**
- Create: `e2e_agent/tools/context.py`
- Create: `tests/test_tool_context.py`
- Modify: `tests/conftest.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_tool_context.py`:

```python
"""Tests for ToolContext."""

from pathlib import Path

from e2e_agent.events import EventBus
from e2e_agent.knowledge.store import KnowledgeStore
from e2e_agent.policies import NetworkPolicy, PathPolicy, Redactor, RedactionPolicy
from e2e_agent.tools.context import ToolContext


def test_tool_context_construction(tmp_path: Path):
    pp = PathPolicy(
        project_root=tmp_path,
        test_dirs=[tmp_path / "tests"],
        patchable_paths=[tmp_path / "tests"],
        readable_paths=[tmp_path],
    )
    np = NetworkPolicy(base_url="http://localhost:3000", allow_domains=["localhost"], deny_domains=[])
    bus = EventBus(job_id="j1", redactor=Redactor(RedactionPolicy()))
    ctx = ToolContext(
        project_root=tmp_path,
        path_policy=pp,
        network_policy=np,
        bus=bus,
        correlation_id="corr-001",
    )
    assert ctx.project_root == tmp_path
    assert ctx.path_policy is pp
    assert ctx.network_policy is np
    assert ctx.bus is bus
    assert ctx.store is None
    assert ctx.config is None
    assert ctx.correlation_id == "corr-001"


def test_tool_context_with_store(tmp_path: Path, knowledge_store: KnowledgeStore):
    pp = PathPolicy(
        project_root=tmp_path,
        test_dirs=[tmp_path / "tests"],
        patchable_paths=[tmp_path / "tests"],
        readable_paths=[tmp_path],
    )
    np = NetworkPolicy(base_url="http://localhost:3000", allow_domains=["localhost"], deny_domains=[])
    bus = EventBus(job_id="j1")
    ctx = ToolContext(
        project_root=tmp_path,
        path_policy=pp,
        network_policy=np,
        bus=bus,
        store=knowledge_store,
        correlation_id="corr-002",
    )
    assert ctx.store is knowledge_store


def test_tool_context_defaults(tmp_path: Path):
    pp = PathPolicy(
        project_root=tmp_path,
        test_dirs=[],
        patchable_paths=[],
        readable_paths=[tmp_path],
    )
    np = NetworkPolicy(base_url="http://localhost:3000", allow_domains=[], deny_domains=[])
    bus = EventBus(job_id="j1")
    ctx = ToolContext(project_root=tmp_path, path_policy=pp, network_policy=np, bus=bus)
    assert ctx.store is None
    assert ctx.config is None
    assert ctx.correlation_id == ""
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_tool_context.py -v`
Expected: FAIL with `ModuleNotFoundError` (context.py doesn't exist yet)

- [ ] **Step 3: Implement ToolContext**

Create `e2e_agent/tools/context.py`:

```python
"""ToolContext: per-call execution state passed to every tool (spec section 6.2)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from e2e_agent.events import EventBus
from e2e_agent.knowledge.store import KnowledgeStore
from e2e_agent.policies import NetworkPolicy, PathPolicy


@dataclass
class ToolContext:
    """Execution context passed to every tool call.

    The config field carries the ProjectConfig (or None before the Coordinator wires it).
    Typed as Any to avoid coupling this module to the pydantic config layer; tool
    implementations import ProjectConfig themselves when they need specific fields.
    """

    project_root: Path
    path_policy: PathPolicy
    network_policy: NetworkPolicy
    bus: EventBus
    store: KnowledgeStore | None = None
    config: Any = None
    correlation_id: str = ""
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_tool_context.py -v`
Expected: all 3 tests PASS

- [ ] **Step 5: Add conftest fixtures**

Add to `tests/conftest.py` at the end of the file:

```python
from e2e_agent.tools.context import ToolContext
from e2e_agent.tools.registry import ToolRegistry


@pytest.fixture
def tool_registry() -> ToolRegistry:
    return ToolRegistry()


@pytest.fixture
def tool_context(
    tmp_project: Path,
    path_policy: PathPolicy,
    network_policy: NetworkPolicy,
    bus: EventBus,
    knowledge_store: KnowledgeStore,
) -> ToolContext:
    return ToolContext(
        project_root=tmp_project,
        path_policy=path_policy,
        network_policy=network_policy,
        bus=bus,
        store=knowledge_store,
        correlation_id="test-corr-001",
    )
```

- [ ] **Step 6: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/tools/context.py tests/test_tool_context.py tests/conftest.py
git commit -m "feat: add ToolContext dataclass and conftest fixtures"
```

---

### Task 6: call_tool async wrapper — timeout + ToolResult + timing

**Files:**
- Modify: `e2e_agent/tools/registry.py`
- Modify: `tests/test_tool_registry.py`

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_tool_registry.py`:

```python
import asyncio

from e2e_agent.enums import ErrorKind
from e2e_agent.tools.context import ToolContext
from e2e_agent.tools.registry import call_tool


class _FakeCtx:
    correlation_id = "corr-test-123"


async def test_call_tool_wraps_raw_return():
    td = ToolDef(name="greet", group=ToolGroup.SOURCE, handler=lambda ctx, **kw: "hello")
    result = await call_tool(td, _FakeCtx())
    assert result.ok is True
    assert result.value == "hello"
    assert result.correlation_id == "corr-test-123"
    assert result.tool_version == 1


async def test_call_tool_passes_through_tool_result():
    from e2e_agent.types import ToolResult

    def handler(ctx, **kw):
        return ToolResult(ok=True, value=42, warnings=["check this"])

    td = ToolDef(name="calc", group=ToolGroup.SOURCE, handler=handler)
    result = await call_tool(td, _FakeCtx())
    assert result.ok is True
    assert result.value == 42
    assert result.warnings == ["check this"]
    assert result.correlation_id == "corr-test-123"


async def test_call_tool_measures_duration():
    async def slow(ctx, **kw):
        await asyncio.sleep(0.05)
        return "done"

    td = ToolDef(name="slow", group=ToolGroup.SOURCE, handler=slow, timeout_s=5.0)
    result = await call_tool(td, _FakeCtx())
    assert result.ok is True
    assert result.duration_ms >= 40


async def test_call_tool_timeout():
    async def hang(ctx, **kw):
        await asyncio.sleep(10)

    td = ToolDef(name="hang", group=ToolGroup.BROWSER, handler=hang, timeout_s=0.05)
    result = await call_tool(td, _FakeCtx())
    assert result.ok is False
    assert result.error_kind == ErrorKind.TIMEOUT
    assert "timed out" in result.error
    assert result.duration_ms >= 40


async def test_call_tool_exception():
    def boom(ctx, **kw):
        raise RuntimeError("kaboom")

    td = ToolDef(name="boom", group=ToolGroup.FS, handler=boom)
    result = await call_tool(td, _FakeCtx())
    assert result.ok is False
    assert result.error_kind == ErrorKind.UNKNOWN
    assert "kaboom" in result.error


async def test_call_tool_async_handler():
    async def async_read(ctx, **kw):
        return "async_data"

    td = ToolDef(name="read", group=ToolGroup.SOURCE, handler=async_read)
    result = await call_tool(td, _FakeCtx())
    assert result.ok is True
    assert result.value == "async_data"


async def test_call_tool_policy_violation_returns_forbidden():
    from e2e_agent.exceptions import PathPolicyViolation

    def restricted(ctx, **kw):
        raise PathPolicyViolation("path /etc/passwd escapes project root")

    td = ToolDef(name="read", group=ToolGroup.FS, handler=restricted)
    result = await call_tool(td, _FakeCtx())
    assert result.ok is False
    assert result.error_kind == ErrorKind.FORBIDDEN
    assert "escapes project root" in result.error
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_tool_registry.py -v -k "call_tool"`
Expected: FAIL with `ImportError` (call_tool doesn't exist yet)

- [ ] **Step 3: Implement call_tool**

Add the following imports to the top of `e2e_agent/tools/registry.py`:

```python
import asyncio
import time

from e2e_agent.enums import ErrorKind, ToolGroup
from e2e_agent.exceptions import PathPolicyViolation
from e2e_agent.types import ToolResult
```

(Update the existing `from e2e_agent.enums import ToolGroup` line to also import `ErrorKind`.)

Add to `e2e_agent/tools/registry.py` after the `tool_def` function:

```python
async def call_tool(
    tool_def: ToolDef,
    ctx: Any,
    **kwargs: Any,
) -> ToolResult:
    """Invoke a tool with timeout enforcement and ToolResult wrapping (spec section 6.1)."""
    start = time.monotonic()
    cid = getattr(ctx, "correlation_id", "")
    try:
        raw = await asyncio.wait_for(
            _invoke(tool_def.handler, ctx, **kwargs),
            timeout=tool_def.timeout_s,
        )
        elapsed = int((time.monotonic() - start) * 1000)
        if isinstance(raw, ToolResult):
            raw.duration_ms = elapsed
            raw.correlation_id = cid
            raw.tool_version = tool_def.version
            return raw
        return ToolResult(
            ok=True,
            value=raw,
            duration_ms=elapsed,
            correlation_id=cid,
            tool_version=tool_def.version,
        )
    except asyncio.TimeoutError:
        return ToolResult(
            ok=False,
            error=f"{tool_def.qualified_name} timed out after {tool_def.timeout_s}s",
            error_kind=ErrorKind.TIMEOUT,
            duration_ms=int((time.monotonic() - start) * 1000),
            correlation_id=cid,
            tool_version=tool_def.version,
        )
    except PathPolicyViolation as exc:
        return ToolResult(
            ok=False,
            error=str(exc),
            error_kind=ErrorKind.FORBIDDEN,
            duration_ms=int((time.monotonic() - start) * 1000),
            correlation_id=cid,
            tool_version=tool_def.version,
        )
    except Exception as exc:
        return ToolResult(
            ok=False,
            error=str(exc),
            error_kind=ErrorKind.UNKNOWN,
            duration_ms=int((time.monotonic() - start) * 1000),
            correlation_id=cid,
            tool_version=tool_def.version,
        )


async def _invoke(handler: Callable[..., Any], ctx: Any, **kwargs: Any) -> Any:
    if asyncio.iscoroutinefunction(handler):
        return await handler(ctx, **kwargs)
    return handler(ctx, **kwargs)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_tool_registry.py -v`
Expected: all 21 tests PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/tools/registry.py tests/test_tool_registry.py
git commit -m "feat: add call_tool with timeout enforcement and ToolResult wrapping"
```

---

### Task 7: Role x tool permission matrix + is_tool_allowed

**Files:**
- Create: `e2e_agent/tools/permissions.py`
- Create: `tests/test_tool_permissions.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_tool_permissions.py`:

```python
"""Tests for role-tool permission matrix and filtering."""

from e2e_agent.enums import SubagentRole, ToolGroup
from e2e_agent.tools.permissions import (
    DEFAULT_TIMEOUTS,
    P1_ACTIVE_GROUPS,
    ROLE_TOOL_MATRIX,
    is_tool_allowed,
)
from e2e_agent.tools.registry import ToolDef


def _noop(ctx, **kw):
    return None


def _td(name: str, group: ToolGroup) -> ToolDef:
    return ToolDef(name=name, group=group, handler=_noop)


# --- Matrix structure ---


def test_matrix_has_all_four_roles():
    assert set(ROLE_TOOL_MATRIX.keys()) == {
        SubagentRole.COORDINATOR,
        SubagentRole.EXPLORER,
        SubagentRole.AUTHOR,
        SubagentRole.DEBUGGER,
    }


def test_p1_active_groups_excludes_vision_and_audit():
    assert ToolGroup.VISION not in P1_ACTIVE_GROUPS
    assert ToolGroup.AUDIT not in P1_ACTIVE_GROUPS


def test_p1_active_groups_includes_9_groups():
    expected = {
        ToolGroup.BROWSER, ToolGroup.CDP, ToolGroup.SOURCE,
        ToolGroup.EXISTING_TESTS, ToolGroup.FS, ToolGroup.PLAYWRIGHT_RUNNER,
        ToolGroup.SELECTORS, ToolGroup.VALIDATION, ToolGroup.HUMAN,
    }
    assert P1_ACTIVE_GROUPS == expected


def test_default_timeouts_has_all_groups():
    assert set(DEFAULT_TIMEOUTS.keys()) == set(ToolGroup)


def test_default_timeout_values():
    assert DEFAULT_TIMEOUTS[ToolGroup.FS] == 5.0
    assert DEFAULT_TIMEOUTS[ToolGroup.SOURCE] == 5.0
    assert DEFAULT_TIMEOUTS[ToolGroup.BROWSER] == 30.0
    assert DEFAULT_TIMEOUTS[ToolGroup.PLAYWRIGHT_RUNNER] == 60.0


# --- Explorer permissions ---


def test_explorer_has_all_browser_tools():
    assert is_tool_allowed(SubagentRole.EXPLORER, _td("navigate", ToolGroup.BROWSER)) is True
    assert is_tool_allowed(SubagentRole.EXPLORER, _td("click", ToolGroup.BROWSER)) is True
    assert is_tool_allowed(SubagentRole.EXPLORER, _td("snapshot", ToolGroup.BROWSER)) is True


def test_explorer_has_cdp():
    assert is_tool_allowed(SubagentRole.EXPLORER, _td("console", ToolGroup.CDP)) is True
    assert is_tool_allowed(SubagentRole.EXPLORER, _td("network", ToolGroup.CDP)) is True


def test_explorer_has_source():
    assert is_tool_allowed(SubagentRole.EXPLORER, _td("routes", ToolGroup.SOURCE)) is True
    assert is_tool_allowed(SubagentRole.EXPLORER, _td("read", ToolGroup.SOURCE)) is True


def test_explorer_has_existing_tests():
    assert is_tool_allowed(SubagentRole.EXPLORER, _td("list", ToolGroup.EXISTING_TESTS)) is True


def test_explorer_has_selectors():
    assert is_tool_allowed(SubagentRole.EXPLORER, _td("resolve", ToolGroup.SELECTORS)) is True


def test_explorer_denied_fs():
    assert is_tool_allowed(SubagentRole.EXPLORER, _td("write_spec", ToolGroup.FS)) is False


def test_explorer_denied_playwright_runner():
    assert is_tool_allowed(SubagentRole.EXPLORER, _td("run", ToolGroup.PLAYWRIGHT_RUNNER)) is False


# --- Author permissions ---


def test_author_has_source_read_grep_only():
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("read", ToolGroup.SOURCE)) is True
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("grep", ToolGroup.SOURCE)) is True
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("routes", ToolGroup.SOURCE)) is False
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("components", ToolGroup.SOURCE)) is False


def test_author_has_existing_tests_read_conventions():
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("read", ToolGroup.EXISTING_TESTS)) is True
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("conventions", ToolGroup.EXISTING_TESTS)) is True
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("list", ToolGroup.EXISTING_TESTS)) is False


def test_author_has_fs_write_spec_diff_read():
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("write_spec", ToolGroup.FS)) is True
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("diff", ToolGroup.FS)) is True
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("read", ToolGroup.FS)) is True
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("patch", ToolGroup.FS)) is False


def test_author_has_all_selectors():
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("resolve", ToolGroup.SELECTORS)) is True
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("prefer_role", ToolGroup.SELECTORS)) is True


def test_author_has_validation():
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("typecheck", ToolGroup.VALIDATION)) is True
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("lint", ToolGroup.VALIDATION)) is True


def test_author_denied_browser():
    assert is_tool_allowed(SubagentRole.AUTHOR, _td("navigate", ToolGroup.BROWSER)) is False


# --- Debugger permissions ---


def test_debugger_has_browser_read_only():
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("snapshot", ToolGroup.BROWSER)) is True
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("screenshot", ToolGroup.BROWSER)) is True
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("wait", ToolGroup.BROWSER)) is True
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("navigate", ToolGroup.BROWSER)) is False
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("click", ToolGroup.BROWSER)) is False


def test_debugger_has_cdp():
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("console", ToolGroup.CDP)) is True


def test_debugger_has_fs_read_patch():
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("read", ToolGroup.FS)) is True
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("patch", ToolGroup.FS)) is True
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("write_spec", ToolGroup.FS)) is False


def test_debugger_has_playwright_runner():
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("run", ToolGroup.PLAYWRIGHT_RUNNER)) is True


def test_debugger_has_selectors_resolve_only():
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("resolve", ToolGroup.SELECTORS)) is True
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("prefer_role", ToolGroup.SELECTORS)) is False


def test_debugger_has_audit():
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("a11y_axe", ToolGroup.AUDIT)) is True
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("visual_baseline", ToolGroup.AUDIT)) is True
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("lighthouse", ToolGroup.AUDIT)) is True


def test_debugger_denied_validation():
    assert is_tool_allowed(SubagentRole.DEBUGGER, _td("typecheck", ToolGroup.VALIDATION)) is False


# --- Coordinator permissions ---


def test_coordinator_has_human_confirm():
    assert is_tool_allowed(SubagentRole.COORDINATOR, _td("confirm", ToolGroup.HUMAN)) is True


def test_coordinator_denied_browser():
    assert is_tool_allowed(SubagentRole.COORDINATOR, _td("navigate", ToolGroup.BROWSER)) is False
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_tool_permissions.py -v`
Expected: FAIL with `ModuleNotFoundError` (permissions.py doesn't exist yet)

- [ ] **Step 3: Implement permissions**

Create `e2e_agent/tools/permissions.py`:

```python
"""Role-tool permission matrix and filtering (spec section 6.3, 6.4)."""

from __future__ import annotations

from e2e_agent.enums import SubagentRole, ToolGroup
from e2e_agent.tools.registry import ToolDef, ToolRegistry

# Full spec matrix. vision.* and audit.* appear here for Debugger but are excluded
# from P1 by P1_ACTIVE_GROUPS — the registry has no entries for them in P1, so
# tools_for_role never returns them (spec section 12: "tool modules are absent in P1").
# Coordinator accesses vision/source via internal Python calls (classifier/indexer),
# NOT via the MCP tool surface, so they are absent from the Coordinator's row.
#
# None means all tools in the group are allowed.
# A set means only the named tools are allowed.
# Group absent from the dict means no access.
ROLE_TOOL_MATRIX: dict[SubagentRole, dict[ToolGroup, set[str] | None]] = {
    SubagentRole.COORDINATOR: {
        ToolGroup.HUMAN: None,
    },
    SubagentRole.EXPLORER: {
        ToolGroup.BROWSER: None,
        ToolGroup.CDP: None,
        ToolGroup.SOURCE: None,
        ToolGroup.EXISTING_TESTS: None,
        ToolGroup.SELECTORS: None,
    },
    SubagentRole.AUTHOR: {
        ToolGroup.SOURCE: {"read", "grep"},
        ToolGroup.EXISTING_TESTS: {"read", "conventions"},
        ToolGroup.FS: {"write_spec", "diff", "read"},
        ToolGroup.SELECTORS: None,
        ToolGroup.VALIDATION: None,
    },
    SubagentRole.DEBUGGER: {
        ToolGroup.BROWSER: {"snapshot", "screenshot", "wait"},
        ToolGroup.CDP: None,
        ToolGroup.FS: {"read", "patch"},
        ToolGroup.PLAYWRIGHT_RUNNER: None,
        ToolGroup.SELECTORS: {"resolve"},
        ToolGroup.AUDIT: {"a11y_axe", "visual_baseline", "lighthouse"},
    },
}

P1_ACTIVE_GROUPS: frozenset[ToolGroup] = frozenset(
    {
        ToolGroup.BROWSER,
        ToolGroup.CDP,
        ToolGroup.SOURCE,
        ToolGroup.EXISTING_TESTS,
        ToolGroup.FS,
        ToolGroup.PLAYWRIGHT_RUNNER,
        ToolGroup.SELECTORS,
        ToolGroup.VALIDATION,
        ToolGroup.HUMAN,
    }
)

DEFAULT_TIMEOUTS: dict[ToolGroup, float] = {
    ToolGroup.BROWSER: 30.0,
    ToolGroup.CDP: 30.0,
    ToolGroup.SOURCE: 5.0,
    ToolGroup.EXISTING_TESTS: 5.0,
    ToolGroup.FS: 5.0,
    ToolGroup.PLAYWRIGHT_RUNNER: 60.0,
    ToolGroup.SELECTORS: 5.0,
    ToolGroup.VISION: 30.0,
    ToolGroup.HUMAN: 300.0,
    ToolGroup.VALIDATION: 60.0,
    ToolGroup.AUDIT: 120.0,
}


def is_tool_allowed(role: SubagentRole, tool: ToolDef) -> bool:
    """Check whether a specific tool is permitted for a subagent role."""
    role_perms = ROLE_TOOL_MATRIX.get(role, {})
    if tool.group not in role_perms:
        return False
    allowed = role_perms[tool.group]
    if allowed is None:
        return True
    return tool.name in allowed
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_tool_permissions.py -v`
Expected: all 25 tests PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/tools/permissions.py tests/test_tool_permissions.py
git commit -m "feat: add role-tool permission matrix and is_tool_allowed"
```

---

### Task 8: tools_for_role function

**Files:**
- Modify: `e2e_agent/tools/permissions.py`
- Modify: `tests/test_tool_permissions.py`

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_tool_permissions.py`:

```python
from e2e_agent.tools.permissions import tools_for_role
from e2e_agent.tools.registry import ToolRegistry


def _populated_registry() -> ToolRegistry:
    """Registry with one tool per group for filtering tests."""
    reg = ToolRegistry()
    for name, group in [
        ("navigate", ToolGroup.BROWSER),
        ("snapshot", ToolGroup.BROWSER),
        ("console", ToolGroup.CDP),
        ("routes", ToolGroup.SOURCE),
        ("read", ToolGroup.SOURCE),
        ("grep", ToolGroup.SOURCE),
        ("list", ToolGroup.EXISTING_TESTS),
        ("read", ToolGroup.EXISTING_TESTS),
        ("conventions", ToolGroup.EXISTING_TESTS),
        ("write_spec", ToolGroup.FS),
        ("patch", ToolGroup.FS),
        ("diff", ToolGroup.FS),
        ("read", ToolGroup.FS),
        ("run", ToolGroup.PLAYWRIGHT_RUNNER),
        ("resolve", ToolGroup.SELECTORS),
        ("prefer_role", ToolGroup.SELECTORS),
        ("typecheck", ToolGroup.VALIDATION),
        ("lint", ToolGroup.VALIDATION),
        ("confirm", ToolGroup.HUMAN),
    ]:
        reg.register(ToolDef(name=name, group=group, handler=_noop))
    return reg


def test_tools_for_explorer():
    reg = _populated_registry()
    tools = tools_for_role(SubagentRole.EXPLORER, reg)
    qnames = {t.qualified_name for t in tools}
    assert "browser.navigate" in qnames
    assert "browser.snapshot" in qnames
    assert "cdp.console" in qnames
    assert "source.routes" in qnames
    assert "source.read" in qnames
    assert "existing_tests.list" in qnames
    assert "selectors.resolve" in qnames
    assert "fs.write_spec" not in qnames
    assert "playwright_runner.run" not in qnames
    assert "validation.typecheck" not in qnames


def test_tools_for_author():
    reg = _populated_registry()
    tools = tools_for_role(SubagentRole.AUTHOR, reg)
    qnames = {t.qualified_name for t in tools}
    assert "source.read" in qnames
    assert "source.grep" in qnames
    assert "source.routes" not in qnames
    assert "existing_tests.read" in qnames
    assert "existing_tests.conventions" in qnames
    assert "existing_tests.list" not in qnames
    assert "fs.write_spec" in qnames
    assert "fs.diff" in qnames
    assert "fs.read" in qnames
    assert "fs.patch" not in qnames
    assert "selectors.resolve" in qnames
    assert "selectors.prefer_role" in qnames
    assert "validation.typecheck" in qnames
    assert "validation.lint" in qnames
    assert "browser.navigate" not in qnames


def test_tools_for_debugger():
    reg = _populated_registry()
    tools = tools_for_role(SubagentRole.DEBUGGER, reg)
    qnames = {t.qualified_name for t in tools}
    assert "browser.snapshot" in qnames
    assert "browser.navigate" not in qnames
    assert "cdp.console" in qnames
    assert "fs.read" in qnames
    assert "fs.patch" in qnames
    assert "fs.write_spec" not in qnames
    assert "playwright_runner.run" in qnames
    assert "selectors.resolve" in qnames
    assert "selectors.prefer_role" not in qnames


def test_tools_for_coordinator():
    reg = _populated_registry()
    tools = tools_for_role(SubagentRole.COORDINATOR, reg)
    qnames = {t.qualified_name for t in tools}
    assert qnames == {"human.confirm"}


def test_tools_for_role_sorted():
    reg = _populated_registry()
    tools = tools_for_role(SubagentRole.EXPLORER, reg)
    qnames = [t.qualified_name for t in tools]
    assert qnames == sorted(qnames)


def test_tools_for_role_empty_registry():
    reg = ToolRegistry()
    tools = tools_for_role(SubagentRole.EXPLORER, reg)
    assert tools == []


def test_tools_for_role_excludes_inactive_groups():
    reg = ToolRegistry()
    reg.register(ToolDef(name="a11y_axe", group=ToolGroup.AUDIT, handler=_noop))
    reg.register(ToolDef(name="classify", group=ToolGroup.VISION, handler=_noop))
    tools = tools_for_role(SubagentRole.DEBUGGER, reg, active_groups=P1_ACTIVE_GROUPS)
    assert tools == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_tool_permissions.py -v -k "tools_for"`
Expected: FAIL with `ImportError` (tools_for_role doesn't exist yet)

- [ ] **Step 3: Implement tools_for_role**

Add to `e2e_agent/tools/permissions.py` after the `is_tool_allowed` function:

```python
def tools_for_role(
    role: SubagentRole,
    registry: ToolRegistry,
    *,
    active_groups: frozenset[ToolGroup] = P1_ACTIVE_GROUPS,
) -> list[ToolDef]:
    """Return the tools a subagent role is allowed to call (spec section 6.4).

    Intersects the permission matrix with the registry and the active-group filter.
    Only tools that are (a) registered, (b) in an active group, and (c) allowed by the
    matrix are returned. Sorted by qualified_name for deterministic ordering.
    """
    result = []
    for td in registry.list_all():
        if td.group not in active_groups:
            continue
        if is_tool_allowed(role, td):
            result.append(td)
    return sorted(result, key=lambda t: t.qualified_name)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_tool_permissions.py -v`
Expected: all 32 tests PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/tools/permissions.py tests/test_tool_permissions.py
git commit -m "feat: add tools_for_role role-based filtering"
```

---

### Task 9: P1 tool stubs — browser + cdp + source

**Files:**
- Create: `e2e_agent/tools/stubs.py`
- Create: `tests/test_tool_stubs.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_tool_stubs.py`:

```python
"""Tests for P1 tool stub registrations."""

import pytest

from e2e_agent.enums import ToolGroup
from e2e_agent.tools.registry import ToolRegistry
from e2e_agent.tools.stubs import P1_TOOL_STUBS, register_p1_tools


def test_p1_stubs_browser_group():
    browser = [s for s in P1_TOOL_STUBS if s.group == ToolGroup.BROWSER]
    names = {s.name for s in browser}
    expected = {"navigate", "click", "fill", "press_key", "select_option",
                "snapshot", "screenshot", "wait", "evaluate"}
    assert names == expected


def test_p1_stubs_browser_read_only_flags():
    browser = {s.name: s for s in P1_TOOL_STUBS if s.group == ToolGroup.BROWSER}
    assert browser["snapshot"].read_only is True
    assert browser["screenshot"].read_only is True
    assert browser["wait"].read_only is True
    assert browser["navigate"].read_only is False
    assert browser["click"].read_only is False


def test_p1_stubs_browser_timeout():
    browser = [s for s in P1_TOOL_STUBS if s.group == ToolGroup.BROWSER]
    for stub in browser:
        assert stub.timeout_s == 30.0


def test_p1_stubs_cdp_group():
    cdp = [s for s in P1_TOOL_STUBS if s.group == ToolGroup.CDP]
    names = {s.name for s in cdp}
    assert names == {"console", "network", "exceptions"}
    for stub in cdp:
        assert stub.read_only is True


def test_p1_stubs_source_group():
    source = [s for s in P1_TOOL_STUBS if s.group == ToolGroup.SOURCE]
    names = {s.name for s in source}
    expected = {"routes", "components", "endpoints", "schemas", "read", "grep"}
    assert names == expected
    for stub in source:
        assert stub.read_only is True
        assert stub.timeout_s == 5.0


def test_p1_stubs_register_all():
    reg = ToolRegistry()
    register_p1_tools(reg)
    assert len(reg.list_all()) == len(P1_TOOL_STUBS)


def test_p1_stubs_all_callable():
    for stub in P1_TOOL_STUBS:
        assert callable(stub.handler)


def test_p1_stubs_handler_raises_not_implemented():
    stub = P1_TOOL_STUBS[0]
    with pytest.raises(NotImplementedError, match=stub.qualified_name):
        stub.handler(None)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_tool_stubs.py -v`
Expected: FAIL with `ModuleNotFoundError` (stubs.py doesn't exist yet)

- [ ] **Step 3: Implement stubs for browser + cdp + source**

Create `e2e_agent/tools/stubs.py`:

```python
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


def _stub(name: str, group: ToolGroup, *, read_only: bool = False, **overrides: Any) -> ToolDef:
    return ToolDef(
        name=name,
        group=group,
        handler=_make_not_implemented(f"{group}.{name}"),
        timeout_s=overrides.get("timeout_s", DEFAULT_TIMEOUTS.get(group, 5.0)),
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
]


def register_p1_tools(registry: ToolRegistry) -> None:
    """Register all P1 tool stubs into a ToolRegistry."""
    for stub in P1_TOOL_STUBS:
        registry.register(stub)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_tool_stubs.py -v`
Expected: all 8 tests PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/tools/stubs.py tests/test_tool_stubs.py
git commit -m "feat: add P1 tool stubs for browser, cdp, source groups"
```

---

### Task 10: P1 tool stubs — remaining groups

**Files:**
- Modify: `e2e_agent/tools/stubs.py`
- Modify: `tests/test_tool_stubs.py`

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_tool_stubs.py`:

```python
def test_p1_stubs_existing_tests_group():
    et = [s for s in P1_TOOL_STUBS if s.group == ToolGroup.EXISTING_TESTS]
    names = {s.name for s in et}
    assert names == {"list", "read", "coverage", "conventions"}
    for stub in et:
        assert stub.read_only is True


def test_p1_stubs_fs_group():
    fs = [s for s in P1_TOOL_STUBS if s.group == ToolGroup.FS]
    names = {s.name for s in fs}
    assert names == {"write_spec", "patch", "diff", "read"}
    read_only = {s.name for s in fs if s.read_only}
    assert read_only == {"diff", "read"}


def test_p1_stubs_playwright_runner_group():
    pr = [s for s in P1_TOOL_STUBS if s.group == ToolGroup.PLAYWRIGHT_RUNNER]
    names = {s.name for s in pr}
    assert names == {"run", "parse_result", "update_snapshots"}
    assert pr[0].timeout_s == 60.0  # run has 60s timeout


def test_p1_stubs_selectors_group():
    sel = [s for s in P1_TOOL_STUBS if s.group == ToolGroup.SELECTORS]
    names = {s.name for s in sel}
    assert names == {"resolve", "prefer_role", "prefer_testid", "score"}


def test_p1_stubs_validation_group():
    val = [s for s in P1_TOOL_STUBS if s.group == ToolGroup.VALIDATION]
    names = {s.name for s in val}
    assert names == {"typecheck", "lint"}


def test_p1_stubs_human_group():
    human = [s for s in P1_TOOL_STUBS if s.group == ToolGroup.HUMAN]
    assert len(human) == 1
    assert human[0].name == "confirm"
    assert human[0].timeout_s == 300.0


def test_p1_stubs_total_count():
    assert len(P1_TOOL_STUBS) == 36


def test_p1_stubs_no_vision_or_audit():
    groups = {s.group for s in P1_TOOL_STUBS}
    assert ToolGroup.VISION not in groups
    assert ToolGroup.AUDIT not in groups
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_tool_stubs.py -v -k "existing_tests or fs_group or playwright or selectors_group or validation_group or human_group or total_count or no_vision"`
Expected: FAIL (remaining stubs not defined yet)

- [ ] **Step 3: Add remaining stubs**

Add to the `P1_TOOL_STUBS` list in `e2e_agent/tools/stubs.py`, after the source entries:

```python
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
    # human.* (P1: confirm only; choose added in P2)
    _stub("confirm", ToolGroup.HUMAN, timeout_s=300.0),
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_tool_stubs.py -v`
Expected: all 16 tests PASS

- [ ] **Step 5: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/tools/stubs.py tests/test_tool_stubs.py
git commit -m "feat: add P1 tool stubs for remaining groups"
```

---

### Task 11: P1-absent group enforcement

**Files:**
- Modify: `tests/test_tool_stubs.py`

- [ ] **Step 1: Write the tests**

Add to `tests/test_tool_stubs.py`:

```python
from e2e_agent.enums import SubagentRole
from e2e_agent.tools.permissions import P1_ACTIVE_GROUPS, tools_for_role


def test_p1_absent_groups_not_in_tools_for_role():
    """Vision and audit tools are absent in P1 — tools_for_role never returns them."""
    reg = ToolRegistry()
    register_p1_tools(reg)
    for role in SubagentRole:
        tools = tools_for_role(role, reg, active_groups=P1_ACTIVE_GROUPS)
        groups = {t.group for t in tools}
        assert ToolGroup.VISION not in groups, f"{role} returned vision tools"
        assert ToolGroup.AUDIT not in groups, f"{role} returned audit tools"


def test_p1_absent_groups_rejected_by_active_filter():
    """Even if audit/vision tools are registered, active_groups filters them out."""
    reg = ToolRegistry()
    register_p1_tools(reg)
    # Manually add an audit tool to simulate P2 registration
    reg.register(ToolDef(name="a11y_axe", group=ToolGroup.AUDIT, handler=lambda ctx: None))
    # With P1 active groups, audit should be excluded
    tools = tools_for_role(SubagentRole.DEBUGGER, reg, active_groups=P1_ACTIVE_GROUPS)
    qnames = {t.qualified_name for t in tools}
    assert "audit.a11y_axe" not in qnames


def test_p1_absent_groups_allowed_with_expanded_active():
    """In P2+ with expanded active groups, audit tools ARE returned for Debugger."""
    reg = ToolRegistry()
    register_p1_tools(reg)
    reg.register(ToolDef(name="a11y_axe", group=ToolGroup.AUDIT, handler=lambda ctx: None))
    p2_groups = P1_ACTIVE_GROUPS | {ToolGroup.AUDIT, ToolGroup.VISION}
    tools = tools_for_role(SubagentRole.DEBUGGER, reg, active_groups=p2_groups)
    qnames = {t.qualified_name for t in tools}
    assert "audit.a11y_axe" in qnames
```

- [ ] **Step 2: Run tests to verify they pass**

Run: `pytest tests/test_tool_stubs.py -v -k "absent"`
Expected: all 3 tests PASS

- [ ] **Step 3: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add tests/test_tool_stubs.py
git commit -m "test: verify P1-absent group enforcement for vision and audit"
```

---

### Task 12: Package exports + integration tests

**Files:**
- Modify: `e2e_agent/tools/__init__.py`
- Create: `tests/test_tool_integration.py`

- [ ] **Step 1: Write the integration tests**

Create `tests/test_tool_integration.py`:

```python
"""End-to-end integration tests for the tool surface."""

from e2e_agent.enums import SubagentRole, ToolGroup
from e2e_agent.tools import (
    P1_TOOL_STUBS,
    ToolContext,
    ToolDef,
    ToolRegistry,
    call_tool,
    is_tool_allowed,
    register_p1_tools,
    tools_for_role,
)
from e2e_agent.tools.context import ToolContext as ToolContextDirect
from e2e_agent.types import ToolResult


async def test_full_pipeline(tool_context: ToolContext):
    """Register stubs -> filter by role -> call a tool -> get ToolResult."""
    reg = ToolRegistry()
    register_p1_tools(reg)

    explorer_tools = tools_for_role(SubagentRole.EXPLORER, reg)
    assert len(explorer_tools) > 0

    source_read = reg.get("source.read")
    assert is_tool_allowed(SubagentRole.EXPLORER, source_read) is True

    result = await call_tool(source_read, tool_context)
    assert isinstance(result, ToolResult)
    assert result.ok is False
    assert "not yet implemented" in result.error
    assert result.correlation_id == "test-corr-001"


async def test_author_cannot_call_browser(tool_context: ToolContext):
    reg = ToolRegistry()
    register_p1_tools(reg)

    author_tools = tools_for_role(SubagentRole.AUTHOR, reg)
    browser_tools = [t for t in author_tools if t.group == ToolGroup.BROWSER]
    assert browser_tools == []


async def test_debugger_browser_read_only(tool_context: ToolContext):
    reg = ToolRegistry()
    register_p1_tools(reg)

    debugger_tools = tools_for_role(SubagentRole.DEBUGGER, reg)
    browser_tools = [t for t in debugger_tools if t.group == ToolGroup.BROWSER]
    names = {t.name for t in browser_tools}
    assert names == {"snapshot", "screenshot", "wait"}


async def test_all_p1_stubs_registered_and_callable(tool_context: ToolContext):
    """Verify all 36 P1 stubs can be registered and dispatched."""
    reg = ToolRegistry()
    register_p1_tools(reg)

    all_tools = reg.list_all()
    assert len(all_tools) == 36

    for td in all_tools:
        result = await call_tool(td, tool_context)
        assert isinstance(result, ToolResult)
        assert result.ok is False
        assert result.tool_version == 1


def test_per_role_tool_counts():
    """Verify expected tool counts per role against spec section 6.3 matrix."""
    reg = ToolRegistry()
    register_p1_tools(reg)
    explorer = tools_for_role(SubagentRole.EXPLORER, reg)
    author = tools_for_role(SubagentRole.AUTHOR, reg)
    debugger = tools_for_role(SubagentRole.DEBUGGER, reg)
    coordinator = tools_for_role(SubagentRole.COORDINATOR, reg)
    # Explorer: 9 browser + 3 cdp + 6 source + 4 existing_tests + 4 selectors = 26
    assert len(explorer) == 26
    # Author: 2 source + 2 existing_tests + 3 fs + 4 selectors + 2 validation = 13
    assert len(author) == 13
    # Debugger: 3 browser(read) + 3 cdp + 2 fs + 3 playwright_runner + 1 selectors = 12
    # (audit absent in P1, so 0 audit)
    assert len(debugger) == 12
    # Coordinator: 1 human.confirm
    assert len(coordinator) == 1


def test_package_exports():
    """Verify all public symbols are importable from the package."""
    from e2e_agent.tools import (
        DEFAULT_TIMEOUTS,
        P1_ACTIVE_GROUPS,
        P1_TOOL_STUBS,
        ROLE_TOOL_MATRIX,
        ToolContext,
        ToolDef,
        ToolRegistry,
        call_tool,
        is_tool_allowed,
        register_p1_tools,
        tool_def,
        tools_for_role,
    )
    assert ToolRegistry is not None
    assert len(P1_TOOL_STUBS) == 36
    assert len(DEFAULT_TIMEOUTS) == 11
    assert ToolContext is ToolContextDirect
```

- [ ] **Step 2: Update package exports**

Replace `e2e_agent/tools/__init__.py`:

```python
"""Tool surface: registry, context, permissions, and P1 stubs (spec section 6)."""

from e2e_agent.tools.context import ToolContext
from e2e_agent.tools.permissions import (
    DEFAULT_TIMEOUTS,
    P1_ACTIVE_GROUPS,
    ROLE_TOOL_MATRIX,
    is_tool_allowed,
    tools_for_role,
)
from e2e_agent.tools.registry import ToolDef, ToolRegistry, call_tool, tool_def
from e2e_agent.tools.stubs import P1_TOOL_STUBS, register_p1_tools

__all__ = [
    "DEFAULT_TIMEOUTS",
    "P1_ACTIVE_GROUPS",
    "P1_TOOL_STUBS",
    "ROLE_TOOL_MATRIX",
    "ToolContext",
    "ToolDef",
    "ToolRegistry",
    "call_tool",
    "is_tool_allowed",
    "register_p1_tools",
    "tool_def",
    "tools_for_role",
]
```

- [ ] **Step 3: Run all tests**

Run: `pytest tests/test_tool_integration.py -v`
Expected: all 5 tests PASS

Run: `pytest -q`
Expected: all tests PASS (full suite)

- [ ] **Step 4: Lint and commit**

```bash
ruff check . && ruff format --check .
pytest -q
git add e2e_agent/tools/__init__.py tests/test_tool_integration.py
git commit -m "feat: add tool surface package exports and integration tests"
```

---

## Summary

| Task | Files | Tests | Commit |
|------|-------|-------|--------|
| 1. ToolGroup + SubagentRole enums | enums.py | 6 | `feat: add ToolGroup and SubagentRole enums` |
| 2. ToolDef + package scaffold | tools/__init__.py, tools/registry.py | 4 | `feat: add ToolDef dataclass and tools package scaffold` |
| 3. ToolRegistry | tools/registry.py | 7 | `feat: add ToolRegistry with register and lookup` |
| 4. tool_def decorator | tools/registry.py | 3 | `feat: add tool_def decorator for metadata attachment` |
| 5. ToolContext + conftest | tools/context.py, conftest.py | 3 | `feat: add ToolContext dataclass and conftest fixtures` |
| 6. call_tool wrapper | tools/registry.py | 7 | `feat: add call_tool with timeout enforcement and ToolResult wrapping` |
| 7. Permission matrix + is_tool_allowed | tools/permissions.py | 25 | `feat: add role-tool permission matrix and is_tool_allowed` |
| 8. tools_for_role | tools/permissions.py | 7 | `feat: add tools_for_role role-based filtering` |
| 9. P1 stubs: browser + cdp + source | tools/stubs.py | 8 | `feat: add P1 tool stubs for browser, cdp, source groups` |
| 10. P1 stubs: remaining groups | tools/stubs.py | 8 | `feat: add P1 tool stubs for remaining groups` |
| 11. P1-absent enforcement | test_tool_stubs.py | 3 | `test: verify P1-absent group enforcement for vision and audit` |
| 12. Package exports + integration | tools/__init__.py | 7 | `feat: add tool surface package exports and integration tests` |

**Total: 12 tasks, 88 tests, 12 commits**

P1.M4 implements spec §6.1 (ToolResult envelope already exists — validated by call_tool), §6.2 (policies integrated via ToolContext), §6.3 (tool groups, subagent × tool matrix, P1 scope), and §6.4 (tools_for_role permission model). Tool implementations come in later milestones; this milestone provides the infrastructure they plug into.
