"""Dependency-injected TAC application assembly; never started on import."""

from __future__ import annotations

from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass
from time import monotonic
from typing import Any

from fastapi import FastAPI
from tac.channels.voice import VoiceChannel
from tac.channels.voice.media_streams.gpt_live import (
    TWILIO_AUDIO_FORMAT_FOR_GPT_LIVE,
)
from tac.core.config import TACConfig
from tac.core.tac import TAC
from tac.models.voice import TwiMLRequest
from tac.server import TACFastAPIServer
from tac.server.config import TACServerConfig

from app.live_tool_schemas import tool_parameter_schema
from app.twilio_call_context import (
    PerCallGPTLiveProviderConfig,
    TranscriptProvider,
    TwilioCallRegistry,
)
from app.twilio_disclosure import build_disclosure_then_stream_twiml
from app.twilio_backend_tools import PILOT_BACKEND_TOOL_NAMES


BackendFactory = Callable[[str], Any]
_SIGNED_TWIML_REQUEST_STARTED_AT: ContextVar[float | None] = ContextVar(
    "signed_twiml_request_started_at", default=None
)


@dataclass(frozen=True)
class TACVoiceApplication:
    """Constructed routes and their call-scoped dependencies, not a running server."""

    app: FastAPI
    server: TACFastAPIServer
    channel: "InboundTACVoiceChannel"
    registry: TwilioCallRegistry


class InboundTACVoiceChannel(VoiceChannel):
    """Register signed inbound context and return disclosure-first TwiML."""

    def __init__(
        self,
        tac: TAC,
        config: PerCallGPTLiveProviderConfig,
        *,
        registry: TwilioCallRegistry,
        backend_factory: BackendFactory,
        transcript_provider: TranscriptProvider,
        disclosure_text: str,
        clock: Callable[[], float],
    ) -> None:
        self._registry = registry
        self._backend_factory = backend_factory
        self._transcript_provider = transcript_provider
        self._disclosure_text = disclosure_text
        self._clock = clock
        super().__init__(tac, config=config)

    async def handle_incoming_call(
        self,
        twiml_request: TwiMLRequest | None = None,
        *,
        host_twiml_options: Any = None,
    ) -> str:
        if twiml_request is None or not isinstance(twiml_request.call_sid, str) or not twiml_request.call_sid:
            raise ValueError("signed TwiML request must contain CallSid")
        request_received_at = _SIGNED_TWIML_REQUEST_STARTED_AT.get()
        if request_received_at is None:
            request_received_at = self._clock()
        backend = self._backend_factory(twiml_request.call_sid)
        self._registry.register_from_twiml(
            twiml_request,
            backend,
            self._transcript_provider,
            request_received_at=request_received_at,
        )
        try:
            domain = self.tac.config.voice_public_domain
            if not domain:
                raise ValueError("TAC voice public domain is required")
            websocket_path = self.tac.config.voice_websocket_path
            websocket_url = f"wss://{domain}{websocket_path}"
            return build_disclosure_then_stream_twiml(
                self._disclosure_text, websocket_url
            )
        except Exception:
            self._registry.close_call(twiml_request.call_sid)
            raise


def create_tac_voice_application(
    *,
    tac: TAC,
    openai_api_key: str,
    backend_model: str,
    session_instructions: str,
    disclosure_text: str,
    tool_descriptions: dict[str, str],
    backend_factory: BackendFactory,
    transcript_provider: TranscriptProvider,
    interruption_event_mapper: Callable[[dict[str, Any]], bool] | None = None,
    disclosure_deadline_seconds: float = 5.0,
    server_config: TACServerConfig | None = None,
    clock: Callable[[], float] = monotonic,
) -> TACVoiceApplication:
    """Build isolated TAC routes only when every voice dependency is explicit.

    This factory does not read environment secrets, start Uvicorn, or connect
    to Twilio/OpenAI. Its result is intentionally separate from ``app.main``.
    """
    _require_text("openai_api_key", openai_api_key)
    _require_text("backend_model", backend_model)
    _require_text("session_instructions", session_instructions)
    _require_text("disclosure_text", disclosure_text)
    if not callable(backend_factory) or not callable(transcript_provider):
        raise ValueError("backend factory and transcript provider are required")
    if not callable(interruption_event_mapper):
        raise ValueError("a verified provider interruption event mapper is required")
    if not 0 < disclosure_deadline_seconds <= 5:
        raise ValueError("disclosure deadline must be between 0 and 5 seconds")
    if not isinstance(tool_descriptions, dict) or set(tool_descriptions) != set(PILOT_BACKEND_TOOL_NAMES):
        raise ValueError("descriptions must cover exactly the seven pilot backend tools")
    for name, description in tool_descriptions.items():
        _require_text(f"tool description for {name}", description)
    if not tac.config.voice_public_domain:
        raise ValueError("TAC voice public domain is required")

    registry = TwilioCallRegistry(
        disclosure_deadline_seconds=disclosure_deadline_seconds,
        clock=clock,
    )
    response_tools = [
        {
            "type": "function",
            "name": name,
            "description": tool_descriptions[name],
            "parameters": tool_parameter_schema(name),
            "strict": True,
        }
        for name in PILOT_BACKEND_TOOL_NAMES
    ]
    session_config = {
        "model": "gpt-live-1",
        "audio": {"format": TWILIO_AUDIO_FORMAT_FOR_GPT_LIVE},
        "instructions": session_instructions,
        "delegation": {
            "type": "responses",
            "responses": {"model": backend_model, "tools": response_tools},
        },
    }
    provider_config = PerCallGPTLiveProviderConfig(
        openai_api_key=openai_api_key,
        call_registry=registry,
        interruption_event_mapper=interruption_event_mapper,
        default_session_config=session_config,
    )
    channel = InboundTACVoiceChannel(
        tac,
        provider_config,
        registry=registry,
        backend_factory=backend_factory,
        transcript_provider=transcript_provider,
        disclosure_text=disclosure_text,
        clock=clock,
    )
    fastapi_app = FastAPI(
        title="UK Trades TAC Voice Application",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    twiml_path = (server_config or TACServerConfig()).twiml_path

    @fastapi_app.middleware("http")
    async def timestamp_signed_twiml_request(request: Any, call_next: Callable[..., Any]) -> Any:
        if request.url.path != twiml_path:
            return await call_next(request)
        token = _SIGNED_TWIML_REQUEST_STARTED_AT.set(clock())
        try:
            return await call_next(request)
        finally:
            _SIGNED_TWIML_REQUEST_STARTED_AT.reset(token)

    server = TACFastAPIServer(
        tac=tac,
        voice_channel=channel,
        config=server_config or TACServerConfig(),
        app=fastapi_app,
    )
    return TACVoiceApplication(fastapi_app, server, channel, registry)


def _require_text(name: str, value: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be explicitly configured")
