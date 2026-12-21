# Layer: server-side GPT-Live provider adapter (ARCHITECTURE.md clauses 6, 7, 9, 10/A11).
# The SDK client and session configuration are injected; app startup never creates them.
"""Asynchronous OpenAI SDK adapter for browser SDP plus server sideband."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Any, AsyncIterator, Protocol

from app.browser_sessions import BrowserSessionResponse
from app.config import GPT_LIVE_MODEL
from app.live_sideband import (
    GPTLiveSidebandEventBridge,
    LiveResponsesSidebandPort,
    ResponsesSidebandConnection,
)
from app.voice_session import SessionState, VoiceSession


class SessionResource(Protocol):
    async def __call__(self, *, session: dict[str, Any], transport: dict[str, str]) -> Any: ...


class AsyncSidebandStream(ResponsesSidebandConnection, Protocol):
    def __aiter__(self) -> AsyncIterator[Any]: ...


class SidebandResource(Protocol):
    def connect(self, *, session_id: str, graceful_close: bool) -> AbstractAsyncContextManager[AsyncSidebandStream]: ...


class LiveResource(Protocol):
    create: SessionResource
    sideband: SidebandResource


class OpenAIAsyncClient(Protocol):
    live: LiveResource


VoiceSessionFactory = Callable[[str, LiveResponsesSidebandPort], VoiceSession]
EventObserver = Callable[[str, dict[str, Any]], None]
_END = object()


@dataclass
class _ActiveSession:
    session_id: str
    manager: AbstractAsyncContextManager[AsyncSidebandStream]
    connection: AsyncSidebandStream
    port: LiveResponsesSidebandPort
    bridge: GPTLiveSidebandEventBridge
    pump: asyncio.Task[None]


class OpenAILiveSessionProvider:
    """Implements ``SessionProvider`` without importing or constructing SDK clients.

    ``session_config`` is trusted server configuration. It must select GPT-Live
    Responses delegation because the installed event bridge handles that mode.
    No caller-controlled prompt, model, tools, or credentials are accepted.
    """

    def __init__(self, client: OpenAIAsyncClient, session_config: dict[str, Any],
                 voice_session_factory: VoiceSessionFactory, *,
                 create_timeout_seconds: float = 20.0,
                 attach_timeout_seconds: float = 8.0,
                 event_observer: EventObserver | None = None) -> None:
        if create_timeout_seconds <= 0 or attach_timeout_seconds <= 0:
            raise ValueError("provider timeouts must be positive")
        if session_config.get("model") != GPT_LIVE_MODEL:
            raise ValueError(f"server session config must select {GPT_LIVE_MODEL}")
        delegation = session_config.get("delegation")
        if not isinstance(delegation, dict) or delegation.get("type") != "responses":
            raise ValueError("server session config must use Responses delegation")
        _reject_credential_fields(session_config)
        self.client = client
        self.session_config = _copy_json_mapping(session_config)
        self.voice_session_factory = voice_session_factory
        self.create_timeout_seconds = create_timeout_seconds
        self.attach_timeout_seconds = attach_timeout_seconds
        # Sees every event as it arrives, even while a tool call is running.
        self.event_observer = event_observer
        self._sessions: dict[str, _ActiveSession] = {}
        self._lock = asyncio.Lock()

    async def exchange_sdp(self, offer: str) -> BrowserSessionResponse:
        """Create once, attach server control, then return the SDP answer.

        Never retry this operation on an exception: a timeout may leave a
        provider session initialized with an unknown outcome.
        """
        if not offer.strip():
            raise ValueError("SDP offer must not be blank")
        async with asyncio.timeout(self.create_timeout_seconds):
            created = await self.client.live.create(
                session=_copy_json_mapping(self.session_config),
                transport={"type": "webrtc", "sdp": offer},
            )
        session_id = _field(_field(created, "session"), "id")
        answer = _field(_field(created, "transport"), "sdp")
        if not isinstance(session_id, str) or not session_id.strip():
            raise RuntimeError("provider response has no session id")
        if not isinstance(answer, str) or not answer.strip():
            raise RuntimeError("provider response has no SDP answer")

        manager = self.client.live.sideband.connect(
            session_id=session_id, graceful_close=True
        )
        try:
            async with asyncio.timeout(self.attach_timeout_seconds):
                connection = await manager.__aenter__()
            port = LiveResponsesSidebandPort(connection)
            voice_session = self.voice_session_factory(session_id, port)
            if not isinstance(voice_session, VoiceSession):
                raise TypeError("voice session factory returned an invalid session")
            bridge = GPTLiveSidebandEventBridge(voice_session, port)
            await bridge.activate(session_id)
            pump = asyncio.create_task(self._pump(session_id, manager, connection, bridge, port))
            record = _ActiveSession(session_id, manager, connection, port, bridge, pump)
            async with self._lock:
                if session_id in self._sessions:
                    pump.cancel()
                    raise RuntimeError("provider returned a duplicate active session id")
                self._sessions[session_id] = record
        except BaseException:
            # If sideband startup succeeded but local setup failed, close the
            # socket manager. This does not retry the provider session create.
            if "connection" in locals():
                try:
                    await manager.__aexit__(None, None, None)
                except Exception:
                    pass
            raise

        return BrowserSessionResponse(
            session={"id": session_id},
            transport={"sdp": answer},
        )

    def is_active(self, session_id: str | None) -> bool:
        return session_id in self._sessions

    async def close(self, session_id: str) -> bool:
        """Ask the active server sideband to close one session."""
        async with self._lock:
            record = self._sessions.get(session_id)
        if record is None:
            return False
        await record.bridge.request_close()
        return True

    async def _pump(self, session_id: str,
                    manager: AbstractAsyncContextManager[AsyncSidebandStream],
                    connection: AsyncSidebandStream,
                    bridge: GPTLiveSidebandEventBridge,
                    port: LiveResponsesSidebandPort) -> None:
        finalized = False
        failure: BaseException | None = None
        close_requested = False
        events: asyncio.Queue[Any] = asyncio.Queue()
        reader = asyncio.create_task(self._read(session_id, connection, events))
        try:
            while (message := await events.get()) is not _END:
                if isinstance(message, Exception):
                    raise message
                await bridge.receive(message)
                if message.get("type") == "session.closed":
                    finalized = True
                    break
                if bridge.session.state is SessionState.FAILED and not close_requested:
                    # Stop an unsafe session after the bridge's fail-closed state.
                    close_requested = True
                    try:
                        await port.request_close()
                    except Exception:
                        pass
        except asyncio.CancelledError as exc:
            failure = exc
            raise
        except Exception as exc:
            failure = exc
        finally:
            reader.cancel()
            await asyncio.gather(reader, return_exceptions=True)
            if not finalized and failure is not None:
                await bridge.transport_failed("sideband-transport-failed")
            if not finalized and failure is None:
                await bridge.transport_failed("sideband-ended-without-session-closed")
            try:
                await manager.__aexit__(None, None, None)
            except Exception:
                if finalized is False:
                    await bridge.transport_failed("sideband-close-failed")
            async with self._lock:
                record = self._sessions.get(session_id)
                if record is not None and record.pump is asyncio.current_task():
                    self._sessions.pop(session_id, None)

    async def _read(self, session_id: str, connection: AsyncSidebandStream,
                    events: asyncio.Queue[Any]) -> None:
        """Read separately so a slow tool call cannot delay caller transcripts."""
        try:
            async for sdk_event in connection:
                message = _event_mapping(sdk_event)
                if self.event_observer is not None:
                    try:
                        self.event_observer(session_id, message)
                    except Exception:
                        pass  # Observation must never affect the call.
                events.put_nowait(message)
            events.put_nowait(_END)
        except Exception as exc:
            events.put_nowait(exc)


def _field(value: Any, name: str) -> Any:
    if isinstance(value, dict):
        return value.get(name)
    return getattr(value, name, None)


def _copy_json_mapping(value: dict[str, Any]) -> dict[str, Any]:
    """Copy JSON-only server config without accepting custom objects/secrets."""
    import json

    return json.loads(json.dumps(value, ensure_ascii=False))


def _reject_credential_fields(value: Any) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = str(key).casefold().replace("-", "_")
            if normalized in {"api_key", "authorization", "password", "secret"} or normalized.endswith("_token"):
                raise ValueError("session config cannot contain credential fields")
            _reject_credential_fields(child)
    elif isinstance(value, list):
        for child in value:
            _reject_credential_fields(child)


def _event_mapping(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    dump = getattr(value, "model_dump", None)
    if not callable(dump):
        raise TypeError("sideband yielded an unsupported event")
    result = dump(mode="json", by_alias=True, exclude_none=True)
    if not isinstance(result, dict):
        raise TypeError("sideband event is not an object")
    return result
