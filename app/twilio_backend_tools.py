"""Stage 3 provider adapters (Architecture clauses 6, 6.2, 7, 7.1 and 10).

TAC owns dispatch only. BackendTools remains the sole operation, validation,
audit and persistence authority. Production provider/session setup is outside
this module.
"""

from __future__ import annotations

import inspect
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from tac.tools import TACTool

from app.backend_tools import BackendTools
from app.live_tool_schemas import tool_parameter_schema
from app.schemas import FailureReason, ToolFailure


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


def _executor_for(
    tool_name: str,
    backend: BackendTools,
    context_provider: ContextProvider,
) -> Callable[..., Any]:
    async def execute(**arguments: Any) -> dict[str, Any]:
        try:
            context = context_provider()
            if inspect.isawaitable(context):
                context = await context
            if not isinstance(context, TrustedCallContext):
                raise TypeError("trusted context unavailable")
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
                if not isinstance(payload, dict):
                    payload = {}
                else:
                    payload = dict(payload)
                payload["session_id"] = context.session_id
                payload["raw_problem_text"] = "\n".join(backend.utterances)
                payload["caller_phone"] = context.caller_phone or ""
                forwarded["payload"] = payload
            return await backend.invoke(tool_name, forwarded)
        except Exception:
            # Do not expose provider/session context failures.
            return ToolFailure(reason=FailureReason.UNAVAILABLE).model_dump(mode="json")

    return execute


def create_twilio_backend_tools(
    backend: BackendTools,
    context_provider: ContextProvider,
) -> list[TACTool]:
    """Build the implemented pilot TAC tools bound to one backend session.

    Context is resolved at invocation time because caller transcript fragments
    and call metadata change during a conversation. Descriptions stay empty
    until business-approved provider wording is supplied.
    """
    tools: list[TACTool] = []
    for tool_name in PILOT_BACKEND_TOOL_NAMES:
        tools.append(
            TACTool(
                name=tool_name,
                description="",
                params_json_schema=tool_parameter_schema(tool_name),
                _raw_implementation=_executor_for(tool_name, backend, context_provider),
            )
        )
    return tools
