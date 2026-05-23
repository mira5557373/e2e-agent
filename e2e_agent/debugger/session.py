"""DebuggerSession: orchestrates the self-correcting loop (spec section 5.3)."""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable

from e2e_agent.audit.a11y import extract_axe_json, parse_axe_results
from e2e_agent.audit.types import A11yResult, AuditSummary, VisualResult
from e2e_agent.audit.visual import parse_visual_output
from e2e_agent.debugger.classifier import classify
from e2e_agent.debugger.flake import run_flake_check
from e2e_agent.debugger.observe import observe_fix
from e2e_agent.debugger.progress import is_infinite_loop
from e2e_agent.debugger.proposer import propose_fix
from e2e_agent.debugger.types import (
    DebuggerConfig,
    DebuggerResult,
    FixProposal,
    FlakeResult,
    IterationRecord,
    RunResult,
)
from e2e_agent.debugger.vision import VisionClassifier, should_escalate_to_vision
from e2e_agent.enums import FailureKind
from e2e_agent.events import (
    A11yReport,
    EventBus,
    FailureClassified,
    FilePatched,
    FlakeCheckCompleted,
    TestRunCompleted,
    TestRunStarted,
    VisualRegression,
)
from e2e_agent.knowledge.store import KnowledgeStore
from e2e_agent.types import ClassifiedFailure


class DebuggerSession:
    def __init__(
        self,
        config: DebuggerConfig,
        bus: EventBus,
        *,
        runner: Callable[[str, str], Awaitable[RunResult]],
        store: KnowledgeStore | None = None,
        vision: VisionClassifier | None = None,
    ) -> None:
        self._config = config
        self._bus = bus
        self._runner = runner
        self._store = store
        self._vision = vision
        self._vision_used: bool = False

    async def debug_flow(
        self,
        spec_path: str,
        spec_content: str,
        flow_id: str,
        *,
        compile_errors: list[str] | None = None,
    ) -> DebuggerResult:
        start_time = time.monotonic()
        self._vision_used = False

        if compile_errors:
            return DebuggerResult(
                ok=False,
                status="abandoned",
                iterations=0,
                compile_error=True,
                abandon_reason="compile_error",
                duration_ms=0,
            )

        content = spec_content
        history: list[IterationRecord] = []
        prev_classification: ClassifiedFailure | None = None
        prev_fix: FixProposal | None = None

        for i in range(self._config.max_iterations):
            self._emit_run_started(flow_id, spec_path)
            run = await self._runner(spec_path, content)
            self._emit_run_completed(flow_id, spec_path, run)

            record = IterationRecord(iteration=i, run_result=run)

            if run.status == "passed":
                if prev_classification is not None and prev_fix is not None:
                    observe_fix(prev_classification, prev_fix, run, None, self._store, spec_path)
                history.append(record)
                flake_result = await self._run_flake_check(flow_id, spec_path, content)
                if flake_result.passed == flake_result.total_runs:
                    audit = self._maybe_audit(flow_id, history)
                    return self._finalize_green(
                        spec_path, content, history, flake_result.passed, start_time, audit
                    )
                flake_fix_result = await self._attempt_flake_fix(
                    flow_id, spec_path, content, flake_result, history, start_time
                )
                if flake_fix_result is not None:
                    return flake_fix_result
                # Classify the flake failure for the summary
                flake_classifications: list[ClassifiedFailure] = []
                if flake_result.failed_results:
                    flake_classifications = classify(flake_result.failed_results[0])
                return self._finalize_flaky(
                    spec_path,
                    content,
                    history,
                    flake_result.passed,
                    start_time,
                    flake_classifications,
                )

            classifications = classify(run)
            top = classifications[0] if classifications else None
            record.classification = top

            if (
                top is not None
                and self._vision is not None
                and not self._vision_used
                and should_escalate_to_vision(top)
            ):
                self._vision_used = True
                screenshot_bytes = self._get_screenshot_bytes(run)
                vision_result = await self._vision.classify(screenshot_bytes, classifications)
                if vision_result.kind != FailureKind.UNKNOWN:
                    top = vision_result
                    record.classification = top
                    classifications = [top] + [c for c in classifications if c.kind != top.kind]

            if top is not None:
                self._emit_failure_classified(flow_id, top, len(classifications))

            if prev_classification is not None and prev_fix is not None and top is not None:
                observe_fix(prev_classification, prev_fix, run, top, self._store, spec_path)

            if is_infinite_loop(history + [record]):
                history.append(record)
                return self._finalize_abandoned(
                    spec_path,
                    content,
                    history,
                    classifications,
                    "infinite_loop",
                    start_time,
                )

            if top is not None and top.kind != FailureKind.UNKNOWN:
                fix = propose_fix(top, content, spec_path)
                if fix.diff:
                    content = fix.patched_content
                    record.fix_applied = fix
                    self._emit_file_patched(flow_id, spec_path, fix.description)
                prev_classification = top
                prev_fix = fix if fix.diff else None
            else:
                prev_classification = top
                prev_fix = None

            history.append(record)

        return self._finalize_red(
            spec_path,
            content,
            history,
            classify(history[-1].run_result) if history else [],
            start_time,
        )

    @staticmethod
    def _get_screenshot_bytes(run: RunResult) -> bytes:
        if run.screenshot_paths:
            try:
                with open(run.screenshot_paths[0], "rb") as f:
                    return f.read()
            except OSError:
                pass
        return b""

    async def _run_flake_check(self, flow_id: str, spec_path: str, content: str) -> FlakeResult:
        result = await run_flake_check(
            self._runner, spec_path, content, runs=self._config.flake_runs
        )
        self._emit_flake_check(flow_id, spec_path, result)
        return result

    async def _attempt_flake_fix(
        self,
        flow_id: str,
        spec_path: str,
        content: str,
        flake_result: FlakeResult,
        history: list[IterationRecord],
        start_time: float,
    ) -> DebuggerResult | None:
        if not flake_result.failed_results:
            return None
        fail_run = flake_result.failed_results[0]
        classifications = classify(fail_run)
        if not classifications:
            return None
        top = classifications[0]
        fix = propose_fix(top, content, spec_path)
        if not fix.diff:
            return None
        content = fix.patched_content

        self._emit_run_started(flow_id, spec_path)
        recheck_run = await self._runner(spec_path, content)
        self._emit_run_completed(flow_id, spec_path, recheck_run)

        if recheck_run.status != "passed":
            return None

        recheck_flake = await self._run_flake_check(flow_id, spec_path, content)
        if recheck_flake.passed == recheck_flake.total_runs:
            audit = self._maybe_audit(flow_id, history)
            return self._finalize_green(
                spec_path, content, history, recheck_flake.passed, start_time, audit
            )
        return None

    def _finalize_green(
        self,
        spec_path: str,
        content: str,
        history: list[IterationRecord],
        flake_passed: int,
        start_time: float,
        audit_results: AuditSummary | None = None,
    ) -> DebuggerResult:
        elapsed = int((time.monotonic() - start_time) * 1000)
        return DebuggerResult(
            ok=True,
            status="green",
            iterations=len(history),
            flake_runs_passed=flake_passed,
            final_content=content,
            final_path=spec_path,
            iteration_history=history,
            duration_ms=elapsed,
            audit_results=audit_results,
        )

    def _finalize_flaky(
        self,
        spec_path: str,
        content: str,
        history: list[IterationRecord],
        flake_passed: int,
        start_time: float,
        classifications: list[ClassifiedFailure] | None = None,
    ) -> DebuggerResult:
        elapsed = int((time.monotonic() - start_time) * 1000)
        failure_summary = classifications or []
        if not failure_summary:
            for rec in reversed(history):
                if rec.classification is not None:
                    failure_summary = [rec.classification]
                    break
        return DebuggerResult(
            ok=False,
            status="flaky",
            iterations=len(history),
            flake_runs_passed=flake_passed,
            final_content=content,
            final_path=spec_path,
            failure_summary=failure_summary,
            iteration_history=history,
            duration_ms=elapsed,
        )

    def _finalize_red(
        self,
        spec_path: str,
        content: str,
        history: list[IterationRecord],
        classifications: list[ClassifiedFailure],
        start_time: float,
    ) -> DebuggerResult:
        elapsed = int((time.monotonic() - start_time) * 1000)
        return DebuggerResult(
            ok=False,
            status="red",
            iterations=len(history),
            final_content=content,
            final_path=spec_path,
            failure_summary=classifications,
            iteration_history=history,
            abandon_reason="max_iterations_exhausted",
            duration_ms=elapsed,
        )

    def _finalize_abandoned(
        self,
        spec_path: str,
        content: str,
        history: list[IterationRecord],
        classifications: list[ClassifiedFailure],
        reason: str,
        start_time: float,
    ) -> DebuggerResult:
        elapsed = int((time.monotonic() - start_time) * 1000)
        return DebuggerResult(
            ok=False,
            status="abandoned",
            iterations=len(history),
            final_content=content,
            final_path=spec_path,
            failure_summary=classifications,
            iteration_history=history,
            abandon_reason=reason,
            duration_ms=elapsed,
        )

    def _maybe_audit(self, flow_id: str, history: list[IterationRecord]) -> AuditSummary | None:
        if not self._config.a11y and not self._config.visual_regression:
            return None
        return self._run_audit(flow_id, history)

    def _run_audit(self, flow_id: str, history: list[IterationRecord]) -> AuditSummary:
        combined = ""
        for rec in history:
            combined += rec.run_result.stdout + "\n"
            combined += rec.run_result.stderr + "\n"

        a11y_result: A11yResult | None = None
        visual_result: VisualResult | None = None

        if self._config.a11y:
            axe_data = extract_axe_json(combined)
            a11y_result = parse_axe_results(axe_data)
            self._emit_a11y_report(flow_id, a11y_result)

        if self._config.visual_regression:
            visual_result = parse_visual_output(combined)
            self._emit_visual_regression(flow_id, visual_result)

        return AuditSummary(a11y=a11y_result, visual=visual_result)

    def _emit_a11y_report(self, flow_id: str, result: A11yResult) -> None:
        self._bus.emit(
            A11yReport(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=flow_id,
                subagent="debugger",
                timestamp=0.0,
                level="warn" if result.violations else "info",
                violations=len(result.violations),
                critical=result.critical_count,
            )
        )

    def _emit_visual_regression(self, flow_id: str, result: VisualResult) -> None:
        self._bus.emit(
            VisualRegression(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=flow_id,
                subagent="debugger",
                timestamp=0.0,
                level="warn" if result.regressions_found > 0 else "info",
                new=result.baselines_created,
                changed=result.regressions_found,
            )
        )

    def _emit_run_started(self, flow_id: str, spec_path: str) -> None:
        self._bus.emit(
            TestRunStarted(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=flow_id,
                subagent="debugger",
                timestamp=0.0,
                level="info",
                spec_path=spec_path,
            )
        )

    def _emit_run_completed(self, flow_id: str, spec_path: str, run: RunResult) -> None:
        self._bus.emit(
            TestRunCompleted(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=flow_id,
                subagent="debugger",
                timestamp=0.0,
                level="info" if run.status == "passed" else "warn",
                spec_path=spec_path,
                status=run.status,
                duration_ms=run.duration_ms,
                exit_code=run.exit_code,
            )
        )

    def _emit_flake_check(self, flow_id: str, spec_path: str, result: FlakeResult) -> None:
        self._bus.emit(
            FlakeCheckCompleted(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=flow_id,
                subagent="debugger",
                timestamp=0.0,
                level="info" if result.passed == result.total_runs else "warn",
                spec_path=spec_path,
                runs=result.total_runs,
                passed=result.passed,
            )
        )

    def _emit_failure_classified(self, flow_id: str, top: ClassifiedFailure, total: int) -> None:
        self._bus.emit(
            FailureClassified(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=flow_id,
                subagent="debugger",
                timestamp=0.0,
                level="warn",
                top_kind=top.kind.value,
                top_confidence=top.confidence,
                total_classifications=total,
            )
        )

    def _emit_file_patched(self, flow_id: str, path: str, description: str) -> None:
        self._bus.emit(
            FilePatched(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=flow_id,
                subagent="debugger",
                timestamp=0.0,
                level="info",
                path=path,
                description=description,
            )
        )
