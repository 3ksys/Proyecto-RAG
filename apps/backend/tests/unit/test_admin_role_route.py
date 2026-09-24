"""Unit tests: the gate and the body contract of ``PUT /users/{user_id}/admin``.

Spec: api-endpoints §put-users-admin-cambia-el-tipo-de-sujeto (change
``asignar-rol-administrador``, design D1 and D7).

WHAT THIS FILE PINS, AND WHAT IT LEAVES TO THE INTEGRATION FILE
----------------------------------------------------------------
Three things that need no database, so they run on every commit:

1. **The gate does not depend on ``require_org``.** Today
   ``require_org("configurar_roles_y_permisos")`` is BEHAVIOURALLY equivalent to
   the inline ``profile.is_admin`` check (the minimum key is unconditional for an
   Admin), so no request-level test can tell them apart. Only reading the
   dependency tree can. That is the mutant design D1 names.
2. **A non-Admin subject gets 403 before any database access.** The
   sessionmaker handed to the route fails the moment it is opened, so a gate
   moved below ``sm()`` turns the 403 into a 500.
3. **The body is ``{"is_admin": <JSON boolean>}``, required, closed.** ``{}``
   would be a silent demotion if the field had a default.

The transactional core (guard, ``FOR UPDATE``, floor, audit) lives in
``tests/integration/test_users_admin_role.py``, against real Postgres.
"""

from __future__ import annotations

import uuid
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
from mobeats_kb.api.main import app
from mobeats_kb.domain.value_objects.access import (
    ADMIN_PERMISSION_KEYS,
    PLATFORM_PERMISSION_KEYS,
)
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.identity_port import AccessProfile, ResolvedIdentity
from tests.unit.test_require_dependency import _NO_AUTHORIZATION_DECISION, _walk_dependant

_BEARER = {"Authorization": "Bearer some.valid.token"}
_ORG_ID = str(uuid.uuid4())
_CALLER_ID = str(uuid.uuid4())
_TARGET_ID = str(uuid.uuid4())
_ROUTE_PATH = "/users/{user_id}/admin"


class _FixedResolver:
    """``get_identity_resolver`` override returning a fixed ``AccessProfile``."""

    def __init__(self, access: AccessProfile) -> None:
        self._access = access

    async def resolve_by_user_id(self, *, user_id: str, iat: int | None) -> ResolvedIdentity:
        del user_id, iat
        return self._identity()

    async def resolve(
        self, *, email: str, sub: str, iat: int | None, raw: dict[str, Any] | None = None
    ) -> ResolvedIdentity:
        del email, sub, iat, raw
        return self._identity()

    def _identity(self) -> ResolvedIdentity:
        return ResolvedIdentity(
            user_id=_CALLER_ID,
            org_id=_ORG_ID,
            status="active",
            email="admin-role-route@test.invalid",
            display_name="Admin Role Route",
            access=self._access,
        )


def _sessionmaker_that_must_not_open() -> MagicMock:
    """A sessionmaker whose CALL fails: any database access turns into a 500."""
    return MagicMock(side_effect=AssertionError("the route opened a database session"))


def _override(access: AccessProfile, sm: Any) -> None:
    mock_auth = AsyncMock()
    mock_auth.verify_token.return_value = Claims(
        sub=_CALLER_ID,
        org_id=_ORG_ID,
        project_ids=(),
        roles={},
        jti="jti-admin-role",
        exp=9_999_999_999,
    )
    app.dependency_overrides[get_auth_port] = lambda: mock_auth
    app.dependency_overrides[get_identity_resolver] = lambda: _FixedResolver(access)
    app.dependency_overrides[get_sessionmaker] = lambda: sm


def _route(method: str, path: str) -> APIRoute:
    matches = [
        r for r in app.routes if isinstance(r, APIRoute) and r.path == path and method in r.methods
    ]
    assert matches, f"{method} {path} MUST exist in the production app"
    return matches[0]


def _require_org_dependencies(route: APIRoute) -> list[str]:
    return [
        qualname
        for dep in _walk_dependant(route.dependant)
        if (qualname := getattr(getattr(dep, "call", None), "__qualname__", "")).startswith(
            "require_org."
        )
    ]


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({}, id="missing-field"),
        pytest.param({"is_admin": "true"}, id="string-true"),
        pytest.param({"is_admin": 1}, id="integer-one"),
        pytest.param({"is_admin": True, "level_id": str(uuid.uuid4())}, id="extra-field"),
    ],
)
def test_put_admin_role_rejects_an_invalid_body_with_422(body: dict[str, Any]) -> None:
    """``{}``, a string, an integer or an extra field: 422 and no database access.

    ``{}`` is the one that matters most: with a ``False`` default it would be a
    DEMOTION nobody asked for. ``"true"`` and ``1`` pin ``StrictBool`` (plain
    ``bool`` coerces both). The caller IS an Admin, so the 422 cannot be the
    gate's 403 in disguise.
    """
    _override(
        AccessProfile(is_admin=True, admin_permissions=ADMIN_PERMISSION_KEYS),
        _sessionmaker_that_must_not_open(),
    )
    try:
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.put(f"/users/{_TARGET_ID}/admin", json=body, headers=_BEARER)
        assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
    finally:
        app.dependency_overrides.clear()


def test_put_admin_role_route_depends_on_no_require_org() -> None:
    """Design D1: the gate is the Admin subject, NEVER a ``require_org`` closure.

    ``require_org("configurar_roles_y_permisos")`` is equivalent in behaviour
    today, so this structural read is the only thing that kills that mutant.

    Non-vacuity, both ways: the route MUST exist (``_route`` asserts it), and the
    same walker MUST see the ``require_org`` of ``PATCH /users/{user_id}`` — a
    filter that matched nothing would otherwise pass here by construction.
    """
    route = _route("PUT", _ROUTE_PATH)

    offending = _require_org_dependencies(route)
    assert not offending, (
        f"PUT {_ROUTE_PATH} depends on {offending}. The spec forbids expressing this gate "
        "with require_org(...): its equivalence to the Admin subject rests on the minimum "
        "admin key staying unconditional (design D1)."
    )

    control = _require_org_dependencies(_route("PATCH", "/users/{user_id}"))
    assert control, (
        "The walker found no require_org dependency on PATCH /users/{user_id}, which "
        "does use one: the structural check is blind and proves nothing."
    )

    assert ("PUT", _ROUTE_PATH) in _NO_AUTHORIZATION_DECISION, (
        f"PUT {_ROUTE_PATH} MUST be declared, with its reason, in _NO_AUTHORIZATION_DECISION."
    )


def test_put_admin_role_non_admin_gets_403_before_touching_the_database() -> None:
    """A Member holding every platform permission gets 403, and no session opens.

    The permissions are populated on purpose: a 403 that came from an EMPTY
    profile would not distinguish "the gate reads is_admin" from "the gate reads
    some permission". The sessionmaker fails when called, so a check moved after
    ``sm()`` becomes a 500 here.
    """
    _override(
        AccessProfile(is_admin=False, platform_permissions=PLATFORM_PERMISSION_KEYS),
        _sessionmaker_that_must_not_open(),
    )
    try:
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.put(f"/users/{_TARGET_ID}/admin", json={"is_admin": True}, headers=_BEARER)
        assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"
        assert "application/problem+json" in resp.headers.get("content-type", "")
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize(
    "bad_id",
    [
        pytest.param("not-a-uuid", id="word"),
        pytest.param("123", id="integer"),
        pytest.param("3f2504e0-4f89-11d3-9a0c-0305e82c330", id="one-char-short"),
    ],
)
def test_put_admin_role_malformed_user_id_returns_422_without_touching_the_database(
    bad_id: str,
) -> None:
    """A ``user_id`` that is not a UUID MUST 422 at the edge, never reach SQL.

    RESILIENCE-002 / RELIABILITY-002 of the 4R: typed as ``str``, the value
    reached the ``uuid`` comparison in Postgres, which raises ``DataError`` —
    a 500 on a route whose every other rejection is a deliberate 4xx. Same
    shape as ``test_share_request_rejects_a_malformed_recipient_user_id``.

    The caller IS an Admin, so the 422 cannot be the gate's 403 in disguise,
    and the sessionmaker fails when opened: a check that happened in SQL (or a
    ``str`` path param) turns this into a 500.
    """
    _override(
        AccessProfile(is_admin=True, admin_permissions=ADMIN_PERMISSION_KEYS),
        _sessionmaker_that_must_not_open(),
    )
    try:
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.put(f"/users/{bad_id}/admin", json={"is_admin": True}, headers=_BEARER)
        assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
        assert "application/problem+json" in resp.headers.get("content-type", "")
        assert "user_id" in resp.json()["detail"], (
            f"the 422 MUST name the path parameter, not the body: {resp.text}"
        )
    finally:
        app.dependency_overrides.clear()
