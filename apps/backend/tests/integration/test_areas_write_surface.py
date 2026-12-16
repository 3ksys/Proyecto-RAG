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
from dataclasses import replace
from typing import Any
from unittest.mock import AsyncMock

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

from mobeats_kb.api.dependencies import (
    get_auth_port,
    get_drive_port,
    get_identity_resolver,
    get_queue_port,
)
from mobeats_kb.api.settings import get_settings
from mobeats_kb.infrastructure.adapters.drive.http_drive_adapter import (
    DRIVE_API_HOST,
    HttpDriveAdapter,
)
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.drive_port import (
    ChangePage,
    DriveAccessDenied,
    DriveCredentialError,
    DriveError,
    DriveFile,
    DriveLinkNotParseable,
    DriveNotFound,
    DrivePort,
    DriveTarget,
    DriveUnavailable,
    FilePage,
)
from mobeats_kb.ports.identity_port import AccessProfile, ResolvedIdentity
from mobeats_kb.ports.queue_port import QueuePort
from tests.support.admin_subject import DbBackedAdminResolver, insert_admin_user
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


#: Identidad resuelta por defecto del doble de Drive. Valores distintos entre
#: si a proposito: si el endpoint intercambiara `driveId` y `folderId` al
#: persistirlos, una identidad simetrica lo dejaria pasar.
_FAKE_TARGET = DriveTarget(
    drive_id="0ADriveIdDePrueba", folder_id="folderIdDePrueba", name="Carpeta"
)


class _FakeDrivePort(DrivePort):
    """Doble de contrato de ``DrivePort`` que CUENTA sus llamadas.

    Existe porque los tres tests preexistentes del PUT (``:791``, ``:810``,
    ``:833`` antes de este ciclo) pasaban probando el camino VIEJO: sin inyectar
    un doble, el endpoint validado y el endpoint sin validar son
    indistinguibles desde el cliente HTTP. El contador ``resolve_link_calls`` es
    lo unico que puede distinguirlos, en las dos direcciones -- exige la llamada
    donde debe ocurrir y exige CERO llamadas donde la validacion de
    ``sensitivity`` tiene que cortar antes.

    Solo ``resolve_link`` esta implementado: es la unica operacion del port que
    la superficie de escritura de Areas ejerce. El resto levanta
    ``NotImplementedError`` a proposito -- si el endpoint empezara a usarlas, el
    test tiene que enterarse, no adivinar.
    """

    def __init__(
        self, *, target: DriveTarget | None = None, error: DriveError | None = None
    ) -> None:
        self.resolve_link_calls: list[str] = []
        self._target = _FAKE_TARGET
        self._explicit_target = target
        self._error = error

    async def resolve_link(self, link: str) -> DriveTarget:
        """Deriva el ``folder_id`` del link, como hace el adapter real.

        Devolver SIEMPRE el mismo ``folder_id`` para links distintos describia un
        estado que la base ya no admite: ``ux_collections_drive_folder`` (review
        RISK-004) dice que una carpeta de Drive pertenece a UNA collection por
        org. Con el doble constante, dos carpetas del mismo Area vinculadas a
        dos links distintos compartian identidad — un doble mas permisivo que la
        base, que es como un test verde afirma algo imposible.

        El ``drive_id`` SI es constante, y eso es fiel: una unidad compartida es
        una, y todas sus carpetas viven adentro.

        Un ``target`` explicito gana, para los tests que fijan una identidad.
        """
        self.resolve_link_calls.append(link)
        if self._error is not None:
            raise self._error
        if self._explicit_target is not None:
            return self._explicit_target
        return replace(self._target, folder_id=link.rstrip("/").rsplit("/", 1)[-1])

    async def get_start_page_token(self, drive_id: str) -> str:
        raise NotImplementedError("the Areas write surface never reads the change feed")

    async def list_changes(self, drive_id: str, page_token: str) -> ChangePage:
        raise NotImplementedError("the Areas write surface never reads the change feed")

    async def list_folder_children(
        self, drive_id: str, folder_id: str, page_token: str | None = None
    ) -> FilePage:
        raise NotImplementedError("listing is the sync engine's job, not the PUT's")

    async def get_file(self, file_id: str) -> DriveFile:
        raise NotImplementedError("the Areas write surface never reads file metadata")

    async def get_parents(self, file_id: str) -> list[str]:
        raise NotImplementedError("ancestor resolution is the sync engine's job")

    async def download(self, file_id: str) -> tuple[bytes, str]:
        raise NotImplementedError("the PUT never moves content")

    async def export(self, file_id: str, export_mime: str) -> tuple[bytes, str]:
        raise NotImplementedError("the PUT never moves content")


class _RecordingQueue(QueuePort):
    """Cola en memoria que registra cada encolado, o falla si el test lo pide.

    ``fail=True`` cubre el escenario "un fallo al encolar no revierte el
    vinculo": el vinculo ya esta verificado y persistido cuando el encolado
    corre, asi que perder el atajo no puede perder el vinculo.
    """

    def __init__(self, *, fail: bool = False) -> None:
        self.enqueued: list[tuple[str, dict[str, Any]]] = []
        self._fail = fail

    async def enqueue(self, task_name: str, payload: dict[str, Any], queue: str = "default") -> str:
        if self._fail:
            raise RuntimeError("queue is down")
        self.enqueued.append((task_name, payload))
        return f"job-{len(self.enqueued)}"

    async def get_status(self, job_id: str) -> dict[str, Any]:
        return {"job_id": job_id, "status": "queued"}

    # `QueuePort.depth` es abstracto desde D16 (drive-shared-drive-sync): sin
    # el metodo, este doble ni siquiera se puede instanciar. Devuelve 0 porque
    # ninguna ruta de este test lee la profundidad; si alguna empezara a
    # leerla, el 0 seria una respuesta y no un olvido, asi que el dia que eso
    # pase el assert que falle va a apuntar aca.
    async def depth(self, queue: str = "default") -> int:
        return 0


@pytest.fixture
def make_client(write_app_engine_url: str, write_owner_url: str, seeded_org: str) -> Iterator[Any]:
    engines: list[Any] = []

    def _make(
        admin_permissions: tuple[str, ...],
        *,
        drive: DrivePort | None = None,
        queue: QueuePort | None = None,
        sync_enabled: bool = False,
        validation_enforced: bool = True,
        db_backed_admin: bool = False,
    ) -> TestClient:
        """``db_backed_admin=True``: el Admin es una fila ``users`` real y su acceso
        de CONTENIDO (``collection_ids``) sale de ``level_area_access``, como en
        produccion (``tests/support/admin_subject.py``). Sin el, el perfil es a
        mano y ``GET /collections`` devuelve siempre vacio."""
        from mobeats_kb.api.main import app

        engine = create_async_engine(write_app_engine_url, poolclass=sa.pool.NullPool)
        engines.append(engine)
        sm = async_sessionmaker(engine, expire_on_commit=False)

        if db_backed_admin:
            owner = create_async_engine(write_owner_url, poolclass=sa.pool.NullPool)
            engines.append(owner)
            admin_id = asyncio.run(insert_admin_user(owner, org_id=seeded_org))
        else:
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
        if db_backed_admin:
            app.dependency_overrides[get_identity_resolver] = lambda: DbBackedAdminResolver(
                app_sessionmaker=sm,
                user_id=admin_id,
                org_id=seeded_org,
                admin_permissions=admin_permissions,
            )
        else:
            app.dependency_overrides[get_identity_resolver] = lambda: _ScopedAdminResolver(
                user_id=admin_id, org_id=seeded_org, admin_permissions=admin_permissions
            )
        app.dependency_overrides[get_sessionmaker] = lambda: sm
        # Los dobles se resuelven UNA vez y la lambda cierra sobre la instancia:
        # construirlos dentro de la lambda daria un doble nuevo por request y el
        # contador de llamadas quedaria siempre en cero -- un test que no puede
        # fallar.
        drive_port = drive if drive is not None else _FakeDrivePort()
        queue_port = queue if queue is not None else _RecordingQueue()
        app.dependency_overrides[get_drive_port] = lambda: drive_port
        app.dependency_overrides[get_queue_port] = lambda: queue_port
        settings = get_settings().model_copy(
            update={
                "drive_sync_enabled": sync_enabled,
                "drive_link_validation_enforced": validation_enforced,
            }
        )
        app.dependency_overrides[get_settings] = lambda: settings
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
) -> str:
    grant_id = str(uuid.uuid4())
    async with owner_engine.begin() as conn:
        await conn.execute(
            sa.text(
                "INSERT INTO level_area_access "
                "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
                "VALUES (:id, :o, 'level', :lvl, :a, :s)"
            ),
            {
                "id": grant_id,
                "o": org_id,
                "lvl": subject_level_id,
                "a": area_id,
                "s": sensitivity,
            },
        )
    return grant_id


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


def _assert_delete_blocked(
    resp: Any, code: str, owner_engine: AsyncEngine, area_id: str, *, subareas: int = 0
) -> None:
    """409 with the area-in-use ``type`` and ``code``, and NOTHING of the Area
    deleted: the row, its 3 folders, its 3 Levels and its subareas.

    Shared with ``test_area_deletion.py`` (areas-eliminar-y-ordenar).
    """
    assert resp.status_code == 409, f"Expected 409 {code}, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert body["type"] == "https://mobeats.io/problems/area-in-use", body
    assert body["code"] == code, body

    async def _counts() -> tuple[int, int, int, int]:
        params = {"a": area_id}
        return (
            await _count(owner_engine, "SELECT COUNT(*) FROM areas WHERE id = :a", params),
            await _count(
                owner_engine,
                "SELECT COUNT(*) FROM collections WHERE area_id = :a AND sensitivity IS NOT NULL",
                params,
            ),
            await _count(
                owner_engine, "SELECT COUNT(*) FROM area_levels WHERE area_id = :a", params
            ),
            await _count(owner_engine, "SELECT COUNT(*) FROM subareas WHERE area_id = :a", params),
        )

    assert asyncio.run(_counts()) == (1, 3, 3, subareas), "a rejected delete MUST delete nothing"


# ---------------------------------------------------------------------------
# A-BE.1 — POST /areas
# ---------------------------------------------------------------------------


def test_post_areas_creates_area_with_three_folders_and_three_levels(
    make_client: Any, owner_engine: AsyncEngine
) -> None:
    """areas-folders-levels §area-con-tres-carpetas-y-tres-niveles-creados-automaticamente.

    Los grants se cuentan POR SUJETO: las 3 filas del Admin que el alta siembra
    ahora (level-access-grants) no son grants de ningun Nivel, y contar todas las
    filas de ``level_area_access`` del area confundiria las dos cosas.
    """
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

    level_grants = asyncio.run(
        _count(
            owner_engine,
            "SELECT COUNT(*) FROM level_area_access laa "
            "JOIN area_levels lv ON lv.id = laa.subject_level_id "
            "WHERE lv.area_id = :a AND laa.subject_kind = 'level'",
            {"a": body["id"]},
        )
    )
    assert level_grants == 0, "levels MUST be born without content-access grants"
    admin_grants = asyncio.run(
        _count(
            owner_engine,
            "SELECT COUNT(*) FROM level_area_access WHERE area_id = :a AND subject_kind = 'admin'",
            {"a": body["id"]},
        )
    )
    assert admin_grants == 3, "MUST seed exactly 3 Admin-subject grants, one per sensitivity"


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
    # Pin de regresion, no matador de mutantes (design V8): el INSERT del Area es
    # la primera sentencia y el nombre repetido aborta antes de cualquier fila
    # Admin, y la FK `(area_id, org_id) -> areas` hace imposible una fila Admin
    # sin su Area. Se cuenta igual porque el spec lo norma.
    admin_grants_before = asyncio.run(
        _count(
            owner_engine,
            "SELECT COUNT(*) FROM level_area_access WHERE org_id = :o AND subject_kind = 'admin'",
            {"o": seeded_org},
        )
    )
    assert admin_grants_before == 3, "the first POST /areas MUST have seeded 3 Admin grants"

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
    assert (
        asyncio.run(
            _count(
                owner_engine,
                "SELECT COUNT(*) FROM level_area_access "
                "WHERE org_id = :o AND subject_kind = 'admin'",
                {"o": seeded_org},
            )
        )
        == admin_grants_before
    )


async def _admin_grants(owner_engine: AsyncEngine, area_id: str) -> list[str]:
    """Las sensibilidades de las filas de sujeto Admin del area, leidas con el dueno."""
    async with owner_engine.begin() as conn:
        rows = await conn.execute(
            sa.text(
                "SELECT sensitivity FROM level_area_access "
                "WHERE subject_kind = 'admin' AND subject_level_id IS NULL AND area_id = :a"
            ),
            {"a": area_id},
        )
        return sorted(str(r[0]) for r in rows)


_ALL_SENSITIVITIES = sorted(["publico_interno", "restringido", "confidencial"])


def test_post_areas_seeds_the_admin_grants_in_the_three_sensitivities(
    make_client: Any, owner_engine: AsyncEngine
) -> None:
    """level-access-grants §el-alta-de-un-area-siembra-los-grants-del-admin-en-las-tres-sensibilidades.

    Exactamente 3 filas de sujeto Admin, una por sensibilidad, y el area entra
    en el conjunto resuelto del Admin: ``GET /collections`` —resuelto contra la
    base, no a mano— lista sus 3 carpetas.
    """
    client = make_client((_MANAGE_AREAS, _ASSIGN_SUBJECT), db_backed_admin=True)

    resp = client.post("/areas", json={"name": "Operaciones"}, headers=_BEARER)
    assert resp.status_code == 201, f"Expected 201, got {resp.status_code}: {resp.text}"
    body = resp.json()

    assert asyncio.run(_admin_grants(owner_engine, body["id"])) == _ALL_SENSITIVITIES

    listed = client.get("/collections", headers=_BEARER)
    assert listed.status_code == 200, listed.text
    listed_ids = {c["id"] for c in listed.json()}
    folder_ids = {f["id"] for f in body["folders"]}
    assert len(folder_ids) == 3
    assert folder_ids <= listed_ids, (
        f"the Admin does not resolve the new area's folders: {folder_ids - listed_ids}"
    )


def test_post_areas_rename_then_recreate_with_the_old_name_returns_201(
    make_client: Any, owner_engine: AsyncEngine
) -> None:
    """design D9: los ids de las filas Admin NO salen del generador de la semilla.

    Ese generador esta indexado por NOMBRE: renombrar "Tecnologia" y crear otra
    "Tecnologia" repetiria el id, la PK reventaria y el ``except IntegrityError``
    lo traduciria a 409 "nombre repetido" — una mentira. Test de diseno, sin
    scenario de spec.
    """
    client = make_client((_MANAGE_AREAS, _ASSIGN_SUBJECT))
    first = client.post("/areas", json={"name": "Tecnologia"}, headers=_BEARER)
    assert first.status_code == 201, first.text
    renamed = client.patch(f"/areas/{first.json()['id']}", json={"name": "Tech"}, headers=_BEARER)
    assert renamed.status_code == 200, renamed.text

    again = client.post("/areas", json={"name": "Tecnologia"}, headers=_BEARER)
    assert again.status_code == 201, f"Expected 201, got {again.status_code}: {again.text}"
    assert asyncio.run(_admin_grants(owner_engine, again.json()["id"])) == _ALL_SENSITIVITIES
    assert asyncio.run(_admin_grants(owner_engine, first.json()["id"])) == _ALL_SENSITIVITIES


def test_a_freshly_created_area_is_deleted_without_leaving_admin_grants(
    make_client: Any, owner_engine: AsyncEngine
) -> None:
    """design V11: sembrar filas Admin NO vuelve inborrable el area.

    El chequeo "en uso" une por ``subject_level_id`` (NULL en la fila Admin) y
    filtra ``subject_kind = 'level'``; el borrado arrastra tambien las filas
    Admin. Si alguien contara las filas Admin como uso, toda area quedaria
    inborrable.
    """
    client = make_client((_MANAGE_AREAS, _ASSIGN_SUBJECT))
    created = client.post("/areas", json={"name": "Efimera"}, headers=_BEARER).json()
    assert asyncio.run(_admin_grants(owner_engine, created["id"])) == _ALL_SENSITIVITIES

    resp = client.delete(f"/areas/{created['id']}", headers=_BEARER)
    assert resp.status_code == 204, f"Expected 204, got {resp.status_code}: {resp.text}"
    assert asyncio.run(_admin_grants(owner_engine, created["id"])) == []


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


def test_delete_areas_without_use_returns_204(make_client: Any, owner_engine: AsyncEngine) -> None:
    """An unused Area goes with everything born with it: its 3 folders, its 3
    Levels, their platform grants and the Admin's content grants over it
    (areas-eliminar-y-ordenar amplio este test con los grants del Admin)."""
    client = make_client((_MANAGE_AREAS, _ASSIGN_SUBJECT))
    created = client.post("/areas", json={"name": "Sin Uso"}, headers=_BEARER).json()
    params = {"a": created["id"]}
    level_ids = [lv["id"] for lv in created["levels"]]
    admin_grants_sql = (
        "SELECT COUNT(*) FROM level_area_access WHERE area_id = :a AND subject_kind = 'admin'"
    )
    level_grants_sql = (
        "SELECT COUNT(*) FROM platform_permission_grants "
        "WHERE subject_level_id = ANY(CAST(:ids AS uuid[]))"
    )
    # Non-vacuity: the rows the delete must remove are really there first.
    assert asyncio.run(_count(owner_engine, admin_grants_sql, params)) == 3
    assert asyncio.run(_count(owner_engine, level_grants_sql, {"ids": level_ids})) > 0

    resp = client.delete(f"/areas/{created['id']}", headers=_BEARER)
    assert resp.status_code == 204, f"Expected 204, got {resp.status_code}: {resp.text}"

    reread = client.get("/areas", headers=_BEARER).json()
    assert created["id"] not in {a["id"] for a in reread["areas"]}
    remaining = {
        "areas": "SELECT COUNT(*) FROM areas WHERE id = :a",
        "folders": "SELECT COUNT(*) FROM collections WHERE area_id = :a",
        "levels": "SELECT COUNT(*) FROM area_levels WHERE area_id = :a",
        "admin_grants": "SELECT COUNT(*) FROM level_area_access WHERE area_id = :a",
    }
    for what, sql in remaining.items():
        assert asyncio.run(_count(owner_engine, sql, params)) == 0, f"{what} survived the delete"
    assert asyncio.run(_count(owner_engine, level_grants_sql, {"ids": level_ids})) == 0, (
        "the Levels' platform grants survived the delete"
    )


def test_delete_areas_blocked_by_assigned_user(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str
) -> None:
    client = make_client((_MANAGE_AREAS, _ASSIGN_SUBJECT))
    created = client.post("/areas", json={"name": "Con Usuario"}, headers=_BEARER).json()
    level_id = created["levels"][0]["id"]
    asyncio.run(_insert_user_with_level(owner_engine, org_id=seeded_org, level_id=level_id))

    resp = client.delete(f"/areas/{created['id']}", headers=_BEARER)
    _assert_delete_blocked(resp, "usuario_asignado", owner_engine, created["id"])

    reread = client.get("/areas", headers=_BEARER).json()
    assert created["id"] in {a["id"] for a in reread["areas"]}


async def _level_access_ids(owner_engine: AsyncEngine, *, org_id: str) -> set[str]:
    """Every ``level_area_access`` id of the org, admin rows included."""
    async with owner_engine.begin() as conn:
        rows = await conn.execute(
            sa.text("SELECT id::text FROM level_area_access WHERE org_id = :o"), {"o": org_id}
        )
        return {row[0] for row in rows}


def test_delete_areas_deletes_the_level_grants_of_its_levels_and_those_targeting_it(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str
) -> None:
    """areas-accesos-no-bloquean-borrado: the grants are configuration, not use.

    Before this change a grant whose subject is a Level of the Area
    (``acceso_propio``) or a grant of ANOTHER Area's Level targeting it
    (``acceso_cruzado``) answered 409. Now the delete succeeds and takes, in
    the same transaction, EXACTLY these rows of ``level_area_access``:

    - the grants of its Levels, towards itself AND towards another Area;
    - the grants of another Area's Level that targeted it;
    - the Admin rows over it (they were already deleted).

    And EXACTLY these survive: the other Area's grants towards a THIRD Area and
    over itself, and the Admin rows over the other Areas. The assertion is over
    the full set of ids of the org, so a delete that reached one row too many
    (or one too few) fails here.
    """
    client = make_client((_MANAGE_AREAS, _ASSIGN_SUBJECT))
    tech = client.post("/areas", json={"name": "Tecnologia Con Grants"}, headers=_BEARER).json()
    marketing = client.post("/areas", json={"name": "Marketing Vecina"}, headers=_BEARER).json()
    finance = client.post("/areas", json={"name": "Finanzas Tercera"}, headers=_BEARER).json()
    tech_l1, tech_l2 = tech["levels"][0]["id"], tech["levels"][1]["id"]
    mkt_l1, mkt_l2 = marketing["levels"][0]["id"], marketing["levels"][1]["id"]

    def grant(subject_level_id: str, area_id: str) -> str:
        return asyncio.run(
            _insert_level_access(
                owner_engine, org_id=seeded_org, subject_level_id=subject_level_id, area_id=area_id
            )
        )

    goes = {
        grant(tech_l1, tech["id"]),  # own Level -> itself
        grant(tech_l2, marketing["id"]),  # own Level -> another Area
        grant(mkt_l1, tech["id"]),  # another Area's Level -> this Area
    }
    stays = {
        grant(mkt_l1, finance["id"]),  # another Area's Level -> a THIRD Area
        grant(mkt_l2, marketing["id"]),  # another Area's Level -> itself
    }
    before = asyncio.run(_level_access_ids(owner_engine, org_id=seeded_org))
    admin_over_tech = asyncio.run(
        _count(
            owner_engine,
            "SELECT COUNT(*) FROM level_area_access WHERE area_id = :a AND subject_kind = 'admin'",
            {"a": tech["id"]},
        )
    )
    # Non-vacuity: every row the assertion names is really there, and the
    # Admin rows of the three Areas (3 each) are part of the set.
    assert goes | stays <= before
    assert admin_over_tech == 3
    assert len(before) == len(goes) + len(stays) + 9

    resp = client.delete(f"/areas/{tech['id']}", headers=_BEARER)
    assert resp.status_code == 204, f"Expected 204, got {resp.status_code}: {resp.text}"

    after = asyncio.run(_level_access_ids(owner_engine, org_id=seeded_org))
    admin_ids_over_tech_are_gone = len(before - after) == len(goes) + admin_over_tech
    assert goes.isdisjoint(after), "a grant of or towards the deleted Area survived"
    assert stays <= after, "the delete reached a grant that belongs to another Area"
    assert admin_ids_over_tech_are_gone, (before - after, goes)
    assert (
        asyncio.run(
            _count(
                owner_engine,
                "SELECT COUNT(*) FROM level_area_access WHERE area_id = ANY(CAST(:ids AS uuid[])) "
                "AND subject_kind = 'admin'",
                {"ids": [marketing["id"], finance["id"]]},
            )
        )
        == 6
    ), "the Admin rows over the other Areas MUST NOT be touched"
    assert (
        asyncio.run(
            _count(owner_engine, "SELECT COUNT(*) FROM areas WHERE id = :a", {"a": tech["id"]})
        )
        == 0
    )


def test_delete_areas_with_grants_is_still_blocked_by_a_remaining_axis_and_keeps_them(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str
) -> None:
    """The grants no longer block, but they do not pre-empt the axes that still
    do either: an Area with a grant of its own, a grant targeting it AND an
    assigned user answers ``usuario_asignado``, and the rejected delete leaves
    every grant where it was (the transaction rolled back)."""
    client = make_client((_MANAGE_AREAS, _ASSIGN_SUBJECT))
    tech = client.post("/areas", json={"name": "Tecnologia Bloqueada"}, headers=_BEARER).json()
    marketing = client.post("/areas", json={"name": "Marketing Apunta"}, headers=_BEARER).json()
    for subject, target in (
        (tech["levels"][0]["id"], tech["id"]),
        (tech["levels"][1]["id"], marketing["id"]),
        (marketing["levels"][0]["id"], tech["id"]),
    ):
        asyncio.run(
            _insert_level_access(
                owner_engine, org_id=seeded_org, subject_level_id=subject, area_id=target
            )
        )
    asyncio.run(
        _insert_user_with_level(owner_engine, org_id=seeded_org, level_id=tech["levels"][2]["id"])
    )
    before = asyncio.run(_level_access_ids(owner_engine, org_id=seeded_org))

    resp = client.delete(f"/areas/{tech['id']}", headers=_BEARER)

    _assert_delete_blocked(resp, "usuario_asignado", owner_engine, tech["id"])
    assert asyncio.run(_level_access_ids(owner_engine, org_id=seeded_org)) == before, (
        "a rejected delete MUST NOT delete any grant"
    )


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


def _read_folder_row(owner_engine: AsyncEngine, folder_id: str) -> Any:
    """Lee la fila de ``collections`` con el rol OWNER (sin RLS de por medio).

    La identidad resuelta (``drive_id``/``drive_folder_id``/``drive_link_verified_at``)
    NO viaja en ninguna respuesta de la API, asi que la unica forma de afirmar
    que se persistio es mirar la fila.
    """

    async def _read() -> Any:
        async with owner_engine.begin() as conn:
            return (
                await conn.execute(
                    sa.text(
                        "SELECT drive_link, drive_id, drive_folder_id, "
                        "drive_link_verified_at, drive_sync_state "
                        "FROM collections WHERE id = :id"
                    ),
                    {"id": folder_id},
                )
            ).first()

    return asyncio.run(_read())


def test_put_folder_link_creates_link_without_previous_value(make_client: Any) -> None:
    """spec api-endpoints §put-carpetas-vincula-o-cambia-el-link-de-drive.

    Inyecta un doble de ``DrivePort`` accesible (tarea 2.5). Sin el, este test
    seguiria pasando contra el camino VIEJO --el que persistia cualquier string
    sin ninguna llamada de red-- y su verde no diria nada del camino nuevo.
    """
    drive = _FakeDrivePort()
    client = make_client((_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT), drive=drive)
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
    assert drive.resolve_link_calls == ["https://drive.google.com/drive/folders/abc"], (
        "el link MUST verificarse contra Drive antes de persistirse"
    )

    reread = client.get("/areas", headers=_BEARER).json()
    tech = next(a for a in reread["areas"] if a["id"] == area["id"])
    assert tech["folders_linked_count"] == 1


def test_put_folder_link_changes_an_already_linked_folder(make_client: Any) -> None:
    """Cambiar el link de una carpeta ya vinculada no esta restringido (UC-A2).

    Con el doble inyectado (tarea 2.5): los DOS links pasan por la validacion,
    no solo el primero.
    """
    drive = _FakeDrivePort()
    client = make_client((_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT), drive=drive)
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
    assert drive.resolve_link_calls == [
        "https://drive.google.com/drive/folders/old",
        "https://drive.google.com/drive/folders/new",
    ], "re-vincular MUST volver a verificar: el link nuevo es texto libre igual que el primero"

    # folders_linked_count no cambia — ya contaba.
    reread = client.get("/areas", headers=_BEARER).json()
    tech = next(a for a in reread["areas"] if a["id"] == area["id"])
    assert tech["folders_linked_count"] == 1


def test_put_folder_link_invalid_sensitivity_returns_422(make_client: Any) -> None:
    """spec api-endpoints: el 422 de ``sensitivity`` ocurre ANTES de cualquier
    llamada a Drive.

    La asercion que importa es ``resolve_link_calls == []``: el 422 se obtenia
    igual con el orden invertido, asi que sin el contador este test no
    distingue "valido primero" de "llamo a Drive y despues valido". El doble
    hace observable un orden que la respuesta HTTP no revela.
    """
    drive = _FakeDrivePort()
    client = make_client((_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT), drive=drive)
    area = client.post("/areas", json={"name": "Sensibilidad Invalida"}, headers=_BEARER).json()

    resp = client.put(
        f"/areas/{area['id']}/folders/X/link",
        json={"drive_link": "https://drive.google.com/drive/folders/x"},
        headers=_BEARER,
    )
    assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
    assert drive.resolve_link_calls == [], (
        "una sensitivity fuera de P/R/C MUST cortar antes de gastar una llamada a Drive"
    )
    # Validacion del borde (`Literal`), no un `HTTPException(422)` cuyo detail el
    # handler enmascara como "HTTP Error": el Admin sabe que campo esta mal.
    assert "sensitivity" in resp.json()["detail"], resp.text


def test_put_folder_link_calls_drive_to_validate_the_link(make_client: Any) -> None:
    """spec api-endpoints §put-carpetas-vincula-o-cambia-el-link-de-drive —
    ``MUST validar que el link sea accesible en Drive antes de persistirlo``.

    INVERSION DECLARADA (tarea 2.4). Hasta este ciclo este test se llamaba
    ``test_put_folder_link_does_not_call_drive_to_validate_the_link`` y fijaba
    la propiedad CONTRARIA: espiaba el transporte de httpx y fallaba ante
    cualquier request saliente. Esa propiedad era correcta mientras la
    integracion con Drive estaba fuera de alcance de ``areas-folders-levels``;
    este ciclo la deroga con D5, y el scenario correspondiente se retira de la
    spec merge en el mismo commit.

    Se conserva invertido porque lo que hay que fijar ahora es que la llamada
    OCURRE y que ocurre ANTES de persistir. El instrumento cambia de un espia
    del transporte de httpx a un doble del PORT, porque el port es el limite
    real: el adapter concreto vive detras y este endpoint no debe conocerlo.
    """
    drive = _FakeDrivePort()
    client = make_client((_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT), drive=drive)
    area = client.post("/areas", json={"name": "Con Llamada A Drive"}, headers=_BEARER).json()

    resp = client.put(
        f"/areas/{area['id']}/folders/P/link",
        json={"drive_link": "https://drive.google.com/drive/folders/verificable"},
        headers=_BEARER,
    )

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert drive.resolve_link_calls == ["https://drive.google.com/drive/folders/verificable"]


def test_put_folder_link_rejects_a_link_the_service_account_cannot_read(
    make_client: Any, owner_engine: AsyncEngine
) -> None:
    """spec api-endpoints: ``un link inaccesible para la service account NO se guarda``.

    El veredicto llega por TIPO (``DriveAccessDenied``), no por un flag ni por
    ``str(exc)``: es la distincion que ``drive_port`` existe para sostener.
    """
    drive = _FakeDrivePort(error=DriveAccessDenied("403 desde Drive"))
    client = make_client((_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT), drive=drive)
    area = client.post("/areas", json={"name": "Link Inaccesible"}, headers=_BEARER).json()

    resp = client.put(
        f"/areas/{area['id']}/folders/P/link",
        json={"drive_link": "https://drive.google.com/drive/folders/sin-acceso"},
        headers=_BEARER,
    )

    assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
    assert resp.headers["content-type"].startswith("application/problem+json"), (
        "la spec exige application/problem+json para el fallo de verificacion"
    )

    detail = client.get(f"/areas/{area['id']}", headers=_BEARER).json()
    folder = next(f for f in detail["folders"] if f["sensitivity"] == "publico_interno")
    assert folder["drive_link"] is None, "un link rechazado MUST NOT quedar persistido"
    assert folder["linked"] is False

    row = _read_folder_row(owner_engine, folder["id"])
    assert row.drive_id is None and row.drive_folder_id is None


def test_put_folder_link_failure_preserves_the_previous_link(make_client: Any) -> None:
    """spec api-endpoints: ``un link inaccesible no destruye el vinculo previo``.

    El modo de falla que este test cierra no es "guarda basura": es "borra lo
    que funcionaba". Un endpoint que primero limpia y despues valida deja a la
    carpeta PEOR que antes del intento.
    """
    good = _FakeDrivePort()
    client = make_client((_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT), drive=good)
    area = client.post("/areas", json={"name": "Vinculo Previo"}, headers=_BEARER).json()
    previous = "https://drive.google.com/drive/folders/la-que-funciona"
    first = client.put(
        f"/areas/{area['id']}/folders/R/link",
        json={"drive_link": previous},
        headers=_BEARER,
    )
    assert first.status_code == 200, f"setup failed: {first.text}"

    broken = _FakeDrivePort(error=DriveAccessDenied("403 desde Drive"))
    client2 = make_client((_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT), drive=broken)
    resp = client2.put(
        f"/areas/{area['id']}/folders/R/link",
        json={"drive_link": "https://drive.google.com/drive/folders/sin-acceso"},
        headers=_BEARER,
    )
    assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"

    detail = client2.get(f"/areas/{area['id']}", headers=_BEARER).json()
    folder = next(f for f in detail["folders"] if f["sensitivity"] == "restringido")
    assert folder["drive_link"] == previous, "el link ANTERIOR MUST seguir intacto"
    assert folder["linked"] is True


def test_put_folder_link_persists_the_resolved_drive_and_folder_identity(
    make_client: Any, owner_engine: AsyncEngine
) -> None:
    """spec api-endpoints: ``al vincular se persiste la identidad resuelta`` (D13).

    El link es texto libre y no es un identificador estable: el motor de sync
    MUST NOT reparsearlo en cada corrida. El doble devuelve un ``drive_id``
    constante y un ``folder_id`` derivado del link —como el adapter real— y son
    DISTINTOS entre si justamente para que un intercambio de las dos columnas no
    pase inadvertido.
    """
    drive = _FakeDrivePort()
    client = make_client((_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT), drive=drive)
    area = client.post("/areas", json={"name": "Identidad Resuelta"}, headers=_BEARER).json()

    resp = client.put(
        f"/areas/{area['id']}/folders/C/link",
        json={"drive_link": "https://drive.google.com/drive/folders/resuelta"},
        headers=_BEARER,
    )
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"

    row = _read_folder_row(owner_engine, resp.json()["id"])
    assert row.drive_id == _FAKE_TARGET.drive_id
    assert row.drive_folder_id == "resuelta"
    assert row.drive_link_verified_at is not None, (
        "sin la marca de verificacion no hay forma de distinguir un vinculo "
        "verificado de un link legacy nunca comprobado (D13)"
    )
    assert row.drive_sync_state == "pendiente", (
        "una carpeta recien vinculada y verificada queda pendiente de listado (0.2)"
    )


def test_put_folder_link_degrades_to_a_warning_when_validation_is_not_enforced(
    make_client: Any, owner_engine: AsyncEngine
) -> None:
    """spec api-endpoints: ``la verificacion MUST poder degradarse a advertencia
    sin bloquear el guardado POR CONFIGURACION, sin revertir codigo. El default
    MUST ser bloquear``.

    Es la palanca de rollback del ciclo y la spec la exige como MUST, pero
    NINGUNA de las 82 unidades nombra un verificador para ella (reportado en
    apply-progress). Se escribe aca porque una palanca de rollback sin test es
    indistinguible de una palanca rota el dia que hace falta usarla.

    Con la validacion degradada la fila queda ``drive_link IS NOT NULL AND
    drive_id IS NULL``, que es EXACTAMENTE el estado que D13 define como
    "vinculado legacy, no sincronizable". No se encola nada: sin identidad
    resuelta el job no tendria que leer.
    """
    drive = _FakeDrivePort(error=DriveAccessDenied("403 desde Drive"))
    queue = _RecordingQueue()
    client = make_client(
        (_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT),
        drive=drive,
        queue=queue,
        sync_enabled=True,
        validation_enforced=False,
    )
    area = client.post("/areas", json={"name": "Validacion Degradada"}, headers=_BEARER).json()

    resp = client.put(
        f"/areas/{area['id']}/folders/P/link",
        json={"drive_link": "https://drive.google.com/drive/folders/no-verificable"},
        headers=_BEARER,
    )

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert drive.resolve_link_calls != [], (
        "degradar NO es saltearse la verificacion, es no bloquear con su resultado"
    )

    row = _read_folder_row(owner_engine, resp.json()["id"])
    assert row.drive_link == "https://drive.google.com/drive/folders/no-verificable"
    assert row.drive_id is None and row.drive_folder_id is None
    assert queue.enqueued == [], (
        "sin identidad resuelta no hay nada que sincronizar: el job no debe existir"
    )


# ---------------------------------------------------------------------------
# api-endpoints §vincular-una-carpeta-encola-su-sincronizacion-inicial
# (clúster C, unidades 2.6 – 2.9)
# ---------------------------------------------------------------------------


def _seed_ingested_source(owner_engine: AsyncEngine, *, org_id: str, collection_id: str) -> str:
    """Siembra una fuente YA ingerida con un chunk activo, como la dejaria el
    pipeline. Sirve para afirmar lo que el re-vinculo NO hace."""
    source_id = str(uuid.uuid4())

    async def _seed() -> None:
        async with owner_engine.begin() as conn:
            await conn.execute(
                sa.text(
                    "INSERT INTO sources (id, org_id, collection_id, name, source_type, status) "
                    "VALUES (:id, :org, :coll, :n, 'google_drive', 'completed')"
                ),
                {"id": source_id, "org": org_id, "coll": collection_id, "n": "acta-previa.docx"},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO chunks "
                    "(id, org_id, collection_id, source_id, text, source_type, chunk_index) "
                    "VALUES (:id, :org, :coll, :src, :t, 'google_drive', 0)"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "coll": collection_id,
                    "src": source_id,
                    "t": "contenido ya ingerido",
                },
            )

    asyncio.run(_seed())
    return source_id


def _count_active_chunks(owner_engine: AsyncEngine, source_id: str) -> int:
    async def _count() -> int:
        async with owner_engine.begin() as conn:
            return int(
                (
                    await conn.execute(
                        sa.text(
                            "SELECT COUNT(*) FROM chunks "
                            "WHERE source_id = :src AND deleted_at IS NULL"
                        ),
                        {"src": source_id},
                    )
                ).scalar_one()
            )

    return asyncio.run(_count())


def test_put_folder_link_enqueues_the_initial_sync_on_success(make_client: Any) -> None:
    """spec api-endpoints §vincular-una-carpeta-encola-su-sincronizacion-inicial.

    Sin este encolado, vincular una carpeta no produce ningun efecto observable
    hasta el proximo tick del cron, y el Admin no puede distinguir "funciono y
    todavia no corrio" de "no funciono".
    """
    queue = _RecordingQueue()
    client = make_client(
        (_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT), queue=queue, sync_enabled=True
    )
    area = client.post("/areas", json={"name": "Encola La Inicial"}, headers=_BEARER).json()

    resp = client.put(
        f"/areas/{area['id']}/folders/C/link",
        json={"drive_link": "https://drive.google.com/drive/folders/con-sync"},
        headers=_BEARER,
    )
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"

    assert len(queue.enqueued) == 1, "MUST encolarse EXACTAMENTE un job, no cero y no dos"
    task_name, payload = queue.enqueued[0]
    assert task_name == "initial_sync"
    assert payload["collection_id"] == resp.json()["id"]
    assert payload["org_id"], "el payload MUST llevar contexto de tenant (design §4.3)"


def test_disabled_sync_flag_also_disables_the_enqueue_on_link(
    make_client: Any, owner_engine: AsyncEngine
) -> None:
    """spec `queue-arq` §cron-de-sync-de-drive-apagado-por-defecto-y-sin-solapamiento.

    LA PALANCA TIENE QUE APAGAR LOS DOS DISPARADORES O NO ES UNA PALANCA. Esa es
    la version corregida de D20: la de antes usaba la ausencia del DSN de
    Postgres como rollback, y el `PUT` encola por Redis (`ArqQueueAdapter`), que
    no consulta ningun DSN — o sea que el cron quedaba inerte y el alta seguia
    encolando contra un motor apagado. Media palanca.

    Y apagar el sync NO es apagar el vinculo: el `PUT` sigue validando contra
    Drive, sigue persistiendo la identidad resuelta y la carpeta queda
    `pendiente`. Eso es lo que hace que prender el flag mas tarde no pida
    reguardar ningun link — el trabajo util ya esta hecho y el cron lo levanta.

    El assert que importa es el de CERO jobs. Los otros tres estan para que
    "cero jobs" no pueda conseguirse de la forma equivocada, que seria un `PUT`
    que no hizo nada.
    """
    drive = _FakeDrivePort()
    queue = _RecordingQueue()
    client = make_client(
        (_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT),
        drive=drive,
        queue=queue,
        sync_enabled=False,
    )
    area = client.post("/areas", json={"name": "Sync Apagado"}, headers=_BEARER).json()

    resp = client.put(
        f"/areas/{area['id']}/folders/C/link",
        json={"drive_link": "https://drive.google.com/drive/folders/sync-apagado"},
        headers=_BEARER,
    )

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert queue.enqueued == [], (
        "con el sync apagado se encolan CERO jobs, no uno que despues falla"
    )

    assert drive.resolve_link_calls != [], "el flag apaga el sync, NO la validacion del link"
    row = _read_folder_row(owner_engine, resp.json()["id"])
    assert row.drive_link == "https://drive.google.com/drive/folders/sync-apagado"
    assert row.drive_id == _FAKE_TARGET.drive_id, "el vinculo se persiste igual, con su identidad"
    assert row.drive_sync_state == "pendiente", (
        "la carpeta queda pendiente: es lo que permite que el cron la levante el dia "
        "que el flag se prenda, sin volver a guardar el link"
    )
    # ESTA MITAD SOLO ASERTA EL ESTACIONAMIENTO. Que el cron efectivamente la
    # levante era prosa falsa hasta la correccion del review (C-1): nadie llamaba
    # a `run_initial` y ninguna consulta seleccionaba colecciones por
    # `drive_sync_state`. Lo prueban, cada uno su mitad:
    #   - `test_drive_sync_worker.py`
    #     `::test_a_folder_linked_while_the_sync_was_off_is_rescued_without_any_cursor`
    #     — el cron llama al rescate, y antes del barrido.
    #   - `test_drive_sync_status_endpoint.py`
    #     `::test_content_linked_while_the_sync_was_off_is_dispatched_once_it_is_rescued`
    #     — el contenido preexistente termina despachado, contra Postgres real.


def test_put_folder_link_enqueues_nothing_when_validation_fails(make_client: Any) -> None:
    """``Un link rechazado MUST NOT encolar nada -- ni un job que despues falle,
    ni uno que se cancele: cero jobs.``"""
    queue = _RecordingQueue()
    client = make_client(
        (_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT),
        drive=_FakeDrivePort(error=DriveAccessDenied("403 desde Drive")),
        queue=queue,
        sync_enabled=True,
    )
    area = client.post("/areas", json={"name": "No Encola Si Falla"}, headers=_BEARER).json()

    resp = client.put(
        f"/areas/{area['id']}/folders/C/link",
        json={"drive_link": "https://drive.google.com/drive/folders/sin-acceso"},
        headers=_BEARER,
    )

    assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
    assert queue.enqueued == [], "cero jobs, no un job que despues se cancela"


def test_initial_sync_job_never_sees_the_folder_without_resolved_identity(
    make_client: Any, write_owner_url: str, owner_engine: AsyncEngine
) -> None:
    """``El job MUST NOT poder observar la carpeta sin su identidad resuelta.``

    El instrumento es una cola que LEE LA FILA en el instante del encolado, con
    su propia conexion. Es la unica forma de observar el orden real: una
    asercion post-hoc sobre la fila veria el estado final y pasaria igual si el
    encolado hubiera ocurrido ANTES del commit.

    Una conexion distinta es parte del instrumento, no un detalle: si el
    encolado corriera dentro de la transaccion del UPDATE, esta lectura NO
    veria la identidad --todavia sin commitear-- y el test caeria.
    """
    seen: dict[str, Any] = {}

    class _ReadingQueue(QueuePort):
        async def enqueue(
            self, task_name: str, payload: dict[str, Any], queue: str = "default"
        ) -> str:
            engine = create_async_engine(write_owner_url, poolclass=sa.pool.NullPool)
            try:
                async with engine.begin() as conn:
                    row = (
                        await conn.execute(
                            sa.text(
                                "SELECT drive_id, drive_folder_id, drive_sync_state "
                                "FROM collections WHERE id = :id"
                            ),
                            {"id": payload["collection_id"]},
                        )
                    ).first()
                seen["drive_id"] = row.drive_id if row is not None else None
                seen["drive_folder_id"] = row.drive_folder_id if row is not None else None
                seen["drive_sync_state"] = row.drive_sync_state if row is not None else None
            finally:
                await engine.dispose()
            return "job-1"

        async def get_status(self, job_id: str) -> dict[str, Any]:
            return {"job_id": job_id, "status": "queued"}

        # `QueuePort.depth` es abstracto desde D16 (drive-shared-drive-sync): sin
        # el metodo, este doble ni siquiera se puede instanciar. Devuelve 0 porque
        # ninguna ruta de este test lee la profundidad; si alguna empezara a
        # leerla, el 0 seria una respuesta y no un olvido, asi que el dia que eso
        # pase el assert que falle va a apuntar aca.
        async def depth(self, queue: str = "default") -> int:
            return 0

    client = make_client(
        (_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT),
        queue=_ReadingQueue(),
        sync_enabled=True,
    )
    area = client.post("/areas", json={"name": "Job Ve Identidad"}, headers=_BEARER).json()

    resp = client.put(
        f"/areas/{area['id']}/folders/C/link",
        json={"drive_link": "https://drive.google.com/drive/folders/visible"},
        headers=_BEARER,
    )
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"

    assert seen, "el job MUST haberse encolado"
    assert seen["drive_id"] == _FAKE_TARGET.drive_id
    assert seen["drive_folder_id"] == "visible"
    assert seen["drive_sync_state"] == "pendiente"


def test_put_folder_link_keeps_the_link_when_enqueueing_fails(
    make_client: Any, owner_engine: AsyncEngine
) -> None:
    """``Un fallo del encolado MUST NOT revertir el vinculo ni convertir la
    respuesta en error. Perder el atajo MUST NOT perder el vinculo.``

    La carpeta queda `pendiente` y el cron la recoge en su siguiente corrida:
    el encolado es un ATAJO sobre un backstop que ya existe, no el unico camino.
    """
    queue = _RecordingQueue(fail=True)
    client = make_client(
        (_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT), queue=queue, sync_enabled=True
    )
    area = client.post("/areas", json={"name": "Cola Caida"}, headers=_BEARER).json()

    resp = client.put(
        f"/areas/{area['id']}/folders/C/link",
        json={"drive_link": "https://drive.google.com/drive/folders/cola-caida"},
        headers=_BEARER,
    )

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    row = _read_folder_row(owner_engine, resp.json()["id"])
    assert row.drive_link == "https://drive.google.com/drive/folders/cola-caida"
    assert row.drive_id == _FAKE_TARGET.drive_id
    assert row.drive_sync_state == "pendiente", (
        "la carpeta MUST quedar pendiente para que el cron la recoja"
    )
    # Igual que arriba: aca se aserta el ESTACIONAMIENTO. Que el cron la recoja
    # lo prueba
    # `test_drive_sync_worker.py::test_the_cron_runs_the_initial_sync_of_every_pending_folder`.


def test_relinking_the_same_folder_enqueues_again_without_reingesting(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str
) -> None:
    """``Re-vincular MUST encolar de nuevo, incluso si la identidad no cambio.``

    ALCANCE DECLARADO: este test cubre la mitad que el `PUT` puede fallar --que
    re-vincular encola otra vez y que el endpoint no toca por su cuenta nada ya
    ingerido--. La otra mitad del scenario ("al ejecutarse no reingesta ninguna
    fuente ni soft-deletea ningun chunk") es del MOTOR, que no existe hasta el
    clúster D, y la verifica el dedupe por hash de la unidad 2.24. Se dice aca y
    no se simula: un test que fingiera ejecutar el job estaria afirmando una
    conducta que todavia nadie escribio.
    """
    queue = _RecordingQueue()
    client = make_client(
        (_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT), queue=queue, sync_enabled=True
    )
    area = client.post("/areas", json={"name": "Re Vincular Igual"}, headers=_BEARER).json()
    link = "https://drive.google.com/drive/folders/la-misma"

    first = client.put(
        f"/areas/{area['id']}/folders/C/link", json={"drive_link": link}, headers=_BEARER
    )
    assert first.status_code == 200, f"setup failed: {first.text}"
    collection_id = first.json()["id"]
    source_id = _seed_ingested_source(owner_engine, org_id=seeded_org, collection_id=collection_id)

    second = client.put(
        f"/areas/{area['id']}/folders/C/link", json={"drive_link": link}, headers=_BEARER
    )

    assert second.status_code == 200, f"Expected 200, got {second.status_code}: {second.text}"
    assert len(queue.enqueued) == 2, (
        "re-vincular es una accion explicita del Admin: MUST encolar de nuevo "
        "aunque la identidad resuelta no haya cambiado"
    )
    assert _count_active_chunks(owner_engine, source_id) == 1, (
        "el PUT MUST NOT soft-deletear nada: la suspension es una decision del motor"
    )


def test_relinking_to_a_different_folder_keeps_the_previously_ingested_content(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str
) -> None:
    """``El contenido ya ingerido desde la carpeta anterior MUST NOT borrarse por
    el re-vinculo.``

    Es la contracara de la politica R2: cambiar de carpeta es una decision de
    gobierno, no una orden de destruir el corpus que ya se ingirio.
    """
    drive = _FakeDrivePort()
    client = make_client(
        (_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT), drive=drive, sync_enabled=False
    )
    area = client.post("/areas", json={"name": "Re Vincular Otra"}, headers=_BEARER).json()
    first = client.put(
        f"/areas/{area['id']}/folders/C/link",
        json={"drive_link": "https://drive.google.com/drive/folders/la-vieja"},
        headers=_BEARER,
    )
    assert first.status_code == 200, f"setup failed: {first.text}"
    collection_id = first.json()["id"]
    source_id = _seed_ingested_source(owner_engine, org_id=seeded_org, collection_id=collection_id)

    otra = DriveTarget(drive_id="0AOtraUnidad", folder_id="otroFolderId", name="Otra")
    client2 = make_client(
        (_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT), drive=_FakeDrivePort(target=otra)
    )
    second = client2.put(
        f"/areas/{area['id']}/folders/C/link",
        json={"drive_link": "https://drive.google.com/drive/folders/la-nueva"},
        headers=_BEARER,
    )

    assert second.status_code == 200, f"Expected 200, got {second.status_code}: {second.text}"
    row = _read_folder_row(owner_engine, collection_id)
    assert row.drive_folder_id == otra.folder_id, "la identidad MUST apuntar a la carpeta nueva"
    assert _count_active_chunks(owner_engine, source_id) == 1, (
        "lo ingerido desde la carpeta anterior sigue consultable"
    )


def test_no_folder_has_a_link_without_resolved_drive_identity(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str
) -> None:
    """spec areas-folders-levels §una-carpeta-vinculada-tiene-identidad-de-drive-resuelta.

    ALCANCE DECLARADO: el barrido se hace sobre las carpetas de ESTA
    organizacion y bajo la configuracion NORMATIVA POR DEFECTO
    (`DRIVE_LINK_VALIDATION_ENFORCED` encendido). La invariante NO puede
    afirmarse sobre toda fila de `collections` del sistema, y no por un
    descuido: D13 decide explicitamente NO backfillear los links preexistentes
    --requeriria red dentro de una migracion-- y define
    `drive_link IS NOT NULL AND drive_id IS NULL` como el estado *vinculado
    legacy, no sincronizable*. El scenario del delta, leido al pie de la letra,
    contradice a D13; la contradiccion esta reportada en apply-progress y aca se
    fija lo que SI es cierto y load-bearing: ninguna carpeta vinculada POR ESTE
    ENDPOINT queda sin identidad.
    """
    client = make_client((_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT))
    area = client.post("/areas", json={"name": "Sin Zona Gris"}, headers=_BEARER).json()
    for code in ("P", "R", "C"):
        resp = client.put(
            f"/areas/{area['id']}/folders/{code}/link",
            json={"drive_link": f"https://drive.google.com/drive/folders/{code}"},
            headers=_BEARER,
        )
        assert resp.status_code == 200, f"setup failed for {code}: {resp.text}"

    async def _scan() -> list[Any]:
        async with owner_engine.begin() as conn:
            return list(
                (
                    await conn.execute(
                        sa.text(
                            "SELECT id FROM collections WHERE org_id = :org "
                            "AND drive_link IS NOT NULL "
                            "AND (drive_id IS NULL OR drive_folder_id IS NULL)"
                        ),
                        {"org": seeded_org},
                    )
                ).all()
            )

    assert asyncio.run(_scan()) == [], (
        "MUST NOT existir el estado intermedio 'tiene link pero no se sabe si sirve'"
    )


def test_folders_linked_count_counts_only_verified_links(make_client: Any) -> None:
    """spec areas-folders-levels: ``el conteo cuenta solo las verificadas``.

    El conteo sigue siendo `drive_link IS NOT NULL` y NO se toco: es correcto
    por construccion desde que un link rechazado ya no llega a persistirse. El
    test fija esa consecuencia --que es la que se puede romper-- en vez del
    predicado, que es un detalle de implementacion.
    """
    client = make_client(
        (_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT),
        drive=_FakeDrivePort(error=DriveAccessDenied("403 desde Drive")),
    )
    area = client.post("/areas", json={"name": "Conteo Verificado"}, headers=_BEARER).json()

    rechazado = client.put(
        f"/areas/{area['id']}/folders/C/link",
        json={"drive_link": "https://drive.google.com/drive/folders/sin-acceso"},
        headers=_BEARER,
    )
    assert rechazado.status_code == 422, f"Expected 422, got {rechazado.text}"

    catalogo = client.get("/areas", headers=_BEARER).json()
    tech = next(a for a in catalogo["areas"] if a["id"] == area["id"])
    assert tech["folders_linked_count"] == 0, (
        "una carpeta cuyo vinculo fue rechazado MUST NOT contar como vinculada"
    )


def test_unlinking_a_folder_keeps_the_already_ingested_content(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str
) -> None:
    """spec areas-folders-levels: ``desvincular no destruye el contenido ya ingerido``.

    ALCANCE DECLARADO: **no existe ninguna operacion de desvinculacion** en el
    sistema --ni endpoint, ni control de UI, ni tarea entre las 82 del ciclo que
    la cree-- (verificado por grep sin `head` sobre `apps/`). El delta norma una
    operacion inexistente; esta reportado en apply-progress.

    Lo que SI se puede verificar, y es la mitad load-bearing del requirement, es
    que **nada cascadea** de `collections` hacia el contenido ingerido: limpiar
    link e identidad no arrastra fuentes ni chunks. Por eso la desvinculacion se
    hace a nivel fila. Si manana se agrega el endpoint, esta invariante ya esta
    fijada y el endpoint solo tiene que respetarla.
    """
    client = make_client((_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT))
    area = client.post("/areas", json={"name": "Desvincular"}, headers=_BEARER).json()
    linked = client.put(
        f"/areas/{area['id']}/folders/C/link",
        json={"drive_link": "https://drive.google.com/drive/folders/a-desvincular"},
        headers=_BEARER,
    )
    assert linked.status_code == 200, f"setup failed: {linked.text}"
    collection_id = linked.json()["id"]
    source_id = _seed_ingested_source(owner_engine, org_id=seeded_org, collection_id=collection_id)

    async def _unlink() -> None:
        async with owner_engine.begin() as conn:
            await conn.execute(
                sa.text(
                    "UPDATE collections SET drive_link = NULL, drive_id = NULL, "
                    "drive_folder_id = NULL, drive_link_verified_at = NULL, "
                    "drive_sync_state = NULL WHERE id = :id"
                ),
                {"id": collection_id},
            )

    asyncio.run(_unlink())

    row = _read_folder_row(owner_engine, collection_id)
    assert row.drive_link is None and row.drive_id is None, "link e identidad se limpian JUNTOS"
    assert _count_active_chunks(owner_engine, source_id) == 1, (
        "desvincular MUST NOT borrar ni purgar el contenido ya ingerido"
    )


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


# ---------------------------------------------------------------------------
# drive-shared-drive-sync, task 4.3 — el PUT contra el HOST de Drive
#
# Todo lo de arriba inyecta ``_FakeDrivePort``: un doble del PUERTO, que por
# construccion decide el veredicto ANTES de que exista un status HTTP. La
# cadena que ningun test ejercita entera es la otra:
#
#     HTTP 404/403/5xx  ->  HttpDriveAdapter._translate  ->  DriveError tipado
#                       ->  _DRIVE_REJECTION_CODES        ->  422 / 503
#                       ->  la fila de `collections`
#
# Un doble del port no puede cubrirla porque empieza despues del primer paso.
# Con ``pytest-httpx`` el adapter REAL sale a ``www.googleapis.com`` y lo unico
# simulado es la respuesta, que es exactamente el borde que no controlamos.
# ---------------------------------------------------------------------------


class _StubDriveCredentials:
    """Token fijo. La federacion WIF tiene su propia suite y no es lo que 4.3 mide."""

    async def access_token(self) -> str:
        return "ya29.stub-token"


def _drive_files_url(folder_id: str) -> str:
    """La URL EXACTA que el adapter construye, incluidos sus dos query params.

    Se escribe entera a proposito: si el adapter dejara de mandar
    ``supportsAllDrives`` —el flag sin el cual una unidad compartida responde
    404— este match dejaria de aplicar y el test fallaria, que es justo lo que
    se quiere que pase.
    """
    return (
        f"https://{DRIVE_API_HOST}/drive/v3/files/{folder_id}"
        "?supportsAllDrives=true&fields=id%2CdriveId%2Cname%2CmimeType"
    )


@pytest.mark.httpx_mock(assert_all_responses_were_requested=True)
def test_put_folder_link_over_http_leaves_no_linked_row_when_drive_answers_404(
    make_client: Any, owner_engine: AsyncEngine, httpx_mock: Any
) -> None:
    """spec api-endpoints: ``un link inaccesible para la service account NO se guarda``.

    Misma propiedad que ``test_put_folder_link_rejects_a_link_the_service_account
    _cannot_read``, un piso mas abajo: aca el 404 es un STATUS HTTP real que el
    adapter tiene que traducir, no un tipo de excepcion que el test eligio.
    """
    folder_id = "carpetaQueNoExiste"
    httpx_mock.add_response(
        url=_drive_files_url(folder_id),
        status_code=404,
        json={"error": {"code": 404, "message": "File not found"}},
    )

    client = make_client(
        (_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT),
        drive=HttpDriveAdapter(_StubDriveCredentials()),
    )
    area = client.post("/areas", json={"name": "Http 404"}, headers=_BEARER).json()

    resp = client.put(
        f"/areas/{area['id']}/folders/C/link",
        json={"drive_link": f"https://drive.google.com/drive/folders/{folder_id}"},
        headers=_BEARER,
    )

    assert resp.status_code == 422, f"Expected 422, got {resp.status_code}: {resp.text}"
    detail = client.get(f"/areas/{area['id']}", headers=_BEARER).json()
    folder = next(f for f in detail["folders"] if f["sensitivity"] == "confidencial")
    assert folder["linked"] is False, "un 404 de Drive MUST NOT dejar la fila vinculada"
    assert folder["drive_link"] is None

    row = _read_folder_row(owner_engine, folder["id"])
    assert row.drive_link is None
    assert row.drive_id is None and row.drive_folder_id is None
    assert row.drive_link_verified_at is None
    # `pendiente` significa "vinculada y esperando el listado". Escribirlo sobre
    # una carpeta que NO quedo vinculada le daria al cron una carpeta que
    # atender y al Admin un estado que no corresponde a nada.
    assert row.drive_sync_state is None


@pytest.mark.httpx_mock(assert_all_responses_were_requested=True)
def test_put_folder_link_over_http_answers_503_and_leaves_no_row_when_drive_is_down(
    make_client: Any, owner_engine: AsyncEngine, httpx_mock: Any
) -> None:
    """Un 5xx es INDETERMINADO: 503, nunca 422 (``_DRIVE_REJECTION_CODES``).

    La distincion solo es observable extremo a extremo: el adapter la produce
    (``_translate``: 429 y >=500 -> ``DriveUnavailable``) y el router la
    traduce. Decirle 422 al Admin lo manda a revisar un link que probablemente
    este perfecto, y ademas la carpeta tampoco queda vinculada — las dos mitades
    importan, asi que las dos se asertan.
    """
    folder_id = "carpetaConDriveCaido"
    httpx_mock.add_response(
        url=_drive_files_url(folder_id),
        status_code=503,
        json={"error": {"code": 503, "message": "Backend Error"}},
    )

    client = make_client(
        (_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT),
        drive=HttpDriveAdapter(_StubDriveCredentials()),
    )
    area = client.post("/areas", json={"name": "Http 503"}, headers=_BEARER).json()

    resp = client.put(
        f"/areas/{area['id']}/folders/C/link",
        json={"drive_link": f"https://drive.google.com/drive/folders/{folder_id}"},
        headers=_BEARER,
    )

    assert resp.status_code == 503, f"Expected 503, got {resp.status_code}: {resp.text}"
    # LO QUE ESTE TEST **NO** PUEDE AFIRMAR, y conviene decirlo donde se lee.
    #
    # Mutando la rama 5xx de `_translate` (ronda 5 de la tarea 4.5) este endpoint
    # SIGUE contestando 503: `_drive_rejection_code` cae a 503 tambien para un
    # `DriveError` que nadie clasifico, asi que el status no distingue "5xx bien
    # clasificado" de "error desconocido atrapado por el respaldo". Quien mata
    # esa mutacion es `tests/unit/test_drive_adapter.py`
    # (`..._translates_http_status_into_a_typed_domain_error[503-DriveUnavailable]`).
    #
    # El motivo SI es observable desde lote-chico-rutas-y-errores (hallazgo 63):
    # el rechazo viaja como `DriveLinkRejectedError` con su `type` y un `code`
    # cerrado, por un handler propio que no pasa por `_http_exception_handler`
    # (el que enmascaraba el detail como "HTTP Error"). Lo fija
    # `test_put_folder_link_drive_rejection_carries_type_and_code`.
    #
    # Y sigue siendo un MUST: la respuesta NO lleva diagnostico crudo de Drive.
    body = resp.json()
    assert body["code"] == "unavailable", body
    assert "Backend Error" not in resp.text, (
        "el diagnostico crudo de Drive nunca viaja al cliente (design §RBAC)"
    )
    assert body["status"] == 503, body
    detail = client.get(f"/areas/{area['id']}", headers=_BEARER).json()
    folder = next(f for f in detail["folders"] if f["sensitivity"] == "confidencial")
    assert folder["linked"] is False, "un Drive caido MUST NOT dejar la fila vinculada"

    row = _read_folder_row(owner_engine, folder["id"])
    assert row.drive_link is None
    assert row.drive_id is None and row.drive_folder_id is None
    assert row.drive_sync_state is None


@pytest.mark.parametrize(
    ("error", "expected_status", "expected_code"),
    [
        pytest.param(DriveLinkNotParseable("raw: no id"), 422, "not_parseable", id="not_parseable"),
        pytest.param(DriveNotFound("raw: 404 File not found"), 422, "not_found", id="not_found"),
        pytest.param(DriveAccessDenied("raw: 403 forbidden"), 422, "access_denied", id="denied"),
        pytest.param(
            DriveCredentialError("raw: WIF token exchange failed"),
            503,
            "credential_error",
            id="credential_error",
        ),
        pytest.param(DriveUnavailable("raw: 503 Backend Error"), 503, "unavailable", id="down"),
    ],
)
def test_put_folder_link_drive_rejection_carries_type_and_code(
    make_client: Any, error: DriveError, expected_status: int, expected_code: str
) -> None:
    """spec api-endpoints §put-carpetas-vincula-o-cambia-el-link-de-drive,
    Scenario: el rechazo de Drive lleva un type propio y un code cerrado.

    Before this change the five reasons arrived as ``"HTTP Error"`` (hallazgo
    63) and the modal could only say "HTTP 422". The ``code`` is what the
    frontend translates; the raw Drive text still never travels.
    """
    client = make_client(
        (_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT), drive=_FakeDrivePort(error=error)
    )
    area = client.post("/areas", json={"name": f"Rechazo {expected_code}"}, headers=_BEARER).json()

    resp = client.put(
        f"/areas/{area['id']}/folders/R/link",
        json={"drive_link": "https://drive.google.com/drive/folders/rechazada"},
        headers=_BEARER,
    )

    assert resp.status_code == expected_status, resp.text
    assert resp.headers["content-type"].startswith("application/problem+json")
    body = resp.json()
    assert body["type"] == "https://mobeats.io/problems/drive-link-rejected", body
    assert body["code"] == expected_code, body
    assert "raw:" not in resp.text, "el diagnostico crudo de Drive nunca viaja al cliente"


# ---------------------------------------------------------------------------
# Correccion del review 4R — C-3: re-apuntar el link invalida el mapa de carpetas
# ---------------------------------------------------------------------------


def _seed_folder_mapping(
    owner_engine: AsyncEngine,
    *,
    org_id: str,
    folder_id: str,
    collection_id: str,
    parent_folder_id: str | None = None,
) -> None:
    """Una entrada del cache de atribucion, como la dejaria una caminata previa."""

    async def _write() -> None:
        async with owner_engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO drive_folder_map "
                    "(org_id, folder_id, collection_id, parent_folder_id) "
                    "VALUES (CAST(:org AS uuid), :f, CAST(:c AS uuid), :p)"
                ),
                {"org": org_id, "f": folder_id, "c": collection_id, "p": parent_folder_id},
            )

    asyncio.run(_write())


def _mapped_folders(owner_engine: AsyncEngine, org_id: str) -> set[str]:
    async def _read() -> set[str]:
        async with owner_engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
            )
            rows = (
                await conn.execute(
                    sa.text(
                        "SELECT folder_id FROM drive_folder_map WHERE org_id = CAST(:o AS uuid)"
                    ),
                    {"o": org_id},
                )
            ).fetchall()
        return {row.folder_id for row in rows}

    return asyncio.run(_read())


def test_linking_a_drive_folder_already_linked_elsewhere_is_a_conflict_not_a_500(
    make_client: Any, owner_engine: AsyncEngine
) -> None:
    """La otra mitad de RISK-004: el indice tiene que dar un ERROR UTIL.

    `ux_collections_drive_folder` convierte "una carpeta en dos collections" en
    imposible, y lo que vuelve por HTTP decide si eso es una guarda o un
    accidente: sin la rama que traduce la violacion, pegar dos veces el mismo
    link —una equivocacion corriente— responde 500, y un 500 no dice que hacer.

    Se aserta ademas que la SEGUNDA carpeta quedo intacta: el rollback tiene que
    dejar el estado anterior, no una fila a medio vincular.
    """
    client = make_client((_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT))
    area = client.post("/areas", json={"name": "Carpeta Repetida"}, headers=_BEARER).json()
    link = "https://drive.google.com/drive/folders/la-unica"

    first = client.put(
        f"/areas/{area['id']}/folders/C/link", json={"drive_link": link}, headers=_BEARER
    )
    assert first.status_code == 200, f"setup failed: {first.text}"

    second = client.put(
        f"/areas/{area['id']}/folders/R/link", json={"drive_link": link}, headers=_BEARER
    )

    assert second.status_code == 409, f"Expected 409, got {second.status_code}: {second.text}"
    detail = client.get(f"/areas/{area['id']}", headers=_BEARER).json()
    restringido = next(f for f in detail["folders"] if f["sensitivity"] == "restringido")
    assert restringido["linked"] is False, "el rollback deja la fila como estaba, sin vincular"
    row = _read_folder_row(owner_engine, restringido["id"])
    assert row.drive_folder_id is None and row.drive_sync_state is None


def test_duplicate_drive_folder_conflict_names_the_area_and_sensitivity_where_it_is_linked(
    make_client: Any,
) -> None:
    """vincular-carpeta-mensaje-de-duplicado: el 409 dice DONDE ya esta vinculada.

    Antes el 409 viajaba como ``HTTPException`` y el handler global le enmascaraba
    el ``detail`` a ``"Conflict."`` con ``type="about:blank"``: el cliente no podia
    distinguirlo de cualquier otro conflicto y el modal decia "Intenta de nuevo",
    que es falso — reintentar nunca funciona.

    DOS AREAS DISTINTAS Y DOS SENSIBILIDADES DISTINTAS, a proposito: con la misma
    Area (el test de arriba), devolver el Area PROPIA en vez de la que ya tiene el
    vinculo pasaria en verde. Aca el vinculo existente esta en ``Ventas`` /
    Confidencial y el intento es sobre ``Compras`` / Restringido.
    """
    client = make_client((_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT))
    ventas = client.post("/areas", json={"name": "Ventas"}, headers=_BEARER).json()
    compras = client.post("/areas", json={"name": "Compras"}, headers=_BEARER).json()
    link = "https://drive.google.com/drive/folders/la-compartida"

    first = client.put(
        f"/areas/{ventas['id']}/folders/C/link", json={"drive_link": link}, headers=_BEARER
    )
    assert first.status_code == 200, f"setup failed: {first.text}"

    second = client.put(
        f"/areas/{compras['id']}/folders/R/link", json={"drive_link": link}, headers=_BEARER
    )

    assert second.status_code == 409, f"Expected 409, got {second.status_code}: {second.text}"
    assert second.headers["content-type"].startswith("application/problem+json")
    body = second.json()
    assert body["type"] == "https://mobeats.io/problems/drive-folder-already-linked", body
    assert body["linked_area_name"] == "Ventas", body
    assert body["linked_sensitivity"] == "confidencial", body
    assert body["detail"] == (
        "That Drive folder is already linked to another folder of this organization."
    ), body


def test_relinking_invalidates_the_cached_attribution_of_both_folders(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str
) -> None:
    """``invalidate_folder_subtree`` tenia UN solo llamador, y no era este.

    `_attribute` corta en el acierto de cache y hace `break` ANTES de llegar a
    `find_collection_for_linked_folder`, asi que la entrada rancia GANA: un Admin
    que corrige un link mal puesto sigue viendo los archivos ingiriendose con la
    sensibilidad vieja, indefinidamente.

    Se asertan las DOS carpetas y el SUBARBOL:

    - la anterior, con su descendiente, que es el caso del enunciado;
    - la nueva, que tambien puede traer entradas rancias de un vinculo anterior
      de otra collection — y una entrada rancia sobre la carpeta nueva atribuye
      igual de mal;
    - una entrada de OTRA carpeta sin relacion, que MUST sobrevivir: sin ella,
      un `DELETE` sin `WHERE` pasaria este test en verde.
    """
    # Sin `target` explicito: el doble deriva el `folder_id` del link, igual que
    # el adapter real, asi que los dos `PUT` resuelven a carpetas DISTINTAS.
    client = make_client((_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT), sync_enabled=False)
    area = client.post("/areas", json={"name": "Relink"}, headers=_BEARER).json()

    first = client.put(
        f"/areas/{area['id']}/folders/C/link",
        json={"drive_link": "https://drive.google.com/drive/folders/carpeta-vieja"},
        headers=_BEARER,
    )
    assert first.status_code == 200, f"setup failed: {first.text}"
    collection_id = first.json()["id"]

    # El cache que dejaria una caminata: la carpeta vieja, un hijo suyo, la
    # carpeta nueva ya resuelta desde antes, y una ajena que no se toca.
    _seed_folder_mapping(
        owner_engine, org_id=seeded_org, folder_id="carpeta-vieja", collection_id=collection_id
    )
    _seed_folder_mapping(
        owner_engine,
        org_id=seeded_org,
        folder_id="hijo-de-la-vieja",
        collection_id=collection_id,
        parent_folder_id="carpeta-vieja",
    )
    _seed_folder_mapping(
        owner_engine, org_id=seeded_org, folder_id="carpeta-nueva", collection_id=collection_id
    )
    _seed_folder_mapping(
        owner_engine, org_id=seeded_org, folder_id="carpeta-ajena", collection_id=collection_id
    )

    second = client.put(
        f"/areas/{area['id']}/folders/C/link",
        json={"drive_link": "https://drive.google.com/drive/folders/carpeta-nueva"},
        headers=_BEARER,
    )

    assert second.status_code == 200, f"Expected 200, got {second.status_code}: {second.text}"
    restantes = _mapped_folders(owner_engine, seeded_org)
    assert "carpeta-vieja" not in restantes, "la entrada rancia gana si no se invalida"
    assert "hijo-de-la-vieja" not in restantes, "el SUBARBOL tambien resuelve a la collection vieja"
    assert "carpeta-nueva" not in restantes
    assert "carpeta-ajena" in restantes, (
        "invalidar de mas seria un DELETE sin WHERE: este assert es lo que lo distingue"
    )
    row = _read_folder_row(owner_engine, collection_id)
    assert row.drive_folder_id == "carpeta-nueva", "y el vinculo nuevo quedo persistido igual"


# ---------------------------------------------------------------------------
# areas-folders-levels: las 3 carpetas son fijas, y la Sub-area es informativa
# ---------------------------------------------------------------------------


async def _folder_rows(owner_engine: AsyncEngine, area_id: str) -> list[tuple[str, str]]:
    async with owner_engine.begin() as conn:
        rows = (
            await conn.execute(
                sa.text(
                    "SELECT id, sensitivity FROM collections "
                    "WHERE area_id = :a AND sensitivity IS NOT NULL ORDER BY sensitivity"
                ),
                {"a": area_id},
            )
        ).all()
    return [(str(r.id), str(r.sensitivity)) for r in rows]


async def _insert_folder(
    owner_engine: AsyncEngine, *, org_id: str, area_id: str, sensitivity: str
) -> None:
    async with owner_engine.begin() as conn:
        await conn.execute(
            sa.text(
                "INSERT INTO collections (id, org_id, name, area_id, sensitivity) "
                "VALUES (:id, :o, :n, :a, :s)"
            ),
            {"id": str(uuid.uuid4()), "o": org_id, "n": "Cuarta", "a": area_id, "s": sensitivity},
        )


def test_area_folders_are_fixed_and_immutable(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str
) -> None:
    """areas-folders-levels §las carpetas de un area no se agregan, quitan ni renombran.

    Three layers hold the property, and each is pinned:

    1. The API has NO write surface over the folder set: the only route under
       ``.../folders/...`` is the Drive-link PUT, and ``/collections`` only writes
       the SOURCES inside a folder (``/collections/{id}/sources...``).
       Attempts on routes that do not exist are 404/405 -- a generic rejection, not
       a domain error (see the spec's note on this scenario).
    2. The routes that DO exist cannot reach the set: the link PUT rejects a
       sensitivity outside P/R/C with 422, and ``PATCH /areas/{id}`` only reads
       ``name`` (an extra ``folders`` key is ignored, NOT rejected).
    3. The database refuses a 4th folder: ``collections_area_sensitivity_uq`` makes
       ``(org, area, sensitivity)`` unique and the CHECK limits sensitivity to the
       three values, so a 4th row cannot exist even outside the API.
    """
    from fastapi.routing import APIRoute

    from mobeats_kb.api.main import app

    # Routes over the folder SET. `/collections/{id}/sources...` writes the sources
    # INSIDE a folder, never the folder itself, so it is out of this inventory.
    folder_routes = [
        (sorted(r.methods), r.path)
        for r in app.routes
        if isinstance(r, APIRoute)
        and ("/folders" in r.path or "/collections" in r.path)
        and "/sources" not in r.path
    ]
    assert folder_routes, "setup: the introspection found no folder/collection route at all"
    writers = [
        (methods, path)
        for methods, path in folder_routes
        if set(methods) & {"POST", "PUT", "PATCH", "DELETE"}
    ]
    assert writers == [(["PUT"], "/areas/{area_id}/folders/{sensitivity}/link")], (
        f"the only folder write route MUST be the Drive-link PUT; found {writers!r}"
    )

    client = make_client((_MANAGE_AREAS, _LINK_DRIVE_FOLDERS, _ASSIGN_SUBJECT))
    area = client.post("/areas", json={"name": "Carpetas Fijas"}, headers=_BEARER).json()
    area_id = area["id"]
    before = asyncio.run(_folder_rows(owner_engine, area_id))
    assert [s for _, s in before] == _ALL_SENSITIVITIES

    add = client.post(f"/areas/{area_id}/folders", json={"sensitivity": "P"}, headers=_BEARER)
    assert add.status_code in (404, 405), f"add a folder: {add.status_code}: {add.text}"
    remove = client.delete(f"/areas/{area_id}/folders/C", headers=_BEARER)
    assert remove.status_code in (404, 405), f"remove a folder: {remove.status_code}"
    bad_sensitivity = client.put(
        f"/areas/{area_id}/folders/X/link",
        json={"drive_link": "https://drive.google.com/drive/folders/abc"},
        headers=_BEARER,
    )
    assert bad_sensitivity.status_code == 422, (
        f"a 4th sensitivity: {bad_sensitivity.status_code}: {bad_sensitivity.text}"
    )
    patched = client.patch(
        f"/areas/{area_id}",
        json={"name": "Carpetas Fijas", "folders": [{"sensitivity": "publico_interno"}]},
        headers=_BEARER,
    )
    assert patched.status_code == 200, f"{patched.status_code}: {patched.text}"

    with pytest.raises(sa.exc.IntegrityError, match="collections_area_sensitivity_uq"):
        asyncio.run(
            _insert_folder(
                owner_engine, org_id=seeded_org, area_id=area_id, sensitivity="confidencial"
            )
        )
    with pytest.raises(sa.exc.IntegrityError, match="check"):
        asyncio.run(
            _insert_folder(owner_engine, org_id=seeded_org, area_id=area_id, sensitivity="secreto")
        )

    assert asyncio.run(_folder_rows(owner_engine, area_id)) == before, (
        "the Area MUST keep exactly its 3 original folders, same ids and sensitivities"
    )


async def _resolved_access(app_engine_url: str, *, org_id: str, user_id: str) -> AccessProfile:
    """The access profile EVERY request resolves (``_access_profile``, under RLS).

    It is the only user-derived input to retrieval: ``collection_ids`` (General
    scope) and ``area_collection_ids`` (Area scope) are what the search filters
    by. If a Sub-area changed it, it would change what the person can retrieve.
    """
    from mobeats_kb.infrastructure.persistence.postgres.identity_adapter import (
        PostgresIdentityAdapter,
    )

    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    sm = async_sessionmaker(engine, expire_on_commit=False)
    adapter = PostgresIdentityAdapter(identity_sessionmaker=sm, app_sessionmaker=sm)
    try:
        async with sm() as session, session.begin():
            conn = await session.connection()
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
            )
            return await adapter._access_profile(conn, user_id, org_id)  # noqa: SLF001
    finally:
        await engine.dispose()


async def _set_user_subarea(owner_engine: AsyncEngine, *, user_id: str, subarea_id: str) -> None:
    async with owner_engine.begin() as conn:
        await conn.execute(
            sa.text("UPDATE users SET subarea_id = :s WHERE id = :u"),
            {"s": subarea_id, "u": user_id},
        )


def _area_with_a_granted_level(
    client: TestClient, owner_engine: AsyncEngine, *, org_id: str, name: str
) -> tuple[dict[str, Any], str]:
    """An Area whose Level 1 can read its ``publico_interno`` folder."""
    area = client.post("/areas", json={"name": name}, headers=_BEARER).json()
    level_id = next(lv["id"] for lv in area["levels"] if lv["level_number"] == 1)
    asyncio.run(
        _insert_level_access(
            owner_engine, org_id=org_id, subject_level_id=level_id, area_id=area["id"]
        )
    )
    return area, level_id


def test_subarea_crud_does_not_change_resolved_access(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str, write_app_engine_url: str
) -> None:
    """areas-folders-levels §crear o editar una sub-area no cambia ningun acceso.

    The person is put IN the Sub-area before it is renamed, so the rename edits
    the person's own Sub-area -- the case where a leak would show.
    """
    client = make_client((_MANAGE_AREAS, _MANAGE_SUBAREAS, _ASSIGN_SUBJECT))
    area, level_id = _area_with_a_granted_level(
        client, owner_engine, org_id=seeded_org, name="Subarea Sin Acceso"
    )
    user_id = asyncio.run(
        _insert_user_with_level(owner_engine, org_id=seeded_org, level_id=level_id)
    )
    before = asyncio.run(_resolved_access(write_app_engine_url, org_id=seeded_org, user_id=user_id))
    assert before.collection_ids, "setup: the Level grant MUST resolve to a folder"

    created = client.post(
        f"/areas/{area['id']}/subareas", json={"name": "Plataforma"}, headers=_BEARER
    )
    assert created.status_code == 201, f"{created.status_code}: {created.text}"
    subarea_id = created.json()["id"]
    asyncio.run(_set_user_subarea(owner_engine, user_id=user_id, subarea_id=subarea_id))
    renamed = client.patch(f"/subareas/{subarea_id}", json={"name": "Datos"}, headers=_BEARER)
    assert renamed.status_code == 200, f"{renamed.status_code}: {renamed.text}"

    after = asyncio.run(_resolved_access(write_app_engine_url, org_id=seeded_org, user_id=user_id))
    assert after == before, "creating/renaming a Sub-area MUST NOT change the resolved access"


def test_subarea_does_not_filter_retrieval(
    make_client: Any, owner_engine: AsyncEngine, seeded_org: str, write_app_engine_url: str
) -> None:
    """areas-folders-levels §la sub-area no participa del filtro de recuperacion.

    Same Area, same Level, three Sub-area states (none, A, B): the resolved
    access -- and with it the retrieval filter (``collection_ids`` /
    ``area_collection_ids``) -- MUST be identical. The person without a Sub-area
    is the reference, so a resolution that drops anything for people WITH one
    cannot pass by making everybody equally empty.
    """
    client = make_client((_MANAGE_AREAS, _MANAGE_SUBAREAS, _ASSIGN_SUBJECT))
    area, level_id = _area_with_a_granted_level(
        client, owner_engine, org_id=seeded_org, name="Subarea Sin Filtro"
    )
    subareas = [
        client.post(f"/areas/{area['id']}/subareas", json={"name": name}, headers=_BEARER).json()[
            "id"
        ]
        for name in ("Backend", "Frontend")
    ]
    reference, *with_subarea = [
        asyncio.run(_insert_user_with_level(owner_engine, org_id=seeded_org, level_id=level_id))
        for _ in range(3)
    ]
    for user_id, subarea_id in zip(with_subarea, subareas, strict=True):
        asyncio.run(_set_user_subarea(owner_engine, user_id=user_id, subarea_id=subarea_id))

    profiles = [
        asyncio.run(_resolved_access(write_app_engine_url, org_id=seeded_org, user_id=u))
        for u in (reference, *with_subarea)
    ]
    public_folder = next(f["id"] for f in area["folders"] if f["sensitivity"] == "publico_interno")
    assert profiles[0].collection_ids == (public_folder,), (
        f"setup: the reference MUST resolve to the granted folder; got {profiles[0]!r}"
    )
    assert profiles[1] == profiles[0], "a Sub-area MUST NOT change what the person can retrieve"
    assert profiles[2] == profiles[0], "a Sub-area MUST NOT change what the person can retrieve"
