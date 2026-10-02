"""Offline Stage 3 rehearsal across signed TwiML, transcript, provider and backend."""

from __future__ import annotations

import asyncio
import json
import unittest
from typing import Any
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from tac.channels.voice.media_streams.gpt_live import GPTLiveProvider
from tac.core.config import TACConfig
from tac.core.tac import TAC
from twilio.request_validator import RequestValidator

from app.backend_tools import BackendTools
from app.main import app as main_app
from app.schemas import SafetyStatus
from app.twilio_app import create_tac_voice_application
from app.twilio_backend_tools import PILOT_BACKEND_TOOL_NAMES
from app.twilio_receptionist_copy import build_receptionist_copy
from app.twilio_transcript import transcription_session_update
from app.voice_session import VoiceSession
from tests.test_backend_tools import FixedAssessor, MemoryAudit, MemoryProblems, MemoryRepository


class FakeTranscriptionConnection:
    def __init__(self) -> None:
        self.events: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self.sent: list[dict[str, Any]] = []

    def __aiter__(self):
        return self

    async def __anext__(self) -> dict[str, Any]:
        return await self.events.get()

    async def send(self, event: dict[str, Any]) -> None:
        self.sent.append(event)

    async def emit(self, event: dict[str, Any]) -> None:
        await self.events.put(event)


class FakeTranscriptionManager:
    def __init__(self, connection: FakeTranscriptionConnection) -> None:
        self.connection = connection
        self.closed = False

    async def __aenter__(self) -> FakeTranscriptionConnection:
        return self.connection

    async def __aexit__(self, *_args: Any) -> None:
        self.closed = True


class FakeModelSocket:
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []

    async def send(self, payload: str) -> None:
        self.sent.append(json.loads(payload))


class HoldingRepository(MemoryRepository):
    """Persist a fake lead, then hold its response to model an unknown outcome."""

    def __init__(self) -> None:
        super().__init__()
        self.persisted = asyncio.Event()
        self.release_result = asyncio.Event()
        self.create_count = 0

    async def create_lead(self, request: Any) -> str:
        self.create_count += 1
        lead_id = await super().create_lead(request)
        self.persisted.set()
        await self.release_result.wait()
        return lead_id


class Stage3OfflineRehearsalTests(unittest.IsolatedAsyncioTestCase):
    async def test_signed_call_safety_timeout_dedupe_and_close_rehearsal(self) -> None:
        call_sid = "CA-offline-rehearsal"
        caller_phone = "+447700900123"
        connection = FakeTranscriptionConnection()
        manager = FakeTranscriptionManager(connection)
        repository = HoldingRepository()
        audit = MemoryAudit()
        backend = BackendTools(
            MemoryProblems(),
            repository,
            FixedAssessor(),
            session_id=call_sid,
            audit=audit,
            # Test-only allow-list for the already reviewed fixed script.
            approved_scripts=frozenset({"water_electrical"}),
        )
        backends: dict[str, BackendTools] = {}

        def make_backend(sid: str) -> BackendTools:
            self.assertEqual(sid, call_sid)
            backends[sid] = backend
            return backend

        copy = build_receptionist_copy("Offline Rehearsal Heating")
        with patch(
            "app.twilio_app.OpenAIRealtimeConnectionFactory",
            return_value=lambda _sid: manager,
        ):
            application = create_tac_voice_application(
                tac=TAC(TACConfig(
                    account_sid="AC00000000000000000000000000000001",
                    auth_token="test-auth-token-only",
                    api_key="SK00000000000000000000000000000001",
                    api_secret="test-api-secret-only",
                    phone_number="+447700900000",
                    voice_public_domain="voice.example.test",
                )),
                openai_api_key="test-key-never-used",
                backend_model="test-model-only",
                session_instructions=copy.session_instructions,
                disclosure_text=copy.disclosure_text,
                tool_descriptions=dict(copy.tool_descriptions),
                backend_factory=make_backend,
                transcript_provider=lambda _sid: "untrusted fallback must not be used",
            )

        form = {"CallSid": call_sid, "From": caller_phone}
        signature = RequestValidator("test-auth-token-only").compute_signature(
            "http://testserver/twiml", form
        )
        with TestClient(application.app) as client:
            response = client.post(
                "/twiml", data=form, headers={"X-Twilio-Signature": signature}
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertLess(response.text.index("<Say>"), response.text.index("<Connect>"))
        self.assertIn("Offline Rehearsal Heating", response.text)
        self.assertIn(call_sid, backends)
        self.assertTrue(application.registry.has_call(call_sid))

        provider = application.channel._provider
        tool_schemas = provider.config.default_session_config["delegation"]["responses"]["tools"]
        self.assertEqual({tool["name"] for tool in tool_schemas}, set(PILOT_BACKEND_TOOL_NAMES))
        self.assertFalse(
            {"get_pricing", "check_availability", "hold_slot", "confirm_booking"}
            & {tool["name"] for tool in tool_schemas}
        )
        self.assertNotIn("lockout_vulnerability", backend.approved_scripts)

        # The provider stream start is exercised after signature validation,
        # while the SDK's external connection setup is kept out of the test.
        with patch.object(GPTLiveProvider, "_register_call", return_value=call_sid):
            self.assertEqual(
                provider._register_call({"callSid": call_sid}, object()), call_sid
            )
        model_socket = FakeModelSocket()
        provider._calls[call_sid] = type("Call", (), {"model_ws": model_socket})()
        for _ in range(10):
            if connection.sent:
                break
            await asyncio.sleep(0)
        self.assertTrue(application.registry.record_inbound_media(call_sid, "AA=="))
        await connection.emit({
            "type": "session.updated",
            "session": transcription_session_update()["session"],
        })

        async def complete_turn(index: int, text: str) -> None:
            item_id = f"transcript-item-{index}"
            await connection.emit({"type": "input_audio_buffer.speech_started"})
            await connection.emit({"type": "input_audio_buffer.speech_stopped"})
            await connection.emit({"type": "input_audio_buffer.committed", "item_id": item_id})
            await connection.emit({
                "type": "conversation.item.input_audio_transcription.completed",
                "event_id": f"transcript-event-{index}",
                "item_id": item_id,
                "transcript": text,
            })
            for _ in range(20):
                if application.registry.latest_completed_utterance(call_sid) == text:
                    return
                await asyncio.sleep(0)
            self.fail("completed transcript did not reach the signed call context")

        await complete_turn(1, "The kitchen tap is dripping.")
        advisory_delta = {
            "type": "session.input_transcript.delta",
            "event_id": "gpt-live-advisory-1",
            "delta": "The boiler has failed.",
            "start_ms": 0,
            "end_ms": 80,
        }
        fake_gpt_session = object()
        with patch.object(GPTLiveProvider, "_dispatch_model_event", new_callable=AsyncMock) as dispatch:
            await provider._dispatch_model_event(call_sid, fake_gpt_session, advisory_delta)
        dispatch.assert_awaited_once_with(call_sid, fake_gpt_session, advisory_delta)
        advisory_snapshot = application.registry.caller_transcript_snapshot(call_sid)
        assert advisory_snapshot is not None
        self.assertEqual(advisory_snapshot.text, "The boiler has failed.")
        self.assertFalse(advisory_snapshot.utterance_complete)

        capture_event = {
            "id": "provider-item-capture",
            "call_id": "provider-call-capture",
            "name": "capture_problem",
            "arguments": json.dumps({"raw_text": "forged model summary", "session_id": "forged"}),
        }
        await provider._handle_function_call(call_sid, capture_event)
        await provider._handle_function_call(call_sid, capture_event)
        self.assertEqual(backend.utterances, ("The kitchen tap is dripping.",))
        self.assertEqual([event[1] for event in audit.events], ["capture_problem"])

        await complete_turn(2, "Actually, water is coming through the bathroom light fitting.")
        reassess_event = {
            "id": "provider-item-reassess",
            "call_id": "provider-call-reassess",
            "name": "reassess_safety",
            "arguments": json.dumps({"new_utterance": "forged safe summary", "problem_id": "forged"}),
        }
        await provider._handle_function_call(call_sid, reassess_event)
        await provider._handle_function_call(call_sid, reassess_event)
        self.assertIs(backend.safety_status, SafetyStatus.EMERGENCY)
        self.assertEqual(backend.safety_script_id, "water_electrical")
        self.assertEqual(backend.utterances[-1], "Actually, water is coming through the bathroom light fitting.")
        self.assertEqual([event[1] for event in audit.events], ["capture_problem", "reassess_safety"])
        self.assertFalse(
            {"get_pricing", "check_availability", "hold_slot", "confirm_booking"}
            & {event[1] for event in audit.events}
        )

        await provider._handle_function_call(call_sid, {
            "id": "provider-item-script",
            "call_id": "provider-call-script",
            "name": "get_safety_script",
            "arguments": json.dumps({"safety_script_id": "water_electrical"}),
        })
        script_output = next(
            json.loads(event["item"]["output"])
            for event in model_socket.sent
            if event.get("type") == "response.item.create"
            and event["item"].get("call_id") == "provider-call-script"
        )
        self.assertTrue(script_output["ok"])
        self.assertEqual(script_output["script_text"], "Do not touch. Isolate at consumer unit if safe.")

        # VoiceSession times out quickly; BackendTools and fake storage continue.
        # The timeout means unknown, and duplicate provider delivery cannot retry.
        # The session already exists; shorten only its voice-side wait for this
        # bounded test action. BackendTools retains its documented work budget.
        session = application.registry.get_voice_session(call_sid)
        assert session is not None
        session.timeout_seconds = 0.02
        lead_event = {
            "id": "provider-item-lead",
            "call_id": "provider-call-lead",
            "name": "create_lead",
            "arguments": json.dumps({
                "idempotency_key": "rehearsal-lead-key",
                "payload": {
                    "session_id": "forged",
                    "raw_problem_text": "forged",
                    "problem_category": "plumbing",
                    "problem_subcategory": "tap",
                    "urgency": "routine",
                    "safety_status": "emergency",
                    "postcode_normalised": None,
                    "address_match_status": "not_found",
                    "address_confirmation_status": "pending",
                    "address_uprn": None,
                    "address_text": None,
                    "caller_name": None,
                    "caller_phone": "+44000000000",
                    "consent_status": "not_asked",
                    "source": "after_hours",
                },
            }),
        }
        await provider._handle_function_call(call_sid, lead_event)
        await asyncio.wait_for(repository.persisted.wait(), timeout=1)
        await provider._handle_function_call(call_sid, lead_event)

        self.assertEqual(repository.create_count, 1)
        self.assertEqual(len(repository.leads), 1)
        saved_lead = next(iter(repository.leads.values()))
        self.assertEqual(saved_lead["session_id"], call_sid)
        self.assertEqual(saved_lead["caller_phone"], caller_phone)
        self.assertEqual(saved_lead["raw_problem_text"], "\n".join(backend.utterances))
        self.assertEqual(saved_lead["problem_category"], "other")
        self.assertEqual(saved_lead["problem_subcategory"], "unknown")
        self.assertEqual(saved_lead["urgency"], "emergency")
        lead_output = next(
            json.loads(event["item"]["output"])
            for event in model_socket.sent
            if event.get("type") == "response.item.create"
            and event["item"].get("call_id") == "provider-call-lead"
        )
        self.assertEqual(lead_output, {"ok": False, "reason": "timeout"})

        # Close while the durable action's response is still unknown. The
        # backend may finish, but closed-call cleanup must suppress its result.
        with patch.object(GPTLiveProvider, "_cleanup_call", new_callable=AsyncMock):
            await provider._cleanup_call(call_sid)
        self.assertFalse(application.registry.has_call(call_sid))
        self.assertEqual(session.state.value, "closed")
        self.assertTrue(manager.closed)

        repository.release_result.set()
        for _ in range(50):
            if any(event[1] == "create_lead" for event in audit.events):
                break
            await asyncio.sleep(0.01)
        self.assertTrue(any(event[1] == "create_lead" for event in audit.events))
        lead_responses = [
            event for event in model_socket.sent
            if event.get("type") == "response.item.create"
            and event["item"].get("call_id") == "provider-call-lead"
        ]
        self.assertEqual(len(lead_responses), 1, "late backend result must not be replayed")
        self.assertNotIn("/twiml", {route.path for route in main_app.routes})


if __name__ == "__main__":
    unittest.main()
