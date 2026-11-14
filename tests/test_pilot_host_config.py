# Layer: backend configuration tests. Verifies ARCHITECTURE.md clauses 6.1, 8.9 and 9.
"""Pilot host settings use fake mappings/files only; no drivers, clients or I/O."""

from __future__ import annotations

import io
import json
import os
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app.pilot_host_config import (
    ALL_SETTINGS, OPTIONAL_SETTINGS, REQUIRED_SETTINGS, check_pilot_configuration,
    load_pilot_host_settings, main,
)
from app.voice_credentials import VoiceConfigurationError
from tests.test_voice_preflight import FAKE_SETTINGS

FAKE_PILOT = FAKE_SETTINGS | {
    "PILOT_BUSINESS_ID": "offline-business-id",
    "PILOT_BUSINESS_NAME": "Offline Host Heating",
    "PILOT_VOICE_BACKEND_MODEL": "test-voice-model-only",
    "OWNER_SMS_RECIPIENT": "+447700900111",
    "OWNER_SMS_SENDER": "+447700900222",
    "POSTGRES_HOST": "localhost", "POSTGRES_ADDRESS": "127.0.0.1", "POSTGRES_PORT": "5432",
    "POSTGRES_DATABASE": "offline-database-name", "POSTGRES_USERNAME": "fake-db-user-only",
    "POSTGRES_PASSWORD": "fake db password only", "POSTGRES_TLS": "false",
    "REDIS_HOST": "localhost", "REDIS_PORT": "6379", "REDIS_DATABASE": "0",
    "REDIS_USERNAME": "fake-redis-user-only", "REDIS_PASSWORD": "fake-redis-password-only",
    "REDIS_TLS": "false",
}
# Short generic values ("0", "false", "localhost") legitimately recur in output.
PRIVATE = {name: value for name, value in FAKE_PILOT.items() if len(value) > 9}


def write_fake_file(directory, values=FAKE_PILOT) -> Path:
    path = Path(directory) / "fake-pilot.env"
    path.write_text("\n".join(f'{name}="{value}"' for name, value in values.items()), encoding="utf-8-sig")
    return path


class PilotHostSettingsTests(unittest.TestCase):
    def assert_names_only(self, error: Exception, name: str, values=PRIVATE) -> None:
        self.assertTrue(str(error).startswith(f"{name} "), str(error))
        for value in values.values():
            self.assertNotIn(value, str(error))

    def test_valid_settings_default_closed_and_hide_every_private_value(self) -> None:
        with patch("importlib.import_module") as import_module:
            settings = load_pilot_host_settings(FAKE_PILOT)
        import_module.assert_not_called()
        self.assertIsNone(settings.classification_model)
        self.assertEqual(settings.approved_scripts, frozenset())
        self.assertEqual(settings.owner_sms.approved_templates, frozenset({"owner_lead"}))
        self.assertEqual(settings.owner_sms.owner_phone.get_secret_value(), FAKE_PILOT["OWNER_SMS_RECIPIENT"])
        self.assertEqual(settings.owner_sms.sender_phone.get_secret_value(), FAKE_PILOT["OWNER_SMS_SENDER"])
        self.assertEqual((settings.postgres.address, settings.postgres.port, settings.postgres.tls),
                         ("127.0.0.1", 5432, False))
        self.assertEqual(settings.postgres.password.get_secret_value(), FAKE_PILOT["POSTGRES_PASSWORD"])
        self.assertEqual((settings.redis.port, settings.redis.database), (6379, 0))
        self.assertEqual(settings.tac_config.voice_public_domain, FAKE_PILOT["TWILIO_VOICE_PUBLIC_DOMAIN"])
        for value in PRIVATE.values():
            if value != FAKE_PILOT["PILOT_VOICE_BACKEND_MODEL"]:
                self.assertNotIn(value, repr(settings))

    def test_optional_settings_select_only_existing_scripts_and_explicit_model(self) -> None:
        settings = load_pilot_host_settings(FAKE_PILOT | {
            "PILOT_CLASSIFICATION_MODEL": "test-classifier-only",
            "PILOT_APPROVED_SCRIPTS": "gas_emergency, lockout_vulnerability",
        })
        self.assertEqual(settings.classification_model, "test-classifier-only")
        self.assertEqual(settings.approved_scripts, frozenset({"gas_emergency", "lockout_vulnerability"}))
        for bad in ("gas_emergency,invented_script", "gas_emergency,gas_emergency", "gas_emergency,"):
            with self.subTest(bad=bad), self.assertRaises(VoiceConfigurationError) as caught:
                load_pilot_host_settings(FAKE_PILOT | {"PILOT_APPROVED_SCRIPTS": bad})
            self.assert_names_only(caught.exception, "PILOT_APPROVED_SCRIPTS")
            self.assertNotIn("invented_script", str(caught.exception))

    def test_each_invalid_value_is_reported_by_name_without_values(self) -> None:
        cases = {
            "PILOT_BUSINESS_ID": "has space", "PILOT_BUSINESS_NAME": "x" * 61,
            "PILOT_VOICE_BACKEND_MODEL": "replace_me", "PILOT_CLASSIFICATION_MODEL": "two words",
            "OWNER_SMS_RECIPIENT": "07700900111", "OWNER_SMS_SENDER": "+44 7700 900222",
            "POSTGRES_PORT": "70000", "POSTGRES_TLS": "yes", "POSTGRES_ADDRESS": "db.example.test",
            "POSTGRES_HOST": "bad host!", "POSTGRES_USERNAME": "${DB_USER}",
            "REDIS_PORT": "-1", "REDIS_DATABASE": "one", "REDIS_TLS": "TRUE", "REDIS_HOST": "a,b",
        }
        for name, bad in cases.items():
            with self.subTest(name=name), self.assertRaises(VoiceConfigurationError) as caught:
                load_pilot_host_settings(FAKE_PILOT | {name: bad})
            # POSTGRES_ADDRESS is validated with its endpoint by the storage settings.
            expected = "POSTGRES_HOST" if name == "POSTGRES_ADDRESS" else name
            self.assert_names_only(caught.exception, expected)
            self.assertNotIn(bad, str(caught.exception))

    def test_missing_required_setting_fails_by_name(self) -> None:
        for name in REQUIRED_SETTINGS:
            with self.subTest(name=name), self.assertRaises(VoiceConfigurationError) as caught:
                load_pilot_host_settings(FAKE_PILOT | {name: "  "})
            self.assert_names_only(caught.exception, name)

    def test_tls_and_ca_file_rules_fail_closed(self) -> None:
        for prefix in ("POSTGRES", "REDIS"):
            with self.subTest(prefix=prefix, case="tls without ca"), self.assertRaises(VoiceConfigurationError) as caught:
                load_pilot_host_settings(FAKE_PILOT | {f"{prefix}_TLS": "true"})
            self.assert_names_only(caught.exception, f"{prefix}_CA_FILE")
            with self.subTest(prefix=prefix, case="ca without tls"), self.assertRaises(VoiceConfigurationError) as caught:
                load_pilot_host_settings(FAKE_PILOT | {f"{prefix}_CA_FILE": "fake-ca-file.pem"})
            self.assert_names_only(caught.exception, f"{prefix}_CA_FILE")
            with self.subTest(prefix=prefix, case="remote plaintext"), self.assertRaises(VoiceConfigurationError) as caught:
                load_pilot_host_settings(FAKE_PILOT | {f"{prefix}_HOST": "storage.example.test"})
            self.assert_names_only(caught.exception, f"{prefix}_HOST")
        remote = load_pilot_host_settings(FAKE_PILOT | {
            "REDIS_HOST": "cache.example.test", "REDIS_TLS": "true", "REDIS_CA_FILE": "fake-ca-file.pem",
        })
        self.assertTrue(remote.redis.tls)
        self.assertNotIn("fake-ca-file.pem", repr(remote))

    def test_explicit_environment_overrides_file_including_blank_and_never_reads_ambient(self) -> None:
        with TemporaryDirectory() as directory:
            path = write_fake_file(directory)
            with patch.dict(os.environ, {"PILOT_BUSINESS_ID": "ambient-must-not-be-used"}):
                self.assertEqual(load_pilot_host_settings({}, env_file=path).business_id,
                                 FAKE_PILOT["PILOT_BUSINESS_ID"])
            self.assertEqual(load_pilot_host_settings(
                {"PILOT_BUSINESS_ID": "explicit-override"}, env_file=path).business_id, "explicit-override")
            with self.assertRaises(VoiceConfigurationError) as caught:
                load_pilot_host_settings({"POSTGRES_PASSWORD": ""}, env_file=path)
            self.assert_names_only(caught.exception, "POSTGRES_PASSWORD")
            with self.assertRaises(VoiceConfigurationError) as caught:
                load_pilot_host_settings({}, env_file=Path(directory) / "absent.env")
            self.assertNotIn(directory, str(caught.exception))


class PilotPreflightTests(unittest.TestCase):
    def assert_no_values(self, report) -> None:
        for output in (repr(report), json.dumps(report.as_dict())):
            for value in PRIVATE.values():
                self.assertNotIn(value, output)

    def test_valid_report_lists_names_and_marks_unset_optionals(self) -> None:
        report = check_pilot_configuration(FAKE_PILOT)
        self.assertEqual(report.configuration_status, "valid")
        statuses = dict(report.settings)
        self.assertEqual(tuple(statuses), ALL_SETTINGS)
        self.assertTrue(all(statuses[name] == "present" for name in REQUIRED_SETTINGS))
        self.assertTrue(all(statuses[name] == "not_set" for name in OPTIONAL_SETTINGS))
        self.assertEqual(report.as_dict()["live_verification"], "not_performed")
        self.assert_no_values(report)

    def test_incomplete_reports_all_missing_then_first_invalid(self) -> None:
        missing = {name: value for name, value in FAKE_PILOT.items()
                   if name not in {"OWNER_SMS_RECIPIENT", "REDIS_PASSWORD"}}
        report = check_pilot_configuration(missing)
        self.assertEqual(report.configuration_status, "incomplete")
        self.assertEqual({name for name, status in report.settings if status == "missing"},
                         {"OWNER_SMS_RECIPIENT", "REDIS_PASSWORD"})
        report = check_pilot_configuration(FAKE_PILOT | {"REDIS_PORT": "fake-private-bad-port", "POSTGRES_TLS": "true"})
        self.assertEqual(report.configuration_status, "invalid")
        self.assertEqual([name for name, status in report.settings if status == "invalid"], ["POSTGRES_CA_FILE"])
        self.assertNotIn("fake-private-bad-port", json.dumps(report.as_dict()))
        self.assert_no_values(report)

    def test_unreadable_file_is_unavailable_and_unchecked(self) -> None:
        with TemporaryDirectory() as directory:
            report = check_pilot_configuration(FAKE_PILOT, env_file=Path(directory) / "absent.env")
        self.assertEqual((report.configuration_status, report.file_status), ("unavailable", "unavailable"))
        self.assertTrue(all(status == "unchecked" for _, status in report.settings))

    def test_cli_reads_only_requested_sources_and_never_echoes_arguments(self) -> None:
        out = io.StringIO()
        self.assertEqual(main([], environment=FAKE_PILOT, stdout=out), 1)
        self.assertEqual(json.loads(out.getvalue())["configuration_status"], "incomplete")
        out = io.StringIO()
        self.assertEqual(main(["--use-environment"], environment=FAKE_PILOT, stdout=out), 0)
        self.assertEqual(json.loads(out.getvalue())["configuration_status"], "valid")
        for value in PRIVATE.values():
            self.assertNotIn(value, out.getvalue())
        with TemporaryDirectory() as directory:
            out = io.StringIO()
            self.assertEqual(main(["--env-file", str(write_fake_file(directory))], environment={}, stdout=out), 0)
            self.assertEqual(json.loads(out.getvalue())["file_status"], "loaded")
        err = io.StringIO()
        with redirect_stderr(err), self.assertRaises(SystemExit) as caught:
            main(["--fake-private-argument"], environment={}, stdout=io.StringIO())
        self.assertEqual(caught.exception.code, 2)
        self.assertNotIn("fake-private-argument", err.getvalue())


if __name__ == "__main__":
    unittest.main()
