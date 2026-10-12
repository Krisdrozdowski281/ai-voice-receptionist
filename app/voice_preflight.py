# Layer: backend configuration. Implements ARCHITECTURE.md clauses 6.1 and 9:
# local syntax checks expose names/statuses only and grant no live authority.
"""Opt-in local configuration preflight; never builds providers or starts a server."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from dotenv import dotenv_values

from app.twilio_voice_config import build_tac_voice_config
from app.voice_credentials import VoiceConfigurationError, load_voice_credentials


REQUIRED_SETTINGS = (
    "OPENAI_API_KEY", "TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_API_KEY",
    "TWILIO_API_SECRET", "TWILIO_PHONE_NUMBER", "TWILIO_VOICE_PUBLIC_DOMAIN",
)


class _PrivateArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        # argparse's normal error text includes unknown arguments verbatim.
        self.print_usage(sys.stderr)
        self.exit(2, "Invalid arguments. Use --help for supported options.\n")


@dataclass(frozen=True)
class VoicePreflightReport:
    """Contains only fixed setting names and derived statuses, never input values."""

    configuration_status: str
    settings: tuple[tuple[str, str], ...]
    file_status: str

    def as_dict(self) -> dict:
        return {
            "configuration_status": self.configuration_status,
            "settings": dict(self.settings),
            "file_status": self.file_status,
            "live_verification": "not_performed",
        }


def check_voice_configuration(
    environment: Mapping[str, str], *, env_file: str | Path | None = None,
) -> VoicePreflightReport:
    """Check explicit inputs offline, using existing validators when complete.

    No ambient environment or file discovery occurs. Explicit environment
    entries override file values, including blanks. Missing inputs are reported
    together; complete input reports the first failing validator by field name.
    A present field is not necessarily validated. Even a valid report says
    nothing about credential ownership, number capabilities or live readiness.
    """
    values = {}
    file_status = "not_requested"
    if env_file is not None:
        try:
            if not isinstance(env_file, (str, Path)):
                raise TypeError("explicit path required")
            with Path(env_file).open(encoding="utf-8-sig") as stream:
                parsed = dotenv_values(stream=stream, interpolate=False)
            values.update({name: parsed.get(name) for name in REQUIRED_SETTINGS})
            file_status = "loaded"
        except (OSError, ValueError, TypeError):
            return VoicePreflightReport(
                "unavailable", tuple((name, "unchecked") for name in REQUIRED_SETTINGS), "unavailable",
            )
    values.update({name: environment[name] for name in REQUIRED_SETTINGS if name in environment})
    settings = tuple((name, "missing" if values.get(name) is None or (
        isinstance(values.get(name), str) and not values[name].strip()
    ) else "present") for name in REQUIRED_SETTINGS)
    if any(status == "missing" for _, status in settings):
        return VoicePreflightReport("incomplete", settings, file_status)
    try:
        credentials = load_voice_credentials(values)
        build_tac_voice_config(
            credentials, twilio_api_key=values["TWILIO_API_KEY"],
            twilio_api_secret=values["TWILIO_API_SECRET"],
            phone_number=values["TWILIO_PHONE_NUMBER"],
            voice_public_domain=values["TWILIO_VOICE_PUBLIC_DOMAIN"],
        )
    except VoiceConfigurationError as error:
        # The validators use known names. Never print an exception or its input.
        invalid = next((name for name in REQUIRED_SETTINGS if str(error).startswith(f"{name} ")), None)
        if invalid is not None:
            return VoicePreflightReport(
                "invalid", tuple((name, "invalid" if name == invalid else status)
                                 for name, status in settings), file_status,
            )
        return VoicePreflightReport("unavailable", settings, file_status)
    except Exception:
        return VoicePreflightReport("unavailable", settings, file_status)
    return VoicePreflightReport("valid", settings, file_status)


def main(
    argv: Sequence[str] | None = None, *, environment: Mapping[str, str] | None = None,
    stdout: TextIO | None = None,
) -> int:
    parser = _PrivateArgumentParser(
        prog="python -m app.voice_preflight",
        description="Check local voice configuration syntax. No provider requests or calls. "
                    "Values are never displayed; live verification remains required.",
    )
    parser.add_argument("--env-file", metavar="PATH", help="Read only this explicit local file.")
    parser.add_argument(
        "--use-environment", action="store_true",
        help="Read process variables; they override the file, including blank entries.",
    )
    options = parser.parse_args(argv)
    inputs = (os.environ if environment is None else environment) if options.use_environment else {}
    report = check_voice_configuration(inputs, env_file=options.env_file)
    print(json.dumps(report.as_dict(), indent=2), file=sys.stdout if stdout is None else stdout)
    return 0 if report.configuration_status == "valid" else 1


if __name__ == "__main__":
    raise SystemExit(main())
