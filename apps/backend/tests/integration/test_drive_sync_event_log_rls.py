"""Integration tests: the event log tables — privileges, policy and shape.

``drive-sync-event-log``, design **D3** (data model and the three indexes),
**D6** (retirement of the dead cursor columns) and **D10** (append-only by
privilege). Specs: ``rls-multitenancy``
(§``la-politica-de-la-bitacora-no-lleva-clausula-TO-y-ata-al-rol-de-barrido-al-GUC``)
and ``drive-sync-event-log``
(§``la-bitacora-es-append-only-por-privilegio-no-por-convencion``).

WHY THIS FILE IS SEPARATE FROM ``test_drive_sync_rls.py``
---------------------------------------------------------
That module asserts the four properties the RLS requirement enumerates ACROSS
every sync table, walking one tuple. The properties here are specific to the
log: asymmetric grants, a policy deliberately written WITHOUT a ``TO`` clause,
exactly three indexes, and a closed ``CHECK``. Folding them into the shared walk
would have meant a per-table ``if``, which is how a table quietly stops being
covered.

THE POLICY HAS NO ``TO`` CLAUSE ON PURPOSE, AND THAT IS COUNTERINTUITIVE
------------------------------------------------------------------------
``tenant_isolation_*`` carries no ``TO``, so it reaches EVERY role — including
``mobeats_drive_sync``. That is precisely what binds the sweep role's writes to
the org GUC: it may insert, but never outside the org it named. "Tidying it up"
with ``TO mobeats_app`` has two effects, both bad: the sweep role stops being
reached (a cross-tenant hole on a brand new table) and, because RLS with no
applicable policy denies everything, the engine ALSO stops writing the log —
invisible to any unit test with doubles.

``test_sweep_role_inserts_events_only_when_the_org_guc_is_set`` kills both of
those mutants at once, and a third one nothing else sees: a missing
``GRANT INSERT``.

THESE TESTS DO NOT RUN WITHOUT DOCKER, AND THAT IS THE POINT OF THE GATE
-----------------------------------------------------------------------
Read this file's result as::

    KB_REQUIRE_INTEGRATION=1 uv run pytest -v \\
        tests/integration/test_drive_sync_event_log_rls.py --no-cov

reporting ``N passed / 0 skipped``, or do not read it as a result at all.

Strict TDD: written BEFORE the migration existed (RED -> GREEN).
"""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from mobeats_kb.application.services.drive_sync_events import EVENT_CODES
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential
_SWEEP_USER = "mobeats_drive_sync"
_SWEEP_PASSWORD = "drive_sync_dev"  # noqa: S105 - throwaway test container credential

_BACKEND_DIR = Path(__file__).resolve().parents[2]  # apps/backend/

# The revision under test and the one right before it. Explicit, never a
# relative `-1`: a relative step silently follows whatever lands on top next.
_REVISION = "d3e4f5a6b7c8"
_DOWN_REVISION = "c2d3e4f5a6b7"

_LOG_TABLES = ("drive_sync_file_events", "drive_sync_runs")

#: The two columns D6 retires. Named here because the downgrade contract is what
#: makes the drop reversible, and a drop with no reversal is not a rollback plan.
_DEAD_CURSOR_COLUMNS = ("consecutive_failures", "last_dispatched_at")

ORG_A = str(uuid.uuid4())
ORG_B = str(uuid.uuid4())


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
def sweep_engine_url(pg_container: PostgresEndpoint, seeded: dict[str, str]) -> str:
    """URL for ``mobeats_drive_sync``, which ships ``NOLOGIN`` on purpose.

    Granting LOGIN against a throwaway container makes the asymmetry with
    production EXPLICIT instead of accidental — same move
    ``test_drive_sync_rls.py`` already makes for the cursor read.
    """
    assert seeded  # the LOGIN grant happens in the seed, before anybody connects
    return pg_container.async_url(_SWEEP_USER, _SWEEP_PASSWORD)


@pytest.fixture
async def app_conn(app_engine_url: str) -> AsyncIterator[AsyncConnection]:
    """Connection as ``mobeats_app`` (no BYPASSRLS), NullPool."""
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


@pytest.fixture
async def owner_conn(owner_engine_url: str) -> AsyncIterator[AsyncConnection]:
    """Connection as the OWNER, used only to read the privilege catalogue.

    ``information_schema.role_table_grants`` and friends only show rows the
    CURRENT user participates in, so asking ``mobeats_app`` "who holds UPDATE?"
    can only ever answer about ``mobeats_app`` — it would report an empty set
    while another role held the grant. The ACL is read from ``pg_class`` as the
    owner, which sees all of it.
    """
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


@pytest.fixture
async def sweep_conn(sweep_engine_url: str) -> AsyncIterator[AsyncConnection]:
    """Connection as ``mobeats_drive_sync`` (no BYPASSRLS), NullPool."""
    engine = create_async_engine(sweep_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


async def _set_org(conn: AsyncConnection, org_id: str) -> None:
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id})


def _run_alembic(target: str, database_url: str, *, verb: str) -> subprocess.CompletedProcess[str]:
    """Run ``alembic <verb> <target>`` the way production does."""
    return subprocess.run(  # noqa: S603, ASYNC221
        [sys.executable, "-m", "alembic", verb, target],
        cwd=str(_BACKEND_DIR),
        env={**os.environ, "DATABASE_URL": database_url},
        capture_output=True,
        text=True,
        timeout=180,
    )


@pytest.fixture(scope="module")
async def seeded(owner_engine_url: str) -> dict[str, str]:
    """Two orgs, one collection each, and one event + one run row per org.

    Exactly ONE log row per org, so a leak is a count of 2 — a number no
    off-by-one produces by accident.
    """
    created: dict[str, str] = {}
    engine = create_async_engine(owner_engine_url)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text(f"ALTER ROLE {_SWEEP_USER} LOGIN PASSWORD '{_SWEEP_PASSWORD}'")  # noqa: S608
        )
    for org_id, label in ((ORG_A, "a"), (ORG_B, "b")):
        collection_id = str(uuid.uuid4())
        run_id = str(uuid.uuid4())
        created[f"collection_{label}"] = collection_id
        created[f"run_{label}"] = run_id
        async with engine.begin() as conn:
            await _set_org(conn, org_id)
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT DO NOTHING"),
                {"id": org_id, "n": f"Org {label.upper()}"},
            )
            await conn.execute(
                sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n)"),
                {"id": collection_id, "org": org_id, "n": f"Folder {label.upper()}"},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO drive_sync_runs "
                    "(id, org_id, run_id, kind, drive_id, collection_id, started_at) "
                    "VALUES (:id, :org, :run, 'corpus', :drive, :coll, now())"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "run": run_id,
                    "drive": f"0AF{label}",
                    "coll": collection_id,
                },
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO drive_sync_file_events "
                    "(id, org_id, run_id, collection_id, file_id, code, severity, message) "
                    "VALUES (:id, :org, :run, :coll, :file, 'dispatched', 'info', :msg)"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "org": org_id,
                    "run": run_id,
                    "coll": collection_id,
                    "file": f"file-{label}",
                    "msg": f"despachado {label}",
                },
            )
    await engine.dispose()
    return created


# ---------------------------------------------------------------------------
# 2.4 / D10 — append-only BY PRIVILEGE
# ---------------------------------------------------------------------------


_ACL_QUERY = sa.text(
    """
    SELECT COALESCE(grantee_role.rolname, 'PUBLIC') AS grantee,
           c.relname                                AS table_name,
           acl.privilege_type
      FROM pg_class c
      CROSS JOIN LATERAL aclexplode(c.relacl) AS acl
      LEFT JOIN pg_roles grantee_role ON grantee_role.oid = acl.grantee
     WHERE c.relname = ANY(:names)
       AND COALESCE(grantee_role.rolname, 'PUBLIC') <> :owner
    """
)

#: The asymmetry D10 declares, written as data so the test reads as a contract
#: and not as a walk of whatever the migration happened to grant.
_EXPECTED_GRANTS = {
    (_APP_USER, "drive_sync_file_events", "SELECT"),
    (_APP_USER, "drive_sync_runs", "SELECT"),
    (_SWEEP_USER, "drive_sync_file_events", "SELECT"),
    (_SWEEP_USER, "drive_sync_file_events", "INSERT"),
    (_SWEEP_USER, "drive_sync_runs", "SELECT"),
    (_SWEEP_USER, "drive_sync_runs", "INSERT"),
}


async def test_event_log_tables_grant_no_update_or_delete_to_any_role(
    owner_conn: AsyncConnection, app_conn: AsyncConnection, seeded: dict[str, str]
) -> None:
    """Nobody but the owner holds ANY privilege on the log beyond the six.

    Asserted twice, because each half alone is weak. The CATALOGUE half proves
    no grant exists at all — a behavioural test on two roles would stay green if
    a third role were granted tomorrow, and it also catches a ``PUBLIC`` grant,
    which no named-role test can see. The BEHAVIOURAL half proves the absence is
    effective rather than merely recorded.

    Comparing the WHOLE acl against an exact set, instead of filtering for
    ``UPDATE``/``DELETE``, is what makes it survive a privilege nobody thought
    of: ``TRUNCATE`` and ``REFERENCES`` would also break append-only and are not
    in the requirement's wording.

    The owner is excluded explicitly: in this container it is ``postgres``, a
    SUPERUSER, and a superuser bypasses every privilege check regardless. Saying
    so in the query is honest; silently letting it pass would not be.
    """
    assert seeded
    granted = {
        (row[0], row[1], row[2])
        for row in (
            await owner_conn.execute(_ACL_QUERY, {"names": list(_LOG_TABLES), "owner": _OWNER_USER})
        ).fetchall()
    }
    assert granted == _EXPECTED_GRANTS, (
        f"the log grants are not the asymmetric ones D10 declares — "
        f"extra {sorted(granted - _EXPECTED_GRANTS)}, "
        f"missing {sorted(_EXPECTED_GRANTS - granted)}"
    )

    for statement in (
        "UPDATE drive_sync_file_events SET severity = 'error'",
        "DELETE FROM drive_sync_file_events",
        "UPDATE drive_sync_runs SET outcome = 'ok'",
        "DELETE FROM drive_sync_runs",
    ):
        with pytest.raises(sa.exc.ProgrammingError):
            async with app_conn.begin():
                await _set_org(app_conn, ORG_A)
                await app_conn.execute(sa.text(statement))


async def test_the_sweep_role_cannot_edit_or_delete_the_log_either(
    sweep_conn: AsyncConnection, seeded: dict[str, str]
) -> None:
    """The other half of "the four operations fail": the role that CAN insert.

    Separate test because the interesting failure is different: for the app role
    a missing ``UPDATE`` grant is unsurprising, for the writer it is the whole
    point — the engine can add to the log and can never rewrite it.
    """
    assert seeded
    for statement in (
        "UPDATE drive_sync_file_events SET severity = 'error'",
        "DELETE FROM drive_sync_file_events",
        "UPDATE drive_sync_runs SET outcome = 'ok'",
        "DELETE FROM drive_sync_runs",
    ):
        with pytest.raises(sa.exc.ProgrammingError):
            async with sweep_conn.begin():
                await _set_org(sweep_conn, ORG_A)
                await sweep_conn.execute(sa.text(statement))


async def test_app_role_cannot_insert_into_the_event_log(
    app_conn: AsyncConnection, seeded: dict[str, str]
) -> None:
    """D10: the log is the voice of the ENGINE; the API never writes it.

    The GUC is set on purpose, so the refusal cannot be confused with the
    tenant policy failing closed — this is a privilege refusal.
    """
    with pytest.raises(sa.exc.ProgrammingError):
        async with app_conn.begin():
            await _set_org(app_conn, ORG_A)
            await app_conn.execute(
                sa.text(
                    "INSERT INTO drive_sync_file_events "
                    "(id, org_id, run_id, code, severity) "
                    "VALUES (:id, :org, :run, 'dispatched', 'info')"
                ),
                {"id": str(uuid.uuid4()), "org": ORG_A, "run": seeded["run_a"]},
            )


# ---------------------------------------------------------------------------
# 2.5 — the unit that kills two mutants
# ---------------------------------------------------------------------------


async def test_sweep_role_inserts_events_only_when_the_org_guc_is_set(
    sweep_conn: AsyncConnection, seeded: dict[str, str]
) -> None:
    """The sweep role writes bound to the GUC, and writes NOTHING without it.

    This is the single most load-bearing assertion of the migration, because it
    is the only artefact that dies for BOTH of these:

    - somebody "fixes" ``tenant_isolation_drive_sync_file_events`` by adding
      ``TO mobeats_app``. The sweep role then has no applicable policy, RLS
      denies everything, and the WITH-GUC half below stops persisting;
    - somebody forgets ``GRANT INSERT`` on the new table. The WITH-GUC half
      raises ``ProgrammingError`` instead of persisting.

    The WITHOUT-GUC half is what proves the binding is the GUC and not the role:
    ``NULLIF`` turns the empty string into NULL, ``org_id = NULL`` is never
    true, and ``WITH CHECK`` refuses the row.
    """
    event_id = str(uuid.uuid4())
    async with sweep_conn.begin():
        await _set_org(sweep_conn, ORG_A)
        await sweep_conn.execute(
            sa.text(
                "INSERT INTO drive_sync_file_events "
                "(id, org_id, run_id, collection_id, file_id, code, severity) "
                "VALUES (:id, :org, :run, :coll, 'con-guc', 'discovered_feed', 'info')"
            ),
            {
                "id": event_id,
                "org": ORG_A,
                "run": seeded["run_a"],
                "coll": seeded["collection_a"],
            },
        )

    async with sweep_conn.begin():
        await _set_org(sweep_conn, ORG_A)
        persisted = (
            await sweep_conn.execute(
                sa.text("SELECT count(*) FROM drive_sync_file_events WHERE id = :id"),
                {"id": event_id},
            )
        ).scalar_one()
    assert persisted == 1, "the sweep role must be able to write the log under its org GUC"

    with pytest.raises(sa.exc.DBAPIError):
        async with sweep_conn.begin():
            await sweep_conn.execute(
                sa.text(
                    "INSERT INTO drive_sync_file_events "
                    "(id, org_id, run_id, file_id, code, severity) "
                    "VALUES (:id, :org, :run, 'sin-guc', 'discovered_feed', 'info')"
                ),
                {"id": str(uuid.uuid4()), "org": ORG_A, "run": seeded["run_a"]},
            )

    async with sweep_conn.begin():
        await _set_org(sweep_conn, ORG_A)
        leaked = (
            await sweep_conn.execute(
                sa.text("SELECT count(*) FROM drive_sync_file_events WHERE file_id = 'sin-guc'")
            )
        ).scalar_one()
    assert leaked == 0, "a write with no org GUC must not persist"


async def test_the_empty_guc_left_by_a_pooled_connection_still_fails_closed(
    app_conn: AsyncConnection, seeded: dict[str, str]
) -> None:
    """The ``NULLIF`` of the predicate, exercised instead of merely commented.

    Every migration in this repo carries a comment saying the ``NULLIF`` is not
    decoration: on a pooled connection the GUC comes back as the EMPTY STRING
    after the COMMIT resets it, and ``''::uuid`` is a cast that raises — a 500,
    which is failing OPEN towards an error, not failing closed.

    NOTHING WAS EXERCISING IT. The existing fail-closed test opens a brand new
    connection that never set the GUC, and there ``current_setting(..., true)``
    returns NULL, not ``''`` — so removing the ``NULLIF`` leaves that test green
    (measured: mutant D survived the whole module). The empty string only
    appears on a connection where the GUC WAS set inside a transaction and the
    COMMIT rolled it back, which is exactly what a pool does and what this test
    reproduces.

    Asserting the count, not the exception: the requirement is 0 rows, and "it
    raised" is the failure mode being excluded.
    """
    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        visible = (
            await app_conn.execute(sa.text("SELECT count(*) FROM drive_sync_file_events"))
        ).scalar_one()
    # `>= 1` y no `== 1`: otros tests del modulo escriben eventos de ORG_A, y
    # fijar el numero exacto ataria este test al ORDEN de ejecucion. Lo que hace
    # falta es que con GUC se vea algo y sin GUC no se vea nada.
    assert visible >= 1, "the org GUC must let its own org through, or the rest proves nothing"

    leftover = (
        await app_conn.execute(sa.text("SELECT current_setting('app.current_org_id', true)"))
    ).scalar_one()
    assert leftover == "", f"expected the empty string the COMMIT leaves behind, got {leftover!r}"

    for table in _LOG_TABLES:
        count = (
            await app_conn.execute(sa.text(f"SELECT count(*) FROM {table}"))  # noqa: S608
        ).scalar_one()
        assert count == 0, f"{table} leaked {count} rows with the emptied GUC"


# ---------------------------------------------------------------------------
# 2.6 — WITH CHECK, on both tables
# ---------------------------------------------------------------------------


async def test_sweep_role_cannot_write_events_cross_tenant(
    sweep_conn: AsyncConnection, seeded: dict[str, str]
) -> None:
    """Naming org A in the GUC and org B in the row is refused.

    Kills the mutant that drops ``WITH CHECK`` from the policy: ``USING`` alone
    filters what you READ and lets you write a row you will never see again —
    which is the cross-tenant write this spec forbids.
    """
    with pytest.raises(sa.exc.DBAPIError):
        async with sweep_conn.begin():
            await _set_org(sweep_conn, ORG_A)
            await sweep_conn.execute(
                sa.text(
                    "INSERT INTO drive_sync_file_events "
                    "(id, org_id, run_id, file_id, code, severity) "
                    "VALUES (:id, :org, :run, 'cross-tenant', 'discovered_feed', 'info')"
                ),
                {"id": str(uuid.uuid4()), "org": ORG_B, "run": seeded["run_b"]},
            )


async def test_event_log_insert_with_a_foreign_org_is_rejected(
    sweep_conn: AsyncConnection, seeded: dict[str, str]
) -> None:
    """The same property on the OTHER log table: ``drive_sync_runs``.

    Two tables means two policies, and a policy written once and copied is
    exactly where a ``WITH CHECK`` goes missing on the second paste.
    """
    with pytest.raises(sa.exc.DBAPIError):
        async with sweep_conn.begin():
            await _set_org(sweep_conn, ORG_A)
            await sweep_conn.execute(
                sa.text(
                    "INSERT INTO drive_sync_runs (id, org_id, run_id, kind, started_at) "
                    "VALUES (:id, :org, :run, 'corpus', now())"
                ),
                {"id": str(uuid.uuid4()), "org": ORG_B, "run": str(uuid.uuid4())},
            )


# ---------------------------------------------------------------------------
# 2.8 — the FK column that is NULL by design
# ---------------------------------------------------------------------------


async def test_unattributed_event_persists_without_a_collection(
    sweep_conn: AsyncConnection, app_conn: AsyncConnection, seeded: dict[str, str]
) -> None:
    """``unattributed`` has no collection, and that MUST NOT break anything.

    With ``MATCH SIMPLE`` (the default) a composite FK with one NULL column is
    not validated at all, which is exactly what this case needs: a file living
    outside every linked folder has no collection to be attributed to, and today
    it leaves no trace whatsoever.

    Written by the sweep role and read back by the APP role, because "persists"
    is only half the requirement — the listing of that org has to see it.
    """
    event_id = str(uuid.uuid4())
    async with sweep_conn.begin():
        await _set_org(sweep_conn, ORG_A)
        await sweep_conn.execute(
            sa.text(
                "INSERT INTO drive_sync_file_events "
                "(id, org_id, run_id, collection_id, file_id, code, severity, payload) "
                "VALUES (:id, :org, :run, NULL, 'huerfano', 'unattributed', 'warning', "
                "CAST(:payload AS jsonb))"
            ),
            {
                "id": event_id,
                "org": ORG_A,
                "run": seeded["run_a"],
                "payload": '{"file_name": "suelto.docx"}',
            },
        )

    async with app_conn.begin():
        await _set_org(app_conn, ORG_A)
        row = (
            await app_conn.execute(
                sa.text(
                    "SELECT collection_id, code, severity FROM drive_sync_file_events "
                    "WHERE id = :id"
                ),
                {"id": event_id},
            )
        ).one()
    assert row[0] is None
    assert (row[1], row[2]) == ("unattributed", "warning")


# ---------------------------------------------------------------------------
# 2.9 — the closed vocabulary, foot 2 of 4
# ---------------------------------------------------------------------------


async def test_file_event_check_constraint_rejects_an_unknown_code(
    sweep_conn: AsyncConnection, seeded: dict[str, str]
) -> None:
    """A code outside the closed set cannot reach the table.

    This is the second of the vocabulary's four independent feet (D2): the
    import-time guard can be bypassed by a call site that builds the string, the
    wire-contract test only compares Python against TypeScript, and the database
    is the one that sees the actual row.
    """
    with pytest.raises(sa.exc.IntegrityError):
        async with sweep_conn.begin():
            await _set_org(sweep_conn, ORG_A)
            await sweep_conn.execute(
                sa.text(
                    "INSERT INTO drive_sync_file_events "
                    "(id, org_id, run_id, file_id, code, severity) "
                    "VALUES (:id, :org, :run, 'x', 'not_a_real_code', 'info')"
                ),
                {"id": str(uuid.uuid4()), "org": ORG_A, "run": seeded["run_a"]},
            )


async def test_the_event_log_check_lists_exactly_the_python_vocabulary(
    app_conn: AsyncConnection,
) -> None:
    """The migration's ``CHECK`` and ``EVENT_CODES`` name the same 26 codes.

    Since ``f5a6b7c8d9e0`` the live ``CHECK`` is the one that revision re-added
    with ``change_isolated``; the 25-code copy of ``d3e4f5a6b7c8`` stays frozen.

    The list is written out VERBATIM in the migration instead of imported from
    the vocabulary module, and that is deliberate: a migration importing live
    application code would retroactively change what an already-applied revision
    means, so a fresh database and a migrated one would disagree about the same
    revision. Freezing the literal keeps "adding a code demands a migration"
    true (D2), and THIS test is what keeps the frozen copy honest.
    """
    definition = (
        await app_conn.execute(
            sa.text(
                "SELECT pg_get_constraintdef(c.oid) FROM pg_constraint c "
                "JOIN pg_class t ON t.oid = c.conrelid "
                "WHERE t.relname = 'drive_sync_file_events' AND c.contype = 'c' "
                "AND pg_get_constraintdef(c.oid) LIKE '%code%'"
            )
        )
    ).scalar_one()

    # Everything between an odd and an even quote is a literal of the IN list.
    quoted = set(definition.split("'")[1::2])
    assert quoted, f"the parser read no literal out of {definition!r} — it would pass vacuously"
    assert quoted == set(EVENT_CODES), (
        f"the CHECK and EVENT_CODES disagree: "
        f"only in the CHECK {sorted(quoted - set(EVENT_CODES))}, "
        f"only in Python {sorted(set(EVENT_CODES) - quoted)}"
    )


# ---------------------------------------------------------------------------
# 2.3 — exactly three indexes, and they are the three questions of D3
# ---------------------------------------------------------------------------


async def test_the_event_log_carries_exactly_the_declared_indexes(
    app_conn: AsyncConnection,
) -> None:
    """D3: these indexes and not one more, on a table with unlimited retention.

    With no purge the cost that hurts is ``bytes x rows``, and every extra index
    is paid on every single write forever. The template's ``UNIQUE (id, org_id)``
    is deliberately absent (declared deviation, D3): it exists to enable
    composite FKs from CHILD tables and nothing references the log.

    Primary keys are excluded from the count because they are the identity of
    the row, not a lookup path somebody chose.

    THE FOURTH INDEX IS PARTIAL, AND ESO ES LO QUE LO HACE COMPATIBLE CON D3.
    D3 decia "tres y ninguno mas" dando por supuesto que toda fila tiene
    coleccion; tres de los 25 codigos no la tienen. Este solo indexa el
    subconjunto ``collection_id IS NULL``, asi que el costo de escritura que D3
    acota no lo paga ninguna fila de los otros 22 codigos. La asercion es por
    IGUALDAD y no por inclusion a proposito: un indice agregado sin pensar tiene
    que romper este test, que es justo lo que acaba de pasar.
    """
    rows = (
        await app_conn.execute(
            sa.text(
                "SELECT tablename, indexname, indexdef FROM pg_indexes "
                "WHERE schemaname = 'public' AND tablename = ANY(:names)"
            ),
            {"names": list(_LOG_TABLES)},
        )
    ).fetchall()

    chosen = {row[1]: row[2] for row in rows if not row[1].endswith("_pkey")}
    assert set(chosen) == {
        "ix_drive_sync_file_events_listing",
        "ix_drive_sync_file_events_file",
        "ix_drive_sync_file_events_run",
        "ix_drive_sync_file_events_unattributed",
        "ix_drive_sync_runs_corpus_health",
    }, f"the log does not carry exactly the indexes of D3: {sorted(chosen)}"

    listing = chosen["ix_drive_sync_file_events_listing"]
    assert "(org_id, collection_id, occurred_at DESC, seq DESC)" in listing, listing
    # `f5a6b7c8d9e0` gives the per-file history the same `seq` tie-break as the
    # listing: a batch shares `occurred_at` to the microsecond.
    file_index = chosen["ix_drive_sync_file_events_file"]
    assert "(org_id, file_id, occurred_at DESC, seq DESC)" in file_index, file_index
    assert "(run_id)" in chosen["ix_drive_sync_file_events_run"]

    # PARCIAL, y el `WHERE` es la mitad que importa: sin el, el indice cubriria
    # toda la tabla y seria el cuarto costo de escritura que D3 rechaza.
    unattributed = chosen["ix_drive_sync_file_events_unattributed"]
    assert "(org_id, occurred_at DESC, seq DESC)" in unattributed, unattributed
    assert "WHERE (collection_id IS NULL)" in unattributed, unattributed

    # The runs index of `f5a6b7c8d9e0` is PARTIAL too: only corpus runs feed
    # `run_health`, so the `initial` rows never pay for it. The literal
    # `kind = 'corpus'` in the query is what lets the planner match it.
    runs = chosen["ix_drive_sync_runs_corpus_health"]
    assert "ON public.drive_sync_runs" in runs, runs
    assert "(org_id, drive_id, started_at DESC)" in runs, runs
    assert "WHERE (kind = 'corpus'::text)" in runs, runs


# ---------------------------------------------------------------------------
# 2.10 — D6: the two dead columns leave, and the downgrade brings them back
# ---------------------------------------------------------------------------


async def test_drive_sync_cursor_no_longer_carries_the_dead_health_columns(
    app_conn: AsyncConnection,
) -> None:
    """D6: ``consecutive_failures`` and ``last_dispatched_at`` are gone.

    They were declared, read and reset to zero, and never incremented or written
    — a health signal that could only ever report "fine". The log answers both
    questions better and with history: consecutive failures is a ``count(*)``
    over ``drive_sync_runs`` since the last ``ok``, and the last dispatch is a
    ``max(occurred_at)`` over ``code = 'dispatched'``.
    """
    present = (
        await app_conn.execute(
            sa.text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = 'drive_sync_cursor' AND column_name = ANY(:cols)"
            ),
            {"cols": list(_DEAD_CURSOR_COLUMNS)},
        )
    ).fetchall()
    assert present == [], f"the dead health columns are still there: {present}"

    # Non-vacuity: the columns the cursor DOES keep are still readable, so the
    # emptiness above is the drop and not a typo in the table name.
    alive = {
        row[0]
        for row in (
            await app_conn.execute(
                sa.text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'drive_sync_cursor'"
                )
            )
        ).fetchall()
    }
    assert {"page_token", "last_drained_at", "drive_id", "org_id"} <= alive


async def test_event_log_migration_downgrade_restores_the_cursor_columns(
    owner_engine_url: str, seeded: dict[str, str]
) -> None:
    """The rollback contract of this revision, exercised against a real server.

    A drop with no working reversal is not a rollback plan, it is a one-way
    door. The downgrade must put the two cursor columns back AND remove the two
    log tables; the re-upgrade at the end leaves the schema whole for whatever
    runs after this module.

    Runs last in the file on purpose.
    """
    assert seeded
    # Later revisions (e4f5a6b7c8d9, the admin-grants backfill, and f5a6b7c8d9e0,
    # change_isolated) now sit on top of this one, so `head` is no longer this
    # module's revision. Step down to it
    # FIRST and only then pin it: the guard below keeps meaning "this module is
    # testing d3e4f5a6b7c8", instead of breaking every time the chain grows.
    to_revision = _run_alembic(_REVISION, owner_engine_url, verb="downgrade")
    assert to_revision.returncode == 0, (
        f"downgrade to {_REVISION} failed:\n{to_revision.stdout}\n{to_revision.stderr}"
    )
    engine = create_async_engine(owner_engine_url)
    async with engine.begin() as conn:
        before = (
            await conn.execute(sa.text("SELECT version_num FROM alembic_version"))
        ).scalar_one()
    await engine.dispose()
    assert before == _REVISION, f"this module is not testing {_REVISION} but {before}"

    down = _run_alembic(_DOWN_REVISION, owner_engine_url, verb="downgrade")
    assert down.returncode == 0, f"downgrade failed:\n{down.stdout}\n{down.stderr}"

    engine = create_async_engine(owner_engine_url)
    async with engine.begin() as conn:
        restored = (
            await conn.execute(
                sa.text(
                    "SELECT count(*) FROM information_schema.columns "
                    "WHERE table_name = 'drive_sync_cursor' AND column_name = ANY(:cols)"
                ),
                {"cols": list(_DEAD_CURSOR_COLUMNS)},
            )
        ).scalar_one()
        surviving = (
            await conn.execute(
                sa.text(
                    "SELECT count(*) FROM pg_tables WHERE schemaname = 'public' "
                    "AND tablename = ANY(:names)"
                ),
                {"names": list(_LOG_TABLES)},
            )
        ).scalar_one()
        # The corpus is what must NOT disappear with the log.
        await _set_org(conn, ORG_A)
        kept = (
            await conn.execute(
                sa.text("SELECT count(*) FROM collections WHERE id = :id"),
                {"id": seeded["collection_a"]},
            )
        ).scalar_one()
    await engine.dispose()

    assert restored == len(_DEAD_CURSOR_COLUMNS), "the downgrade did not recreate the columns"
    assert surviving == 0, "the downgrade left a log table behind"
    assert kept == 1, "the downgrade destroyed ingested content"

    up = _run_alembic("head", owner_engine_url, verb="upgrade")
    assert up.returncode == 0, f"re-upgrade failed:\n{up.stdout}\n{up.stderr}"

    engine = create_async_engine(owner_engine_url)
    async with engine.begin() as conn:
        revision = (
            await conn.execute(sa.text("SELECT version_num FROM alembic_version"))
        ).scalar_one()
        back = (
            await conn.execute(
                sa.text(
                    "SELECT count(*) FROM pg_tables WHERE schemaname = 'public' "
                    "AND tablename = ANY(:names)"
                ),
                {"names": list(_LOG_TABLES)},
            )
        ).scalar_one()
    await engine.dispose()
    assert back == len(_LOG_TABLES)
    assert revision != _DOWN_REVISION, "the re-upgrade did not move off the previous revision"
