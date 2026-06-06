"""Integration tests for the OpenAPI contract (B3.1 — Fase 2.1, RED first).

Tests only what B3.1 delivers:
  - /openapi.json accessible and valid
  - 404 on unknown paths returns application/problem+json

Scenarios that require the 4 B3.2 endpoints (test_endpoints_have_tags_and_summary,
test_openapi_contains_all_prd_endpoints) are DEFERRED to B3.2 / Fase 3.
They are documented in the deferred_to_b32 list.

Traces to: spec ``fastapi-rfc7807`` §scaffold-fastapi-openapi, §errores-formato-rfc7807
§404; tasks.md Fase 2.3.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from mobeats_kb.api.main import app

pytestmark = pytest.mark.integration


@pytest.fixture
def client() -> TestClient:
    """TestClient over the real production app (no mocks — OpenAPI is structural)."""
    return TestClient(app, raise_server_exceptions=False)


# ---------------------------------------------------------------------------
# Scenario: OpenAPI schema accessible and valid
# ---------------------------------------------------------------------------


def test_openapi_schema_valid(client: TestClient) -> None:
    """GET /openapi.json → 200, Content-Type: application/json, 'openapi' key present.

    Spec §scaffold-fastapi-openapi: 'response is HTTP 200 with Content-Type
    application/json; body is a JSON object with "openapi": "3.x.x"'.
    """
    response = client.get("/openapi.json")
    assert response.status_code == 200, (
        f"Expected 200 from /openapi.json, got {response.status_code}. "
        f"Body: {response.text[:500]}"
    )
    content_type = response.headers.get("content-type", "")
    assert "application/json" in content_type, (
        f"Expected Content-Type to contain 'application/json', got '{content_type}'"
    )
    schema = response.json()
    assert "openapi" in schema, (
        f"'openapi' key missing from schema. Keys: {list(schema.keys())}"
    )
    # Must start with "3." (3.0.x or 3.1.x)
    assert str(schema["openapi"]).startswith("3."), (
        f"Expected OpenAPI version 3.x, got: {schema['openapi']!r}"
    )


# ---------------------------------------------------------------------------
# Scenario: 404 returns problem+json
# ---------------------------------------------------------------------------

PROBLEM_CONTENT_TYPE = "application/problem+json"


def test_404_returns_problem_json(client: TestClient) -> None:
    """GET on a non-existent path → 404 with application/problem+json.

    Spec §errores-formato-rfc7807 §error-404-retorna-problem-json.

    Finding 5: also verify that the ``detail`` field is the generic whitelist value
    and does NOT contain the internal path (the path the client requested is already
    visible in the ``instance`` field; it MUST NOT also appear in ``detail``).
    """
    response = client.get("/this/path/does/not/exist/at/all")
    assert response.status_code == 404, (
        f"Expected 404, got {response.status_code}. Body: {response.text}"
    )
    content_type = response.headers.get("content-type", "")
    assert PROBLEM_CONTENT_TYPE in content_type, (
        f"Expected Content-Type to contain '{PROBLEM_CONTENT_TYPE}', "
        f"got '{content_type}'. Body: {response.text}"
    )
    body = response.json()
    assert body.get("status") == 404, f"Expected status==404 in body, got: {body}"
    assert "type" in body, f"RFC 7807 'type' field missing: {body}"
    assert "title" in body, f"RFC 7807 'title' field missing: {body}"
    # Finding 5: detail MUST be the generic whitelist value (no path oracle leak).
    # The whitelist value is defined in error_handlers._GENERIC_HTTP_DETAIL[404].
    assert body.get("detail") == "The requested resource was not found.", (
        f"404 detail MUST be the generic whitelist value, got: {body.get('detail')!r}"
    )
    # The internal path MUST NOT appear in the detail field (it is already in ``instance``).
    assert "/this/path/does/not/exist/at/all" not in body.get("detail", ""), (
        "Internal path MUST NOT be echoed in 404 detail field"
    )


# ---------------------------------------------------------------------------
# B3.2 — The 4 PRD endpoints and their tags/summary (deferred from B3.1)
# ---------------------------------------------------------------------------


def test_openapi_contains_all_prd_endpoints(client: TestClient) -> None:
    """The OpenAPI schema must contain all 4 PRD endpoints.

    Spec §scaffold-fastapi-openapi: the 4 endpoints from the PRD are registered
    and appear in the OpenAPI schema (previously deferred to B3.2).
    """
    response = client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    paths = schema.get("paths", {})

    expected = [
        "/projects/{project_id}/sources",
        "/query",
        "/documents/generate",
        "/validate/test-case",
    ]
    for path in expected:
        assert path in paths, (
            f"PRD endpoint '{path}' missing from OpenAPI schema. "
            f"Available paths: {list(paths.keys())}"
        )
        assert "post" in paths[path], (
            f"Expected POST method on '{path}', got: {list(paths[path].keys())}"
        )


def test_endpoints_have_tags_and_summary(client: TestClient) -> None:
    """Every PRD endpoint must have a tag and summary in the OpenAPI schema.

    Spec §scaffold-fastapi-openapi: routers registered with tags/summary so
    OpenAPI is autodocumented (previously deferred to B3.2).
    """
    response = client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    paths = schema.get("paths", {})

    expected = {
        "/projects/{project_id}/sources": "sources",
        "/query": "query",
        "/documents/generate": "documents",
        "/validate/test-case": "validate",
    }

    for path, expected_tag in expected.items():
        assert path in paths, f"Path '{path}' missing from schema"
        post_op = paths[path].get("post", {})
        tags = post_op.get("tags", [])
        summary = post_op.get("summary", "")
        assert expected_tag in tags, (
            f"Expected tag '{expected_tag}' on '{path}', got tags: {tags}"
        )
        assert summary, (
            f"Expected a non-empty summary on '{path}', got: {summary!r}"
        )
