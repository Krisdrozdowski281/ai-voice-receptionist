"""Mock-only tests for per-call Realtime caller transcription."""

from __future__ import annotations

import asyncio
import base64
import json
import unittest
from typing import Any

from app.twilio_transcript import (
    CallerTranscriptSidecar,
    CallerTranscriptTurn,
    OpenAIRealtimeConnectionFactory,
    TRANSCRIPTION_WEBSOCKET_URL,
    transcription_session_update,
)


class FakeRealtimeConnection:
    def __init__(self) -> None:
        self.events: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()
        self.sent: list[dict[str, Any]] = []
        self.closed = False

    def __aiter__(self):
        return self

    async def __anext__(self):
        event = await self.events.get()
        if event is None:
            raise StopAsyncIteration
        return event

    async def send(self, event: dict[str, Any]) -> None:
        self.sent.append(event)

    async def close(self) -> None:
        self.closed = True
        await self.events.put(None)

    async def emit(self, event: dict[str, Any]) -> None:
        await self.events.put(event)


class FakeManager:
    def __init__(self, connection: FakeRealtimeConnection) -> None:
        self.connection = connection
        self.closed = False

    def send(self, _event: dict[str, Any]) -> None:
        pass

    async def __aenter__(self) -> FakeRealtimeConnection:
        return self.connection

    async def __aexit__(self, *_args: Any) -> None:
        self.closed = True


class FakeWebSocket:
    def __init__(self) -> None:
        self.sent: list[str] = []
        self.closed = False
        self.fail_send = False

    def __aiter__(self):
        return self

    async def __anext__(self):
        raise StopAsyncIteration

    async def send(self, payload: str) -> None:
        if self.fail_send:
            raise OSError("fake socket send failed")
        self.sent.append(payload)

    async def close(self) -> None:
        self.closed = True


def configured_session_updated_event() -> dict[str, Any]:
    return {"type": "session.updated", "session": transcription_session_update()["session"]}


class TwilioTranscriptTests(unittest.IsolatedAsyncioTestCase):
    async def test_session_config_uses_pcmu_and_realtime_server_vad(self) -> None:
        config = transcription_session_update()
        self.assertEqual(config["type"], "session.update")
        session = config["session"]
        self.assertEqual(session["type"], "transcription")
        self.assertEqual(session["audio"]["input"]["format"], {"type": "audio/pcmu"})
        self.assertEqual(session["audio"]["input"]["transcription"]["model"], "gpt-transcribe")
        self.assertEqual(session["audio"]["input"]["turn_detection"]["type"], "server_vad")

    async def test_key_is_required_but_factory_does_not_connect_on_construction(self) -> None:
        with self.assertRaises(ValueError):
            OpenAIRealtimeConnectionFactory(" ")
        calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
        websocket = FakeWebSocket()

        async def connect(*args: Any, **kwargs: Any) -> FakeWebSocket:
            calls.append((args, kwargs))
            return websocket

        factory = OpenAIRealtimeConnectionFactory(
            "test-key-only",
            websocket_connect=connect,
        )
        manager = factory("CA-test")
        self.assertEqual(calls, [])
        async with manager:
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0][0], (TRANSCRIPTION_WEBSOCKET_URL,))
            self.assertEqual(calls[0][1]["additional_headers"], {
                "Authorization": "Bearer test-key-only",
            })
            self.assertEqual(json.loads(websocket.sent[0]), transcription_session_update())
        self.assertTrue(websocket.closed)

    async def test_socket_closes_if_session_setup_send_fails(self) -> None:
        websocket = FakeWebSocket()
        websocket.fail_send = True

        async def connect(*_args: Any, **_kwargs: Any) -> FakeWebSocket:
            return websocket

        manager = OpenAIRealtimeConnectionFactory(
            "test-key-only",
            websocket_connect=connect,
        )("CA-setup-failure")
        with self.assertRaises(OSError):
            await manager.__aenter__()
        self.assertTrue(websocket.closed)

    async def test_only_committed_matching_completed_item_is_published(self) -> None:
        connection = FakeRealtimeConnection()
        manager = FakeManager(connection)
        started: list[int] = []
        completed: list[CallerTranscriptTurn] = []
        failed: list[str] = []
        sidecar = CallerTranscriptSidecar(
            "CA-test",
            lambda _sid: manager,
            on_turn_started=started.append,
            on_turn_completed=completed.append,
            on_failed=failed.append,
        )
        sidecar.start()
        payload = base64.b64encode(b"\xff" * 160).decode("ascii")
        self.assertTrue(sidecar.submit_media_payload(payload))
        await connection.emit(configured_session_updated_event())
        await connection.emit({"type": "input_audio_buffer.speech_started"})
        await connection.emit({"type": "input_audio_buffer.speech_stopped"})
        await connection.emit({"type": "input_audio_buffer.committed", "item_id": "item-1"})
        await connection.emit({
            "type": "conversation.item.input_audio_transcription.completed",
            "event_id": "event-1",
            "item_id": "item-1",
            "content_index": 0,
            "transcript": " Caller words, as transcribed. ",
        })
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        self.assertEqual(started, [1])
        self.assertEqual(completed, [CallerTranscriptTurn(
            "item-1", "event-1", 1, " Caller words, as transcribed. "
        )])
        self.assertEqual(failed, [])
        self.assertIn({"type": "input_audio_buffer.append", "audio": payload}, connection.sent)
        await sidecar.close()
        self.assertTrue(manager.closed)

    async def test_malformed_audio_and_unmatched_completion_fail_closed(self) -> None:
        connection = FakeRealtimeConnection()
        failed: list[str] = []
        sidecar = CallerTranscriptSidecar(
            "CA-malformed",
            lambda _sid: FakeManager(connection),
            on_turn_started=lambda _turn: None,
            on_turn_completed=lambda _turn: self.fail("invalid transcript published"),
            on_failed=failed.append,
        )
        self.assertFalse(sidecar.submit_media_payload("not-base64"))
        self.assertTrue(sidecar.failed)
        self.assertEqual(failed, ["malformed_media_payload"])

        connection2 = FakeRealtimeConnection()
        failed2: list[str] = []
        sidecar2 = CallerTranscriptSidecar(
            "CA-unmatched",
            lambda _sid: FakeManager(connection2),
            on_turn_started=lambda _turn: None,
            on_turn_completed=lambda _turn: self.fail("unmatched transcript published"),
            on_failed=failed2.append,
        )
        sidecar2.start()
        await connection2.emit(configured_session_updated_event())
        await connection2.emit({
            "type": "conversation.item.input_audio_transcription.completed",
            "event_id": "event-x",
            "item_id": "item-x",
            "transcript": "must not be trusted",
        })
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        self.assertEqual(failed2, ["invalid_or_unmatched_transcript_completion"])
        await sidecar2.close()

    async def test_old_completion_after_newer_caller_turn_is_discarded(self) -> None:
        connection = FakeRealtimeConnection()
        completed: list[CallerTranscriptTurn] = []
        sidecar = CallerTranscriptSidecar(
            "CA-late",
            lambda _sid: FakeManager(connection),
            on_turn_started=lambda _turn: None,
            on_turn_completed=completed.append,
            on_failed=lambda _reason: None,
        )
        sidecar.start()
        await connection.emit(configured_session_updated_event())
        for event in (
            {"type": "input_audio_buffer.speech_started"},
            {"type": "input_audio_buffer.speech_stopped"},
            {"type": "input_audio_buffer.committed", "item_id": "item-old"},
            {"type": "input_audio_buffer.speech_started"},
            {
                "type": "conversation.item.input_audio_transcription.completed",
                "event_id": "event-old",
                "item_id": "item-old",
                "transcript": "old turn",
            },
        ):
            await connection.emit(event)
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        self.assertEqual(completed, [])
        self.assertFalse(sidecar.failed)
        await sidecar.close()

    async def test_mismatched_session_acknowledgment_fails_closed(self) -> None:
        connection = FakeRealtimeConnection()
        failures: list[str] = []
        sidecar = CallerTranscriptSidecar(
            "CA-wrong-config",
            lambda _sid: FakeManager(connection),
            on_turn_started=lambda _turn: None,
            on_turn_completed=lambda _turn: self.fail("wrong session config accepted"),
            on_failed=failures.append,
        )
        sidecar.start()
        await connection.emit({
            "type": "session.updated",
            "session": {"type": "transcription"},
        })
        assert sidecar._task is not None
        await sidecar._task
        self.assertEqual(failures, ["transcription_session_unavailable"])
        self.assertTrue(sidecar.failed)
        await sidecar.close()

    async def test_vad_parameter_mismatch_fails_closed_before_trusting_transcript(self) -> None:
        mismatches = (
            ("threshold", 0.7),
            ("prefix_padding_ms", 299),
            ("silence_duration_ms", 501),
        )
        for field, wrong_value in mismatches:
            with self.subTest(field=field):
                connection = FakeRealtimeConnection()
                failures: list[str] = []
                completed: list[CallerTranscriptTurn] = []
                sidecar = CallerTranscriptSidecar(
                    f"CA-wrong-vad-{field}",
                    lambda _sid: FakeManager(connection),
                    on_turn_started=lambda _turn: None,
                    on_turn_completed=completed.append,
                    on_failed=failures.append,
                )
                sidecar.start()
                session = transcription_session_update()["session"]
                session["audio"]["input"]["turn_detection"][field] = wrong_value
                await connection.emit({"type": "session.updated", "session": session})
                assert sidecar._task is not None
                await sidecar._task

                self.assertTrue(sidecar.failed)
                self.assertEqual(failures, ["transcription_session_unavailable"])
                self.assertEqual(completed, [])
                await sidecar.close()

    async def test_unexpected_socket_close_invalidates_previous_transcript(self) -> None:
        connection = FakeRealtimeConnection()
        failures: list[str] = []
        completed: list[CallerTranscriptTurn] = []
        manager = FakeManager(connection)
        sidecar = CallerTranscriptSidecar(
            "CA-remote-close",
            lambda _sid: manager,
            on_turn_started=lambda _turn: None,
            on_turn_completed=completed.append,
            on_failed=failures.append,
        )
        sidecar.start()
        await connection.emit(configured_session_updated_event())
        for event in (
            {"type": "input_audio_buffer.speech_started"},
            {"type": "input_audio_buffer.speech_stopped"},
            {"type": "input_audio_buffer.committed", "item_id": "item-closed"},
            {
                "type": "conversation.item.input_audio_transcription.completed",
                "event_id": "event-closed",
                "item_id": "item-closed",
                "transcript": "last transcript before close",
            },
        ):
            await connection.emit(event)
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        self.assertEqual(len(completed), 1)

        await connection.close()
        assert sidecar._task is not None
        await sidecar._task
        self.assertTrue(sidecar.failed)
        self.assertEqual(failures, ["transcription_session_ended"])
        self.assertTrue(manager.closed)

    async def test_queue_overflow_invalidates_call_transcript(self) -> None:
        connection = FakeRealtimeConnection()
        failed: list[str] = []
        sidecar = CallerTranscriptSidecar(
            "CA-overflow",
            lambda _sid: FakeManager(connection),
            on_turn_started=lambda _turn: None,
            on_turn_completed=lambda _turn: None,
            on_failed=failed.append,
            max_queued_frames=1,
        )
        payload = base64.b64encode(b"\xff").decode("ascii")
        self.assertTrue(sidecar.submit_media_payload(payload))
        self.assertFalse(sidecar.submit_media_payload(payload))
        self.assertTrue(sidecar.failed)
        self.assertEqual(failed, ["media_queue_overflow"])


if __name__ == "__main__":
    unittest.main()
