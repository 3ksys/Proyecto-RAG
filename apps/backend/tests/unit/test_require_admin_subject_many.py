"""Unit: the Admin subject over a SET of collections (the fifth factory).

Spec: ``api-endpoints §la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin``
(the "variante de conjunto" scenarios). Design ``bitacora-seleccion-multiple`` D2.

TWO LAYERS, TESTED SEPARATELY ON PURPOSE
-----------------------------------------
- ``RbacService.authorize_admin_subject_many`` decides: empty list, membership
  of EVERY id, then the Admin subject. It is pure, so it is tested directly
  against an ``AccessProfile`` with no app in between.
- ``require_admin_subject_many()`` is the HTTP edge: a non-empty ``sub``, the
  list read ONLY from the query string, no ``CollectionId`` built from caller
  input (``CollectionId("")`` raises ``ValueError``, which would be a 500), and
  the authorized set handed to the handler.

Every refusal below is asserted as a 403 AND, where a 200 would be the
alternative, against the same request shape answering 200 — so a red is
attributable to the rule the test names and not to a malformed request.
"""

from __future__ import annotations

import uuid
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.domain.exceptions import ForbiddenError
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.identity_port import AccessProfile
from tests.conftest import make_identity_override

_A = str(uuid.uuid4())
_B = str(uuid.uuid4())
_FOREIGN = str(uuid.uuid4())
_BEARER = {"Authorization": "Bearer some.valid.token"}

_ADMIN = AccessProfile(is_admin=True, collection_ids=(_A, _B))
_MEMBER = AccessProfile(is_admin=False, collection_ids=(_A, _B))


def _claims(*, sub: str = "user-1", access: AccessProfile = _ADMIN) -> Claims:
    claims = Claims(
        sub=sub,
        org_id=str(uuid.uuid4()),
        project_ids=(),
        roles={},
        jti="jti-many",
        exp=9999999999,
    )
    # `kb_access` wins over the legacy role translation (tests/conftest.py).
    object.__setattr__(claims, "kb_access", access)
    return claims


def _make_app(
    *, claims: Claims | None = None, rbac: RbacService | MagicMock | None = None
) -> FastAPI:
    """A probe route gated by ``require_admin_subject_many()``.

    The route has a ``{collection_id}`` path segment AND accepts a free body on
    purpose: ``..._reads_only_the_query`` needs both places to be populated to
    prove neither is read.
    """
    from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
    from mobeats_kb.api.dependencies.rbac import (
        AuthorizedCollections,
        get_rbac_service,
        require_admin_subject_many,
    )
    from mobeats_kb.api.error_handlers import register_exception_handlers

    test_app = FastAPI()
    register_exception_handlers(test_app)

    mock_auth = AsyncMock()
    mock_auth.verify_token.return_value = claims or _claims()

    @test_app.post("/probe/{collection_id}")
    async def endpoint(
        collection_id: str,
        body: dict[str, Any],
        authorized: AuthorizedCollections = Depends(require_admin_subject_many()),
    ) -> dict[str, Any]:
        del collection_id, body
        return {"sub": authorized.claims.sub, "collection_ids": list(authorized.collection_ids)}

    test_app.dependency_overrides[get_auth_port] = lambda: mock_auth
    test_app.dependency_overrides[get_identity_resolver] = make_identity_override(test_app)
    service = rbac if rbac is not None else RbacService()
    test_app.dependency_overrides[get_rbac_service] = lambda: service
    return test_app


def _post(app: FastAPI, *ids: str, path_id: str = _A, body: dict[str, Any] | None = None) -> Any:
    client = TestClient(app, raise_server_exceptions=False)
    return client.post(
        f"/probe/{path_id}",
        params=[("collection_id", value) for value in ids],
        json=body if body is not None else {},
        headers=_BEARER,
    )


# ---------------------------------------------------------------------------
# The service
# ---------------------------------------------------------------------------


def test_admin_subject_many_returns_the_authorized_ids_once_in_order() -> None:
    """``[a, b]`` -> ``(a, b)``; ``[b, a]`` -> ``(b, a)``; ``[a, a, b]`` -> ``(a, b)``.

    Deduplicated in the service, in ONE place: the adapter does not deduplicate,
    so a repeated id that reached it would list every event of that collection
    twice. And the factory hands the handler exactly that tuple.
    """
    rbac = RbacService()

    assert rbac.authorize_admin_subject_many(profile=_ADMIN, collection_ids=[_A, _B]) == (_A, _B)
    assert rbac.authorize_admin_subject_many(profile=_ADMIN, collection_ids=[_B, _A]) == (_B, _A)
    assert rbac.authorize_admin_subject_many(profile=_ADMIN, collection_ids=[_A, _A, _B]) == (
        _A,
        _B,
    )

    response = _post(_make_app(), _A, _A, _B)
    assert response.status_code == 200, response.text
    assert response.json() == {"sub": "user-1", "collection_ids": [_A, _B]}


@pytest.mark.parametrize(
    "ids",
    [pytest.param([_FOREIGN, _A], id="first"), pytest.param([_A, _FOREIGN], id="last")],
)
def test_admin_subject_many_refuses_when_the_first_or_the_last_id_is_foreign(
    ids: list[str],
) -> None:
    """A foreign id in ANY position is 403, never a silent intersection.

    First AND last: iterating ``[1:]`` misses the first, ``[:-1]`` the last,
    and ``any`` instead of ``all`` misses both.
    """
    with pytest.raises(ForbiddenError):
        RbacService().authorize_admin_subject_many(profile=_ADMIN, collection_ids=ids)

    response = _post(_make_app(), *ids)
    assert response.status_code == 403, response.text
    # `instance` echoes the request URL; the DETAIL is what could name the id.
    detail = str(response.json()["detail"])
    assert _FOREIGN not in detail and _A not in detail, (
        "the refusal must not say which id failed (no oracle)"
    )


def test_admin_subject_many_refuses_an_empty_list() -> None:
    """``all([])`` is ``True``: without an explicit branch, nothing would be refused."""
    with pytest.raises(ForbiddenError):
        RbacService().authorize_admin_subject_many(profile=_ADMIN, collection_ids=[])

    response = _post(_make_app())
    assert response.status_code == 403, response.text


def test_admin_subject_many_refuses_a_member_even_with_every_id_in_its_set() -> None:
    """Membership is necessary and NOT sufficient: the subject must be Admin."""
    with pytest.raises(ForbiddenError):
        RbacService().authorize_admin_subject_many(profile=_MEMBER, collection_ids=[_A, _B])

    refused = _post(_make_app(claims=_claims(access=_MEMBER)), _A, _B)
    assert refused.status_code == 403, refused.text
    # Same request, Admin subject: 200. The red is the subject, nothing else.
    assert _post(_make_app(), _A, _B).status_code == 200


# ---------------------------------------------------------------------------
# The factory
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "ids",
    [pytest.param([""], id="alone"), pytest.param([_A, ""], id="next-to-a-valid-one")],
)
def test_admin_subject_many_refuses_a_blank_id_with_403_not_500(ids: list[str]) -> None:
    """``collection_id=`` is refused by MEMBERSHIP, never by ``CollectionId("")``.

    ``CollectionId("")`` raises ``ValueError``, which the app renders as 500.
    The empty string is simply not in the resolved set, so membership already
    refuses it with the generic 403.
    """
    response = _post(_make_app(), *ids)
    assert response.status_code == 403, response.text
    assert "application/problem+json" in response.headers.get("content-type", "")


def test_admin_subject_many_rejects_an_empty_sub_before_authorizing() -> None:
    """The edge guard the other four factories carry: an empty ``sub`` never authorizes."""
    rbac = MagicMock(spec=RbacService)
    rbac.authorize_admin_subject_many.return_value = (_A,)

    response = _post(_make_app(claims=_claims(sub=""), rbac=rbac), _A)

    assert response.status_code == 403, response.text
    rbac.authorize_admin_subject_many.assert_not_called()


def test_admin_subject_many_reads_only_the_query() -> None:
    """The list comes from the query string and from nowhere else.

    The path carries ``a`` and the body carries ``a``; the query carries ``b``.
    The service MUST see exactly ``[b]``. With no query at all it MUST see an
    empty list (and refuse), not the path's or the body's id.
    """
    rbac = MagicMock(spec=RbacService)
    rbac.authorize_admin_subject_many.return_value = (_B,)
    app = _make_app(rbac=rbac)

    response = _post(app, _B, path_id=_A, body={"collection_id": _A})
    assert response.status_code == 200, response.text
    assert list(rbac.authorize_admin_subject_many.call_args.kwargs["collection_ids"]) == [_B]

    real = _make_app()
    only_elsewhere = _post(real, path_id=_A, body={"collection_id": _A})
    assert only_elsewhere.status_code == 403, only_elsewhere.text
