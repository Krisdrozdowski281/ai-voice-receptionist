# Layer: backend/provider recovery tests. Verifies ARCHITECTURE.md clauses 6.2,
# 7, 7.1 and 9 using fake transport, transcript and persistence dependencies.
"""Offline failure rehearsal through signed, explicitly composed TAC routes."""

from __future__ import annotations

import asyncio
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from tac.channels.voice.media_streams.gpt_live import GPTLiveProvider
from tac.core.tac import TAC
from twilio.request_validator import RequestValidator

from app.backend_tools import BackendTools
from app.main import create_application
from app.schemas import SafetyStatus
from app.twilio_app import create_tac_voice_application
from app.twilio_receptionist_copy import build_receptionist_copy
from app.twilio_transcript import transcription_session_update
from app.twilio_voice_config import build_tac_voice_config
from app.voice_credentials import load_voice_credentials
from tests.test_backend_tools import FixedAssessor, MemoryAudit, MemoryProblems, MemoryRepository
from tests.test_stage3_offline_rehearsal import FakeModelSocket
from tests.test_twilio_transcript import FakeManager, FakeRealtimeConnection
from tests.test_twilio_voice_config import FAKE_TWILIO
from tests.test_voice_credentials import FAKE_ENV


class FailingSetupManager(FakeManager):
    async def __aenter__(self):
        raise OSError("fake private transcription setup diagnostic")


class FailingModelSocket(FakeModelSocket):
    def __init__(self) -> None:
        super().__init__()
        self.attempts = 0

    async def send(self, payload: str) -> None:
        self.attempts += 1
        raise BrokenPipeError("fake private model socket diagnostic")


class Stage4FailureRecoveryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.connections = {}
        self.managers = {}
        self.connection_attempts = {}
        self.backends = {}
        self.audits = {}
        self.sidecars = {}
        self.sockets = {}
        self.fallback = AsyncMock(return_value="untrusted fallback must never be used")

        def make_backend(call_sid):
            audit = self.audits[call_sid] = MemoryAudit()
            backend = self.backends[call_sid] = BackendTools(
                MemoryProblems(), MemoryRepository(), FixedAssessor(),
                session_id=call_sid, audit=audit,
            )
            return backend

        def make_connection(call_sid):
            self.connection_attempts[call_sid] = self.connection_attempts.get(call_sid, 0) + 1
            return self.managers[call_sid]

        credentials = load_voice_credentials(FAKE_ENV)
        config = build_tac_voice_config(credentials, **FAKE_TWILIO)
        copy = build_receptionist_copy("Offline Recovery Heating")
        with patch("app.twilio_app.OpenAIRealtimeConnectionFactory", return_value=make_connection):
            self.voice = create_tac_voice_application(
                tac=TAC(config),
                openai_api_key=credentials.openai_api_key.get_secret_value(),
                backend_model="test-model-only",
                session_instructions=copy.session_instructions,
                disclosure_text=copy.disclosure_text,
                tool_descriptions=dict(copy.tool_descriptions),
                backend_factory=make_backend,
                transcript_provider=self.fallback,
                clock=lambda: 0.0,
            )
        self.host = create_application(tac_voice_app=self.voice.app)
        self.provider = self.voice.channel._provider
        self.addAsyncCleanup(self.close_fake_calls)

    async def close_fake_calls(self) -> None:
        for call_sid in list(self.voice.registry._calls):
            await self.voice.registry.close_call_async(call_sid)
        self.provider._calls.clear()

    async def register_signed_call(self, call_sid: str, *, start: bool = True) -> None:
        connection = self.connections[call_sid] = FakeRealtimeConnection()
        self.managers[call_sid] = FakeManager(connection)
        form = {"CallSid": call_sid, "From": "+447700900123"}
        signature = RequestValidator(FAKE_ENV["TWILIO_AUTH_TOKEN"]).compute_signature(
            "https://voice.example.test/twiml", form,
        )
        with TestClient(self.host) as client:
            response = client.post("/twiml", data=form, headers={
                "X-Forwarded-Proto": "https", "X-Forwarded-Host": "voice.example.test",
                "X-Twilio-Signature": signature,
            })
        self.assertEqual(response.status_code, 200)
        socket = self.sockets[call_sid] = FakeModelSocket()
        self.provider._calls[call_sid] = SimpleNamespace(model_ws=socket)
        self.sidecars[call_sid] = self.voice.registry._calls[call_sid].transcript_sidecar
        self.assertIsNotNone(self.sidecars[call_sid])
        if start:
            self.start_fake_call(call_sid)

    def start_fake_call(self, call_sid: str) -> None:
        # Skip the SDK's media/network start, retaining the app registry path.
        with patch.object(GPTLiveProvider, "_register_call", return_value=call_sid):
            self.provider._register_call({"callSid": call_sid}, object())

    async def wait_for_sidecar_end(self, call_sid: str) -> None:
        task = self.sidecars[call_sid]._task
        self.assertIsNotNone(task)
        await asyncio.wait_for(asyncio.gather(task, return_exceptions=True), timeout=1)

    async def complete_turn(self, call_sid: str, text: str, item: str = "first") -> None:
        connection = self.connections[call_sid]
        await connection.emit({"type": "session.updated", "session": transcription_session_update()["session"]})
        await self.queue_turn(call_sid, text, item)
        for _ in range(100):
            if self.voice.registry.latest_completed_utterance(call_sid) == text:
                return
            await asyncio.sleep(0)
        self.fail("fake completed transcript did not reach the registered call")

    async def queue_turn(self, call_sid: str, text: str, item: str) -> None:
        for event in (
            {"type": "input_audio_buffer.speech_started"},
            {"type": "input_audio_buffer.speech_stopped"},
            {"type": "input_audio_buffer.committed", "item_id": item},
            {"type": "conversation.item.input_audio_transcription.completed",
             "event_id": f"transcript-{item}", "item_id": item, "transcript": text},
        ):
            await self.connections[call_sid].emit(event)

    async def invoke_tool(self, call_sid: str, item: str, tool: str = "capture_problem") -> None:
        await self.provider._handle_function_call(call_sid, {
            "id": f"item-{item}", "call_id": f"tool-{item}", "name": tool,
            "arguments": json.dumps({
                "raw_text": "forged model words", "session_id": "forged-session",
            } if tool == "capture_problem" else {"postcode_raw": "B33 8TH"}),
        })

    def tool_output(self, call_sid: str, item: str):
        return next(
            json.loads(event["item"]["output"])
            for event in self.sockets[call_sid].sent
            if event.get("type") == "response.item.create"
            and event["item"].get("call_id") == f"tool-{item}"
        )

    async def assert_missing_transcript_stops_normal_flow(self, call_sid: str, item: str) -> None:
        before = self.backends[call_sid].utterances
        await self.invoke_tool(call_sid, item)
        self.assertEqual(self.tool_output(call_sid, item), {"ok": False, "reason": "invalid_input"})
        self.assertEqual(self.backends[call_sid].utterances, before)
        self.assertIs(self.backends[call_sid].safety_status, SafetyStatus.UNKNOWN)
        await self.invoke_tool(call_sid, f"{item}-postcode", "validate_postcode")
        self.assertEqual(self.tool_output(call_sid, f"{item}-postcode"), {"ok": False, "reason": "unavailable"})
        self.fallback.assert_not_awaited()

    async def test_transcription_setup_failure_blocks_forged_capture_without_retry(self) -> None:
        call_sid = "CA-setup-failure"
        await self.register_signed_call(call_sid)
        self.managers[call_sid] = FailingSetupManager(self.connections[call_sid])
        await self.wait_for_sidecar_end(call_sid)
        self.assertTrue(self.sidecars[call_sid].failed)
        self.assertIsNone(self.voice.registry.latest_completed_utterance(call_sid))
        await self.assert_missing_transcript_stops_normal_flow(call_sid, "setup-failed")
        self.assertEqual(self.connection_attempts[call_sid], 1)
        self.assertNotIn("private", json.dumps(self.sockets[call_sid].sent))

    async def test_unexpected_transcription_end_clears_old_turn_and_preserves_other_call(self) -> None:
        failed, healthy = "CA-ended", "CA-healthy"
        await self.register_signed_call(failed)
        await self.register_signed_call(healthy)
        await self.complete_turn(failed, "The kitchen tap is dripping.")
        await self.complete_turn(healthy, "The bathroom tap is dripping.")
        await self.invoke_tool(failed, "initial-capture")
        await self.connections[failed].close()
        await self.wait_for_sidecar_end(failed)
        self.assertTrue(self.sidecars[failed].failed)
        self.assertTrue(self.managers[failed].closed)
        self.assertIsNone(self.voice.registry.latest_completed_utterance(failed))
        await self.assert_missing_transcript_stops_normal_flow(failed, "ended-capture")
        self.assertFalse(self.sidecars[healthy].failed)
        await self.invoke_tool(healthy, "healthy-capture")
        self.assertTrue(self.tool_output(healthy, "healthy-capture")["ok"])
        self.assertEqual(self.backends[healthy].utterances, ("The bathroom tap is dripping.",))
        self.assertEqual(self.connection_attempts, {failed: 1, healthy: 1})

    async def test_queued_completion_after_transcription_failure_cannot_restore_trust(self) -> None:
        call_sid = "CA-queued-after-failure"
        await self.register_signed_call(call_sid)
        await self.complete_turn(call_sid, "The kitchen tap is dripping.")
        await self.invoke_tool(call_sid, "before-failure")
        # Queue failure and a valid-looking later turn before yielding to reader.
        # This exercises a same-batch completion while shutdown is pending.
        await self.connections[call_sid].emit({
            "type": "conversation.item.input_audio_transcription.completed",
            "event_id": "unmatched", "item_id": "never-committed", "transcript": "invalid evidence",
        })
        await self.queue_turn(call_sid, "Late queued text after failure.", "late")
        await self.wait_for_sidecar_end(call_sid)
        self.assertTrue(self.sidecars[call_sid].failed)
        self.assertIsNone(self.voice.registry.latest_completed_utterance(call_sid))
        await self.assert_missing_transcript_stops_normal_flow(call_sid, "queued-capture")
        self.assertIsNone(self.voice.registry._calls[call_sid].completed_utterance)

    async def test_model_socket_failure_stops_new_tools_without_replaying_backend_work(self) -> None:
        failed, healthy = "CA-model-failed", "CA-model-healthy"
        await self.register_signed_call(failed)
        await self.register_signed_call(healthy)
        await self.complete_turn(failed, "The kitchen tap is dripping.")
        await self.complete_turn(healthy, "The bathroom tap is dripping.")
        broken = FailingModelSocket()
        self.provider._calls[failed].model_ws = broken
        await self.invoke_tool(failed, "send-failed")
        session = self.voice.registry.get_voice_session(failed)
        self.assertEqual(session.state.value, "failed")
        await self.invoke_tool(failed, "send-failed")
        await self.invoke_tool(failed, "after-send-failed", "validate_postcode")
        self.assertEqual(broken.attempts, 1)
        self.assertEqual([event[1] for event in self.audits[failed].events], ["capture_problem"])
        self.assertEqual(self.backends[failed].utterances, ("The kitchen tap is dripping.",))
        await self.invoke_tool(healthy, "other-call")
        self.assertTrue(self.tool_output(healthy, "other-call")["ok"])

    async def test_provider_cleanup_failure_retires_call_and_ignores_late_tool_event(self) -> None:
        retired, healthy = "CA-cleanup-failed", "CA-cleanup-healthy"
        await self.register_signed_call(retired)
        await self.register_signed_call(healthy)
        await self.complete_turn(retired, "The kitchen tap is dripping.")
        await self.complete_turn(healthy, "The bathroom tap is dripping.")
        await self.invoke_tool(retired, "before-cleanup")
        session = self.voice.registry.get_voice_session(retired)
        with patch.object(GPTLiveProvider, "_cleanup_call", new_callable=AsyncMock) as cleanup:
            cleanup.side_effect = BrokenPipeError("fake provider cleanup diagnostic")
            with self.assertRaises(BrokenPipeError):
                await self.provider._cleanup_call(retired)
        self.assertEqual(session.state.value, "closed")
        self.assertFalse(self.voice.registry.has_call(retired))
        self.assertTrue(self.managers[retired].closed)
        before = list(self.sockets[retired].sent)
        await self.invoke_tool(retired, "late-after-cleanup")
        self.assertEqual(self.sockets[retired].sent, before)
        self.assertEqual([event[1] for event in self.audits[retired].events], ["capture_problem"])
        await self.invoke_tool(healthy, "after-other-cleanup")
        self.assertTrue(self.tool_output(healthy, "after-other-cleanup")["ok"])

    async def test_tool_event_before_stream_start_is_ignored_without_poisoning_call(self) -> None:
        call_sid = "CA-pending-stream"
        await self.register_signed_call(call_sid, start=False)
        await self.invoke_tool(call_sid, "before-start")
        self.assertIsNone(self.voice.registry.get_voice_session(call_sid))
        self.assertEqual(self.sockets[call_sid].sent, [])
        self.assertEqual(self.audits[call_sid].events, [])
        self.assertEqual(self.connection_attempts, {})
        self.start_fake_call(call_sid)
        await self.complete_turn(call_sid, "The kitchen tap is dripping.")
        await self.invoke_tool(call_sid, "after-start")
        self.assertTrue(self.tool_output(call_sid, "after-start")["ok"])
        self.assertEqual(self.backends[call_sid].utterances, ("The kitchen tap is dripping.",))


if __name__ == "__main__":
    unittest.main()
