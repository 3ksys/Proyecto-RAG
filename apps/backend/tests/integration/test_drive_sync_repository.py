"""Integration tests: los dos adapters Postgres del sync de Drive, contra un Postgres real.

``PostgresDriveSyncRepository`` (cursor, mapa y estado por archivo) y, al final
del archivo, el CORTE de chunks de ``PostgresDriveSourceWriter``. Comparten el
contenedor a proposito: levantar un segundo para dos tests cuesta mas que la
separacion por archivo compra.

Why integration and not unit: every property under test IS a Postgres property.
The tenant GUC, the ``ON CONFLICT`` semantics of the cursor, and the fact that a
write without the GUC is REFUSED by ``WITH CHECK`` cannot be observed against a
fake — a fake would answer whatever the fake was written to answer.

THE SHAPE THIS REPOSITORY DOES **NOT** FOLLOW, AND WHY
------------------------------------------------------
``SQLASourceRepository`` receives a connection and lets the caller own the
transaction and the GUC, because its caller is an HTTP request that already has
both. This one owns the engine and opens ONE TRANSACTION PER ORG with
``set_config(..., true)``, because its caller is a cron with no request — the
reconciler's two-role dance (design D20, tasks 1.14).

THESE TESTS DO NOT RUN WITHOUT DOCKER::

    KB_REQUIRE_INTEGRATION=1 uv run pytest -v \\
        tests/integration/test_drive_sync_repository.py --no-cov

Strict TDD: written BEFORE the repository existed (RED -> GREEN).
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterator
from typing import TYPE_CHECKING, Any

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import create_async_engine

from mobeats_kb.infrastructure.persistence.postgres.drive_source_writer import (
    PostgresDriveSourceWriter,
)
from mobeats_kb.infrastructure.persistence.postgres.drive_sync_repository import (
    PostgresDriveSyncRepository,
)
from mobeats_kb.ports.drive_sync_repository_port import (
    CorpusLockUnavailable,
    DriveFileState,
    DriveFolderMapping,
)
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncEngine

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential
_SYNC_USER = "mobeats_drive_sync"
_SYNC_PASSWORD = "drive_sync_dev"  # noqa: S105 - throwaway test container credential

ORG_A = str(uuid.uuid4())
ORG_B = str(uuid.uuid4())
DRIVE_A = "0AFdriveA"
DRIVE_B = "0AFdriveB"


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
async def seeded(pg_container: PostgresEndpoint) -> dict[str, str]:
    """One org + one collection per tenant, and LOGIN for the sync role.

    The sync role ships ``NOLOGIN`` from the migration on purpose; granting it
    here against a throwaway container keeps the asymmetry with production
    explicit instead of accidental.
    """
    created: dict[str, str] = {}
    engine = create_async_engine(pg_container.owner_url())
    async with engine.begin() as conn:
        await conn.execute(
            sa.text(f"ALTER ROLE {_SYNC_USER} LOGIN PASSWORD '{_SYNC_PASSWORD}'")  # noqa: S608
        )
    for org_id, label in ((ORG_A, "a"), (ORG_B, "b")):
        collection_id = str(uuid.uuid4())
        source_id = str(uuid.uuid4())
        created[f"collection_{label}"] = collection_id
        created[f"source_{label}"] = source_id
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
            )
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT DO NOTHING"),
                {"id": org_id, "n": f"Org {label.upper()}"},
            )
            await conn.execute(
                sa.text("INSERT INTO collections (id, org_id, name) VALUES (:id, :org, :n)"),
                {"id": collection_id, "org": org_id, "n": f"Folder {label.upper()}"},
            )
            # A REAL source row, because `drive_file_state.source_id` carries a
            # COMPOSITE FK into `sources(id, org_id)`. A random uuid here fails
            # the constraint — which is the constraint doing its job, and is how
            # this fixture earned its existence.
            await conn.execute(
                sa.text(
                    "INSERT INTO sources (id, org_id, collection_id, name, source_type) "
                    "VALUES (:id, :org, :coll, :n, 'google_drive')"
                ),
                {"id": source_id, "org": org_id, "coll": collection_id, "n": f"acta-{label}.docx"},
            )
    await engine.dispose()
    return created


@pytest.fixture
async def app_engine(pg_container: PostgresEndpoint) -> AsyncEngine:
    engine = create_async_engine(
        pg_container.async_url(_APP_USER, _APP_PASSWORD), poolclass=sa.pool.NullPool
    )
    yield engine
    await engine.dispose()


@pytest.fixture
async def sync_engine(pg_container: PostgresEndpoint, seeded: dict[str, str]) -> AsyncEngine:
    assert seeded  # the role only has LOGIN after the seed fixture ran
    engine = create_async_engine(
        pg_container.async_url(_SYNC_USER, _SYNC_PASSWORD), poolclass=sa.pool.NullPool
    )
    yield engine
    await engine.dispose()


@pytest.fixture
def repo(app_engine: AsyncEngine) -> PostgresDriveSyncRepository:
    return PostgresDriveSyncRepository(app_engine)


async def test_create_cursor_if_absent_is_idempotent_and_keeps_the_first_token(
    repo: PostgresDriveSyncRepository, seeded: dict[str, str]
) -> None:
    """D23: the token is taken BEFORE the listing, with ``ON CONFLICT DO NOTHING``.

    The second call MUST NOT overwrite the token. Overwriting would mean a
    re-triggered initial sync silently discards every change that arrived since
    the first one — a hole in the feed, and a hole is exactly what D23 exists to
    prevent (an overlap is absorbed; a hole is never detected).
    """
    assert seeded
    created_first = await repo.create_cursor_if_absent(ORG_A, DRIVE_A, "token-1")
    created_again = await repo.create_cursor_if_absent(ORG_A, DRIVE_A, "token-2")

    assert created_first is True
    assert created_again is False

    cursor = await repo.get_cursor(ORG_A, DRIVE_A)
    assert cursor is not None
    assert cursor.page_token == "token-1"
    assert cursor.consecutive_failures == 0


async def test_advance_cursor_moves_only_the_org_it_names(
    repo: PostgresDriveSyncRepository, seeded: dict[str, str]
) -> None:
    """One transaction per org: advancing A cannot touch B.

    Both orgs deliberately hold a cursor for a DIFFERENT drive id, so the only
    thing separating them is the tenant scoping — not a coincidental id mismatch.
    """
    assert seeded
    await repo.create_cursor_if_absent(ORG_A, DRIVE_A, "a-1")
    await repo.create_cursor_if_absent(ORG_B, DRIVE_B, "b-1")

    await repo.advance_cursor(ORG_A, DRIVE_A, "a-2")

    cursor_a = await repo.get_cursor(ORG_A, DRIVE_A)
    cursor_b = await repo.get_cursor(ORG_B, DRIVE_B)
    assert cursor_a is not None
    assert cursor_b is not None
    assert cursor_a.page_token == "a-2"
    assert cursor_a.last_drained_at is not None
    assert cursor_b.page_token == "b-1"
    assert cursor_b.last_drained_at is None


async def test_list_cursors_is_cross_tenant_only_for_the_sync_role(
    repo: PostgresDriveSyncRepository,
    sync_engine: AsyncEngine,
    seeded: dict[str, str],
) -> None:
    """D20: the sweep sees every tenant's cursor and NOTHING else.

    Two engines, one repository class. The app role reads the same statement
    with no GUC and gets ZERO — that negative half is the whole point: the
    cross-tenant power comes from the ROLE's narrow policy, not from the SQL.
    """
    assert seeded
    await repo.create_cursor_if_absent(ORG_A, DRIVE_A, "a-1")
    await repo.create_cursor_if_absent(ORG_B, DRIVE_B, "b-1")

    swept = await PostgresDriveSyncRepository(sync_engine).list_cursors()
    assert {(c.org_id, c.drive_id) for c in swept} == {(ORG_A, DRIVE_A), (ORG_B, DRIVE_B)}

    assert await repo.list_cursors() == []


async def test_upsert_file_state_updates_the_same_row_instead_of_duplicating(
    repo: PostgresDriveSyncRepository, seeded: dict[str, str]
) -> None:
    """``(org, drive, file)`` is the identity — correspondence is by ``file_id``.

    A rename in Drive MUST land on the existing row, never create a second one
    (spec ``reingestion``). Asserting the state CHANGED as well as the count
    staying at one is what separates a real upsert from a silent no-op.
    """
    source_id = seeded["source_a"]
    await repo.upsert_file_state(
        DriveFileState(
            org_id=ORG_A,
            drive_id=DRIVE_A,
            file_id="file-1",
            collection_id=seeded["collection_a"],
            state="pending",
            relative_path="Confidencial/acta.docx",
        )
    )
    await repo.upsert_file_state(
        DriveFileState(
            org_id=ORG_A,
            drive_id=DRIVE_A,
            file_id="file-1",
            collection_id=seeded["collection_a"],
            state="ingested",
            relative_path="Confidencial/acta-renombrada.docx",
            content_hash="sha256:abc",
            source_id=source_id,
        )
    )

    stored = await repo.get_file_state(ORG_A, DRIVE_A, "file-1")
    assert stored is not None
    assert stored.state == "ingested"
    assert stored.content_hash == "sha256:abc"
    assert stored.relative_path == "Confidencial/acta-renombrada.docx"
    assert stored.source_id == source_id

    pending = await repo.list_pending_file_states(ORG_A, DRIVE_A, limit=10)
    assert pending == []


async def test_file_state_of_one_org_is_invisible_to_another(
    repo: PostgresDriveSyncRepository, seeded: dict[str, str]
) -> None:
    """The per-org transaction is the isolation, and it is enforced by RLS.

    Same ``file_id`` in both tenants on purpose: if the repository ever dropped
    the GUC, this test would read org B's row while looking green on identity.
    """
    await repo.upsert_file_state(
        DriveFileState(
            org_id=ORG_A,
            drive_id=DRIVE_A,
            file_id="shared-name",
            collection_id=seeded["collection_a"],
            state="ingested",
            relative_path="a.docx",
        )
    )
    await repo.upsert_file_state(
        DriveFileState(
            org_id=ORG_B,
            drive_id=DRIVE_A,
            file_id="shared-name",
            collection_id=seeded["collection_b"],
            state="suspended",
            relative_path="b.docx",
        )
    )

    from_a = await repo.get_file_state(ORG_A, DRIVE_A, "shared-name")
    from_b = await repo.get_file_state(ORG_B, DRIVE_A, "shared-name")
    assert from_a is not None
    assert from_b is not None
    assert (from_a.state, from_a.relative_path) == ("ingested", "a.docx")
    assert (from_b.state, from_b.relative_path) == ("suspended", "b.docx")


async def test_list_pending_file_states_returns_only_this_org_and_this_drive(
    repo: PostgresDriveSyncRepository, seeded: dict[str, str]
) -> None:
    """The dispatch stage (D15) reads pendings, bounded and tenant-scoped.

    Three rows are seeded that MUST NOT come back — an ingested one, another
    org's, and another drive's — so a query that forgot any one of the three
    filters fails instead of passing on a coincidence.
    """
    await repo.upsert_file_state(
        DriveFileState(
            org_id=ORG_A,
            drive_id=DRIVE_A,
            file_id="wanted",
            collection_id=seeded["collection_a"],
            state="pending",
            relative_path="w.docx",
        )
    )
    await repo.upsert_file_state(
        DriveFileState(
            org_id=ORG_A,
            drive_id=DRIVE_A,
            file_id="already-done",
            collection_id=seeded["collection_a"],
            state="ingested",
            relative_path="d.docx",
        )
    )
    await repo.upsert_file_state(
        DriveFileState(
            org_id=ORG_A,
            drive_id=DRIVE_B,
            file_id="other-drive",
            collection_id=seeded["collection_a"],
            state="pending",
            relative_path="o.docx",
        )
    )
    await repo.upsert_file_state(
        DriveFileState(
            org_id=ORG_B,
            drive_id=DRIVE_A,
            file_id="other-org",
            collection_id=seeded["collection_b"],
            state="pending",
            relative_path="x.docx",
        )
    )

    pending = await repo.list_pending_file_states(ORG_A, DRIVE_A, limit=10)

    assert [row.file_id for row in pending] == ["wanted"]


async def test_folder_mapping_roundtrip_is_scoped_to_its_org(
    repo: PostgresDriveSyncRepository, seeded: dict[str, str]
) -> None:
    """The ancestor cache resolves a folder to a collection, per tenant.

    ``parent_folder_id`` is stored because it is the edge that lets a moved
    folder invalidate its cached descendants; without it a nested file keeps
    resolving to the old sensitivity forever.
    """
    await repo.upsert_folder_mapping(
        DriveFolderMapping(
            org_id=ORG_A,
            folder_id="folder-x",
            collection_id=seeded["collection_a"],
            parent_folder_id="folder-root",
        )
    )

    mapped = await repo.get_folder_mapping(ORG_A, "folder-x")
    assert mapped is not None
    assert mapped.collection_id == seeded["collection_a"]
    assert mapped.parent_folder_id == "folder-root"

    assert await repo.get_folder_mapping(ORG_B, "folder-x") is None


async def test_invalidate_folder_subtree_removes_the_folder_and_its_descendants(
    repo: PostgresDriveSyncRepository, seeded: dict[str, str]
) -> None:
    """A moved folder invalidates the WHOLE subtree, not just its own row.

    The recursive CTE is the only piece of SQL here that a unit test literally
    cannot check: a fake would answer whatever the fake was written to answer,
    and what is being asserted is that Postgres walks the `parent_folder_id`
    edge in the right direction.
    """
    chain = (
        ("inv-root", None),
        ("inv-mid", "inv-root"),
        ("inv-leaf", "inv-mid"),
        ("inv-aparte", "inv-root"),
    )
    for folder_id, parent in chain:
        await repo.upsert_folder_mapping(
            DriveFolderMapping(
                org_id=ORG_A,
                folder_id=folder_id,
                collection_id=seeded["collection_a"],
                parent_folder_id=parent,
            )
        )
    await repo.upsert_folder_mapping(
        DriveFolderMapping(
            org_id=ORG_B,
            folder_id="inv-mid",
            collection_id=seeded["collection_b"],
            parent_folder_id="inv-root",
        )
    )

    await repo.invalidate_folder_subtree(ORG_A, "inv-mid")

    assert await repo.get_folder_mapping(ORG_A, "inv-mid") is None
    assert await repo.get_folder_mapping(ORG_A, "inv-leaf") is None, "el descendiente tambien"
    assert await repo.get_folder_mapping(ORG_A, "inv-root") is not None, "el ancestro NO"
    assert await repo.get_folder_mapping(ORG_A, "inv-aparte") is not None, "el hermano NO"
    # La invalidacion es tenant-scoped por RLS, no por un WHERE que haya que
    # acordarse de escribir: el mismo `folder_id` del otro org sobrevive.
    assert await repo.get_folder_mapping(ORG_B, "inv-mid") is not None


async def test_find_collection_for_linked_folder_reads_collections_and_is_tenant_scoped(
    repo: PostgresDriveSyncRepository, seeded: dict[str, str], app_engine: AsyncEngine
) -> None:
    """La frontera del corpus sale de `collections`, no del cache.

    Son dos preguntas distintas a proposito: el mapa dice a que collection
    resolvio una carpeta la vez pasada, esto dice que carpetas estan vinculadas
    AHORA. Colapsarlas dejaria que una entrada rancia definiera la frontera.
    """
    async with app_engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG_A}
        )
        await conn.execute(
            sa.text("UPDATE collections SET drive_folder_id = :f WHERE id = CAST(:c AS uuid)"),
            {"f": "folder-vinculada-a", "c": seeded["collection_a"]},
        )

    assert (
        await repo.find_collection_for_linked_folder(ORG_A, "folder-vinculada-a")
        == seeded["collection_a"]
    )
    assert await repo.find_collection_for_linked_folder(ORG_A, "folder-cualquiera") is None
    assert await repo.find_collection_for_linked_folder(ORG_B, "folder-vinculada-a") is None


async def test_acquire_corpus_lock_is_refused_while_another_run_holds_it(
    repo: PostgresDriveSyncRepository, seeded: dict[str, str], pg_container: PostgresEndpoint
) -> None:
    """D21: la fila del cursor ES el mutex, y tomarla es `FOR UPDATE NOWAIT`.

    NOWAIT y no una espera: los dos llamadores estan mejor enterandose rapido.
    El cron vuelve a tickear y la inicial tiene su propio presupuesto de
    reintentos con backoff (D24); bloquear aca solo convertiria un "ocupado"
    rapido en uno lento, reteniendo una conexion mientras tanto.
    """
    drive_lock = "0AFdriveLock"
    await repo.create_cursor_if_absent(ORG_A, drive_lock, "token-lock")

    otro_engine = create_async_engine(
        pg_container.async_url(_APP_USER, _APP_PASSWORD), poolclass=sa.pool.NullPool
    )
    otro = PostgresDriveSyncRepository(otro_engine)
    try:
        await repo.acquire_corpus_lock(ORG_A, drive_lock)
        with pytest.raises(CorpusLockUnavailable):
            await otro.acquire_corpus_lock(ORG_A, drive_lock)

        await repo.release_corpus_lock(ORG_A, drive_lock)

        # Soltado, el segundo entra: el lock no es un estado pegajoso.
        await otro.acquire_corpus_lock(ORG_A, drive_lock)
        await otro.release_corpus_lock(ORG_A, drive_lock)
    finally:
        await otro_engine.dispose()


async def test_acquire_corpus_lock_is_not_vacuous_before_the_cursor_row_exists(
    repo: PostgresDriveSyncRepository, seeded: dict[str, str], pg_container: PostgresEndpoint
) -> None:
    """2.42: `FOR UPDATE` sobre CERO filas TRIUNFA, y eso no es exclusion mutua.

    Es el agujero que el clúster D dejo anotado (hallazgo 26): la fila del cursor
    es el mutex, pero en la primerisima corrida de un corpus esa fila todavia no
    existe, asi que las dos corridas la "toman" y las dos siguen. Es exactamente
    la ventana de la sincronizacion inicial, o sea el unico momento en que el
    lock hace falta de verdad para no listar la misma carpeta dos veces.

    El corpus de este test NO tiene cursor a proposito: crearlo lo convertiria
    en el test que ya existe mas arriba.
    """
    drive_sin_cursor = "0AFdriveSinCursor"
    assert await repo.get_cursor(ORG_A, drive_sin_cursor) is None, (
        "la premisa del test es que la fila NO existe"
    )

    otro_engine = create_async_engine(
        pg_container.async_url(_APP_USER, _APP_PASSWORD), poolclass=sa.pool.NullPool
    )
    otro = PostgresDriveSyncRepository(otro_engine)
    try:
        await repo.acquire_corpus_lock(ORG_A, drive_sin_cursor)
        with pytest.raises(CorpusLockUnavailable):
            await otro.acquire_corpus_lock(ORG_A, drive_sin_cursor)

        await repo.release_corpus_lock(ORG_A, drive_sin_cursor)

        # Soltado, el segundo entra: sigue sin ser un estado pegajoso.
        await otro.acquire_corpus_lock(ORG_A, drive_sin_cursor)
        await otro.release_corpus_lock(ORG_A, drive_sin_cursor)
    finally:
        await otro_engine.dispose()


async def test_two_corpora_without_a_cursor_row_do_not_block_each_other(
    repo: PostgresDriveSyncRepository, seeded: dict[str, str], pg_container: PostgresEndpoint
) -> None:
    """La exclusion es POR CORPUS, tambien en la ventana en que no hay fila.

    Sin este test, un lock global sobre "el sync" pasaria el de arriba con
    nota: serializaria la sincronizacion inicial de TODOS los corpus del
    sistema y nadie se enteraria hasta tener dos tenants dandose de alta a la
    vez.
    """
    otro_engine = create_async_engine(
        pg_container.async_url(_APP_USER, _APP_PASSWORD), poolclass=sa.pool.NullPool
    )
    otro = PostgresDriveSyncRepository(otro_engine)
    try:
        await repo.acquire_corpus_lock(ORG_A, "0AFdriveSinCursorUno")
        await otro.acquire_corpus_lock(ORG_A, "0AFdriveSinCursorDos")
        await otro.release_corpus_lock(ORG_A, "0AFdriveSinCursorDos")
        await repo.release_corpus_lock(ORG_A, "0AFdriveSinCursorUno")
    finally:
        await otro_engine.dispose()


async def test_a_zombie_holder_cannot_retain_the_corpus_lock_forever(
    repo: PostgresDriveSyncRepository,
    seeded: dict[str, str],
    pg_container: PostgresEndpoint,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """2.42: el techo del que HABLA D24, puesto donde de verdad acota.

    D24 dice que "el `lock_timeout` de la transaccion de drenado impide que
    alguien lo retenga sin techo", y eso es un error de categoria: `lock_timeout`
    acota cuanto ESPERA una sentencia por un lock, nunca cuanto lo RETIENE una
    transaccion. La transaccion del lock esta *idle* durante todo el drenado
    (las llamadas a Drive van por otra conexion), asi que el unico GUC que
    describe ese riesgo es `idle_in_transaction_session_timeout`.

    El caso que acota no es el que arq ya cubre: un worker que muere por SIGKILL
    cierra el TCP y Postgres hace rollback solo. El caso es el worker que pierde
    la RED — el backend queda `idle in transaction` reteniendo la fila hasta que
    el keepalive lo coseche, que puede ser horas.

    El valor real es holgado a proposito (ver `_LOCK_HOLD_TIMEOUT_MS`); aca se
    baja a milisegundos para poder observar la cosecha sin dormir 15 minutos.
    """
    import asyncio
    import contextlib

    from mobeats_kb.infrastructure.persistence.postgres import drive_sync_repository as repo_mod

    drive_zombie = "0AFdriveZombie"
    await repo.create_cursor_if_absent(ORG_A, drive_zombie, "token-zombie")
    monkeypatch.setattr(repo_mod, "_LOCK_HOLD_TIMEOUT_MS", 300)

    otro_engine = create_async_engine(
        pg_container.async_url(_APP_USER, _APP_PASSWORD), poolclass=sa.pool.NullPool
    )
    otro = PostgresDriveSyncRepository(otro_engine)
    try:
        await repo.acquire_corpus_lock(ORG_A, drive_zombie)
        # Nadie toca esa conexion: es el worker colgado.
        await asyncio.sleep(1.5)

        # Sin el techo, esto levanta `CorpusLockUnavailable` para siempre.
        await otro.acquire_corpus_lock(ORG_A, drive_zombie)
        await otro.release_corpus_lock(ORG_A, drive_zombie)
    finally:
        # La sesion del primero ya esta muerta, asi que soltar el lock falla.
        # Es el escenario, no un defecto del test.
        with contextlib.suppress(Exception):
            await repo.release_corpus_lock(ORG_A, drive_zombie)
        await otro_engine.dispose()


async def test_get_linked_folder_of_collection_refuses_the_legacy_linked_state(
    repo: PostgresDriveSyncRepository, seeded: dict[str, str], app_engine: AsyncEngine
) -> None:
    """D13: `drive_link IS NOT NULL AND drive_id IS NULL` es *vinculado legacy*.

    Para el motor eso es lo MISMO que "sin vincular": no hay identidad de carpeta
    que listar. Devolverlo aca haria fallar la inicial sobre una carpeta cuyo
    unico problema es que nadie volvio a guardar el link, y el arreglo de eso ya
    existe (re-guardar el link).
    """
    collection_id = seeded["collection_a"]

    async with app_engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG_A}
        )
        await conn.execute(
            sa.text(
                "UPDATE collections SET drive_link = :l, drive_id = NULL, "
                "drive_folder_id = NULL WHERE id = CAST(:c AS uuid)"
            ),
            {"l": "https://drive.google.com/drive/folders/legacy", "c": collection_id},
        )

    assert await repo.get_linked_folder_of_collection(ORG_A, collection_id) is None

    async with app_engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG_A}
        )
        await conn.execute(
            sa.text(
                "UPDATE collections SET drive_id = :d, drive_folder_id = :f "
                "WHERE id = CAST(:c AS uuid)"
            ),
            {"d": DRIVE_A, "f": "folder-resuelta", "c": collection_id},
        )

    assert await repo.get_linked_folder_of_collection(ORG_A, collection_id) == (
        DRIVE_A,
        "folder-resuelta",
    )
    # RLS, no un WHERE que haya que acordarse: el otro org no la ve.
    assert await repo.get_linked_folder_of_collection(ORG_B, collection_id) is None


async def test_set_folder_sync_state_accepts_only_the_three_folder_states(
    repo: PostgresDriveSyncRepository, seeded: dict[str, str], app_engine: AsyncEngine
) -> None:
    """El CHECK de la migracion es la ultima linea: un estado inventado NO entra.

    Se verifica el rechazo ademas del camino feliz porque el conjunto cerrado es
    lo unico que impide que un typo deje una carpeta en un estado que la UI no
    sabe renderizar.
    """
    collection_id = seeded["collection_b"]

    for estado in ("pendiente", "listando", "activa"):
        await repo.set_folder_sync_state(ORG_B, collection_id, estado)
        async with app_engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG_B}
            )
            row = (
                await conn.execute(
                    sa.text("SELECT drive_sync_state FROM collections WHERE id = CAST(:c AS uuid)"),
                    {"c": collection_id},
                )
            ).fetchone()
        assert row is not None
        assert row.drive_sync_state == estado

    with pytest.raises(sa.exc.DBAPIError):
        await repo.set_folder_sync_state(ORG_B, collection_id, "sincronizando")


# --------------------------------------------------------------------------- #
# El CORTE: `PostgresDriveSourceWriter.soft_delete_source_chunks` (2.32 / 2.35)
# --------------------------------------------------------------------------- #


async def _insert_chunk(
    engine: AsyncEngine, org_id: str, collection_id: str, source_id: str, index: int
) -> str:
    chunk_id = str(uuid.uuid4())
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
        )
        await conn.execute(
            sa.text(
                "INSERT INTO chunks (id, org_id, collection_id, source_id, text, "
                "source_type, chunk_index) VALUES (CAST(:id AS uuid), CAST(:org AS uuid), "
                "CAST(:coll AS uuid), CAST(:src AS uuid), :t, 'google_drive', :i)"
            ),
            {
                "id": chunk_id,
                "org": org_id,
                "coll": collection_id,
                "src": source_id,
                "t": f"parrafo {index}",
                "i": index,
            },
        )
    return chunk_id


async def _source_row(engine: AsyncEngine, org_id: str, source_id: str) -> Any:
    async with engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
        )
        row = (
            await conn.execute(
                sa.text(
                    "SELECT status, collection_id::text AS collection_id, deleted_at, storage_key "
                    "FROM sources WHERE id = CAST(:id AS uuid)"
                ),
                {"id": source_id},
            )
        ).fetchone()
    assert row is not None
    return row


async def test_soft_delete_source_chunks_archives_them_and_leaves_the_source_row_alone(
    app_engine: AsyncEngine, seeded: dict[str, str]
) -> None:
    """ADR-021 + C2 + R2 en una sola corrida contra Postgres de verdad.

    Las tres propiedades que este test fija son PROPIEDADES DE LA BASE, y ningun
    doble las puede probar: que el UPDATE no borra filas, que `sources` no se
    mueve, y que una segunda corrida archiva cero en vez de re-fechar lo que ya
    estaba archivado.
    """
    source_id = seeded["source_a"]
    collection_id = seeded["collection_a"]
    await _insert_chunk(app_engine, ORG_A, collection_id, source_id, 0)
    await _insert_chunk(app_engine, ORG_A, collection_id, source_id, 1)
    antes = await _source_row(app_engine, ORG_A, source_id)
    writer = PostgresDriveSourceWriter(app_engine, org_id=ORG_A)

    archivados = await writer.soft_delete_source_chunks(org_id=ORG_A, source_id=source_id)

    assert archivados == 2
    async with app_engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG_A}
        )
        conteos = (
            await conn.execute(
                sa.text(
                    "SELECT count(*) AS total, "
                    "count(*) FILTER (WHERE deleted_at IS NULL) AS activos "
                    "FROM chunks WHERE source_id = CAST(:s AS uuid)"
                ),
                {"s": source_id},
            )
        ).fetchone()
    assert conteos is not None
    # NUNCA un DELETE fisico: las dos filas siguen ahi, archivadas.
    assert conteos.total == 2
    assert conteos.activos == 0

    despues = await _source_row(app_engine, ORG_A, source_id)
    assert despues.status == antes.status
    assert despues.collection_id == antes.collection_id
    assert despues.deleted_at is None
    assert despues.storage_key == antes.storage_key

    # Idempotente: la segunda corrida no re-fecha nada.
    assert await writer.soft_delete_source_chunks(org_id=ORG_A, source_id=source_id) == 0


async def test_soft_delete_source_chunks_refuses_a_manual_source(
    app_engine: AsyncEngine, seeded: dict[str, str]
) -> None:
    """El motor NO puede cortar los chunks de una fuente que subio un humano.

    La guarda es `source_type = 'google_drive'`, la misma que protege el repoint
    y el rename: el spec dice que el sync opera exclusivamente sobre filas de
    origen Drive, y una ausencia en el feed no es evidencia sobre una manual.
    """
    collection_id = seeded["collection_a"]
    manual_id = str(uuid.uuid4())
    async with app_engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG_A}
        )
        await conn.execute(
            sa.text(
                "INSERT INTO sources (id, org_id, collection_id, name, source_type) "
                "VALUES (CAST(:id AS uuid), CAST(:org AS uuid), CAST(:coll AS uuid), :n, 'manual')"
            ),
            {"id": manual_id, "org": ORG_A, "coll": collection_id, "n": "subida-a-mano.pdf"},
        )
    await _insert_chunk(app_engine, ORG_A, collection_id, manual_id, 0)
    writer = PostgresDriveSourceWriter(app_engine, org_id=ORG_A)

    archivados = await writer.soft_delete_source_chunks(org_id=ORG_A, source_id=manual_id)

    assert archivados == 0
    async with app_engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG_A}
        )
        activos = (
            await conn.execute(
                sa.text(
                    "SELECT count(*) FROM chunks "
                    "WHERE source_id = CAST(:s AS uuid) AND deleted_at IS NULL"
                ),
                {"s": manual_id},
            )
        ).scalar_one()
    assert activos == 1


# ---------------------------------------------------------------------------
# drive-shared-drive-sync, task 4.1 (finding 61): el drenaje avanza su PROPIO
# cursor mientras sostiene el lock que toma esa misma fila.
# ---------------------------------------------------------------------------


async def test_advance_cursor_does_not_block_against_the_lock_this_repository_holds(
    repo: PostgresDriveSyncRepository, seeded: dict[str, str]
) -> None:
    """``_drain`` hace exactamente esto, y contra Postgres real se trababa.

    La secuencia es la del motor, no una hipotesis: ``_drain`` toma el lock del
    corpus (``SELECT ... FOR UPDATE NOWAIT`` sobre la fila del cursor), drena el
    feed y, TODAVIA con el lock tomado, llama ``advance_cursor`` — un ``UPDATE``
    de esa misma fila. Con el ``UPDATE`` en otra conexion, Postgres lo hace
    esperar al lock de la primera, que no se suelta hasta el ``finally`` de
    ``_drain``: la corrida se cuelga contra si misma hasta que
    ``idle_in_transaction_session_timeout`` (15 min) mata al tenedor.

    Ningun test lo vio antes porque todos los del motor corren contra
    ``FakeSyncRepository``, que no tiene locks: un doble sin la propiedad de la
    base no puede reproducir un interbloqueo de la base.

    ``wait_for`` y no una espera libre: una regresion tiene que FALLAR en
    segundos, no colgar la suite quince minutos. El timeout cancela la consulta
    del lado del cliente y asyncpg la cancela tambien del lado del servidor.
    """
    assert seeded
    drive_self_lock = "0AFdriveSelfLock"
    await repo.create_cursor_if_absent(ORG_A, drive_self_lock, "t0")

    await repo.acquire_corpus_lock(ORG_A, drive_self_lock)
    try:
        await asyncio.wait_for(repo.advance_cursor(ORG_A, drive_self_lock, "t1"), timeout=15)
    finally:
        await repo.release_corpus_lock(ORG_A, drive_self_lock)

    cursor = await repo.get_cursor(ORG_A, drive_self_lock)
    assert cursor is not None
    assert cursor.page_token == "t1", (
        "el avance tiene que quedar COMMITEADO al soltar el lock, no perderse con el"
    )
    assert cursor.last_drained_at is not None


async def test_create_cursor_if_absent_does_not_block_against_the_lock_this_repository_holds(
    repo: PostgresDriveSyncRepository, seeded: dict[str, str]
) -> None:
    """La OTRA escritura del cursor que el motor hace bajo el lock.

    ``_take_start_token`` (sincronizacion inicial) toma el lock, pide el token a
    Drive e inserta la fila del cursor SIN soltarlo. Se aserta junto con el
    avance porque son las dos unicas escrituras de esa fila y comparten el modo
    de falla; separarlas dejaria media propiedad sin verificar.
    """
    assert seeded
    drive_self_insert = "0AFdriveSelfInsert"
    await repo.create_cursor_if_absent(ORG_A, drive_self_insert, "primero")

    await repo.acquire_corpus_lock(ORG_A, drive_self_insert)
    try:
        inserted = await asyncio.wait_for(
            repo.create_cursor_if_absent(ORG_A, drive_self_insert, "segundo"), timeout=15
        )
    finally:
        await repo.release_corpus_lock(ORG_A, drive_self_insert)

    assert inserted is False, "la fila ya existia: el insert no puede reclamar haberla creado"
    cursor = await repo.get_cursor(ORG_A, drive_self_insert)
    assert cursor is not None
    assert cursor.page_token == "primero", "ON CONFLICT DO NOTHING conserva el primer token"


# ---------------------------------------------------------------------------
# Correccion del review 4R — C-4: `touch_file_state` y el orden que lo usa
# ---------------------------------------------------------------------------


async def test_touch_file_state_moves_the_row_to_the_back_without_changing_it(
    repo: PostgresDriveSyncRepository, seeded: dict[str, str]
) -> None:
    """El sello que cobra un veredicto INDETERMINADO, contra Postgres real.

    Las dos mitades de la propiedad se asertan juntas a proposito: que el
    `UPDATE` no toque ninguna otra columna, y que `_SELECT_PENDING` respete el
    orden que ese sello produce. Verificar solo la primera dejaria pasar un
    `ORDER BY` ausente —que es como la inanicion llegaba— y verificar solo la
    segunda dejaria pasar un upsert que pisa el estado.

    Un `drive_id` propio aisla el caso de las filas que otros tests de este
    modulo dejaron pendientes en la misma base.
    """
    drive_touch = "0AFdriveTouch"
    for file_id, path in (("primero", "1.docx"), ("segundo", "2.docx")):
        await repo.upsert_file_state(
            DriveFileState(
                org_id=ORG_A,
                drive_id=drive_touch,
                file_id=file_id,
                collection_id=seeded["collection_a"],
                state="pending",
                relative_path=path,
                content_hash="hash-original",
            )
        )
    before = await repo.list_pending_file_states(ORG_A, drive_touch, limit=10)
    assert [row.file_id for row in before] == ["primero", "segundo"], "setup: orden de insercion"

    await repo.touch_file_state(ORG_A, drive_touch, "primero")

    after = await repo.list_pending_file_states(ORG_A, drive_touch, limit=10)
    assert [row.file_id for row in after] == ["segundo", "primero"], (
        "el indeterminado pasa al fondo solo, sin contador de intentos ni migracion"
    )
    unchanged = await repo.get_file_state(ORG_A, drive_touch, "primero")
    assert unchanged is not None
    assert (unchanged.state, unchanged.relative_path, unchanged.content_hash) == (
        "pending",
        "1.docx",
        "hash-original",
    ), "refrescar el sello MUST NOT tocar ninguna otra columna"


# ---------------------------------------------------------------------------
# Correccion del review 4R — C-5: el fallo terminal sobre una fuente que existe
# ---------------------------------------------------------------------------


async def test_fail_drive_source_writes_status_and_diagnostic_on_an_existing_row(
    app_engine: AsyncEngine, seeded: dict[str, str]
) -> None:
    """El `UPDATE` que faltaba, contra Postgres real y con sus dos guardas.

    Se asertan juntas la escritura y sus dos negativas: que el diagnostico llegue
    a `config->>'error'` —la clave que la lista de fuentes ya renderiza y que D22
    limpia al recuperarse— y que una fuente MANUAL no se pueda ensuciar por esta
    via. Sin la segunda mitad, la guarda `source_type = 'google_drive'` seria
    prosa.
    """
    collection_id = seeded["collection_a"]
    drive_id = str(uuid.uuid4())
    manual_id = str(uuid.uuid4())
    async with app_engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG_A}
        )
        for source_id, source_type in ((drive_id, "google_drive"), (manual_id, "manual")):
            await conn.execute(
                sa.text(
                    "INSERT INTO sources (id, org_id, collection_id, name, source_type, status) "
                    "VALUES (CAST(:id AS uuid), CAST(:org AS uuid), CAST(:coll AS uuid), "
                    ":n, :t, 'completed')"
                ),
                {
                    "id": source_id,
                    "org": ORG_A,
                    "coll": collection_id,
                    "n": f"{source_type}.docx",
                    "t": source_type,
                },
            )
    writer = PostgresDriveSourceWriter(app_engine, org_id=ORG_A)

    assert await writer.fail_drive_source(
        org_id=ORG_A, source_id=drive_id, error="drive_fetch_failed: 413"
    )
    assert not await writer.fail_drive_source(
        org_id=ORG_A, source_id=manual_id, error="drive_fetch_failed: 413"
    ), "el motor no puede marcar failed una fuente que subio un humano"

    async with app_engine.begin() as conn:
        await conn.execute(
            sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG_A}
        )
        rows = (
            await conn.execute(
                sa.text(
                    "SELECT id::text AS id, status, config->>'error' AS error FROM sources "
                    "WHERE id = ANY(CAST(:ids AS uuid[])) ORDER BY source_type"
                ),
                {"ids": [drive_id, manual_id]},
            )
        ).fetchall()
    by_id = {row.id: row for row in rows}
    assert by_id[drive_id].status == "failed"
    assert by_id[drive_id].error == "drive_fetch_failed: 413"
    assert by_id[manual_id].status == "completed"
    assert by_id[manual_id].error is None
