# Layer: backend configuration tests. Verifies ARCHITECTURE.md clauses 6.1 and 9.
"""Fake-only configuration and signed inbound composition; no provider I/O."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from tac.core.config import TACConfig
from tac.core.tac import TAC
from twilio.request_validator import RequestValidator

from app.main import app as default_app, create_application
from app.twilio_app import create_tac_voice_application
from app.twilio_backend_tools import PILOT_BACKEND_TOOL_NAMES
from app.twilio_receptionist_copy import build_receptionist_copy
from app.twilio_voice_config import build_tac_voice_config
from app.voice_credentials import VoiceConfigurationError, VoiceCredentials, load_voice_credentials
from tests.test_twilio_call_context import BackendProbe
from tests.test_voice_credentials import FAKE_ENV


FAKE_TWILIO = {
    "twilio_api_key": "SK00000000000000000000000000000001",
    "twilio_api_secret": "fake-api-secret-config-only",
    "phone_number": "+447700900000",
    "voice_public_domain": "voice.example.test",
}


class TwilioVoiceConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        self.credentials = load_voice_credentials(FAKE_ENV)

    def test_config_preserves_sdk_access_but_excludes_secrets_and_phone_from_output(self) -> None:
        config = build_tac_voice_config(self.credentials, **FAKE_TWILIO)
        self.assertIsInstance(config, TACConfig)
        sensitive = {
            "account_sid": FAKE_ENV["TWILIO_ACCOUNT_SID"],
            "auth_token": FAKE_ENV["TWILIO_AUTH_TOKEN"],
            "api_key": FAKE_TWILIO["twilio_api_key"],
            "api_secret": FAKE_TWILIO["twilio_api_secret"],
            "phone_number": FAKE_TWILIO["phone_number"],
        }
        for field, value in sensitive.items():
            self.assertEqual(getattr(config, field), value)
            self.assertNotIn(field, config.model_dump())
            for output in (repr(config), str(config), config.model_dump_json()):
                self.assertNotIn(value, output)
        self.assertIsNone(config.conversation_configuration_id)
        self.assertIsNone(config.knowledge_base_id)
        self.assertIsNone(config.studio_handoff_flow_sid)
        self.assertIsNone(config.conversation_intelligence_config)

    def test_invalid_or_missing_explicit_fields_fail_without_echoing_inputs(self) -> None:
        for field in FAKE_TWILIO:
            for value in (None, "", " ", "fake-private\ninput", "${UNRELATED_SECRET}"):
                with self.subTest(field=field, value=value):
                    with self.assertRaises(VoiceConfigurationError) as caught:
                        build_tac_voice_config(self.credentials, **(FAKE_TWILIO | {field: value}))
                    self.assertNotIn("fake-private", str(caught.exception))
                    self.assertNotIn("UNRELATED_SECRET", str(caught.exception))

    def test_bad_api_key_and_phone_formats_fail_with_only_the_field_name(self) -> None:
        for field, value, name in (
            ("twilio_api_key", "AC" + "0" * 32, "TWILIO_API_KEY"),
            ("twilio_api_key", "SK-not-a-valid-id", "TWILIO_API_KEY"),
            ("twilio_api_secret", "your_twilio_api_secret", "TWILIO_API_SECRET"),
            ("phone_number", "07700900000", "TWILIO_PHONE_NUMBER"),
            ("phone_number", "+" + "4" * 16, "TWILIO_PHONE_NUMBER"),
        ):
            with self.subTest(field=field, value=value):
                with self.assertRaises(VoiceConfigurationError) as caught:
                    build_tac_voice_config(self.credentials, **(FAKE_TWILIO | {field: value}))
                self.assertIn(name, str(caught.exception))
                self.assertNotIn(value, str(caught.exception))

    def test_directly_constructed_credentials_cannot_bypass_loader_validation(self) -> None:
        bad = VoiceCredentials(
            openai_api_key=FAKE_ENV["OPENAI_API_KEY"],
            twilio_account_sid=FAKE_ENV["TWILIO_ACCOUNT_SID"],
            twilio_auth_token="your_twilio_auth_token",
        )
        with self.assertRaisesRegex(VoiceConfigurationError, "TWILIO_AUTH_TOKEN"):
            build_tac_voice_config(bad, **FAKE_TWILIO)
        with self.assertRaisesRegex(VoiceConfigurationError, "Explicit VoiceCredentials"):
            build_tac_voice_config(None, **FAKE_TWILIO)

    def test_tls_domains_normalize_without_changing_routes(self) -> None:
        for supplied, normalized in (
            ("voice.example.test", "voice.example.test"),
            ("https://Voice.Example.Test/", "voice.example.test"),
            ("wss://voice.example.test:8443/", "voice.example.test:8443"),
        ):
            with self.subTest(domain=supplied):
                config = build_tac_voice_config(
                    self.credentials, **(FAKE_TWILIO | {"voice_public_domain": supplied}),
                )
                self.assertEqual(config.voice_public_domain, normalized)
                self.assertEqual(config.voice_websocket_path, "/ws")

    def test_unsafe_domains_fail_without_echoing_url_details(self) -> None:
        for value in (
            "http://voice.example.test", "ws://voice.example.test",
            "https://fake-private:password@voice.example.test",
            "voice.example.test/path", "voice.example.test?fake-private=value",
            "voice.example.test#fake-private", "voice.example.test:bad-port",
            "voice.example.test:0", "voice.example.test:65536",
            "voice..example.test", "-voice.example.test", "voice.example.test\\path",
        ):
            with self.subTest(domain=value):
                with self.assertRaises(VoiceConfigurationError) as caught:
                    build_tac_voice_config(
                        self.credentials, **(FAKE_TWILIO | {"voice_public_domain": value}),
                    )
                self.assertNotIn("fake-private", str(caught.exception))
                self.assertNotIn("password", str(caught.exception))

    def test_builder_does_not_read_environment_or_construct_external_clients(self) -> None:
        with (
            patch.object(TACConfig, "from_env", side_effect=AssertionError("ambient env read")),
            patch("tac.core.tac.ConversationClient", side_effect=AssertionError("external client")),
            patch("tac.core.tac.MemoryClient", side_effect=AssertionError("external client")),
            patch("tac.core.tac.KnowledgeClient", side_effect=AssertionError("external client")),
        ):
            config = build_tac_voice_config(self.credentials, **FAKE_TWILIO)
            tac = TAC(config)
        self.assertIs(tac.config, config)
        self.assertIsNone(tac.conversation_orchestrator_client)
        self.assertIsNone(tac.conversation_memory_client)
        self.assertIsNone(tac.knowledge_client)

    def test_protected_config_composes_signed_inbound_route_with_fake_dependencies(self) -> None:
        config = build_tac_voice_config(self.credentials, **FAKE_TWILIO)
        copy = build_receptionist_copy("Hazel & Hearth Plumbing")
        voice = create_tac_voice_application(
            tac=TAC(config),
            openai_api_key=self.credentials.openai_api_key.get_secret_value(),
            backend_model="test-model-only",
            session_instructions=copy.session_instructions,
            disclosure_text=copy.disclosure_text,
            tool_descriptions=dict(copy.tool_descriptions),
            backend_factory=BackendProbe,
            transcript_provider=lambda _: "fake trusted caller words",
        )
        form = {"CallSid": "CA-config-integration", "From": "+447700900002"}
        proxy = {"X-Forwarded-Proto": "https", "X-Forwarded-Host": config.voice_public_domain}
        signature = RequestValidator(FAKE_ENV["TWILIO_AUTH_TOKEN"]).compute_signature(
            "https://voice.example.test/twiml", form,
        )
        with TestClient(create_application(tac_voice_app=voice.app)) as client:
            forged = client.post(
                "/twiml", data=form, headers=proxy | {"X-Twilio-Signature": "forged"},
            )
            self.assertEqual(forged.status_code, 403)
            self.assertFalse(voice.registry.has_call(form["CallSid"]))
            signed = client.post(
                "/twiml", data=form, headers=proxy | {"X-Twilio-Signature": signature},
            )
        self.assertEqual(signed.status_code, 200)
        self.assertIn("Hazel &amp; Hearth Plumbing", signed.text)
        self.assertIn("wss://voice.example.test/ws", signed.text)
        for secret in (*FAKE_ENV.values(), FAKE_TWILIO["twilio_api_key"], FAKE_TWILIO["twilio_api_secret"]):
            self.assertNotIn(secret, signed.text)
        tools = voice.channel._provider.config.default_session_config["delegation"]["responses"]["tools"]
        self.assertEqual({tool["name"] for tool in tools}, set(PILOT_BACKEND_TOOL_NAMES))
        self.assertIsNone(voice.channel._twilio_client)
        self.assertFalse(any(getattr(route, "name", None) == "tac-voice" for route in default_app.routes))
        voice.registry.close_call(form["CallSid"])


if __name__ == "__main__":
    unittest.main()
