"""Runtime compatibility checks for the installed OpenAI SDK; no network use."""

from __future__ import annotations

import json
import unittest
from unittest.mock import patch

import httpx2
import openai
from openai import AsyncOpenAI

from app.openai_live_provider import _event_mapping


class FakeWebSocket:
    def __init__(self) -> None:
        self.sent: list[str] = []
        self.received = [b'{"type":"session.closed","event_id":"closed_1"}']
        self.closed = False

    async def send(self, data: str) -> None:
        self.sent.append(data)

    async def recv(self, *, decode: bool = False) -> bytes:
        return self.received.pop(0)

    async def close(self, *, code: int = 1000, reason: str = "") -> None:
        self.closed = True


class OpenAISDKRuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.http_requests: list[httpx2.Request] = []

        def handler(request: httpx2.Request) -> httpx2.Response:
            self.http_requests.append(request)
            return httpx2.Response(
                201,
                json={
                    "session": {"id": "sess_sdk_mock"},
                    "transport": {"type": "webrtc", "sdp": "v=0\r\nanswer"},
                },
                request=request,
            )

        http = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
        self.client = AsyncOpenAI(
            api_key="sk-test-only-not-a-secret",
            http_client=http,
            max_retries=0,
        )

    async def asyncTearDown(self) -> None:
        await self.client.close()

    async def test_async_live_create_uses_webrtc_endpoint_and_typed_response(self) -> None:
        result = await self.client.live.create(
            session={"model": "gpt-live-1.2", "delegation": {"type": "responses"}},
            transport={"type": "webrtc", "sdp": "v=0\r\noffer"},
        )

        self.assertEqual(result.session.id, "sess_sdk_mock")
        self.assertEqual(result.transport.sdp, "v=0\r\nanswer")
        self.assertEqual(len(self.http_requests), 1)
        request = self.http_requests[0]
        self.assertEqual((request.method, request.url.path), ("POST", "/v1/live/sessions"))
        self.assertEqual(json.loads(request.content), {
            "session": {"model": "gpt-live-1.2", "delegation": {"type": "responses"}},
            "transport": {"type": "webrtc", "sdp": "v=0\r\noffer"},
        })

    async def test_sideband_manager_yields_expected_stream_and_command_surface(self) -> None:
        websocket = FakeWebSocket()

        async def fake_connect(*_args, **_kwargs):
            return websocket

        with patch("openai.lib._websocket._WebSocketConnect", new=fake_connect):
            manager = self.client.live.sideband.connect(
                session_id="sess_sdk_mock", graceful_close=True
            )
            async with manager as connection:
                self.assertTrue(hasattr(connection, "__aiter__"))
                await connection.response.item.create(
                    event_id="result_event",
                    item={
                        "type": "function_call_output",
                        "call_id": "call_1",
                        "output": "{}",
                    },
                )
                await connection.response.create(event_id="continue_event")
                await connection.session.close(event_id="close_event")
                closed = _event_mapping(await connection.recv())

        self.assertEqual(closed, {"type": "session.closed", "event_id": "closed_1"})
        self.assertEqual(
            [json.loads(message) for message in websocket.sent],
            [
                {
                    "type": "response.item.create",
                    "item": {"type": "function_call_output", "call_id": "call_1", "output": "{}"},
                    "event_id": "result_event",
                },
                {"type": "response.create", "event_id": "continue_event"},
                {"type": "session.close", "event_id": "close_event"},
            ],
        )
        self.assertTrue(websocket.closed)

    def test_installed_sdk_has_expected_major_version(self) -> None:
        self.assertEqual(openai.__version__.split(".")[0], "3")


if __name__ == "__main__":
    unittest.main()
