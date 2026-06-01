"""Smoke test: GET /health returns 200 {"status": "ok"}.

Test-first implementation as required by design §2 (TDD note).
"""

from fastapi.testclient import TestClient

from mobeats_kb.api.main import app


def test_health_returns_200_with_ok_status() -> None:
    """GET /health must return HTTP 200 and body {"status": "ok"}."""
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
