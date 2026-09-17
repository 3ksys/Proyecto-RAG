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

import hashlib
from dataclasses import replace

import pytest

from mobeats_kb.application.services.drive_file_transitions import (
    ACCESS_LOST,
    GONE,
    UNDETERMINED,
    classify_removed_signal,
    hash_to_carry,
)
from mobeats_kb.ports.drive_port import (
    ChangePage,
    DriveAccessDenied,
    DriveChange,
    DriveCredentialError,
    DriveError,
    DriveFile,
    DriveNotFound,
    DriveUnavailable,
)
from mobeats_kb.ports.drive_source_writer_port import DriveSourceWriterPort
from mobeats_kb.ports.drive_sync_repository_port import DriveFileState, DriveFolderMapping
from mobeats_kb.ports.search_port import DEFAULT_INDEX
from tests.support.drive_sync_doubles import (
    COLLECTION,
    DOCX_MIME,
    DRIVE,
    LINKED_FOLDER,
    ORG,
    OTHER_COLLECTION,
    FakeDrive,
    FakeQueue,
    FakeSearch,
    FakeSourceWriter,
    FakeStorage,
    FakeSyncRepository,
    build_use_case,
    doc,
    folder,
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
#: Una tercera collection, para el caso "volvio, pero a otra carpeta".
THIRD_COLLECTION = "55555555-5555-5555-5555-555555555555"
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
    """Una fuente de Drive YA ingerida y su fila de estado, como la dejo el motor.

    La FUENTE vive donde estan sus chunks, que no es necesariamente donde apunta
    la fila de estado: una suspension mueve `drive_file_state.collection_id` al
    destino y deja `sources.collection_id` intacto (M2 esta fuera de alcance).
    Por eso, cuando la fila esta suspendida, la fuente se siembra en
    `suspended_from`. Sembrarla en el destino describiria un estado que el motor
    no puede producir, y el repoint real —guardado por `collection_id`— no
    matchearia.
    """
    writer.add_drive(source_id, collection_id=suspended_from or collection_id)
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


@pytest.mark.asyncio
async def test_a_removed_signal_whose_file_is_still_readable_is_decided_by_re_attribution() -> None:
    """La cuarta rama del diagrama 3: `files.get` contesta 200.

    `removed=True` tambien cubre "salio de esta unidad", y en ese caso el archivo
    se lee perfecto. No hay desaparicion que actuar, pero tampoco sigue estando
    en la carpeta gobernada: lo decide la re-atribucion, igual que cualquier otro
    movimiento. Sin esta rama el documento se quedaria `ingested` y respondiendo
    consultas para siempre.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    _ingested_file(repository, writer)
    drive = FakeDrive(pages=_removed_feed())
    drive.files["f1"] = doc("f1", "acuerdo.docx", parent=UNLINKED_FOLDER)
    drive.files[UNLINKED_FOLDER] = folder(UNLINKED_FOLDER, "Otra unidad")
    search = FakeSearch()

    await build_use_case(drive=drive, repository=repository, writer=writer, search=search).run(
        ORG, DRIVE
    )

    estado = repository.file_states[(ORG, DRIVE, "f1")]
    assert estado.state == "suspended"
    assert estado.suspended_from_collection_id == COLLECTION
    assert writer.chunk_cuts == [SOURCE_ID]


@pytest.mark.asyncio
async def test_a_trashed_file_leaves_the_corpus_instead_of_being_reingested() -> None:
    """Un archivo en la papelera se lee perfecto con `files.get`, y el feed lo
    reporta como `removed`. Sin mirar `trashed`, la rama de 200 lo re-atribuiria
    a la MISMA carpeta y lo volveria a ingerir: mandar algo a la papelera lo
    dejaria en el corpus, que es exactamente al reves de lo que hizo la persona.

    Se trata como el 404 —chunks fuera, copia cruda intacta— y por eso es
    reversible: sacarlo de la papelera lo devuelve al feed y se reingiere por el
    camino de siempre.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    _ingested_file(repository, writer)
    drive = FakeDrive(pages=_removed_feed())
    drive.files["f1"] = DriveFile(
        file_id="f1",
        name="acuerdo.docx",
        mime_type=DOCX_MIME,
        parents=(LINKED_FOLDER,),
        trashed=True,
    )
    drive.files[LINKED_FOLDER] = folder(LINKED_FOLDER, "Confidencial")
    storage = FakeStorage()
    storage.objects[RAW_KEY] = b"los bytes crudos"
    queue = FakeQueue()

    await build_use_case(
        drive=drive, repository=repository, writer=writer, storage=storage, queue=queue
    ).run(ORG, DRIVE)

    assert repository.file_states[(ORG, DRIVE, "f1")].state == "removed"
    assert writer.chunk_cuts == [SOURCE_ID]
    assert queue.enqueued == []
    assert storage.objects[RAW_KEY] == b"los bytes crudos"


# --------------------------------------------------------------------------- #
# 2.34 / 2.35 / 2.36 — suspension por movimiento, en las dos direcciones
# --------------------------------------------------------------------------- #

#: La carpeta vinculada de la que sale el documento en los tests de movimiento.
#: `COLLECTION` es su collection; `OTHER_COLLECTION` es la del destino.
PUBLIC_FOLDER = "folder-publico"
UNLINKED_FOLDER = "folder-sin-vincular"


def _seed_second_linked_folder(repository: FakeSyncRepository, drive: FakeDrive) -> None:
    """Una SEGUNDA carpeta vinculada, con su propia collection.

    Que sean dos collections distintas es todo el punto de D9: dos Areas son dos
    audiencias, aunque compartieran sensibilidad.
    """
    repository.linked_folders[(ORG, PUBLIC_FOLDER)] = OTHER_COLLECTION
    repository.collection_links[(ORG, OTHER_COLLECTION)] = (DRIVE, PUBLIC_FOLDER)
    drive.files[PUBLIC_FOLDER] = folder(PUBLIC_FOLDER, "Publico interno")


def _moved_feed(destination: str, token: str = "t1") -> list[ChangePage]:
    """El feed reporta el archivo con su padre NUEVO. No dice que se movio."""
    movido = doc("f1", "acuerdo.docx", parent=destination)
    return [
        ChangePage(
            changes=(DriveChange(file_id="f1", removed=False, file=movido),),
            new_start_page_token=token,
        )
    ]


@pytest.mark.asyncio
async def test_drive_sync_suspends_a_document_moved_to_a_more_restrictive_folder() -> None:
    """spec `drive-sync` §movimiento-entre-sensibilidades-suspende-el-documento.

    De `Publico interno` a `Confidencial`. Congelar la clasificacion sin
    suspender seria inseguro en esta direccion: el documento seguiria
    respondiendo consultas con su clasificacion anterior, que es la mas abierta.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    # Ingerido en la collection del `PUBLIC_FOLDER`, se mueve al `LINKED_FOLDER`
    # (Confidencial), que es el que `seed_linked_folder` vincula a COLLECTION.
    _ingested_file(repository, writer, collection_id=OTHER_COLLECTION)
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    _seed_second_linked_folder(repository, drive)
    drive.pages = _moved_feed(LINKED_FOLDER)
    search = FakeSearch()
    queue = FakeQueue()

    await build_use_case(
        drive=drive, repository=repository, writer=writer, search=search, queue=queue
    ).run(ORG, DRIVE)

    estado = repository.file_states[(ORG, DRIVE, "f1")]
    assert estado.state == "suspended"
    assert estado.suspended_from_collection_id == OTHER_COLLECTION
    assert estado.collection_id == COLLECTION
    # Los chunks salen del retrieval de inmediato, en los DOS almacenes.
    assert writer.chunk_cuts == [SOURCE_ID]
    assert search.deleted_terms == [(DEFAULT_INDEX, "source_id", SOURCE_ID)]
    # Y la fuente NO se reclasifico sola: eso seria M2, fuera de alcance.
    assert writer.rows[SOURCE_ID].collection_id == OTHER_COLLECTION
    assert writer.rows[SOURCE_ID].status == "completed"
    assert queue.enqueued == []


@pytest.mark.asyncio
async def test_drive_sync_suspends_a_document_moved_to_a_less_restrictive_folder() -> None:
    """La misma regla en la direccion contraria: `Confidencial` -> `Publico interno`.

    Es la direccion que una guarda por SENSIBILIDAD dejaria pasar, y por eso el
    criterio es "cambio de collection atribuido", no "subio de nivel".
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    _ingested_file(repository, writer, collection_id=COLLECTION)
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    _seed_second_linked_folder(repository, drive)
    drive.pages = _moved_feed(PUBLIC_FOLDER)
    search = FakeSearch()

    await build_use_case(drive=drive, repository=repository, writer=writer, search=search).run(
        ORG, DRIVE
    )

    estado = repository.file_states[(ORG, DRIVE, "f1")]
    assert estado.state == "suspended"
    assert estado.suspended_from_collection_id == COLLECTION
    assert estado.collection_id == OTHER_COLLECTION
    assert writer.chunk_cuts == [SOURCE_ID]
    assert writer.rows[SOURCE_ID].collection_id == COLLECTION


@pytest.mark.asyncio
async def test_suspension_by_move_preserves_the_raw_copy() -> None:
    """R2: la suspension es reversible, y lo que la hace reversible es la copia.

    Purgar S3 aca convertiria una decision que un humano puede deshacer moviendo
    el archivo de vuelta en una perdida definitiva.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    _ingested_file(repository, writer, collection_id=COLLECTION)
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    _seed_second_linked_folder(repository, drive)
    drive.pages = _moved_feed(PUBLIC_FOLDER)
    storage = FakeStorage()
    storage.objects[RAW_KEY] = b"los bytes crudos"

    await build_use_case(drive=drive, repository=repository, writer=writer, storage=storage).run(
        ORG, DRIVE
    )

    # El corte SI ocurrio —si no, este test pasaria por no hacer nada— y aun asi
    # la copia cruda sigue entera.
    assert writer.chunk_cuts == [SOURCE_ID]
    assert storage.deleted == []
    assert storage.objects[RAW_KEY] == b"los bytes crudos"
    assert writer.rows[SOURCE_ID].storage_key == RAW_KEY


@pytest.mark.asyncio
async def test_losing_folder_attribution_suspends_an_already_ingested_file() -> None:
    """La regla "se ignora" vale SOLO para archivos nunca trackeados.

    Sacar un documento de la carpeta gobernada y que siga respondiendo consultas
    indefinidamente es el peor de los dos errores posibles. Su contraparte —un
    archivo que nunca se trackeo y vive fuera de toda carpeta vinculada se ignora
    sin dejar estado— la fija `test_drive_sync_ignores_files_outside_any_linked_folder`.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    _ingested_file(repository, writer, collection_id=COLLECTION)
    drive = FakeDrive(
        files={
            LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial"),
            UNLINKED_FOLDER: folder(UNLINKED_FOLDER, "Borradores"),
        }
    )
    drive.pages = _moved_feed(UNLINKED_FOLDER)
    search = FakeSearch()

    await build_use_case(drive=drive, repository=repository, writer=writer, search=search).run(
        ORG, DRIVE
    )

    estado = repository.file_states[(ORG, DRIVE, "f1")]
    assert estado.state == "suspended"
    assert estado.suspended_from_collection_id == COLLECTION
    # Sin destino gobernado, la fila conserva la collection de origen: no hay
    # ninguna otra a la que apuntar, y la fuente sigue viviendo en esa.
    assert estado.collection_id == COLLECTION
    assert writer.chunk_cuts == [SOURCE_ID]
    assert search.deleted_terms == [(DEFAULT_INDEX, "source_id", SOURCE_ID)]


@pytest.mark.asyncio
async def test_a_move_before_the_first_dispatch_retargets_instead_of_suspending() -> None:
    """Una fila `pending` que nunca ingirio nada NO tiene que suspender.

    Nunca hubo chunks respondiendo, asi que no hay audiencia equivocada que
    cortar: la intencion simplemente se re-apunta a la carpeta nueva. Suspender
    aca dejaria el archivo esperando una accion humana que no hace falta.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    repository.file_states[(ORG, DRIVE, "f1")] = DriveFileState(
        org_id=ORG,
        drive_id=DRIVE,
        file_id="f1",
        collection_id=COLLECTION,
        state="pending",
        relative_path="Confidencial/acuerdo.docx",
        source_id=None,
    )
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    _seed_second_linked_folder(repository, drive)
    drive.pages = _moved_feed(PUBLIC_FOLDER)
    drive.files["f1"] = doc("f1", "acuerdo.docx", parent=PUBLIC_FOLDER)
    drive.content["f1"] = b"contenido"
    search = FakeSearch()

    await build_use_case(drive=drive, repository=repository, writer=writer, search=search).run(
        ORG, DRIVE
    )

    estado = repository.file_states[(ORG, DRIVE, "f1")]
    assert estado.collection_id == OTHER_COLLECTION
    assert estado.suspended_from_collection_id is None
    assert writer.chunk_cuts == []
    assert search.deleted_terms == []
    # Y se ingiere normalmente, en la carpeta nueva.
    assert estado.state == "ingested"


# --------------------------------------------------------------------------- #
# 2.37 / 2.38 — el levantado, y su unica precondicion
# --------------------------------------------------------------------------- #

SUBFOLDER = "folder-contratos"


@pytest.mark.asyncio
async def test_suspension_lift_re_resolves_ancestors_against_the_api_not_the_cache() -> None:
    """D26: un `drive_folder_map` rancio es la UNICA forma de sobre-exponer que existe.

    El escenario es exactamente el que describe el diseno: la subcarpeta fue
    re-parentada bajo otra sensibilidad y el mapa todavia la resuelve a la
    collection vieja. Leyendo el cache, la atribucion "coincide" con la
    collection de la que salieron los chunks y el levantado restituiria como
    Publico interno un documento que hoy vive en Confidencial.

    Por eso el test no mira que puerto se llamo: mira el RESULTADO, que es lo
    unico que distingue las dos implementaciones.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)  # LINKED_FOLDER (Confidencial) -> COLLECTION
    writer = FakeSourceWriter()
    # Los chunks se ingirieron bajo la collection PUBLICA, y la fila esta
    # suspendida esperando volver a ella.
    _ingested_file(
        repository,
        writer,
        collection_id=COLLECTION,
        state="suspended",
        suspended_from=OTHER_COLLECTION,
    )
    # El MAPA miente: dice que la subcarpeta resuelve a la collection publica y
    # que ahi termina la cadena.
    repository.folder_map[(ORG, SUBFOLDER)] = DriveFolderMapping(
        org_id=ORG,
        folder_id=SUBFOLDER,
        collection_id=OTHER_COLLECTION,
        parent_folder_id=None,
    )
    # La VERDAD: la subcarpeta cuelga de la carpeta Confidencial.
    drive = FakeDrive(
        files={
            SUBFOLDER: folder(SUBFOLDER, "Contratos", parent=LINKED_FOLDER),
            LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial"),
        }
    )
    drive.pages = _moved_feed(SUBFOLDER)
    # El archivo y sus bytes existen: si la implementacion leyera el cache,
    # levantaria y llegaria hasta el final del despacho, y lo que la atrapa es la
    # ASERCION de abajo y no un KeyError del doble.
    drive.files["f1"] = doc("f1", "acuerdo.docx", parent=SUBFOLDER)
    drive.content["f1"] = b"el acuerdo"
    queue = FakeQueue()

    await build_use_case(drive=drive, repository=repository, writer=writer, queue=queue).run(
        ORG, DRIVE
    )

    estado = repository.file_states[(ORG, DRIVE, "f1")]
    assert estado.state == "suspended"
    assert estado.suspended_from_collection_id == OTHER_COLLECTION
    assert queue.enqueued == []
    assert writer.repoint_attempts == []


@pytest.mark.asyncio
async def test_suspension_lift_reingests_through_the_ordinary_path() -> None:
    """D26: volver el archivo a su carpeta original levanta la suspension sola.

    Y lo hace como REINGESTA, no como undelete. La asercion que separa las dos
    implementaciones es la del encolado CON EL HASH INTACTO: los bytes no
    cambiaron, asi que una fila que conservara su `content_hash` caeria en la
    rama "mismo contenido, no hay nada que hacer" del despacho, quedaria
    `ingested` y dejaria el documento fuera del retrieval para siempre — sin que
    ningun estado lo diga.
    """
    contenido = b"el acuerdo, sin un byte de diferencia"
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    _ingested_file(
        repository,
        writer,
        collection_id=OTHER_COLLECTION,
        state="suspended",
        suspended_from=COLLECTION,
    )
    repository.file_states[(ORG, DRIVE, "f1")] = replace(
        repository.file_states[(ORG, DRIVE, "f1")],
        content_hash=hashlib.sha256(contenido).hexdigest(),
    )
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    drive.pages = _moved_feed(LINKED_FOLDER)
    drive.files["f1"] = doc("f1", "acuerdo.docx", parent=LINKED_FOLDER)
    drive.content["f1"] = contenido
    queue = FakeQueue()
    storage = FakeStorage()

    await build_use_case(
        drive=drive, repository=repository, writer=writer, queue=queue, storage=storage
    ).run(ORG, DRIVE)

    estado = repository.file_states[(ORG, DRIVE, "f1")]
    assert estado.state == "ingested"
    assert estado.suspended_from_collection_id is None
    assert estado.collection_id == COLLECTION
    # La reingesta va por el camino de siempre: repoint del MISMO source_id y el
    # job `ingest_source` de toda la vida, que es el que soft-deletea los chunks
    # viejos y sube la version (ADR-021).
    assert writer.repoint_attempts == [SOURCE_ID]
    assert [nombre for nombre, _ in queue.enqueued] == ["ingest_source"]
    assert queue.enqueued[0][1]["source_id"] == SOURCE_ID
    assert queue.enqueued[0][1]["project_ids"] == [COLLECTION]
    # Y la fuente sigue siendo la misma fila: no se creo una segunda.
    assert len(writer.rows) == 1


@pytest.mark.asyncio
async def test_a_suspended_file_moved_to_a_third_folder_stays_suspended() -> None:
    """Solo vuelve del lugar del que salio. Cualquier otro destino sigue siendo
    una audiencia que nadie decidio, asi que la fila espera a un humano."""
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    _ingested_file(
        repository,
        writer,
        collection_id=OTHER_COLLECTION,
        state="suspended",
        suspended_from=THIRD_COLLECTION,
    )
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    drive.pages = _moved_feed(LINKED_FOLDER)
    queue = FakeQueue()

    await build_use_case(drive=drive, repository=repository, writer=writer, queue=queue).run(
        ORG, DRIVE
    )

    estado = repository.file_states[(ORG, DRIVE, "f1")]
    assert estado.state == "suspended"
    assert estado.suspended_from_collection_id == THIRD_COLLECTION
    assert queue.enqueued == []


# --------------------------------------------------------------------------- #
# 2.39 — lo que un humano borro NO vuelve
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_tombstoned_file_is_not_resurrected_by_the_feed() -> None:
    """design §D9 regla 3, el viaje completo: un humano borra y el feed insiste.

    El archivo sigue vivo en Drive y sigue cambiando, asi que el feed lo va a
    reportar una y otra vez. Las dos mitades del test cubren las DOS defensas,
    que son independientes:

    1. La primera corrida descubre el borrado porque el repoint no matchea
       (`deleted_at IS NULL AND source_type = 'google_drive'`) y escribe
       `tombstoned` en vez de recrear la fuente.
    2. La segunda corrida no vuelve a intentarlo siquiera: sin la guarda de
       estado, cada corrida re-descargaria el archivo para terminar en el mismo
       lugar. Por eso se assertan `download_calls` y `repoint_attempts`, que es
       lo unico observable que distingue tener la guarda de no tenerla.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    # La fila de estado quedo `ingested`, pero la FUENTE ya no esta: la borro
    # una persona con el DELETE existente mientras el motor no miraba.
    repository.file_states[(ORG, DRIVE, "f1")] = DriveFileState(
        org_id=ORG,
        drive_id=DRIVE,
        file_id="f1",
        collection_id=COLLECTION,
        state="pending",
        relative_path="Confidencial/acuerdo.docx",
        source_id=SOURCE_ID,
    )
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    drive.files["f1"] = doc("f1", "acuerdo.docx")
    drive.content["f1"] = b"el acuerdo, editado despues del borrado"
    drive.pages = _moved_feed(LINKED_FOLDER)
    queue = FakeQueue()
    storage = FakeStorage()
    caso = build_use_case(
        drive=drive, repository=repository, writer=writer, queue=queue, storage=storage
    )

    await caso.run(ORG, DRIVE)

    assert repository.file_states[(ORG, DRIVE, "f1")].state == "tombstoned"
    assert writer.repoint_attempts == [SOURCE_ID]
    assert writer.rows == {}
    assert queue.enqueued == []
    assert storage.objects == {}

    # Segunda corrida, con el archivo cambiando de nuevo en Drive.
    drive.pages = _moved_feed(LINKED_FOLDER, token="t2")
    drive.content["f1"] = b"y editado otra vez"
    writer.repoint_attempts.clear()
    drive.download_calls.clear()

    await caso.run(ORG, DRIVE)

    assert repository.file_states[(ORG, DRIVE, "f1")].state == "tombstoned"
    assert writer.repoint_attempts == []
    assert drive.download_calls == []
    assert writer.rows == {}
    assert queue.enqueued == []


@pytest.mark.asyncio
async def test_a_removed_signal_on_a_tombstoned_file_decides_nothing() -> None:
    """La otra puerta al mismo estado: la rama de `removed` tampoco re-decide.

    Ni siquiera gasta el `files.get`: no hay veredicto que buscar sobre un
    archivo cuya fuente ya no existe por decision de una persona.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    repository.file_states[(ORG, DRIVE, "f1")] = DriveFileState(
        org_id=ORG,
        drive_id=DRIVE,
        file_id="f1",
        collection_id=COLLECTION,
        state="tombstoned",
        relative_path="Confidencial/acuerdo.docx",
        source_id=SOURCE_ID,
    )
    drive = FakeDrive(pages=_removed_feed())
    drive.errors["f1"] = DriveNotFound("404 notFound")
    search = FakeSearch()

    await build_use_case(drive=drive, repository=repository, writer=writer, search=search).run(
        ORG, DRIVE
    )

    assert repository.file_states[(ORG, DRIVE, "f1")].state == "tombstoned"
    assert writer.chunk_cuts == []
    assert search.deleted_terms == []
    assert "get_file" not in drive.call_names()


# --------------------------------------------------------------------------- #
# 2.33 — la purga sigue siendo EXCLUSIVAMENTE accion humana
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_drive_sync_never_invokes_the_destructive_source_delete() -> None:
    """spec `drive-sync` §retencion-r2, sobre una corrida con TODAS las senales.

    Una sola corrida mezcla las siete situaciones que el motor sabe decidir —alta,
    404, 403, indeterminado, movimiento entre carpetas, perdida de atribucion y
    tombstone— porque el requisito no es "el 404 no purga": es que NINGUNA
    combinacion llegue al borrado destructivo. El endpoint `DELETE` de
    `sources.py` sigue siendo la unica puerta, y es humana.

    Lo que se asserta es la AUSENCIA por tres vias distintas, que fallan por
    motivos distintos:

    - ningun objeto de S3 se borro (la purga de la copia cruda es lo unico
      irreversible de todo el ciclo);
    - ninguna fuente desaparecio ni cambio de `status`;
    - las trampas del doble —metodos destructivos que el puerto NO expone—
      nunca se llamaron.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    _seed_second_linked_folder(repository, drive)
    drive.files[UNLINKED_FOLDER] = folder(UNLINKED_FOLDER, "Borradores")
    storage = FakeStorage()
    search = FakeSearch()
    queue = FakeQueue()

    # Una fuente por situacion, todas con su copia cruda en el bucket.
    situaciones = {
        "f_404": ("s404", "ingested", COLLECTION, None),
        "f_403": ("s403", "ingested", COLLECTION, None),
        "f_5xx": ("s5xx", "ingested", COLLECTION, None),
        "f_movido": ("smov", "ingested", COLLECTION, None),
        "f_sin_carpeta": ("ssin", "ingested", COLLECTION, None),
        "f_tumba": ("stum", "tombstoned", COLLECTION, None),
        "f_suspendido": ("ssus", "suspended", OTHER_COLLECTION, COLLECTION),
    }
    for file_id, (source_id, state, collection_id, suspended_from) in situaciones.items():
        _ingested_file(
            repository,
            writer,
            file_id=file_id,
            source_id=source_id,
            collection_id=collection_id,
            state=state,
            suspended_from=suspended_from,
        )
        storage.objects[f"{ORG}/{source_id}/acuerdo.docx"] = b"la copia cruda"
        drive.content[file_id] = b"contenido de " + file_id.encode()

    drive.errors["f_404"] = DriveNotFound("404 notFound")
    drive.errors["f_403"] = DriveAccessDenied("403 forbidden")
    drive.errors["f_5xx"] = DriveUnavailable("503 backendError")
    drive.files["f_movido"] = doc("f_movido", "movido.docx", parent=PUBLIC_FOLDER)
    drive.files["f_sin_carpeta"] = doc("f_sin_carpeta", "afuera.docx", parent=UNLINKED_FOLDER)
    drive.files["f_tumba"] = doc("f_tumba", "borrado.docx")
    drive.files["f_suspendido"] = doc("f_suspendido", "vuelve.docx")
    drive.files["f_nuevo"] = doc("f_nuevo", "nuevo.docx")
    drive.content["f_nuevo"] = b"contenido nuevo"

    drive.pages = [
        ChangePage(
            changes=(
                DriveChange(file_id="f_404", removed=True),
                DriveChange(file_id="f_403", removed=True),
                DriveChange(file_id="f_5xx", removed=True),
                DriveChange(file_id="f_movido", removed=False, file=drive.files["f_movido"]),
                DriveChange(
                    file_id="f_sin_carpeta", removed=False, file=drive.files["f_sin_carpeta"]
                ),
                DriveChange(file_id="f_tumba", removed=False, file=drive.files["f_tumba"]),
                DriveChange(
                    file_id="f_suspendido", removed=False, file=drive.files["f_suspendido"]
                ),
                DriveChange(file_id="f_nuevo", removed=False, file=drive.files["f_nuevo"]),
                DriveChange(file_id=LINKED_FOLDER, removed=False, file=drive.files[LINKED_FOLDER]),
            ),
            new_start_page_token="t1",
        )
    ]
    filas_antes = {sid: (row.status, row.collection_id) for sid, row in writer.rows.items()}

    await build_use_case(
        drive=drive,
        repository=repository,
        writer=writer,
        storage=storage,
        search=search,
        queue=queue,
    ).run(ORG, DRIVE)

    # La corrida hizo trabajo de verdad: sin esto, "cero borrados" seria cierto
    # tambien para una corrida que no decidio nada.
    assert writer.chunk_cuts, "la corrida no ejercito ninguna rama que corte contenido"
    assert repository.file_states[(ORG, DRIVE, "f_404")].state == "removed"
    assert repository.file_states[(ORG, DRIVE, "f_movido")].state == "suspended"

    assert storage.deleted == []
    assert writer.forbidden_calls == []
    # Ninguna fila preexistente desaparecio ni se reclasifico, y la unica que se
    # sumo es el alta de `f_nuevo`. El `status` NO entra en la comparacion a
    # proposito: el levantado de `f_suspendido` es una reingesta legitima que lo
    # devuelve a `queued`, y confundir eso con un borrado haria el test inutil.
    assert set(filas_antes) <= set(writer.rows)
    for source_id, (_, collection_antes) in filas_antes.items():
        assert writer.rows[source_id].collection_id == collection_antes
        assert writer.rows[source_id].storage_key is not None
    assert len(writer.rows) == len(filas_antes) + 1


def test_the_sync_writer_port_cannot_express_a_destructive_delete() -> None:
    """La otra mitad de 2.33, y la que sobrevive a que alguien escriba codigo nuevo.

    Un test de comportamiento prueba que ESTA version del motor no borra. Este
    prueba que el puerto no tiene con que: agregar un metodo destructivo lo pone
    en rojo y obliga a la conversacion antes de que exista el primer llamador.
    `soft_delete_source_chunks` es el unico con forma de borrado y es el
    soft-delete de ADR-021 — nunca toca la fila de `sources` ni el objeto crudo.

    `fail_drive_source` se sumo en la correccion del review (C-5) y esta guarda
    hizo exactamente su trabajo: se puso en rojo y obligo a justificarlo aca. No
    es destructivo — escribe `status = 'failed'` y `config['error']` sobre una
    fila que ya existe, que es la misma escritura que `create_source(status=
    'failed')` ya podia hacer para una fuente nueva. No borra filas, no toca
    chunks y no toca el objeto crudo.

    `is_ingestion_in_flight` se sumo por C-6 y es de SOLO LECTURA: contesta si el
    job de ingesta todavia no aterrizo. No escribe nada.
    """
    assert set(DriveSourceWriterPort.__abstractmethods__) == {
        "find_active_by_name",
        "create_source",
        "fail_drive_source",
        "is_ingestion_in_flight",
        "rename_drive_source",
        "repoint_drive_source",
        "soft_delete_source_chunks",
    }


# --------------------------------------------------------------------------- #
# Correccion del review 4R — C-7: el registro de que los chunks se cortaron
# --------------------------------------------------------------------------- #

THIRD_FOLDER = "folder-tercero"


def test_the_hash_travels_only_out_of_ingested() -> None:
    """`hash_to_carry` es una LISTA BLANCA de un solo estado, no una lista negra.

    La version anterior enumeraba los estados CORTADOS (`removed`, `suspended`)
    y llevaba el hash en todos los demas. Esa forma falla en la direccion cara:
    olvidarse de un estado cortado hace que el despacho tome la rama "mismos
    bytes, nada que hacer" sobre un documento cuyos chunks ya no existen, y lo
    deja fuera del retrieval PARA SIEMPRE publicando `synced`. `access_lost` era
    exactamente ese olvido, porque se alcanza DESDE un estado cortado.

    `ingested` es el unico estado donde los chunks estan vivos con certeza, asi
    que es el unico del que el hash puede viajar. Equivocarse ahora cuesta una
    reingesta de bytes identicos, que es la direccion barata.
    """
    for previous in ("pending", "suspended", "removed", "access_lost", "tombstoned"):
        assert hash_to_carry(previous_state=previous, content_hash="h") is None, (
            f"un hash que sobrevive a `{previous}` puede saltear una reingesta necesaria"
        )
    assert hash_to_carry(previous_state="ingested", content_hash="h") == "h"
    assert hash_to_carry(previous_state="ingested", content_hash=None) is None


@pytest.mark.asyncio
async def test_a_file_that_lost_access_comes_back_into_retrieval_when_access_returns() -> None:
    """El viaje completo del defecto C-7, sin que el archivo se edite.

    La fila sale de `suspended` (chunks CORTADOS) hacia `access_lost` por un 403.
    Cuando el acceso vuelve, el feed la reporta con los MISMOS bytes exportados
    —alcanza un rename o un re-guardado, no hace falta editar nada—. Con el hash
    conservado, el despacho concluye "mismos bytes, nada que hacer", marca la
    fila `ingested` y el documento queda fuera del retrieval indefinidamente
    mientras la proyeccion publica `synced`.

    La asercion que separa las dos implementaciones es el ENCOLADO: un documento
    cuyos chunks se cortaron tiene que volver a ingerirse, no a declararse al dia.
    """
    contenido = b"el acuerdo, sin un byte de diferencia"
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    _ingested_file(repository, writer, state="access_lost")
    repository.file_states[(ORG, DRIVE, "f1")] = replace(
        repository.file_states[(ORG, DRIVE, "f1")],
        content_hash=hashlib.sha256(contenido).hexdigest(),
    )
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    drive.pages = _moved_feed(LINKED_FOLDER)
    drive.files["f1"] = doc("f1", "acuerdo.docx", parent=LINKED_FOLDER)
    drive.content["f1"] = contenido
    queue = FakeQueue()

    await build_use_case(
        drive=drive, repository=repository, writer=writer, queue=queue, storage=FakeStorage()
    ).run(ORG, DRIVE)

    assert [nombre for nombre, _ in queue.enqueued] == ["ingest_source"], (
        "los chunks estaban cortados: el documento MUST reingerirse, no declararse al dia"
    )
    assert queue.enqueued[0][1]["source_id"] == SOURCE_ID
    estado = repository.file_states[(ORG, DRIVE, "f1")]
    assert estado.state == "ingested"
    assert estado.content_hash == hashlib.sha256(contenido).hexdigest()


@pytest.mark.asyncio
async def test_a_second_suspension_keeps_the_collection_the_chunks_belong_to() -> None:
    """`suspended_from_collection_id` es el ORIGEN, y solo se escribe una vez.

    La variante de segundo orden de C-7. `_suspend` escribia
    `suspended_from = existing.collection_id`, que para una fila que YA venia
    suspendida es el DESTINO de la suspension anterior, no donde viven los
    chunks. `sources.collection_id` nunca se mueve (M2 esta fuera de alcance),
    asi que un levantado posterior repointearia contra la collection equivocada,
    el `UPDATE` no matchearia ninguna fila y el motor dejaria la fila
    `tombstoned` con un log que dice que la borro un humano.

    El camino es alcanzable sin inventar nada: suspendida -> 403 (`access_lost`,
    que conserva `suspended_from`) -> vuelve el acceso con el archivo en una
    TERCERA carpeta vinculada, que es una suspension nueva sobre una fila que ya
    traia origen.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    # Los chunks viven en COLLECTION; la fila ya se movio a OTHER_COLLECTION.
    _ingested_file(
        repository,
        writer,
        collection_id=OTHER_COLLECTION,
        state="suspended",
        suspended_from=COLLECTION,
    )
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    drive.pages = _removed_feed()
    drive.errors["f1"] = DriveAccessDenied("403 desde Drive")
    use_case = build_use_case(drive=drive, repository=repository, writer=writer)

    await use_case.run(ORG, DRIVE)

    intermedio = repository.file_states[(ORG, DRIVE, "f1")]
    assert intermedio.state == "access_lost", "setup: el 403 saca la fila de `suspended`"
    assert intermedio.suspended_from_collection_id == COLLECTION

    # Vuelve el acceso, y el archivo aparece en una TERCERA carpeta vinculada.
    drive.errors.clear()
    repository.linked_folders[(ORG, THIRD_FOLDER)] = THIRD_COLLECTION
    repository.collection_links[(ORG, THIRD_COLLECTION)] = (DRIVE, THIRD_FOLDER)
    drive.files[THIRD_FOLDER] = folder(THIRD_FOLDER, "Restringido")
    drive.pages = _moved_feed(THIRD_FOLDER, token="t2")

    await use_case.run(ORG, DRIVE)

    estado = repository.file_states[(ORG, DRIVE, "f1")]
    assert estado.state == "suspended"
    assert estado.suspended_from_collection_id == COLLECTION, (
        "el origen es donde estan los chunks, y ese dato no se pisa con el destino"
    )
    assert estado.collection_id == THIRD_COLLECTION
    assert writer.rows[SOURCE_ID].collection_id == COLLECTION, "M2 sigue fuera de alcance"


# --------------------------------------------------------------------------- #
# Correccion del review 4R — C-6: el corte se serializa contra el job en vuelo
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_a_suspension_is_deferred_while_the_ingest_job_has_not_landed() -> None:
    """La fila se marca `ingested` AL ENCOLAR, no al terminar.

    Si una suspension cae mientras el job sigue en cola, `_cut_chunks` corta
    chunks que TODAVIA NO EXISTEN; despues el job corre, los escribe y los
    indexa, y queda un documento que dice `suspended_by_move` contestando
    semantica y BM25. Ninguna delete-fence lo ve: las dos leen
    `sources.deleted_at` y el corte no escribe nada en `sources`.

    Diferir NO empeora la exposicion: el documento se queda un tick mas en la
    coleccion vieja, que es donde ya estaba. Y la decision se posterga de verdad
    porque el cursor se retiene — igual que con un veredicto indeterminado—, asi
    que la corrida siguiente vuelve a ver el cambio.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository, "t0")
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    _ingested_file(repository, writer, collection_id=OTHER_COLLECTION)
    # El job sigue en cola: la fuente esta `queued` y todavia no tiene chunks.
    writer.rows[SOURCE_ID].status = "queued"
    writer.rows[SOURCE_ID].active_chunks = False
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    _seed_second_linked_folder(repository, drive)
    drive.pages = _moved_feed(LINKED_FOLDER)
    search = FakeSearch()

    await build_use_case(drive=drive, repository=repository, writer=writer, search=search).run(
        ORG, DRIVE
    )

    estado = repository.file_states[(ORG, DRIVE, "f1")]
    assert estado.state == "ingested", "la suspension se difiere, no se escribe a medias"
    assert estado.suspended_from_collection_id is None
    assert writer.chunk_cuts == [], "cortar ahora corta chunks que el job todavia no escribio"
    assert search.deleted_terms == []
    assert repository.cursors[(ORG, DRIVE)].page_token == "t0", (
        "el cursor MUST quedarse quieto, o la decision diferida no se vuelve a ver nunca"
    )


@pytest.mark.asyncio
async def test_the_deferred_suspension_cuts_on_the_next_tick() -> None:
    """La otra mitad: diferir es POSTERGAR, no cancelar.

    Sin esta asercion, "difiere" y "se olvida" son indistinguibles — y olvidarse
    deja un documento en la coleccion equivocada para siempre, que es peor que
    el defecto original.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository, "t0")
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    _ingested_file(repository, writer, collection_id=OTHER_COLLECTION)
    writer.rows[SOURCE_ID].status = "queued"
    writer.rows[SOURCE_ID].active_chunks = False
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    _seed_second_linked_folder(repository, drive)
    drive.pages = _moved_feed(LINKED_FOLDER)
    search = FakeSearch()
    use_case = build_use_case(drive=drive, repository=repository, writer=writer, search=search)

    await use_case.run(ORG, DRIVE)

    # El job aterrizo: la fuente quedo `completed` y sus chunks existen.
    writer.rows[SOURCE_ID].status = "completed"
    writer.rows[SOURCE_ID].active_chunks = True
    drive.pages = _moved_feed(LINKED_FOLDER, token="t2")

    await use_case.run(ORG, DRIVE)

    estado = repository.file_states[(ORG, DRIVE, "f1")]
    assert estado.state == "suspended"
    assert estado.suspended_from_collection_id == OTHER_COLLECTION
    assert writer.chunk_cuts == [SOURCE_ID], "ahora si hay chunks que sacar del retrieval"
    assert search.deleted_terms == [(DEFAULT_INDEX, "source_id", SOURCE_ID)]
