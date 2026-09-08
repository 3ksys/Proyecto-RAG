"""Integration: la superficie de escritura de Areas (PR6-A-BE, 7 unidades) y el
detalle de Area (A-FE.7, backend, agregado el 2026-09-06 sobre este mismo archivo).

Spec: api-endpoints
  §post-areas-crea-area-con-tres-carpetas-y-tres-niveles (A-BE.1)
  §patch-areas-edita-el-nombre (A-BE.2)
  §delete-areas-rechaza-si-el-area-esta-en-uso (A-BE.3)
  §subareas-crud-sin-impacto-de-acceso (A-BE.4/5/6)
  §put-carpetas-vincula-o-cambia-el-link-de-drive (A-BE.7)
  §get-areas-catalogo-asignable-con-niveles-y-subareas (folders_linked_count,
  agregado al mismo endpoint por A-BE)
  §get-detalle-de-area (A-FE.7) — `GET /areas/{area_id}`: el detalle por
  carpeta (sensitivity, drive_link, linked) que `get-areas` excluye a
  propósito. Cierra la referencia colgada que la propia fase de spec de PR6
  dejó (ver el requirement, agregado el 2026-09-06).

STRICT TDD: escrito PRIMERO (RED) — ninguna de estas rutas existia en
``api/routers/areas.py`` antes de este cambio (una unica ruta, ``GET
/areas``, verificado por grep de ``@router.``).

Contra Postgres REAL porque las tres propiedades que importan son del motor,
no del handler: la constraint UNIQUE (org_id, name) de `areas` (409 sin fila
huerfana), el FK compuesto de `level_area_access` -> `areas` (que hace
necesaria la limpieza explicita en el DELETE), y la clausula ``ON CONFLICT``
inexistente para duplicados de nombre.

Cada test usa una ORGANIZACION NUEVA (uuid4 por test): evita colisiones de la
constraint UNIQUE (org_id, name) entre tests que reutilizan el mismo nombre de
Area, y hace que RLS aisle cada test del resto sin tener que limpiar filas.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterator
from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.identity_port import AccessProfile, ResolvedIdentity
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential

_BEARER = {"Authorization": "Bearer some.valid.token"}

_MANAGE_AREAS = "crear_editar_eliminar_areas"
_MANAGE_SUBAREAS = "crear_editar_subareas"
_LINK_DRIVE_FOLDERS = "vincular_carpetas_drive"
#: GET /areas gatea con esta clave DISTINTA (asignar_area_subarea_nivel) — no
#: con `_MANAGE_AREAS`. Los tests que releen el catalogo via GET /areas para
#: verificar el efecto de un write MUST pedir tambien esta clave.
_ASSIGN_SUBJECT = "asignar_area_subarea_nivel"


# ---------------------------------------------------------------------------
# Container + engines (module scope — un solo Postgres para todo el archivo)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def write_pg_container() -> Iterator[PostgresEndpoint]:
    with postgres_endpoint(
        image=_PG_IMAGE,
        owner_user=_OWNER_USER,
        owner_password=_OWNER_PASSWORD,
        db_name=_DB_NAME,
    ) as endpoint:
        run_alembic_upgrade(endpoint.owner_url())
        yield endpoint


@pytest.fixture(scope="module")
def write_owner_url(write_pg_container: PostgresEndpoint) -> str:
    return write_pg_container.owner_url()


@pytest.fixture(scope="module")
def write_app_engine_url(write_pg_container: PostgresEndpoint) -> str:
    return write_pg_container.async_url(_APP_USER, _APP_PASSWORD)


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
            email="write-surface@test.invalid",
            display_name="Write Surface Admin",
            access=AccessProfile(is_admin=True, admin_permissions=self._admin_permissions),
        )


@pytest.fixture
def org_id() -> str:
    return str(uuid.uuid4())


@pytest.fixture
def owner_engine(write_owner_url: str) -> Iterator[AsyncEngine]:
    engine = create_async_engine(write_owner_url, poolclass=sa.pool.NullPool)
    yield engine
    asyncio.run(engine.dispose())


@pytest.fixture
def seeded_org(owner_engine: AsyncEngine, org_id: str) -> str:
    async def _seed() -> None:
        async with owner_engine.begin() as conn:
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n)"),
                {"id": org_id, "n": "Org Write Surface"},
            )

    asyncio.run(_seed())
    return org_id


@pytest.fixture
def make_client(write_app_engine_url: str, seeded_org: str) -> Iterator[Any]:
    engines: list[Any] = []

    def _make(admin_permissions: tuple[str, ...]) -> TestClient:
        from mobeats_kb.api.main import app

        engine = create_async_engine(write_app_engine_url, poolclass=sa.pool.NullPool)
        engines.append(engine)
        sm = async_sessionmaker(engine, expire_on_commit=False)

        admin_id = str(uuid.uuid4())
        mock_auth = AsyncMock()
        mock_auth.verify_token.return_value = Claims(
            sub=admin_id,
            org_id=seeded_org,
            project_ids=(),
            roles={},
            jti=f"jti-{admin_id}",
            exp=9_999_999_999,
        )
        app.dependency_overrides[get_auth_port] = lambda: mock_auth
        app.dependency_overrides[get_identity_resolver] = lambda: _ScopedAdminResolver(
            user_id=admin_id, org_id=seeded_org, admin_permissions=admin_permissions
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


async def _insert_area(owner_engine: AsyncEngine, *, org_id: str, name: str) -> str:
    area_id = str(uuid.uuid4())
    async with owner_engine.begin() as conn:
        await conn.execute(
            sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :o, :n)"),
            {"id": area_id, "o": org_id, "n": name},
        )
    return area_id


async def _insert_level(
    owner_engine: AsyncEngine, *, org_id: str, area_id: str, level_number: int
) -> str:
    level_id = str(uuid.uuid4())
    async with owner_engine.begin() as conn:
        await conn.execute(
            sa.text(
                "INSERT INTO area_levels (id, org_id, area_id, level_number) "
                "VALUES (:id, :o, :a, :n)"
            ),
            {"id": level_id, "o": org_id, "a": area_id, "n": level_number},
        )
    return level_id


async def _insert_level_access(
    owner_engine: AsyncEngine,
    *,
    org_id: str,
    subject_level_id: str,
    area_id: str,
    sensitivity: str = "publico_interno",
) -> None:
    async with owner_engine.begin() as conn:
        await conn.execute(
            sa.text(
                "INSERT INTO level_area_access "
                "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
                "VALUES (:id, :o, 'level', :lvl, :a, :s)"
            ),
            {
                "id": str(uuid.uuid4()),
                "o": org_id,
                "lvl": subject_level_id,
                "a": area_id,
                "s": sensitivity,
            },
        )


async def _insert_user_with_level(owner_engine: AsyncEngine, *, org_id: str, level_id: str) -> str:
    """Un usuario ``active`` con su Nivel asignado.

    ``users_active_requires_idp_subject`` exige un ``idp_subject`` no nulo
    para cualquier fila ``active`` — de otro modo el INSERT viola el CHECK.
    El valor en si es irrelevante para el bloqueo de borrado que este helper
    sirve: solo importa que ``level_id`` apunte al Nivel del Area.
    """
    user_id = str(uuid.uuid4())
    async with owner_engine.begin() as conn:
        await conn.execute(
            sa.text(
                "INSERT INTO users (id, org_id, email, display_name, status, "
                "level_id, idp_subject) "
                "VALUES (:id, :o, :email, :name, 'active', :lvl, :sub)"
            ),
            {
                "id": user_id,
                "o": org_id,
                "email": f"{user_id}@test.invalid",
                "name": "Blocking User",
                "lvl": level_id,
                "sub": f"idp-{user_id}",
            },
        )
    return user_id


async def _count(owner_engine: AsyncEngine, sql: str, params: dict[str, Any]) -> int:
    async with owner_engine.begin() as conn:
        result = (await conn.execute(sa.text(sql), params)).scalar_one()
    return int(result)


# ---------------------------------------------------------------------------
# A-BE.1 — POST /areas
# ---------------------------------------------------------------------------


def test_post_areas_creates_area_with_three_folders_and_three_levels(
    make_client: Any,
) -> None:
    client = make_client((_MANAGE_AREAS, _ASSIGN_SUBJECT))
    resp = client.post("/areas", json={"name": "Tecnologia"}, headers=_BEARER)
    assert resp.status_code == 201, f"Expected 201, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert body["name"] == "Tecnologia"
    assert len(body["folders"]) == 3, "MUST create exactly 3 folders"
    assert {f["sensitivity"] for f in body["folders"]} == {
        "publico_interno",
        "restringido",
        "confidencial",
    }
    assert all(f["drive_link"] is None for f in body["folders"]), "folders MUST be born unlinked"
    assert len(body["levels"]) == 3, "MUST create exactly 3 levels"
    assert sorted(lv["level_number"] for lv in body["levels"]) == [1, 2, 3]


def test_post_areas_without_permission_returns_403(make_client: Any) -> None:
    client = make_client(())
    resp = client.post("/areas", json={"name": "Tecnologia"}, headers=_BEARER)
    assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"


def test_post_areas_duplicate_name_returns_409_without_orphan_rows(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str
) -> None:
    client = make_client((_MANAGE_AREAS, _ASSIGN_SUBJECT))
    first = client.post("/areas", json={"name": "Tecnologia"}, headers=_BEARER)
    assert first.status_code == 201, first.text

    areas_before = asyncio.run(
        _count(
            owner_engine,
            "SELECT COUNT(*) FROM areas WHERE org_id = :o",
            {"o": seeded_org},
        )
    )
    levels_before = asyncio.run(
        _count(
            owner_engine,
            "SELECT COUNT(*) FROM area_levels WHERE org_id = :o",
            {"o": seeded_org},
        )
    )
    folders_before = asyncio.run(
        _count(
            owner_engine,
            "SELECT COUNT(*) FROM collections WHERE org_id = :o AND sensitivity IS NOT NULL",
            {"o": seeded_org},
        )
    )

    dup = client.post("/areas", json={"name": "Tecnologia"}, headers=_BEARER)
    assert dup.status_code == 409, f"Expected 409, got {dup.status_code}: {dup.text}"

    assert (
        asyncio.run(
            _count(owner_engine, "SELECT COUNT(*) FROM areas WHERE org_id = :o", {"o": seeded_org})
        )
        == areas_before
    )
    assert (
        asyncio.run(
            _count(
                owner_engine,
                "SELECT COUNT(*) FROM area_levels WHERE org_id = :o",
                {"o": seeded_org},
            )
        )
        == levels_before
    )
    assert (
        asyncio.run(
            _count(
                owner_engine,
                "SELECT COUNT(*) FROM collections WHERE org_id = :o AND sensitivity IS NOT NULL",
                {"o": seeded_org},
            )
        )
        == folders_before
    )


# ---------------------------------------------------------------------------
# A-BE.2 — PATCH /areas/{id}
# ---------------------------------------------------------------------------


def test_patch_areas_renames_and_returns_200(make_client: Any) -> None:
    client = make_client((_MANAGE_AREAS, _ASSIGN_SUBJECT))
    created = client.post("/areas", json={"name": "Tecnologia"}, headers=_BEARER).json()
    resp = client.patch(
        f"/areas/{created['id']}", json={"name": "Tecnologia y Datos"}, headers=_BEARER
    )
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert resp.json() == {"id": created["id"], "name": "Tecnologia y Datos"}


def test_patch_areas_unknown_id_returns_404(make_client: Any) -> None:
    client = make_client((_MANAGE_AREAS, _ASSIGN_SUBJECT))
    resp = client.patch(f"/areas/{uuid.uuid4()}", json={"name": "No existe"}, headers=_BEARER)
    assert resp.status_code == 404, f"Expected 404, got {resp.status_code}: {resp.text}"


def test_patch_areas_name_collision_returns_409(make_client: Any) -> None:
    client = make_client((_MANAGE_AREAS, _ASSIGN_SUBJECT))
    client.post("/areas", json={"name": "Tecnologia"}, headers=_BEARER)
    marketing = client.post("/areas", json={"name": "Marketing"}, headers=_BEARER).json()

    resp = client.patch(f"/areas/{marketing['id']}", json={"name": "Tecnologia"}, headers=_BEARER)
    assert resp.status_code == 409, f"Expected 409, got {resp.status_code}: {resp.text}"

    # Marketing conserva su nombre.
    reread = client.get("/areas", headers=_BEARER).json()
    names_by_id = {a["id"]: a["name"] for a in reread["areas"]}
    assert names_by_id[marketing["id"]] == "Marketing"


# ---------------------------------------------------------------------------
# B1 — PATCH /areas/{area_id}/levels/{level_number}
# Spec: areas-folders-levels §nivel-con-nombre-fijo-y-alias-editable
# ---------------------------------------------------------------------------


def test_patch_level_alias_unknown_level_number_returns_404(make_client: Any) -> None:
    """spec api-endpoints Scenario: un (area_id, level_number) inexistente es 404.

    Level 4 never exists for any Area (only 1/2/3 are created WITH the Area),
    so this exercises the same not-found path a bad area_id would.
    """
    client = make_client((_MANAGE_AREAS, _ASSIGN_SUBJECT))
    area = client.post("/areas", json={"name": "Tecnologia B1.0"}, headers=_BEARER).json()

    resp = client.patch(f"/areas/{area['id']}/levels/4", json={"alias": "X"}, headers=_BEARER)
    assert resp.status_code == 404, f"Expected 404, got {resp.status_code}: {resp.text}"

    resp2 = client.patch(f"/areas/{uuid.uuid4()}/levels/1", json={"alias": "X"}, headers=_BEARER)
    assert resp2.status_code == 404, f"Expected 404, got {resp2.status_code}: {resp2.text}"


def test_level_name_is_read_only(make_client: Any) -> None:
    """spec Scenario: el nombre del nivel no es editable.

    `PatchLevelAliasRequest` declares ONLY `alias` with `extra="forbid"`, so
    naming `name` in the body is a structural 422 the handler never runs
    against -- not a decision the handler makes and could get wrong.
    """
    client = make_client((_MANAGE_AREAS, _ASSIGN_SUBJECT))
    area = client.post("/areas", json={"name": "Tecnologia B1.1"}, headers=_BEARER).json()

    resp = client.patch(
        f"/areas/{area['id']}/levels/1", json={"name": "Nivel Custom"}, headers=_BEARER
    )
    assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"


def test_level_alias_has_no_functional_effect(make_client: Any, owner_engine: AsyncEngine) -> None:
    """spec Scenario: editar el alias no cambia ningun acceso ni ninguna referencia.

    A content-access grant is keyed by `subject_level_id` (a UUID), never by
    the alias text. Setting an alias MUST NOT touch `level_area_access` at
    all -- verified by re-reading the grant row by its ORIGINAL key after the
    PATCH and finding it unchanged, not merely by re-reading the same count.
    """
    client = make_client((_MANAGE_AREAS, _ASSIGN_SUBJECT, "configurar_roles_y_permisos"))
    tech = client.post("/areas", json={"name": "Tecnologia B1.2"}, headers=_BEARER).json()
    marketing = client.post("/areas", json={"name": "Marketing B1.2"}, headers=_BEARER).json()
    level_id = tech["levels"][0]["id"]

    grant = client.put(
        f"/areas/{tech['id']}/levels/1/content-access/{marketing['id']}/R",
        json={"granted": True},
        headers=_BEARER,
    )
    assert grant.status_code == 200, grant.text

    alias_resp = client.patch(
        f"/areas/{tech['id']}/levels/1", json={"alias": "Gerente"}, headers=_BEARER
    )
    assert alias_resp.status_code == 200, (
        f"Expected 200, got {alias_resp.status_code}: {alias_resp.text}"
    )
    assert alias_resp.json() == {"id": level_id, "level_number": 1, "alias": "Gerente"}

    rows = asyncio.run(
        _count(
            owner_engine,
            "SELECT COUNT(*) FROM level_area_access WHERE subject_level_id = :lvl "
            "AND area_id = :area AND sensitivity = 'restringido'",
            {"lvl": level_id, "area": marketing["id"]},
        )
    )
    assert rows == 1, "the grant row keyed by the level's UUID MUST survive an alias edit unchanged"

    reread = client.get("/areas", headers=_BEARER).json()
    tech_reread = next(a for a in reread["areas"] if a["id"] == tech["id"])
    level_reread = next(lv for lv in tech_reread["levels"] if lv["level_number"] == 1)
    assert level_reread["alias"] == "Gerente"


def test_level_config_is_independent_per_area(make_client: Any) -> None:
    """spec Scenario: la configuracion del Nivel 1 es independiente entre areas.

    Granting Tecnologia's Level 1 access to ITS OWN `C` folder (own_access)
    MUST NOT appear anywhere in Marketing's Level 1 config -- neither as its
    own `own_access.confidencial` (a different area, so trivially unrelated)
    NOR, more discriminating, as a `granted: true` cell for Tecnologia's area
    in Marketing's OWN "other areas" table, which is the one place a leak
    between the two Levels' configuration could actually surface.
    """
    client = make_client((_MANAGE_AREAS, _ASSIGN_SUBJECT, "configurar_roles_y_permisos"))
    tech = client.post("/areas", json={"name": "Tecnologia B1.3"}, headers=_BEARER).json()
    marketing = client.post("/areas", json={"name": "Marketing B1.3"}, headers=_BEARER).json()

    grant = client.put(
        f"/areas/{tech['id']}/levels/1/content-access/{tech['id']}/C",
        json={"granted": True},
        headers=_BEARER,
    )
    assert grant.status_code == 200, grant.text

    marketing_config = client.get(f"/areas/{marketing['id']}/levels/1", headers=_BEARER)
    assert marketing_config.status_code == 200, marketing_config.text
    body = marketing_config.json()

    assert body["own_access"]["confidencial"] is False, (
        "Marketing's own Level 1 MUST NOT be granted `C` just because Tecnologia's was"
    )
    tech_row = next(
        (row for row in body["other_areas"] if row["area_id"] == tech["id"]),
        None,
    )
    if tech_row is not None:
        assert tech_row["access"]["confidencial"] is False, (
            "Marketing's Level 1 'other areas' table MUST NOT show Tecnologia's grant -- "
            "that grant was made on TECNOLOGIA's Level 1, a different subject entirely"
        )


def test_levels_cannot_be_created_or_deleted() -> None:
    """spec Scenario: los niveles no se pueden crear ni eliminar.

    Verified by ABSENCE of routes, same technique as the destructive-route and
    require_scope inventories elsewhere in this suite: the app registers no
    POST and no DELETE under any `.../levels/...` path. Only PATCH (the alias
    edit) and the nested `.../content-access/...` PUT exist.
    """
    from fastapi.routing import APIRoute

    from mobeats_kb.api.main import app

    level_routes = [
        (sorted(route.methods), route.path)
        for route in app.routes
        if isinstance(route, APIRoute) and "/levels/" in route.path
    ]
    assert level_routes, (
        "setup: expected at least one .../levels/... route (PATCH alias); found none — "
        "the introspection is broken, not the property"
    )
    offenders = [
        (methods, path)
        for methods, path in level_routes
        if "POST" in methods or "DELETE" in methods
    ]
    assert not offenders, (
        f"Levels are fixed (1/2/3 per Area, created WITH the Area) and MUST NOT have their "
        f"own create/delete route; found {offenders!r}"
    )


# ---------------------------------------------------------------------------
# A-BE.3 — DELETE /areas/{id}, fail-closed
# ---------------------------------------------------------------------------


def test_delete_areas_without_use_returns_204(make_client: Any) -> None:
    client = make_client((_MANAGE_AREAS, _ASSIGN_SUBJECT))
    created = client.post("/areas", json={"name": "Sin Uso"}, headers=_BEARER).json()

    resp = client.delete(f"/areas/{created['id']}", headers=_BEARER)
    assert resp.status_code == 204, f"Expected 204, got {resp.status_code}: {resp.text}"

    reread = client.get("/areas", headers=_BEARER).json()
    assert created["id"] not in {a["id"] for a in reread["areas"]}


def test_delete_areas_blocked_by_assigned_user(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str
) -> None:
    client = make_client((_MANAGE_AREAS, _ASSIGN_SUBJECT))
    created = client.post("/areas", json={"name": "Con Usuario"}, headers=_BEARER).json()
    level_id = created["levels"][0]["id"]
    asyncio.run(_insert_user_with_level(owner_engine, org_id=seeded_org, level_id=level_id))

    resp = client.delete(f"/areas/{created['id']}", headers=_BEARER)
    assert resp.status_code == 409, f"Expected 409, got {resp.status_code}: {resp.text}"

    reread = client.get("/areas", headers=_BEARER).json()
    assert created["id"] in {a["id"] for a in reread["areas"]}


def test_delete_areas_blocked_by_own_grant(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str
) -> None:
    client = make_client((_MANAGE_AREAS, _ASSIGN_SUBJECT))
    created = client.post("/areas", json={"name": "Con Grant Propio"}, headers=_BEARER).json()
    level_id = created["levels"][0]["id"]
    asyncio.run(
        _insert_level_access(
            owner_engine, org_id=seeded_org, subject_level_id=level_id, area_id=created["id"]
        )
    )

    resp = client.delete(f"/areas/{created['id']}", headers=_BEARER)
    assert resp.status_code == 409, f"Expected 409, got {resp.status_code}: {resp.text}"


def test_delete_areas_blocked_by_cross_area_grant(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str
) -> None:
    """El grant CRUZADO mira en la direccion contraria a la intuicion: el
    SUJETO es un Nivel de OTRA Area (Marketing) y el DESTINO es la Area que se
    intenta borrar (Tecnologia).
    """
    client = make_client((_MANAGE_AREAS, _ASSIGN_SUBJECT))
    tech = client.post("/areas", json={"name": "Tecnologia Cruzada"}, headers=_BEARER).json()
    marketing = client.post("/areas", json={"name": "Marketing Cruzado"}, headers=_BEARER).json()
    marketing_level_id = marketing["levels"][0]["id"]

    asyncio.run(
        _insert_level_access(
            owner_engine,
            org_id=seeded_org,
            subject_level_id=marketing_level_id,
            area_id=tech["id"],
        )
    )

    resp = client.delete(f"/areas/{tech['id']}", headers=_BEARER)
    assert resp.status_code == 409, f"Expected 409, got {resp.status_code}: {resp.text}"

    # El grant de Marketing sigue existiendo intacto.
    remaining = asyncio.run(
        _count(
            owner_engine,
            "SELECT COUNT(*) FROM level_area_access WHERE subject_level_id = :lvl",
            {"lvl": marketing_level_id},
        )
    )
    assert remaining == 1


def test_delete_areas_blocked_by_own_level_granted_to_another_area(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str
) -> None:
    """A-BE.8 — el sub-caso del eje 2 que faltaba testear.

    ``_AREA_LEVEL_HAS_ANY_GRANT_AS_SUBJECT_SQL`` bloquea el borrado cuando el
    SUJETO del grant es un Nivel DE ESTA Area, sin importar el area DESTINO del
    grant. ``test_delete_areas_blocked_by_own_grant`` solo cubre el caso donde
    el destino es la MISMA Area (auto-grant); este test cubre el caso donde el
    destino es OTRA Area — la unica rama del eje 2 que quedaba sin test, y la
    que una mutacion que restringiera el eje 2 a auto-grants sobreviviria sin
    este test (verificado: ver la nota de mutacion en el reporte de apply).
    """
    client = make_client((_MANAGE_AREAS, _ASSIGN_SUBJECT))
    tech = client.post("/areas", json={"name": "Tecnologia Nivel Cruzado"}, headers=_BEARER).json()
    marketing = client.post(
        "/areas", json={"name": "Marketing Nivel Cruzado"}, headers=_BEARER
    ).json()
    tech_level_id = tech["levels"][0]["id"]

    # El SUJETO es un Nivel de Tecnologia; el DESTINO es Marketing (OTRA Area).
    asyncio.run(
        _insert_level_access(
            owner_engine,
            org_id=seeded_org,
            subject_level_id=tech_level_id,
            area_id=marketing["id"],
        )
    )

    resp = client.delete(f"/areas/{tech['id']}", headers=_BEARER)
    assert resp.status_code == 409, f"Expected 409, got {resp.status_code}: {resp.text}"

    remaining = asyncio.run(
        _count(
            owner_engine,
            "SELECT COUNT(*) FROM level_area_access WHERE subject_level_id = :lvl",
            {"lvl": tech_level_id},
        )
    )
    assert remaining == 1, "the grant MUST NOT be touched by the rejected delete"


def test_delete_areas_unknown_id_returns_404_not_409(make_client: Any) -> None:
    client = make_client((_MANAGE_AREAS, _ASSIGN_SUBJECT))
    resp = client.delete(f"/areas/{uuid.uuid4()}", headers=_BEARER)
    assert resp.status_code == 404, f"Expected 404, got {resp.status_code}: {resp.text}"


# ---------------------------------------------------------------------------
# A-BE.4/5/6 — POST/PATCH/DELETE /subareas
# ---------------------------------------------------------------------------


def test_subareas_crud_create_returns_201(make_client: Any) -> None:
    client = make_client((_MANAGE_AREAS, _MANAGE_SUBAREAS, _ASSIGN_SUBJECT))
    area = client.post("/areas", json={"name": "Con Subareas"}, headers=_BEARER).json()

    resp = client.post(
        f"/areas/{area['id']}/subareas", json={"name": "Infraestructura"}, headers=_BEARER
    )
    assert resp.status_code == 201, f"Expected 201, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert body["name"] == "Infraestructura"
    assert body["area_id"] == area["id"]


def test_subareas_crud_patch_returns_200(make_client: Any) -> None:
    client = make_client((_MANAGE_AREAS, _MANAGE_SUBAREAS, _ASSIGN_SUBJECT))
    area = client.post("/areas", json={"name": "Editar Subarea"}, headers=_BEARER).json()
    subarea = client.post(
        f"/areas/{area['id']}/subareas", json={"name": "Vieja"}, headers=_BEARER
    ).json()

    resp = client.patch(f"/subareas/{subarea['id']}", json={"name": "Plataforma"}, headers=_BEARER)
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert resp.json()["name"] == "Plataforma"


def test_subareas_crud_delete_clears_user_reference_without_touching_access(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str
) -> None:
    client = make_client((_MANAGE_AREAS, _MANAGE_SUBAREAS, _ASSIGN_SUBJECT))
    area = client.post("/areas", json={"name": "Borrar Subarea"}, headers=_BEARER).json()
    level_id = area["levels"][0]["id"]
    subarea = client.post(
        f"/areas/{area['id']}/subareas", json={"name": "Descartable"}, headers=_BEARER
    ).json()

    user_id = asyncio.run(
        _insert_user_with_level(owner_engine, org_id=seeded_org, level_id=level_id)
    )

    async def _set_subarea() -> None:
        async with owner_engine.begin() as conn:
            await conn.execute(
                sa.text("UPDATE users SET subarea_id = :s WHERE id = :u"),
                {"s": subarea["id"], "u": user_id},
            )

    asyncio.run(_set_subarea())

    resp = client.delete(f"/subareas/{subarea['id']}", headers=_BEARER)
    assert resp.status_code == 204, f"Expected 204, got {resp.status_code}: {resp.text}"

    async def _read_user() -> tuple[Any, Any]:
        async with owner_engine.begin() as conn:
            row = (
                await conn.execute(
                    sa.text("SELECT subarea_id, level_id FROM users WHERE id = :u"),
                    {"u": user_id},
                )
            ).one()
        return row.subarea_id, row.level_id

    subarea_id_after, level_id_after = asyncio.run(_read_user())
    assert subarea_id_after is None, "subarea_id MUST be cleared to NULL"
    assert str(level_id_after) == level_id, (
        "el acceso resuelto (level_id) MUST NOT cambiar al borrar la Sub-area"
    )


@pytest.mark.parametrize(
    "verb",
    ["post", "patch", "delete"],
)
def test_subareas_crud_without_permission_returns_403(make_client: Any, verb: str) -> None:
    """spec api-endpoints §subareas-crud-sin-impacto-de-acceso — sin
    ``crear_editar_subareas``, los tres verbos (POST/PATCH/DELETE) responden 403.

    La Sub-area que PATCH/DELETE necesitan se crea con un client CON el permiso
    (setup); la request bajo prueba se hace con un SEGUNDO client sin el
    permiso, sobre un recurso que SI existe — así el 403 se prueba de verdad y
    no se confunde con un 404 por id inexistente.
    """
    setup_client = make_client((_MANAGE_AREAS, _MANAGE_SUBAREAS, _ASSIGN_SUBJECT))
    area = setup_client.post(
        "/areas", json={"name": f"Sin Permiso Subareas {verb}"}, headers=_BEARER
    ).json()
    subarea = setup_client.post(
        f"/areas/{area['id']}/subareas", json={"name": "Base"}, headers=_BEARER
    ).json()

    client = make_client(())
    if verb == "post":
        resp = client.post(f"/areas/{area['id']}/subareas", json={"name": "Nueva"}, headers=_BEARER)
    elif verb == "patch":
        resp = client.patch(f"/subareas/{subarea['id']}", json={"name": "Otra"}, headers=_BEARER)
    else:
        resp = client.delete(f"/subareas/{subarea['id']}", headers=_BEARER)

    assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"


# ---------------------------------------------------------------------------
# A-BE.7 — PUT /areas/{area_id}/folders/{sensitivity}/link
# ---------------------------------------------------------------------------


def test_put_folder_link_creates_link_without_previous_value(make_client: Any) -> None:
    client = make_client((_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT))
    area = client.post("/areas", json={"name": "Vincular Carpeta"}, headers=_BEARER).json()

    resp = client.put(
        f"/areas/{area['id']}/folders/C/link",
        json={"drive_link": "https://drive.google.com/drive/folders/abc"},
        headers=_BEARER,
    )
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert body["drive_link"] == "https://drive.google.com/drive/folders/abc"
    assert body["sensitivity"] == "confidencial"

    reread = client.get("/areas", headers=_BEARER).json()
    tech = next(a for a in reread["areas"] if a["id"] == area["id"])
    assert tech["folders_linked_count"] == 1


def test_put_folder_link_changes_an_already_linked_folder(make_client: Any) -> None:
    client = make_client((_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT))
    area = client.post("/areas", json={"name": "Cambiar Link"}, headers=_BEARER).json()
    client.put(
        f"/areas/{area['id']}/folders/P/link",
        json={"drive_link": "https://drive.google.com/drive/folders/old"},
        headers=_BEARER,
    )

    resp = client.put(
        f"/areas/{area['id']}/folders/P/link",
        json={"drive_link": "https://drive.google.com/drive/folders/new"},
        headers=_BEARER,
    )
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert resp.json()["drive_link"] == "https://drive.google.com/drive/folders/new"

    # folders_linked_count no cambia — ya contaba.
    reread = client.get("/areas", headers=_BEARER).json()
    tech = next(a for a in reread["areas"] if a["id"] == area["id"])
    assert tech["folders_linked_count"] == 1


def test_put_folder_link_invalid_sensitivity_returns_422(make_client: Any) -> None:
    client = make_client((_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT))
    area = client.post("/areas", json={"name": "Sensibilidad Invalida"}, headers=_BEARER).json()

    resp = client.put(
        f"/areas/{area['id']}/folders/X/link",
        json={"drive_link": "https://drive.google.com/drive/folders/x"},
        headers=_BEARER,
    )
    assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"


def test_put_folder_link_does_not_call_drive_to_validate_the_link(
    make_client: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """spec api-endpoints §put-carpetas-vincula-o-cambia-el-link-de-drive — "no valida
    accesibilidad de Drive: declarado, no un bug".

    ASERCION DE AUSENCIA, instrumentada. No hay ningun cliente Drive inyectado en
    este endpoint que se pueda espiar directamente (verificado por grep: ``PUT
    .../folders/{sensitivity}/link`` en ``api/routers/areas.py`` no importa
    ``httpx`` ni ninguna otra libreria HTTP — es un UPDATE de Postgres y nada
    mas). El instrumento que SI puede fallar si alguien agrega esa llamada es la
    capa de transporte HTTP saliente REAL: se parchea
    ``httpx.HTTPTransport.handle_request``/``httpx.AsyncHTTPTransport.handle_async_request``
    (las clases que abren un socket de verdad) para levantar sobre CUALQUIER
    request saliente durante la llamada al endpoint. Deliberadamente NO se
    parchea ``httpx.Client.send``: ``fastapi.testclient.TestClient`` HEREDA de
    ``httpx.Client`` y lo usa para hablarle a la app vía su propio
    ``_TestClientTransport`` (no ``HTTPTransport``) — parchear ``.send`` habria
    roto el propio ``client.put(...)`` de este test, no solo una llamada a
    Drive. httpx es la unica libreria HTTP que este backend usa para salir a la
    red (ver ``infrastructure/adapters/auth/oidc_adapter.py``), asi que este
    espia cubre cualquier forma futura de integracion real con Drive.
    """

    def _forbidden_request(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError(
            "PUT /areas/{id}/folders/{sensitivity}/link MUST NOT make any outbound "
            "network call to validate the Drive link (declared out of scope) — an "
            "outbound HTTP request was attempted"
        )

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", _forbidden_request)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", _forbidden_request)

    client = make_client((_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT))
    area = client.post("/areas", json={"name": "Sin Llamada A Drive"}, headers=_BEARER).json()

    resp = client.put(
        f"/areas/{area['id']}/folders/P/link",
        json={"drive_link": "https://any-non-empty-string-works-because-its-not-validated"},
        headers=_BEARER,
    )
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"


# ---------------------------------------------------------------------------
# GET /areas — folders_linked_count (agregado por A-BE, api-endpoints
# §get-areas-catalogo-asignable-con-niveles-y-subareas)
# ---------------------------------------------------------------------------


def test_get_areas_returns_folders_linked_count_per_area(make_client: Any) -> None:
    client = make_client((_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT))
    area = client.post("/areas", json={"name": "Conteo De Carpetas"}, headers=_BEARER).json()

    unlinked = client.get("/areas", headers=_BEARER).json()
    tech0 = next(a for a in unlinked["areas"] if a["id"] == area["id"])
    assert tech0["folders_linked_count"] == 0

    client.put(
        f"/areas/{area['id']}/folders/P/link",
        json={"drive_link": "https://drive.google.com/drive/folders/1"},
        headers=_BEARER,
    )
    client.put(
        f"/areas/{area['id']}/folders/R/link",
        json={"drive_link": "https://drive.google.com/drive/folders/2"},
        headers=_BEARER,
    )

    after = client.get("/areas", headers=_BEARER).json()
    tech2 = next(a for a in after["areas"] if a["id"] == area["id"])
    assert tech2["folders_linked_count"] == 2


# ---------------------------------------------------------------------------
# A-FE.7 — GET /areas/{area_id} — el detalle por carpeta (api-endpoints
# §get-detalle-de-area). Cierra la referencia colgada que `get-areas` deja
# ("ese detalle es del endpoint de detalle de Area", que hasta acá no existia).
# ---------------------------------------------------------------------------


def test_get_area_detail_returns_three_folders_with_real_link_state(make_client: Any) -> None:
    client = make_client((_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _MANAGE_SUBAREAS, _ASSIGN_SUBJECT))
    area = client.post("/areas", json={"name": "Detalle Con Vinculo"}, headers=_BEARER).json()
    client.put(
        f"/areas/{area['id']}/folders/C/link",
        json={"drive_link": "https://drive.google.com/drive/folders/confidencial"},
        headers=_BEARER,
    )

    resp = client.get(f"/areas/{area['id']}", headers=_BEARER)
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert len(body["folders"]) == 3, (
        "las 3 carpetas fijas MUST venir siempre, incluso sin vincular"
    )

    by_sensitivity = {f["sensitivity"]: f for f in body["folders"]}
    assert by_sensitivity["confidencial"]["linked"] is True
    assert (
        by_sensitivity["confidencial"]["drive_link"]
        == "https://drive.google.com/drive/folders/confidencial"
    )
    assert by_sensitivity["publico_interno"]["linked"] is False
    assert by_sensitivity["publico_interno"]["drive_link"] is None
    assert by_sensitivity["restringido"]["linked"] is False
    assert by_sensitivity["restringido"]["drive_link"] is None


def test_get_area_detail_of_a_fresh_area_lists_three_unlinked_folders(make_client: Any) -> None:
    client = make_client((_MANAGE_AREAS, _ASSIGN_SUBJECT))
    area = client.post("/areas", json={"name": "Detalle Sin Vinculo"}, headers=_BEARER).json()

    resp = client.get(f"/areas/{area['id']}", headers=_BEARER)
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert len(body["folders"]) == 3
    assert all(f["linked"] is False for f in body["folders"])
    assert all(f["drive_link"] is None for f in body["folders"])
    assert body["id"] == area["id"]
    assert body["name"] == "Detalle Sin Vinculo"
    assert body["subareas"] == []


def test_get_area_detail_without_permission_returns_403(make_client: Any) -> None:
    # El sujeto tiene _ASSIGN_SUBJECT (gate de GET /areas) pero NO
    # `crear_editar_eliminar_areas` (gate de este endpoint, igual que `get-areas`).
    client = make_client((_ASSIGN_SUBJECT,))
    resp = client.get(f"/areas/{uuid.uuid4()}", headers=_BEARER)
    assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"


def test_get_area_detail_unknown_area_returns_404(make_client: Any) -> None:
    client = make_client((_MANAGE_AREAS,))
    resp = client.get(f"/areas/{uuid.uuid4()}", headers=_BEARER)
    assert resp.status_code == 404, f"Expected 404, got {resp.status_code}: {resp.text}"
