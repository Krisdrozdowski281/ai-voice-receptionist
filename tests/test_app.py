"""Deterministic tests for the Stage 2 FastAPI application shell."""

import unittest

from fastapi.testclient import TestClient

from app.main import app, create_application


class HealthEndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_health_returns_200_ok(self) -> None:
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_only_health_and_browser_session_routes_are_exposed(self) -> None:
        paths = {
            route.path
            for route in app.routes
            if getattr(route, "methods", None)
        }
        self.assertEqual(paths, {"/health", "/browser/session"})

    def test_default_application_factory_keeps_voice_unmounted(self) -> None:
        default_app = create_application()
        self.assertFalse(
            any(getattr(route, "name", None) == "tac-voice" for route in default_app.routes)
        )

    def test_browser_session_fails_closed_without_integrations(self) -> None:
        response = self.client.post("/browser/session", json={"sdp": "offer"})
        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
