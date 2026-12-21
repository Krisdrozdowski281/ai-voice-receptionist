"""Deterministic tests for the GPT-Live sideband event bridge."""

import json
import unittest

from app.live_sideband import GPTLiveSidebandEventBridge, LiveResponsesSidebandPort
from app.schemas import FailureReason, ToolFailure
from app.voice_session import SessionState, VoiceSession


class FakeToolExecutor:
    def __init__(self):
        self.calls = []

    async def invoke(self, tool, arguments):
        self.calls.append((tool, arguments))
        return {"ok": True, "postcode_normalised": "SW1A 1AA"}


class FakeConnection:
    def __init__(self):
        self.results = []
        self.continues = []
        self.closes = []
        self.fail_result = False

    class Items:
        def __init__(self, parent): self.parent = parent
        async def create(self, *, event_id, item):
            if self.parent.fail_result: raise RuntimeError("send failed")
            self.parent.results.append((event_id, item))

    class Responses:
        def __init__(self, parent): self.parent = parent; self.item = FakeConnection.Items(parent)
        async def create(self, *, event_id): self.parent.continues.append(event_id)

    class Session:
        def __init__(self, parent): self.parent = parent
        async def close(self, *, event_id): self.parent.closes.append(event_id)

    def wire(self):
        self.response = self.Responses(self)
        self.session = self.Session(self)
        return self


class LiveSidebandBridgeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tools = FakeToolExecutor()
        self.connection = FakeConnection().wire()
        ids = iter(f"client-{i}" for i in range(20))
        self.port = LiveResponsesSidebandPort(self.connection, lambda: next(ids))
        self.session = VoiceSession(self.tools, self.port)
        self.bridge = GPTLiveSidebandEventBridge(self.session, self.port)

    async def asyncSetUp(self):
        await self.bridge.activate("live_opaque_123")

    def output_item(self, *, event_id="evt-item", response_id="resp-1", call_id="call-1",
                    name="validate_postcode", arguments='{"postcode_raw":"SW1A 1AA"}'):
        return {
            "type": "response.event", "event_id": event_id,
            "delegation_id": "delegation-1",
            "event": {
                "type": "response.output_item.done", "response_id": response_id,
                "item": {"type": "function_call", "call_id": call_id,
                         "name": name, "arguments": arguments},
            },
        }

    async def test_waits_for_completed_response_then_returns_result_and_continues_once(self):
        await self.bridge.receive(self.output_item())
        self.assertEqual(self.tools.calls, [])
        self.assertEqual(self.connection.results, [])
        await self.bridge.receive({
            "type": "response.event", "event_id": "evt-done",
            "event": {"type": "response.completed", "response_id": "resp-1"},
        })
        self.assertEqual(self.tools.calls, [("validate_postcode", {"postcode_raw": "SW1A 1AA"})])
        self.assertEqual(len(self.connection.results), 1)
        _, result_item = self.connection.results[0]
        self.assertEqual(result_item["type"], "function_call_output")
        self.assertEqual(result_item["call_id"], "call-1")
        self.assertEqual(json.loads(result_item["output"]), {
            "ok": True, "postcode_normalised": "SW1A 1AA"
        })
        self.assertEqual(len(self.connection.continues), 1)

    async def test_batches_parallel_calls_before_single_response_create(self):
        await self.bridge.receive(self.output_item(call_id="call-1"))
        await self.bridge.receive(self.output_item(event_id="evt-item-2", call_id="call-2"))
        self.assertEqual(self.tools.calls, [])
        await self.bridge.receive({
            "type": "response.event", "event_id": "evt-done",
            "event": {"type": "response.completed", "response_id": "resp-1"},
        })
        self.assertEqual(len(self.tools.calls), 2)
        self.assertEqual([item[1]["call_id"] for item in self.connection.results], ["call-1", "call-2"])
        self.assertEqual(len(self.connection.continues), 1)

    async def test_duplicate_event_and_call_id_execute_once(self):
        event = self.output_item()
        await self.bridge.receive(event)
        await self.bridge.receive(event)
        await self.bridge.receive(self.output_item(event_id="evt-replay", call_id="call-1"))
        await self.bridge.receive({
            "type": "response.event", "event_id": "evt-done",
            "event": {"type": "response.completed", "response_id": "resp-1"},
        })
        await self.bridge.receive({
            "type": "response.event", "event_id": "evt-done-replay",
            "event": {"type": "response.completed", "response_id": "resp-1"},
        })
        self.assertEqual(len(self.tools.calls), 1)
        self.assertEqual(len(self.connection.results), 1)
        self.assertEqual(len(self.connection.continues), 1)

    async def test_unknown_tool_returns_typed_invalid_input_without_execution(self):
        await self.bridge.receive(self.output_item(name="delete_everything"))
        await self.bridge.receive({
            "type": "response.event", "event_id": "evt-done",
            "event": {"type": "response.completed", "response_id": "resp-1"},
        })
        self.assertEqual(self.tools.calls, [])
        self.assertEqual(json.loads(self.connection.results[0][1]["output"]),
                         ToolFailure(reason=FailureReason.INVALID_INPUT).model_dump(mode="json"))
        self.assertEqual(len(self.connection.continues), 1)

    async def test_cancel_discards_pending_calls_and_suppresses_late_result(self):
        await self.bridge.receive(self.output_item())
        await self.bridge.receive({
            "type": "response.event", "event_id": "evt-cancel",
            "event": {"type": "response.cancelled", "response_id": "resp-1"},
        })
        await self.bridge.receive({
            "type": "response.event", "event_id": "evt-done",
            "event": {"type": "response.completed", "response_id": "resp-1"},
        })
        self.assertEqual(self.session.state, SessionState.ACTIVE)
        self.assertEqual(self.tools.calls, [])
        self.assertEqual(self.connection.results, [])
        self.assertEqual(self.connection.continues, [])

    async def test_standard_response_events_without_response_ids_are_correlated(self) -> None:
        """Real item events have no response_id; completion nests it under response."""
        for envelope in ({"delegation_id": "deleg-1"}, {}):
            with self.subTest(envelope=envelope):
                self.setUp()
                await self.bridge.activate("session-real")
                await self.bridge.receive({
                    "type": "response.event", "event_id": "evt-created", **envelope,
                    "event": {"type": "response.created", "response": {"id": "resp-9"}},
                })
                await self.bridge.receive({
                    "type": "response.event", "event_id": "evt-item", **envelope,
                    "event": {"type": "response.output_item.done", "output_index": 0, "item": {
                        "type": "function_call", "call_id": "call-1", "name": "validate_postcode",
                        "arguments": '{"postcode_raw":"SW1A 1AA"}',
                    }},
                })
                self.assertEqual(self.tools.calls, [])
                await self.bridge.receive({
                    "type": "response.event", "event_id": "evt-done", **envelope,
                    "event": {"type": "response.completed", "response": {"id": "resp-9"}},
                })
                self.assertEqual(self.tools.calls, [("validate_postcode", {"postcode_raw": "SW1A 1AA"})])
                self.assertIs(self.session.state, SessionState.ACTIVE)

    async def test_malformed_completed_call_fails_session_closed(self):
        await self.bridge.receive(self.output_item(arguments="[]"))
        await self.bridge.receive({
            "type": "response.event", "event_id": "evt-done",
            "event": {"type": "response.completed", "response_id": "resp-1"},
        })
        self.assertEqual(self.session.state, SessionState.FAILED)
        self.assertEqual(self.tools.calls, [])

    async def test_tool_result_send_failure_fails_session_without_continue(self):
        self.connection.fail_result = True
        await self.bridge.receive(self.output_item())
        await self.bridge.receive({
            "type": "response.event", "event_id": "evt-done",
            "event": {"type": "response.completed", "response_id": "resp-1"},
        })
        self.assertEqual(self.session.state, SessionState.FAILED)
        self.assertEqual(self.connection.continues, [])

    async def test_session_closed_clears_work_and_transport_failure_fails(self):
        await self.bridge.receive(self.output_item())
        await self.bridge.receive({"type": "session.closed", "event_id": "evt-close"})
        self.assertEqual(self.session.state, SessionState.CLOSED)
        await self.bridge.transport_failed("socket-failed")
        self.assertEqual(self.session.state, SessionState.CLOSED)


if __name__ == "__main__":
    unittest.main()
