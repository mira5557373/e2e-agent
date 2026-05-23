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
  enums.py        — FailureKind (16 classes), ErrorKind, SelectorStrategy, EntryKind
  exceptions.py   — E2eAgentError, PathPolicyViolation, ConfigError, RedactionError,
                    KnowledgeStoreError, OptimisticLockError, IndexerError
  types.py        — ToolResult[T], Viewport, BudgetConfig, AuthRole, RunnerConfig,
                    KnowledgeEntry, FlowSpec, DraftSpec, ClassifiedFailure, RunArtifacts,
                    FailureSummary, BudgetUsage, RunReport, JobSpec. SCHEMA_VERSION = 1
  policies.py     — PathPolicy (symlink-escape detection), NetworkPolicy (domain wildcards,
                    destructive-method detection), RedactionPolicy + Redactor (PII masking)
  events.py       — Event base + JobStarted, JobCompleted, JobFailed, KnowledgeUpdated,
                    IndexReady, IndexerWarning. EventBus with monotonic seq, optional Redactor
  config.py       — ProjectConfig (pydantic v2, strict), load_config (YAML), default_config_dict
  knowledge/
    __init__.py   — Package exports: KnowledgeStore, StoreBackend, migrate_entry
    schemas.py    — CURRENT_SCHEMA_VERSION, migrate_entry (version check + migration on read)
    store.py      — StoreBackend protocol, KnowledgeStore (migration, eviction, TTL, export)
    adapters/
      sqlite_store.py — SqliteStore (WAL mode, UPSERT, optimistic locking, LRU eviction)
  indexer/
    __init__.py   — Package exports + build_or_load_incremental async entry point
    types.py      — FrameworkFingerprint, RouteInfo, ComponentInfo, EndpointInfo,
                    MonorepoInfo, ProjectIndex, find_source_dir
    detect.py     — detect_framework (Next.js + generic), detect_monorepo
    routes.py     — extract_routes (App Router + Pages Router)
    endpoints.py  — extract_endpoints (API routes + HTTP method detection)
    components.py — extract_components (type classification)
    generic_dom.py — build_generic_index (HTML routes + component dirs fallback)
    incremental.py — compute_file_hashes, load/save cache via KnowledgeStore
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

## What's built

### P1.M1 — Foundations
61 tests. Tag: `p1-m1`. Core types, enums, policies, events, config.
- Atomic event delivery via EventBus with redaction middleware
- PathPolicy prevents symlink escape and directory traversal
- NetworkPolicy with deny-wins wildcard matching
- Config loading from YAML with pydantic validation wrapping ValidationError → ConfigError

### P1.M2 — KnowledgeStore
115 tests. SHA-keyed, per-project knowledge cache (spec §4.5).
- StoreBackend protocol + SqliteStore adapter (WAL, UPSERT, RETURNING)
- Optimistic concurrency via version_counter
- LRU eviction with configurable size budget (default 100 MB)
- TTL expiry on cold flaky_notes (default 90 days)
- Schema versioning + migration on read
- JSON export for `kb export` CLI
- KnowledgeUpdated event integrated with EventBus
- Shared fixtures in conftest.py (knowledge_db, sqlite_store, knowledge_store)

### P1.M3 — Indexer
204 tests. Framework detection, route/endpoint/component extraction, incremental caching (spec §4.1, §4.2).
- FrameworkFingerprint + detect_framework (Next.js Phase 1 + generic fallback)
- Next.js router detection (App Router, Pages Router, app+pages, src/ prefix)
- Monorepo detection (Turborepo, pnpm-workspaces, npm-workspaces, Nx)
- App Router route extraction (route groups, dynamic/catch-all segments, parallel routes skipped)
- Pages Router route extraction (index→/, framework files skipped)
- API endpoint extraction with HTTP method detection (App Router) and ALL (Pages Router)
- React component scanning with type classification (page/layout/template/component)
- Generic DOM fallback indexer (HTML routes + component dirs)
- Incremental SHA-based caching via KnowledgeStore
- `build_or_load_incremental` async entry point with cache, fallback, error wrapping, IndexReady event
- IndexReady/IndexerWarning events + IndexerError exception
- Shared project fixtures in conftest.py (nextjs_app_project, nextjs_pages_project, generic_project)

### P1.M13 — Integration Test Suite
95 tests. Cross-component integration tests for P1 readiness (spec §12).
- Full pipeline: real indexer + explorer + author + debugger with mock runner
- Event timeline ordering: monotonic seq, unique IDs, subagent labels, type completeness
- KnowledgeStore persistence: coverage map across runs, indexer caching, force_rerun override
- Budget enforcement: hard cap cancellation, soft cap stop policy
- Cancellation propagation: cancel() mid-pipeline, pre-run cancel
- CLI integration: config loading, coordinator config mapping, exit codes, project locking
- RunContext lifecycle: build_run_context, cancellation, counter tracking, soft overrun policies
- Skill adapter: digest_events and format_skill_report over real pipeline events
- Tool registry: P1 completeness, role-tool matrix, no vision/audit in P1
- CLI output: human and JSON formatting for all surface event types
- Error propagation: IndexerError → JobFailed, validation failure → FlowAbandoned
- All 10+ P1 packages verified for public API export completeness

### P1.M14 — Polish
~30 tests. Final P1 hardening.
- Root `__init__.py` with curated `__all__` (39 public symbols)
- PEP 561 `py.typed` marker for downstream type checkers
- Version consistency: `__version__` matches pyproject.toml
- Circular import detection test across all submodules
- Indexer `__init__.py` expanded with extraction function exports
- ProjectConfig `base_url` field_validator (http/https + host)
- Init `.gitignore` safety: ensures project root includes `.env.e2e` (both paths)
- Doctor P1 tool registry check (verifies all P1 tool stubs register, count >= 10)
- Event protocol completeness: all 25 event types verified for base field inheritance
- Schema version consistency: all versioned types use `SCHEMA_VERSION`
- pyproject.toml metadata consistency, CLI help text, and --version verification
- All 11 subpackages verified for `__all__` completeness
- Error message quality: config errors include field names, paths, and remediation context

### P2.M1 — Repair Mode
103 tests. First-class repair mode for broken tests (spec §5.3, §4.4, §8.2).
- Full 16-class failure classifier with signal patterns for all FailureKind values
- VisionClassifier protocol + StubVisionClassifier for low-confidence escalation
- Vision escalation wired into DebuggerSession (when confidence < 0.5 or kind == unknown)
- Repair target loader: path/glob resolution, spec content reading, FlowSpec construction
- RepairContext construction in dispatcher, passed through to Author
- Expanded Author repair handlers: NETWORK_TIMEOUT, COMPILE_ERROR (with feedback)
- Coordinator repair mode: skip Explorer, build flows from target_paths
- CLI `e2e-agent repair PATH [--json-events]` subcommand
- RepairStarted event with CLI surface formatting
- End-to-end integration tests: green-on-first, fix-then-green, multi-target, cancellation

### P2.M8 — P2 Integration Test Suite
96 tests. Cross-component integration tests for P2 readiness.
- Full pipeline: dimensions (a11y + visual) flow through CoordinatorSession to audit events
- Repair + parallel: concurrent repair dispatch with concurrency > 1, event ordering
- Repair + dimensions: audit events emitted during repair mode green path
- P2 event timeline: monotonic seq, unique IDs, job_id stamps for all P2 events
- P2 event type completeness: A11yReport, VisualRegression in dimensions run; RepairStarted in repair
- KB persistence: coverage map with dimensions, recipe store entries, indexer cache
- KB hit rate >= 50%: second run skips covered flows, force_rerun bypass verified
- Budget + choice_manager: headless default, auto-respond continue/stop, budget exhaustion
- Tool registry: P2_ACTIVE_GROUPS, audit stubs, debugger role matrix, P1 coexistence
- Package exports: all 5 P2 packages verified for __all__ completeness
- P2 event exports: all 7 P2 event types importable from e2e_agent.events
- CLI output: all 6 P2 surface events format human + JSON correctly
- Skill adapter: digest_events and format_skill_report over P2 pipeline events
- Error propagation: repair with bad targets, all-red parallel repair

### P3.M9 — P3 Integration Test Suite
105 tests. Cross-component integration tests for P3 readiness.
- Full pipeline: register → login → create project → submit job → events → complete
- Auth flow: registration, login, token access, admin controls, single-tenant mode
- Worker lifecycle: state transitions, EventRelay to Redis + DB, cancel propagation
- Sandbox lifecycle: allocate → clone → run → push → teardown with StubSandboxBackend
- BYO runner: dispatch → workflow → HMAC feedback → timeout expiry
- Quota enforcement: concurrent/monthly/walltime/storage limits with DB seeding
- WebSocket streaming: auth, event relay→Redis→WS, event persistence, ordering
- PAT security: no-leak in responses/events, audit logging, vault roundtrip
- Error propagation: worker failures → API, sandbox errors → cleanup, validation → 422/404
- Package exports: all 6 P3 packages verified for __all__ completeness

## What's next

P2/P3/P4. Each milestone writes its plan to `docs/superpowers/plans/`, implements with TDD, and commits individually. Read the spec for section details.

## When implementing new milestones

- Follow existing patterns in the codebase. Read existing modules before writing new ones.
- New modules go in `e2e_agent/`. Tests go in `tests/test_<module>.py`.
- Use conftest.py fixtures when they fit. Add new fixtures there for reuse.
- Run `pytest -q` and `ruff check . && ruff format --check .` before committing.
- Import from existing modules — don't duplicate types or utilities.
