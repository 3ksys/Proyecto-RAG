"""Integration: ``DELETE /auth/session`` against REAL Postgres, as ``mobeats_app``.

Spec: backend-session-tokens §delete-auth-session-revoca-las-sesiones-del-propio-llamante
(change ``sesion-multipestana-y-proyectos-admin``, design D3.a and D3.c).

WHY THIS FILE NEEDS A REAL DATABASE AND THE REAL RESOLVER
---------------------------------------------------------
The logout's only effect is a revocation FLOOR, and a floor is worth nothing
until something compares a token against it. That comparison belongs to
``PostgresIdentityAdapter._require_iat_after_revocation_floor``, which truncates
to the second, so every request here authenticates through the REAL adapter
(``get_identity_resolver`` overridden with an instance built on this
container, never with a double). A double would make "the next request gets
401" a story the fixture tells.

``get_auth_port`` IS replaced, and only it: a token here is a lookup key into
``_TOKENS`` that yields ``(sub, iat, email)``, which is exactly what the
signature check would have produced. What is under test is what happens AFTER
the signature — the resolver and the route — not the signature itself.

MODE-INDEPENDENT ON PURPOSE. ``get_current_claims`` resolves by user id in
session mode and by email + IdP subject otherwise, and which one runs depends
on settings this file does not control. Every seeded user has
``idp_subject = users.id`` and the fake token carries the email, so BOTH real
paths resolve the same row and BOTH apply the same floor guard.

ROLES: seeding and inspection use the container's owner (a superuser that
bypasses RLS, which is what an inspection wants). Every request runs as
``mobeats_app``, and identity resolution as ``mobeats_identity``, as in
production.

ISOLATION: each test seeds its OWN organization and users.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from mobeats_kb.api.dependencies import (
    get_auth_port,
    get_code_exchange_port,
    get_identity_resolver,
    get_idp_token_verifier,
    get_session_token_issuer,
)
from mobeats_kb.infrastructure.persistence.postgres.identity_adapter import (
    PostgresIdentityAdapter,
)
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.identity_port import (
    AccessProfile,
    IdentityResolutionError,
    ResolvedIdentity,
)
from mobeats_kb.ports.session_token_port import IssuedSession
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential
_IDENTITY_USER = "mobeats_identity"
_IDENTITY_PASSWORD = "mobeats_identity_dev"  # noqa: S105 - throwaway test container credential

#: The app's clock, frozen with a fraction (design D3.c). 2027-01-15.
_FROZEN_APP_CLOCK = 1_800_000_000.4
_FROZEN_SECOND = 1_800_000_000
#: An ``iat`` above the seeded floor and below the frozen logout's floor: a
#: token that is alive before the logout and dead after it.
_LIVE_IAT = _FROZEN_SECOND - 1_000
#: Seeded users start with an OLD floor, so a ``_LIVE_IAT`` token passes before
#: the logout. The column defaults to ``now()``, which would make every
#: "revoked" assertion pass for the wrong reason.
#:
#: The floor is FIXED, a day before ``_LIVE_IAT``, and never read from any
#: clock. It used to be Postgres' ``now() - interval '1 day'``, which mixed the
#: real database clock with the fixed ``_LIVE_IAT``: from 2027-01-16 07:43:20
#: UTC that floor rises above ``_LIVE_IAT`` and five tests fail with a
#: "token issued before tokens_valid_from" that has nothing to do with the
#: logout (4R finding RELIABILITY-002). The one test that runs on the real app
#: clock seeds its own floor from that same clock (see ``_floor_sql``).
_SEEDED_FLOOR = _LIVE_IAT - 86_400


def _floor_sql(second: int) -> str:
    """SQL literal for a floor at ``second`` (epoch), independent of any clock."""
    return f"to_timestamp({int(second)})"


_OLD_FLOOR_SQL = _floor_sql(_SEEDED_FLOOR)

_AUDIT_MARKER = "session_revoked:"


# ---------------------------------------------------------------------------
# Container
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def revocation_pg() -> Iterator[PostgresEndpoint]:
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name=_DB_NAME,
    ) as endpoint:
        run_alembic_upgrade(endpoint.owner_url())
        yield endpoint


@pytest.fixture(scope="module")
def owner_url(revocation_pg: PostgresEndpoint) -> str:
    return revocation_pg.owner_url()


# ---------------------------------------------------------------------------
# Seeding and inspection (owner)
# ---------------------------------------------------------------------------


async def _owner_exec(owner_url: str, sql: str, params: dict[str, Any]) -> None:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(sa.text(sql), params)
    finally:
        await engine.dispose()


async def _new_org(owner_url: str) -> str:
    org_id = str(uuid.uuid4())
    await _owner_exec(
        owner_url, "INSERT INTO orgs (id, name) VALUES (:id, :n)", {"id": org_id, "n": "Org Logout"}
    )
    return org_id


@dataclass(frozen=True)
class _User:
    user_id: str
    org_id: str
    email: str


async def _add_user(owner_url: str, org_id: str, *, floor_sql: str = _OLD_FLOOR_SQL) -> _User:
    """An ``active`` Member with no subject, whose IdP subject IS its id (see module docstring)."""
    user_id = str(uuid.uuid4())
    email = f"u.{user_id[:8]}@logout.test"
    await _owner_exec(
        owner_url,
        "INSERT INTO users (id, org_id, email, display_name, status, is_admin, "
        "idp_subject, tokens_valid_from) "
        f"VALUES (:id, :o, :e, :d, 'active', false, :idp, {floor_sql})",
        {"id": user_id, "o": org_id, "e": email, "d": f"Usuario {user_id[:8]}", "idp": user_id},
    )
    return _User(user_id=user_id, org_id=org_id, email=email)


async def _floor(owner_url: str, user_id: str) -> datetime:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            value = (
                await conn.execute(
                    sa.text("SELECT tokens_valid_from FROM users WHERE id = :id"), {"id": user_id}
                )
            ).scalar_one()
    finally:
        await engine.dispose()
    assert isinstance(value, datetime)
    return value


def _at(second: int) -> datetime:
    return datetime.fromtimestamp(second, tz=UTC)


# ---------------------------------------------------------------------------
# The HTTP client: real app, real resolver, real sessionmaker
# ---------------------------------------------------------------------------


class _TokenAuth:
    """``AuthPort`` stand-in: a token is a key into a registry of verified claims."""

    def __init__(self) -> None:
        self.tokens: dict[str, Claims] = {}

    def mint(self, user: _User, *, iat: int) -> dict[str, str]:
        token = f"tok-{uuid.uuid4().hex}"
        self.tokens[token] = Claims(
            sub=user.user_id,
            org_id=user.org_id,
            project_ids=(),
            roles={},
            jti=f"jti-{token}",
            exp=iat + 28_800,
            raw={"iat": iat, "email": user.email},
        )
        return {"Authorization": f"Bearer {token}"}

    async def verify_token(self, token: str) -> Claims:
        from mobeats_kb.infrastructure.adapters.auth.exceptions import AuthError

        if token not in self.tokens:
            raise AuthError("unknown test token")
        return self.tokens[token]


@dataclass
class _Api:
    client: TestClient
    auth: _TokenAuth
    adapter: PostgresIdentityAdapter
    app: Any

    async def token_passes(self, user_id: str, iat: int) -> bool:
        """True if a session token of ``user_id`` with this ``iat`` survives resolution.

        ``IdentityResolutionError`` is what ``get_current_claims`` maps to 401.
        """
        try:
            await self.adapter.resolve_by_user_id(user_id=user_id, iat=iat)
        except IdentityResolutionError:
            return False
        return True


@pytest.fixture
def api(revocation_pg: PostgresEndpoint) -> Iterator[_Api]:
    from mobeats_kb.api.main import app

    app_engine = create_async_engine(
        revocation_pg.async_url(_APP_USER, _APP_PASSWORD), poolclass=sa.pool.NullPool
    )
    identity_engine = create_async_engine(
        revocation_pg.async_url(_IDENTITY_USER, _IDENTITY_PASSWORD), poolclass=sa.pool.NullPool
    )
    sm = async_sessionmaker(app_engine, expire_on_commit=False)
    adapter = PostgresIdentityAdapter(
        identity_sessionmaker=async_sessionmaker(identity_engine, expire_on_commit=False),
        app_sessionmaker=sm,
    )
    auth = _TokenAuth()
    app.dependency_overrides[get_auth_port] = lambda: auth
    app.dependency_overrides[get_identity_resolver] = lambda: adapter  # the REAL resolver
    app.dependency_overrides[get_sessionmaker] = lambda: sm
    client = TestClient(app, raise_server_exceptions=False)
    try:
        yield _Api(client=client, auth=auth, adapter=adapter, app=app)
    finally:
        client.close()
        app.dependency_overrides.clear()
        asyncio.run(app_engine.dispose())
        asyncio.run(identity_engine.dispose())


@pytest.fixture
def frozen_clock(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Freeze the APP clock that ``revocation_floor`` reads; returns a setter."""
    from mobeats_kb.application.services import admin_role_audit

    def _set(value: float) -> None:
        monkeypatch.setattr(admin_role_audit, "_app_clock", lambda: value)

    _set(_FROZEN_APP_CLOCK)
    return _set


def _logout(api: _Api, headers: dict[str, str] | None) -> Any:
    return api.client.delete("/auth/session", headers=headers or {})


# ---------------------------------------------------------------------------
# D3.a — the effect, and the 204
# ---------------------------------------------------------------------------


async def test_delete_auth_session_returns_204_and_revokes_the_callers_token(
    owner_url: str, api: _Api
) -> None:
    """Spec §Scenario: el logout responde 204 y el token del llamante deja de valer.

    The positive control comes first: the same token MUST work on ``GET /me``
    before the logout, or the 401 after it would prove nothing.

    The ONLY test on the real, unfrozen app clock (``time.time``, which
    ``revocation_floor`` reads). Its seeded floor and its token's ``iat`` are
    both taken from that same clock, so the test holds on any date and never
    depends on the database clock agreeing with the host's.
    """
    now = int(time.time())
    user = await _add_user(owner_url, await _new_org(owner_url), floor_sql=_floor_sql(now - 86_400))
    headers = api.auth.mint(user, iat=now - 60)
    assert api.client.get("/me", headers=headers).status_code == 200, "control: token alive"

    resp = _logout(api, headers)

    assert resp.status_code == 204, f"Expected 204, got {resp.status_code}: {resp.text}"
    assert resp.content == b"", "a 204 carries no body"
    assert api.client.get("/me", headers=headers).status_code == 401, (
        "the caller's own token MUST stop working once it logged out"
    )


async def test_delete_auth_session_floor_is_the_next_second_with_frozen_clock(
    owner_url: str, api: _Api, frozen_clock: Any
) -> None:
    """Spec §Scenario: el piso es el segundo siguiente, con reloj congelado.

    Frozen at ``X.4``: the floor is ``X+1``, so a token of ``X`` (and an older
    one) is 401 and a token of ``X+1`` passes. Frozen in 2027 on purpose: a
    floor taken from Postgres' ``now()`` would land in the present and let the
    ``X`` token through, and ``floor(t)`` without the ``+1`` would too.
    """
    del frozen_clock
    user = await _add_user(owner_url, await _new_org(owner_url))
    assert await api.token_passes(user.user_id, _LIVE_IAT), "control: token alive before"

    assert _logout(api, api.auth.mint(user, iat=_LIVE_IAT)).status_code == 204

    floor = await _floor(owner_url, user.user_id)
    assert floor == _at(_FROZEN_SECOND + 1), floor
    assert not await api.token_passes(user.user_id, _FROZEN_SECOND), "same second: 401"
    assert not await api.token_passes(user.user_id, _LIVE_IAT), "older token: 401"
    assert await api.token_passes(user.user_id, _FROZEN_SECOND + 1), "next second passes"


class _FixedExchange:
    async def exchange(self, *, code: str, code_verifier: str, redirect_uri: str) -> str:
        del code, code_verifier, redirect_uri
        return "irrelevant-id-token"


class _IdTokenOf:
    """A verifier that hands back a Google-shaped ID token of ``user`` with this ``iat``."""

    def __init__(self, user: _User, iat: int) -> None:
        self._user = user
        self._iat = iat

    async def verify_token(self, token: str) -> Claims:
        del token
        return Claims(
            sub=self._user.user_id,  # the IdP subject; seeded equal to users.id
            org_id="",
            project_ids=(),
            roles={},
            jti="google-jti",
            exp=self._iat + 3_600,
            raw={"iat": self._iat, "email": self._user.email},
        )


class _StubIssuer:
    def issue(self, *, user_id: str) -> IssuedSession:
        return IssuedSession(token=f"session-of-{user_id}", expires_at=4_000_000_000)


async def test_login_in_the_same_second_as_logout_is_rejected(
    owner_url: str, api: _Api, frozen_clock: Any
) -> None:
    """Spec §Scenario: un login en el mismo segundo del logout recibe 401.

    ``POST /auth/session`` runs the REAL resolver's login path, which compares
    the ID token's ``iat`` against the floor. The control is a login one second
    later, through the same wiring, that MUST succeed — so the 401 is the
    floor's and not the stub's.
    """
    del frozen_clock
    user = await _add_user(owner_url, await _new_org(owner_url))
    assert _logout(api, api.auth.mint(user, iat=_LIVE_IAT)).status_code == 204

    api.app.dependency_overrides[get_code_exchange_port] = _FixedExchange
    api.app.dependency_overrides[get_session_token_issuer] = _StubIssuer
    body = {"code": "c", "code_verifier": "v", "redirect_uri": "https://kb.test/auth/callback"}

    api.app.dependency_overrides[get_idp_token_verifier] = lambda: _IdTokenOf(user, _FROZEN_SECOND)
    same_second = api.client.post("/auth/session", json=body)
    api.app.dependency_overrides[get_idp_token_verifier] = lambda: _IdTokenOf(
        user, _FROZEN_SECOND + 1
    )
    next_second = api.client.post("/auth/session", json=body)

    assert same_second.status_code == 401, same_second.text
    assert next_second.status_code == 200, f"control: re-login works: {next_second.text}"


# ---------------------------------------------------------------------------
# D3.a — the radius, the floor that does not go down, and the 401
# ---------------------------------------------------------------------------


async def test_delete_auth_session_touches_only_the_callers_row(
    owner_url: str, api: _Api, frozen_clock: Any
) -> None:
    """Spec §Scenario: solo cambia la fila del llamante. A SECURITY boundary.

    A colleague of the same organization (the case RLS does NOT separate) and a
    stranger of another one keep their floor byte for byte. The caller's row
    changing is asserted too, or a route that wrote nothing would pass.
    """
    del frozen_clock
    org = await _new_org(owner_url)
    caller = await _add_user(owner_url, org)
    peer = await _add_user(owner_url, org)
    stranger = await _add_user(owner_url, await _new_org(owner_url))
    before = {u.user_id: await _floor(owner_url, u.user_id) for u in (caller, peer, stranger)}

    assert _logout(api, api.auth.mint(caller, iat=_LIVE_IAT)).status_code == 204

    assert await _floor(owner_url, caller.user_id) == _at(_FROZEN_SECOND + 1)
    assert await _floor(owner_url, peer.user_id) == before[peer.user_id], "same-org peer touched"
    assert await _floor(owner_url, stranger.user_id) == before[stranger.user_id], (
        "a user of ANOTHER organization was touched"
    )


async def test_delete_auth_session_never_lowers_a_higher_floor(
    owner_url: str, api: _Api, frozen_clock: Any
) -> None:
    """Spec §Scenario: un piso ya más alto no baja (``GREATEST``).

    The seeded floor is in 2030 and the frozen clock in 2027, so a plain
    ``SET tokens_valid_from = :floor`` would move it BACK three years.
    """
    del frozen_clock
    high = 1_900_000_000
    user = await _add_user(owner_url, await _new_org(owner_url), floor_sql=_floor_sql(high))

    resp = _logout(api, api.auth.mint(user, iat=high + 100))

    assert resp.status_code == 204, resp.text
    assert await _floor(owner_url, user.user_id) == _at(high), "the higher floor went down"


async def test_delete_auth_session_without_a_valid_bearer_is_401_and_writes_nothing(
    owner_url: str, api: _Api, frozen_clock: Any
) -> None:
    """Spec §Scenario: sin bearer, o con un token ya revocado, responde 401 y no escribe.

    The clock MOVES between the first and the second ``DELETE``: if the second
    one reached the handler, the floor would advance to ``X+6``. Without the
    move both writes would store the same value and "wrote nothing" would be
    unobservable.
    """
    user = await _add_user(owner_url, await _new_org(owner_url))
    seeded = await _floor(owner_url, user.user_id)

    no_bearer = _logout(api, None)
    assert no_bearer.status_code == 401, no_bearer.text
    assert await _floor(owner_url, user.user_id) == seeded, "a 401 without bearer wrote"

    headers = api.auth.mint(user, iat=_LIVE_IAT)
    assert _logout(api, headers).status_code == 204
    assert await _floor(owner_url, user.user_id) == _at(_FROZEN_SECOND + 1)

    frozen_clock(_FROZEN_APP_CLOCK + 5)
    second = _logout(api, headers)

    assert second.status_code == 401, second.text
    assert await _floor(owner_url, user.user_id) == _at(_FROZEN_SECOND + 1), (
        "the second DELETE with a revoked token MUST NOT reach the write"
    )


# ---------------------------------------------------------------------------
# D3.a — the audit line: REAL root logger, never caplog
# ---------------------------------------------------------------------------
#
# `caplog` installs its own handler at level 0, so a `.info` -> `.debug` mutant
# would still be captured and survive. Here the production `configure_logging`
# builds the root handler on `sys.stdout` (swapped by `capsys`), and the line
# counts only if the root logger, at its real INFO level, lets it through.
# Precedent: `tests/integration/test_users_admin_role.py`.


def _audit_fields(line: str) -> dict[str, str]:
    payload = line.split(_AUDIT_MARKER, 1)[1]
    return dict(pair.split("=", 1) for pair in payload.split())


class _CommittedFloorProbe(logging.Handler):
    """At the instant the audit line is emitted, read the floor from ANOTHER connection.

    If the line were emitted inside the transaction, the other connection would
    still see the OLD floor: that is how "after the commit" is verified rather
    than assumed. The read runs in its own thread and event loop because
    ``emit`` is called from inside the app's loop.
    """

    def __init__(self, owner_url: str) -> None:
        super().__init__(level=logging.INFO)
        self._owner_url = owner_url
        self.seen: list[tuple[str, datetime | str]] = []

    def emit(self, record: logging.LogRecord) -> None:
        message = record.getMessage()
        if _AUDIT_MARKER not in message:
            return
        user_id = _audit_fields(message)["user_id"]
        box: list[datetime] = []
        reader = threading.Thread(
            target=lambda: box.append(asyncio.run(_floor(self._owner_url, user_id)))
        )
        reader.start()
        reader.join(timeout=15)
        self.seen.append((user_id, box[0] if box else "timeout"))


class _Audit:
    """Real logging, configured INSIDE the test body by ``start()``.

    Not in the fixture: ``configure_logging`` binds its handler to the
    ``sys.stdout`` of the moment, and pytest swaps a DIFFERENT capture stream in
    for the call phase. Configured in the fixture, ``lines()`` would return
    ``[]`` for a line that WAS emitted (measured in ``test_users_admin_role.py``).
    """

    def __init__(self, owner_url: str, capsys: pytest.CaptureFixture[str]) -> None:
        self._capsys = capsys
        self.probe = _CommittedFloorProbe(owner_url)

    def start(self) -> None:
        from mobeats_kb.api.logging_config import (
            _reset_log_configured_for_tests,
            configure_logging,
        )

        root = logging.getLogger()
        root.handlers.clear()
        root.setLevel(logging.WARNING)
        _reset_log_configured_for_tests()
        configure_logging("INFO")
        root.addHandler(self.probe)
        # Positive control: the capture path MUST work, or an empty result
        # would prove nothing about the code.
        logging.getLogger("mobeats_kb.audit").info("audit-capture-control")
        assert "audit-capture-control" in self._capsys.readouterr().out, (
            "the audit capture is blind: configure_logging's handler does not reach capsys"
        )

    def lines(self) -> list[str]:
        return [
            line for line in self._capsys.readouterr().out.splitlines() if _AUDIT_MARKER in line
        ]


@pytest.fixture
def audit(owner_url: str, capsys: pytest.CaptureFixture[str]) -> Iterator[_Audit]:
    root = logging.getLogger()
    saved_handlers, saved_level = root.handlers[:], root.level
    try:
        yield _Audit(owner_url, capsys)
    finally:
        root.handlers[:] = saved_handlers
        root.setLevel(saved_level)


class _GhostResolver:
    """Resolves every request to a ``user_id`` with NO row, in an organization that exists.

    The real resolver cannot produce this: a ``sub`` without a row is a 401 at
    resolution, so the handler never runs. The ``rowcount == 0`` branch is only
    reachable with the resolver replaced — same pattern as ``_FixedResolver`` in
    ``tests/integration/test_users_admin_role.py`` — and this is the only test
    in the file that replaces it.
    """

    def __init__(self, *, org_id: str) -> None:
        self._identity = ResolvedIdentity(
            user_id=str(uuid.uuid4()),
            org_id=org_id,
            status="active",
            email="ghost@logout.test",
            display_name="Ghost",
            access=AccessProfile(is_admin=False),
        )

    async def resolve_by_user_id(self, *, user_id: str, iat: int | None) -> ResolvedIdentity:
        del user_id, iat
        return self._identity

    async def resolve(
        self, *, email: str, sub: str, iat: int | None, raw: dict[str, Any] | None = None
    ) -> ResolvedIdentity:
        del email, sub, iat, raw
        return self._identity


async def test_delete_auth_session_audit_line_after_commit_and_none_without_a_row(
    owner_url: str, api: _Api, audit: _Audit, frozen_clock: Any
) -> None:
    """Spec §Scenario: una línea de auditoría tras el commit, ninguna sin fila.

    First run: the real resolver, a real row — exactly one ``INFO`` line with ids
    only, and ``probe.seen`` proves the other connection already saw the new
    floor when it was emitted. Second run: ``_GhostResolver`` (see its
    docstring), the ``UPDATE`` touches zero rows — still 204, and NO line.
    """
    del frozen_clock
    audit.start()
    org = await _new_org(owner_url)
    user = await _add_user(owner_url, org)

    assert _logout(api, api.auth.mint(user, iat=_LIVE_IAT)).status_code == 204

    lines = audit.lines()
    assert len(lines) == 1, lines
    assert " INFO mobeats_kb.audit " in lines[0], lines[0]
    assert "@" not in lines[0], f"the audit line MUST carry ids only: {lines[0]}"
    assert _audit_fields(lines[0]) == {"org_id": org, "user_id": user.user_id, "via": "logout"}
    assert audit.probe.seen == [(user.user_id, _at(_FROZEN_SECOND + 1))], (
        f"the line MUST be emitted after the commit, got {audit.probe.seen}"
    )

    api.app.dependency_overrides[get_identity_resolver] = lambda: _GhostResolver(org_id=org)
    ghost = _logout(api, api.auth.mint(user, iat=_LIVE_IAT))

    assert ghost.status_code == 204, f"rowcount 0 is still a 204: {ghost.text}"
    assert audit.lines() == [], "no row updated, so no audit line"
    assert len(audit.probe.seen) == 1
