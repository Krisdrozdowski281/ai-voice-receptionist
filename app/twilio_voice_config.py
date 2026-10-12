# Layer: backend configuration. Implements ARCHITECTURE.md clauses 6.1 and 9:
# server-side secrets and explicit configuration of the selected voice transport.
"""Protected, explicit TAC voice configuration without environment or provider I/O."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from pydantic import ConfigDict, Field
from tac.core.config import TACConfig

from app.voice_credentials import (
    VoiceConfigurationError,
    VoiceCredentials,
    load_voice_credentials,
)


class ReceptionistTACConfig(TACConfig):
    """SDK-compatible strings available internally, excluded from display/output."""

    model_config = ConfigDict(hide_input_in_errors=True)

    account_sid: str = Field(repr=False, exclude=True)
    auth_token: str = Field(repr=False, exclude=True)
    api_key: str = Field(repr=False, exclude=True)
    api_secret: str = Field(repr=False, exclude=True)
    phone_number: str = Field(repr=False, exclude=True)


def build_tac_voice_config(
    credentials: VoiceCredentials,
    *,
    twilio_api_key: str,
    twilio_api_secret: str,
    phone_number: str,
    voice_public_domain: str,
) -> ReceptionistTACConfig:
    """Adapt explicit validated values to TAC 2.5.0 without constructing clients.

    API key/secret and phone number are required by the installed SDK's config
    contract. This helper does not use TACConfig.from_env or enable Orchestrator,
    Knowledge, Memory, transfer or business actions. Local format checks do not
    verify credential ownership, number capabilities or public reachability.
    """
    if not isinstance(credentials, VoiceCredentials):
        raise VoiceConfigurationError("Explicit VoiceCredentials are required")
    # Revalidate even if the caller constructed the model directly, bypassing
    # the loader's checks. Error messages contain known names rather than values.
    checked = load_voice_credentials({
        "OPENAI_API_KEY": credentials.openai_api_key.get_secret_value(),
        "TWILIO_ACCOUNT_SID": credentials.twilio_account_sid.get_secret_value(),
        "TWILIO_AUTH_TOKEN": credentials.twilio_auth_token.get_secret_value(),
    })
    api_key = _required_value("TWILIO_API_KEY", twilio_api_key)
    api_secret = _required_value("TWILIO_API_SECRET", twilio_api_secret)
    phone = _required_value("TWILIO_PHONE_NUMBER", phone_number)
    if re.fullmatch(r"SK[0-9a-fA-F]{32}", api_key) is None:
        raise VoiceConfigurationError("TWILIO_API_KEY has an invalid format")
    if re.fullmatch(r"\+[1-9][0-9]{1,14}", phone) is None:
        raise VoiceConfigurationError("TWILIO_PHONE_NUMBER must be in E.164 format")
    domain = _normalized_domain(voice_public_domain)
    return ReceptionistTACConfig(
        account_sid=checked.twilio_account_sid.get_secret_value(),
        auth_token=checked.twilio_auth_token.get_secret_value(),
        api_key=api_key,
        api_secret=api_secret,
        phone_number=phone,
        voice_public_domain=domain,
    )


def _required_value(name: str, value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise VoiceConfigurationError(f"{name} must be explicitly configured")
    if any(character.isspace() for character in value):
        raise VoiceConfigurationError(f"{name} must not contain whitespace")
    if value.casefold().startswith("your_") or value.casefold() in {
        "replace_me", "replace-me", "change_me", "change-me",
    } or "${" in value:
        raise VoiceConfigurationError(f"{name} must not be a placeholder")
    return value


def _normalized_domain(value: str) -> str:
    value = _required_value("TWILIO_VOICE_PUBLIC_DOMAIN", value)
    message = "TWILIO_VOICE_PUBLIC_DOMAIN must be a TLS hostname without credentials, path or query"
    try:
        url = urlsplit(value if "://" in value else f"https://{value}")
        hostname, port = url.hostname, url.port
        if (
            url.scheme not in {"https", "wss"}
            or url.username is not None or url.password is not None
            or url.path not in {"", "/"} or "?" in value or "#" in value
            or not hostname or len(hostname) > 253
            or len(hostname.split(".")) < 2
            or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                       for label in hostname.split("."))
            or (port is not None and port == 0)
        ):
            raise VoiceConfigurationError(message)
    except ValueError:
        raise VoiceConfigurationError(message) from None
    return hostname if port is None else f"{hostname}:{port}"
