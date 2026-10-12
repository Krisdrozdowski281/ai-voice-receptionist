"""Per-call Realtime transcription sidecar for Twilio inbound audio.

GPT-Live transcript deltas are retained separately as advisory captions. This
sidecar mirrors Twilio's PCMU frames to a dedicated Realtime transcription
session, where server VAD commits caller turns and completed events identify
their committed item IDs.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import json
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Any, Protocol


PCMU_RATE = 8000
TRANSCRIPTION_MODEL = "gpt-transcribe"
VAD_THRESHOLD = 0.5
VAD_PREFIX_PADDING_MS = 300
VAD_SILENCE_DURATION_MS = 500
MAX_MEDIA_PAYLOAD_BYTES = 64 * 1024
MAX_TRACKED_TRANSCRIPT_ITEMS = 512
TRANSCRIPTION_WEBSOCKET_URL = "wss://api.openai.com/v1/realtime?intent=transcription"


class RealtimeConnection(Protocol):
    def __aiter__(self) -> AsyncIterator[Any]: ...
    async def send(self, event: dict[str, Any]) -> None: ...


class RealtimeConnectionManager(Protocol):
    def send(self, event: dict[str, Any]) -> None: ...
    async def __aenter__(self) -> RealtimeConnection: ...
    async def __aexit__(self, *args: Any) -> None: ...


@dataclass(frozen=True)
class CallerTranscriptTurn:
    item_id: str
    event_id: str
    turn_index: int
    text: str


def transcription_session_update() -> dict[str, Any]:
    """Return the explicit, source-backed PCMU/server-VAD session config."""

    return {
        "type": "session.update",
        "session": {
            "type": "transcription",
            "audio": {
                "input": {
                    "format": {"type": "audio/pcmu"},
                    "transcription": {"model": TRANSCRIPTION_MODEL},
                    "turn_detection": {
                        "type": "server_vad",
                        "threshold": VAD_THRESHOLD,
                        "prefix_padding_ms": VAD_PREFIX_PADDING_MS,
                        "silence_duration_ms": VAD_SILENCE_DURATION_MS,
                    },
                }
            },
        },
    }


class OpenAIRealtimeConnectionFactory:
    """Create a lazy per-call SDK connection; construction does not connect."""

    def __init__(
        self,
        api_key: str,
        *,
        websocket_connect: Callable[..., Any] | None = None,
    ) -> None:
        if not isinstance(api_key, str) or not api_key.strip():
            raise ValueError("OpenAI API key is required")
        self._api_key = api_key
        self._websocket_connect = websocket_connect

    def __call__(self, _call_sid: str) -> RealtimeConnectionManager:
        return _OpenAITranscriptionConnectionManager(
            self._api_key,
            websocket_connect=self._websocket_connect,
        )


class _OpenAITranscriptionConnectionManager:
    def __init__(
        self,
        api_key: str,
        *,
        websocket_connect: Callable[..., Any] | None,
    ) -> None:
        self._api_key = api_key
        self._websocket_connect = websocket_connect
        self._connection: Any | None = None

    async def __aenter__(self) -> RealtimeConnection:
        connect = self._websocket_connect
        if connect is None:
            from websockets.asyncio.client import connect

        self._connection = await connect(
            TRANSCRIPTION_WEBSOCKET_URL,
            additional_headers={"Authorization": f"Bearer {self._api_key}"},
            max_size=MAX_MEDIA_PAYLOAD_BYTES * 2,
            max_queue=32,
            open_timeout=10,
            close_timeout=2,
        )
        try:
            await self._connection.send(json.dumps(transcription_session_update()))
        except Exception:
            await self._connection.close()
            self._connection = None
            raise
        return _JSONWebSocketConnection(self._connection)

    async def __aexit__(self, *_args: Any) -> None:
        if self._connection is not None:
            await self._connection.close()
            self._connection = None


class _JSONWebSocketConnection:
    def __init__(self, connection: Any) -> None:
        self._connection = connection

    def __aiter__(self) -> AsyncIterator[Any]:
        return self._iterate()

    async def _iterate(self) -> AsyncIterator[Any]:
        async for raw_event in self._connection:
            if not isinstance(raw_event, (str, bytes)):
                raise ValueError("Realtime event must be JSON text")
            event = json.loads(raw_event)
            if not isinstance(event, dict):
                raise ValueError("Realtime event must be a JSON object")
            yield event

    async def send(self, event: dict[str, Any]) -> None:
        await self._connection.send(json.dumps(event))


TurnStarted = Callable[[int], None]
TurnCompleted = Callable[[CallerTranscriptTurn], None]
Failed = Callable[[str], None]


class CallerTranscriptSidecar:
    """Bounded, fail-closed audio mirror and per-call transcript lifecycle."""

    _STOP = object()

    def __init__(
        self,
        call_sid: str,
        connection_factory: Callable[[str], RealtimeConnectionManager],
        *,
        on_turn_started: TurnStarted,
        on_turn_completed: TurnCompleted,
        on_failed: Failed,
        max_queued_frames: int = 256,
        max_transcript_bytes: int = 64 * 1024,
    ) -> None:
        if not isinstance(call_sid, str) or not call_sid.strip():
            raise ValueError("call SID must be nonblank")
        if max_queued_frames <= 0 or max_transcript_bytes <= 0:
            raise ValueError("sidecar limits must be positive")
        self.call_sid = call_sid
        self._connection_factory = connection_factory
        self._on_turn_started = on_turn_started
        self._on_turn_completed = on_turn_completed
        self._on_failed = on_failed
        self._max_transcript_bytes = max_transcript_bytes
        self._audio: asyncio.Queue[str | object] = asyncio.Queue(maxsize=max_queued_frames)
        self._task: asyncio.Task[None] | None = None
        self._failed = False
        self._closed = False
        self._turn_index = 0
        self._last_stopped_turn: int | None = None
        self._committed_items: dict[str, int] = {}
        self._completed_items: set[str] = set()

    @property
    def failed(self) -> bool:
        return self._failed

    def start(self) -> None:
        if self._closed:
            raise RuntimeError("transcript sidecar is closed")
        if self._task is not None:
            raise RuntimeError("transcript sidecar already started")
        self._task = asyncio.create_task(self._run(), name=f"transcript-{self.call_sid}")

    def submit_media_payload(self, payload: str) -> bool:
        """Queue a Twilio base64 PCMU frame without awaiting provider I/O."""

        if self._closed or self._failed:
            return False
        if not isinstance(payload, str) or not payload or len(payload) > MAX_MEDIA_PAYLOAD_BYTES * 2:
            self._fail("malformed_media_payload")
            return False
        try:
            decoded = base64.b64decode(payload, validate=True)
        except (ValueError, binascii.Error):
            self._fail("malformed_media_payload")
            return False
        if not decoded or len(decoded) > MAX_MEDIA_PAYLOAD_BYTES:
            self._fail("media_payload_limit_exceeded")
            return False
        try:
            self._audio.put_nowait(payload)
        except asyncio.QueueFull:
            self._fail("media_queue_overflow")
            return False
        return True

    async def close(self, *, timeout_seconds: float = 2.0) -> None:
        if self._closed:
            return
        self._closed = True
        task = self._task
        if task is None:
            return
        try:
            self._audio.put_nowait(self._STOP)
        except asyncio.QueueFull:
            task.cancel()
        try:
            await asyncio.wait_for(task, timeout=timeout_seconds)
        except asyncio.TimeoutError:
            task.cancel()
        except asyncio.CancelledError:
            pass
        finally:
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    def cancel(self) -> None:
        self._closed = True
        if self._task is not None:
            self._task.cancel()

    async def _run(self) -> None:
        try:
            manager = self._connection_factory(self.call_sid)
            async with manager as connection:
                ready = asyncio.Event()
                reader = asyncio.create_task(self._read_events(connection, ready))
                writer = asyncio.create_task(self._write_audio(connection, ready))
                tasks = (reader, writer)
                try:
                    done, _pending = await asyncio.wait(
                        tasks, return_when=asyncio.FIRST_COMPLETED
                    )
                    for task in done:
                        error = task.exception()
                        if task is reader and error is None and not self._closed:
                            self._fail("transcription_session_ended")
                        if error is not None:
                            raise error
                finally:
                    for task in tasks:
                        if not task.done():
                            task.cancel()
                    await asyncio.gather(*tasks, return_exceptions=True)
        except asyncio.CancelledError:
            raise
        except Exception:
            self._fail("transcription_session_unavailable")

    async def _read_events(self, connection: RealtimeConnection, ready: asyncio.Event) -> None:
        async for raw_event in connection:
            event = _event_dict(raw_event)
            event_type = event.get("type")
            if event_type == "session.updated":
                if not _session_matches_transcription_config(event.get("session")):
                    raise RuntimeError("transcription session configuration mismatch")
                ready.set()
            elif event_type == "error":
                raise RuntimeError("transcription session returned an error")
            elif event_type == "input_audio_buffer.speech_started":
                self._turn_index += 1
                self._last_stopped_turn = None
                self._on_turn_started(self._turn_index)
            elif event_type == "input_audio_buffer.speech_stopped":
                if self._turn_index > 0:
                    self._last_stopped_turn = self._turn_index
            elif event_type == "input_audio_buffer.committed":
                item_id = event.get("item_id")
                if not _valid_id(item_id) or self._last_stopped_turn is None:
                    self._fail("unmatched_committed_audio_item")
                    continue
                if item_id in self._committed_items:
                    self._fail("duplicate_committed_audio_item")
                    continue
                if len(self._committed_items) >= MAX_TRACKED_TRANSCRIPT_ITEMS:
                    self._fail("transcript_item_limit_exceeded")
                    continue
                self._committed_items[item_id] = self._last_stopped_turn
            elif event_type == "conversation.item.input_audio_transcription.completed":
                self._accept_completion(event)

    async def _write_audio(self, connection: RealtimeConnection, ready: asyncio.Event) -> None:
        await ready.wait()
        while True:
            payload = await self._audio.get()
            if payload is self._STOP:
                return
            if self._failed:
                continue
            await connection.send({"type": "input_audio_buffer.append", "audio": payload})

    def _accept_completion(self, event: dict[str, Any]) -> None:
        if self._failed or self._closed:
            return
        item_id = event.get("item_id")
        event_id = event.get("event_id")
        transcript = event.get("transcript")
        turn_index = self._committed_items.get(item_id) if isinstance(item_id, str) else None
        if (
            not _valid_id(item_id)
            or not _valid_id(event_id)
            or not isinstance(transcript, str)
            or not transcript.strip()
            or turn_index is None
            or item_id in self._completed_items
        ):
            self._fail("invalid_or_unmatched_transcript_completion")
            return
        try:
            text_bytes = len(transcript.encode("utf-8"))
        except UnicodeEncodeError:
            self._fail("invalid_transcript_text")
            return
        if text_bytes > self._max_transcript_bytes:
            self._fail("transcript_size_limit_exceeded")
            return
        self._completed_items.add(item_id)
        if turn_index == self._turn_index:
            self._on_turn_completed(CallerTranscriptTurn(item_id, event_id, turn_index, transcript))

    def _fail(self, reason: str) -> None:
        if self._failed:
            return
        self._failed = True
        self._on_failed(reason)
        while True:
            try:
                self._audio.get_nowait()
            except asyncio.QueueEmpty:
                break
        task = self._task
        if task is not None and task is not asyncio.current_task():
            task.cancel()


def _valid_id(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 256


def _session_matches_transcription_config(session: Any) -> bool:
    if not isinstance(session, dict) or session.get("type") != "transcription":
        return False
    audio = session.get("audio")
    input_audio = audio.get("input") if isinstance(audio, dict) else None
    if not isinstance(input_audio, dict):
        return False
    audio_format = input_audio.get("format")
    transcription = input_audio.get("transcription")
    turn_detection = input_audio.get("turn_detection")
    return (
        isinstance(audio_format, dict)
        and audio_format.get("type") == "audio/pcmu"
        and isinstance(transcription, dict)
        and transcription.get("model") == TRANSCRIPTION_MODEL
        and isinstance(turn_detection, dict)
        and turn_detection.get("type") == "server_vad"
        and turn_detection.get("threshold") == VAD_THRESHOLD
        and turn_detection.get("prefix_padding_ms") == VAD_PREFIX_PADDING_MS
        and turn_detection.get("silence_duration_ms") == VAD_SILENCE_DURATION_MS
    )


def _event_dict(event: Any) -> dict[str, Any]:
    if isinstance(event, dict):
        return event
    dump = getattr(event, "model_dump", None)
    if callable(dump):
        value = dump(mode="json")
        return value if isinstance(value, dict) else {}
    return {}
