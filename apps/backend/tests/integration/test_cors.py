"""Integration test for CORS middleware (B6, F0.5, AD-B6-6).

Verifies that a preflight OPTIONS /query request from the frontend origin
returns the correct CORS headers (access-control-allow-origin set to the
configured frontend_origin).

This is an ADDITIVE test — it does NOT modify the existing 667-test gate.
Uses TestClient over the REAL production app (api/main.py); the existing
conftest fixtures handle ANTHROPIC_API_KEY and the settings cache.

Design ref: design §7 (CORS in the backend), tasks.md 0.5.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient

from mobeats_kb.api.error_handlers import register_exception_handlers
from mobeats_kb.api.main import app
from mobeats_kb.api.settings import get_settings
from mobeats_kb.infrastructure.adapters.embedding.exceptions import (
    EmbeddingConnectionError,
    EmbeddingTimeoutError,
)
from mobeats_kb.ports.llm_port import LLMResponseError, LLMUnavailableError

pytestmark = __import__("pytest").mark.integration

_ORIGIN = "http://localhost:3000"


def _app_raising(exc: Exception) -> FastAPI:
    """A minimal app mirroring main.py's middleware order: CORS then handlers."""
    test_app = FastAPI()
    test_app.add_middleware(
        CORSMiddleware,
        allow_origins=[_ORIGIN],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_exception_handlers(test_app)

    @test_app.get("/boom")
    async def _boom() -> dict[str, str]:
        raise exc

    return test_app


class TestAiServiceErrorsCarryCors:
    """LLM/embedding failures must return 503 WITH CORS headers (not an opaque 500).

    Regression guard: handlers for ``Exception`` run in Starlette's ServerErrorMiddleware
    (ABOVE CORS) → the 500 has no CORS header → the browser reports an opaque "CORS error".
    Dedicated handlers for ``LLMError`` / ``EmbeddingAdapterError`` run in the
    ExceptionMiddleware (BELOW CORS) → the 503 carries CORS → the frontend shows the message.
    """

    @pytest.mark.parametrize(
        "exc",
        [
            EmbeddingTimeoutError("Ollama did not respond within 30.0s"),
            EmbeddingConnectionError("connection refused"),
            LLMUnavailableError("rate limited"),
            LLMResponseError("malformed tool response"),
        ],
    )
    def test_ai_failure_returns_503_with_cors_header(self, exc: Exception) -> None:
        client = TestClient(_app_raising(exc), raise_server_exceptions=False)
        response = client.get("/boom", headers={"Origin": _ORIGIN})

        assert response.status_code == 503, (
            f"Expected 503 for {type(exc).__name__}, got {response.status_code}"
        )
        assert response.headers.get("access-control-allow-origin") == _ORIGIN, (
            f"503 for {type(exc).__name__} MUST carry the CORS allow-origin header "
            "(else the browser sees an opaque 'CORS error')"
        )
        # Body is RFC 7807 with a client-safe, actionable message (no internal leak).
        assert response.headers.get("content-type", "").startswith("application/problem+json")
        assert "disponible" in (response.json().get("detail") or "")

    def test_generic_exception_is_still_500(self) -> None:
        """A non-AI unhandled exception still maps to the generic 500 catch-all."""
        client = TestClient(_app_raising(ValueError("boom")), raise_server_exceptions=False)
        response = client.get("/boom", headers={"Origin": _ORIGIN})
        assert response.status_code == 500


class TestCorsMiddleware:
    """CORS preflight tests (AD-B6-6)."""

    def test_preflight_options_query_returns_cors_headers(self) -> None:
        """OPTIONS /query with Origin + Access-Control-Request-Method returns 200.

        CORS preflight must include:
         - access-control-allow-origin = configured frontend_origin
         - access-control-allow-credentials = true
         - access-control-allow-methods containing the requested method
        """
        settings = get_settings()
        frontend_origin = settings.frontend_origin

        client = TestClient(app, raise_server_exceptions=False)
        response = client.options(
            "/query",
            headers={
                "Origin": frontend_origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Authorization, Content-Type",
            },
        )

        assert response.status_code == 200, f"Expected 200 on preflight, got {response.status_code}"
        assert response.headers.get("access-control-allow-origin") == frontend_origin, (
            f"Expected access-control-allow-origin={frontend_origin!r}, "
            f"got {response.headers.get('access-control-allow-origin')!r}"
        )
        assert response.headers.get("access-control-allow-credentials") == "true", (
            "Expected access-control-allow-credentials=true"
        )

    def test_preflight_options_query_allows_authorization_header(self) -> None:
        """Preflight must allow Authorization header (required for Bearer tokens)."""
        settings = get_settings()
        client = TestClient(app, raise_server_exceptions=False)

        response = client.options(
            "/query",
            headers={
                "Origin": settings.frontend_origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "Authorization",
            },
        )

        assert response.status_code == 200
        allowed_headers = response.headers.get("access-control-allow-headers", "").lower()
        # CORSMiddleware with allow_headers=["*"] returns "*" or lists headers explicitly
        assert "*" in allowed_headers or "authorization" in allowed_headers, (
            f"Authorization header not allowed in CORS preflight. "
            f"access-control-allow-headers: {allowed_headers!r}"
        )

    def test_simple_get_from_frontend_origin_includes_allow_origin(self) -> None:
        """Simple (non-preflight) requests from the frontend origin include CORS headers."""
        settings = get_settings()
        client = TestClient(app, raise_server_exceptions=False)

        response = client.get(
            "/health",
            headers={"Origin": settings.frontend_origin},
        )

        assert response.status_code == 200
        assert response.headers.get("access-control-allow-origin") == settings.frontend_origin, (
            "Simple requests from frontend origin must include access-control-allow-origin"
        )

    def test_request_from_unknown_origin_does_not_include_allow_origin(self) -> None:
        """Requests from an unknown origin should NOT receive allow-origin header."""
        client = TestClient(app, raise_server_exceptions=False)

        response = client.get(
            "/health",
            headers={"Origin": "http://evil.example.com"},
        )

        # No CORS allow-origin header for unknown origins
        assert response.headers.get("access-control-allow-origin") is None, (
            "Unknown origins must NOT receive access-control-allow-origin"
        )

    def test_frontend_origin_default_is_localhost_3000(self) -> None:
        """The default frontend_origin must be http://localhost:3000 (design §7)."""
        import os

        from mobeats_kb.api.settings import get_settings

        # Create a fresh Settings WITHOUT overriding FRONTEND_ORIGIN
        # Save and temporarily unset any custom value
        original = os.environ.pop("FRONTEND_ORIGIN", None)
        get_settings.cache_clear()
        try:
            s = get_settings()
            assert s.frontend_origin == "http://localhost:3000", (
                f"Default frontend_origin must be 'http://localhost:3000', got {s.frontend_origin!r}"
            )
        finally:
            if original is not None:
                os.environ["FRONTEND_ORIGIN"] = original
            get_settings.cache_clear()
