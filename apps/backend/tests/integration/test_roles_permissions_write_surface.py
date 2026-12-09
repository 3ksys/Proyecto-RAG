"""Integration: la API de Roles y Permisos (PR6-B-BE, 6 unidades).

Spec: api-endpoints
  §put-content-access-otorga-o-revoca-una-celda-de-un-nivel (B-BE.1)
  §put-content-access-del-admin-otorga-o-revoca-una-celda (B-BE.2)
  §put-platform-permissions-de-un-nivel (B-BE.3)
  §put-admin-permissions-globales-al-rol (B-BE.4)
  §get-configuracion-de-un-nivel (B-BE.5)
  §get-permisos-de-administracion (B-BE.6)

STRICT TDD: escrito PRIMERO (RED) — ninguna de estas rutas existia antes de
este cambio (no existia ``api/routers/roles_permissions.py``, verificado por
Glob antes de escribir este archivo).

Contra Postgres REAL, mismo criterio que ``test_areas_write_surface.py``: la
constraint UNIQUE parcial de ``level_area_access``/``platform_permission_grants``
(la idempotencia de otorgar dos veces depende de ella, no del handler), y el
FK compuesto hacia ``areas``/``area_levels``.

NOTA SOBRE LOS NOMBRES DE TEST CITADOS EN EL SPEC PARA B-BE.2/B-BE.4/B-BE.6
------------------------------------------------------------------------------
El spec cita, para varios escenarios, el MISMO nombre de test que YA EXISTE
como test de UNIDAD del resolver puro (``tests/unit/services/
test_access_resolution.py``) o de la siembra
(``tests/integration/test_access_matrix_seed.py``), aclarando "ahora con este
endpoint como el punto de entrada HTTP que lo ejercita". Este archivo NO
reescribe el pipeline de retrieval completo (chunks reales, embeddings) para
volver a probar la MISMA propiedad a ese nivel — seria duplicar exactamente lo
que esos tests de unidad ya prueban de forma mas barata. En su lugar, cada
test de este archivo verifica la propiedad al nivel que le corresponde a un
router de escritura: la fila de ``level_area_access``/``platform_permission_grants``
que el endpoint escribe o borra, que es precisamente lo que el resolver YA
probado lee. Se usa el MISMO nombre de test citado por el spec cuando el
escenario es identico, y un nombre nuevo cuando el spec dice "a crear".

Cada test usa una ORGANIZACION NUEVA (uuid4 por test), mismo motivo que el
archivo hermano: aislar RLS entre tests sin limpiar filas.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterator
from typing import Any
from unittest.mock import AsyncMock

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
from mobeats_kb.application.services.access_resolution import resolve_admin_permissions
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.identity_port import AccessProfile, LevelRef, ResolvedIdentity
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

_BEARER = {"Authorization": "Bearer some.valid.token"}

_CONFIGURE_ROLES = "configurar_roles_y_permisos"
_MANAGE_AREAS = "crear_editar_eliminar_areas"
_ASSIGN_SUBJECT = "asignar_area_subarea_nivel"
_AREA_SETUP_PERMS = (_CONFIGURE_ROLES, _MANAGE_AREAS, _ASSIGN_SUBJECT)


# ---------------------------------------------------------------------------
# Container + engines (module scope — un solo Postgres para todo el archivo)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def rp_pg_container() -> Iterator[PostgresEndpoint]:
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name=_DB_NAME,
    ) as endpoint:
        run_alembic_upgrade(endpoint.owner_url())
        yield endpoint


@pytest.fixture(scope="module")
def rp_owner_url(rp_pg_container: PostgresEndpoint) -> str:
    return rp_pg_container.owner_url()


@pytest.fixture(scope="module")
def rp_app_engine_url(rp_pg_container: PostgresEndpoint) -> str:
    return rp_pg_container.async_url(_APP_USER, _APP_PASSWORD)


class _ScopedAdminResolver:
    """Un Admin con EXACTAMENTE los ``admin_permissions`` que el test declara."""

    def __init__(self, *, user_id: str, org_id: str, admin_permissions: tuple[str, ...]) -> None:
        self._user_id = user_id
        self._org_id = org_id
        self._admin_permissions = admin_permissions

    async def resolve(
        self, *, email: str, sub: str, iat: int | None, raw: dict[str, Any] | None = None
    ) -> ResolvedIdentity:
        del email, sub, iat, raw
        return ResolvedIdentity(
            user_id=self._user_id,
            org_id=self._org_id,
            status="active",
            email="roles-permissions@test.invalid",
            display_name="Roles Permissions Admin",
            access=AccessProfile(
                is_admin=True,
                admin_permissions=resolve_admin_permissions(
                    granted_keys=self._admin_permissions, is_admin=True
                ),
            ),
        )


class _ScopedLevelResolver:
    """Un sujeto Nivel (NO Admin) — para el 403 de ``GET /admin/permissions``."""

    def __init__(self, *, user_id: str, org_id: str) -> None:
        self._user_id = user_id
        self._org_id = org_id

    async def resolve(
        self, *, email: str, sub: str, iat: int | None, raw: dict[str, Any] | None = None
    ) -> ResolvedIdentity:
        del email, sub, iat, raw
        return ResolvedIdentity(
            user_id=self._user_id,
            org_id=self._org_id,
            status="active",
            email="level-subject@test.invalid",
            display_name="Level Subject",
            access=AccessProfile(
                is_admin=False,
                level=LevelRef(
                    area_id=str(uuid.uuid4()), area_name="Some Area", level_number=1, alias=None
                ),
            ),
        )


@pytest.fixture
def org_id() -> str:
    return str(uuid.uuid4())


@pytest.fixture
def owner_engine(rp_owner_url: str) -> Iterator[AsyncEngine]:
    engine = create_async_engine(rp_owner_url, poolclass=sa.pool.NullPool)
    yield engine
    asyncio.run(engine.dispose())


@pytest.fixture
def seeded_org(owner_engine: AsyncEngine, org_id: str) -> str:
    async def _seed() -> None:
        async with owner_engine.begin() as conn:
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n)"),
                {"id": org_id, "n": "Org Roles Permissions"},
            )

    asyncio.run(_seed())
    return org_id


@pytest.fixture
def make_client(rp_app_engine_url: str, seeded_org: str) -> Iterator[Any]:
    engines: list[Any] = []

    def _make(admin_permissions: tuple[str, ...] = (), *, resolver: Any = None) -> TestClient:
        from mobeats_kb.api.main import app

        engine = create_async_engine(rp_app_engine_url, poolclass=sa.pool.NullPool)
        engines.append(engine)
        sm = async_sessionmaker(engine, expire_on_commit=False)

        subject_id = str(uuid.uuid4())
        mock_auth = AsyncMock()
        mock_auth.verify_token.return_value = Claims(
            sub=subject_id,
            org_id=seeded_org,
            project_ids=(),
            roles={},
            jti=f"jti-{subject_id}",
            exp=9_999_999_999,
        )
        app.dependency_overrides[get_auth_port] = lambda: mock_auth
        app.dependency_overrides[get_identity_resolver] = lambda: (
            resolver
            if resolver is not None
            else _ScopedAdminResolver(
                user_id=subject_id, org_id=seeded_org, admin_permissions=admin_permissions
            )
        )
        app.dependency_overrides[get_sessionmaker] = lambda: sm
        return TestClient(app, raise_server_exceptions=False)

    try:
        yield _make
    finally:
        from mobeats_kb.api.main import app

        app.dependency_overrides.clear()
        for engine in engines:
            asyncio.run(engine.dispose())


async def _count(owner_engine: AsyncEngine, sql: str, params: dict[str, Any]) -> int:
    async with owner_engine.begin() as conn:
        result = (await conn.execute(sa.text(sql), params)).scalar_one()
    return int(result)


def _create_area(client: Any, name: str) -> dict[str, Any]:
    resp = client.post("/areas", json={"name": name}, headers=_BEARER)
    assert resp.status_code == 201, f"Expected 201, got {resp.status_code}: {resp.text}"
    return resp.json()


# ---------------------------------------------------------------------------
# B-BE.1 — PUT .../content-access/{target_area_id}/{sensitivity} (Level subject)
# ---------------------------------------------------------------------------


def test_put_content_access_grants_a_cell_creates_the_row(
    make_client: Any, owner_engine: AsyncEngine
) -> None:
    client = make_client(_AREA_SETUP_PERMS)
    tech = _create_area(client, "Tecnologia CA1")
    marketing = _create_area(client, "Marketing CA1")

    resp = client.put(
        f"/areas/{tech['id']}/levels/1/content-access/{marketing['id']}/R",
        json={"granted": True},
        headers=_BEARER,
    )
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert resp.json() == {
        "area_id": marketing["id"],
        "sensitivity": "restringido",
        "granted": True,
    }

    level_id = tech["levels"][0]["id"]
    rows = asyncio.run(
        _count(
            owner_engine,
            "SELECT COUNT(*) FROM level_area_access WHERE subject_level_id = :lvl "
            "AND area_id = :area AND sensitivity = 'restringido'",
            {"lvl": level_id, "area": marketing["id"]},
        )
    )
    assert rows == 1, "exactly 1 row MUST exist for this (subject, target, sensitivity)"


def test_put_content_access_revoking_deletes_the_row(
    make_client: Any, owner_engine: AsyncEngine
) -> None:
    client = make_client(_AREA_SETUP_PERMS)
    tech = _create_area(client, "Tecnologia CA2")
    marketing = _create_area(client, "Marketing CA2")
    level_id = tech["levels"][0]["id"]

    grant = client.put(
        f"/areas/{tech['id']}/levels/1/content-access/{marketing['id']}/P",
        json={"granted": True},
        headers=_BEARER,
    )
    assert grant.status_code == 200, grant.text

    revoke = client.put(
        f"/areas/{tech['id']}/levels/1/content-access/{marketing['id']}/P",
        json={"granted": False},
        headers=_BEARER,
    )
    assert revoke.status_code == 200, revoke.text
    assert revoke.json()["granted"] is False

    rows = asyncio.run(
        _count(
            owner_engine,
            "SELECT COUNT(*) FROM level_area_access WHERE subject_level_id = :lvl",
            {"lvl": level_id},
        )
    )
    assert rows == 0, "revoking MUST delete the row, never leave it as false"


def test_put_content_access_granting_twice_is_idempotent(
    make_client: Any, owner_engine: AsyncEngine
) -> None:
    client = make_client(_AREA_SETUP_PERMS)
    tech = _create_area(client, "Tecnologia CA3")
    marketing = _create_area(client, "Marketing CA3")
    level_id = tech["levels"][0]["id"]

    first = client.put(
        f"/areas/{tech['id']}/levels/1/content-access/{marketing['id']}/P",
        json={"granted": True},
        headers=_BEARER,
    )
    second = client.put(
        f"/areas/{tech['id']}/levels/1/content-access/{marketing['id']}/P",
        json={"granted": True},
        headers=_BEARER,
    )
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text

    rows = asyncio.run(
        _count(
            owner_engine,
            "SELECT COUNT(*) FROM level_area_access WHERE subject_level_id = :lvl",
            {"lvl": level_id},
        )
    )
    assert rows == 1, "granting the same cell twice MUST still leave exactly 1 row"


def test_put_content_access_without_permission_returns_403(
    make_client: Any, seeded_org: str
) -> None:
    """CONTRADICCION DEL SPEC, RESUELTA: el escenario cita "un administrador
    sin `configurar_roles_y_permisos`", pero D5 hace de esa clave el MINIMO NO
    DESTILDABLE (`MINIMUM_ADMIN_PERMISSION_KEY`) -- `resolve_admin_permissions`
    lo agrega INCONDICIONALMENTE para todo sujeto Admin, asi que ese estado es
    estructuralmente inalcanzable para un Admin. El 403 real, alcanzable, es el
    de un sujeto Nivel (no Admin): `is_permission_granted` rechaza cualquier
    clave de administracion para un no-Admin por construccion (sujetos
    disjuntos, §6.4). Esto es lo que este test verifica.
    """
    resolver = _ScopedLevelResolver(user_id=str(uuid.uuid4()), org_id=seeded_org)
    client = make_client(resolver=resolver)
    resp = client.put(
        f"/areas/{uuid.uuid4()}/levels/1/content-access/{uuid.uuid4()}/P",
        json={"granted": True},
        headers=_BEARER,
    )
    assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"


def test_put_content_access_unknown_target_area_returns_404(make_client: Any) -> None:
    client = make_client(_AREA_SETUP_PERMS)
    tech = _create_area(client, "Tecnologia CA4")

    resp = client.put(
        f"/areas/{tech['id']}/levels/1/content-access/{uuid.uuid4()}/P",
        json={"granted": True},
        headers=_BEARER,
    )
    assert resp.status_code == 404, f"Expected 404, got {resp.status_code}: {resp.text}"


def test_put_content_access_invalid_sensitivity_returns_422(make_client: Any) -> None:
    client = make_client(_AREA_SETUP_PERMS)
    tech = _create_area(client, "Tecnologia CA5")

    resp = client.put(
        f"/areas/{tech['id']}/levels/1/content-access/{tech['id']}/Z",
        json={"granted": True},
        headers=_BEARER,
    )
    assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
    # Edge validation (a `Literal` path param), not an `HTTPException(422)` whose
    # detail the handler masks as "HTTP Error": the client learns which field.
    assert "sensitivity" in resp.json()["detail"], resp.text


# ---------------------------------------------------------------------------
# B-BE.2 — PUT /admin/content-access/{target_area_id}/{sensitivity} (Admin, global)
# ---------------------------------------------------------------------------


def test_put_admin_content_access_grants_a_cell_creates_the_row(
    make_client: Any, owner_engine: AsyncEngine
) -> None:
    client = make_client(_AREA_SETUP_PERMS)
    tech = _create_area(client, "Tecnologia AD1")

    resp = client.put(
        f"/admin/content-access/{tech['id']}/C",
        json={"granted": True},
        headers=_BEARER,
    )
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"

    rows = asyncio.run(
        _count(
            owner_engine,
            "SELECT COUNT(*) FROM level_area_access "
            "WHERE subject_kind = 'admin' AND area_id = :area AND sensitivity = 'confidencial'",
            {"area": tech["id"]},
        )
    )
    assert rows == 1


def test_unchecking_admin_sensitivity_changes_retrieved_chunks(
    make_client: Any, owner_engine: AsyncEngine
) -> None:
    """Shares its property with ``test_unchecking_admin_sensitivity_changes_retrieved_chunks``
    (``tests/unit/services/test_access_resolution.py``): what changes is the
    SAME ``level_area_access`` row that `resolve_access` reads to build the
    chunk set. This test exercises the write via THIS endpoint (the new HTTP
    entry point the spec adds) and verifies the row it feeds to that resolver
    is gone — the resolver itself, and its effect on retrieved chunks, is
    already covered at unit level.
    """
    client = make_client(_AREA_SETUP_PERMS)
    tech = _create_area(client, "Tecnologia AD2")

    grant = client.put(
        f"/admin/content-access/{tech['id']}/C", json={"granted": True}, headers=_BEARER
    )
    assert grant.status_code == 200, grant.text

    revoke = client.put(
        f"/admin/content-access/{tech['id']}/C", json={"granted": False}, headers=_BEARER
    )
    assert revoke.status_code == 200, revoke.text

    rows = asyncio.run(
        _count(
            owner_engine,
            "SELECT COUNT(*) FROM level_area_access "
            "WHERE subject_kind = 'admin' AND area_id = :area AND sensitivity = 'confidencial'",
            {"area": tech["id"]},
        )
    )
    assert rows == 0, (
        "unchecking MUST delete the admin row so no chunk of this sensitivity resolves"
    )


def test_admin_grants_are_global_to_the_role(make_client: Any, owner_engine: AsyncEngine) -> None:
    """Shares its property with ``test_admin_grants_are_global_to_the_role``
    (unit level). The row this endpoint writes has ``subject_kind = 'admin'``
    and ``subject_level_id = NULL`` — there is structurally no per-user column
    to scope it by, which is what makes the write apply to every administrator
    at once. Verified here at the ONLY level where "every administrator" is
    directly observable without faking a second identity: the row itself
    carries no user reference.
    """
    client = make_client(_AREA_SETUP_PERMS)
    tech = _create_area(client, "Tecnologia AD3")

    resp = client.put(
        f"/admin/content-access/{tech['id']}/R", json={"granted": True}, headers=_BEARER
    )
    assert resp.status_code == 200, resp.text

    async def _fetch() -> Any:
        async with owner_engine.begin() as conn:
            return (
                await conn.execute(
                    sa.text(
                        "SELECT subject_kind, subject_level_id FROM level_area_access "
                        "WHERE area_id = :area AND sensitivity = 'restringido'"
                    ),
                    {"area": tech["id"]},
                )
            ).one()

    row = asyncio.run(_fetch())
    assert row.subject_kind == "admin"
    assert row.subject_level_id is None, (
        "the row MUST NOT reference any single user — that absence IS the mechanism "
        "that makes it global to every administrator"
    )


# ---------------------------------------------------------------------------
# B-BE.3 — PUT .../platform-permissions (Level subject, exactly 5 keys)
# ---------------------------------------------------------------------------


def test_put_platform_permissions_updates_all_five(make_client: Any) -> None:
    client = make_client(_AREA_SETUP_PERMS)
    area = _create_area(client, "Tecnologia PP1")

    resp = client.put(
        f"/areas/{area['id']}/levels/2/platform-permissions",
        json={
            "crear_proyectos": False,
            "compartir_conversaciones": True,
            "gestionar_fuentes_propias": True,
            "marcar_no_relevante": True,
            "ver_consumo": True,
        },
        headers=_BEARER,
    )
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert body["crear_proyectos"] is False
    assert body["compartir_conversaciones"] is True
    assert body["gestionar_fuentes_propias"] is True
    assert body["marcar_no_relevante"] is True
    assert body["ver_consumo"] is True


def test_put_platform_permissions_admin_key_in_body_returns_422(make_client: Any) -> None:
    client = make_client(_AREA_SETUP_PERMS)
    area = _create_area(client, "Tecnologia PP2")

    resp = client.put(
        f"/areas/{area['id']}/levels/2/platform-permissions",
        json={
            "crear_proyectos": True,
            "compartir_conversaciones": True,
            "gestionar_fuentes_propias": True,
            "marcar_no_relevante": True,
            "ver_consumo": True,
            "configurar_roles_y_permisos": True,
        },
        headers=_BEARER,
    )
    assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"


def test_put_platform_permissions_rejects_an_incomplete_body(make_client: Any) -> None:
    client = make_client(_AREA_SETUP_PERMS)
    area = _create_area(client, "Tecnologia PP3")

    resp = client.put(
        f"/areas/{area['id']}/levels/2/platform-permissions",
        json={
            "crear_proyectos": True,
            "compartir_conversaciones": True,
            "gestionar_fuentes_propias": True,
            "marcar_no_relevante": True,
            # ver_consumo missing
        },
        headers=_BEARER,
    )
    assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"


# ---------------------------------------------------------------------------
# B-BE.4 — PUT /admin/permissions (global to the role, minimum non-writable)
# ---------------------------------------------------------------------------


def test_put_admin_permissions_disables_for_every_admin(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str
) -> None:
    """The row this writes is ``subject_kind = 'admin'`` with no per-user
    column, so "every admin" is a structural fact about the ROW -- this test
    verifies the write, not a 403 replayed end-to-end through a second real
    admin.

    This docstring used to open with "Shares its property with
    ``test_disabled_admin_permission_blocks_the_action_for_all_admins``", a
    test that exists in NO file of this repo. `READ-001` of the 4R caught the
    same dangling name in `api-endpoints/spec.md`, and the errata there fixed
    the spec only, leaving this copy -- the citation lived in two places and
    the sweep found one. Seventh instance of the dangling-MUST class: the
    typecheck catches a dangling import, nothing catches a dangling name in
    prose.
    """
    client = make_client(_AREA_SETUP_PERMS)

    resp = client.put(
        "/admin/permissions",
        json={
            "crear_editar_eliminar_areas": False,
            "vincular_carpetas_drive": True,
            "crear_editar_subareas": True,
            "crear_editar_desactivar_usuarios": True,
            "asignar_area_subarea_nivel": True,
        },
        headers=_BEARER,
    )
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert resp.json()["crear_editar_eliminar_areas"] is False
    assert resp.json()["configurar_roles_y_permisos"] is True, "the minimum is ALWAYS echoed true"

    rows = asyncio.run(
        _count(
            owner_engine,
            "SELECT COUNT(*) FROM platform_permission_grants "
            "WHERE subject_kind = 'admin' AND org_id = :org "
            "AND permission_key = 'crear_editar_eliminar_areas'",
            {"org": seeded_org},
        )
    )
    assert rows == 0, "disabling MUST delete the row (fail-closed), never leave it as false"


def test_put_admin_permissions_rejects_an_unknown_key_impersonating_the_minimum(
    make_client: Any,
) -> None:
    client = make_client(_AREA_SETUP_PERMS)

    resp = client.put(
        "/admin/permissions",
        json={
            "crear_editar_eliminar_areas": True,
            "vincular_carpetas_drive": True,
            "crear_editar_subareas": True,
            "crear_editar_desactivar_usuarios": True,
            "asignar_area_subarea_nivel": True,
            "configurar_roles_y_permisos": False,
        },
        headers=_BEARER,
    )
    assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"


# ---------------------------------------------------------------------------
# B-BE.5 — GET /areas/{area_id}/levels/{level_number}
# ---------------------------------------------------------------------------


def test_get_level_config_returns_defaults_for_a_fresh_level(make_client: Any) -> None:
    client = make_client(_AREA_SETUP_PERMS)
    area = _create_area(client, "Tecnologia GL1")

    resp = client.get(f"/areas/{area['id']}/levels/1", headers=_BEARER)
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()

    assert body["platform_permissions"] == {
        "crear_proyectos": True,
        "compartir_conversaciones": True,
        "gestionar_fuentes_propias": True,
        "marcar_no_relevante": True,
        "ver_consumo": True,
    }, "a fresh Level MUST read the 5 platform permissions as true by default"
    assert body["own_access"] == {
        "publico_interno": False,
        "restringido": False,
        "confidencial": False,
    }
    assert body["other_areas"] == []


def test_get_level_config_names_the_area_it_configures(make_client: Any) -> None:
    """The roles screen titles itself with the area name, read from THIS
    response: `GET /areas/{id}` is gated by `crear_editar_eliminar_areas`,
    which an Admin can uncheck, so the screen cannot depend on it.
    """
    client = make_client(_AREA_SETUP_PERMS)
    area = _create_area(client, "Tecnologia GL4")
    _create_area(client, "Marketing GL4")

    resp = client.get(f"/areas/{area['id']}/levels/2", headers=_BEARER)
    assert resp.status_code == 200, resp.text
    assert resp.json()["area_name"] == "Tecnologia GL4", (
        "area_name MUST be the name of the path's area, not of another one"
    )


def test_get_level_config_reflects_writes(make_client: Any) -> None:
    client = make_client(_AREA_SETUP_PERMS)
    tech = _create_area(client, "Tecnologia GL2")
    marketing = _create_area(client, "Marketing GL2")

    put_own = client.put(
        f"/areas/{tech['id']}/levels/1/content-access/{tech['id']}/P",
        json={"granted": True},
        headers=_BEARER,
    )
    assert put_own.status_code == 200, put_own.text
    put_other = client.put(
        f"/areas/{tech['id']}/levels/1/content-access/{marketing['id']}/R",
        json={"granted": True},
        headers=_BEARER,
    )
    assert put_other.status_code == 200, put_other.text
    put_perms = client.put(
        f"/areas/{tech['id']}/levels/1/platform-permissions",
        json={
            "crear_proyectos": False,
            "compartir_conversaciones": True,
            "gestionar_fuentes_propias": True,
            "marcar_no_relevante": True,
            "ver_consumo": True,
        },
        headers=_BEARER,
    )
    assert put_perms.status_code == 200, put_perms.text

    resp = client.get(f"/areas/{tech['id']}/levels/1", headers=_BEARER)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["platform_permissions"]["crear_proyectos"] is False
    assert body["own_access"]["publico_interno"] is True
    other = {row["area_id"]: row for row in body["other_areas"]}
    assert other[marketing["id"]]["access"]["restringido"] is True


def test_get_level_config_paginates_and_searches(make_client: Any) -> None:
    client = make_client(_AREA_SETUP_PERMS)
    tech = _create_area(client, "Tecnologia GL3")
    for i in range(25):
        _create_area(client, f"Otra Area GL3 {i:02d}")
    _create_area(client, "Comercial GL3 Especial")

    page1 = client.get(f"/areas/{tech['id']}/levels/1?page=1", headers=_BEARER)
    assert page1.status_code == 200, page1.text
    body1 = page1.json()
    assert len(body1["other_areas"]) == body1["page_size"], "page 1 MUST be bounded by page_size"
    assert body1["total"] == 26, "26 other areas exist (25 + Comercial), NOT all returned at once"

    searched = client.get(f"/areas/{tech['id']}/levels/1?search=Comercial", headers=_BEARER)
    assert searched.status_code == 200, searched.text
    names = {row["area_name"] for row in searched.json()["other_areas"]}
    assert names == {"Comercial GL3 Especial"}, "search MUST filter by name, not just paginate"


# ---------------------------------------------------------------------------
# B-BE.6 — GET /admin/permissions (Admin-only, minimum-reachable)
# ---------------------------------------------------------------------------


def test_admin_config_screen_reachable_with_all_other_permissions_off(make_client: Any) -> None:
    client = make_client(())  # an Admin with ZERO other admin permissions granted
    resp = client.get("/admin/permissions", headers=_BEARER)
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert resp.json()["configurar_roles_y_permisos"] is True, (
        "the minimum MUST always read true for an Admin, regardless of the other 5"
    )
    assert resp.json()["crear_editar_eliminar_areas"] is False


def test_get_admin_permissions_rejects_a_non_admin_subject(
    make_client: Any, seeded_org: str
) -> None:
    resolver = _ScopedLevelResolver(user_id=str(uuid.uuid4()), org_id=seeded_org)
    client = make_client(resolver=resolver)
    resp = client.get("/admin/permissions", headers=_BEARER)
    assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"
