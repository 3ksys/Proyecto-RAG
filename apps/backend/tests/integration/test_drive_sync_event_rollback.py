"""Integration: si el evento no se puede escribir, la transicion tampoco persiste.

``drive-sync-event-log``, tarea **4.7**. Spec
§``el-evento-y-la-transicion-se-escriben-en-la-misma-transaccion``, escenario
"si el evento no se puede escribir, la transicion tampoco persiste". Design
**D9**.

POR QUE ESTO NO PUEDE SER UN TEST DE UNIDAD
--------------------------------------------
El mecanismo del rechazo es el ``CHECK (code IN (...))`` de
``drive_sync_file_events``, o sea el TERCERO de los cuatro pies del vocabulario
cerrado (D2). Un doble que rechazara el codigo seria yo escribiendo el rechazo
que quiero observar; la base lo rechaza porque una migracion lo congelo.

Y es tambien la razon por la que ni el emisor ni el adapter validan el codigo
contra ``EVENT_CODES``: una validacion en Python atajaria el codigo envenenado
ANTES de la base y dejaria este pie inalcanzable para siempre.

LO QUE ESTE TEST PRUEBA, Y LO QUE NO --- LEER ANTES DE CITARLO
---------------------------------------------------------------
Prueba el ORDEN, que es lo que el spec pide hoy: **cada sede emite ANTES de
escribir su transicion**, y el emisor no tiene ``try/except``. Un ``INSERT`` de
evento que falla propaga, la escritura de estado nunca se ejecuta, y la fila
queda EXACTAMENTE como estaba.

NO prueba "la misma transaccion", y ya no hace falta que lo diga como una
carencia: el spec dejo de pedirla. Cada metodo de ``PostgresDriveSyncRepository``
y de ``PostgresDriveSyncEventLogRepository`` abre la suya con ``engine.begin()``
y no existe ninguna unidad de trabajo compartida que el motor pueda sostener;
construirla seria un refactor de quince metodos que ningun artefacto pide. La
correccion del review (U6) alineo el spec, D9, el diagrama, el puerto, el
adapter y este archivo con lo que el arbol hace.

La direccion que no queda cubierta es la contraria —un evento persistido cuya
transicion despues falla—, y es la mitad barata: ahi el log afirma de mas, no de
menos. D9 existe contra la amnesia, no contra el exceso.

COMO LEER EL RESULTADO
-----------------------
::

    KB_REQUIRE_INTEGRATION=1 uv run pytest -v \\
        tests/integration/test_drive_sync_event_rollback.py --no-cov

reportando ``N passed / 0 skipped``, o no se lee como resultado: un test de
integracion salteado es indistinguible de uno que pasa.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator, Sequence
from typing import TYPE_CHECKING

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from mobeats_kb.infrastructure.persistence.postgres.drive_sync_event_log_repository import (
    PostgresDriveSyncEventLogRepository,
)
from mobeats_kb.infrastructure.persistence.postgres.drive_sync_repository import (
    PostgresDriveSyncRepository,
)
from mobeats_kb.ports.drive_sync_event_log_port import (
    CorpusRunHealth,
    DriveSyncEvent,
    DriveSyncEventLogPort,
    DriveSyncEventPage,
    DriveSyncRun,
    EventCursor,
)
from mobeats_kb.ports.drive_sync_repository_port import DriveFileState
from tests.support.drive_sync_doubles import FakeDrive, build_use_case, doc, folder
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
DRIVE_ID = "0AFrollback"
FILE_ID = "archivo-que-no-se-mueve"
#: El camino relativo QUE YA ESTABA. Es el observable del test: si la transicion
#: persistiera, esta cadena seria reemplazada por la que produce el listado.
PATH_BEFORE = "Confidencial/version-vieja.docx"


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
    """Una org, y LOGIN para el rol de barrido, que en produccion es ``NOLOGIN``.

    Darle LOGIN contra un contenedor descartable hace explicita la asimetria con
    produccion en vez de accidental, igual que los otros dos archivos de
    integracion de esta capability.
    """
    engine = create_async_engine(pg_container.owner_url())
    async with engine.begin() as conn:
        await conn.execute(
            sa.text(f"ALTER ROLE {_SWEEP_USER} LOGIN PASSWORD '{_SWEEP_PASSWORD}'")  # noqa: S608
        )
        await conn.execute(
            sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT DO NOTHING"),
            {"id": ORG, "n": "Org rollback"},
        )
    await engine.dispose()
    return ORG


@pytest.fixture
async def app_engine(pg_container: PostgresEndpoint, seeded_org: str) -> AsyncIterator[AsyncEngine]:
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
    assert seeded_org
    engine = create_async_engine(
        pg_container.async_url(_SWEEP_USER, _SWEEP_PASSWORD), poolclass=sa.pool.NullPool
    )
    yield engine
    await engine.dispose()


@pytest.fixture
async def collection(pg_container: PostgresEndpoint, seeded_org: str) -> str:
    """Una coleccion privada de UN test, con su carpeta vinculada resuelta."""
    assert seeded_org
    collection_id = str(uuid.uuid4())
    engine = create_async_engine(pg_container.owner_url())
    async with engine.begin() as conn:
        await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG})
        await conn.execute(
            sa.text(
                "INSERT INTO collections "
                "(id, org_id, name, drive_id, drive_folder_id, drive_sync_state) "
                "VALUES (:id, :org, :n, :drive, :folder, 'pendiente')"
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


class _PoisonedEventLog(DriveSyncEventLogPort):
    """El adapter REAL, con el codigo de UN solo evento reescrito a uno invalido.

    La inyeccion va en el PUERTO y no en el emisor a proposito: el emisor
    construye la severidad con ``EVENT_SEVERITY[code]`` sobre un literal, asi
    que envenenar ahi levantaria un ``KeyError`` en Python y la base nunca veria
    nada. Envenenando aca, el ``INSERT`` sale con un codigo real de longitud
    valida y lo rechaza el ``CHECK``, que es el mecanismo que este test existe
    para ejercer.

    ENVENENAR **UN** CODIGO Y NO TODOS, Y ESO LO ENSENO UN MUTANTE QUE
    SOBREVIVIO. La primera version envenenaba todo. `run_initial_sync` emite
    `folder_listing` ANTES de listar, asi que esa primera emision reventaba y el
    listado no llegaba a correr: la fila de estado quedaba intacta porque nadie
    la habia tocado nunca, y el test pasaba con el emisor puesto DESPUES de la
    escritura — o sea que no probaba nada de lo que dice probar. Envenenando
    solo `discovered_initial`, el motor llega hasta la transicion y la pregunta
    vuelve a ser la que el escenario del spec hace.
    """

    def __init__(self, delegate: DriveSyncEventLogPort, *, poison: str | None) -> None:
        self._delegate = delegate
        self._poison = poison
        self.attempted: list[str] = []

    async def emit(self, events: Sequence[DriveSyncEvent]) -> None:
        from dataclasses import replace

        self.attempted.extend(event.code for event in events)
        await self._delegate.emit(
            [
                replace(event, code="not_a_real_code") if event.code == self._poison else event
                for event in events
            ]
        )

    async def record_run(self, run: DriveSyncRun) -> None:  # pragma: no cover - sin uso
        await self._delegate.record_run(run)

    async def list_events(
        self,
        *,
        org_id: str,
        collection_ids: Sequence[str],
        limit: int,
        before: EventCursor | None = None,
        file_id: str | None = None,
        unattributed: bool = False,
    ) -> DriveSyncEventPage:  # pragma: no cover - sin uso
        raise NotImplementedError

    async def corpus_run_health(
        self, *, org_id: str, collection_ids: Sequence[str]
    ) -> tuple[CorpusRunHealth, ...]:  # pragma: no cover - sin uso
        raise NotImplementedError

    async def corpus_failure_streak(
        self, *, org_id: str, drive_id: str
    ) -> CorpusRunHealth | None:  # pragma: no cover - sin uso
        raise NotImplementedError


async def _seed_existing_state(
    repository: PostgresDriveSyncRepository, collection_id: str
) -> DriveFileState:
    """Una fila de estado que YA existe, en ``pending`` y con un camino propio.

    Tiene que existir antes de la corrida: "queda exactamente como estaba"
    necesita un "estaba". Contra una tabla vacia, la ausencia de fila despues
    del fallo seria compatible tanto con el rollback como con un motor que
    nunca llego a escribir.
    """
    state = DriveFileState(
        org_id=ORG,
        drive_id=DRIVE_ID,
        file_id=FILE_ID,
        collection_id=collection_id,
        state="pending",
        relative_path=PATH_BEFORE,
    )
    await repository.upsert_file_state(state)
    return state


async def _count_events(
    engine: AsyncEngine, collection_id: str, *, file_id: str | None = None
) -> int:
    """Filas de bitacora de esa coleccion, opcionalmente de UN archivo.

    El filtro por archivo existe porque la corrida envenenada SI deja eventos de
    CARPETA (`folder_listing`, y el `folder_listing_failed` del camino de error):
    esos describen el listado, no la transicion del archivo. Contar todo haria
    que este assert nunca pudiera pasar y empujaria a aflojarlo.
    """
    clause = " AND file_id = :f" if file_id is not None else ""
    async with engine.begin() as conn:
        await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG})
        total = await conn.scalar(
            sa.text(
                "SELECT count(*) FROM drive_sync_file_events "  # noqa: S608
                "WHERE collection_id = CAST(:c AS uuid)" + clause
            ),
            {"c": collection_id, "f": file_id} if file_id is not None else {"c": collection_id},
        )
    return int(total or 0)


def _listing_drive(collection_id: str) -> FakeDrive:
    """Drive contesta UN hijo cuyo camino es DISTINTO del que la fila ya tiene."""
    folder_id = f"folder-{collection_id[:8]}"
    hijo = doc(FILE_ID, "version-nueva.docx", parent=folder_id)
    return FakeDrive(
        files={folder_id: folder(folder_id, "Confidencial"), FILE_ID: hijo},
        children={folder_id: [hijo]},
    )


async def test_file_event_failure_rolls_back_the_state_transition(
    app_engine: AsyncEngine, sweep_engine: AsyncEngine, collection: str
) -> None:
    """Codigo fuera del ``CHECK``: la fila de estado queda EXACTAMENTE como estaba.

    Las tres aserciones son tres cosas distintas y ninguna implica a las otras:

    1. la corrida FALLA de verdad, y falla por el ``CHECK`` —no por un error de
       setup que casualmente tambien deja la fila quieta—;
    2. la fila de estado conserva su ``relative_path`` anterior, o sea que la
       transicion no persistio;
    3. no quedo NINGUNA fila de evento para esa coleccion, o sea que tampoco
       persistio a medias.

    Mata al mutante que mueve el ``_emit`` DESPUES del ``upsert_file_state`` y al
    que envuelve el emisor en ``try/except``: los dos dejan el camino nuevo
    escrito en la fila, y la asercion 2 se pone roja.
    """
    state_repository = PostgresDriveSyncRepository(app_engine)
    antes = await _seed_existing_state(state_repository, collection)
    log = _PoisonedEventLog(
        PostgresDriveSyncEventLogRepository(sweep_engine), poison="discovered_initial"
    )

    caso = build_use_case(
        drive=_listing_drive(collection),
        repository=state_repository,
        event_log=log,
    )

    with pytest.raises(IntegrityError) as excinfo:
        await caso.run_initial_sync(ORG, collection)

    assert "drive_sync_file_events" in str(excinfo.value), (
        "el fallo tiene que venir del CHECK de la bitacora, no del setup"
    )
    assert "discovered_initial" in log.attempted, (
        "el motor tiene que haber llegado hasta la transicion del archivo; si solo "
        "emitio eventos de carpeta, la fila quedo quieta porque nadie la toco"
    )

    despues = await state_repository.get_file_state(ORG, DRIVE_ID, FILE_ID)
    assert despues is not None
    assert despues.relative_path == antes.relative_path == PATH_BEFORE, (
        "la transicion persistio pese a que su evento no: el emisor quedo despues "
        "de la escritura, o alguien lo envolvio en try/except"
    )
    assert despues.state == antes.state
    assert await _count_events(app_engine, collection, file_id=FILE_ID) == 0, (
        "no puede quedar ninguna fila de evento para ese archivo"
    )


async def test_the_same_run_writes_both_when_the_code_is_a_real_one(
    app_engine: AsyncEngine, sweep_engine: AsyncEngine, collection: str
) -> None:
    """El control del test de arriba: sin veneno, el MISMO escenario escribe los dos.

    Sin este par, "la fila no cambio" seria compatible con un escenario que
    nunca podia cambiarla —un `FakeDrive` mal armado, una coleccion sin carpeta
    resuelta— y el test de rollback estaria pasando por la razon equivocada. Es
    la misma disciplina que el repo aplica a las mutaciones: una asercion que no
    puede fallar no es cobertura.
    """
    state_repository = PostgresDriveSyncRepository(app_engine)
    await _seed_existing_state(state_repository, collection)
    log = _PoisonedEventLog(PostgresDriveSyncEventLogRepository(sweep_engine), poison=None)

    caso = build_use_case(
        drive=_listing_drive(collection),
        repository=state_repository,
        event_log=log,
    )

    resultado = await caso.run_initial_sync(ORG, collection)

    assert resultado.listed == 1
    despues = await state_repository.get_file_state(ORG, DRIVE_ID, FILE_ID)
    assert despues is not None
    assert despues.relative_path != PATH_BEFORE, "el escenario SI puede mover la fila"
    assert await _count_events(app_engine, collection) >= 1


# ---------------------------------------------------------------------------
# Correccion del review, U2 — `folder_listing` emite ANTES, contra Postgres real
# ---------------------------------------------------------------------------


async def test_a_failing_folder_listing_event_never_strands_the_folder_in_listando(
    app_engine: AsyncEngine, sweep_engine: AsyncEngine, collection: str
) -> None:
    """El mismo mecanismo del test de arriba, aplicado al evento de CARPETA.

    `listando` es un callejon sin salida: la unica escritura que restituye
    `pendiente` es el `except` del listado, y `list_pending_initial_syncs`
    filtra SOLO `pendiente`. Con el emisor despues de la escritura de estado un
    fallo del log dejaba la carpeta ahi para siempre, invisible para el rescate.

    Contra Postgres real y no con un doble porque el rechazo lo tiene que
    producir el `CHECK` de la migracion, no yo: una validacion en Python seria
    yo escribiendo el rechazo que quiero observar.

    La asercion es sobre la COLUMNA, que es lo que la consulta de rescate lee.
    """
    state_repository = PostgresDriveSyncRepository(app_engine)
    await _seed_existing_state(state_repository, collection)
    log = _PoisonedEventLog(
        PostgresDriveSyncEventLogRepository(sweep_engine), poison="folder_listing"
    )

    caso = build_use_case(
        drive=_listing_drive(collection),
        repository=state_repository,
        event_log=log,
    )

    with pytest.raises(IntegrityError) as excinfo:
        await caso.run_initial_sync(ORG, collection)

    assert "drive_sync_file_events" in str(excinfo.value), (
        "el fallo tiene que venir del CHECK de la bitacora, no del setup"
    )
    assert "folder_listing" in log.attempted, (
        "el motor tiene que haber intentado emitir el evento de carpeta"
    )

    async with app_engine.begin() as conn:
        await conn.execute(sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": ORG})
        estado = await conn.scalar(
            sa.text("SELECT drive_sync_state FROM collections WHERE id = CAST(:c AS uuid)"),
            {"c": collection},
        )
    assert estado != "listando", (
        "la carpeta quedo en `listando` con su evento sin escribir: el rescate "
        "filtra solo `pendiente`, asi que es invisible para siempre"
    )


# ---------------------------------------------------------------------------
# Correccion del review, U4 — el contador de una corrida fallida es MEDIDO
# ---------------------------------------------------------------------------


async def test_the_counter_of_a_failed_run_matches_the_rows_it_actually_wrote(
    app_engine: AsyncEngine, sweep_engine: AsyncEngine, collection: str
) -> None:
    """`events_emitted` de una corrida que levanto tiene que ser una MEDICION.

    D3 apoya en esa columna su disparador de reapertura de la retencion —"una
    sola corrida con `events_emitted > 50.000`"— y el caso alcanzable y mas caro
    es justo el que la ponia en cero: un listado que revienta a mitad **despues**
    de emitir. La tabla es append-only y sin purga, asi que la fila falsa no la
    puede corregir nadie.

    Contra Postgres real porque lo que se compara es el contador del motor con
    las FILAS que quedaron escritas. Con un doble, las dos mitades de la
    igualdad las escribiria yo.
    """
    state_repository = PostgresDriveSyncRepository(app_engine)
    await _seed_existing_state(state_repository, collection)
    log = _PoisonedEventLog(
        PostgresDriveSyncEventLogRepository(sweep_engine), poison="discovered_initial"
    )

    caso = build_use_case(
        drive=_listing_drive(collection),
        repository=state_repository,
        event_log=log,
    )

    with pytest.raises(IntegrityError):
        await caso.run_initial_sync(ORG, collection)

    filas = await _count_events(app_engine, collection)
    assert filas > 0, "el escenario TIENE que haber escrito algo antes de reventar"
    assert caso.events_emitted == filas, (
        f"el motor dice {caso.events_emitted} y la tabla tiene {filas}: el numero "
        "que la fila de resumen persiste no seria una medicion"
    )
