"""Mock-only TAC to VoiceSession lifecycle coverage."""

from __future__ import annotations

import asyncio
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.twilio_call_context import TwilioCallRegistry
from app.voice_session import EventKind, SessionState, VoiceEvent, VoiceSession
from app.twilio_voice_session import TACSessionPort
from app.twilio_backend_tools import TrustedCallContext
from app.twilio_voice_session import CallerTranscriptJournal
from tests.test_twilio_call_context import BackendProbe, make_provider


class TwilioCallEventTests(unittest.IsolatedAsyncioTestCase):
    async def test_provider_journal_keeps_only_deduplicated_caller_deltas(self) -> None:
        registry = TwilioCallRegistry()
        for call_sid in ("CA-transcript", "CA-bad-transcript"):
            registry.register(call_sid, BackendProbe(call_sid), lambda: None)
            registry.mark_started(call_sid)
        provider = make_provider(registry)
        session = SimpleNamespace(metadata={})
        caller_event = {
            "type": "session.input_transcript.delta",
            "event_id": "input-1",
            "delta": "Caller said gas ",
            "start_ms": 100,
            "end_ms": 250,
        }
        await provider._dispatch_model_event("CA-transcript", session, caller_event)
        await provider._dispatch_model_event("CA-transcript", session, caller_event | {"delta": "duplicate"})
        await provider._dispatch_model_event("CA-transcript", session, {
            "type": "session.output_transcript.delta", "event_id": "assistant-1",
            "delta": "Assistant text", "start_ms": 250, "end_ms": 400,
        })
        snapshot = registry.caller_transcript_snapshot("CA-transcript")
        assert snapshot is not None
        self.assertTrue(snapshot.valid)
        self.assertEqual(snapshot.text, "Caller said gas ")
        self.assertEqual([fragment.event_id for fragment in snapshot.fragments], ["input-1"])
        self.assertEqual((snapshot.fragments[0].start_ms, snapshot.fragments[0].end_ms), (100, 250))
        self.assertFalse(snapshot.utterance_complete)

        await provider._dispatch_model_event("CA-bad-transcript", session, {
            "type": "session.input_transcript.delta", "delta": "missing source id",
            "start_ms": 1, "end_ms": 2,
        })
        malformed = registry.caller_transcript_snapshot("CA-bad-transcript")
        assert malformed is not None
        self.assertFalse(malformed.valid)
        self.assertEqual(malformed.invalid_reason, "malformed_input_transcript_event")

    def test_transcript_journal_bounds_memory_and_stays_invalid_after_overflow(self) -> None:
        journal = CallerTranscriptJournal(max_utf8_bytes=3)
        event = {
            "type": "session.input_transcript.delta", "event_id": "event-1",
            "delta": "four", "start_ms": 0, "end_ms": 1,
        }
        self.assertFalse(journal.append_event(event))
        self.assertFalse(journal.snapshot().valid)
        self.assertFalse(journal.append_event(event | {"event_id": "event-2", "delta": "x"}))
        self.assertEqual(journal.snapshot().fragments, ())

    async def test_session_closed_event_closes_only_matching_voice_session(self) -> None:
        registry = TwilioCallRegistry()
        for call_sid in ("CA-closed", "CA-active"):
            registry.register(call_sid, BackendProbe(call_sid), lambda: None)
            registry.mark_started(call_sid)
        provider = make_provider(registry)
        closed = VoiceSession(ExecutorStub(), PortStub())
        active = VoiceSession(ExecutorStub(), PortStub())
        await closed.handle(VoiceEvent(EventKind.STARTED, "start-closed"))
        await active.handle(VoiceEvent(EventKind.STARTED, "start-active"))
        registry.set_voice_session("CA-closed", closed)
        registry.set_voice_session("CA-active", active)
        await provider._dispatch_model_event(
            "CA-closed", SimpleNamespace(metadata={}),
            {"type": "session.closed", "event_id": "event-closed"},
        )
        self.assertEqual(closed.state, SessionState.CLOSED)
        self.assertEqual(active.state, SessionState.ACTIVE)

    async def test_close_during_backend_work_suppresses_late_result(self) -> None:
        registry = TwilioCallRegistry()
        backend = BackendProbe("CA-late")
        registry.register("CA-late", backend, lambda: None)
        registry.mark_started("CA-late")
        provider = make_provider(registry)
        sent: list[dict] = []
        class Socket:
            async def send(self, payload: str) -> None:
                sent.append(json.loads(payload))
        provider._calls["CA-late"] = SimpleNamespace(model_ws=Socket())
        entered = asyncio.Event()
        release = asyncio.Event()
        original_invoke = registry.invoke

        async def delayed(*args):
            entered.set()
            await release.wait()
            return await original_invoke(*args)

        item = {"id": "item-late", "call_id": "call-late", "name": "capture_problem", "arguments": "{}"}
        with patch.object(registry, "invoke", delayed):
            task = asyncio.create_task(provider._handle_function_call("CA-late", item))
            await entered.wait()
            voice_session = registry.get_voice_session("CA-late")
            assert voice_session is not None
            await voice_session.handle(VoiceEvent(EventKind.CLOSED, "closed-late"))
            release.set()
            await task
        self.assertEqual(voice_session.state, SessionState.CLOSED)
        self.assertEqual(sent, [])

    async def test_transcript_delta_and_generic_error_are_not_interruption(self) -> None:
        registry = TwilioCallRegistry()
        backend = BackendProbe("CA-interrupt")
        registry.register("CA-interrupt", backend, lambda: TrustedCallContext(
            session_id="CA-interrupt", caller_utterance="caller words"
        ))
        registry.mark_started("CA-interrupt")
        provider = make_provider(registry)
        sent: list[dict] = []
        class Socket:
            async def send(self, payload: str) -> None:
                sent.append(json.loads(payload))
        provider._calls["CA-interrupt"] = SimpleNamespace(model_ws=Socket())
        entered = asyncio.Event()
        release = asyncio.Event()
        original_invoke = registry.invoke
        async def delayed(*args):
            entered.set()
            await release.wait()
            return await original_invoke(*args)
        item = {"id": "item-interrupt", "call_id": "call-interrupt", "name": "capture_problem", "arguments": "{}"}
        with patch.object(registry, "invoke", delayed):
            task = asyncio.create_task(provider._handle_function_call("CA-interrupt", item))
            await entered.wait()
            await provider._dispatch_model_event(
                "CA-interrupt", SimpleNamespace(metadata={}),
                {
                    "type": "session.input_transcript.delta",
                    "event_id": "input-delta",
                    "delta": "wait, that's wrong",
                    "start_ms": 0,
                    "end_ms": 100,
                },
            )
            await provider._dispatch_model_event(
                "CA-interrupt", SimpleNamespace(metadata={}),
                {"type": "error", "error": {"type": "test_error"}},
            )
            voice_session = registry.get_voice_session("CA-interrupt")
            assert voice_session is not None
            self.assertEqual(voice_session.state, SessionState.ACTIVE)
            release.set()
            await task
        self.assertEqual([event["type"] for event in sent], ["response.item.create", "response.create"])
        self.assertEqual(len(backend.calls), 1)

    async def test_port_send_failure_is_sanitized_and_fails_session(self) -> None:
        class Executor:
            async def invoke(self, tool: str, arguments: dict) -> dict:
                return {"ok": True}
        async def broken_send(event: dict) -> None:
            raise OSError("secret socket detail")
        session = VoiceSession(Executor(), TACSessionPort(broken_send))
        await session.handle(VoiceEvent(EventKind.STARTED, "start"))
        await session.handle(VoiceEvent(EventKind.TOOL_CALL, "item", "call", "validate_postcode", {"postcode_raw": "SW1A 1AA"}))
        self.assertEqual(session.state, SessionState.FAILED)
        self.assertNotIn("secret socket detail", repr(session.state))


class ExecutorStub:
    async def invoke(self, tool: str, arguments: dict) -> dict:
        return {"ok": True}


class PortStub:
    async def send_tool_result(self, delegation_id: str, result: dict) -> None:
        pass
    async def request_close(self) -> None:
        pass
