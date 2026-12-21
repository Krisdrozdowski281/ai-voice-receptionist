# Layer: backend orchestrator. Implements ARCHITECTURE.md clauses 6.2, 7 and 7.1.
"""Transport-neutral pilot tool dispatch shared by the phone and browser paths.

Server-derived facts replace whatever the model supplied before BackendTools
validates the request. This module imports no telephony or provider SDK.
"""

from __future__ import annotations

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
        payload["caller_phone"] = context.caller_phone or ""
        # Tool results give the model only a yes/no safety flag, so it cannot
        # know the exact status or category. A wrong guess would lose the lead.
        payload["safety_status"] = backend.safety_status.value
        payload["problem_category"] = backend.problem_category.value
        payload["problem_subcategory"] = backend.problem_subcategory.value
        forwarded["payload"] = payload
    return await backend.invoke(tool_name, forwarded)
