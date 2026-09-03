"""Integration tests: `areas` schema, RLS, and role_grants area-scope wiring (S4).

Spec: rls-multitenancy
  §areas-y-projects-area-id-con-rls
Spec: identity-provisioning
  §resolucion-de-permisos-a-tres-niveles-mas-especifico-gana (area wiring, end to end)
Design: §1.2 (areas DDL), §2 (resolution rule), §6 (area -> project_id set)

Strict TDD (task 6.1/6.2/6.3): written BEFORE the migration existed — RED
confirmed against the unmigrated schema (`relation "areas" does not exist` /
`column "area_id" does not exist`). The pure-function resolution rule
(`resolve_effective_grants`) already supports the `"area"` scope as of task
2.1 — see `tests/unit/test_resolution.py` — so the genuinely NEW production
code this file drives is (a) the migration and (b) wiring
`PostgresIdentityAdapter` to actually fetch `area_id` / area membership
instead of the hardcoded `areas={}` it shipped with in S1b.

THESE TESTS DO NOT RUN WITHOUT DOCKER
--------------------------------------
Every fixture skips when the Docker daemon is unreachable; with
``KB_REQUIRE_INTEGRATION=1`` a skip is fatal (``tests/support/integration_gate.py``).
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from mobeats_kb.infrastructure.persistence.postgres.identity_adapter import (
    PostgresIdentityAdapter,
)
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator

    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential
_IDENTITY_USER = "mobeats_identity"
_IDENTITY_PASSWORD = "mobeats_identity_dev"  # noqa: S105 - throwaway test container credential

ORG_A = str(uuid.uuid4())
ORG_B = str(uuid.uuid4())

# Same reasoning as test_identity_provisioning.py: tokens_valid_from is
# NOT NULL DEFAULT now(), so every successful resolve needs a fresh iat.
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
async def orgs(owner_engine_url: str) -> tuple[str, str]:
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        for org_id, name in ((ORG_A, "Org A"), (ORG_B, "Org B")):
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
            )
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT (id) DO NOTHING"),
                {"id": org_id, "n": name},
            )
    await engine.dispose()
    return ORG_A, ORG_B


@pytest.fixture
async def owner_conn(
    owner_engine_url: str, orgs: tuple[str, str]
) -> AsyncIterator[AsyncConnection]:
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


@pytest.fixture
async def app_conn(app_engine_url: str) -> AsyncIterator[AsyncConnection]:
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


@pytest.fixture
def identity_sessionmaker(identity_engine_url: str) -> async_sessionmaker[AsyncSession]:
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


async def _insert_area(owner_conn: AsyncConnection, *, org_id: str, name: str) -> str:
    area_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
    )
    await owner_conn.execute(
        sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :org, :n)"),
        {"id": area_id, "org": org_id, "n": name},
    )
    await owner_conn.commit()
    return area_id


async def _insert_project(
    owner_conn: AsyncConnection, *, org_id: str, name: str, area_id: str | None = None
) -> str:
    project_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO collections (id, org_id, name, area_id) VALUES (:id, :org, :n, :area)"
        ),
        {"id": project_id, "org": org_id, "n": name, "area": area_id},
    )
    await owner_conn.commit()
    return project_id


async def _insert_user(
    owner_conn: AsyncConnection,
    *,
    org_id: str,
    email: str,
    status: str = "active",
    idp_subject: str | None = None,
) -> str:
    user_id = str(uuid.uuid4())
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO users (id, org_id, email, display_name, status, idp_subject) "
            "VALUES (:id, :org, :email, :name, :status, :sub)"
        ),
        {
            "id": user_id,
            "org": org_id,
            "email": email,
            "name": email.split("@")[0],
            "status": status,
            "sub": idp_subject,
        },
    )
    await owner_conn.commit()
    return user_id


async def _insert_role_grant(
    owner_conn: AsyncConnection,
    *,
    org_id: str,
    user_id: str,
    scope_type: str,
    role: str,
    area_id: str | None = None,
    collection_id: str | None = None,
) -> None:
    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
    )
    await owner_conn.execute(
        sa.text(
            "INSERT INTO role_grants (id, org_id, user_id, scope_type, area_id, "
            "collection_id, role) VALUES (:id, :org, :uid, :scope, :area, :coll, :role)"
        ),
        {
            "id": str(uuid.uuid4()),
            "org": org_id,
            "uid": user_id,
            "scope": scope_type,
            "area": area_id,
            "coll": collection_id,
            "role": role,
        },
    )
    await owner_conn.commit()


# ---------------------------------------------------------------------------
# rls-multitenancy §role-grants-alcance-polimorfico-org-area-collection-con-rls
#
# Task 2.2 (S1b — org/collection scope) shipped `role_grants`, its composite
# FKs, and its two partial unique indexes without any test of its own; only
# the LATER `area` extension (below) ever got equivalents. Modeled 1:1 on
# `test_collection_area_id_cannot_cross_org` / `test_areas_isolated_by_org_guc` /
# `test_second_area_scope_grant_for_the_same_area_is_rejected`, reusing the
# same fixtures and `_insert_*` helpers.
# ---------------------------------------------------------------------------


async def test_role_grant_collection_cannot_cross_org(
    owner_conn: AsyncConnection, orgs: tuple[str, str]
) -> None:
    """Un grant de collection no puede cruzar de org (FK compuesta (collection_id, org_id))."""
    org_a, org_b = orgs
    project_of_b = await _insert_project(
        owner_conn, org_id=org_b, name="Project B for collection FK test"
    )
    user_of_a = await _insert_user(
        owner_conn,
        org_id=org_a,
        email="collection-fk-guard@example.com",
        idp_subject="sub-collection-fk",
    )

    with pytest.raises(IntegrityError):
        await _insert_role_grant(
            owner_conn,
            org_id=org_a,
            user_id=user_of_a,
            scope_type="collection",
            role="analyst",
            collection_id=project_of_b,
        )


async def test_role_grants_isolated_by_org_guc(
    owner_conn: AsyncConnection, app_conn: AsyncConnection, orgs: tuple[str, str]
) -> None:
    """RLS aísla `role_grants` por organización."""
    org_a, org_b = orgs
    user_a1 = await _insert_user(
        owner_conn, org_id=org_a, email="grant-isolation-a1@example.com", idp_subject="sub-grant-a1"
    )
    user_a2 = await _insert_user(
        owner_conn, org_id=org_a, email="grant-isolation-a2@example.com", idp_subject="sub-grant-a2"
    )
    user_b1 = await _insert_user(
        owner_conn, org_id=org_b, email="grant-isolation-b1@example.com", idp_subject="sub-grant-b1"
    )
    project_a = await _insert_project(
        owner_conn, org_id=org_a, name="Project A for grant isolation"
    )

    await _insert_role_grant(
        owner_conn, org_id=org_a, user_id=user_a1, scope_type="org", role="org_admin"
    )
    await _insert_role_grant(
        owner_conn,
        org_id=org_a,
        user_id=user_a2,
        scope_type="collection",
        role="analyst",
        collection_id=project_a,
    )
    await _insert_role_grant(
        owner_conn, org_id=org_b, user_id=user_b1, scope_type="org", role="org_admin"
    )

    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_a}
        )
        rows = (await app_conn.execute(sa.text("SELECT org_id FROM role_grants"))).fetchall()

    assert rows, "expected at least the org A role_grants seeded by this test"
    assert all(str(r[0]) == org_a for r in rows), (
        "an org B role_grant leaked into an org A GUC-scoped SELECT on `role_grants`"
    )


async def test_second_org_scope_grant_for_same_user_rejected(
    owner_conn: AsyncConnection, orgs: tuple[str, str]
) -> None:
    """A lo sumo un grant de alcance org por usuario — índice único parcial `role_grants_org_uq`.

    This is what lets `require_org` (identity_adapter) take `next(...)` over the
    raw org-scope grants and treat the result as THE org grant: without this
    index, a second org-scope row for the same user would make that pick
    arbitrary instead of deterministic.
    """
    org_a, _org_b = orgs
    user_id = await _insert_user(
        owner_conn, org_id=org_a, email="org-scope-unique@example.com", idp_subject="sub-org-unique"
    )

    await _insert_role_grant(
        owner_conn, org_id=org_a, user_id=user_id, scope_type="org", role="org_admin"
    )
    with pytest.raises(IntegrityError):
        await _insert_role_grant(
            owner_conn, org_id=org_a, user_id=user_id, scope_type="org", role="viewer"
        )


# ---------------------------------------------------------------------------
# rls-multitenancy §areas-y-projects-area-id-con-rls
# ---------------------------------------------------------------------------


async def test_areas_isolated_by_org_guc(
    owner_conn: AsyncConnection, app_conn: AsyncConnection, orgs: tuple[str, str]
) -> None:
    """RLS aísla `areas` por organización."""
    org_a, org_b = orgs
    await _insert_area(owner_conn, org_id=org_a, name="Area A1")
    await _insert_area(owner_conn, org_id=org_a, name="Area A2")
    await _insert_area(owner_conn, org_id=org_b, name="Area B1")

    async with app_conn.begin():
        await app_conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_a}
        )
        rows = (await app_conn.execute(sa.text("SELECT org_id FROM areas"))).fetchall()

    assert rows, "expected at least the org A areas seeded by this test"
    assert all(str(r[0]) == org_a for r in rows), (
        "an org B area leaked into an org A GUC-scoped SELECT on `areas`"
    )


async def test_collection_area_id_cannot_cross_org(
    owner_conn: AsyncConnection, orgs: tuple[str, str]
) -> None:
    """Un área no puede referenciarse desde otra organización (FK compuesta)."""
    org_a, org_b = orgs
    area_of_a = await _insert_area(owner_conn, org_id=org_a, name="Area cross-org guard")
    collection_of_b = await _insert_project(
        owner_conn, org_id=org_b, name="Collection B for FK test"
    )

    await owner_conn.execute(
        sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_b}
    )
    with pytest.raises(IntegrityError):
        await owner_conn.execute(
            sa.text("UPDATE collections SET area_id = :area WHERE id = :pid"),
            {"area": area_of_a, "pid": collection_of_b},
        )
        await owner_conn.commit()


async def test_area_grant_with_collection_id_also_set_is_rejected(
    owner_conn: AsyncConnection, orgs: tuple[str, str]
) -> None:
    """Un grant de área no puede tener también collection_id (role_grants_scope_shape)."""
    org_a, _org_b = orgs
    area_id = await _insert_area(owner_conn, org_id=org_a, name="Area shape guard")
    project_id = await _insert_project(owner_conn, org_id=org_a, name="Project shape guard")
    user_id = await _insert_user(
        owner_conn, org_id=org_a, email="shape-guard@example.com", idp_subject="sub-shape"
    )

    with pytest.raises(IntegrityError):
        await _insert_role_grant(
            owner_conn,
            org_id=org_a,
            user_id=user_id,
            scope_type="area",
            role="analyst",
            area_id=area_id,
            collection_id=project_id,
        )


async def test_second_area_scope_grant_for_the_same_area_is_rejected(
    owner_conn: AsyncConnection, orgs: tuple[str, str]
) -> None:
    """A lo sumo un grant por (usuario, área) — índice único parcial `role_grants_area_uq`."""
    org_a, _org_b = orgs
    area_id = await _insert_area(owner_conn, org_id=org_a, name="Area uniqueness guard")
    user_id = await _insert_user(
        owner_conn, org_id=org_a, email="area-unique@example.com", idp_subject="sub-unique"
    )

    await _insert_role_grant(
        owner_conn, org_id=org_a, user_id=user_id, scope_type="area", role="viewer", area_id=area_id
    )
    with pytest.raises(IntegrityError):
        await _insert_role_grant(
            owner_conn,
            org_id=org_a,
            user_id=user_id,
            scope_type="area",
            role="analyst",
            area_id=area_id,
        )


# ---------------------------------------------------------------------------
# identity-provisioning §resolucion-de-permisos-a-tres-niveles-mas-especifico-gana
# — the ADAPTER wiring, end to end (task 6.3 GREEN)
# ---------------------------------------------------------------------------


async def test_adapter_resolves_area_grant_to_its_collections(
    adapter: PostgresIdentityAdapter,
    owner_conn: AsyncConnection,
    orgs: tuple[str, str],
) -> None:
    """An `area`-scoped grant MUST expand to every collection that area contains.

    Mutation target (task 6.1/6.3): removing the area-membership fetch (or
    leaving ``areas={}`` hardcoded in ``PostgresIdentityAdapter.resolve``) MUST
    make this test die — an area grant that resolves to zero collections is
    an area grant that authorizes nothing.
    """
    org_a, _org_b = orgs
    area_id = await _insert_area(owner_conn, org_id=org_a, name="Area wiring test")
    project_in_area_1 = await _insert_project(
        owner_conn, org_id=org_a, name="In-area 1", area_id=area_id
    )
    project_in_area_2 = await _insert_project(
        owner_conn, org_id=org_a, name="In-area 2", area_id=area_id
    )
    # A collection OUTSIDE the area — must NOT be granted by the area grant.
    await _insert_project(owner_conn, org_id=org_a, name="Outside the area")

    email = "area-wiring@example.com"
    user_id = await _insert_user(
        owner_conn, org_id=org_a, email=email, status="active", idp_subject="sub-area-wiring"
    )
    await _insert_role_grant(
        owner_conn,
        org_id=org_a,
        user_id=user_id,
        scope_type="area",
        role="analyst",
        area_id=area_id,
    )

    identity = await adapter.resolve(email=email, sub="sub-area-wiring", iat=_FRESH_IAT)

    assert set(identity.project_ids) == {project_in_area_1, project_in_area_2}, (
        f"expected exactly the area's two collections, got {identity.project_ids!r}"
    )
    assert identity.roles == {
        project_in_area_1: "analyst",
        project_in_area_2: "analyst",
    }


async def test_adapter_resolves_area_grant_with_no_collections_to_empty_set(
    adapter: PostgresIdentityAdapter,
    owner_conn: AsyncConnection,
    orgs: tuple[str, str],
) -> None:
    """An area grant for an area with ZERO collections resolves to nothing, not an error."""
    org_a, _org_b = orgs
    empty_area_id = await _insert_area(owner_conn, org_id=org_a, name="Area with no projects")

    email = "area-empty-wiring@example.com"
    user_id = await _insert_user(
        owner_conn, org_id=org_a, email=email, status="active", idp_subject="sub-area-empty"
    )
    await _insert_role_grant(
        owner_conn,
        org_id=org_a,
        user_id=user_id,
        scope_type="area",
        role="analyst",
        area_id=empty_area_id,
    )

    identity = await adapter.resolve(email=email, sub="sub-area-empty", iat=_FRESH_IAT)

    assert identity.project_ids == ()
    assert identity.roles == {}


async def test_adapter_collection_grant_still_wins_over_area_grant(
    adapter: PostgresIdentityAdapter,
    owner_conn: AsyncConnection,
    orgs: tuple[str, str],
) -> None:
    """Specificity survives real DB wiring: a collection grant beats an area grant.

    Mutation target (task 6.3): inverting the area/collection precedence in
    ``resolve_effective_grants`` MUST make this test die too — it exercises the
    same collision the pure-function unit test does, but through the real
    adapter and real rows, not hand-built ``Grant`` tuples.
    """
    org_a, _org_b = orgs
    area_id = await _insert_area(owner_conn, org_id=org_a, name="Area precedence test")
    collection_id = await _insert_project(
        owner_conn, org_id=org_a, name="Precedence collection", area_id=area_id
    )

    email = "area-precedence@example.com"
    user_id = await _insert_user(
        owner_conn, org_id=org_a, email=email, status="active", idp_subject="sub-precedence"
    )
    await _insert_role_grant(
        owner_conn,
        org_id=org_a,
        user_id=user_id,
        scope_type="area",
        role="analyst",
        area_id=area_id,
    )
    await _insert_role_grant(
        owner_conn,
        org_id=org_a,
        user_id=user_id,
        scope_type="collection",
        role="viewer",
        collection_id=collection_id,
    )

    identity = await adapter.resolve(email=email, sub="sub-precedence", iat=_FRESH_IAT)

    assert identity.roles[collection_id] == "viewer", (
        "the collection-scoped grant MUST win over the area-scoped grant on "
        "the collection they both cover"
    )
