"""Deterministic tests for the Stage 2 FastAPI application shell."""

import unittest

from fastapi.testclient import TestClient

from app.main import app


class HealthEndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_health_returns_200_ok(self) -> None:
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_health_is_the_only_exposed_route(self) -> None:
        paths = {
            route.path
            for route in app.routes
            if getattr(route, "methods", None)
        }
        self.assertEqual(paths, {"/health"})


if __name__ == "__main__":
    unittest.main()
