# Layer: backend configuration tests. Verifies ARCHITECTURE.md clauses 6.1 and 9.
"""Preflight uses fake mappings/files only; no real credentials or provider I/O."""

from __future__ import annotations

import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app.main import app as default_app
from app.voice_preflight import REQUIRED_SETTINGS, check_voice_configuration, main
from tests.test_twilio_voice_config import FAKE_TWILIO
from tests.test_voice_credentials import FAKE_ENV


FAKE_SETTINGS = FAKE_ENV | {
    "TWILIO_API_KEY": FAKE_TWILIO["twilio_api_key"],
    "TWILIO_API_SECRET": FAKE_TWILIO["twilio_api_secret"],
    "TWILIO_PHONE_NUMBER": FAKE_TWILIO["phone_number"],
    "TWILIO_VOICE_PUBLIC_DOMAIN": FAKE_TWILIO["voice_public_domain"],
}


class VoicePreflightTests(unittest.TestCase):
    def assert_no_values(self, report, values=FAKE_SETTINGS) -> None:
        for output in (repr(report), str(report), json.dumps(report.as_dict())):
            for value in values.values():
                self.assertNotIn(str(value), output)

    def write_fake_file(self, directory, values=FAKE_SETTINGS) -> Path:
        path = Path(directory) / "fake-voice.env"
        path.write_text("\n".join(f'{name}="{value}"' for name, value in values.items()),
                        encoding="utf-8-sig")
        return path

    def invoke_cli(self, argv, *, environment=None):
        output = io.StringIO()
        error = io.StringIO()
        with redirect_stderr(error):
            code = main(argv, environment=environment, stdout=output)
        self.assertEqual(error.getvalue(), "")
        for value in FAKE_SETTINGS.values():
            self.assertNotIn(value, output.getvalue())
        return code, json.loads(output.getvalue())

    def test_complete_fake_configuration_is_valid_without_live_authority_or_io(self):
        inputs = FAKE_SETTINGS | {"UNRELATED_SECRET": "fake-unrelated-private-value"}
        before = dict(inputs)
        original_routes = list(default_app.routes)
        with patch("socket.socket", side_effect=AssertionError("network prohibited")), \
                patch("pathlib.Path.open", side_effect=AssertionError("file read prohibited")):
            report = check_voice_configuration(inputs)
        self.assertEqual(report.as_dict(), {
            "configuration_status": "valid",
            "settings": {name: "present" for name in REQUIRED_SETTINGS},
            "file_status": "not_requested", "live_verification": "not_performed",
        })
        self.assertEqual(default_app.routes, original_routes)
        self.assertEqual(inputs, before)
        self.assert_no_values(report, inputs)

    def test_all_missing_and_blank_settings_are_reported_together(self):
        for inputs in ({}, {name: " \t" for name in REQUIRED_SETTINGS}):
            with self.subTest(inputs=inputs):
                report = check_voice_configuration(inputs)
                self.assertEqual(report.configuration_status, "incomplete")
                self.assertEqual(dict(report.settings), {name: "missing" for name in REQUIRED_SETTINGS})
                self.assertEqual(report.as_dict()["live_verification"], "not_performed")

    def test_each_existing_validator_reports_only_the_invalid_field_name(self):
        invalid = {
            "OPENAI_API_KEY": "your_openai_key", "TWILIO_ACCOUNT_SID": "AC-private-invalid",
            "TWILIO_AUTH_TOKEN": "fake private auth", "TWILIO_API_KEY": "SK-private-invalid",
            "TWILIO_API_SECRET": "your_twilio_api_secret", "TWILIO_PHONE_NUMBER": "private-phone",
            "TWILIO_VOICE_PUBLIC_DOMAIN": "https://private-user:private-password@voice.example.test",
        }
        for name, value in invalid.items():
            with self.subTest(name=name):
                inputs = FAKE_SETTINGS | {name: value}
                report = check_voice_configuration(inputs)
                self.assertEqual(report.configuration_status, "invalid")
                self.assertEqual(dict(report.settings)[name], "invalid")
                self.assertEqual([field for field, status in report.settings if status == "invalid"], [name])
                self.assert_no_values(report, inputs)

    def test_complete_input_reports_first_invalid_field_without_claiming_others_valid(self):
        report = check_voice_configuration(FAKE_SETTINGS | {
            "OPENAI_API_KEY": "replace_me", "TWILIO_API_KEY": "private-invalid",
        })
        self.assertEqual(report.configuration_status, "invalid")
        self.assertEqual(dict(report.settings)["OPENAI_API_KEY"], "invalid")
        self.assertEqual(dict(report.settings)["TWILIO_API_KEY"], "present")

    def test_wrong_value_type_is_sanitized_by_existing_loader(self):
        report = check_voice_configuration(FAKE_SETTINGS | {
            "OPENAI_API_KEY": {"secret": "fake-private-nested-value"},
        })
        self.assertEqual(report.configuration_status, "invalid")
        self.assertEqual(dict(report.settings)["OPENAI_API_KEY"], "invalid")
        self.assertNotIn("fake-private-nested-value", repr(report))

    def test_explicit_file_loading_and_blank_environment_override(self):
        with TemporaryDirectory() as directory:
            path = self.write_fake_file(directory)
            with patch.dict(os.environ, {"OPENAI_API_KEY": "fake-ambient-secret"}, clear=True):
                before = dict(os.environ)
                report = check_voice_configuration({}, env_file=path)
                self.assertEqual(report.configuration_status, "valid")
                self.assertEqual(report.file_status, "loaded")
                self.assert_no_values(report)
                blank = check_voice_configuration({"OPENAI_API_KEY": ""}, env_file=path)
                self.assertEqual(blank.configuration_status, "incomplete")
                self.assertEqual(dict(blank.settings)["OPENAI_API_KEY"], "missing")
                self.assertEqual(dict(os.environ), before)

    def test_file_interpolation_cannot_import_an_ambient_secret(self):
        with TemporaryDirectory() as directory:
            path = self.write_fake_file(directory, FAKE_SETTINGS | {"OPENAI_API_KEY": "${PRIVATE_KEY}"})
            with patch.dict(os.environ, {"PRIVATE_KEY": "fake-ambient-private-value"}, clear=True):
                report = check_voice_configuration({}, env_file=path)
            self.assertEqual(report.configuration_status, "invalid")
            self.assertEqual(dict(report.settings)["OPENAI_API_KEY"], "invalid")
            self.assertNotIn("fake-ambient-private-value", repr(report))

    def test_requested_file_failures_never_fall_back_or_display_paths_or_errors(self):
        for error in (PermissionError("private-file-detail"), UnicodeError("private-decode-detail")):
            with self.subTest(error=type(error).__name__):
                with patch("pathlib.Path.open", side_effect=error):
                    report = check_voice_configuration(FAKE_SETTINGS, env_file="private-file-path.env")
                self.assertEqual(report.configuration_status, "unavailable")
                self.assertEqual(report.file_status, "unavailable")
                self.assertTrue(all(status == "unchecked" for _, status in report.settings))
                self.assertNotIn("private", repr(report))
        for invalid_path in (42, "private\x00path.env"):
            with self.subTest(invalid_path=invalid_path):
                self.assertEqual(check_voice_configuration(FAKE_SETTINGS, env_file=invalid_path).file_status,
                                 "unavailable")

    def test_default_cli_ignores_environment_and_does_not_discover_a_file(self):
        with patch.dict(os.environ, FAKE_SETTINGS, clear=True), \
                patch("pathlib.Path.open", side_effect=AssertionError("file read prohibited")):
            code, report = self.invoke_cli([], environment=FAKE_SETTINGS)
        self.assertEqual(code, 1)
        self.assertEqual(report["configuration_status"], "incomplete")
        self.assertEqual(report["file_status"], "not_requested")
        self.assertTrue(all(status == "missing" for status in report["settings"].values()))

    def test_cli_environment_reading_requires_the_explicit_flag(self):
        with patch.dict(os.environ, FAKE_SETTINGS, clear=True):
            code, report = self.invoke_cli(["--use-environment"])
        self.assertEqual(code, 0)
        self.assertEqual(report["configuration_status"], "valid")
        self.assertEqual(report["live_verification"], "not_performed")

    def test_cli_file_and_environment_precedence_and_exit_codes(self):
        with TemporaryDirectory() as directory:
            path = self.write_fake_file(directory)
            code, report = self.invoke_cli(["--env-file", str(path)], environment={"OPENAI_API_KEY": ""})
            self.assertEqual(code, 0)
            self.assertEqual(report["file_status"], "loaded")
            code, report = self.invoke_cli(["--env-file", str(path), "--use-environment"],
                                          environment={"OPENAI_API_KEY": ""})
            self.assertEqual(code, 1)
            self.assertEqual(report["configuration_status"], "incomplete")
            code, report = self.invoke_cli(["--env-file", str(path), "--use-environment"],
                                          environment={"TWILIO_PHONE_NUMBER": "private-invalid-phone"})
            self.assertEqual(code, 1)
            self.assertEqual(report["configuration_status"], "invalid")
            code, report = self.invoke_cli(["--env-file", str(Path(directory) / "missing.env")])
            self.assertEqual(code, 1)
            self.assertEqual(report["configuration_status"], "unavailable")

    def test_unexpected_validator_failure_is_generic_and_cannot_echo_values(self):
        with patch("app.voice_preflight.build_tac_voice_config",
                   side_effect=RuntimeError("private-provider-detail")):
            code, report = self.invoke_cli(["--use-environment"], environment=FAKE_SETTINGS)
        self.assertEqual(code, 1)
        self.assertEqual(report["configuration_status"], "unavailable")
        self.assertNotIn("private-provider-detail", json.dumps(report))

    def test_help_performs_no_configuration_or_file_loading(self):
        output = io.StringIO()
        with patch("app.voice_preflight.check_voice_configuration") as check, \
                redirect_stdout(output), self.assertRaises(SystemExit) as stopped:
            main(["--help"])
        self.assertEqual(stopped.exception.code, 0)
        check.assert_not_called()
        self.assertIn("--env-file", output.getvalue())
        self.assertIn("--use-environment", output.getvalue())

    def test_invalid_cli_arguments_do_not_echo_private_values(self):
        error = io.StringIO()
        with patch("app.voice_preflight.check_voice_configuration") as check, \
                redirect_stderr(error), self.assertRaises(SystemExit) as stopped:
            main(["--OPENAI_API_KEY", "fake-cli-private-value"])
        self.assertEqual(stopped.exception.code, 2)
        check.assert_not_called()
        self.assertNotIn("fake-cli-private-value", error.getvalue())


if __name__ == "__main__":
    unittest.main()
