"""Integration: la migracion que completa los grants del Admin (``e4f5a6b7c8d9``).

Spec: ``level-access-grants §el-completado-inserta-todo-grant-del-admin-faltante-de-forma-idempotente``.
Design: ``admin-acceso-completo-y-shell/design.md`` D1 y D8.

POR QUE CORRE COMO ``rls_owner_url`` Y NO COMO ``postgres``
------------------------------------------------------------
En ``dev`` las migraciones las corre el master de RDS: dueno de las tablas,
``rds_superuser``, **sin** superusuario ni ``BYPASSRLS``. ``FORCE ROW LEVEL
SECURITY`` lo filtra: sin GUC ve cero areas y, sin guardas, completaria cero
filas y saldria con exito. El superusuario del contenedor bypassea la RLS y
esconde exactamente esa falla, asi que toda corrida de la migracion en este
modulo va como ``rls_owner_url`` (``tests/integration/conftest.py``) y toda
VERIFICACION se lee con el superusuario, que ve la verdad de la tabla.

Y por eso el primer test afirma que se insertaron **mas de cero** filas: el
modo de falla que este modulo existe para atrapar es silencioso.

ESTADO COMPARTIDO, EN ORDEN
---------------------------
``completed`` (scope de modulo) baja a ``d3e4f5a6b7c8``, siembra dos orgs y
sube a ``e4f5a6b7c8d9`` como dueno sin bypass. Los tests leen ese estado; el de
revertir corre despues y deja la base otra vez en ``head``.

Strict TDD: escrito ANTES de que la migracion existiera (RED -> GREEN).
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import uuid
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import create_async_engine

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

_BACKEND_DIR = Path(__file__).resolve().parents[2]  # apps/backend/
_REVISION = "e4f5a6b7c8d9"
_DOWN_REVISION = "d3e4f5a6b7c8"
_MIGRATION_FILE = (
    _BACKEND_DIR
    / "src/mobeats_kb/infrastructure/persistence/postgres/versions"
    / "20260923_0001_e4f5a6b7c8d9_backfill_admin_area_grants.py"
)

_SENSITIVITIES = ("publico_interno", "restringido", "confidencial")
_RLS_TABLES = ("areas", "level_area_access")


# --------------------------------------------------------------------------- #
# Andamiaje
# --------------------------------------------------------------------------- #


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


def _run_alembic(target: str, database_url: str, *, verb: str) -> subprocess.CompletedProcess[str]:
    """Run ``alembic <verb> <target>`` the way production does (copia de
    ``test_drive_sync_event_log_rls.py``: cada modulo de migracion lleva la suya)."""
    return subprocess.run(  # noqa: S603, ASYNC221
        [sys.executable, "-m", "alembic", verb, target],
        cwd=str(_BACKEND_DIR),
        env={**os.environ, "DATABASE_URL": database_url},
        capture_output=True,
        text=True,
        timeout=180,
    )


def _load_migration() -> ModuleType:
    """Importar el modulo de la migracion por ruta: su nombre empieza con digitos."""
    spec = importlib.util.spec_from_file_location("_backfill_admin_grants", _MIGRATION_FILE)
    assert spec is not None and spec.loader is not None, f"no migration at {_MIGRATION_FILE}"
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def _exec(url: str, statements: list[tuple[str, dict[str, Any]]]) -> None:
    engine = create_async_engine(url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            for statement, params in statements:
                await conn.execute(sa.text(statement), params)
    finally:
        await engine.dispose()


async def _rows(url: str, statement: str, params: dict[str, Any] | None = None) -> list[Any]:
    engine = create_async_engine(url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn:
            return list((await conn.execute(sa.text(statement), params or {})).fetchall())
    finally:
        await engine.dispose()


_SNAPSHOT_SQL = (
    "SELECT id, org_id, subject_kind, subject_level_id, area_id, sensitivity, "
    "granted_at, granted_by FROM level_area_access WHERE org_id = ANY(:orgs) ORDER BY id"
)


async def _snapshot(superuser_url: str, orgs: list[str]) -> list[tuple[Any, ...]]:
    return [tuple(r) for r in await _rows(superuser_url, _SNAPSHOT_SQL, {"orgs": orgs})]


async def _seed_org(superuser_url: str) -> dict[str, str]:
    """Una org con: un area SIN filas Admin y con grants de Nivel, y otra con SOLO `P`.

    Sembrada con el superusuario, que no pasa por RLS: la siembra no es lo que
    se mide, la migracion si.
    """
    org = str(uuid.uuid4())
    empty_area = str(uuid.uuid4())
    p_area = str(uuid.uuid4())
    level = str(uuid.uuid4())
    preexisting_p = str(uuid.uuid4())
    await _exec(
        superuser_url,
        [
            ("INSERT INTO orgs (id, name) VALUES (:id, 'Backfill Probe')", {"id": org}),
            (
                "INSERT INTO areas (id, org_id, name) VALUES (:id, :o, 'Sin filas Admin')",
                {"id": empty_area, "o": org},
            ),
            (
                "INSERT INTO areas (id, org_id, name) VALUES (:id, :o, 'Solo P')",
                {"id": p_area, "o": org},
            ),
            (
                "INSERT INTO area_levels (id, org_id, area_id, level_number) "
                "VALUES (:id, :o, :a, 1)",
                {"id": level, "o": org, "a": empty_area},
            ),
            (
                "INSERT INTO level_area_access "
                "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
                "VALUES (:id, :o, 'level', :lvl, :a, 'restringido')",
                {"id": str(uuid.uuid4()), "o": org, "lvl": level, "a": empty_area},
            ),
            (
                "INSERT INTO level_area_access "
                "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
                "VALUES (:id, :o, 'level', :lvl, :a, 'publico_interno')",
                {"id": str(uuid.uuid4()), "o": org, "lvl": level, "a": p_area},
            ),
            (
                "INSERT INTO level_area_access "
                "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
                "VALUES (:id, :o, 'admin', NULL, :a, 'publico_interno')",
                {"id": preexisting_p, "o": org, "a": p_area},
            ),
        ],
    )
    return {
        "org": org,
        "empty_area": empty_area,
        "p_area": p_area,
        "preexisting_p": preexisting_p,
    }


async def _admin_rows_by_area(superuser_url: str, orgs: list[str]) -> dict[str, set[str]]:
    rows = await _rows(
        superuser_url,
        "SELECT area_id, sensitivity FROM level_area_access "
        "WHERE subject_kind = 'admin' AND org_id = ANY(:orgs)",
        {"orgs": orgs},
    )
    out: dict[str, set[str]] = {}
    for area_id, sensitivity in rows:
        out.setdefault(str(area_id), set()).add(str(sensitivity))
    return out


async def _force_flags(superuser_url: str) -> dict[str, bool]:
    rows = await _rows(
        superuser_url,
        "SELECT relname, relforcerowsecurity FROM pg_class "
        "WHERE relname = ANY(:t) AND relkind = 'r'",
        {"t": list(_RLS_TABLES)},
    )
    return {str(name): bool(flag) for name, flag in rows}


@pytest.fixture(scope="module")
async def completed(pg_container: PostgresEndpoint, rls_owner_url: str) -> dict[str, Any]:
    """Bajar a ``d3e4f5a6b7c8``, sembrar dos orgs y completar como dueno sin bypass."""
    superuser_url = pg_container.owner_url()

    # El rol TIENE que ser el del caso de dev; si no, el modulo entero mide otra cosa.
    shape = await _rows(
        rls_owner_url,
        "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user",
    )
    assert shape == [(False, False)], f"rls_owner is not the RDS-master shape: {shape}"

    down = _run_alembic(_DOWN_REVISION, rls_owner_url, verb="downgrade")
    assert down.returncode == 0, f"downgrade failed:\n{down.stdout}\n{down.stderr}"

    orgs = [await _seed_org(superuser_url), await _seed_org(superuser_url)]
    org_ids = [o["org"] for o in orgs]
    before = await _snapshot(superuser_url, org_ids)

    up = _run_alembic(_REVISION, rls_owner_url, verb="upgrade")
    assert up.returncode == 0, f"upgrade as rls_owner failed:\n{up.stdout}\n{up.stderr}"

    after = await _snapshot(superuser_url, org_ids)
    return {"orgs": orgs, "org_ids": org_ids, "before": before, "after": after, "up": up}


# --------------------------------------------------------------------------- #
# 1A.2 — completa toda fila faltante, en todas las orgs
# --------------------------------------------------------------------------- #


async def test_admin_grants_backfill_inserts_every_missing_admin_row(
    pg_container: PostgresEndpoint, completed: dict[str, Any]
) -> None:
    """Dos orgs, un area sin filas Admin y otra con solo `P`: las cuatro quedan con 3.

    Dos orgs porque una sola deja vivo al mutante que completa una sola; el
    dueno sin bypass porque el superusuario deja vivo al que pierde la
    visibilidad. Verificado con el superusuario, que lee la tabla sin filtro.
    """
    inserted = len(completed["after"]) - len(completed["before"])
    assert inserted > 0, (
        "the backfill inserted ZERO rows: that is the silent failure of a migration "
        "role filtered by FORCE RLS, not a success"
    )
    assert inserted == 10, f"2 orgs x (3 + 2) missing rows expected, got {inserted}"

    by_area = await _admin_rows_by_area(pg_container.owner_url(), completed["org_ids"])
    for org in completed["orgs"]:
        for area in (org["empty_area"], org["p_area"]):
            assert by_area.get(area) == set(_SENSITIVITIES), (
                f"area {area} of org {org['org']} has admin rows {by_area.get(area)}"
            )


# --------------------------------------------------------------------------- #
# 1A.3 — idempotencia, filas de Nivel, FORCE restaurado, revertir exacto
# --------------------------------------------------------------------------- #


async def test_admin_grants_backfill_never_touches_level_rows(
    completed: dict[str, Any],
) -> None:
    def level_rows(snapshot: list[tuple[Any, ...]]) -> list[tuple[Any, ...]]:
        return [row for row in snapshot if row[2] == "level"]

    assert len(level_rows(completed["before"])) == 4
    assert level_rows(completed["after"]) == level_rows(completed["before"])


async def test_admin_grants_backfill_restores_force_rls_on_both_tables(
    pg_container: PostgresEndpoint, completed: dict[str, Any]
) -> None:
    assert completed
    assert await _force_flags(pg_container.owner_url()) == dict.fromkeys(_RLS_TABLES, True)


async def test_admin_grants_backfill_is_idempotent(
    pg_container: PostgresEndpoint, rls_owner_url: str, completed: dict[str, Any]
) -> None:
    """Correrlo otra vez, como el mismo dueno sin bypass, deja la tabla fila por fila igual."""
    migration = _load_migration()

    def _second_run(sync_conn: Any) -> dict[str, int]:
        with migration._without_rls(sync_conn):  # noqa: SLF001
            counts: dict[str, int] = migration._insert_missing(sync_conn)  # noqa: SLF001
            migration._assert_no_missing(sync_conn)  # noqa: SLF001
        return counts

    engine = create_async_engine(rls_owner_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            counts = await conn.run_sync(_second_run)
    finally:
        await engine.dispose()

    assert sum(counts.values()) == 0, f"a second run inserted rows: {counts}"
    assert await _snapshot(pg_container.owner_url(), completed["org_ids"]) == completed["after"]
    assert await _force_flags(pg_container.owner_url()) == dict.fromkeys(_RLS_TABLES, True)


async def test_admin_grants_backfill_revert_removes_only_the_rows_it_inserted(
    pg_container: PostgresEndpoint, rls_owner_url: str, completed: dict[str, Any]
) -> None:
    """Bajar deja exactamente la `P` preexistente y las filas de Nivel; despues vuelve a head."""
    superuser_url = pg_container.owner_url()

    down = _run_alembic(_DOWN_REVISION, rls_owner_url, verb="downgrade")
    assert down.returncode == 0, f"downgrade as rls_owner failed:\n{down.stdout}\n{down.stderr}"
    try:
        assert await _snapshot(superuser_url, completed["org_ids"]) == completed["before"]
        admin_ids = {
            str(row[0])
            for row in await _snapshot(superuser_url, completed["org_ids"])
            if row[2] == "admin"
        }
        assert admin_ids == {org["preexisting_p"] for org in completed["orgs"]}
        assert await _force_flags(superuser_url) == dict.fromkeys(_RLS_TABLES, True)
    finally:
        up = _run_alembic("head", rls_owner_url, verb="upgrade")
        assert up.returncode == 0, f"re-upgrade failed:\n{up.stdout}\n{up.stderr}"


# --------------------------------------------------------------------------- #
# 1A.4 — las guardas: nunca "cero con exito"
# --------------------------------------------------------------------------- #


async def test_insert_missing_without_the_rls_guard_raises_instead_of_completing_zero(
    pg_container: PostgresEndpoint, rls_owner_url: str
) -> None:
    """Sin ``_without_rls`` el dueno sin bypass ve cero areas: MUST levantar, no insertar cero.

    Hay un area con faltantes sembrada, asi que "cero insertadas" seria la
    mentira exacta. Es la unica forma de matar al mutante que borra el
    ``row_security = off``.
    """
    migration = _load_migration()
    org = await _seed_org(pg_container.owner_url())
    try:
        engine = create_async_engine(rls_owner_url, poolclass=sa.pool.NullPool)
        try:
            with pytest.raises(Exception, match="row_security"):
                async with engine.begin() as conn:
                    await conn.run_sync(migration._insert_missing)  # noqa: SLF001
        finally:
            await engine.dispose()
        by_area = await _admin_rows_by_area(pg_container.owner_url(), [org["org"]])
        assert org["empty_area"] not in by_area, "rows were inserted without the guard"
    finally:
        await _delete_org(pg_container.owner_url(), org["org"])


async def test_assert_no_missing_raises_when_an_admin_grant_is_still_missing(
    pg_container: PostgresEndpoint, rls_owner_url: str
) -> None:
    migration = _load_migration()
    org = await _seed_org(pg_container.owner_url())
    try:

        def _verify_only(sync_conn: Any) -> None:
            with migration._without_rls(sync_conn):  # noqa: SLF001
                migration._assert_no_missing(sync_conn)  # noqa: SLF001

        engine = create_async_engine(rls_owner_url, poolclass=sa.pool.NullPool)
        try:
            with pytest.raises(Exception, match="missing"):
                async with engine.begin() as conn:
                    await conn.run_sync(_verify_only)
        finally:
            await engine.dispose()
    finally:
        await _delete_org(pg_container.owner_url(), org["org"])


async def _delete_org(superuser_url: str, org: str) -> None:
    """Borrar lo sembrado, para no dejar faltantes que rompan al resto del modulo."""
    await _exec(
        superuser_url,
        [
            ("DELETE FROM level_area_access WHERE org_id = :o", {"o": org}),
            ("DELETE FROM area_levels WHERE org_id = :o", {"o": org}),
            ("DELETE FROM areas WHERE org_id = :o", {"o": org}),
            ("DELETE FROM orgs WHERE id = :o", {"o": org}),
        ],
    )
