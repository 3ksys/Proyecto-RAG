"""Unit tests for GET /collections/{collection_id}/sources/formats (web-source-upload-and-delete, D3).

Contract + RBAC tests (no Docker, no testcontainers) — mirrors
tests/unit/test_list_sources_endpoint.py's dependency-override pattern.

The registry is supplied via app.dependency_overrides[get_parser_factory] with
a FAKE that returns ONE bogus MIME type never in the real registry — the
assertion here is DERIVATION (the response reflects whatever the injected
registry says), not correctness of the real registry (that is
tests/unit/test_formats_contract.py's job, over the REAL _REGISTRY).
"""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from mobeats_kb.api.dependencies import get_parser_factory
from mobeats_kb.api.dependencies.rbac import get_rbac_service
from mobeats_kb.api.settings import get_settings
from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.ports.auth_port import AuthPort, Claims

_ORG_ID = str(uuid.uuid4())
_PROJECT_ID = str(uuid.uuid4())
_BEARER = {"Authorization": "Bearer some.valid.token"}
_RFC7807_KEYS = {"type", "title", "status", "detail", "instance"}


class _FakeParserFactory:
    """Duck-typed ParserFactory returning ONE bogus MIME never in the real registry.

    Proves the endpoint DERIVES its response from the injected registry rather
    than hardcoding the 3 real types anywhere in the endpoint itself.
    """

    def list_supported_types(self) -> list[str]:
        return ["application/x-bogus-fake-format"]


def _make_claims(
    *,
    roles: dict[str, str] | None = None,
) -> Claims:
    # Default: the Admin subject (`org_admin`, tests/conftest.py). /formats is
    # Admin-only (api-endpoints §supported-formats-endpoint).
    r = roles if roles is not None else {_PROJECT_ID: "org_admin"}
    return Claims(
        sub="user-1",
        org_id=_ORG_ID,
        project_ids=(_PROJECT_ID,),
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


def _make_client(claims: Claims | None) -> TestClient:
    from mobeats_kb.api.dependencies import get_auth_port
    from mobeats_kb.api.main import app

    app.dependency_overrides[get_auth_port] = lambda: _make_auth_mock(claims)
    app.dependency_overrides[get_rbac_service] = lambda: RbacService()
    app.dependency_overrides[get_parser_factory] = lambda: _FakeParserFactory()
    return TestClient(app, raise_server_exceptions=False)


def _cleanup() -> None:
    from mobeats_kb.api.main import app

    app.dependency_overrides.clear()


def _make_client_with_real_registry(claims: Claims | None) -> TestClient:
    """Same as ``_make_client`` but does NOT override ``get_parser_factory`` —
    exercises the REAL, live parser registry (ingest-markdown-json-and-
    decompression-bound, Task 5.2)."""
    from mobeats_kb.api.dependencies import get_auth_port
    from mobeats_kb.api.main import app

    app.dependency_overrides[get_auth_port] = lambda: _make_auth_mock(claims)
    app.dependency_overrides[get_rbac_service] = lambda: RbacService()
    return TestClient(app, raise_server_exceptions=False)


def test_get_formats_no_auth_returns_401() -> None:
    client = _make_client(None)
    try:
        resp = client.get(f"/collections/{_PROJECT_ID}/sources/formats", headers=_BEARER)
        assert resp.status_code == 401
        assert "application/problem+json" in resp.headers.get("content-type", "")
        assert set(resp.json().keys()) == _RFC7807_KEYS
    finally:
        _cleanup()


def test_get_formats_non_admin_subject_returns_403() -> None:
    """A Member with the collection AND the 5 platform permissions is refused.

    Replaces ``test_get_formats_viewer_returns_200`` (admin-acceso-completo-y-shell,
    api-endpoints §supported-formats-endpoint): /formats left plain ``require()``
    for the Admin subject. ``analyst`` maps to a Member holding all five
    platform permissions, so the 403 cannot come from a missing permission.
    """
    claims = _make_claims(roles={_PROJECT_ID: "analyst"})
    client = _make_client(claims)
    try:
        resp = client.get(f"/collections/{_PROJECT_ID}/sources/formats", headers=_BEARER)
        assert resp.status_code == 403, resp.text
        assert "application/problem+json" in resp.headers.get("content-type", "")
    finally:
        _cleanup()


def test_get_formats_response_shape_is_derived_from_the_injected_registry() -> None:
    """The response reflects the FAKE (bogus) registry, not the real 3 MIME types —
    proving derivation rather than a hardcoded list inside the endpoint.
    """
    claims = _make_claims()
    client = _make_client(claims)
    try:
        resp = client.get(f"/collections/{_PROJECT_ID}/sources/formats", headers=_BEARER)
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert set(body.keys()) == {"formats", "max_bytes"}
        # RELIABILITY-004 non-vacuity fix: `isinstance(int) and > 0` alone
        # would also pass for a hardcoded router constant that happened to
        # diverge from Settings.upload_max_bytes. Pin the ACTUAL configured
        # value so the endpoint is proven to DERIVE it, not hardcode it.
        assert body["max_bytes"] == get_settings().upload_max_bytes

        formats = body["formats"]
        assert len(formats) == 1
        entry = formats[0]
        assert set(entry.keys()) == {"content_type", "label", "extensions", "max_bytes"}
        assert entry["content_type"] == "application/x-bogus-fake-format"
        # Degrade path (no _FORMAT_META entry for a bogus type): label falls
        # back to the content_type itself, extensions is empty — never a 500.
        assert entry["label"] == "application/x-bogus-fake-format"
        assert entry["extensions"] == []
        # RESIL-001 fix: a format with no format-specific cap reports the
        # GLOBAL upload_max_bytes as its own effective max_bytes.
        assert entry["max_bytes"] == get_settings().upload_max_bytes

        # The REAL 5 registered types must NOT leak in when the registry is
        # overridden — closes the "hardcoded list somewhere in the endpoint" gap.
        real_types = {
            "application/pdf",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "text/plain",
            "text/markdown",
            "application/json",
        }
        response_types = {f["content_type"] for f in formats}
        assert not (real_types & response_types)
    finally:
        _cleanup()


def test_get_formats_lists_markdown_with_non_empty_metadata() -> None:
    """ingest-markdown-json-and-decompression-bound (Task 5.2): the REAL
    (live, un-overridden) registry includes text/markdown, with a non-empty
    label and extensions."""
    claims = _make_claims()
    client = _make_client_with_real_registry(claims)
    try:
        resp = client.get(f"/collections/{_PROJECT_ID}/sources/formats", headers=_BEARER)
        assert resp.status_code == 200, resp.text
        body = resp.json()

        by_content_type = {f["content_type"]: f for f in body["formats"]}

        assert "text/markdown" in by_content_type, (
            f"'text/markdown' missing from /formats — got {sorted(by_content_type)}"
        )
        entry = by_content_type["text/markdown"]
        assert entry["label"], "'text/markdown' has an empty label"
        assert entry["extensions"], "'text/markdown' has empty extensions"
        assert entry["extensions"] == [".md"]
        # No format-specific cap for markdown — reports the global cap.
        assert entry["max_bytes"] == get_settings().upload_max_bytes
    finally:
        _cleanup()


def test_get_formats_lists_application_json_with_its_own_stricter_max_bytes() -> None:
    """ingest-json-source-type + review Unit 2 (RESIL-001): the REAL
    (live, un-overridden) registry includes application/json, and its
    reported `max_bytes` is the format-specific `json_max_input_bytes` cap —
    STRICTER than (and therefore not equal to) the global `upload_max_bytes`
    — because a JSON document's ingestion-time memory bound is tighter than
    the transport-level cap. This is the equivalent-contract pin for
    text/markdown's non-empty-metadata test above, extended to also assert
    the per-format cap the previous version of this test's docstring falsely
    claimed JSON would never reach ("descoped ... never shipped")."""
    claims = _make_claims()
    client = _make_client_with_real_registry(claims)
    try:
        resp = client.get(f"/collections/{_PROJECT_ID}/sources/formats", headers=_BEARER)
        assert resp.status_code == 200, resp.text
        body = resp.json()

        by_content_type = {f["content_type"]: f for f in body["formats"]}

        assert "application/json" in by_content_type, (
            f"'application/json' missing from /formats — got {sorted(by_content_type)}"
        )
        entry = by_content_type["application/json"]
        assert entry["label"], "'application/json' has an empty label"
        assert entry["extensions"] == [".json"]

        settings = get_settings()
        assert settings.json_max_input_bytes < settings.upload_max_bytes, (
            "this test's premise (JSON's own cap is STRICTER than the global "
            "cap) requires json_max_input_bytes < upload_max_bytes"
        )
        assert entry["max_bytes"] == settings.json_max_input_bytes, (
            f"application/json's reported max_bytes ({entry['max_bytes']}) must be its "
            f"OWN, stricter cap ({settings.json_max_input_bytes}), not the global "
            f"upload_max_bytes ({settings.upload_max_bytes})"
        )
    finally:
        _cleanup()


def test_get_formats_lists_xlsx_with_its_own_stricter_max_bytes() -> None:
    """ingest-xlsx-source-type + 4R review CRITICAL 7: the new
    `_FORMAT_MAX_BYTES` XLSX entry changes what
    `GET /collections/{id}/sources/formats` advertises AND moves the upload
    413 threshold — this was previously PINNED for text/markdown and
    application/json (the two tests immediately above) but had ZERO tests
    for XLSX. A wrong attribute name in `_FORMAT_MAX_BYTES` makes
    `resolve_max_bytes` raise `AttributeError` and 500 this endpoint with
    the rest of the suite green — this test is what would have caught
    that."""
    claims = _make_claims()
    client = _make_client_with_real_registry(claims)
    try:
        resp = client.get(f"/collections/{_PROJECT_ID}/sources/formats", headers=_BEARER)
        assert resp.status_code == 200, resp.text
        body = resp.json()

        by_content_type = {f["content_type"]: f for f in body["formats"]}

        xlsx_mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        assert xlsx_mime in by_content_type, (
            f"{xlsx_mime!r} missing from /formats — got {sorted(by_content_type)}"
        )
        entry = by_content_type[xlsx_mime]
        assert entry["label"], f"{xlsx_mime!r} has an empty label"
        assert entry["extensions"] == [".xlsx"]

        settings = get_settings()
        assert settings.xlsx_max_upload_bytes < settings.upload_max_bytes, (
            "this test's premise (XLSX's own cap is STRICTER than the global "
            "cap) requires xlsx_max_upload_bytes < upload_max_bytes"
        )
        assert entry["max_bytes"] == settings.xlsx_max_upload_bytes, (
            f"{xlsx_mime!r}'s reported max_bytes ({entry['max_bytes']}) must be its OWN, "
            f"stricter cap ({settings.xlsx_max_upload_bytes}), not the global "
            f"upload_max_bytes ({settings.upload_max_bytes})"
        )
    finally:
        _cleanup()


# ---------------------------------------------------------------------------
# label_for_content_type — pure helper reused by GET /collections/{id}/sources
# (the sources list's new "format" column, product addition requested during
# the dev smoke test — not part of the Figma frame). Direct unit tests, no
# TestClient/mocks needed: this is a total pure function over _FORMAT_META,
# the SAME table /formats already serves from.
# ---------------------------------------------------------------------------


def test_label_for_content_type_returns_the_mapped_label_for_a_known_mime() -> None:
    from mobeats_kb.api.schemas.formats import label_for_content_type

    assert label_for_content_type("application/pdf") == "PDF Document"


def test_label_for_content_type_returns_none_for_a_none_content_type() -> None:
    """A connector-ingested source has no recorded content_type at all
    (source_config.py: only ManualConfig carries the field) — this must
    degrade to None, not a placeholder string. The caller (the sources
    router) decides how to render "unknown"; this function does not invent
    a display value for an absent fact.
    """
    from mobeats_kb.api.schemas.formats import label_for_content_type

    assert label_for_content_type(None) is None


def test_label_for_content_type_degrades_to_the_raw_mime_for_an_unmapped_type() -> None:
    """Mirrors the /formats endpoint's own degrade path (formats.py module
    docstring): a real but unmapped MIME returns itself, never a 500 or a
    generic placeholder that would hide the source's actual format.
    """
    from mobeats_kb.api.schemas.formats import label_for_content_type

    bogus = "application/x-bogus-fake-format"
    assert label_for_content_type(bogus) == bogus
