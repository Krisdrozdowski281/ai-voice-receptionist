"""Mock-only assembly tests for the isolated TAC voice application."""

from __future__ import annotations

import unittest

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from tac.core.config import TACConfig
from tac.core.tac import TAC
from tac.models.voice import TwiMLRequest
from twilio.request_validator import RequestValidator

from app.main import app as main_app
from app.twilio_app import create_tac_voice_application
from app.twilio_backend_tools import PILOT_BACKEND_TOOL_NAMES
from tests.test_twilio_call_context import BackendProbe


def make_tac() -> TAC:
    return TAC(TACConfig(
        account_sid="AC00000000000000000000000000000001",
        auth_token="test-auth-token-only",
        api_key="SK00000000000000000000000000000001",
        api_secret="test-api-secret-only",
        phone_number="+447700900000",
        voice_public_domain="voice.example.test",
    ))


def make_application(*, clock=lambda: 0.0):
    return create_tac_voice_application(
        tac=make_tac(),
        openai_api_key="test-openai-key-only",
        backend_model="gpt-5.6-mini",
        session_instructions="test-only receptionist instructions",
        disclosure_text="test-only automation disclosure",
        tool_descriptions={name: f"Test-only description for {name}" for name in PILOT_BACKEND_TOOL_NAMES},
        backend_factory=BackendProbe,
        transcript_provider=lambda call_sid: f"trusted words for {call_sid}",
        interruption_event_mapper=lambda event: False,
        clock=clock,
    )


class TwilioApplicationFactoryTests(unittest.IsolatedAsyncioTestCase):
    async def test_missing_or_blank_business_configuration_fails_closed(self) -> None:
        kwargs = {
            "tac": make_tac(),
            "openai_api_key": "test-only",
            "backend_model": "test-model",
            "session_instructions": "test instructions",
            "disclosure_text": "test disclosure",
            "tool_descriptions": {name: f"Description {name}" for name in PILOT_BACKEND_TOOL_NAMES},
            "backend_factory": BackendProbe,
            "transcript_provider": lambda _: "caller words",
            "interruption_event_mapper": lambda _: False,
        }
        for field, bad_value in (("disclosure_text", " "), ("session_instructions", "")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                create_tac_voice_application(**(kwargs | {field: bad_value}))
        incomplete = dict(kwargs["tool_descriptions"])
        incomplete.pop(PILOT_BACKEND_TOOL_NAMES[0])
        with self.assertRaises(ValueError):
            create_tac_voice_application(**(kwargs | {"tool_descriptions": incomplete}))
        missing_mapper = dict(kwargs)
        missing_mapper.pop("interruption_event_mapper")
        with self.assertRaisesRegex(ValueError, "interruption event mapper"):
            create_tac_voice_application(**missing_mapper)

    async def test_signed_handler_registers_call_before_disclosure_stream_twiml(self) -> None:
        application = make_application()
        request = TwiMLRequest.from_form({
            "CallSid": "CA-factory",
            "From": "+447700900001",
        })
        xml = await application.channel.handle_incoming_call(request)
        self.assertTrue(application.registry.has_call("CA-factory"))
        self.assertLess(xml.index("<Say>"), xml.index("<Connect>"))
        self.assertIn("wss://voice.example.test/ws", xml)
        self.assertEqual(application.channel._provider.config.tools, [])
        self.assertEqual(application.channel._provider.config.default_session_config["instructions"], "test-only receptionist instructions")

    async def test_tac_http_route_rejects_unsigned_request_and_main_is_unchanged(self) -> None:
        application = make_application()
        paths = {route.path for route in application.app.routes}
        self.assertIn("/twiml", paths)
        self.assertIn("/ws", paths)
        main_paths = {route.path for route in main_app.routes}
        self.assertNotIn("/twiml", main_paths)
        with TestClient(application.app) as client:
            response = client.post("/twiml", data={"CallSid": "CA-unsigned"})
            with self.assertRaises(WebSocketDisconnect):
                with client.websocket_connect("/ws"):
                    pass
        self.assertGreaterEqual(response.status_code, 400)
        self.assertFalse(application.registry.has_call("CA-unsigned"))

    async def test_stream_start_after_deadline_is_rejected_before_tac_state_creation(self) -> None:
        now = [10.0]
        application = make_application(clock=lambda: now[0])
        request = TwiMLRequest.from_form({
            "CallSid": "CA-late",
            "From": "+447700900002",
        })
        await application.channel.handle_incoming_call(request)
        now[0] = 15.01
        with self.assertRaisesRegex(ValueError, "disclosure deadline exceeded"):
            application.channel._provider._register_call(
                {"callSid": "CA-late"}, object()
            )
        self.assertFalse(application.registry.has_call("CA-late"))
        self.assertNotIn("CA-late", application.channel._provider._calls)

    async def test_deadline_starts_before_backend_factory_work(self) -> None:
        now = [10.0]
        application = create_tac_voice_application(
            tac=make_tac(),
            openai_api_key="test-openai-key-only",
            backend_model="gpt-5.6-mini",
            session_instructions="test-only receptionist instructions",
            disclosure_text="test-only automation disclosure",
            tool_descriptions={name: f"Test-only description for {name}" for name in PILOT_BACKEND_TOOL_NAMES},
            backend_factory=lambda call_sid: (now.__setitem__(0, now[0] + 1) or BackendProbe(call_sid)),
            transcript_provider=lambda call_sid: f"trusted words for {call_sid}",
            interruption_event_mapper=lambda event: False,
            clock=lambda: now[0],
        )
        form = {"CallSid": "CA-slow-backend", "From": "+447700900003"}
        signature = RequestValidator("test-auth-token-only").compute_signature(
            "http://testserver/twiml", form
        )
        with TestClient(application.app) as client:
            response = client.post(
                "/twiml", data=form,
                headers={"X-Twilio-Signature": signature},
            )
        self.assertEqual(response.status_code, 200, response.text)
        binding = application.registry._calls["CA-slow-backend"]
        self.assertEqual(binding.created_at, 10.0)
        now[0] = 15.01
        with self.assertRaisesRegex(ValueError, "disclosure deadline exceeded"):
            application.channel._provider._register_call(
                {"callSid": "CA-slow-backend"}, object()
            )


if __name__ == "__main__":
    unittest.main()
