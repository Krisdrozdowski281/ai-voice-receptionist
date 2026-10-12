"""Per-call TAC isolation (Architecture clauses 6.2, 7, 7.1, 9 and 10).

TAC's standard provider has a process-wide TACTool map. This narrow provider
subclass routes each tool invocation by the authenticated Media Stream CallSid
to one BackendTools instance and its server-sourced call context.
"""

from __future__ import annotations

import inspect
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from time import monotonic
from typing import Any

from pydantic import Field, model_validator
from tac.channels.voice import VoiceChannel
from tac.channels.voice.media_streams.gpt_live import GPTLiveProvider, GPTLiveProviderConfig
from tac.core.config import TACConfig
from tac.models.voice import TwiMLRequest
from tac.tools import TACTool

from app.backend_tools import BackendTools
from app.schemas import FailureReason, ToolFailure
from app.twilio_backend_tools import (
    ContextProvider,
    TrustedCallContext,
    create_twilio_backend_tools,
)
from app.twilio_voice_session import (
    CallerTranscriptJournal,
    CallerTranscriptSnapshot,
    RegistryToolExecutor,
    TACSessionPort,
)
from app.twilio_transcript import (
    CallerTranscriptSidecar,
    CallerTranscriptTurn,
    RealtimeConnectionManager,
)
from app.voice_session import EventKind, VoiceEvent, VoiceSession


TranscriptProvider = Callable[[str], str | None | Awaitable[str | None]]


@dataclass
class _CallBinding:
    backend: BackendTools
    tools: dict[str, TACTool]
    started: bool
    expires_at: float
    created_at: float
    voice_session: VoiceSession | None = None
    transcript_journal: CallerTranscriptJournal = field(default_factory=CallerTranscriptJournal)
    transcript_sidecar: CallerTranscriptSidecar | None = None
    completed_utterance: str | None = None


class TwilioCallRegistry:
    """Bind one backend and TAC tool set to each signed inbound CallSid."""

    def __init__(
        self,
        *,
        pending_ttl_seconds: float = 60.0,
        disclosure_deadline_seconds: float | None = None,
        transcription_connection_factory: Callable[[str], RealtimeConnectionManager] | None = None,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        if pending_ttl_seconds <= 0:
            raise ValueError("pending_ttl_seconds must be positive")
        if disclosure_deadline_seconds is not None and not 0 < disclosure_deadline_seconds <= 5:
            raise ValueError("disclosure_deadline_seconds must be between 0 and 5 seconds")
        self.pending_ttl_seconds = pending_ttl_seconds
        self.disclosure_deadline_seconds = disclosure_deadline_seconds
        self._transcription_connection_factory = transcription_connection_factory
        self._clock = clock
        self._calls: dict[str, _CallBinding] = {}

    def register(
        self,
        call_sid: str,
        backend: BackendTools,
        context_provider: ContextProvider,
        *,
        created_at: float | None = None,
    ) -> None:
        self._purge_expired()
        if not isinstance(call_sid, str) or not call_sid.strip():
            raise ValueError("call_sid must be nonblank")
        if backend.session_id != call_sid:
            raise ValueError("backend session ID must match CallSid")
        if call_sid in self._calls:
            raise ValueError("CallSid is already registered")
        tools = create_twilio_backend_tools(backend, context_provider)
        now = self._clock()
        registration_time = now if created_at is None else created_at
        binding = _CallBinding(
            backend=backend,
            tools={tool.name: tool for tool in tools},
            started=False,
            expires_at=registration_time + self.pending_ttl_seconds,
            created_at=registration_time,
        )
        self._calls[call_sid] = binding
        if self._transcription_connection_factory is not None:
            binding.transcript_sidecar = CallerTranscriptSidecar(
                call_sid,
                self._transcription_connection_factory,
                on_turn_started=lambda _turn: self._clear_completed_utterance(call_sid),
                on_turn_completed=lambda turn: self._record_completed_utterance(call_sid, turn),
                on_failed=lambda _reason: self._clear_completed_utterance(call_sid),
            )

    def register_from_twiml(
        self,
        request: TwiMLRequest,
        backend: BackendTools,
        transcript_provider: TranscriptProvider,
        *,
        request_received_at: float | None = None,
    ) -> None:
        """Bind identity and phone from the signed TwiML request.

        The host must call this only from TAC's signature-validated inbound
        TwiML callback. Transcript text is supplied by the separate server
        adapter, never by function arguments from the model.
        """
        call_sid = request.call_sid
        if not isinstance(call_sid, str) or not call_sid.strip():
            raise ValueError("signed TwiML request has no CallSid")

        async def context_for_call() -> TrustedCallContext:
            binding = self._calls.get(call_sid)
            if binding is not None and binding.transcript_sidecar is not None:
                utterance = self.latest_completed_utterance(call_sid)
            else:
                utterance = transcript_provider(call_sid)
                if inspect.isawaitable(utterance):
                    utterance = await utterance
            if utterance is not None and not isinstance(utterance, str):
                raise TypeError("caller transcript source returned invalid data")
            return TrustedCallContext(
                session_id=call_sid,
                caller_utterance=utterance,
                caller_phone=request.from_number,
            )

        self.register(
            call_sid, backend, context_for_call, created_at=request_received_at
        )

    def has_call(self, call_sid: str) -> bool:
        self._purge_expired()
        return call_sid in self._calls

    def has_active_call(self, call_sid: str) -> bool:
        self._purge_expired()
        binding = self._calls.get(call_sid)
        return binding is not None and binding.started

    def mark_started(self, call_sid: str) -> None:
        self._purge_expired()
        self.assert_disclosure_deadline(call_sid)
        binding = self._calls.get(call_sid)
        if binding is None:
            raise ValueError("CallSid has no pending signed inbound context")
        binding.started = True
        binding.expires_at = float("inf")
        if binding.transcript_sidecar is not None:
            binding.transcript_sidecar.start()

    def assert_disclosure_deadline(self, call_sid: str) -> None:
        """Reject a stream start after the configured signed-callback deadline."""
        self._purge_expired()
        binding = self._calls.get(call_sid)
        if binding is None:
            raise ValueError("CallSid has no pending signed inbound context")
        deadline = self.disclosure_deadline_seconds
        if deadline is not None and self._clock() - binding.created_at > deadline:
            self._calls.pop(call_sid, None)
            raise ValueError("disclosure deadline exceeded")

    def _purge_expired(self) -> None:
        now = self._clock()
        expired = [
            call_sid for call_sid, binding in self._calls.items()
            if not binding.started and binding.expires_at <= now
        ]
        for call_sid in expired:
            self._calls.pop(call_sid, None)

    async def invoke(
        self, call_sid: str, tool_name: str | None, arguments_json: str | None
    ) -> dict[str, Any]:
        self._purge_expired()
        binding = self._calls.get(call_sid)
        if binding is None or not binding.started or not isinstance(tool_name, str):
            return ToolFailure(reason=FailureReason.UNAVAILABLE).model_dump(mode="json")
        tool = binding.tools.get(tool_name)
        if tool is None:
            return ToolFailure(reason=FailureReason.INVALID_INPUT).model_dump(mode="json")
        try:
            arguments = json.loads(arguments_json or "{}")
        except (TypeError, ValueError):
            return ToolFailure(reason=FailureReason.INVALID_INPUT).model_dump(mode="json")
        if not isinstance(arguments, dict):
            return ToolFailure(reason=FailureReason.INVALID_INPUT).model_dump(mode="json")
        try:
            return await tool(**arguments)
        except Exception:
            return ToolFailure(reason=FailureReason.UNAVAILABLE).model_dump(mode="json")

    def close_call(self, call_sid: str) -> None:
        binding = self._calls.pop(call_sid, None)
        if binding is not None and binding.transcript_sidecar is not None:
            binding.transcript_sidecar.cancel()

    async def close_call_async(self, call_sid: str) -> None:
        binding = self._calls.get(call_sid)
        if binding is not None and binding.transcript_sidecar is not None:
            await binding.transcript_sidecar.close()
        self._calls.pop(call_sid, None)

    def get_voice_session(self, call_sid: str) -> VoiceSession | None:
        binding = self._calls.get(call_sid)
        return binding.voice_session if binding else None

    def set_voice_session(self, call_sid: str, session: VoiceSession) -> None:
        binding = self._calls.get(call_sid)
        if binding is None or not binding.started:
            raise ValueError("CallSid has no active registered context")
        if binding.voice_session is not None:
            raise ValueError("CallSid already has a VoiceSession")
        binding.voice_session = session

    def record_input_transcript_event(self, call_sid: str, event: dict[str, Any]) -> bool:
        binding = self._calls.get(call_sid)
        if binding is None or not binding.started:
            return False
        return binding.transcript_journal.append_event(event)

    def caller_transcript_snapshot(self, call_sid: str) -> CallerTranscriptSnapshot | None:
        binding = self._calls.get(call_sid)
        return binding.transcript_journal.snapshot() if binding else None

    def record_inbound_media(self, call_sid: str, payload: str) -> bool:
        binding = self._calls.get(call_sid)
        if binding is None or not binding.started or binding.transcript_sidecar is None:
            return False
        return binding.transcript_sidecar.submit_media_payload(payload)

    def latest_completed_utterance(self, call_sid: str) -> str | None:
        binding = self._calls.get(call_sid)
        if binding is None or binding.transcript_sidecar is None or binding.transcript_sidecar.failed:
            return None
        return binding.completed_utterance

    def _clear_completed_utterance(self, call_sid: str) -> None:
        binding = self._calls.get(call_sid)
        if binding is not None:
            binding.completed_utterance = None

    def _record_completed_utterance(self, call_sid: str, turn: CallerTranscriptTurn) -> None:
        binding = self._calls.get(call_sid)
        if binding is not None and binding.started:
            binding.completed_utterance = turn.text


class PerCallGPTLiveProvider(GPTLiveProvider):
    """Route TAC's internal conv_id-aware dispatcher to an isolated call map."""

    def __init__(
        self,
        channel: VoiceChannel,
        tac_config: TACConfig,
        config: GPTLiveProviderConfig,
        *,
        call_registry: TwilioCallRegistry,
    ) -> None:
        self.call_registry = call_registry
        super().__init__(channel, tac_config, config)

    async def handle_websocket(self, websocket: Any) -> None:
        """Mirror media frames into the per-call sidecar without awaiting I/O."""

        await super().handle_websocket(
            _AudioForkWebSocket(websocket, self.call_registry.record_inbound_media)
        )

    def _register_call(self, start: dict[str, Any], websocket: Any) -> str:
        call_sid = start.get("callSid")
        if not isinstance(call_sid, str) or not self.call_registry.has_call(call_sid):
            raise ValueError("Media Stream CallSid has no signed inbound call context")
        if self.call_registry.has_active_call(call_sid):
            raise ValueError("CallSid already has an active Media Stream")
        self.call_registry.assert_disclosure_deadline(call_sid)
        conv_id = super()._register_call(start, websocket)
        self.call_registry.mark_started(conv_id)
        return conv_id

    async def _handle_function_call(self, conv_id: str, item: dict[str, Any]) -> None:
        if not self.call_registry.has_active_call(conv_id):
            return
        call_id = item.get("call_id")
        name = item.get("name")
        item_id = item.get("id")
        if not isinstance(call_id, str) or not call_id or not isinstance(name, str) or not name:
            self.logger.error("Received malformed function_call item", conversation_id=conv_id)
            return
        if not isinstance(item_id, str) or not item_id:
            # GPT-Live completed output items carry stable item IDs; without one
            # the event cannot be safely deduplicated.
            self.logger.error("Received function_call item without stable item ID", conversation_id=conv_id)
            return
        session = self.call_registry.get_voice_session(conv_id)
        if session is None:
            session = VoiceSession(
                RegistryToolExecutor(self.call_registry, conv_id),
                TACSessionPort(lambda event: self._send_session_command(conv_id, event)),
            )
            self.call_registry.set_voice_session(conv_id, session)
            await session.handle(VoiceEvent(EventKind.STARTED, event_id=f"started:{conv_id}"))
        try:
            arguments = json.loads(item.get("arguments") or "{}")
        except (TypeError, ValueError):
            arguments = {}
        if not isinstance(arguments, dict):
            arguments = {}
        await session.handle(VoiceEvent(
            EventKind.TOOL_CALL,
            event_id=item_id,
            delegation_id=call_id,
            tool=name,
            arguments=arguments,
        ))

    async def _send_session_command(self, conv_id: str, event: dict[str, Any]) -> None:
        call = self._calls.get(conv_id)
        if call is None or call.model_ws is None:
            raise RuntimeError("GPT-Live connection is unavailable")
        await call.model_ws.send(json.dumps(event))

    async def _dispatch_model_event(self, conv_id: str, session: Any, event: dict[str, Any]) -> None:
        if event.get("type") == "session.input_transcript.delta":
            self.call_registry.record_input_transcript_event(conv_id, event)
        # GPT-Live handles speech interruption internally. TAC's selected
        # provider exposes no separate barge-in event; transcript deltas and
        # generic errors are not reliable interruption signals.
        await super()._dispatch_model_event(conv_id, session, event)
        if event.get("type") == "session.closed":
            voice_session = self.call_registry.get_voice_session(conv_id)
            if voice_session is not None:
                event_id = event.get("event_id")
                if isinstance(event_id, str) and event_id:
                    await voice_session.handle(VoiceEvent(EventKind.CLOSED, event_id=event_id))

    async def _run_tool_call(
        self, conv_id: str, name: str | None, arguments_json: str | None
    ) -> object:
        return await self.call_registry.invoke(conv_id, name, arguments_json)

    async def _cleanup_call(self, conv_id: str) -> None:
        try:
            voice_session = self.call_registry.get_voice_session(conv_id)
            if voice_session is not None and voice_session.state.value not in ("closed", "failed"):
                await voice_session.handle(VoiceEvent(EventKind.CLOSED, event_id=f"cleanup:{conv_id}"))
            await super()._cleanup_call(conv_id)
        finally:
            await self.call_registry.close_call_async(conv_id)


class _AudioForkWebSocket:
    """Intercept Twilio media frames while preserving TAC's socket surface."""

    def __init__(self, websocket: Any, on_media: Callable[[str, str], bool]) -> None:
        self._websocket = websocket
        self._on_media = on_media
        self._call_sid: str | None = None

    async def accept(self, *args: Any, **kwargs: Any) -> Any:
        return await self._websocket.accept(*args, **kwargs)

    async def receive_json(self, *args: Any, **kwargs: Any) -> Any:
        data = await self._websocket.receive_json(*args, **kwargs)
        if not isinstance(data, dict):
            return data
        if data.get("event") == "start":
            if self._call_sid is not None:
                raise ValueError("Media Stream already started on this WebSocket")
            start = data.get("start") or {}
            call_sid = start.get("callSid") if isinstance(start, dict) else None
            self._call_sid = call_sid if isinstance(call_sid, str) else None
        elif data.get("event") == "media" and self._call_sid is not None:
            media = data.get("media") or {}
            payload = media.get("payload") if isinstance(media, dict) else None
            if isinstance(payload, str):
                self._on_media(self._call_sid, payload)
        return data

    def __getattr__(self, name: str) -> Any:
        return getattr(self._websocket, name)


class PerCallGPTLiveProviderConfig(GPTLiveProviderConfig):
    """TAC configuration selecting the call-isolated GPT-Live provider."""

    # TAC's inherited field includes the credential in repr() and model_dump()
    # by default. Keep it available to provider construction but out of output.
    openai_api_key: str = Field(repr=False, exclude=True)
    call_registry: TwilioCallRegistry = Field(exclude=True, repr=False)

    @model_validator(mode="after")
    def require_call_scoped_tools(self) -> "PerCallGPTLiveProviderConfig":
        if self.tools:
            raise ValueError("per-call provider tools must be registered through TwilioCallRegistry")
        return self

    def create_provider(self, channel: VoiceChannel, tac_config: TACConfig) -> PerCallGPTLiveProvider:
        return PerCallGPTLiveProvider(
            channel, tac_config, self, call_registry=self.call_registry
        )
