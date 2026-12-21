"""Mock-only tests for TAC-to-BackendTools delegation."""

from __future__ import annotations

import unittest
import json
from types import SimpleNamespace
from typing import Any

from tac.channels.voice import VoiceChannel
from tac.channels.voice.media_streams.gpt_live import (
    GPTLiveProvider,
    GPTLiveProviderConfig,
    TWILIO_AUDIO_FORMAT_FOR_GPT_LIVE,
)

from app.live_tool_schemas import tool_parameter_schema
from app.schemas import ProblemCategory, ProblemSubcategory, SafetyStatus
from app.twilio_backend_tools import (
    PILOT_BACKEND_TOOL_NAMES,
    TrustedCallContext,
    create_twilio_backend_tools,
)


class BackendProbe:
    def __init__(self) -> None:
        self.session_id = "server-session"
        self.utterances = ("Caller said exactly this", "Second caller statement")
        self.safety_status = SafetyStatus.EMERGENCY
        self.problem_category = ProblemCategory.PLUMBING
        self.problem_subcategory = ProblemSubcategory.LEAK
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def invoke(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((name, arguments))
        return {"ok": True}


def find_tool(tools: list[Any], name: str) -> Any:
    return next(tool for tool in tools if tool.name == name)


class TwilioBackendAdapterTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_pilot_implemented_tools_are_created_with_contract_schemas(self) -> None:
        backend = BackendProbe()
        tools = create_twilio_backend_tools(
            backend,
            lambda: TrustedCallContext("server-session"),
        )
        self.assertEqual(tuple(tool.name for tool in tools), PILOT_BACKEND_TOOL_NAMES)
        self.assertNotIn("get_pricing", [tool.name for tool in tools])
        self.assertNotIn("hold_slot", [tool.name for tool in tools])
        self.assertNotIn("lookup_addresses", [tool.name for tool in tools])
        for tool in tools:
            self.assertEqual(tool.params_json_schema, tool_parameter_schema(tool.name))

    async def test_capture_problem_uses_server_session_and_trusted_raw_utterance(self) -> None:
        backend = BackendProbe()
        tools = create_twilio_backend_tools(
            backend,
            lambda: TrustedCallContext(
                "server-session", caller_utterance="Trusted words from call transcript"
            ),
        )
        result = await find_tool(tools, "capture_problem")(
            raw_text="model invented summary", session_id="forged-session"
        )
        self.assertEqual(result, {"ok": True})
        self.assertEqual(backend.calls, [(
            "capture_problem",
            {"raw_text": "Trusted words from call transcript", "session_id": "server-session"},
        )])

    async def test_create_lead_uses_backend_transcript_and_server_phone(self) -> None:
        backend = BackendProbe()
        tools = create_twilio_backend_tools(
            backend,
            lambda: TrustedCallContext(
                "server-session", caller_phone="+447700900123"
            ),
        )
        supplied_payload = {
            "session_id": "forged-session",
            "raw_problem_text": "model summary",
            "caller_phone": "+44000000000",
            "safety_status": "safe",
            "problem_category": "locksmith",
            "problem_subcategory": "lockout",
        }
        await find_tool(tools, "create_lead")(
            payload=supplied_payload,
            idempotency_key="idem-1",
        )
        forwarded = backend.calls[0][1]
        self.assertEqual(forwarded["payload"]["session_id"], "server-session")
        self.assertEqual(
            forwarded["payload"]["raw_problem_text"],
            "Caller said exactly this\nSecond caller statement",
        )
        self.assertEqual(forwarded["payload"]["caller_phone"], "+447700900123")
        # The model sees only a yes/no flag, so backend triage is authoritative.
        self.assertEqual(forwarded["payload"]["safety_status"], "emergency")
        self.assertEqual(forwarded["payload"]["problem_category"], "plumbing")
        self.assertEqual(forwarded["payload"]["problem_subcategory"], "leak")
        self.assertEqual(supplied_payload["raw_problem_text"], "model summary")

    async def test_safety_reassessment_and_script_use_backend_evidence(self) -> None:
        backend = BackendProbe()
        backend.problem_id = "problem-server-owned"
        backend.safety_script_id = "script-approved-by-backend"
        tools = create_twilio_backend_tools(
            backend,
            lambda: TrustedCallContext(
                "server-session", caller_utterance="Caller safety detail"
            ),
        )
        await find_tool(tools, "reassess_safety")(
            problem_id="model-picked-problem", new_utterance="model invented detail"
        )
        await find_tool(tools, "get_safety_script")(
            safety_script_id="model-picked-script"
        )
        self.assertEqual(backend.calls, [
            ("reassess_safety", {
                "problem_id": "problem-server-owned",
                "new_utterance": "Caller safety detail",
            }),
            ("get_safety_script", {
                "safety_script_id": "script-approved-by-backend",
            }),
        ])

    async def test_wrong_server_session_fails_without_backend_dispatch(self) -> None:
        backend = BackendProbe()
        tools = create_twilio_backend_tools(
            backend,
            lambda: TrustedCallContext("different-session"),
        )
        result = await find_tool(tools, "validate_postcode")(postcode_raw="SW1A 1AA")
        self.assertEqual(result, {"ok": False, "reason": "unavailable"})
        self.assertEqual(backend.calls, [])

    async def test_installed_tac_provider_dispatches_wrapper_to_backend(self) -> None:
        backend = BackendProbe()
        tools = create_twilio_backend_tools(
            backend,
            lambda: TrustedCallContext(
                "server-session", caller_utterance="Caller transcript"
            ),
        )
        config = GPTLiveProviderConfig(
            openai_api_key="sk-test-only-no-network",
            tools=tools,
            default_session_config={
                "model": "gpt-live-1.2",
                "audio": {"format": TWILIO_AUDIO_FORMAT_FOR_GPT_LIVE},
            },
        )
        channel = VoiceChannel(SimpleNamespace(config=SimpleNamespace()), config=config)
        self.assertIsInstance(channel._provider, GPTLiveProvider)
        result = await channel._provider._run_tool_call(
            "mock-conversation",
            "capture_problem",
            json.dumps({"raw_text": "invented", "session_id": "attacker"}),
        )
        self.assertEqual(result, {"ok": True})
        self.assertEqual(backend.calls, [(
            "capture_problem",
            {"raw_text": "Caller transcript", "session_id": "server-session"},
        )])


if __name__ == "__main__":
    unittest.main()
