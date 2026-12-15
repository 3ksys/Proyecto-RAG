"""Integration tests: identity resolution, mobeats_identity role, D6 paths.

Spec: identity-provisioning
  §ciclo-de-vida-de-usuario-por-estado-y-busqueda-por-email
  §mobeats-identity-rol-de-lectura-pre-guc
  §get-me-resuelve-identidad-permisos-y-colecciones-desde-la-base
  §activacion-idempotente-de-usuario-pending-bajo-concurrencia
  §revocacion-por-estado-y-tokens-valid-from-reemplaza-blacklist
Design: §3 (insertion point), §4 (mobeats_identity role), §5 (revocation).

THESE TESTS DO NOT RUN WITHOUT DOCKER
--------------------------------------
Every fixture skips when the Docker daemon is unreachable; with
``KB_REQUIRE_INTEGRATION=1`` a skip is fatal (``tests/support/integration_gate.py``).
"""

from __future__ import annotations

import contextlib
import logging
import time
import uuid
from typing import TYPE_CHECKING, Any

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from mobeats_kb.infrastructure.persistence.postgres.identity_adapter import (
    PostgresIdentityAdapter,
)
from mobeats_kb.ports.identity_port import IdentityResolutionError
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator

    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential
_IDENTITY_USER = "mobeats_identity"
_IDENTITY_PASSWORD = "mobeats_identity_dev"  # noqa: S105 - throwaway test container credential

ORG_A = str(uuid.uuid4())

# `users.tokens_valid_from` is `NOT NULL DEFAULT now()`, so EVERY row carries a
# revocation floor and the resolver (RISK-003, fail-closed) rejects a token with
# no `iat` rather than skipping the comparison. Every resolve that is expected to
# SUCCEED therefore has to pass one — which is also what production does, since
# Cognito always emits `iat`. A far-future value keeps these tests independent of
# when the row was inserted.
_FRESH_IAT = 4_000_000_000


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def pg_container() -> Iterator[PostgresEndpoint]:
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name=_DB_NAME,
    ) as endpoint:
        run_alembic_upgrade(endpoint.owner_url())
        yield endpoint


@pytest.fixture(scope="module")
def owner_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.owner_url()


@pytest.fixture(scope="module")
def app_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.async_url(_APP_USER, _APP_PASSWORD)


@pytest.fixture(scope="module")
def identity_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.async_url(_IDENTITY_USER, _IDENTITY_PASSWORD)


@pytest.fixture(scope="module")
async def org(owner_engine_url: str) -> str:
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG_A}
        )
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
            {"id": ORG_A, "n": "Org A"},
        )
    await engine.dispose()
    return ORG_A


@pytest.fixture
async def owner_conn(owner_engine_url: str, org: str) -> AsyncIterator[AsyncConnection]:
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


@pytest.fixture
def identity_sessionmaker(
    identity_engine_url: str,
) -> async_sessionmaker[AsyncSession]:
    from sqlalchemy.ext.asyncio import async_sessionmaker

    engine = create_async_engine(identity_engine_url, poolclass=sa.pool.NullPool)
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest.fixture
def app_sessionmaker(app_engine_url: str) -> async_sessionmaker[AsyncSession]:
    from sqlalchemy.ext.asyncio import async_sessionmaker

    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest.fixture
def adapter(
    identity_sessionmaker: async_sessionmaker[AsyncSession],
    app_sessionmaker: async_sessionmaker[AsyncSession],
) -> PostgresIdentityAdapter:
    return PostgresIdentityAdapter(
        identity_sessionmaker=identity_sessionmaker, app_sessionmaker=app_sessionmaker
    )


@pytest.fixture
def self_service_enabled(monkeypatch: pytest.MonkeyPatch, org: str) -> None:
    """Point `PostgresIdentityAdapter`'s self-service feature gate at ``org`` (D1).

    Patches the NAME ``identity_adapter.get_settings`` directly rather than
    constructing a real ``Settings()`` with the session-token signer fully
    wired (real RSA keys, OIDC client secret, token endpoint): the OTHER three
    D1 preconditions (`google_workspace_hd`/`oidc_issuer`/`session_auth_enabled`)
    are Phase 3's own concern, already covered exhaustively by
    `test_settings_self_service.py`. Coupling every adapter-level provisioning
    test to a full boot-validated `Settings` would make them fail for reasons
    that have nothing to do with what THIS module tests — `resolve()`'s own
    control flow, not `Settings`'s cross-field validation.
    """
    from types import SimpleNamespace

    fake_settings = SimpleNamespace(self_service_org_id=org)
    monkeypatch.setattr(
        "mobeats_kb.infrastructure.persistence.postgres.identity_adapter.get_settings",
        lambda: fake_settings,
    )


async def _insert_user(
    owner_conn: AsyncConnection,
    *,
    org_id: str,
    email: str,
    status: str = "pending",
    idp_subject: str | None = None,
    tokens_valid_from: Any | None = None,
    display_name: str | None = None,
) -> str:
    user_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
    )
    params: dict[str, Any] = {
        "id": user_id,
        "org": org_id,
        "email": email,
        # Default unchanged for every pre-existing caller: the email's local part.
        # `display_name` is an explicit override so a test that cares about the
        # VALUE (not just its presence) can pin something the email cannot produce
        # by coincidence.
        "name": display_name if display_name is not None else email.split("@")[0],
        "status": status,
        "sub": idp_subject,
    }
    sql = (
        "INSERT INTO users (id, org_id, email, display_name, status, idp_subject"
        + (", tokens_valid_from" if tokens_valid_from is not None else "")
        + ") VALUES (:id, :org, :email, :name, :status, :sub"
        + (", :tvf" if tokens_valid_from is not None else "")
        + ")"
    )
    if tokens_valid_from is not None:
        params["tvf"] = tokens_valid_from
    await owner_conn.execute(sa.text(sql), params)
    await owner_conn.commit()
    return user_id


# ---------------------------------------------------------------------------
# D6: the four resolution paths
# ---------------------------------------------------------------------------


async def test_login_unknown_email_returns_401(adapter: PostgresIdentityAdapter, org: str) -> None:
    with pytest.raises(IdentityResolutionError):
        await adapter.resolve(email="nobody@example.com", sub="sub-x", iat=None)


async def test_login_pending_user_activates_and_stores_idp_subject(
    adapter: PostgresIdentityAdapter, owner_conn: AsyncConnection, org: str
) -> None:
    email = "pending@example.com"
    user_id = await _insert_user(owner_conn, org_id=org, email=email, status="pending")

    identity = await adapter.resolve(email=email, sub="sub-new", iat=_FRESH_IAT)
    assert identity.status == "active"
    assert identity.user_id == user_id

    row = (
        await owner_conn.execute(
            sa.text("SELECT status, idp_subject, activated_at FROM users WHERE id = :id"),
            {"id": user_id},
        )
    ).first()
    assert row is not None
    assert row.status == "active"
    assert row.idp_subject == "sub-new"
    assert row.activated_at is not None


async def test_login_inactive_user_returns_401(
    adapter: PostgresIdentityAdapter, owner_conn: AsyncConnection, org: str
) -> None:
    email = "inactive@example.com"
    await _insert_user(owner_conn, org_id=org, email=email, status="inactive", idp_subject="sub-i")
    with pytest.raises(IdentityResolutionError):
        await adapter.resolve(email=email, sub="sub-i", iat=None)


async def test_login_active_user_with_mismatched_subject_returns_401(
    adapter: PostgresIdentityAdapter, owner_conn: AsyncConnection, org: str
) -> None:
    email = "active-mismatch@example.com"
    await _insert_user(owner_conn, org_id=org, email=email, status="active", idp_subject="sub-A")
    with pytest.raises(IdentityResolutionError):
        await adapter.resolve(email=email, sub="sub-B", iat=None)


# ---------------------------------------------------------------------------
# mobeats_identity — the pre-GUC read role (R4)
# ---------------------------------------------------------------------------


async def test_mobeats_identity_sees_nothing_with_org_guc_set(
    identity_engine_url: str, owner_conn: AsyncConnection, org: str
) -> None:
    """``mobeats_identity`` sees 0 rows once ANY org GUC is set — R4/design §4.

    The GUC is set to an org that owns NO rows here on purpose, not to
    ``org`` itself: `users` also carries the pre-existing, TO-clause-less
    `tenant_isolation_users` policy (B2 migration), which is PERMISSIVE and
    therefore OR'd with `identity_lookup_users`. If the GUC matched an
    EXISTING row's org, that other policy — not this one — would explain a
    passing assertion, and the test would say nothing about
    `identity_lookup_users` specifically. A GUC that matches NOTHING makes
    both policies deny for the same, unambiguous reason: this role's window
    is closed the moment the GUC is non-empty, regardless of which org.
    """
    await _insert_user(owner_conn, org_id=org, email="visible-check@example.com")
    other_org = str(uuid.uuid4())

    # `set_config(..., true)` is SET LOCAL semantics: it only has an effect
    # inside an explicit transaction. `engine.begin()` (not bare `.connect()`)
    # is what keeps the SET and the SELECT in the SAME transaction — without
    # it Postgres warns and silently drops the GUC, and the SELECT would run
    # with no org GUC at all (a false pass for this negative test, not a
    # true one).
    engine = create_async_engine(identity_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": other_org}
            )
            rows = (await conn.execute(sa.text("SELECT id FROM users"))).all()
    finally:
        await engine.dispose()
    assert rows == []


async def test_mobeats_identity_with_a_matching_org_guc_sees_that_orgs_users(
    identity_engine_url: str, owner_conn: AsyncConnection, org: str
) -> None:
    """The TRUE property of the pair of policies — pinned, not wished for.

    The sibling test above deliberately uses an org that owns NO rows, so it says
    nothing about what happens when the GUC matches a REAL org. This one closes
    that gap, and the answer is not the tidy one: ``tenant_isolation_users`` is
    pre-existing (B2 migration), has NO ``TO`` clause, and is PERMISSIVE, so
    Postgres ORs it with ``identity_lookup_users``. The effective predicate for
    ``mobeats_identity`` over ``users`` is therefore

        ``org_id = current GUC``  **OR**  ``GUC IS NULL``

    — NOT "only when the GUC is unset". With the GUC pointing at a real org this
    role DOES see that org's rows.

    Not an exposure today (R1's judgement): the identity connection is a
    physically separate engine and ``_lookup`` runs with no GUC at all, and the
    six granted columns are a subset of what ``mobeats_app`` already reads. The
    reason this assertion exists is the NEXT change: if someone narrows
    ``identity_lookup_users`` believing that closes the window, this test shows
    them it does not — the other policy is what has to move.
    """
    await _insert_user(owner_conn, org_id=org, email="or-combination@example.com")

    engine = create_async_engine(identity_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org}
            )
            rows = (await conn.execute(sa.text("SELECT id, org_id FROM users"))).all()
    finally:
        await engine.dispose()

    assert rows, (
        "expected `mobeats_identity` to see this org's users through the OR'd, "
        "TO-clause-less `tenant_isolation_users` policy. An empty result means the "
        "policy set changed: re-read the migration's summary, which documents this "
        "OR combination as the real predicate."
    )
    assert {str(r.org_id) for r in rows} == {org}, (
        "the OR'd policy still scopes to the GUC's org — a row from another org "
        "here would be a genuine cross-tenant leak, not the documented combination"
    )


async def test_active_row_without_idp_subject_is_rejected_by_the_database(
    owner_conn: AsyncConnection, org: str
) -> None:
    """The DATABASE half of the RISK-001 defence: the bad state is unstorable.

    ``users_active_requires_idp_subject`` makes ``status = 'active'`` with
    ``idp_subject IS NULL`` impossible, so no future writer (the ``POST /users``
    of S3 among them) can create the row that used to resolve for ANY token
    subject. The code guard in ``identity_adapter.resolve`` is the other half;
    it is unit-tested with a hand-fed row precisely because this constraint
    stops the database from producing one.

    Both an INSERT and an UPDATE are checked: a CHECK constraint covers every
    write path, and asserting only the INSERT would leave "activate without
    recording a subject" untested.
    """
    from sqlalchemy.exc import IntegrityError

    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org}
    )

    with pytest.raises(IntegrityError, match="users_active_requires_idp_subject"):
        await owner_conn.execute(
            sa.text(
                "INSERT INTO users (id, org_id, email, display_name, status, idp_subject) "
                "VALUES (:id, :org, :email, :name, 'active', NULL)"
            ),
            {
                "id": str(uuid.uuid4()),
                "org": org,
                "email": "active-without-subject@example.com",
                "name": "no subject",
            },
        )
    await owner_conn.rollback()

    # UPDATE path: a pending row promoted to active without recording a subject.
    user_id = await _insert_user(
        owner_conn, org_id=org, email="promote-without-subject@example.com", status="pending"
    )
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org}
    )
    with pytest.raises(IntegrityError, match="users_active_requires_idp_subject"):
        await owner_conn.execute(
            sa.text("UPDATE users SET status = 'active' WHERE id = :id"), {"id": user_id}
        )
    await owner_conn.rollback()


async def test_mobeats_app_sees_nothing_without_org_guc(
    app_engine_url: str, owner_conn: AsyncConnection, org: str
) -> None:
    await _insert_user(owner_conn, org_id=org, email="app-role-check@example.com")

    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            rows = (await conn.execute(sa.text("SELECT id FROM users"))).all()
    finally:
        await engine.dispose()
    assert rows == []


async def test_mobeats_identity_grant_covers_exactly_seven_columns(
    owner_conn: AsyncConnection,
) -> None:
    """Exact-set boundary, same discipline as `test_conversations_migration.py`'s
    `_EXPECTED_COLUMNS`: an assertion this precise fails the moment a migration
    widens (or narrows) the GRANT, forcing whoever does it to come here and say
    so — which is the point, not friction to route around.

    RENAMED from `..._exactly_six_columns` (self-service-tekiio-provisioning
    Phase 1): `display_name` joined the GRANT, same pattern `email` used when
    it was added.

    This docstring used to say the old name was "not a spec-cited name". That
    was FALSE: it is cited at
    `openspec/changes/identity-authz-and-areas/specs/identity-provisioning/spec.md:130`,
    inside an UNARCHIVED requirement whose `THEN` pins the SIX-column set. The
    rename therefore left both a dangling citation and a live requirement that
    contradicts the shipped schema. Closed by a `## MODIFIED Requirements`
    entry in this change's `identity-provisioning` delta (seven columns, this
    test name) plus a supersession marker on the old scenario.

    What that requirement is actually protecting is not this test: a reader who
    restored the six-column MUST would run `REVOKE SELECT (display_name)` and
    break `GET /me`'s greeting.
    """
    rows = (
        await owner_conn.execute(
            sa.text(
                "SELECT column_name FROM information_schema.column_privileges "
                "WHERE grantee = 'mobeats_identity' AND table_name = 'users' "
                "AND privilege_type = 'SELECT'"
            )
        )
    ).all()
    columns = {r[0] for r in rows}
    assert columns == {
        "id",
        "org_id",
        "email",
        "status",
        "idp_subject",
        "tokens_valid_from",
        "display_name",
    }


# ---------------------------------------------------------------------------
# Concurrent pending activation (R2)
# ---------------------------------------------------------------------------


async def test_concurrent_pending_activation_with_two_distinct_subjects(
    identity_sessionmaker: async_sessionmaker[AsyncSession],
    app_sessionmaker: async_sessionmaker[AsyncSession],
    owner_conn: AsyncConnection,
    org: str,
) -> None:
    """TWO DISTINCT ``sub`` values racing on the same ``pending`` row (design R2).

    The risk R2 actually names is not two identical subjects — with the same
    ``sub`` the loser's re-read matches and the assertion is trivially true. It
    is two DIFFERENT subjects hitting one row: the failure mode to rule out is a
    ``UNIQUE (idp_subject)`` violation surfacing as a 500 instead of the clean
    401 the resolver is supposed to produce.

    Expected shape: EXACTLY ONE winner (activated, ``status == 'active'``) and
    exactly one loser rejected with ``IdentityResolutionError`` — which
    ``api/middleware/auth.py`` maps to 401. An ``IntegrityError`` /
    ``DBAPIError`` leaking out here is the 500 R2 warns about, so the assertion
    checks the exception TYPE, not merely that something was raised.
    """
    email = "concurrent@example.com"
    await _insert_user(owner_conn, org_id=org, email=email, status="pending")

    adapter_a = PostgresIdentityAdapter(identity_sessionmaker, app_sessionmaker)
    adapter_b = PostgresIdentityAdapter(identity_sessionmaker, app_sessionmaker)

    import asyncio

    results = await asyncio.gather(
        adapter_a.resolve(email=email, sub="sub-race-A", iat=_FRESH_IAT),
        adapter_b.resolve(email=email, sub="sub-race-B", iat=_FRESH_IAT),
        return_exceptions=True,
    )

    winners = [r for r in results if not isinstance(r, BaseException)]
    losers = [r for r in results if isinstance(r, BaseException)]

    assert len(winners) == 1, f"expected exactly one activation to win, got {results!r}"
    assert winners[0].status == "active"
    assert len(losers) == 1, f"expected exactly one clean rejection, got {results!r}"
    # The TYPE is the assertion: a clean 401-mapped rejection, not a database
    # error escaping as a 500.
    assert isinstance(losers[0], IdentityResolutionError), (
        f"the losing request must be rejected cleanly (-> 401), not fail with "
        f"{type(losers[0]).__name__}: {losers[0]!r}"
    )

    # And the row records the WINNER's subject — exactly one of the two, never a
    # half-written state.
    row = (
        await owner_conn.execute(
            sa.text("SELECT status, idp_subject FROM users WHERE email = :e"), {"e": email}
        )
    ).first()
    assert row is not None
    assert row.status == "active"
    assert row.idp_subject in {"sub-race-A", "sub-race-B"}


# ---------------------------------------------------------------------------
# tokens_valid_from — per-token revocation (design §5)
# ---------------------------------------------------------------------------


async def test_tokens_valid_from_invalidates_older_iat_tokens(
    adapter: PostgresIdentityAdapter, owner_conn: AsyncConnection, org: str
) -> None:
    email = "revoke-token@example.com"
    now = int(time.time())
    await _insert_user(
        owner_conn,
        org_id=org,
        email=email,
        status="active",
        idp_subject="sub-r",
    )
    await owner_conn.execute(
        sa.text("UPDATE users SET tokens_valid_from = to_timestamp(:t) WHERE email = :e"),
        {"t": now, "e": email},
    )
    await owner_conn.commit()

    with pytest.raises(IdentityResolutionError):
        await adapter.resolve(email=email, sub="sub-r", iat=now - 100)

    identity = await adapter.resolve(email=email, sub="sub-r", iat=now + 100)
    assert identity.status == "active"


async def test_deactivating_user_blocks_next_request_without_logout(
    adapter: PostgresIdentityAdapter, owner_conn: AsyncConnection, org: str
) -> None:
    email = "deactivate-me@example.com"
    await _insert_user(owner_conn, org_id=org, email=email, status="active", idp_subject="sub-d")
    identity = await adapter.resolve(email=email, sub="sub-d", iat=_FRESH_IAT)
    assert identity.status == "active"

    await owner_conn.execute(
        sa.text("UPDATE users SET status = 'inactive' WHERE email = :e"), {"e": email}
    )
    await owner_conn.commit()

    with pytest.raises(IdentityResolutionError):
        await adapter.resolve(email=email, sub="sub-d", iat=_FRESH_IAT)


# ---------------------------------------------------------------------------
# GET /me — resolves from the database, not the token (design §7 S1)
# ---------------------------------------------------------------------------


def _http_claims(*, email: str, sub: str) -> Any:
    """A ``Claims``-shaped mock carrying STALE token custom claims on purpose.

    ``org_id``/``project_ids``/``roles`` here deliberately do NOT match what
    the database will resolve — that mismatch is the whole point of
    ``test_get_me_reflects_database_grants_not_token_claims``: if `/me`
    echoed these instead of the DB-resolved values, the test would fail.
    """
    from mobeats_kb.ports.auth_port import Claims

    return Claims(
        sub=sub,
        org_id=str(uuid.uuid4()),  # stale — MUST be overwritten by resolution
        project_ids=("stale-project",),  # stale
        roles={"stale-project": "org_admin"},  # stale
        jti="jti-me-test",
        exp=9_999_999_999,
        raw={"email": email, "sub": sub, "iat": int(time.time())},
    )


async def test_get_me_reflects_database_access_not_token_claims(
    owner_conn: AsyncConnection,
    org: str,
    app_engine_url: str,
    identity_engine_url: str,
) -> None:
    from fastapi.testclient import TestClient

    from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
    from mobeats_kb.api.main import app
    from mobeats_kb.infrastructure.persistence.postgres.identity_session import (
        get_identity_engine,
        get_identity_sessionmaker,
    )
    from mobeats_kb.infrastructure.persistence.postgres.session import (
        get_engine,
        get_sessionmaker,
    )
    from tests.conftest import make_auth_override

    email = "me-endpoint@example.com"
    user_id = await _insert_user(
        owner_conn, org_id=org, email=email, status="active", idp_subject="sub-me"
    )
    # PR2b: el acceso se concede por el modelo nuevo. Una fila de `role_grants`
    # ya no la lee nadie —y la tabla se dropea en 2b.4— asi que el seed ata los
    # tres hechos que el resolver SI lee: el Nivel del usuario, la concesion de
    # ese Nivel sobre una `(area, sensibilidad)`, y la clasificacion de la
    # coleccion en esa misma `(area, sensibilidad)`.
    project_id = str(uuid.uuid4())
    area_id = str(uuid.uuid4())
    level_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org}
    )
    await owner_conn.execute(
        sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :org, :n)"),
        {"id": area_id, "org": org, "n": "Me Test Area"},
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO area_levels (id, org_id, area_id, level_number, alias) "
            "VALUES (:id, :org, :a, 2, :alias)"
        ),
        {"id": level_id, "org": org, "a": area_id, "alias": "Jefatura"},
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO collections (id, org_id, name, area_id, sensitivity) "
            "VALUES (:id, :org, :n, :a, 'restringido')"
        ),
        {"id": project_id, "org": org, "n": "Me Test Project", "a": area_id},
    )
    await owner_conn.execute(
        sa.text("UPDATE users SET level_id = :lvl WHERE id = :uid"),
        {"lvl": level_id, "uid": user_id},
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO level_area_access "
            "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
            "VALUES (:id, :org, 'level', :lvl, :a, 'restringido')"
        ),
        {"id": str(uuid.uuid4()), "org": org, "lvl": level_id, "a": area_id},
    )
    await owner_conn.commit()

    get_engine.cache_clear()
    get_sessionmaker.cache_clear()
    get_identity_engine.cache_clear()
    get_identity_sessionmaker.cache_clear()
    get_identity_resolver.cache_clear()

    import os

    os.environ["APP_DATABASE_URL"] = app_engine_url
    os.environ["IDENTITY_DATABASE_URL"] = identity_engine_url

    app.dependency_overrides[get_auth_port] = lambda: make_auth_override(
        _http_claims(email=email, sub="sub-me")
    )
    # This test wants the REAL PostgresIdentityAdapter, not the autouse
    # `_PassthroughIdentityResolver` default (tests/conftest.py) — that
    # default exists precisely so OTHER tests don't need to know identity
    # resolution exists; this one is the one that DOES care, so it removes
    # the default for its own duration.
    app.dependency_overrides.pop(get_identity_resolver, None)
    try:
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/me", headers={"Authorization": "Bearer irrelevant"})
    finally:
        app.dependency_overrides.pop(get_auth_port, None)
        get_engine.cache_clear()
        get_sessionmaker.cache_clear()
        get_identity_engine.cache_clear()
        get_identity_sessionmaker.cache_clear()
        get_identity_resolver.cache_clear()

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["org_id"] == org
    assert body["status"] == "active"
    # PR2b: `project_ids` y `roles` SALIERON del payload de `/me`
    # (`design.md:271`). Asercion sobre claves AUSENTES y no solo sobre las
    # presentes: un modelo que siguiera DECLARANDO los campos con `[]` y `{}`
    # transportaria el contrato viejo con valores vacios, y un cliente lo leeria
    # como "esta persona no tiene acceso a nada" en vez de como "este campo ya
    # no significa nada". Eso es exactamente lo que habria pasado tras el drop
    # de 2b.4 si se hubieran dejado.
    assert "project_ids" not in body, f"`project_ids` se retiro de /me: {body!r}"
    assert "roles" not in body, f"`roles` se retiro de /me: {body!r}"
    # Y el eje NUEVO si tiene que reflejar lo que la base dice: el Nivel
    # resuelto y la sensibilidad concedida sobre su area. Sin estas dos, el test
    # solo probaria que dos campos desaparecieron — no que su reemplazo funciona,
    # que es la mitad que importa.
    assert body["is_admin"] is False
    assert body["level"] is not None, f"el Nivel del sujeto no se resolvio: {body!r}"
    assert body["level"]["area_id"] == area_id
    assert body["level"]["level_number"] == 2
    assert body["level"]["alias"] == "Jefatura"
    assert body["area_access"] == [
        {
            "area_id": area_id,
            "area_name": "Me Test Area",
            "sensitivities": ["restringido"],
            # PR6-C: esta area ES la del Nivel del sujeto (`level.area_id ==
            # area_id`, verificado arriba), asi que `is_own_area` MUST ser True.
            "is_own_area": True,
        }
    ], f"el acceso resuelto no refleja la fila de `level_area_access`: {body!r}"
    # google-idp-and-backend-session: the DISPLAY source for the greeting and the
    # user menu. It has to come from the `users` ROW, because the session token the
    # backend signs carries no `email` at all (design D4) and its `sub` is
    # `users.id`. Without this the frontend's display-name chain fell through to
    # `sub` and greeted the person with an internal UUID — measured in dev on
    # 2026-08-28, and the reason this assertion exists rather than the field being
    # merely "nice to have".
    assert body["email"] == email


async def test_get_me_includes_display_name_from_the_database(
    owner_conn: AsyncConnection,
    org: str,
    app_engine_url: str,
    identity_engine_url: str,
) -> None:
    """Spec identity-provisioning §GET /me devuelve el display_name real.

    Same HTTP wiring as ``test_get_me_reflects_database_access_not_token_claims``
    right above, narrowed to the field Phase 1's migration GRANT exists to
    expose. ``display_name`` is set to something the email's local part could
    never coincidentally produce — same non-vacuity reasoning as that test's own
    ``email`` assertion — so a passing test proves the value came from the ROW.
    """
    from fastapi.testclient import TestClient

    from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
    from mobeats_kb.api.main import app
    from mobeats_kb.infrastructure.persistence.postgres.identity_session import (
        get_identity_engine,
        get_identity_sessionmaker,
    )
    from mobeats_kb.infrastructure.persistence.postgres.session import (
        get_engine,
        get_sessionmaker,
    )
    from tests.conftest import make_auth_override

    email = "display-name-endpoint@example.com"
    await _insert_user(
        owner_conn,
        org_id=org,
        email=email,
        status="active",
        idp_subject="sub-display-name-endpoint",
        display_name="Ada Lovelace",
    )

    get_engine.cache_clear()
    get_sessionmaker.cache_clear()
    get_identity_engine.cache_clear()
    get_identity_sessionmaker.cache_clear()
    get_identity_resolver.cache_clear()

    import os

    os.environ["APP_DATABASE_URL"] = app_engine_url
    os.environ["IDENTITY_DATABASE_URL"] = identity_engine_url

    app.dependency_overrides[get_auth_port] = lambda: make_auth_override(
        _http_claims(email=email, sub="sub-display-name-endpoint")
    )
    app.dependency_overrides.pop(get_identity_resolver, None)
    try:
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.get("/me", headers={"Authorization": "Bearer irrelevant"})
    finally:
        app.dependency_overrides.pop(get_auth_port, None)
        get_engine.cache_clear()
        get_sessionmaker.cache_clear()
        get_identity_engine.cache_clear()
        get_identity_sessionmaker.cache_clear()
        get_identity_resolver.cache_clear()

    assert resp.status_code == 200, resp.text
    assert resp.json()["display_name"] == "Ada Lovelace"


async def test_get_me_without_token_returns_401() -> None:
    from fastapi.testclient import TestClient

    from mobeats_kb.api.main import app

    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/me")
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# google-idp-and-backend-session B2: resolution by the app's OWN user id.
#
# Spec: identity-provisioning §resolucion-de-identidad-por-id-de-usuario
#
# The per-request path can no longer key on `email`: after the IdP flip the Bearer
# is a token the BACKEND signed, and it deliberately carries no email (design D4).
# It carries `sub` = users.id. So resolution splits in two moments: by email ONCE
# at login (where the IdP-verified email and subject exist), and by id on every
# request afterwards.
#
# That split also removes a write from the hot path. `resolve()` can UPDATE a
# `pending` row to `active`; today that can fire on any request. `resolve_by_user_id`
# must not write at all.
# ---------------------------------------------------------------------------


async def _seed_active_user_with_a_grant(
    owner_conn: AsyncConnection, org: str, email: str, sub: str
) -> str:
    """An `active` user holding one collection-scoped grant.

    A user with NO grants would make the equivalence test below vacuous: both
    resolutions would return empty permissions and the assertion would hold even if
    the two code paths computed grants differently.
    """
    user_id = await _insert_user(
        owner_conn, org_id=org, email=email, status="active", idp_subject=sub
    )
    project_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org}
    )
    await owner_conn.execute(
        sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n)"),
        {"id": project_id, "org": org, "n": f"Project for {email}"},
    )
    # PR2b (2b.4): el acceso se concede por el modelo nuevo. `role_grants` se
    # dropeo, y su reemplazo no es una fila sino tres hechos atados: el Nivel del
    # usuario, la concesion de ese Nivel sobre una `(area, sensibilidad)`, y la
    # clasificacion de la coleccion en esa MISMA pareja. Los tres tienen que
    # nombrar la misma area o el conjunto resuelto sale vacio.
    area_id = str(uuid.uuid4())
    level_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :org, :n)"),
        {"id": area_id, "org": org, "n": f"Area for {email}"},
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO area_levels (id, org_id, area_id, level_number) VALUES (:id, :org, :a, 1)"
        ),
        {"id": level_id, "org": org, "a": area_id},
    )
    await owner_conn.execute(
        sa.text("UPDATE collections SET area_id = :a, sensitivity = 'restringido' WHERE id = :id"),
        {"a": area_id, "id": project_id},
    )
    await owner_conn.execute(
        sa.text("UPDATE users SET level_id = :lvl WHERE id = :uid"),
        {"lvl": level_id, "uid": user_id},
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO level_area_access "
            "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
            "VALUES (:id, :org, 'level', :lvl, :a, 'restringido')"
        ),
        {"id": str(uuid.uuid4()), "org": org, "lvl": level_id, "a": area_id},
    )
    await owner_conn.commit()
    return user_id


async def test_resolve_by_user_id_matches_resolve_by_email(
    adapter: PostgresIdentityAdapter, owner_conn: AsyncConnection, org: str
) -> None:
    """The two paths MUST agree. This is the test that stops them diverging.

    Two code paths computing effective permissions independently is the class of
    defect nobody notices until somebody sees a collection that is not theirs.
    """
    sub = "sub-by-id-equivalence"
    email = "by-id-equivalence@example.com"
    user_id = await _seed_active_user_with_a_grant(owner_conn, org, email, sub)

    by_email = await adapter.resolve(email=email, sub=sub, iat=_FRESH_IAT)
    by_id = await adapter.resolve_by_user_id(user_id=user_id, iat=_FRESH_IAT)

    assert by_id.user_id == by_email.user_id
    assert by_id.org_id == by_email.org_id
    assert by_id.status == by_email.status
    assert by_id.email == by_email.email
    assert by_id.display_name == by_email.display_name
    # PR2b (2b.4): `project_ids`/`roles`/`org_role` salieron de
    # `ResolvedIdentity` con `role_grants`. Los dos caminos se comparan ahora por
    # el eje que SI resuelven: el `AccessProfile` completo.
    #
    # La comparacion del objeto ENTERO y no campo por campo es a proposito: un
    # campo nuevo en `AccessProfile` queda cubierto automaticamente, y la razon
    # por la que este test existe —que los dos caminos de resolucion no
    # divergan— se debilita cada vez que alguien agrega un campo y se olvida de
    # aserverarlo aca. `AccessProfile` es un dataclass frozen, asi que la
    # igualdad es estructural.
    assert by_id.access == by_email.access
    # NO es una comparacion de vacio contra vacio — la semilla concede una
    # coleccion, asi que el perfil tiene contenido. Sin esta mitad, la igualdad
    # de arriba pasaria igual con los dos perfiles vacios.
    assert by_id.access.collection_ids, (
        "la semilla concede una coleccion, asi que el conjunto resuelto NO puede estar "
        "vacio; con los dos lados vacios la igualdad de arriba no prueba nada"
    )
    assert by_id.access.level is not None, "la semilla asigna un Nivel al usuario"
    # Same non-vacuity reasoning applied to `email`, and it is not decorative: the
    # equality assertion above passes just as happily with BOTH sides empty. `email`
    # is the display source for GET /me and this by-id path is the one production
    # runs on every request, so an empty value here is exactly the regression it
    # exists to close — the UI greeting a person with their internal UUID — coming
    # back through the door a bare equality check leaves open.
    assert by_id.email == email
    # Same reasoning, for `display_name` (Phase 1's GRANT / Phase 2's thread-through):
    # `_seed_active_user_with_a_grant` -> `_insert_user` defaults `display_name` to
    # the email's local part, so this is a real, specific value — not a bare
    # not-None check that would pass on an empty string too.
    assert by_id.display_name == email.split("@")[0]


async def test_resolve_by_user_id_includes_display_name(
    adapter: PostgresIdentityAdapter, owner_conn: AsyncConnection, org: str
) -> None:
    """The per-request path also carries display_name, not only the login path.

    Spec identity-provisioning §el camino per-request también lo trae, no solo el
    login. A value the email's local part could not coincidentally produce, same
    non-vacuity reasoning as the equivalence test above.
    """
    user_id = await _insert_user(
        owner_conn,
        org_id=org,
        email="display-name-by-id@example.com",
        status="active",
        idp_subject="sub-display-name-by-id",
        display_name="Grace Hopper",
    )

    identity = await adapter.resolve_by_user_id(user_id=user_id, iat=_FRESH_IAT)

    assert identity.display_name == "Grace Hopper"


async def test_resolve_by_user_id_rejects_unknown_id_without_provisioning(
    adapter: PostgresIdentityAdapter, owner_conn: AsyncConnection, org: str
) -> None:
    """A deleted user leaves perfectly valid signed tokens in circulation.

    Spec `resolucion-de-identidad-por-id-de-usuario` (MODIFIED, self-service-
    tekiio-provisioning): the new capability elsewhere in this module could
    tempt a future "unify both paths" change. This path MUST NOT provision —
    unlike `resolve(email=...)`, a session token's `sub` proves nothing about
    a user that does not yet exist. The row-count assertion is the clause a
    bare `pytest.raises` would miss: an implementation that provisioned AND
    THEN raised for some other reason would still pass without it.
    """
    random_id = str(uuid.uuid4())
    with pytest.raises(IdentityResolutionError):
        await adapter.resolve_by_user_id(user_id=random_id, iat=_FRESH_IAT)

    row = (
        await owner_conn.execute(
            sa.text("SELECT count(*) AS n FROM users WHERE id = :id"), {"id": random_id}
        )
    ).first()
    assert row is not None
    assert row.n == 0, "resolve_by_user_id must never create a row as a side effect"


async def test_resolve_by_user_id_rejects_inactive_user(
    adapter: PostgresIdentityAdapter, owner_conn: AsyncConnection, org: str
) -> None:
    user_id = await _insert_user(
        owner_conn,
        org_id=org,
        email="inactive-by-id@example.com",
        status="inactive",
        idp_subject="sub-inactive-by-id",
    )

    with pytest.raises(IdentityResolutionError):
        await adapter.resolve_by_user_id(user_id=user_id, iat=_FRESH_IAT)


async def test_resolve_by_user_id_rejects_stale_iat(
    adapter: PostgresIdentityAdapter, owner_conn: AsyncConnection, org: str
) -> None:
    """PRD :122 — revocation must land on the NEXT request, without a logout."""
    user_id = await _seed_active_user_with_a_grant(
        owner_conn, org, "stale-iat-by-id@example.com", "sub-stale-by-id"
    )
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org}
    )
    await owner_conn.execute(
        sa.text("UPDATE users SET tokens_valid_from = now() WHERE id = :id"), {"id": user_id}
    )
    await owner_conn.commit()

    stale_iat = int(time.time()) - 3600
    with pytest.raises(IdentityResolutionError):
        await adapter.resolve_by_user_id(user_id=user_id, iat=stale_iat)


async def test_resolve_by_user_id_rejects_missing_iat(
    adapter: PostgresIdentityAdapter, owner_conn: AsyncConnection, org: str
) -> None:
    """Absent `iat` must REJECT, not skip the comparison.

    `tokens_valid_from` is NOT NULL DEFAULT now(), so a revocation floor always
    exists and `iat` is the only thing to compare it against. Treating "no iat" as
    "nothing to check" would make per-person revocation something a caller evades by
    omitting a claim.
    """
    user_id = await _seed_active_user_with_a_grant(
        owner_conn, org, "no-iat-by-id@example.com", "sub-no-iat-by-id"
    )

    with pytest.raises(IdentityResolutionError):
        await adapter.resolve_by_user_id(user_id=user_id, iat=None)


async def test_resolve_by_user_id_does_not_activate_pending(
    adapter: PostgresIdentityAdapter, owner_conn: AsyncConnection, org: str
) -> None:
    """A `pending` row must be rejected AND left untouched — no write on this path.

    Activating here would need an `idp_subject` this token does not carry, so the
    activation belongs to the login. The second assertion is the one that matters:
    without it, an implementation that activated the row and THEN raised would pass.
    """
    user_id = await _insert_user(
        owner_conn, org_id=org, email="pending-by-id@example.com", status="pending"
    )

    with pytest.raises(IdentityResolutionError):
        await adapter.resolve_by_user_id(user_id=user_id, iat=_FRESH_IAT)

    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org}
    )
    row = (
        await owner_conn.execute(
            sa.text("SELECT status, idp_subject FROM users WHERE id = :id"), {"id": user_id}
        )
    ).first()
    assert row is not None
    assert row.status == "pending", "resolve_by_user_id must not write"
    assert row.idp_subject is None, "resolve_by_user_id must not record a subject"


async def test_resolve_by_user_id_rejects_a_malformed_id_with_401_not_500(
    adapter: PostgresIdentityAdapter, org: str
) -> None:
    """A `sub` that is not a uuid must be a rejection, not a database error.

    `users.id` is a uuid column, so Postgres raises on the cast. This can only be
    reached through a token WE signed, which means either a bug on our side or a
    forged token — both belong on the 401 path, and neither should surface as a 500
    to the caller.

    Written because the guard was added without one: the implementation caught
    `DBAPIError` and nothing exercised it, so the catch could have been deleted (or
    never have worked) with the suite still green.
    """
    with pytest.raises(IdentityResolutionError):
        await adapter.resolve_by_user_id(user_id="not-a-uuid", iat=_FRESH_IAT)


def _adapter_on_a_schemaless_database(
    identity_engine_url: str, app_sessionmaker: async_sessionmaker[AsyncSession]
) -> tuple[PostgresIdentityAdapter, Any]:
    """An adapter whose identity connection REACHES a database that has no ``users``.

    The maintenance database on the same container: the connection succeeds (so
    this is NOT a connect-time failure, which asyncpg raises unwrapped and
    SQLAlchemy never turns into a ``DBAPIError``), and the lookup SELECT then
    fails server-side with 42P01 ``undefined_table``. That is the shape of every
    degraded-database failure that DOES reach the adapter's exception handling:
    a statement error on a live connection.
    """
    from sqlalchemy.ext.asyncio import async_sessionmaker as make_sessionmaker

    schemaless_url = identity_engine_url.rsplit("/", 1)[0] + "/postgres"
    engine = create_async_engine(schemaless_url, poolclass=sa.pool.NullPool)
    adapter = PostgresIdentityAdapter(
        identity_sessionmaker=make_sessionmaker(engine, expire_on_commit=False),
        app_sessionmaker=app_sessionmaker,
    )
    return adapter, engine


async def test_a_database_failure_on_the_per_request_lookup_is_not_a_401(
    identity_engine_url: str,
    app_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """A failing query is a 5xx. Only a malformed identifier is a 401.

    `_lookup_by_id` used to wrap the whole session in `except DBAPIError` and
    re-raise `IdentityResolutionError("user id is not a valid identifier")`.
    Measured against this driver: a statement timeout (57014), a connection
    terminated mid-statement (08003, i.e. a failover) and an insufficient
    privilege all arrive as `DBAPIError` — so all of them became a 401 whose
    only log line blamed the token.

    What that costs on THIS path: `resolve_by_user_id` runs on EVERY
    authenticated request, and the frontend clears the session on a 401. A
    degraded database therefore logged out the entire user base while
    `/health` (no DB probe) kept the pods Ready and the 5xx rate stayed flat.

    The fix is not a better classification after the fact — it is parsing the
    uuid in Python BEFORE the query, so the malformed case never needs the
    database and the database's own failures have nothing to be confused with.
    """
    from sqlalchemy.exc import DBAPIError

    adapter, engine = _adapter_on_a_schemaless_database(identity_engine_url, app_sessionmaker)
    try:
        with pytest.raises(DBAPIError) as excinfo:
            await adapter.resolve_by_user_id(user_id=str(uuid.uuid4()), iat=_FRESH_IAT)
        # 42P01 = undefined_table. Pinning it proves the failure reached the
        # caller as the DATABASE error it is, not as a rejection.
        assert getattr(excinfo.value.orig, "sqlstate", None) == "42P01"
    finally:
        await engine.dispose()


async def test_a_malformed_user_id_is_rejected_without_querying_the_database(
    identity_engine_url: str,
    app_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The uuid parse happens BEFORE the query — observable, not asserted by comment.

    Same adapter as the test above, pointed at a database where the lookup
    SELECT cannot succeed. If the malformed id still produces
    `IdentityResolutionError` rather than 42P01, the only possible explanation
    is that no query ran. That is what makes "a malformed `sub` never touches
    the database" a checked property instead of a claim in a docstring.
    """
    adapter, engine = _adapter_on_a_schemaless_database(identity_engine_url, app_sessionmaker)
    try:
        with pytest.raises(IdentityResolutionError):
            await adapter.resolve_by_user_id(user_id="not-a-uuid", iat=_FRESH_IAT)
    finally:
        await engine.dispose()


# ---------------------------------------------------------------------------
# self-service-tekiio-provisioning D1-D3: auto-provisioning on first login.
#
# Spec: identity-provisioning
#   §aprovisionamiento-self-service-en-el-primer-login
#   §el-piso-de-revocacion-de-un-usuario-nuevo-sale-del-token
#   §resolucion-de-identidad-por-id-de-usuario (MODIFIED — see the rename above)
# Design: D1 (control flow), D2 (clock-skew finding, CORRECTED severity), D3
#   (granted_via, no backfill).
# ---------------------------------------------------------------------------


def _generate_rsa_pair() -> tuple[str, str]:
    """A REAL RSA pair — only test 4.14 needs a genuine signer, so this stays local
    rather than importing `test_settings_session_token.py`'s module constants across
    test files. Generated once at import (RSA-2048 keygen is ~100 ms)."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")
    public = (
        key.public_key()
        .public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode("ascii")
    )
    return private, public


_PROVISION_PRIVATE_PEM, _PROVISION_PUBLIC_PEM = _generate_rsa_pair()


async def test_login_unknown_email_provisions_active_user_without_any_grant(
    adapter: PostgresIdentityAdapter,
    owner_conn: AsyncConnection,
    org: str,
    self_service_enabled: None,
) -> None:
    """Spec (MODIFIED): se aprovisiona activo y SIN ningun acceso.

    ``status='active'`` DIRECTLY, never `pending` (Decisión B): the subject was
    already verified by the crypto layer moments before `resolve()` is even
    called, so `pending` — "invited, not yet proven" — does not apply. Eso NO
    cambia.

    LO QUE CAMBIA ES EL GRANT, Y ES UN ARREGLO DE SEGURIDAD
    -------------------------------------------------------
    El default era ``scope_type='org'``, ``role='viewer'``, que expande
    DINAMICAMENTE a toda coleccion del org, incluidas las que todavia no
    existen. El propio spec declaraba que ese default era seguro SOLO hasta que
    existiera contenido restringido, y que "el disparador es la PRIMERA ingesta
    restringida, no una fecha". Este cambio ES ese disparador: la unidad 2a.1
    introduce ``collections.sensitivity``. Sin este arreglo, cada cuenta de
    Google Workspace del dominio permitido leeria ``Confidencial`` desde su
    primer request.

    El renombre del test no es cosmetico: el nombre viejo AFIRMABA que se crea
    un grant. Un test cuyo nombre miente es peor que uno ausente, porque se
    lee como cobertura de lo contrario.
    """
    email = "brand-new@tekiio.com.ar"
    sub = "google-sub-brand-new"

    identity = await adapter.resolve(
        email=email, sub=sub, iat=_FRESH_IAT, raw={"name": "Ada Lovelace"}
    )

    assert identity.status == "active"
    assert identity.email == email
    assert identity.display_name == "Ada Lovelace"
    assert identity.org_id == org
    # PR2b (2b.4): las aserciones sobre `org_role`/`project_ids`/`roles` salieron
    # con los campos. Lo que las reemplaza —y es mas fuerte, porque el eje viejo
    # ya no decidia nada— es que el UNICO eje que queda arranque vacio: sin
    # sujeto asignado no hay area, ni nivel, ni permisos nombrados.
    assert identity.access.is_admin is False
    assert identity.access.level is None
    assert identity.access.area_access == ()
    assert identity.access.platform_permissions == ()
    assert identity.access.admin_permissions == ()
    assert identity.access.collection_ids == ()

    row = (
        await owner_conn.execute(
            sa.text("SELECT status, idp_subject, display_name, org_id FROM users WHERE email = :e"),
            {"e": email},
        )
    ).first()
    assert row is not None
    assert row.status == "active"
    assert row.idp_subject == sub
    assert row.display_name == "Ada Lovelace"
    assert str(row.org_id) == org

    # CERO filas de grant. El eje viejo (`role_grants`) ya no existe —2b.4 lo
    # dropeo— asi que la asercion queda sobre el unico eje que hay: un usuario
    # sin sujeto no puede tener ninguna fila de `level_area_access`, porque esa
    # tabla se indexa por NIVEL y este usuario no tiene ninguno.

    # Y sin sujeto asignado en la propia fila de `users`: ni Area, ni Nivel, ni
    # marca de administrador. La friccion es deliberada — alguien tiene que
    # asignarle Area y Nivel (UC-R1), no un efecto de loguearse. Esa asignacion
    # NO se audita: `mobeats_kb.audit` cubre solo el cambio de TIPO (D8).
    subject = (
        await owner_conn.execute(
            sa.text("SELECT is_admin, level_id, subarea_id FROM users WHERE id = :uid"),
            {"uid": identity.user_id},
        )
    ).first()
    assert subject is not None
    assert subject.is_admin is False
    assert subject.level_id is None
    assert subject.subarea_id is None


async def test_provisioning_falls_back_to_email_local_part_when_name_claim_is_absent(
    adapter: PostgresIdentityAdapter,
    owner_conn: AsyncConnection,
    org: str,
    self_service_enabled: None,
) -> None:
    """Spec: sin claim name, display_name cae a la parte local del email."""
    email = "no-name-claim@tekiio.com.ar"

    identity = await adapter.resolve(email=email, sub="sub-no-name-claim", iat=_FRESH_IAT, raw={})

    assert identity.display_name == "no-name-claim"

    row = (
        await owner_conn.execute(
            sa.text("SELECT display_name FROM users WHERE email = :e"), {"e": email}
        )
    ).first()
    assert row is not None
    assert row.display_name == "no-name-claim"


async def test_self_service_user_does_not_see_collections_created_after_provisioning(
    adapter: PostgresIdentityAdapter,
    owner_conn: AsyncConnection,
    org: str,
    self_service_enabled: None,
) -> None:
    """Spec (MODIFIED): una collection creada DESPUES NO es visible para el usuario nuevo.

    ESTE TEST ES EL INVERSO EXACTO DEL QUE REEMPLAZA, Y ESA INVERSION ES EL PUNTO
    ------------------------------------------------------------------------------
    El mecanismo que antes demostraba por que el default dejaba de ser seguro
    —``scope_type='org'`` expandiendo DINAMICAMENTE via ``_ORG_COLLECTIONS_SQL``
    a toda coleccion del org, incluidas las futuras— ahora demuestra que ya no
    expande.

    MUST NOT borrarse. Es el UNICO test que prueba la propiedad de
    no-expansion; borrarlo dejaria el fail-open sin guardia, y el sintoma no
    seria un test rojo sino contenido ``Confidencial`` en la respuesta de un
    desconocido.

    La coleccion se crea CLASIFICADA (``restringido``), que es la unica forma
    de que el eje nuevo pudiera alcanzarla: una coleccion sin clasificar es
    inalcanzable por construccion, asi que probar la no-expansion contra una
    sin clasificar seria un test que no puede fallar.
    """
    email = "no-new-collections@tekiio.com.ar"
    identity = await adapter.resolve(
        email=email, sub="sub-no-new-collections", iat=_FRESH_IAT, raw={"name": "New Person"}
    )
    assert identity.access.collection_ids == (), "un usuario auto-aprovisionado arranca sin nada"

    area_id = str(uuid.uuid4())
    collection_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org}
    )
    await owner_conn.execute(
        sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :o, :n)"),
        {"id": area_id, "o": org, "n": f"Area post-provisioning {area_id[:8]}"},
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO collections (id, org_id, name, area_id, sensitivity) "
            "VALUES (:id, :org, :n, :a, 'restringido')"
        ),
        {"id": collection_id, "org": org, "n": "Created After Provisioning", "a": area_id},
    )
    await owner_conn.commit()

    resolved_again = await adapter.resolve_by_user_id(user_id=identity.user_id, iat=_FRESH_IAT)

    # PR2b: la asercion sobre el eje viejo (`project_ids`) salio con el campo.
    # Queda la del unico eje que resuelve algo, que es la que importaba.
    assert collection_id not in resolved_again.access.collection_ids
    assert resolved_again.access.area_access == ()
    # Y la consulta en modo General le devuelve 0 chunks sin error: el conjunto
    # vacio es un conjunto, no "sin filtro" (`general-query-scope`).
    assert resolved_again.access.collection_ids == ()


async def test_login_with_failed_crypto_checks_never_creates_a_user_row(
    owner_conn: AsyncConnection,
    org: str,
    app_engine_url: str,
    identity_engine_url: str,
    self_service_enabled: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Spec: un token que falla la verificación criptográfica nunca crea una fila.

    `resolve()` itself performs NO crypto checks — `hd`/`email_verified` are
    enforced by `OIDCAuthAdapter` BEFORE `POST /auth/session` ever calls
    `resolve()` (module docstring of `api/routers/auth.py`: exchange, THEN
    validate, THEN resolve). This is the ONLY place that invariant and
    provisioning actually meet, so it is exercised at the HTTP layer, with the
    REAL `PostgresIdentityAdapter` wired to the test database — a mocked
    resolver would prove nothing about whether provisioning is reachable.

    WHAT THIS ASSERTS, AND WHY IT CHANGED (4R finding)
    ---------------------------------------------------
    The original assertion counted rows `WHERE email = <a literal defined in
    this test>` — but that address never enters the request. The body carries
    `{code, code_verifier, redirect_uri}` and the verifier rejects before
    `resolve()` is reachable, so the count was 0 under ANY implementation,
    including one that provisions on crypto failure. It was the cited
    verification for a spec MUST ("HTTP 401 y CERO filas nuevas en `users`")
    and it could not fail.

    Two directly observable properties replace it:

    1. `resolve()` is NEVER CALLED. The real class method is wrapped (not
       replaced — the wrapper delegates), so the adapter stays fully wired to
       the real database and the counter observes the exact invariant: "no
       claim-consuming resolution happens before verification".
    2. The TOTAL number of `users` rows does not move. That is the spec's own
       wording, and unlike the email-keyed count it does not depend on knowing
       an address the request never carried — a row provisioned from whatever
       the unverified token held would still show up.
    """
    from fastapi.testclient import TestClient

    from mobeats_kb.api.dependencies import (
        get_code_exchange_port,
        get_identity_resolver,
        get_idp_token_verifier,
    )
    from mobeats_kb.api.main import app
    from mobeats_kb.infrastructure.adapters.auth.exceptions import AuthenticationError
    from mobeats_kb.infrastructure.persistence.postgres.identity_session import (
        get_identity_engine,
        get_identity_sessionmaker,
    )
    from mobeats_kb.infrastructure.persistence.postgres.session import (
        get_engine,
        get_sessionmaker,
    )

    # The REAL method, wrapped rather than replaced: if verification ever stops
    # gating this call, the counter moves and this test fails. A stub would have
    # thrown away the "real adapter, real DB" property the docstring defends.
    resolve_calls: list[str] = []
    real_resolve = PostgresIdentityAdapter.resolve

    async def _counting_resolve(
        self: PostgresIdentityAdapter,
        *,
        email: str,
        sub: str,
        iat: int | None,
        raw: dict[str, object] | None = None,
    ) -> Any:
        resolve_calls.append(email)
        return await real_resolve(self, email=email, sub=sub, iat=iat, raw=raw)

    monkeypatch.setattr(PostgresIdentityAdapter, "resolve", _counting_resolve)

    users_before = (
        await owner_conn.execute(sa.text("SELECT count(*) AS n FROM users"))
    ).scalar_one()

    class _RejectingVerifier:
        async def verify_token(self, token: str) -> Any:
            raise AuthenticationError("email_verified is false")

    class _FixedExchange:
        async def exchange(self, *, code: str, code_verifier: str, redirect_uri: str) -> str:
            return "irrelevant-id-token"

    get_engine.cache_clear()
    get_sessionmaker.cache_clear()
    get_identity_engine.cache_clear()
    get_identity_sessionmaker.cache_clear()
    get_identity_resolver.cache_clear()

    import os

    os.environ["APP_DATABASE_URL"] = app_engine_url
    os.environ["IDENTITY_DATABASE_URL"] = identity_engine_url

    app.dependency_overrides[get_code_exchange_port] = lambda: _FixedExchange()
    app.dependency_overrides[get_idp_token_verifier] = lambda: _RejectingVerifier()
    app.dependency_overrides.pop(get_identity_resolver, None)  # REAL adapter, real DB
    try:
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.post(
            "/auth/session",
            json={
                "code": "irrelevant-code",
                "code_verifier": "irrelevant-verifier",
                "redirect_uri": "https://rag-kb-dev.tekiio.mobeats.io/auth/callback",
            },
        )
    finally:
        app.dependency_overrides.pop(get_code_exchange_port, None)
        app.dependency_overrides.pop(get_idp_token_verifier, None)
        get_engine.cache_clear()
        get_sessionmaker.cache_clear()
        get_identity_engine.cache_clear()
        get_identity_sessionmaker.cache_clear()
        get_identity_resolver.cache_clear()

    assert resp.status_code == 401, resp.text

    # THE load-bearing assertion. `resolve()` consumes the token's claims and is
    # the only door to provisioning; reaching it at all means verification
    # stopped gating it.
    assert resolve_calls == [], (
        "resolve() ran on a token whose verification FAILED — provisioning is "
        f"reachable before the crypto layer. Calls: {resolve_calls!r}"
    )

    users_after = (
        await owner_conn.execute(sa.text("SELECT count(*) AS n FROM users"))
    ).scalar_one()
    assert users_after == users_before


async def test_post_auth_session_unauthorized_domain_returns_distinguishable_code(
    owner_conn: AsyncConnection,
    org: str,
    app_engine_url: str,
    identity_engine_url: str,
    self_service_enabled: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Spec: un dominio no configurado responde con el código distinguible
    (identity-provisioning, ADDED `el-retorno-de-google-distingue-dominio-no-
    autorizado-de-otras-fallas`).

    Same wiring as `test_login_with_failed_crypto_checks_never_creates_a_user_row`
    (fake verifier over the REAL `POST /auth/session` router + REAL
    `PostgresIdentityAdapter`) — `resolve()` MUST still never be called, and zero
    rows MUST still be created, because a domain rejection is a crypto-layer
    failure, same as any other. What this test ADDS is the discriminant: the
    Problem Detail body MUST carry `code == "unauthorized_domain"`, which is
    what `test_post_auth_session_generic_crypto_failure_keeps_callback_failed_code`
    (immediately below) proves does NOT happen for every other cause — the two
    tests are a discriminating PAIR by design (a change that made every
    AuthError return this code would pass this test alone and fail the other).
    """
    from fastapi.testclient import TestClient

    from mobeats_kb.api.dependencies import (
        get_code_exchange_port,
        get_identity_resolver,
        get_idp_token_verifier,
    )
    from mobeats_kb.api.main import app
    from mobeats_kb.infrastructure.adapters.auth.exceptions import AuthenticationError
    from mobeats_kb.infrastructure.persistence.postgres.identity_session import (
        get_identity_engine,
        get_identity_sessionmaker,
    )
    from mobeats_kb.infrastructure.persistence.postgres.session import (
        get_engine,
        get_sessionmaker,
    )

    resolve_calls: list[str] = []
    real_resolve = PostgresIdentityAdapter.resolve

    async def _counting_resolve(
        self: PostgresIdentityAdapter,
        *,
        email: str,
        sub: str,
        iat: int | None,
        raw: dict[str, object] | None = None,
    ) -> Any:
        resolve_calls.append(email)
        return await real_resolve(self, email=email, sub=sub, iat=iat, raw=raw)

    monkeypatch.setattr(PostgresIdentityAdapter, "resolve", _counting_resolve)

    users_before = (
        await owner_conn.execute(sa.text("SELECT count(*) AS n FROM users"))
    ).scalar_one()

    class _RejectingVerifier:
        async def verify_token(self, token: str) -> Any:
            raise AuthenticationError(
                "hd does not match the configured Workspace domain",
                code="unauthorized_domain",
            )

    class _FixedExchange:
        async def exchange(self, *, code: str, code_verifier: str, redirect_uri: str) -> str:
            return "irrelevant-id-token"

    get_engine.cache_clear()
    get_sessionmaker.cache_clear()
    get_identity_engine.cache_clear()
    get_identity_sessionmaker.cache_clear()
    get_identity_resolver.cache_clear()

    import os

    os.environ["APP_DATABASE_URL"] = app_engine_url
    os.environ["IDENTITY_DATABASE_URL"] = identity_engine_url

    app.dependency_overrides[get_code_exchange_port] = lambda: _FixedExchange()
    app.dependency_overrides[get_idp_token_verifier] = lambda: _RejectingVerifier()
    app.dependency_overrides.pop(get_identity_resolver, None)  # REAL adapter, real DB
    try:
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.post(
            "/auth/session",
            json={
                "code": "irrelevant-code",
                "code_verifier": "irrelevant-verifier",
                "redirect_uri": "https://rag-kb-dev.tekiio.mobeats.io/auth/callback",
            },
        )
    finally:
        app.dependency_overrides.pop(get_code_exchange_port, None)
        app.dependency_overrides.pop(get_idp_token_verifier, None)
        get_engine.cache_clear()
        get_sessionmaker.cache_clear()
        get_identity_engine.cache_clear()
        get_identity_sessionmaker.cache_clear()
        get_identity_resolver.cache_clear()

    assert resp.status_code == 401, resp.text
    assert resp.json().get("code") == "unauthorized_domain", resp.text

    assert resolve_calls == [], (
        "resolve() ran on a token whose verification FAILED — provisioning is "
        f"reachable before the crypto layer. Calls: {resolve_calls!r}"
    )

    users_after = (
        await owner_conn.execute(sa.text("SELECT count(*) AS n FROM users"))
    ).scalar_one()
    assert users_after == users_before


async def test_post_auth_session_generic_crypto_failure_keeps_callback_failed_code(
    app_engine_url: str,
    identity_engine_url: str,
    self_service_enabled: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Spec: las otras causas de rechazo siguen respondiendo el código genérico
    (identity-provisioning, mismo requirement ADDED que el test anterior).

    THE TRAP this pair exists to catch: an implementation that made every
    AuthError carry `code="unauthorized_domain"` would pass the sibling test
    and pass THIS one too unless it specifically asserts the code is ABSENT
    (not just "not unauthorized_domain" — `code` must be missing from the body
    entirely, same "absent, never null" contract `_problem_response` already
    enforces for every OTHER generic 401).
    """
    from fastapi.testclient import TestClient

    from mobeats_kb.api.dependencies import (
        get_code_exchange_port,
        get_identity_resolver,
        get_idp_token_verifier,
    )
    from mobeats_kb.api.main import app
    from mobeats_kb.infrastructure.adapters.auth.exceptions import AuthenticationError
    from mobeats_kb.infrastructure.persistence.postgres.identity_session import (
        get_identity_engine,
        get_identity_sessionmaker,
    )
    from mobeats_kb.infrastructure.persistence.postgres.session import (
        get_engine,
        get_sessionmaker,
    )

    class _RejectingVerifier:
        async def verify_token(self, token: str) -> Any:
            # Correct domain, but email_verified is false — a generic crypto
            # failure, NOT the domain-mismatch branch.
            raise AuthenticationError("email_verified is false")

    class _FixedExchange:
        async def exchange(self, *, code: str, code_verifier: str, redirect_uri: str) -> str:
            return "irrelevant-id-token"

    get_engine.cache_clear()
    get_sessionmaker.cache_clear()
    get_identity_engine.cache_clear()
    get_identity_sessionmaker.cache_clear()
    get_identity_resolver.cache_clear()

    import os

    os.environ["APP_DATABASE_URL"] = app_engine_url
    os.environ["IDENTITY_DATABASE_URL"] = identity_engine_url

    app.dependency_overrides[get_code_exchange_port] = lambda: _FixedExchange()
    app.dependency_overrides[get_idp_token_verifier] = lambda: _RejectingVerifier()
    app.dependency_overrides.pop(get_identity_resolver, None)  # REAL adapter, real DB
    try:
        client = TestClient(app, raise_server_exceptions=False)
        resp = client.post(
            "/auth/session",
            json={
                "code": "irrelevant-code",
                "code_verifier": "irrelevant-verifier",
                "redirect_uri": "https://rag-kb-dev.tekiio.mobeats.io/auth/callback",
            },
        )
    finally:
        app.dependency_overrides.pop(get_code_exchange_port, None)
        app.dependency_overrides.pop(get_idp_token_verifier, None)
        get_engine.cache_clear()
        get_sessionmaker.cache_clear()
        get_identity_engine.cache_clear()
        get_identity_sessionmaker.cache_clear()
        get_identity_resolver.cache_clear()

    assert resp.status_code == 401, resp.text
    body = resp.json()
    assert "code" not in body, (
        f"a generic crypto failure MUST NOT carry a `code` extension member: {body!r}"
    )


async def test_concurrent_first_logins_for_the_same_new_email_create_exactly_one_user(
    adapter: PostgresIdentityAdapter,
    owner_conn: AsyncConnection,
    org: str,
    self_service_enabled: None,
) -> None:
    """Spec: dos primeros logins concurrentes para el mismo email producen una sola fila.

    Same email, same sub (spec's exact scenario) — the loser's retry re-reads
    and finds the SAME subject already recorded, converging cleanly through
    `_resolve_existing`'s existing subject-match branch. Same style as the
    pre-existing `test_concurrent_pending_activation_with_two_distinct_subjects`:
    real concurrency via `asyncio.gather`, asserting the outcome INVARIANT
    rather than forcing a specific winner.
    """
    import asyncio

    email = "race-same-new-email@tekiio.com.ar"
    sub = "sub-race-same-new-email"

    results = await asyncio.gather(
        adapter.resolve(email=email, sub=sub, iat=_FRESH_IAT, raw={"name": "Racer"}),
        adapter.resolve(email=email, sub=sub, iat=_FRESH_IAT, raw={"name": "Racer"}),
        return_exceptions=True,
    )

    for result in results:
        assert not isinstance(result, BaseException), (
            f"neither concurrent first login may fail (no 500): {results!r}"
        )

    row = (
        await owner_conn.execute(
            sa.text("SELECT count(*) AS n FROM users WHERE email = :e"), {"e": email}
        )
    ).first()
    assert row is not None
    assert row.n == 1

    # La asercion sobre grants se REAPUNTA al unico eje que queda (2b.4 dropeo
    # `role_grants`). Sigue siendo util por la misma razon que antes: si la
    # recuperacion de la carrera empezara a escribir un grant, esto lo detecta.
    # Y sigue siendo CERO, no una: el aprovisionamiento self-service no concede
    # nada (2a.6), asi que exigir exactamente una probaria lo contrario del
    # comportamiento vigente.
    assert (
        await owner_conn.execute(
            sa.text(
                "SELECT count(*) FROM level_area_access laa "
                "JOIN users u ON u.level_id = laa.subject_level_id "
                "WHERE u.email = :e"
            ),
            {"e": email},
        )
    ).scalar_one() == 0


async def test_provisioning_race_against_a_concurrently_admin_created_pending_row_activates_it(
    adapter: PostgresIdentityAdapter,
    owner_conn: AsyncConnection,
    owner_engine_url: str,
    org: str,
    self_service_enabled: None,
) -> None:
    """Spec: la carrera contra una fila pending creada por un admin activa esa fila.

    Deterministic, not timing-dependent: the admin's INSERT is issued but
    deliberately left UNCOMMITTED on its own connection, which holds the
    `users.email` UNIQUE index lock. Self-service's own provisioning INSERT
    (started concurrently) is then forced to wait on that lock and, once the
    admin connection commits, fails the uniqueness check for real — driving
    `_provision`'s `IntegrityError` recovery down the SAME path
    `_activate_pending` already uses, reused verbatim (design D1), not
    reimplemented for this second caller.
    """
    import asyncio

    email = "admin-race-pending@tekiio.com.ar"
    sub = "sub-admin-race-pending"
    admin_user_id = str(uuid.uuid4())

    # El admin no crea una fila pelada: le ASIGNA un sujeto (Area+Nivel), que
    # es lo que UC-R1 hace de verdad. Sin sujeto asignado, la asercion de
    # abajo —"el sujeto sobrevive"— no tendria nada que observar y pasaria
    # sola.
    area_id, level_id = str(uuid.uuid4()), str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org}
    )
    await owner_conn.execute(
        sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :o, :n)"),
        {"id": area_id, "o": org, "n": f"Area admin-race {area_id[:8]}"},
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO area_levels (id, org_id, area_id, level_number) VALUES (:id, :o, :a, 2)"
        ),
        {"id": level_id, "o": org, "a": area_id},
    )
    await owner_conn.commit()

    admin_engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with admin_engine.connect() as admin_conn:
            await admin_conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org}
            )
            await admin_conn.execute(
                sa.text(
                    "INSERT INTO users (id, org_id, email, display_name, status, level_id) "
                    "VALUES (:id, :org, :email, :name, 'pending', :lvl)"
                ),
                {
                    "id": admin_user_id,
                    "org": org,
                    "email": email,
                    "name": email.split("@")[0],
                    "lvl": level_id,
                },
            )
            # Deliberately NOT committed yet.
            provision_task = asyncio.create_task(
                adapter.resolve(
                    email=email, sub=sub, iat=_FRESH_IAT, raw={"name": "Self Service Person"}
                )
            )
            await asyncio.sleep(0.3)
            await admin_conn.commit()

            identity = await provision_task
    finally:
        await admin_engine.dispose()

    assert identity.status == "active"
    assert identity.user_id == admin_user_id

    row = (
        await owner_conn.execute(
            sa.text("SELECT status, idp_subject, level_id, is_admin FROM users WHERE email = :e"),
            {"e": email},
        )
    ).first()
    assert row is not None
    assert row.status == "active"
    assert row.idp_subject == sub

    count = (
        await owner_conn.execute(
            sa.text("SELECT count(*) AS n FROM users WHERE email = :e"), {"e": email}
        )
    ).first()
    assert count is not None
    assert count.n == 1

    # Spec (MODIFIED): el sujeto que el admin le asigno SE CONSERVA. El camino
    # self-service MUST NOT sobreescribirlo con el default vacio — pisarlo
    # dejaria a la persona sin acceso justo despues de que un admin se lo
    # configuro, y el sintoma seria "se me borro la configuracion al loguearme".
    assert str(row.level_id) == level_id
    assert row.is_admin is False
    assert identity.access.level is not None
    assert identity.access.level.level_number == 2
    assert identity.access.level.area_id == area_id


async def test_provisioned_user_revocation_floor_comes_from_token_iat(
    adapter: PostgresIdentityAdapter,
    owner_conn: AsyncConnection,
    org: str,
    self_service_enabled: None,
) -> None:
    """Spec: el piso de un usuario nuevo se deriva del iat, no del reloj de la base.

    Uses a value the transaction's `now()` could not coincidentally produce —
    a fixed instant clearly outside "whenever this test happened to run" —
    which is what makes this a check on the VALUE, not merely NOT NULL.
    """
    email = "floor-from-iat@tekiio.com.ar"
    iat = 4_100_000_000  # ~2099 — nowhere near "now" by any real clock

    await adapter.resolve(
        email=email, sub="sub-floor-from-iat", iat=iat, raw={"name": "Floor Person"}
    )

    row = (
        await owner_conn.execute(
            sa.text(
                "SELECT extract(epoch from tokens_valid_from)::bigint AS tvf "
                "FROM users WHERE email = :e"
            ),
            {"e": email},
        )
    ).first()
    assert row is not None
    assert row.tvf == iat, "tokens_valid_from must equal to_timestamp(iat) exactly, not now()"


async def test_provisioned_user_survives_database_clock_ahead_of_app_clock(
    monkeypatch: pytest.MonkeyPatch,
    adapter: PostgresIdentityAdapter,
    owner_conn: AsyncConnection,
    org: str,
    self_service_enabled: None,
) -> None:
    """Spec: con el reloj de la base adelantado, la primera sesión sigue funcionando.

    The ONLY test that proves the corrected D2 finding, not the refuted one.
    Technique: `time.time()` is monkeypatched PROCESS-WIDE to read `_SKEW_SECONDS`
    behind real wall-clock, for BOTH the value this test passes as the token's
    `iat` (playing Google's verified claim) AND `issue()`'s own internal call —
    so they end up EQUAL, by construction. Postgres's REAL `now()` is never
    touched and stays genuinely current throughout, which is the point: under
    the OLD `DEFAULT now()` code this would have produced a floor `_SKEW_SECONDS`
    AHEAD of the session's own `iat` — the exact rejection D2 describes. Under
    the fix (`tokens_valid_from=to_timestamp(:iat)`), the floor and the
    session's `iat` are the SAME value, so the guard cannot fire regardless of
    what Postgres's clock reads.
    """
    import time as time_module

    _SKEW_SECONDS = 5
    skewed_now = int(time_module.time()) - _SKEW_SECONDS
    monkeypatch.setattr(time_module, "time", lambda: float(skewed_now))

    email = "clock-skew-survivor@tekiio.com.ar"
    sub = "sub-clock-skew-survivor"

    identity = await adapter.resolve(
        email=email, sub=sub, iat=int(time_module.time()), raw={"name": "Survivor"}
    )

    from jose import jwt

    from mobeats_kb.infrastructure.adapters.auth.session_token_adapter import (
        RS256SessionTokenAdapter,
    )

    issuer = RS256SessionTokenAdapter(
        private_key_pem=_PROVISION_PRIVATE_PEM,
        signing_kid="kid-clock-skew-test",
        verification_keys={"kid-clock-skew-test": _PROVISION_PUBLIC_PEM},
        issuer="https://api.kb.test",
        audience="mobeats-kb-api",
        ttl_seconds=28800,
    )
    issued = issuer.issue(user_id=identity.user_id)
    session_iat = int(jwt.get_unverified_claims(issued.token)["iat"])
    # Sanity: confirms the monkeypatch actually reached `issue()`'s own clock —
    # without this, a passing test downstream would prove nothing about D2.
    assert session_iat == skewed_now

    resolved_again = await adapter.resolve_by_user_id(user_id=identity.user_id, iat=session_iat)
    assert resolved_again.status == "active"


async def test_provisioning_refuses_a_token_without_iat(
    adapter: PostgresIdentityAdapter,
    owner_conn: AsyncConnection,
    org: str,
    self_service_enabled: None,
) -> None:
    """Spec: sin iat no se aprovisiona.

    Accepting a missing `iat` here would leave the new user's revocation floor
    at the mercy of `DEFAULT now()` — precisely the two-clocks dependency D2's
    fix removes. Refusing outright is the only option that keeps that property.
    """
    email = "no-iat-provision@tekiio.com.ar"

    with pytest.raises(IdentityResolutionError):
        await adapter.resolve(
            email=email, sub="sub-no-iat-provision", iat=None, raw={"name": "Nobody"}
        )

    row = (
        await owner_conn.execute(
            sa.text("SELECT count(*) AS n FROM users WHERE email = :e"), {"e": email}
        )
    ).first()
    assert row is not None
    assert row.n == 0


@pytest.mark.parametrize("blank_email", ["", "   ", "\t"])
async def test_a_token_with_no_email_claim_is_refused_and_provisions_nothing(
    adapter: PostgresIdentityAdapter,
    owner_conn: AsyncConnection,
    org: str,
    self_service_enabled: None,
    blank_email: str,
) -> None:
    """An absent `email` claim is a refusal, not a user whose email is ''.

    The premise is verified, not assumed: `_REQUIRED_STANDARD_CLAIMS` is
    `("exp", "iss", "aud", "sub")` — `email` is NOT required at the crypto
    layer — and `_require_email_verified` only checks that `email_verified` is
    truthy. `auth.py` then does `str(claims.raw.get("email", ""))`, so an absent
    claim arrives here as `""`.

    Before this guard, `_provision`'s only validation was `iat is None`:
    `display_name` fell back to `email.split("@", 1)[0]` = `""`, and
    `users.email NOT NULL UNIQUE` / `display_name NOT NULL` are both satisfied
    by `''`, so a PERMANENT account was created under the empty email.

    The second order is what makes it unrecoverable: a second such login
    collides on the `''` unique index, the race recovery finds that row
    `active` with a DIFFERENT `idp_subject`, and the person is 401 forever with
    no lever to fix it. That is why the refusal lives in `resolve()` rather
    than in `_provision`: it has to cover the LOOKUP by `''` too, not only the
    INSERT.
    """
    with pytest.raises(IdentityResolutionError) as excinfo:
        await adapter.resolve(
            email=blank_email,
            sub="sub-no-email-claim",
            iat=_FRESH_IAT,
            raw={"email_verified": True, "name": "No Email Person"},
        )

    # The message has to NAME the missing claim: this rejection is the only
    # evidence an operator gets, and "access_check_failed" would send them
    # looking for a missing `users` row that was never the problem.
    assert "email" in str(excinfo.value)

    count = (
        await owner_conn.execute(
            sa.text("SELECT count(*) AS n FROM users WHERE email = :e OR trim(email) = ''"),
            {"e": blank_email},
        )
    ).first()
    assert count is not None
    assert count.n == 0


async def test_a_self_service_org_that_names_no_org_row_is_not_swallowed_as_a_race(
    adapter: PostgresIdentityAdapter,
    owner_conn: AsyncConnection,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A NON-unique IntegrityError is a misconfiguration, never the first-login race.

    `SELF_SERVICE_ORG_ID` is validated as a UUID at boot but its EXISTENCE is
    not (`settings.py`'s own docstring declines to check it, on the stated
    grounds that a bad value "would fail the provisioning INSERT at the FIRST
    self-service login"). `users.org_id` is `NOT NULL REFERENCES orgs(id)`
    (`20260603_0001:73`), so a well-formed UUID that names no org row violates
    that FK — SQLSTATE 23503, which SQLAlchemy's asyncpg dialect surfaces as
    `IntegrityError`, the SAME class as the 23505 unique violation the race
    recovery exists for.

    A blanket `except IntegrityError` therefore made the two indistinguishable:
    recovery re-ran `_resolve_existing`, found no row, and returned
    `access_check_failed` — byte-identical to the feature being OFF. The
    operator's evidence for "self-service is misconfigured" and for
    "self-service is disabled" was the same 401.

    Two properties, both required: the FK violation PROPAGATES (not a 401), and
    it is LOGGED naming the setting, because this module carried no logger at
    all and an unmapped error on an auth path reaches the browser as an opaque
    CORS failure (`_activate_pending`'s docstring documents why).
    """
    import logging
    from types import SimpleNamespace

    from sqlalchemy.exc import IntegrityError

    ghost_org = str(uuid.uuid4())
    monkeypatch.setattr(
        "mobeats_kb.infrastructure.persistence.postgres.identity_adapter.get_settings",
        lambda: SimpleNamespace(self_service_org_id=ghost_org),
    )

    email = "ghost-org-provision@tekiio.com.ar"

    with caplog.at_level(logging.ERROR), pytest.raises(IntegrityError) as excinfo:
        await adapter.resolve(
            email=email, sub="sub-ghost-org", iat=_FRESH_IAT, raw={"name": "Ghost Org"}
        )

    # 23503 = foreign_key_violation. Pinning the CODE is what makes this test
    # about the discrimination rather than about "some IntegrityError happened":
    # 23505 (unique_violation) is the one that MUST still be recovered, and the
    # two arrive as the same Python class.
    assert getattr(excinfo.value.orig, "sqlstate", None) == "23503"

    assert any("SELF_SERVICE_ORG_ID" in record.getMessage() for record in caplog.records), [
        record.getMessage() for record in caplog.records
    ]

    count = (
        await owner_conn.execute(
            sa.text("SELECT count(*) AS n FROM users WHERE email = :e"), {"e": email}
        )
    ).first()
    assert count is not None
    assert count.n == 0


# ---------------------------------------------------------------------------
# areas-niveles-proyectos-mvp1 — unidad 2a.4: el MeResponse del modelo nuevo.
#
# Spec: level-access-grants §la-resolucion-de-accesos-viaja-en-la-respuesta-de-identidad
# Reconciliacion D7: el CONJUNTO de colecciones existe y es lo que filtra el
# retrieval, pero NO viaja en el payload. Con ~100 areas serian 300 UUID por
# usuario para un cliente que elige un AREA o el modo General y nunca una
# coleccion. Lo que viaja son las areas con acceso, dispersas: la ausencia es
# ausencia tambien en el cable.
# ---------------------------------------------------------------------------


async def _seed_area_level_and_folders(
    owner_conn: AsyncConnection, org_id: str, area_name: str
) -> tuple[str, str, dict[str, str]]:
    """Crear un area con su Nivel 1 y sus 3 carpetas. Devuelve (area, level, carpetas)."""
    area_id, level_id = str(uuid.uuid4()), str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
    )
    await owner_conn.execute(
        sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :o, :n)"),
        {"id": area_id, "o": org_id, "n": area_name},
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO area_levels (id, org_id, area_id, level_number) VALUES (:id, :o, :a, 1)"
        ),
        {"id": level_id, "o": org_id, "a": area_id},
    )
    folders: dict[str, str] = {}
    for sensitivity in ("publico_interno", "restringido", "confidencial"):
        collection_id = str(uuid.uuid4())
        folders[sensitivity] = collection_id
        await owner_conn.execute(
            sa.text(
                "INSERT INTO collections (id, org_id, name, area_id, sensitivity) "
                "VALUES (:id, :o, :n, :a, :s)"
            ),
            {
                "id": collection_id,
                "o": org_id,
                "n": f"{area_name} / {sensitivity}",
                "a": area_id,
                "s": sensitivity,
            },
        )
    return area_id, level_id, folders


async def _get_me(
    *, email: str, sub: str, app_engine_url: str, identity_engine_url: str
) -> dict[str, Any]:
    """``GET /me`` contra la app REAL con el adapter REAL. Devuelve el body.

    Extraida porque las tres pruebas de 2a.4 necesitan exactamente la misma
    danza de overrides, y copiarla seria copiar tambien la parte facil de
    olvidar: limpiar las caches de engine en el ``finally``. Un test que
    olvide ese finally envenena a TODOS los que corran despues en el modulo.
    """
    import os

    from fastapi.testclient import TestClient

    from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
    from mobeats_kb.api.main import app
    from mobeats_kb.infrastructure.persistence.postgres.identity_session import (
        get_identity_engine,
        get_identity_sessionmaker,
    )
    from mobeats_kb.infrastructure.persistence.postgres.session import (
        get_engine,
        get_sessionmaker,
    )
    from tests.conftest import make_auth_override

    def _clear() -> None:
        get_engine.cache_clear()
        get_sessionmaker.cache_clear()
        get_identity_engine.cache_clear()
        get_identity_sessionmaker.cache_clear()
        get_identity_resolver.cache_clear()

    _clear()
    os.environ["APP_DATABASE_URL"] = app_engine_url
    os.environ["IDENTITY_DATABASE_URL"] = identity_engine_url
    app.dependency_overrides[get_auth_port] = lambda: make_auth_override(
        _http_claims(email=email, sub=sub)
    )
    app.dependency_overrides.pop(get_identity_resolver, None)
    try:
        client = TestClient(app, raise_server_exceptions=False)
        response = client.get("/me", headers={"Authorization": "Bearer irrelevant"})
    finally:
        app.dependency_overrides.pop(get_auth_port, None)
        _clear()

    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def test_me_response_reflects_area_sensitivity_grants(
    owner_conn: AsyncConnection,
    org: str,
    app_engine_url: str,
    identity_engine_url: str,
) -> None:
    """Spec: el payload refleja el grant recien otorgado, y SOLO ese.

    El escenario exige las dos mitades: ``(Marketing, R)`` presente **y**
    ``(Marketing, P)``/``(Marketing, C)`` ausentes. La segunda es la que
    detecta un resolver que rellena hacia abajo — un ``R`` que arrastra ``P``
    pasa la primera mitad sin problemas.
    """
    email = "me-area-grants@example.com"
    area_id, level_id, _folders = await _seed_area_level_and_folders(
        owner_conn, org, f"Marketing {uuid.uuid4().hex[:6]}"
    )
    user_id = await _insert_user(
        owner_conn, org_id=org, email=email, status="active", idp_subject="sub-me-area"
    )
    await owner_conn.execute(
        sa.text("UPDATE users SET level_id = :lvl WHERE id = :id"),
        {"lvl": level_id, "id": user_id},
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO level_area_access "
            "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
            "VALUES (:id, :o, 'level', :lvl, :a, 'restringido')"
        ),
        {"id": str(uuid.uuid4()), "o": org, "lvl": level_id, "a": area_id},
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO platform_permission_grants "
            "(id, org_id, subject_kind, subject_level_id, permission_key) "
            "VALUES (:id, :o, 'level', :lvl, 'crear_proyectos')"
        ),
        {"id": str(uuid.uuid4()), "o": org, "lvl": level_id},
    )
    await owner_conn.commit()

    body = await _get_me(
        email=email,
        sub="sub-me-area",
        app_engine_url=app_engine_url,
        identity_engine_url=identity_engine_url,
    )

    access = {entry["area_id"]: entry for entry in body["area_access"]}
    assert area_id in access, f"el area otorgada no viaja: {body['area_access']}"
    assert access[area_id]["sensitivities"] == ["restringido"]
    assert "publico_interno" not in access[area_id]["sensitivities"]
    assert "confidencial" not in access[area_id]["sensitivities"]

    assert body["is_admin"] is False
    assert body["level"]["area_id"] == area_id
    assert body["level"]["level_number"] == 1
    assert body["platform_permissions"] == ["crear_proyectos"]
    assert body["admin_permissions"] == []

    # D7: los collection_id NO viajan. Con ~100 areas serian 300 UUID que el
    # cliente no usa — elige un area o General, nunca una coleccion.
    assert "collection_ids" not in body
    for entry in body["area_access"]:
        assert "collection_ids" not in entry


async def test_me_response_empty_sets_for_user_without_grants(
    owner_conn: AsyncConnection,
    org: str,
    app_engine_url: str,
    identity_engine_url: str,
) -> None:
    """Spec §5.3: sin ninguna carpeta habilitada, la respuesta es 200 con conjuntos vacios.

    NO un 403 ni un 404. Un usuario recien creado al que todavia nadie le
    asigno Area y Nivel es el caso normal —UC-R1 asigna el sujeto DESPUES de
    crear la fila— y devolverle un error lo haria indistinguible de una cuenta
    rota.
    """
    email = "me-no-grants@example.com"
    await _insert_user(
        owner_conn, org_id=org, email=email, status="active", idp_subject="sub-me-empty"
    )
    await owner_conn.commit()

    body = await _get_me(
        email=email,
        sub="sub-me-empty",
        app_engine_url=app_engine_url,
        identity_engine_url=identity_engine_url,
    )

    assert body["area_access"] == []
    assert body["platform_permissions"] == []
    assert body["admin_permissions"] == []
    assert body["is_admin"] is False
    assert body["level"] is None


async def test_me_response_gives_an_admin_the_minimum_permission_with_no_rows(
    owner_conn: AsyncConnection,
    org: str,
    app_engine_url: str,
    identity_engine_url: str,
) -> None:
    """Design D5: el minimo llega por el resolver, sin ninguna fila sembrada.

    Es el arranque en frio: el primer administrador existe antes de que exista
    cualquier configuracion de permisos, y sin el minimo no podria abrir la
    pantalla donde se configura todo lo demas.
    """
    from mobeats_kb.domain.value_objects.access import MINIMUM_ADMIN_PERMISSION_KEY

    email = "me-admin-minimum@example.com"
    await _insert_user(
        owner_conn, org_id=org, email=email, status="active", idp_subject="sub-me-admin"
    )
    await owner_conn.execute(
        sa.text("UPDATE users SET is_admin = true WHERE email = :e"), {"e": email}
    )
    await owner_conn.commit()

    body = await _get_me(
        email=email,
        sub="sub-me-admin",
        app_engine_url=app_engine_url,
        identity_engine_url=identity_engine_url,
    )

    assert body["is_admin"] is True
    assert body["admin_permissions"] == [MINIMUM_ADMIN_PERMISSION_KEY]
    assert body["platform_permissions"] == []


async def test_me_response_reflects_the_admin_subject_grants(
    owner_conn: AsyncConnection,
    org: str,
    app_engine_url: str,
    identity_engine_url: str,
) -> None:
    """Spec §7.2: el Admin es un sujeto de la MISMA tabla, y sus filas llegan a /me.

    LA RAMA QUE NINGUN TEST TOCABA
    -------------------------------
    `_ACCESS_GRANTS_SQL` y `_PERMISSION_GRANTS_SQL` tienen cada una un
    `OR (:is_admin AND subject_kind = 'admin')`. Verificado por mutacion: borrar
    las dos clausulas dejaba 51 tests verdes. El unico test de Admin que existia
    no sembraba ninguna fila de sujeto `admin` — comprobaba el permiso MINIMO,
    que el resolver concede como CONSTANTE aunque la consulta no devuelva nada,
    asi que pasaba igual con la rama borrada.

    Con la rama rota, un Admin recibe `area_access: []` y pierde las 9 areas x 3
    sensibilidades y los 6 permisos que la semilla escribe a proposito: la
    pantalla de administracion se queda sin su unico consumidor real y los
    checkboxes vuelven a ser decorativos (riesgo R2).

    Y la mitad NEGATIVA importa igual: la rama de Admin MUST NOT arrastrar las
    filas de un sujeto Nivel ajeno. Sin ella, `OR subject_kind = 'admin'`
    reemplazado por un `OR true` pasaria.
    """
    from mobeats_kb.domain.value_objects.access import MINIMUM_ADMIN_PERMISSION_KEY

    email = "me-admin-subject-grants@example.com"
    suffix = uuid.uuid4().hex[:6]
    admin_area_id, _admin_level_id, _f1 = await _seed_area_level_and_folders(
        owner_conn, org, f"Direccion {suffix}"
    )
    # Un area cuyo acceso pertenece a un sujeto NIVEL ajeno: el Admin no debe
    # heredarla por esta rama.
    other_area_id, other_level_id, _f2 = await _seed_area_level_and_folders(
        owner_conn, org, f"Ajena {suffix}"
    )

    for sensitivity in ("restringido", "confidencial"):
        await owner_conn.execute(
            sa.text(
                "INSERT INTO level_area_access "
                "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
                "VALUES (:id, :o, 'admin', NULL, :a, :s)"
            ),
            {"id": str(uuid.uuid4()), "o": org, "a": admin_area_id, "s": sensitivity},
        )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO level_area_access "
            "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
            "VALUES (:id, :o, 'level', :lvl, :a, 'publico_interno')"
        ),
        {"id": str(uuid.uuid4()), "o": org, "lvl": other_level_id, "a": other_area_id},
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO platform_permission_grants "
            "(id, org_id, subject_kind, subject_level_id, permission_key) "
            "VALUES (:id, :o, 'admin', NULL, 'vincular_carpetas_drive')"
        ),
        {"id": str(uuid.uuid4()), "o": org},
    )

    await _insert_user(
        owner_conn, org_id=org, email=email, status="active", idp_subject="sub-me-admin-grants"
    )
    await owner_conn.execute(
        sa.text("UPDATE users SET is_admin = true WHERE email = :e"), {"e": email}
    )
    await owner_conn.commit()

    body = await _get_me(
        email=email,
        sub="sub-me-admin-grants",
        app_engine_url=app_engine_url,
        identity_engine_url=identity_engine_url,
    )

    assert body["is_admin"] is True
    assert body["level"] is None, "un Admin no tiene Area ni Nivel"

    access = {entry["area_id"]: entry for entry in body["area_access"]}
    assert admin_area_id in access, (
        f"las filas de sujeto 'admin' no llegan a /me: {body['area_access']}"
    )
    assert access[admin_area_id]["sensitivities"] == ["restringido", "confidencial"]
    assert other_area_id not in access, (
        "la rama de Admin arrastro el grant de un sujeto Nivel ajeno"
    )

    # El permiso sembrado llega ADEMAS del minimo, y en el orden del catalogo.
    assert body["admin_permissions"] == [
        "vincular_carpetas_drive",
        MINIMUM_ADMIN_PERMISSION_KEY,
    ]
    # Una fila de sujeto 'admin' NO aporta permisos de PLATAFORMA (§6.4).
    assert body["platform_permissions"] == []


async def test_me_response_marks_the_subjects_own_area_not_cross_area_grants(
    owner_conn: AsyncConnection,
    org: str,
    app_engine_url: str,
    identity_engine_url: str,
) -> None:
    """Spec: level-access-grants §la-resolucion-de-accesos-viaja-en-la-respuesta-de-identidad.

    PR6-C (Home V2) necesita distinguir "esta es tu area" de "tenes acceso
    cruzado a esta area" para el badge "Tu area" — sin este bit, ninguna
    pantalla puede tomar esa decision sin inventar una regla propia (el Admin
    tiene acceso a TODAS las areas, asi que "la primera del conjunto" da mal
    para el).

    Un sujeto de Nivel 1 de `Tecnologia` con acceso propio a `P`, mas acceso
    CRUZADO a `Marketing` (otorgado por un Admin, sujeto NIVEL de otra area):
    el elemento de `Tecnologia` MUST llevar `is_own_area: true` y el de
    `Marketing` MUST llevar `is_own_area: false`.
    """
    suffix = uuid.uuid4().hex[:6]
    own_area_id, own_level_id, _own_folders = await _seed_area_level_and_folders(
        owner_conn, org, f"Tecnologia {suffix}"
    )
    cross_area_id, _cross_level_id, _cross_folders = await _seed_area_level_and_folders(
        owner_conn, org, f"Marketing {suffix}"
    )
    email = f"me-own-area-{suffix}@example.com"
    user_id = await _insert_user(
        owner_conn, org_id=org, email=email, status="active", idp_subject=f"sub-{suffix}"
    )
    await owner_conn.execute(
        sa.text("UPDATE users SET level_id = :lvl WHERE id = :id"),
        {"lvl": own_level_id, "id": user_id},
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO level_area_access "
            "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
            "VALUES (:id, :o, 'level', :lvl, :a, 'publico_interno')"
        ),
        {"id": str(uuid.uuid4()), "o": org, "lvl": own_level_id, "a": own_area_id},
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO level_area_access "
            "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
            "VALUES (:id, :o, 'level', :lvl, :a, 'restringido')"
        ),
        {"id": str(uuid.uuid4()), "o": org, "lvl": own_level_id, "a": cross_area_id},
    )
    await owner_conn.commit()

    body = await _get_me(
        email=email,
        sub=f"sub-{suffix}",
        app_engine_url=app_engine_url,
        identity_engine_url=identity_engine_url,
    )

    access = {entry["area_id"]: entry for entry in body["area_access"]}
    assert access[own_area_id]["is_own_area"] is True, (
        f"el area del Nivel del sujeto no lleva is_own_area: {body['area_access']}"
    )
    assert access[cross_area_id]["is_own_area"] is False, (
        f"un acceso cruzado quedo marcado como propio: {body['area_access']}"
    )


async def test_revoked_area_leaves_general_scope(
    owner_conn: AsyncConnection,
    org: str,
    app_engine_url: str,
    identity_engine_url: str,
) -> None:
    """Spec: general-query-scope §Scenario revocar el ultimo grant de un area la saca del scope.

    A subject with access to TWO areas in General mode; an Admin revokes ALL of
    one area's sensitivities; on the next resolution nothing of that area is in
    the derived set any more.

    REVOKING DELETES THE ROW. IT NEVER WRITES ``false``
    ----------------------------------------------------
    There is no boolean column to flip: the model's invariant is *"absence of a
    row = no access"*, so revoking a grant is a ``DELETE``. The statement below
    omits ``sensitivity`` on purpose — the scenario says *"todas las
    sensibilidades"*, and a delete keyed on one sensitivity would leave the area
    reachable through the others and the test would be asserting something
    weaker than the scenario.

    WHY HERE AND NOT IN ``test_query_persists_turn.py``
    ----------------------------------------------------
    There the grant is a dict the test itself hands to ``_claims()``, so
    "revoking" would be editing a dictionary and calling again — a test proving
    its own fixture. This module has REAL ``level_area_access`` rows and the
    REAL identity resolver, so the ``DELETE`` has to travel through the database
    and the resolver before it can change the answer. That is the only place the
    revocation is falsifiable.

    HONEST SCOPE — WHAT IS OBSERVED IS THE DERIVED SET, NOT A QUERY
    ----------------------------------------------------------------
    The assertion reads ``area_access`` from ``GET /me``, not the ``sources`` of
    a ``POST /query``. This is legitimate rather than a substitution, because
    ``/me`` and the retrieval filter are the SAME function: ``resolve_access``
    builds ``area_sensitivities`` (what ``/me`` serialises) and
    ``area_collection_ids`` (what filters retrieval) from the one ``granted``
    dict, in one pass — that is guarantee R1, the *"una funcion, dos
    consumidores"* docstring of ``access_resolution.py``. An area absent from
    one is absent from the other by construction, not by convention.

    But this test does NOT prove a query returned fewer chunks. The consumption
    of the derived set on the query side is covered by
    ``test_general_scope_applies_per_area_sensitivity`` and
    ``test_single_area_query_limited_to_enabled_folders`` in
    ``tests/integration/test_pgvector_retrieval.py``. Those two start at
    in-memory grants; this one starts at rows. Between them the chain is
    complete; neither alone covers it.

    THE SURVIVING AREA IS THE HALF THAT MAKES THE ASSERTION DISCRIMINATE.
    A resolver that returned an EMPTY ``area_access`` after any ``DELETE`` — or
    one that failed and fell back to "no access" — would satisfy "Marketing is
    gone" while being completely broken. Tecnologia MUST still be there, with
    its sensitivity untouched.
    """
    suffix = uuid.uuid4().hex[:6]
    kept_area_id, level_id, _kept_folders = await _seed_area_level_and_folders(
        owner_conn, org, f"Tecnologia revoke {suffix}"
    )
    revoked_area_id, _revoked_level_id, _revoked_folders = await _seed_area_level_and_folders(
        owner_conn, org, f"Marketing revoke {suffix}"
    )
    email = f"revoked-area-{suffix}@example.com"
    user_id = await _insert_user(
        owner_conn, org_id=org, email=email, status="active", idp_subject=f"sub-revoke-{suffix}"
    )
    await owner_conn.execute(
        sa.text("UPDATE users SET level_id = :lvl WHERE id = :id"),
        {"lvl": level_id, "id": user_id},
    )
    # The SAME Level subject holds both grants, which is what "un usuario con
    # acceso a dos areas en modo General" means: General is the union of the
    # areas his subject reaches, not a property of any one area.
    # Marketing carries TWO sensitivities so that a DELETE keyed on a single one
    # would visibly fail to revoke the area.
    for area_id, sensitivity in (
        (kept_area_id, "publico_interno"),
        (revoked_area_id, "publico_interno"),
        (revoked_area_id, "confidencial"),
    ):
        await owner_conn.execute(
            sa.text(
                "INSERT INTO level_area_access "
                "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
                "VALUES (:id, :o, 'level', :lvl, :a, :s)"
            ),
            {"id": str(uuid.uuid4()), "o": org, "lvl": level_id, "a": area_id, "s": sensitivity},
        )
    await owner_conn.commit()

    before = await _get_me(
        email=email,
        sub=f"sub-revoke-{suffix}",
        app_engine_url=app_engine_url,
        identity_engine_url=identity_engine_url,
    )
    access_before = {entry["area_id"]: entry for entry in before["area_access"]}
    assert revoked_area_id in access_before, (
        "the GIVEN is a subject who REACHES both areas; without it the post-revocation "
        f"assertion would hold for a subject who never had access: {before['area_access']}"
    )
    assert sorted(access_before[revoked_area_id]["sensitivities"]) == [
        "confidencial",
        "publico_interno",
    ], f"both seeded sensitivities MUST be visible before revoking: {before['area_access']}"

    # REVOKE = DELETE, and without `sensitivity` in the predicate: ALL of them.
    result = await owner_conn.execute(
        sa.text("DELETE FROM level_area_access WHERE subject_level_id = :lvl AND area_id = :a"),
        {"lvl": level_id, "a": revoked_area_id},
    )
    assert result.rowcount == 2, (
        "the revocation MUST have removed BOTH rows of the area; a DELETE that matched "
        f"nothing looks exactly like one that worked. rowcount={result.rowcount}"
    )
    await owner_conn.commit()

    after = await _get_me(
        email=email,
        sub=f"sub-revoke-{suffix}",
        app_engine_url=app_engine_url,
        identity_engine_url=identity_engine_url,
    )
    access_after = {entry["area_id"]: entry for entry in after["area_access"]}

    assert revoked_area_id not in access_after, (
        "the revoked area MUST be ABSENT from the derived set — not present with an empty "
        "sensitivity list. Absent means 403 on an explicit query and out of General; "
        f"present-with-() means a legitimate empty scope. Got {after['area_access']}"
    )
    assert kept_area_id in access_after, (
        "revoking one area MUST NOT take the other with it; a resolver that emptied the "
        f"whole set would satisfy the assertion above while being broken: {after!r}"
    )
    assert access_after[kept_area_id]["sensitivities"] == ["publico_interno"], (
        f"and the surviving grant MUST be untouched, not merely present: {after['area_access']}"
    )


async def test_me_response_admin_has_no_own_area(
    owner_conn: AsyncConnection,
    org: str,
    app_engine_url: str,
    identity_engine_url: str,
) -> None:
    """Spec: el Admin no tiene Nivel, asi que ninguna area es "propia" para el.

    Sin este control negativo, una implementacion que marcara `is_own_area:
    true` en TODAS las areas de un sujeto sin `level` (en vez de en NINGUNA)
    pasaria por casualidad cualquier asercion que solo mirara una fila.
    """
    suffix = uuid.uuid4().hex[:6]
    area_id, _level_id, _folders = await _seed_area_level_and_folders(
        owner_conn, org, f"Direccion {suffix}"
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO level_area_access "
            "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
            "VALUES (:id, :o, 'admin', NULL, :a, 'publico_interno')"
        ),
        {"id": str(uuid.uuid4()), "o": org, "a": area_id},
    )
    email = f"me-admin-no-own-area-{suffix}@example.com"
    await _insert_user(
        owner_conn, org_id=org, email=email, status="active", idp_subject=f"sub-admin-{suffix}"
    )
    await owner_conn.execute(
        sa.text("UPDATE users SET is_admin = true WHERE email = :e"), {"e": email}
    )
    await owner_conn.commit()

    body = await _get_me(
        email=email,
        sub=f"sub-admin-{suffix}",
        app_engine_url=app_engine_url,
        identity_engine_url=identity_engine_url,
    )

    assert body["is_admin"] is True
    assert body["level"] is None
    assert len(body["area_access"]) >= 1, "el Admin no llego a ver ninguna area"
    assert all(entry["is_own_area"] is False for entry in body["area_access"]), (
        f"un Admin sin Nivel no puede tener ninguna area propia: {body['area_access']}"
    )


# ---------------------------------------------------------------------------
# areas-niveles-proyectos-mvp1 (correccion C4) — el estado CERO-ACCESO emite senal.
#
# Tres causas operativamente distintas producen el MISMO observable
# (`/me` con `area_access: []`) y hasta esta correccion ninguna emitia nada:
#
#   (a) usuario sin sujeto Area+Nivel todavia. ESPERABLE, y masivo al principio:
#       UC-R1 asigna el sujeto DESPUES de crear la fila. No debe ser ruidoso.
#   (b) `seed_access_matrix.py` nunca corrido tras la Migracion 2. TODA la
#       organizacion sin acceso, Admins incluidos. Es un incidente.
#   (c) la fila de `users` no es visible bajo el GUC de org: `_access_profile`
#       devuelve un `AccessProfile()` MUDO. Es un incidente.
#
# CAPLOG ESTA PROHIBIDO EN ESTOS TESTS, por la misma razon que en
# `tests/unit/observability/test_logging_bootstrap.py` (invariante I-LOG-1):
# `caplog` instala su propio handler y sortea la configuracion real del proceso,
# asi que sobrevive exactamente a la mutacion que mas importa —bajar un `.error`
# a `.debug` deja la app muda en produccion y el test verde—. Estos tests
# afirman sobre lo que EFECTIVAMENTE llega al logger root configurado.
# ---------------------------------------------------------------------------


class _RecordingHandler(logging.Handler):
    """Guarda los records que el arbol de logging real le entrega."""

    def __init__(self) -> None:
        super().__init__()
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


@contextlib.contextmanager
def _records_reaching_the_configured_root() -> Iterator[list[logging.LogRecord]]:
    """Lo que llega al root REAL tras `configure_logging` en su nivel de produccion.

    No se toca ningun nivel despues de configurar: que un `.debug` NO aparezca
    aca es una propiedad afirmable, y es la que distingue el caso esperable de
    los dos incidentes.
    """
    from mobeats_kb.api.logging_config import (
        _reset_log_configured_for_tests,
        configure_logging,
    )

    root = logging.getLogger()
    saved_handlers = root.handlers[:]
    saved_level = root.level
    root.handlers.clear()
    _reset_log_configured_for_tests()
    configure_logging()
    handler = _RecordingHandler()
    root.addHandler(handler)
    try:
        yield handler.records
    finally:
        root.removeHandler(handler)
        root.handlers[:] = saved_handlers
        root.setLevel(saved_level)


def _zero_access_records(records: list[logging.LogRecord], cause: str) -> list[logging.LogRecord]:
    return [record for record in records if getattr(record, "zero_access_cause", None) == cause]


async def _fresh_org(owner_conn: AsyncConnection, name: str) -> str:
    """Una org NUEVA, sin ninguna fila de grant. Necesaria para el caso (b).

    La org del modulo acumula grants de otros tests, asi que reutilizarla haria
    que "esta organizacion nunca se sembro" fuera falso por contaminacion de
    orden — y el test pasaria o no segun quien corriera antes.
    """
    org_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
    )
    await owner_conn.execute(
        sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n)"), {"id": org_id, "n": name}
    )
    await owner_conn.commit()
    return org_id


async def test_zero_access_of_an_unseeded_org_is_logged_as_an_incident(
    owner_conn: AsyncConnection,
    adapter: PostgresIdentityAdapter,
) -> None:
    """Causa (b): la organizacion no tiene NINGUNA fila de grant. Incidente.

    Es el peor de los tres y el mas invisible: nadie de la organizacion tiene
    acceso, Admins incluidos, y el sintoma en cada cuenta es identico al de un
    usuario nuevo esperando que le asignen un Nivel. Sin esta senal, el operador
    diagnostica 200 cuentas rotas una por una en vez de correr un script.
    """
    org_id = await _fresh_org(owner_conn, "Org sin sembrar")
    user_id = await _insert_user(
        owner_conn,
        org_id=org_id,
        email="unseeded-org@example.com",
        status="active",
        idp_subject="sub-unseeded",
    )

    with _records_reaching_the_configured_root() as records:
        identity = await adapter.resolve_by_user_id(user_id=user_id, iat=_FRESH_IAT)

    assert identity.access.area_access == ()

    emitted = _zero_access_records(records, "org_not_seeded")
    assert emitted, (
        "un incidente que deja sin acceso a toda la organizacion no emitio nada "
        f"al root real: {[r.getMessage() for r in records]}"
    )
    assert emitted[0].levelno >= logging.ERROR
    message = emitted[0].getMessage()
    assert org_id in message
    assert "seed_access_matrix" in message, "la senal debe nombrar la accion del operador"


async def test_zero_access_of_a_user_without_subject_is_not_noisy(
    owner_conn: AsyncConnection,
    org: str,
    adapter: PostgresIdentityAdapter,
) -> None:
    """Causa (a): usuario sin Area+Nivel en una org SI sembrada. Esperable, no ruidoso.

    Va a ser masivo al principio. Emitirlo al nivel de un incidente entrenaria al
    operador a ignorar la senal, que es como se pierde la unica que importa.
    """
    org_id = await _fresh_org(owner_conn, "Org sembrada")
    area_id = str(uuid.uuid4())
    level_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
    )
    await owner_conn.execute(
        sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :o, 'Alguna')"),
        {"id": area_id, "o": org_id},
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO area_levels (id, org_id, area_id, level_number) VALUES (:id, :o, :a, 1)"
        ),
        {"id": level_id, "o": org_id, "a": area_id},
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO level_area_access "
            "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
            "VALUES (:id, :o, 'level', :lvl, :a, 'publico_interno')"
        ),
        {"id": str(uuid.uuid4()), "o": org_id, "lvl": level_id, "a": area_id},
    )
    await owner_conn.commit()

    user_id = await _insert_user(
        owner_conn,
        org_id=org_id,
        email="no-subject-yet@example.com",
        status="active",
        idp_subject="sub-no-subject",
    )

    with _records_reaching_the_configured_root() as records:
        identity = await adapter.resolve_by_user_id(user_id=user_id, iat=_FRESH_IAT)

    assert identity.access.area_access == ()

    # La causa se DISTINGUE (esta clasificada), pero no llega al root en su nivel
    # de produccion: la organizacion esta sana y esto es el flujo normal.
    assert _zero_access_records(records, "org_not_seeded") == []
    assert _zero_access_records(records, "subject_row_invisible") == []
    assert _zero_access_records(records, "no_subject_assigned") == [], (
        "el caso esperable no debe llegar al root en el nivel de produccion"
    )


async def test_zero_access_of_an_invisible_users_row_is_logged_as_an_incident(
    app_sessionmaker: async_sessionmaker[AsyncSession],
    adapter: PostgresIdentityAdapter,
    org: str,
) -> None:
    """Causa (c): no hay fila de `users` bajo el GUC de org. Incidente, no silencio.

    La resolucion de identidad ya encontro la fila con el rol privilegiado, asi
    que llegar aca y NO verla significa que la fila y el GUC discrepan: RLS la
    esta filtrando. Devolver un `AccessProfile()` mudo es la direccion segura y
    se conserva; lo que no se puede conservar es que sea indistinguible del
    usuario nuevo que todavia no tiene Nivel.
    """
    ghost_user_id = str(uuid.uuid4())

    with _records_reaching_the_configured_root() as records:
        async with app_sessionmaker() as session, session.begin():
            connection = await session.connection()
            await connection.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org}
            )
            profile = await adapter._access_profile(connection, ghost_user_id, org)  # noqa: SLF001

    assert profile.area_access == ()
    assert profile.is_admin is False

    emitted = _zero_access_records(records, "subject_row_invisible")
    assert emitted, (
        f"el perfil vacio por fila invisible se devolvia MUDO: {[r.getMessage() for r in records]}"
    )
    assert emitted[0].levelno >= logging.ERROR
    assert ghost_user_id in emitted[0].getMessage()


def test_the_three_zero_access_causes_have_distinct_labels() -> None:
    """Las tres causas MUST ser distinguibles por una etiqueta estable, no por prosa.

    Un operador filtra por campo, no por subcadena de un mensaje que alguien
    reescribe. Y tres etiquetas iguales serian el mismo estado colapsado que
    esta correccion existe para separar.
    """
    from mobeats_kb.infrastructure.persistence.postgres.identity_adapter import (
        ZERO_ACCESS_CAUSES,
    )

    assert set(ZERO_ACCESS_CAUSES) == {
        "no_subject_assigned",
        "org_not_seeded",
        "subject_row_invisible",
    }
    assert len(ZERO_ACCESS_CAUSES) == 3


# ---------------------------------------------------------------------------
# C5 — LA CUARTA CAUSA: identidad sana, corpus inalcanzable.
#
# Las tres causas de `zero_access_cause` comparten UN estado: `area_access ==
# []`. Esta no. Aca el sujeto tiene Area+Nivel y grants, `/me` devuelve accesos
# —el gate del frontend lo deja entrar y la UI se ve sana— y sin embargo el
# conjunto de colecciones autorizadas es VACIO: `POST /query` responde 200 con 0
# chunks y `GET /projects` devuelve []. `resolve_access` las hace independientes
# a proposito (`area_sensitivities` sale de los grants, `collection_ids` de la
# interseccion con las colecciones CLASIFICADAS), asi que el par "grants no
# vacios + cero colecciones" es alcanzable.
#
# POR QUE UN CAMPO PROPIO Y NO UNA CUARTA ENTRADA DE `ZERO_ACCESS_CAUSES`
# -------------------------------------------------------------------------
# Porque son dos triages distintos y porque el requirement
# `level-access-grants §el-estado-cero-acceso-distingue-sus-tres-causas-en-los-logs`
# gobierna el OTRO: su dominio literal es "un acceso resuelto VACIO" y su
# escenario "las tres etiquetas son distintas" exige EXACTAMENTE tres. Meter la
# cuarta ahi falsifica ese MUST y colapsa "esta persona no tiene identidad" con
# "esta persona tiene identidad y el corpus no esta".
# ---------------------------------------------------------------------------


@contextlib.contextmanager
def _records_reaching_the_root_including_debug() -> Iterator[list[logging.LogRecord]]:
    """Igual que el de arriba, pero baja el root a DEBUG DESPUES de configurar.

    Existe SOLO para el control positivo. Sin el, el control seria vacuo: el
    mutante "emitir la senal siempre" cae en la rama esperable, que loguea a
    DEBUG, que no llega al root en su nivel de produccion — o sea que el test
    pasaria y la mutacion sobreviviria. Con el, la ausencia que el control
    afirma es la ausencia de CUALQUIER record de corpus vacio, a cualquier
    nivel.
    """
    from mobeats_kb.api.logging_config import (
        _reset_log_configured_for_tests,
        configure_logging,
    )

    root = logging.getLogger()
    saved_handlers = root.handlers[:]
    saved_level = root.level
    root.handlers.clear()
    _reset_log_configured_for_tests()
    configure_logging()
    root.setLevel(logging.DEBUG)
    handler = _RecordingHandler()
    handler.setLevel(logging.DEBUG)
    root.addHandler(handler)
    try:
        yield handler.records
    finally:
        root.removeHandler(handler)
        root.handlers[:] = saved_handlers
        root.setLevel(saved_level)


def _empty_corpus_records(records: list[logging.LogRecord], cause: str) -> list[logging.LogRecord]:
    return [record for record in records if getattr(record, "empty_corpus_cause", None) == cause]


def _any_empty_corpus_record(records: list[logging.LogRecord]) -> list[logging.LogRecord]:
    return [record for record in records if hasattr(record, "empty_corpus_cause")]


async def _new_area(owner_conn: AsyncConnection, *, org_id: str, name: str) -> str:
    area_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
    )
    await owner_conn.execute(
        sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :o, :n)"),
        {"id": area_id, "o": org_id, "n": name},
    )
    await owner_conn.commit()
    return area_id


async def _new_collection(
    owner_conn: AsyncConnection,
    *,
    org_id: str,
    name: str,
    area_id: str | None = None,
    sensitivity: str | None = None,
) -> str:
    """Una fila de `collections`. Sin `area_id`/`sensitivity` es el corpus PREVIO.

    Asi nace toda coleccion que existia antes de la Migracion 2: la columna se
    agrego `NULL` y sin backfill a proposito (ponerle un DEFAULT la clasificaria
    en silencio, que es el fail-open que el cambio cierra en el otro extremo).
    """
    collection_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO collections (id, org_id, name, area_id, sensitivity) "
            "VALUES (:id, :o, :n, :a, :s)"
        ),
        {"id": collection_id, "o": org_id, "n": name, "a": area_id, "s": sensitivity},
    )
    await owner_conn.commit()
    return collection_id


async def _subject_with_a_content_grant(
    owner_conn: AsyncConnection,
    *,
    org_id: str,
    email: str,
    area_id: str,
    sensitivity: str = "publico_interno",
) -> str:
    """Usuario ACTIVO con Area+Nivel y un grant de contenido. Devuelve su id.

    Es lo que separa esta causa de las tres de `zero_access_cause`: el sujeto
    esta BIEN configurado, asi que `area_access` no puede salir vacio.
    """
    level_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO area_levels (id, org_id, area_id, level_number) VALUES (:id, :o, :a, 1)"
        ),
        {"id": level_id, "o": org_id, "a": area_id},
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO level_area_access "
            "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
            "VALUES (:id, :o, 'level', :lvl, :a, :s)"
        ),
        {"id": str(uuid.uuid4()), "o": org_id, "lvl": level_id, "a": area_id, "s": sensitivity},
    )
    await owner_conn.commit()

    user_id = await _insert_user(
        owner_conn,
        org_id=org_id,
        email=email,
        status="active",
        idp_subject=f"sub-{uuid.uuid4()}",
    )
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
    )
    await owner_conn.execute(
        sa.text("UPDATE users SET level_id = :lvl WHERE id = :id"),
        {"lvl": level_id, "id": user_id},
    )
    await owner_conn.commit()
    return user_id


async def test_empty_corpus_of_an_org_without_classified_collections_is_an_incident(
    owner_conn: AsyncConnection,
    adapter: PostgresIdentityAdapter,
) -> None:
    """La cuarta causa, en su forma de incidente: el corpus entero es inalcanzable.

    Es el estado que deja la Migracion 2 sobre un entorno que YA tenia
    colecciones y fuentes: `collections.sensitivity` nace NULL, el resolver
    descarta toda coleccion sin clasificar, y nadie —Admins incluidos— recupera
    un solo chunk. Sin esta senal el sistema responde exactamente igual que si
    la pregunta no tuviera respuesta: 200, 0 chunks, cero movimiento en la tasa
    de error.
    """
    org_id = await _fresh_org(owner_conn, "Org con corpus sin clasificar")
    area_id = await _new_area(owner_conn, org_id=org_id, name="Tecnologia")
    user_id = await _subject_with_a_content_grant(
        owner_conn, org_id=org_id, email="corpus-huerfano@example.com", area_id=area_id
    )
    # TRES, no una: `"1" in mensaje` es subcadena de cualquier uuid, asi que un
    # conteo de 1 no distingue una asercion que mide de una que se cuelga del
    # ruido (el mismo defecto que ya se cazo en la guarda del downgrade).
    for index in range(3):
        await _new_collection(owner_conn, org_id=org_id, name=f"Corpus historico {index}")

    with _records_reaching_the_configured_root() as records:
        identity = await adapter.resolve_by_user_id(user_id=user_id, iat=_FRESH_IAT)

    # La identidad se ve SANA. Ese es el punto entero de esta causa.
    assert identity.access.area_access != ()
    assert identity.access.collection_ids == ()

    emitted = _empty_corpus_records(records, "org_has_no_classified_collections")
    assert emitted, (
        "el corpus entero quedo inalcanzable y no llego NADA al root real: "
        f"{[r.getMessage() for r in records]}"
    )
    assert emitted[0].levelno >= logging.ERROR
    message = emitted[0].getMessage()
    assert org_id in message
    assert "3 unclassified" in message, "la senal debe medir el tamano del corpus huerfano"
    assert "classify_collection" in message, "la senal debe nombrar la accion del operador"

    # Y NO se colapsa con las tres de cero-acceso: son triages distintos.
    for zero_access_cause in ("no_subject_assigned", "org_not_seeded", "subject_row_invisible"):
        assert _zero_access_records(records, zero_access_cause) == []


async def test_empty_corpus_with_classified_collections_elsewhere_is_not_noisy(
    owner_conn: AsyncConnection,
    adapter: PostgresIdentityAdapter,
) -> None:
    """La cuarta causa en su forma ESPERABLE: la org esta sana, el sujeto no alcanza nada.

    `general-query-scope §general-con-conjunto-vacio-degrada-a-cero-chunks-sin-error`
    declara de primera clase al Miembro cuyo Nivel no tiene ninguna carpeta
    habilitada: el conjunto vacio es una configuracion LEGAL. Emitirlo como
    incidente entrenaria al operador a ignorar la senal — que es exactamente
    como se pierde la unica que importa.
    """
    org_id = await _fresh_org(owner_conn, "Org sana, sujeto sin carpetas")
    granted_area = await _new_area(owner_conn, org_id=org_id, name="Tecnologia")
    other_area = await _new_area(owner_conn, org_id=org_id, name="Marketing")
    # La org SI tiene carpetas clasificadas... en otra area.
    await _new_collection(
        owner_conn,
        org_id=org_id,
        name="Marketing - Publico interno",
        area_id=other_area,
        sensitivity="publico_interno",
    )
    user_id = await _subject_with_a_content_grant(
        owner_conn, org_id=org_id, email="sin-carpetas@example.com", area_id=granted_area
    )

    with _records_reaching_the_configured_root() as records:
        identity = await adapter.resolve_by_user_id(user_id=user_id, iat=_FRESH_IAT)

    assert identity.access.area_access != ()
    assert identity.access.collection_ids == ()

    assert _empty_corpus_records(records, "org_has_no_classified_collections") == [], (
        "una org con carpetas clasificadas NO es el incidente de corpus inalcanzable"
    )
    assert _empty_corpus_records(records, "granted_areas_have_no_classified_collections") == [], (
        "el caso esperable no debe llegar al root en el nivel de produccion"
    )


async def test_no_empty_corpus_signal_when_the_granted_area_has_its_collection(
    owner_conn: AsyncConnection,
    adapter: PostgresIdentityAdapter,
) -> None:
    """CONTROL POSITIVO: con la coleccion clasificada, NINGUNA senal de corpus vacio.

    Sin este test, una implementacion que emitiera la senal SIEMPRE pasaria los
    dos anteriores, y un reporte que se dispara siempre no informa nada. Captura
    a DEBUG a proposito: el mutante "emitir siempre" cae en la rama esperable,
    que loguea a DEBUG, y un capturador en nivel de produccion no lo veria.
    """
    org_id = await _fresh_org(owner_conn, "Org sana con carpeta alcanzable")
    area_id = await _new_area(owner_conn, org_id=org_id, name="Tecnologia")
    await _new_collection(
        owner_conn,
        org_id=org_id,
        name="Tecnologia - Publico interno",
        area_id=area_id,
        sensitivity="publico_interno",
    )
    user_id = await _subject_with_a_content_grant(
        owner_conn, org_id=org_id, email="con-carpeta@example.com", area_id=area_id
    )

    with _records_reaching_the_root_including_debug() as records:
        identity = await adapter.resolve_by_user_id(user_id=user_id, iat=_FRESH_IAT)

    # Lo que hace NO VACUO al control: el conjunto autorizado no es vacio.
    assert identity.access.collection_ids != ()
    assert _any_empty_corpus_record(records) == [], (
        "se emitio una senal de corpus vacio para un sujeto que SI alcanza su "
        f"coleccion: {[r.getMessage() for r in _any_empty_corpus_record(records)]}"
    )


async def test_a_zero_access_subject_does_not_also_emit_the_empty_corpus_signal(
    owner_conn: AsyncConnection,
    adapter: PostgresIdentityAdapter,
) -> None:
    """Las dos familias son EXCLUYENTES, y esa exclusion es codigo, no coincidencia.

    Sin grants, `collection_ids` tambien sale vacio por construccion. Si la
    deteccion nueva no fuera una rama `elif` de la vieja, TODO usuario de
    cero-acceso emitiria ademas un incidente de corpus vacio — dos senales para
    un solo estado, y la mitad de ellas mintiendo sobre la causa.
    """
    org_id = await _fresh_org(owner_conn, "Org sin sembrar, sin corpus")
    user_id = await _insert_user(
        owner_conn,
        org_id=org_id,
        email="sin-sujeto-ni-corpus@example.com",
        status="active",
        idp_subject="sub-sin-sujeto-ni-corpus",
    )

    with _records_reaching_the_root_including_debug() as records:
        identity = await adapter.resolve_by_user_id(user_id=user_id, iat=_FRESH_IAT)

    assert identity.access.area_access == ()
    assert _zero_access_records(records, "org_not_seeded"), (
        "el caso sigue siendo cero-acceso y esa senal no puede desaparecer"
    )
    assert _any_empty_corpus_record(records) == [], (
        "un sujeto SIN identidad no es un caso de corpus inalcanzable"
    )


def test_the_empty_corpus_causes_are_a_separate_catalogue_from_zero_access() -> None:
    """Cuatro causas, dos campos, cero solapamiento de etiquetas.

    El requirement `el-estado-cero-acceso-distingue-sus-tres-causas-en-los-logs`
    exige que `ZERO_ACCESS_CAUSES` tenga EXACTAMENTE tres etiquetas. La cuarta
    causa vive en su propio catalogo y su propio campo (`empty_corpus_cause`)
    justamente para no falsificarlo — y porque un operador que filtra
    `zero_access_cause` esta buscando "esta persona no tiene identidad", no
    "esta persona tiene identidad y el corpus no esta".
    """
    from mobeats_kb.infrastructure.persistence.postgres.identity_adapter import (
        EMPTY_CORPUS_CAUSES,
        ZERO_ACCESS_CAUSES,
    )

    assert set(EMPTY_CORPUS_CAUSES) == {
        "org_has_no_classified_collections",
        "granted_areas_have_no_classified_collections",
    }
    assert set(EMPTY_CORPUS_CAUSES) & set(ZERO_ACCESS_CAUSES) == set()
    assert len(ZERO_ACCESS_CAUSES) == 3


# ---------------------------------------------------------------------------
# Bootstrap CLI -> first login: the cold-start path end to end
# ---------------------------------------------------------------------------


async def test_bootstrap_admin_can_reach_admin_config_screen(
    owner_engine_url: str,
    org: str,
    adapter: PostgresIdentityAdapter,
) -> None:
    """identity-provisioning §bootstrap-del-primer-admin-por-comando-cli-idempotente.

    Cierra el arranque en frío end-to-end, no solo a nivel de fila: el CLI
    (`scripts/bootstrap_admin.py`, cubierto por `test_bootstrap_admin_cli.py`)
    crea el sujeto Admin en `status='pending'`, sin `idp_subject`. Lo que
    NINGÚN test anterior probaba es que ese sujeto pueda efectivamente LLEGAR
    a algún lado: su primer login (la misma resolución por email que activa
    cualquier fila pending, `test_login_pending_user_activates_and_stores_
    idp_subject`) tiene que resolverle el permiso mínimo no destildable
    (`seis-permisos-de-administracion-con-minimo-no-destildable`,
    `level-access-grants`) — que es exactamente lo que
    `test_admin_config_screen_reachable_with_all_other_permissions_off`
    (`test_roles_permissions_write_surface.py`) exige para que el endpoint de
    la pantalla de configuración responda 200. Sin este puente, un bootstrap
    que por algún motivo no marcara `is_admin` produciría un sistema
    arrancado pero inalcanzable, y ningún test existente lo detectaría: los
    de la CLI no miran el resolver, y los del resolver no pasan por la CLI.
    """
    from mobeats_kb.domain.value_objects.access import MINIMUM_ADMIN_PERMISSION_KEY
    from tests.integration.test_bootstrap_admin_cli import _run_bootstrap

    email = "bootstrap-reaches-config@example.com"
    result = _run_bootstrap(owner_engine_url, email, org)
    assert result.returncode == 0, f"stdout={result.stdout}\nstderr={result.stderr}"

    identity = await adapter.resolve(email=email, sub="sub-bootstrap-first-login", iat=_FRESH_IAT)

    assert identity.status == "active", (
        "el primer login MUST activar la fila pending que dejó el bootstrap"
    )
    assert identity.access.is_admin is True
    assert MINIMUM_ADMIN_PERMISSION_KEY in identity.access.admin_permissions, (
        "sin el mínimo no destildable, el primer administrador creado por el bootstrap "
        "queda sin ningún camino de vuelta a la pantalla que concede todo lo demás"
    )


# ---------------------------------------------------------------------------
# usuarios-invitacion-y-borrado (design D2) — the lifecycle routes, seen by identity
# ---------------------------------------------------------------------------
#
# These tests FIX behaviour the identity adapter already had (D2 verified it in
# the code): an ``inactive`` row is refused by id and by email, ``resolve()``
# provisions only on an UNKNOWN email, the floor is never lowered, and a
# ``pending`` row is activated by its first login. What is new is that the
# deactivation, the reactivation and the delete now arrive through HTTP routes,
# so each test drives the REAL route (real app, real sessionmaker as
# ``mobeats_app``) and then asks the REAL adapter.


@contextlib.contextmanager
def _lifecycle_client(app_engine_url: str, org_id: str) -> Iterator[Any]:
    """A TestClient on the real app, acting as an Admin of ``org_id`` with every key.

    The caller is a fixed id with no row: the routes compare the target against
    ``claims.sub`` and never read the caller's own row.
    """
    from unittest.mock import AsyncMock

    from fastapi.testclient import TestClient
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
    from mobeats_kb.api.main import app
    from mobeats_kb.domain.value_objects.access import ADMIN_PERMISSION_KEYS
    from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
    from mobeats_kb.ports.auth_port import Claims
    from mobeats_kb.ports.identity_port import AccessProfile, ResolvedIdentity

    caller_id = str(uuid.uuid4())

    class _Caller:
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
                user_id=caller_id,
                org_id=org_id,
                status="active",
                email="lifecycle-caller@example.com",
                display_name="Lifecycle Caller",
                access=AccessProfile(is_admin=True, admin_permissions=ADMIN_PERMISSION_KEYS),
            )

    mock_auth = AsyncMock()
    mock_auth.verify_token.return_value = Claims(
        sub=caller_id,
        org_id=org_id,
        project_ids=(),
        roles={},
        jti="jti-identity-lifecycle",
        exp=9_999_999_999,
    )
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    sm = async_sessionmaker(engine, expire_on_commit=False)
    app.dependency_overrides[get_auth_port] = lambda: mock_auth
    app.dependency_overrides[get_identity_resolver] = _Caller
    app.dependency_overrides[get_sessionmaker] = lambda: sm
    try:
        yield TestClient(app, raise_server_exceptions=False)
    finally:
        app.dependency_overrides.pop(get_auth_port, None)
        app.dependency_overrides.pop(get_identity_resolver, None)
        app.dependency_overrides.pop(get_sessionmaker, None)


_LIFECYCLE_BEARER = {"Authorization": "Bearer irrelevant"}


def _set_deactivated(client: Any, user_id: str, *, deactivated: bool) -> None:
    resp = client.put(
        f"/users/{user_id}/deactivation",
        json={"deactivated": deactivated},
        headers=_LIFECYCLE_BEARER,
    )
    assert resp.status_code == 200, f"deactivated={deactivated}: {resp.status_code}: {resp.text}"


def _delete_pending(client: Any, user_id: str) -> None:
    resp = client.delete(f"/users/{user_id}", headers=_LIFECYCLE_BEARER)
    assert resp.status_code == 204, f"delete: {resp.status_code}: {resp.text}"


async def _passes_by_id(adapter: PostgresIdentityAdapter, user_id: str, iat: int) -> bool:
    """True if a session token of ``user_id`` with this ``iat`` survives resolution.

    ``IdentityResolutionError`` is what ``get_current_claims`` maps to 401, so
    ``False`` here is the 401 of the spec.
    """
    try:
        await adapter.resolve_by_user_id(user_id=user_id, iat=iat)
    except IdentityResolutionError:
        return False
    return True


async def _rows_with_email(owner_conn: AsyncConnection, email: str) -> list[Any]:
    rows = (
        await owner_conn.execute(
            sa.text(
                "SELECT id, status, idp_subject, is_admin, level_id, subarea_id "
                "FROM users WHERE email = :e"
            ),
            {"e": email},
        )
    ).all()
    await owner_conn.commit()
    return list(rows)


_A_DAY_AGO_SQL = sa.text("SELECT now() - interval '1 day'")


async def test_deactivation_endpoint_returns_401_on_the_next_request_by_id(
    adapter: PostgresIdentityAdapter,
    owner_conn: AsyncConnection,
    org: str,
    app_engine_url: str,
) -> None:
    """Spec identity-provisioning §Scenario: la desactivación por API rechaza el
    próximo request por id."""
    old_floor = (await owner_conn.execute(_A_DAY_AGO_SQL)).scalar_one()
    await owner_conn.commit()
    user_id = await _insert_user(
        owner_conn,
        org_id=org,
        email="deactivated-by-api@example.com",
        status="active",
        idp_subject="sub-deactivated-by-api",
        tokens_valid_from=old_floor,
    )
    recent_iat = int(time.time()) - 60
    assert await _passes_by_id(adapter, user_id, recent_iat), "control: the token passes today"

    with _lifecycle_client(app_engine_url, org) as client:
        _set_deactivated(client, user_id, deactivated=True)

    assert not await _passes_by_id(adapter, user_id, recent_iat)
    assert not await _passes_by_id(adapter, user_id, _FRESH_IAT), (
        "the 401 comes from the status, not only from the floor: a token issued "
        "far in the future MUST be refused too"
    )


async def test_login_of_a_deactivated_user_with_self_service_on_returns_401_without_a_new_row(
    adapter: PostgresIdentityAdapter,
    owner_conn: AsyncConnection,
    org: str,
    app_engine_url: str,
    self_service_enabled: None,
) -> None:
    """Spec identity-provisioning §Scenario: un inactive no se re-aprovisiona con
    self-service activo. The row exists, so the email is not unknown."""
    email = "deactivated-then-login@example.com"
    sub = "sub-deactivated-then-login"
    user_id = await _insert_user(
        owner_conn, org_id=org, email=email, status="active", idp_subject=sub
    )
    with _lifecycle_client(app_engine_url, org) as client:
        _set_deactivated(client, user_id, deactivated=True)

    with pytest.raises(IdentityResolutionError):
        await adapter.resolve(email=email, sub=sub, iat=_FRESH_IAT)

    rows = await _rows_with_email(owner_conn, email)
    assert [(str(r.id), r.status) for r in rows] == [(user_id, "inactive")], rows


async def test_reactivating_a_never_logged_in_user_returns_it_to_pending_and_login_activates_it(
    adapter: PostgresIdentityAdapter,
    owner_conn: AsyncConnection,
    org: str,
    app_engine_url: str,
) -> None:
    """Spec identity-provisioning §Scenario: reactivar a quien nunca entró lo deja
    pending y su primer login lo activa."""
    email = "reactivated-pending@example.com"
    user_id = await _insert_user(owner_conn, org_id=org, email=email, status="pending")
    with _lifecycle_client(app_engine_url, org) as client:
        _set_deactivated(client, user_id, deactivated=True)
        _set_deactivated(client, user_id, deactivated=False)

    before = await _rows_with_email(owner_conn, email)
    assert [(r.status, r.idp_subject) for r in before] == [("pending", None)], before

    identity = await adapter.resolve(email=email, sub="sub-first-login", iat=_FRESH_IAT)

    assert identity.user_id == user_id
    after = await _rows_with_email(owner_conn, email)
    assert [(r.status, r.idp_subject) for r in after] == [("active", "sub-first-login")], after


async def test_a_token_issued_before_deactivation_stays_rejected_after_reactivation(
    adapter: PostgresIdentityAdapter,
    owner_conn: AsyncConnection,
    org: str,
    app_engine_url: str,
) -> None:
    """Spec identity-provisioning §Scenario: un token previo a la desactivación sigue
    rechazado tras reactivar. Reactivating never lowers ``tokens_valid_from``."""
    old_floor = (await owner_conn.execute(_A_DAY_AGO_SQL)).scalar_one()
    await owner_conn.commit()
    user_id = await _insert_user(
        owner_conn,
        org_id=org,
        email="reactivated-active@example.com",
        status="active",
        idp_subject="sub-reactivated-active",
        tokens_valid_from=old_floor,
    )
    old_iat = int(time.time()) - 60
    assert await _passes_by_id(adapter, user_id, old_iat), "control: the token passes today"

    with _lifecycle_client(app_engine_url, org) as client:
        _set_deactivated(client, user_id, deactivated=True)
        _set_deactivated(client, user_id, deactivated=False)

    assert not await _passes_by_id(adapter, user_id, old_iat), (
        "a token issued before the deactivation MUST stay refused after reactivating"
    )
    floor = (
        await owner_conn.execute(
            sa.text("SELECT tokens_valid_from FROM users WHERE id = :id"), {"id": user_id}
        )
    ).scalar_one()
    await owner_conn.commit()
    assert await _passes_by_id(adapter, user_id, int(floor.timestamp())), (
        "a token issued after the reactivation (iat >= floor) MUST pass"
    )


async def _seed_area_and_level(owner_conn: AsyncConnection, org_id: str) -> str:
    """One Area with one Level in ``org_id``; returns the Level id."""
    area_id = str(uuid.uuid4())
    level_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :o, :n)"),
        {"id": area_id, "o": org_id, "n": f"Area {area_id[:8]}"},
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO area_levels (id, org_id, area_id, level_number, alias) "
            "VALUES (:id, :o, :a, 1, 'Base')"
        ),
        {"id": level_id, "o": org_id, "a": area_id},
    )
    await owner_conn.commit()
    return level_id


async def test_login_after_deleting_a_pending_user_self_provisions_without_subject(
    adapter: PostgresIdentityAdapter,
    owner_conn: AsyncConnection,
    org: str,
    app_engine_url: str,
    self_service_enabled: None,
) -> None:
    """Spec identity-provisioning §Scenario: con self-service, el login posterior al
    borrado aprovisiona sin sujeto. Deliberate and declared: deleting a ``pending``
    cancels the invitation, it does not ban the person."""
    email = "deleted-pending-self-service@example.com"
    level_id = await _seed_area_and_level(owner_conn, org)
    user_id = await _insert_user(owner_conn, org_id=org, email=email, status="pending")
    await owner_conn.execute(
        sa.text("UPDATE users SET level_id = :l WHERE id = :id"), {"l": level_id, "id": user_id}
    )
    await owner_conn.commit()

    with _lifecycle_client(app_engine_url, org) as client:
        _delete_pending(client, user_id)
    assert await _rows_with_email(owner_conn, email) == [], "the delete MUST remove the row"

    identity = await adapter.resolve(email=email, sub="sub-after-delete", iat=_FRESH_IAT)

    assert identity.user_id != user_id, "a NEW row, not the deleted one"
    rows = await _rows_with_email(owner_conn, email)
    assert [(r.status, r.is_admin, r.level_id, r.subarea_id) for r in rows] == [
        ("active", False, None, None)
    ], rows


async def test_login_after_deleting_a_pending_user_without_self_service_returns_401(
    adapter: PostgresIdentityAdapter,
    owner_conn: AsyncConnection,
    org: str,
    app_engine_url: str,
) -> None:
    """Spec identity-provisioning §Scenario: sin self-service, el login posterior al
    borrado es 401 — the same as any email without a row."""
    email = "deleted-pending-no-self-service@example.com"
    user_id = await _insert_user(owner_conn, org_id=org, email=email, status="pending")

    with _lifecycle_client(app_engine_url, org) as client:
        _delete_pending(client, user_id)

    with pytest.raises(IdentityResolutionError):
        await adapter.resolve(email=email, sub="sub-after-delete-401", iat=_FRESH_IAT)
    assert await _rows_with_email(owner_conn, email) == [], "no row MUST be created"


# ---------------------------------------------------------------------------
# edit-user-display-name: an edited name survives the login
# (identity-provisioning §un-nombre-editado-sobrevive-al-login)
# ---------------------------------------------------------------------------


def _rename_via_api(client: Any, user_id: str, display_name: str) -> None:
    resp = client.put(
        f"/users/{user_id}/display-name",
        json={"display_name": display_name},
        headers=_LIFECYCLE_BEARER,
    )
    assert resp.status_code == 200, f"rename: {resp.status_code}: {resp.text}"


async def _display_name_of(owner_conn: AsyncConnection, user_id: str) -> tuple[str, str]:
    row = (
        await owner_conn.execute(
            sa.text("SELECT status, display_name FROM users WHERE id = :id"), {"id": user_id}
        )
    ).one()
    await owner_conn.commit()
    return str(row.status), str(row.display_name)


async def test_first_login_of_a_renamed_pending_user_keeps_the_edited_name(
    adapter: PostgresIdentityAdapter,
    owner_conn: AsyncConnection,
    org: str,
    app_engine_url: str,
) -> None:
    """Spec identity-provisioning §Scenario: un pending renombrado conserva el nombre
    al activarse.

    The activation ``UPDATE`` runs with a ``name`` claim that differs from the
    edited name: the row MUST end ``active`` with the EDITED name, and the
    resolved identity carries it too.
    """
    email = "renamed-pending@example.com"
    user_id = await _insert_user(
        owner_conn, org_id=org, email=email, status="pending", display_name="Ana Pérez"
    )
    with _lifecycle_client(app_engine_url, org) as client:
        _rename_via_api(client, user_id, "Ana María Pérez")

    identity = await adapter.resolve(
        email=email, sub="sub-renamed-pending", iat=_FRESH_IAT, raw={"name": "Ana P."}
    )

    assert identity.user_id == user_id
    assert identity.display_name == "Ana María Pérez"
    assert await _display_name_of(owner_conn, user_id) == ("active", "Ana María Pérez")


async def test_login_after_a_rename_keeps_the_edited_name(
    adapter: PostgresIdentityAdapter,
    owner_conn: AsyncConnection,
    org: str,
    app_engine_url: str,
) -> None:
    """Spec identity-provisioning §Scenario: un active renombrado conserva el nombre
    en el login siguiente."""
    email = "renamed-active@example.com"
    sub = "sub-renamed-active"
    user_id = await _insert_user(
        owner_conn,
        org_id=org,
        email=email,
        status="active",
        idp_subject=sub,
        display_name="Juan Viejo",
    )
    with _lifecycle_client(app_engine_url, org) as client:
        _rename_via_api(client, user_id, "Juan Gómez")

    identity = await adapter.resolve(email=email, sub=sub, iat=_FRESH_IAT, raw={"name": "J. G."})

    assert identity.display_name == "Juan Gómez"
    assert await _display_name_of(owner_conn, user_id) == ("active", "Juan Gómez")
