"""GPT-Live adapters for the provider-neutral VoiceSession boundary."""

from __future__ import annotations

import json
from typing import Any, Callable

from app.voice_session import SessionPort, ToolExecutor


class RegistryToolExecutor(ToolExecutor):
    """Keep per-call tool validation and trusted-context replacement in registry."""

    def __init__(self, registry: Any, call_sid: str) -> None:
        self.registry = registry
        self.call_sid = call_sid

    async def invoke(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        return await self.registry.invoke(self.call_sid, tool, json.dumps(arguments))


class TACSessionPort(SessionPort):
    """Send tool results on the owning call's GPT-Live websocket."""

    def __init__(self, send: Callable[[dict[str, Any]], Any]) -> None:
        self._send = send

    async def send_tool_result(self, delegation_id: str, result: dict[str, Any]) -> None:
        await self._send({
            "type": "response.item.create",
            "item": {
                "type": "function_call_output",
                "call_id": delegation_id,
                "output": json.dumps(result),
            },
        })
        await self._send({"type": "response.create"})

    async def request_close(self) -> None:
        await self._send({"type": "session.close"})
