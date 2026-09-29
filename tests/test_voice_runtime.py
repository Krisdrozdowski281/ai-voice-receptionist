"""Local voice adapter simulations; no microphone, API key, or phone call."""

import asyncio
import unittest

from app.voice_runtime import DisclosureStatus, Speaker, TranscriptDelta, VoiceRuntime
from app.voice_session import SessionState


class FakeClock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class FakeBackend:
    def __init__(self) -> None:
        self.calls = []
        self.gate = None

    async def invoke(self, tool, arguments):
        self.calls.append((tool, arguments))
        if self.gate is not None:
            await self.gate.wait()
        return {"ok": True, "postcode_normalised": "SW1A 1AA"}


class FakeTransport:
    def __init__(self) -> None:
        self.disclosures = []
        self.tool_results = []
        self.close_requests = 0
        self.fail_disclosure = False

    async def request_disclosure(self, text):
        if self.fail_disclosure:
            raise RuntimeError("private transport error")
        self.disclosures.append(text)

    async def send_tool_result(self, delegation_id, result):
        self.tool_results.append((delegation_id, result))

    async def request_close(self):
        self.close_requests += 1


class VoiceRuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.clock = FakeClock()
        self.backend = FakeBackend()
        self.transport = FakeTransport()
        self.runtime = VoiceRuntime(
            self.backend, self.transport, business_name="Northside Plumbing",
            clock=self.clock, timeout_seconds=0.1,
        )

    async def test_disclosure_requested_once_and_only_playback_confirms(self):
        await self.runtime.started("started-1")
        await self.runtime.started("started-1")
        self.assertEqual(len(self.transport.disclosures), 1)
        self.assertEqual(self.runtime.disclosure_status, DisclosureStatus.REQUESTED)
        self.assertFalse(self.runtime.confirm_disclosure_playback("This is an automated assistant"))
        self.clock.advance(4.9)
        self.assertTrue(self.runtime.confirm_disclosure_playback(self.runtime.disclosure_text))
        self.assertEqual(self.runtime.disclosure_status, DisclosureStatus.DELIVERED)

    async def test_concurrent_start_notifications_request_disclosure_once(self):
        await asyncio.gather(
            self.runtime.started("started-1"),
            self.runtime.started("started-2"),
        )
        self.assertEqual(len(self.transport.disclosures), 1)

    async def test_late_or_missing_playback_is_not_success(self):
        await self.runtime.started("started-1")
        self.clock.advance(5.01)
        self.assertEqual(self.runtime.disclosure_status, DisclosureStatus.MISSED)
        self.assertFalse(self.runtime.confirm_disclosure_playback(self.runtime.disclosure_text))

    async def test_disclosure_at_five_second_boundary_counts(self):
        await self.runtime.started("started-1")
        self.clock.advance(5.0)
        self.assertTrue(self.runtime.confirm_disclosure_playback(self.runtime.disclosure_text))

    async def test_start_after_deadline_cannot_claim_timely_disclosure(self):
        self.clock.advance(6.0)
        await self.runtime.started("started-1")
        self.assertEqual(len(self.transport.disclosures), 1)
        self.assertEqual(self.runtime.disclosure_status, DisclosureStatus.MISSED)
        self.assertFalse(self.runtime.confirm_disclosure_playback(self.runtime.disclosure_text))

    async def test_disclosure_request_failure_fails_closed(self):
        self.transport.fail_disclosure = True
        await self.runtime.started("started-1")
        self.assertEqual(self.runtime.session.state, SessionState.FAILED)
        self.assertEqual(self.runtime.disclosure_status, DisclosureStatus.MISSED)
        await self.runtime.tool_call("tool-1", "delegate-1", "validate_postcode", {})
        self.assertEqual(self.backend.calls, [])

    async def test_transcript_fragments_are_verbatim_display_only_and_deduplicated(self):
        await self.runtime.started("started-1")
        first = TranscriptDelta("in-1", Speaker.CALLER, "My tap", 0, 120)
        self.runtime.add_transcript(first)
        self.runtime.add_transcript(first)  # Same event seen on two connections.
        self.runtime.add_transcript(TranscriptDelta("out-1", Speaker.ASSISTANT, "I can help", 100, 220))
        self.runtime.add_transcript(TranscriptDelta("in-2", Speaker.CALLER, "'s dripping", 121, 280))
        self.assertEqual(self.runtime.transcript_text(Speaker.CALLER), "My tap's dripping")
        self.assertEqual(self.runtime.transcript_text(Speaker.ASSISTANT), "I can help")
        self.assertEqual(len(self.runtime.transcript_deltas), 3)
        self.assertEqual(self.backend.calls, [])
        self.assertEqual(self.runtime.disclosure_status, DisclosureStatus.REQUESTED)

    async def test_transcripts_do_not_flow_after_disconnect_or_before_start(self):
        delta = TranscriptDelta("in-1", Speaker.CALLER, "private", 0, 10)
        self.runtime.add_transcript(delta)
        await self.runtime.started("started-1")
        await self.runtime.closed("closed-1")
        self.runtime.add_transcript(delta)
        self.assertEqual(self.runtime.transcript_deltas, ())
        self.assertEqual(self.runtime.disclosure_status, DisclosureStatus.MISSED)

    async def test_bad_transcript_timing_or_id_is_rejected(self):
        await self.runtime.started("started-1")
        for delta in (
            TranscriptDelta(" ", Speaker.CALLER, "x", 0, 1),
            TranscriptDelta("in-1", Speaker.CALLER, "x", -1, 1),
            TranscriptDelta("in-2", Speaker.CALLER, "x", 2, 1),
            TranscriptDelta("in-3", "unknown", "x", 0, 1),
            TranscriptDelta("in-4", Speaker.CALLER, 7, 0, 1),
        ):
            with self.assertRaises(ValueError):
                self.runtime.add_transcript(delta)

    async def test_tool_delegation_and_duplicate_delivery_use_backend_once(self):
        await self.runtime.started("started-1")
        await self.runtime.tool_call("tool-1", "delegate-1", "validate_postcode", {"postcode_raw": "sw1a1aa"})
        await self.runtime.tool_call("tool-2", "delegate-1", "validate_postcode", {"postcode_raw": "sw1a1aa"})
        self.assertEqual(len(self.backend.calls), 1)
        self.assertEqual(self.transport.tool_results, [
            ("delegate-1", {"ok": True, "postcode_normalised": "SW1A 1AA"})
        ])

    async def test_interruption_drops_stale_voice_result_not_backend_work(self):
        await self.runtime.started("started-1")
        self.backend.gate = asyncio.Event()
        pending = asyncio.create_task(self.runtime.tool_call("tool-1", "delegate-1", "create_lead", {}))
        await asyncio.sleep(0)
        await self.runtime.interrupted("interrupt-1")
        self.backend.gate.set()
        await pending
        self.assertEqual(len(self.backend.calls), 1)
        self.assertEqual(self.transport.tool_results, [])
        self.assertEqual(self.runtime.disclosure_status, DisclosureStatus.REQUESTED)

    async def test_disconnect_and_close_do_not_claim_completion(self):
        await self.runtime.started("started-1")
        await self.runtime.close()
        self.assertEqual(self.runtime.session.state, SessionState.CLOSING)
        self.assertEqual(self.transport.close_requests, 1)
        await self.runtime.closed("closed-1")
        self.assertEqual(self.runtime.session.state, SessionState.CLOSED)
        self.assertEqual(self.runtime.disclosure_status, DisclosureStatus.MISSED)

    async def test_transport_failure_without_close_event_is_failure(self):
        await self.runtime.started("started-1")
        await self.runtime.failed("failed-1")
        self.assertEqual(self.runtime.session.state, SessionState.FAILED)
        self.assertEqual(self.runtime.disclosure_status, DisclosureStatus.MISSED)

    async def test_invalid_business_name_cannot_enter_disclosure(self):
        with self.assertRaises(ValueError):
            VoiceRuntime(self.backend, self.transport, business_name="a\nb", clock=self.clock)


if __name__ == "__main__":
    unittest.main()
