"""AuthorSession: orchestrates FlowSpec -> DraftSpec production (spec section 5.2)."""

from __future__ import annotations

import os
from collections.abc import Awaitable, Callable
from typing import Literal

from e2e_agent.author.fixtures import (
    detect_fixture_status,
    scaffold_auth_fixture,
    scaffold_test_fixtures,
)
from e2e_agent.author.path import derive_spec_path
from e2e_agent.author.repair import apply_failure_fix, generate_repair_diff
from e2e_agent.author.template import build_selectors_used, extract_imports, render_spec
from e2e_agent.author.types import AuthorConfig, AuthorResult, RepairContext, ValidationResult
from e2e_agent.author.validate import run_validation_loop
from e2e_agent.enums import ErrorKind
from e2e_agent.events import (
    DraftCompleted,
    DraftFailed,
    DraftStarted,
    DraftValidationRun,
    EventBus,
)
from e2e_agent.types import DraftSpec, FlowSpec


class AuthorSession:
    def __init__(
        self,
        config: AuthorConfig,
        bus: EventBus,
        *,
        validator: Callable[[], Awaitable[ValidationResult]] | None = None,
        path_exists: Callable[[str], bool] | None = None,
    ) -> None:
        self._config = config
        self._bus = bus
        self._validator = validator
        self._path_exists = path_exists or os.path.exists

    async def author_flow(
        self,
        flow: FlowSpec,
        *,
        mode: Literal["new", "repair"] = "new",
        repair_ctx: RepairContext | None = None,
        force_overwrite: bool = False,
    ) -> AuthorResult:
        self._emit_started(flow.id, mode)

        path = derive_spec_path(flow, self._config.test_dir)

        if (
            mode == "new"
            and not force_overwrite
            and not self._config.force_overwrite
            and self._path_exists(path)
        ):
            self._emit_failed(flow.id, "file_conflict")
            return AuthorResult(
                ok=False,
                error="file_conflict",
                error_kind=ErrorKind.FORBIDDEN,
            )

        diff: str | None = None
        if mode == "repair" and repair_ctx is not None:
            content = apply_failure_fix(repair_ctx.existing_content, repair_ctx, self._config)
            diff = generate_repair_diff(repair_ctx.existing_content, content, path)
        else:
            content = render_spec(flow, self._config)

        scaffolded, scaffold_content = self._check_fixture_needs(flow)

        selectors = build_selectors_used(flow, self._config)
        draft = DraftSpec(
            path=path,
            content=content,
            imports=extract_imports(content),
            fixtures_used=flow.required_fixtures,
            page_object_deps=[],
            selectors_used=selectors,
            assertion_plan=flow.must_assert,
        )

        validation_attempts = 0
        if self._validator is not None:
            passed, history = await run_validation_loop(
                self._validator,
                max_attempts=self._config.max_validation_attempts,
            )
            validation_attempts = len(history)
            for i, result in enumerate(history):
                self._emit_validation(flow.id, i + 1, result)
            if not passed:
                self._emit_failed(flow.id, "compile_error")
                return AuthorResult(
                    ok=False,
                    draft=draft,
                    error="compile_error",
                    error_kind=ErrorKind.UNKNOWN,
                    validation_attempts=validation_attempts,
                )

        self._emit_completed(flow.id, path, len(selectors), len(flow.must_assert))
        return AuthorResult(
            ok=True,
            draft=draft,
            diff=diff,
            validation_attempts=validation_attempts,
            scaffolded_fixtures=scaffolded,
            scaffold_content=scaffold_content,
        )

    def _check_fixture_needs(self, flow: FlowSpec) -> tuple[list[str], dict[str, str]]:
        if not flow.required_fixtures:
            return [], {}
        status = detect_fixture_status(self._config.test_dir)
        scaffolded: list[str] = []
        content: dict[str, str] = {}
        if not status.has_auth:
            scaffolded.append("support/auth.ts")
            content["support/auth.ts"] = scaffold_auth_fixture()
        if not status.has_fixtures:
            scaffolded.append("support/fixtures.ts")
            content["support/fixtures.ts"] = scaffold_test_fixtures()
        return scaffolded, content

    def _emit_started(self, flow_id: str, mode: str) -> None:
        self._bus.emit(
            DraftStarted(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=flow_id,
                subagent="author",
                timestamp=0.0,
                level="info",
                mode=mode,
            )
        )

    def _emit_completed(
        self,
        flow_id: str,
        path: str,
        selectors_count: int,
        assertions_count: int,
    ) -> None:
        self._bus.emit(
            DraftCompleted(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=flow_id,
                subagent="author",
                timestamp=0.0,
                level="info",
                path=path,
                selectors_count=selectors_count,
                assertions_count=assertions_count,
            )
        )

    def _emit_failed(self, flow_id: str, reason: str) -> None:
        self._bus.emit(
            DraftFailed(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=flow_id,
                subagent="author",
                timestamp=0.0,
                level="error",
                reason=reason,
            )
        )

    def _emit_validation(self, flow_id: str, attempt: int, result: ValidationResult) -> None:
        self._bus.emit(
            DraftValidationRun(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=flow_id,
                subagent="author",
                timestamp=0.0,
                level="info" if result.ok else "warn",
                attempt=attempt,
                typecheck_ok=result.typecheck_ok,
                lint_ok=result.lint_ok,
            )
        )
