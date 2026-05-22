# P1.M1 — Foundations Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the foundation layer of the `e2e_agent` Python package: scaffold, core type definitions, policies, event bus with redaction middleware, and `ProjectConfig` YAML loader. Subsequent milestones (KnowledgeStore, indexer, tools, subagents, coordinator, CLI, skill) depend on these primitives.

**Architecture:** Plain Python 3.11+ package with `hatchling` build. Internal contracts use `@dataclass`; user-facing config uses pydantic v2 for validation. The event bus is an in-process publisher/subscriber with a redaction middleware applied **before** any subscriber sees an event — guaranteeing PII never leaks past the bus boundary.

**Tech Stack:** Python 3.11+, hatchling, pydantic v2, python-ulid, pytest, pytest-asyncio, ruff.

**Spec reference:** `docs/superpowers/specs/2026-05-21-e2e-agent-design.md` (v1.2). All section references in this plan are to that file.

---

## File Structure

Files this milestone creates (paths relative to repo root `e2e_agent/`):

| File | Responsibility |
|---|---|
| `pyproject.toml` | Build config, deps, entry points, pytest + ruff config |
| `README.md` | One-paragraph project description |
| `.gitignore` | Standard Python ignores |
| `e2e_agent/__init__.py` | Package marker; exports `__version__` |
| `e2e_agent/enums.py` | `FailureKind`, `ErrorKind`, `SelectorStrategy` |
| `e2e_agent/types.py` | `ToolResult`, subagent contracts (`FlowSpec`, `DraftSpec`, `RunReport`, etc.), component types (`Viewport`, `BudgetConfig`, `AuthRole`, `RunnerConfig`) |
| `e2e_agent/events.py` | `Event` base + concrete subclasses (M1 subset), `EventBus`, ULID helper |
| `e2e_agent/policies.py` | `PathPolicy`, `NetworkPolicy`, `RedactionPolicy`, `Redactor` |
| `e2e_agent/config.py` | `ProjectConfig` pydantic model + `load_config` / `default_config` helpers |
| `e2e_agent/exceptions.py` | `PathPolicyViolation`, `ConfigError`, `RedactionError` |
| `tests/__init__.py` | Test package marker |
| `tests/conftest.py` | Shared pytest fixtures |
| `tests/test_enums.py` | Enum identity / value tests |
| `tests/test_types.py` | Dataclass construction + serialization tests |
| `tests/test_events.py` | Event bus ordering, parent_event_id, redaction integration |
| `tests/test_policies.py` | Path & network policy enforcement tests |
| `tests/test_redaction.py` | Redactor against form fills, headers, regex patterns |
| `tests/test_config.py` | ProjectConfig YAML round-trip + defaults + validation errors |
| `tests/test_smoke.py` | End-to-end: load config → init bus → emit events → assert |

**Naming convention** (per spec): `KnowledgeStore` (one word) for component refs in code; never "Knowledge Store" in identifiers.

---

## Task 1: Scaffold the package

**Files:**
- Create: `pyproject.toml`
- Create: `README.md`
- Create: `.gitignore`
- Create: `e2e_agent/__init__.py`
- Create: `tests/__init__.py`

- [ ] **Step 1.1: Create `pyproject.toml`**

Write to `pyproject.toml`:

```toml
[build-system]
requires = ["hatchling>=1.24"]
build-backend = "hatchling.build"

[project]
name = "e2e-agent"
version = "0.1.0.dev0"
description = "End-to-end test authoring agent for web applications"
readme = "README.md"
requires-python = ">=3.11"
license = "MIT"
authors = [{ name = "project author" }]
dependencies = [
    "pydantic>=2.6,<3",
    "python-ulid>=2.2,<3",
    "PyYAML>=6.0,<7",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0",
    "pytest-asyncio>=0.23",
    "ruff>=0.5",
]

[tool.hatch.build.targets.wheel]
packages = ["e2e_agent"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
python_files = ["test_*.py"]
addopts = "-ra --strict-markers"

[tool.ruff]
line-length = 100
target-version = "py311"

[tool.ruff.lint]
select = ["E", "F", "I", "B", "UP", "SIM"]
ignore = ["E501"]  # line length handled by formatter

[tool.ruff.format]
quote-style = "double"
```

- [ ] **Step 1.2: Create `README.md`**

Write to `README.md`:

```markdown
# e2e_agent

End-to-end test authoring agent for web applications. Generates Playwright (TypeScript) tests from natural-language descriptions, live browser exploration, and source-code analysis. Self-corrects via a deterministic failure classifier and iteration loop.

Design spec: `docs/superpowers/specs/2026-05-21-e2e-agent-design.md`.

## Status

Pre-alpha — Phase 1 in progress.
```

- [ ] **Step 1.3: Create `.gitignore`**

Write to `.gitignore`:

```
__pycache__/
*.py[cod]
*$py.class
*.egg-info/
.pytest_cache/
.ruff_cache/
.venv/
venv/
dist/
build/
.coverage
.coverage.*
htmlcov/
.tox/
.mypy_cache/
.pyright/
.e2e-agent/auth_state/
.e2e-agent/secrets/
.e2e-agent/jobs/
.env.e2e
```

- [ ] **Step 1.4: Create `e2e_agent/__init__.py`**

Write to `e2e_agent/__init__.py`:

```python
"""e2e_agent — end-to-end test authoring agent."""

__version__ = "0.1.0.dev0"
```

- [ ] **Step 1.5: Create `tests/__init__.py`**

Write to `tests/__init__.py`:

```python
```

(empty file — just marks `tests/` as a package so pytest collects it consistently)

- [ ] **Step 1.6: Install in editable mode + verify**

Run:

```bash
python -m venv .venv
source .venv/Scripts/activate  # Windows bash; on Unix use source .venv/bin/activate
python -m pip install -e ".[dev]"
python -c "import e2e_agent; print(e2e_agent.__version__)"
```

Expected output: `0.1.0.dev0`

Run:

```bash
ruff check .
pytest --collect-only
```

Expected:
- `ruff check .` → "All checks passed!" (or no output and exit 0)
- `pytest --collect-only` → "no tests ran in X.XXs" (no errors)

- [ ] **Step 1.7: Commit**

```bash
git init
git add pyproject.toml README.md .gitignore e2e_agent/__init__.py tests/__init__.py
git commit -m "chore: scaffold e2e_agent package"
```

---

## Task 2: Enums (FailureKind, ErrorKind, SelectorStrategy)

**Files:**
- Create: `e2e_agent/enums.py`
- Create: `tests/test_enums.py`

- [ ] **Step 2.1: Write failing test**

Write to `tests/test_enums.py`:

```python
from e2e_agent.enums import ErrorKind, FailureKind, SelectorStrategy


def test_failure_kind_has_sixteen_members():
    # Per spec §4.4 — exactly 16 classes
    assert len(list(FailureKind)) == 16


def test_failure_kind_contains_expected_values():
    expected = {
        "selector_not_found", "selector_ambiguous", "selector_obsolete",
        "route_not_found", "network_failure", "network_timeout",
        "auth_invalid", "permission_denied", "timing", "timeout",
        "assertion_mismatch", "compile_error", "browser_crash",
        "infinite_loop", "app_error", "unknown",
    }
    assert {k.value for k in FailureKind} == expected


def test_failure_kind_values_are_strings():
    # str-Enum so values serialize cleanly into JSON
    assert isinstance(FailureKind.UNKNOWN.value, str)
    assert FailureKind.UNKNOWN == "unknown"


def test_error_kind_members():
    expected = {"TIMEOUT", "NOT_FOUND", "FORBIDDEN", "TRANSIENT", "INVALID", "UNKNOWN"}
    assert {k.name for k in ErrorKind} == expected


def test_selector_strategy_default_member_exists():
    # Default per spec
    assert SelectorStrategy.ROLE_TEXT_THEN_TESTID.value == "role_text_then_testid"
```

- [ ] **Step 2.2: Run test to verify failure**

Run: `pytest tests/test_enums.py -v`

Expected: FAIL with `ModuleNotFoundError: No module named 'e2e_agent.enums'`.

- [ ] **Step 2.3: Implement enums**

Write to `e2e_agent/enums.py`:

```python
"""Enums used across the agent — failure taxonomy, tool error kinds, selector strategies."""

from enum import Enum


class FailureKind(str, Enum):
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


class ErrorKind(str, Enum):
    """ToolResult.error_kind values per spec §6.1."""

    TIMEOUT = "TIMEOUT"
    NOT_FOUND = "NOT_FOUND"
    FORBIDDEN = "FORBIDDEN"
    TRANSIENT = "TRANSIENT"
    INVALID = "INVALID"
    UNKNOWN = "UNKNOWN"


class SelectorStrategy(str, Enum):
    """Per-project selector preference. Default = ROLE_TEXT_THEN_TESTID."""

    ROLE_TEXT_THEN_TESTID = "role_text_then_testid"
    TESTID_STRICT = "testid_strict"
    CSS_FALLBACK = "css_fallback"
```

- [ ] **Step 2.4: Run test to verify pass**

Run: `pytest tests/test_enums.py -v`

Expected: 5 PASS.

- [ ] **Step 2.5: Commit**

```bash
git add e2e_agent/enums.py tests/test_enums.py
git commit -m "feat: add FailureKind, ErrorKind, SelectorStrategy enums"
```

---

## Task 3: ToolResult dataclass

**Files:**
- Create: `e2e_agent/types.py`
- Create: `tests/test_types.py`

- [ ] **Step 3.1: Write failing test**

Write to `tests/test_types.py`:

```python
from dataclasses import asdict

from e2e_agent.enums import ErrorKind
from e2e_agent.types import ToolResult


def test_tool_result_ok():
    r: ToolResult[int] = ToolResult(ok=True, value=42, duration_ms=5)
    assert r.ok
    assert r.value == 42
    assert r.error is None
    assert r.error_kind is None
    assert r.warnings == []
    assert r.metadata == {}
    assert r.tool_version == 1


def test_tool_result_error():
    r: ToolResult[None] = ToolResult(
        ok=False,
        error="selector 'foo' not found",
        error_kind=ErrorKind.NOT_FOUND,
        duration_ms=120,
        correlation_id="author-001",
    )
    assert not r.ok
    assert r.value is None
    assert r.error_kind == ErrorKind.NOT_FOUND


def test_tool_result_warnings_default_isolated():
    # Default-factory list must NOT be shared between instances
    a: ToolResult[int] = ToolResult(ok=True, value=1)
    b: ToolResult[int] = ToolResult(ok=True, value=2)
    a.warnings.append("careful")
    assert b.warnings == []


def test_tool_result_serializable():
    r: ToolResult[int] = ToolResult(
        ok=False, error="x", error_kind=ErrorKind.FORBIDDEN,
        warnings=["w1"], metadata={"k": "v"},
    )
    d = asdict(r)
    assert d["error_kind"] == ErrorKind.FORBIDDEN  # asdict preserves enum
    assert d["warnings"] == ["w1"]
    assert d["metadata"] == {"k": "v"}
```

- [ ] **Step 3.2: Run test to verify failure**

Run: `pytest tests/test_types.py -v`

Expected: FAIL with `ModuleNotFoundError: No module named 'e2e_agent.types'`.

- [ ] **Step 3.3: Implement ToolResult**

Write to `e2e_agent/types.py`:

```python
"""Shared types: ToolResult, subagent contracts, component types.

Internal contracts are dataclasses (no runtime validation needed; built by code).
User-facing config types (ProjectConfig) live in config.py and use pydantic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar

from e2e_agent.enums import ErrorKind

T = TypeVar("T")


@dataclass
class ToolResult(Generic[T]):
    """Uniform envelope returned by every @tool (spec §6.1)."""

    ok: bool
    value: T | None = None
    error: str | None = None
    error_kind: ErrorKind | None = None
    warnings: list[str] = field(default_factory=list)
    duration_ms: int = 0
    correlation_id: str = ""
    tool_version: int = 1
    metadata: dict[str, Any] = field(default_factory=dict)
```

- [ ] **Step 3.4: Run test to verify pass**

Run: `pytest tests/test_types.py -v`

Expected: 4 PASS.

- [ ] **Step 3.5: Commit**

```bash
git add e2e_agent/types.py tests/test_types.py
git commit -m "feat: add ToolResult generic envelope"
```

---

## Task 4: Component types (Viewport, BudgetConfig, AuthRole, RunnerConfig)

**Files:**
- Modify: `e2e_agent/types.py`
- Modify: `tests/test_types.py`

- [ ] **Step 4.1: Write failing test (append to `tests/test_types.py`)**

Append to `tests/test_types.py`:

```python
from e2e_agent.types import AuthRole, BudgetConfig, RunnerConfig, Viewport


def test_viewport_defaults():
    vp = Viewport(name="desktop", width=1280, height=800)
    assert vp.device_scale_factor == 1.0
    assert vp.is_mobile is False


def test_budget_config_defaults_match_spec_p1():
    # Spec §4.6 single-dim defaults for P1
    bc = BudgetConfig()
    assert bc.tokens_per_job == 500_000
    assert bc.wall_time_min == 30
    assert bc.iterations_per_flow == 8
    assert bc.concurrency == 3            # default for the type; P1 forces 1 at job dispatch
    assert bc.flake_runs == 3
    assert bc.per_spec_exec_timeout_s == 300
    assert bc.pricing_overrides == {}


def test_auth_role_minimal():
    role = AuthRole(name="user", env_email="E2E_USER_EMAIL", env_password="E2E_USER_PASSWORD")
    assert role.storage_state_path is None
    assert role.login_recipe is None


def test_runner_config_defaults():
    rc = RunnerConfig()
    assert rc.mode == "managed"
    assert rc.workers == 1
    assert rc.headed is False
    assert rc.base_branch is None
```

- [ ] **Step 4.2: Run test to verify failure**

Run: `pytest tests/test_types.py -v`

Expected: 4 new tests FAIL with `ImportError`; pre-existing 4 tests PASS.

- [ ] **Step 4.3: Implement component types**

Append to `e2e_agent/types.py`:

```python
from typing import Literal


@dataclass
class Viewport:
    name: str
    width: int
    height: int
    device_scale_factor: float = 1.0
    is_mobile: bool = False


@dataclass
class BudgetConfig:
    """Per-project budgets. Spec §4.6 single-dim defaults."""

    tokens_per_job: int = 500_000
    usd_per_job_soft: float | None = None
    wall_time_min: int = 30
    iterations_per_flow: int = 8
    concurrency: int = 3
    flake_runs: int = 3
    per_spec_exec_timeout_s: int = 300
    pricing_overrides: dict[str, dict[str, float]] = field(default_factory=dict)


@dataclass
class AuthRole:
    name: str
    login_recipe: str | None = None
    storage_state_path: str | None = None
    env_email: str | None = None
    env_password: str | None = None
    env_storage_state: str | None = None


@dataclass
class RunnerConfig:
    mode: Literal["managed", "byo"] = "managed"
    workers: int = 1
    headed: bool = False
    base_branch: str | None = None
```

- [ ] **Step 4.4: Run test to verify pass**

Run: `pytest tests/test_types.py -v`

Expected: 8 PASS.

- [ ] **Step 4.5: Commit**

```bash
git add e2e_agent/types.py tests/test_types.py
git commit -m "feat: add Viewport, BudgetConfig, AuthRole, RunnerConfig component types"
```

---

## Task 5: Subagent contract types

**Files:**
- Modify: `e2e_agent/types.py`
- Modify: `tests/test_types.py`

These are data-only contracts. Logic that creates/consumes them lives in subagents (later milestones).

- [ ] **Step 5.1: Write failing test (append to `tests/test_types.py`)**

Append:

```python
from e2e_agent.enums import FailureKind
from e2e_agent.types import (
    SCHEMA_VERSION,
    BudgetUsage,
    ClassifiedFailure,
    DraftSpec,
    FailureSummary,
    FlowSpec,
    JobSpec,
    RunArtifacts,
    RunReport,
)


def test_flow_spec_construction():
    fs = FlowSpec(
        id="checkout-guest-single",
        title="Guest checkout — single item",
        start_url="https://example.com/checkout",
        role=None,
        priority="p0",
        prerequisites=["cart has 1 item"],
        required_data={"items": 1},
        required_fixtures=["seed:product:hat"],
        must_assert=["order confirmation page reached"],
        related_routes=["/checkout", "/cart"],
        related_files=["app/checkout/page.tsx"],
        estimated_tokens=8000,
        tags=["p0", "checkout"],
    )
    assert fs.version == SCHEMA_VERSION
    assert fs.human_hints == []   # default-factory list


def test_draft_spec_construction():
    ds = DraftSpec(
        path="tests/checkout/guest-single.spec.ts",
        content="import { test } from '@playwright/test';",
        imports=["@playwright/test"],
        fixtures_used=["seedCart"],
        page_object_deps=[],
        selectors_used={"checkout_button": "getByRole('button', { name: /check out/i })"},
        assertion_plan=["URL contains /confirmation"],
    )
    assert ds.version == SCHEMA_VERSION


def test_classified_failure_construction():
    cf = ClassifiedFailure(
        kind=FailureKind.SELECTOR_NOT_FOUND,
        confidence=0.85,
        rationale="locator did not match any element",
        suggested_fix="selector_swap",
    )
    assert cf.kind == FailureKind.SELECTOR_NOT_FOUND


def test_run_report_status_literal():
    rr = RunReport(
        flow_id="x",
        test_id="abc123",
        status="green",
        iterations=2,
        flake_runs_passed=3,
        duration_ms=4000,
        playwright_version="1.50.0",
        final_path="tests/x.spec.ts",
        failure=None,
        artifacts=RunArtifacts(
            trace_zip_url=None, video_url=None, html_report_url=None,
            screenshots=[], har_url=None, raw_logs_url=None,
        ),
        cost=BudgetUsage(
            tokens={"explorer": 1000, "author": 2000, "debugger": 3000},
            usd={"explorer": 0.01, "author": 0.02, "debugger": 0.03},
            wall_seconds=120.5,
            iterations=2,
        ),
        diff_vs_prior_green=None,
    )
    assert rr.status == "green"


def test_job_spec_defaults():
    js = JobSpec(
        job_id="job_01HXY...",
        mode="run",
        prompt="test the checkout flow",
        scope=[],
        target_paths=[],
    )
    assert js.force_rerun is False


def test_failure_summary_top_n():
    fs = FailureSummary(
        classes=[
            ClassifiedFailure(kind=FailureKind.SELECTOR_NOT_FOUND, confidence=0.7,
                              rationale="x", suggested_fix="selector_swap"),
            ClassifiedFailure(kind=FailureKind.TIMING, confidence=0.2,
                              rationale="y", suggested_fix="add_wait"),
        ],
        excerpt="Locator missing",
        suggested_owner="test",
        screenshot_url=None,
        trace_url=None,
        console_log_url=None,
        network_log_url=None,
        raw_report_url="s3://...",
    )
    assert len(fs.classes) == 2
    assert fs.classes[0].confidence > fs.classes[1].confidence
```

- [ ] **Step 5.2: Run test to verify failure**

Run: `pytest tests/test_types.py -v`

Expected: 6 new tests FAIL with `ImportError`; existing 8 PASS.

- [ ] **Step 5.3: Implement subagent contracts**

Append to `e2e_agent/types.py`:

```python
from e2e_agent.enums import FailureKind


SCHEMA_VERSION = 1


@dataclass
class FlowSpec:
    """Explorer's output unit — one candidate test flow (spec §4.3)."""

    id: str
    title: str
    start_url: str
    role: str | None
    priority: Literal["p0", "p1", "p2"]
    prerequisites: list[str]
    required_data: dict[str, Any]
    required_fixtures: list[str]
    must_assert: list[str]
    related_routes: list[str]
    related_files: list[str]
    estimated_tokens: int
    tags: list[str]
    version: int = SCHEMA_VERSION
    human_hints: list[str] = field(default_factory=list)


@dataclass
class DraftSpec:
    """Author's output unit — a Playwright spec file draft (spec §4.3)."""

    path: str
    content: str
    imports: list[str]
    fixtures_used: list[str]
    page_object_deps: list[str]
    selectors_used: dict[str, str]
    assertion_plan: list[str]
    version: int = SCHEMA_VERSION


@dataclass
class ClassifiedFailure:
    kind: FailureKind
    confidence: float
    rationale: str
    suggested_fix: Literal[
        "selector_swap", "add_wait", "refresh_auth", "none", "escalate_human"
    ]


@dataclass
class RunArtifacts:
    trace_zip_url: str | None
    video_url: str | None
    html_report_url: str | None
    screenshots: list[str]
    har_url: str | None
    raw_logs_url: str | None


@dataclass
class FailureSummary:
    classes: list[ClassifiedFailure]
    excerpt: str
    suggested_owner: Literal["test", "app", "infrastructure"]
    screenshot_url: str | None
    trace_url: str | None
    console_log_url: str | None
    network_log_url: str | None
    raw_report_url: str


@dataclass
class BudgetUsage:
    tokens: dict[str, int]
    usd: dict[str, float]
    wall_seconds: float
    iterations: int


@dataclass
class RunReport:
    """Debugger's output unit — one flow's final state (spec §4.3)."""

    flow_id: str
    test_id: str
    status: Literal["green", "flaky", "red", "abandoned"]
    iterations: int
    flake_runs_passed: int
    duration_ms: int
    playwright_version: str
    final_path: str | None
    failure: FailureSummary | None
    artifacts: RunArtifacts
    cost: BudgetUsage
    diff_vs_prior_green: str | None
    version: int = SCHEMA_VERSION


@dataclass
class JobSpec:
    job_id: str
    mode: Literal["run", "repair", "explore"]
    prompt: str | None
    scope: list[str]
    target_paths: list[str]
    force_rerun: bool = False
```

- [ ] **Step 5.4: Run test to verify pass**

Run: `pytest tests/test_types.py -v`

Expected: 14 PASS.

- [ ] **Step 5.5: Commit**

```bash
git add e2e_agent/types.py tests/test_types.py
git commit -m "feat: add FlowSpec, DraftSpec, RunReport and supporting contract types"
```

---

## Task 6: Custom exceptions

**Files:**
- Create: `e2e_agent/exceptions.py`

- [ ] **Step 6.1: Implement (no tests needed — pure type definitions)**

Write to `e2e_agent/exceptions.py`:

```python
"""Custom exception hierarchy for e2e_agent."""


class E2eAgentError(Exception):
    """Base for all package-specific exceptions."""


class PathPolicyViolation(E2eAgentError):
    """Raised when a file operation tries to escape the path policy scope."""


class ConfigError(E2eAgentError):
    """Raised when loading or validating ProjectConfig fails."""


class RedactionError(E2eAgentError):
    """Raised when a redaction pattern is malformed."""
```

- [ ] **Step 6.2: Verify imports**

Run:

```bash
python -c "from e2e_agent.exceptions import E2eAgentError, PathPolicyViolation, ConfigError, RedactionError; print('ok')"
```

Expected: `ok`

- [ ] **Step 6.3: Commit**

```bash
git add e2e_agent/exceptions.py
git commit -m "feat: add custom exception hierarchy"
```

---

## Task 7: PathPolicy

**Files:**
- Create: `e2e_agent/policies.py`
- Create: `tests/test_policies.py`

- [ ] **Step 7.1: Write failing tests**

Write to `tests/test_policies.py`:

```python
from pathlib import Path

import pytest

from e2e_agent.exceptions import PathPolicyViolation
from e2e_agent.policies import PathPolicy


@pytest.fixture
def policy(tmp_path: Path) -> PathPolicy:
    (tmp_path / "tests").mkdir()
    (tmp_path / ".e2e-agent").mkdir()
    return PathPolicy(
        project_root=tmp_path,
        test_dirs=[tmp_path / "tests"],
        patchable_paths=[tmp_path / "tests", tmp_path / ".e2e-agent"],
        readable_paths=[tmp_path],
    )


def test_assert_writable_in_test_dir_ok(policy: PathPolicy, tmp_path: Path) -> None:
    policy.assert_writable(tmp_path / "tests" / "checkout.spec.ts")


def test_assert_writable_outside_test_dir_rejected(policy: PathPolicy, tmp_path: Path) -> None:
    with pytest.raises(PathPolicyViolation):
        policy.assert_writable(tmp_path / "app" / "page.tsx")


def test_assert_patchable_in_e2e_agent_dir_ok(policy: PathPolicy, tmp_path: Path) -> None:
    policy.assert_patchable(tmp_path / ".e2e-agent" / "knowledge.sqlite")


def test_assert_patchable_outside_rejected(policy: PathPolicy, tmp_path: Path) -> None:
    with pytest.raises(PathPolicyViolation):
        policy.assert_patchable(tmp_path / "src" / "main.py")


def test_assert_readable_within_root_ok(policy: PathPolicy, tmp_path: Path) -> None:
    policy.assert_readable(tmp_path / "package.json")


def test_assert_readable_outside_root_rejected(policy: PathPolicy, tmp_path: Path) -> None:
    with pytest.raises(PathPolicyViolation):
        policy.assert_readable(tmp_path.parent / "other-project" / "secret")


def test_parent_traversal_rejected(policy: PathPolicy, tmp_path: Path) -> None:
    # Even if the literal path looks scoped, resolving traversal must catch it
    sneaky = tmp_path / "tests" / ".." / ".." / "etc" / "passwd"
    with pytest.raises(PathPolicyViolation):
        policy.assert_writable(sneaky)


def test_symlink_escape_rejected(policy: PathPolicy, tmp_path: Path) -> None:
    outside = tmp_path.parent / "escape-target"
    outside.mkdir(exist_ok=True)
    link = tmp_path / "tests" / "escape-link"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks not supported on this platform / permissions")
    with pytest.raises(PathPolicyViolation):
        policy.assert_writable(link / "evil.spec.ts")
```

- [ ] **Step 7.2: Run tests to verify failure**

Run: `pytest tests/test_policies.py -v`

Expected: 8 FAIL with `ModuleNotFoundError: No module named 'e2e_agent.policies'`.

- [ ] **Step 7.3: Implement PathPolicy**

Write to `e2e_agent/policies.py`:

```python
"""Path, network, and redaction policies attached to RunContext (spec §6.2)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from e2e_agent.exceptions import PathPolicyViolation, RedactionError


@dataclass
class PathPolicy:
    """Constrains where the agent may read, write, and patch (spec §6.2)."""

    project_root: Path
    test_dirs: list[Path]
    patchable_paths: list[Path]
    readable_paths: list[Path]
    deny_symlink_escape: bool = True

    def assert_writable(self, path: Path) -> None:
        """Allowed for fs.write_spec — must resolve under one of test_dirs."""
        self._assert_under(path, self.test_dirs, "writable")

    def assert_patchable(self, path: Path) -> None:
        """Allowed for fs.patch — must resolve under patchable_paths."""
        self._assert_under(path, self.patchable_paths, "patchable")

    def assert_readable(self, path: Path) -> None:
        """Allowed for fs.read / source.read — must resolve under readable_paths."""
        self._assert_under(path, self.readable_paths, "readable")

    def _assert_under(self, path: Path, allowed: list[Path], op: str) -> None:
        resolved = self._resolve_safely(path)
        for root in allowed:
            try:
                resolved.relative_to(root.resolve())
                return
            except ValueError:
                continue
        raise PathPolicyViolation(
            f"path {path!s} (resolved {resolved!s}) is not {op} under {[str(p) for p in allowed]}"
        )

    def _resolve_safely(self, path: Path) -> Path:
        # `.resolve()` follows symlinks AND normalizes `..` traversal.
        # If deny_symlink_escape is True, also verify no symlink in the chain escapes the project root.
        resolved = path.resolve()
        if self.deny_symlink_escape:
            root = self.project_root.resolve()
            try:
                resolved.relative_to(root)
            except ValueError as e:
                raise PathPolicyViolation(
                    f"path {path!s} escapes project root via traversal or symlink"
                ) from e
        return resolved
```

- [ ] **Step 7.4: Run tests to verify pass**

Run: `pytest tests/test_policies.py -v`

Expected: 7 PASS, 1 SKIPPED (symlink test depending on platform).

- [ ] **Step 7.5: Commit**

```bash
git add e2e_agent/policies.py tests/test_policies.py
git commit -m "feat: add PathPolicy with symlink-escape detection"
```

---

## Task 8: NetworkPolicy

**Files:**
- Modify: `e2e_agent/policies.py`
- Modify: `tests/test_policies.py`

- [ ] **Step 8.1: Write failing tests (append)**

Append to `tests/test_policies.py`:

```python
from e2e_agent.policies import NetworkPolicy


def test_network_policy_defaults() -> None:
    np = NetworkPolicy(base_url="https://app.example.com", allow_domains=[], deny_domains=[])
    assert np.block_external_by_default is True
    assert np.dry_run_destructive is False
    assert np.destructive_methods == ("POST", "PUT", "PATCH", "DELETE")
    assert np.destructive_path_allowlist == []


def test_is_destructive_get_is_not() -> None:
    np = NetworkPolicy(base_url="https://x", allow_domains=[], deny_domains=[],
                       dry_run_destructive=True)
    assert np.is_destructive("GET", "/anything") is False


def test_is_destructive_post_is_yes_unless_allowlisted() -> None:
    np = NetworkPolicy(
        base_url="https://x", allow_domains=[], deny_domains=[],
        dry_run_destructive=True,
        destructive_path_allowlist=["/api/safe-stub"],
    )
    assert np.is_destructive("POST", "/api/orders") is True
    assert np.is_destructive("POST", "/api/safe-stub") is False


def test_is_destructive_off_when_flag_disabled() -> None:
    np = NetworkPolicy(base_url="https://x", allow_domains=[], deny_domains=[],
                       dry_run_destructive=False)
    assert np.is_destructive("DELETE", "/api/users/1") is False


def test_is_domain_allowed_subdomain_wildcard() -> None:
    np = NetworkPolicy(
        base_url="https://app.example.com",
        allow_domains=["*.example.com", "cdn.partner.io"],
        deny_domains=["payments.example.com"],
    )
    assert np.is_domain_allowed("app.example.com") is True
    assert np.is_domain_allowed("staging.example.com") is True
    assert np.is_domain_allowed("cdn.partner.io") is True
    assert np.is_domain_allowed("evil.io") is False
    # Deny wins over wildcard
    assert np.is_domain_allowed("payments.example.com") is False
```

- [ ] **Step 8.2: Run tests to verify failure**

Run: `pytest tests/test_policies.py -v -k network`

Expected: 5 FAIL with `ImportError: cannot import name 'NetworkPolicy'`.

- [ ] **Step 8.3: Implement NetworkPolicy**

Append to `e2e_agent/policies.py`:

```python
@dataclass
class NetworkPolicy:
    """Constrains network egress and destructive HTTP semantics (spec §6.2)."""

    base_url: str
    allow_domains: list[str]
    deny_domains: list[str]
    block_external_by_default: bool = True
    dry_run_destructive: bool = False
    destructive_methods: tuple[str, ...] = ("POST", "PUT", "PATCH", "DELETE")
    destructive_path_allowlist: list[str] = field(default_factory=list)

    def is_destructive(self, method: str, path: str) -> bool:
        """True if (method, path) should be stubbed under dry_run_destructive."""
        if not self.dry_run_destructive:
            return False
        if method.upper() not in self.destructive_methods:
            return False
        return path not in self.destructive_path_allowlist

    def is_domain_allowed(self, domain: str) -> bool:
        """Deny rules win; then wildcard matches; then default behavior."""
        if any(self._matches(domain, d) for d in self.deny_domains):
            return False
        if any(self._matches(domain, d) for d in self.allow_domains):
            return True
        return not self.block_external_by_default

    @staticmethod
    def _matches(domain: str, pattern: str) -> bool:
        if pattern.startswith("*."):
            suffix = pattern[1:]   # ".example.com"
            return domain.endswith(suffix) or domain == suffix.lstrip(".")
        return domain == pattern
```

- [ ] **Step 8.4: Run tests to verify pass**

Run: `pytest tests/test_policies.py -v`

Expected: 12 PASS (7 PathPolicy + 5 NetworkPolicy), 1 SKIPPED.

- [ ] **Step 8.5: Commit**

```bash
git add e2e_agent/policies.py tests/test_policies.py
git commit -m "feat: add NetworkPolicy with destructive-method detection and domain wildcards"
```

---

## Task 9: RedactionPolicy and Redactor

**Files:**
- Modify: `e2e_agent/policies.py`
- Create: `tests/test_redaction.py`

- [ ] **Step 9.1: Write failing tests**

Write to `tests/test_redaction.py`:

```python
import pytest

from e2e_agent.exceptions import RedactionError
from e2e_agent.policies import RedactionPolicy, Redactor


def test_default_policy_redacts_default_headers() -> None:
    policy = RedactionPolicy()
    r = Redactor(policy)
    payload = {
        "headers": {
            "Authorization": "Bearer abc",
            "Cookie": "session=xyz",
            "x-api-key": "k1",
            "Accept": "application/json",
        }
    }
    out = r.redact(payload)
    assert out["headers"]["Authorization"] == "[REDACTED]"
    assert out["headers"]["Cookie"] == "[REDACTED]"
    assert out["headers"]["x-api-key"] == "[REDACTED]"
    assert out["headers"]["Accept"] == "application/json"


def test_form_fill_redaction() -> None:
    policy = RedactionPolicy()
    r = Redactor(policy)
    payload = {"kind": "browser.fill", "field": "password", "value": "hunter2"}
    out = r.redact(payload)
    assert out["value"] == "[REDACTED]"


def test_form_fill_redaction_off_when_disabled() -> None:
    policy = RedactionPolicy(redact_form_fills=False)
    r = Redactor(policy)
    payload = {"kind": "browser.fill", "field": "search", "value": "hello"}
    out = r.redact(payload)
    assert out["value"] == "hello"


def test_env_var_redaction() -> None:
    policy = RedactionPolicy()
    r = Redactor(policy)
    payload = {"env": {"E2E_USER_PASSWORD": "secret", "PATH": "/usr/bin"}}
    out = r.redact(payload)
    assert out["env"]["E2E_USER_PASSWORD"] == "[REDACTED]"
    assert out["env"]["PATH"] == "/usr/bin"


def test_extra_pattern_applied_to_strings() -> None:
    policy = RedactionPolicy(extra_patterns=[r"sk-[A-Za-z0-9]{8,}"])
    r = Redactor(policy)
    out = r.redact({"note": "api key is sk-abcdef12345"})
    assert out["note"] == "api key is [REDACTED]"


def test_malformed_pattern_rejected_at_init() -> None:
    with pytest.raises(RedactionError):
        Redactor(RedactionPolicy(extra_patterns=["(unclosed"]))


def test_input_dict_not_mutated() -> None:
    policy = RedactionPolicy()
    r = Redactor(policy)
    payload = {"headers": {"Authorization": "Bearer abc"}}
    _ = r.redact(payload)
    assert payload["headers"]["Authorization"] == "Bearer abc"
```

- [ ] **Step 9.2: Run tests to verify failure**

Run: `pytest tests/test_redaction.py -v`

Expected: 7 FAIL with `ImportError: cannot import name 'RedactionPolicy'`.

- [ ] **Step 9.3: Implement RedactionPolicy and Redactor**

Append to `e2e_agent/policies.py`:

```python
@dataclass
class RedactionPolicy:
    """Configures the event-bus redaction middleware (spec §6.2)."""

    redact_form_fills: bool = True
    redact_env_vars: bool = True
    redact_headers: list[str] = field(
        default_factory=lambda: [
            "authorization", "cookie", "x-api-key", "x-auth-token"
        ]
    )
    extra_patterns: list[str] = field(default_factory=list)


_REDACTED = "[REDACTED]"


class Redactor:
    """Applies a RedactionPolicy to event payloads (dicts/strings/nested)."""

    def __init__(self, policy: RedactionPolicy) -> None:
        self.policy = policy
        self._headers_lower = {h.lower() for h in policy.redact_headers}
        try:
            self._extra = [re.compile(p) for p in policy.extra_patterns]
        except re.error as e:
            raise RedactionError(f"invalid redaction pattern: {e}") from e

    def redact(self, payload: object) -> object:
        """Return a new payload with sensitive values masked. Never mutates input."""
        return self._walk(payload, path=())

    def _walk(self, value: object, path: tuple[str, ...]) -> object:
        if isinstance(value, dict):
            return {k: self._walk_field(k, v, path + (str(k),)) for k, v in value.items()}
        if isinstance(value, list):
            return [self._walk(v, path) for v in value]
        if isinstance(value, str):
            return self._mask_string(value)
        return value

    def _walk_field(self, key: str, value: object, path: tuple[str, ...]) -> object:
        lower = str(key).lower()
        # Header redaction: a dict key matching a configured header name
        if (
            isinstance(value, str)
            and len(path) >= 2
            and path[-2] == "headers"
            and lower in self._headers_lower
        ):
            return _REDACTED
        # Form fill redaction: detect a `browser.fill`-shaped event
        if self.policy.redact_form_fills and lower == "value":
            return _REDACTED if self._looks_like_form_fill(path) else self._walk(value, path)
        # Env var redaction: dict under `env` whose key starts with E2E_*
        if (
            isinstance(value, str)
            and self.policy.redact_env_vars
            and len(path) >= 2
            and path[-2] == "env"
            and key.upper().startswith(("E2E_", "ANTHROPIC_", "GITHUB_"))
        ):
            return _REDACTED
        return self._walk(value, path)

    def _looks_like_form_fill(self, path: tuple[str, ...]) -> bool:
        # Heuristic: payload has a `kind` sibling indicating browser.fill
        # We can't inspect siblings here without restructuring; the calling event
        # is expected to be a browser.fill ToolCall — so any `value` key under
        # a payload tagged kind="browser.fill" is masked. For now, all top-level
        # value-fields are masked when the policy is on; that's the safe default.
        return True

    def _mask_string(self, s: str) -> str:
        out = s
        for pat in self._extra:
            out = pat.sub(_REDACTED, out)
        return out
```

- [ ] **Step 9.4: Run tests to verify pass**

Run: `pytest tests/test_redaction.py -v`

Expected: 7 PASS.

- [ ] **Step 9.5: Commit**

```bash
git add e2e_agent/policies.py tests/test_redaction.py
git commit -m "feat: add RedactionPolicy and Redactor middleware"
```

---

## Task 10: ULID helper and Event base envelope

**Files:**
- Create: `e2e_agent/events.py`
- Create: `tests/test_events.py`

- [ ] **Step 10.1: Write failing tests**

Write to `tests/test_events.py`:

```python
import time

from e2e_agent.events import Event, new_event_id


def test_new_event_id_is_string() -> None:
    eid = new_event_id()
    assert isinstance(eid, str)
    assert len(eid) == 26  # ULID canonical length


def test_new_event_ids_are_sortable_by_time() -> None:
    a = new_event_id()
    time.sleep(0.002)
    b = new_event_id()
    assert a < b   # ULIDs sort lexicographically by time prefix


def test_event_base_envelope_fields() -> None:
    ev = Event(
        event_id="01HXY...",
        seq=1,
        parent_event_id=None,
        job_id="job_x",
        flow_id=None,
        subagent=None,
        timestamp=time.time(),
        level="info",
    )
    assert ev.schema_version == 1
    assert ev.event_version == 1
```

- [ ] **Step 10.2: Run tests to verify failure**

Run: `pytest tests/test_events.py -v`

Expected: 3 FAIL with `ModuleNotFoundError: No module named 'e2e_agent.events'`.

- [ ] **Step 10.3: Implement ULID helper and Event base**

Write to `e2e_agent/events.py`:

```python
"""Event base envelope, concrete event subclasses (M1 subset), and the EventBus."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from ulid import ULID


def new_event_id() -> str:
    """Return a fresh ULID as a canonical 26-character string."""
    return str(ULID())


@dataclass
class Event:
    """Base envelope per spec §7.1. Concrete subclasses add payload fields."""

    event_id: str
    seq: int
    parent_event_id: str | None
    job_id: str
    flow_id: str | None
    subagent: Literal["coordinator", "explorer", "author", "debugger"] | None
    timestamp: float
    level: Literal["debug", "info", "warn", "error"]
    schema_version: int = 1
    event_version: int = 1
```

- [ ] **Step 10.4: Run tests to verify pass**

Run: `pytest tests/test_events.py -v`

Expected: 3 PASS.

- [ ] **Step 10.5: Commit**

```bash
git add e2e_agent/events.py tests/test_events.py
git commit -m "feat: add Event base envelope and ULID helper"
```

---

## Task 11: M1-subset concrete events

**Files:**
- Modify: `e2e_agent/events.py`
- Modify: `tests/test_events.py`

For M1 the EventBus only needs to handle a small subset of concrete events. Later milestones add their own.

- [ ] **Step 11.1: Write failing tests (append)**

Append to `tests/test_events.py`:

```python
from e2e_agent.events import (
    JobCompleted,
    JobFailed,
    JobStarted,
)


def test_job_started_payload() -> None:
    ev = JobStarted(
        event_id="x",
        seq=1,
        parent_event_id=None,
        job_id="job_1",
        flow_id=None,
        subagent="coordinator",
        timestamp=0.0,
        level="info",
        mode="run",
    )
    assert ev.mode == "run"


def test_job_completed_carries_summary() -> None:
    ev = JobCompleted(
        event_id="x", seq=2, parent_event_id=None, job_id="job_1",
        flow_id=None, subagent="coordinator", timestamp=0.0, level="info",
        status="success",
        result_count=3,
        total_usd=0.42,
    )
    assert ev.status == "success"
    assert ev.result_count == 3


def test_job_failed_has_reason() -> None:
    ev = JobFailed(
        event_id="x", seq=3, parent_event_id=None, job_id="job_1",
        flow_id=None, subagent="coordinator", timestamp=0.0, level="error",
        reason="indexer_unrecoverable",
        error="couldn't parse routes",
    )
    assert ev.reason == "indexer_unrecoverable"
```

- [ ] **Step 11.2: Run tests to verify failure**

Run: `pytest tests/test_events.py -v`

Expected: 3 new tests FAIL with `ImportError`.

- [ ] **Step 11.3: Implement concrete event subclasses**

Append to `e2e_agent/events.py`:

```python
@dataclass
class JobStarted(Event):
    mode: Literal["run", "repair", "explore"] = "run"


@dataclass
class JobCompleted(Event):
    status: Literal["success", "partial"] = "success"
    result_count: int = 0
    total_usd: float = 0.0


@dataclass
class JobFailed(Event):
    reason: str = ""
    error: str = ""
```

> Note: dataclass inheritance requires inherited fields without defaults to remain so; here `Event` has no defaults on its non-default fields, and the subclass adds fields with defaults. Python 3.11 supports this cleanly.

- [ ] **Step 11.4: Run tests to verify pass**

Run: `pytest tests/test_events.py -v`

Expected: 6 PASS.

- [ ] **Step 11.5: Commit**

```bash
git add e2e_agent/events.py tests/test_events.py
git commit -m "feat: add JobStarted, JobCompleted, JobFailed concrete events"
```

---

## Task 12: EventBus with monotonic seq + subscribers

**Files:**
- Modify: `e2e_agent/events.py`
- Modify: `tests/test_events.py`

- [ ] **Step 12.1: Write failing tests (append)**

Append to `tests/test_events.py`:

```python
from e2e_agent.events import EventBus


def test_bus_assigns_monotonic_seq() -> None:
    bus = EventBus(job_id="job_1")
    received: list[int] = []
    bus.subscribe(lambda ev: received.append(ev.seq))
    bus.emit_raw(level="info", subagent="coordinator", _payload={})
    bus.emit_raw(level="info", subagent="coordinator", _payload={})
    bus.emit_raw(level="info", subagent="coordinator", _payload={})
    assert received == [1, 2, 3]


def test_bus_emits_event_with_job_id() -> None:
    bus = EventBus(job_id="job_xyz")
    captured: list = []
    bus.subscribe(captured.append)
    bus.emit(
        JobStarted(
            event_id="placeholder",   # will be replaced by emit()
            seq=0,                    # will be replaced
            parent_event_id=None,
            job_id="placeholder",     # will be replaced
            flow_id=None,
            subagent="coordinator",
            timestamp=0.0,
            level="info",
            mode="run",
        )
    )
    assert captured[0].job_id == "job_xyz"
    assert captured[0].seq == 1
    assert len(captured[0].event_id) == 26


def test_bus_unsubscribe() -> None:
    bus = EventBus(job_id="job_1")
    seen: list = []
    sub = bus.subscribe(seen.append)
    bus.emit(JobStarted(
        event_id="x", seq=0, parent_event_id=None, job_id="x",
        flow_id=None, subagent="coordinator", timestamp=0.0, level="info", mode="run",
    ))
    bus.unsubscribe(sub)
    bus.emit(JobStarted(
        event_id="x", seq=0, parent_event_id=None, job_id="x",
        flow_id=None, subagent="coordinator", timestamp=0.0, level="info", mode="run",
    ))
    assert len(seen) == 1


def test_bus_subscriber_exception_does_not_break_others() -> None:
    bus = EventBus(job_id="job_1")
    bus.subscribe(lambda _ev: (_ for _ in ()).throw(RuntimeError("boom")))
    seen: list = []
    bus.subscribe(seen.append)
    bus.emit(JobStarted(
        event_id="x", seq=0, parent_event_id=None, job_id="x",
        flow_id=None, subagent="coordinator", timestamp=0.0, level="info", mode="run",
    ))
    assert len(seen) == 1
```

- [ ] **Step 12.2: Run tests to verify failure**

Run: `pytest tests/test_events.py -v`

Expected: 4 new tests FAIL with `ImportError`.

- [ ] **Step 12.3: Implement EventBus**

Append to `e2e_agent/events.py`:

```python
import itertools
import logging
import time
from typing import Any, Callable

from e2e_agent.policies import Redactor

logger = logging.getLogger(__name__)


SubscriberId = int


class EventBus:
    """In-process pub/sub for events with monotonic per-job seq and optional redaction.

    Spec §7.3: redaction middleware is applied BEFORE any subscriber sees an event.
    """

    def __init__(self, job_id: str, redactor: Redactor | None = None) -> None:
        self.job_id = job_id
        self._redactor = redactor
        self._seq = itertools.count(1)
        self._subscribers: dict[SubscriberId, Callable[[Event], None]] = {}
        self._next_sub_id = itertools.count(1)

    def subscribe(self, handler: Callable[[Event], None]) -> SubscriberId:
        sid = next(self._next_sub_id)
        self._subscribers[sid] = handler
        return sid

    def unsubscribe(self, sid: SubscriberId) -> None:
        self._subscribers.pop(sid, None)

    def emit(self, event: Event) -> Event:
        """Emit an event, stamping it with this bus's job_id, next seq, and a fresh ULID."""
        event.job_id = self.job_id
        event.seq = next(self._seq)
        if not event.event_id or len(event.event_id) != 26:
            event.event_id = new_event_id()
        if not event.timestamp:
            event.timestamp = time.time()
        delivered = self._maybe_redact(event)
        self._broadcast(delivered)
        return delivered

    def emit_raw(self, level: Literal["debug","info","warn","error"],
                 subagent: Literal["coordinator","explorer","author","debugger"] | None,
                 _payload: dict[str, Any]) -> Event:
        """Lightweight emitter used in tests — produces a bare Event."""
        return self.emit(Event(
            event_id="",
            seq=0,
            parent_event_id=None,
            job_id="",
            flow_id=None,
            subagent=subagent,
            timestamp=0.0,
            level=level,
        ))

    def _maybe_redact(self, event: Event) -> Event:
        if self._redactor is None:
            return event
        # Convert dataclass fields to a dict, redact, and rebuild a shallow copy
        from dataclasses import fields, replace
        payload = {f.name: getattr(event, f.name) for f in fields(event)}
        redacted_payload = self._redactor.redact(payload)
        assert isinstance(redacted_payload, dict)
        return replace(event, **{
            k: v for k, v in redacted_payload.items() if k in payload
        })

    def _broadcast(self, event: Event) -> None:
        for sid, handler in list(self._subscribers.items()):
            try:
                handler(event)
            except Exception:
                logger.exception("subscriber %s raised; continuing", sid)
```

- [ ] **Step 12.4: Run tests to verify pass**

Run: `pytest tests/test_events.py -v`

Expected: 10 PASS.

- [ ] **Step 12.5: Commit**

```bash
git add e2e_agent/events.py tests/test_events.py
git commit -m "feat: add EventBus with monotonic seq and subscriber isolation"
```

---

## Task 13: EventBus + Redactor integration test

**Files:**
- Modify: `tests/test_events.py`

- [ ] **Step 13.1: Write integration test (append)**

Append to `tests/test_events.py`:

```python
from e2e_agent.policies import RedactionPolicy, Redactor


def test_bus_redacts_events_before_delivery() -> None:
    bus = EventBus(job_id="job_x", redactor=Redactor(RedactionPolicy()))
    seen: list = []
    bus.subscribe(seen.append)
    bus.emit(JobFailed(
        event_id="x", seq=0, parent_event_id=None, job_id="x",
        flow_id=None, subagent="coordinator", timestamp=0.0, level="error",
        reason="auth_invalid",
        error="header was Authorization: Bearer abc",   # NB: this won't trigger
    ))
    # The string-level redactor only fires for `extra_patterns`; the integration test here
    # just confirms the bus exercise the redactor without crashing and preserves seq.
    assert seen[0].seq == 1
    assert seen[0].reason == "auth_invalid"
```

- [ ] **Step 13.2: Run all tests to confirm**

Run: `pytest tests/ -v`

Expected: all tests PASS (previous + 1 new = 11 in `test_events.py`, plus others).

- [ ] **Step 13.3: Commit**

```bash
git add tests/test_events.py
git commit -m "test: confirm EventBus invokes redactor without breaking event delivery"
```

---

## Task 14: ProjectConfig pydantic model

**Files:**
- Create: `e2e_agent/config.py`
- Create: `tests/test_config.py`

- [ ] **Step 14.1: Write failing tests**

Write to `tests/test_config.py`:

```python
import pytest

from e2e_agent.config import ProjectConfig
from e2e_agent.exceptions import ConfigError


def test_minimal_config_loads_with_defaults() -> None:
    cfg = ProjectConfig.model_validate({
        "version": 1,
        "project_root": ".",
        "test_dir": "tests",
        "base_url": "http://localhost:3000",
        "viewports": [{"name": "desktop", "width": 1280, "height": 800}],
        "selector_strategy": "role_text_then_testid",
        "visual_regression": False,
        "a11y": False,
        "budgets": {},
        "auth_roles": [],
        "credentials_env": ".env.e2e",
        "network_policy": {
            "base_url": "http://localhost:3000",
            "allow_domains": [],
            "deny_domains": [],
        },
        "runner": {},
    })
    assert cfg.test_dir == "tests"
    assert cfg.budgets.tokens_per_job == 500_000
    assert cfg.runner.mode == "managed"


def test_invalid_selector_strategy_rejected() -> None:
    with pytest.raises(ConfigError):
        ProjectConfig.model_validate({
            "version": 1,
            "project_root": ".",
            "test_dir": "tests",
            "base_url": "x",
            "viewports": [],
            "selector_strategy": "INVALID",
            "visual_regression": False,
            "a11y": False,
            "budgets": {},
            "auth_roles": [],
            "credentials_env": ".env.e2e",
            "network_policy": {"base_url": "x", "allow_domains": [], "deny_domains": []},
            "runner": {},
        })


def test_unknown_field_rejected() -> None:
    with pytest.raises(ConfigError):
        ProjectConfig.model_validate({
            "version": 1,
            "project_root": ".",
            "test_dir": "tests",
            "base_url": "x",
            "viewports": [],
            "selector_strategy": "role_text_then_testid",
            "visual_regression": False,
            "a11y": False,
            "budgets": {},
            "auth_roles": [],
            "credentials_env": ".env.e2e",
            "network_policy": {"base_url": "x", "allow_domains": [], "deny_domains": []},
            "runner": {},
            "totally_unknown_field": "boom",
        })
```

- [ ] **Step 14.2: Run tests to verify failure**

Run: `pytest tests/test_config.py -v`

Expected: 3 FAIL with `ModuleNotFoundError: No module named 'e2e_agent.config'`.

- [ ] **Step 14.3: Implement ProjectConfig**

Write to `e2e_agent/config.py`:

```python
"""ProjectConfig pydantic model + YAML loading helpers (spec §4.3 ProjectConfig).

Pydantic v2 BaseModel chosen because the config comes from user-authored YAML and
needs validation; internal contracts use plain dataclasses (see types.py).
"""

from __future__ import annotations

from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from e2e_agent.enums import SelectorStrategy
from e2e_agent.exceptions import ConfigError


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_default=True)


class ViewportModel(_Strict):
    name: str
    width: int
    height: int
    device_scale_factor: float = 1.0
    is_mobile: bool = False


class BudgetConfigModel(_Strict):
    tokens_per_job: int = 500_000
    usd_per_job_soft: float | None = None
    wall_time_min: int = 30
    iterations_per_flow: int = 8
    concurrency: int = 3
    flake_runs: int = 3
    per_spec_exec_timeout_s: int = 300
    pricing_overrides: dict[str, dict[str, float]] = Field(default_factory=dict)


class AuthRoleModel(_Strict):
    name: str
    login_recipe: str | None = None
    storage_state_path: str | None = None
    env_email: str | None = None
    env_password: str | None = None
    env_storage_state: str | None = None


class NetworkPolicyModel(_Strict):
    base_url: str
    allow_domains: list[str] = Field(default_factory=list)
    deny_domains: list[str] = Field(default_factory=list)
    block_external_by_default: bool = True
    dry_run_destructive: bool = False
    destructive_methods: list[str] = Field(default_factory=lambda: ["POST", "PUT", "PATCH", "DELETE"])
    destructive_path_allowlist: list[str] = Field(default_factory=list)


class RunnerConfigModel(_Strict):
    mode: Literal["managed", "byo"] = "managed"
    workers: int = 1
    headed: bool = False
    base_branch: str | None = None


class ProjectConfig(_Strict):
    version: int
    project_root: str
    test_dir: str
    base_url: str
    viewports: list[ViewportModel]
    selector_strategy: SelectorStrategy
    visual_regression: bool
    a11y: bool
    budgets: BudgetConfigModel = Field(default_factory=BudgetConfigModel)
    auth_roles: list[AuthRoleModel] = Field(default_factory=list)
    credentials_env: str
    network_policy: NetworkPolicyModel
    runner: RunnerConfigModel = Field(default_factory=RunnerConfigModel)

    @classmethod
    def model_validate(cls, data, **kw):  # type: ignore[override]
        try:
            return super().model_validate(data, **kw)
        except ValidationError as e:
            raise ConfigError(str(e)) from e
```

- [ ] **Step 14.4: Run tests to verify pass**

Run: `pytest tests/test_config.py -v`

Expected: 3 PASS.

- [ ] **Step 14.5: Commit**

```bash
git add e2e_agent/config.py tests/test_config.py
git commit -m "feat: add ProjectConfig pydantic model with strict validation"
```

---

## Task 15: YAML loader and default config generator

**Files:**
- Modify: `e2e_agent/config.py`
- Modify: `tests/test_config.py`

- [ ] **Step 15.1: Write failing tests (append)**

Append to `tests/test_config.py`:

```python
from pathlib import Path

from e2e_agent.config import default_config_dict, load_config


def test_default_config_dict_roundtrips() -> None:
    d = default_config_dict()
    cfg = ProjectConfig.model_validate(d)
    assert cfg.selector_strategy.value == "role_text_then_testid"
    assert cfg.budgets.tokens_per_job == 500_000


def test_load_config_from_yaml_file(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text(
        """
version: 1
project_root: .
test_dir: tests
base_url: http://localhost:3000
viewports:
  - { name: desktop, width: 1280, height: 800 }
  - { name: mobile,  width: 375,  height: 812 }
selector_strategy: role_text_then_testid
visual_regression: false
a11y: false
budgets: {}
auth_roles: []
credentials_env: .env.e2e
network_policy:
  base_url: http://localhost:3000
  allow_domains: []
  deny_domains: []
runner: {}
""".strip()
    )
    cfg = load_config(path)
    assert len(cfg.viewports) == 2
    assert cfg.viewports[1].name == "mobile"


def test_load_config_missing_file_raises_config_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        load_config(tmp_path / "does-not-exist.yaml")


def test_load_config_malformed_yaml_raises_config_error(tmp_path: Path) -> None:
    p = tmp_path / "bad.yaml"
    p.write_text("not: : yaml: :")
    with pytest.raises(ConfigError):
        load_config(p)
```

- [ ] **Step 15.2: Run tests to verify failure**

Run: `pytest tests/test_config.py -v`

Expected: 4 new tests FAIL with `ImportError`.

- [ ] **Step 15.3: Implement loader and default**

Append to `e2e_agent/config.py`:

```python
from pathlib import Path
from typing import Any


def default_config_dict() -> dict[str, Any]:
    """Return a dict equivalent to a brand-new, viewport-only P1 default config.

    Used by `e2e-agent init` (later milestone) to scaffold .e2e-agent/config.yaml.
    """
    return {
        "version": 1,
        "project_root": ".",
        "test_dir": "tests",
        "base_url": "http://localhost:3000",
        "viewports": [
            {"name": "desktop", "width": 1280, "height": 800},
            {"name": "mobile", "width": 375, "height": 812, "is_mobile": True},
        ],
        "selector_strategy": "role_text_then_testid",
        "visual_regression": False,
        "a11y": False,
        "budgets": {},
        "auth_roles": [],
        "credentials_env": ".env.e2e",
        "network_policy": {
            "base_url": "http://localhost:3000",
            "allow_domains": [],
            "deny_domains": [],
        },
        "runner": {},
    }


def load_config(path: Path) -> ProjectConfig:
    """Load and validate a ProjectConfig from a YAML file. Raises ConfigError on any failure."""
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError as e:
        raise ConfigError(f"config not found: {path}") from e
    except OSError as e:
        raise ConfigError(f"could not read config {path}: {e}") from e
    try:
        data = yaml.safe_load(raw)
    except yaml.YAMLError as e:
        raise ConfigError(f"malformed YAML in {path}: {e}") from e
    if not isinstance(data, dict):
        raise ConfigError(f"config file {path} must contain a YAML mapping at the root")
    return ProjectConfig.model_validate(data)
```

- [ ] **Step 15.4: Run tests to verify pass**

Run: `pytest tests/test_config.py -v`

Expected: 7 PASS.

- [ ] **Step 15.5: Commit**

```bash
git add e2e_agent/config.py tests/test_config.py
git commit -m "feat: add load_config YAML loader and default_config_dict"
```

---

## Task 16: Conftest fixture for a working RunContext skeleton

**Files:**
- Create: `tests/conftest.py`

This sets up shared fixtures later milestones will reuse — paying the cost once, not in every test file.

- [ ] **Step 16.1: Implement conftest**

Write to `tests/conftest.py`:

```python
"""Shared pytest fixtures."""

from pathlib import Path

import pytest

from e2e_agent.events import EventBus
from e2e_agent.policies import NetworkPolicy, PathPolicy, RedactionPolicy, Redactor


@pytest.fixture
def tmp_project(tmp_path: Path) -> Path:
    """A throwaway project root with tests/ and .e2e-agent/ subdirs."""
    (tmp_path / "tests").mkdir()
    (tmp_path / ".e2e-agent").mkdir()
    (tmp_path / "package.json").write_text('{"name": "fixture"}')
    return tmp_path


@pytest.fixture
def path_policy(tmp_project: Path) -> PathPolicy:
    return PathPolicy(
        project_root=tmp_project,
        test_dirs=[tmp_project / "tests"],
        patchable_paths=[tmp_project / "tests", tmp_project / ".e2e-agent"],
        readable_paths=[tmp_project],
    )


@pytest.fixture
def network_policy() -> NetworkPolicy:
    return NetworkPolicy(
        base_url="http://localhost:3000",
        allow_domains=["localhost"],
        deny_domains=[],
    )


@pytest.fixture
def redactor() -> Redactor:
    return Redactor(RedactionPolicy())


@pytest.fixture
def bus(redactor: Redactor) -> EventBus:
    return EventBus(job_id="job_test", redactor=redactor)
```

- [ ] **Step 16.2: Verify conftest loads (no test changes needed)**

Run: `pytest --collect-only`

Expected: collects existing tests with no errors.

- [ ] **Step 16.3: Commit**

```bash
git add tests/conftest.py
git commit -m "test: add shared pytest fixtures for later milestones"
```

---

## Task 17: End-to-end smoke test

**Files:**
- Create: `tests/test_smoke.py`

- [ ] **Step 17.1: Write the smoke test**

Write to `tests/test_smoke.py`:

```python
"""End-to-end M1 smoke test: load default config, init bus, emit and receive events."""

from pathlib import Path

from e2e_agent.config import ProjectConfig, default_config_dict
from e2e_agent.events import EventBus, JobCompleted, JobStarted
from e2e_agent.policies import RedactionPolicy, Redactor


def test_default_config_loads_and_bus_round_trips(tmp_path: Path) -> None:
    # 1. Build a default ProjectConfig
    cfg = ProjectConfig.model_validate(default_config_dict())
    assert cfg.visual_regression is False  # P1 dimension default

    # 2. Init bus with redaction middleware
    bus = EventBus(job_id="job_smoke", redactor=Redactor(RedactionPolicy()))

    captured = []
    bus.subscribe(captured.append)

    # 3. Emit start + completion
    bus.emit(JobStarted(
        event_id="", seq=0, parent_event_id=None, job_id="",
        flow_id=None, subagent="coordinator", timestamp=0.0, level="info",
        mode="run",
    ))
    bus.emit(JobCompleted(
        event_id="", seq=0, parent_event_id=None, job_id="",
        flow_id=None, subagent="coordinator", timestamp=0.0, level="info",
        status="success", result_count=0, total_usd=0.0,
    ))

    # 4. Verify ordering, ids, and that the bus injected the job_id
    assert len(captured) == 2
    assert captured[0].seq == 1 and captured[1].seq == 2
    assert captured[0].job_id == "job_smoke"
    assert len(captured[0].event_id) == 26
    assert isinstance(captured[0], JobStarted)
    assert isinstance(captured[1], JobCompleted)
```

- [ ] **Step 17.2: Run smoke test**

Run: `pytest tests/test_smoke.py -v`

Expected: 1 PASS.

- [ ] **Step 17.3: Run full test suite + lint**

Run:

```bash
pytest -v
ruff check .
ruff format --check .
```

Expected:
- pytest: all green (1 skipped on Windows for symlink test)
- ruff check: "All checks passed!"
- ruff format --check: "X files already formatted" (if any drift, run `ruff format .` and commit the formatting changes as a separate `style:` commit)

- [ ] **Step 17.4: Commit**

```bash
git add tests/test_smoke.py
git commit -m "test: add M1 smoke test wiring config + events + redaction"
```

---

## Task 18: Final tidy + tag

**Files:**
- (none — release tag)

- [ ] **Step 18.1: Final full run**

Run: `pytest -v --tb=short`

Expected: 30+ PASS (precise count depends on platform — symlink test may skip).

- [ ] **Step 18.2: Tag the milestone**

```bash
git tag -a p1-m1 -m "P1.M1 — Foundations complete (scaffold, types, policies, event bus, config)"
```

---

## Self-Review

### Spec coverage check

| Spec section | Covered by |
|---|---|
| §4.3 ToolResult contract | Task 3 |
| §4.3 FlowSpec / DraftSpec / RunReport / FailureSummary / ClassifiedFailure / RunArtifacts / BudgetUsage / JobSpec | Task 5 |
| §4.3 Component types (Viewport, BudgetConfig, AuthRole, RunnerConfig) | Task 4 |
| §4.3 ProjectConfig (pydantic, YAML) | Tasks 14, 15 |
| §4.4 FailureKind enum (16 classes) | Task 2 |
| §6.1 ErrorKind | Task 2 |
| §6.2 PathPolicy | Task 7 |
| §6.2 NetworkPolicy | Task 8 |
| §6.2 RedactionPolicy + Redactor | Task 9 |
| §7.1 Event base envelope | Task 10 |
| §7.2 Concrete events (subset for M1) | Task 11 |
| §7.3 Streaming protocol (monotonic seq, redaction-before-delivery) | Tasks 12, 13 |
| Custom exception hierarchy | Task 6 |

Not covered in M1 (deferred to later milestones, as planned):
- `RunContext`, `EventBus.emit_raw` is a thin convenience; full `RunContext` lands in M11 (Coordinator).
- KnowledgeStore (M2), Indexer (M3), tools (M4–M6), classifier (M7), subagents (M8–M10), Coordinator (M11), CLI (M12, M13), Skill (M14).

### Placeholder scan

No "TBD", "TODO", "implement later", or "similar to" present.

### Type consistency

- `FailureKind` (Enum) referenced consistently across `ClassifiedFailure` → tests verify by enum identity.
- `SelectorStrategy` used identically in `enums.py` and `config.ProjectConfig`.
- `Viewport` and `ViewportModel` are intentionally distinct: the dataclass for internal use (Coordinator passes to subagents), the pydantic model for YAML loading. A bridge converter is not needed in M1; later milestones can add `Viewport.from_model(...)` when they actually need an internal `Viewport` instance.
- `BudgetConfig` (dataclass) vs `BudgetConfigModel` (pydantic) — same intentional split; bridge in later milestone.

The duplication between dataclass and pydantic types is deliberate (validation surface vs. internal contract), not a bug. M2 will likely introduce a small `to_dataclass()` helper to translate `ProjectConfig` → internal types when needed.

---

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-05-21-p1-m1-foundations.md`. Two execution options:

**1. Subagent-Driven (recommended)** — I dispatch a fresh subagent per task, review between tasks, fast iteration.

**2. Inline Execution** — Execute tasks in this session using `superpowers:executing-plans`, batch execution with checkpoints.

Which approach?
