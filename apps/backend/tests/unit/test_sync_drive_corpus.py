"""Unit: el MOTOR de sync de Drive, sin red, sin Postgres y sin Redis.

Clúster D (tareas 2.10-2.29). Todo corre contra dobles de los cinco puertos que
el motor usa, porque lo que estos tests fijan son DECISIONES —cuándo avanza el
cursor, en qué orden se piden las cosas, qué se despacha y qué no— y ninguna de
ellas necesita una base de datos para ser observable.

Lo que NO se cubre acá, declarado para que no se lea como omisión:

- La clasificación 404/403/indeterminado y la suspensión por movimiento son el
  clúster E (2.30-2.39). El motor deja dos costuras explícitas y este archivo
  verifica que hoy NO actúan sobre el contenido.
- El cron, sus settings y el lock real de Postgres son el clúster F (2.40-2.46).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

import pytest

from mobeats_kb.application.services.upload_policy import build_raw_storage_key
from mobeats_kb.application.use_cases.sync_drive_corpus import SyncDriveCorpusUseCase
from mobeats_kb.ports.drive_port import (
    ChangePage,
    DriveChange,
    DriveFile,
    DrivePort,
    DriveTarget,
    DriveUnavailable,
    FilePage,
)
from mobeats_kb.ports.drive_source_writer_port import DriveSourceWriterPort
from mobeats_kb.ports.drive_sync_repository_port import (
    CorpusLockUnavailable,
    DriveFileState,
    DriveFolderMapping,
    DriveSyncCursor,
    DriveSyncRepositoryPort,
)
from mobeats_kb.ports.queue_port import QueuePort
from mobeats_kb.ports.source_repository_port import ActiveSourceRef
from mobeats_kb.ports.storage_port import StoragePort

ORG = "11111111-1111-1111-1111-111111111111"
DRIVE = "0ADriveUnit"
COLLECTION = "22222222-2222-2222-2222-222222222222"
OTHER_COLLECTION = "33333333-3333-3333-3333-333333333333"
LINKED_FOLDER = "folder-confidencial"
FOLDER_MIME = "application/vnd.google-apps.folder"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
RAW_BUCKET = "raw-bucket"


def _doc(
    file_id: str,
    name: str = "acuerdo.docx",
    *,
    parent: str = LINKED_FOLDER,
    mime: str = DOCX_MIME,
) -> DriveFile:
    return DriveFile(file_id=file_id, name=name, mime_type=mime, parents=(parent,))


def _folder(folder_id: str, name: str, *, parent: str | None = None) -> DriveFile:
    return DriveFile(
        file_id=folder_id,
        name=name,
        mime_type=FOLDER_MIME,
        parents=() if parent is None else (parent,),
    )


# --------------------------------------------------------------------------- #
# Dobles
# --------------------------------------------------------------------------- #


class _FakeDrive(DrivePort):
    """Drive en memoria que además REGISTRA EL ORDEN de las llamadas.

    El orden no es un extra: 2.21 (D23) depende de que ``get_start_page_token``
    ocurra ANTES del primer listado, y un doble que solo contara llamadas
    dejaría pasar la inversión —la que pierde para siempre todo cambio ocurrido
    durante el listado—.
    """

    def __init__(
        self,
        *,
        files: dict[str, DriveFile] | None = None,
        pages: list[ChangePage] | None = None,
        children: dict[str, list[DriveFile]] | None = None,
        content: dict[str, bytes] | None = None,
        start_page_token: str = "token-nuevo",
    ) -> None:
        self.files = files or {}
        self.pages = list(pages or [])
        self.children = children or {}
        self.content = content or {}
        self.start_page_token = start_page_token
        self.calls: list[tuple[str, str]] = []
        self.errors: dict[str, Exception] = {}
        self.page_errors: dict[str, Exception] = {}
        self.export_calls: list[tuple[str, str]] = []
        self.download_calls: list[str] = []

    async def resolve_link(self, link: str) -> DriveTarget:  # pragma: no cover - sin uso
        raise NotImplementedError

    async def get_start_page_token(self, drive_id: str) -> str:
        self.calls.append(("get_start_page_token", drive_id))
        return self.start_page_token

    async def list_changes(self, drive_id: str, page_token: str) -> ChangePage:
        self.calls.append(("list_changes", page_token))
        error = self.page_errors.get(page_token)
        if error is not None:
            raise error
        if not self.pages:
            return ChangePage(changes=(), new_start_page_token=page_token)
        return self.pages.pop(0)

    async def list_folder_children(
        self, drive_id: str, folder_id: str, page_token: str | None = None
    ) -> FilePage:
        self.calls.append(("list_folder_children", folder_id))
        return FilePage(files=tuple(self.children.get(folder_id, ())))

    async def get_file(self, file_id: str) -> DriveFile:
        self.calls.append(("get_file", file_id))
        error = self.errors.get(file_id)
        if error is not None:
            raise error
        return self.files[file_id]

    async def get_parents(self, file_id: str) -> list[str]:  # pragma: no cover - sin uso
        raise NotImplementedError

    async def download(self, file_id: str) -> tuple[bytes, str]:
        self.calls.append(("download", file_id))
        self.download_calls.append(file_id)
        return self.content.get(file_id, b""), self.files[file_id].mime_type

    async def export(self, file_id: str, export_mime: str) -> tuple[bytes, str]:
        self.calls.append(("export", file_id))
        self.export_calls.append((file_id, export_mime))
        return self.content.get(file_id, b""), export_mime

    def call_names(self) -> list[str]:
        return [name for name, _ in self.calls]


class _FakeSyncRepository(DriveSyncRepositoryPort):
    """Estado de sync en memoria, con las mismas claves que las tablas reales."""

    def __init__(self, *, lock_held_times: int = 0) -> None:
        self.cursors: dict[tuple[str, str], DriveSyncCursor] = {}
        self.folder_map: dict[tuple[str, str], DriveFolderMapping] = {}
        self.file_states: dict[tuple[str, str, str], DriveFileState] = {}
        self.linked_folders: dict[tuple[str, str], str] = {}
        self.collection_links: dict[tuple[str, str], tuple[str, str]] = {}
        self.folder_states: dict[tuple[str, str], str] = {}
        self.invalidated: list[str] = []
        self.lock_acquisitions = 0
        self.lock_attempts = 0
        self._lock_held_times = lock_held_times

    # -- cursor ------------------------------------------------------------- #

    async def list_cursors(self) -> list[DriveSyncCursor]:
        return list(self.cursors.values())

    async def get_cursor(self, org_id: str, drive_id: str) -> DriveSyncCursor | None:
        return self.cursors.get((org_id, drive_id))

    async def create_cursor_if_absent(self, org_id: str, drive_id: str, page_token: str) -> bool:
        if (org_id, drive_id) in self.cursors:
            return False
        self.cursors[(org_id, drive_id)] = DriveSyncCursor(
            org_id=org_id, drive_id=drive_id, page_token=page_token
        )
        return True

    async def advance_cursor(self, org_id: str, drive_id: str, page_token: str) -> None:
        current = self.cursors[(org_id, drive_id)]
        self.cursors[(org_id, drive_id)] = replace(current, page_token=page_token)

    async def acquire_corpus_lock(self, org_id: str, drive_id: str) -> None:
        self.lock_attempts += 1
        if self._lock_held_times > 0:
            self._lock_held_times -= 1
            raise CorpusLockUnavailable(f"corpus {drive_id} locked")
        self.lock_acquisitions += 1

    async def release_corpus_lock(self, org_id: str, drive_id: str) -> None:
        return None

    # -- mapa de carpetas --------------------------------------------------- #

    async def upsert_folder_mapping(self, mapping: DriveFolderMapping) -> None:
        self.folder_map[(mapping.org_id, mapping.folder_id)] = mapping

    async def get_folder_mapping(self, org_id: str, folder_id: str) -> DriveFolderMapping | None:
        return self.folder_map.get((org_id, folder_id))

    async def invalidate_folder_subtree(self, org_id: str, folder_id: str) -> None:
        self.invalidated.append(folder_id)
        pending = [folder_id]
        while pending:
            current = pending.pop()
            self.folder_map.pop((org_id, current), None)
            pending.extend(
                mapping.folder_id
                for mapping in list(self.folder_map.values())
                if mapping.parent_folder_id == current
            )

    async def find_collection_for_linked_folder(self, org_id: str, folder_id: str) -> str | None:
        return self.linked_folders.get((org_id, folder_id))

    async def get_linked_folder_of_collection(
        self, org_id: str, collection_id: str
    ) -> tuple[str, str] | None:
        return self.collection_links.get((org_id, collection_id))

    async def set_folder_sync_state(self, org_id: str, collection_id: str, state: str) -> None:
        self.folder_states[(org_id, collection_id)] = state

    # -- estado por archivo ------------------------------------------------- #

    async def upsert_file_state(self, state: DriveFileState) -> None:
        self.file_states[(state.org_id, state.drive_id, state.file_id)] = state

    async def get_file_state(
        self, org_id: str, drive_id: str, file_id: str
    ) -> DriveFileState | None:
        return self.file_states.get((org_id, drive_id, file_id))

    async def list_pending_file_states(
        self, org_id: str, drive_id: str, limit: int
    ) -> list[DriveFileState]:
        pending = [
            state
            for state in self.file_states.values()
            if state.org_id == org_id and state.drive_id == drive_id and state.state == "pending"
        ]
        return pending[:limit]


class _FakeQueue(QueuePort):
    def __init__(self, *, depth: int = 0) -> None:
        self.enqueued: list[tuple[str, dict[str, Any]]] = []
        self._depth = depth
        self.depth_calls = 0

    async def enqueue(self, task_name: str, payload: dict[str, Any], queue: str = "default") -> str:
        self.enqueued.append((task_name, payload))
        return f"job-{len(self.enqueued)}"

    async def get_status(self, job_id: str) -> dict[str, Any]:  # pragma: no cover - sin uso
        raise NotImplementedError

    async def depth(self, queue: str = "default") -> int:
        self.depth_calls += 1
        return self._depth


class _FakeStorage(StoragePort):
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.deleted: list[str] = []

    async def put_object(
        self,
        bucket: str,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> None:
        self.objects[key] = data

    async def get_object(self, bucket: str, key: str) -> bytes:
        return self.objects[key]

    async def delete_object(self, bucket: str, key: str) -> None:
        self.deleted.append(key)
        self.objects.pop(key, None)


@dataclass
class _Row:
    source_id: str
    collection_id: str
    name: str
    source_type: str
    status: str
    storage_key: str | None
    config: dict[str, Any]


class _FakeSourceWriter(DriveSourceWriterPort):
    def __init__(self) -> None:
        self.rows: dict[str, _Row] = {}
        self.repoint_attempts: list[str] = []

    def add_manual(self, source_id: str, name: str, collection_id: str = COLLECTION) -> None:
        self.rows[source_id] = _Row(
            source_id=source_id,
            collection_id=collection_id,
            name=name,
            source_type="manual",
            status="completed",
            storage_key=f"{ORG}/{source_id}/{name}",
            config={"type": "manual", "filename": name},
        )

    async def find_active_by_name(self, collection_id: str, name: str) -> ActiveSourceRef | None:
        for row in self.rows.values():
            if row.collection_id != collection_id:
                continue
            if row.name.strip().lower() == name.strip().lower():
                return ActiveSourceRef(
                    id=row.source_id,
                    name=row.name,
                    source_type=row.source_type,
                    status=row.status,
                )
        return None

    async def create_source(
        self,
        *,
        org_id: str,
        collection_id: str,
        source_id: str,
        name: str,
        storage_key: str | None,
        config: dict[str, Any],
        status: str = "queued",
    ) -> None:
        self.rows[source_id] = _Row(
            source_id=source_id,
            collection_id=collection_id,
            name=name,
            source_type="google_drive",
            status=status,
            storage_key=storage_key,
            config=config,
        )

    async def repoint_drive_source(
        self,
        *,
        org_id: str,
        source_id: str,
        collection_id: str,
        name: str,
        storage_key: str,
        config: dict[str, Any],
    ) -> bool:
        self.repoint_attempts.append(source_id)
        row = self.rows.get(source_id)
        if row is None or row.source_type != "google_drive":
            return False
        row.name = name
        row.storage_key = storage_key
        row.config = config
        row.status = "queued"
        return True


async def _no_sleep(_seconds: float) -> None:
    """Backoff sin reloj: el test verifica la POLÍTICA de reintento, no la espera."""
    return None


def _use_case(
    *,
    drive: _FakeDrive,
    repository: _FakeSyncRepository,
    queue: _FakeQueue | None = None,
    storage: _FakeStorage | None = None,
    writer: _FakeSourceWriter | None = None,
    max_in_flight: int = 20,
    max_ancestor_hops: int = 10,
    lock_retries: int = 5,
) -> SyncDriveCorpusUseCase:
    return SyncDriveCorpusUseCase(
        drive=drive,
        repository=repository,
        source_writer=writer or _FakeSourceWriter(),
        queue=queue or _FakeQueue(),
        storage=storage or _FakeStorage(),
        raw_bucket=RAW_BUCKET,
        max_in_flight=max_in_flight,
        max_ancestor_hops=max_ancestor_hops,
        lock_retries=lock_retries,
        sleep=_no_sleep,
    )


def _seed_linked_folder(repository: _FakeSyncRepository) -> None:
    repository.linked_folders[(ORG, LINKED_FOLDER)] = COLLECTION
    repository.collection_links[(ORG, COLLECTION)] = (DRIVE, LINKED_FOLDER)


def _seed_cursor(repository: _FakeSyncRepository, token: str = "t0") -> None:
    repository.cursors[(ORG, DRIVE)] = DriveSyncCursor(org_id=ORG, drive_id=DRIVE, page_token=token)


def _seed_pending(
    repository: _FakeSyncRepository, drive: _FakeDrive, count: int, *, content: bytes = b"x"
) -> None:
    """``count`` filas ya drenadas, esperando despacho."""
    for index in range(count):
        file_id = f"p{index}"
        drive.files[file_id] = _doc(file_id, f"doc{index}.docx")
        drive.content[file_id] = content + str(index).encode()
        repository.file_states[(ORG, DRIVE, file_id)] = DriveFileState(
            org_id=ORG,
            drive_id=DRIVE,
            file_id=file_id,
            collection_id=COLLECTION,
            state="pending",
            relative_path=f"Confidencial/doc{index}.docx",
        )


# --------------------------------------------------------------------------- #
# 2.10 / 2.11 — drenar y despachar, y el cursor
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_drive_sync_second_run_processes_nothing_when_no_changes() -> None:
    """spec `drive-sync` §sincronizacion-incremental-por-cursor-de-corpus."""
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    drive = _FakeDrive(pages=[ChangePage(changes=(), new_start_page_token="t0")])
    queue = _FakeQueue()

    result = await _use_case(drive=drive, repository=repository, queue=queue).run(ORG, DRIVE)

    assert result.drained == 0
    assert result.dispatched == 0
    assert queue.enqueued == []
    assert repository.cursors[(ORG, DRIVE)].page_token == "t0"


@pytest.mark.asyncio
async def test_drive_sync_failed_run_does_not_advance_the_cursor() -> None:
    """Un error irrecuperable deja el cursor EXACTAMENTE donde estaba.

    La segunda página levanta DESPUÉS de que la primera ya escribió intención:
    es el caso que distingue "avanzo lo procesado" (incorrecto — el resto de la
    página siguiente se pierde) de "no avanzo nada" (correcto: la corrida
    siguiente vuelve a ver ese cambio).
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    drive = _FakeDrive(
        files={"f1": _doc("f1"), LINKED_FOLDER: _folder(LINKED_FOLDER, "Confidencial")},
        pages=[
            ChangePage(
                changes=(DriveChange(file_id="f1", removed=False, file=_doc("f1")),),
                next_page_token="t1",
            )
        ],
    )
    drive.page_errors["t1"] = DriveUnavailable("502 desde Drive")

    with pytest.raises(DriveUnavailable):
        await _use_case(drive=drive, repository=repository).run(ORG, DRIVE)

    assert repository.cursors[(ORG, DRIVE)].page_token == "t0"


@pytest.mark.asyncio
async def test_drive_sync_materializes_to_the_canonical_storage_key_and_enqueues_ingest_source() -> (
    None
):
    """D14: la red de Drive queda AGUAS ARRIBA de las dos delete-fences.

    El motor escribe el objeto crudo bajo la MISMA clave canonica que usa la
    subida manual (``build_raw_storage_key``) y encola el ``ingest_source`` de
    siempre. ``ingest.py`` e ``IngestDocumentUseCase`` no cambian, asi que este
    test es lo unico que fija que el motor no invente un camino paralelo.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    drive = _FakeDrive(
        files={"f1": _doc("f1"), LINKED_FOLDER: _folder(LINKED_FOLDER, "Confidencial")},
        pages=[
            ChangePage(
                changes=(DriveChange(file_id="f1", removed=False, file=_doc("f1")),),
                new_start_page_token="t1",
            )
        ],
        content={"f1": b"contenido real"},
    )
    queue = _FakeQueue()
    storage = _FakeStorage()
    writer = _FakeSourceWriter()

    result = await _use_case(
        drive=drive, repository=repository, queue=queue, storage=storage, writer=writer
    ).run(ORG, DRIVE)

    assert result.drained == 1
    assert result.dispatched == 1
    assert len(queue.enqueued) == 1
    task_name, payload = queue.enqueued[0]
    assert task_name == "ingest_source"
    source_id = payload["source_id"]
    assert payload["org_id"] == ORG
    assert payload["project_ids"] == [COLLECTION]
    assert payload["source_type"] == "google_drive"
    assert payload["storage_key"] == build_raw_storage_key(ORG, source_id, "acuerdo.docx")
    assert storage.objects[payload["storage_key"]] == b"contenido real"
    assert writer.rows[source_id].source_type == "google_drive"
    state = repository.file_states[(ORG, DRIVE, "f1")]
    assert state.state == "ingested"
    assert state.source_id == source_id
    assert repository.cursors[(ORG, DRIVE)].page_token == "t1"


@pytest.mark.asyncio
async def test_drive_sync_ignores_files_outside_any_linked_folder() -> None:
    """spec `drive-sync` §resolucion-de-carpeta-a-collection-por-ancestros.

    "no se crea ninguna fuente ni ningun estado por archivo" y "la corrida
    termina sin error": las DOS mitades importan. Un motor que levantara aca
    convertiria el contenido ajeno de la unidad en una falla de corrida.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    forastero = _doc("f9", "ajeno.docx", parent="folder-sin-vincular")
    drive = _FakeDrive(
        files={
            "f9": forastero,
            "folder-sin-vincular": _folder("folder-sin-vincular", "Otra"),
        },
        pages=[
            ChangePage(
                changes=(DriveChange(file_id="f9", removed=False, file=forastero),),
                new_start_page_token="t1",
            )
        ],
    )
    queue = _FakeQueue()

    result = await _use_case(drive=drive, repository=repository, queue=queue).run(ORG, DRIVE)

    assert result.drained == 0
    assert repository.file_states == {}
    assert queue.enqueued == []
    assert repository.cursors[(ORG, DRIVE)].page_token == "t1"


# --------------------------------------------------------------------------- #
# 2.14 / 2.15 — el techo es sobre la PROFUNDIDAD DE COLA EN VUELO
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_drive_sync_dispatches_zero_when_the_queue_is_already_at_the_ceiling() -> None:
    """D16 revisada: con la cola en el techo, la corrida despacha CERO.

    Un techo por corrida no acota nada si las corridas se apilan: con
    ``max_jobs = 1`` el tick siguiente agrega N mas sobre una cola que no drenó,
    el backlog crece y R5 vuelve por la puerta de atrás. Lo que determina la
    espera es la cola PENDIENTE, no lo despachado.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    drive = _FakeDrive()
    _seed_pending(repository, drive, 4)
    queue = _FakeQueue(depth=5)

    result = await _use_case(drive=drive, repository=repository, queue=queue, max_in_flight=5).run(
        ORG, DRIVE
    )

    assert result.dispatched == 0
    assert queue.enqueued == []
    assert queue.depth_calls == 1
    assert all(state.state == "pending" for state in repository.file_states.values())


@pytest.mark.asyncio
async def test_drive_sync_dispatch_budget_is_the_remaining_in_flight_capacity() -> None:
    """``max(0, TECHO − profundidad_actual)``, y no el techo entero.

    Este es el test que DISTINGUE las dos lecturas: con la cola a 3 y el techo
    en 5 quedan 2 de presupuesto. Un techo por corrida despacharía 5 y dejaría
    la cola en 8, que es exactamente el apilamiento que D16 corrige.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    drive = _FakeDrive()
    _seed_pending(repository, drive, 7)
    queue = _FakeQueue(depth=3)

    result = await _use_case(drive=drive, repository=repository, queue=queue, max_in_flight=5).run(
        ORG, DRIVE
    )

    assert result.dispatched == 2
    assert len(queue.enqueued) == 2


@pytest.mark.asyncio
async def test_drive_sync_run_respects_the_configured_item_ceiling() -> None:
    """spec `drive-sync`: "procesa exactamente el techo y deja el resto pendiente".

    Se escribe con **profundidad de cola = 0**, que es el único caso donde el
    techo por corrida y el techo de cola en vuelo coinciden (tasks §0.3). Por
    eso este test NO tuvo un RED propio: pasa bajo las dos lecturas por
    construcción, y quien separa una de la otra es el test de arriba.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    drive = _FakeDrive()
    _seed_pending(repository, drive, 7)
    queue = _FakeQueue(depth=0)

    result = await _use_case(drive=drive, repository=repository, queue=queue, max_in_flight=3).run(
        ORG, DRIVE
    )

    assert result.dispatched == 3
    assert len(queue.enqueued) == 3
    pendientes = [s for s in repository.file_states.values() if s.state == "pending"]
    assert len(pendientes) == 4


# --------------------------------------------------------------------------- #
# 2.17 / 2.18 — resolucion de ancestros, cache y su invalidacion
# --------------------------------------------------------------------------- #


def _nested_drive() -> _FakeDrive:
    """`Confidencial/Contratos/2026/acuerdo.docx` — tres saltos hasta la vinculada."""
    anidado = _doc("f7", "acuerdo.docx", parent="folder-2026")
    return _FakeDrive(
        files={
            "f7": anidado,
            "folder-2026": _folder("folder-2026", "2026", parent="folder-contratos"),
            "folder-contratos": _folder("folder-contratos", "Contratos", parent=LINKED_FOLDER),
            LINKED_FOLDER: _folder(LINKED_FOLDER, "Confidencial"),
        },
        pages=[
            ChangePage(
                changes=(DriveChange(file_id="f7", removed=False, file=anidado),),
                new_start_page_token="t1",
            )
        ],
        content={"f7": b"anidado"},
    )


@pytest.mark.asyncio
async def test_drive_sync_attributes_a_nested_file_to_its_linked_ancestor_folder() -> None:
    """spec `drive-sync`: la fuente pertenece a la collection de la VINCULADA.

    El feed es por unidad y la unidad de vinculacion del producto es la carpeta,
    asi que sin subir por la cadena de ancestros todo archivo que no cuelgue
    directo de la carpeta vinculada queda fuera del corpus en silencio.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    drive = _nested_drive()
    queue = _FakeQueue()

    result = await _use_case(drive=drive, repository=repository, queue=queue).run(ORG, DRIVE)

    assert result.drained == 1
    assert repository.file_states[(ORG, DRIVE, "f7")].collection_id == COLLECTION
    assert queue.enqueued[0][1]["project_ids"] == [COLLECTION]


@pytest.mark.asyncio
async def test_drive_sync_stores_the_full_relative_path_including_the_first_segment() -> None:
    """spec `drive-sync` §ruta-relativa-almacenada-completa.

    El recorte del primer segmento clasificado es una regla de PRESENTACION y
    vive en el serializador (D19); el dato almacenado lo conserva. Recortarlo
    aca lo perderia para los demas lectores de la misma fila.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    drive = _nested_drive()

    await _use_case(drive=drive, repository=repository).run(ORG, DRIVE)

    state = repository.file_states[(ORG, DRIVE, "f7")]
    assert state.relative_path == "Confidencial/Contratos/2026/acuerdo.docx"


@pytest.mark.asyncio
async def test_drive_sync_caches_every_folder_of_the_resolved_chain() -> None:
    """ "la resolucion de ancestros MUST ejecutarse solo para padres desconocidos".

    Se cachea la cadena ENTERA, no solo el padre inmediato, y cada entrada lleva
    su arista hacia arriba: sin la arista, mover una carpeta no puede invalidar
    a sus descendientes y un archivo anidado seguiria resolviendo a la
    sensibilidad vieja indefinidamente.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    drive = _nested_drive()

    await _use_case(drive=drive, repository=repository).run(ORG, DRIVE)

    cacheadas = {fid: m for (_, fid), m in repository.folder_map.items()}
    assert set(cacheadas) == {"folder-2026", "folder-contratos", LINKED_FOLDER}
    assert cacheadas["folder-2026"].parent_folder_id == "folder-contratos"
    assert cacheadas["folder-contratos"].parent_folder_id == LINKED_FOLDER
    # La vinculada es la FRONTERA del corpus y se marca con la arista en None:
    # es lo que permite parar la caminata sin volver a preguntar `collections`.
    assert cacheadas[LINKED_FOLDER].parent_folder_id is None
    assert all(m.collection_id == COLLECTION for m in cacheadas.values())


@pytest.mark.asyncio
async def test_drive_sync_ancestor_walk_stops_at_the_configured_hop_ceiling() -> None:
    """Un ciclo o una jerarquia patologica NO cuelga la corrida.

    Agotado el techo, el archivo se trata como cualquier otro sin carpeta
    vinculada ancestro: se ignora sin error y sin dejar estado.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    profundo = _doc("f8", "hondo.docx", parent="nivel-0")
    files: dict[str, DriveFile] = {"f8": profundo}
    for nivel in range(12):
        files[f"nivel-{nivel}"] = _folder(
            f"nivel-{nivel}", f"N{nivel}", parent=f"nivel-{nivel + 1}"
        )
    files["nivel-12"] = _folder("nivel-12", "N12", parent=LINKED_FOLDER)
    files[LINKED_FOLDER] = _folder(LINKED_FOLDER, "Confidencial")
    drive = _FakeDrive(
        files=files,
        pages=[
            ChangePage(
                changes=(DriveChange(file_id="f8", removed=False, file=profundo),),
                new_start_page_token="t1",
            )
        ],
    )
    queue = _FakeQueue()

    result = await _use_case(
        drive=drive, repository=repository, queue=queue, max_ancestor_hops=3
    ).run(ORG, DRIVE)

    assert result.drained == 0
    assert repository.file_states == {}
    assert queue.enqueued == []


@pytest.mark.asyncio
async def test_drive_sync_folder_move_invalidates_the_cached_descendants() -> None:
    """Una carpeta que aparece en el feed invalida su subarbol cacheado.

    Se invalida ante CUALQUIER evento de carpeta y no solo ante un movimiento
    detectado, porque el feed no dice que cambio: distinguirlo exigiria un
    `files.get` por evento de carpeta para ahorrar una re-resolucion perezosa
    que ya es barata. Conservador en la direccion correcta -- lo caro es la
    entrada rancia, que sobre-expone.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    repository.folder_map[(ORG, LINKED_FOLDER)] = DriveFolderMapping(
        org_id=ORG, folder_id=LINKED_FOLDER, collection_id=COLLECTION, parent_folder_id=None
    )
    repository.folder_map[(ORG, "folder-contratos")] = DriveFolderMapping(
        org_id=ORG,
        folder_id="folder-contratos",
        collection_id=COLLECTION,
        parent_folder_id=LINKED_FOLDER,
    )
    repository.folder_map[(ORG, "folder-2026")] = DriveFolderMapping(
        org_id=ORG,
        folder_id="folder-2026",
        collection_id=COLLECTION,
        parent_folder_id="folder-contratos",
    )
    movida = _folder("folder-contratos", "Contratos", parent=LINKED_FOLDER)
    drive = _FakeDrive(
        files={"folder-contratos": movida},
        pages=[
            ChangePage(
                changes=(DriveChange(file_id="folder-contratos", removed=False, file=movida),),
                new_start_page_token="t1",
            )
        ],
    )

    result = await _use_case(drive=drive, repository=repository).run(ORG, DRIVE)

    assert result.drained == 0
    assert (ORG, "folder-contratos") not in repository.folder_map
    assert (ORG, "folder-2026") not in repository.folder_map, "el descendiente tambien"
    assert (ORG, LINKED_FOLDER) in repository.folder_map, "el ancestro NO se toca"
