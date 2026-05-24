"""Event base envelope, concrete event subclasses (M1 subset), and the EventBus."""

from __future__ import annotations

import itertools
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

from ulid import ULID

from e2e_agent.policies import Redactor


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


@dataclass
class KnowledgeUpdated(Event):
    kind: str = ""
    keys_changed: list[str] = field(default_factory=list)


@dataclass
class IndexReady(Event):
    framework: str = ""
    monorepo_layout: str | None = None
    routes: int = 0
    components: int = 0
    endpoints: int = 0


@dataclass
class IndexerWarning(Event):
    file: str = ""
    reason: str = ""


@dataclass
class FlowDiscovered(Event):
    """Emitted when the Explorer discovers a new FlowSpec candidate (spec section 7.2)."""

    title: str = ""
    priority: str = ""
    route: str = ""


@dataclass
class FlowSkipped(Event):
    """Emitted when a candidate flow is deduped or filtered (spec section 7.2)."""

    route: str = ""
    reason: str = ""


@dataclass
class FlowsPlanned(Event):
    """Emitted when the Explorer finishes discovery (spec section 7.2)."""

    total_discovered: int = 0
    total_skipped: int = 0
    p0_count: int = 0
    p1_count: int = 0
    p2_count: int = 0
    routes_explored_pct: float = 0.0


@dataclass
class DraftStarted(Event):
    """Emitted when the Author begins drafting a spec (spec section 7.2)."""

    mode: str = "new"


@dataclass
class DraftCompleted(Event):
    """Emitted when the Author successfully produces a draft (spec section 7.2)."""

    path: str = ""
    selectors_count: int = 0
    assertions_count: int = 0


@dataclass
class DraftFailed(Event):
    """Emitted when the Author fails to produce a draft (spec section 7.2)."""

    reason: str = ""


@dataclass
class DraftValidationRun(Event):
    """Emitted after each validation attempt on a draft (spec section 5.2)."""

    attempt: int = 0
    typecheck_ok: bool = False
    lint_ok: bool = False


@dataclass
class TestRunStarted(Event):
    """Emitted before each Playwright test run (spec section 7.2)."""

    __test__ = False

    spec_path: str = ""


@dataclass
class TestRunCompleted(Event):
    """Emitted after each Playwright test run (spec section 7.2)."""

    __test__ = False

    spec_path: str = ""
    status: str = ""
    duration_ms: int = 0
    exit_code: int = 0


@dataclass
class FlakeCheckCompleted(Event):
    """Emitted after a flake check run (spec section 7.2)."""

    spec_path: str = ""
    runs: int = 0
    passed: int = 0


@dataclass
class FailureClassified(Event):
    """Emitted after failure classification (spec section 7.2)."""

    top_kind: str = ""
    top_confidence: float = 0.0
    total_classifications: int = 0
    screenshot_url: str | None = None
    fix_summary: str | None = None
    trace_url: str | None = None


@dataclass
class FilePatched(Event):
    """Emitted when the Debugger patches a spec file (spec section 7.2)."""

    path: str = ""
    description: str = ""


@dataclass
class FlowStarted(Event):
    """Emitted when a flow begins processing through Author -> Debugger (spec section 7.2)."""

    flow_title: str = ""
    priority: str = ""
    mode: str = "new"


@dataclass
class RepairStarted(Event):
    """Emitted when repair mode begins processing a target spec (spec section 5.3)."""

    spec_path: str = ""
    target_count: int = 0


@dataclass
class FlowCompleted(Event):
    """Emitted when a flow finishes with a RunReport (spec section 7.2)."""

    status: str = ""
    iterations: int = 0
    duration_ms: int = 0


@dataclass
class FlowAbandoned(Event):
    """Emitted when a flow ends without a RunReport (spec section 7.2)."""

    reason: str = ""


@dataclass
class FlowCancelled(Event):
    """Emitted when a flow is cancelled before processing (spec section 7.2)."""

    reason: str = ""


@dataclass
class BudgetWarning(Event):
    """Emitted when the soft budget cap is reached (spec section 4.6)."""

    tokens_used: int = 0
    tokens_limit: int = 0
    wall_seconds: float = 0.0
    wall_limit_s: float = 0.0


@dataclass
class BudgetExhausted(Event):
    """Emitted when the hard budget cap is reached (spec section 4.6)."""

    tokens_used: int = 0
    tokens_limit: int = 0
    wall_seconds: float = 0.0
    wall_limit_s: float = 0.0
    reason: str = ""


@dataclass
class ConfirmationRequired(Event):
    """Emitted when soft budget cap reached and interactive confirmation needed (spec §4.2)."""

    prompt: str = ""
    options: list[str] = field(default_factory=lambda: ["stop", "continue"])
    default: str = "stop"
    timeout_ms: int = 30_000


@dataclass
class ChoiceRequested(Event):
    """Emitted when the coordinator needs a human decision (spec section 6.3)."""

    choice_id: str = ""
    prompt: str = ""
    options: list[str] = field(default_factory=list)
    default: str = ""
    timeout_ms: int = 30_000
    context: str = ""


@dataclass
class ChoiceResolved(Event):
    """Emitted when a human choice is resolved by user, timeout, or default."""

    choice_id: str = ""
    selected: str = ""
    resolved_by: str = ""


@dataclass
class A11yReport(Event):
    """Emitted after a11y audit with axe-core results (spec section 7.2)."""

    violations: int = 0
    critical: int = 0
    link: str = ""


@dataclass
class VisualRegression(Event):
    """Emitted after visual baseline comparison (spec section 7.2)."""

    new: int = 0
    changed: int = 0
    link: str = ""


@dataclass
class LighthouseReport(Event):
    """Emitted after Lighthouse audit (spec section 7.2, off by default)."""

    summary: str = ""
    link: str = ""


@dataclass
class ScreencastFrame(Event):
    """Emitted per captured CDP screencast frame (spec section 7.2, subscribed only)."""

    page_id: str = ""
    jpeg_base64: str | None = None
    artifact_url: str | None = None
    width: int = 0
    height: int = 0
    timestamp_cdp: float = 0.0


@dataclass
class SandboxAllocated(Event):
    """Emitted when a sandbox is allocated for a job (spec §9.4 step 1)."""

    sandbox_id: str = ""
    region: str = ""


@dataclass
class SandboxReleased(Event):
    """Emitted when a sandbox is torn down after job completion (spec §9.4 step 8)."""

    sandbox_id: str = ""


@dataclass
class SandboxCrashed(Event):
    """Emitted when a sandbox is detected as crashed via heartbeat timeout (spec §9.7)."""

    sandbox_id: str = ""
    reason: str = ""


@dataclass
class PullRequestOpened(Event):
    """Emitted when a pull request is opened for job results (spec §9.4 step 7)."""

    url: str = ""
    number: int = 0


@dataclass
class FeedbackReceived(Event):
    """Emitted when a BYO runner callback delivers test results (spec §9.6)."""

    feedback_status: str = ""
    has_report: bool = False


@dataclass
class CostUpdate(Event):
    """Live cost ticker update, throttled to <= 1/s (spec §7.2, §10.3)."""

    total_usd: float = 0.0
    total_tokens: int = 0
    breakdown: dict[str, dict[str, float]] = field(default_factory=dict)


@dataclass
class FileDiff(Event):
    """Emitted when a diff between prior-green and current draft is available (spec §7.2)."""

    path: str = ""
    artifact_url: str = ""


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

    def emit_raw(
        self,
        level: Literal["debug", "info", "warn", "error"],
        subagent: Literal["coordinator", "explorer", "author", "debugger"] | None,
    ) -> Event:
        """Lightweight emitter used in tests — produces a bare Event."""
        return self.emit(
            Event(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent=subagent,
                timestamp=0.0,
                level=level,
            )
        )

    def _maybe_redact(self, event: Event) -> Event:
        if self._redactor is None:
            return event
        # Convert dataclass fields to a dict, redact, and rebuild a shallow copy.
        from dataclasses import fields, replace

        payload = {f.name: getattr(event, f.name) for f in fields(event)}
        redacted_payload = self._redactor.redact(payload)
        assert isinstance(redacted_payload, dict)
        return replace(event, **{k: v for k, v in redacted_payload.items() if k in payload})

    def _broadcast(self, event: Event) -> None:
        for sid, handler in list(self._subscribers.items()):
            try:
                handler(event)
            except Exception:
                logger.exception("subscriber %s raised; continuing", sid)
