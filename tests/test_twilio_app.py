"""Mock-only assembly tests for the isolated TAC voice application."""

from __future__ import annotations

import unittest

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from tac.core.config import TACConfig
from tac.core.tac import TAC
from tac.models.voice import TwiMLRequest
from twilio.request_validator import RequestValidator

from app.main import app as main_app, create_application
from app.twilio_app import create_tac_voice_application
from app.twilio_backend_tools import PILOT_BACKEND_TOOL_NAMES
from app.twilio_receptionist_copy import build_receptionist_copy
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


def make_application(*, business_name="Moss & Ember Heating", clock=lambda: 0.0):
    copy = build_receptionist_copy(business_name)
    return create_tac_voice_application(
        tac=make_tac(),
        openai_api_key="test-openai-key-only",
        backend_model="gpt-5.6-mini",
        session_instructions=copy.session_instructions,
        disclosure_text=copy.disclosure_text,
        tool_descriptions=dict(copy.tool_descriptions),
        backend_factory=BackendProbe,
        transcript_provider=lambda call_sid: f"trusted words for {call_sid}",
        clock=clock,
    )


class TwilioApplicationFactoryTests(unittest.IsolatedAsyncioTestCase):
    async def test_provider_config_hides_api_key_from_repr_and_serialization(self) -> None:
        application = make_application()
        config = application.channel._provider.config
        secret = "test-openai-key-only"

        self.assertEqual(config.openai_api_key, secret)
        self.assertNotIn(secret, repr(config))
        self.assertNotIn("openai_api_key", config.model_dump())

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
        }
        for field, bad_value in (("disclosure_text", " "), ("session_instructions", "")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                create_tac_voice_application(**(kwargs | {field: bad_value}))
        incomplete = dict(kwargs["tool_descriptions"])
        incomplete.pop(PILOT_BACKEND_TOOL_NAMES[0])
        with self.assertRaises(ValueError):
            create_tac_voice_application(**(kwargs | {"tool_descriptions": incomplete}))

    async def test_signed_handler_registers_call_before_disclosure_stream_twiml(self) -> None:
        application = make_application(business_name="Foxglove & Finch Heating")
        request = TwiMLRequest.from_form({
            "CallSid": "CA-factory",
            "From": "+447700900001",
        })
        xml = await application.channel.handle_incoming_call(request)
        self.assertTrue(application.registry.has_call("CA-factory"))
        self.assertLess(xml.index("<Say>"), xml.index("<Connect>"))
        self.assertIn(
            "This is an automated assistant for Foxglove &amp; Finch Heating.",
            xml,
        )
        self.assertIn("wss://voice.example.test/ws", xml)
        self.assertEqual(application.channel._provider.config.tools, [])
        session_config = application.channel._provider.config.default_session_config
        self.assertEqual(
            session_config["instructions"],
            build_receptionist_copy("Foxglove & Finch Heating").session_instructions,
        )
        tools = session_config["delegation"]["responses"]["tools"]
        descriptions = {tool["name"]: tool["description"] for tool in tools}
        self.assertEqual(
            descriptions,
            dict(build_receptionist_copy("Foxglove & Finch Heating").tool_descriptions),
        )

    async def test_tac_http_route_rejects_unsigned_request_and_main_is_unchanged(self) -> None:
        application = make_application(business_name="Blue Lantern Locksmiths")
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

    async def test_explicit_host_composition_routes_signed_twiml_and_keeps_default_closed(
        self,
    ) -> None:
        voice_application = make_application(business_name="Maple & Slate Plumbing")
        composed_app = create_application(tac_voice_app=voice_application.app)
        form = {"CallSid": "CA-composed", "From": "+447700900004"}
        proxy_headers = {
            "X-Forwarded-Proto": "https",
            "X-Forwarded-Host": "voice.example.test",
        }
        signature = RequestValidator("test-auth-token-only").compute_signature(
            "https://voice.example.test/twiml", form
        )

        with TestClient(composed_app) as client:
            self.assertEqual(client.get("/health").status_code, 200)
            unsigned = client.post("/twiml", data=form, headers=proxy_headers)
            self.assertGreaterEqual(unsigned.status_code, 400)
            forged = client.post(
                "/twiml", data=form,
                headers=proxy_headers | {"X-Twilio-Signature": "forged-signature"},
            )
            self.assertEqual(forged.status_code, 403)
            self.assertFalse(voice_application.registry.has_call("CA-composed"))
            response = client.post(
                "/twiml", data=form,
                headers=proxy_headers | {"X-Twilio-Signature": signature},
            )
            browser_session = client.post("/browser/session", json={"sdp": "offer"})
            with self.assertRaises(WebSocketDisconnect):
                with client.websocket_connect(
                    "/ws",
                    headers=proxy_headers | {"X-Twilio-Signature": "forged-signature"},
                ):
                    pass
            with self.assertRaises(WebSocketDisconnect):
                with client.websocket_connect("/ws"):
                    pass

        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn(
            "This is an automated assistant for Maple &amp; Slate Plumbing.",
            response.text,
        )
        self.assertEqual(browser_session.status_code, 401)
        self.assertTrue(voice_application.registry.has_call("CA-composed"))
        self.assertFalse(
            any(getattr(route, "name", None) == "tac-voice" for route in main_app.routes)
        )
        voice_application.registry.close_call("CA-composed")

    async def test_stream_start_after_deadline_is_rejected_before_tac_state_creation(self) -> None:
        now = [10.0]
        application = make_application(
            business_name="Juniper Vale Heating", clock=lambda: now[0]
        )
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
            **_copy_kwargs("Copper Kite Plumbing"),
            backend_factory=lambda call_sid: (now.__setitem__(0, now[0] + 1) or BackendProbe(call_sid)),
            transcript_provider=lambda call_sid: f"trusted words for {call_sid}",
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


def _copy_kwargs(business_name: str) -> dict[str, object]:
    copy = build_receptionist_copy(business_name)
    return {
        "session_instructions": copy.session_instructions,
        "disclosure_text": copy.disclosure_text,
        "tool_descriptions": dict(copy.tool_descriptions),
    }


if __name__ == "__main__":
    unittest.main()
