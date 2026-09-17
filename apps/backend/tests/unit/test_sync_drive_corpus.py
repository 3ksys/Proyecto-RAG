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
        self.name_lookups: list[str] = []
        self.renames: list[tuple[str, str]] = []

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
        self.name_lookups.append(name)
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
        # El doble LEVANTA ante un id repetido, igual que el INSERT real. La
        # version permisiva de este metodo hacia pasar
        # `test_drive_sync_reingests_when_exported_content_hash_changes` por
        # accidente: sobrescribia la fila y dejaba `len(rows) == 1`, mientras que
        # en produccion el mismo camino habria violado la PK. Un doble mas
        # permisivo que la base es un test que no puede fallar donde importa.
        if source_id in self.rows:
            raise AssertionError(
                f"create_source sobre un source_id existente ({source_id}): "
                "la reingesta va por repoint_drive_source, no por INSERT"
            )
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

    async def rename_drive_source(
        self, *, org_id: str, source_id: str, collection_id: str, name: str
    ) -> bool:
        self.renames.append((source_id, name))
        row = self.rows.get(source_id)
        if row is None or row.source_type != "google_drive":
            return False
        row.name = name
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


# --------------------------------------------------------------------------- #
# 2.19 - 2.23 — sincronizacion inicial: BFS, token antes del listado, reintentos
# --------------------------------------------------------------------------- #


def _initial_drive(children: dict[str, list[DriveFile]]) -> _FakeDrive:
    files: dict[str, DriveFile] = {LINKED_FOLDER: _folder(LINKED_FOLDER, "Confidencial")}
    for hijos in children.values():
        for hijo in hijos:
            files[hijo.file_id] = hijo
    return _FakeDrive(files=files, children=children, start_page_token="tok-inicial")


@pytest.mark.asyncio
async def test_initial_sync_ingests_content_that_predates_the_link() -> None:
    """spec `drive-sync` §sincronizacion-inicial-de-una-carpeta-recien-vinculada.

    `changes.list` solo informa lo POSTERIOR al cursor, asi que el contenido que
    ya estaba en la carpeta cuando se la vinculo no aparece nunca en el feed. Un
    motor puramente por cursor dejaria la carpeta vacia para siempre — y es el
    caso de Tekiio, donde el contenido preexiste al vinculo.
    """
    repository = _FakeSyncRepository()
    _seed_linked_folder(repository)
    previos = [_doc(f"viejo{i}", f"previo{i}.docx") for i in range(3)]
    drive = _initial_drive({LINKED_FOLDER: previos})
    for archivo in previos:
        drive.content[archivo.file_id] = f"contenido {archivo.file_id}".encode()
    queue = _FakeQueue()
    writer = _FakeSourceWriter()
    caso = _use_case(drive=drive, repository=repository, queue=queue, writer=writer)

    inicial = await caso.run_initial_sync(ORG, COLLECTION)

    assert inicial.listed == 3
    assert inicial.deferred is False
    assert all(s.state == "pending" for s in repository.file_states.values())

    # El despacho lo hace el cron, con el MISMO techo: no hay camino paralelo.
    await caso.run(ORG, DRIVE)

    assert len(queue.enqueued) == 3
    assert len(writer.rows) == 3
    assert repository.folder_states[(ORG, COLLECTION)] == "activa"


@pytest.mark.asyncio
async def test_initial_sync_does_not_touch_the_corpus_cursor() -> None:
    """Pisar el cursor del corpus con el resultado de un listado PARCIAL haria
    perder cambios de las otras carpetas vinculadas de la misma unidad."""
    repository = _FakeSyncRepository()
    _seed_linked_folder(repository)
    _seed_cursor(repository, "t-corpus")
    drive = _initial_drive({LINKED_FOLDER: [_doc("v1", "previo.docx")]})

    await _use_case(drive=drive, repository=repository).run_initial_sync(ORG, COLLECTION)

    assert repository.cursors[(ORG, DRIVE)].page_token == "t-corpus"


@pytest.mark.asyncio
async def test_initial_sync_takes_the_start_page_token_before_listing() -> None:
    """D23, y el orden es TODO el requisito.

    Si se lista primero y se toma el token despues, todo cambio ocurrido durante
    el listado se pierde PARA SIEMPRE: no esta en el listado (ya paso por ahi) ni
    en el feed (el token es posterior). Al reves el solapamiento es inofensivo,
    porque el dedupe por hash y el upsert de estado son idempotentes. Un
    solapamiento se absorbe; un hueco no se detecta.

    Por eso el doble ORDENA las llamadas y el assert compara indices: que las dos
    ocurran no alcanza.
    """
    repository = _FakeSyncRepository()
    _seed_linked_folder(repository)
    drive = _initial_drive({LINKED_FOLDER: [_doc("v1", "previo.docx")]})

    await _use_case(drive=drive, repository=repository).run_initial_sync(ORG, COLLECTION)

    nombres = drive.call_names()
    assert "get_start_page_token" in nombres
    assert "list_folder_children" in nombres
    assert nombres.index("get_start_page_token") < nombres.index("list_folder_children")
    assert repository.cursors[(ORG, DRIVE)].page_token == "tok-inicial"


@pytest.mark.asyncio
async def test_initial_sync_releases_the_corpus_lock_before_listing() -> None:
    """El lock cubre SOLO la toma del token (D21).

    El listado de una carpeta grande son minutos; un lock que lo cubriera dejaria
    la ventana de espera de D24 en minutos en vez de segundos, y ningun
    presupuesto de reintentos razonable la cubriria.
    """
    repository = _FakeSyncRepository()
    _seed_linked_folder(repository)
    drive = _initial_drive({LINKED_FOLDER: [_doc("v1", "previo.docx")]})
    liberaciones: list[int] = []
    original_release = repository.release_corpus_lock

    async def _registrando_release(org_id: str, drive_id: str) -> None:
        liberaciones.append(len([n for n in drive.call_names() if n == "list_folder_children"]))
        await original_release(org_id, drive_id)

    repository.release_corpus_lock = _registrando_release  # type: ignore[method-assign]

    await _use_case(drive=drive, repository=repository).run_initial_sync(ORG, COLLECTION)

    assert liberaciones == [0], "el lock se solto ANTES del primer listado"


@pytest.mark.asyncio
async def test_drive_initial_sync_lists_subfolders_breadth_first() -> None:
    """Q6: el filtro por `parents` da UN SOLO NIVEL, asi que la recursion es del
    llamante. Se hace BFS nivel por nivel.

    El assert compara la SECUENCIA de carpetas listadas, que es lo unico que
    distingue BFS de DFS: con DFS el orden seria R, S1, S3, S2.
    """
    repository = _FakeSyncRepository()
    _seed_linked_folder(repository)
    s1 = _folder("sub-1", "Contratos", parent=LINKED_FOLDER)
    s2 = _folder("sub-2", "Actas", parent=LINKED_FOLDER)
    s3 = _folder("sub-3", "2026", parent="sub-1")
    drive = _initial_drive(
        {
            LINKED_FOLDER: [_doc("a", "a.docx"), s1, s2],
            "sub-1": [s3, _doc("b", "b.docx", parent="sub-1")],
            "sub-2": [_doc("c", "c.docx", parent="sub-2")],
            "sub-3": [_doc("d", "d.docx", parent="sub-3")],
        }
    )

    resultado = await _use_case(drive=drive, repository=repository).run_initial_sync(
        ORG, COLLECTION
    )

    listadas = [fid for nombre, fid in drive.calls if nombre == "list_folder_children"]
    assert listadas == [LINKED_FOLDER, "sub-1", "sub-2", "sub-3"]
    assert resultado.listed == 4
    assert (
        repository.file_states[(ORG, DRIVE, "d")].relative_path
        == "Confidencial/Contratos/2026/d.docx"
    )


@pytest.mark.asyncio
async def test_initial_sync_retries_instead_of_skipping_when_the_corpus_lock_is_held() -> None:
    """spec: "reintenta y termina ejecutandose"; descartarla en silencio devuelve
    exactamente el problema que el encolado resuelve."""
    repository = _FakeSyncRepository(lock_held_times=3)
    _seed_linked_folder(repository)
    drive = _initial_drive({LINKED_FOLDER: [_doc("v1", "previo.docx")]})

    resultado = await _use_case(
        drive=drive, repository=repository, lock_retries=5
    ).run_initial_sync(ORG, COLLECTION)

    assert repository.lock_attempts == 4
    assert repository.lock_acquisitions == 1
    assert resultado.deferred is False
    assert resultado.listed == 1


@pytest.mark.asyncio
async def test_initial_sync_leaves_the_folder_pending_after_exhausting_retries() -> None:
    """Agotados los intentos la carpeta queda **pendiente**, NO "error".

    El numero de reintentos deja de ser load-bearing justamente porque no es la
    unica red: con el cron como backstop el peor caso es un tick de demora, no
    una carpeta sin sincronizar para siempre.
    """
    repository = _FakeSyncRepository(lock_held_times=99)
    _seed_linked_folder(repository)
    drive = _initial_drive({LINKED_FOLDER: [_doc("v1", "previo.docx")]})

    resultado = await _use_case(
        drive=drive, repository=repository, lock_retries=5
    ).run_initial_sync(ORG, COLLECTION)

    assert repository.lock_attempts == 5
    assert resultado.deferred is True
    assert resultado.listed == 0
    assert repository.folder_states[(ORG, COLLECTION)] == "pendiente"
    assert "list_folder_children" not in drive.call_names()


@pytest.mark.asyncio
async def test_initial_sync_and_cron_run_produce_a_single_source_for_the_same_file() -> None:
    """La inicial y el cron pueden ver el MISMO archivo; el resultado es UNA sola
    fuente, porque la correspondencia es por `file_id` y el upsert de estado es
    idempotente."""
    repository = _FakeSyncRepository()
    _seed_linked_folder(repository)
    compartido = _doc("compartido", "acta.docx")
    drive = _initial_drive({LINKED_FOLDER: [compartido]})
    drive.content["compartido"] = b"acta"
    drive.pages = [
        ChangePage(
            changes=(DriveChange(file_id="compartido", removed=False, file=compartido),),
            new_start_page_token="t1",
        )
    ]
    queue = _FakeQueue()
    writer = _FakeSourceWriter()
    caso = _use_case(drive=drive, repository=repository, queue=queue, writer=writer)

    await caso.run_initial_sync(ORG, COLLECTION)
    await caso.run(ORG, DRIVE)

    assert len(writer.rows) == 1
    assert len(queue.enqueued) == 1
    assert repository.file_states[(ORG, DRIVE, "compartido")].state == "ingested"


# --------------------------------------------------------------------------- #
# 2.24 / 2.25 / 2.26 — dedupe por hash, materializacion y export de nativos
# --------------------------------------------------------------------------- #

GOOGLE_DOC_MIME = "application/vnd.google-apps.document"
GOOGLE_SHEET_MIME = "application/vnd.google-apps.spreadsheet"
GOOGLE_SLIDES_MIME = "application/vnd.google-apps.presentation"
GOOGLE_FORM_MIME = "application/vnd.google-apps.form"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _feed_for(file: DriveFile, token: str = "t1") -> list[ChangePage]:
    return [
        ChangePage(
            changes=(DriveChange(file_id=file.file_id, removed=False, file=file),),
            new_start_page_token=token,
        )
    ]


@pytest.mark.asyncio
async def test_drive_sync_does_not_reingest_when_exported_content_hash_is_unchanged() -> None:
    """spec `drive-sync` §dedupe-por-hash-del-contenido-exportado.

    Abrir y volver a guardar un Google Doc mueve `modifiedTime` con CERO cambio
    real. Reingestar por esa senal cuesta re-embeddear el documento entero, y
    con una unidad compartida viva eso pasa todos los dias.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    archivo = _doc("f1", "acuerdo.docx")
    drive = _FakeDrive(
        files={"f1": archivo, LINKED_FOLDER: _folder(LINKED_FOLDER, "Confidencial")},
        pages=_feed_for(archivo),
        content={"f1": b"mismo contenido"},
    )
    queue = _FakeQueue()
    storage = _FakeStorage()
    writer = _FakeSourceWriter()
    caso = _use_case(
        drive=drive, repository=repository, queue=queue, storage=storage, writer=writer
    )

    await caso.run(ORG, DRIVE)
    assert len(queue.enqueued) == 1
    primer_hash = repository.file_states[(ORG, DRIVE, "f1")].content_hash
    assert primer_hash is not None

    # Segunda corrida: `modifiedTime` cambio, el contenido exportado NO.
    tocado = DriveFile(
        file_id="f1",
        name="acuerdo.docx",
        mime_type=DOCX_MIME,
        parents=(LINKED_FOLDER,),
        modified_time="2026-09-16T12:00:00Z",
    )
    drive.files["f1"] = tocado
    drive.pages = _feed_for(tocado, token="t2")

    await caso.run(ORG, DRIVE)

    assert len(queue.enqueued) == 1, "no se encolo ninguna reingesta"
    assert len(writer.rows) == 1
    assert repository.file_states[(ORG, DRIVE, "f1")].state == "ingested"
    assert repository.file_states[(ORG, DRIVE, "f1")].content_hash == primer_hash


@pytest.mark.asyncio
async def test_drive_sync_reingests_when_exported_content_hash_changes() -> None:
    """Triangulacion del anterior: si el contenido cambia DE VERDAD, si reingesta.

    Sin este par, un motor que nunca reingesta pasaria el test de arriba.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    archivo = _doc("f1", "acuerdo.docx")
    drive = _FakeDrive(
        files={"f1": archivo, LINKED_FOLDER: _folder(LINKED_FOLDER, "Confidencial")},
        pages=_feed_for(archivo),
        content={"f1": b"version uno"},
    )
    queue = _FakeQueue()
    writer = _FakeSourceWriter()
    caso = _use_case(drive=drive, repository=repository, queue=queue, writer=writer)

    await caso.run(ORG, DRIVE)
    source_id = queue.enqueued[0][1]["source_id"]

    drive.content["f1"] = b"version dos, mas larga"
    drive.pages = _feed_for(archivo, token="t2")

    await caso.run(ORG, DRIVE)

    assert len(queue.enqueued) == 2
    assert queue.enqueued[1][1]["source_id"] == source_id, "el MISMO source_id (ADR-021)"
    assert len(writer.rows) == 1, "no se creo una fuente nueva por version"


@pytest.mark.asyncio
async def test_google_native_file_is_exported_not_downloaded() -> None:
    """D18: nativos a MIMEs YA registrados, cero parsers nuevos.

    `text/markdown` seria mejor para chunking, pero es un export mas nuevo y la
    ruta entera esta sin evidencia real (R3). Se elige el export con mas
    kilometraje y parser probado.
    """
    esperado = {
        GOOGLE_DOC_MIME: DOCX_MIME,
        GOOGLE_SHEET_MIME: XLSX_MIME,
        GOOGLE_SLIDES_MIME: "application/pdf",
    }
    for nativo, export_mime in esperado.items():
        repository = _FakeSyncRepository()
        _seed_cursor(repository)
        _seed_linked_folder(repository)
        archivo = _doc("nat", "Acta de reunion", mime=nativo)
        drive = _FakeDrive(
            files={"nat": archivo, LINKED_FOLDER: _folder(LINKED_FOLDER, "Confidencial")},
            pages=_feed_for(archivo),
            content={"nat": b"exportado"},
        )
        queue = _FakeQueue()
        writer = _FakeSourceWriter()

        await _use_case(drive=drive, repository=repository, queue=queue, writer=writer).run(
            ORG, DRIVE
        )

        assert drive.export_calls == [("nat", export_mime)], f"nativo {nativo}"
        assert drive.download_calls == [], "un nativo NO se descarga"
        payload = queue.enqueued[0][1]
        assert payload["config"]["content_type"] == export_mime
        assert repository.file_states[(ORG, DRIVE, "nat")].export_mime == export_mime


@pytest.mark.asyncio
async def test_unmapped_native_mime_fails_the_source_instead_of_ingesting_empty() -> None:
    """Un nativo sin export mapeado (un Form) NO se ingiere vacio.

    Se crea la fuente en `failed` con su motivo, que es lo que la proyeccion de
    §0.1 publica como `ingestion_error`: el Admin ve QUE archivo y POR QUE, en
    vez de un documento sin contenido que responde consultas con nada.

    Y NO se encola: encolar un objeto que nunca se escribio dejaria la fuente
    `queued` para siempre, indistinguible de una cola lenta.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    formulario = _doc("form1", "Encuesta", mime=GOOGLE_FORM_MIME)
    drive = _FakeDrive(
        files={"form1": formulario, LINKED_FOLDER: _folder(LINKED_FOLDER, "Confidencial")},
        pages=_feed_for(formulario),
    )
    queue = _FakeQueue()
    storage = _FakeStorage()
    writer = _FakeSourceWriter()

    await _use_case(
        drive=drive, repository=repository, queue=queue, storage=storage, writer=writer
    ).run(ORG, DRIVE)

    assert drive.export_calls == []
    assert drive.download_calls == []
    assert queue.enqueued == []
    assert storage.objects == {}
    fila = next(iter(writer.rows.values()))
    assert fila.status == "failed"
    assert GOOGLE_FORM_MIME in str(fila.config.get("error", ""))
    # La fila de estado NO queda `pending`: si quedara, cada corrida gastaria un
    # lugar del techo reintentando un export que no existe.
    assert repository.file_states[(ORG, DRIVE, "form1")].state == "ingested"


@pytest.mark.asyncio
async def test_exported_native_gets_the_extension_of_its_export_mime() -> None:
    """Un Google Doc no tiene extension en Drive.

    Sin agregarla, la fuente se llama `Acta de reunion` y la clave cruda termina
    sin extension, que es justo el dato con el que un humano decide si el archivo
    que ve en la lista es el que subio.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    archivo = _doc("nat", "Acta de reunion", mime=GOOGLE_DOC_MIME)
    drive = _FakeDrive(
        files={"nat": archivo, LINKED_FOLDER: _folder(LINKED_FOLDER, "Confidencial")},
        pages=_feed_for(archivo),
        content={"nat": b"exportado"},
    )
    queue = _FakeQueue()
    writer = _FakeSourceWriter()

    await _use_case(drive=drive, repository=repository, queue=queue, writer=writer).run(ORG, DRIVE)

    payload = queue.enqueued[0][1]
    assert payload["config"]["filename"].endswith(".docx")
    assert payload["storage_key"].endswith(".docx")
    assert next(iter(writer.rows.values())).name.endswith(".docx")


# --------------------------------------------------------------------------- #
# 2.27 / 2.28 / 2.29 — reingesta, colisiones de nombre y fuentes manuales
# --------------------------------------------------------------------------- #

MANUAL_ID = "44444444-4444-4444-4444-444444444444"


@pytest.mark.asyncio
async def test_drive_sync_content_change_reingests_the_same_source_id() -> None:
    """spec `reingestion`: se REUSA el `source_id`, no se crea una fuente por version.

    Los chunks viejos quedan soft-deleteados y la version se incrementa por el
    camino YA probado del worker; este motor nunca escribe `chunks` ni `version`.
    Duplicar ese trabajo aca seria una segunda implementacion de lo unico que
    este repo mas necesita tener una sola vez.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    archivo = _doc("f1", "acuerdo.docx")
    drive = _FakeDrive(
        files={"f1": archivo, LINKED_FOLDER: _folder(LINKED_FOLDER, "Confidencial")},
        pages=_feed_for(archivo),
        content={"f1": b"v1"},
    )
    queue = _FakeQueue()
    writer = _FakeSourceWriter()
    caso = _use_case(drive=drive, repository=repository, queue=queue, writer=writer)

    await caso.run(ORG, DRIVE)
    source_id = queue.enqueued[0][1]["source_id"]

    drive.content["f1"] = b"v2 distinto"
    drive.pages = _feed_for(archivo, token="t2")
    await caso.run(ORG, DRIVE)

    assert writer.repoint_attempts == [source_id]
    assert len(writer.rows) == 1
    assert writer.rows[source_id].status == "queued"
    assert queue.enqueued[1][1]["source_id"] == source_id


@pytest.mark.asyncio
async def test_drive_rename_updates_the_existing_source_instead_of_creating_one() -> None:
    """La correspondencia es por `file_id`, NUNCA por nombre.

    Y un renombre con contenido identico NO reingesta: se sincroniza el nombre
    visible y nada mas. Re-subir el objeto bajo una clave nueva y re-encolar
    costaria re-embeddear el documento entero por un cambio de rotulo — que es el
    mismo desperdicio que D7 evita para `modifiedTime`.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    archivo = _doc("f1", "acuerdo.docx")
    drive = _FakeDrive(
        files={"f1": archivo, LINKED_FOLDER: _folder(LINKED_FOLDER, "Confidencial")},
        pages=_feed_for(archivo),
        content={"f1": b"contenido estable"},
    )
    queue = _FakeQueue()
    storage = _FakeStorage()
    writer = _FakeSourceWriter()
    caso = _use_case(
        drive=drive, repository=repository, queue=queue, storage=storage, writer=writer
    )

    await caso.run(ORG, DRIVE)
    source_id = queue.enqueued[0][1]["source_id"]
    clave_original = writer.rows[source_id].storage_key
    objetos_antes = dict(storage.objects)

    renombrado = _doc("f1", "acuerdo-firmado.docx")
    drive.files["f1"] = renombrado
    drive.pages = _feed_for(renombrado, token="t2")
    await caso.run(ORG, DRIVE)

    assert len(writer.rows) == 1, "la cantidad de fuentes NO cambia"
    assert writer.rows[source_id].name == "acuerdo-firmado.docx"
    assert len(queue.enqueued) == 1, "un renombre no reingesta"
    assert writer.rows[source_id].storage_key == clave_original
    assert storage.objects == objetos_antes


@pytest.mark.asyncio
async def test_drive_sync_reingestion_performs_no_physical_delete() -> None:
    """ADR-021 / R2: ni un `delete_object` ni un borrado destructivo de fuente.

    Se assertar la AUSENCIA de escrituras destructivas, no un status: un status
    puede quedar bien mientras el objeto ya se fue.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    archivo = _doc("f1", "acuerdo.docx")
    drive = _FakeDrive(
        files={"f1": archivo, LINKED_FOLDER: _folder(LINKED_FOLDER, "Confidencial")},
        pages=_feed_for(archivo),
        content={"f1": b"v1"},
    )
    storage = _FakeStorage()
    writer = _FakeSourceWriter()
    caso = _use_case(drive=drive, repository=repository, storage=storage, writer=writer)

    await caso.run(ORG, DRIVE)
    drive.content["f1"] = b"v2 distinto y mas largo"
    drive.pages = _feed_for(archivo, token="t2")
    await caso.run(ORG, DRIVE)

    assert storage.deleted == []
    assert len(storage.objects) == 1, "la copia cruda anterior comparte clave, no se purga"
    assert not hasattr(writer, "deleted"), "el port del motor no expresa borrado"


@pytest.mark.asyncio
async def test_sync_matches_by_file_id_and_skips_name_duplicate_detection() -> None:
    """Un archivo YA conocido no dispara el flujo de duplicado por nombre.

    El motor no es un caller HTTP: no tiene con quien hacer el viaje de
    confirmacion que usa el 409. Para un `file_id` conocido la pregunta ni
    siquiera se hace.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    archivo = _doc("f1", "Informe.pdf", mime="application/pdf")
    drive = _FakeDrive(
        files={"f1": archivo, LINKED_FOLDER: _folder(LINKED_FOLDER, "Confidencial")},
        pages=_feed_for(archivo),
        content={"f1": b"v1"},
    )
    writer = _FakeSourceWriter()
    caso = _use_case(drive=drive, repository=repository, writer=writer)
    await caso.run(ORG, DRIVE)
    source_id = next(iter(writer.rows))

    # Recien AHORA aparece una manual homonima, y el archivo de Drive cambia.
    writer.add_manual(MANUAL_ID, "Informe.pdf")
    writer.name_lookups.clear()
    drive.content["f1"] = b"v2"
    drive.pages = _feed_for(archivo, token="t2")

    await caso.run(ORG, DRIVE)

    assert writer.name_lookups == [], "no se evaluo colision por nombre"
    assert writer.repoint_attempts == [source_id]
    assert writer.rows[source_id].name == "Informe.pdf"


@pytest.mark.asyncio
async def test_sync_name_collision_resolves_by_suffix_without_confirmation() -> None:
    """Colision con una fuente DISTINTA: sufijo de version, sin confirmacion.

    La resolucion por sufijo ya es la que manda la politica vigente para todo lo
    que no sea `manual` + multipart. Lo que falta cubrir es que el sync no tiene
    interlocutor: no puede devolver un 409 y esperar. Una colision MUST NOT
    abortar la corrida ni dejar el archivo sin ingerir.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    archivo = _doc("f1", "Informe.pdf", mime="application/pdf")
    drive = _FakeDrive(
        files={"f1": archivo, LINKED_FOLDER: _folder(LINKED_FOLDER, "Confidencial")},
        pages=_feed_for(archivo),
        content={"f1": b"de drive"},
    )
    queue = _FakeQueue()
    writer = _FakeSourceWriter()
    writer.add_manual(MANUAL_ID, "Informe.pdf")

    resultado = await _use_case(drive=drive, repository=repository, queue=queue, writer=writer).run(
        ORG, DRIVE
    )

    assert resultado.dispatched == 1
    creada = next(fila for sid, fila in writer.rows.items() if sid != MANUAL_ID)
    assert creada.name == "Informe.pdf (2)"
    assert len(queue.enqueued) == 1
    # El sufijo vive en el NOMBRE VISIBLE, no en la clave cruda: meterlo ahi
    # empujaria un espacio y dos parentesis dentro de la key de S3, y el
    # contrato de `build_raw_storage_key` --recibe el basename SANITIZADO-- es lo
    # que mantiene al purgado del DELETE y al worker apuntando al mismo objeto.
    assert queue.enqueued[0][1]["config"]["filename"] == "Informe.pdf"
    assert queue.enqueued[0][1]["storage_key"].endswith("/Informe.pdf")


@pytest.mark.asyncio
async def test_sync_never_overwrites_a_manual_source() -> None:
    """La manual conserva su fila, su clave cruda y su tipo.

    No hay camino de sobrescritura que ejercitar: `repoint_drive_source` esta
    guardado por `source_type = 'google_drive'`, asi que una fila manual
    simplemente no matchea. La garantia es estructural, no una regla para
    acordarse.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    archivo = _doc("f1", "Informe.pdf", mime="application/pdf")
    drive = _FakeDrive(
        files={"f1": archivo, LINKED_FOLDER: _folder(LINKED_FOLDER, "Confidencial")},
        pages=_feed_for(archivo),
        content={"f1": b"de drive"},
    )
    storage = _FakeStorage()
    writer = _FakeSourceWriter()
    writer.add_manual(MANUAL_ID, "Informe.pdf")
    clave_manual = writer.rows[MANUAL_ID].storage_key

    await _use_case(drive=drive, repository=repository, storage=storage, writer=writer).run(
        ORG, DRIVE
    )

    assert MANUAL_ID not in writer.repoint_attempts
    assert writer.rows[MANUAL_ID].source_type == "manual"
    assert writer.rows[MANUAL_ID].storage_key == clave_manual
    assert writer.rows[MANUAL_ID].status == "completed"
    assert clave_manual not in storage.objects, "no se piso su objeto crudo"


@pytest.mark.asyncio
async def test_manual_source_survives_a_full_drive_sync_run() -> None:
    """Una manual NO aparece en el feed de Drive, y su ausencia NO es una senal.

    Interpretarla como huerfana es el modo de falla que borraria contenido que un
    humano subio a mano.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    archivo = _doc("f1", "acuerdo.docx")
    drive = _FakeDrive(
        files={"f1": archivo, LINKED_FOLDER: _folder(LINKED_FOLDER, "Confidencial")},
        pages=_feed_for(archivo),
        content={"f1": b"de drive"},
    )
    writer = _FakeSourceWriter()
    writer.add_manual(MANUAL_ID, "subida-a-mano.pdf")
    antes = dict(vars(writer.rows[MANUAL_ID]))

    await _use_case(drive=drive, repository=repository, writer=writer).run(ORG, DRIVE)

    assert vars(writer.rows[MANUAL_ID]) == antes, "ni un campo cambio"
    assert MANUAL_ID not in writer.repoint_attempts
    # Y no se le fabrico estado de sync: el motor opera SOLO sobre filas de Drive.
    assert all(s.source_id != MANUAL_ID for s in repository.file_states.values())
