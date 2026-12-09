"""Integration (task 4.1): the sync state, end to end, through the ENDPOINT.

Real Postgres (testcontainer + alembic) + the real ``SyncDriveCorpusUseCase``
wired to the real ``PostgresDriveSyncRepository`` and ``PostgresDriveSourceWriter``,
then read back through ``GET /collections/{id}/sources`` with a ``TestClient``
that is created AFTER the run finished.

WHY THIS FILE EXISTS WHEN CLUSTER G ALREADY TESTED THE PROJECTION
------------------------------------------------------------------
Cluster G covered ``project_sync_status`` at unit level (17 tests) and the SQL
at integration level (``test_list_sources_rls.py``, the lateral join and the
fan-out guard). Neither drives the WHOLE chain — engine writes a row, Postgres
keeps it, the query reads it, the projection publishes it — and the requirement
``estado-de-sync-observable-y-servido-por-el-backend`` is a claim about exactly
that chain: the client gets the state FROM THE SERVER and never from a mutation
callback that only exists while a row stays mounted.

The two tests this file owns are named by the spec
(``openspec/specs/drive-sync``, §estado-de-sync-observable-y-servido-por-el-backend)
and by task 4.1. The second one KEEPS the name "five normed states" on purpose:
the spec norms five in prose, and the two extra published values
(``not_synced``, ``removed_in_drive``) are covered by 3.4 and 3.4b, so no test
name here claims coverage it does not have.

NOT STRICT-TDD-RED, AND SAID OUT LOUD: the behaviour under test shipped in
clusters D–G, so there was no failing-first state to observe. Both tests were
proven falsifiable by MUTATION instead (apply-progress, batch 7) — that is the
same recovery `D-G1` used, and it is the honest instrument when a task is
verification rather than construction.

THESE TESTS DO NOT RUN WITHOUT DOCKER::

    KB_REQUIRE_INTEGRATION=1 uv run pytest -v \\
        tests/integration/test_drive_sync_status_endpoint.py --no-cov
"""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator, Iterator
from typing import Any

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncConnection, async_sessionmaker, create_async_engine

from mobeats_kb.api.dependencies import get_auth_port, get_identity_resolver
from mobeats_kb.api.dependencies.rbac import get_rbac_service
from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.infrastructure.persistence.postgres.drive_source_writer import (
    PostgresDriveSourceWriter,
)
from mobeats_kb.infrastructure.persistence.postgres.drive_sync_repository import (
    PostgresDriveSyncRepository,
)
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.ports.drive_port import ChangePage, DriveChange
from mobeats_kb.ports.drive_sync_repository_port import DriveFileState
from mobeats_kb.ports.identity_port import AccessProfile, ResolvedIdentity
from tests.conftest import make_auth_override, make_claims
from tests.support.drive_sync_doubles import (
    NO_SIZE_CEILING,
    FakeDrive,
    FakeEventLog,
    FakeQueue,
    FakeSearch,
    FakeStorage,
    doc,
    folder,
)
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
_LINKED_FOLDER = "folder-confidencial"
_RAW_BUCKET = "mobeats-kb-raw"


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


@pytest.fixture
async def owner_conn(owner_engine_url: str) -> AsyncIterator[AsyncConnection]:
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    async with engine.connect() as conn:
        yield conn
    await engine.dispose()


# ---------------------------------------------------------------------------
# Seed helpers
# ---------------------------------------------------------------------------


async def _set_org(conn: AsyncConnection, org_id: str) -> None:
    await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id})


async def _seed_linked_collection(
    owner_engine_url: str,
    *,
    org_id: str,
    collection_id: str,
    name: str,
    drive_folder_id: str | None,
) -> None:
    """One org + one collection, linked to a Drive folder when asked.

    ``drive_folder_id`` is what ``find_collection_for_linked_folder`` reads, so a
    collection seeded without it is invisible to the ancestor walk — which is
    what makes the "outside every linked folder" cases expressible.
    """
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await _set_org(conn, org_id)
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT DO NOTHING"),
                {"id": org_id, "n": f"Org {org_id[:8]}"},
            )
            await conn.execute(
                sa.text(
                    "INSERT INTO collections (id, org_id, name, drive_id, drive_folder_id, "
                    "drive_link, drive_sync_state) "
                    "VALUES (:id, :org, :n, :drv, :fid, :link, :state)"
                ),
                {
                    "id": collection_id,
                    "org": org_id,
                    "n": name,
                    "drv": _DRIVE_ID if drive_folder_id is not None else None,
                    "fid": drive_folder_id,
                    "link": (
                        f"https://drive.google.com/drive/folders/{drive_folder_id}"
                        if drive_folder_id is not None
                        else None
                    ),
                    "state": "pendiente" if drive_folder_id is not None else None,
                },
            )
    finally:
        await engine.dispose()


async def _seed_source(
    owner_engine_url: str,
    *,
    org_id: str,
    collection_id: str,
    source_id: str,
    name: str,
    source_type: str = "google_drive",
    status: str = "completed",
    config: dict[str, Any] | None = None,
) -> None:
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await _set_org(conn, org_id)
            await conn.execute(
                sa.text(
                    "INSERT INTO sources (id, org_id, collection_id, name, source_type, status, "
                    "config) VALUES (:id, :org, :coll, :n, :st, :status, CAST(:cfg AS jsonb))"
                ),
                {
                    "id": source_id,
                    "org": org_id,
                    "coll": collection_id,
                    "n": name,
                    "st": source_type,
                    "status": status,
                    "cfg": json.dumps(config or {"type": source_type}),
                },
            )
    finally:
        await engine.dispose()


class _ScopedReader:
    """An identity whose resolved scope is EXACTLY the collection under test.

    Overriding the resolver is not a shortcut: ``get_current_claims`` otherwise
    builds ``PostgresIdentityAdapter`` from the PRODUCTION settings DSN
    (``mobeats-kb-postgres-rw``), so every request would try to reach a host that
    does not exist from a developer machine. Task 4.1 is about the sync state,
    not about identity resolution, which has its own suite.

    Both resolution entry points are implemented because which one runs depends
    on ``session_auth_enabled``, and a double that covered only one would make
    this file's result depend on a setting it does not control.
    """

    def __init__(self, *, user_id: str, org_id: str, collection_id: str) -> None:
        self._user_id = user_id
        self._org_id = org_id
        self._collection_id = collection_id

    def _identity(self) -> ResolvedIdentity:
        return ResolvedIdentity(
            user_id=self._user_id,
            org_id=self._org_id,
            status="active",
            email="drive-sync-status@test.invalid",
            display_name="Drive Sync Status Reader",
            # The Admin subject: the sources listing and the sync log are
            # Admin-only (admin-acceso-completo-y-shell, api-endpoints
            # §la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin).
            access=AccessProfile(is_admin=True, collection_ids=(self._collection_id,)),
        )

    async def resolve(
        self, *, email: str, sub: str, iat: int | None, raw: dict[str, Any] | None = None
    ) -> ResolvedIdentity:
        del email, sub, iat, raw
        return self._identity()

    async def resolve_by_user_id(self, *, user_id: str, iat: int | None) -> ResolvedIdentity:
        del user_id, iat
        return self._identity()


def _make_client(app_engine_url: str, *, org_id: str, collection_id: str) -> tuple[TestClient, Any]:
    """A client built AFTER the run, with its own engine and sessionmaker.

    Nothing of the sync run survives into this object: it is a fresh process-side
    reader, which is the whole point of the "client disconnected" scenario.
    """
    from mobeats_kb.api.main import app

    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    sm = async_sessionmaker(engine, expire_on_commit=False)
    user_id = str(uuid.uuid4())
    claims = make_claims(org_id, (collection_id,), sub=user_id)
    app.dependency_overrides[get_auth_port] = lambda: make_auth_override(claims)
    app.dependency_overrides[get_identity_resolver] = lambda: _ScopedReader(
        user_id=user_id, org_id=org_id, collection_id=collection_id
    )
    app.dependency_overrides[get_rbac_service] = lambda: RbacService()
    app.dependency_overrides[get_sessionmaker] = lambda: sm
    return TestClient(app, raise_server_exceptions=False), engine


async def _close_client(engine: Any) -> None:
    from mobeats_kb.api.main import app

    app.dependency_overrides.clear()
    await engine.dispose()


# ---------------------------------------------------------------------------
# Scenario: el estado sobrevive al fin de la sesion del cliente
# ---------------------------------------------------------------------------


async def test_drive_sync_status_is_readable_from_the_backend_after_the_client_disconnects(
    app_engine_url: str,
    owner_engine_url: str,
) -> None:
    """spec drive-sync §estado-de-sync-observable-y-servido-por-el-backend.

    The run happens with NO HTTP client in existence — the engine, its repository
    and its source writer talk to Postgres directly, exactly as the cron does.
    The client is built afterwards and asks the backend. If any part of the state
    lived in a response, a callback or a session, this read would come back empty
    or stale, and that is the failure the requirement names.
    """
    from mobeats_kb.application.use_cases.sync_drive_corpus import SyncDriveCorpusUseCase

    org_id = str(uuid.uuid4())
    collection_id = str(uuid.uuid4())
    await _seed_linked_collection(
        owner_engine_url,
        org_id=org_id,
        collection_id=collection_id,
        name="Confidencial",
        drive_folder_id=_LINKED_FOLDER,
    )

    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    repository = PostgresDriveSyncRepository(engine)
    writer = PostgresDriveSourceWriter(engine, org_id=org_id)
    drive = FakeDrive(
        files={
            _LINKED_FOLDER: folder(_LINKED_FOLDER, "Confidencial"),
            "file-acta": doc("file-acta", "acta.docx", parent=_LINKED_FOLDER),
        },
        pages=[
            ChangePage(
                changes=(DriveChange(file_id="file-acta", removed=False),),
                new_start_page_token="t1",
            )
        ],
        content={"file-acta": b"bytes del acta"},
    )
    queue = FakeQueue()
    use_case = SyncDriveCorpusUseCase(
        drive=drive,
        repository=repository,
        source_writer=writer,
        queue=queue,
        search=FakeSearch(),
        storage=FakeStorage(),
        # La bitacora NO es lo que este test fija, pero el motor la exige sin
        # default: un no-op por omision seria una via de olvido silencioso (D9).
        event_log=FakeEventLog(),
        raw_bucket=_RAW_BUCKET,
        max_bytes_for=lambda _ct: NO_SIZE_CEILING,
    )
    await repository.create_cursor_if_absent(org_id, _DRIVE_ID, "t0")

    result = await use_case.run(org_id, _DRIVE_ID)
    await engine.dispose()

    assert result.drained == 1, f"the drain must record the file's intention, got {result}"
    assert result.dispatched == 1, f"the dispatch must materialize the file, got {result}"
    assert len(queue.enqueued) == 1, "the ingest job is what the client never sees happening"

    # --- the client shows up only NOW -------------------------------------- #
    client, client_engine = _make_client(app_engine_url, org_id=org_id, collection_id=collection_id)
    try:
        resp = client.get(f"/collections/{collection_id}/sources", headers=_BEARER)
    finally:
        await _close_client(client_engine)

    assert resp.status_code == 200, resp.text
    sources = resp.json()["sources"]
    assert len(sources) == 1, f"expected the source the run created, got {sources}"
    published = sources[0]
    assert published["sync_status"] == "synced", (
        "the run finished with the client disconnected and the backend still has to "
        f"report its result, got {published['sync_status']!r}"
    )
    assert published["name"] == "acta.docx"
    # The stored path keeps `Confidencial/`; the response MUST NOT (D19).
    assert published["relative_path"] == "acta.docx", (
        f"the first segment is the sensitivity folder and never ships, got "
        f"{published['relative_path']!r}"
    )


# ---------------------------------------------------------------------------
# Scenario: los cinco estados son distinguibles
# ---------------------------------------------------------------------------

#: internal `drive_file_state.state` + `sources.status` -> the published value
#: the endpoint must report. The FIVE the spec norms textually, one row each.
_FIVE_NORMED_CASES: tuple[tuple[str, str, str, str], ...] = (
    ("pendiente.docx", "pending", "queued", "pending"),
    ("sincronizada.docx", "ingested", "completed", "synced"),
    ("movida.docx", "suspended", "completed", "suspended_by_move"),
    ("sin-acceso.docx", "access_lost", "completed", "access_lost"),
    ("fallida.docx", "ingested", "failed", "ingestion_error"),
)


async def test_drive_sync_status_distinguishes_the_five_normed_states(
    app_engine_url: str,
    owner_engine_url: str,
) -> None:
    """spec drive-sync: the five normed situations report five DISTINCT values.

    Five files, five rows in ``drive_file_state``, one endpoint read. The
    assertion is on the SET as much as on each member: a projection that
    collapsed two situations onto one value would still satisfy five individual
    equality checks written one at a time, and would be exactly the defect C1
    documented for ``removed_in_drive`` vs ``suspended_by_move``.

    ``ingestion_error`` is the one case that is NOT a ``drive_file_state.state``:
    it is ``sources.status='failed'`` on a file the engine did ingest, and the
    projection's precedence rule is what turns it into a distinct published
    value instead of ``synced`` (tasks §0.1 note 2).
    """
    org_id = str(uuid.uuid4())
    collection_id = str(uuid.uuid4())
    await _seed_linked_collection(
        owner_engine_url,
        org_id=org_id,
        collection_id=collection_id,
        name="Confidencial cinco estados",
        drive_folder_id=_LINKED_FOLDER,
    )

    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    repository = PostgresDriveSyncRepository(engine)
    for index, (name, file_state, source_status, _expected) in enumerate(_FIVE_NORMED_CASES):
        source_id = str(uuid.uuid4())
        await _seed_source(
            owner_engine_url,
            org_id=org_id,
            collection_id=collection_id,
            source_id=source_id,
            name=name,
            status=source_status,
        )
        await repository.upsert_file_state(
            DriveFileState(
                org_id=org_id,
                drive_id=_DRIVE_ID,
                file_id=f"file-{index}",
                collection_id=collection_id,
                state=file_state,
                relative_path=f"Confidencial/{name}",
                source_id=source_id,
                suspended_from_collection_id=(collection_id if file_state == "suspended" else None),
            )
        )
    await engine.dispose()

    client, client_engine = _make_client(app_engine_url, org_id=org_id, collection_id=collection_id)
    try:
        resp = client.get(f"/collections/{collection_id}/sources", headers=_BEARER)
    finally:
        await _close_client(client_engine)

    assert resp.status_code == 200, resp.text
    by_name = {row["name"]: row for row in resp.json()["sources"]}
    assert len(by_name) == len(_FIVE_NORMED_CASES), f"expected five sources, got {list(by_name)}"

    published = {name: by_name[name]["sync_status"] for name, _, _, _ in _FIVE_NORMED_CASES}
    expected = {name: value for name, _, _, value in _FIVE_NORMED_CASES}
    assert published == expected, f"per-state mismatch: {published} != {expected}"
    assert len(set(published.values())) == len(_FIVE_NORMED_CASES), (
        f"the five situations MUST report five distinct values, got {published}"
    )


# ---------------------------------------------------------------------------
# Correccion del review 4R — C-1: la secuencia de rollout, de punta a punta
# ---------------------------------------------------------------------------


async def test_content_linked_while_the_sync_was_off_is_dispatched_once_it_is_rescued(
    app_engine_url: str,
    owner_engine_url: str,
) -> None:
    """La carpeta que el backstop prometia recoger, y no recogia.

    El estado sembrado es EXACTAMENTE el que deja el `PUT` con
    `DRIVE_SYNC_ENABLED` apagado: identidad resuelta, `drive_sync_state =
    'pendiente'`, ningun job encolado y —lo que importa— NINGUN CURSOR. Sin
    cursor no hay corpus, asi que el barrido por `drive_sync_cursor` devuelve la
    lista vacia y el contenido preexistente de esa carpeta no se sincroniza
    jamas.

    Las dos mitades del rescate se asertan sobre la base real:

    1. la consulta nueva ENCUENTRA la carpeta (y deja de encontrarla cuando el
       listado inicial la pasa a `activa`, que es lo que evita re-listarla en
       cada tick para siempre);
    2. el contenido PREEXISTENTE —el que nunca aparece en el feed de cambios,
       porque `changes.list` solo reporta lo posterior al cursor— termina
       despachado.

    La consulta corre con el ROL DEL BARRIDO, que es el unico que la puede
    contestar: no setea GUC —a proposito— asi que con el rol de la app devuelve
    cero filas siempre, y asertar contra ella seria un test que no puede fallar.
    El alcance de la policy (por filas y por columnas) se verifica aparte, en
    `test_drive_sync_rls.py`.
    """
    from mobeats_kb.application.use_cases.sync_drive_corpus import SyncDriveCorpusUseCase

    org_id = str(uuid.uuid4())
    collection_id = str(uuid.uuid4())
    await _seed_linked_collection(
        owner_engine_url,
        org_id=org_id,
        collection_id=collection_id,
        name="Confidencial",
        drive_folder_id=_LINKED_FOLDER,
    )

    # El rol del barrido viaja NOLOGIN en produccion (D20): el test le da LOGIN
    # contra su contenedor descartable, lo que deja la asimetria explicita en vez
    # de accidental.
    bootstrap = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    async with bootstrap.begin() as conn:
        await conn.execute(
            sa.text("ALTER ROLE mobeats_drive_sync LOGIN PASSWORD 'drive_sync_dev'")  # noqa: S608
        )
    await bootstrap.dispose()
    sweep_url = owner_engine_url.replace(
        f"{_OWNER_USER}:{_OWNER_PASSWORD}@", "mobeats_drive_sync:drive_sync_dev@"
    )
    sweep_engine = create_async_engine(sweep_url, poolclass=sa.pool.NullPool)
    sweep_repository = PostgresDriveSyncRepository(sweep_engine)

    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    repository = PostgresDriveSyncRepository(engine)
    writer = PostgresDriveSourceWriter(engine, org_id=org_id)
    preexistente = doc("file-viejo", "acta-vieja.docx", parent=_LINKED_FOLDER)
    drive = FakeDrive(
        files={_LINKED_FOLDER: folder(_LINKED_FOLDER, "Confidencial"), "file-viejo": preexistente},
        # El feed NO lo reporta: `changes.list` solo trae lo posterior al cursor,
        # y este archivo ya estaba en la carpeta cuando se vinculo. Ese es el
        # agujero entero que el listado inicial existe para tapar.
        pages=[],
        children={_LINKED_FOLDER: [preexistente]},
        content={"file-viejo": b"bytes del acta vieja"},
    )
    queue = FakeQueue()
    use_case = SyncDriveCorpusUseCase(
        drive=drive,
        repository=repository,
        source_writer=writer,
        queue=queue,
        search=FakeSearch(),
        storage=FakeStorage(),
        # La bitacora NO es lo que este test fija, pero el motor la exige sin
        # default: un no-op por omision seria una via de olvido silencioso (D9).
        event_log=FakeEventLog(),
        raw_bucket=_RAW_BUCKET,
        max_bytes_for=lambda _ct: NO_SIZE_CEILING,
    )

    try:
        assert await repository.get_cursor(org_id, _DRIVE_ID) is None, (
            "setup: la secuencia de rollout deja la carpeta SIN cursor"
        )
        pendientes = await sweep_repository.list_pending_initial_syncs()
        assert (org_id, collection_id) in pendientes, (
            "sin esta consulta no hay forma de descubrir la carpeta: no tiene cursor"
        )

        initial = await use_case.run_initial_sync(org_id, collection_id)
        assert initial.listed == 1, f"el listado inicial tiene que ver el archivo viejo: {initial}"

        # El rescate ya creo el cursor, asi que el corpus entra en el barrido del
        # MISMO tick y el archivo se despacha sin esperar quince minutos mas.
        assert await repository.get_cursor(org_id, _DRIVE_ID) is not None
        result = await use_case.run(org_id, _DRIVE_ID)
        assert result.dispatched == 1, f"el contenido preexistente tiene que despacharse: {result}"
        assert [name for name, _ in queue.enqueued] == ["ingest_source"]

        despues = await sweep_repository.list_pending_initial_syncs()
        assert (org_id, collection_id) not in despues, (
            "una carpeta ya listada no vuelve como pendiente, o el cron la re-lista por siempre"
        )
    finally:
        await engine.dispose()
        await sweep_engine.dispose()
