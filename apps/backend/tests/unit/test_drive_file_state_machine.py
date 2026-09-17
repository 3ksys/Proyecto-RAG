"""Unit: la MAQUINA DE ESTADOS del sync de Drive (clusterE, tareas 2.30-2.39).

Este archivo cubre las dos decisiones con filo de seguridad del ciclo:

1. **Desambiguar `removed` del feed** (D10/R1). `removed=True` es ambiguo por
   construccion: cubre borrado, papelera y perdida de acceso. Actuar sobre la
   rama equivocada destruye un corpus por un cambio de permisos.
2. **Suspender por movimiento** (D9/D17) y **levantar la suspension** (D26). El
   levantado es una reingesta por el camino de siempre, nunca un undelete, y
   re-resolver los ancestros contra la API es su PRECONDICION: con un
   `drive_folder_map` rancio, levantar restituye un Confidencial como Publico
   interno.

Los dobles son los mismos que usa el motor en `test_sync_drive_corpus.py`
(`tests/support/drive_sync_doubles.py`): una segunda copia seria una segunda
definicion de "asi se comporta la base", libre de divergir sin que nada lo note.
"""

from __future__ import annotations

import pytest

from mobeats_kb.application.services.drive_file_transitions import (
    ACCESS_LOST,
    GONE,
    UNDETERMINED,
    classify_removed_signal,
)
from mobeats_kb.ports.drive_port import (
    ChangePage,
    DriveAccessDenied,
    DriveChange,
    DriveCredentialError,
    DriveError,
    DriveNotFound,
    DriveUnavailable,
)
from mobeats_kb.ports.drive_sync_repository_port import DriveFileState
from mobeats_kb.ports.search_port import DEFAULT_INDEX
from tests.support.drive_sync_doubles import (
    COLLECTION,
    DRIVE,
    ORG,
    FakeDrive,
    FakeQueue,
    FakeSearch,
    FakeSourceWriter,
    FakeStorage,
    FakeSyncRepository,
    build_use_case,
    seed_cursor,
    seed_linked_folder,
)

# --------------------------------------------------------------------------- #
# 2.30 / 2.31 — desambiguacion del `removed` del feed (D10)
# --------------------------------------------------------------------------- #


def test_removed_signal_with_404_is_classified_as_gone() -> None:
    """spec `drive-sync` §retencion-r2: el 404 es la UNICA senal que habilita el corte."""
    verdict = classify_removed_signal(DriveNotFound("404 notFound"))

    assert verdict is GONE
    assert verdict.cuts_content is True
    assert verdict.next_state == "removed"


def test_removed_signal_with_403_is_classified_as_access_lost_not_deleted() -> None:
    """R1: perdimos el acceso, el archivo NO desaparecio.

    La distincion vive en el TIPO de excepcion, y esta funcion es el unico lugar
    donde ese tipo se convierte en una decision sobre el contenido.
    """
    verdict = classify_removed_signal(DriveAccessDenied("403 forbidden"))

    assert verdict is ACCESS_LOST
    assert verdict.cuts_content is False
    assert verdict.next_state == "access_lost"


def test_removed_signal_with_transient_error_stays_undetermined() -> None:
    """D10: 5xx, timeout o cuota NO son un veredicto.

    Un indeterminado no habilita NINGUNA accion sobre el contenido y no escribe
    estado: sin ese tercer valor, una caida transitoria de Drive se convierte en
    un borrado.
    """
    verdict = classify_removed_signal(DriveUnavailable("503 backendError"))

    assert verdict is UNDETERMINED
    assert verdict.cuts_content is False
    assert verdict.next_state is None
    assert verdict.defers_the_run is True


def test_a_credential_failure_is_undetermined_not_absent_content() -> None:
    """spec `drive-connector`: un fallo de credencial MUST NOT propagarse como
    ausencia de contenido. Estamos rotos nosotros, no el archivo."""
    assert classify_removed_signal(DriveCredentialError("no se pudo firmar")) is UNDETERMINED


def test_an_unclassified_drive_error_defaults_to_undetermined() -> None:
    """Fail-safe: lo que no se sabe clasificar NO habilita cortar contenido.

    El default importa tanto como las tres ramas nombradas — es el que decide
    que pasa cuando alguien agrega una excepcion nueva a `drive_port` y se
    olvida de este modulo.
    """
    assert classify_removed_signal(DriveError("algo nuevo")) is UNDETERMINED


# --------------------------------------------------------------------------- #
# 2.32 / 2.32b — que escribe cada rama, y sobre todo que NO escribe
# --------------------------------------------------------------------------- #

SOURCE_ID = "44444444-4444-4444-4444-444444444444"
RAW_KEY = f"{ORG}/{SOURCE_ID}/acuerdo.docx"


def _removed_feed(file_id: str = "f1", token: str = "t1") -> list[ChangePage]:
    """El feed dice `removed`, que es AMBIGUO: no trae veredicto ni archivo."""
    return [
        ChangePage(
            changes=(DriveChange(file_id=file_id, removed=True),),
            new_start_page_token=token,
        )
    ]


def _ingested_file(
    repository: FakeSyncRepository,
    writer: FakeSourceWriter,
    *,
    file_id: str = "f1",
    source_id: str = SOURCE_ID,
    collection_id: str = COLLECTION,
    state: str = "ingested",
    suspended_from: str | None = None,
) -> None:
    """Una fuente de Drive YA ingerida y su fila de estado, como la dejo el motor."""
    writer.add_drive(source_id, collection_id=collection_id)
    repository.file_states[(ORG, DRIVE, file_id)] = DriveFileState(
        org_id=ORG,
        drive_id=DRIVE,
        file_id=file_id,
        collection_id=collection_id,
        state=state,
        relative_path="Confidencial/acuerdo.docx",
        source_id=source_id,
        content_hash="hash-de-la-ingesta",
        suspended_from_collection_id=suspended_from,
    )


@pytest.mark.asyncio
async def test_drive_sync_soft_deletes_chunks_on_404_and_keeps_the_raw_copy() -> None:
    """spec `drive-sync` §retencion-r2: los chunks salen del retrieval, S3 queda.

    Las dos mitades importan por separado. Cortar los chunks sin purgar
    OpenSearch dejaria el documento respondiendo por BM25 —la familia de
    RISK-001—; purgar S3 convertiria una politica reversible en una perdida.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    _ingested_file(repository, writer)
    drive = FakeDrive(pages=_removed_feed())
    drive.errors["f1"] = DriveNotFound("404 notFound")
    storage = FakeStorage()
    storage.objects[RAW_KEY] = b"los bytes crudos"
    search = FakeSearch()

    await build_use_case(
        drive=drive, repository=repository, writer=writer, storage=storage, search=search
    ).run(ORG, DRIVE)

    assert writer.chunk_cuts == [SOURCE_ID]
    assert search.deleted_terms == [(DEFAULT_INDEX, "source_id", SOURCE_ID)]
    assert storage.deleted == []
    assert storage.objects[RAW_KEY] == b"los bytes crudos"


@pytest.mark.asyncio
async def test_404_writes_removed_state_without_touching_sources_status() -> None:
    """C2: el hecho de sync vive en `drive_file_state`, no en `sources.status`.

    La ingesta SI se completo; los chunks se cortaron por una decision de nivel
    sync. `completed` es el valor correcto para la columna de ingesta, y meter
    un hecho de sync adentro reintroduciria el defecto que la separacion
    Estado/Sincronizacion existe para cerrar.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    _ingested_file(repository, writer)
    drive = FakeDrive(pages=_removed_feed())
    drive.errors["f1"] = DriveNotFound("404 notFound")

    await build_use_case(drive=drive, repository=repository, writer=writer).run(ORG, DRIVE)

    assert repository.file_states[(ORG, DRIVE, "f1")].state == "removed"
    assert writer.rows[SOURCE_ID].status == "completed"
    assert writer.rows[SOURCE_ID].collection_id == COLLECTION


@pytest.mark.asyncio
async def test_drive_sync_403_deletes_nothing() -> None:
    """R1: perder el acceso NO es que el archivo desaparecio.

    Se asserta la AUSENCIA de escritura, no un status: un test que verificara
    "quedo en tal estado" pasaria igual si ademas se hubiera escrito de mas, que
    es exactamente el error que destruye un corpus por un cambio de permisos.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    _ingested_file(repository, writer)
    drive = FakeDrive(pages=_removed_feed())
    drive.errors["f1"] = DriveAccessDenied("403 forbidden")
    storage = FakeStorage()
    storage.objects[RAW_KEY] = b"los bytes crudos"
    search = FakeSearch()
    queue = FakeQueue()

    await build_use_case(
        drive=drive,
        repository=repository,
        writer=writer,
        storage=storage,
        search=search,
        queue=queue,
    ).run(ORG, DRIVE)

    assert writer.chunk_cuts == []
    assert search.deleted_terms == []
    assert storage.deleted == []
    assert queue.enqueued == []
    assert writer.rows[SOURCE_ID].status == "completed"
    assert writer.rows[SOURCE_ID].storage_key == RAW_KEY
    # El estado SI se registra: el spec exige que el archivo reporte "acceso
    # perdido", y sin esa fila `SyncStatus` no podria publicarlo nunca.
    assert repository.file_states[(ORG, DRIVE, "f1")].state == "access_lost"


@pytest.mark.asyncio
async def test_a_transient_error_writes_nothing_and_holds_the_cursor() -> None:
    """D10: un indeterminado posterga la decision — y postergarla exige NO avanzar.

    Si el cursor avanzara, la senal `removed` no volveria a aparecer nunca y
    "se decide en la corrida siguiente" seria falso: la corrida siguiente no la
    veria. El unico mecanismo que hace verdadera esa frase es dejar el cursor
    quieto, que es lo que el spec ya manda ante un fallo.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository, token="t0")
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    _ingested_file(repository, writer)
    drive = FakeDrive(pages=_removed_feed())
    drive.errors["f1"] = DriveUnavailable("503 backendError")
    search = FakeSearch()

    await build_use_case(drive=drive, repository=repository, writer=writer, search=search).run(
        ORG, DRIVE
    )

    assert writer.chunk_cuts == []
    assert search.deleted_terms == []
    assert repository.file_states[(ORG, DRIVE, "f1")].state == "ingested"
    assert repository.cursors[(ORG, DRIVE)].page_token == "t0"


@pytest.mark.asyncio
async def test_a_removed_signal_for_a_file_we_never_tracked_writes_nothing() -> None:
    """Sin fila previa no hay nada que decidir, y `files.get` ni se llama.

    Es el caso mas comun del feed en una unidad compartida grande: cambios sobre
    archivos que viven fuera de toda carpeta vinculada.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    drive = FakeDrive(pages=_removed_feed(file_id="desconocido"))
    search = FakeSearch()

    await build_use_case(drive=drive, repository=repository, writer=writer, search=search).run(
        ORG, DRIVE
    )

    assert repository.file_states == {}
    assert writer.chunk_cuts == []
    assert search.deleted_terms == []
    assert "get_file" not in drive.call_names()
