# Layer: backend configuration. Implements ARCHITECTURE.md clauses 6.1, 6.3,
# 8.9 and 9: explicit server-side settings; loading grants no live authority.
"""Explicit pilot host settings and a names-only local preflight.

Nothing here discovers files, reads ambient configuration, imports a storage
driver, constructs a provider client or opens a connection. Error messages and
reports contain fixed setting names and statuses, never values.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TextIO

from dotenv import dotenv_values
from pydantic import SecretStr

from app.owner_sms import OwnerSmsConfig
from app.safety_triage import SafetyScriptNotFoundError, get_safety_script
from app.storage_clients import PostgresSettings, RedisSettings
from app.twilio_receptionist_copy import build_receptionist_copy
from app.twilio_voice_config import ReceptionistTACConfig, build_tac_voice_config
from app.voice_credentials import VoiceConfigurationError, VoiceCredentials, load_voice_credentials
from app.voice_preflight import REQUIRED_SETTINGS as VOICE_SETTINGS
from app.voice_preflight import VoicePreflightReport, _PrivateArgumentParser


REQUIRED_SETTINGS = VOICE_SETTINGS + (
    "PILOT_BUSINESS_ID", "PILOT_BUSINESS_NAME", "PILOT_VOICE_BACKEND_MODEL",
    "OWNER_SMS_RECIPIENT", "OWNER_SMS_SENDER",
    "POSTGRES_HOST", "POSTGRES_ADDRESS", "POSTGRES_PORT", "POSTGRES_DATABASE",
    "POSTGRES_USERNAME", "POSTGRES_PASSWORD", "POSTGRES_TLS",
    "REDIS_HOST", "REDIS_PORT", "REDIS_DATABASE", "REDIS_USERNAME", "REDIS_PASSWORD", "REDIS_TLS",
)
# Absent optional settings select the closed behavior: no classification model
# (assessment stays unknown and blocks normal flow), no readable safety script,
# and no CA file (valid only for an explicitly selected loopback host).
OPTIONAL_SETTINGS = (
    "PILOT_CLASSIFICATION_MODEL", "PILOT_APPROVED_SCRIPTS", "POSTGRES_CA_FILE", "REDIS_CA_FILE",
)
ALL_SETTINGS = REQUIRED_SETTINGS + OPTIONAL_SETTINGS


@dataclass(frozen=True)
class PilotHostSettings:
    """Validated explicit inputs. Secrets stay wrapped and out of repr."""

    credentials: VoiceCredentials = field(repr=False)
    tac_config: ReceptionistTACConfig = field(repr=False)
    business_id: str = field(repr=False)
    business_name: str = field(repr=False)
    voice_backend_model: str
    classification_model: str | None
    approved_scripts: frozenset[str]
    owner_sms: OwnerSmsConfig = field(repr=False)
    postgres: PostgresSettings = field(repr=False)
    redis: RedisSettings = field(repr=False)


def read_pilot_values(
    environment: Mapping[str, str], *, env_file: str | Path | None = None,
) -> dict[str, str | None]:
    """Collect only the known names. Explicit environment entries override the file."""
    values: dict[str, str | None] = {}
    if env_file is not None:
        if not isinstance(env_file, (str, Path)):
            raise VoiceConfigurationError("Environment file path must be a path")
        try:
            with Path(env_file).open(encoding="utf-8-sig") as stream:
                parsed = dotenv_values(stream=stream, interpolate=False)
        except (OSError, ValueError):
            raise VoiceConfigurationError("Unable to read configured environment file") from None
        values.update({name: parsed.get(name) for name in ALL_SETTINGS})
    values.update({name: environment[name] for name in ALL_SETTINGS if name in environment})
    return values


def _blank(value: object) -> bool:
    return not isinstance(value, str) or not value.strip()


def _text(name: str, value: object, *, spaces: bool = False) -> str:
    if _blank(value):
        raise VoiceConfigurationError(f"{name} must be configured")
    assert isinstance(value, str)
    if value != value.strip() or any(ord(c) < 32 for c in value) or (not spaces and " " in value):
        raise VoiceConfigurationError(f"{name} has an invalid format")
    if value.casefold().startswith("your_") or value.casefold() in {
        "replace_me", "replace-me", "change_me", "change-me",
    } or "${" in value:
        raise VoiceConfigurationError(f"{name} must not be a placeholder")
    return value


def _integer(name: str, value: object, low: int, high: int) -> int:
    text = _text(name, value)
    if re.fullmatch(r"[0-9]{1,5}", text) is None or not low <= int(text) <= high:
        raise VoiceConfigurationError(f"{name} must be an integer from {low} to {high}")
    return int(text)


def _boolean(name: str, value: object) -> bool:
    text = _text(name, value)
    if text not in {"true", "false"}:
        raise VoiceConfigurationError(f"{name} must be true or false")
    return text == "true"


def _optional(name: str, value: object, *, spaces: bool = False) -> str | None:
    return None if _blank(value) else _text(name, value, spaces=spaces)


def _scripts(value: object) -> frozenset[str]:
    name = "PILOT_APPROVED_SCRIPTS"
    if _blank(value):
        return frozenset()
    assert isinstance(value, str)
    selected = [part.strip() for part in value.split(",")]
    for script_id in selected:
        try:
            get_safety_script(script_id)
        except SafetyScriptNotFoundError:
            # Only existing fixed scripts can be allow-listed; none is created here.
            raise VoiceConfigurationError(f"{name} must list only existing fixed script IDs") from None
    if len(set(selected)) != len(selected):
        raise VoiceConfigurationError(f"{name} must not repeat a script ID")
    return frozenset(selected)


def load_pilot_host_settings(
    environment: Mapping[str, str], *, env_file: str | Path | None = None,
) -> PilotHostSettings:
    """Validate explicit inputs locally; no client, connection or route is created.

    Valid syntax says nothing about credential ownership, number capability,
    storage reachability, owner approval of the recipient/wording or readiness.
    """
    values = read_pilot_values(environment, env_file=env_file)
    for name in REQUIRED_SETTINGS:
        if _blank(values.get(name)):
            raise VoiceConfigurationError(f"{name} must be configured")
    credentials = load_voice_credentials({name: values[name] for name in VOICE_SETTINGS[:3]})
    tac_config = build_tac_voice_config(
        credentials, twilio_api_key=values["TWILIO_API_KEY"], twilio_api_secret=values["TWILIO_API_SECRET"],
        phone_number=values["TWILIO_PHONE_NUMBER"], voice_public_domain=values["TWILIO_VOICE_PUBLIC_DOMAIN"],
    )
    business_id = _text("PILOT_BUSINESS_ID", values["PILOT_BUSINESS_ID"])
    business_name = _text("PILOT_BUSINESS_NAME", values["PILOT_BUSINESS_NAME"], spaces=True)
    sms_phones = {}
    for name in ("OWNER_SMS_RECIPIENT", "OWNER_SMS_SENDER"):
        sms_phones[name] = _text(name, values[name])
        if re.fullmatch(r"\+[1-9][0-9]{7,14}", sms_phones[name]) is None:
            raise VoiceConfigurationError(f"{name} must be in E.164 format")
    try:
        build_receptionist_copy(business_name)
        owner_sms = OwnerSmsConfig(
            business_name, SecretStr(sms_phones["OWNER_SMS_RECIPIENT"]),
            SecretStr(sms_phones["OWNER_SMS_SENDER"]), frozenset({"owner_lead"}),
        )
    except ValueError:
        raise VoiceConfigurationError("PILOT_BUSINESS_NAME has an invalid format") from None

    storage = {}
    for prefix in ("POSTGRES", "REDIS"):
        tls = _boolean(f"{prefix}_TLS", values[f"{prefix}_TLS"])
        ca_file = _optional(f"{prefix}_CA_FILE", values.get(f"{prefix}_CA_FILE"), spaces=True)
        if tls and ca_file is None:
            raise VoiceConfigurationError(f"{prefix}_CA_FILE must be configured when TLS is enabled")
        if not tls and ca_file is not None:
            raise VoiceConfigurationError(f"{prefix}_CA_FILE requires TLS")
        common = dict(
            host=_text(f"{prefix}_HOST", values[f"{prefix}_HOST"]),
            port=_integer(f"{prefix}_PORT", values[f"{prefix}_PORT"], 1, 65535),
            username=SecretStr(_text(f"{prefix}_USERNAME", values[f"{prefix}_USERNAME"])),
            password=SecretStr(_text(f"{prefix}_PASSWORD", values[f"{prefix}_PASSWORD"], spaces=True)),
            tls=tls, ca_file=ca_file,
        )
        try:
            if prefix == "POSTGRES":
                storage[prefix] = PostgresSettings(
                    address=_text("POSTGRES_ADDRESS", values["POSTGRES_ADDRESS"]),
                    database=_text("POSTGRES_DATABASE", values["POSTGRES_DATABASE"]), **common,
                )
            else:
                storage[prefix] = RedisSettings(
                    database=_integer("REDIS_DATABASE", values["REDIS_DATABASE"], 0, 99999), **common,
                )
        except ValueError as error:
            if isinstance(error, VoiceConfigurationError):
                raise
            # The storage validators do not name a field; report the endpoint.
            raise VoiceConfigurationError(f"{prefix}_HOST and related endpoint settings are invalid") from None

    return PilotHostSettings(
        credentials=credentials, tac_config=tac_config, business_id=business_id, business_name=business_name,
        voice_backend_model=_text("PILOT_VOICE_BACKEND_MODEL", values["PILOT_VOICE_BACKEND_MODEL"]),
        classification_model=_optional("PILOT_CLASSIFICATION_MODEL", values.get("PILOT_CLASSIFICATION_MODEL")),
        approved_scripts=_scripts(values.get("PILOT_APPROVED_SCRIPTS")),
        owner_sms=owner_sms, postgres=storage["POSTGRES"], redis=storage["REDIS"],
    )


def check_pilot_configuration(
    environment: Mapping[str, str], *, env_file: str | Path | None = None,
) -> VoicePreflightReport:
    """Offline status report: missing names together, then the first invalid name."""
    file_status = "not_requested" if env_file is None else "loaded"
    try:
        values = read_pilot_values(environment, env_file=env_file)
    except VoiceConfigurationError:
        return VoicePreflightReport(
            "unavailable", tuple((name, "unchecked") for name in ALL_SETTINGS), "unavailable",
        )
    settings = tuple(
        (name, "present" if not _blank(values.get(name)) else
         ("missing" if name in REQUIRED_SETTINGS else "not_set"))
        for name in ALL_SETTINGS
    )
    if any(status == "missing" for _, status in settings):
        return VoicePreflightReport("incomplete", settings, file_status)
    try:
        # Re-validate the collected values only; the file is not read twice.
        load_pilot_host_settings({name: value for name, value in values.items() if value is not None})
    except VoiceConfigurationError as error:
        invalid = next((name for name in ALL_SETTINGS if str(error).startswith(f"{name} ")), None)
        if invalid is None:
            return VoicePreflightReport("unavailable", settings, file_status)
        return VoicePreflightReport(
            "invalid", tuple((name, "invalid" if name == invalid else status) for name, status in settings),
            file_status,
        )
    except Exception:
        return VoicePreflightReport("unavailable", settings, file_status)
    return VoicePreflightReport("valid", settings, file_status)


def main(
    argv: Sequence[str] | None = None, *, environment: Mapping[str, str] | None = None,
    stdout: TextIO | None = None,
) -> int:
    parser = _PrivateArgumentParser(
        prog="python -m app.pilot_host_config",
        description="Check local pilot host configuration syntax. No drivers, provider requests, "
                    "connections or calls. Values are never displayed; live verification remains required.",
    )
    parser.add_argument("--env-file", metavar="PATH", help="Read only this explicit local file.")
    parser.add_argument(
        "--use-environment", action="store_true",
        help="Read process variables; they override the file, including blank entries.",
    )
    options = parser.parse_args(argv)
    inputs = (os.environ if environment is None else environment) if options.use_environment else {}
    report = check_pilot_configuration(inputs, env_file=options.env_file)
    print(json.dumps(report.as_dict(), indent=2), file=sys.stdout if stdout is None else stdout)
    return 0 if report.configuration_status == "valid" else 1


if __name__ == "__main__":
    raise SystemExit(main())
