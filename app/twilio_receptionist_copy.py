"""Owner-approved receptionist wording for explicit, isolated TAC setup."""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping
import unicodedata

from app.twilio_backend_tools import PILOT_BACKEND_TOOL_NAMES


@dataclass(frozen=True)
class ReceptionistCopy:
    """Approved call copy generated for an explicitly supplied business name."""

    session_instructions: str
    disclosure_text: str
    tool_descriptions: Mapping[str, str]


def build_receptionist_copy(business_name: str) -> ReceptionistCopy:
    """Build approved copy without starting or configuring any provider."""
    name = _validated_business_name(business_name)
    tool_descriptions = {
        "capture_problem": (
            "Submit the caller’s latest description for backend capture and classification. "
            "Use the caller’s words; don’t replace them with a model-written summary."
        ),
        "reassess_safety": (
            "Recheck the current problem after the caller provides new safety-relevant "
            "information or a correction. Follow the backend result."
        ),
        "get_safety_script": (
            "Retrieve the fixed safety wording selected by the backend. Read the returned "
            "script verbatim; don’t paraphrase or add instructions."
        ),
        "validate_postcode": (
            "Ask for the caller’s postcode and send it for backend format validation. "
            "Say it is valid only if the backend confirms."
        ),
        "create_lead": (
            "Save the callback request after collecting and confirming the details the "
            "backend requires. Don’t imply that an appointment or price is confirmed."
        ),
        "send_owner_sms": (
            "Queue the backend-authorized owner notification for a saved lead. Don’t claim "
            "delivery unless the backend confirms it."
        ),
        "escalate_to_human": (
            "Request human escalation through the backend when its policy indicates it. "
            "Don’t promise a transfer or callback time unless the backend confirms it."
        ),
    }
    if set(tool_descriptions) != set(PILOT_BACKEND_TOOL_NAMES):
        raise RuntimeError("approved descriptions must match the pilot backend tools")

    session_instructions = (
        f"You are an automated receptionist for {name}. Keep replies brief and calm. "
        "Collect the caller’s problem and callback details for follow-up. Ask one "
        "question at a time, accept corrections, and don’t ask for information the "
        "caller has already given.\n\n"
        "Don’t diagnose, quote prices, state availability or policies, promise a booking "
        "or arrival time, or claim a message was saved or sent unless the backend "
        "confirms it. Use the backend for every decision and wait for its result. Read "
        "any returned safety script verbatim; don’t paraphrase it or add your own safety "
        "advice. If information is unclear, ask one brief clarifying question or say the "
        "team can follow up."
    )
    return ReceptionistCopy(
        session_instructions=session_instructions,
        disclosure_text=(
            f"This is an automated assistant for {name}. I can take your details and "
            "ask the team to follow up."
        ),
        tool_descriptions=MappingProxyType(tool_descriptions),
    )


def _validated_business_name(business_name: str) -> str:
    if not isinstance(business_name, str):
        raise ValueError("business_name must be a nonblank single-line name")
    name = business_name.strip()
    if not name or any(unicodedata.category(character) == "Cc" for character in name):
        raise ValueError("business_name must be a nonblank single-line name")
    return name
