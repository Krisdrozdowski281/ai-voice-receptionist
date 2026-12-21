"""Stage 3 provider adapters (Architecture clauses 6, 6.2, 7, 7.1 and 10).

TAC owns dispatch only. BackendTools remains the sole operation, validation,
audit and persistence authority. Production provider/session setup is outside
this module.
"""

from __future__ import annotations

import inspect
from typing import Any, Callable

from tac.tools import TACTool

from app.backend_tools import BackendTools
from app.live_tool_schemas import tool_parameter_schema
from app.pilot_tools import (
    PILOT_BACKEND_TOOL_NAMES,
    ContextProvider,
    TrustedCallContext,
    invoke_pilot_tool,
)
from app.schemas import FailureReason, ToolFailure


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
            return await invoke_pilot_tool(tool_name, backend, context, arguments)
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
