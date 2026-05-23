"""ChoiceManager: Future-based async blocking for human.choose (spec section 6.3)."""

from __future__ import annotations

import asyncio

from e2e_agent.events import ChoiceRequested, ChoiceResolved, EventBus, new_event_id
from e2e_agent.human.types import ChoiceRequest, ChoiceResponse

__all__ = ["ChoiceManager"]


class ChoiceManager:
    """Manages async human choice requests via Future-based blocking."""

    def __init__(
        self,
        bus: EventBus,
        *,
        headless: bool = False,
        default_timeout_s: float = 30.0,
    ) -> None:
        self._bus = bus
        self._headless = headless
        self._default_timeout_s = default_timeout_s
        self._pending: dict[str, tuple[asyncio.Future[ChoiceResponse], ChoiceRequest]] = {}
        self._loop: asyncio.AbstractEventLoop | None = None

    async def request_choice(
        self,
        prompt: str,
        options: list[str],
        default: str,
        *,
        timeout_s: float | None = None,
        context: str = "",
    ) -> ChoiceResponse:
        """Emit ChoiceRequested and block until resolved or timeout."""
        choice_id = new_event_id()
        timeout = timeout_s if timeout_s is not None else self._default_timeout_s

        request = ChoiceRequest(
            choice_id=choice_id,
            prompt=prompt,
            options=list(options),
            default=default,
            timeout_s=timeout,
            context=context,
        )

        if self._headless:
            response = ChoiceResponse(choice_id=choice_id, selected=default, resolved_by="default")
            self._emit_choice_requested(request)
            self._emit_choice_resolved(response)
            return response

        loop = asyncio.get_running_loop()
        self._loop = loop
        future: asyncio.Future[ChoiceResponse] = loop.create_future()
        self._pending[choice_id] = (future, request)

        self._emit_choice_requested(request)

        try:
            response = await asyncio.wait_for(future, timeout=timeout)
            self._emit_choice_resolved(response)
            return response
        except TimeoutError:
            response = ChoiceResponse(
                choice_id=choice_id,
                selected=default,
                resolved_by="timeout",
            )
            self._emit_choice_resolved(response)
            return response
        finally:
            self._pending.pop(choice_id, None)

    def submit_response(self, choice_id: str, selected: str) -> bool:
        """Submit a human response. Returns True if accepted. Thread-safe."""
        entry = self._pending.get(choice_id)
        if entry is None:
            return False
        future, request = entry
        if future.done():
            return False
        if selected not in request.options:
            return False

        response = ChoiceResponse(
            choice_id=choice_id,
            selected=selected,
            resolved_by="user",
        )

        if self._loop is not None and self._loop.is_running():
            self._loop.call_soon_threadsafe(future.set_result, response)
        else:
            future.set_result(response)

        return True

    def cancel_all(self) -> int:
        """Cancel all pending choices, resolving to defaults. Returns count cancelled."""
        count = 0
        for choice_id, (future, request) in list(self._pending.items()):
            if not future.done():
                response = ChoiceResponse(
                    choice_id=choice_id,
                    selected=request.default,
                    resolved_by="default",
                )
                if self._loop is not None and self._loop.is_running():
                    self._loop.call_soon_threadsafe(future.set_result, response)
                else:
                    future.set_result(response)
                self._emit_choice_resolved(response)
                count += 1
        self._pending.clear()
        return count

    def get_oldest_pending(self) -> tuple[str, ChoiceRequest] | None:
        """Return the (choice_id, request) of the oldest unresolved choice, if any."""
        for choice_id, (future, request) in self._pending.items():
            if not future.done():
                return (choice_id, request)
        return None

    @property
    def pending_count(self) -> int:
        """Number of unresolved choices."""
        return sum(1 for f, _ in self._pending.values() if not f.done())

    def _emit_choice_requested(self, request: ChoiceRequest) -> None:
        self._bus.emit(
            ChoiceRequested(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="coordinator",
                timestamp=0.0,
                level="info",
                choice_id=request.choice_id,
                prompt=request.prompt,
                options=list(request.options),
                default=request.default,
                timeout_ms=int(request.timeout_s * 1000),
                context=request.context,
            )
        )

    def _emit_choice_resolved(self, response: ChoiceResponse) -> None:
        self._bus.emit(
            ChoiceResolved(
                event_id="",
                seq=0,
                parent_event_id=None,
                job_id="",
                flow_id=None,
                subagent="coordinator",
                timestamp=0.0,
                level="info",
                choice_id=response.choice_id,
                selected=response.selected,
                resolved_by=response.resolved_by,
            )
        )
