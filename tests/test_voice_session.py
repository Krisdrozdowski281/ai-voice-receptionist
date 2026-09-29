"""Deterministic Stage 3 coordinator tests; no provider or audio I/O."""

import asyncio
import unittest

from app.voice_session import EventKind, SessionState, VoiceEvent, VoiceSession


class FakeTools:
    def __init__(self) -> None:
        self.calls = []
        self.gate = None
        self.error = None

    async def invoke(self, tool, arguments):
        self.calls.append((tool, arguments))
        if self.gate is not None:
            await self.gate.wait()
        if self.error is not None:
            raise self.error
        return {"ok": True, "postcode_normalised": "SW1A 1AA"}


class FakePort:
    def __init__(self) -> None:
        self.results = []
        self.close_requests = 0
        self.error = None

    async def send_tool_result(self, delegation_id, result):
        if self.error:
            raise self.error
        self.results.append((delegation_id, result))

    async def request_close(self):
        if self.error:
            raise self.error
        self.close_requests += 1


def event(kind, event_id, delegation_id=None, tool=None, arguments=None):
    return VoiceEvent(kind, event_id, delegation_id, tool, arguments or {})


class VoiceSessionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tools = FakeTools()
        self.port = FakePort()
        self.session = VoiceSession(self.tools, self.port, timeout_seconds=0.02)

    async def start(self):
        await self.session.handle(event(EventKind.STARTED, "start-1"))

    async def test_start_then_backend_delegation(self):
        await self.start()
        await self.session.handle(event(EventKind.TOOL_CALL, "call-1", "delegation-1", "validate_postcode", {"postcode_raw": "sw1a1aa"}))
        self.assertEqual(self.session.state, SessionState.ACTIVE)
        self.assertEqual(self.tools.calls, [("validate_postcode", {"postcode_raw": "sw1a1aa"})])
        self.assertEqual(self.port.results, [("delegation-1", {"ok": True, "postcode_normalised": "SW1A 1AA"})])

    async def test_no_work_before_start_or_after_close(self):
        call = event(EventKind.TOOL_CALL, "call-1", "delegation-1", "validate_postcode", {})
        await self.session.handle(call)
        await self.start()
        await self.session.handle(event(EventKind.CLOSED, "closed-1"))
        await self.session.handle(event(EventKind.TOOL_CALL, "call-2", "delegation-2", "validate_postcode", {}))
        self.assertEqual(self.session.state, SessionState.CLOSED)
        self.assertEqual(self.tools.calls, [])

    async def test_duplicate_event_and_delegation_execute_once(self):
        await self.start()
        call = event(EventKind.TOOL_CALL, "call-1", "delegation-1", "validate_postcode", {})
        await self.session.handle(call)
        await self.session.handle(call)
        await self.session.handle(event(EventKind.TOOL_CALL, "call-2", "delegation-1", "validate_postcode", {}))
        self.assertEqual(len(self.tools.calls), 1)
        self.assertEqual(len(self.port.results), 1)

    async def test_concurrent_duplicate_is_reserved_before_backend_completes(self):
        await self.start()
        self.tools.gate = asyncio.Event()
        first = asyncio.create_task(self.session.handle(event(EventKind.TOOL_CALL, "call-1", "delegation-1", "create_lead", {})))
        await asyncio.sleep(0)
        await self.session.handle(event(EventKind.TOOL_CALL, "call-2", "delegation-1", "create_lead", {}))
        self.tools.gate.set()
        await first
        self.assertEqual(len(self.tools.calls), 1)
        self.assertEqual(len(self.port.results), 1)

    async def test_interruption_suppresses_stale_result_but_not_backend_action(self):
        await self.start()
        self.tools.gate = asyncio.Event()
        pending = asyncio.create_task(self.session.handle(event(EventKind.TOOL_CALL, "call-1", "delegation-1", "create_lead", {})))
        await asyncio.sleep(0)
        await self.session.handle(event(EventKind.INTERRUPTED, "interrupt-1"))
        self.tools.gate.set()
        await pending
        self.assertEqual(len(self.tools.calls), 1)
        self.assertEqual(self.port.results, [])
        self.assertEqual(self.session.state, SessionState.ACTIVE)

    async def test_timeout_is_unknown_and_never_retries(self):
        await self.start()
        self.tools.gate = asyncio.Event()
        await self.session.handle(event(EventKind.TOOL_CALL, "call-1", "delegation-1", "create_lead", {}))
        self.assertEqual(self.port.results, [("delegation-1", {"ok": False, "reason": "timeout"})])
        self.tools.gate.set()
        await asyncio.sleep(0)
        await self.session.handle(event(EventKind.TOOL_CALL, "call-2", "delegation-1", "create_lead", {}))
        self.assertEqual(len(self.tools.calls), 1)

    async def test_unknown_tool_and_executor_failure_are_sanitised(self):
        await self.start()
        await self.session.handle(event(EventKind.TOOL_CALL, "call-1", "delegation-1", "invented_tool", {}))
        self.tools.error = RuntimeError("private provider detail")
        await self.session.handle(event(EventKind.TOOL_CALL, "call-2", "delegation-2", "validate_postcode", {}))
        self.assertEqual(self.port.results, [
            ("delegation-1", {"ok": False, "reason": "invalid_input"}),
            ("delegation-2", {"ok": False, "reason": "unavailable"}),
        ])

    async def test_close_waits_for_closed_event_and_blocks_late_result(self):
        await self.start()
        self.tools.gate = asyncio.Event()
        pending = asyncio.create_task(self.session.handle(event(EventKind.TOOL_CALL, "call-1", "delegation-1", "create_lead", {})))
        await asyncio.sleep(0)
        await self.session.close()
        self.assertEqual(self.session.state, SessionState.CLOSING)
        self.assertEqual(self.port.close_requests, 1)
        self.tools.gate.set()
        await pending
        await self.session.handle(event(EventKind.CLOSED, "closed-1"))
        self.assertEqual(self.session.state, SessionState.CLOSED)
        self.assertEqual(self.port.results, [])

    async def test_failed_transport_blocks_actions(self):
        await self.start()
        await self.session.handle(event(EventKind.FAILED, "failed-1"))
        await self.session.handle(event(EventKind.TOOL_CALL, "call-1", "delegation-1", "create_lead", {}))
        self.assertEqual(self.session.state, SessionState.FAILED)
        self.assertEqual(self.tools.calls, [])

    async def test_result_send_failure_fails_closed(self):
        await self.start()
        self.port.error = RuntimeError("transport lost")
        await self.session.handle(event(EventKind.TOOL_CALL, "call-1", "delegation-1", "validate_postcode", {}))
        self.assertEqual(self.session.state, SessionState.FAILED)
        self.assertEqual(len(self.tools.calls), 1)

    async def test_close_send_failure_fails_closed(self):
        await self.start()
        self.port.error = RuntimeError("transport lost")
        await self.session.close()
        self.assertEqual(self.session.state, SessionState.FAILED)

    async def test_blank_ids_rejected(self):
        with self.assertRaises(ValueError):
            await self.session.handle(event(EventKind.STARTED, " "))
        await self.start()
        with self.assertRaises(ValueError):
            await self.session.handle(event(EventKind.TOOL_CALL, "call-1", " ", "validate_postcode", {}))


if __name__ == "__main__":
    unittest.main()
