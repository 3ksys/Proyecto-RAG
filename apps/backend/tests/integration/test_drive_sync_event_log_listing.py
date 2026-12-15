"""Integration tests: the keyset listing of the sync log, against real Postgres.

``drive-sync-event-log``, cluster 3 (units **3.5**, **3.6** and **3.7**). Design
**D4** (keyset, never ``OFFSET``) and **D11** (``last_seen_at`` MUST NOT be the
chronological axis). Specs: ``api-endpoints``
§``get-bitacora-de-sincronizacion-por-coleccion-paginada-por-keyset`` and
``drive-sync-event-log`` §``el-eje-cronologico-es-el-timestamp-propio-del-evento``.

WHY THESE THREE CANNOT BE UNIT TESTS
-------------------------------------
Each one asserts something only a real server produces:

- **3.5** needs three rows that share ``occurred_at`` TO THE MICROSECOND. That
  is not a fixture value anybody can write: it is ``now()``, the instant of the
  transaction, and it is precisely why ``seq`` exists. A double would hand out
  three distinct timestamps and the page boundary this test exists to break
  would never occur.
- **3.6** needs ``touch_file_state`` to move a column in ANOTHER table and prove
  the listing does not notice. With a double there is no second table to move.
- **3.7** needs the real index and the real ``WHERE`` to answer the filter.

READ THE RESULT OF THIS FILE AS
--------------------------------
::

    KB_REQUIRE_INTEGRATION=1 uv run pytest -v \\
        tests/integration/test_drive_sync_event_log_listing.py --no-cov

reporting ``N passed / 0 skipped``, or do not read it as a result at all. A
skipped integration test is indistinguishable from one that passes.

EVERY TEST OWNS ITS COLLECTION
-------------------------------
The listing is scoped by collection, so a test that shared one with its
neighbours would assert row counts against whatever the rest of the module
happened to write — the kind of coupling that turns a real failure into "it only
fails when run with the others".

Strict TDD: written BEFORE ``list_events`` existed (RED -> GREEN).
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterator
from typing import TYPE_CHECKING, Any

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import create_async_engine

from mobeats_kb.application.services.drive_sync_events import MESSAGE_MAX_LENGTH
from mobeats_kb.infrastructure.persistence.postgres.drive_sync_event_log_repository import (
    PostgresDriveSyncEventLogRepository,
    _compose_listing,
)
from mobeats_kb.infrastructure.persistence.postgres.drive_sync_repository import (
    PostgresDriveSyncRepository,
)
from mobeats_kb.ports.drive_sync_event_log_port import (
    DriveSyncEvent,
    DriveSyncEventRecord,
    DriveSyncRun,
    decode_cursor,
)
from mobeats_kb.ports.drive_sync_repository_port import DriveFileState
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from sqlalchemy.ext.asyncio import AsyncEngine

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential
_SWEEP_USER = "mobeats_drive_sync"
_SWEEP_PASSWORD = "drive_sync_dev"  # noqa: S105 - throwaway test container credential

ORG = str(uuid.uuid4())
DRIVE_ID = "0AFbitacora"

#: El separador de lineas del plan de `EXPLAIN`, escrito una vez: un literal
#: con barra invertida dentro de un f-string es la clase de cosa que un
#: heredoc colapsa sin avisar.
LINE_JOIN = "\n"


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
async def seeded_org(pg_container: PostgresEndpoint) -> str:
    """One org, and a LOGIN for the sweep role that ships ``NOLOGIN``.

    Granting LOGIN against a throwaway container makes the asymmetry with
    production explicit rather than accidental — the same move
    ``test_drive_sync_event_log_rls.py`` already makes.
    """
    engine = create_async_engine(pg_container.owner_url())
    async with engine.begin() as conn:
        await conn.execute(
            sa.text(f"ALTER ROLE {_SWEEP_USER} LOGIN PASSWORD '{_SWEEP_PASSWORD}'")  # noqa: S608
        )
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT DO NOTHING"),
            {"id": ORG, "n": "Org bitacora"},
        )
    await engine.dispose()
    return ORG


@pytest.fixture
async def app_engine(pg_container: PostgresEndpoint, seeded_org: str) -> AsyncIterator[AsyncEngine]:
    """The READING role: ``mobeats_app`` holds ``SELECT`` and nothing else."""
    assert seeded_org
    engine = create_async_engine(
        pg_container.async_url(_APP_USER, _APP_PASSWORD), poolclass=sa.pool.NullPool
    )
    yield engine
    await engine.dispose()


@pytest.fixture
async def sweep_engine(
    pg_container: PostgresEndpoint, seeded_org: str
) -> AsyncIterator[AsyncEngine]:
    """The WRITING role: only ``mobeats_drive_sync`` may append to the log."""
    assert seeded_org
    engine = create_async_engine(
        pg_container.async_url(_SWEEP_USER, _SWEEP_PASSWORD), poolclass=sa.pool.NullPool
    )
    yield engine
    await engine.dispose()


@pytest.fixture
def reader(app_engine: AsyncEngine) -> PostgresDriveSyncEventLogRepository:
    return PostgresDriveSyncEventLogRepository(app_engine)


@pytest.fixture
def writer(sweep_engine: AsyncEngine) -> PostgresDriveSyncEventLogRepository:
    return PostgresDriveSyncEventLogRepository(sweep_engine)


@pytest.fixture
def state_repository(app_engine: AsyncEngine) -> PostgresDriveSyncRepository:
    """The OTHER repository, needed by 3.6 to move ``last_seen_at``."""
    return PostgresDriveSyncRepository(app_engine)


@pytest.fixture
async def collection(pg_container: PostgresEndpoint, seeded_org: str) -> str:
    """A collection of this org, private to ONE test."""
    assert seeded_org
    collection_id = str(uuid.uuid4())
    engine = create_async_engine(pg_container.owner_url())
    async with engine.begin() as conn:
        await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG})
        await conn.execute(
            sa.text(
                "INSERT INTO collections (id, org_id, name, drive_id, drive_folder_id) "
                "VALUES (:id, :org, :n, :drive, :folder)"
            ),
            {
                "id": collection_id,
                "org": ORG,
                "n": f"Carpeta {collection_id[:8]}",
                "drive": DRIVE_ID,
                "folder": f"folder-{collection_id[:8]}",
            },
        )
    await engine.dispose()
    return collection_id


def _event(
    collection_id: str, run_id: str, file_id: str, code: str = "dispatched"
) -> DriveSyncEvent:
    return DriveSyncEvent(
        org_id=ORG,
        run_id=run_id,
        code=code,
        severity="info",
        collection_id=collection_id,
        file_id=file_id,
        payload={"file_name": f"{file_id}.docx"},
    )


# ---------------------------------------------------------------------------
# 3.5 — the page boundary of a batch that shares one instant
# ---------------------------------------------------------------------------


async def test_keyset_page_boundary_neither_duplicates_nor_drops_rows_sharing_a_timestamp(
    writer: PostgresDriveSyncEventLogRepository,
    reader: PostgresDriveSyncEventLogRepository,
    collection: str,
) -> None:
    """Three rows of ONE batch, pages of two, and all three come back once.

    THE WHOLE POINT IS THAT THE THREE SHARE ``occurred_at``. It is written by
    the database as ``now()``, the instant of the TRANSACTION, so a multi-row
    ``INSERT`` cannot produce three distinct timestamps — and that is the state
    a real initial listing is in for every batch it writes.

    Without the ``seq`` tie-break the boundary is ambiguous in both directions,
    and both are silent:

    - out of the ``ORDER BY``, the server is free to return the tied rows in any
      order, so the row the cursor names is not the row the reader thinks;
    - out of the predicate, ``occurred_at < cursor`` excludes every row of the
      batch, and the second page simply LOSES the third event.

    Asserting the multiset — three ids, each exactly once — is what catches both,
    because duplication and loss are the two failures and a set alone would hide
    the first.
    """
    run_id = str(uuid.uuid4())
    batch = [_event(collection, run_id, f"lote-{index}") for index in range(3)]
    await writer.emit(batch)

    first = await reader.list_events(org_id=ORG, collection_ids=[collection], limit=2)
    assert len(first.events) == 2, "the first page must honour the limit"
    assert first.next_cursor is not None, "there is a third row, so there is a continuation"

    instants = {event.occurred_at for event in first.events}
    assert len(instants) == 1, (
        f"the batch did not share one instant ({instants}) — this test would then prove "
        "nothing about the tie-break it exists to verify"
    )

    second = await reader.list_events(
        org_id=ORG,
        collection_ids=[collection],
        limit=2,
        before=decode_cursor(first.next_cursor),
    )
    assert len(second.events) == 1, "the batch has exactly one row left"
    assert second.next_cursor is None, "nothing follows the last row"

    returned = [event.file_id for event in (*first.events, *second.events)]
    assert sorted(returned) == ["lote-0", "lote-1", "lote-2"], (
        f"the two pages did not return the three rows exactly once: {returned}"
    )
    assert len(set(returned)) == len(returned), f"a row came back twice: {returned}"


#: Session settings that take the ORDER away from every index: with plain and
#: index-only scans off, the planner reaches the rows through a bitmap heap scan,
#: which hands them over in PHYSICAL order, and the only thing left ordering the
#: tied rows is the query's own ``ORDER BY``.
_NO_ORDERED_INDEX = {"enable_indexscan": "off", "enable_indexonlyscan": "off"}


async def test_the_page_boundary_holds_when_the_filter_changes_the_plan(
    writer: PostgresDriveSyncEventLogRepository,
    pg_container: PostgresEndpoint,
    collection: str,
) -> None:
    """The same tied batch through the FILE filter, on a plan where no index supplies the order.

    THIS TEST EXISTS BECAUSE THE PRESCRIBED MUTANT SURVIVED WITHOUT IT. Postgres
    guarantees nothing about the order of tied rows; an index scan whose keys
    end in ``seq DESC`` returns them in ``seq`` order even when the ``ORDER
    BY`` does not ask for it, so the code can be right by ACCIDENT of the plan.

    Since migration ``f5a6b7c8d9e0`` BOTH indexes that answer the listing end in
    ``seq DESC`` -- ``ix_drive_sync_file_events_listing`` and, now, the file
    filter's ``ix_drive_sync_file_events_file`` -- so an ordinary plan can no
    longer expose the defect: the mutant "drop ``seq`` from both ``ORDER BY``"
    (``_ORDER_BY_KEYSET`` and ``_MERGE_SCOPE``) survived this test as it was
    (measured in drive-sync-aislar-cambio-y-alertar, C2). The reader here runs
    with ``_NO_ORDERED_INDEX``, which forces a bitmap heap scan: the three tied
    rows arrive in insertion order (``seq`` ASCENDING), and without the
    tie-break the first page ends on the wrong row, so the second page repeats
    one event and loses another -- exactly the defect D4 attributes to
    ``OFFSET``. The premise is asserted, not assumed: the plan of this statement
    under these settings has no ordered index scan on the events table.
    """
    run_id = str(uuid.uuid4())
    await writer.emit(
        [
            _event(collection, run_id, "mismo", code=code)
            for code in ("discovered_feed", "dispatched", "suspended")
        ]
    )
    engine = create_async_engine(
        pg_container.async_url(_APP_USER, _APP_PASSWORD),
        poolclass=sa.pool.NullPool,
        connect_args={"server_settings": _NO_ORDERED_INDEX},
    )
    reader = PostgresDriveSyncEventLogRepository(engine)
    try:
        sql, parameters = _compose_listing(
            collection_ids=[collection],
            limit=3,
            unattributed=False,
            file_id="mismo",
            before=None,
        )
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG}
            )
            raw = (
                await conn.execute(sa.text(f"EXPLAIN (FORMAT JSON) {sql}"), parameters)
            ).scalar_one()
        document = json.loads(raw) if isinstance(raw, str) else raw
        ordered = [
            node["Node Type"]
            for node, _ in _plan_nodes(document[0]["Plan"])
            if node["Node Type"] in {"Index Scan", "Index Only Scan"}
            and node.get("Relation Name") == "drive_sync_file_events"
        ]
        assert ordered == [], f"an index still orders the rows, so this proves nothing: {raw}"

        first = await reader.list_events(
            org_id=ORG, collection_ids=[collection], limit=2, file_id="mismo"
        )
        assert len(first.events) == 2
        assert first.next_cursor is not None
        second = await reader.list_events(
            org_id=ORG,
            collection_ids=[collection],
            limit=2,
            before=decode_cursor(first.next_cursor),
            file_id="mismo",
        )
    finally:
        await engine.dispose()

    codes = [event.code for event in (*first.events, *second.events)]
    assert sorted(codes) == ["discovered_feed", "dispatched", "suspended"], (
        f"the tied batch did not survive the boundary under this plan: {codes}"
    )


async def test_the_page_is_ordered_newest_first_across_the_boundary(
    writer: PostgresDriveSyncEventLogRepository,
    reader: PostgresDriveSyncEventLogRepository,
    collection: str,
) -> None:
    """Newest first, and the second page continues where the first stopped.

    Separate from the multiset test above because "all three, once" is true of a
    listing in ANY order, and the spec asks for the newest first. Within one
    batch, "newest" can only mean the tie-break: higher ``seq`` first.
    """
    run_id = str(uuid.uuid4())
    await writer.emit([_event(collection, run_id, f"orden-{index}") for index in range(3)])

    first = await reader.list_events(org_id=ORG, collection_ids=[collection], limit=2)
    assert first.next_cursor is not None
    second = await reader.list_events(
        org_id=ORG,
        collection_ids=[collection],
        limit=2,
        before=decode_cursor(first.next_cursor),
    )

    ordered = [event.file_id for event in (*first.events, *second.events)]
    assert ordered == ["orden-2", "orden-1", "orden-0"], ordered
    sequences = [event.seq for event in (*first.events, *second.events)]
    assert sequences == sorted(sequences, reverse=True), sequences


async def test_a_page_that_exhausts_the_log_carries_no_cursor(
    writer: PostgresDriveSyncEventLogRepository,
    reader: PostgresDriveSyncEventLogRepository,
    collection: str,
) -> None:
    """``next_cursor`` is ``None`` when there is nothing after this page.

    A cursor that is always non-null makes the UI offer an "older" control that
    returns an empty page — the reader cannot tell "no more" from "broken".
    """
    run_id = str(uuid.uuid4())
    await writer.emit([_event(collection, run_id, "unico")])

    page = await reader.list_events(org_id=ORG, collection_ids=[collection], limit=50)
    assert len(page.events) == 1
    assert page.next_cursor is None


async def test_the_listing_never_leaves_its_collection(
    writer: PostgresDriveSyncEventLogRepository,
    reader: PostgresDriveSyncEventLogRepository,
    collection: str,
    pg_container: PostgresEndpoint,
) -> None:
    """Events of another collection of the SAME org do not leak into the page.

    RLS scopes the org; nothing but the ``WHERE`` scopes the collection, so this
    is the assertion that kills the mutant which drops it — and that mutant is
    invisible to every cross-tenant test, because both collections are the
    caller's own.
    """
    other_id = str(uuid.uuid4())
    engine = create_async_engine(pg_container.owner_url())
    async with engine.begin() as conn:
        await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG})
        await conn.execute(
            sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n)"),
            {"id": other_id, "org": ORG, "n": "Otra carpeta"},
        )
    await engine.dispose()

    run_id = str(uuid.uuid4())
    await writer.emit([_event(collection, run_id, "propio")])
    await writer.emit([_event(other_id, run_id, "ajeno")])

    page = await reader.list_events(org_id=ORG, collection_ids=[collection], limit=50)
    assert [event.file_id for event in page.events] == ["propio"]


# ---------------------------------------------------------------------------
# 3.6 — the axis is the event's own timestamp, never `last_seen_at`
# ---------------------------------------------------------------------------


async def test_event_log_order_does_not_follow_last_seen_at(
    writer: PostgresDriveSyncEventLogRepository,
    reader: PostgresDriveSyncEventLogRepository,
    state_repository: PostgresDriveSyncRepository,
    app_engine: AsyncEngine,
    collection: str,
) -> None:
    """Touching the oldest file's state does NOT reorder the log.

    ``last_seen_at`` is overloaded: besides "when we last looked at it" it is the
    FAIRNESS KEY of dispatch (``list_pending_file_states`` orders by it), and
    ``touch_file_state`` moves it with nothing else happening — that is its whole
    purpose, sending a row to the back of the queue. A listing ordered by it
    would therefore produce a chronology that lies, and the lie would look like
    a perfectly ordinary reordering.

    THE NON-VACUITY IS THE HALF THAT MATTERS. If ``touch_file_state`` did not
    actually move anything, the "same order" assertion would pass while proving
    nothing, so the touched row is read back and its ``last_seen_at`` is
    asserted to be the newest of the three — which is exactly the state that
    would invert the listing under the forbidden ordering.
    """
    run_id = str(uuid.uuid4())
    files = ["viejo", "medio", "nuevo"]
    for file_id in files:
        await state_repository.upsert_file_state(
            DriveFileState(
                org_id=ORG,
                drive_id=DRIVE_ID,
                file_id=file_id,
                collection_id=collection,
                state="ingested",
                relative_path=f"/{file_id}.docx",
            )
        )
        # One emit per file, so the three carry DIFFERENT instants: this test is
        # about the axis, not about the tie-break.
        await writer.emit([_event(collection, run_id, file_id)])

    before = await reader.list_events(org_id=ORG, collection_ids=[collection], limit=50)
    assert [event.file_id for event in before.events] == ["nuevo", "medio", "viejo"]

    await state_repository.touch_file_state(ORG, DRIVE_ID, "viejo")

    async with app_engine.begin() as conn:
        await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG})
        seen = dict(
            (
                await conn.execute(
                    sa.text(
                        "SELECT file_id, last_seen_at FROM drive_file_state "
                        "WHERE drive_id = :drive AND file_id = ANY(:files)"
                    ),
                    {"drive": DRIVE_ID, "files": files},
                )
            ).fetchall()
        )
    assert seen["viejo"] > seen["nuevo"], (
        "touch_file_state did not move last_seen_at, so this test would pass "
        "with the forbidden ORDER BY still in place"
    )

    after = await reader.list_events(org_id=ORG, collection_ids=[collection], limit=50)
    assert [event.file_id for event in after.events] == ["nuevo", "medio", "viejo"], (
        "the listing followed last_seen_at: the chronology it reports is not the one "
        "the events actually have"
    )


# ---------------------------------------------------------------------------
# 3.7 — the filter the spec requires and the design left out of scope
# ---------------------------------------------------------------------------


async def test_drive_sync_events_can_be_filtered_by_file_id(
    writer: PostgresDriveSyncEventLogRepository,
    reader: PostgresDriveSyncEventLogRepository,
    collection: str,
) -> None:
    """The history of ONE file, same shape and same pagination.

    ``design.md`` left this out of the minimum scope (Q3) and the spec requires
    it; the spec wins, and ``ix_drive_sync_file_events_file`` — an index the
    migration already created — is what makes it cheap.

    The paging half is asserted too: a filter applied to the first page and
    forgotten on the second is a defect that a single-page test cannot see.
    """
    run_id = str(uuid.uuid4())
    for code in ("discovered_feed", "dispatched", "suspended"):
        await writer.emit(
            [
                _event(collection, run_id, "mirado", code=code),
                _event(collection, run_id, "otro", code=code),
            ]
        )

    page = await reader.list_events(
        org_id=ORG, collection_ids=[collection], limit=50, file_id="mirado"
    )
    assert [event.file_id for event in page.events] == ["mirado"] * 3
    assert [event.code for event in page.events] == ["suspended", "dispatched", "discovered_feed"]

    first = await reader.list_events(
        org_id=ORG, collection_ids=[collection], limit=2, file_id="mirado"
    )
    assert first.next_cursor is not None
    second = await reader.list_events(
        org_id=ORG,
        collection_ids=[collection],
        limit=2,
        before=decode_cursor(first.next_cursor),
        file_id="mirado",
    )
    filtered = [event.file_id for event in (*first.events, *second.events)]
    assert filtered == ["mirado"] * 3, f"the filter was lost on the second page: {filtered}"


# ---------------------------------------------------------------------------
# The two writes that only a real server can confirm
# ---------------------------------------------------------------------------


async def test_the_emitted_batch_and_its_run_summary_persist_under_the_real_roles(
    writer: PostgresDriveSyncEventLogRepository,
    reader: PostgresDriveSyncEventLogRepository,
    collection: str,
    app_engine: AsyncEngine,
) -> None:
    """The unit tests prove the SHAPE of the statement; this proves it lands.

    Neither is enough on its own: a recording engine cannot see a policy refuse
    a row, and a database cannot say whether the rows arrived in one statement
    or in two hundred.

    ``record_run`` is exercised here rather than against a double because
    ``started_at`` falls back to the server's ``now()``, and a fallback nobody
    executes is a fallback nobody has checked.
    """
    run_id = str(uuid.uuid4())
    long_message = "y" * 2500
    await writer.emit(
        [
            DriveSyncEvent(
                org_id=ORG,
                run_id=run_id,
                code="fetch_failed",
                severity="error",
                collection_id=collection,
                file_id="roto",
                message=long_message,
                payload={},
            )
        ]
    )
    await writer.record_run(
        DriveSyncRun(
            org_id=ORG,
            run_id=run_id,
            kind="initial",
            drive_id=DRIVE_ID,
            collection_id=collection,
            outcome="ok",
            listed=1,
            events_emitted=1,
        )
    )

    page = await reader.list_events(org_id=ORG, collection_ids=[collection], limit=50)
    assert len(page.events) == 1
    event = page.events[0]
    assert event.code == "fetch_failed"
    assert event.severity == "error"
    assert event.payload == {}
    # The `CHECK (length(message) <= 2000)` would have rejected the whole
    # transaction if the emitter had not cut the message first.
    assert event.message is not None
    assert len(event.message) == MESSAGE_MAX_LENGTH

    async with app_engine.begin() as conn:
        await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG})
        row = (
            await conn.execute(
                sa.text(
                    "SELECT kind, outcome, listed, events_emitted, started_at "
                    "FROM drive_sync_runs WHERE run_id = CAST(:run AS uuid)"
                ),
                {"run": run_id},
            )
        ).one()
    assert (row.kind, row.outcome, row.listed, row.events_emitted) == ("initial", "ok", 1, 1)
    assert row.started_at is not None, "the server clock must fill started_at"


# ---------------------------------------------------------------------------
# Correccion del review, U1 — los tres codigos sin coleccion eran ILEGIBLES
# ---------------------------------------------------------------------------


async def test_the_listing_can_read_the_events_that_have_no_collection(
    writer: PostgresDriveSyncEventLogRepository,
    reader: PostgresDriveSyncEventLogRepository,
    collection: str,
) -> None:
    """``unattributed``, ``cursor_held`` y ``budget_starved`` son LEGIBLES.

    Los tres se emiten con ``collection_id`` nulo, y en SQL una igualdad contra
    ``NULL`` nunca es verdadera: mientras el listado fue un unico
    ``WHERE collection_id = :collection_id`` esas filas se escribian, se
    cobraban la retencion infinita y NINGUNA consulta del producto podia
    devolverlas. El test que existia las leia por ``id`` con SQL crudo, asi que
    pasaba con y sin el defecto — el defecto vive en el camino del LISTADO.

    Las dos mitades son normativas y van juntas:

    - el bucket sin coleccion NO se mezcla con el de la coleccion. Mezclarlos
      —un ``OR collection_id IS NULL``— ademas de inundar la primera pagina de
      toda coleccion con eventos de archivos que no son de ninguna, resigna el
      indice: medido, 1116 buffers y Parallel Seq Scan contra 5 buffers y un
      Index Scan;
    - con ``unattributed=True`` el listado devuelve exactamente ese bucket.
    """
    run_id = str(uuid.uuid4())
    await writer.emit(
        [
            _event(collection, run_id, "atribuido"),
            DriveSyncEvent(
                org_id=ORG,
                run_id=run_id,
                code="unattributed",
                severity="warning",
                collection_id=None,
                file_id=f"huerfano-{run_id[:8]}",
                payload={"file_name": "suelto.docx"},
            ),
        ]
    )

    attributed = await reader.list_events(org_id=ORG, collection_ids=[collection], limit=50)
    assert [event.code for event in attributed.events] == ["dispatched"], (
        "el bucket sin coleccion no se mezcla con el de la coleccion"
    )

    orphans = await reader.list_events(
        org_id=ORG, collection_ids=[collection], limit=50, unattributed=True
    )
    assert [event.code for event in orphans.events] == ["unattributed"], (
        "el evento sin coleccion tiene que ser legible por el listado de esa org"
    )
    assert orphans.events[0].collection_id is None
    assert orphans.events[0].payload == {"file_name": "suelto.docx"}


async def test_the_unattributed_bucket_walks_the_index_and_never_sorts(
    pg_container: PostgresEndpoint,
    seeded_org: str,
) -> None:
    """El plan se MIDE con ``EXPLAIN``, no se deduce.

    En este ciclo un test de borde de pagina paso porque media el INDICE y no la
    CONSULTA, asi que este ``EXPLAIN`` corre sobre el MISMO string que
    ``list_events`` ejecuta (``_compose_listing``) y con los MISMOS parametros.

    Dos hechos medidos que este test fija:

    1. ``collection_id IS NULL`` NO puede caminar ordenado por
       ``ix_drive_sync_file_events_listing``: un ``IS NULL`` no es una igualdad,
       asi que el planificador no puede tratar ``collection_id`` como constante
       y las pathkeys del indice no matchean el ``ORDER BY``. Medido: incluso
       con ``enable_bitmapscan=off`` el plan SIGUE agregando un ``Sort`` sobre
       las 10.000 filas del bucket (1146 buffers, 11,9 ms). Por eso existe el
       cuarto indice, y por eso es PARCIAL.
    2. Con el indice parcial el plan es un ``Index Scan`` ordenado, sin ``Sort``
       y sin ``Seq Scan``: 8 buffers, 0,08 ms.

    Un ``Sort`` aca no es una ineficiencia: es el ``COUNT(*)`` de D4 con otro
    nombre — un costo que crece con la retencion, que es infinita.

    ORG PROPIA Y VOLUMEN PROPIO. Un plan medido sobre una tabla vacia no dice
    nada: con pocas filas el planificador elige ``Seq Scan`` y tiene razon. Las
    filas viven bajo una org que ningun otro test de este modulo nombra, asi que
    no se cruzan con los conteos exactos que el resto asevera.
    """
    assert seeded_org
    plan_org = str(uuid.uuid4())
    owner = create_async_engine(pg_container.owner_url(), poolclass=sa.pool.NullPool)
    async with owner.begin() as conn:
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, 'org del plan')"), {"id": plan_org}
        )
        await conn.execute(
            sa.text(
                "INSERT INTO drive_sync_file_events "
                "(org_id, run_id, collection_id, file_id, code, severity, occurred_at) "
                "SELECT CAST(:org AS uuid), gen_random_uuid(), NULL, 'f' || g, "
                "'unattributed', 'warning', now() - (g || ' seconds')::interval "
                "FROM generate_series(1, 20000) g"
            ),
            {"org": plan_org},
        )
        await conn.execute(sa.text("ANALYZE drive_sync_file_events"))
    await owner.dispose()

    app = create_async_engine(
        pg_container.async_url(_APP_USER, _APP_PASSWORD), poolclass=sa.pool.NullPool
    )
    sql, parameters = _compose_listing(
        collection_ids=[str(uuid.uuid4())], limit=51, file_id=None, before=None, unattributed=True
    )
    async with app.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": plan_org}
        )
        plan = LINE_JOIN.join(
            str(row[0])
            for row in (await conn.execute(sa.text(f"EXPLAIN {sql}"), parameters)).fetchall()
        )
    await app.dispose()

    assert "ix_drive_sync_file_events_unattributed" in plan, plan
    assert "Sort" not in plan, plan
    assert "Seq Scan" not in plan, plan


# ---------------------------------------------------------------------------
# bitacora-nombres-y-scroll-del-chat B3 — the name of each file
# ---------------------------------------------------------------------------
#
# spec `api-endpoints` §la-bitacora-publica-el-nombre-de-cada-archivo. The name
# the event recorded wins; events written before names were recorded fall back
# to the CURRENT state name, read in ONE query per page, under the same tenant.


async def _seed_state(
    pg_container: PostgresEndpoint,
    *,
    org_id: str,
    collection_id: str,
    file_id: str,
    relative_path: str,
    drive_id: str = DRIVE_ID,
    seen_seconds_ago: int = 0,
) -> None:
    """A state row written as the OWNER, with a controlled ``last_seen_at``.

    The owner bypasses RLS on purpose: the rows of the OTHER org are the ones
    the reading role must never see, so they cannot be written through it.
    """
    engine = create_async_engine(pg_container.owner_url(), poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text(
                "INSERT INTO drive_file_state "
                "(org_id, drive_id, file_id, collection_id, state, relative_path, last_seen_at) "
                "VALUES (CAST(:org AS uuid), :drive, :file, CAST(:collection AS uuid), "
                "'ingested', :path, now() - make_interval(secs => :ago))"
            ),
            {
                "org": org_id,
                "drive": drive_id,
                "file": file_id,
                "collection": collection_id,
                "path": relative_path,
                "ago": seen_seconds_ago,
            },
        )
    await engine.dispose()


def _unnamed(collection_id: str, run_id: str, file_id: str | None) -> DriveSyncEvent:
    """An event as the engine wrote it BEFORE `file_name` was recorded."""
    return DriveSyncEvent(
        org_id=ORG,
        run_id=run_id,
        code="dispatched",
        severity="info",
        collection_id=collection_id,
        file_id=file_id,
        payload={},
    )


@pytest.fixture
async def other_org_collection(pg_container: PostgresEndpoint, seeded_org: str) -> str:
    """A second org with a collection of its own, for the cross-tenant half."""
    assert seeded_org
    other_org = str(uuid.uuid4())
    collection_id = str(uuid.uuid4())
    engine = create_async_engine(pg_container.owner_url(), poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, 'otra org')"), {"id": other_org}
        )
        await conn.execute(
            sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :org, 'ajena')"),
            {"id": collection_id, "org": other_org},
        )
    await engine.dispose()
    return f"{other_org}/{collection_id}"


class _StateQueryCounter:
    """Counts the statements that read ``drive_file_state`` on one engine."""

    def __init__(self, engine: AsyncEngine) -> None:
        self.statements: list[str] = []
        self._engine = engine.sync_engine

    def __enter__(self) -> _StateQueryCounter:
        sa.event.listen(self._engine, "before_cursor_execute", self._record)
        return self

    def __exit__(self, *_exc: object) -> None:
        sa.event.remove(self._engine, "before_cursor_execute", self._record)

    def _record(self, _conn: object, _cursor: object, statement: str, *_rest: object) -> None:
        if "drive_file_state" in statement:
            self.statements.append(statement)


async def test_the_event_name_wins_over_the_current_state_name(
    writer: PostgresDriveSyncEventLogRepository,
    reader: PostgresDriveSyncEventLogRepository,
    pg_container: PostgresEndpoint,
    collection: str,
) -> None:
    """GIVEN a file renamed `viejo.docx` -> `nuevo.docx`, and an event that kept the old one."""
    file_id = f"renombrado-{collection[:8]}"
    await _seed_state(
        pg_container,
        org_id=ORG,
        collection_id=collection,
        file_id=file_id,
        relative_path="Carpeta/nuevo.docx",
    )
    await writer.emit(
        [
            DriveSyncEvent(
                org_id=ORG,
                run_id=str(uuid.uuid4()),
                code="dispatched",
                severity="info",
                collection_id=collection,
                file_id=file_id,
                payload={"file_name": "viejo.docx"},
            )
        ]
    )

    page = await reader.list_events(org_id=ORG, collection_ids=[collection], limit=50)

    assert [event.file_name for event in page.events] == ["viejo.docx"]
    assert page.events[0].payload == {"file_name": "viejo.docx"}, "el payload no se reescribe"


async def test_an_old_event_without_a_name_falls_back_to_the_state_name_or_null(
    writer: PostgresDriveSyncEventLogRepository,
    reader: PostgresDriveSyncEventLogRepository,
    pg_container: PostgresEndpoint,
    collection: str,
) -> None:
    """State name when there is one; `null` with no state, an empty path, or no file.

    The `file_id` of the named file lives in THREE drives of the org — the
    unique key is `(org, drive, file)` and the event carries no drive — so the
    state row with the most recent `last_seen_at` is the one that names it.
    The fresh row sits BETWEEN two stale ones in BOTH orders a plan can
    return them without the sort: insertion order (heap scan) and `drive_id`
    order (an index scan on `(org, drive, file)`, which the org predicate
    of RLS makes available). Without `last_seen_at DESC` the `DISTINCT ON` keeps the
    first stale row either way, and an ascending sort keeps the oldest.
    Measured: with the fresh drive sorting first, the mutant survived.
    """
    suffix = collection[:8]
    con_estado, sin_estado, ruta_vacia = (f"{k}-{suffix}" for k in ("plan", "nada", "vacia"))
    await _seed_state(
        pg_container,
        org_id=ORG,
        collection_id=collection,
        file_id=con_estado,
        drive_id="0AFanterior-unidad",
        relative_path="Vieja/rancio.pdf",
        seen_seconds_ago=3600,
    )
    await _seed_state(
        pg_container,
        org_id=ORG,
        collection_id=collection,
        file_id=con_estado,
        relative_path="Carpeta/Sub/plan.pdf",
    )
    await _seed_state(
        pg_container,
        org_id=ORG,
        collection_id=collection,
        file_id=con_estado,
        drive_id="0AFtercera-unidad",
        relative_path="Antigua/mas-rancio.pdf",
        seen_seconds_ago=7200,
    )
    await _seed_state(
        pg_container, org_id=ORG, collection_id=collection, file_id=ruta_vacia, relative_path=""
    )
    run_id = str(uuid.uuid4())
    for file_id in (con_estado, sin_estado, ruta_vacia, None):
        await writer.emit([_unnamed(collection, run_id, file_id)])

    page = await reader.list_events(org_id=ORG, collection_ids=[collection], limit=50)

    names = {event.file_id: event.file_name for event in page.events}
    assert names == {con_estado: "plan.pdf", sin_estado: None, ruta_vacia: None, None: None}
    assert all(event.payload == {} for event in page.events), "el payload no se reescribe"


async def test_state_names_are_read_in_one_query_per_page_within_the_org(
    writer: PostgresDriveSyncEventLogRepository,
    reader: PostgresDriveSyncEventLogRepository,
    app_engine: AsyncEngine,
    pg_container: PostgresEndpoint,
    collection: str,
    other_org_collection: str,
) -> None:
    """Three unnamed events of two files: ONE state query, and no name from another org.

    The other org has state rows for BOTH `file_id`s; this org only for one.
    With the tenant GUC missing from the second query, RLS returns nothing and
    the named file would come back `null`; with the org predicate gone (a
    superuser engine, say) the other file would borrow the foreign name.
    """
    other_org, other_collection = other_org_collection.split("/")
    suffix = collection[:8]
    propio, huerfano = f"propio-{suffix}", f"huerfano-{suffix}"
    await _seed_state(
        pg_container,
        org_id=ORG,
        collection_id=collection,
        file_id=propio,
        relative_path="Carpeta/propio.docx",
    )
    for file_id in (propio, huerfano):
        await _seed_state(
            pg_container,
            org_id=other_org,
            collection_id=other_collection,
            file_id=file_id,
            relative_path="Ajena/secreto.docx",
        )
    run_id = str(uuid.uuid4())
    await writer.emit([_unnamed(collection, run_id, propio) for _ in range(2)])
    await writer.emit([_unnamed(collection, run_id, huerfano)])

    with _StateQueryCounter(app_engine) as counter:
        page = await reader.list_events(org_id=ORG, collection_ids=[collection], limit=50)

    assert len(page.events) == 3, "precondicion: los tres eventos estan en la pagina"
    assert len(counter.statements) == 1, counter.statements
    assert {event.file_id: event.file_name for event in page.events} == {
        propio: "propio.docx",
        huerfano: None,
    }

    # The same collection, narrowed by the file filter to a page whose only
    # event carries its name: the lookup is skipped, not run with an empty list.
    await writer.emit([_event(collection, run_id, f"nombrado-{suffix}")])
    with _StateQueryCounter(app_engine) as counter:
        named_page = await reader.list_events(
            org_id=ORG, collection_ids=[collection], limit=1, file_id=f"nombrado-{suffix}"
        )

    assert [event.file_name for event in named_page.events] == [f"nombrado-{suffix}.docx"]
    assert counter.statements == [], "con todos los nombres presentes no se consulta el estado"


# ---------------------------------------------------------------------------
# bitacora-seleccion-multiple L2 — one keyset sequence over SEVERAL collections
# ---------------------------------------------------------------------------
#
# spec `api-endpoints` §get-bitacora-de-sincronizacion-por-coleccion-paginada-por-keyset,
# design D4. The page is ONE sequence ordered by the global `(occurred_at, seq)`
# key over every collection asked for; `seq` is a single identity for the whole
# table, so it breaks ties BETWEEN collections as well as within one.


async def _new_collection(pg_container: PostgresEndpoint) -> str:
    """Another collection of ``ORG``, private to the test that asks for it."""
    collection_id = str(uuid.uuid4())
    engine = create_async_engine(pg_container.owner_url(), poolclass=sa.pool.NullPool)
    async with engine.begin() as conn:
        await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG})
        await conn.execute(
            sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n)"),
            {"id": collection_id, "org": ORG, "n": f"Carpeta {collection_id[:8]}"},
        )
    await engine.dispose()
    return collection_id


async def _walk(
    reader: PostgresDriveSyncEventLogRepository,
    collection_ids: list[str],
    *,
    limit: int,
    file_id: str | None = None,
) -> list[DriveSyncEventRecord]:
    """Every event of the selection, page by page, following ``next_cursor``."""
    events: list[DriveSyncEventRecord] = []
    before = None
    for _ in range(100):
        page = await reader.list_events(
            org_id=ORG,
            collection_ids=collection_ids,
            limit=limit,
            before=before,
            file_id=file_id,
        )
        events.extend(page.events)
        if page.next_cursor is None:
            return events
        before = decode_cursor(page.next_cursor)
    raise AssertionError("the cursor never reached the end of the log")


async def test_the_listing_merges_several_collections_into_one_keyset_sequence(
    writer: PostgresDriveSyncEventLogRepository,
    reader: PostgresDriveSyncEventLogRepository,
    collection: str,
    pg_container: PostgresEndpoint,
) -> None:
    """A and B interleaved in time come back as ONE sequence, each event once.

    One ``emit`` per event, so every row carries its own instant: this test is
    about the MERGE of the branches, the tie-break has its own below. Pages of
    two make every boundary fall between collections at least once.
    """
    other = await _new_collection(pg_container)
    run_id = str(uuid.uuid4())
    emitted: list[str] = []
    for index in range(3):
        for owner, tag in ((collection, "a"), (other, "b")):
            file_id = f"mezcla-{tag}{index}"
            await writer.emit([_event(owner, run_id, file_id)])
            emitted.append(file_id)

    walked = await _walk(reader, [collection, other], limit=2)

    assert [event.file_id for event in walked] == list(reversed(emitted)), walked
    keys = [(event.occurred_at, event.seq) for event in walked]
    assert keys == sorted(keys, reverse=True), keys
    assert {event.collection_id for event in walked} == {collection, other}


async def test_the_listing_never_returns_a_collection_that_was_not_asked_for(
    writer: PostgresDriveSyncEventLogRepository,
    reader: PostgresDriveSyncEventLogRepository,
    collection: str,
    pg_container: PostgresEndpoint,
) -> None:
    """C has events of the same org and the same instant, and none of them leaks.

    The branch predicate is the ONLY thing scoping the collections — RLS scopes
    the org, and C is the caller's own — so this is what kills a widened
    predicate that the cross-tenant tests cannot see.
    """
    other, foreign = await _new_collection(pg_container), await _new_collection(pg_container)
    run_id = str(uuid.uuid4())
    await writer.emit(
        [
            _event(collection, run_id, "pedido-a"),
            _event(foreign, run_id, "no-pedido"),
            _event(other, run_id, "pedido-b"),
        ]
    )

    page = await reader.list_events(org_id=ORG, collection_ids=[collection, other], limit=50)

    assert sorted(event.file_id or "" for event in page.events) == ["pedido-a", "pedido-b"]
    assert foreign not in {event.collection_id for event in page.events}


async def test_ties_across_collections_are_broken_by_seq_and_each_row_appears_once(
    writer: PostgresDriveSyncEventLogRepository,
    reader: PostgresDriveSyncEventLogRepository,
    collection: str,
    pg_container: PostgresEndpoint,
) -> None:
    """A, B, A, B, A, B in ONE batch: one instant, three ties per branch, pages of two.

    The limit is smaller than the ties of each branch on purpose, so the cursor
    has to land INSIDE the instant, and inside a branch, more than once.

    The walk runs twice. Unfiltered, each branch is answered by
    ``ix_drive_sync_file_events_listing``, whose last key is ``seq DESC``, so
    the tied rows come back in ``seq`` order even without asking — the same
    accident ``test_the_page_boundary_holds_when_the_filter_changes_the_plan``
    documents. Through the file filter each branch is answered by
    ``ix_drive_sync_file_events_file``, which ALSO ends in ``seq DESC`` since
    migration ``f5a6b7c8d9e0``, so inside a branch the index orders the ties
    too; what this walk still pins is the OUTER ``ORDER BY`` of the merge
    (``_MERGE_SCOPE``), the only thing ordering ties ACROSS the two branches.
    """
    other = await _new_collection(pg_container)
    run_id = str(uuid.uuid4())
    shared = f"empate-{collection[:8]}"
    batch = [_event(owner, run_id, shared) for _ in range(3) for owner in (collection, other)]
    await writer.emit(batch)

    for file_id in (None, shared):
        walked = await _walk(reader, [collection, other], limit=2, file_id=file_id)
        assert len({event.occurred_at for event in walked}) == 1, (
            "the batch did not share one instant, so this test proves nothing about ties"
        )
        ids = [event.id for event in walked]
        assert len(ids) == 6, f"filter={file_id}: rows were lost or added: {len(ids)}"
        assert len(set(ids)) == 6, f"filter={file_id}: a row came back twice"
        sequences = [event.seq for event in walked]
        assert all(a > b for a, b in zip(sequences, sequences[1:], strict=False)), (
            f"filter={file_id}: seq is not strictly descending: {sequences}"
        )
        assert [event.collection_id for event in walked].count(collection) == 3


async def test_the_branch_limit_cuts_inside_a_tie_and_the_walk_still_returns_each_row_once(
    writer: PostgresDriveSyncEventLogRepository,
    reader: PostgresDriveSyncEventLogRepository,
    collection: str,
    pg_container: PostgresEndpoint,
) -> None:
    """FIVE tied rows per branch against a branch ``LIMIT`` of three: the cut lands in the tie.

    ``list_events`` asks every branch for ``limit + 1`` rows, so with pages of
    two each branch stops after three. The neighbouring tie tests put at most
    three tied rows in a branch -- exactly ``limit + 1`` -- so the branch
    ``LIMIT`` never had to CHOOSE among tied rows, and the OUTER ``ORDER BY``
    alone was enough to order what came back. Here it has to choose: which
    three of the five tied rows a branch hands to the merge is decided by the
    INNER ``ORDER BY`` -- or, on a plan that walks an index ending in ``seq
    DESC``, by that index. Both listing indexes end in ``seq DESC`` since
    migration ``f5a6b7c8d9e0``, so on an ordinary plan the index makes the
    right choice by itself -- and the mutant "drop ``seq`` from the inner
    ``ORDER BY`` only" SURVIVED this whole file (measured in
    drive-sync-aislar-cambio-y-alertar, C2). That is why the walk runs a
    second time through a reader with ``_NO_ORDERED_INDEX``: on a bitmap heap
    scan a branch without ``seq`` hands over the three rows it meets first
    (the OLDEST, insertion order), the merge pages over those, and the cursor
    then skips the tied rows the branch never offered -- rows lost, with
    every page individually well ordered.

    Both selections run, one branch and two, because the cut is per branch:
    it is the same defect with N = 1.
    """
    other = await _new_collection(pg_container)
    run_id = str(uuid.uuid4())
    shared = f"corte-{collection[:8]}"
    await writer.emit(
        [_event(owner, run_id, shared) for _ in range(5) for owner in (collection, other)]
    )
    unordered_engine = create_async_engine(
        pg_container.async_url(_APP_USER, _APP_PASSWORD),
        poolclass=sa.pool.NullPool,
        connect_args={"server_settings": _NO_ORDERED_INDEX},
    )
    unordered = PostgresDriveSyncEventLogRepository(unordered_engine)

    try:
        for walker, selection, file_id in [
            (walker, selection, file_id)
            for walker in (reader, unordered)
            for selection in ([collection], [collection, other])
            for file_id in (None, shared)
        ]:
            walked = await _walk(walker, selection, limit=2, file_id=file_id)
            assert len({event.occurred_at for event in walked}) == 1, (
                "the batch did not share one instant, so this test proves nothing about ties"
            )
            ids = [event.id for event in walked]
            expected = 5 * len(selection)
            assert len(ids) == expected, (
                f"selection={len(selection)} filter={file_id}: {len(ids)} rows, not {expected}"
            )
            assert len(set(ids)) == expected, (
                f"selection={len(selection)} filter={file_id}: a row came back twice"
            )
            sequences = [event.seq for event in walked]
            assert all(a > b for a, b in zip(sequences, sequences[1:], strict=False)), (
                f"selection={len(selection)} filter={file_id}: seq not strictly descending: "
                f"{sequences}"
            )
    finally:
        await unordered_engine.dispose()


async def test_the_second_page_continues_the_first_across_collections(
    writer: PostgresDriveSyncEventLogRepository,
    reader: PostgresDriveSyncEventLogRepository,
    collection: str,
    pg_container: PostgresEndpoint,
) -> None:
    """Page 2 starts at the event that FOLLOWS the last one of page 1, globally.

    Measured against one page that holds the whole selection: the two pages of
    three MUST be its first six rows, in order. A branch that forgot the cursor
    would restart its own history on page 2.
    """
    other = await _new_collection(pg_container)
    run_id = str(uuid.uuid4())
    for index in range(4):
        await writer.emit([_event(collection, run_id, f"pagina-a{index}")])
        await writer.emit([_event(other, run_id, f"pagina-b{index}")])

    whole = await reader.list_events(org_id=ORG, collection_ids=[collection, other], limit=50)
    first = await reader.list_events(org_id=ORG, collection_ids=[collection, other], limit=3)
    assert first.next_cursor is not None
    second = await reader.list_events(
        org_id=ORG,
        collection_ids=[collection, other],
        limit=3,
        before=decode_cursor(first.next_cursor),
    )

    expected = [event.id for event in whole.events[:6]]
    assert [event.id for event in (*first.events, *second.events)] == expected
    assert second.events[0].id == whole.events[3].id


async def test_the_file_filter_spans_every_selected_collection(
    writer: PostgresDriveSyncEventLogRepository,
    reader: PostgresDriveSyncEventLogRepository,
    collection: str,
    pg_container: PostgresEndpoint,
) -> None:
    """The history of ONE file, with events in A and in B, comes back whole.

    Paged too: a filter kept on page one and dropped on page two is invisible
    to a single-page assertion.
    """
    other = await _new_collection(pg_container)
    run_id = str(uuid.uuid4())
    watched = f"mirado-{collection[:8]}"
    history = ((collection, "discovered_feed"), (other, "dispatched"), (collection, "suspended"))
    for owner, code in history:
        await writer.emit(
            [_event(owner, run_id, watched, code=code), _event(owner, run_id, "otro")]
        )

    walked = await _walk(reader, [collection, other], limit=2, file_id=watched)

    assert [event.file_id for event in walked] == [watched] * 3
    assert [event.code for event in walked] == ["suspended", "dispatched", "discovered_feed"]
    assert {event.collection_id for event in walked} == {collection, other}


async def test_the_unattributed_bucket_ignores_the_selection_it_authorizes(
    writer: PostgresDriveSyncEventLogRepository,
    reader: PostgresDriveSyncEventLogRepository,
    collection: str,
    pg_container: PostgresEndpoint,
) -> None:
    """With A and B selected, the bucket brings ONLY the events with no collection.

    The bucket is org-wide (C2): the selection is its authorization scope, not
    its predicate, so none of the events of A or B may appear in it.
    """
    other = await _new_collection(pg_container)
    run_id = str(uuid.uuid4())
    orphan = f"suelto-{run_id[:8]}"
    await writer.emit(
        [
            _event(collection, run_id, "de-a"),
            _event(other, run_id, "de-b"),
            DriveSyncEvent(
                org_id=ORG,
                run_id=run_id,
                code="unattributed",
                severity="warning",
                collection_id=None,
                file_id=orphan,
                payload={},
            ),
        ]
    )

    page = await reader.list_events(
        org_id=ORG, collection_ids=[collection, other], limit=50, unattributed=True
    )

    assert page.events, "the bucket has at least the orphan this test wrote"
    assert all(event.collection_id is None for event in page.events), page.events
    assert orphan in {event.file_id for event in page.events}


# ---------------------------------------------------------------------------
# bitacora-seleccion-multiple L3 — the plan of the multi-collection listing
# ---------------------------------------------------------------------------
#
# spec `api-endpoints` §get-bitacora-de-sincronizacion-por-coleccion-paginada-por-keyset,
# scenarios "el plan recorre el indice por coleccion y no ordena la tabla" and
# "con filtro por archivo, el plan tampoco barre la tabla"; design D4.
#
# MEASURED WITH ``EXPLAIN (ANALYZE, FORMAT JSON)``, on the very string
# ``list_events`` executes, as ``mobeats_app`` under RLS. The assertions are
# STRUCTURAL — node types, loops and rows — and never buffers or timings, which
# move with the machine. ``ANALYZE`` (the executed plan, not the estimate) is
# what makes the per-branch ``LIMIT`` observable: without it the query returns
# the SAME rows, so no result-based test can tell the two apart.

#: The collections of the plan org. Three, so "once per branch" cannot be
#: satisfied by accident with one or two.
_PLAN_BRANCHES = 3
#: Rows per collection: enough that the planner has no reason to prefer a
#: sequential scan of a small table — with a few hundred rows it would, and it
#: would be right.
_PLAN_ROWS_PER_BRANCH = 8000
#: The page the API asks for is ``limit + 1`` (``list_events``).
_PLAN_LIMIT = 51
#: The file with history in the first two collections, for the filter variant.
_PLAN_FILE = "historia-compartida"


@pytest.fixture(scope="module")
async def plan_selection(pg_container: PostgresEndpoint, seeded_org: str) -> tuple[str, list[str]]:
    """An org of its own with ``_PLAN_BRANCHES`` collections and real volume.

    Its own org so no other test of this module counts these rows, and a
    module fixture so the volume is written once for the two plan tests.
    """
    assert seeded_org
    plan_org = str(uuid.uuid4())
    collection_ids = [str(uuid.uuid4()) for _ in range(_PLAN_BRANCHES)]
    owner = create_async_engine(pg_container.owner_url(), poolclass=sa.pool.NullPool)
    async with owner.begin() as conn:
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, 'org del plan multi')"),
            {"id": plan_org},
        )
        for index, collection_id in enumerate(collection_ids):
            await conn.execute(
                sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n)"),
                {"id": collection_id, "org": plan_org, "n": f"plan {index}"},
            )
            # 2000 distinct files per collection, so the file filter is selective.
            await conn.execute(
                sa.text(
                    "INSERT INTO drive_sync_file_events "
                    "(org_id, run_id, collection_id, file_id, code, severity, occurred_at) "
                    "SELECT CAST(:org AS uuid), gen_random_uuid(), CAST(:col AS uuid), "
                    "'f' || (g % 2000), 'dispatched', 'info', "
                    "now() - ((g * 3 + :offset) || ' seconds')::interval "
                    "FROM generate_series(1, :rows) g"
                ),
                {
                    "org": plan_org,
                    "col": collection_id,
                    "offset": index,
                    "rows": _PLAN_ROWS_PER_BRANCH,
                },
            )
        for collection_id in collection_ids[:2]:
            await conn.execute(
                sa.text(
                    "INSERT INTO drive_sync_file_events "
                    "(org_id, run_id, collection_id, file_id, code, severity, occurred_at) "
                    "SELECT CAST(:org AS uuid), gen_random_uuid(), CAST(:col AS uuid), "
                    ":file, 'dispatched', 'info', now() - ((g * 7) || ' seconds')::interval "
                    "FROM generate_series(1, 40) g"
                ),
                {"org": plan_org, "col": collection_id, "file": _PLAN_FILE},
            )
        await conn.execute(sa.text("ANALYZE drive_sync_file_events"))
    await owner.dispose()
    return plan_org, collection_ids


async def _explain_analyze(
    pg_container: PostgresEndpoint, org_id: str, sql: str, parameters: dict[str, object]
) -> dict[str, object]:
    """The executed plan of ``sql`` as the READING role, under the tenant GUC."""
    app = create_async_engine(
        pg_container.async_url(_APP_USER, _APP_PASSWORD), poolclass=sa.pool.NullPool
    )
    async with app.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
        )
        raw = (
            await conn.execute(sa.text(f"EXPLAIN (ANALYZE, FORMAT JSON) {sql}"), parameters)
        ).scalar_one()
    await app.dispose()
    document = json.loads(raw) if isinstance(raw, str) else raw
    plan: dict[str, object] = document[0]["Plan"]
    return plan


def _plan_nodes(
    node: dict[str, Any], ancestors: tuple[str, ...] = ()
) -> Iterator[tuple[dict[str, Any], tuple[str, ...]]]:
    """Every node of the plan with the node types above it, root first."""
    yield node, ancestors
    for child in node.get("Plans", []):
        yield from _plan_nodes(child, (*ancestors, node["Node Type"]))


def _branch_limit(plan: dict[str, Any]) -> dict[str, Any]:
    """The ``Limit`` INSIDE the ``LATERAL``: the one under the ``Nested Loop``."""
    limits = [
        node
        for node, ancestors in _plan_nodes(plan)
        if node["Node Type"] == "Limit" and "Nested Loop" in ancestors
    ]
    assert len(limits) == 1, f"expected one branch Limit, found {len(limits)}"
    return limits[0]


def _shape(node: dict[str, Any]) -> list[str]:
    """The node types of a subtree, in plan order — its SHAPE, without numbers."""
    return [found["Node Type"] for found, _ in _plan_nodes(node)]


async def test_the_multi_collection_listing_walks_the_index_once_per_branch(
    pg_container: PostgresEndpoint,
    plan_selection: tuple[str, list[str]],
) -> None:
    """One index walk per collection, each stopped by its own ``LIMIT``.

    - a ``Nested Loop`` driven by the ``Function Scan`` of ``unnest``;
    - under it, a ``Limit`` executed ONCE PER COLLECTION (``Actual Loops``) that
      returns at most ``limit + 1`` rows per loop, over an ``Index Scan`` of
      ``ix_drive_sync_file_events_listing``;
    - no ``Seq Scan`` anywhere, and ONE ``Sort``, above the ``Nested Loop``: it
      orders N x (``limit`` + 1) rows, never the table.

    This is the only test that sees the per-branch ``LIMIT``: removing it
    returns exactly the same rows, and the branch ``Limit`` node disappears.
    """
    plan_org, collection_ids = plan_selection
    sql, parameters = _compose_listing(
        collection_ids=collection_ids,
        limit=_PLAN_LIMIT,
        unattributed=False,
        file_id=None,
        before=None,
    )
    plan = await _explain_analyze(pg_container, plan_org, sql, parameters)
    nodes = list(_plan_nodes(plan))
    rendered = json.dumps(plan, indent=1)

    assert not [node for node, _ in nodes if node["Node Type"] == "Seq Scan"], rendered

    loops = [node for node, _ in nodes if node["Node Type"] == "Nested Loop"]
    assert len(loops) == 1, rendered
    assert any(
        child["Node Type"] == "Function Scan" and child.get("Function Name") == "unnest"
        for child in loops[0]["Plans"]
    ), rendered

    branch = _branch_limit(plan)
    assert branch["Actual Loops"] == _PLAN_BRANCHES, rendered
    assert branch["Actual Rows"] <= _PLAN_LIMIT, rendered
    scans = [node for node, _ in _plan_nodes(branch) if node["Node Type"] == "Index Scan"]
    assert [scan["Index Name"] for scan in scans] == ["ix_drive_sync_file_events_listing"], rendered

    sorts = [(node, ancestors) for node, ancestors in nodes if node["Node Type"] == "Sort"]
    assert len(sorts) == 1, rendered
    sort, _ = sorts[0]
    assert "Nested Loop" in _shape(sort), "the only Sort must sit ABOVE the merge"
    assert sort["Actual Rows"] <= _PLAN_BRANCHES * _PLAN_LIMIT, rendered


async def test_the_multi_collection_file_filter_never_seq_scans(
    pg_container: PostgresEndpoint,
    plan_selection: tuple[str, list[str]],
) -> None:
    """With the file filter: no ``Seq Scan``, and each branch keeps its one-collection shape.

    The filter is answered by ``ix_drive_sync_file_events_file``
    ``(org_id, file_id, occurred_at DESC, seq DESC)`` -- ``seq`` since migration
    ``f5a6b7c8d9e0`` -- not by the listing index (design V2).
    The branch of the N-collection statement MUST have the same node types as
    the branch of the one-collection statement: adding collections adds LOOPS,
    never a different plan per branch.
    """
    plan_org, collection_ids = plan_selection
    sql, parameters = _compose_listing(
        collection_ids=collection_ids,
        limit=_PLAN_LIMIT,
        unattributed=False,
        file_id=_PLAN_FILE,
        before=None,
    )
    plan = await _explain_analyze(pg_container, plan_org, sql, parameters)
    rendered = json.dumps(plan, indent=1)

    assert not [node for node, _ in _plan_nodes(plan) if node["Node Type"] == "Seq Scan"], rendered
    branch = _branch_limit(plan)
    assert branch["Actual Loops"] == _PLAN_BRANCHES, rendered
    index_names = {node["Index Name"] for node, _ in _plan_nodes(branch) if "Index Name" in node}
    assert index_names == {"ix_drive_sync_file_events_file"}, rendered

    single_sql, single_parameters = _compose_listing(
        collection_ids=collection_ids[:1],
        limit=_PLAN_LIMIT,
        unattributed=False,
        file_id=_PLAN_FILE,
        before=None,
    )
    single = await _explain_analyze(pg_container, plan_org, single_sql, single_parameters)
    assert _shape(branch) == _shape(_branch_limit(single)), (
        f"multi:\n{rendered}\nsingle:\n{json.dumps(single, indent=1)}"
    )


# ---------------------------------------------------------------------------
# bitacora-seleccion-multiple L4 — the empty set is refused, never answered
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("unattributed", [False, True])
async def test_an_empty_collection_set_is_refused_instead_of_answered_empty(
    reader: PostgresDriveSyncEventLogRepository,
    app_engine: AsyncEngine,
    unattributed: bool,
) -> None:
    """``collection_ids=[]`` raises ``ValueError`` and sends NO statement.

    An empty ``unnest`` is a valid query that returns zero rows, so without this
    branch the adapter would answer a 200 that says "there are no events" — the
    lie of an empty log. The bucket refuses it too: it is org-wide, but the
    selection is still its authorization scope, and an empty scope authorizes
    nothing. Deduplication is NOT here: it lives in one place, the service.
    """
    statements: list[str] = []

    def _record(_conn: object, _cursor: object, statement: str, *_rest: object) -> None:
        statements.append(statement)

    sa.event.listen(app_engine.sync_engine, "before_cursor_execute", _record)
    try:
        with pytest.raises(ValueError, match="collection"):
            await reader.list_events(
                org_id=ORG, collection_ids=[], limit=50, unattributed=unattributed
            )
    finally:
        sa.event.remove(app_engine.sync_engine, "before_cursor_execute", _record)
    assert statements == [], statements
