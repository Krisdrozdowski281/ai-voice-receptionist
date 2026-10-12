# Layer: backend configuration tests. Verifies ARCHITECTURE.md clauses 6.1 and 9.
"""Offline configuration checks; all credentials and environment files are fake."""

from __future__ import annotations

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app.voice_credentials import VoiceConfigurationError, load_voice_credentials


FAKE_ENV = {
    "OPENAI_API_KEY": "sk-fake-local-config-only",
    "TWILIO_ACCOUNT_SID": "AC00000000000000000000000000000001",
    "TWILIO_AUTH_TOKEN": "fake-twilio-config-only",
}


class VoiceCredentialTests(unittest.TestCase):
    def assert_credentials_match(self, credentials, expected=FAKE_ENV) -> None:
        self.assertEqual(credentials.openai_api_key.get_secret_value(), expected["OPENAI_API_KEY"])
        self.assertEqual(credentials.twilio_account_sid.get_secret_value(), expected["TWILIO_ACCOUNT_SID"])
        self.assertEqual(credentials.twilio_auth_token.get_secret_value(), expected["TWILIO_AUTH_TOKEN"])

    def test_explicit_environment_preserves_values_and_excludes_all_output(self) -> None:
        credentials = load_voice_credentials(FAKE_ENV)
        self.assert_credentials_match(credentials)
        self.assertEqual(credentials.model_dump(), {})
        self.assertEqual(credentials.model_dump_json(), "{}")
        for value in FAKE_ENV.values():
            self.assertNotIn(value, repr(credentials))
            self.assertNotIn(value, str(credentials))

    def test_missing_empty_and_wrong_type_values_fail_without_values_in_error(self) -> None:
        for name in FAKE_ENV:
            for value in (None, "", " \t", 42, {"secret": "fake-private-value"}):
                with self.subTest(name=name, value=value):
                    environment = dict(FAKE_ENV)
                    if value is None:
                        environment.pop(name)
                    else:
                        environment[name] = value
                    with self.assertRaises(VoiceConfigurationError) as caught:
                        load_voice_credentials(environment)
                    self.assertIn(name, str(caught.exception))
                    self.assertNotIn("fake-private-value", str(caught.exception))
                    for secret in FAKE_ENV.values():
                        self.assertNotIn(secret, str(caught.exception))

    def test_whitespace_in_a_credential_fails_without_echoing_it(self) -> None:
        for name in FAKE_ENV:
            invalid_value = "fake-private\ncredential"
            with self.subTest(name=name):
                with self.assertRaises(VoiceConfigurationError) as caught:
                    load_voice_credentials(FAKE_ENV | {name: invalid_value})
                self.assertIn(name, str(caught.exception))
                self.assertNotIn("fake-private", str(caught.exception))

    def test_previous_setup_placeholders_are_rejected(self) -> None:
        placeholders = {
            "OPENAI_API_KEY": "your_openai_key",
            "TWILIO_ACCOUNT_SID": "your_twilio_account_sid",
            "TWILIO_AUTH_TOKEN": "your_twilio_auth_token",
        }
        for name, value in placeholders.items():
            with self.subTest(name=name):
                with self.assertRaisesRegex(VoiceConfigurationError, name):
                    load_voice_credentials(FAKE_ENV | {name: value})

    def test_malformed_account_sid_is_rejected_without_echoing_it(self) -> None:
        for value in ("SK" + "0" * 32, "AC" + "0" * 31, "AC" + "g" * 32):
            with self.subTest(value=value):
                with self.assertRaises(VoiceConfigurationError) as caught:
                    load_voice_credentials(FAKE_ENV | {"TWILIO_ACCOUNT_SID": value})
                self.assertNotIn(value, str(caught.exception))

    def test_environment_only_does_not_discover_files_or_read_process_environment(self) -> None:
        with patch.dict(os.environ, {"OPENAI_API_KEY": "fake-ambient-key"}, clear=True):
            before = dict(os.environ)
            with patch("app.voice_credentials.dotenv_values") as parse_file:
                self.assert_credentials_match(load_voice_credentials(FAKE_ENV))
                with self.assertRaisesRegex(VoiceConfigurationError, "OPENAI_API_KEY"):
                    load_voice_credentials({})
            parse_file.assert_not_called()
            self.assertEqual(dict(os.environ), before)

    def test_explicit_file_is_loaded_with_quotes_and_without_mutating_environment(self) -> None:
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / ".env"
            path.write_text(
                "# Fake local configuration\n" + "\n".join(
                    f'{name}="{value}"' for name, value in FAKE_ENV.items()
                ), encoding="utf-8-sig",
            )
            with patch.dict(os.environ, {}, clear=True):
                self.assert_credentials_match(load_voice_credentials({}, env_file=path))
                self.assertEqual(dict(os.environ), {})

    def test_explicit_environment_overrides_file_but_blank_override_fails(self) -> None:
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / ".env"
            path.write_text("\n".join(f"{name}={value}" for name, value in FAKE_ENV.items()))
            override = {"OPENAI_API_KEY": "sk-fake-explicit-override"}
            credentials = load_voice_credentials(override, env_file=path)
            self.assert_credentials_match(credentials, FAKE_ENV | override)
            with self.assertRaisesRegex(VoiceConfigurationError, "OPENAI_API_KEY"):
                load_voice_credentials({"OPENAI_API_KEY": ""}, env_file=path)

    def test_file_interpolation_cannot_import_unrelated_ambient_secret(self) -> None:
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / ".env"
            path.write_text("\n".join(
                f"{name}={value}" for name, value in FAKE_ENV.items()
            ) + "\nOPENAI_API_KEY=${UNRELATED_SECRET}\n")
            with patch.dict(os.environ, {"UNRELATED_SECRET": "fake-unrelated-private-value"}, clear=True):
                with self.assertRaises(VoiceConfigurationError) as caught:
                    load_voice_credentials({}, env_file=path)
                self.assertNotIn("fake-unrelated-private-value", str(caught.exception))

    def test_missing_or_unreadable_file_reports_only_generic_error(self) -> None:
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "missing.env"
            with self.assertRaises(VoiceConfigurationError) as caught:
                load_voice_credentials(FAKE_ENV, env_file=path)
            self.assertEqual(str(caught.exception), "Unable to read configured environment file")
            with patch("pathlib.Path.open", side_effect=PermissionError("fake-private-error-detail")):
                with self.assertRaises(VoiceConfigurationError) as caught:
                    load_voice_credentials(FAKE_ENV, env_file=path)
            self.assertNotIn("fake-private-error-detail", str(caught.exception))

    def test_blank_example_cannot_be_used_as_configured_credentials(self) -> None:
        path = Path(__file__).resolve().parents[1] / ".env.example"
        with self.assertRaisesRegex(VoiceConfigurationError, "OPENAI_API_KEY"):
            load_voice_credentials({}, env_file=path)


if __name__ == "__main__":
    unittest.main()
