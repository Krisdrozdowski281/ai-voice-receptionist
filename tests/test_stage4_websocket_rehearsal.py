# Layer: backend/provider integration tests. Verifies ARCHITECTURE.md clauses
# 6.1, 6.2, 7, 8.8, 8.9 and 9 using in-process ASGI and fake wire transports only.
"""Signed WebSocket stream lifecycle through the installed TAC handler."""

from __future__ import annotations

import asyncio
import base64
import json
import unittest
from contextlib import ExitStack
from unittest.mock import AsyncMock, patch
from xml.etree import ElementTree

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from tac.core.tac import TAC
from twilio.request_validator import RequestValidator

from app.backend_tools import BackendTools
from app.main import create_application
from app.twilio_app import create_tac_voice_application
from app.twilio_receptionist_copy import build_receptionist_copy
from app.twilio_transcript import OpenAIRealtimeConnectionFactory, TRANSCRIPTION_WEBSOCKET_URL
from app.twilio_voice_config import build_tac_voice_config
from app.voice_credentials import load_voice_credentials
from tests.test_backend_tools import (
    FixedAssessor, MemoryAudit, MemoryProblems, MemoryRepository, lead_arguments,
)
from tests.test_twilio_voice_config import FAKE_TWILIO
from tests.test_voice_credentials import FAKE_ENV


MODEL_WEBSOCKET_URL = "wss://api.openai.com/v1/live/sessions"
CALLER_AUDIO = base64.b64encode(b"\xff" * 160).decode("ascii")
ASSISTANT_AUDIO = base64.b64encode(b"\xfe" * 160).decode("ascii")
CALLER_TEXT = "The kitchen tap is dripping."


class FakeWireSocket:
    """JSON wire socket with synthetic acknowledgments and caller turns."""

    def __init__(self, *, transcription: bool = False) -> None:
        self.transcription = transcription
        self.events = asyncio.Queue()
        self.sent = []
        self.closed = False
        self.turn = 0

    def __aiter__(self):
        return self

    async def __anext__(self):
        event = await self.events.get()
        if event is None:
            raise StopAsyncIteration
        return event

    async def emit(self, event: dict) -> None:
        await self.events.put(json.dumps(event))

    async def send(self, payload: str) -> None:
        if self.closed:
            raise BrokenPipeError("fake wire socket is closed")
        event = json.loads(payload)
        self.sent.append(event)
        if event["type"] == "session.start":
            await self.emit({"type": "session.started", "session": {"id": "fake-live-session"}})
        elif event["type"] == "session.close":
            await self.emit({"type": "session.closed", "event_id": "fake-session-closed"})
        elif self.transcription and event["type"] == "session.update":
            await self.emit({"type": "session.updated", "session": event["session"]})
        elif self.transcription and event["type"] == "input_audio_buffer.append":
            self.turn += 1
            item_id = f"fake-caller-{self.turn}"
            for response in (
                {"type": "input_audio_buffer.speech_started"},
                {"type": "input_audio_buffer.speech_stopped"},
                {"type": "input_audio_buffer.committed", "item_id": item_id},
                {"type": "conversation.item.input_audio_transcription.completed",
                 "event_id": f"completed-{self.turn}", "item_id": item_id, "transcript": CALLER_TEXT},
            ):
                await self.emit(response)

    async def close(self) -> None:
        if not self.closed:
            self.closed = True
            await self.events.put(None)


class Stage4WebSocketRehearsalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.models = []
        self.transcripts = []
        self.backends = {}
        self.audits = {}
        self.fallback = AsyncMock(return_value="untrusted fallback")
        patches = ExitStack()
        self.addCleanup(patches.close)
        # Keep SDK telemetry at the external boundary; retain lifecycle logic.
        for module in (
            "tac.channels.base", "tac.channels.voice.channel",
            "tac.channels.voice.media_streams.gpt_live.provider",
        ):
            patches.enter_context(patch(f"{module}.track_event"))
        self.model_connect = patches.enter_context(patch(
            "tac.channels.voice.media_streams.gpt_live.provider.websockets.connect",
            new_callable=AsyncMock, side_effect=self.connect_model,
        ))
        transcription_factory = OpenAIRealtimeConnectionFactory(
            "fake-openai-wire-key", websocket_connect=self.connect_transcription,
        )
        patches.enter_context(patch(
            "app.twilio_app.OpenAIRealtimeConnectionFactory", return_value=transcription_factory,
        ))
        def make_backend(call_sid):
            audit = self.audits[call_sid] = MemoryAudit()
            backend = self.backends[call_sid] = BackendTools(
                MemoryProblems(), MemoryRepository(), FixedAssessor(),
                session_id=call_sid, audit=audit,
            )
            return backend

        credentials = load_voice_credentials(FAKE_ENV)
        copy = build_receptionist_copy("Offline Stream Heating")
        self.voice = create_tac_voice_application(
            tac=TAC(build_tac_voice_config(credentials, **FAKE_TWILIO)),
            openai_api_key=credentials.openai_api_key.get_secret_value(),
            backend_model="test-model-only",
            session_instructions=copy.session_instructions,
            disclosure_text=copy.disclosure_text,
            tool_descriptions=dict(copy.tool_descriptions),
            backend_factory=make_backend, transcript_provider=self.fallback,
            clock=lambda: 0.0,
        )
        self.host = create_application(tac_voice_app=self.voice.app)
        self.provider = self.voice.channel._provider

    async def connect_model(self, url, **_kwargs):
        self.assertEqual(url, MODEL_WEBSOCKET_URL)
        socket = FakeWireSocket()
        self.models.append(socket)
        return socket

    async def connect_transcription(self, url, **_kwargs):
        self.assertEqual(url, TRANSCRIPTION_WEBSOCKET_URL)
        socket = FakeWireSocket(transcription=True)
        self.transcripts.append(socket)
        return socket

    def headers(self, path: str, form: dict | None = None) -> dict:
        scheme = "wss" if path == "/ws" else "https"
        signature = RequestValidator(FAKE_ENV["TWILIO_AUTH_TOKEN"]).compute_signature(
            f"{scheme}://voice.example.test{path}", form or {},
        )
        return {"X-Forwarded-Proto": "https", "X-Forwarded-Host": "voice.example.test",
                "X-Twilio-Signature": signature}

    def register_inbound(self, client: TestClient, call_sid: str) -> None:
        form = {"CallSid": call_sid, "From": "+447700900123"}
        response = client.post("/twiml", data=form, headers=self.headers("/twiml", form))
        self.assertEqual(response.status_code, 200)
        root = ElementTree.fromstring(response.text)
        self.assertEqual([child.tag for child in root], ["Say", "Connect"])
        self.assertIn("automated assistant for Offline Stream Heating", root.find("Say").text)
        self.assertEqual(root.find("Connect/Stream").attrib["url"], "wss://voice.example.test/ws")

    async def await_condition(self, predicate) -> None:
        async def wait():
            while not predicate():
                await asyncio.sleep(0.001)
        await asyncio.wait_for(wait(), timeout=2)

    def wait(self, client: TestClient, predicate) -> None:
        client.portal.call(self.await_condition, predicate)

    async def receive_output(self, websocket) -> dict:
        # Bound the in-process TestClient receive so a routing regression fails
        # instead of leaving the test waiting for a missing outbound frame.
        message = await asyncio.wait_for(websocket._send_rx.receive(), timeout=2)
        self.assertEqual(message["type"], "websocket.send")
        return json.loads(message["text"])

    def start_stream(self, client: TestClient, websocket, call_sid: str) -> None:
        websocket.send_json({"event": "connected", "protocol": "Call", "version": "1.0.0"})
        websocket.send_json({"event": "start", "start": {
            "callSid": call_sid, "streamSid": "MZ-offline-stream",
            "mediaFormat": {"encoding": "audio/x-mulaw", "sampleRate": 8000, "channels": 1},
        }})
        self.wait(client, lambda: bool(self.models) and bool(self.transcripts)
                  and self.voice.registry.has_active_call(call_sid))
        self.assertEqual(self.models[0].sent[0]["type"], "session.start")
        self.assertEqual(self.models[0].sent[0]["session"]["model"], "gpt-live-1.2")
        self.assertEqual(self.models[0].sent[0]["session"]["audio"]["format"],
                         {"type": "audio/pcmu", "rate": 8000})
        self.assertEqual(self.transcripts[0].sent[0]["type"], "session.update")

    def send_caller_audio(self, client: TestClient, websocket, call_sid: str) -> None:
        websocket.send_json({"event": "media", "streamSid": "MZ-offline-stream",
                             "media": {"track": "inbound", "payload": CALLER_AUDIO}})
        self.wait(client, lambda: self.voice.registry.latest_completed_utterance(call_sid) == CALLER_TEXT)
        self.assertIn({"type": "session.input_audio.append", "audio": CALLER_AUDIO}, self.models[0].sent)
        self.assertIn({"type": "input_audio_buffer.append", "audio": CALLER_AUDIO}, self.transcripts[0].sent)

    def assert_retired(self, client: TestClient, call_sid: str, sidecar) -> None:
        self.wait(client, lambda: not self.voice.registry.has_call(call_sid))
        self.assertNotIn(call_sid, self.provider._calls)
        self.assertNotIn(call_sid, self.voice.channel._conversations)
        self.assertTrue(self.models[0].closed)
        self.assertTrue(self.transcripts[0].closed)
        self.assertTrue(sidecar._task.done())
        self.fallback.assert_not_awaited()

    def call_tool(self, client, websocket, tool, arguments, label, *, duplicate=False) -> dict:
        """Dispatch real provider events; audio is a barrier after all copies."""
        event = {"type": "response.event", "event": {
            "type": "response.output_item.done", "item": {
                "type": "function_call", "status": "completed", "id": f"item-{label}",
                "call_id": f"tool-{label}", "name": tool, "arguments": json.dumps(arguments),
            },
        }}
        client.portal.call(self.models[0].emit, event)
        if duplicate:
            client.portal.call(self.models[0].emit, event)
        client.portal.call(self.models[0].emit, {"type": "session.output_audio.delta",
                                               "delta": ASSISTANT_AUDIO})
        self.assertEqual(client.portal.call(self.receive_output, websocket), {
            "event": "media", "streamSid": "MZ-offline-stream",
            "media": {"payload": ASSISTANT_AUDIO},
        })
        outputs = [e for e in self.models[0].sent if e["type"] == "response.item.create"
                   and e["item"]["call_id"] == f"tool-{label}"]
        self.assertEqual(len(outputs), 1, "each delegation must return exactly one result")
        return json.loads(outputs[0]["item"]["output"])

    def capture_for_callback(self, client, websocket, call_sid) -> None:
        self.send_caller_audio(client, websocket, call_sid)
        captured = self.call_tool(client, websocket, "capture_problem", {
            "raw_text": "model-generated summary", "session_id": "CA-forged",
        }, "problem")
        self.assertTrue(captured["ok"])
        self.assertFalse(captured["safety_flag"])
        self.assertEqual(captured["raw_text"], CALLER_TEXT)

    def callback_lead_arguments(self) -> dict:
        arguments = lead_arguments("offline-lead")
        arguments["payload"].update(
            session_id="CA-forged", raw_problem_text="model-generated summary",
            caller_phone="+447700900999", caller_name="Fictional Caller",
            problem_category="locksmith", problem_subcategory="lockout",
            postcode_normalised=None, address_text=None, address_match_status="not_found",
        )
        return arguments

    def notification_arguments(self) -> dict:
        return {"lead_id": "offline-lead", "template": "lead_created",
                "idempotency_key": "offline-notification"}

    def test_manual_callback_flow_commits_once_and_notification_stays_pending(self) -> None:
        call_sid = "CA-callback-flow"
        with TestClient(self.host) as client:
            self.register_inbound(client, call_sid)
            with client.websocket_connect("/ws", headers=self.headers("/ws")) as websocket:
                self.start_stream(client, websocket, call_sid)
                sidecar = self.voice.registry._calls[call_sid].transcript_sidecar
                self.capture_for_callback(client, websocket, call_sid)
                for attempt in range(2):
                    self.assertEqual(self.call_tool(client, websocket, "validate_postcode", {
                        "postcode_raw": "unknown postcode",
                    }, f"postcode-{attempt}"), {"ok": False, "reason": "invalid_input"})
                repository = self.backends[call_sid].repository
                with patch.object(repository, "create_lead", wraps=repository.create_lead) as create:
                    for label in ("lead", "lead-reconcile"):
                        self.assertEqual(self.call_tool(client, websocket, "create_lead",
                            self.callback_lead_arguments(), label, duplicate=True),
                            {"ok": True, "lead_id": "offline-lead"})
                    self.assertEqual(create.await_count, 2)
                self.assertEqual(len(repository.leads), 1)
                stored = repository.leads["offline-lead"]
                self.assertEqual(stored["session_id"], call_sid)
                self.assertEqual(stored["raw_problem_text"], CALLER_TEXT)
                self.assertEqual(stored["caller_phone"], "+447700900123")
                self.assertEqual((stored["problem_category"], stored["problem_subcategory"]),
                                 ("plumbing", "tap"))
                self.assertEqual(stored["caller_name"], "Fictional Caller")
                self.assertEqual(stored["source"], "after_hours")
                self.assertEqual(stored["consent_status"], "not_asked")
                self.assertIsNone(stored["postcode_normalised"])
                self.assertIsNone(stored["address_text"])
                self.assertIsNone(stored["address_uprn"])
                with patch.object(repository, "enqueue_sms", wraps=repository.enqueue_sms) as enqueue:
                    for label in ("notification", "notification-reconcile"):
                        self.assertEqual(self.call_tool(client, websocket, "send_owner_sms",
                            self.notification_arguments(), label, duplicate=True),
                            {"ok": True, "delivery_status": "pending", "delivered_at": None})
                    self.assertEqual(enqueue.await_count, 2)
                self.assertEqual(len(repository.sms), 1)
                self.assertEqual(self.call_tool(client, websocket, "escalate_to_human", {
                    "lead_id": "offline-lead", "reason": "postcode capture failed twice",
                }, "callback"), {"ok": True, "method": "callback"})
                self.assertEqual([e[1] for e in self.audits[call_sid].events], [
                    "capture_problem", "validate_postcode", "validate_postcode",
                    "create_lead", "create_lead", "send_owner_sms", "send_owner_sms",
                    "escalate_to_human",
                ])
                websocket.send_json({"event": "stop"})
                self.assert_retired(client, call_sid, sidecar)
                self.assertEqual(len(repository.leads), 1)
                self.assertEqual(len(repository.sms), 1)

    def test_failed_lead_commit_does_not_authorize_notification_or_callback(self) -> None:
        call_sid = "CA-failed-lead"
        with TestClient(self.host) as client:
            self.register_inbound(client, call_sid)
            with client.websocket_connect("/ws", headers=self.headers("/ws")) as websocket:
                self.start_stream(client, websocket, call_sid)
                sidecar = self.voice.registry._calls[call_sid].transcript_sidecar
                self.capture_for_callback(client, websocket, call_sid)
                repository = self.backends[call_sid].repository
                with patch.object(repository, "create_lead", side_effect=OSError("private storage detail")) as create:
                    self.assertEqual(self.call_tool(client, websocket, "create_lead",
                        self.callback_lead_arguments(), "lead", duplicate=True),
                        {"ok": False, "reason": "unavailable"})
                    self.assertEqual(create.await_count, 1)
                with patch.object(repository, "enqueue_sms", wraps=repository.enqueue_sms) as enqueue:
                    self.assertEqual(self.call_tool(client, websocket, "send_owner_sms",
                        self.notification_arguments(), "notification"),
                        {"ok": False, "reason": "not_found"})
                    enqueue.assert_not_awaited()
                self.assertEqual(self.call_tool(client, websocket, "escalate_to_human", {
                    "lead_id": "offline-lead", "reason": "manual callback",
                }, "callback"), {"ok": False, "reason": "not_found"})
                self.assertEqual(repository.leads, {})
                self.assertEqual(repository.sms, {})
                self.assertNotIn("private storage detail", json.dumps(self.models[0].sent))
                websocket.send_json({"event": "stop"})
                self.assert_retired(client, call_sid, sidecar)

    def test_committed_lead_with_failed_audit_requires_acknowledged_reconciliation(self) -> None:
        call_sid = "CA-lead-audit-failed"
        with TestClient(self.host) as client:
            self.register_inbound(client, call_sid)
            with client.websocket_connect("/ws", headers=self.headers("/ws")) as websocket:
                self.start_stream(client, websocket, call_sid)
                sidecar = self.voice.registry._calls[call_sid].transcript_sidecar
                self.capture_for_callback(client, websocket, call_sid)
                repository = self.backends[call_sid].repository
                with patch.object(repository, "create_lead", wraps=repository.create_lead) as create:
                    with patch.object(self.audits[call_sid], "record", side_effect=OSError("private audit detail")):
                        self.assertEqual(self.call_tool(client, websocket, "create_lead",
                            self.callback_lead_arguments(), "lead", duplicate=True),
                            {"ok": False, "reason": "unavailable"})
                    self.assertEqual(create.await_count, 1)
                    self.assertIn("offline-lead", repository.leads)
                    with patch.object(repository, "enqueue_sms", wraps=repository.enqueue_sms) as enqueue:
                        self.assertEqual(self.call_tool(client, websocket, "send_owner_sms",
                            self.notification_arguments(), "notification-before-reconcile"),
                            {"ok": False, "reason": "not_found"})
                        enqueue.assert_not_awaited()
                    self.assertEqual(self.call_tool(client, websocket, "escalate_to_human", {
                        "lead_id": "offline-lead", "reason": "manual callback",
                    }, "callback-before-reconcile"), {"ok": False, "reason": "not_found"})
                    self.assertEqual(self.call_tool(client, websocket, "create_lead",
                        self.callback_lead_arguments(), "lead-reconcile", duplicate=True),
                        {"ok": True, "lead_id": "offline-lead"})
                    self.assertEqual(create.await_count, 2)
                self.assertEqual(len(repository.leads), 1)
                self.assertEqual(self.call_tool(client, websocket, "send_owner_sms",
                    self.notification_arguments(), "notification-after-reconcile"),
                    {"ok": True, "delivery_status": "pending", "delivered_at": None})
                self.assertEqual(len(repository.sms), 1)
                self.assertNotIn("private audit detail", json.dumps(self.models[0].sent))
                websocket.send_json({"event": "stop"})
                self.assert_retired(client, call_sid, sidecar)

    def test_unknown_notification_enqueue_reconciles_without_duplicate_or_auto_replay(self) -> None:
        call_sid = "CA-notification-unknown"
        with TestClient(self.host) as client:
            self.register_inbound(client, call_sid)
            with client.websocket_connect("/ws", headers=self.headers("/ws")) as websocket:
                self.start_stream(client, websocket, call_sid)
                sidecar = self.voice.registry._calls[call_sid].transcript_sidecar
                self.capture_for_callback(client, websocket, call_sid)
                self.assertEqual(self.call_tool(client, websocket, "create_lead",
                    self.callback_lead_arguments(), "lead"),
                    {"ok": True, "lead_id": "offline-lead"})
                repository = self.backends[call_sid].repository
                original_enqueue = repository.enqueue_sms
                attempts = 0

                async def uncertain_enqueue(request):
                    nonlocal attempts
                    attempts += 1
                    result = await original_enqueue(request)
                    if attempts == 1:
                        # Simulate a committed queue write with a lost response.
                        raise OSError("private enqueue response detail")
                    return result

                with patch.object(repository, "enqueue_sms", side_effect=uncertain_enqueue) as enqueue:
                    self.assertEqual(self.call_tool(client, websocket, "send_owner_sms",
                        self.notification_arguments(), "notification", duplicate=True),
                        {"ok": False, "reason": "unavailable"})
                    self.assertEqual(enqueue.await_count, 1)
                    self.assertEqual(len(repository.sms), 1)
                    self.assertEqual(self.call_tool(client, websocket, "send_owner_sms",
                        self.notification_arguments(), "notification-reconcile", duplicate=True),
                        {"ok": True, "delivery_status": "pending", "delivered_at": None})
                    self.assertEqual(enqueue.await_count, 2)
                self.assertEqual(len(repository.leads), 1)
                self.assertEqual(len(repository.sms), 1)
                self.assertNotIn("private enqueue response detail", json.dumps(self.models[0].sent))
                websocket.send_json({"event": "stop"})
                self.assert_retired(client, call_sid, sidecar)
                self.assertEqual(len(repository.leads), 1)
                self.assertEqual(len(repository.sms), 1)

    def test_signed_stream_routes_audio_tools_and_stop_cleanup(self) -> None:
        call_sid = "CA-websocket-stop"
        with TestClient(self.host) as client:
            self.register_inbound(client, call_sid)
            with client.websocket_connect("/ws", headers=self.headers("/ws")) as websocket:
                self.start_stream(client, websocket, call_sid)
                sidecar = self.voice.registry._calls[call_sid].transcript_sidecar
                self.send_caller_audio(client, websocket, call_sid)
                event = {"type": "response.event", "event": {
                    "type": "response.output_item.done", "item": {
                        "type": "function_call", "status": "completed", "id": "item-capture",
                        "call_id": "tool-capture", "name": "capture_problem",
                        "arguments": json.dumps({"raw_text": "forged model text", "session_id": "forged"}),
                    },
                }}
                client.portal.call(self.models[0].emit, event)
                client.portal.call(self.models[0].emit, event)
                # This output frame follows both tool events in the fake wire
                # queue, proving the duplicate was processed before assertions.
                client.portal.call(self.models[0].emit, {"type": "session.output_audio.delta",
                                                       "delta": ASSISTANT_AUDIO})
                self.assertEqual(client.portal.call(self.receive_output, websocket), {
                    "event": "media", "streamSid": "MZ-offline-stream",
                    "media": {"payload": ASSISTANT_AUDIO},
                })
                outputs = [e for e in self.models[0].sent if e["type"] == "response.item.create"]
                self.assertEqual(len(outputs), 1)
                self.assertTrue(json.loads(outputs[0]["item"]["output"])["ok"])
                self.assertEqual(self.backends[call_sid].utterances, (CALLER_TEXT,))
                self.assertEqual([event[1] for event in self.audits[call_sid].events], ["capture_problem"])
                session = self.voice.registry.get_voice_session(call_sid)
                websocket.send_json({"event": "stop", "streamSid": "MZ-offline-stream"})
                self.assert_retired(client, call_sid, sidecar)
                self.assertEqual(session.state.value, "closed")
                self.assertEqual(sum(e["type"] == "session.close" for e in self.models[0].sent), 1)

    def test_caller_disconnect_retires_both_fake_connections(self) -> None:
        call_sid = "CA-websocket-disconnect"
        with TestClient(self.host) as client:
            self.register_inbound(client, call_sid)
            with client.websocket_connect("/ws", headers=self.headers("/ws")) as websocket:
                self.start_stream(client, websocket, call_sid)
                sidecar = self.voice.registry._calls[call_sid].transcript_sidecar
                self.send_caller_audio(client, websocket, call_sid)
                websocket.close(code=1001)
                self.assert_retired(client, call_sid, sidecar)

    def test_model_disconnect_retires_call_without_waiting_for_caller_stop(self) -> None:
        call_sid = "CA-websocket-model-ended"
        with TestClient(self.host) as client:
            self.register_inbound(client, call_sid)
            with client.websocket_connect("/ws", headers=self.headers("/ws")) as websocket:
                self.start_stream(client, websocket, call_sid)
                sidecar = self.voice.registry._calls[call_sid].transcript_sidecar
                self.send_caller_audio(client, websocket, call_sid)
                client.portal.call(self.models[0].close)
                self.assert_retired(client, call_sid, sidecar)

    def test_forged_websocket_signature_starts_no_transport(self) -> None:
        call_sid = "CA-websocket-forged"
        with TestClient(self.host) as client:
            self.register_inbound(client, call_sid)
            with self.assertRaises(WebSocketDisconnect) as failure:
                with client.websocket_connect("/ws", headers=self.headers("/ws") | {
                    "X-Twilio-Signature": "forged-signature",
                }):
                    pass
            self.assertEqual(failure.exception.code, 1008)
            self.model_connect.assert_not_awaited()
            self.assertEqual(self.transcripts, [])
            self.assertFalse(self.voice.registry.has_active_call(call_sid))
            self.voice.registry.close_call(call_sid)

    def test_signed_socket_without_signed_call_context_starts_no_transport(self) -> None:
        call_sid = "CA-websocket-no-inbound"
        with TestClient(self.host) as client:
            with patch.object(self.provider.logger, "error") as rejected:
                with client.websocket_connect("/ws", headers=self.headers("/ws")) as websocket:
                    websocket.send_json({"event": "start", "start": {
                        "callSid": call_sid, "streamSid": "MZ-unregistered-stream",
                    }})
                    self.wait(client, lambda: rejected.called)
                    self.assertIn("no signed inbound call context", rejected.call_args.kwargs["error"])
                    self.model_connect.assert_not_awaited()
                    self.assertEqual(self.transcripts, [])
                    self.assertFalse(self.voice.registry.has_call(call_sid))
                    self.assertNotIn(call_sid, self.provider._calls)
                    self.assertNotIn(call_sid, self.voice.channel._conversations)

    def test_second_socket_cannot_take_over_active_signed_call(self) -> None:
        call_sid = "CA-stream-owner"
        with TestClient(self.host) as client:
            self.register_inbound(client, call_sid)
            with client.websocket_connect("/ws", headers=self.headers("/ws")) as first:
                self.start_stream(client, first, call_sid)
                original = self.provider._calls[call_sid]
                sidecar = self.voice.registry._calls[call_sid].transcript_sidecar
                with patch.object(self.provider.logger, "error") as rejected:
                    with client.websocket_connect("/ws", headers=self.headers("/ws")) as second:
                        second.send_json({"event": "start", "start": {
                            "callSid": call_sid, "streamSid": "MZ-duplicate-socket",
                        }})
                        self.wait(client, lambda: rejected.called or self.model_connect.await_count > 1)
                        self.assertTrue(rejected.called, "second socket was allowed to claim the active call")
                        self.assertIs(self.provider._calls[call_sid], original)
                        self.assertEqual(self.model_connect.await_count, 1)
                        self.assertEqual(len(self.transcripts), 1)
                        self.assertIn("already has an active Media Stream", rejected.call_args.kwargs["error"])
                # Rejected socket cleanup must leave the original call usable.
                self.send_caller_audio(client, first, call_sid)
                first.send_json({"event": "stop"})
                self.assert_retired(client, call_sid, sidecar)

    def assert_second_start_rejected(self, *, switch_call: bool) -> None:
        call_sid, pending_sid = "CA-original-stream", "CA-other-pending"
        with TestClient(self.host) as client:
            self.register_inbound(client, call_sid)
            if switch_call:
                self.register_inbound(client, pending_sid)
            with client.websocket_connect("/ws", headers=self.headers("/ws")) as websocket:
                self.start_stream(client, websocket, call_sid)
                sidecar = self.voice.registry._calls[call_sid].transcript_sidecar
                with patch.object(self.provider.logger, "error") as rejected:
                    websocket.send_json({"event": "start", "start": {
                        "callSid": pending_sid if switch_call else call_sid,
                        "streamSid": "MZ-second-start",
                    }})
                    self.wait(client, lambda: rejected.called or self.model_connect.await_count > 1)
                    self.assertTrue(rejected.called, "socket was allowed to start a second stream")
                    self.assert_retired(client, call_sid, sidecar)
                    self.assertEqual(self.model_connect.await_count, 1)
                    self.assertEqual(len(self.transcripts), 1)
                    self.assertIn("already started on this WebSocket", rejected.call_args.kwargs["error"])
                    if switch_call:
                        self.assertTrue(self.voice.registry.has_call(pending_sid))
                        self.assertFalse(self.voice.registry.has_active_call(pending_sid))
                        self.assertNotIn(pending_sid, self.provider._calls)
                        self.assertNotIn(pending_sid, self.voice.channel._conversations)
                        self.voice.registry.close_call(pending_sid)

    def test_repeated_start_on_same_socket_is_rejected_and_original_retired(self) -> None:
        self.assert_second_start_rejected(switch_call=False)

    def test_same_socket_cannot_switch_to_another_pending_signed_call(self) -> None:
        self.assert_second_start_rejected(switch_call=True)


if __name__ == "__main__":
    unittest.main()
