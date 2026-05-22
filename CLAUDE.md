# e2e_agent — Project Instructions

## What this project is

`e2e_agent` is an end-to-end test authoring agent for web applications. It produces green, flake-checked Playwright (TypeScript) tests through a self-correcting loop. Full design spec: `docs/superpowers/specs/2026-05-21-e2e-agent-design.md` (v1.2).

## Architecture at a glance

- **Core:** Python 3.11+ library (`e2e_agent/`)
- **Subagents:** Explorer (discovers flows), Author (writes tests), Debugger (fixes failures)
- **Coordinator:** Deterministic Python orchestrator (not a 4th LLM), manages flow lifecycle
- **Surfaces:** Claude Code skill + hosted FastAPI web service (shared core)
- **Browser:** Hybrid playwright-python for actions + CDP for diagnostics

## Module map (dependency order)

```
e2e_agent/
  enums.py        — FailureKind (16 classes), ErrorKind, SelectorStrategy
  exceptions.py   — E2eAgentError, PathPolicyViolation, ConfigError, RedactionError
  types.py        — ToolResult[T], Viewport, BudgetConfig, AuthRole, RunnerConfig,
                    FlowSpec, DraftSpec, ClassifiedFailure, RunArtifacts, FailureSummary,
                    BudgetUsage, RunReport, JobSpec. SCHEMA_VERSION = 1
  policies.py     — PathPolicy (symlink-escape detection), NetworkPolicy (domain wildcards,
                    destructive-method detection), RedactionPolicy + Redactor (PII masking)
  events.py       — Event base + JobStarted, JobCompleted, JobFailed. EventBus with
                    monotonic seq, optional Redactor, subscriber isolation
  config.py       — ProjectConfig (pydantic v2, strict), load_config (YAML), default_config_dict
```

## Conventions

- **Internal contracts:** `@dataclass` (no runtime validation needed)
- **User-facing config:** pydantic v2 with `ConfigDict(extra="forbid", validate_default=True)`
- **Enums:** `StrEnum` (not `(str, Enum)`) — for ruff UP042 compliance
- **Event IDs:** `str(ULID())` — 26-char canonical string
- **Schema versioning:** `SCHEMA_VERSION = 1` in types.py; per-dataclass `version: int = SCHEMA_VERSION`
- **Commits:** conventional format (`feat:`, `test:`, `fix:`, `chore:`, `style:`, `refactor:`)
- **Testing:** TDD (red → green → commit). pytest + pytest-asyncio, `asyncio_mode = "auto"`
- **Linting:** ruff with rules E, F, I, B, UP, SIM. 100-char line length handled by formatter.
- **Dependencies:** pydantic>=2.6, python-ulid>=2.2, PyYAML>=6.0
- **Build:** hatchling

## Hard guardrails (from spec)

1. The agent MUST NOT modify application source code under test
2. The agent MUST NOT commit secrets to git
3. The agent MUST NOT egress to non-allowlisted domains when `NetworkPolicy.block_external_by_default=true`

## What's built (P1.M1 — Foundations)

61 tests passing. Tag: `p1-m1`. Modules listed above are complete. Key patterns established:
- Atomic event delivery via EventBus with redaction middleware
- PathPolicy prevents symlink escape and directory traversal
- NetworkPolicy with deny-wins wildcard matching
- Config loading from YAML with pydantic validation wrapping ValidationError → ConfigError

## What's next

P1.M2 through P1.M14, then P2/P3/P4. Each milestone writes its plan to `docs/superpowers/plans/`, implements with TDD, and commits individually. Read the spec for section details.

## When implementing new milestones

- Follow existing patterns in the codebase. Read existing modules before writing new ones.
- New modules go in `e2e_agent/`. Tests go in `tests/test_<module>.py`.
- Use conftest.py fixtures when they fit. Add new fixtures there for reuse.
- Run `pytest -q` and `ruff check . && ruff format --check .` before committing.
- Import from existing modules — don't duplicate types or utilities.
