# Layer: backend notification policy. Implements ARCHITECTURE.md clauses
# 6.2, 7.1, 8.8, 8.9 and 9: owner routing and durable data only.
"""Owner-only draft rendering and the durable SMS dispatch boundary."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Protocol

from pydantic import SecretStr

from app.schemas import CreateLeadPayload


@dataclass(frozen=True)
class OwnerSmsConfig:
    business_name: str = field(repr=False)
    owner_phone: SecretStr = field(repr=False)
    sender_phone: SecretStr = field(repr=False)
    approved_templates: frozenset[str]

    def __post_init__(self) -> None:
        if (not isinstance(self.business_name, str) or not self.business_name.strip()
                or len(self.business_name) > 60 or any(unicodedata.category(c).startswith("C") for c in self.business_name)):
            raise ValueError("business_name must be nonblank text of at most 60 characters")
        for name in ("owner_phone", "sender_phone"):
            value = getattr(self, name)
            if not isinstance(value, SecretStr) or not re.fullmatch(r"\+[1-9][0-9]{7,14}", value.get_secret_value()):
                raise ValueError(f"{name} must be an explicit E.164 secret")
        if not isinstance(self.approved_templates, frozenset) or not self.approved_templates <= {"owner_lead"}:
            raise ValueError("only the explicit owner_lead template is supported")


@dataclass(frozen=True)
class SmsDispatchContext:
    key: str = field(repr=False)
    lead_id: str = field(repr=False)
    template: str
    payload: CreateLeadPayload = field(repr=False)
    dispatch_started: bool
    provider_reference: str | None = field(default=None, repr=False)


class SmsDispatchRepository(Protocol):
    async def sms_dispatch_context(self, key: str) -> SmsDispatchContext: ...
    async def reserve_sms_dispatch(self, key: str, lead_id: str, template: str) -> bool:
        """Commit a one-use marker under an active outbox lease before sending."""
        ...
    async def save_sms_reference(self, key: str, reference: str) -> None: ...
    async def recover_sms_reference(self, key: str, reference: str, operator_id: str) -> None: ...


def _line(value: str | None, limit: int, fallback: str) -> str:
    if value is None:
        return fallback
    cleaned = " ".join("".join(" " if unicodedata.category(c).startswith("C") else c for c in value).split())
    if not cleaned:
        return fallback
    return cleaned if len(cleaned) <= limit else cleaned[:limit - 3] + "..."


def render_owner_sms(config: OwnerSmsConfig, context: SmsDispatchContext) -> str:
    """Proposed owner wording; host must obtain approval before any real send.

    Cropping/whitespace normalization is for this notification only. The stored
    raw problem is untouched. No caller field controls the recipient or template.
    """
    if context.template not in config.approved_templates:
        raise ValueError("unapproved owner SMS template")
    payload = CreateLeadPayload.model_validate(context.payload.model_dump())
    return "\n".join((
        f"{config.business_name}: callback lead",
        f"Urgency: {payload.urgency.value}; safety: {payload.safety_status.value}",
        "Caller: " + _line(payload.caller_name, 40, "Not supplied"),
        "Callback: " + _line(payload.caller_phone, 32, "Not supplied"),
        "Postcode: " + _line(payload.postcode_normalised, 10, "Not captured"),
        "Address: " + _line(payload.address_text, 80, "Not captured"),
        "Problem: " + _line(payload.raw_problem_text, 180, "Not supplied"),
        "Lead: " + _line(context.lead_id, 36, "Not supplied"),
    ))
