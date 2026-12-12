"""Unit tests for the by-id source content read decision and its dependency (B4, unit 4.1).

Spec: ``rbac-authorization §lectura-de-contenido-de-una-fuente-por-id`` and
``api-endpoints §get-sources-download-esta-fuera-de-la-superficie-de-gestion-de-fuentes``.
Design D16/D17.

THE DECISION IS A SECURITY BOUNDARY, SO EVERY CONJUNCTION HAS ITS OWN WITNESS
-----------------------------------------------------------------------------
The truth table below is exhaustive (row absent / deleted / live x collection
in / out of the set x Admin / Area+Nivel subject). A test that only checked
"live row in the set -> allowed" would pass with ``deleted_at`` ignored, with
the membership clause dropped, and with an ``or`` in place of the ``and``;
every other row of the table kills exactly one of those.
"""

from __future__ import annotations

import socket
import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock

import pytest
from fastapi import Depends, FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.identity_port import AccessProfile
from mobeats_kb.ports.source_content_reader_port import SourceContentRef

_COL_IN = str(uuid.uuid4())
_COL_OUT = str(uuid.uuid4())
_BEARER = {"Authorization": "Bearer some.valid.token"}


def _ref(*, collection_id: str, deleted_at: datetime | None) -> SourceContentRef:
    return SourceContentRef(
        id=str(uuid.uuid4()),
        collection_id=collection_id,
        storage_key=f"{uuid.uuid4()}/{uuid.uuid4()}/doc.pdf",
        legacy_filename=None,
        content_type="application/pdf",
        deleted_at=deleted_at,
    )


_ADMIN = AccessProfile(is_admin=True, collection_ids=(_COL_IN,))
_MEMBER = AccessProfile(is_admin=False, collection_ids=(_COL_IN,))
_ADMIN_WITHOUT_THE_COLLECTION = AccessProfile(is_admin=True, collection_ids=())


@pytest.mark.parametrize("profile", [_ADMIN, _MEMBER], ids=["admin", "member"])
def test_source_content_read_requires_live_row_and_collection_in_set(
    profile: AccessProfile,
) -> None:
    """Allowed ONLY with a live row whose collection is in the resolved set, for both subjects."""
    service = RbacService()
    now = datetime.now(UTC)

    live_in = _ref(collection_id=_COL_IN, deleted_at=None)
    live_out = _ref(collection_id=_COL_OUT, deleted_at=None)
    deleted_in = _ref(collection_id=_COL_IN, deleted_at=now)
    deleted_out = _ref(collection_id=_COL_OUT, deleted_at=now)

    # The CONTROL: the one positive row. Without it every denial below is also
    # what a function that always returns False would give.
    assert (
        service.can_read_source_content(
            authorized_collection_ids=profile.collection_ids, source=live_in
        )
        is True
    )

    assert (
        service.can_read_source_content(
            authorized_collection_ids=profile.collection_ids, source=None
        )
        is False
    )
    assert (
        service.can_read_source_content(
            authorized_collection_ids=profile.collection_ids, source=live_out
        )
        is False
    )
    assert (
        service.can_read_source_content(
            authorized_collection_ids=profile.collection_ids, source=deleted_in
        )
        is False
    )
    assert (
        service.can_read_source_content(
            authorized_collection_ids=profile.collection_ids, source=deleted_out
        )
        is False
    )


def test_source_content_read_grants_nothing_for_being_admin() -> None:
    """An Admin without the collection in the resolved set is denied like anyone else."""
    service = RbacService()
    live_in = _ref(collection_id=_COL_IN, deleted_at=None)

    assert (
        service.can_read_source_content(
            authorized_collection_ids=_ADMIN.collection_ids, source=live_in
        )
        is True
    )
    assert (
        service.can_read_source_content(
            authorized_collection_ids=_ADMIN_WITHOUT_THE_COLLECTION.collection_ids, source=live_in
        )
        is False
    )


def test_source_content_read_decision_is_pure(monkeypatch: pytest.MonkeyPatch) -> None:
    """The decision takes the row and the profile as arguments and does no I/O.

    ``socket.socket.connect`` is armed so that ANY attempt to reach a database
    (or anything else) fails loudly instead of being quietly skipped.
    """

    def _boom(*_a: Any, **_k: Any) -> None:
        raise AssertionError("the decision opened a connection")

    monkeypatch.setattr(socket.socket, "connect", _boom)

    service = RbacService()
    live_in = _ref(collection_id=_COL_IN, deleted_at=None)
    decision = service.can_read_source_content(
        authorized_collection_ids=_MEMBER.collection_ids, source=live_in
    )

    assert decision is True
    # Not a coroutine function: a pure decision cannot await anything.
    import inspect

    assert not inspect.iscoroutinefunction(service.can_read_source_content)


# ---------------------------------------------------------------------------
# require_content_reader()
# ---------------------------------------------------------------------------


def _app_with_content_reader(*, claims: Claims | None, profile: AccessProfile) -> FastAPI:
    from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
    from mobeats_kb.api.dependencies.rbac import require_content_reader
    from mobeats_kb.api.error_handlers import register_exception_handlers
    from mobeats_kb.ports.identity_port import ResolvedIdentity

    app = FastAPI()
    register_exception_handlers(app)

    auth = AsyncMock()
    if claims is None:
        from mobeats_kb.infrastructure.adapters.auth.exceptions import AuthError

        auth.verify_token.side_effect = AuthError("no token")
    else:
        auth.verify_token.return_value = claims

    class _Resolver:
        async def resolve(self, **_kw: Any) -> ResolvedIdentity:
            assert claims is not None
            return ResolvedIdentity(
                user_id=claims.sub,
                org_id=claims.org_id,
                status="active",
                email="u@test.invalid",
                display_name="U",
                access=profile,
            )

    @app.get("/probe")
    async def _probe(reader: Any = Depends(require_content_reader())) -> dict[str, Any]:
        return {"sub": reader.claims.sub, "collection_ids": list(reader.collection_ids)}

    app.dependency_overrides[get_auth_port] = lambda: auth
    app.dependency_overrides[get_identity_resolver] = lambda: _Resolver()
    return app


def _claims(*, sub: str = "user-1") -> Claims:
    return Claims(
        sub=sub,
        org_id=str(uuid.uuid4()),
        project_ids=(),
        roles={},
        jti="jti-1",
        exp=9_999_999_999,
    )


def test_require_content_reader_hands_the_handler_the_claims_and_the_resolved_set() -> None:
    app = _app_with_content_reader(claims=_claims(), profile=_MEMBER)
    resp = TestClient(app, raise_server_exceptions=False).get("/probe", headers=_BEARER)

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"sub": "user-1", "collection_ids": [_COL_IN]}


def test_require_content_reader_does_not_require_admin_nor_a_named_permission() -> None:
    """A plain member with no platform permission at all reads content: that is the point."""
    bare_member = AccessProfile(is_admin=False, collection_ids=(_COL_IN,), platform_permissions=())
    app = _app_with_content_reader(claims=_claims(), profile=bare_member)
    resp = TestClient(app, raise_server_exceptions=False).get("/probe", headers=_BEARER)

    assert resp.status_code == 200, resp.text


def test_require_content_reader_rejects_an_empty_sub_with_the_generic_403() -> None:
    app = _app_with_content_reader(claims=_claims(sub=""), profile=_MEMBER)
    resp = TestClient(app, raise_server_exceptions=False).get("/probe", headers=_BEARER)

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == "Forbidden"


def test_require_content_reader_without_a_valid_bearer_is_401() -> None:
    app = _app_with_content_reader(claims=None, profile=_MEMBER)
    resp = TestClient(app, raise_server_exceptions=False).get("/probe", headers=_BEARER)

    assert resp.status_code == 401, resp.text


# ---------------------------------------------------------------------------
# The production route
# ---------------------------------------------------------------------------


def _factories(route: APIRoute) -> set[str]:
    found: set[str] = set()
    stack = list(route.dependant.dependencies)
    while stack:
        dep = stack.pop()
        qn = getattr(getattr(dep, "call", None), "__qualname__", "")
        if isinstance(qn, str) and qn.endswith("._dep"):
            found.add(qn.split(".", 1)[0])
        stack.extend(dep.dependencies)
    return found


def test_source_download_route_is_gated_by_require_content_reader() -> None:
    from mobeats_kb.api.main import app

    routes = [
        r
        for r in app.routes
        if isinstance(r, APIRoute)
        and r.path == "/sources/{source_id}/download"
        and "GET" in r.methods
    ]
    assert len(routes) == 1, "GET /sources/{source_id}/download must exist exactly once"

    factories = _factories(routes[0])
    assert "require_content_reader" in factories
    # Not the Admin-only or collection-scoped forms.
    assert factories.isdisjoint(
        {"require", "require_admin_subject", "require_scope", "require_org"}
    ), factories
