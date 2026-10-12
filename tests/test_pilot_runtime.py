# Layer: backend composition tests. Verifies ARCHITECTURE.md clauses 6-9.
"""Runtime assembly against fake DB/Redis/TAC boundaries; no live sessions."""

import unittest
from contextlib import ExitStack
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient
from tac.core.tac import TAC
from twilio.request_validator import RequestValidator

from app.main import app as default_app
from app.pilot_runtime import build_pilot_backend_runtime, compose_pilot_application
from app.postgres_repository import PostgresRepository
from app.redis_problem_store import RedisProblemStore
from app.schemas import SafetyStatus
from app.twilio_backend_tools import PILOT_BACKEND_TOOL_NAMES
from app.twilio_voice_config import build_tac_voice_config
from app.voice_credentials import load_voice_credentials
from tests.test_backend_tools import FixedAssessor
from tests.test_twilio_voice_config import FAKE_TWILIO
from tests.test_voice_credentials import FAKE_ENV


class PilotRuntimeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.connection = MagicMock()
        self.connection.autocommit = False
        self.cursor = self.connection.cursor.return_value.__enter__.return_value
        self.db_connect = MagicMock(return_value=self.connection)
        self.redis = AsyncMock()
        self.redis.set.return_value = True
        self.runtime = self.build_runtime()
        patches = ExitStack()
        self.addCleanup(patches.close)
        for module in ("tac.channels.base", "tac.channels.voice.channel",
                       "tac.channels.voice.media_streams.gpt_live.provider"):
            patches.enter_context(patch(f"{module}.track_event"))

    def build_runtime(self, **overrides):
        arguments = {
            "db_connect": self.db_connect, "redis_client": self.redis,
            "business_id": "offline-business", "approved_templates": frozenset({"owner_lead"}),
        }
        return build_pilot_backend_runtime(**(arguments | overrides))

    def compose(self, *, credentials=None, tac=None):
        checked = load_voice_credentials(FAKE_ENV)
        tac = tac or TAC(build_tac_voice_config(checked, **FAKE_TWILIO))
        return compose_pilot_application(
            tac=tac, credentials=credentials or checked, backend=self.runtime,
            business_name="Offline Runtime Heating", backend_model="test-model-only",
            transcript_provider=lambda _: None, clock=lambda: 0.0,
        )

    async def test_build_performs_no_io_and_uses_business_scoped_existing_adapters(self):
        self.assertIsInstance(self.runtime.repository, PostgresRepository)
        self.assertIsInstance(self.runtime.problems, RedisProblemStore)
        self.assertEqual(self.runtime.repository.business_id, "offline-business")
        self.assertEqual(self.runtime.repository.approved_templates, frozenset({"owner_lead"}))
        self.assertEqual(self.runtime.approved_scripts, frozenset())
        self.db_connect.assert_not_called()
        self.redis.set.assert_not_awaited()
        self.redis.get.assert_not_awaited()
        self.redis.eval.assert_not_awaited()
        self.assertNotIn("Redis", repr(self.runtime))

    async def test_each_call_has_fresh_triage_and_authorization_with_shared_durable_audit(self):
        first, second = (self.runtime.backend_for_call(sid) for sid in ("CA-one", "CA-two"))
        self.assertIsNot(first, second)
        self.assertIsNot(first._lock, second._lock)
        first.safety_status = SafetyStatus.EMERGENCY
        first._acknowledged_lead_ids.add("first-lead")
        self.assertIs(second.safety_status, SafetyStatus.UNKNOWN)
        self.assertEqual(second._acknowledged_lead_ids, set())
        for backend in (first, second):
            self.assertIs(backend.repository, self.runtime.repository)
            self.assertIs(backend.audit, self.runtime.repository)
            self.assertIs(backend.problems, self.runtime.problems)
        self.db_connect.assert_not_called()

    async def test_classifier_and_script_allowlist_are_explicit_per_call_dependencies(self):
        assessor = FixedAssessor()
        approved = frozenset({"gas_emergency"})
        runtime = self.build_runtime(assessor=assessor, approved_scripts=approved)
        backend = runtime.backend_for_call("CA-allowed-script")
        self.assertIs(backend.assessor, assessor)
        self.assertEqual(backend.approved_scripts, approved)
        self.assertEqual(self.runtime.backend_for_call("CA-default").approved_scripts, frozenset())

    async def test_absent_classifier_fails_safely_and_audits_through_postgres_adapter(self):
        backend = self.runtime.backend_for_call("CA-unknown")
        result = await backend.invoke("capture_problem", {"session_id": "CA-unknown", "raw_text": "Tap dripping"})
        self.assertTrue(result["ok"])
        self.assertTrue(result["safety_flag"])
        self.assertIs(backend.safety_status, SafetyStatus.UNKNOWN)
        self.redis.set.assert_awaited_once()
        self.connection.commit.assert_called_once()
        sql, parameters = self.cursor.execute.call_args.args
        self.assertIn("INSERT INTO tool_audit", sql)
        self.assertEqual(parameters[:3], ("offline-business", "CA-unknown", "capture_problem"))
        self.assertEqual(await backend.invoke("validate_postcode", {"postcode_raw": "SW1A 1AA"}),
                         {"ok": False, "reason": "unavailable"})

    async def test_store_failure_is_sanitized_and_does_not_authorize_lead_followup(self):
        self.redis.set.side_effect = OSError("fake-private-store-error")
        backend = self.runtime.backend_for_call("CA-failed-store")
        result = await backend.invoke("capture_problem", {"session_id": "CA-failed-store", "raw_text": "Tap dripping"})
        self.assertEqual(result, {"ok": False, "reason": "unavailable"})
        self.assertIs(backend.safety_status, SafetyStatus.UNKNOWN)
        self.assertEqual(await backend.invoke("send_owner_sms", {
            "lead_id": "forged-lead", "template": "owner_lead", "idempotency_key": "forged-key",
        }), {"ok": False, "reason": "not_found"})

    async def test_notification_service_is_explicit_and_does_not_start_work(self):
        provider = AsyncMock()
        service = self.runtime.notification_service(provider)
        self.assertIs(service.repository, self.runtime.repository)
        self.assertIs(service.worker.provider, provider)
        self.db_connect.assert_not_called()
        provider.send.assert_not_awaited()

    async def test_bad_explicit_dependencies_and_allowlists_fail_before_io(self):
        for overrides in (
            {"db_connect": None}, {"redis_client": None}, {"business_id": " "},
            {"business_id": None}, {"assessor": object()},
            {"approved_templates": ["owner_lead"]}, {"approved_templates": frozenset({" "})},
            {"approved_scripts": frozenset({42})},
        ):
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                self.build_runtime(**overrides)
        self.db_connect.assert_not_called()

    async def test_composed_host_preserves_signed_context_disclosure_and_seven_tools(self):
        original_routes = list(default_app.routes)
        application = self.compose()
        sid = "CA-runtime-signed"
        form = {"CallSid": sid, "From": "+447700900123"}
        signature = RequestValidator(FAKE_ENV["TWILIO_AUTH_TOKEN"]).compute_signature(
            "https://voice.example.test/twiml", form,
        )
        headers = {"X-Forwarded-Proto": "https", "X-Forwarded-Host": "voice.example.test",
                   "X-Twilio-Signature": signature}
        with TestClient(application.host) as client:
            self.assertEqual(client.post("/twiml", data=form, headers=headers | {
                "X-Twilio-Signature": "forged",
            }).status_code, 403)
            self.assertFalse(application.voice.registry.has_call(sid))
            response = client.post("/twiml", data=form, headers=headers)
            self.assertEqual(response.status_code, 200)
            self.assertIn("Offline Runtime Heating", response.text)
            self.assertLess(response.text.index("<Say"), response.text.index("<Connect"))
            binding = application.voice.registry._calls[sid]
            self.assertIs(binding.backend.repository, self.runtime.repository)
            self.assertEqual(set(binding.tools), set(PILOT_BACKEND_TOOL_NAMES))
            application.voice.registry.close_call(sid)
        self.assertEqual(default_app.routes, original_routes)
        self.db_connect.assert_not_called()
        self.redis.set.assert_not_awaited()

    async def test_mismatched_tac_and_explicit_credentials_are_rejected_without_values(self):
        mismatch = load_voice_credentials(FAKE_ENV | {"TWILIO_AUTH_TOKEN": "fake-private-mismatch"})
        with self.assertRaises(ValueError) as caught:
            self.compose(credentials=mismatch)
        self.assertNotIn("fake-private-mismatch", str(caught.exception))
        for value in FAKE_ENV.values():
            self.assertNotIn(value, str(caught.exception))
        self.db_connect.assert_not_called()

    async def test_modified_protected_config_is_revalidated_before_voice_assembly(self):
        for field, value, variable in (
            ("phone_number", "fake-private-invalid-phone", "TWILIO_PHONE_NUMBER"),
            ("api_key", "fake-private-invalid-key", "TWILIO_API_KEY"),
            ("api_secret", "fake private secret", "TWILIO_API_SECRET"),
            ("voice_public_domain", "http://fake-private.example.test", "TWILIO_VOICE_PUBLIC_DOMAIN"),
            ("voice_public_domain", "https://voice.example.test", "TWILIO_VOICE_PUBLIC_DOMAIN"),
        ):
            with self.subTest(field=field, value=value):
                tac = TAC(build_tac_voice_config(load_voice_credentials(FAKE_ENV), **FAKE_TWILIO))
                setattr(tac.config, field, value)
                with self.assertRaises(ValueError) as caught:
                    self.compose(tac=tac)
                self.assertIn(variable, str(caught.exception))
                self.assertNotIn(value, str(caught.exception))
        self.db_connect.assert_not_called()

    async def test_unselected_memory_and_transfer_features_are_rejected(self):
        for field in ("conversation_configuration_id", "knowledge_base_id",
                      "studio_handoff_flow_sid", "conversation_intelligence_config"):
            with self.subTest(field=field):
                tac = TAC(build_tac_voice_config(load_voice_credentials(FAKE_ENV), **FAKE_TWILIO))
                setattr(tac.config, field, "fake-private-unselected-setting")
                with self.assertRaises(ValueError) as caught:
                    self.compose(tac=tac)
                self.assertNotIn("fake-private-unselected-setting", str(caught.exception))
        self.db_connect.assert_not_called()

    async def test_explicit_openai_assessor_persists_backend_category_and_raw_text(self):
        import json
        from unittest.mock import Mock
        from app.openai_problem_assessor import OpenAIProblemAssessor
        from tests.test_openai_problem_assessor import parsed_response
        from tests.test_backend_tools import lead_arguments
        client = Mock()
        client.with_options.return_value = client
        client.responses.parse = AsyncMock(return_value=parsed_response())
        runtime = self.build_runtime(assessor=OpenAIProblemAssessor(client, model="test-model-only"))
        backend = runtime.backend_for_call("s")
        request = lead_arguments()
        raw = request["payload"]["raw_problem_text"]
        captured = await backend.invoke("capture_problem", {"session_id": "s", "raw_text": raw})
        self.assertFalse(captured["safety_flag"])
        request["payload"].update(problem_category="locksmith", problem_subcategory="lockout")
        self.cursor.fetchone.return_value = ("lead-accepted",)
        created = await backend.invoke("create_lead", request)
        self.assertEqual(created, {"ok": True, "lead_id": "lead-accepted"})
        write = next(call for call in self.cursor.execute.call_args_list if call.args[0].startswith("INSERT INTO leads"))
        stored = json.loads(write.args[1][-1])
        self.assertEqual((stored["problem_category"], stored["problem_subcategory"]), ("plumbing", "tap"))
        self.assertEqual(stored["raw_problem_text"], raw)
        self.assertEqual(self.connection.commit.call_count, 3)

    async def test_explicit_twilio_adapter_worker_pass_commits_marker_before_fake_request(self):
        from types import SimpleNamespace
        from app.twilio_owner_sms import TwilioOwnerSmsProvider
        from tests.test_twilio_owner_sms import ACCOUNT, message, owner_config
        from tests.test_backend_tools import lead_arguments
        lead_id = "00000000-0000-0000-0000-000000000001"
        self.cursor.fetchall.return_value = [("sms-key",)]
        self.cursor.fetchone.side_effect = [
            (lead_id, "owner_lead", 1),
            (lead_id, "owner_lead", lead_arguments()["payload"], None, None),
            ("sms-key",), ("sms-key",), (0,),
        ]
        async def create(**arguments):
            self.assertEqual(self.connection.commit.call_count, 4)
            self.assertIn("dispatch_started_at=CURRENT_TIMESTAMP", self.cursor.execute.call_args.args[0])
            return message()
        transport = SimpleNamespace(create=AsyncMock(side_effect=create), fetch=AsyncMock())
        provider = TwilioOwnerSmsProvider(self.runtime.repository, transport, config=owner_config(), account_sid=ACCOUNT)
        service = self.runtime.notification_service(provider)
        self.db_connect.assert_not_called()
        result = await service.run_once(limit=1)
        self.assertEqual((result.queue_available, result.attempted, result.processing_errors, result.overdue),
                         (True, 1, 0, 0))
        transport.create.assert_awaited_once()
        transport.fetch.assert_not_awaited()
        self.assertEqual(self.connection.commit.call_count, 7)
        finished = next(call for call in self.cursor.execute.call_args_list if "SET delivery_status=%s" in call.args[0])
        self.assertEqual(finished.args[1][0], "pending")
        self.assertIsNone(finished.args[1][1])


if __name__ == "__main__":
    unittest.main()
