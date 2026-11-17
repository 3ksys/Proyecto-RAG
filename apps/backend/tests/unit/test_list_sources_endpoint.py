"""Unit tests for GET /collections/{collection_id}/sources (Phase 2, T2-01).

Contract + RBAC tests (no Docker, no testcontainers). The mock sessionmaker
returns a pre-set list of rows so we can verify the response shape without
hitting a real Postgres instance.

Covers R-GS-01..R-GS-04 (contract + RBAC paths):
  - R-GS-01: route exists and is reachable
  - R-GS-02: 200 + response shape {sources: [{name, type, status, chunk_count}]}
  - R-GS-03: 401 unauthenticated, 403 non-member, 200 viewer, 200 analyst

Strict TDD: written BEFORE the implementation (RED phase).
"""

from __future__ import annotations

import uuid
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from mobeats_kb.api.dependencies import get_auth_port
from mobeats_kb.api.dependencies.rbac import get_rbac_service
from mobeats_kb.api.schemas.sources import SYNC_STATUSES, SourceSummary
from mobeats_kb.application.services.failure_codes import failure_code
from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.application.use_cases.ingest_document import (
    EMBEDDING_THROTTLED_PREFIX,
    PARSE_FAILURE_PREFIX,
    PERSISTENCE_FAILURE_PREFIX,
    STORAGE_FAILURE_PREFIX,
)
from mobeats_kb.domain.exceptions import ForbiddenError
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.ports.auth_port import AuthPort, Claims

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_RFC7807_KEYS = {"type", "title", "status", "detail", "instance"}
_PROBLEM_CT = "application/problem+json"

_ORG_ID = str(uuid.uuid4())
_PROJECT_ID = str(uuid.uuid4())
_OTHER_PROJECT_ID = str(uuid.uuid4())

_BEARER = {"Authorization": "Bearer some.valid.token"}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_claims(
    *,
    project_ids: tuple[str, ...] | None = None,
    roles: dict[str, str] | None = None,
    org_id: str | None = None,
) -> Claims:
    pids = project_ids if project_ids is not None else (_PROJECT_ID,)
    r = roles if roles is not None else {_PROJECT_ID: "analyst"}
    return Claims(
        sub="user-1",
        org_id=org_id or _ORG_ID,
        project_ids=pids,
        roles=r,
        jti="jti-1",
        exp=9_999_999_999,
    )


def _make_auth_mock(claims: Claims | None) -> AsyncMock:
    mock = AsyncMock(spec=AuthPort)
    if claims is not None:
        mock.verify_token.return_value = claims
    else:
        from mobeats_kb.infrastructure.adapters.auth.exceptions import AuthError

        mock.verify_token.side_effect = AuthError("no token")
    return mock


def _make_mock_sessionmaker(rows: list[tuple[Any, ...]] | None = None) -> Any:
    """Return an async_sessionmaker mock whose conn.execute().fetchall() returns `rows`.

    Default rows (None): two source rows with different chunk_counts, mirroring
    the shape returned by the SQL query in list_sources. Row shape is
    (name, source_type, status, chunk_count, id, error, content_type) — `id`
    is appended after the original 4 columns (web-source-upload-and-delete),
    `error` (the raw `config->>'error'` diagnostic, classified into
    `failure_code` by the endpoint, never serialized as-is — sources-debt-paydown
    U1) is appended after `id` so `id`'s index (4) is unchanged, and
    `content_type` (mapped to `format_label` by the endpoint via
    `label_for_content_type` — product addition, dev smoke test) is appended
    LAST after `error`, so indices 0..5 are unchanged.
    """
    if rows is None:
        rows = [
            ("Source Alpha", "manual", "completed", 3, str(uuid.uuid4()), None, None, None, None),
            ("Source Beta", "google_drive", "queued", 0, str(uuid.uuid4()), None, None, None, None),
        ]

    mock_execute_result = MagicMock()
    mock_execute_result.fetchall = MagicMock(return_value=rows)

    mock_conn = AsyncMock()
    mock_conn.execute = AsyncMock(return_value=mock_execute_result)

    mock_session = AsyncMock()
    mock_session.connection = AsyncMock(return_value=mock_conn)

    mock_begin_ctx = AsyncMock()
    mock_begin_ctx.__aenter__ = AsyncMock(return_value=None)
    mock_begin_ctx.__aexit__ = AsyncMock(return_value=False)
    mock_session.begin = MagicMock(return_value=mock_begin_ctx)

    mock_session_ctx = AsyncMock()
    mock_session_ctx.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session_ctx.__aexit__ = AsyncMock(return_value=False)

    return MagicMock(return_value=mock_session_ctx)


def _make_rbac_mock(*, raise_forbidden: bool = False) -> MagicMock:
    # The route authorizes with `require_admin_subject()`, which calls
    # `authorize_admin_subject` -- not `authorize`. A side effect left on the
    # method nobody calls makes "refused" tests pass for nobody.
    mock = MagicMock(spec=RbacService)
    if raise_forbidden:
        mock.authorize_admin_subject.side_effect = ForbiddenError("Forbidden")
    return mock


def _make_client(
    claims: Claims | None,
    *,
    raise_forbidden: bool = False,
    rows: list[tuple[Any, ...]] | None = None,
    real_rbac: bool = False,
) -> TestClient:
    """``real_rbac=True`` wires the REAL ``RbacService``: the subject-shape tests
    below need the actual decision, not a mock told what to answer."""
    from mobeats_kb.api.main import app

    auth_mock = _make_auth_mock(claims)
    rbac_mock = RbacService() if real_rbac else _make_rbac_mock(raise_forbidden=raise_forbidden)
    sm_mock = _make_mock_sessionmaker(rows=rows)

    app.dependency_overrides[get_auth_port] = lambda: auth_mock
    app.dependency_overrides[get_rbac_service] = lambda: rbac_mock
    app.dependency_overrides[get_sessionmaker] = lambda: sm_mock
    tc = TestClient(app, raise_server_exceptions=False)
    return tc


def _cleanup() -> None:
    from mobeats_kb.api.main import app

    app.dependency_overrides.clear()


def _assert_problem_json(resp: Any, expected_status: int) -> dict[str, Any]:
    assert resp.status_code == expected_status, (
        f"Expected {expected_status}, got {resp.status_code}. Body: {resp.text}"
    )
    ct = resp.headers.get("content-type", "")
    assert _PROBLEM_CT in ct, f"Expected CT {_PROBLEM_CT!r}, got {ct!r}"
    body = resp.json()
    assert set(body.keys()) == _RFC7807_KEYS, (
        f"RFC 7807 body MUST have EXACTLY {_RFC7807_KEYS} keys, got {set(body.keys())!r}"
    )
    assert body["status"] == expected_status
    return body


# ---------------------------------------------------------------------------
# R-GS-01: route exists
# ---------------------------------------------------------------------------


def test_get_sources_route_exists_in_openapi() -> None:
    """GET /collections/{collection_id}/sources MUST appear in the OpenAPI schema (R-GS-01)."""
    from mobeats_kb.api.main import app

    paths = app.openapi()["paths"]
    route_key = "/collections/{collection_id}/sources"
    assert route_key in paths, (
        f"Route {route_key!r} not found in OpenAPI paths. Available paths: {list(paths.keys())}"
    )
    assert "get" in paths[route_key], (
        f"GET method not registered for {route_key!r}. Methods: {list(paths[route_key].keys())}"
    )


# ---------------------------------------------------------------------------
# R-GS-03: 401 unauthenticated
# ---------------------------------------------------------------------------


def test_get_sources_no_auth_returns_401() -> None:
    """Unauthenticated request → GET /sources → 401 problem+json (R-GS-03)."""
    client = _make_client(None)
    try:
        resp = client.get(f"/collections/{_PROJECT_ID}/sources", headers=_BEARER)
        _assert_problem_json(resp, 401)
    finally:
        _cleanup()


def test_get_sources_missing_header_returns_401() -> None:
    """Missing Authorization header → 401 problem+json (R-GS-03)."""
    client = _make_client(None)
    try:
        resp = client.get(f"/collections/{_PROJECT_ID}/sources")
        _assert_problem_json(resp, 401)
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# R-GS-03: 403 non-member / insufficient role
# ---------------------------------------------------------------------------


def test_get_sources_non_member_returns_403() -> None:
    """Non-member project → GET /sources → 403 problem+json (R-GS-03)."""
    claims = _make_claims(project_ids=(_OTHER_PROJECT_ID,), roles={_OTHER_PROJECT_ID: "analyst"})
    client = _make_client(claims, raise_forbidden=True)
    try:
        resp = client.get(f"/collections/{_PROJECT_ID}/sources", headers=_BEARER)
        body = _assert_problem_json(resp, 403)
        # SECURITY: detail must NOT reveal project existence
        detail = str(body.get("detail", "")).lower()
        assert "not found" not in detail
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# R-GS-03, admin-acceso-completo-y-shell: the listing is Admin-only
# ---------------------------------------------------------------------------


def test_get_sources_admin_subject_returns_200() -> None:
    """The Admin subject with the collection in its set → 200.

    Replaces ``test_get_sources_viewer_returns_200``: under the mocked RBAC that
    test could not fail, and a viewer is refused now
    (api-endpoints §la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin).
    Real ``RbacService``; ``org_admin`` maps to the Admin subject.
    """
    claims = _make_claims(roles={_PROJECT_ID: "org_admin"})
    client = _make_client(claims, real_rbac=True)
    try:
        resp = client.get(f"/collections/{_PROJECT_ID}/sources", headers=_BEARER)
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    finally:
        _cleanup()


def test_get_sources_member_with_every_platform_permission_returns_403() -> None:
    """A Member with the collection AND the 5 platform permissions → 403.

    Replaces ``test_get_sources_analyst_returns_200``. ``analyst`` maps to that
    Member, so the 403 comes from the subject shape and nothing else.
    """
    claims = _make_claims(roles={_PROJECT_ID: "analyst"})
    client = _make_client(claims, real_rbac=True)
    try:
        resp = client.get(f"/collections/{_PROJECT_ID}/sources", headers=_BEARER)
        _assert_problem_json(resp, 403)
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# R-GS-02: 200 response shape
# ---------------------------------------------------------------------------


def test_get_sources_200_response_shape() -> None:
    """200 response MUST be {sources: [{name, type, status, chunk_count, id,
    failure_code, format_label}]} (R-GS-02; `failure_code` added by
    sources-debt-paydown 3.4/3.5; `format_label` is a product addition
    requested during the dev smoke test — see api/schemas/formats.py's
    `label_for_content_type`, NOT part of the original R-GS-02 scenario).
    """
    claims = _make_claims()
    alpha_id = str(uuid.uuid4())
    beta_id = str(uuid.uuid4())
    rows = [
        ("Alpha Doc", "manual", "completed", 5, alpha_id, None, "application/pdf", None, None),
        # Beta is a google_drive (connector) source — GoogleDriveConfig carries
        # no content_type at all (source_config.py), so its 7th column is None,
        # exactly like a real row would be.
        ("Beta Drive", "google_drive", "queued", 0, beta_id, None, None, None, None),
    ]
    client = _make_client(claims, rows=rows)
    try:
        resp = client.get(f"/collections/{_PROJECT_ID}/sources", headers=_BEARER)
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        body = resp.json()

        # Top-level must have 'sources' key
        assert "sources" in body, f"Response missing 'sources' key: {body}"
        sources = body["sources"]
        assert isinstance(sources, list), f"'sources' must be a list, got: {type(sources)}"
        assert len(sources) == 2, f"Expected 2 sources, got {len(sources)}"

        # Verify shape of each item
        required_keys = {
            "name",
            "type",
            "status",
            "chunk_count",
            "id",
            "failure_code",
            "format_label",
            # drive-shared-drive-sync task 3.4: the two Drive columns. Pinned in
            # the SAME set, not in a second softer assertion, so an omitted key
            # fails here instead of degrading silently in the table cell.
            "sync_status",
            "relative_path",
        }
        for item in sources:
            assert set(item.keys()) == required_keys, (
                f"Source item keys mismatch. Expected {required_keys}, got {set(item.keys())!r}"
            )

        # Verify values for first item
        alpha = sources[0]
        assert alpha["name"] == "Alpha Doc"
        assert alpha["type"] == "manual"
        assert alpha["status"] == "completed"
        assert alpha["chunk_count"] == 5
        assert alpha["id"] == alpha_id, (
            f"id must match the source's actual identifier, got {alpha['id']!r}"
        )
        assert alpha["failure_code"] is None, (
            "A non-failed source MUST carry no failure_code (scenario "
            f"'a non-failed source carries no failure code'), got {alpha['failure_code']!r}"
        )
        assert alpha["format_label"] == "PDF Document", (
            f"application/pdf must label as 'PDF Document', got {alpha['format_label']!r}"
        )

        # Verify 0-chunk source appears with chunk_count=0
        beta = sources[1]
        assert beta["name"] == "Beta Drive"
        assert beta["type"] == "google_drive"
        assert beta["chunk_count"] == 0, (
            f"Source with 0 chunks MUST appear with chunk_count=0, got {beta['chunk_count']}"
        )
        assert beta["id"] == beta_id
        assert beta["failure_code"] is None
        assert beta["format_label"] is None, (
            "A connector source with no recorded content_type MUST report "
            f"format_label=None, not a placeholder, got {beta['format_label']!r}"
        )
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# Product addition (requested during the dev smoke test, not in R-GS-02):
# `format_label` — the sources-list "format" column. Reuses
# `label_for_content_type` (api/schemas/formats.py), the SAME `_FORMAT_META`
# table `/formats` already serves from, so the two endpoints can never
# disagree about a source's format.
# ---------------------------------------------------------------------------


def test_get_sources_format_label_maps_a_known_content_type_to_its_human_label() -> None:
    """A `manual` source's `content_type` (7th column) maps through
    `label_for_content_type` to the SAME human label `/formats` would report
    for that MIME.
    """
    claims = _make_claims()
    rows = [
        (
            "Contrato.docx",
            "manual",
            "completed",
            3,
            str(uuid.uuid4()),
            None,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            None,
            None,
        ),
    ]
    client = _make_client(claims, rows=rows)
    try:
        resp = client.get(f"/collections/{_PROJECT_ID}/sources", headers=_BEARER)
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        item = resp.json()["sources"][0]
        assert item["format_label"] == "Word Document (DOCX)", (
            f"Expected the DOCX MIME to label as 'Word Document (DOCX)', got {item['format_label']!r}"
        )
    finally:
        _cleanup()


def test_get_sources_format_label_is_none_for_a_source_with_no_content_type() -> None:
    """A source ingested by a connector (openproject/transcript/video/
    google_drive) carries no `content_type` at all — the 7th column is
    `None` — and the response MUST report `format_label: null`, never an
    empty string, the literal MIME `None`, or an omitted key (R-GS-02's
    `required_keys` pin above already proves the key is always present).
    """
    claims = _make_claims()
    rows = [
        (
            "Reunion semanal",
            "transcript",
            "pending_transcription",
            0,
            str(uuid.uuid4()),
            None,
            None,
            None,
            None,
        ),
    ]
    client = _make_client(claims, rows=rows)
    try:
        resp = client.get(f"/collections/{_PROJECT_ID}/sources", headers=_BEARER)
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        item = resp.json()["sources"][0]
        assert "format_label" in item, "format_label key MUST always be present, even when null"
        assert item["format_label"] is None, (
            f"A source with no content_type MUST report format_label=None, got {item['format_label']!r}"
        )
    finally:
        _cleanup()


def test_get_sources_empty_list_returns_200_with_empty_sources() -> None:
    """Project with no sources → 200 + {sources: []} (R-GS-02)."""
    claims = _make_claims()
    client = _make_client(claims, rows=[])
    try:
        resp = client.get(f"/collections/{_PROJECT_ID}/sources", headers=_BEARER)
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        body = resp.json()
        assert body == {"sources": []}, f"Expected {{sources: []}}, got {body}"
    finally:
        _cleanup()


def test_get_sources_type_field_uses_json_name_type() -> None:
    """The JSON field name MUST be 'type' (not 'source_type') (R-GS-02, R-GS-06).

    The Pydantic model maps source_type column → JSON key 'type' via alias.
    This test verifies the aliasing works end-to-end.
    """
    claims = _make_claims()
    rows = [("My Source", "transcript", "processing", 2, str(uuid.uuid4()), None, None, None, None)]
    client = _make_client(claims, rows=rows)
    try:
        resp = client.get(f"/collections/{_PROJECT_ID}/sources", headers=_BEARER)
        assert resp.status_code == 200
        body = resp.json()
        sources = body["sources"]
        assert len(sources) == 1
        item = sources[0]
        # 'type' must be present, 'source_type' must NOT appear
        assert "type" in item, f"JSON key 'type' missing in {item}"
        assert "source_type" not in item, (
            f"JSON key 'source_type' must NOT appear (alias to 'type'), got: {item}"
        )
        assert item["type"] == "transcript"
    finally:
        _cleanup()


def test_get_sources_chunk_count_is_integer() -> None:
    """chunk_count MUST be an integer in the JSON response (R-GS-02)."""
    claims = _make_claims()
    rows = [("Doc", "manual", "completed", 7, str(uuid.uuid4()), None, None, None, None)]
    client = _make_client(claims, rows=rows)
    try:
        resp = client.get(f"/collections/{_PROJECT_ID}/sources", headers=_BEARER)
        assert resp.status_code == 200
        item = resp.json()["sources"][0]
        assert isinstance(item["chunk_count"], int), (
            f"chunk_count must be int, got {type(item['chunk_count'])}: {item['chunk_count']}"
        )
        assert item["chunk_count"] == 7
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# Guardrail: the new endpoint must not break the existing fail-open guardrail
# ---------------------------------------------------------------------------


def test_get_sources_guardrail_requires_collection_id_in_path() -> None:
    """GET /collections/{collection_id}/sources has collection_id in path → guardrail passes.

    RENAMED from ``test_get_sources_guardrail_requires_project_id_in_path``
    (ADR-040 rename-restante, task 3.7). The old body asserted
    ``"{project_id}" in sources_get.path`` — a literal that is simply not
    present in the route anymore after the rename, so leaving it unrenamed
    would have turned a real regression guard into a guaranteed failure for
    the wrong reason (this test would go red on EVERY future run, not just
    the one where the guardrail actually breaks).

    The test_no_protected_endpoint_allows_optional_project_id guardrail (in
    test_require_dependency.py) must still count this as a properly-protected
    endpoint. We verify it here independently: the route path MUST include
    {collection_id} so require() can resolve it (R-GS-03).
    """
    from fastapi.routing import APIRoute

    from mobeats_kb.api.main import app

    sources_get = next(
        (
            r
            for r in app.routes
            if isinstance(r, APIRoute)
            and r.path == "/collections/{collection_id}/sources"
            and "GET" in r.methods
        ),
        None,
    )
    assert sources_get is not None, (
        "GET /collections/{collection_id}/sources route not found in the application"
    )
    assert "{collection_id}" in sources_get.path, (
        "The route path MUST contain {collection_id} so require() can resolve and authorize it"
    )


# ---------------------------------------------------------------------------
# sources-debt-paydown, slice B (task 3.1): `failure_code` closed-set
# classification — a total pure function, one case per sentinel (design.md D7).
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("status", "raw", "expected"),
    [
        # One case per sentinel in the closed set (design.md D7 table).
        (
            "failed",
            f"{PARSE_FAILURE_PREFIX}Invalid PDF header",
            "parse_failed",
        ),
        (
            "failed",
            f"{EMBEDDING_THROTTLED_PREFIX}Bedrock InvokeModel still throttled",
            "embedding_throttled",
        ),
        ("failed", "No text extracted from document", "no_text_extracted"),
        (
            "failed",
            "Failed to enqueue ingestion job after upload.",
            "enqueue_failed",
        ),
        (
            "failed",
            "run_ingest_source: project_ids is empty for source_id=abc "
            "org_id=def source_type=manual.",
            "invalid_job_payload",
        ),
        # One `unknown` for an arbitrary str(exc) that matches no known class.
        ("failed", "ConnectionResetError(104, 'Connection reset by peer')", "unknown"),
        # `None` for every non-'failed' status, regardless of `raw`.
        ("queued", None, None),
        ("processing", None, None),
        ("completed", None, None),
        ("pending_transcription", None, None),
        ("queued", "leftover raw text should never surface a code here", None),
        # `None` for a 'failed' row with no `error` key at all (raw is None).
        ("failed", None, None),
    ],
)
def test_failure_code_classifies_the_closed_set(
    status: str, raw: str | None, expected: str | None
) -> None:
    """`failure_code(status, raw)` is total and never invents a passthrough (3.1, D7).

    The raw exception string is read ONLY to classify it — the return value is
    always one of the closed-set codes or None, never `raw` itself.
    """
    assert failure_code(status, raw) == expected


# ---------------------------------------------------------------------------
# ingest-nul-sanitization-and-worker-logging (task 3.3, design D5/D6): the
# `persistence_failed` sentinel is a DEDICATED closed-set code, distinct from
# `unknown`, for a failure raised after parsing (persist_chunks, embeddings,
# best-effort OpenSearch indexing) — anything `ingest.py:260` catches. Without
# this branch the raw diagnostic falls through to "unknown", the exact gap
# this change closes (spec sources-management, scenario "a chunk-persistence
# failure shows the new sentinel's actionable copy, not the generic fallback").
# ---------------------------------------------------------------------------


def test_failure_code_classifies_embedding_throttling_as_its_own_sentinel() -> None:
    """Embedding saturation gets its OWN code (resiliencia-throttling-embeddings).

    Never `persistence_failed`: that copy sends the user to «Sobrescribir», which a
    Drive source cannot do, and nothing was persisted. Never `unknown` either: that is
    the generic message the closed set exists to avoid.
    """
    raw = (
        f"{EMBEDDING_THROTTLED_PREFIX}Bedrock InvokeModel still throttled for "
        "cohere.embed-multilingual-v3 after 5 adapter retries: ThrottlingException"
    )
    code = failure_code("failed", raw)
    assert code == "embedding_throttled"
    assert code not in ("persistence_failed", "unknown")
    # A non-failed row never surfaces it, even with the prefix still in config.
    assert failure_code("queued", raw) is None


_CLOSED_FAILURE_CODES = (
    "parse_failed",
    "persistence_failed",
    "storage_failed",
    "timeout_failed",
    "orphaned",
    "drive_fetch_failed",
    "drive_too_large",
    "no_text_extracted",
    "enqueue_failed",
    "invalid_job_payload",
    "embedding_throttled",
    "unknown",
)


def test_source_summary_schema_description_names_every_failure_code() -> None:
    """The published OpenAPI description of `SourceSummary` lists the whole closed set.

    The frontend's `FAILURE_REASON_COPY` is paired with `failure_code` by hand; the
    schema description is the contract a reader of the API sees, so a code missing
    there is a code a consumer cannot know to handle.
    """
    description = SourceSummary.model_json_schema()["description"]
    missing = [code for code in _CLOSED_FAILURE_CODES if f"`{code}`" not in description]
    assert missing == [], f"SourceSummary description does not name: {missing}"


def test_failure_code_classifies_persist_chunks_failure_as_dedicated_sentinel() -> None:
    """A `persistence_failed`-prefixed diagnostic classifies to its own sentinel.

    Must NOT fall through to `"unknown"` — that is precisely the gap this
    change closes (design.md D5/D6).
    """
    raw = f"{PERSISTENCE_FAILURE_PREFIX}some db error"
    assert failure_code("failed", raw) == "persistence_failed"


def test_failure_code_classifies_storage_retrieval_failure_as_its_own_sentinel() -> None:
    """RELI-001: a PRE-PARSE storage failure gets its OWN code, not `persistence_failed`.

    The download (`ingest_document.py:200`) runs before `parse` (`:230`), so
    reusing `persistence_failed` here would render copy asserting "Leímos el
    archivo" for a file that was never read, plus a re-upload instruction that
    cannot fix a bucket-permission defect.

    The end-to-end producer→classifier proof lives in
    `test_run_ingest_source_failure_classification.py`; this case pins the pure
    classifier branch.
    """
    raw = f"{STORAGE_FAILURE_PREFIX}AccessDenied when calling GetObject"
    assert failure_code("failed", raw) == "storage_failed"
    assert failure_code("failed", raw) != "persistence_failed"


# ---------------------------------------------------------------------------
# sources-debt-paydown, slice B (task 3.2): endpoint row-mapping — id from
# index 4, failure_code from index 5; raw diagnostic and any credential
# alongside it (U1: `sources.config` also holds `api_key` for `openproject`)
# MUST NEVER appear in the response body.
# ---------------------------------------------------------------------------


def test_get_sources_maps_id_index4_and_failure_code_index5_never_leaking_raw_or_credential() -> (
    None
):
    """A row maps `id` from index 4 and `failure_code` from index 5 (3.2).

    The name says the INDICES and not the tuple width on purpose: the row grew
    to 9 columns in drive-shared-drive-sync and what this test pins — that the
    two indices keep their meaning as columns are appended — is exactly what
    survives that growth.

    The raw fixture error text (which stands in for a credential-adjacent
    diagnostic per U1) MUST be absent from the serialized response, and no
    `api_key` value MUST appear anywhere in the response JSON.
    """
    claims = _make_claims()
    failed_id = str(uuid.uuid4())
    raw_error = "Traceback: boom while calling https://openproject.example/api key=sk-do-not-leak"
    rows = [
        ("Failing Source", "openproject", "failed", 0, failed_id, raw_error, None, None, None),
    ]
    client = _make_client(claims, rows=rows)
    try:
        resp = client.get(f"/collections/{_PROJECT_ID}/sources", headers=_BEARER)
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        item = resp.json()["sources"][0]
        assert item["id"] == failed_id, f"id must be mapped from row index 4, got {item['id']!r}"
        assert item["failure_code"] == "unknown", (
            "An unrecognized raw diagnostic must classify as the generic fallback code, "
            f"got {item['failure_code']!r}"
        )
        assert raw_error not in resp.text, (
            "The raw diagnostic string MUST NEVER appear in the response body (U1)"
        )
        assert "sk-do-not-leak" not in resp.text, (
            "A credential-shaped value embedded in the raw diagnostic MUST NEVER leak"
        )
        assert "api_key" not in resp.text, (
            "The response MUST NOT expose the 'api_key' key that shares config's JSONB blob"
        )
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# drive-shared-drive-sync, cluster G (tasks 3.3 / 3.4 / 3.5):
# `el-listado-de-fuentes-expone-estado-de-sync-y-ruta-relativa`
#
# Row shape grew to 9: `drive_file_state.state` (index 7) and
# `drive_file_state.relative_path` (index 8) are appended LAST, so every index
# pinned by the tests above and by tests/integration/test_list_sources_rls.py
# (notably index 4 = `sources.id`) keeps its exact prior meaning.
# ---------------------------------------------------------------------------


def _drive_row(
    name: str,
    *,
    status: str = "completed",
    error: str | None = None,
    file_state: str | None = "ingested",
    relative_path: str | None = "Confidencial/Contratos/acuerdo.docx",
) -> tuple[Any, ...]:
    """One 9-column row as `_LIST_SOURCES_SQL` returns it."""
    return (
        name,
        "google_drive",
        status,
        0,
        str(uuid.uuid4()),
        error,
        None,
        file_state,
        relative_path,
    )


def test_list_sources_reports_a_closed_set_sync_status_for_every_source() -> None:
    """Cada item trae un `sync_status` del conjunto cerrado, y la fuente manual
    reporta `not_synced` — nunca `null` ni texto libre (spec `api-endpoints`).
    """
    claims = _make_claims()
    rows = [
        _drive_row("Sincronizada", file_state="ingested"),
        _drive_row("Pendiente", file_state="pending"),
        _drive_row("Movida", file_state="suspended"),
        _drive_row("Sin acceso", file_state="access_lost"),
        _drive_row("Borrada en Drive", file_state="removed"),
        _drive_row("Fallida", status="failed", error="boom", file_state="ingested"),
        ("Manual", "manual", "completed", 2, str(uuid.uuid4()), None, None, None, None),
    ]
    client = _make_client(claims, rows=rows)
    try:
        resp = client.get(f"/collections/{_PROJECT_ID}/sources", headers=_BEARER)
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        by_name = {item["name"]: item for item in resp.json()["sources"]}

        assert len(by_name) == 7
        for name, item in by_name.items():
            assert item["sync_status"] in SYNC_STATUSES, (
                f"{name} publica {item['sync_status']!r}, fuera del conjunto cerrado"
            )
        # No es solo "pertenece al conjunto": cada fila publica el valor de su
        # propio estado, asi que un mapeo constante no puede pasar este test.
        assert by_name["Sincronizada"]["sync_status"] == "synced"
        assert by_name["Pendiente"]["sync_status"] == "pending"
        assert by_name["Movida"]["sync_status"] == "suspended_by_move"
        assert by_name["Sin acceso"]["sync_status"] == "access_lost"
        assert by_name["Borrada en Drive"]["sync_status"] == "removed_in_drive"
        assert by_name["Fallida"]["sync_status"] == "ingestion_error"
        assert by_name["Manual"]["sync_status"] == "not_synced"
    finally:
        _cleanup()


def test_list_sources_publishes_the_relative_path_without_its_first_segment() -> None:
    """La ruta viaja recortada EN EL CABLE (D19), no recortada por el cliente."""
    claims = _make_claims()
    rows = [_drive_row("Acuerdo", relative_path="Confidencial/Contratos/acuerdo.docx")]
    client = _make_client(claims, rows=rows)
    try:
        resp = client.get(f"/collections/{_PROJECT_ID}/sources", headers=_BEARER)
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        item = resp.json()["sources"][0]
        assert item["relative_path"] == "Contratos/acuerdo.docx"
        assert "Confidencial" not in resp.text, (
            "el segmento clasificado viajo en el JSON: recortarlo despues no recorta nada"
        )
    finally:
        _cleanup()


def test_list_sources_reports_a_null_relative_path_for_a_non_drive_source() -> None:
    """Triangulacion del test de arriba: la clave existe siempre, con valor
    `null` para una fuente sin fila de Drive — nunca ausente ni cadena vacia."""
    claims = _make_claims()
    rows = [("Manual", "manual", "completed", 1, str(uuid.uuid4()), None, None, None, None)]
    client = _make_client(claims, rows=rows)
    try:
        resp = client.get(f"/collections/{_PROJECT_ID}/sources", headers=_BEARER)
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        item = resp.json()["sources"][0]
        assert "relative_path" in item
        assert item["relative_path"] is None
    finally:
        _cleanup()


def test_list_sources_never_leaks_drive_diagnostics_or_credential_config() -> None:
    """El cuerpo no lleva el diagnostico crudo, ni el mail de la service
    account, ni ningun valor de configuracion de la credencial.

    El diagnostico crudo entra por `config->>'error'` y sale SOLO clasificado en
    `failure_code`; el resto del `config` ni siquiera se selecciona en la query,
    que es lo que el segundo bloque de asserts fija.
    """
    claims = _make_claims()
    raw = (
        "drive_fetch_failed: 403 desde https://www.googleapis.com/drive/v3/files/9zY "
        "para kb-drive-reader@mobeats-kb-dev.iam.gserviceaccount.com (wif_pool=kb-pool)"
    )
    rows = [_drive_row("Acuerdo", status="failed", error=raw)]
    client = _make_client(claims, rows=rows)
    try:
        resp = client.get(f"/collections/{_PROJECT_ID}/sources", headers=_BEARER)
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        body = resp.text
        for leak in (
            "gserviceaccount.com",
            "wif_pool",
            "googleapis.com",
            raw,
        ):
            assert leak not in body, f"la respuesta filtro {leak!r}"
        item = resp.json()["sources"][0]
        # Y no es que se haya omitido todo: la CLASIFICACION si viaja.
        assert item["failure_code"] is not None
    finally:
        _cleanup()


def test_an_oversized_drive_file_is_classified_apart_from_a_refused_fetch() -> None:
    """Correccion del review C-2: `drive_too_large` tiene codigo PROPIO.

    Reusar `drive_fetch_failed` habria dejado al usuario con la copy que termina
    en "subilo a mano", y el camino manual aplica EL MISMO tope
    (`resolve_max_bytes`): un consejo que no puede funcionar. Es el mismo defecto
    que RELI-001 cerro para `storage_failed`.

    Las dos filas se asertan juntas porque lo que importa es que el clasificador
    las SEPARE; una sola no distingue "clasifica bien" de "clasifica todo igual".
    """
    claims = _make_claims()
    rows = [
        _drive_row(
            "Grande",
            status="failed",
            error="drive_too_large: 41943040 bytes exceed the 26214400-byte ingestion ceiling",
        ),
        _drive_row("Negado", status="failed", error="drive_fetch_failed: 403 desde Drive"),
    ]
    client = _make_client(claims, rows=rows)
    try:
        resp = client.get(f"/collections/{_PROJECT_ID}/sources", headers=_BEARER)
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
        codes = [item["failure_code"] for item in resp.json()["sources"]]
        assert codes == ["drive_too_large", "drive_fetch_failed"]
        assert "41943040" not in resp.text, "el diagnostico crudo nunca cruza a la respuesta"
    finally:
        _cleanup()


def test_list_sources_sql_selects_no_credential_or_drive_config_key() -> None:
    """La query no selecciona el blob `config` ni ninguna clave de credencial.

    Se asierta sobre el SQL que se embarca (importado, no copiado), porque el
    test de arriba solo puede ver lo que la fila de prueba trae: una fila real
    con una `api_key` adentro no se puede fabricar desde el doble.
    """
    from mobeats_kb.api.routers.sources import _LIST_SOURCES_SQL

    sql = str(_LIST_SOURCES_SQL)
    assert "s.config->>" in sql, "la query dejo de seleccionar claves puntuales"
    for forbidden in ("s.config,", "s.config ", "api_key", "service_account", "wif_"):
        assert forbidden not in sql, f"la query selecciona {forbidden!r}"


#: Los verbos con los que se DISPARA algo. Un `GET` no dispara una sincronizacion
#: por mas que su ruta diga `sync`: lee. La distincion importa desde
#: drive-sync-event-log, que agrega la bitacora (hoy `GET /drive-sync-events`).
_TRIGGERING_METHODS = frozenset({"post", "put", "patch", "delete"})


def test_openapi_exposes_no_manual_sync_trigger_endpoint() -> None:
    """Este ciclo NO agrega ningun endpoint de disparo manual de sync.

    Decision del usuario, y el motor corre por cron. Un control de "sincronizar
    ahora" pertenece al nivel de CARPETA y queda fuera de alcance.

    BARRE **TODA** RUTA QUE HABLE DE SINCRONIZAR (bitacora-seleccion-multiple,
    V3 del design). Antes se acotaba a paths con `sources` o `collections`, y la
    bitacora bare `GET /drive-sync-events` quedaba fuera de ese acote: un
    `POST /drive-sync-events/run` futuro habria escapado. El ancla de no
    vacuidad pasa a nombrar la ruta vigente.

    ACOTADO A METODOS MUTANTES (drive-sync-event-log, clúster 5), y dicho aca
    porque cambia lo que este test puede encontrar. El requirement que verifica
    —spec api-endpoints, escenario "no existe endpoint de disparo de sync"—
    habla de DISPARAR, y la version anterior barria por substring de la RUTA sin
    mirar el metodo: la bitacora de sync (hoy `GET /drive-sync-events`), que es la
    bitacora de SOLO LECTURA que el mismo corpus de specs exige
    (§get-bitacora-de-sincronizacion-por-coleccion-paginada-por-keyset), la hacia
    roja sin disparar absolutamente nada. Un `POST .../sync` sigue siendo
    ofensor, que es lo unico que el requirement prohibe.
    """
    from mobeats_kb.api.main import app

    paths = app.openapi()["paths"]
    triggers = [
        f"{method.upper()} {path}"
        for path, methods in paths.items()
        for method in methods
        if method.lower() in _TRIGGERING_METHODS
        and any(word in path.lower() for word in ("sync", "resync", "refresh", "reingest"))
    ]
    assert triggers == [], f"aparecio un endpoint de disparo de sync: {triggers}"

    # NO VACUIDAD: el barrido tiene que seguir ALCANZANDO las rutas de sync. Si
    # un rename dejara cero rutas candidatas, la asercion de arriba pasaria por
    # vacio y nadie se enteraria.
    scanned = [
        f"{method.upper()} {path}"
        for path, methods in paths.items()
        for method in methods
        if "sync" in path.lower()
    ]
    assert "GET /drive-sync-events" in scanned, (
        f"el barrido dejo de alcanzar la bitacora de sync; candidatas: {scanned}"
    )
