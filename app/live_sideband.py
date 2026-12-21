# Layer: GPT-Live sideband adapter (ARCHITECTURE.md clauses 6, 7, 9 and 10).
# This module adapts provider events; VoiceSession/BackendTools retain authority.
"""Mock-testable bridge for GPT-Live Responses function events on a sideband."""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Callable
from typing import Any, Protocol
from uuid import uuid4

from app.voice_session import EventKind, SessionState, VoiceEvent, VoiceSession


_UNCORRELATED = "uncorrelated"


class ResponsesSidebandConnection(Protocol):
    """Structural subset of the official asynchronous SDK sideband connection."""

    class ResponseItem(Protocol):
        async def create(self, *, event_id: str, item: dict[str, str]) -> Any: ...

    class Response(Protocol):
        item: "ResponsesSidebandConnection.ResponseItem"

        async def create(self, *, event_id: str) -> Any: ...

    class Session(Protocol):
        async def close(self, *, event_id: str) -> Any: ...

    response: Response
    session: Session


class LiveResponsesSidebandPort:
    """Send sanitized function results and lifecycle commands via sideband."""

    def __init__(self, connection: ResponsesSidebandConnection,
                 event_id_factory: Callable[[], str] | None = None) -> None:
        self.connection = connection
        self._event_id = event_id_factory or (lambda: f"app_{uuid4().hex}")

    async def send_tool_result(self, call_id: str, result: dict[str, Any]) -> None:
        await self.connection.response.item.create(
            event_id=self._event_id(),
            item={
                "type": "function_call_output",
                "call_id": call_id,
                "output": json.dumps(result, separators=(",", ":"), ensure_ascii=False),
            },
        )

    async def continue_response(self) -> None:
        await self.connection.response.create(event_id=self._event_id())

    async def request_close(self) -> None:
        await self.connection.session.close(event_id=self._event_id())


class GPTLiveSidebandEventBridge:
    """Normalize official server events and route complete calls once.

    Call ``activate`` only after a sideband connection has been established.
    GPT-Live Responses emits tool items before ``response.completed``; collect
    the complete function calls and continue once after all results are sent.
    """

    def __init__(self, session: VoiceSession, port: LiveResponsesSidebandPort) -> None:
        self.session = session
        self.port = port
        self._calls: dict[str, dict[str, VoiceEvent]] = defaultdict(dict)
        self._bad_responses: set[str] = set()
        self._streams: dict[str, str] = {}

    async def activate(self, session_id: str) -> None:
        if not session_id.strip():
            raise ValueError("session_id must not be blank")
        await self.session.handle(VoiceEvent(
            EventKind.STARTED, f"sideband-attached:{session_id}"
        ))

    async def receive(self, message: dict[str, Any]) -> None:
        if not isinstance(message, dict):
            await self._fail("malformed-sideband-event")
            return
        outer_type = message.get("type")
        if outer_type == "session.closed":
            event_id = message.get("event_id")
            if not isinstance(event_id, str) or not event_id.strip():
                await self._fail("closed-event-missing-id")
                return
            self._calls.clear()
            await self.session.handle(VoiceEvent(EventKind.CLOSED, event_id))
            return
        if outer_type == "response.event":
            await self._receive_response_event(message)
            return
        # Provider errors can reject one command without terminating the
        # session. Transport supervision owns connection-level failures.

    async def transport_failed(self, event_id: str) -> None:
        await self._fail(event_id)

    async def request_close(self) -> None:
        await self.session.close()

    async def _receive_response_event(self, envelope: dict[str, Any]) -> None:
        event_id = envelope.get("event_id")
        nested = envelope.get("event")
        if (not isinstance(event_id, str) or not event_id.strip()
                or not isinstance(nested, dict)):
            await self._fail("malformed-response-event")
            return
        kind = nested.get("type")
        stream_id = self._stream_id(envelope, nested)
        if kind == "response.output_item.done":
            self._collect_call(event_id, stream_id, nested.get("item"))
        elif kind == "response.completed":
            await self._complete_response(event_id, stream_id)
        elif kind in {"response.cancelled", "response.failed", "response.incomplete"}:
            self._calls.pop(stream_id, None)
            self._bad_responses.discard(stream_id)
            if kind == "response.cancelled":
                await self.session.handle(VoiceEvent(EventKind.INTERRUPTED, event_id))

    def _stream_id(self, envelope: dict[str, Any], nested: dict[str, Any]) -> str:
        """Correlate a backend response's items with its own completion.

        Standard Responses item events carry no response ID; the envelope's
        delegation ID links them. That ID can be omitted, so remember every ID
        seen together. Responses within one delegation run one after another.
        """
        response = nested.get("response")
        ids = [value for value in (
            envelope.get("delegation_id"), nested.get("response_id"),
            response.get("id") if isinstance(response, dict) else None,
        ) if isinstance(value, str) and value.strip()]
        known = next((self._streams[value] for value in ids if value in self._streams), None)
        stream = known or (ids[0] if ids else _UNCORRELATED)
        for value in ids:
            self._streams.setdefault(value, stream)
        waiting = self._calls.keys() | self._bad_responses
        if stream not in waiting and waiting == {_UNCORRELATED}:
            return _UNCORRELATED
        return stream

    def _collect_call(self, event_id: str, response_id: Any, item: Any) -> None:
        if not isinstance(item, dict):
            self._bad_responses.add(response_id)
            return
        if item.get("type") != "function_call":
            return
        call_id, name, raw_arguments = item.get("call_id"), item.get("name"), item.get("arguments")
        if not all(isinstance(value, str) and value.strip()
                   for value in (event_id, call_id, name, raw_arguments)):
            self._bad_responses.add(response_id)
            return
        try:
            arguments = json.loads(raw_arguments)
        except (json.JSONDecodeError, TypeError):
            arguments = None
        if not isinstance(arguments, dict):
            self._bad_responses.add(response_id)
            return
        call = VoiceEvent(EventKind.TOOL_CALL, event_id, call_id, name, arguments)
        self._calls[response_id].setdefault(call_id, call)

    async def _complete_response(self, event_id: str, response_id: str) -> None:
        calls = self._calls.pop(response_id, {})
        malformed = response_id in self._bad_responses
        self._bad_responses.discard(response_id)
        if malformed:
            await self._fail(event_id)
            return
        if not calls:
            return
        if self.session.state is not SessionState.ACTIVE:
            return
        for call in calls.values():
            await self.session.handle(call)
            if self.session.state is not SessionState.ACTIVE:
                return
        try:
            await self.port.continue_response()
        except Exception:
            await self._fail(f"continue-failed:{event_id}")

    async def _fail(self, event_id: str) -> None:
        self._calls.clear()
        self._bad_responses.clear()
        await self.session.handle(VoiceEvent(EventKind.FAILED, f"bridge-failed:{uuid4().hex}"))
