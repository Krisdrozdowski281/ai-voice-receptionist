"""Mock-only tests for authenticated browser SDP exchange."""

import unittest

from fastapi.testclient import TestClient

from app.browser_sessions import (
    BrowserSessionResponse,
    BrowserSessionService,
    FixedWindowLimiter,
    Principal,
)
from app.main import app


class FakeProvider:
    def __init__(self):
        self.offers = []

    async def exchange_sdp(self, offer):
        self.offers.append(offer)
        return BrowserSessionResponse(
            session={"id": "mock-session"}, transport={"sdp": "mock-answer"}
        )


class BrowserSessionEndpointTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.previous = app.state.browser_session_service
        self.provider = FakeProvider()
        async def authenticate(_request):
            return Principal("user-1", True)
        self.service = BrowserSessionService(
            authenticate, FixedWindowLimiter(limit=2, window_seconds=60), self.provider
        )
        app.state.browser_session_service = self.service

    def tearDown(self):
        app.state.browser_session_service = self.previous

    def test_returns_browser_audio_adapter_shape_without_exposing_provider_errors(self):
        response = self.client.post("/browser/session", json={"sdp": "offer"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "session": {"id": "mock-session"},
            "transport": {"sdp": "mock-answer"},
        })
        self.assertEqual(self.provider.offers, ["offer"])

    def test_authorization_is_required_before_rate_limit_or_provider(self):
        async def denied(_request):
            return Principal("user-2", False)
        app.state.browser_session_service = BrowserSessionService(
            denied, FixedWindowLimiter(limit=2, window_seconds=60), self.provider
        )
        response = self.client.post("/browser/session", json={"sdp": "offer"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.provider.offers, [])

    def test_throttles_per_authenticated_principal(self):
        for _ in range(2):
            self.assertEqual(self.client.post("/browser/session", json={"sdp": "offer"}).status_code, 200)
        response = self.client.post("/browser/session", json={"sdp": "offer"})
        self.assertEqual(response.status_code, 429)
        self.assertEqual(len(self.provider.offers), 2)

    def test_rejects_oversized_multibyte_sdp_before_provider(self):
        response = self.client.post("/browser/session", json={"sdp": "é" * (64 * 1024 + 1)})
        self.assertEqual(response.status_code, 413)
        self.assertEqual(self.provider.offers, [])

    def test_provider_failure_is_sanitized(self):
        class BrokenProvider:
            async def exchange_sdp(self, _offer):
                raise RuntimeError("private provider diagnostic")
        app.state.browser_session_service = BrowserSessionService(
            self.service.authenticate, self.service.limiter, BrokenProvider()
        )
        response = self.client.post("/browser/session", json={"sdp": "offer"})
        self.assertEqual(response.status_code, 502)
        self.assertNotIn("private provider diagnostic", response.text)


if __name__ == "__main__":
    unittest.main()
