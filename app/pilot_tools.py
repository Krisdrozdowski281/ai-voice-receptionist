# Layer: backend orchestrator. Implements ARCHITECTURE.md clauses 6.2, 7 and 7.1.
"""Transport-neutral pilot tool dispatch shared by the phone and browser paths.

Server-derived facts replace whatever the model supplied before BackendTools
validates the request. This module imports no telephony or provider SDK.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from app.backend_tools import BackendTools

# Pricing, booking, and unimplemented address-resolution handlers remain out
# of the pilot's voice tool list even though clause-7 contracts exist for them.
PILOT_BACKEND_TOOL_NAMES = (
    "capture_problem",
    "reassess_safety",
    "get_safety_script",
    "validate_postcode",
    "create_lead",
    "send_owner_sms",
    "escalate_to_human",
)


@dataclass(frozen=True)
class TrustedCallContext:
    """Server-derived call facts; values must never come from model arguments."""

    session_id: str
    caller_utterance: str | None = None
    caller_phone: str | None = None
    # Everything the caller said, used only to verify a different callback
    # number. None means the server's own number is always used.
    caller_words: str | None = None


ContextProvider = Callable[[], TrustedCallContext | Awaitable[TrustedCallContext]]


async def invoke_pilot_tool(
    tool_name: str, backend: BackendTools, context: TrustedCallContext, arguments: dict[str, Any],
) -> dict[str, Any]:
    """Replace model-supplied facts with server facts, then invoke the backend."""
    if tool_name not in PILOT_BACKEND_TOOL_NAMES:
        raise ValueError("tool is outside the pilot allow-list")
    if context.session_id != backend.session_id:
        raise ValueError("trusted session mismatch")
    forwarded = dict(arguments)
    if tool_name == "capture_problem":
        forwarded["session_id"] = context.session_id
        # Raw text is server-captured transcript evidence, never a
        # model-generated quotation or summary.
        forwarded["raw_text"] = context.caller_utterance or ""
    elif tool_name == "reassess_safety":
        forwarded["problem_id"] = backend.problem_id or ""
        forwarded["new_utterance"] = context.caller_utterance or ""
    elif tool_name == "get_safety_script":
        forwarded["safety_script_id"] = backend.safety_script_id or ""
    elif tool_name == "create_lead":
        payload = forwarded.get("payload")
        payload = dict(payload) if isinstance(payload, dict) else {}
        payload["session_id"] = context.session_id
        payload["raw_problem_text"] = "\n".join(backend.utterances)
        payload["caller_phone"] = _callback_phone(payload.get("caller_phone"), context)
        # Tool results give the model only a yes/no safety flag, so it cannot
        # know the exact status or category. A wrong guess would lose the lead.
        payload["safety_status"] = backend.safety_status.value
        payload["problem_category"] = backend.problem_category.value
        payload["problem_subcategory"] = backend.problem_subcategory.value
        forwarded["payload"] = payload
    return await backend.invoke(tool_name, forwarded)


_DIGIT_WORDS = {
    "zero": "0", "oh": "0", "o": "0", "nought": "0", "naught": "0", "one": "1", "two": "2",
    "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
}
_REPEATS = {"double": 2, "triple": 3, "treble": 3}


def spoken_digits(text: str) -> str:
    """Digits in the order said, including words such as "double seven"."""
    digits, repeat = "", 1
    for token in re.findall(r"\d|[a-z]+", text.casefold()):
        if token in _REPEATS:
            repeat = _REPEATS[token]
            continue
        digits += _DIGIT_WORDS.get(token, token if token.isdigit() else "") * repeat
        repeat = 1
    return digits


def _callback_phone(supplied: Any, context: TrustedCallContext) -> str:
    """Use a different UK number only if the caller actually said its digits.

    A blank return makes BackendTools reject the lead, so the caller is asked
    again instead of being told that a wrong number was saved.
    """
    known = context.caller_phone or ""
    digits = re.sub(r"\D", "", supplied) if isinstance(supplied, str) else ""
    if context.caller_words is None or not digits or digits == re.sub(r"\D", "", known):
        return known
    national = re.sub(r"^(?:0044|44|0)", "", digits)
    if re.fullmatch(r"[1-9]\d{8,9}", national) and national in spoken_digits(context.caller_words):
        return f"+44{national}"
    return ""
