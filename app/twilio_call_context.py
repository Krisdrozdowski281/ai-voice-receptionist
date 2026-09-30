"""Per-call TAC isolation (Architecture clauses 6.2, 7, 7.1, 9 and 10).

TAC's standard provider has a process-wide TACTool map. This narrow provider
subclass routes each tool invocation by the authenticated Media Stream CallSid
to one BackendTools instance and its server-sourced call context.
"""

from __future__ import annotations

import inspect
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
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


TranscriptProvider = Callable[[str], str | None | Awaitable[str | None]]


@dataclass
class _CallBinding:
    backend: BackendTools
    tools: dict[str, TACTool]
    started: bool
    expires_at: float


class TwilioCallRegistry:
    """Bind one backend and TAC tool set to each signed inbound CallSid."""

    def __init__(
        self,
        *,
        pending_ttl_seconds: float = 60.0,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        if pending_ttl_seconds <= 0:
            raise ValueError("pending_ttl_seconds must be positive")
        self.pending_ttl_seconds = pending_ttl_seconds
        self._clock = clock
        self._calls: dict[str, _CallBinding] = {}

    def register(
        self,
        call_sid: str,
        backend: BackendTools,
        context_provider: ContextProvider,
    ) -> None:
        self._purge_expired()
        if not isinstance(call_sid, str) or not call_sid.strip():
            raise ValueError("call_sid must be nonblank")
        if backend.session_id != call_sid:
            raise ValueError("backend session ID must match CallSid")
        if call_sid in self._calls:
            raise ValueError("CallSid is already registered")
        tools = create_twilio_backend_tools(backend, context_provider)
        self._calls[call_sid] = _CallBinding(
            backend, {tool.name: tool for tool in tools}, False,
            self._clock() + self.pending_ttl_seconds,
        )

    def register_from_twiml(
        self,
        request: TwiMLRequest,
        backend: BackendTools,
        transcript_provider: TranscriptProvider,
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

        self.register(call_sid, backend, context_for_call)

    def has_call(self, call_sid: str) -> bool:
        self._purge_expired()
        return call_sid in self._calls

    def mark_started(self, call_sid: str) -> None:
        self._purge_expired()
        binding = self._calls.get(call_sid)
        if binding is None:
            raise ValueError("CallSid has no pending signed inbound context")
        binding.started = True
        binding.expires_at = float("inf")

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
        self._calls.pop(call_sid, None)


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

    def _register_call(self, start: dict[str, Any], websocket: Any) -> str:
        call_sid = start.get("callSid")
        if not isinstance(call_sid, str) or not self.call_registry.has_call(call_sid):
            raise ValueError("Media Stream CallSid has no signed inbound call context")
        conv_id = super()._register_call(start, websocket)
        self.call_registry.mark_started(conv_id)
        return conv_id

    async def _run_tool_call(
        self, conv_id: str, name: str | None, arguments_json: str | None
    ) -> object:
        return await self.call_registry.invoke(conv_id, name, arguments_json)

    async def _cleanup_call(self, conv_id: str) -> None:
        try:
            await super()._cleanup_call(conv_id)
        finally:
            self.call_registry.close_call(conv_id)


class PerCallGPTLiveProviderConfig(GPTLiveProviderConfig):
    """TAC configuration selecting the call-isolated GPT-Live provider."""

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
