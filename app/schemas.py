"""Typed request and response contracts for the 14 clause-7 tools.

These models define the backend boundary only. They do not perform safety
classification, address lookup, pricing, booking, persistence, or delivery.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.config import TOOL_TIMEOUT_BUDGETS


class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)


class Urgency(str, Enum):
    EMERGENCY = "emergency"
    URGENT = "urgent"
    ROUTINE = "routine"
    UNKNOWN = "unknown"


class ProblemCategory(str, Enum):
    PLUMBING = "plumbing"
    LOCKSMITH = "locksmith"
    OTHER = "other"


class ProblemSubcategory(str, Enum):
    LEAK = "leak"
    BLOCKED_DRAIN = "blocked_drain"
    BOILER = "boiler"
    WATER_HEATER = "water_heater"
    TOILET = "toilet"
    TAP = "tap"
    FLOODING = "flooding"
    LOCKOUT = "lockout"
    BROKEN_KEY = "broken_key"
    LOCK_DAMAGE = "lock_damage"
    DOOR_SECURE = "door_secure"
    UNKNOWN = "unknown"


class SafetyStatus(str, Enum):
    SAFE = "safe"
    SAFETY_CONCERN = "safety_concern"
    EMERGENCY = "emergency"
    UNKNOWN = "unknown"


class AddressMatchStatus(str, Enum):
    MATCHED = "matched"
    AMBIGUOUS = "ambiguous"
    NOT_FOUND = "not_found"
    FALLBACK = "fallback"


class AddressConfirmationStatus(str, Enum):
    CONFIRMED = "confirmed"
    CORRECTED = "corrected"
    DECLINED = "declined"
    PENDING = "pending"


class ConsentStatus(str, Enum):
    GRANTED = "granted"
    DENIED = "denied"
    NOT_ASKED = "not_asked"


class LeadSource(str, Enum):
    LIVE_CALL = "live_call"
    AFTER_HOURS = "after_hours"
    UNANSWERED = "unanswered"


class SmsDeliveryStatus(str, Enum):
    PENDING = "pending"
    DELIVERED = "delivered"
    FAILED = "failed"


class FailureReason(str, Enum):
    TIMEOUT = "timeout"
    INVALID_INPUT = "invalid_input"
    UNAVAILABLE = "unavailable"
    NOT_FOUND = "not_found"
    CONFLICT = "conflict"
    UNKNOWN = "unknown"


class EscalationMethod(str, Enum):
    TRANSFER = "transfer"
    CALLBACK = "callback"


class AddressMatch(str, Enum):
    MATCHED = "matched"
    AMBIGUOUS = "ambiguous"
    NOT_FOUND = "not_found"


class ProblemRequest(ContractModel):
    raw_text: Annotated[str, Field(min_length=1)]
    session_id: Annotated[str, Field(min_length=1)]


class CaptureProblemResult(ContractModel):
    ok: Literal[True] = True
    problem_id: Annotated[str, Field(min_length=1)]
    raw_text: str
    category: ProblemCategory
    subcategory: ProblemSubcategory
    safety_flag: bool
    safety_script_id: str | None


class ReassessSafetyRequest(ContractModel):
    problem_id: Annotated[str, Field(min_length=1)]
    new_utterance: Annotated[str, Field(min_length=1)]


class ReassessSafetyResult(ContractModel):
    ok: Literal[True] = True
    safety_flag: bool
    safety_script_id: str | None


class SafetyScriptRequest(ContractModel):
    safety_script_id: Annotated[str, Field(min_length=1)]


class SafetyScriptResult(ContractModel):
    ok: Literal[True] = True
    script_text: Annotated[str, Field(min_length=1)]


class ValidatePostcodeRequest(ContractModel):
    postcode_raw: Annotated[str, Field(min_length=1)]


class ValidatePostcodeResult(ContractModel):
    ok: Literal[True] = True
    postcode_normalised: Annotated[str, Field(min_length=1)]


class AddressCandidate(ContractModel):
    uprn: Annotated[str, Field(min_length=1)]
    line_1: Annotated[str, Field(min_length=1)]
    line_2: str | None
    post_town: Annotated[str, Field(min_length=1)]
    postcode: Annotated[str, Field(min_length=1)]

    @model_validator(mode="after")
    def required_address_values_are_nonblank(self) -> "AddressCandidate":
        for field_name in ("uprn", "line_1", "post_town", "postcode"):
            if not getattr(self, field_name).strip():
                raise ValueError(f"{field_name} must contain non-whitespace text")
        return self


class LookupAddressesRequest(ContractModel):
    postcode: Annotated[str, Field(min_length=1)]


class LookupAddressesResult(ContractModel):
    ok: Literal[True] = True
    addresses: list[AddressCandidate] = Field(max_length=50)


class CleanseAddressRequest(ContractModel):
    freeform: Annotated[str, Field(min_length=1)]


class CleanseAddressResult(ContractModel):
    ok: Literal[True] = True
    match: AddressMatch
    confidence: Annotated[float, Field(ge=0, le=1)]


class GetPricingRequest(ContractModel):
    issue_category: Annotated[str, Field(min_length=1)]
    urgency: Urgency
    postcode_area: Annotated[str, Field(min_length=1)]


class PriceRange(ContractModel):
    label: Annotated[str, Field(min_length=1)]
    amount: Annotated[str, Field(min_length=1)]


class GetPricingResult(ContractModel):
    ok: Literal[True] = True
    ranges: list[PriceRange]
    disclaimers: list[str]


class CheckAvailabilityRequest(ContractModel):
    job_type: Annotated[str, Field(min_length=1)]
    date_range: Annotated[str, Field(min_length=1)]


class AvailabilitySlot(ContractModel):
    slot_id: Annotated[str, Field(min_length=1)]
    start: datetime
    end: datetime


class CheckAvailabilityResult(ContractModel):
    ok: Literal[True] = True
    slots: list[AvailabilitySlot]


class HoldSlotRequest(ContractModel):
    slot_id: Annotated[str, Field(min_length=1)]
    ttl_seconds: Annotated[int, Field(gt=0)] = 120


class HoldSlotResult(ContractModel):
    ok: Literal[True] = True
    hold_id: Annotated[str, Field(min_length=1)]
    expires_at: datetime


class ConfirmBookingRequest(ContractModel):
    hold_id: Annotated[str, Field(min_length=1)]
    lead_id: Annotated[str, Field(min_length=1)]


class ConfirmBookingResult(ContractModel):
    ok: Literal[True] = True
    booking_id: Annotated[str, Field(min_length=1)]
    confirmed_at: datetime


class ReleaseHoldRequest(ContractModel):
    hold_id: Annotated[str, Field(min_length=1)]


class ReleaseHoldResult(ContractModel):
    ok: Literal[True] = True


class CreateLeadPayload(ContractModel):
    session_id: Annotated[str, Field(min_length=1)]
    raw_problem_text: Annotated[str, Field(min_length=1)]
    problem_category: ProblemCategory
    problem_subcategory: ProblemSubcategory
    urgency: Urgency
    safety_status: SafetyStatus
    postcode_normalised: Annotated[str, Field(min_length=1)] | None
    address_match_status: AddressMatchStatus
    address_confirmation_status: AddressConfirmationStatus
    address_uprn: str | None
    address_text: Annotated[str, Field(min_length=1)] | None
    caller_name: str | None
    caller_phone: Annotated[str, Field(min_length=1)]
    consent_status: ConsentStatus
    source: LeadSource

    @field_validator("problem_subcategory")
    @classmethod
    def subcategory_matches_category(
        cls, value: ProblemSubcategory, info: object
    ) -> ProblemSubcategory:
        category = getattr(info, "data", {}).get("problem_category")
        allowed = {
            ProblemCategory.PLUMBING: {
                ProblemSubcategory.LEAK, ProblemSubcategory.BLOCKED_DRAIN,
                ProblemSubcategory.BOILER, ProblemSubcategory.WATER_HEATER,
                ProblemSubcategory.TOILET, ProblemSubcategory.TAP,
                ProblemSubcategory.FLOODING,
            },
            ProblemCategory.LOCKSMITH: {
                ProblemSubcategory.LOCKOUT, ProblemSubcategory.BROKEN_KEY,
                ProblemSubcategory.LOCK_DAMAGE, ProblemSubcategory.DOOR_SECURE,
            },
            ProblemCategory.OTHER: set(),
        }
        if value != ProblemSubcategory.UNKNOWN and value not in allowed.get(category, set()):
            raise ValueError("problem_subcategory is not configured for problem_category")
        return value

    @model_validator(mode="after")
    def address_uprn_only_for_confirmed_match(self) -> "CreateLeadPayload":
        unresolved = self.postcode_normalised is None or self.address_text is None
        if unresolved and (
            self.address_match_status is AddressMatchStatus.MATCHED
            or self.address_confirmation_status in (
                AddressConfirmationStatus.CONFIRMED, AddressConfirmationStatus.CORRECTED,
            )
            or self.address_uprn is not None
        ):
            raise ValueError("unresolved address cannot be matched, confirmed or assigned a UPRN")
        if self.address_text is not None and not self.address_text.strip():
            raise ValueError("address_text must be nonblank or explicitly null")
        if self.address_uprn is not None and (
            self.address_match_status != AddressMatchStatus.MATCHED
            or self.address_confirmation_status
            not in (AddressConfirmationStatus.CONFIRMED, AddressConfirmationStatus.CORRECTED)
        ):
            raise ValueError("address_uprn requires a matched, caller-confirmed address")
        return self


class CreateLeadRequest(ContractModel):
    payload: CreateLeadPayload
    # Same key identifies the same intended lead across retries; retain for
    # IDEMPOTENCY_RETENTION_SECONDS in the persistence layer.
    idempotency_key: Annotated[str, Field(min_length=1, strip_whitespace=True)]

    @field_validator("idempotency_key")
    @classmethod
    def nonblank_key(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("idempotency_key must not be blank")
        return value


class CreateLeadResult(ContractModel):
    ok: Literal[True] = True
    lead_id: Annotated[str, Field(min_length=1)]


class SendOwnerSmsRequest(ContractModel):
    lead_id: Annotated[str, Field(min_length=1)]
    template: Annotated[str, Field(min_length=1)]
    idempotency_key: Annotated[str, Field(min_length=1, strip_whitespace=True)]

    @field_validator("idempotency_key")
    @classmethod
    def nonblank_key(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("idempotency_key must not be blank")
        return value


class SendOwnerSmsResult(ContractModel):
    ok: Literal[True] = True
    delivery_status: SmsDeliveryStatus
    delivered_at: datetime | None

    @model_validator(mode="after")
    def delivered_timestamp_consistency(self) -> "SendOwnerSmsResult":
        if (self.delivery_status == SmsDeliveryStatus.DELIVERED) != (self.delivered_at is not None):
            raise ValueError("delivered_at must be present exactly when delivery_status is delivered")
        return self


class EscalateToHumanRequest(ContractModel):
    reason: Annotated[str, Field(min_length=1)]
    lead_id: Annotated[str, Field(min_length=1)]


class EscalateToHumanResult(ContractModel):
    ok: Literal[True] = True
    method: EscalationMethod


class ToolFailure(ContractModel):
    ok: Literal[False] = False
    reason: FailureReason


class ToolTimeout(ContractModel):
    """Timeout means external-action outcome is unknown, not failed."""

    ok: Literal[False] = False
    reason: Literal["timeout"] = "timeout"


def timeout_response() -> dict[str, str | bool]:
    return {"ok": False, "reason": "timeout"}


TOOL_MODELS: dict[str, tuple[type[ContractModel], type[ContractModel]]] = {
    "capture_problem": (ProblemRequest, CaptureProblemResult),
    "reassess_safety": (ReassessSafetyRequest, ReassessSafetyResult),
    "get_safety_script": (SafetyScriptRequest, SafetyScriptResult),
    "validate_postcode": (ValidatePostcodeRequest, ValidatePostcodeResult),
    "lookup_addresses": (LookupAddressesRequest, LookupAddressesResult),
    "cleanse_address": (CleanseAddressRequest, CleanseAddressResult),
    "get_pricing": (GetPricingRequest, GetPricingResult),
    "check_availability": (CheckAvailabilityRequest, CheckAvailabilityResult),
    "hold_slot": (HoldSlotRequest, HoldSlotResult),
    "confirm_booking": (ConfirmBookingRequest, ConfirmBookingResult),
    "release_hold": (ReleaseHoldRequest, ReleaseHoldResult),
    "create_lead": (CreateLeadRequest, CreateLeadResult),
    "send_owner_sms": (SendOwnerSmsRequest, SendOwnerSmsResult),
    "escalate_to_human": (EscalateToHumanRequest, EscalateToHumanResult),
}

assert set(TOOL_MODELS) == set(TOOL_TIMEOUT_BUDGETS)
