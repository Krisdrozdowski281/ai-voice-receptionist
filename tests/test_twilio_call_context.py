"""Per-call TAC identity and tool-routing tests; no server or provider IO."""

from __future__ import annotations

import asyncio
import importlib.metadata
import json
import unittest
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

from tac.channels.voice import VoiceChannel
from tac.channels.voice.media_streams.gpt_live import (
    GPTLiveProvider,
    TWILIO_AUDIO_FORMAT_FOR_GPT_LIVE,
)
from tac.models.voice import TwiMLRequest
from tac.tools import TACTool

from app.twilio_call_context import (
    PerCallGPTLiveProvider,
    PerCallGPTLiveProviderConfig,
    TwilioCallRegistry,
)
from app.twilio_backend_tools import TrustedCallContext


class BackendProbe:
    def __init__(self, session_id: str) -> None:
        self.session_id = session_id
        self.utterances = (f"verbatim for {session_id}",)
        self.problem_id = f"problem-{session_id}"
        self.safety_script_id = f"script-{session_id}"
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def invoke(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((name, arguments))
        return {"ok": True, "session": self.session_id}


def make_provider(
    registry: TwilioCallRegistry,
    *,
    interruption_event_mapper: Any = None,
) -> PerCallGPTLiveProvider:
    config = PerCallGPTLiveProviderConfig(
        openai_api_key="sk-test-only-no-network",
        call_registry=registry,
        interruption_event_mapper=interruption_event_mapper,
        default_session_config={
            "model": "gpt-live-1",
            "audio": {"format": TWILIO_AUDIO_FORMAT_FOR_GPT_LIVE},
        },
    )
    channel = VoiceChannel(SimpleNamespace(config=SimpleNamespace()), config=config)
    assert isinstance(channel._provider, PerCallGPTLiveProvider)
    return channel._provider


class TwilioPerCallContextTests(unittest.IsolatedAsyncioTestCase):
    async def test_provider_private_dispatch_seam_matches_pinned_sdk(self) -> None:
        self.assertEqual(importlib.metadata.version("twilio-agent-connect"), "2.5.0")

    async def test_provider_config_rejects_process_global_executable_tools(self) -> None:
        registry = TwilioCallRegistry()
        with self.assertRaises(ValueError):
            PerCallGPTLiveProviderConfig(
                openai_api_key="sk-test-only-no-network",
                call_registry=registry,
                tools=[TACTool(
                    name="global_tool",
                    description="",
                    params_json_schema={"type": "object", "properties": {}, "required": [], "additionalProperties": False},
                    _raw_implementation=lambda: {"ok": True},
                )],
            )

    async def test_concurrent_provider_dispatch_uses_distinct_server_contexts(self) -> None:
        registry = TwilioCallRegistry()
        backends = {call_id: BackendProbe(call_id) for call_id in ("CA-one", "CA-two")}
        transcripts = {"CA-one": "Caller one exact words", "CA-two": "Caller two exact words"}
        for call_id, backend in backends.items():
            request = TwiMLRequest.from_form({
                "CallSid": call_id,
                "From": f"+4477009000{1 if call_id == 'CA-one' else 2}",
            })
            registry.register_from_twiml(request, backend, lambda sid: transcripts[sid])
            registry.mark_started(call_id)

        provider = make_provider(registry)
        sent: list[tuple[str, dict[str, Any]]] = []
        class Socket:
            def __init__(self, call_id: str) -> None:
                self.call_id = call_id
            async def send(self, payload: str) -> None:
                sent.append((self.call_id, json.loads(payload)))
        for call_id in backends:
            provider._calls[call_id] = SimpleNamespace(model_ws=Socket(call_id))

        await asyncio.gather(*(
            provider._handle_function_call(call_id, {
                "call_id": f"tool-{call_id}",
                "id": f"item-{call_id}",
                "name": "capture_problem",
                "arguments": json.dumps({
                    "raw_text": "untrusted model summary",
                    "session_id": "forged session",
                }),
            })
            for call_id in backends
        ))

        for call_id, backend in backends.items():
            self.assertEqual(len(backend.calls), 1)
            self.assertEqual(backend.calls[0][0], "capture_problem")
            self.assertEqual(backend.calls[0][1], {
                "raw_text": transcripts[call_id],
                "session_id": call_id,
            })

        lead_payload = {
            "session_id": "forged",
            "raw_problem_text": "forged summary",
            "problem_category": "plumbing",
            "problem_subcategory": "tap",
            "urgency": "routine",
            "safety_status": "unknown",
            "postcode_normalised": None,
            "address_match_status": "not_found",
            "address_confirmation_status": "pending",
            "address_uprn": None,
            "address_text": None,
            "caller_name": None,
            "caller_phone": "+44000000000",
            "consent_status": "not_asked",
            "source": "after_hours",
        }
        await asyncio.gather(*(
            provider._run_tool_call(call_id, "create_lead", json.dumps({
                "payload": lead_payload,
                "idempotency_key": f"key-{call_id}",
            }))
            for call_id in backends
        ))
        for index, (call_id, backend) in enumerate(backends.items(), start=1):
            lead_call = backend.calls[1][1]["payload"]
            self.assertEqual(lead_call["session_id"], call_id)
            self.assertEqual(lead_call["raw_problem_text"], f"verbatim for {call_id}")
            self.assertEqual(lead_call["caller_phone"], f"+4477009000{index}")

        outputs = [event for _, event in sent if event.get("type") == "response.item.create"]
        self.assertEqual(len(outputs), 2)
        result_sessions = {
            json.loads(event["item"]["output"])["session"] for event in outputs
        }
        self.assertEqual(result_sessions, {"CA-one", "CA-two"})

    async def test_unregistered_or_retired_call_fails_closed(self) -> None:
        registry = TwilioCallRegistry()
        backend = BackendProbe("CA-only")
        registry.register("CA-only", backend, lambda: None)
        registry.mark_started("CA-only")
        provider = make_provider(registry)
        self.assertEqual(
            await provider._run_tool_call("CA-unknown", "validate_postcode", '{"postcode_raw":"SW1A 1AA"}'),
            {"ok": False, "reason": "unavailable"},
        )
        registry.close_call("CA-only")
        self.assertEqual(
            await provider._run_tool_call("CA-only", "validate_postcode", '{"postcode_raw":"SW1A 1AA"}'),
            {"ok": False, "reason": "unavailable"},
        )

    async def test_completed_call_item_and_delegation_ids_are_deduplicated(self) -> None:
        registry = TwilioCallRegistry()
        backend = BackendProbe("CA-dedupe")
        registry.register("CA-dedupe", backend, lambda: TrustedCallContext(
            session_id="CA-dedupe", caller_utterance="caller words"
        ))
        registry.mark_started("CA-dedupe")
        provider = make_provider(registry)
        sent: list[dict[str, Any]] = []

        class Socket:
            async def send(self, payload: str) -> None:
                sent.append(json.loads(payload))

        provider._calls["CA-dedupe"] = SimpleNamespace(model_ws=Socket())
        item = {
            "id": "item-same", "call_id": "call-same", "name": "capture_problem",
            "arguments": json.dumps({"raw_text": "caller", "session_id": "forged"}),
        }
        await asyncio.gather(*(
            provider._handle_function_call("CA-dedupe", item) for _ in range(2)
        ))
        self.assertEqual(len(backend.calls), 1)
        self.assertEqual(len([event for event in sent if event["type"] == "response.item.create"]), 1)
        self.assertEqual(len([event for event in sent if event["type"] == "response.create"]), 1)
    async def test_duplicate_and_mismatched_call_registration_is_rejected(self) -> None:
        registry = TwilioCallRegistry()
        backend = BackendProbe("CA-one")
        registry.register("CA-one", backend, lambda: None)
        with self.assertRaises(ValueError):
            registry.register("CA-one", backend, lambda: None)
        with self.assertRaises(ValueError):
            registry.register("CA-two", backend, lambda: None)

    async def test_unstarted_signed_context_expires(self) -> None:
        now = [10.0]
        registry = TwilioCallRegistry(
            pending_ttl_seconds=2,
            clock=lambda: now[0],
        )
        registry.register("CA-pending", BackendProbe("CA-pending"), lambda: None)
        self.assertTrue(registry.has_call("CA-pending"))
        now[0] = 12.1
        self.assertFalse(registry.has_call("CA-pending"))

    async def test_provider_rejects_stream_start_without_signed_call_context(self) -> None:
        registry = TwilioCallRegistry()
        provider = make_provider(registry)
        with self.assertRaises(ValueError):
            provider._register_call({"callSid": "CA-unregistered"}, SimpleNamespace())

    async def test_registered_stream_start_uses_the_base_provider_after_context_check(self) -> None:
        registry = TwilioCallRegistry()
        registry.register("CA-one", BackendProbe("CA-one"), lambda: None)
        registry.mark_started("CA-one")
        provider = make_provider(registry)
        with patch("app.twilio_call_context.GPTLiveProvider._register_call", return_value="CA-one"):
            self.assertEqual(
                provider._register_call({"callSid": "CA-one"}, SimpleNamespace()),
                "CA-one",
            )

    async def test_provider_cleanup_retires_only_the_closed_call(self) -> None:
        registry = TwilioCallRegistry()
        registry.register("CA-one", BackendProbe("CA-one"), lambda: None)
        registry.register("CA-two", BackendProbe("CA-two"), lambda: None)
        registry.mark_started("CA-one")
        registry.mark_started("CA-two")
        provider = make_provider(registry)
        base_cleanup = AsyncMock()
        with patch.object(GPTLiveProvider, "_cleanup_call", base_cleanup):
            await provider._cleanup_call("CA-one")
        base_cleanup.assert_awaited_once_with("CA-one")
        self.assertFalse(registry.has_call("CA-one"))
        self.assertTrue(registry.has_call("CA-two"))


if __name__ == "__main__":
    unittest.main()
