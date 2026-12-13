"""Dobles de los cinco puertos que usa el motor de sync de Drive.

Andamiaje de tests, NO codigo de produccion.

POR QUE VIVEN ACA Y NO EN EL ARCHIVO QUE LOS ESTRENO
-----------------------------------------------------
El clusterD los escribio dentro de `tests/unit/test_sync_drive_corpus.py`. El
clusterE (la maquina de estados) necesita exactamente los mismos dobles, y
copiarlos habria repetido el defecto que este ciclo ya midio: la primera version
de `_FakeSourceWriter` era MAS PERMISIVA que la base y hacia pasar un test por
accidente. Dos copias de un doble son dos definiciones de "asi se comporta la
base", libres de divergir sin que ningun test lo note.

Los nombres son publicos (`FakeDrive`, no `_FakeDrive`): un doble importado
desde otro modulo no es privado, y el guion bajo solo servia mientras vivio en
un unico archivo.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Any

from mobeats_kb.application.services.drive_sync_events import (
    EVENT_PAYLOAD_KEYS,
    EVENT_SEVERITY,
)
from mobeats_kb.application.use_cases.sync_drive_corpus import SyncDriveCorpusUseCase
from mobeats_kb.ports.drive_port import (
    ChangePage,
    DriveFile,
    DrivePort,
    DriveTarget,
    FilePage,
)
from mobeats_kb.ports.drive_source_writer_port import DriveSourceWriterPort
from mobeats_kb.ports.drive_sync_event_log_port import (
    CorpusRunHealth,
    DriveSyncEvent,
    DriveSyncEventLogPort,
    DriveSyncEventPage,
    DriveSyncRun,
)
from mobeats_kb.ports.drive_sync_repository_port import (
    CorpusLockUnavailable,
    DriveFileState,
    DriveFolderMapping,
    DriveSyncCursor,
    DriveSyncRepositoryPort,
)
from mobeats_kb.ports.queue_port import QueuePort
from mobeats_kb.ports.search_port import SearchPort
from mobeats_kb.ports.source_repository_port import ActiveSourceRef
from mobeats_kb.ports.storage_port import StoragePort, StoredObject

ORG = "11111111-1111-1111-1111-111111111111"
DRIVE = "0ADriveUnit"
COLLECTION = "22222222-2222-2222-2222-222222222222"
OTHER_COLLECTION = "33333333-3333-3333-3333-333333333333"
LINKED_FOLDER = "folder-confidencial"
FOLDER_MIME = "application/vnd.google-apps.folder"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
RAW_BUCKET = "raw-bucket"


def doc(
    file_id: str,
    name: str = "acuerdo.docx",
    *,
    parent: str = LINKED_FOLDER,
    mime: str = DOCX_MIME,
) -> DriveFile:
    return DriveFile(file_id=file_id, name=name, mime_type=mime, parents=(parent,))


def folder(folder_id: str, name: str, *, parent: str | None = None) -> DriveFile:
    return DriveFile(
        file_id=folder_id,
        name=name,
        mime_type=FOLDER_MIME,
        parents=() if parent is None else (parent,),
    )


# --------------------------------------------------------------------------- #
# Dobles
# --------------------------------------------------------------------------- #


class FakeDrive(DrivePort):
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
        #: Errores por archivo para la BAJADA de contenido, separados de
        #: `errors` (que cubre `get_file`). Sin la separacion no se puede
        #: escribir el caso que importa en 3.14: la metadata contesta 200 y
        #: el contenido no se puede obtener.
        self.download_errors: dict[str, Exception] = {}
        self.export_errors: dict[str, Exception] = {}
        #: Errores por CARPETA para el listado. Van aparte de `errors` porque
        #: el listado inicial falla por su cuenta —un 5xx, un timeout, una
        #: cuota agotada a mitad del BFS— y esa es la unica forma de observar
        #: que estado deja la carpeta cuando el listado se corta.
        self.children_errors: dict[str, Exception] = {}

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
        error = self.children_errors.get(folder_id)
        if error is not None:
            raise error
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
        error = self.download_errors.get(file_id)
        if error is not None:
            raise error
        return self.content.get(file_id, b""), self.files[file_id].mime_type

    async def export(self, file_id: str, export_mime: str) -> tuple[bytes, str]:
        self.calls.append(("export", file_id))
        self.export_calls.append((file_id, export_mime))
        error = self.export_errors.get(file_id)
        if error is not None:
            raise error
        return self.content.get(file_id, b""), export_mime

    def call_names(self) -> list[str]:
        return [name for name, _ in self.calls]


class FakeSyncRepository(DriveSyncRepositoryPort):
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
        #: El reloj logico de `last_seen_at`. El doble tiene que ORDENAR los
        #: pendientes igual que `_SELECT_PENDING` (`ORDER BY last_seen_at`), o
        #: no puede distinguir la rama que refresca el sello de la que no
        #: escribe nada — que es exactamente el defecto C-4. Un doble que
        #: devolviera los pendientes en orden de insercion seria mas permisivo
        #: que la base y dejaria pasar en verde la inanicion.
        self._seen_clock = 0
        self.last_seen: dict[tuple[str, str, str], int] = {}
        #: CADA escritura de estado, en orden, y no solo la ultima por clave.
        #: `file_states` es un dict: dos transiciones del mismo archivo en un
        #: tick dejan una sola entrada, asi que contar transiciones sobre el
        #: seria contar archivos. El invariante "N transiciones ⇒ N eventos"
        #: necesita las N.
        self.upserts: list[DriveFileState] = []

    # -- cursor ------------------------------------------------------------- #

    async def list_cursors(self) -> list[DriveSyncCursor]:
        return list(self.cursors.values())

    async def list_pending_initial_syncs(self) -> list[tuple[str, str]]:
        """Las carpetas `pendiente` CON identidad resuelta, cross-tenant (C-1).

        El doble aplica las dos condiciones del `SELECT` real: sin la de la
        identidad, una carpeta "vinculada legacy" (D13) volveria de aca y el
        motor la rescataria sin tener ningun `folder_id` que listar.
        """
        return sorted(
            (org_id, collection_id)
            for (org_id, collection_id), state in self.folder_states.items()
            if state == "pendiente" and (org_id, collection_id) in self.collection_links
        )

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

    def _touch(self, key: tuple[str, str, str]) -> None:
        self._seen_clock += 1
        self.last_seen[key] = self._seen_clock

    async def upsert_file_state(self, state: DriveFileState) -> None:
        key = (state.org_id, state.drive_id, state.file_id)
        self.upserts.append(state)
        self.file_states[key] = state
        # El upsert real escribe `last_seen_at = now()` en su DO UPDATE.
        self._touch(key)

    async def touch_file_state(self, org_id: str, drive_id: str, file_id: str) -> None:
        key = (org_id, drive_id, file_id)
        if key in self.file_states:
            self._touch(key)

    async def get_file_state(
        self, org_id: str, drive_id: str, file_id: str
    ) -> DriveFileState | None:
        return self.file_states.get((org_id, drive_id, file_id))

    async def list_pending_file_states(
        self, org_id: str, drive_id: str, limit: int
    ) -> list[DriveFileState]:
        pending = [
            (self.last_seen.get(key, 0), key, state)
            for key, state in self.file_states.items()
            if state.org_id == org_id and state.drive_id == drive_id and state.state == "pending"
        ]
        # `ORDER BY last_seen_at` es la del SELECT real; el `key` desempata para
        # que dos filas sembradas en el mismo instante logico sean estables.
        pending.sort(key=lambda entry: (entry[0], entry[1]))
        return [state for _, _, state in pending[:limit]]


class FakeEventLog(DriveSyncEventLogPort):
    """Acumula lo que el motor emitio, y VERIFICA el vocabulario al recibirlo.

    No es solo un grabador. Dos invariantes que ninguna guarda de produccion
    puede sostener se chequean aca, en el borde por donde pasa TODO evento de
    TODOS los tests del motor:

    1. **la severidad es la que declara `EVENT_SEVERITY`**. `ports/` esta debajo
       de `application/` en el contrato de capas, asi que el puerto no puede
       derivarla, y el emisor no debe rechazar un codigo desconocido porque eso
       dejaria inalcanzable el `CHECK` de la tabla (tarea 4.7). O sea que a mano
       en 27 sedes no hay nada que lo obligue: la primera divergencia seria
       silenciosa. Aca no.
    2. **el payload solo lleva claves declaradas para ese codigo**
       (`EVENT_PAYLOAD_KEYS`). Es un subconjunto, no una igualdad: una sede que
       no conoce uno de los hechos declarados omite la clave, y eso es legal;
       inventar una que nadie declaro no lo es.

    Levanta, no acumula errores: un doble que tragara la divergencia haria pasar
    el test por accidente, que es el defecto que este archivo ya midio una vez
    con `FakeSourceWriter`.

    `emit` guarda los LOTES ademas de los eventos, porque "un round-trip por
    lote y no uno por archivo" es una propiedad sobre COMO llegaron las filas y
    la lista plana no la puede mostrar.
    """

    def __init__(self) -> None:
        self.batches: list[list[DriveSyncEvent]] = []
        self.events: list[DriveSyncEvent] = []
        self.runs: list[DriveSyncRun] = []

    async def emit(self, events: Sequence[DriveSyncEvent]) -> None:
        for event in events:
            declared = EVENT_SEVERITY.get(event.code)
            if declared is None:
                raise AssertionError(f"codigo fuera del vocabulario cerrado: {event.code!r}")
            if event.severity != declared:
                raise AssertionError(
                    f"{event.code!r} se emitio con severidad {event.severity!r}; "
                    f"EVENT_SEVERITY declara {declared!r}"
                )
            extra = set(event.payload) - EVENT_PAYLOAD_KEYS[event.code]
            if extra:
                raise AssertionError(
                    f"{event.code!r} llevo claves de payload no declaradas: {sorted(extra)}"
                )
        self.batches.append(list(events))
        self.events.extend(events)

    async def record_run(self, run: DriveSyncRun) -> None:
        self.runs.append(run)

    async def list_events(
        self,
        *,
        org_id: str,
        collection_ids: Sequence[str],
        limit: int,
        before: Any = None,
        file_id: str | None = None,
        unattributed: bool = False,
    ) -> DriveSyncEventPage:  # pragma: no cover - el motor nunca lee
        raise NotImplementedError("el motor escribe la bitacora; leerla es del endpoint")

    async def corpus_run_health(
        self, *, org_id: str, collection_ids: Sequence[str]
    ) -> tuple[CorpusRunHealth, ...]:  # pragma: no cover - el motor nunca lee
        raise NotImplementedError("la salud de las corridas la lee el endpoint, no el motor")

    async def corpus_failure_streak(
        self, *, org_id: str, drive_id: str
    ) -> CorpusRunHealth | None:  # pragma: no cover - el motor nunca lee
        raise NotImplementedError("la racha la lee el worker, no el motor")

    @property
    def codes(self) -> list[str]:
        return [event.code for event in self.events]

    def of(self, code: str) -> list[DriveSyncEvent]:
        return [event for event in self.events if event.code == code]


class FakeQueue(QueuePort):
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


class FakeStorage(StoragePort):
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

    async def open_object(self, bucket: str, key: str) -> StoredObject:
        raise NotImplementedError("open_object is not used by this test double")

    async def delete_object(self, bucket: str, key: str) -> None:
        self.deleted.append(key)
        self.objects.pop(key, None)


@dataclass
class Row:
    source_id: str
    collection_id: str
    name: str
    source_type: str
    status: str
    storage_key: str | None
    config: dict[str, Any]
    #: Si la fuente tiene chunks vivos en retrieval. El doble lo modela porque
    #: `is_ingestion_in_flight` lo pregunta (C-6): sin el, "el job todavia no
    #: aterrizo" y "el job ya escribio" serian indistinguibles en los tests.
    active_chunks: bool = True


class FakeSourceWriter(DriveSourceWriterPort):
    def __init__(self) -> None:
        self.rows: dict[str, Row] = {}
        self.repoint_attempts: list[str] = []
        self.name_lookups: list[str] = []
        self.renames: list[tuple[str, str]] = []
        self.chunk_cuts: list[str] = []
        self.failed: list[str] = []
        #: Cada intento de tocar `sources` que NO sea una de las cuatro
        #: escrituras legitimas. Existe para que 2.33 pueda asertar CERO
        #: invocaciones del borrado destructivo sin depender de que alguien se
        #: acuerde de mirar: el puerto no lo expone, y si alguien lo agregara,
        #: este doble lo registra en vez de dejarlo pasar.
        self.forbidden_calls: list[str] = []

    def add_manual(self, source_id: str, name: str, collection_id: str = COLLECTION) -> None:
        self.rows[source_id] = Row(
            source_id=source_id,
            collection_id=collection_id,
            name=name,
            source_type="manual",
            status="completed",
            storage_key=f"{ORG}/{source_id}/{name}",
            config={"type": "manual", "filename": name},
        )

    def add_drive(
        self,
        source_id: str,
        name: str = "acuerdo.docx",
        collection_id: str = COLLECTION,
        status: str = "completed",
    ) -> None:
        """Una fuente de Drive YA ingerida, con su `status` de ingesta real.

        `completed` y no `queued`: C2 dice que una suspension o un 404 dejan
        `sources.status` INTACTO, y un doble que arrancara en `queued` no podria
        distinguir "no lo toco" de "lo puso en queued".
        """
        self.rows[source_id] = Row(
            source_id=source_id,
            collection_id=collection_id,
            name=name,
            source_type="google_drive",
            status=status,
            storage_key=f"{ORG}/{source_id}/{name}",
            config={"type": "google_drive", "filename": name},
        )

    async def delete_source(self, *args: Any, **kwargs: Any) -> None:
        """Trampa: el puerto NO expone borrado destructivo (spec §retencion-r2)."""
        self.forbidden_calls.append("delete_source")
        raise AssertionError("el motor de sync invoco un borrado destructivo de fuentes")

    async def purge_source(self, *args: Any, **kwargs: Any) -> None:
        """Trampa, por el mismo motivo que `delete_source`."""
        self.forbidden_calls.append("purge_source")
        raise AssertionError("el motor de sync invoco una purga de fuentes")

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
        self.rows[source_id] = Row(
            source_id=source_id,
            collection_id=collection_id,
            name=name,
            source_type="google_drive",
            status=status,
            storage_key=storage_key,
            config=config,
            # Recien creada: el job todavia no corrio, asi que no hay chunks.
            active_chunks=False,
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
        # `collection_id` ES parte de la guarda en el SQL real
        # (`AND collection_id = :collection_id`). Sin el, este doble seria mas
        # permisivo que la base y haria pasar en verde una reingesta que en
        # produccion no matchea ninguna fila —y que por lo tanto termina
        # tumbando la fuente en vez de repointearla—.
        if row is None or row.source_type != "google_drive":
            return False
        if row.collection_id != collection_id:
            return False
        row.name = name
        row.storage_key = storage_key
        row.config = config
        row.status = "queued"
        return True

    async def fail_drive_source(self, *, org_id: str, source_id: str, error: str) -> bool:
        """Marca `failed` una fila que YA existe, y le mete el diagnostico.

        El doble aplica las mismas dos guardas que el `UPDATE` real
        (`source_type = 'google_drive'` y la existencia de la fila): un doble que
        marcara cualquier cosa seria mas permisivo que la base y haria pasar en
        verde un motor que ensucia una fuente manual.
        """
        self.failed.append(source_id)
        row = self.rows.get(source_id)
        if row is None or row.source_type != "google_drive":
            return False
        row.status = "failed"
        row.config = {**row.config, "error": error}
        return True

    async def rename_drive_source(
        self, *, org_id: str, source_id: str, collection_id: str, name: str
    ) -> bool:
        self.renames.append((source_id, name))
        row = self.rows.get(source_id)
        if row is None or row.source_type != "google_drive":
            return False
        if row.collection_id != collection_id:
            return False
        row.name = name
        return True

    async def is_ingestion_in_flight(self, *, org_id: str, source_id: str) -> bool:
        """Las MISMAS dos condiciones del `SELECT` real (C-6).

        Un doble que contestara solo por `status` seria mas permisivo que la
        base y diferiria suspensiones que hay que hacer ahora.
        """
        row = self.rows.get(source_id)
        if row is None or row.source_type != "google_drive":
            return False
        return row.status in ("queued", "processing") and not row.active_chunks

    async def soft_delete_source_chunks(self, *, org_id: str, source_id: str) -> int:
        """Corta los chunks de una fuente. NUNCA toca la fila de `sources`.

        El doble deja `rows[source_id]` intacta a proposito: C2 exige que ni la
        suspension ni el 404 muevan `sources.status`, y un doble que cambiara el
        status aca haria pasar ese test por casualidad.
        """
        self.chunk_cuts.append(source_id)
        row = self.rows.get(source_id)
        if row is None or row.source_type != "google_drive":
            return 0
        archived = 1 if row.active_chunks else 0
        row.active_chunks = False
        return archived


class FakeSearch(SearchPort):
    """OpenSearch en memoria: solo interesa QUE se purgo y en que orden."""

    def __init__(self) -> None:
        self.deleted_terms: list[tuple[str, str, Any]] = []
        self.indexed: list[tuple[str, str]] = []
        #: Cuantos documentos dice haber purgado. Configurable porque
        #: `chunks_archived` y `chunks_purged` son DOS eventos del mismo
        #: retorno, y con el doble devolviendo siempre lo mismo que archivo
        #: Postgres, un emisor que mandara el mismo numero en los dos pasaria.
        self.delete_result = 1

    async def index(self, index_name: str, doc_id: str, document: dict[str, Any]) -> None:
        self.indexed.append((index_name, doc_id))

    async def lexical_search(
        self,
        index_name: str,
        query: str,
        size: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:  # pragma: no cover - sin uso
        raise NotImplementedError

    async def delete(self, index_name: str, doc_id: str) -> None:  # pragma: no cover - sin uso
        raise NotImplementedError

    async def delete_by_term(self, index_name: str, field: str, value: Any) -> int:
        self.deleted_terms.append((index_name, field, value))
        return self.delete_result


async def no_sleep(_seconds: float) -> None:
    """Backoff sin reloj: el test verifica la POLÍTICA de reintento, no la espera."""
    return None


#: Un techo que ningun contenido de test alcanza, para que los ~100 tests que no
#: hablan de tamano no tengan que declararlo. El que SI lo prueba pasa el suyo.
NO_SIZE_CEILING = 1 << 40


def build_use_case(
    *,
    drive: FakeDrive,
    repository: FakeSyncRepository,
    queue: FakeQueue | None = None,
    storage: FakeStorage | None = None,
    writer: FakeSourceWriter | None = None,
    search: FakeSearch | None = None,
    event_log: FakeEventLog | None = None,
    event_log_enabled: bool = True,
    max_in_flight: int = 20,
    max_ancestor_hops: int = 10,
    lock_retries: int = 5,
    max_bytes_for: Callable[[str], int] | None = None,
) -> SyncDriveCorpusUseCase:
    return SyncDriveCorpusUseCase(
        drive=drive,
        repository=repository,
        source_writer=writer or FakeSourceWriter(),
        queue=queue or FakeQueue(),
        storage=storage or FakeStorage(),
        search=search or FakeSearch(),
        event_log=event_log or FakeEventLog(),
        event_log_enabled=event_log_enabled,
        raw_bucket=RAW_BUCKET,
        max_bytes_for=max_bytes_for or (lambda _ct: NO_SIZE_CEILING),
        max_in_flight=max_in_flight,
        max_ancestor_hops=max_ancestor_hops,
        lock_retries=lock_retries,
        sleep=no_sleep,
    )


def seed_linked_folder(repository: FakeSyncRepository) -> None:
    repository.linked_folders[(ORG, LINKED_FOLDER)] = COLLECTION
    repository.collection_links[(ORG, COLLECTION)] = (DRIVE, LINKED_FOLDER)


def seed_cursor(repository: FakeSyncRepository, token: str = "t0") -> None:
    repository.cursors[(ORG, DRIVE)] = DriveSyncCursor(org_id=ORG, drive_id=DRIVE, page_token=token)
