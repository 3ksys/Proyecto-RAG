"""Integration: the read-only access report against real Postgres (spec ``access-report``).

Real migrations, real RLS. The loader runs as ``mobeats_app`` (NOBYPASSRLS) with
ONLY ``app.current_org_id`` set — the same path the CLI takes in the api pod —
so a policy that needed another GUC would show up here as missing rows.

THE ORACLE IS LITERAL
---------------------
The expected matrix, users, counts and flags are written by hand from the scene
below; none of them is computed with production code.

THE SCENE
---------
Two areas, Comercial (N1 "Junior", N2) and Operaciones (N1), each with its three
folders, plus one collection with neither area nor sensitivity. Sources::

    Comercial / P     2 completed, 1 queued, 1 completed-but-deleted
    Comercial / R     1 completed
    Comercial / C     1 completed
    Operaciones / P   1 completed
    Operaciones / R   (none)
    Operaciones / C   1 completed
    Bandeja           1 completed   (unclassified: nobody reaches it)

Grants::

    Comercial N1      Comercial P, Operaciones P          -> 2 + 1     = 3 docs
    Comercial N2      Comercial P R, Operaciones P        -> 2 + 1 + 1 = 4 docs
    Operaciones N1    Operaciones C   (C without P: jump) -> 1 doc
    ADMIN             all six folders                     -> 6 docs

THESE TESTS DO NOT RUN WITHOUT DOCKER::

    KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_access_report.py --no-cov
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import uuid
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from mobeats_kb.infrastructure.ops.access_report import cli
from mobeats_kb.infrastructure.ops.access_report.loader import read_only_connection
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

_SENS = {"P": "publico_interno", "R": "restringido", "C": "confidencial"}
#: ``users.email`` is unique across orgs, so each scene suffixes its own tag.
_EMAIL_LOCALS = ("admin.reconocible", "vendedora.reconocible", "persona.reconocible")

#: The tables the loader reads. Every one of them MUST be isolated by org only.
_REPORT_TABLES = ("areas", "collections", "sources", "area_levels", "level_area_access", "users")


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


@pytest.fixture
async def owner_sm(
    pg_container: PostgresEndpoint,
) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(pg_container.owner_url(), poolclass=sa.pool.NullPool)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture
async def app_sm(pg_container: PostgresEndpoint) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(
        pg_container.async_url(_APP_USER, _APP_PASSWORD), poolclass=sa.pool.NullPool
    )
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@dataclass(frozen=True)
class _Scene:
    org_id: str
    emails: tuple[str, ...]


async def _seed_scene(sm: async_sessionmaker[AsyncSession]) -> _Scene:
    org_id = str(uuid.uuid4())
    areas = {"Comercial": str(uuid.uuid4()), "Operaciones": str(uuid.uuid4())}
    levels = {
        ("Comercial", 1, "Junior"): str(uuid.uuid4()),
        ("Comercial", 2, None): str(uuid.uuid4()),
        ("Operaciones", 1, None): str(uuid.uuid4()),
    }
    folders = {(area, code): str(uuid.uuid4()) for area in areas for code in _SENS}
    unclassified = str(uuid.uuid4())
    tag = org_id[:8]
    emails = tuple(f"{local}.{tag}@tekiio-test.invalid" for local in _EMAIL_LOCALS)

    async with sm() as session, session.begin():
        conn = await session.connection()

        async def run(sql: str, **params: Any) -> None:
            await conn.execute(sa.text(sql), params)

        await run("SELECT set_config('app.current_org_id', :o, true)", o=org_id)
        await run("INSERT INTO orgs (id, name) VALUES (:id, :n)", id=org_id, n="Org reporte")
        for name, area_id in areas.items():
            await run(
                "INSERT INTO areas (id, org_id, name) VALUES (:id, :o, :n)",
                id=area_id,
                o=org_id,
                n=name,
            )
        for (area, number, alias), level_id in levels.items():
            await run(
                "INSERT INTO area_levels (id, org_id, area_id, level_number, alias) "
                "VALUES (:id, :o, :a, :n, :al)",
                id=level_id,
                o=org_id,
                a=areas[area],
                n=number,
                al=alias,
            )
        for (area, code), collection_id in folders.items():
            await run(
                "INSERT INTO collections (id, org_id, name, area_id, sensitivity) "
                "VALUES (:id, :o, :n, :a, :s)",
                id=collection_id,
                o=org_id,
                n=f"{area} / {code}",
                a=areas[area],
                s=_SENS[code],
            )
        await run(
            "INSERT INTO collections (id, org_id, name) VALUES (:id, :o, 'Bandeja')",
            id=unclassified,
            o=org_id,
        )

        sources: list[tuple[str, str, bool]] = [
            (folders[("Comercial", "P")], "completed", False),
            (folders[("Comercial", "P")], "completed", False),
            (folders[("Comercial", "P")], "queued", False),
            (folders[("Comercial", "P")], "completed", True),
            (folders[("Comercial", "R")], "completed", False),
            (folders[("Comercial", "C")], "completed", False),
            (folders[("Operaciones", "P")], "completed", False),
            (folders[("Operaciones", "C")], "completed", False),
            (unclassified, "completed", False),
        ]
        for index, (collection_id, status, deleted) in enumerate(sources):
            await run(
                "INSERT INTO sources (id, org_id, collection_id, name, source_type, status, "
                "deleted_at) VALUES (:id, :o, :c, :n, 'manual', :s, "
                "CASE WHEN :d THEN now() ELSE NULL END)",
                id=str(uuid.uuid4()),
                o=org_id,
                c=collection_id,
                n=f"Fuente {index}",
                s=status,
                d=deleted,
            )

        level_grants = {
            ("Comercial", 1, "Junior"): (("Comercial", "P"), ("Operaciones", "P")),
            ("Comercial", 2, None): (("Comercial", "P"), ("Comercial", "R"), ("Operaciones", "P")),
            ("Operaciones", 1, None): (("Operaciones", "C"),),
        }
        grants: list[tuple[str, str | None, str, str]] = [
            ("level", levels[level], area, code)
            for level, pairs in level_grants.items()
            for area, code in pairs
        ]
        grants += [("admin", None, area, code) for area in areas for code in _SENS]
        for kind, level_id, area, code in grants:
            await run(
                "INSERT INTO level_area_access "
                "(id, org_id, subject_kind, subject_level_id, area_id, sensitivity) "
                "VALUES (:id, :o, :k, :l, :a, :s)",
                id=str(uuid.uuid4()),
                o=org_id,
                k=kind,
                l=level_id,
                a=areas[area],
                s=_SENS[code],
            )

        users = [
            ("Admin Uno", emails[0], "active", True, None),
            ("Vendedora", emails[1], "pending", False, levels[("Comercial", 2, None)]),
            ("Sin Nivel", emails[2], "inactive", False, None),
        ]
        for name, email, status, is_admin, level_id in users:
            user_id = str(uuid.uuid4())
            await run(
                "INSERT INTO users (id, org_id, email, display_name, status, is_admin, "
                "level_id, idp_subject) VALUES (:id, :o, :e, :n, :s, :adm, :l, :sub)",
                id=user_id,
                o=org_id,
                e=email,
                n=name,
                s=status,
                adm=is_admin,
                l=level_id,
                sub=user_id if status == "active" else None,
            )
    return _Scene(org_id=org_id, emails=emails)


async def _run_report(
    sm: async_sessionmaker[AsyncSession], org_id: str, fmt: str
) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    rc = await cli.run(org_id=org_id, fmt=fmt, sessionmaker=sm, out=out, err=err)
    return rc, out.getvalue(), err.getvalue()


def _folders(access: dict[str, Any]) -> dict[str, str]:
    return {f["area"]: "".join(f["sensitivities"]) for f in access["folders"]}


async def test_report_against_real_postgres_matches_seeded_scene(
    owner_sm: async_sessionmaker[AsyncSession], app_sm: async_sessionmaker[AsyncSession]
) -> None:
    scene = await _seed_scene(owner_sm)

    rc, out, err = await _run_report(app_sm, scene.org_id, "json")

    assert (rc, err) == (0, "")
    report = json.loads(out)
    assert report["org_id"] == scene.org_id

    collections = {
        (c["area"], c["sensitivity"], c["name"]): (c["active_sources"], c["indexed_sources"])
        for c in report["collections"]
    }
    assert collections == {
        ("Comercial", "P", "Comercial / P"): (3, 2),
        ("Comercial", "R", "Comercial / R"): (1, 1),
        ("Comercial", "C", "Comercial / C"): (1, 1),
        ("Operaciones", "P", "Operaciones / P"): (1, 1),
        ("Operaciones", "R", "Operaciones / R"): (0, 0),
        ("Operaciones", "C", "Operaciones / C"): (1, 1),
        (None, None, "Bandeja"): (1, 1),
    }

    matrix = {
        m["subject"]: (m["alias"], _folders(m["access"]), m["access"]["indexed_docs"])
        for m in report["matrix"]
    }
    assert [m["subject"] for m in report["matrix"]] == [
        "Comercial N1",
        "Comercial N2",
        "Operaciones N1",
        "ADMIN",
    ]
    assert matrix == {
        "Comercial N1": ("Junior", {"Comercial": "P", "Operaciones": "P"}, 3),
        "Comercial N2": (None, {"Comercial": "PR", "Operaciones": "P"}, 4),
        "Operaciones N1": (None, {"Operaciones": "C"}, 1),
        "ADMIN": (None, {"Comercial": "PRC", "Operaciones": "PRC"}, 6),
    }

    users = [
        (u["display_name"], u["status"], u["subject"], u["access"]["indexed_docs"])
        for u in report["users"]
    ]
    assert users == [
        ("Admin Uno", "active", "ADMIN", 6),
        ("Sin Nivel", "inactive", "sin área/nivel", 0),
        ("Vendedora", "pending", "Comercial N2", 4),
    ]

    assert sorted(f["kind"] for f in report["flags"]) == [
        "fuentes_sin_indexar",
        "salto_de_sensibilidad",
        "sin_area_nivel",
        "sin_clasificar",
    ]


async def test_report_text_output_compacts_and_lists_observations(
    owner_sm: async_sessionmaker[AsyncSession], app_sm: async_sessionmaker[AsyncSession]
) -> None:
    scene = await _seed_scene(owner_sm)

    rc, out, _err = await _run_report(app_sm, scene.org_id, "text")

    assert rc == 0
    lines = out.splitlines()

    def line_of(prefix: str) -> str:
        (match,) = [ln for ln in lines if ln.strip().startswith(prefix)]
        return match

    junior = line_of("Comercial N1 (Junior)")
    assert "P en todas las áreas" in junior
    assert "P en todas las áreas +" not in junior  # nothing beyond P anywhere
    assert "P en todas las áreas + Comercial:PR" in line_of("Comercial N2")
    assert "Operaciones:C" in line_of("Operaciones N1")
    assert "P en todas las áreas + Comercial:PRC; Operaciones:PRC" in line_of("ADMIN ")
    assert "salto de sensibilidad" in out
    assert "«Bandeja» (sin área sin sensibilidad): sin clasificar: nadie la ve" in out
    assert "1 de 3 fuentes sin indexar" in out


async def test_report_output_never_contains_email(
    owner_sm: async_sessionmaker[AsyncSession], app_sm: async_sessionmaker[AsyncSession]
) -> None:
    scene = await _seed_scene(owner_sm)

    for fmt in cli.FORMATS:
        rc, out, err = await _run_report(app_sm, scene.org_id, fmt)
        assert rc == 0
        # Non-vacuity: the users ARE in the output, by display name.
        assert "Vendedora" in out
        for email in scene.emails:
            assert email not in out
            assert email not in err
        assert "@" not in out


async def test_loader_transaction_rejects_writes(
    owner_sm: async_sessionmaker[AsyncSession], app_sm: async_sessionmaker[AsyncSession]
) -> None:
    scene = await _seed_scene(owner_sm)
    intruder = str(uuid.uuid4())

    async with read_only_connection(app_sm, scene.org_id) as conn:
        # Non-vacuity: the GUC is armed, so RLS would ALLOW this insert.
        visible = (await conn.execute(sa.text("SELECT count(*) FROM areas"))).scalar_one()
        assert visible == 2
        with pytest.raises(DBAPIError, match="read-only transaction"):
            await conn.execute(
                sa.text("INSERT INTO areas (id, org_id, name) VALUES (:id, :o, 'Intrusa')"),
                {"id": intruder, "o": scene.org_id},
            )

    async with owner_sm() as session:
        count = (
            await session.execute(
                sa.text("SELECT count(*) FROM areas WHERE id = :id"), {"id": intruder}
            )
        ).scalar_one()
    assert count == 0


async def test_org_without_areas_exits_non_zero(
    app_sm: async_sessionmaker[AsyncSession],
) -> None:
    org_id = str(uuid.uuid4())

    rc, out, err = await _run_report(app_sm, org_id, "text")

    assert rc == 1
    assert out == ""
    assert "no tiene áreas" in err


async def test_report_tables_have_no_user_axis_policy(
    owner_sm: async_sessionmaker[AsyncSession],
) -> None:
    """The loader sets ONLY the org GUC. A policy on the user axis would hide rows."""
    async with owner_sm() as session:
        rows = (
            await session.execute(
                sa.text(
                    "SELECT tablename, coalesce(qual, '') || ' ' || coalesce(with_check, '') "
                    "AS expr FROM pg_policies WHERE tablename = ANY(:t)"
                ),
                {"t": list(_REPORT_TABLES)},
            )
        ).fetchall()

    # Non-vacuity: every table has at least one policy on the org GUC.
    org_bound = {r.tablename for r in rows if "app.current_org_id" in r.expr}
    assert org_bound == set(_REPORT_TABLES)
    assert [r.tablename for r in rows if "current_user_id" in r.expr] == []


def test_module_entrypoint_runs_with_app_database_url(pg_container: PostgresEndpoint) -> None:
    """The exact command of the runbook, with the DSN the api pod already has."""
    import asyncio

    async def seed() -> str:
        engine = create_async_engine(pg_container.owner_url(), poolclass=sa.pool.NullPool)
        try:
            return (await _seed_scene(async_sessionmaker(engine))).org_id
        finally:
            await engine.dispose()

    org_id = asyncio.run(seed())
    env = {**os.environ, "APP_DATABASE_URL": pg_container.async_url(_APP_USER, _APP_PASSWORD)}
    env["PYTHONIOENCODING"] = "utf-8"

    result = subprocess.run(  # noqa: S603 - fixed argv, test-controlled
        [sys.executable, "-m", "mobeats_kb.infrastructure.ops.access_report", "--org-id", org_id],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "== 2. Matriz configurada" in result.stdout
    assert "Comercial N2" in result.stdout
