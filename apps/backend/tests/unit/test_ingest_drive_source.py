"""Unit: la rama REAL de descarga para una fuente de Drive (clúster G, 3.14).

spec `ingestion-pipeline` §rama-real-de-descarga-para-google-drive.

LO QUE ESTE ARCHIVO PRUEBA, Y POR QUE NO HAY UNA RAMA NUEVA EN `ingest.py`.
El pipeline sigue descargando el raw DESDE STORAGE por `storage_key`, igual que
para una fuente manual. Lo que el ciclo agrega es COMO llega ese objeto a
storage cuando el origen es Drive: lo pone el motor de sync aguas arriba (D14),
que baja del puerto de Drive, escribe bajo la clave canonica y recien despues
encola el job de ingesta de siempre.

Por eso los tests de abajo corren LAS DOS MITADES contra el MISMO doble de
storage. Probar solo el motor dejaria sin verificar que la clave que escribe es
la que el pipeline lee, que es justo donde un no-op silencioso se esconderia: el
motor "hizo algo", el worker no encuentra nada, y la fuente queda `queued` para
siempre con todo verde.
"""

from __future__ import annotations

from typing import Any

import pytest

from mobeats_kb.application.services.chunking import ChunkingService
from mobeats_kb.application.use_cases.ingest_document import IngestDocumentUseCase
from mobeats_kb.domain.entities.chunk import Chunk
from mobeats_kb.ports.drive_port import (
    ChangePage,
    DriveAccessDenied,
    DriveChange,
    DriveCredentialError,
    DriveExportTooLarge,
    DriveNotFound,
)
from tests.support.drive_sync_doubles import (
    DRIVE,
    LINKED_FOLDER,
    ORG,
    RAW_BUCKET,
)
from tests.support.drive_sync_doubles import FakeDrive as _FakeDrive
from tests.support.drive_sync_doubles import FakeQueue as _FakeQueue
from tests.support.drive_sync_doubles import FakeSourceWriter as _FakeSourceWriter
from tests.support.drive_sync_doubles import FakeStorage as _FakeStorage
from tests.support.drive_sync_doubles import FakeSyncRepository as _FakeSyncRepository
from tests.support.drive_sync_doubles import build_use_case as _use_case
from tests.support.drive_sync_doubles import doc as _doc
from tests.support.drive_sync_doubles import folder as _folder
from tests.support.drive_sync_doubles import seed_cursor as _seed_cursor
from tests.support.drive_sync_doubles import seed_linked_folder as _seed_linked_folder

_FILE_ID = "f-acuerdo"
_DOC_BYTES = b"bytes reales del acuerdo marco"


# --------------------------------------------------------------------------- #
# Dobles del pipeline de ingesta (mismo estilo de fakes que
# test_ingest_document_nul_sanitization.py: el caso de uso depende solo de
# puertos, asi que no hace falta un contenedor para observar que recibe cada uno)
# --------------------------------------------------------------------------- #


class _EchoParser:
    def parse(self, raw: bytes) -> str:
        return raw.decode("utf-8")


class _EchoParserFactory:
    def get_parser(self, content_type: str) -> _EchoParser:
        return _EchoParser()


class _FakeChunkRepo:
    def __init__(self) -> None:
        self.status_updates: list[tuple[str, str, str | None]] = []
        self.persisted_chunks: list[Chunk] = []

    async def is_source_deleted(self, source_id: str, *, lock: bool = False) -> bool:
        return False

    async def update_source_status(
        self, source_id: str, status: str, error_message: str | None = None
    ) -> None:
        self.status_updates.append((source_id, status, error_message))

    async def has_active_chunks(self, source_id: str) -> bool:
        return False

    async def soft_delete_active_chunks(self, source_id: str) -> int:
        return 0

    async def bump_source_version(self, source_id: str) -> None:
        return None

    async def get_source_version(self, source_id: str) -> int:
        return 1

    async def persist_chunks(self, chunks: list[Chunk], version: int = 1) -> None:
        self.persisted_chunks.extend(chunks)

    def __getattr__(self, name: str) -> Any:  # pragma: no cover - defensive
        raise AttributeError(name)


def _drive_with_one_docx(content: bytes = _DOC_BYTES) -> _FakeDrive:
    """Un .docx colgando directo de la carpeta vinculada."""
    item = _doc(_FILE_ID, "acuerdo.docx")
    return _FakeDrive(
        files={_FILE_ID: item, LINKED_FOLDER: _folder(LINKED_FOLDER, "Confidencial")},
        pages=[
            ChangePage(
                changes=(DriveChange(file_id=_FILE_ID, removed=False, file=item),),
                new_start_page_token="t1",
            )
        ],
        content={_FILE_ID: content},
    )


def _seeded_repository() -> _FakeSyncRepository:
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    return repository


async def _run_ingest(storage: _FakeStorage, payload: dict[str, Any]) -> _FakeChunkRepo:
    """El pipeline de ingesta de SIEMPRE, sobre el objeto que el motor dejo."""
    chunk_repo = _FakeChunkRepo()
    use_case = IngestDocumentUseCase(
        storage=storage,
        parser_factory=_EchoParserFactory(),
        chunking_service=ChunkingService(),
        chunk_repo=chunk_repo,  # type: ignore[arg-type]
        raw_bucket=RAW_BUCKET,
    )
    config = payload["config"]
    await use_case.execute(
        org_id=payload["org_id"],
        project_id=payload["project_ids"][0],
        source_id=payload["source_id"],
        source_type=payload["source_type"],
        storage_key=payload["storage_key"],
        content_type=config["content_type"],
        filename=config["filename"],
    )
    return chunk_repo


# --------------------------------------------------------------------------- #
# El camino feliz, de punta a punta
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_ingest_pipeline_downloads_and_ingests_a_google_drive_source() -> None:
    """El objeto raw existe bajo el `storage_key` del source y salen chunks."""
    repository = _seeded_repository()
    drive = _drive_with_one_docx()
    storage = _FakeStorage()
    queue = _FakeQueue()
    writer = _FakeSourceWriter()

    await _use_case(
        drive=drive, repository=repository, queue=queue, storage=storage, writer=writer
    ).run(ORG, DRIVE)

    (task_name, payload), *rest = queue.enqueued
    assert rest == []
    storage_key = payload["storage_key"]
    assert storage.objects[storage_key] == _DOC_BYTES, (
        "el motor no dejo los bytes de Drive bajo la clave que encolo"
    )

    chunk_repo = await _run_ingest(storage, payload)

    assert [chunk.text for chunk in chunk_repo.persisted_chunks] == [_DOC_BYTES.decode("utf-8")]
    assert ("completed" in [status for _, status, _ in chunk_repo.status_updates]) is True


@pytest.mark.asyncio
async def test_ingest_pipeline_never_completes_a_google_drive_source_without_calling_drive() -> (
    None
):
    """El puerto de Drive fue invocado para OBTENER contenido, no solo metadata.

    `get_file` sola no alcanza: una rama no-op podria pedir metadata, crear la
    fuente y encolar sin bajar un byte, y el pipeline completaria contra un
    objeto que nadie escribio. Lo que se asierta es `download`.
    """
    repository = _seeded_repository()
    drive = _drive_with_one_docx()
    storage = _FakeStorage()
    queue = _FakeQueue()

    await _use_case(drive=drive, repository=repository, queue=queue, storage=storage).run(
        ORG, DRIVE
    )

    assert drive.download_calls == [_FILE_ID]
    # Y la contraparte: sin esa bajada no habria objeto que ingerir.
    assert list(storage.objects.values()) == [_DOC_BYTES]


# --------------------------------------------------------------------------- #
# Los fallos de obtencion
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_ingest_pipeline_drive_fetch_failure_writes_no_empty_raw_or_chunks() -> None:
    """Un fallo TERMINAL de obtencion deja la fuente `failed` y nada mas.

    Nada en storage y nada en la cola: encolar un job para un objeto que nunca
    se escribio dejaria la fila `queued` para siempre, indistinguible de una
    cola lenta — que es el modo de falla que `_fail_unsupported` ya evita para
    su propio caso.
    """
    repository = _seeded_repository()
    drive = _drive_with_one_docx()
    drive.download_errors[_FILE_ID] = DriveExportTooLarge("el archivo supera el techo de export")
    storage = _FakeStorage()
    queue = _FakeQueue()
    writer = _FakeSourceWriter()

    await _use_case(
        drive=drive, repository=repository, queue=queue, storage=storage, writer=writer
    ).run(ORG, DRIVE)

    (row,) = writer.rows.values()
    assert row.status == "failed"
    assert storage.objects == {}, "se escribio un objeto raw para un contenido que no se obtuvo"
    assert queue.enqueued == [], "se encolo un job para un objeto que no existe"
    assert writer.chunk_cuts == []

    # La clasificacion viaja por el mismo canal cerrado que el resto: el
    # diagnostico crudo se guarda, y `failure_code` lo mapea a UN codigo.
    from mobeats_kb.application.services.failure_codes import failure_code

    assert failure_code("failed", row.config["error"]) == "drive_fetch_failed"


@pytest.mark.asyncio
async def test_ingest_pipeline_distinguishes_drive_credential_failure_from_missing_file() -> None:
    """Un fallo de credencial y un archivo que no existe NO terminan igual.

    - 404: el archivo se fue. Es un hecho de GOBIERNO, no un fallo de ingesta, y
      C2 prohibe escribirlo en `sources.status`: la fila queda `removed` y el
      listado la publica `removed_in_drive`.
    - credencial: la respuesta no es negativa, es DESCONOCIDA. Escribir
      cualquier estado ahi convertiria una rotacion de clave en un borrado. No
      se toca nada y la fila sigue `pending` para la corrida siguiente.
    """
    outcomes = {}
    for label, error in (
        ("missing", DriveNotFound("404")),
        ("credential", DriveCredentialError("no se pudo mintear el token")),
    ):
        repository = _seeded_repository()
        drive = _drive_with_one_docx()
        drive.download_errors[_FILE_ID] = error
        storage = _FakeStorage()
        queue = _FakeQueue()
        writer = _FakeSourceWriter()

        await _use_case(
            drive=drive, repository=repository, queue=queue, storage=storage, writer=writer
        ).run(ORG, DRIVE)

        state = repository.file_states[(ORG, DRIVE, _FILE_ID)]
        outcomes[label] = (state.state, len(writer.rows), storage.objects, queue.enqueued)

    assert outcomes["missing"][0] == "removed"
    assert outcomes["credential"][0] == "pending"
    assert outcomes["missing"][0] != outcomes["credential"][0]
    # Ninguno de los dos deja raw vacio ni encola nada.
    for label in ("missing", "credential"):
        assert outcomes[label][2] == {}, f"{label} escribio un objeto raw"
        assert outcomes[label][3] == [], f"{label} encolo un job"


@pytest.mark.asyncio
async def test_a_drive_fetch_failure_does_not_abort_the_dispatch_of_the_other_files() -> None:
    """Un archivo ilegible NO puede llevarse puesta la corrida entera.

    Sin la guarda, la excepcion sube por `_dispatch` y aborta el tick: los
    demas pendientes de esa unidad se quedan sin despachar, y el unico sintoma
    es un ERROR en el log.
    """
    repository = _seeded_repository()
    malo = _doc("f-malo", "roto.docx")
    bueno = _doc("f-bueno", "sano.docx")
    drive = _FakeDrive(
        files={
            "f-malo": malo,
            "f-bueno": bueno,
            LINKED_FOLDER: _folder(LINKED_FOLDER, "Confidencial"),
        },
        pages=[
            ChangePage(
                changes=(
                    DriveChange(file_id="f-malo", removed=False, file=malo),
                    DriveChange(file_id="f-bueno", removed=False, file=bueno),
                ),
                new_start_page_token="t1",
            )
        ],
        content={"f-malo": b"x", "f-bueno": b"contenido sano"},
    )
    drive.download_errors["f-malo"] = DriveAccessDenied("403")
    storage = _FakeStorage()
    queue = _FakeQueue()

    result = await _use_case(drive=drive, repository=repository, queue=queue, storage=storage).run(
        ORG, DRIVE
    )

    assert result.dispatched == 1
    assert list(storage.objects.values()) == [b"contenido sano"]
    assert repository.file_states[(ORG, DRIVE, "f-malo")].state == "access_lost"
    assert repository.file_states[(ORG, DRIVE, "f-bueno")].state == "ingested"
