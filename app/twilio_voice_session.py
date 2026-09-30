"""GPT-Live adapters for the provider-neutral VoiceSession boundary."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable

from app.voice_session import SessionPort, ToolExecutor


@dataclass(frozen=True)
class CallerTranscriptFragment:
    """One provider input-transcript delta with its source ID and timeline interval."""

    event_id: str
    delta: str
    start_ms: int
    end_ms: int


@dataclass(frozen=True)
class CallerTranscriptSnapshot:
    """Per-call transcript evidence; GPT-Live deltas do not complete a turn."""

    valid: bool
    fragments: tuple[CallerTranscriptFragment, ...]
    invalid_reason: str | None = None

    @property
    def text(self) -> str:
        return "".join(fragment.delta for fragment in self.fragments)

    @property
    def utterance_complete(self) -> bool:
        return False


@dataclass
class CallerTranscriptJournal:
    """Bounded, deduplicating journal for caller deltas only."""

    max_utf8_bytes: int = 256 * 1024
    max_events: int = 8192
    _fragments: list[CallerTranscriptFragment] = field(default_factory=list)
    _event_ids: set[str] = field(default_factory=set)
    _utf8_bytes: int = 0
    _invalid_reason: str | None = None

    def __post_init__(self) -> None:
        if self.max_utf8_bytes <= 0 or self.max_events <= 0:
            raise ValueError("transcript journal limits must be positive")

    def append_event(self, event: dict[str, Any]) -> bool:
        if self._invalid_reason is not None:
            return False
        if event.get("type") != "session.input_transcript.delta":
            return False
        event_id = event.get("event_id")
        delta = event.get("delta")
        start_ms = event.get("start_ms")
        end_ms = event.get("end_ms")
        if (
            not isinstance(event_id, str)
            or not event_id.strip()
            or len(event_id) > 256
            or not isinstance(delta, str)
            or type(start_ms) is not int
            or type(end_ms) is not int
            or start_ms < 0
            or end_ms < start_ms
        ):
            self._invalid_reason = "malformed_input_transcript_event"
            return False
        if event_id in self._event_ids:
            return False
        if len(self._event_ids) >= self.max_events:
            self._invalid_reason = "transcript_event_limit_exceeded"
            return False
        try:
            delta_bytes = len(delta.encode("utf-8"))
        except UnicodeEncodeError:
            self._invalid_reason = "malformed_input_transcript_event"
            return False
        if self._utf8_bytes + delta_bytes > self.max_utf8_bytes:
            self._invalid_reason = "transcript_size_limit_exceeded"
            return False
        self._event_ids.add(event_id)
        self._utf8_bytes += delta_bytes
        self._fragments.append(CallerTranscriptFragment(event_id, delta, start_ms, end_ms))
        return True

    def snapshot(self) -> CallerTranscriptSnapshot:
        return CallerTranscriptSnapshot(
            valid=self._invalid_reason is None,
            fragments=tuple(self._fragments),
            invalid_reason=self._invalid_reason,
        )


class RegistryToolExecutor(ToolExecutor):
    """Keep per-call tool validation and trusted-context replacement in registry."""

    def __init__(self, registry: Any, call_sid: str) -> None:
        self.registry = registry
        self.call_sid = call_sid

    async def invoke(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        return await self.registry.invoke(self.call_sid, tool, json.dumps(arguments))


class TACSessionPort(SessionPort):
    """Send tool results on the owning call's GPT-Live websocket."""

    def __init__(self, send: Callable[[dict[str, Any]], Any]) -> None:
        self._send = send

    async def send_tool_result(self, delegation_id: str, result: dict[str, Any]) -> None:
        await self._send({
            "type": "response.item.create",
            "item": {
                "type": "function_call_output",
                "call_id": delegation_id,
                "output": json.dumps(result),
            },
        })
        await self._send({"type": "response.create"})

    async def request_close(self) -> None:
        await self._send({"type": "session.close"})
