"""Provider-neutral, local Stage 3 voice-session boundary.

An eventual GPT-Live adapter translates provider events into these events and
owns the media connection. This module never connects to a provider or handles
audio. BackendTools remains the sole owner of clause-7 business operations.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol

from app.config import TOOL_TIMEOUT_BUDGETS
from app.schemas import FailureReason, TOOL_MODELS, ToolFailure, ToolTimeout


class SessionState(str, Enum):
    NEW = "new"
    ACTIVE = "active"
    CLOSING = "closing"
    CLOSED = "closed"
    FAILED = "failed"


class EventKind(str, Enum):
    STARTED = "started"
    TOOL_CALL = "tool_call"
    INTERRUPTED = "interrupted"
    CLOSED = "closed"
    FAILED = "failed"


@dataclass(frozen=True)
class VoiceEvent:
    """Normalized event; IDs remain opaque and are not provider session IDs."""

    kind: EventKind
    event_id: str
    delegation_id: str | None = None
    tool: str | None = None
    arguments: dict[str, Any] = field(default_factory=dict)


class ToolExecutor(Protocol):
    async def invoke(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]: ...


class SessionPort(Protocol):
    async def send_tool_result(self, delegation_id: str, result: dict[str, Any]) -> None: ...
    async def request_close(self) -> None: ...


class VoiceSession:
    """Accept events from one authenticated provider session, backend-owned.

    Repeated event and delegation IDs never execute a second tool call. A late
    result after an interruption or close is suppressed, not interpreted as an
    action failure; action reconciliation remains the backend's responsibility.
    """

    def __init__(self, tools: ToolExecutor, port: SessionPort, *, timeout_seconds: float | None = None) -> None:
        if timeout_seconds is not None and timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        self.tools = tools
        self.port = port
        self.timeout_seconds = timeout_seconds
        self.state = SessionState.NEW
        self._generation = 0
        self._seen_events: set[str] = set()
        self._seen_delegations: set[str] = set()
        self._lock = asyncio.Lock()

    async def handle(self, event: VoiceEvent) -> None:
        if not event.event_id.strip():
            raise ValueError("event_id must not be blank")
        async with self._lock:
            if event.event_id in self._seen_events:
                return
            self._seen_events.add(event.event_id)
            if self.state in (SessionState.CLOSED, SessionState.FAILED):
                return
            if event.kind is EventKind.STARTED:
                if self.state is SessionState.NEW:
                    self.state = SessionState.ACTIVE
                return
            if event.kind is EventKind.INTERRUPTED:
                if self.state is SessionState.ACTIVE:
                    self._generation += 1
                return
            if event.kind is EventKind.CLOSED:
                self._generation += 1
                self.state = SessionState.CLOSED
                return
            if event.kind is EventKind.FAILED:
                self._generation += 1
                self.state = SessionState.FAILED
                return
            if event.kind is not EventKind.TOOL_CALL or self.state is not SessionState.ACTIVE:
                return
            if not event.delegation_id or not event.delegation_id.strip():
                raise ValueError("tool call requires delegation_id")
            if event.delegation_id in self._seen_delegations:
                return
            self._seen_delegations.add(event.delegation_id)
            generation = self._generation

        if event.tool not in TOOL_MODELS:
            result = ToolFailure(reason=FailureReason.INVALID_INPUT).model_dump(mode="json")
        else:
            # Shield backend work: cancellation of the voice wait must not imply
            # a durable action failed. Never retry a timed-out action here.
            task = asyncio.create_task(self.tools.invoke(event.tool, event.arguments))
            task.add_done_callback(_drain_result)
            budget = self.timeout_seconds or TOOL_TIMEOUT_BUDGETS[event.tool].budget_seconds
            try:
                result = await asyncio.wait_for(asyncio.shield(task), budget)
            except TimeoutError:
                result = ToolTimeout().model_dump(mode="json")
            except Exception:
                result = ToolFailure(reason=FailureReason.UNAVAILABLE).model_dump(mode="json")

        async with self._lock:
            if self.state is not SessionState.ACTIVE or generation != self._generation:
                return
            try:
                await self.port.send_tool_result(event.delegation_id, result)
            except Exception:
                self.state = SessionState.FAILED
                self._generation += 1

    async def close(self) -> None:
        async with self._lock:
            if self.state is not SessionState.ACTIVE:
                return
            self.state = SessionState.CLOSING
            self._generation += 1
            try:
                await self.port.request_close()
            except Exception:
                self.state = SessionState.FAILED


def _drain_result(task: asyncio.Task[dict[str, Any]]) -> None:
    """Observe a late backend result without claiming or replaying it."""
    if not task.cancelled():
        try:
            task.result()
        except Exception:
            pass
