# e2e_agent — Design Spec

**Date:** 2026-05-21
**Spec version:** 1.2 (validation revision)
**Status:** Approved for implementation planning
**Owner:** project author
**Runtime:** Python 3.11+ (uses `asyncio.TaskGroup`)

> **Reading guide.** Sections marked *normative* (1, 2, 4–11, 13) describe binding decisions for v1. Sections 3, 12, 14, 15 are *informative* (illustrative or future-looking).

### Table of Contents

1. Overview
2. Goals and Non-Goals
3. High-Level Architecture
4. Core Engine (Python library)
5. Subagents
6. Tool Surface
7. Event Protocol
8. Claude Code Skill Adapter
9. Web Service Backend
10. Web Service Frontend (Live Editor)
11. Security and Operational Concerns
12. Phasing
13. Risk Register
14. Open Questions and Future Work
15. Appendix

### Naming conventions used throughout

- `KnowledgeStore` is one word when referring to the component / class; spelled "the knowledge store" only in prose.
- "Web service" is lowercase except at sentence start; the FastAPI service is `e2e-agent-service`.
- "Subagent" is lowercase in prose; uppercase only in headings.

---

## 1. Overview

`e2e_agent` is an end-to-end test authoring agent for web applications. It takes any combination of:

- a natural-language description of a user flow,
- live exploration of the running app,
- static analysis of the application's source code (frontend + backend monorepo),

and produces a **green, flake-checked Playwright (TypeScript) test** through a self-correcting loop: the agent writes a test, runs it, observes failures (browser + CDP + screenshots), classifies them, applies a fix, and repeats until the test is reliably green — or it abandons the flow with classified diagnostics.

The agent ships with two surfaces backed by a shared Python core:

- **Claude Code skill** — invoked from the Claude Code CLI; runs locally against a developer's repo and machine.
- **Hosted web service** — a multi-tenant FastAPI service with a VS Code-style live editor UI where users register a project (git URL + PAT + base URL + credentials), submit jobs, watch the agent work in real time, and receive a Pull Request back on their repo.

The agent is built on the **Claude Agent SDK for Python** (`claude-agent-sdk-python`), using its in-process MCP tool model for native Python tools and supporting external stdio MCPs (Playwright MCP, Chrome DevTools MCP) where they add value.

---

## 2. Goals and Non-Goals

### Goals (v1)

1. Author Playwright/TypeScript E2E tests from NL + exploration + code analysis.
2. Self-correcting authoring loop (run → classify → fix → repeat) with hard budget/iteration caps.
3. First-class repair mode for tests that broke when the app changed.
4. Three test dimensions in v1: multiple viewports, visual regression, a11y assertions.
5. Configurable selector strategy per project; default = role/text/label with data-testid fallback.
6. Project-scoped, SHA-keyed KnowledgeStore that makes subsequent runs faster and cheaper.
7. Ship as both a Claude Code skill and a hosted web service from a shared Python core.
8. Open the result as a GitHub Pull Request from the hosted service.
9. Live editor experience (Monaco + CDP screencast + nested event timeline) in the hosted UI.
10. Improve test quality over time via the KnowledgeStore's learning loop (learned selectors, login recipes, flake notes).

### Non-Goals (v1)

- Other test frameworks (Cypress, Selenium, WebdriverIO).
- Other output languages (Python Playwright, Java, etc.).
- Authoring unit tests, contract tests, or load tests.
- Team workspaces, RBAC, or billing in the hosted service (deferred to v2).
- IDE plugin for VS Code/JetBrains (deferred; the skill covers the Claude Code path).
- **Mobile-app E2E** (deferred). Note: *mobile-web viewports* (responsive web at mobile widths) are in scope; native mobile-app testing is not.
- Automatic remediation of application bugs found during exploration (the agent reports them; humans fix them).
- Automatic update of visual baselines (humans approve baseline changes via PR review).

### Hard guardrails (binding)

- **The agent MUST NOT modify the application source code under test.** Writes are restricted by `PathPolicy` to the configured test directories + `.e2e-agent/`. Suggesting fixes to the app is acceptable as PR-body recommendations only.
- **The agent MUST NOT commit secrets to git.** `.env.e2e`, `auth_state/`, and `secrets/` are git-ignored by default; the skill verifies `.gitignore` on `init`.
- **The agent MUST NOT egress to non-allowlisted domains** when `NetworkPolicy.block_external_by_default=true` (default).

---

## 3. High-Level Architecture

```
                          ┌─────────────────────────────────────────────────────┐
                          │              e2e_agent core (Python lib)            │
                          │                                                     │
                          │  Coordinator (plain Python, deterministic)          │
                          │   ├── Indexer (framework detect + code summary)     │
                          │   ├── KnowledgeStore (3 layers, SHA-keyed)          │
                          │   ├── Subagents (Claude Agent SDK sessions)         │
                          │   │     - Explorer  → FlowSpec[] (streaming)        │
                          │   │     - Author    → DraftSpec (per flow)          │
                          │   │     - Debugger  → RunReport (self-corrects)     │
                          │   ├── Failure Classifier (deterministic + vision)   │
                          │   ├── Budgets + Cancellation + Checkpointing        │
                          │   └── Event Bus (typed, monotonic, redacted)        │
                          └─────────────────────────────────────────────────────┘
                                  ▲                              ▲
                                  │                              │
                  ┌───────────────┴─────────────┐ ┌──────────────┴───────────────┐
                  │ Skill adapter (local)       │ │ Web service adapter (cloud)  │
                  │  - SKILL.md instructions    │ │  - FastAPI + Postgres + Redis│
                  │  - `e2e-agent` CLI          │ │  - Sandbox (Firecracker)     │
                  │  - JSON-lines on stdout     │ │  - WebSocket event stream    │
                  │  - Writes specs into CWD    │ │  - PR open / branch push     │
                  │  - Local KnowledgeStore     │ │  - PAT vault, quotas, KMS    │
                  └─────────────────────────────┘ └──────────────┬───────────────┘
                                                                 │
                                                  ┌──────────────┴───────────────┐
                                                  │ Web frontend (React)         │
                                                  │  - Monaco (current spec)     │
                                                  │  - CDP screencast viewer     │
                                                  │  - Nested event timeline     │
                                                  │  - Diff / Artifacts / History│
                                                  └──────────────────────────────┘
```

### Data flow per job (high level)

1. Coordinator receives a `JobSpec` (mode = `run` | `repair` | `explore`) and a `ProjectConfig`.
2. Indexer builds (or loads cached) framework-aware summaries: routes, components, endpoints, schemas.
3. **Explorer** consumes (a) project summary, (b) NL prompt, (c) live browser observation; **streams** prioritized, deduped `FlowSpec`s.
4. **Coordinator** dispatches flows respecting the configured concurrency (default 3; **P1 forces 1**), enforcing per-flow budget reservations.
5. **Author** drafts a Playwright spec for one flow; runs `validation.typecheck` + `validation.lint` before handoff.
6. **Debugger** runs the draft. The deterministic **Failure Classifier** ingests Playwright JSON + CDP captures + stdout/stderr and returns top-3 labeled failure classes with confidence. If confidence is low, the classifier escalates to a single **vision** call. Debugger applies a fix, iterates until a 3-run flake check passes (green) or abandons with diagnostics.
7. Coordinator updates the KnowledgeStore with learned selectors, login recipes, and flake notes.
8. Adapters convert the event stream into chat updates (skill) or WebSocket frames (web service). In the hosted service the sandbox publishes to **Redis pubsub** on a channel `events:{job_id}`; API workers subscribe and fan out to WebSocket clients.
9. On completion: skill leaves files in the working tree; service commits to branch `e2e-agent/<job_id>`, opens a PR via the GitHub REST API using `templates/pr.md.j2`, and emits a `PullRequestOpened` event with the PR URL.

---

## 4. Core Engine (Python library)

### 4.1 Package layout

```
e2e_agent/                        # the installable Python package
├── pyproject.toml                # build, deps, entry points (e2e-agent CLI)
├── README.md
├── Dockerfile.sandbox            # sandbox image: Node 22 + Playwright + browsers + this CLI
├── e2e_agent/                    # the actual package
│   ├── __init__.py
│   ├── coordinator.py            # plain-Python orchestrator
│   ├── budgets.py                # per-subagent ledger, USD conversion, soft + hard caps
│   ├── classifier.py             # deterministic + optional vision escalation
│   ├── checkpoint.py             # resumable job state
│   ├── events.py                 # typed event dataclasses + bus + redaction
│   ├── types.py                  # shared dataclasses: JobSpec, RunContext, ProjectConfig, etc.
│   ├── knowledge/
│   │   ├── store.py              # SHA-keyed, optimistic-locked, migratable
│   │   ├── adapters/             # FileStore, SqliteStore, PostgresStore
│   │   ├── recipes.py            # cross-project framework recipes (read-only)
│   │   ├── schemas.py            # versioned schemas + migrator
│   │   └── editor_api.py         # human curation
│   ├── indexer/
│   │   ├── detect.py             # framework + monorepo detection
│   │   ├── routes.py    components.py    endpoints.py    schemas.py
│   │   ├── generic_dom.py        # fallback when framework not supported
│   │   └── incremental.py        # file-level SHA cache
│   ├── subagents/
│   │   ├── explorer.py    author.py    debugger.py
│   │   └── prompts/              # versioned prompt templates
│   ├── tools/                    # in-process MCP via @tool
│   │   ├── browser.py  cdp.py  source.py  existing_tests.py
│   │   ├── fs.py  playwright_runner.py  selectors.py
│   │   ├── vision.py  human.py  validation.py  audit.py
│   ├── runner/
│   │   ├── local.py              # used by the skill (and inside the sandbox)
│   │   ├── sandbox_server.py     # runs *inside* the sandbox; exposes the e2e-agent CLI
│   │   ├── sandbox_client.py     # used by the web service to orchestrate sandboxes
│   │   └── retry.py              # exponential backoff for API + sandbox
│   ├── telemetry.py              # OpenTelemetry export
│   ├── cli.py                    # `e2e-agent` entrypoint
│   ├── config.py                 # ProjectConfig schema (pydantic)
│   ├── templates/                # PR body template (Jinja2)
│   └── recipes/                  # YAML recipes shipped with the lib
├── service/                      # the web service (separate Python package, depends on e2e_agent)
│   ├── pyproject.toml
│   ├── app.py                    # FastAPI app
│   ├── api/                      # REST + WS routes
│   ├── workers/                  # job-dispatch workers (Dramatiq)
│   ├── orchestrator/             # sandbox lifecycle
│   ├── models/                   # SQLAlchemy models
│   ├── migrations/               # Alembic migrations
│   ├── auth/                     # email signup + PAT vault
│   ├── github/                   # PR creation, BYO callback verification
│   └── tests/
├── web/                          # the React frontend (separate, optional)
│   └── ...
└── tests/                        # e2e_agent's own pytest suite
```

### 4.2 Coordinator algorithm

```python
async def run_job(ctx: RunContext) -> JobResult:
    ctx.bus.emit(JobStarted(ctx.job_id))
    budget = ctx.budgets

    index = await indexer.build_or_load_incremental(ctx)
    ctx.bus.emit(IndexReady(framework=index.framework, routes=len(index.routes)))

    # Priority queue: dequeue order = (priority_rank, discovery_seq) so P0 flows run first
    flow_queue: asyncio.PriorityQueue[tuple[int, int, FlowSpec]] = asyncio.PriorityQueue(
        maxsize=2 * ctx.concurrency
    )
    discovery_counter = itertools.count()

    async def explore():
        try:
            async for flow in explorer.discover_stream(ctx, index):
                if ctx.cancelled: break
                if coverage.skip(flow, ctx.store) and not ctx.force_rerun:
                    ctx.bus.emit(FlowSkipped(flow, reason="already-green"))
                    continue
                flow = prioritize(flow, ctx)
                rank = {"p0": 0, "p1": 1, "p2": 2}[flow.priority]
                await flow_queue.put((rank, next(discovery_counter), flow))
        except Exception as e:
            ctx.bus.emit(JobFailed(reason="exploration_failed", error=str(e)))
            ctx.cancelled = True
        finally:
            await flow_queue.put((99, 0, _SENTINEL))

    async def process_flows():
        sem = asyncio.Semaphore(ctx.concurrency)
        async with asyncio.TaskGroup() as tg:
            while True:
                _, _, flow = await flow_queue.get()
                if flow is _SENTINEL: break
                if budget.exhausted_soft(): await ctx.confirm_overrun_or_stop()
                if ctx.cancelled: break
                tg.create_task(_run_one_flow(flow, ctx, sem))

    await asyncio.gather(explore(), process_flows())
    ctx.bus.emit(JobCompleted(ctx.results, budget.summary()))
    return ctx.build_result()
```

The Coordinator is deterministic Python; it does not invoke Claude. Job routing is too cost-sensitive and too repetitive to delegate to an LLM.

**Helpers referenced in the pseudocode (defined in this package):**

- `coverage.skip(flow, store)` — returns True when `(flow.route, flow.intent_hash)` is already green in the KnowledgeStore's `coverage_map` and the relevant source files haven't changed (SHA-keyed).
- `prioritize(flow, ctx)` — assigns or refines `flow.priority` using the rules in §5.1.
- `_run_one_flow(flow, ctx, sem)` — per-flow worker: acquires the semaphore, reserves the per-flow budget, runs Author then Debugger sequentially, persists results.
- `ctx.cancelled` — set by a SIGINT/SIGTERM handler (CLI) or by `POST /jobs/:id/cancel` (service); checked at flow boundaries and propagated to active `ClaudeSDKClient` streams via the SDK's cancellation token.
- `ctx.confirm_overrun_or_stop()` — emits `ConfirmationRequired`; in non-interactive runs (`--no-interactive` or service jobs lacking a connected client) falls back to a configured `on_soft_overrun` policy: `stop` (default), `continue_with_topup`, or `continue_unbounded` (forbidden by default).

**Backpressure:** `flow_queue` is bounded (default `maxsize=2 * concurrency`); `discover_stream` awaits on `put` so Explorer paces with Authors.

**Indexer error handling:** parser failures on individual files are logged + skipped (event `IndexerWarning`); a failure of the framework detector itself falls back to `generic_dom` with a warning. Total indexer failure aborts the job with `JobFailed{reason="indexer_unrecoverable"}`.

### 4.3 Subagent contracts

All contracts carry a `version` field and are migrated on read; older KnowledgeStore entries are not silently broken.

```python
SCHEMA_VERSION = 1

@dataclass
class FlowSpec:
    version: int = SCHEMA_VERSION
    id: str
    title: str
    start_url: str
    role: str | None
    priority: Literal["p0","p1","p2"]
    prerequisites: list[str]
    required_data: dict[str, Any]
    required_fixtures: list[str]
    must_assert: list[str]
    related_routes: list[str]
    related_files: list[str]
    estimated_tokens: int
    tags: list[str]
    human_hints: list[str] = field(default_factory=list)   # injected from UI

@dataclass
class DraftSpec:
    version: int = SCHEMA_VERSION
    path: str
    content: str
    imports: list[str]
    fixtures_used: list[str]
    page_object_deps: list[str]
    selectors_used: dict[str, str]                          # logical name → locator
    assertion_plan: list[str]

@dataclass
class RunReport:
    version: int = SCHEMA_VERSION
    flow_id: str
    test_id: str                                            # sha256("{flow.id}|{final_path}|{playwright_version}")[:16]
    status: Literal["green","flaky","red","abandoned"]
    iterations: int
    flake_runs_passed: int
    duration_ms: int
    playwright_version: str
    final_path: str | None
    failure: FailureSummary | None
    artifacts: RunArtifacts
    cost: BudgetUsage
    diff_vs_prior_green: str | None

@dataclass
class FailureSummary:
    classes: list[ClassifiedFailure]                        # top-3 with confidence ∈ [0,1]
    excerpt: str                                            # 1-3 line human-readable summary
    suggested_owner: Literal["test","app","infrastructure"]
    screenshot_url: str | None
    trace_url: str | None
    console_log_url: str | None
    network_log_url: str | None
    raw_report_url: str                                     # link to full playwright-report

@dataclass
class ClassifiedFailure:
    kind: FailureKind                                       # the 16-class enum (see §4.4)
    confidence: float
    rationale: str                                          # short why
    suggested_fix: Literal["selector_swap","add_wait","refresh_auth","none","escalate_human"]

@dataclass
class RunArtifacts:
    trace_zip_url: str | None
    video_url: str | None
    html_report_url: str | None
    screenshots: list[str]                                  # URLs
    har_url: str | None
    raw_logs_url: str | None

@dataclass
class BudgetUsage:
    tokens: dict[str, int]                                  # per subagent: explorer/author/debugger
    usd: dict[str, float]
    wall_seconds: float
    iterations: int                                         # Debugger only

@dataclass
class JobSpec:
    job_id: str
    mode: Literal["run","repair","explore"]
    prompt: str | None
    scope: list[str]                                        # route globs to constrain
    target_paths: list[str]                                 # repair-mode: spec(s) to repair
    force_rerun: bool = False

@dataclass
class ProjectConfig:
    version: int
    project_root: str
    test_dir: str
    base_url: str
    viewports: list[Viewport]
    selector_strategy: SelectorStrategy
    visual_regression: bool
    a11y: bool
    budgets: BudgetConfig
    auth_roles: list[AuthRole]
    credentials_env: str                                    # path to .env file (e.g., ".env.e2e")
    network_policy: NetworkPolicy
    runner: RunnerConfig                                    # {mode: managed|byo, ...}

@dataclass
class RunContext:
    job_id: str
    job: JobSpec
    config: ProjectConfig
    store: KnowledgeStore
    bus: EventBus
    budgets: Budget                                         # mutable usage ledger
    concurrency: int
    force_rerun: bool
    cancelled: bool                                         # set by signal/cancel-endpoint
    checkpoint: CheckpointWriter
    path_policy: PathPolicy
    network_policy: NetworkPolicy
    on_soft_overrun: Literal["stop","continue_with_topup","continue_unbounded"]
    results: list[RunReport] = field(default_factory=list)  # appended by _run_one_flow

    async def confirm_overrun_or_stop(self) -> None: ...    # see §4.2
    def build_result(self) -> JobResult: ...                # snapshot self.results + self.budgets

# Component types referenced by ProjectConfig

@dataclass
class Viewport:
    name: str                                               # "desktop" | "mobile" | custom
    width: int
    height: int
    device_scale_factor: float = 1.0
    is_mobile: bool = False

class SelectorStrategy(str, Enum):
    ROLE_TEXT_THEN_TESTID = "role_text_then_testid"         # default
    TESTID_STRICT = "testid_strict"
    CSS_FALLBACK = "css_fallback"

@dataclass
class BudgetConfig:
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
    name: str                                               # logical role: "user", "admin"
    login_recipe: str | None = None                         # recipe name or inline ref
    storage_state_path: str | None = None
    env_email: str | None = None                            # ENV var name holding the email
    env_password: str | None = None
    env_storage_state: str | None = None

@dataclass
class RunnerConfig:
    mode: Literal["managed","byo"] = "managed"
    workers: int = 1                                        # passed to playwright.config.ts at runtime; see §6.3
    headed: bool = False
    base_branch: str | None = None                          # default = repo default branch

class FailureKind(str, Enum):
    SELECTOR_NOT_FOUND = "selector_not_found"
    SELECTOR_AMBIGUOUS = "selector_ambiguous"
    SELECTOR_OBSOLETE  = "selector_obsolete"
    ROUTE_NOT_FOUND    = "route_not_found"
    NETWORK_FAILURE    = "network_failure"
    NETWORK_TIMEOUT    = "network_timeout"
    AUTH_INVALID       = "auth_invalid"
    PERMISSION_DENIED  = "permission_denied"
    TIMING             = "timing"
    TIMEOUT            = "timeout"
    ASSERTION_MISMATCH = "assertion_mismatch"
    COMPILE_ERROR      = "compile_error"
    BROWSER_CRASH      = "browser_crash"
    INFINITE_LOOP      = "infinite_loop"
    APP_ERROR          = "app_error"
    UNKNOWN            = "unknown"
```

**Field clarifications:**

- `FlowSpec.start_url` is **always absolute** at the FlowSpec level (combine `ProjectConfig.base_url` + route). The Author may write relative paths in the spec body.
- `FlowSpec.role` references a key in `ProjectConfig.auth_roles`; `None` means no auth required.
- `DraftSpec.selectors_used: dict[str, str]` maps a *logical name* (e.g., `"add_to_cart_button"`) to a *Playwright locator string* (the strategy preferred per `selector_strategy`). Where chained locators are needed, the value is the chained expression (e.g., `getByRole('button', { name: /add to cart/i }).first()`).
- `FlowSpec.priority` rubric: **P0** = login, signup, primary CTA on landing, checkout/payment, password reset; **P1** = secondary user goals (search, profile edit, settings); **P2** = edge cases, rare flows, marketing surfaces.

### 4.4 Failure classifier

**Sixteen classes** (`FailureKind` enum):

| Class | Signal source | Debugger-fixable? | Guidance |
|---|---|---|---|
| `selector_not_found` | Playwright `Locator` not found | yes | Re-resolve via DOM snapshot; alternate strategy |
| `selector_ambiguous` | strict-mode violation | yes | Disambiguate by role + accessible name |
| `selector_obsolete` | found via fallback, not learned | yes | Update `selector_map` in KnowledgeStore |
| `route_not_found` | navigation 404 | yes | Re-check route from indexer; auth flow may differ per role |
| `network_failure` | 4xx/5xx on critical request | partial | Inspect API; check auth; if app bug, abandon |
| `network_timeout` | network request timed out | yes | Increase `waitForResponse` timeout or retry |
| `auth_invalid` | unexpected redirect to login | yes | Refresh storage state via login recipe |
| `permission_denied` | CORS / blocked / mixed content | no | Surface; usually a `NetworkPolicy` issue |
| `timing` | action before element ready | yes | Insert `waitFor` |
| `timeout` | test exceeded its 5-min timeout | partial | Investigate slow assertion; only fix if not app-side |
| `assertion_mismatch` | expected vs actual differ | partial | If app behavior intentionally changed → update assertion (with comment); else surface |
| `compile_error` | tsc errored on the draft | yes | Author re-runs with feedback (special: Debugger does *not* run; bounces back to Author) |
| `browser_crash` | CDP target gone | yes (restart) | Restart browser; if recurrent → abandon |
| `infinite_loop` | same class persists 3+ iterations w/ no progress | n/a | Abandon flow with diagnostics |
| `app_error` | unhandled exception in console | no | Surface; not a test bug |
| `unknown` | classifier under threshold + vision inconclusive | n/a | Surface for human review |

> **`visual_regression` and `a11y_violation` are not failure classes** in this taxonomy. They are *audit results* produced by `audit.visual_baseline` and `audit.a11y_axe` and emitted as `VisualRegression` / `A11yReport` events. They never trigger Debugger fix loops; per the binding guardrails, visual baselines are human-approved and a11y violations are reported, not auto-fixed.

**Classifier behavior:**

- Returns top-3 with confidence ∈ [0,1].
- If `top.confidence < 0.5` OR `top.kind == "unknown"`, escalates to a single `vision.classify` call.
- **Vision model:** Claude Sonnet 4.6 (vision-capable), one-shot with the failure screenshot + the top-3 candidate labels. Capped at 1 vision call per failure; total vision spend is part of the per-flow budget.

**Learning loop:** when the Debugger applies a fix and the next iteration improves (different class OR resolution), the (classification, fix) pair is written to the KnowledgeStore: `selector_map` (for selector classes), `login_recipes` (for `auth_invalid`), `flaky_notes` (for transient `timing` / `network_timeout`). A "successful fix" requires *at least one subsequent iteration to pass or progress* — not just the flow eventually going green by accident.

### 4.5 KnowledgeStore

Three layers, read in order (later layers act as fallback for the previous):

1. **Per-project store** — SHA-keyed entries: `routes_index`, `selector_map`, `login_recipes`, `coverage_map`, `flaky_notes`, `code_summary`.
2. **User-scoped overrides** — manual curations and corrections (hosted service only in v1; schema = same as per-project, with `(user_id, project_id)` scope).
3. **Built-in recipes** — read-only YAML shipped with the lib (`recipes/`): `next-auth.yaml`, `nextauth-v5.yaml`, `stripe-checkout.yaml`, `auth0.yaml`, `clerk.yaml`, `supabase-auth.yaml`, etc. Recipes are versioned to library releases; users see only the recipe set bundled with their installed CLI/service version.

**Recipe selection.** The indexer's `detect.py` produces a `FrameworkFingerprint` from `package.json`, lockfile, config files (`next.config.*`, `vite.config.*`), and directory structure. Recipes declare a `match` block (e.g., `match: { dependencies: ["next-auth@>=4"] }`). At job start, the Coordinator evaluates all recipes against the fingerprint and loads the highest-scoring match per concern (auth, payment, file-upload, etc.). Recipes never auto-execute; they prime prompts and provide login templates.

**Adapters:**

- **FileStore / SqliteStore** for the skill (`.e2e-agent/knowledge.sqlite`).
- **PostgresStore** for the hosted service. Tenancy: every row carries `project_id`; row-level security policies enforce isolation. The `code_summary` column is encrypted with envelope encryption (KMS master + per-project data key); other columns are stored plaintext but the database itself uses at-rest encryption.

**Operational properties:**

- Schema versioning + migrator on read.
- Optimistic concurrency on writes via `(file_path, sha, version_counter)` triplet.
- LRU eviction beyond a configurable size budget (default 100 MB per project).
- TTL on cold `flaky_notes` (default 90 days unobserved).
- **Export format:** JSON dump conforming to `knowledge/schemas.py` v1; `e2e-agent kb export` (skill) and `GET /projects/:id/knowledge/export` (service) produce identical artifacts.

**Git defaults (skill):** `code_summary`, `selector_map`, `coverage_map` **committed** (sharable across teammates); `auth_state`, `secrets`, `jobs/` **git-ignored** via the auto-managed `.e2e-agent/.gitignore`.

**Privacy note:** committed `code_summary` may include excerpts of source code. The `init` step prints a one-time notice listing what gets committed, and the user may opt out via `--no-commit-summary` (sets `git_commit_summary: false` in config).

### 4.6 Budgets

Phase 1 runs with viewport-only dimensions, so the *single-dim* column applies. Phase 2 enables all three dimensions and uses the *all 3 dims* column.

| Budget | Default (single-dim) | Default (all 3 dims) | Hard / Soft | Per-subagent? |
|---|---|---|---|---|
| Tokens per job | 500,000 | 800,000 | soft @ 80%, hard @ 100% | yes |
| USD per job | computed | computed | soft @ config | yes |
| Wall time per job | 30 min | 45 min | hard | — |
| Iterations / flow | 8 | 10 | hard | Debugger |
| Concurrency | 3 (P1: **1**) | 3 | hard | — |
| Flake confirmation runs | 3 | 3 | — | — |
| Per-spec exec timeout | 5 min | 5 min | hard | — |

**Per-spec vs per-job timeouts.** The *per-spec exec timeout* (5 min) caps *one Playwright run*, not the whole job. The *per-job wall time* (30–45 min) caps the entire Coordinator pass. With the default per-job budget exhausted, in-flight specs are allowed to finish their *current* run before cancellation; new iterations are blocked.

**Per-subagent allocation.** Budgets are tracked per subagent; allocation follows ratios `explorer=0.20, author=0.35, debugger=0.45` of the per-flow reservation (Author and Debugger run within a flow; Explorer runs across the job). A subagent exceeding its slice triggers a soft cap event but does not immediately halt; the Coordinator may redistribute slack from sibling subagents if available.

**USD computation.** `usd = sum_over_calls(input_tokens × in_rate + output_tokens × out_rate)` per model. Model rates are loaded from `e2e_agent/pricing.yaml` (versioned with the library) and overridable via `ProjectConfig.budgets.pricing_overrides`.

**Cancellation propagation.** Soft caps emit `ConfirmationRequired`. Hard caps invoke `ClaudeSDKClient.cancel()` on every in-flight stream and set `ctx.cancelled=True`; the Coordinator then drains the `flow_queue` and emits `JobCompleted` with `status="partial"` or `JobFailed` depending on whether any flow finished.

### 4.7 Telemetry

OpenTelemetry spans per subagent invocation, per tool call, per test run. Attributes: `job_id`, `flow_id`, `iteration`, model, tokens, USD. On by default for self-hosted; opt-in for the hosted service.

### 4.8 Prompt caching, output compatibility, parallelism

**Prompt caching.** Each subagent's session uses Claude prompt caching deliberately:

- *Cache-stable prefix* (cached for the whole job): subagent system prompt + project summary (from the indexer) + selector map + login recipes excerpt. Cache key = `sha256(prompt_template@version || project_sha || subagent_role)`.
- *Per-flow prefix* (cached across iterations within one flow): the FlowSpec JSON.
- *Per-iteration suffix* (uncached): the latest tool results, failure classification, and Debugger feedback.

The system prompts are explicitly built with the `cache_control: {type: "ephemeral"}` markers at the prefix boundary. Cache hit rate is tracked as a budget-visibility metric.

**Output compatibility with user's repo.**

- Generated tests must pass under the user's `tsconfig.json` (including `strict: true`). The Author calls `validation.typecheck` against the user's tsconfig in P1+, not a vendored one.
- Generated tests must pass the user's ESLint config. `validation.lint` likewise uses the user's config. If the user has rules incompatible with Playwright idioms, the Author emits an `IndexerWarning`-style event suggesting either an `.eslintrc` override for `tests/` or a tweaked test style.

**Playwright concurrency vs. agent concurrency.** Two independent axes:

- *Agent flow concurrency* (`ProjectConfig.budgets.concurrency`, default 3): how many flows the Coordinator runs in parallel via subagent dispatch.
- *Playwright workers* (`ProjectConfig.runner.workers`, default 1): how many parallel processes Playwright spawns per `run` invocation.

They multiply: 3 flow-concurrency × 2 workers = up to 6 simultaneous browser instances. The agent forces `workers ≤ 2` by default to prevent runaway sandbox load; the sandbox's vCPU/RAM caps are sized for this. Users may override with explicit acknowledgement of cost.

---

## 5. Subagents

### 5.1 Explorer

**Role:** map the app to a deduped, prioritized list of `FlowSpec`s.

**Tools allowed:** `browser.*`, `cdp.*`, `source.{routes, components, endpoints, schemas, read, grep}`, `existing_tests.*`. Not allowed: `fs.write_spec`, `playwright_runner.*`.

**Strategy:**

1. Quick scan — derive candidate flows from routes + existing tests + NL prompt without launching the browser.
2. Live exploration — navigate, snapshot a11y tree + form schema + screenshots; extract real selector candidates.
3. Dedup against `coverage_map` (matches by `route + intent` hash).
4. Prioritize: P0 = critical user paths (login, checkout, signup, primary CTA), P1 = secondary flows, P2 = edge cases. Heuristic: routes referenced by top-N entry points + flows mentioned in `package.json` scripts.
5. Stream `FlowSpec`s as discovered (`discover_stream`) — Authors begin work before Explorer finishes.

**Stopping criteria** (configurable; defaults shown): explored ≥ 60% of routes OR ≥ 20 flows discovered OR per-Explorer budget exhausted. Whichever first.

### 5.2 Author

**Role:** for one `FlowSpec`, produce one `DraftSpec`.

**Tools allowed:** `source.{read, grep}`, `existing_tests.read`, `selectors.*`, `fs.{write_spec, diff}`, `validation.{typecheck, lint}`.

In **repair mode**, receives the existing broken spec + last failure classification, and returns a **unified diff** via `fs.diff` rather than a full rewrite, keeping PR diffs reviewable.

Output respects configured selector strategy, configured viewports, visual baselines (creates baselines on first run, asserts thereafter), and `@axe-core/playwright` a11y blocks when enabled.

**Fixture creation.** If the indexer's `existing_tests.conventions` finds no `tests/support/{auth,fixtures}.ts`, the Author scaffolds them on first use (writes via `fs.write_spec` with paths inside `test_dir`). Subsequent flows reuse them.

**Pre-handoff validation.** The Author MUST run `validation.typecheck` and `validation.lint` on the draft before returning. If either fails, the Author iterates on the draft within its own budget (max 3 attempts) before handing off; persistent failure surfaces as a `compile_error` to the Debugger flow, which bounces back rather than running tests.

**File location policy.** New specs live under `<test_dir>/<flow_group>/<flow_slug>.spec.ts` where `flow_group` is derived from the top-level route (`/checkout` → `checkout`). If a spec with that path already exists and mode is not `repair`, the Author's `fs.write_spec` call returns `ToolResult(ok=False, error_kind=FORBIDDEN, error="file_conflict")`; the Coordinator then emits `FlowAbandoned{reason="file_conflict"}`. (Note: `file_conflict` is a tool-level error, **not** a `FailureKind` — the Debugger never sees it.) Users can opt in via `--force-overwrite` on the CLI or job submit.

### 5.3 Debugger

**Role:** make one `DraftSpec` reliably green or abandon with classified diagnostics.

**Tools allowed:** `playwright_runner.*`, `cdp.*`, read-only `browser.*` (`snapshot`, `screenshot`, `wait`), `fs.{read, patch}` (patch-only), `selectors.resolve`, `audit.*`.

```python
for iteration in range(per_flow_budget.max_iterations):
    run = playwright_runner.run(draft.path)
    if run.status == "green":
        flake = run_flake_check(draft.path, runs=3)
        return _finalize(flake)
    classification = classifier.classify(run, cdp_capture)
    if classification.kind == "unknown" or classification.confidence < 0.5:
        classification = vision_classify(run.failure_screenshot)
    if classification.kind == "infinite_loop":
        return RunReport(status="abandoned", failure=...)
    fix = propose_fix(classification, draft, knowledge_store)
    draft = fs.patch(draft.path, fix.diff)
    knowledge_store.observe(classification, fix)
```

**Special handling:**

- `compile_error` short-circuits: Debugger does not invoke `playwright_runner.run`; emits a `FlowCompleted{status="needs_author_revision"}` event and the Coordinator re-dispatches the flow to Author with the compile errors as feedback (max 1 round-trip per flow).
- Visual regression results are reported as `VisualRegression` events, never auto-baselined.
- A11y violations are reported as `A11yReport` events; for known false positives, a targeted `disableRules` may be inserted with justification (configurable strictness).
- Viewport failures first try alternate selectors at the failing viewport before assuming an app bug.
- Flake check failing (test was green once, fails on 1 of 3 re-runs): the Debugger may continue *one additional* fix iteration to address the intermittency; if still flaky → `RunReport.status="flaky"` with diagnostics, not `green`.

---

## 6. Tool Surface

### 6.1 Uniform tool envelope

```python
from typing import Generic, TypeVar
T = TypeVar("T")

@dataclass
class ToolResult(Generic[T]):
    ok: bool
    value: T | None = None
    error: str | None = None
    error_kind: ErrorKind | None = None
    warnings: list[str] = field(default_factory=list)       # non-fatal issues worth surfacing
    duration_ms: int = 0
    correlation_id: str = ""
    tool_version: int = 1
    metadata: dict[str, Any] = field(default_factory=dict)  # tool-specific extras
```

`ErrorKind` enum:

| Kind | Meaning | Subagent guidance |
|---|---|---|
| `TIMEOUT` | tool exceeded its timeout | retry once with longer timeout, else surface |
| `NOT_FOUND` | resource (file, selector, route) not found | switch strategy |
| `FORBIDDEN` | policy violation (path / network) | do not retry; treat as bug-in-prompt |
| `TRANSIENT` | upstream blip (network, sandbox warming up) | retry with backoff (handled by `runner.retry`) |
| `INVALID` | malformed arguments | bug-in-prompt; surface |
| `UNKNOWN` | uncategorized | surface as `FailureKind.unknown` if it persists |

Every tool has a default timeout (5s for fs/source, 30s for browser, 60s for playwright_runner.run, 600s for the whole test exec). Tool-level retry of `TRANSIENT` is handled inside `runner.retry` (not at the subagent level).

### 6.2 Path and network policies

Attached to `RunContext`:

```python
@dataclass
class PathPolicy:
    project_root: Path
    test_dirs: list[Path]
    patchable_paths: list[Path]
    readable_paths: list[Path]
    deny_symlink_escape: bool = True

@dataclass
class NetworkPolicy:
    base_url: str
    allow_domains: list[str]                                # subdomain wildcards permitted
    deny_domains: list[str]                                 # explicit blocks (e.g., payments.live.example.com)
    block_external_by_default: bool = True
    dry_run_destructive: bool = False                       # see below
    destructive_methods: tuple[str, ...] = ("POST","PUT","PATCH","DELETE")
    destructive_path_allowlist: list[str] = field(default_factory=list)  # paths exempt from dry-run

@dataclass
class RedactionPolicy:
    redact_form_fills: bool = True
    redact_env_vars: bool = True
    redact_headers: list[str] = field(
        default_factory=lambda: ["authorization","cookie","x-api-key","x-auth-token"])
    extra_patterns: list[str] = field(default_factory=list) # user-provided regexes
```

**Destructive detection.** `dry_run_destructive=true` routes any HTTP request whose method is in `destructive_methods` AND whose URL path is **not** in `destructive_path_allowlist` to a Playwright `route().fulfill({status: 200, body: ""})` stub. The default is `false` (real requests); users opt in for production-pointing tests.

Enforced by `fs.*` and `source.*` (path policy) and by Playwright's `route()` interception inside the sandbox (network policy). The redaction policy is applied by the event bus middleware.

### 6.3 Tool groups

| Group | Tools |
|---|---|
| `browser.*` | `navigate`, `click`, `fill`, `press_key`, `select_option`, `snapshot` (condensed a11y tree + form schema), `screenshot` (artifact URL), `wait`, `evaluate` |
| `cdp.*` | `console`, `network`, `exceptions`, `perf`, `screencast_start`, `screencast_stop` |
| `source.*` | `routes`, `components`, `endpoints`, `schemas`, `read`, `grep` |
| `existing_tests.*` | `list`, `read`, `coverage`, `conventions` |
| `fs.*` | `write_spec` (path-scoped), `patch` (allowlist), `diff`, `read` |
| `playwright_runner.*` | `run`, `parse_result`, `update_snapshots` |
| `selectors.*` | `resolve`, `prefer_role`, `prefer_testid`, `score` |
| `vision.*` | `classify`, `describe` |
| `human.*` | `confirm`, `choose` (blocking with timeout + default) |
| `validation.*` | `typecheck`, `lint` |
| `audit.*` | `a11y_axe`, `visual_baseline`, `lighthouse` (off by default) |

Every tool is versioned (`tool_version`); subagent prompts pin versions; deprecations log a warning.

**Subagent × tool matrix** (✓ = allowed):

| Tool group | Coordinator (Python) | Explorer | Author | Debugger |
|---|---|---|---|---|
| `browser.*` (write ops) | — | ✓ | — | — |
| `browser.*` (read: snapshot, screenshot, wait) | — | ✓ | — | ✓ |
| `cdp.*` | — | ✓ | — | ✓ |
| `source.*` | (via indexer) | ✓ | ✓ (read, grep) | — |
| `existing_tests.*` | — | ✓ | ✓ (read, conventions) | — |
| `fs.write_spec` | — | — | ✓ | — |
| `fs.patch` | — | — | — | ✓ |
| `fs.diff` | — | — | ✓ | — |
| `fs.read` | — | — | ✓ | ✓ |
| `playwright_runner.*` | — | — | — | ✓ |
| `selectors.*` | — | ✓ | ✓ | ✓ (`resolve` only) |
| `vision.*` | (via classifier) | — | — | (via classifier) |
| `human.*` | ✓ | — | — | — |
| `validation.*` | — | — | ✓ | — |
| `audit.a11y_axe` | — | — | — | ✓ |
| `audit.visual_baseline` | — | — | — | ✓ |
| `audit.lighthouse` | — | — | — | ✓ (off by default) |

### 6.4 Permission model

```python
sdk_server = create_sdk_mcp_server(
    name="e2e-agent",
    version=__version__,
    tools=tools_for_role(role),                 # builds the @tool list for this subagent
)
options = ClaudeAgentOptions(
    mcp_servers={"e2e-agent": sdk_server},
    allowed_tools=[f"mcp__e2e-agent__{t.name}" for t in tools_for_role(role)],
    env={"CLAUDE_AGENT_SDK_CLIENT_APP": f"e2e-agent/{__version__}/{role}"},
)
```

`tools_for_role(role)` is defined in `e2e_agent/subagents/__init__.py` and returns the `@tool`-decorated callables matching the matrix above. A subagent literally cannot invoke tools outside its allow-list — enforced by the Claude Agent SDK.

---

## 7. Event Protocol

### 7.1 Base envelope

```python
@dataclass
class Event:
    schema_version: int = 1
    event_version: int = 1            # per concrete-event-type
    event_id: str                     # ULID
    seq: int                          # monotonic per job
    parent_event_id: str | None
    job_id: str
    flow_id: str | None
    subagent: Literal["coordinator","explorer","author","debugger"] | None
    timestamp: float
    level: Literal["debug","info","warn","error"]
```

### 7.2 Concrete events

| Group | Event | Key payload fields |
|---|---|---|
| Job | `JobQueued` | mode, project_id |
| | `JobStarted`, `JobPaused`, `JobResumed`, `JobCancelled`, `JobFailed` | status, reason |
| | `JobCompleted` | results: list[RunReport], cost: BudgetUsage |
| Lifecycle | `IndexReady` | framework, monorepo_layout, routes, components, endpoints |
| | `IndexerWarning` | file, reason |
| | `FlowDiscovered`, `FlowSkipped`, `FlowsPlanned` | flow / flows |
| | `FlowStarted`, `FlowCompleted`, `FlowAbandoned`, `FlowCancelled` | flow_id, status, report? |
| Subagent | `SubagentStarted`, `SubagentCompleted`, `SubagentFailed` | role, model, tokens, usd |
| | `ThinkingChunk` (debounced) | chunk |
| | `Step` (coarse progress) | label, of, total |
| Tools | `ToolCallStarted` | tool, version, args_redacted |
| | `ToolCallCompleted`, `ToolCallFailed` | result_envelope |
| Browser | `PageOpened`, `PageClosed` | page_id, url |
| | `NavigationStarted`, `NavigationCompleted` | page_id, from, to |
| | `BrowserAction` | high-level desc, page_id, viewport |
| | `ScreencastFrame` (subscribed only) | page_id, jpeg_base64 or artifact_url |
| | `NetworkRequest` | page_id, method, url, status, duration_ms |
| Files | `FileWriteRequested`, `FileWriteCompleted` | path |
| | `FilePatched`, `FileDiff` | path, artifact_url |
| Tests | `TestRunStarted`, `TestRunCompleted` | spec, status, duration_ms |
| | `FlakeCheckCompleted` | spec, runs, passed |
| Failures | `FailureClassified` | top: list[ClassifiedFailure] |
| Audit | `A11yReport` | violations: int, critical: int, link |
| | `VisualRegression` | new: int, changed: int, link |
| | `LighthouseReport` | summary, link |
| Budget | `BudgetWarning`, `BudgetExhausted` | per_subagent_usage |
| | `CostUpdate` (live ticker, throttled) | usd, tokens |
| Human gate | `ConfirmationRequired` | prompt, options, default, timeout_ms |
| | `ConfirmationResponse` | choice, by |
| Knowledge | `KnowledgeUpdated` | kind, keys_changed |
| Artifacts | `ArtifactAttached` | kind, url, ttl_s |
| Sandbox | `SandboxAllocated`, `SandboxReleased`, `SandboxCrashed` | sandbox_id, region |
| GitHub | `PullRequestOpened` | url, number |
| Stream | `EventStreamReset` | snapshot_url, new_seq |
| | `EventBatch` (replay convenience) | events: list[Event] |

All concrete events extend the base envelope from §7.1; the `payload` fields above are added as typed fields on each subclass.

**Flow-lifecycle event model.** `FlowCompleted` is emitted **once per flow** with `status ∈ {green, flaky, red, abandoned}` and an embedded `RunReport`. `FlowAbandoned` and `FlowCancelled` are **not** alternatives to `FlowCompleted` — they are emitted *only* when the flow ends without producing a `RunReport` (e.g., abandoned for `file_conflict`, `missing_credentials`, or job-level cancellation). This keeps the timeline deterministic: every started flow ends with exactly one of `FlowCompleted | FlowAbandoned | FlowCancelled`.

**Large payload handling.** Events whose payload exceeds the 32 KB limit (e.g., `JobCompleted` with many RunReports) replace the heavy fields with an `artifact_url` pointing to the full JSON in the object store; clients fetch on demand.

### 7.3 Streaming protocol

- **Seq allocation:** central per-job monotonic allocator (Postgres sequence in service, sqlite autoincrement in skill).
- **Transport:** WebSocket (web service), JSON-lines on stdout/stdin (skill CLI).
- **Resume:** client sends `Hello{last_seq}`; server replies with `EventBatch` or `EventStreamReset{snapshot_url}` if pruned.
- **Idempotency:** clients dedup on `event_id`.
- **Backpressure:** `ScreencastFrame` first, then `ThinkingChunk`; never drop state events.
- **Redaction:** middleware masks PII (form fills, env vars, headers); configurable per project.
- **Size:** payload bytes ≤ 32 KB; overflow uploaded to artifact store and replaced with `artifact_url`.
- **Versioning:** `event_version` per concrete event type; clients ignore unknowns gracefully.

---

## 8. Claude Code Skill Adapter

### 8.1 Layout and contract

```
.claude/skills/e2e-agent/
├── SKILL.md
├── examples/
```

`SKILL.md` tells Claude Code when to invoke the skill, how to gather inputs, how to invoke the CLI (`e2e-agent run --json-events ...`), how to surface a digest of events into chat, how to bridge `ConfirmationRequired` events to the user, and how to handle the final report. The skill calls the installed `e2e-agent` CLI — no nested Claude session.

### 8.2 CLI surface

The full surface is implemented across phases (see Section 12). Phase 1 ships `init`, `doctor`, `run`, `status`; remaining commands land in Phase 2.

```
e2e-agent init                  # scaffold .e2e-agent/config.yaml + Playwright project if absent
e2e-agent doctor                # diagnostics
e2e-agent run [--prompt ...] [--scope ...] [--dry-run] [--json-events] [--detach]
e2e-agent repair PATH [--json-events]
e2e-agent explore [--json-events]
e2e-agent status
e2e-agent resume JOB_ID
e2e-agent cancel JOB_ID
e2e-agent kb {list|show|edit|export|prune}
```

### 8.3 Exit codes

```
0   success                 (all flows green or acceptably flaky)
2   partial                 (some flows abandoned)
10  budget exhausted        (hard cap hit before completion)
20  user cancelled          (SIGINT / `cancel` / human-gate stop)
30  target unreachable      (base_url, sandbox, or CDP)
40  configuration error     (missing config, bad YAML, missing role creds)
50  authentication error    (Anthropic API key missing/invalid)
51  version mismatch        (skill expected a different CLI version)
60  internal error          (genuine crash — emits stderr.log path)
```

### 8.4 Bootstrap

`e2e-agent init` detects framework via the indexer; if Playwright is absent, **asks the user before installing** `@playwright/test`, `@axe-core/playwright`, and browser binaries. Use `--yes` to skip the prompt (intended for scripted setups). Scaffolds `playwright.config.ts` aligned with the framework's dev URL, writes `.e2e-agent/config.yaml`, sets `.e2e-agent/.gitignore` to commit `code_summary` + `selector_map` + `coverage_map` and ignore `auth_state/`, `secrets/`, `jobs/`, `.env.e2e`.

**CLI install path.** The CLI is distributed on PyPI; users install via `pipx install e2e-agent` (isolated venv, recommended) or `pip install e2e-agent --user`. The skill's `SKILL.md` checks for `e2e-agent --version` and surfaces a clear install hint if missing.

### 8.5 Credentials

Convention: `.env.e2e` (never committed). Per role: `E2E_<ROLE>_EMAIL` + `E2E_<ROLE>_PASSWORD`, or `E2E_<ROLE>_STORAGE_STATE` pointing at a JSON file.

**Missing credentials behavior.** When a FlowSpec specifies `role` but the corresponding env vars are missing, the Coordinator emits `FlowAbandoned{reason="missing_credentials"}` and continues with other flows; the job summary lists missing-credential flows separately so the user can fix and `resume` them.

### 8.6 Concurrency and detachment

`.e2e-agent/lock` prevents concurrent jobs in the same project. `--detach` (default for skill invocations) forks the CLI; the original process returns a `job_id` and the skill `tail`s the events log. `resume JOB_ID` reattaches via checkpoint + event log.

### 8.7 Chat digest

Surface to chat: `Step`, `FlowDiscovered`, `FlowCompleted`, `FlowAbandoned`, `TestRunCompleted`, `FailureClassified` (top label only), `BudgetWarning`, `ConfirmationRequired`, `JobCompleted`. Suppress (logged only): `ThinkingChunk`, `ScreencastFrame`, individual tool calls.

### 8.8 Privacy

Telemetry off by default; opt-in stored in `.e2e-agent/config.yaml`.

---

## 9. Web Service Backend

### 9.1 Stack

- **API:** FastAPI (async) + WebSocket
- **Job queue / workers:** Dramatiq (Redis broker). API enqueues `dispatch_job(job_id)`; workers allocate a sandbox and stream events back via Redis pubsub.
- **DB:** PostgreSQL with tables (indicative columns; see `service/models/` for canonical definitions):
  - `users(id, email, password_hash, mfa_secret, created_at, status, telemetry_opt_in)`
  - `pats(id, user_id, project_id, ciphertext, key_id, scope_validated, last_probed, expires_at)`
  - `projects(id, user_id, git_url, base_url, runner_mode, network_policy, redaction_policy, created_at)`
  - `jobs(id, project_id, mode, status, prompt, scope, force_rerun, sandbox_id, created_at, completed_at)`
  - `runs(id, job_id, flow_id, status, iterations, cost_tokens, cost_usd, final_path, started_at, completed_at)`
  - `flows(id, job_id, priority, role, route, intent_hash, payload_json)`
  - `events(id, job_id, seq, event_id, parent_event_id, type, payload_json, created_at)` — **partitioned weekly**, archived to S3 after 7 days, dropped from DB after 30
  - `knowledge_entries(project_id, kind, file_path, sha, version_counter, payload_json, encrypted)`
  - `artifacts_meta(id, job_id, kind, s3_key, sha256, size_bytes, content_type, retention_until)`
  - `cost_events(id, job_id, tokens, usd, sandbox_cpu_seconds, storage_bytes, recorded_at)`
  - `audit_log(id, actor_id, action, target_id, payload_json, created_at)` — retained 365 days
- **Cache / pubsub:** Redis (Dramatiq broker + `events:{job_id}` pubsub channels)
- **Object store:** S3-compatible — traces, videos, HTML reports, screenshots, screencast clips. Private bucket; signed URLs ≤ 15 min TTL.
- **Sandbox:** Firecracker microVM preferred (default per-job: 2 vCPU, 4 GB RAM, 8 GB ephemeral disk, no swap). Docker + gVisor fallback. Browsers pre-baked into the image. Per-VM cgroup limits enforce CPU/RAM caps; PID limit prevents fork bombs.
- **Auth:** email signup + per-project PAT (chosen design). Argon2id password hashing. Session cookies (HttpOnly, SameSite=Lax, 7-day rolling). Personal API keys for CI use, scoped per project, hashed at rest.

### 9.2 Endpoints

```
POST   /projects                            # body: git_url, pat, base_url, runner_mode
POST   /projects/:id/jobs                   # body: mode, prompt?, scope?
GET    /jobs/:id
GET    /jobs/:id/events?since=SEQ
WS     /jobs/:id/stream                     # short-lived JWT, scoped to job_id
POST   /jobs/:id/cancel
POST   /jobs/:id/resume
POST   /jobs/:id/pr                         # idempotent
POST   /jobs/:id/feedback                   # BYO-runner callback
GET    /jobs/:id/artifacts/:name            # signed URL redirect
GET    /admin/jobs/:id                      # operator
POST   /admin/jobs/:id/kill                 # operator
```

### 9.3 PAT handling

- **Required scopes** (fine-grained PAT, preferred): `Contents: read & write` (to push the branch) + `Pull requests: read & write` + `Metadata: read`. Classic PAT alternative: `repo` (broader; warned in UI). Scope validation runs at save:
  - **Classic PAT:** call `GET /user`; inspect the `X-OAuth-Scopes` response header. Broader-than-required scopes emit a warning; missing required scopes reject.
  - **Fine-grained PAT:** the `X-OAuth-Scopes` header is absent. Validation calls `GET /repos/:owner/:repo` (proves read), `POST /repos/:owner/:repo/git/refs` with a dry payload (probes write — interpret 403 as missing scope, 422 as scope-OK), and `POST /repos/:owner/:repo/pulls` similarly. Negative probes are non-mutating (refs use a fake SHA, PRs use `null` head). Failures map to per-scope error messages.
- **Envelope encryption:** KMS-managed master key + per-row data key (AES-GCM). Decryption only inside the sandbox via a short-lived signed token (≤ 5 min, scoped to `job_id`).
- **Rotation:** users can rotate via UI; old PAT invalidated immediately. Weekly background validity probe (`GET /user` with each PAT); revoked PATs trigger user notification and mark the PAT `invalid`.
- **No-leak guarantees:** PATs never appear in logs, events, error responses, or stack traces. The event-bus redaction middleware has a hard rule that ciphertext-only fields are never serialized.

### 9.4 Sandbox lifecycle

1. **Allocate** microVM (Firecracker) from a warm pool; emit `SandboxAllocated{sandbox_id, region}`.
2. **Mount** per-job tmpfs; copy the pre-baked Playwright image.
3. **Clone:** `git clone --depth=1 --branch <base_branch>` repo using decrypted PAT. `base_branch` defaults to the repo's default branch (queried via `GET /repos/:owner/:repo`); overridable via `ProjectConfig.runner.base_branch`.
4. **Decrypt** per-project credentials into sandbox env vars (`.env.e2e` is materialized inside the VM); redacted in event stream.
5. **Install:** `pnpm install --ignore-scripts` (or `npm ci --ignore-scripts`) with a 5-minute timeout.
6. **Run:** `e2e-agent run --json-events --detach` inside the VM; a sidecar tails `events.jsonl` and `PUBLISH`es each line to Redis channel `events:{job_id}`. API workers subscribed to that channel fan out to WebSocket clients.
7. **Complete:** create branch `e2e-agent/<job_id>`, push, open PR via GitHub REST API using `templates/pr.md.j2`. On branch conflict, append `-{n}` suffix and emit warning. Emit `PullRequestOpened{url, number}`.
8. **Tear down** microVM; retain artifacts (configurable retention; default 30 days).

**Localhost / private-network targets.** The sandbox cannot reach a user's `localhost`. For private targets, the user supplies one of:

- A public target URL (staging, preview env).
- A Cloudflare Tunnel or ngrok URL the user owns.
- A Vercel/Netlify preview URL.

Service config does **not** automate tunnel creation in v1; the `doctor` check verifies `base_url` reachability from a sandbox before job dispatch.

**Sandbox→API control plane.** Beyond the events channel, a per-job signed control socket (Unix domain socket inside the VM, forwarded over QUIC to the orchestrator) handles: human-gate replies, cancellation signals, and final commit/push acks. All control messages are signed with the per-job signing key.

### 9.5 Quotas, rate limits, abuse controls

- **2 concurrent jobs / user.** One job = one sandbox microVM. The *flow concurrency* (default 3) is internal to the sandbox and does **not** consume additional sandboxes; a single job with `concurrency=3` runs three parallel flows in one microVM.
- 4 hours wall-time / day
- 50 jobs / month
- 20 GB artifact storage / account (auto-prune oldest beyond cap)
- Per-IP rate limits on auth and project-create endpoints (default: 10 req/min auth, 5/hour project-create)
- Admin kill switch at `/admin/jobs/:id/kill`
- **Sandbox warm pool**: default size = `min(2 × peak_concurrent_jobs, 32)`; auto-scales between a `min` and `max` set by ops config.

### 9.6 BYO-runner mode

Project config sets `runner.mode: byo`. Service authors the spec, opens a PR including a workflow file that runs Playwright in the user's CI and POSTs the run report back to `/jobs/:id/feedback`. Debugger waits on feedback (timeout: 30 min default) to continue self-correction; otherwise the job is marked `awaiting_feedback`.

**Authentication of the callback.** The PR-workflow includes an HMAC-SHA256 signature header `X-E2E-Agent-Signature: t=<unix_ts>,v=<hex>` computed over the request body using a per-job 256-bit signing key delivered to the workflow as a GitHub Actions secret (the orchestrator creates the repo-scoped secret via the GitHub API when opening the PR). The API rejects callbacks where the signature is missing, the timestamp is older than 10 minutes, or the HMAC fails — preventing replay and impersonation.

### 9.7 Operational

- Heartbeat + reaper: sandbox emits heartbeats to Redis every 30s; orchestrator marks `crashed` after 90s silence.
- Idempotency keys on `POST /jobs/:id/pr` and `POST /projects`.
- Cost ledger: every job appends to `cost_events` (token + sandbox-CPU + storage usage). Foundation for future billing.
- Event log partitioning by week with cold archive after 7d.

### 9.8 Self-hosting

- `docker-compose.yml` for single-node self-host.
- Helm chart for k8s.
- `--single-tenant` mode that skips email auth and accepts a single API token from env.

---

## 10. Web Service Frontend (Live Editor)

> **Phase note.** This section describes the **Phase 4** end-state. Phase 3 ships only the *minimal UI* subset: project list, project detail, job submit form, and a text-only job timeline (no Monaco, no live screencast, no diff/history tabs, no inline hints). All §10.1.1 pages exist in P3; everything in §10.2 onward is P4.

### 10.1 Stack

- **Framework:** React 19 + TypeScript + Vite (esbuild for dev, Rollup for prod).
- **State:** Zustand for client state; TanStack Query for server state + WS sync.
- **Editor:** `@monaco-editor/react` — **lazy-loaded** on the live-editor route (Monaco's bundle is ≈ 3 MB; the dashboard does not load it).
- **Screencast viewer:** custom canvas-based renderer with a 3-second sliding buffer for stutter resilience.
- **Timeline:** virtualized list (react-virtual) with nested causality from `parent_event_id`.
- **Styling:** Tailwind + Radix UI primitives for accessible modals/menus.
- **Auth in SPA:** session cookie (HttpOnly) for browser; the SPA never sees the raw token. CSRF token sent in a header on mutating calls.
- **Routing:** React Router v7. Routes: `/` (project list), `/projects/:id` (project detail), `/jobs/:id` (live editor), `/jobs/:id/diff`, `/jobs/:id/artifacts`, `/jobs/:id/history`, `/settings`.
- **Error tracking:** Sentry (opt-in per user). Source maps uploaded on CI build.
- **Frontend testing:** dogfood — once skill is stable, generate the live editor's own E2E suite via `e2e_agent`. Plus Vitest for unit tests.

### 10.1.1 Pages outside the live editor

- **Project list** — cards with health badges (last job status, last job time), quick "Run again" / "Repair latest" buttons.
- **Project detail** — config viewer/editor for `ProjectConfig`, PAT rotation, credentials upload (file picker for storage-state JSON, masked inputs for env vars), recent jobs.
- **Job submit form** — NL prompt textarea, optional scope (route globs), role selector, mode (run / repair / explore), submit; previews estimated cost before submit.
- **Settings** — account, telemetry opt-in, API keys management.

### 10.2 Layout

```
┌──────────────────────────────────────────────────────────────────────────┐
│  Job header: status · cost ticker · elapsed · controls                   │
├───────────────────────────┬──────────────────────────────────────────────┤
│ Monaco                    │ Live browser (CDP screencast)                │
│   current spec            │   viewport switcher (desktop / mobile)       │
│   "agent owns this file"  │                                              │
├───────────────────────────┴──────────────────────────────────────────────┤
│ Tabs: Live · Diff · Artifacts · History                                  │
├──────────────────────────────────────────────────────────────────────────┤
│ Plain-language status line (from latest Step + active subagent)          │
├──────────────────────────────────────────────────────────────────────────┤
│ Nested event timeline (virtualized)                                      │
├──────────────────────────────────────────────────────────────────────────┤
│ Chat / human-gate panel · [Pause] [Cancel] [Top-up] [Skip flow]          │
└──────────────────────────────────────────────────────────────────────────┘
```

### 10.3 Real-time mechanics

- Monaco file binding: `FileWriteRequested` opens the file in agent-owned mode; `FilePatched` events apply decorations.
- Screencast: 10 FPS JPEG q=60; adaptive step-down to 5/2 FPS or "frame on action" fallback under bandwidth pressure. One viewport stream active at a time by default; explicit toggle to run both at 5 FPS each.
- Timeline: virtualized; nested by `parent_event_id`; filters by subagent / level / type.
- Cost ticker: `CostUpdate` events drive live $ readout with per-subagent breakdown on hover.
- Confirmations: `ConfirmationRequired` opens a modal; reply sent as `ConfirmationResponse`.

### 10.4 Diff and history

- **Diff tab:** side-by-side prior-green vs. current draft; mandatory for repair mode, available on demand for any spec.
- **History tab:** scrubber across the entire job timeline; clicking a moment freezes Monaco + screencast and highlights the relevant events.

### 10.5 Failure visualization

`FailureClassified` events render in the timeline with: top class badge + confidence, inline failure screenshot thumbnail (click → full size), one-line fix-attempt summary, "Open trace viewer" link.

### 10.6 Inline hints

The user can drop `// HINT: ...` comments on any line in Monaco; these are surfaced to the next Author iteration via the `human_hints` field on the FlowSpec.

### 10.7 Reconnect

WebSocket reconnect with exponential backoff and a "Reconnecting…" toast. On resume: `Hello{last_seq}` → `EventBatch` or `EventStreamReset` with snapshot URL.

### 10.8 Accessibility and theming

The live editor itself targets WCAG AA: full keyboard navigation, focus traps in modals, axe-clean on each release. Light, dark, and system themes; preference saved per user.

### 10.9 Project templates

Users can save a project configuration as a template and reuse across projects.

---

## 11. Security and Operational Concerns

- **Sandbox isolation:** Firecracker (preferred) or Docker + gVisor. No internet egress except network-policy allowlist. Browser binaries pre-baked. `--ignore-scripts` on package installs. Per-VM cgroups: 2 vCPU, 4 GB RAM, PID limit 1024, no swap.
- **PAT vault:** envelope encryption with KMS-managed master key. Scope validation at save. Weekly validity probe. PATs never serialized in logs/events.
- **WebSocket auth:** short-lived JWTs (≤ 10 min) scoped to a single `job_id`; refreshed via authenticated REST endpoint.
- **CSRF + per-IP rate limits** on mutating endpoints. SameSite=Lax session cookies.
- **PII redaction** middleware on the event bus (form fills, env vars, configured headers, user-provided regexes).
- **Object store:** private; access via signed URLs (≤ 15 min TTL).
- **Admin endpoints** behind a separate auth realm (mTLS preferred) and a separate IP allowlist.
- **Quotas** (v1 hard defaults documented in §9.5).
- **Audit log** of all admin actions and PAT mutations; retained 365 days.
- **KMS key rotation:** master keys rotated annually; old keys retained for decrypt-only for 1 year.
- **Secrets rotation policy:** API keys (personal + admin) max age 180 days; warning at 150 days; forced rotation at 180.
- **Supply chain:** SBOM generated on every release (cyclonedx-py for Python, syft for the sandbox image). Dependabot + Snyk for vulnerability scanning. Container images signed with cosign.
- **DR / backup:** Postgres point-in-time-recovery to 7 days; S3 versioned + cross-region replicated. Out of scope for v1 *design*; required before GA.
- **Incident response:** out of scope for spec; required before GA. Runbook templates linked in `docs/ops/`.

---

## 12. Phasing

### Phase 1 — Skill v0.1 (≈ 2–3 months)

- Core engine: Coordinator with `concurrency=1` (sequential by enforcement, even though §4.6 default is 3), Explorer, Author, Debugger
- Classifier: **6 classes** — `selector_not_found`, `selector_ambiguous`, `timing`, `timeout`, `assertion_mismatch`, `app_error`. No vision escalation.
- Indexer: Next.js + generic-DOM fallback
- KnowledgeStore: sqlite file-backed; skill commit defaults
- Tools: `browser.*`, `cdp.*` subset (console + network + exceptions), `source.*`, `existing_tests.*`, `fs.*`, `playwright_runner.*`, `selectors.*`, **`validation.*`** (typecheck + lint), **`human.confirm`** (needed for soft-cap UX)
- CLI: `init`, `doctor`, `run`, `status`
- Skill: `SKILL.md` + chat digest
- Dimensions: multiple viewports yes; visual + a11y **off by default** (the `audit.*` and `vision.*` tool modules are absent in P1; any subagent prompt referencing them is wrong-by-construction and the tool registry rejects the call at startup, not at runtime)
- Budgets (single-dim defaults), event protocol, redaction middleware

**Success metrics:**

- Authors green tests for ≥ 3 sample open-source apps (e.g., Next.js commerce demo, Remix Indie Stack, Vite SPA) from NL prompts.
- ≥ 70% of generated tests pass an internal review for usefulness (non-trivial assertions, sensible selectors).
- p50 cost / flow ≤ $0.20 USD (excluding vision, which isn't enabled).
- p95 wall time / flow ≤ 5 minutes.
- Dogfood survey: ≥ 4/5 from internal users on "would use again".

### Phase 2 — Skill v1 (≈ 2 months)

- Repair mode, full **16-class** classifier with vision escalation (Claude Sonnet 4.6)
- All 3 dimensions on by default (viewport + visual + a11y)
- Parallel flows (concurrency = 3)
- CDP screencast (local capture, prepared for web)
- Cross-project recipes layer (NextAuth, Stripe, Auth0, Clerk, Supabase)
- KnowledgeStore curation CLI (`e2e-agent kb …`)
- Resume + checkpoint
- `human.choose` tool (in addition to P1's `human.confirm`)
- Audit tools (`audit.a11y_axe`, `audit.visual_baseline`); `audit.lighthouse` off by default
- Indexer: Remix, React Router, SvelteKit, Vite-SPA

**Success metrics:**

- Repair mode green-rate ≥ 60% within budget on broken-spec corpus (curated 50 specs).
- Test maintenance time reduced ≥ 40% measured on a real codebase compared to manual fix.
- p50 cost / flow ≤ $0.40 USD (all dimensions enabled, vision in budget).
- Knowledge store hit rate ≥ 50% on second-run-of-same-project.

### Phase 3 — Web service backend + minimal UI (≈ 2–3 months)

- FastAPI + Postgres + Redis + S3
- Dramatiq workers for job dispatch
- Sandbox runner (Firecracker preferred, Docker + gVisor fallback)
- Email auth (Argon2id) + per-project PAT with envelope encryption + KMS rotation
- Endpoints: `POST /projects`, `/jobs`, WS stream, PR creation (idempotent), `/jobs/:id/feedback` (HMAC-verified BYO callback)
- Quotas, admin kill switch, heartbeat reaper, audit log
- **Minimal UI**: project list, project detail, job submit form, job detail with timeline (no Monaco, no live screencast — text only)
- BYO-runner mode v1
- Self-host: `docker-compose.yml` + Helm chart

**Success metrics:**

- Beta user can register, point at their repo, submit a job, and merge the PR in ≤ 10 minutes elapsed.
- p99 API latency ≤ 300 ms on read endpoints.
- Zero PAT or secret leaks in security audit.
- 99.5% job-dispatch success rate (excluding user-target unreachability).

### Phase 4 — Live editor (≈ 2 months)

- Monaco editor binding (lazy-loaded) + CDP screencast streamer + nested timeline + diff view + artifacts panel + history scrubber + plain-language status + run controls + project templates + inline `// HINT:` comments fed back to FlowSpec.human_hints
- Adaptive bandwidth, reconnect resume, accessibility AA, dark mode, Sentry error tracking

**Success metrics:**

- ≥ 4/5 user-rated editor experience among beta users.
- Bandwidth ≤ 250 KB/s sustained on 5 Mbps uplink without quality step-down.
- Editor a11y: axe-clean on every release.
- Monaco bundle does not load on non-editor routes (verified via Lighthouse).

---

## 13. Risk Register

| Risk | Severity | Mitigation |
|---|---|---|
| Self-correcting loop burns runaway cost | High | Soft + hard budgets per subagent, cancellation propagation, `infinite_loop` class → abandon |
| Test execution destroys production data | High | `NetworkPolicy.dry_run_destructive`, allowlist + deny_domains, default `block_external`, target-URL reachability check before dispatch, PR template warns reviewer when run touched production |
| Sandbox escape via malicious repos | High | Firecracker, `--ignore-scripts`, no default egress, ephemeral fs, PID + RAM + CPU caps |
| PAT theft if DB compromised | High | KMS-rooted envelope encryption, weekly validity probe, audit log, no plaintext in logs |
| Visual baselines become noise generators | High | Off by default in P1; later: env-pinned snapshots, masked regions, human-approved updates |
| KnowledgeStore leaks sensitive code via committed `code_summary` | Medium | `init`-time notice + `--no-commit-summary` opt-out; recipes ship empty; redaction patterns configurable |
| Indexer parsers fall behind framework versions | Medium | `detect.py` reports framework version; version-specific parsers + generic-DOM fallback; CI matrix against current+previous major of each framework |
| Generated tests pass review but are low-value | Medium | Coverage map + prioritization + human-review hints in PR template; survey loop |
| Anthropic API rate limits / 529s | Medium | Per-org rate-limit awareness, exponential backoff with jitter, surface as `BudgetWarning`; cancellation friendly |
| Vision classification cost spikes | Medium | Capped at 1 vision call per failure; vision spend counted against per-flow budget; opt-out via config |
| GitHub API rate limits during PR creation | Medium | Per-installation queue + retry; backpressure on simultaneous PR opens; surface as event |
| Selector decay over time | Medium | `selector_map` versioning + Debugger learning loop; periodic re-validation in repair mode |
| Live editor bandwidth on poor networks | Medium | Adaptive FPS / quality, action-frame-only fallback |
| Indexer fails on unusual project layouts | Medium | Generic-DOM fallback; clear "framework not supported" diagnostic in `doctor` |
| Generated tests don't compose with team's existing test infra | Medium | `existing_tests.conventions` extracts fixture / page-object patterns; Author reuses them; PR template asks reviewer to confirm convention match |
| Sandbox warm-pool exhaustion under load | Medium | Auto-scale up to `max` cap; queue jobs with surfaced wait estimate; admin alert at 80% utilization |
| Playwright browser-binary version skew between sandbox image and user's `@playwright/test` | Medium | Sandbox runs `npx playwright install --with-deps` on demand if user's pin differs from baked version; report skew in `doctor` |
| User repo's strict ESLint / TS config rejects generated specs | Medium | Author runs `validation.{typecheck, lint}` pre-handoff using the user's config; Debugger gets `compile_error` to iterate on; PR template asks reviewer to confirm style match |
| User pastes broad-scope PAT despite scope check | Low | Validate at save; warn + offer to recreate; refuse classic PATs with `admin:*` scopes |

---

## 14. Open Questions and Future Work

- **GitHub App** instead of PATs (better UX, narrower scope, easier rotation) — deferred to post-v1.
- **Team workspaces** with RBAC and shared projects — deferred to v2.
- **Billing** wiring on the cost ledger — deferred.
- **IDE plugins** for VS Code / JetBrains — deferred.
- **Other frameworks** beyond top 5 (Vue, Astro, Angular, Solid) — deferred; generic-DOM covers the gap.
- **Cypress / Selenium** output adapters — deferred.
- **Playwright `python` output** — deferred.
- **GitHub webhook ingress** for "test broke after push → auto-repair" — deferred.
- **SPAs with client-only routing.** When routes aren't in source files (e.g., dynamically registered via React Router config or runtime config-fetched), the Explorer falls back to live-browser navigation to discover routes. Quality of route inventory will degrade; flagged as open question for v2 (potentially: ship a small runtime hook the user installs into their app).
- **Feature flags / A-B testing.** v1 assumes the production-default variant. Open question: how to test multiple variants without combinatorial explosion. Likely v2 feature: explicit `variants` matrix in `ProjectConfig`.
- **Apps with significant race conditions / timing-dependent UX.** Today the agent inserts `waitFor`s reactively. Open question: detect and warn about race-prone flows in Explorer, propose architectural fixes rather than test workarounds.
- **Cross-account team sharing of KnowledgeStore.** Could share learned selectors across companies via anonymized recipes. Privacy / opt-in design TBD.
- **i18n / multi-language apps.** Selectors by visible text break when the app's locale differs from the assumption. Open question: should the agent detect locale at exploration time and pin assertions to non-text selectors? Likely v2: per-locale FlowSpec variants.
- **Compliance frameworks** (SOC 2, GDPR, ISO 27001). Out of scope for this design; required before commercial GA.

---

## 15. Appendix

### 15.1 Key dependencies

- `claude-agent-sdk` (Python) — agent loop, tool registry, MCP integration.
- `playwright` (Python) — browser control inside the agent (drives Chromium + WebKit + Firefox per `ProjectConfig`).
- `@playwright/test`, `@axe-core/playwright` — output runtime (Playwright binaries are large; the sandbox image pre-installs them, the skill prompts the user before installing).
- `fastapi`, `uvicorn`, `sqlalchemy`, `alembic`, `asyncpg`, `redis`, `dramatiq`, `boto3` — web service.
- `pydantic` v2 — config and contract validation.
- `opentelemetry-sdk` — telemetry export.
- `cryptography` (Fernet/AES-GCM), KMS SDK — envelope encryption.
- `monaco-editor`, `@monaco-editor/react`, `React 19`, `Vite`, `Tailwind`, `zustand`, `@tanstack/react-query`, `react-router` v7, `radix-ui`, `sentry-react` — frontend.

### 15.2 References

- Claude Agent SDK for Python: https://github.com/anthropics/claude-agent-sdk-python
- Claude Agent SDK demos: https://github.com/anthropics/claude-agent-sdk-demos
- Playwright docs: https://playwright.dev
- `@axe-core/playwright`: https://github.com/dequelabs/axe-core-npm
- Anthropic API pricing: https://www.anthropic.com/pricing
- GitHub fine-grained PATs: https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens
- Anthropic prompt caching: https://docs.claude.com/en/docs/build-with-claude/prompt-caching

### 15.3 Glossary

- **FlowSpec** — typed description of a candidate test flow (priority, role, route, intent, prerequisites).
- **DraftSpec** — Author's output: a Playwright spec file (path + content + metadata).
- **RunReport** — Debugger's output: status, iterations, artifacts, classified failure (if any).
- **KnowledgeStore** — per-project, SHA-keyed cache + learned heuristics + cross-project recipes.
- **Recipe** — cross-project, framework-specific pattern (e.g., `next-auth.yaml`); read-only, shipped with the library.
- **Sandbox** — per-job microVM running the agent + Playwright against the user's app.
- **BYO-runner** — mode where the user runs tests in their own CI; service receives feedback via HMAC-signed callback.
- **ProjectConfig** — the per-project `.e2e-agent/config.yaml` document; mirrored in the service `projects` table.
- **RunContext** — the runtime object threading config, budgets, store, bus, policies, and cancellation token through the Coordinator and subagents.
- **Subagent** — one of Explorer / Author / Debugger; each is a `ClaudeSDKClient` session with scoped tools and a typed output contract.
- **Coordinator** — deterministic Python orchestrator that dispatches subagents per flow; not an LLM.
- **Vision escalation** — single Claude Sonnet 4.6 call on a failure screenshot when the deterministic classifier's confidence is below threshold.
- **Audit result** — `VisualRegression` / `A11yReport` / `LighthouseReport` events emitted by `audit.*` tools; not failure classes, not Debugger-fixable.
- **ToolResult** — uniform envelope returned by every `@tool` (`ok`, `value`, `error`, `error_kind`, `warnings`, `duration_ms`, `correlation_id`, `tool_version`, `metadata`).
- **FailureKind** — 16-value enum classifying test failures (§4.4); excludes `visual_regression` and `a11y_violation` (those are audit results).
- **PathPolicy / NetworkPolicy / RedactionPolicy** — three policy objects on `RunContext` that constrain file writes, network egress, and event-bus PII handling respectively (§6.2).
- **Event** — base envelope (§7.1) with `event_id`, `seq`, `parent_event_id`, `job_id`, `flow_id`, `subagent`, `level`; concrete events add typed payload fields per §7.2.
