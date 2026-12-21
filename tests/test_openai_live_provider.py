"""Fake-only coverage for the OpenAI GPT-Live SDK provider boundary."""

from __future__ import annotations

import asyncio
import unittest
from contextlib import AbstractAsyncContextManager
from typing import Any

from app.live_sideband import LiveResponsesSidebandPort
from app.openai_live_provider import OpenAILiveSessionProvider
from app.voice_session import SessionState, VoiceSession


SESSION_CONFIG = {
    "model": "gpt-live-1.2",
    "delegation": {"type": "responses"},
    "instructions": "server-owned test prompt",
}


class FakeTools:
    async def invoke(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        return {"ok": True}


class FakeConnection:
    def __init__(self, events: list[dict[str, Any]] | None = None) -> None:
        self.events = events or []
        self.entered = asyncio.Event()
        self.exited = asyncio.Event()
        self.items: list[dict[str, Any]] = []
        self.responses = 0
        self.closes = 0
        self.response = self
        self.item = self
        self.session = self

    def __aiter__(self):
        async def iterate():
            for event in self.events:
                yield event
        return iterate()

    async def create(self, *, event_id: str, item: dict[str, str] | None = None) -> None:
        if item is not None:
            self.items.append(item)
        else:
            self.responses += 1

    async def close(self, *, event_id: str) -> None:
        self.closes += 1


class FakeManager(AbstractAsyncContextManager[FakeConnection]):
    def __init__(self, connection: FakeConnection, *, attach_error: Exception | None = None):
        self.connection = connection
        self.attach_error = attach_error

    async def __aenter__(self) -> FakeConnection:
        if self.attach_error:
            raise self.attach_error
        self.connection.entered.set()
        return self.connection

    async def __aexit__(self, exc_type, exc, tb) -> bool:
        self.connection.exited.set()
        return False


class FakeCreate:
    def __init__(self, result: Any = None, error: Exception | None = None):
        self.result = result or {
            "session": {"id": "sess_fake"},
            "transport": {"sdp": "v=0\r\nanswer"},
        }
        self.error = error
        self.calls: list[dict[str, Any]] = []

    async def __call__(self, *, session: dict[str, Any], transport: dict[str, str]) -> Any:
        self.calls.append({"session": session, "transport": transport})
        if self.error:
            raise self.error
        return self.result


class FakeSideband:
    def __init__(self, manager: FakeManager):
        self.manager = manager
        self.calls: list[dict[str, Any]] = []

    def connect(self, *, session_id: str, graceful_close: bool) -> FakeManager:
        self.calls.append({"session_id": session_id, "graceful_close": graceful_close})
        return self.manager


class FakeLive:
    def __init__(self, create: FakeCreate, sideband: FakeSideband):
        self.create = create
        self.sideband = sideband


class FakeClient:
    def __init__(self, create: FakeCreate, sideband: FakeSideband):
        self.live = FakeLive(create, sideband)


def make_provider(*, events: list[dict[str, Any]] | None = None,
                  create_error: Exception | None = None,
                  attach_error: Exception | None = None):
    connection = FakeConnection(events)
    manager = FakeManager(connection, attach_error=attach_error)
    create = FakeCreate(error=create_error)
    sideband = FakeSideband(manager)
    client = FakeClient(create, sideband)
    provider = OpenAILiveSessionProvider(
        client, SESSION_CONFIG,
        lambda _session_id, port: VoiceSession(FakeTools(), port),
    )
    return provider, create, sideband, connection


class OpenAILiveProviderTests(unittest.IsolatedAsyncioTestCase):
    def test_requires_server_responses_delegation_and_rejects_credentials(self) -> None:
        client = FakeClient(FakeCreate(), FakeSideband(FakeManager(FakeConnection())))
        with self.assertRaises(ValueError):
            OpenAILiveSessionProvider(client, {**SESSION_CONFIG, "model": "other"}, lambda *_: None)
        with self.assertRaises(ValueError):
            OpenAILiveSessionProvider(client, {**SESSION_CONFIG, "delegation": {"type": "tools"}}, lambda *_: None)
        with self.assertRaises(ValueError):
            OpenAILiveSessionProvider(client, {**SESSION_CONFIG, "api_key": "never"}, lambda *_: None)

    async def test_creates_from_offer_attaches_sideband_before_return(self) -> None:
        provider, create, sideband, connection = make_provider()
        config = dict(SESSION_CONFIG)
        provider.session_config = config
        response = await provider.exchange_sdp("v=0\r\noffer")
        self.assertEqual(create.calls[0]["transport"], {"type": "webrtc", "sdp": "v=0\r\noffer"})
        self.assertIsNot(create.calls[0]["session"], config)
        self.assertEqual(sideband.calls, [{"session_id": "sess_fake", "graceful_close": True}])
        self.assertTrue(connection.entered.is_set())
        self.assertEqual(response.model_dump(), {
            "session": {"id": "sess_fake"}, "transport": {"sdp": "v=0\r\nanswer"}
        })
        await provider.close("sess_fake")
        await asyncio.wait_for(connection.exited.wait(), 1)

    async def test_create_failure_does_not_retry_or_attach(self) -> None:
        provider, create, sideband, _ = make_provider(create_error=TimeoutError("uncertain"))
        with self.assertRaises(TimeoutError):
            await provider.exchange_sdp("v=0\r\noffer")
        self.assertEqual(len(create.calls), 1)
        self.assertEqual(sideband.calls, [])

    async def test_attach_failure_does_not_return_sdp(self) -> None:
        provider, create, sideband, _ = make_provider(attach_error=ConnectionError("offline"))
        with self.assertRaises(ConnectionError):
            await provider.exchange_sdp("v=0\r\noffer")
        self.assertEqual(len(create.calls), 1)
        self.assertEqual(len(sideband.calls), 1)

    async def test_closed_event_finalizes_and_detaches_manager(self) -> None:
        provider, _, _, connection = make_provider(events=[{
            "type": "session.closed", "event_id": "closed_event"
        }])
        await provider.exchange_sdp("offer")
        await asyncio.wait_for(connection.exited.wait(), 1)
        await asyncio.sleep(0)
        self.assertFalse(await provider.close("sess_fake"))

    async def test_stream_end_without_closed_event_is_failed(self) -> None:
        provider, _, _, connection = make_provider()
        session_box: list[VoiceSession] = []

        def factory(_session_id: str, port: LiveResponsesSidebandPort) -> VoiceSession:
            session = VoiceSession(FakeTools(), port)
            session_box.append(session)
            return session

        provider.voice_session_factory = factory
        await provider.exchange_sdp("offer")
        await asyncio.wait_for(connection.exited.wait(), 1)
        await asyncio.sleep(0)
        self.assertEqual(session_box[0].state, SessionState.FAILED)


if __name__ == "__main__":
    unittest.main()
