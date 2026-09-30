"""Unit: las SEDES DE EMISION de la bitacora, dentro del motor de sync.

Clúster 4 de `drive-sync-event-log` (tareas 4.1-4.10). Vive en su propio archivo
y no dentro de `test_sync_drive_corpus.py` por la misma razon por la que el
clusterE extrajo `test_drive_file_state_machine.py`: son 25 codigos en 27 sedes,
y meterlos en un archivo de 1.579 lineas haria irrevisable tanto este diff como
el siguiente que toque cualquiera de los dos.

QUE SE FIJA ACA Y QUE NO
-------------------------
Aca se fija QUE codigo sale de QUE rama, con que severidad y con que claves de
payload. Lo que NO se puede ver con un doble —que el `INSERT` del evento y la
transicion de estado compartan suerte— es integracion, y vive en
`tests/integration/test_drive_sync_event_rollback.py` (tarea 4.7): un doble que
no falla nunca no puede mostrar que un fallo aborta algo.

EL DOBLE ES UN VERIFICADOR, NO UN GRABADOR
-------------------------------------------
`FakeEventLog.emit` levanta si la severidad no es la que declara
`EVENT_SEVERITY` o si el payload lleva una clave que `EVENT_PAYLOAD_KEYS` no
declara para ese codigo. Es deliberado: `ports/` esta debajo de `application/`
en el contrato de capas y no puede derivar la severidad, y el emisor NO DEBE
rechazar un codigo desconocido porque eso dejaria inalcanzable el `CHECK` de la
tabla —que es el mecanismo de la tarea 4.7—. O sea que las 27 sedes escriben la
severidad leyendo el mapa y NADA en produccion las obliga. El borde por donde
pasan todos los eventos de todos los tests del motor, si.
"""

from __future__ import annotations

import hashlib
import inspect
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from mobeats_kb.application.services import drive_file_transitions
from mobeats_kb.application.services.drive_sync_events import (
    EVENT_PAYLOAD_KEYS,
    EVENT_SEVERITY,
    FILE_EVENT_CODES,
    REMOVAL_DIAGNOSTICS,
)
from mobeats_kb.ports.drive_port import (
    ChangePage,
    DriveAccessDenied,
    DriveChange,
    DriveExportTooLarge,
    DriveFile,
    DriveNotFound,
    DriveUnavailable,
)
from mobeats_kb.ports.drive_sync_repository_port import DriveFileState
from tests.support.drive_sync_doubles import (
    COLLECTION,
    DOCX_MIME,
    DRIVE,
    LINKED_FOLDER,
    ORG,
    OTHER_COLLECTION,
    FakeDrive,
    FakeEventLog,
    FakeQueue,
    FakeSearch,
    FakeSourceWriter,
    FakeSyncRepository,
    build_use_case,
    doc,
    folder,
    seed_cursor,
    seed_linked_folder,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

GOOGLE_DOC_MIME = "application/vnd.google-apps.document"
GOOGLE_DRAWING_MIME = "application/vnd.google-apps.drawing"


def _feed_for(*files: DriveFile, token: str = "t1") -> list[ChangePage]:
    return [
        ChangePage(
            changes=tuple(
                DriveChange(file_id=file.file_id, removed=False, file=file) for file in files
            ),
            new_start_page_token=token,
        )
    ]


def _seed_pending(
    repository: FakeSyncRepository,
    drive: FakeDrive,
    file: DriveFile,
    *,
    source_id: str | None = None,
    state_name: str | None = None,
) -> None:
    """Una fila ya drenada, esperando despacho.

    `state_name` da a la fila un nombre DISTINTO del de Drive (un renombre que
    el motor todavia no vio): sin eso, una sede que toma el nombre del estado en
    vez del archivo de Drive emite el mismo texto y ningun test la distingue.
    """
    drive.files[file.file_id] = file
    repository.file_states[(ORG, DRIVE, file.file_id)] = DriveFileState(
        org_id=ORG,
        drive_id=DRIVE,
        file_id=file.file_id,
        collection_id=COLLECTION,
        state="pending",
        relative_path=f"Confidencial/{state_name or file.name}",
        source_id=source_id,
    )


# --------------------------------------------------------------------------- #
# 4.2 — los tres fallos terminales, tres codigos distintos
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_each_terminal_failure_branch_emits_its_own_event_code() -> None:
    """spec `drive-sync-event-log` §vocabulario-cerrado (familia Fallo terminal).

    Las tres ramas terminales de `_dispatch_one` —`_fail_drive_fetch`,
    `_fail_unsupported` y `_fail_too_large`— escriben todas la MISMA fila de
    estado (`ingested` con `export_mime=None`) y todas dejan la fuente `failed`.
    Desde afuera son indistinguibles, y hoy la unica diferencia esta en un
    `logger.warning` que nadie puede consultar.

    Tres codigos DISTINTOS es lo que hace observable la diferencia, y por eso
    el assert es sobre el conjunto entero y no sobre cada uno por separado: el
    mutante que importa es el que devuelve el mismo codigo en dos ramas, y un
    assert por rama lo dejaria vivo.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})

    # (1) Drive se niega a exportar: fallo de fetch terminal.
    exportable = doc("f-fetch", "acta.gdoc", mime=GOOGLE_DOC_MIME)
    _seed_pending(repository, drive, exportable)
    drive.export_errors["f-fetch"] = DriveExportTooLarge("export refused")

    # (2) Un nativo sin export registrado: `export_unsupported`.
    sin_export = doc("f-native", "diagrama", mime=GOOGLE_DRAWING_MIME)
    _seed_pending(repository, drive, sin_export)

    # (3) Un binario por encima del techo: `too_large`.
    grande = DriveFile(
        file_id="f-big",
        name="dataset.pdf",
        mime_type="application/pdf",
        parents=(LINKED_FOLDER,),
        size=40 * 1024 * 1024,
    )
    _seed_pending(repository, drive, grande)
    drive.content["f-big"] = b"x" * 10

    log = FakeEventLog()
    await build_use_case(
        drive=drive,
        repository=repository,
        writer=FakeSourceWriter(),
        event_log=log,
        max_bytes_for=lambda _ct: 26 * 1024 * 1024,
    ).run(ORG, DRIVE)

    terminales = {
        event.file_id: event.code
        for event in log.events
        if event.code in {"fetch_failed", "export_unsupported", "too_large"}
    }
    assert terminales == {
        "f-fetch": "fetch_failed",
        "f-native": "export_unsupported",
        "f-big": "too_large",
    }
    assert len(set(terminales.values())) == 3, "dos ramas con el mismo codigo son una rama"


@pytest.mark.asyncio
async def test_terminal_failure_events_carry_the_severity_the_vocabulary_declares() -> None:
    """Los tres son `error`, y el que lo decide es `EVENT_SEVERITY`, no la sede.

    Triangulacion del test de arriba: aquel fija QUE codigo sale de cada rama,
    este fija que la severidad se LEE del mapa. Sin el, una sede que escribiera
    `severity="info"` a mano pasaria el primero entero.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    sin_export = doc("f-native", "diagrama", mime=GOOGLE_DRAWING_MIME)
    _seed_pending(repository, drive, sin_export)

    log = FakeEventLog()
    await build_use_case(
        drive=drive, repository=repository, writer=FakeSourceWriter(), event_log=log
    ).run(ORG, DRIVE)

    (evento,) = log.of("export_unsupported")
    assert evento.severity == EVENT_SEVERITY["export_unsupported"] == "error"
    assert set(evento.payload) <= EVENT_PAYLOAD_KEYS["export_unsupported"]
    assert evento.payload["mime_type"] == GOOGLE_DRAWING_MIME


# --------------------------------------------------------------------------- #
# 4.3 — el archivo sin atribucion, que hoy no deja NINGUNA traza
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_unattributed_file_emits_its_own_event() -> None:
    """spec `drive-sync-event-log` §un-archivo-sin-atribucion-deja-traza.

    Hoy `_record_intention` retorna `False` sin escribir estado, sin loggear y
    sin fallar: el archivo desaparece y NADIE puede saberlo. Que el caso "no es
    un error" no puede seguir significando "no es observable".

    Las dos mitades del escenario se asertan juntas a proposito: emitir el
    evento Y seguir sin escribir fila de estado. Un emisor que de paso escribiera
    estado convertiria un archivo ajeno al corpus en uno pendiente de despacho,
    que es peor que el agujero que se esta tapando.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    huerfano = doc("huerfano", "ajeno.docx", parent="folder-ajena")
    drive = FakeDrive(
        files={
            "huerfano": huerfano,
            "folder-ajena": folder("folder-ajena", "Ajena"),
            LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial"),
        },
        pages=_feed_for(huerfano),
    )

    log = FakeEventLog()
    await build_use_case(drive=drive, repository=repository, event_log=log).run(ORG, DRIVE)

    (evento,) = log.of("unattributed")
    assert evento.severity == "warning", "el agujero silencioso no puede volver como info"
    assert evento.collection_id is None, "no hay coleccion: ese ES el hecho"
    assert evento.file_id == "huerfano"
    assert evento.payload["file_name"] == "ajeno.docx"
    assert (ORG, DRIVE, "huerfano") not in repository.file_states, (
        "emitir no puede convertirlo en pendiente de despacho"
    )


# --------------------------------------------------------------------------- #
# Andamiaje de las familias Gobierno y Chunks
# --------------------------------------------------------------------------- #

SOURCE_ID = "44444444-4444-4444-4444-444444444444"
PUBLIC_FOLDER = "folder-publico"


def _ingested(
    repository: FakeSyncRepository,
    writer: FakeSourceWriter,
    *,
    file_id: str = "f1",
    collection_id: str = COLLECTION,
    state: str = "ingested",
    suspended_from: str | None = None,
    state_name: str = "acuerdo.docx",
) -> None:
    """Una fuente de Drive ya ingerida y su fila de estado, como la dejo el motor.

    Calcado de `_ingested_file` de `test_drive_file_state_machine.py`: la FUENTE
    vive donde estan sus chunks, que cuando la fila esta suspendida NO es donde
    apunta la fila de estado.
    """
    writer.add_drive(SOURCE_ID, collection_id=suspended_from or collection_id)
    repository.file_states[(ORG, DRIVE, file_id)] = DriveFileState(
        org_id=ORG,
        drive_id=DRIVE,
        file_id=file_id,
        collection_id=collection_id,
        state=state,
        relative_path=f"Confidencial/{state_name}",
        source_id=SOURCE_ID,
        content_hash="hash-de-la-ingesta",
        suspended_from_collection_id=suspended_from,
    )


def _removed_feed(file_id: str = "f1", token: str = "t1") -> list[ChangePage]:
    """El feed dice `removed`, que es AMBIGUO: no trae veredicto ni archivo."""
    return [
        ChangePage(
            changes=(DriveChange(file_id=file_id, removed=True),),
            new_start_page_token=token,
        )
    ]


def _seed_second_folder(repository: FakeSyncRepository, drive: FakeDrive) -> None:
    repository.linked_folders[(ORG, PUBLIC_FOLDER)] = OTHER_COLLECTION
    repository.collection_links[(ORG, OTHER_COLLECTION)] = (DRIVE, PUBLIC_FOLDER)
    drive.files[PUBLIC_FOLDER] = folder(PUBLIC_FOLDER, "Publico interno")


def _moved_feed(destination: str, token: str = "t1") -> list[ChangePage]:
    """El feed reporta el archivo con su padre NUEVO. No dice que se movio."""
    return _feed_for(doc("f1", "acuerdo.docx", parent=destination), token=token)


# --------------------------------------------------------------------------- #
# 4.4 (Descubrimiento) — las cuatro sedes, incluida la DOBLE de `discovered_feed`
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_initial_discovery_emits_events_in_batches() -> None:
    """spec §retencion-sin-limite, pie 2: UN round-trip por lote, no por archivo.

    El listado inicial emite N eventos con N = tamano de la carpeta. Un emisor
    que llamara al puerto una vez por archivo convertiria la bitacora en el
    cuello de botella de la sincronizacion que describe.

    Se assertea sobre `batches` y no sobre `events`: la lista plana es identica
    con una llamada o con doscientas, o sea que un test escrito sobre ella
    pasaria con el defecto puesto.
    """
    repository = FakeSyncRepository()
    seed_linked_folder(repository)
    hijos = [doc(f"i{n}", f"doc{n}.docx") for n in range(200)]
    drive = FakeDrive(
        files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")},
        children={LINKED_FOLDER: hijos},
    )

    log = FakeEventLog()
    resultado = await build_use_case(
        drive=drive, repository=repository, event_log=log
    ).run_initial_sync(ORG, COLLECTION)

    assert resultado.listed == 200
    descubiertos = log.of("discovered_initial")
    assert len(descubiertos) == 200
    lotes = [lote for lote in log.batches if lote and lote[0].code == "discovered_initial"]
    assert len(lotes) == 1, "un round-trip por archivo es el defecto que el pie 2 prohibe"
    assert len(lotes[0]) == 200
    assert descubiertos[0].collection_id == COLLECTION
    assert descubiertos[0].payload["file_name"] == "doc0.docx"
    assert descubiertos[0].payload["mime_type"] == DOCX_MIME


@pytest.mark.asyncio
async def test_discovered_feed_is_emitted_from_both_of_its_two_call_sites() -> None:
    """tasks §0.3: `discovered_feed` tiene DOS sedes, y las dos son transiciones.

    Un archivo nuevo del feed pasa por `_record_intention`; uno que el motor ya
    trackea pasa por `_route_tracked_file`, que termina con un
    `upsert_file_state(..., state="pending")` — o sea que TAMBIEN es una
    transicion. Con una sola sede,
    `test_every_state_transition_has_its_file_event` falla por construccion.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    nuevo = doc("nuevo", "nuevo.docx")
    viejo = doc("viejo", "viejo.docx")
    writer.add_drive(SOURCE_ID, name="viejo.docx")
    repository.file_states[(ORG, DRIVE, "viejo")] = DriveFileState(
        org_id=ORG,
        drive_id=DRIVE,
        file_id="viejo",
        collection_id=COLLECTION,
        state="ingested",
        relative_path="Confidencial/viejo.docx",
        source_id=SOURCE_ID,
        content_hash="hash-viejo",
    )
    drive = FakeDrive(
        files={
            "nuevo": nuevo,
            "viejo": viejo,
            LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial"),
        },
        pages=_feed_for(nuevo, viejo),
        content={"nuevo": b"a", "viejo": b"b"},
    )

    log = FakeEventLog()
    await build_use_case(drive=drive, repository=repository, writer=writer, event_log=log).run(
        ORG, DRIVE
    )

    assert {event.file_id for event in log.of("discovered_feed")} == {"nuevo", "viejo"}


@pytest.mark.asyncio
async def test_a_tombstoned_file_in_the_feed_emits_tombstoned_skipped() -> None:
    """Que el motor IGNORE algo a proposito tambien es una decision consultable.

    Hoy esa rama solo deja un `logger.info`, y la pregunta que lleva a ella
    —por que este archivo no volvio a entrar— es exactamente la que la bitacora
    existe para contestar.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    enterrado = doc("muerto", "borrado.docx")
    repository.file_states[(ORG, DRIVE, "muerto")] = DriveFileState(
        org_id=ORG,
        drive_id=DRIVE,
        file_id="muerto",
        collection_id=COLLECTION,
        state="tombstoned",
        relative_path="Confidencial/borrado.docx",
    )
    drive = FakeDrive(
        files={"muerto": enterrado, LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")},
        pages=_feed_for(enterrado),
    )

    log = FakeEventLog()
    await build_use_case(drive=drive, repository=repository, event_log=log).run(ORG, DRIVE)

    (evento,) = log.of("tombstoned_skipped")
    assert evento.file_id == "muerto"
    assert evento.payload["state"] == "tombstoned"


# --------------------------------------------------------------------------- #
# 4.4 (Carpeta) — las cuatro sedes del ciclo de vida del vinculo
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_the_initial_sync_emits_folder_listing_and_then_folder_active() -> None:
    """Los dos extremos del listado, en ese orden, con el conteo en el final.

    El ORDEN es la asercion: `folder_active` antes de listar diria que la
    carpeta quedo activa sin haberla recorrido, que es justo el estado que
    SFV-001 cerro para `listando`.
    """
    repository = FakeSyncRepository()
    seed_linked_folder(repository)
    drive = FakeDrive(
        files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")},
        children={LINKED_FOLDER: [doc("i0", "doc0.docx")]},
    )

    log = FakeEventLog()
    await build_use_case(drive=drive, repository=repository, event_log=log).run_initial_sync(
        ORG, COLLECTION
    )

    de_carpeta = [code for code in log.codes if code.startswith("folder_")]
    assert de_carpeta == ["folder_listing", "folder_active"]
    (activa,) = log.of("folder_active")
    assert activa.file_id is None, "un evento de carpeta no es de un archivo"
    assert activa.collection_id == COLLECTION
    assert activa.payload == {"folder_id": LINKED_FOLDER, "listed": 1}


@pytest.mark.asyncio
async def test_a_failed_listing_emits_folder_listing_failed_and_still_raises() -> None:
    """La carpeta vuelve a `pendiente`, deja su evento, y la excepcion PROPAGA.

    Las tres cosas juntas: el cron cuenta el fallo por carpeta y no aborta el
    tick, la carpeta vuelve a ser visible para el rescate, y ahora ademas queda
    el rastro de por que.
    """
    repository = FakeSyncRepository()
    seed_linked_folder(repository)
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    drive.children_errors[LINKED_FOLDER] = DriveUnavailable("503 backendError")

    log = FakeEventLog()
    with pytest.raises(DriveUnavailable):
        await build_use_case(drive=drive, repository=repository, event_log=log).run_initial_sync(
            ORG, COLLECTION
        )

    (fallo,) = log.of("folder_listing_failed")
    assert fallo.severity == "error"
    assert fallo.payload == {"folder_id": LINKED_FOLDER}
    assert repository.folder_states[(ORG, COLLECTION)] == "pendiente"
    assert log.of("folder_active") == [], "no llego a activa: afirmarlo seria mentir"


class _EventLogThatFailsOn(FakeEventLog):
    """Un emisor que LEVANTA al ver un codigo. Un doble que nunca falla no puede
    mostrar de que lado de la escritura de estado quedo el emisor."""

    def __init__(self, code: str) -> None:
        super().__init__()
        self._code = code

    async def emit(self, events):  # type: ignore[no-untyped-def]
        if any(event.code == self._code for event in events):
            raise RuntimeError(f"el log no pudo escribir {self._code}")
        await super().emit(events)


@pytest.mark.asyncio
async def test_a_failing_folder_listing_event_never_leaves_the_folder_in_listando() -> None:
    """SFV-001, reintroducido y cerrado de vuelta: `folder_listing` emite ANTES.

    `listando` es un callejon sin salida: la unica escritura que restituye
    `pendiente` es el `except` del listado, y la consulta de rescate filtra
    SOLO `pendiente`. Con el emisor despues de la escritura de estado —y `_emit`
    no tiene `try/except` por diseño— un fallo del log dejaba la carpeta en
    `listando` para siempre, invisible para el backstop: su contenido anterior
    al vinculo no se listaria nunca, que es el unico agujero que el sync inicial
    existe para cerrar.

    La asercion es que NO QUEDA ESTADO, no que quede `pendiente`: emitir primero
    significa que la escritura no llego a ocurrir.

    El razonamiento del comentario que estaba —emitir primero dejaria la carpeta
    varada— es CORRECTO para `folder_active` y `folder_listing_failed`, donde el
    estado escrito es seguro, y estaba INVERTIDO justo para `folder_listing`,
    que es el unico de los tres cuyo estado es el callejon.
    """
    repository = FakeSyncRepository()
    seed_linked_folder(repository)
    drive = FakeDrive(
        files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")},
        children={LINKED_FOLDER: [doc("i0", "doc0.docx")]},
    )

    log = _EventLogThatFailsOn("folder_listing")
    with pytest.raises(RuntimeError):
        await build_use_case(drive=drive, repository=repository, event_log=log).run_initial_sync(
            ORG, COLLECTION
        )

    assert (ORG, COLLECTION) not in repository.folder_states, (
        "un fallo del log no puede dejar la carpeta en `listando`: la consulta "
        "de rescate filtra solo `pendiente`, asi que quedaria invisible para "
        f"siempre. Quedo: {repository.folder_states.get((ORG, COLLECTION))!r}"
    )


@pytest.mark.asyncio
async def test_a_failing_folder_active_event_still_leaves_the_folder_activa() -> None:
    """La otra mitad de la decision, y la que un refactor "por consistencia"
    rompe sin que nada lo diga.

    `folder_active` emite DESPUES de escribir `activa`, y eso es correcto: el
    estado escrito es seguro, asi que un fallo del log cuesta un evento y no una
    carpeta. Si alguien uniformara las tres sedes a emitir-primero, un fallo
    aca dejaria la carpeta en `listando` —escrito paginas arriba, fuera del
    `try`— y volveria a ser invisible para el rescate. Sin este test, ese
    refactor pasa verde.
    """
    repository = FakeSyncRepository()
    seed_linked_folder(repository)
    drive = FakeDrive(
        files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")},
        children={LINKED_FOLDER: [doc("i0", "doc0.docx")]},
    )

    log = _EventLogThatFailsOn("folder_active")
    with pytest.raises(RuntimeError):
        await build_use_case(drive=drive, repository=repository, event_log=log).run_initial_sync(
            ORG, COLLECTION
        )

    assert repository.folder_states[(ORG, COLLECTION)] == "activa", (
        "el listado TERMINO; dejar la carpeta en `listando` por un fallo del log "
        "la esconde del rescate, que filtra solo `pendiente`"
    )


@pytest.mark.asyncio
async def test_an_exhausted_lock_budget_emits_folder_deferred_lock() -> None:
    """Diferir por lock no es un fallo, pero hoy no es consultable tampoco."""
    repository = FakeSyncRepository(lock_held_times=99)
    seed_linked_folder(repository)
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})

    log = FakeEventLog()
    resultado = await build_use_case(
        drive=drive, repository=repository, event_log=log, lock_retries=2
    ).run_initial_sync(ORG, COLLECTION)

    assert resultado.deferred is True
    (evento,) = log.of("folder_deferred_lock")
    assert evento.collection_id == COLLECTION
    assert evento.payload == {"attempts": 2}


# --------------------------------------------------------------------------- #
# 4.4 (Despacho) — las cinco sedes
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_a_dispatched_file_emits_dispatched_with_its_content_hash() -> None:
    """El hash es el dato que explica por que el PROXIMO tick no lo redespacha."""
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    archivo = doc("d1", "acuerdo.docx")
    _seed_pending(repository, drive, archivo)
    drive.content["d1"] = b"bytes"

    log = FakeEventLog()
    await build_use_case(
        drive=drive, repository=repository, writer=FakeSourceWriter(), event_log=log
    ).run(ORG, DRIVE)

    (evento,) = log.of("dispatched")
    assert evento.file_id == "d1"
    assert evento.source_id is not None, "a esta altura la fuente YA existe"
    assert evento.payload["file_name"] == "acuerdo.docx"
    assert evento.payload["content_hash"] == hashlib.sha256(b"bytes").hexdigest()


@pytest.mark.asyncio
async def test_unchanged_content_emits_skipped_same_hash_instead_of_dispatched() -> None:
    """El dedupe por hash es la rama mas frecuente y la que hoy no deja rastro.

    Se assertan las DOS cosas —que sale `skipped_same_hash` y que NO sale
    `dispatched`—: con un solo assert, un emisor que mandara los dos codigos
    pasaria, y la bitacora diria que el archivo se reingesto cuando no.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    writer.add_drive(SOURCE_ID)
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    archivo = doc("d1", "acuerdo.docx")
    _seed_pending(repository, drive, archivo, source_id=SOURCE_ID)
    drive.content["d1"] = b"bytes"
    mismo = hashlib.sha256(b"bytes").hexdigest()
    estado = repository.file_states[(ORG, DRIVE, "d1")]
    repository.file_states[(ORG, DRIVE, "d1")] = replace(estado, content_hash=mismo)

    log = FakeEventLog()
    await build_use_case(drive=drive, repository=repository, writer=writer, event_log=log).run(
        ORG, DRIVE
    )

    (evento,) = log.of("skipped_same_hash")
    assert evento.payload == {"file_name": "acuerdo.docx", "content_hash": mismo}
    assert log.of("dispatched") == []


@pytest.mark.asyncio
async def test_a_missed_repoint_emits_repoint_failed() -> None:
    """La fuente ya no es repointable: el motor la tumba y no la recrea.

    Es una de las dos ramas que terminan en `tombstoned`, y la unica cuyo motivo
    no se puede reconstruir desde el estado: la fila dice `tombstoned` igual que
    si la hubiera borrado un humano.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    # La fila de estado apunta a una fuente que ya no es repointable.
    writer = FakeSourceWriter()
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    archivo = doc("d1", "acuerdo.docx")
    _seed_pending(repository, drive, archivo, source_id=SOURCE_ID)
    drive.content["d1"] = b"bytes"

    log = FakeEventLog()
    await build_use_case(drive=drive, repository=repository, writer=writer, event_log=log).run(
        ORG, DRIVE
    )

    (evento,) = log.of("repoint_failed")
    assert evento.severity == "warning"
    assert evento.file_id == "d1"
    assert evento.payload == {"file_name": "acuerdo.docx"}, (
        "fuera del nombre, todo lo que este codigo sabe ya es columna"
    )
    assert repository.file_states[(ORG, DRIVE, "d1")].state == "tombstoned"


@pytest.mark.asyncio
async def test_a_name_collision_emits_both_the_requested_and_the_final_name() -> None:
    """Los DOS nombres, porque el evento existe para explicar la diferencia.

    Sin `final_name` el operador ve que hubo colision y sigue sin saber como se
    llama la fuente que efectivamente se creo.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    writer.add_manual("manual-1", "acuerdo.docx")
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    archivo = doc("d1", "acuerdo.docx")
    _seed_pending(repository, drive, archivo)
    drive.content["d1"] = b"bytes"

    log = FakeEventLog()
    await build_use_case(drive=drive, repository=repository, writer=writer, event_log=log).run(
        ORG, DRIVE
    )

    (evento,) = log.of("name_collision")
    assert evento.payload["requested_name"] == "acuerdo.docx"
    assert evento.payload["final_name"] != "acuerdo.docx"


@pytest.mark.asyncio
async def test_a_starved_corpus_emits_budget_starved() -> None:
    """La inanicion sumaba bien y parecia sana (C-8). Ahora deja fila propia."""
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    archivo = doc("d1", "acuerdo.docx")
    _seed_pending(repository, drive, archivo)

    log = FakeEventLog()
    await build_use_case(
        drive=drive,
        repository=repository,
        queue=FakeQueue(depth=20),
        event_log=log,
        max_in_flight=20,
    ).run(ORG, DRIVE, corpora_in_tick=3)

    (evento,) = log.of("budget_starved")
    assert evento.severity == "warning"
    assert evento.file_id is None
    assert evento.collection_id is None
    assert evento.payload == {"corpora_in_tick": 3}


# --------------------------------------------------------------------------- #
# 4.4 (Gobierno) — siete codigos, ocho sedes
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_a_move_emits_suspended_with_both_ends_of_the_move() -> None:
    """De donde salio y a donde fue: es lo que un humano necesita para decidir."""
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    _ingested(repository, writer, collection_id=OTHER_COLLECTION)
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    _seed_second_folder(repository, drive)
    drive.pages = _moved_feed(LINKED_FOLDER)

    log = FakeEventLog()
    await build_use_case(drive=drive, repository=repository, writer=writer, event_log=log).run(
        ORG, DRIVE
    )

    (evento,) = log.of("suspended")
    assert evento.severity == "warning"
    assert evento.payload == {
        "file_name": "acuerdo.docx",
        "from_collection_id": OTHER_COLLECTION,
        "to_collection_id": COLLECTION,
    }


@pytest.mark.asyncio
async def test_a_return_to_the_origin_emits_lifted() -> None:
    """El levantado es una reingesta por el camino de siempre, y se dice asi."""
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    _ingested(
        repository,
        writer,
        collection_id=OTHER_COLLECTION,
        state="suspended",
        suspended_from=COLLECTION,
    )
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    _seed_second_folder(repository, drive)
    drive.pages = _moved_feed(LINKED_FOLDER)
    # El levantado deja la fila `pending`, y el despacho del MISMO tick la
    # rematerializa: sin el archivo en el doble, el motor se cae en `get_file`.
    drive.files["f1"] = doc("f1", "acuerdo.docx")
    drive.content["f1"] = b"bytes"

    log = FakeEventLog()
    await build_use_case(drive=drive, repository=repository, writer=writer, event_log=log).run(
        ORG, DRIVE
    )

    (evento,) = log.of("lifted")
    assert evento.payload == {"file_name": "acuerdo.docx", "to_collection_id": COLLECTION}
    estado = repository.file_states[(ORG, DRIVE, "f1")]
    assert estado.suspended_from_collection_id is None, "el levantado borra el origen"
    assert log.codes.index("lifted") < log.codes.index("dispatched"), (
        "el levantado es una REINGESTA por el camino de siempre: primero vuelve a "
        "pending, y el despacho del mismo tick lo rematerializa"
    )


@pytest.mark.asyncio
async def test_the_three_removal_verdicts_emit_three_different_codes() -> None:
    """`_apply_removed_verdict` decide por UNO de tres, y cada uno tiene su codigo.

    La tabla original del design alineaba 7 codigos contra 6 simbolos y estaba
    corrida: los tres veredictos salen de UNA funcion, cuyo docstring ya dice
    "act on the three-way verdict, and on exactly one of the three".

    Un test por veredicto dejaria vivo al mutante que devuelve el mismo codigo
    en dos ramas; por eso se corren los tres y se compara el conjunto.
    """
    casos = [
        (DriveNotFound("404 notFound"), "removed_in_drive"),
        (DriveAccessDenied("403 forbidden"), "access_lost"),
        (DriveUnavailable("503 backendError"), "undetermined"),
    ]
    vistos: set[str] = set()
    for error, esperado in casos:
        repository = FakeSyncRepository()
        seed_cursor(repository)
        seed_linked_folder(repository)
        writer = FakeSourceWriter()
        _ingested(repository, writer)
        drive = FakeDrive(pages=_removed_feed())
        drive.errors["f1"] = error

        log = FakeEventLog()
        await build_use_case(drive=drive, repository=repository, writer=writer, event_log=log).run(
            ORG, DRIVE
        )

        de_gobierno = [
            code
            for code in log.codes
            if code in {"removed_in_drive", "access_lost", "undetermined"}
        ]
        assert de_gobierno == [esperado], f"{type(error).__name__} emitio {de_gobierno}"
        vistos.add(esperado)

    assert vistos == {"removed_in_drive", "access_lost", "undetermined"}


@pytest.mark.asyncio
async def test_a_trashed_file_emits_removed_in_drive_from_its_own_branch() -> None:
    """tasks §0.3: la segunda sede de `removed_in_drive`.

    `_on_removed_signal` contesta 200 con `trashed=True`: el archivo salio del
    corpus por la papelera, y esa rama escribe `REMOVED_STATE` por su cuenta,
    sin pasar por el veredicto. Sin emision propia, esa transicion queda sin su
    evento.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    _ingested(repository, writer)
    papelera = DriveFile(
        file_id="f1",
        name="acuerdo.docx",
        mime_type=DOCX_MIME,
        parents=(LINKED_FOLDER,),
        trashed=True,
    )
    drive = FakeDrive(files={"f1": papelera}, pages=_removed_feed())

    log = FakeEventLog()
    await build_use_case(drive=drive, repository=repository, writer=writer, event_log=log).run(
        ORG, DRIVE
    )

    # La CUENTA va como asercion y no como desempaquetado. Medido en el cluster 8:
    # con `(evento,) = log.of(...)` sobre una lista vacia, el mutante que cambia el
    # codigo de esta rama mata el test con
    # `ValueError: not enough values to unpack (expected 1, got 0)` -- un error de
    # forma que no nombra la propiedad ni dice que codigo se emitio en su lugar.
    # Un mutante tiene que morir diciendo QUE se rompio.
    assert log.of("removed_in_drive"), (
        f"la rama `trashed` no emitio `removed_in_drive`; la bitacora del tick fue {log.codes}"
    )
    (evento,) = log.of("removed_in_drive")
    assert evento.file_id == "f1"
    assert repository.file_states[(ORG, DRIVE, "f1")].state == "removed"


@pytest.mark.asyncio
async def test_a_held_cursor_emits_cursor_held() -> None:
    """Retener el cursor es la decision menos visible del motor y la mas cara.

    Si se repite tick tras tick, el corpus deja de progresar sin que nada falle.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository, "t0")
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    _ingested(repository, writer)
    drive = FakeDrive(pages=_removed_feed())
    drive.errors["f1"] = DriveUnavailable("503 backendError")

    log = FakeEventLog()
    await build_use_case(drive=drive, repository=repository, writer=writer, event_log=log).run(
        ORG, DRIVE
    )

    (evento,) = log.of("cursor_held")
    assert evento.file_id is None
    assert evento.collection_id is None
    assert evento.payload == {"drive_id": DRIVE}
    assert repository.cursors[(ORG, DRIVE)].page_token == "t0"


@pytest.mark.asyncio
async def test_a_cut_deferred_by_an_in_flight_job_emits_its_own_code() -> None:
    """Diferir el corte (C-6) es distinto de un indeterminado, y lleva su motivo."""
    repository = FakeSyncRepository()
    seed_cursor(repository, "t0")
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    _ingested(repository, writer, collection_id=OTHER_COLLECTION)
    writer.rows[SOURCE_ID].status = "queued"
    writer.rows[SOURCE_ID].active_chunks = False
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    _seed_second_folder(repository, drive)
    drive.pages = _moved_feed(LINKED_FOLDER)

    log = FakeEventLog()
    await build_use_case(drive=drive, repository=repository, writer=writer, event_log=log).run(
        ORG, DRIVE
    )

    (evento,) = log.of("cut_deferred_in_flight")
    assert evento.source_id == SOURCE_ID
    assert "suspension" in evento.payload["reason"]
    assert log.of("suspended") == [], "diferir no es suspender"


# --------------------------------------------------------------------------- #
# 4.4 (Chunks) — dos eventos del MISMO retorno
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_cutting_chunks_emits_one_event_per_store() -> None:
    """Postgres y OpenSearch se cuentan por separado, y esa asimetria es el dato.

    `archived` y `purged` iguales es lo normal; distintos es exactamente la
    familia RISK-001 —contenido fuera de un almacen y vivo en el otro— y con un
    solo codigo agregado no se podria ver. Por eso el doble devuelve 0 purgados
    contra 1 archivado: con un unico evento, los dos numeros serian el mismo
    campo y el desbalance seria invisible.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    writer = FakeSourceWriter()
    _ingested(repository, writer)
    drive = FakeDrive(pages=_removed_feed())
    drive.errors["f1"] = DriveNotFound("404 notFound")
    search = FakeSearch()
    search.delete_result = 0

    log = FakeEventLog()
    await build_use_case(
        drive=drive, repository=repository, writer=writer, search=search, event_log=log
    ).run(ORG, DRIVE)

    (archivados,) = log.of("chunks_archived")
    (purgados,) = log.of("chunks_purged")
    assert archivados.payload == {"file_name": "acuerdo.docx", "archived": 1}
    assert purgados.payload == {"file_name": "acuerdo.docx", "purged": 0}
    assert archivados.source_id == purgados.source_id == SOURCE_ID


# --------------------------------------------------------------------------- #
# 4.5 — las funciones puras siguen puras: la emision ocurre en el LLAMADOR
# --------------------------------------------------------------------------- #


def test_pure_transition_functions_emit_no_events() -> None:
    """`drive_file_transitions.py` decide; el motor escribe. La frontera se mantiene.

    EL INSTRUMENTO ES UN ESCANEO DE FUENTE, Y ES A PROPOSITO. La propiedad es
    una AUSENCIA —que estas funciones no tienen efectos— y ninguna llamada en
    runtime puede demostrarla: un doble de bitacora que quedara vacio despues de
    invocarlas probaria que ESA llamada no emitio, no que la funcion no puede.
    Lo que si se puede verificar es que el modulo no conoce al vocabulario, no
    conoce al puerto, y no tiene una sola funcion async por donde un `await`
    pudiera entrar.

    Va rojo el dia en que alguien "simplifique" moviendo la emision adentro del
    veredicto, que es el atajo natural: ahi queda decidiendo y escribiendo a la
    vez, y el motor pierde la unica capa que hoy se puede testear sin dobles.
    """
    fuente = Path(drive_file_transitions.__file__).read_text(encoding="utf-8")
    for prohibido in ("drive_sync_event", "EVENT_SEVERITY", "DriveSyncEvent", "async def"):
        assert prohibido not in fuente, f"{prohibido} entro al modulo puro"
    for nombre in ("classify_removed_signal", "should_suspend", "should_lift", "hash_to_carry"):
        funcion = getattr(drive_file_transitions, nombre)
        assert not inspect.iscoroutinefunction(funcion), f"{nombre} dejo de ser pura"


# --------------------------------------------------------------------------- #
# 4.6 — la correspondencia transicion/evento, y la correlacion por corrida
# --------------------------------------------------------------------------- #

#: Los codigos que acompanan a una ESCRITURA de `drive_file_state`. El resto del
#: vocabulario describe decisiones que deliberadamente no escriben estado
#: (`unattributed`, `budget_starved`, `cursor_held`, la familia Carpeta...), y
#: meterlos aca convertiria el invariante en un conteo que nadie puede sostener.
TRANSITION_CODES = frozenset(
    {
        "discovered_initial",
        "discovered_feed",
        "suspended",
        "lifted",
        "dispatched",
        "skipped_same_hash",
        "repoint_failed",
        "fetch_failed",
        "export_unsupported",
        "too_large",
        "removed_in_drive",
        "access_lost",
    }
)


def _transition_scenario() -> tuple[FakeSyncRepository, FakeDrive, FakeSourceWriter]:
    """Un tick con transiciones de TRES formas distintas en una sola corrida.

    Un archivo nuevo del feed, uno que el motor ya trackea, y uno que
    desaparecio con 404. Las tres pasan por sedes distintas, que es lo que hace
    que el conteo pueda detectar una sede faltante en vez de una sola.
    """
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    writer = FakeSourceWriter()

    nuevo = doc("nuevo", "nuevo.docx")
    viejo = doc("viejo", "viejo.docx")
    writer.add_drive(SOURCE_ID, name="viejo.docx")
    repository.file_states[(ORG, DRIVE, "viejo")] = DriveFileState(
        org_id=ORG,
        drive_id=DRIVE,
        file_id="viejo",
        collection_id=COLLECTION,
        state="ingested",
        relative_path="Confidencial/viejo.docx",
        source_id=SOURCE_ID,
        content_hash="hash-viejo",
    )
    _ingested(repository, writer, file_id="f1")

    drive = FakeDrive(
        files={
            "nuevo": nuevo,
            "viejo": viejo,
            LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial"),
        },
        content={"nuevo": b"a", "viejo": b"b"},
    )
    drive.pages = [
        ChangePage(
            changes=(
                DriveChange(file_id="nuevo", removed=False, file=nuevo),
                DriveChange(file_id="viejo", removed=False, file=viejo),
                DriveChange(file_id="f1", removed=True),
            ),
            new_start_page_token="t1",
        )
    ]
    drive.errors["f1"] = DriveNotFound("404 notFound")
    return repository, drive, writer


@pytest.mark.asyncio
async def test_every_state_transition_has_its_file_event() -> None:
    """spec §el-evento-y-la-transicion: N transiciones ⇒ N eventos correlacionados.

    Se cuenta contra las ESCRITURAS reales del repositorio, no contra una lista
    esperada a mano: un numero escrito por mi seria mi creencia sobre cuantas
    transiciones hay, y justamente lo que este test tiene que cazar es una sede
    de la que yo me olvide.

    Rojo, verificado, si se quita cualquiera de las DOS sedes de
    `discovered_feed` (tasks 0.3).
    """
    repository, drive, writer = _transition_scenario()

    log = FakeEventLog()
    await build_use_case(drive=drive, repository=repository, writer=writer, event_log=log).run(
        ORG, DRIVE
    )

    transiciones = len(repository.upserts)
    eventos = [event for event in log.events if event.code in TRANSITION_CODES]
    assert transiciones > 0, "un escenario sin transiciones convierte el invariante en vacuo"
    assert len(eventos) == transiciones, (
        f"{transiciones} escrituras de estado contra {len(eventos)} eventos: "
        f"{[event.code for event in eventos]}"
    )
    # Y cada evento nombra el archivo cuya transicion describe: un conteo que
    # coincidiera con los file_id cruzados seria el mismo numero y otra cosa.
    assert {event.file_id for event in eventos} == {row.file_id for row in repository.upserts}


@pytest.mark.asyncio
async def test_all_events_of_a_tick_share_the_same_run_correlation() -> None:
    """Un `run_id` por tick, el mismo para todos, y distinto en el tick siguiente.

    Las dos mitades importan: sin la primera, "que hizo esa corrida" vuelve a
    ser un rango de timestamps que alguien mira a ojo; sin la segunda, un
    `run_id` constante uniria dos corridas en una y el resumen de corrida
    apuntaria a eventos ajenos.
    """
    repository, drive, writer = _transition_scenario()

    log = FakeEventLog()
    caso = build_use_case(drive=drive, repository=repository, writer=writer, event_log=log)
    primera = await caso.run(ORG, DRIVE)

    del log.events[:]
    drive.pages = _feed_for(doc("nuevo2", "nuevo2.docx"), token="t2")
    drive.files["nuevo2"] = doc("nuevo2", "nuevo2.docx")
    drive.content["nuevo2"] = b"c"
    segunda = await caso.run(ORG, DRIVE)

    assert {event.run_id for event in log.events} == {segunda.run_id}
    assert primera.run_id != segunda.run_id, "dos ticks no son una corrida"
    assert primera.events_emitted > 0


@pytest.mark.asyncio
async def test_a_caller_named_run_id_is_the_one_every_event_carries() -> None:
    """El llamador puede nombrar la corrida, porque es el que escribe su resumen.

    Y tiene que poder hacerlo ANTES de correr: una corrida que explota igual
    emitio eventos, y un `run_id` acunado despues del fallo apuntaria a ninguno.
    """
    repository, drive, writer = _transition_scenario()

    log = FakeEventLog()
    resultado = await build_use_case(
        drive=drive, repository=repository, writer=writer, event_log=log
    ).run(ORG, DRIVE, run_id="99999999-9999-9999-9999-999999999999")

    assert resultado.run_id == "99999999-9999-9999-9999-999999999999"
    assert {event.run_id for event in log.events} == {"99999999-9999-9999-9999-999999999999"}


# --------------------------------------------------------------------------- #
# 4.8 — la palanca: apagado, cero filas y la corrida termina igual
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_disabled_event_log_writes_no_rows_and_the_run_still_succeeds() -> None:
    """spec §el-evento-y-la-transicion: la palanca es un FLAG, no un `except`.

    La diferencia es testeable, y ese es el argumento entero de D9: esto se
    puede escribir. Un `try/except` alrededor del emisor solo se podria testear
    inyectando el fallo que el propio diseno sostiene que no puede ocurrir.

    Se assertan las DOS mitades: cero filas Y el mismo resultado que con la
    bitacora prendida. Sin la segunda, un flag que ademas apagara el motor
    pasaria.
    """
    repository, drive, writer = _transition_scenario()
    log = FakeEventLog()

    apagado = await build_use_case(
        drive=drive,
        repository=repository,
        writer=writer,
        event_log=log,
        event_log_enabled=False,
    ).run(ORG, DRIVE)

    assert log.events == []
    assert log.batches == []
    assert log.runs == []
    assert apagado.events_emitted == 0
    assert len(repository.upserts) > 0, "el motor hizo su trabajo igual"

    # La otra mitad: el MISMO escenario con la bitacora prendida da el mismo
    # resultado de sync. Sin esta comparacion, "termina igual" seria una
    # afirmacion sobre un solo numero que nadie contrasto contra nada.
    repository2, drive2, writer2 = _transition_scenario()
    prendido = await build_use_case(
        drive=drive2, repository=repository2, writer=writer2, event_log=FakeEventLog()
    ).run(ORG, DRIVE)

    assert (apagado.drained, apagado.dispatched) == (prendido.drained, prendido.dispatched)
    assert prendido.events_emitted > 0


# --------------------------------------------------------------------------- #
# Correccion del review, U5 — el cuerpo de error de Google NO se publica
# --------------------------------------------------------------------------- #

#: Lo que `HttpDriveAdapter._translate` mete en el mensaje del error tipado:
#: `body = response.text[:300]`, o sea hasta 300 bytes VERBATIM del cuerpo que
#: contesto Google. Lo unico que carga el hallazgo es ese cuerpo — el `path` es
#: `/files/{file_id}` y `file_id` YA es una columna publicada del evento.
_CUERPO_DE_GOOGLE = '{"error":{"code":403,"message":"The user does not have sufficient permissions for file X. Ask the domain admin sre-interno@cliente.example to grant access","errors":[{"reason":"insufficientFilePermissions"}]}}'


@pytest.mark.asyncio
async def test_the_removal_family_publishes_a_closed_set_and_never_googles_body() -> None:
    """El endpoint publicaba `message` sin transformacion ninguna.

    Alcance del hallazgo, ya acotado por el refutador: cualquier llamante con la
    coleccion en su set resuelto, sin permiso nombrado ni rol de administrador.
    El unico truncado en el camino es a 2000 caracteres, SIETE veces mayor que
    los 300 que ya vienen, asi que no recorta nada.

    El molde correcto esta en el repo: el listado de fuentes hermano mapea el
    diagnostico crudo a un CONJUNTO CERRADO y nunca publica el texto. No hace
    falta saber que trae el cuerpo de Google para arreglarlo: clasificar en vez
    de publicar es correcto en los dos casos.

    Los tres veredictos se corren juntos —y no uno por test— por el mismo motivo
    que el test de arriba: separados dejarian vivo al mutante que publica el
    cuerpo en una sola de las tres ramas.
    """
    casos = [
        (
            DriveNotFound(f"Drive returned 404 for /files/f1: {_CUERPO_DE_GOOGLE}"),
            "removed_in_drive",
        ),
        (
            DriveAccessDenied(f"Drive returned 403 for /files/f1: {_CUERPO_DE_GOOGLE}"),
            "access_lost",
        ),
        (
            DriveUnavailable(f"Drive returned 503 for /files/f1: {_CUERPO_DE_GOOGLE}"),
            "undetermined",
        ),
    ]
    for error, esperado in casos:
        repository = FakeSyncRepository()
        seed_cursor(repository)
        seed_linked_folder(repository)
        writer = FakeSourceWriter()
        _ingested(repository, writer)
        drive = FakeDrive(pages=_removed_feed())
        drive.errors["f1"] = error

        log = FakeEventLog()
        await build_use_case(drive=drive, repository=repository, writer=writer, event_log=log).run(
            ORG, DRIVE
        )

        (evento,) = log.of(esperado)
        assert evento.message is not None
        assert evento.message in set(REMOVAL_DIAGNOSTICS.values()), (
            f"{esperado} publico un mensaje fuera del conjunto cerrado: {evento.message!r}"
        )
        # Las dos mitades: ni el cuerpo entero ni ningun pedazo reconocible de el.
        assert _CUERPO_DE_GOOGLE not in evento.message
        assert "sre-interno@cliente.example" not in evento.message
        assert "insufficientFilePermissions" not in evento.message


def test_the_removal_diagnostics_cover_exactly_their_three_codes() -> None:
    """El conjunto es CERRADO, y por igualdad: un codigo agregado sin su
    diagnostico levantaria `KeyError` en produccion, y uno de mas seria copy
    muerto."""
    assert set(REMOVAL_DIAGNOSTICS) == {"removed_in_drive", "access_lost", "undetermined"}
    for code, texto in REMOVAL_DIAGNOSTICS.items():
        assert code in EVENT_SEVERITY, code
        assert texto and len(texto) <= 200, (code, len(texto))


# --------------------------------------------------------------------------- #
# bitacora-nombres-y-scroll-del-chat B2 — todo evento de archivo lleva su nombre
# --------------------------------------------------------------------------- #
#
# spec `drive-sync-event-log`
# §todo-evento-de-archivo-guarda-el-nombre-que-el-archivo-tenia-al-emitirse.
#
# One scenario per code, each driving the engine to the emission point with a
# file called `acuerdo.docx` in Drive. They reuse the scaffolding above
# (`_seed_pending`, `_ingested`, `_moved_feed`, `_removed_feed`) instead of the
# full tests, whose assertions are about other facts. Several codes share a
# scenario because one branch emits them together (the three removal verdicts,
# the two chunk stores).
#
# THE STATE ROW IS CALLED SOMETHING ELSE (`_STATE_NAME`): the file was renamed
# in Drive after the engine last wrote its state. That is what makes rule 1 of
# the spec (the Drive file wins over the state) observable. With both names
# equal, as these fixtures had it, a site that dropped its `file` argument and
# fell back to the state still wrote `acuerdo.docx`, and every test stayed green
# (ledger RELIABILITY-002, measured on `lifted`).

_NAME = "acuerdo.docx"
_STATE_NAME = "nombre-anterior.docx"

#: The codes whose scenario has NO Drive file at the emission point: the feed
#: says `removed` and `get_file` fails, so the name can only come from the state
#: (rule 2). Every other code of `_FILE_EVENT_SCENARIOS` has the file in hand.
_NAMED_FROM_THE_STATE = frozenset(
    {"removed_in_drive", "access_lost", "undetermined", "chunks_archived", "chunks_purged"}
)


def _base() -> tuple[FakeSyncRepository, FakeSourceWriter]:
    repository = FakeSyncRepository()
    seed_cursor(repository)
    seed_linked_folder(repository)
    return repository, FakeSourceWriter()


async def _run(
    repository: FakeSyncRepository,
    drive: FakeDrive,
    writer: FakeSourceWriter,
    **kwargs: Any,
) -> FakeEventLog:
    log = FakeEventLog()
    await build_use_case(
        drive=drive, repository=repository, writer=writer, event_log=log, **kwargs
    ).run(ORG, DRIVE)
    return log


async def _scenario_initial_listing() -> FakeEventLog:
    repository = FakeSyncRepository()
    seed_linked_folder(repository)
    drive = FakeDrive(
        files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")},
        children={LINKED_FOLDER: [doc("f1", _NAME)]},
    )
    log = FakeEventLog()
    await build_use_case(drive=drive, repository=repository, event_log=log).run_initial_sync(
        ORG, COLLECTION
    )
    return log


async def _scenario_new_file_in_the_feed() -> FakeEventLog:
    repository, writer = _base()
    archivo = doc("f1", _NAME)
    drive = FakeDrive(
        files={"f1": archivo, LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")},
        pages=_feed_for(archivo),
        content={"f1": b"bytes"},
    )
    return await _run(repository, drive, writer)


async def _scenario_unattributed() -> FakeEventLog:
    repository, writer = _base()
    huerfano = doc("f1", _NAME, parent="folder-ajena")
    drive = FakeDrive(
        files={
            "f1": huerfano,
            "folder-ajena": folder("folder-ajena", "Ajena"),
            LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial"),
        },
        pages=_feed_for(huerfano),
    )
    return await _run(repository, drive, writer)


async def _scenario_tombstoned() -> FakeEventLog:
    repository, writer = _base()
    _ingested(repository, writer, state="tombstoned", state_name=_STATE_NAME)
    archivo = doc("f1", _NAME)
    drive = FakeDrive(
        files={"f1": archivo, LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")},
        pages=_feed_for(archivo),
    )
    return await _run(repository, drive, writer)


async def _scenario_dispatch() -> FakeEventLog:
    repository, writer = _base()
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    _seed_pending(repository, drive, doc("f1", _NAME), state_name=_STATE_NAME)
    drive.content["f1"] = b"bytes"
    return await _run(repository, drive, writer)


async def _scenario_same_hash() -> FakeEventLog:
    repository, writer = _base()
    writer.add_drive(SOURCE_ID)
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    _seed_pending(repository, drive, doc("f1", _NAME), source_id=SOURCE_ID, state_name=_STATE_NAME)
    drive.content["f1"] = b"bytes"
    estado = repository.file_states[(ORG, DRIVE, "f1")]
    repository.file_states[(ORG, DRIVE, "f1")] = replace(
        estado, content_hash=hashlib.sha256(b"bytes").hexdigest()
    )
    return await _run(repository, drive, writer)


async def _scenario_repoint_failed() -> FakeEventLog:
    repository, writer = _base()
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    _seed_pending(repository, drive, doc("f1", _NAME), source_id=SOURCE_ID, state_name=_STATE_NAME)
    drive.content["f1"] = b"bytes"
    return await _run(repository, drive, writer)


async def _scenario_name_collision() -> FakeEventLog:
    repository, writer = _base()
    writer.add_manual("manual-1", _NAME)
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    _seed_pending(repository, drive, doc("f1", _NAME), state_name=_STATE_NAME)
    drive.content["f1"] = b"bytes"
    return await _run(repository, drive, writer)


async def _scenario_move() -> FakeEventLog:
    repository, writer = _base()
    _ingested(repository, writer, collection_id=OTHER_COLLECTION, state_name=_STATE_NAME)
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    _seed_second_folder(repository, drive)
    drive.pages = _moved_feed(LINKED_FOLDER)
    return await _run(repository, drive, writer)


async def _scenario_lift() -> FakeEventLog:
    repository, writer = _base()
    _ingested(
        repository,
        writer,
        collection_id=OTHER_COLLECTION,
        state="suspended",
        suspended_from=COLLECTION,
        state_name=_STATE_NAME,
    )
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    _seed_second_folder(repository, drive)
    drive.pages = _moved_feed(LINKED_FOLDER)
    drive.files["f1"] = doc("f1", _NAME)
    drive.content["f1"] = b"bytes"
    return await _run(repository, drive, writer)


def _scenario_removal(error: Exception) -> Callable[[], Awaitable[FakeEventLog]]:
    async def scenario() -> FakeEventLog:
        repository, writer = _base()
        _ingested(repository, writer, state_name=_STATE_NAME)
        drive = FakeDrive(pages=_removed_feed())
        drive.errors["f1"] = error
        return await _run(repository, drive, writer)

    return scenario


async def _scenario_cut_deferred() -> FakeEventLog:
    repository, writer = _base()
    _ingested(repository, writer, collection_id=OTHER_COLLECTION, state_name=_STATE_NAME)
    writer.rows[SOURCE_ID].status = "queued"
    writer.rows[SOURCE_ID].active_chunks = False
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    _seed_second_folder(repository, drive)
    drive.pages = _moved_feed(LINKED_FOLDER)
    return await _run(repository, drive, writer)


async def _scenario_fetch_failed() -> FakeEventLog:
    repository, writer = _base()
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    _seed_pending(repository, drive, doc("f1", _NAME, mime=GOOGLE_DOC_MIME), state_name=_STATE_NAME)
    drive.export_errors["f1"] = DriveExportTooLarge("export refused")
    return await _run(repository, drive, writer)


async def _scenario_export_unsupported() -> FakeEventLog:
    repository, writer = _base()
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    _seed_pending(
        repository, drive, doc("f1", _NAME, mime=GOOGLE_DRAWING_MIME), state_name=_STATE_NAME
    )
    return await _run(repository, drive, writer)


async def _scenario_too_large() -> FakeEventLog:
    repository, writer = _base()
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    grande = DriveFile(
        file_id="f1",
        name=_NAME,
        mime_type="application/pdf",
        parents=(LINKED_FOLDER,),
        size=40 * 1024 * 1024,
    )
    _seed_pending(repository, drive, grande, state_name=_STATE_NAME)
    drive.content["f1"] = b"x" * 10
    return await _run(repository, drive, writer, max_bytes_for=lambda _ct: 26 * 1024 * 1024)


async def _scenario_change_isolated() -> FakeEventLog:
    """Attribution stage: the file arrived, its parent folder answered a permanent error."""
    repository, writer = _base()
    archivo = doc("f1", _NAME, parent="folder-ajena")
    drive = FakeDrive(files={"f1": archivo}, pages=_feed_for(archivo))
    drive.errors["folder-ajena"] = DriveNotFound("404 notFound")
    return await _run(repository, drive, writer)


_FILE_EVENT_SCENARIOS: dict[str, Callable[[], Awaitable[FakeEventLog]]] = {
    "discovered_initial": _scenario_initial_listing,
    "discovered_feed": _scenario_new_file_in_the_feed,
    "unattributed": _scenario_unattributed,
    "tombstoned_skipped": _scenario_tombstoned,
    "dispatched": _scenario_dispatch,
    "skipped_same_hash": _scenario_same_hash,
    "repoint_failed": _scenario_repoint_failed,
    "name_collision": _scenario_name_collision,
    "suspended": _scenario_move,
    "lifted": _scenario_lift,
    "removed_in_drive": _scenario_removal(DriveNotFound("404 notFound")),
    "access_lost": _scenario_removal(DriveAccessDenied("403 forbidden")),
    "undetermined": _scenario_removal(DriveUnavailable("503 backendError")),
    "cut_deferred_in_flight": _scenario_cut_deferred,
    "fetch_failed": _scenario_fetch_failed,
    "export_unsupported": _scenario_export_unsupported,
    "too_large": _scenario_too_large,
    "change_isolated": _scenario_change_isolated,
    "chunks_archived": _scenario_removal(DriveNotFound("404 notFound")),
    "chunks_purged": _scenario_removal(DriveNotFound("404 notFound")),
}


def test_the_file_name_scenarios_cover_exactly_the_file_event_codes() -> None:
    """Anti-vacuity of the parametrized test below: its set IS the declared one.

    Without this, a code added to `FILE_EVENT_CODES` with no scenario would
    simply not be parametrized, and the test would stay green over it.
    """
    assert set(_FILE_EVENT_SCENARIOS) == FILE_EVENT_CODES


@pytest.mark.asyncio
@pytest.mark.parametrize("code", sorted(_FILE_EVENT_SCENARIOS))
async def test_every_file_event_carries_the_file_name_it_had_when_emitted(code: str) -> None:
    """GIVEN the engine at the emission point of `code`: `acuerdo.docx` in Drive,
    `nombre-anterior.docx` on the state row.

    THEN its `payload.file_name` is the Drive name wherever the site holds the
    Drive file (rule 1), and the state name only where it cannot (rule 2). The
    count is an assertion and not an unpacking, so a scenario that stops
    reaching its branch fails naming the code and the tick's log instead of
    `ValueError`.
    """
    esperado = _STATE_NAME if code in _NAMED_FROM_THE_STATE else _NAME

    log = await _FILE_EVENT_SCENARIOS[code]()

    eventos = log.of(code)
    assert eventos, f"el escenario no llego a emitir {code!r}; la bitacora fue {log.codes}"
    for evento in eventos:
        assert evento.payload.get("file_name") == esperado, (code, evento.payload)


def test_the_codes_named_from_the_state_are_file_event_codes() -> None:
    """A typo in `_NAMED_FROM_THE_STATE` would silently expect the Drive name."""
    assert _NAMED_FROM_THE_STATE <= set(_FILE_EVENT_SCENARIOS)
    assert _NAME != _STATE_NAME, "sin nombres distintos la regla 1 no es observable"


async def _scenario_trashed() -> FakeEventLog:
    """The feed says `removed`, but `get_file` answers 200 with `trashed=True`."""
    repository, writer = _base()
    _ingested(repository, writer, state_name=_STATE_NAME)
    papelera = DriveFile(
        file_id="f1", name=_NAME, mime_type=DOCX_MIME, parents=(LINKED_FOLDER,), trashed=True
    )
    drive = FakeDrive(files={"f1": papelera}, pages=_removed_feed())
    return await _run(repository, drive, writer)


def _scenario_dispatch_verdict(error: Exception) -> Callable[[], Awaitable[FakeEventLog]]:
    """`get_file` succeeds at DISPATCH and the download fails: the verdict has the file."""

    async def scenario() -> FakeEventLog:
        repository, writer = _base()
        writer.add_drive(SOURCE_ID)
        drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
        _seed_pending(
            repository, drive, doc("f1", _NAME), source_id=SOURCE_ID, state_name=_STATE_NAME
        )
        drive.download_errors["f1"] = error
        return await _run(repository, drive, writer)

    return scenario


#: The SAME emission sites the removal scenarios reach from the feed, reached
#: here with the Drive file in hand: the trash branch of `_on_removed_signal`
#: and the dispatch-side verdict. Each entry names every code that path emits.
_SITES_WITH_THE_FILE_AT_HAND: dict[
    str, tuple[Callable[[], Awaitable[FakeEventLog]], tuple[str, ...]]
] = {
    "papelera": (_scenario_trashed, ("removed_in_drive", "chunks_archived", "chunks_purged")),
    "despacho-404": (
        _scenario_dispatch_verdict(DriveNotFound("404 notFound")),
        ("removed_in_drive", "chunks_archived", "chunks_purged"),
    ),
    "despacho-403": (
        _scenario_dispatch_verdict(DriveAccessDenied("403 forbidden")),
        ("access_lost",),
    ),
    "despacho-503": (
        _scenario_dispatch_verdict(DriveUnavailable("503 backendError")),
        ("undetermined",),
    ),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("path", sorted(_SITES_WITH_THE_FILE_AT_HAND))
async def test_a_removal_site_with_the_drive_file_at_hand_names_it_over_the_state(
    path: str,
) -> None:
    """The removal family also has sites that DO hold the Drive file.

    The parametrized test above reaches `removed_in_drive`, the verdicts and the
    chunk cut from the feed, where there is no file and the state names it. The
    trash branch and the dispatch-side verdict pass the file along, and there the
    Drive name wins: a site that dropped `file` would write the stale name.
    """
    scenario, codes = _SITES_WITH_THE_FILE_AT_HAND[path]

    log = await scenario()

    for code in codes:
        assert log.of(code), f"{path}: no se emitio {code!r}; la bitacora fue {log.codes}"
        for evento in log.of(code):
            assert evento.payload.get("file_name") == _NAME, (path, code, evento.payload)


@pytest.mark.asyncio
async def test_a_file_event_without_the_drive_file_takes_the_name_from_the_state() -> None:
    """GIVEN a state with path `Confidencial/plan.pdf` and Drive failing to fetch it.

    `get_file` itself fails, so there is no Drive file at the emission point and
    the name comes from the last segment of the state's path. With an empty
    path the key is OMITTED — the `file_id` is never written as a name, unlike
    the name of a SOURCE, which does need a fallback.
    """
    for ruta, esperado in (("Confidencial/plan.pdf", "plan.pdf"), ("", None)):
        repository, writer = _base()
        repository.file_states[(ORG, DRIVE, "f1")] = DriveFileState(
            org_id=ORG,
            drive_id=DRIVE,
            file_id="f1",
            collection_id=COLLECTION,
            state="pending",
            relative_path=ruta,
        )
        drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
        drive.errors["f1"] = DriveExportTooLarge("export refused")

        log = await _run(repository, drive, writer)

        assert log.of("fetch_failed"), f"no se emitio fetch_failed; la bitacora fue {log.codes}"
        (evento,) = log.of("fetch_failed")
        if esperado is None:
            assert "file_name" not in evento.payload, evento.payload
        else:
            assert evento.payload["file_name"] == esperado


@pytest.mark.asyncio
async def test_a_file_event_with_the_drive_file_at_hand_names_it_over_the_stale_state() -> None:
    """A suspension keeps the OLD path on the state on purpose (`_suspend`).

    So the events of a move —the suspension and the chunk cut it triggers— name
    the file as Drive calls it NOW, because the engine has that file in hand.
    Reading the state there would record the name before the rename.
    """
    repository, writer = _base()
    _ingested(repository, writer, collection_id=OTHER_COLLECTION)
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    _seed_second_folder(repository, drive)
    drive.pages = _feed_for(doc("f1", "renombrado.docx", parent=LINKED_FOLDER))

    log = await _run(repository, drive, writer)

    for code in ("suspended", "chunks_archived", "chunks_purged"):
        assert log.of(code), f"no se emitio {code!r}; la bitacora fue {log.codes}"
        (evento,) = log.of(code)
        assert evento.payload["file_name"] == "renombrado.docx", (code, evento.payload)


@pytest.mark.asyncio
async def test_dispatched_records_the_drive_name_not_the_source_display_name() -> None:
    """GIVEN a Google Doc called `Informe`, dispatched as the source `Informe.docx`.

    The column says FILE, so the event keeps the Drive name. The final name of
    the source still travels in `name_collision.final_name`.
    """
    repository, writer = _base()
    drive = FakeDrive(files={LINKED_FOLDER: folder(LINKED_FOLDER, "Confidencial")})
    _seed_pending(repository, drive, doc("f1", "Informe", mime=GOOGLE_DOC_MIME))
    drive.content["f1"] = b"bytes"

    log = await _run(repository, drive, writer)

    assert log.of("dispatched"), f"no se emitio dispatched; la bitacora fue {log.codes}"
    (evento,) = log.of("dispatched")
    assert writer.rows[evento.source_id].name == "Informe.docx", (
        "precondicion: el nombre de visualizacion de la fuente difiere del de Drive"
    )
    assert evento.payload["file_name"] == "Informe"
