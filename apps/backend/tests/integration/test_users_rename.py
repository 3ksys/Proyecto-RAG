"""Integration: ``PUT /users/{user_id}/display-name`` against REAL Postgres, as ``mobeats_app``.

Spec: api-endpoints §put-users-display-name-edita-el-nombre-de-un-usuario and
§las-acciones-de-ciclo-de-vida-se-auditan-solo-con-ids; identity-provisioning
§un-nombre-editado-sobrevive-al-login (the ``GET /me`` scenario). Change
``edit-user-display-name`` (OpenProject #55744).

WHY THIS FILE NEEDS A REAL DATABASE
-----------------------------------
- "the write touches ONLY ``display_name``" is a statement about the row, not
  about the SQL text: it is checked by reading every column before and after;
- "an unchanged value writes nothing" is checked with ``xmin``, which only a real
  engine has — any ``UPDATE``, even one that sets a column to its own value,
  creates a new row version;
- RLS is what makes another organization's row a 404 (the code has no
  ``WHERE org_id``);
- ``GET /me`` reflecting the rename needs the real per-request identity lookup.

ROLES: seeding and inspection use the container's owner (a superuser that
bypasses RLS). Every request runs as ``mobeats_app``.

ISOLATION: each test seeds its OWN organization.

Fixtures are a copy of ``test_users_lifecycle.py``'s, on purpose: integration
modules in this repo own their container and do not share a conftest.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any
from unittest.mock import AsyncMock

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
from mobeats_kb.domain.value_objects.access import ADMIN_PERMISSION_KEYS
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.identity_port import AccessProfile, ResolvedIdentity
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

_BEARER = {"Authorization": "Bearer some.valid.token"}
#: Seeded users start with an OLD floor, so a moved floor is visible. The column
#: defaults to ``now()``, which would make "the floor did not move" ambiguous.
_OLD_FLOOR_SQL = "now() - interval '1 day'"
#: The permission key the route is gated by — the same one that creates,
#: deactivates and deletes users.
_MANAGE_USERS = "crear_editar_desactivar_usuarios"

_FULL_ADMIN = AccessProfile(is_admin=True, admin_permissions=ADMIN_PERMISSION_KEYS)
#: Same shape as ``GET /users``'s item.
_LISTING_KEYS = {"id", "email", "display_name", "status", "subject", "invitation"}


# ---------------------------------------------------------------------------
# Container
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def rename_pg_container() -> Iterator[PostgresEndpoint]:
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name=_DB_NAME,
    ) as endpoint:
        run_alembic_upgrade(endpoint.owner_url())
        yield endpoint


@pytest.fixture(scope="module")
def owner_url(rename_pg_container: PostgresEndpoint) -> str:
    return rename_pg_container.owner_url()


@pytest.fixture(scope="module")
def app_url(rename_pg_container: PostgresEndpoint) -> str:
    return rename_pg_container.async_url(_APP_USER, _APP_PASSWORD)


@pytest.fixture(scope="module")
def identity_url(rename_pg_container: PostgresEndpoint) -> str:
    return rename_pg_container.async_url(_IDENTITY_USER, _IDENTITY_PASSWORD)


# ---------------------------------------------------------------------------
# Seeding and inspection (owner) — one organization per test
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Org:
    org_id: str
    area_id: str
    level_id: str


async def _owner_exec(owner_url: str, statements: list[tuple[str, dict[str, Any]]]) -> None:
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            for sql, params in statements:
                await conn.execute(sa.text(sql), params)
    finally:
        await engine.dispose()


async def _new_org(owner_url: str) -> _Org:
    org = _Org(org_id=str(uuid.uuid4()), area_id=str(uuid.uuid4()), level_id=str(uuid.uuid4()))
    await _owner_exec(
        owner_url,
        [
            ("INSERT INTO orgs (id, name) VALUES (:id, 'Org Renombre')", {"id": org.org_id}),
            (
                "INSERT INTO areas (id, org_id, name) VALUES (:id, :o, 'Tecnologia')",
                {"id": org.area_id, "o": org.org_id},
            ),
            (
                "INSERT INTO area_levels (id, org_id, area_id, level_number, alias) "
                "VALUES (:id, :o, :a, 2, 'Jefatura')",
                {"id": org.level_id, "o": org.org_id, "a": org.area_id},
            ),
        ],
    )
    return org


async def _add_user(
    owner_url: str,
    org: _Org,
    *,
    status: str = "active",
    is_admin: bool = False,
    display_name: str | None = None,
    email: str | None = None,
    invited: bool = False,
) -> str:
    """Insert one user. Only a non-``pending`` row carries an ``idp_subject``.

    ``invited`` populates ``invitation_last_sent_at``, so "the write leaves it
    intact" is a claim about a value and not about a ``NULL``.
    """
    user_id = str(uuid.uuid4())
    await _owner_exec(
        owner_url,
        [
            (
                "INSERT INTO users (id, org_id, email, display_name, status, is_admin, "
                "idp_subject, level_id, tokens_valid_from, invitation_last_sent_at) "
                f"VALUES (:id, :o, :e, :d, :s, :adm, :idp, :lvl, {_OLD_FLOOR_SQL}, "
                "CASE WHEN :inv THEN now() - interval '2 hours' END)",
                {
                    "id": user_id,
                    "o": org.org_id,
                    "e": email or f"u.{user_id[:8]}@renombre.test",
                    "d": display_name if display_name is not None else f"Usuario {user_id[:8]}",
                    "s": status,
                    "adm": is_admin,
                    "idp": None if status == "pending" else f"idp|{user_id}",
                    "lvl": None if is_admin else org.level_id,
                    "inv": invited,
                },
            )
        ],
    )
    return user_id


async def _read_row(owner_url: str, user_id: str) -> dict[str, Any] | None:
    """EVERY column of the row, plus its ``xmin`` (the row version)."""
    engine = create_async_engine(owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            row = (
                await conn.execute(
                    sa.text("SELECT xmin::text AS row_version, * FROM users WHERE id = :id"),
                    {"id": user_id},
                )
            ).first()
    finally:
        await engine.dispose()
    return None if row is None else dict(row._mapping)


# ---------------------------------------------------------------------------
# HTTP client: real app, real sessionmaker as mobeats_app, fixed caller subject
# ---------------------------------------------------------------------------


class _FixedResolver:
    """Resolves every request to one caller with a fixed ``AccessProfile``."""

    def __init__(self, *, org: _Org, user_id: str, access: AccessProfile) -> None:
        self._org = org
        self._user_id = user_id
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
            user_id=self._user_id,
            org_id=self._org.org_id,
            status="active",
            email="caller@renombre.test",
            display_name="Caller",
            access=self._access,
        )


_ClientFactory = Callable[..., TestClient]


@pytest.fixture
def make_client(app_url: str) -> Iterator[_ClientFactory]:
    """Build a TestClient acting as ``(org, user_id, access)``; the LAST call wins."""
    from mobeats_kb.api.main import app

    engine = create_async_engine(app_url, poolclass=sa.pool.NullPool)
    sm = async_sessionmaker(engine, expire_on_commit=False)

    def _factory(org: _Org, user_id: str, access: AccessProfile = _FULL_ADMIN) -> TestClient:
        mock_auth = AsyncMock()
        mock_auth.verify_token.return_value = Claims(
            sub=user_id,
            org_id=org.org_id,
            project_ids=(),
            roles={},
            jti="jti-rename",
            exp=9_999_999_999,
        )
        app.dependency_overrides[get_auth_port] = lambda: mock_auth
        app.dependency_overrides[get_identity_resolver] = lambda: _FixedResolver(
            org=org, user_id=user_id, access=access
        )
        app.dependency_overrides[get_sessionmaker] = lambda: sm
        return TestClient(app, raise_server_exceptions=False)

    try:
        yield _factory
    finally:
        app.dependency_overrides.clear()
        asyncio.run(engine.dispose())


def _rename(client: TestClient, user_id: str, display_name: Any) -> Any:
    return client.put(
        f"/users/{user_id}/display-name", json={"display_name": display_name}, headers=_BEARER
    )


# ---------------------------------------------------------------------------
# Audit capture: the REAL root logger, never caplog (molde test_users_lifecycle.py)
# ---------------------------------------------------------------------------

_AUDIT_MARKER = "user_lifecycle_changed:"


def _audit_fields(line: str) -> dict[str, str]:
    payload = line.split(_AUDIT_MARKER, 1)[1]
    return dict(pair.split("=", 1) for pair in payload.split())


async def _committed_display_name(owner_url: str, user_id: str) -> str:
    row = await _read_row(owner_url, user_id)
    return "absent" if row is None else str(row["display_name"])


class _CommittedNameProbe(logging.Handler):
    """At the instant the audit line is emitted, read the name from ANOTHER connection.

    If the line were emitted inside the transaction, the other connection would
    still see the old name: that is how "after the commit" is verified rather than
    assumed. The read runs in its own thread and event loop because ``emit`` is
    called from inside the app's loop.
    """

    def __init__(self, owner_url: str) -> None:
        super().__init__(level=logging.INFO)
        self._owner_url = owner_url
        self.seen: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        message = record.getMessage()
        if _AUDIT_MARKER not in message:
            return
        target = _audit_fields(message)["target_id"]
        box: list[str] = []
        reader = threading.Thread(
            target=lambda: box.append(asyncio.run(_committed_display_name(self._owner_url, target)))
        )
        reader.start()
        reader.join(timeout=15)
        self.seen.append(box[0] if box else "timeout")


class _Audit:
    """Real logging, configured INSIDE the test body by ``start()``.

    ``configure_logging`` binds its handler to the ``sys.stdout`` of the moment,
    and pytest swaps a different capture stream in for the call phase than the
    one active during fixture setup. ``caplog`` is not used because it installs
    its own handler at level 0, so a ``.info`` -> ``.debug`` mutant would survive.
    """

    def __init__(self, capsys: pytest.CaptureFixture[str]) -> None:
        self._capsys = capsys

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
        # Positive control: the capture path MUST work, or an empty result
        # would prove nothing about the code.
        logging.getLogger("mobeats_kb.audit").info("audit-capture-control")
        assert "audit-capture-control" in self._capsys.readouterr().out, (
            "the audit capture is blind: configure_logging's handler does not reach capsys"
        )

    def attach_probe(self, owner_url: str) -> _CommittedNameProbe:
        probe = _CommittedNameProbe(owner_url)
        logging.getLogger().addHandler(probe)
        return probe

    def lines(self) -> list[str]:
        return [
            line for line in self._capsys.readouterr().out.splitlines() if _AUDIT_MARKER in line
        ]


@pytest.fixture
def audit(capsys: pytest.CaptureFixture[str]) -> Iterator[_Audit]:
    root = logging.getLogger()
    saved_handlers, saved_level = root.handlers[:], root.level
    try:
        yield _Audit(capsys)
    finally:
        root.handlers[:] = saved_handlers
        root.setLevel(saved_level)


# ---------------------------------------------------------------------------
# The rename itself
# ---------------------------------------------------------------------------


async def test_put_display_name_renames_and_returns_the_listing_shape(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec api-endpoints §Scenario: renombrar devuelve la fila con la forma del listado."""
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    target = await _add_user(owner_url, org, display_name="Ana Viejo")
    client = make_client(org, admin)

    resp = _rename(client, target, "Ana Pérez")

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert set(body) == _LISTING_KEYS, body
    assert body["id"] == target
    assert body["display_name"] == "Ana Pérez"
    assert body["status"] == "active"
    assert body["subject"]["level_id"] == org.level_id, "the subject travels unchanged"

    listing = client.get("/users", headers=_BEARER)
    assert listing.status_code == 200, listing.text
    item = next(u for u in listing.json()["users"] if u["id"] == target)
    assert item == body, "the response MUST be the same item GET /users shows next"


async def test_put_display_name_writes_only_the_display_name_column(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec api-endpoints §Scenario: la escritura toca solo display_name.

    Every column is read before and after, so a write that names ANY other column
    with a different value (``tokens_valid_from = now()``, a status, a subject) is
    visible here — not only the ones this test thought of.
    """
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    target = await _add_user(owner_url, org, display_name="Ana Viejo", invited=True)
    before = await _read_row(owner_url, target)
    assert before is not None
    for column in ("level_id", "idp_subject", "tokens_valid_from", "invitation_last_sent_at"):
        assert before[column] is not None, f"seed: {column} MUST be populated"
    client = make_client(org, admin)

    resp = _rename(client, target, "Ana Nuevo")

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    after = await _read_row(owner_url, target)
    assert after is not None
    assert after["display_name"] == "Ana Nuevo"
    unchanged = {k: v for k, v in before.items() if k not in ("display_name", "row_version")}
    assert {k: after[k] for k in unchanged} == unchanged, (
        "every column but display_name MUST stay as it was"
    )


async def test_put_display_name_allows_pending_inactive_admin_and_self_targets(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec api-endpoints §Scenario: se permite sobre cualquier estado, sobre un Admin
    y sobre uno mismo. Renaming changes neither access nor session."""
    org = await _new_org(owner_url)
    caller = await _add_user(owner_url, org, is_admin=True)
    pending = await _add_user(owner_url, org, status="pending")
    inactive = await _add_user(owner_url, org, status="inactive")
    other_admin = await _add_user(owner_url, org, is_admin=True)
    client = make_client(org, caller)

    for target in (pending, inactive, other_admin, caller):
        before = await _read_row(owner_url, target)
        assert before is not None
        new_name = f"Renombrado {target[:8]}"

        resp = _rename(client, target, new_name)

        assert resp.status_code == 200, f"{target}: {resp.status_code}: {resp.text}"
        assert resp.json()["display_name"] == new_name
        after = await _read_row(owner_url, target)
        assert after is not None
        assert after["display_name"] == new_name
        assert (after["status"], after["is_admin"]) == (before["status"], before["is_admin"])


async def test_put_display_name_with_the_current_value_is_a_noop_without_write_or_audit(
    owner_url: str, make_client: _ClientFactory, audit: _Audit
) -> None:
    """spec api-endpoints §Scenario: el mismo nombre es un no-op.

    ``" Ana "`` strips to the stored ``"Ana"``: 200, the row is NOT rewritten —
    its ``xmin`` stays, which any ``UPDATE`` (even to the same value) would move —
    and no audit line. A control rename at the end proves both probes can see a
    write when there is one.
    """
    audit.start()
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    target = await _add_user(owner_url, org, display_name="Ana")
    before = await _read_row(owner_url, target)
    assert before is not None
    client = make_client(org, admin)

    resp = _rename(client, target, " Ana ")

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert resp.json()["display_name"] == "Ana"
    assert await _read_row(owner_url, target) == before, "a no-op MUST NOT write"
    assert audit.lines() == [], "a no-op MUST NOT emit the audit line"

    # The comparison is exact: a case change IS a rename.
    assert _rename(client, target, "ANA").status_code == 200
    after = await _read_row(owner_url, target)
    assert after is not None
    assert after["row_version"] != before["row_version"], "control: a real rename moves xmin"
    assert len(audit.lines()) == 1, "control: a real rename IS audited"


async def test_put_display_name_without_the_user_management_key_returns_403(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec api-endpoints §Scenario: sin la clave de gestión de usuarios, 403.

    The Admin keeps EVERY other administration key: only the gate's key is
    unchecked, so a gate on any other key would let this caller through. The
    Member holds the key in its set but is not an Admin subject. The control at the
    end — the same Admin with the full set — proves the 403 came from the key.
    """
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    member = await _add_user(owner_url, org)
    target = await _add_user(owner_url, org, display_name="Ana")
    before = await _read_row(owner_url, target)
    without_key = AccessProfile(
        is_admin=True,
        admin_permissions=tuple(k for k in ADMIN_PERMISSION_KEYS if k != _MANAGE_USERS),
    )
    assert _MANAGE_USERS in ADMIN_PERMISSION_KEYS

    admin_without_key = _rename(make_client(org, admin, without_key), target, "Ana Nueva")
    member_resp = _rename(
        make_client(org, member, AccessProfile(is_admin=False, admin_permissions=(_MANAGE_USERS,))),
        target,
        "Ana Nueva",
    )

    assert admin_without_key.status_code == 403, admin_without_key.text
    assert member_resp.status_code == 403, member_resp.text
    assert await _read_row(owner_url, target) == before

    control = _rename(make_client(org, admin), target, "Ana Nueva")
    assert control.status_code == 200, f"control: {control.status_code}: {control.text}"


async def test_put_display_name_rejects_unknown_cross_org_and_non_uuid_ids(
    owner_url: str, make_client: _ClientFactory
) -> None:
    """spec api-endpoints §Scenario: id inexistente, de otra organización o no UUID.

    404 and 404 with the SAME body (no cross-tenant existence oracle) and no
    ``code``; then 422 at the edge. Nothing is written in any case.
    """
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    foreign_org = await _new_org(owner_url)
    foreign = await _add_user(owner_url, foreign_org, display_name="Ajeno")
    before = await _read_row(owner_url, foreign)
    client = make_client(org, admin)

    unknown = _rename(client, str(uuid.uuid4()), "Nuevo")
    cross = _rename(client, foreign, "Nuevo")
    malformed = client.put(
        "/users/not-a-uuid/display-name", json={"display_name": "Nuevo"}, headers=_BEARER
    )

    assert unknown.status_code == 404, f"unknown: {unknown.status_code}: {unknown.text}"
    assert cross.status_code == 404, f"cross-org: {cross.status_code}: {cross.text}"
    assert {k: v for k, v in cross.json().items() if k != "instance"} == {
        k: v for k, v in unknown.json().items() if k != "instance"
    }, "no existence oracle across organizations"
    assert "code" not in cross.json(), "a 404 carries no code"
    assert malformed.status_code == 422, f"malformed: {malformed.status_code}: {malformed.text}"
    assert await _read_row(owner_url, foreign) == before


# ---------------------------------------------------------------------------
# Audit
# ---------------------------------------------------------------------------


async def test_put_display_name_emits_one_renamed_audit_line_without_names(
    owner_url: str, make_client: _ClientFactory, audit: _Audit
) -> None:
    """spec api-endpoints §Scenario: un renombre efectivo emite una línea sin nombres.

    Exactly one INFO line on ``mobeats_kb.audit`` with the six keys, ``renamed``
    and the unchanged status on both sides; neither name nor the email in it. The
    probe proves "after the commit": when the line was emitted, another
    connection already saw the new name.
    """
    audit.start()
    probe = audit.attach_probe(owner_url)
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    email = f"ana.{uuid.uuid4().hex[:8]}@renombre.test"
    target = await _add_user(owner_url, org, display_name="Ana Viejo", email=email)
    client = make_client(org, admin)

    assert _rename(client, target, "Ana Nuevo").status_code == 200

    lines = audit.lines()
    assert len(lines) == 1, lines
    line = lines[0]
    assert " INFO mobeats_kb.audit " in line, line
    for secret in ("Ana Viejo", "Ana Nuevo", "Viejo", "Nuevo", email, "@"):
        assert secret not in line, f"the audit line MUST carry ids only, found {secret!r}: {line}"
    assert _audit_fields(line) == {
        "org_id": org.org_id,
        "actor_id": admin,
        "target_id": target,
        "action": "renamed",
        "before_status": "active",
        "after_status": "active",
    }
    assert probe.seen == ["Ana Nuevo"], f"the line MUST be emitted after the commit: {probe.seen}"


async def test_rejected_renames_emit_no_audit_line(
    owner_url: str, make_client: _ClientFactory, audit: _Audit
) -> None:
    """spec api-endpoints §Scenario: un renombre rechazado no se audita.

    403 (no key), 404 (unknown id) and 422 (blank body): no line. The control at
    the end — an effective rename — proves the capture sees a line when there is one.
    """
    audit.start()
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    member = await _add_user(owner_url, org)
    target = await _add_user(owner_url, org, display_name="Ana")

    forbidden = _rename(make_client(org, member, AccessProfile(is_admin=False)), target, "Otra")
    client = make_client(org, admin)
    unknown = _rename(client, str(uuid.uuid4()), "Otra")
    blank = _rename(client, target, "   ")

    assert (forbidden.status_code, unknown.status_code, blank.status_code) == (403, 404, 422)
    assert audit.lines() == [], "a rejected rename MUST NOT emit the audit line"

    assert _rename(client, target, "Otra").status_code == 200
    assert len(audit.lines()) == 1, "control: an effective rename IS audited"


# ---------------------------------------------------------------------------
# GET /me — the renamed user sees the new name with the token it already has
# ---------------------------------------------------------------------------


def _get_me(claims: Claims, *, app_url: str, identity_url: str, monkeypatch: Any) -> Any:
    """``GET /me`` against the REAL app with the REAL identity resolver.

    Same dance as ``test_identity_provisioning._get_me``: engine caches cleared
    before and after, so this test never poisons another one in the module.
    """
    from mobeats_kb.api.main import app
    from mobeats_kb.infrastructure.persistence.postgres.identity_session import (
        get_identity_engine,
        get_identity_sessionmaker,
    )
    from mobeats_kb.infrastructure.persistence.postgres.session import get_engine
    from tests.conftest import make_auth_override

    def _clear() -> None:
        get_engine.cache_clear()
        get_sessionmaker.cache_clear()
        get_identity_engine.cache_clear()
        get_identity_sessionmaker.cache_clear()
        get_identity_resolver.cache_clear()

    _clear()
    monkeypatch.setenv("APP_DATABASE_URL", app_url)
    monkeypatch.setenv("IDENTITY_DATABASE_URL", identity_url)
    saved = dict(app.dependency_overrides)
    app.dependency_overrides.clear()
    app.dependency_overrides[get_auth_port] = lambda: make_auth_override(claims)
    # `.clear()` keeps conftest's passthrough resolver (it survives clears on
    # purpose); only an explicit pop lets the REAL resolver answer.
    app.dependency_overrides.pop(get_identity_resolver, None)
    try:
        return TestClient(app, raise_server_exceptions=False).get(
            "/me", headers={"Authorization": "Bearer irrelevant"}
        )
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(saved)
        _clear()


async def test_get_me_reflects_a_rename_without_a_new_login(
    owner_url: str,
    app_url: str,
    identity_url: str,
    make_client: _ClientFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """spec identity-provisioning §Scenario: GET /me refleja el renombre sin un login nuevo.

    The SAME claims object — the same token — before and after: the identity is
    read from the database on every request, so the new name shows up on the very
    next ``GET /me``.
    """
    org = await _new_org(owner_url)
    admin = await _add_user(owner_url, org, is_admin=True)
    email = f"juan.{uuid.uuid4().hex[:8]}@renombre.test"
    target = await _add_user(owner_url, org, display_name="Juan Viejo", email=email)
    claims = Claims(
        sub=f"idp|{target}",
        org_id=org.org_id,
        project_ids=(),
        roles={},
        jti="jti-rename-me",
        exp=9_999_999_999,
        raw={"email": email, "sub": f"idp|{target}", "iat": int(time.time())},
    )

    first = _get_me(claims, app_url=app_url, identity_url=identity_url, monkeypatch=monkeypatch)
    assert first.status_code == 200, first.text
    assert first.json()["display_name"] == "Juan Viejo", "control: /me reads the row today"

    assert _rename(make_client(org, admin), target, "Juan Gómez").status_code == 200

    second = _get_me(claims, app_url=app_url, identity_url=identity_url, monkeypatch=monkeypatch)
    assert second.status_code == 200, second.text
    assert second.json()["display_name"] == "Juan Gómez"
