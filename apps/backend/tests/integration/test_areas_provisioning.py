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

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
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


# PR2b (2b.4): SE RETIRARON `_insert_role_grant` Y LOS OCHO TESTS QUE LO USABAN
#
# `test_role_grant_collection_cannot_cross_org`,
# `test_role_grants_isolated_by_org_guc`,
# `test_second_org_scope_grant_for_same_user_rejected`,
# `test_area_grant_with_collection_id_also_set_is_rejected`,
# `test_second_area_scope_grant_for_the_same_area_is_rejected`,
# `test_adapter_resolves_area_grant_to_its_collections`,
# `test_adapter_resolves_area_grant_with_no_collections_to_empty_set` y
# `test_adapter_collection_grant_still_wins_over_area_grant`.
#
# NO es un reapuntado disfrazado: en cada uno lo que desaparece es el SUJETO de
# la afirmacion, no solo su tabla.
#
# - El vector cross-tenant de un grant y el aislamiento por `org_id` se mudaron
#   a `level_area_access` en la unidad 2b.2: los dos tests CRITICAL y
#   `test_rls_level_area_access_filtered_by_org` (`test_rls_multitenancy.py`).
# - "un segundo grant de alcance `org` para el mismo usuario es rechazado" es
#   IRREPRESENTABLE: no hay alcance `org` en el modelo nuevo. El sujeto Admin es
#   una fila con `subject_kind='admin'` y su unicidad la garantiza
#   `level_area_access_admin_uq`.
# - "un grant de area no puede tener tambien `collection_id`" tampoco: la tabla
#   nueva NO TIENE `collection_id`. Una coleccion se identifica por
#   `(area_id, sensitivity)`, asi que la forma que ese test prohibia no es
#   escribible. Lo que si queda cubierto es la forma del SUJETO
#   (`test_level_area_access_rejects_a_row_whose_subject_shape_is_wrong`).
# - "a lo sumo un grant por (usuario, area)" pasa a ser
#   "(nivel, area, sensibilidad)": `level_area_access_level_uq`.
# - Los TRES tests del adapter probaban la EXPANSION de un grant de area al
#   conjunto de colecciones, y el most-specific-wins entre alcances. El modelo
#   nuevo no expande —un grant ya nombra `(area, sensibilidad)` y la coleccion se
#   identifica por esa pareja— y no compara: UNE.
#   `test_sensitivity_grants_are_independent_not_hierarchical` y
#   `test_overlapping_grants_are_unioned_not_ranked`
#   (`tests/unit/services/test_access_resolution.py`) son su reemplazo, y
#   afirman lo CONTRARIO a proposito.
#
# El delta de `rls-multitenancy` lo declara escenario por escenario, en el
# bloque `REMOVED role-grants-alcance-polimorfico-org-area-collection-con-rls`.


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
