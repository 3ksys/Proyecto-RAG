"""Integration: ``GET /collections`` declares whether each collection is linked to Drive.

spec ``api-endpoints``
§``el-listado-de-colecciones-declara-si-la-coleccion-tiene-carpeta-de-drive-vinculada``.

WHY INTEGRATION AND NOT UNIT
----------------------------
What this requirement adds is a **SQL projection over two columns** of
``collections``. A session double would have to be told what to return, so the
assertion would only re-state the fixture: the predicate
``drive_id IS NOT NULL AND drive_folder_id IS NOT NULL`` would never actually
run. Real Postgres (testcontainer + alembic) is the only instrument that can
tell a linked collection from a **legacy** one, because the difference lives in
which columns Postgres holds NULL.

THE LEGACY CASE IS THE POINT. ``drive_link`` holds a folder URL that nobody ever
re-saved, so identity was never resolved: ``drive_id``/``drive_folder_id`` are
NULL. The sync engine already refuses it (``_SELECT_COLLECTION_LINK`` in
``drive_sync_repository.py``) because there is no folder id to list. A laxer
predicate here — say ``drive_link IS NOT NULL`` — would offer the user a
collection that can never have a single event.

THESE TESTS DO NOT RUN WITHOUT DOCKER::

    KB_REQUIRE_INTEGRATION=1 uv run pytest -v \\
        tests/integration/test_list_collections_endpoint.py --no-cov
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
from mobeats_kb.api.dependencies.rbac import get_rbac_service
from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.ports.identity_port import AccessProfile, ResolvedIdentity
from tests.conftest import make_auth_override, make_claims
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

_BEARER = {"Authorization": "Bearer test-token"}

_DRIVE_ID = "0AUnidadCompartida"
_LINKED_FOLDER = "folder-vinculada"
_LEGACY_FOLDER_IN_THE_URL = "folder-que-nadie-reguardo"
#: Distinto de ``_LINKED_FOLDER`` a proposito: ``ux_collections_drive_folder`` es
#: un indice unico parcial sobre ``(org_id, drive_folder_id)``.
_ORPHAN_FOLDER = "folder-sin-unidad"


# ---------------------------------------------------------------------------
# Container + engines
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


# ---------------------------------------------------------------------------
# Seed
# ---------------------------------------------------------------------------


async def _seed_collections(owner_engine_url: str, *, org_id: str) -> dict[str, str]:
    """One org and the FIVE combinations the predicate has to tell apart.

    * ``linked``     — identity and folder resolved: the only one that is linked.
    * ``legacy``     — a link URL was saved but identity never resolved.
    * ``bare``       — no Drive data at all.
    * ``half_drive``  — ``drive_id`` without ``drive_folder_id``.
    * ``half_folder`` — ``drive_folder_id`` without ``drive_id``.

    THE TWO HALF ROWS ARE THE ONLY ONES THAT KILL A HALF-PREDICATE MUTANT, and
    the spec's rationale for the other three is wrong on this point. The delta
    says keeping "no Drive data" and "legacy" in one test kills a mutant that
    checks a single column — MEASURED, IT DOES NOT: a legacy row has BOTH columns
    NULL (``areas.py`` writes link and identity in one statement, and
    ``areas-folders-levels §una-carpeta-vinculada-tiene-identidad-de-drive-resuelta``
    declares the half state MUST NOT exist), so ``drive_folder_id IS NOT NULL``
    alone answers false for all three and survives — verified by mutation.

    One half row is not enough either, and that mistake was also measured here:
    ``half_drive`` only kills the mutant that keeps ``drive_id``, because the
    mutant that keeps ``drive_folder_id`` answers false on it, which is the
    expected value. Each half row kills exactly the mutant that drops ITS OWN
    column, so both are required.

    Seeding the half states directly in Postgres is deliberate. The application
    invariant forbids producing them, but a hand fix or an old migration can
    leave one behind, and the requirement is that this endpoint uses THE
    ENGINE'S predicate — which checks both columns for exactly that reason.
    Without these rows the "same criterion as the engine" claim is unfalsifiable.
    """
    ids = {
        "linked": str(uuid.uuid4()),
        "legacy": str(uuid.uuid4()),
        "bare": str(uuid.uuid4()),
        "half_drive": str(uuid.uuid4()),
        "half_folder": str(uuid.uuid4()),
    }
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
            )
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT DO NOTHING"),
                {"id": org_id, "n": f"Org {org_id[:8]}"},
            )
            rows = [
                {
                    "id": ids["linked"],
                    "org": org_id,
                    "n": "Coleccion vinculada",
                    "drv": _DRIVE_ID,
                    "fid": _LINKED_FOLDER,
                    "link": f"https://drive.google.com/drive/folders/{_LINKED_FOLDER}",
                    "state": "pendiente",
                },
                {
                    "id": ids["legacy"],
                    "org": org_id,
                    "n": "Coleccion legacy",
                    "drv": None,
                    "fid": None,
                    "link": (f"https://drive.google.com/drive/folders/{_LEGACY_FOLDER_IN_THE_URL}"),
                    "state": None,
                },
                {
                    "id": ids["bare"],
                    "org": org_id,
                    "n": "Coleccion sin drive",
                    "drv": None,
                    "fid": None,
                    "link": None,
                    "state": None,
                },
                {
                    "id": ids["half_drive"],
                    "org": org_id,
                    "n": "Coleccion con unidad sin carpeta",
                    "drv": _DRIVE_ID,
                    "fid": None,
                    "link": None,
                    "state": None,
                },
                {
                    "id": ids["half_folder"],
                    "org": org_id,
                    "n": "Coleccion con carpeta sin unidad",
                    "drv": None,
                    "fid": _ORPHAN_FOLDER,
                    "link": None,
                    "state": None,
                },
            ]
            for row in rows:
                await conn.execute(
                    sa.text(
                        "INSERT INTO collections (id, org_id, name, drive_id, drive_folder_id, "
                        "drive_link, drive_sync_state) "
                        "VALUES (:id, :org, :n, :drv, :fid, :link, :state)"
                    ),
                    row,
                )
    finally:
        await engine.dispose()
    return ids


class _ScopedReader:
    """An identity whose RESOLVED access set is exactly the seeded collections.

    Overriding the resolver is not a shortcut: ``get_current_claims`` otherwise
    builds ``PostgresIdentityAdapter`` from the PRODUCTION settings DSN, so every
    request would try to reach a host that does not exist from a developer
    machine. Both entry points are implemented because which one runs depends on
    ``session_auth_enabled``, a setting this file does not control.
    """

    def __init__(self, *, user_id: str, org_id: str, collection_ids: tuple[str, ...]) -> None:
        self._user_id = user_id
        self._org_id = org_id
        self._collection_ids = collection_ids

    def _identity(self) -> ResolvedIdentity:
        return ResolvedIdentity(
            user_id=self._user_id,
            org_id=self._org_id,
            status="active",
            email="list-collections@test.invalid",
            display_name="List Collections Reader",
            access=AccessProfile(collection_ids=self._collection_ids),
        )

    async def resolve(
        self, *, email: str, sub: str, iat: int | None, raw: dict[str, Any] | None = None
    ) -> ResolvedIdentity:
        del email, sub, iat, raw
        return self._identity()

    async def resolve_by_user_id(self, *, user_id: str, iat: int | None) -> ResolvedIdentity:
        del user_id, iat
        return self._identity()


def _make_client(
    app_engine_url: str, *, org_id: str, collection_ids: tuple[str, ...]
) -> tuple[TestClient, Any]:
    from mobeats_kb.api.main import app

    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    sm = async_sessionmaker(engine, expire_on_commit=False)
    user_id = str(uuid.uuid4())
    claims = make_claims(org_id, collection_ids, sub=user_id)
    app.dependency_overrides[get_auth_port] = lambda: make_auth_override(claims)
    app.dependency_overrides[get_identity_resolver] = lambda: _ScopedReader(
        user_id=user_id, org_id=org_id, collection_ids=collection_ids
    )
    app.dependency_overrides[get_rbac_service] = lambda: RbacService()
    app.dependency_overrides[get_sessionmaker] = lambda: sm
    return TestClient(app, raise_server_exceptions=False), engine


async def _close_client(engine: Any) -> None:
    from mobeats_kb.api.main import app

    app.dependency_overrides.clear()
    await engine.dispose()


@pytest.fixture
async def listed(owner_engine_url: str, app_engine_url: str) -> Any:
    """``GET /collections`` once, indexed by the seed key of each collection."""
    org_id = str(uuid.uuid4())
    ids = await _seed_collections(owner_engine_url, org_id=org_id)
    client, engine = _make_client(app_engine_url, org_id=org_id, collection_ids=tuple(ids.values()))
    try:
        response = client.get("/collections", headers=_BEARER)
        assert response.status_code == 200, response.text
        body = response.json()
    finally:
        client.close()
        await _close_client(engine)

    by_id = {item["id"]: item for item in body}
    assert set(by_id) == set(ids.values()), f"expected the five seeded collections, got {body}"
    return {key: by_id[value] for key, value in ids.items()}, body


# ---------------------------------------------------------------------------
# Scenario: una coleccion con carpeta vinculada se declara vinculada
# ---------------------------------------------------------------------------


async def test_list_collections_flags_a_collection_with_a_resolved_drive_link(
    listed: Any,
) -> None:
    """spec api-endpoints §el-listado-...-tiene-carpeta-de-drive-vinculada, scenario 1."""
    items, _ = listed
    linked = items["linked"]

    assert linked["has_linked_drive_folder"] is True, linked
    assert linked["name"] == "Coleccion vinculada"


# ---------------------------------------------------------------------------
# Scenario: sin carpeta y vinculo legacy se declaran NO vinculadas
# ---------------------------------------------------------------------------


async def test_list_collections_does_not_flag_an_unlinked_or_legacy_collection(
    listed: Any,
) -> None:
    """spec api-endpoints §el-listado-...-tiene-carpeta-de-drive-vinculada, scenario 2.

    THE TWO CASES LIVE IN ONE TEST ON PURPOSE. Split in two, a mutant that checks
    only ``drive_folder_id`` still passes the "no Drive data at all" case and only
    dies on the legacy one; keeping them together means either half kills it.
    """
    items, _ = listed

    assert items["bare"]["has_linked_drive_folder"] is False, items["bare"]
    assert items["legacy"]["has_linked_drive_folder"] is False, items["legacy"]
    assert items["half_drive"]["has_linked_drive_folder"] is False, items["half_drive"]
    assert items["half_folder"]["has_linked_drive_folder"] is False, items["half_folder"]


# ---------------------------------------------------------------------------
# Scenario: el campo es aditivo
# ---------------------------------------------------------------------------


async def test_list_collections_keeps_id_and_name_unchanged(listed: Any) -> None:
    """spec api-endpoints §el-listado-...-tiene-carpeta-de-drive-vinculada, scenario 3."""
    items, _ = listed

    for key, item in items.items():
        assert isinstance(item["id"], str), key
        assert isinstance(item["name"], str), key
    assert items["linked"]["name"] == "Coleccion vinculada"
    assert items["legacy"]["name"] == "Coleccion legacy"
    assert items["bare"]["name"] == "Coleccion sin drive"
    assert items["half_drive"]["name"] == "Coleccion con unidad sin carpeta"
    assert items["half_folder"]["name"] == "Coleccion con carpeta sin unidad"


# ---------------------------------------------------------------------------
# Scenario: el listado no filtra configuracion de la credencial
# ---------------------------------------------------------------------------


async def test_list_collections_never_leaks_drive_identifiers(listed: Any) -> None:
    """spec api-endpoints §el-listado-...-tiene-carpeta-de-drive-vinculada, scenario 4.

    Asserted over the RAW body, not over parsed keys: a drive id smuggled inside
    a nested object or a rendered string would pass a key check and fail this one.
    """
    _, body = listed

    assert [sorted(item) for item in body] == [
        ["has_linked_drive_folder", "id", "name"] for _ in body
    ], body

    import json as _json

    raw = _json.dumps(body)
    assert _DRIVE_ID not in raw, raw
    assert _LINKED_FOLDER not in raw, raw
    assert "drive.google.com" not in raw, raw
