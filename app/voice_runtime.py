"""Local voice-loop orchestration, independent of browser and phone transports.

Transport adapters must supply authenticated session events and a trusted
playback confirmation. A transcript or instruction acknowledgement is never
proof that the caller heard the automation disclosure.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from enum import Enum
from time import monotonic
from typing import Any, Callable, Protocol

from app.voice_session import (
    EventKind,
    SessionPort,
    SessionState,
    ToolExecutor,
    VoiceEvent,
    VoiceSession,
)


DISCLOSURE_LIMIT_SECONDS = 5.0


class Speaker(str, Enum):
    CALLER = "caller"
    ASSISTANT = "assistant"


class DisclosureStatus(str, Enum):
    NOT_REQUESTED = "not_requested"
    REQUESTED = "requested"
    DELIVERED = "delivered"
    MISSED = "missed"


@dataclass(frozen=True)
class TranscriptDelta:
    event_id: str
    speaker: Speaker
    text: str
    start_ms: int
    end_ms: int


class VoiceRuntimePort(SessionPort, Protocol):
    async def request_disclosure(self, text: str) -> None: ...


class VoiceRuntime:
    """Keep conversation evidence separate from business records and media.

    The caller-facing transport owns audio playback and must report verified
    playback independently. Transcript fragments are advisory and must not be
    treated as a confirmed turn, postcode, address, or delivered script.
    """

    def __init__(
        self,
        tools: ToolExecutor,
        port: VoiceRuntimePort,
        *,
        business_name: str,
        clock: Callable[[], float] = monotonic,
        call_started_at: float | None = None,
        timeout_seconds: float | None = None,
    ) -> None:
        if not business_name.strip() or "\n" in business_name or "\r" in business_name:
            raise ValueError("business_name must be a single nonblank line")
        self.port = port
        self.session = VoiceSession(tools, port, timeout_seconds=timeout_seconds)
        self._clock = clock
        self._call_started_at = clock() if call_started_at is None else call_started_at
        self.disclosure_text = (
            f"This is an automated assistant for {business_name.strip()}. "
            "I can take your details and get someone to you."
        )
        self._disclosure_status = DisclosureStatus.NOT_REQUESTED
        self._transcripts: list[TranscriptDelta] = []
        self._seen_transcript_events: set[str] = set()
        self._start_lock = asyncio.Lock()

    @property
    def disclosure_status(self) -> DisclosureStatus:
        if self._disclosure_status in (DisclosureStatus.NOT_REQUESTED, DisclosureStatus.REQUESTED):
            if self._clock() - self._call_started_at > DISCLOSURE_LIMIT_SECONDS:
                return DisclosureStatus.MISSED
        return self._disclosure_status

    @property
    def transcript_deltas(self) -> tuple[TranscriptDelta, ...]:
        return tuple(self._transcripts)

    def transcript_text(self, speaker: Speaker) -> str:
        """Display-only text; never use this as validated business input."""
        return "".join(delta.text for delta in self._transcripts if delta.speaker is speaker)

    async def started(self, event_id: str) -> None:
        async with self._start_lock:
            if self.session.state is not SessionState.NEW:
                return
            await self.session.handle(VoiceEvent(EventKind.STARTED, event_id))
            if self.session.state is not SessionState.ACTIVE:
                return
            self._disclosure_status = DisclosureStatus.REQUESTED
            try:
                await self.port.request_disclosure(self.disclosure_text)
            except Exception:
                self._disclosure_status = DisclosureStatus.MISSED
                await self.session.handle(VoiceEvent(EventKind.FAILED, f"disclosure-failed:{event_id}"))

    def confirm_disclosure_playback(self, played_text: str) -> bool:
        """Called only by a trusted local playback adapter, not a model event."""
        if self.session.state is not SessionState.ACTIVE:
            return False
        if self.disclosure_status is not DisclosureStatus.REQUESTED:
            return False
        if played_text != self.disclosure_text:
            return False
        self._disclosure_status = DisclosureStatus.DELIVERED
        return True

    def add_transcript(self, delta: TranscriptDelta) -> None:
        if self.session.state is not SessionState.ACTIVE:
            return
        if (
            not isinstance(delta.event_id, str)
            or not delta.event_id.strip()
            or not isinstance(delta.speaker, Speaker)
            or not isinstance(delta.text, str)
            or type(delta.start_ms) is not int
            or type(delta.end_ms) is not int
            or delta.start_ms < 0
            or delta.end_ms < delta.start_ms
        ):
            raise ValueError("invalid transcript event or interval")
        if delta.event_id in self._seen_transcript_events:
            return
        self._seen_transcript_events.add(delta.event_id)
        self._transcripts.append(delta)

    async def tool_call(
        self, event_id: str, delegation_id: str, tool: str, arguments: dict[str, Any]
    ) -> None:
        await self.session.handle(
            VoiceEvent(EventKind.TOOL_CALL, event_id, delegation_id, tool, arguments)
        )

    async def interrupted(self, event_id: str) -> None:
        await self.session.handle(VoiceEvent(EventKind.INTERRUPTED, event_id))

    async def closed(self, event_id: str) -> None:
        await self.session.handle(VoiceEvent(EventKind.CLOSED, event_id))
        if self.disclosure_status is not DisclosureStatus.DELIVERED:
            self._disclosure_status = DisclosureStatus.MISSED

    async def failed(self, event_id: str) -> None:
        await self.session.handle(VoiceEvent(EventKind.FAILED, event_id))
        if self.disclosure_status is not DisclosureStatus.DELIVERED:
            self._disclosure_status = DisclosureStatus.MISSED

    async def close(self) -> None:
        await self.session.close()
