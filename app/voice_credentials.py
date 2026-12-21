# Layer: backend configuration. Implements ARCHITECTURE.md clauses 6.1 and 9:
# credentials stay server-side and loading them grants no external authority.
"""Explicit local credential loading, separate from provider/app construction."""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path

from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, Field, SecretStr


_ENV_FIELDS = {
    "OPENAI_API_KEY": "openai_api_key",
    "TWILIO_ACCOUNT_SID": "twilio_account_sid",
    "TWILIO_AUTH_TOKEN": "twilio_auth_token",
}
_PLACEHOLDERS = frozenset({
    "your_openai_key", "your_twilio_account_sid", "your_twilio_auth_token",
    "replace_me", "replace-me", "change_me", "change-me",
})


class VoiceConfigurationError(ValueError):
    """Local configuration failure containing field names, never values."""


class VoiceCredentials(BaseModel):
    """Credentials must be deliberately unwrapped at a server-side boundary."""

    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    openai_api_key: SecretStr = Field(repr=False, exclude=True)
    twilio_account_sid: SecretStr = Field(repr=False, exclude=True)
    twilio_auth_token: SecretStr = Field(repr=False, exclude=True)


def load_voice_credentials(
    environment: Mapping[str, str], *, env_file: str | Path | None = None,
) -> VoiceCredentials:
    """Validate explicit inputs without contacting providers or changing env.

    Only a supplied file path is read. No file discovery or variable expansion
    occurs. Explicit environment entries override the file, including blanks:
    a blank override fails instead of falling back to an old file credential.
    This loader neither mounts voice routes nor authorizes a provider session.
    """
    return VoiceCredentials(**_load_values(_ENV_FIELDS, environment, env_file))


def load_openai_api_key(
    environment: Mapping[str, str], *, env_file: str | Path | None = None,
) -> SecretStr:
    """Load only the OpenAI key, under the same rules as the full loader."""
    values = _load_values({"OPENAI_API_KEY": "openai_api_key"}, environment, env_file)
    return SecretStr(values["openai_api_key"])


def _load_values(
    fields: Mapping[str, str], environment: Mapping[str, str], env_file: str | Path | None,
) -> dict[str, str]:
    values: dict[str, str | None] = {}
    if env_file is not None:
        if not isinstance(env_file, (str, Path)):
            raise VoiceConfigurationError("Environment file path must be a path")
        try:
            with Path(env_file).open(encoding="utf-8-sig") as stream:
                file_values = dotenv_values(stream=stream, interpolate=False)
        except (OSError, UnicodeError):
            raise VoiceConfigurationError("Unable to read configured environment file") from None
        values.update({name: file_values.get(name) for name in fields})

    for name in fields:
        if name in environment:
            values[name] = environment[name]

    validated: dict[str, str] = {}
    for name, field in fields.items():
        value = values.get(name)
        if not isinstance(value, str) or not value.strip():
            raise VoiceConfigurationError(f"{name} must be configured")
        if any(character.isspace() for character in value):
            raise VoiceConfigurationError(f"{name} must not contain whitespace")
        if value.casefold() in _PLACEHOLDERS or "${" in value:
            raise VoiceConfigurationError(f"{name} must not be a placeholder")
        if name == "TWILIO_ACCOUNT_SID" and re.fullmatch(r"AC[0-9a-fA-F]{32}", value) is None:
            raise VoiceConfigurationError("TWILIO_ACCOUNT_SID has an invalid format")
        validated[field] = value

    return validated
