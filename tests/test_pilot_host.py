# Layer: backend host assembly tests. Verifies ARCHITECTURE.md clauses 6.2, 8.9 and 9.
"""Host assembly against fake storage/provider boundaries; no listener or live I/O."""

from __future__ import annotations

import io
import json
import os
import time
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient
from twilio.http.async_http_client import AsyncTwilioHttpClient
from twilio.request_validator import RequestValidator

from app.main import app as default_app
from app.openai_problem_assessor import OpenAIProblemAssessor
from app.pilot_host import TELEMETRY_SWITCH, build_pilot_host, main, sdk_telemetry_disabled
from app.pilot_host_config import load_pilot_host_settings
from app.pilot_worker import WorkerSchedule
from app.storage_clients import PostgresConnectionFactory, StorageUnavailable
from app.twilio_backend_tools import PILOT_BACKEND_TOOL_NAMES
from app.twilio_owner_sms import TwilioOwnerSmsProvider
from tests.test_pilot_host_config import FAKE_PILOT, PRIVATE, write_fake_file


class PilotHostTests(unittest.TestCase):
    def setUp(self):
        for patcher in (patch.dict(os.environ, {TELEMETRY_SWITCH: "true"}),
                        patch("tac.core.analytics._disabled", True)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.connection = MagicMock()
        self.connection.autocommit = False
        self.db_connect = MagicMock(return_value=self.connection)
        self.redis = AsyncMock()
        self.settings = load_pilot_host_settings(FAKE_PILOT)
        self.records = []

    def build(self, settings=None, **overrides):
        arguments = {"db_connect": self.db_connect, "redis_client": self.redis, "record": self.records.append}
        return build_pilot_host(settings or self.settings, **(arguments | overrides))

    def test_default_assembly_is_closed_and_performs_no_io(self):
        original_routes = list(default_app.routes)
        host = self.build()
        self.assertFalse(host.worker.enabled)
        self.assertIsNone(host.application.backend.assessor)
        self.assertEqual(host.application.backend.approved_scripts, frozenset())
        self.assertEqual(host.application.backend.repository.business_id, FAKE_PILOT["PILOT_BUSINESS_ID"])
        self.assertEqual(default_app.routes, original_routes)
        self.db_connect.assert_not_called()
        self.assertEqual(self.redis.mock_calls, [])
        for value in PRIVATE.values():
            self.assertNotIn(value, repr(host))

    def test_sdk_telemetry_must_be_disabled_before_anything_is_built(self):
        for environment, cached in (({}, True), ({TELEMETRY_SWITCH: "false"}, True), ({TELEMETRY_SWITCH: "true"}, False)):
            with self.subTest(environment=environment, cached=cached), \
                    patch.dict(os.environ, environment, clear=True), \
                    patch("tac.core.analytics._disabled", cached), \
                    patch("app.pilot_host.TAC") as tac, patch("app.pilot_host.build_redis_client") as redis:
                self.assertFalse(sdk_telemetry_disabled())
                with self.assertRaises(ValueError) as caught:
                    build_pilot_host(self.settings, db_connect=self.db_connect)
                self.assertIn(TELEMETRY_SWITCH, str(caught.exception))
                tac.assert_not_called()
                redis.assert_not_called()
        self.assertTrue(sdk_telemetry_disabled())
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(build_pilot_host(
                self.settings, db_connect=self.db_connect, redis_client=self.redis, allow_sdk_telemetry=True,
            ).worker.enabled)

    def test_missing_storage_driver_fails_sanitized_and_lazy_factories_are_used(self):
        with patch("app.pilot_host.build_redis_client", side_effect=StorageUnavailable()) as redis, \
                self.assertRaises(StorageUnavailable):
            build_pilot_host(self.settings)
        redis.assert_called_once_with(self.settings.redis)
        with patch("app.pilot_host.build_redis_client", return_value=self.redis):
            host = build_pilot_host(self.settings)
        self.assertIsInstance(host.application.backend.repository.connect, PostgresConnectionFactory)

    def test_bad_explicit_inputs_are_rejected(self):
        for arguments in ({"settings": object()}, {"enable_notifications": 1}, {"enable_operations": "yes"},
                          {"allow_sdk_telemetry": None}):
            with self.subTest(arguments=arguments), self.assertRaises(ValueError):
                self.build(**arguments)
        self.db_connect.assert_not_called()

    def test_opt_ins_build_existing_adapters_without_requests(self):
        settings = load_pilot_host_settings(FAKE_PILOT | {
            "PILOT_CLASSIFICATION_MODEL": "test-classifier-only", "PILOT_APPROVED_SCRIPTS": "gas_emergency",
        })
        with patch.object(AsyncTwilioHttpClient, "request", new=AsyncMock()) as request:
            host = self.build(settings, enable_notifications=True, enable_operations=True)
            request.assert_not_awaited()
        self.assertTrue(host.worker.enabled)
        assessor = host.application.backend.assessor
        self.assertIsInstance(assessor, OpenAIProblemAssessor)
        self.assertEqual((assessor.model, assessor._client.max_retries), ("test-classifier-only", 0))
        self.assertEqual(host.application.backend.approved_scripts, frozenset({"gas_emergency"}))
        provider = host.worker._notifications.worker.provider
        self.assertIsInstance(provider, TwilioOwnerSmsProvider)
        http = provider._transport._client.http_client
        self.assertIs(type(http), AsyncTwilioHttpClient)
        self.assertEqual((http.session, http.timeout), (None, 3))
        self.assertIs(host.worker._operations._repository, host.application.backend.repository)
        self.db_connect.assert_not_called()

    def test_signed_call_reaches_the_composed_voice_app_with_disclosure_first(self):
        host = self.build()
        sid, form = "CA-host-signed", {"CallSid": "CA-host-signed", "From": "+447700900123"}
        signature = RequestValidator(FAKE_PILOT["TWILIO_AUTH_TOKEN"]).compute_signature(
            f"https://{FAKE_PILOT['TWILIO_VOICE_PUBLIC_DOMAIN']}/twiml", form)
        headers = {"X-Forwarded-Proto": "https", "X-Forwarded-Host": FAKE_PILOT["TWILIO_VOICE_PUBLIC_DOMAIN"]}
        with TestClient(host.app) as client:
            self.assertEqual(client.get("/health").json(), {"status": "ok"})
            self.assertEqual(client.post("/twiml", data=form, headers=headers | {
                "X-Twilio-Signature": "forged"}).status_code, 403)
            self.assertFalse(host.application.voice.registry.has_call(sid))
            response = client.post("/twiml", data=form, headers=headers | {"X-Twilio-Signature": signature})
            self.assertEqual(response.status_code, 200)
            self.assertIn(FAKE_PILOT["PILOT_BUSINESS_NAME"], response.text)
            self.assertLess(response.text.index("<Say"), response.text.index("<Connect"))
            binding = host.application.voice.registry._calls[sid]
            self.assertEqual(set(binding.tools), set(PILOT_BACKEND_TOOL_NAMES))
            self.assertIs(binding.backend.repository, host.application.backend.repository)
            host.application.voice.registry.close_call(sid)
        self.db_connect.assert_not_called()
        self.redis.aclose.assert_awaited_once()

    def test_lifespan_runs_only_an_enabled_worker_and_closes_clients(self):
        cursor = self.connection.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = (0, 0, 0, 0, 0, 0, 0, 0.0)
        openai = MagicMock()
        openai.with_options.return_value.responses.parse = AsyncMock()
        openai.close = AsyncMock(side_effect=RuntimeError("fake-private-close-failure"))
        settings = load_pilot_host_settings(FAKE_PILOT | {"PILOT_CLASSIFICATION_MODEL": "test-classifier-only"})
        host = self.build(settings, enable_operations=True, openai_client=openai,
                          schedule=WorkerSchedule(snapshot_seconds=1, purge_seconds=1))
        self.assertEqual(self.records, [])
        self.db_connect.assert_not_called()
        with TestClient(host.app):
            deadline = time.monotonic() + 5
            while len(self.records) < 2 and time.monotonic() < deadline:
                time.sleep(0.01)
        self.assertEqual({record["task"] for record in self.records}, {"snapshot", "purge"})
        self.assertTrue(all(record["status"] == "ok" for record in self.records))
        settled = len(self.records)
        time.sleep(0.05)
        self.assertEqual(len(self.records), settled)
        self.redis.aclose.assert_awaited_once()
        openai.close.assert_awaited_once()

        self.redis.reset_mock()
        with TestClient(self.build().app):
            pass
        self.redis.aclose.assert_awaited_once()


class PilotHostCommandTests(unittest.TestCase):
    def setUp(self):
        for patcher in (patch.dict(os.environ, {}, clear=False), patch("tac.core.analytics._disabled", True),
                        patch("app.pilot_host.build_redis_client", return_value=AsyncMock())):
            patcher.start()
            self.addCleanup(patcher.stop)
        os.environ.pop(TELEMETRY_SWITCH, None)
        self.serve = MagicMock()

    def run_main(self, arguments, environment=FAKE_PILOT):
        out = io.StringIO()
        code = main(arguments, environment=environment, stdout=out, serve=self.serve)
        for value in PRIVATE.values():
            self.assertNotIn(value, out.getvalue())
        return code, json.loads(out.getvalue()) if out.getvalue() else None

    def test_without_serve_the_command_assembles_and_starts_nothing(self):
        self.assertEqual(self.run_main(["--use-environment"]), (0, {"status": "assembled", "started": False}))
        self.assertEqual(os.environ[TELEMETRY_SWITCH], "true")
        self.serve.assert_not_called()

    def test_serve_is_explicit_and_binds_loopback_by_default(self):
        with patch("app.pilot_host.build_pilot_host", wraps=build_pilot_host) as build:
            self.assertEqual(self.run_main(["--use-environment", "--serve", "--port", "8123"]), (0, None))
        self.assertEqual(build.call_args.kwargs, {
            "enable_notifications": False, "enable_operations": False, "allow_sdk_telemetry": False,
        })
        (app, host, port), _ = self.serve.call_args
        self.assertEqual((host, port), ("127.0.0.1", 8123))
        self.assertTrue(any(getattr(route, "path", None) == "/health" for route in app.routes))
        self.serve.reset_mock()
        with patch("app.pilot_host.build_pilot_host", wraps=build_pilot_host) as build:
            self.run_main(["--use-environment", "--serve", "--enable-notifications", "--enable-operations"])
        self.assertTrue(build.call_args.kwargs["enable_notifications"])
        self.assertTrue(build.call_args.kwargs["enable_operations"])

    def test_failures_are_fixed_statuses_and_never_serve(self):
        self.assertEqual(self.run_main([]), (1, {"status": "invalid_configuration", "started": False}))
        self.assertEqual(self.run_main(["--use-environment"], FAKE_PILOT | {"REDIS_PORT": "fake-private-bad-port"}),
                         (1, {"status": "invalid_configuration", "started": False}))
        self.assertEqual(self.run_main(["--use-environment", "--port", "0", "--serve"]),
                         (2, {"status": "invalid_arguments", "started": False}))
        with patch("app.pilot_host.build_redis_client", side_effect=StorageUnavailable()):
            self.assertEqual(self.run_main(["--use-environment", "--serve"]),
                             (1, {"status": "storage_driver_unavailable", "started": False}))
        with patch("app.pilot_host.build_pilot_host", side_effect=RuntimeError("fake-private-assembly-detail")):
            self.assertEqual(self.run_main(["--use-environment", "--serve"]),
                             (1, {"status": "assembly_failed", "started": False}))
        self.serve.assert_not_called()

    def test_env_file_source_and_telemetry_opt_in(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory:
            self.assertEqual(self.run_main(["--env-file", str(write_fake_file(directory))], {})[1]["status"],
                             "assembled")
        os.environ.pop(TELEMETRY_SWITCH, None)
        self.assertEqual(self.run_main(["--use-environment", "--allow-sdk-telemetry"])[1]["status"], "assembled")
        self.assertNotIn(TELEMETRY_SWITCH, os.environ)


if __name__ == "__main__":
    unittest.main()
