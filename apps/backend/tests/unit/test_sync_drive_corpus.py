"""Unit: el MOTOR de sync de Drive, sin red, sin Postgres y sin Redis.

Clúster D (tareas 2.10-2.29). Todo corre contra dobles de los cinco puertos que
el motor usa, porque lo que estos tests fijan son DECISIONES —cuándo avanza el
cursor, en qué orden se piden las cosas, qué se despacha y qué no— y ninguna de
ellas necesita una base de datos para ser observable.

Lo que NO se cubre acá, declarado para que no se lea como omisión:

- La clasificación 404/403/indeterminado y la suspensión por movimiento son el
  clúster E (2.30-2.39). El motor deja dos costuras explícitas y este archivo
  verifica que hoy NO actúan sobre el contenido.
- El cron y sus settings viven en `test_drive_sync_worker.py`, y el lock real de
  Postgres en `test_drive_sync_repository.py` (clúster F, 2.40-2.46). Acá el
  lock es un doble, así que lo que se fija es CUÁNDO se toma y cuándo se suelta,
  nunca que excluya de verdad.
"""

from __future__ import annotations

import asyncio

import pytest

from mobeats_kb.application.services.upload_policy import build_raw_storage_key
from mobeats_kb.ports.drive_port import (
    ChangePage,
    DriveChange,
    DriveExportTooLarge,
    DriveFile,
    DriveUnavailable,
)
from mobeats_kb.ports.drive_sync_repository_port import (
    DriveFileState,
    DriveFolderMapping,
)

# Los dobles y las constantes viven en `tests/support/drive_sync_doubles.py`
# desde el clusterE, porque la maquina de estados los necesita identicos. Se
# importan con su nombre privado de siempre para que las ~100 referencias de
# abajo no cambien: renombrarlas habria hecho irrevisable un diff cuyo contenido
# real es la extraccion.
from tests.support.drive_sync_doubles import (  # noqa: E402
    COLLECTION,
    DOCX_MIME,
    DRIVE,
    LINKED_FOLDER,
    ORG,
)
from tests.support.drive_sync_doubles import FakeDrive as _FakeDrive  # noqa: E402
from tests.support.drive_sync_doubles import FakeQueue as _FakeQueue  # noqa: E402
from tests.support.drive_sync_doubles import FakeSourceWriter as _FakeSourceWriter  # noqa: E402
from tests.support.drive_sync_doubles import FakeStorage as _FakeStorage  # noqa: E402
from tests.support.drive_sync_doubles import FakeSyncRepository as _FakeSyncRepository  # noqa: E402
from tests.support.drive_sync_doubles import build_use_case as _use_case  # noqa: E402
from tests.support.drive_sync_doubles import doc as _doc  # noqa: E402
from tests.support.drive_sync_doubles import folder as _folder  # noqa: E402
from tests.support.drive_sync_doubles import seed_cursor as _seed_cursor  # noqa: E402
from tests.support.drive_sync_doubles import seed_linked_folder as _seed_linked_folder  # noqa: E402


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
async def test_sync_created_source_config_carries_file_identity() -> None:
    """spec `source-config-schema`: el sync puebla la identidad de archivo.

    La asercion pasa por `GoogleDriveConfig`, no por las claves crudas del dict,
    y esa eleccion es el test. `folder_id` solo identifica la CARPETA: sin
    `file_id`/`drive_id`/`relative_path` en el schema publicado, el motor podria
    seguir escribiendolos en el jsonb y el contrato no los describiria — el
    modelo los descartaria en silencio al validar (Pydantic ignora los extras),
    que es exactamente el modo de falla callado que este test cierra.
    """
    from mobeats_kb.api.schemas.source_config import GoogleDriveConfig

    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    drive = _nested_drive()
    writer = _FakeSourceWriter()

    await _use_case(drive=drive, repository=repository, writer=writer).run(ORG, DRIVE)

    (row,) = writer.rows.values()
    config = GoogleDriveConfig.model_validate(row.config)
    assert config.file_id == "f7"
    assert config.drive_id == DRIVE
    assert config.relative_path == "Confidencial/Contratos/2026/acuerdo.docx"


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
async def test_initial_sync_returns_the_folder_to_pending_when_the_listing_blows_up() -> None:
    """Un listado cortado a la mitad NO puede dejar la carpeta en `listando`.

    `listando` es un estado SIN RUTA DE VUELTA: las unicas tres escrituras de
    estado de carpeta son `listando`, `activa` y el `pendiente` de la rama del
    lock agotado, asi que nada lo mueve despues. Y el rescate del cron
    selecciona por `drive_sync_state = 'pendiente'`, de modo que una carpeta
    atascada ahi es INVISIBLE para el: su contenido preexistente no se lista
    nunca. Lo dispara el camino normal de una carpeta grande — un 5xx de Drive,
    un timeout, una cuota agotada, un OOM del worker a mitad del BFS.

    La excepcion se PROPAGA: el cron ya la maneja por carpeta y no aborta el
    tick. Lo que faltaba era el estado, no el manejo.
    """
    repository = _FakeSyncRepository()
    _seed_linked_folder(repository)
    repository.folder_states[(ORG, COLLECTION)] = "pendiente"
    drive = _initial_drive({LINKED_FOLDER: [_doc("v1", "previo.docx")]})
    drive.children_errors[LINKED_FOLDER] = DriveUnavailable("503 listando la carpeta")

    with pytest.raises(DriveUnavailable):
        await _use_case(drive=drive, repository=repository).run_initial_sync(ORG, COLLECTION)

    assert repository.folder_states[(ORG, COLLECTION)] == "pendiente"


@pytest.mark.asyncio
async def test_a_folder_whose_listing_failed_comes_back_from_the_rescue_query() -> None:
    """Cierra el circulo: no alcanza con ESCRIBIR `pendiente`, tiene que VOLVER.

    Sin esta asercion el test de arriba prueba una escritura y no el rescate,
    que es lo unico que hace que el reintento del tick siguiente sea cierto en
    vez de aspiracional.
    """
    repository = _FakeSyncRepository()
    _seed_linked_folder(repository)
    repository.folder_states[(ORG, COLLECTION)] = "pendiente"
    drive = _initial_drive({LINKED_FOLDER: [_doc("v1", "previo.docx")]})
    drive.children_errors[LINKED_FOLDER] = DriveUnavailable("503 listando la carpeta")

    with pytest.raises(DriveUnavailable):
        await _use_case(drive=drive, repository=repository).run_initial_sync(ORG, COLLECTION)

    assert await repository.list_pending_initial_syncs() == [(ORG, COLLECTION)]


@pytest.mark.asyncio
async def test_a_successful_initial_sync_does_not_come_back_from_the_rescue_query() -> None:
    """El mutante obvio del fix es pisar el estado bueno.

    Un `try/finally` que envuelva TAMBIEN la escritura de `activa` deja la
    carpeta en `pendiente` en el camino feliz, y el cron la re-lista en cada
    tick para siempre. La suite verde no lo veria: el listado es idempotente y
    ningun conteo cambia. Verificado rojo contra esa forma exacta.

    Precision deliberada, porque la version imprecisa de esta frase es falsa: un
    `finally` que envuelva SOLO el listado sobrevive a este test, y con razon —
    escribe `pendiente` y la linea siguiente escribe `activa` encima, asi que el
    estado final es el mismo y lo unico que sobra es una escritura. La forma que
    se elige no es mejor por lo que este test atrapa sino por esa escritura de
    mas; lo que este test atrapa es la otra.
    """
    repository = _FakeSyncRepository()
    _seed_linked_folder(repository)
    repository.folder_states[(ORG, COLLECTION)] = "pendiente"
    drive = _initial_drive({LINKED_FOLDER: [_doc("v1", "previo.docx")]})

    resultado = await _use_case(drive=drive, repository=repository).run_initial_sync(
        ORG, COLLECTION
    )

    assert resultado.listed == 1
    assert repository.folder_states[(ORG, COLLECTION)] == "activa"
    assert await repository.list_pending_initial_syncs() == []


@pytest.mark.asyncio
async def test_a_cancelled_listing_still_returns_the_folder_to_pendiente() -> None:
    """`except Exception` NO atrapa la cancelacion, y el comentario decia que si.

    `asyncio.CancelledError` hereda de `BaseException`, asi que un
    `except Exception` no la ve NUNCA, sin importar donde este. El job
    `initial_sync` corre con `job_timeout = 1800` y el rescate del cron dentro
    de `cron(..., timeout=600)`: los dos disparadores que el comentario de este
    bloque decia cubrir —"un timeout" y "un OOM del worker a mitad del BFS"— son
    exactamente los que se colaban.

    Y el estado en el que se colaban es el peor: `listando`, que es un callejon
    sin salida porque la consulta de rescate filtra solo `pendiente`.

    El precedente esta en este repo: `infrastructure/workers/ingest.py` tiene su
    `except asyncio.CancelledError` dedicado desde que un job cancelado tras
    8 h 29 min dejo una Source en `queued` para siempre.

    La excepcion PROPAGA: la semantica de cancelacion de arq y de asyncio se
    apoya en eso, y tragarla convertiria un tick cancelado en uno exitoso.
    """
    repository = _FakeSyncRepository()
    _seed_linked_folder(repository)
    drive = _initial_drive({LINKED_FOLDER: [_doc("v1", "previo.docx")]})
    drive.children_errors[LINKED_FOLDER] = asyncio.CancelledError()

    with pytest.raises(asyncio.CancelledError):
        await _use_case(drive=drive, repository=repository).run_initial_sync(ORG, COLLECTION)

    assert repository.folder_states[(ORG, COLLECTION)] == "pendiente", (
        "una cancelacion dejo la carpeta en `listando`: el rescate filtra solo "
        f"`pendiente`, asi que es invisible para siempre. Quedo: "
        f"{repository.folder_states.get((ORG, COLLECTION))!r}"
    )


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


# --------------------------------------------------------------------------- #
# Correccion del review 4R — C-4: el veredicto indeterminado no monopoliza
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_undetermined_fetch_stops_monopolizing_the_dispatch_budget() -> None:
    """Un veredicto INDETERMINADO deja la fila `pending` Y refresca `last_seen_at`.

    `_SELECT_PENDING` ordena `ORDER BY last_seen_at`, asi que una rama que no
    escribe NADA deja al archivo indeterminado primero en la cola para siempre:
    con el presupuesto en 1, se lo come entero en cada tick y ningun otro
    archivo del corpus se despacha jamas.

    El instrumento es el ORDEN, no una llamada al doble: se siembran dos
    pendientes, el primero contesta 5xx, y lo que se asevera es que la corrida
    SIGUIENTE despacha al SEGUNDO. Asertar "se llamo a touch" seria asertar el
    doble; asertar quien se despacha es la consecuencia que el usuario sufre.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    drive = _FakeDrive()
    _seed_pending(repository, drive, 2)
    drive.errors["p0"] = DriveUnavailable("503 desde Drive")
    queue = _FakeQueue(depth=0)
    use_case = _use_case(drive=drive, repository=repository, queue=queue, max_in_flight=1)

    await use_case.run(ORG, DRIVE)
    assert queue.enqueued == [], "el 5xx no despacha nada, y no escribe estado"

    await use_case.run(ORG, DRIVE)

    assert len(queue.enqueued) == 1, "la corrida siguiente MUST despachar al que no fallo"
    assert queue.enqueued[0][1]["config"]["file_id"] == "p1"
    assert repository.file_states[(ORG, DRIVE, "p0")].state == "pending", (
        "el indeterminado sigue pendiente: se reintenta, no se descarta"
    )


# --------------------------------------------------------------------------- #
# Correccion del review 4R — C-5: un fallo terminal sobre algo YA ingerido
# --------------------------------------------------------------------------- #

INGESTED_ID = "66666666-6666-6666-6666-666666666666"


def _already_ingested(
    repository: _FakeSyncRepository, writer: _FakeSourceWriter, file_id: str
) -> None:
    """Una fuente de Drive ya ingerida (`completed`) con su fila apuntando a ella."""
    writer.add_drive(INGESTED_ID, name="acuerdo.docx")
    repository.file_states[(ORG, DRIVE, file_id)] = DriveFileState(
        org_id=ORG,
        drive_id=DRIVE,
        file_id=file_id,
        collection_id=COLLECTION,
        state="pending",
        relative_path="Confidencial/acuerdo.docx",
        source_id=INGESTED_ID,
        content_hash="hash-viejo",
    )


@pytest.mark.asyncio
async def test_a_refused_export_marks_an_already_ingested_source_as_failed() -> None:
    """El fallo terminal se escribe en `sources` TAMBIEN cuando la fuente ya existe.

    La escritura vivia dentro de `if source_id is None`, asi que para un archivo
    ya ingerido no se escribia nada: `sources.status` quedaba `completed`, la fila
    de estado iba a `ingested` y la proyeccion publicaba **`synced`** sobre un
    archivo que el motor no pudo traer. El log, en cambio, decia "la fuente queda
    failed" siempre.

    `config['error']` es la ruta que D22 ya sabe limpiar cuando la fuente se
    recupera, asi que el diagnostico no se queda pegado.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    nativo = _doc("nat", "Acta de reunion", mime=GOOGLE_DOC_MIME)
    writer = _FakeSourceWriter()
    _already_ingested(repository, writer, "nat")
    drive = _FakeDrive(
        files={"nat": nativo, LINKED_FOLDER: _folder(LINKED_FOLDER, "Confidencial")},
    )
    drive.export_errors["nat"] = DriveExportTooLarge("export exceeded Drive's ceiling")
    queue = _FakeQueue()

    await _use_case(drive=drive, repository=repository, queue=queue, writer=writer).run(ORG, DRIVE)

    assert writer.rows[INGESTED_ID].status == "failed", (
        "sin esto la proyeccion publica `synced` sobre un archivo que no se pudo traer"
    )
    assert "drive_fetch_failed" in str(writer.rows[INGESTED_ID].config.get("error", ""))
    assert queue.enqueued == [], "un fallo terminal no encola nada"
    assert len(writer.rows) == 1, "se marca la fuente existente, no se crea una segunda"


@pytest.mark.asyncio
async def test_an_unmapped_native_marks_an_already_ingested_source_as_failed() -> None:
    """El mismo patron en `_fail_unsupported`, y por eso se corrige junto.

    Un documento ya ingerido cuyo tipo pasa a ser un nativo sin export mapeado
    (por ejemplo, alguien lo convierte a Google Forms) no puede quedar
    `completed`: los bytes que la ultima ingesta indexo ya no corresponden a lo
    que hay en Drive, y el producto no tendria como decirlo.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    formulario = _doc("form1", "Encuesta", mime=GOOGLE_FORM_MIME)
    writer = _FakeSourceWriter()
    _already_ingested(repository, writer, "form1")
    drive = _FakeDrive(
        files={"form1": formulario, LINKED_FOLDER: _folder(LINKED_FOLDER, "Confidencial")},
    )
    queue = _FakeQueue()

    await _use_case(drive=drive, repository=repository, queue=queue, writer=writer).run(ORG, DRIVE)

    assert writer.rows[INGESTED_ID].status == "failed"
    assert GOOGLE_FORM_MIME in str(writer.rows[INGESTED_ID].config.get("error", ""))
    assert queue.enqueued == []
    assert len(writer.rows) == 1


# --------------------------------------------------------------------------- #
# Correccion del review 4R — C-8: el presupuesto se reparte entre los corpus
# --------------------------------------------------------------------------- #


@pytest.mark.asyncio
async def test_the_dispatch_budget_is_split_between_the_corpora_of_the_tick() -> None:
    """El techo es GLOBAL (la profundidad de la cola default, todos los tenants).

    Con el barrido recorriendo los corpus en orden fijo, el primero se comia el
    presupuesto entero y los siguientes calculaban `budget = 0` indefinidamente,
    con el summary del cron reportando `ok`. Repartir es lo que convierte eso en
    degradacion proporcional: con el techo en 20 y tres corpus en el tick, este
    despacha 6 y deja capacidad para los otros dos.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    drive = _FakeDrive()
    _seed_pending(repository, drive, 30)
    queue = _FakeQueue(depth=0)

    result = await _use_case(drive=drive, repository=repository, queue=queue, max_in_flight=20).run(
        ORG, DRIVE, corpora_in_tick=3
    )

    assert result.dispatched == 6, "20 // 3 = 6; sin reparto habria despachado 20"
    assert len(queue.enqueued) == 6


@pytest.mark.asyncio
async def test_a_corpus_never_gets_a_share_of_zero_while_there_is_capacity() -> None:
    """El piso de 1: con mas corpus que presupuesto, la division entera da 0.

    Sin piso, un tick con capacidad real para 3 trabajos y 10 corpus no
    despacharia NADA: todos calcularian `3 // 10 == 0` y el backlog no se movería
    nunca. El piso convierte eso en "los primeros avanzan de a uno".
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    drive = _FakeDrive()
    _seed_pending(repository, drive, 5)
    queue = _FakeQueue(depth=17)

    result = await _use_case(drive=drive, repository=repository, queue=queue, max_in_flight=20).run(
        ORG, DRIVE, corpora_in_tick=10
    )

    assert result.dispatched == 1, "3 // 10 == 0, y el piso lo sube a 1"


@pytest.mark.asyncio
async def test_the_share_floor_never_dispatches_over_the_in_flight_ceiling() -> None:
    """El piso se aplica SOLO cuando queda capacidad, y esta es la mitad que lo dice.

    `max(1, budget // n)` a secas despacharia un trabajo con la cola ya en el
    techo, una vez por corpus — rompiendo D16, que es la propiedad que mantiene
    la espera por debajo de la ventana de obsolescencia del janitor (R5). Sin
    capacidad global el reparto es cero, no uno.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    drive = _FakeDrive()
    _seed_pending(repository, drive, 5)
    queue = _FakeQueue(depth=20)

    result = await _use_case(drive=drive, repository=repository, queue=queue, max_in_flight=20).run(
        ORG, DRIVE, corpora_in_tick=10
    )

    assert result.dispatched == 0
    assert queue.enqueued == []


# --------------------------------------------------------------------------- #
# Correccion del review 4R — C-2: el techo de tamano en la materializacion
# --------------------------------------------------------------------------- #

CSV_MIME = "text/csv"


@pytest.mark.asyncio
async def test_an_oversized_binary_is_failed_without_ever_being_downloaded() -> None:
    """El camino de Drive encolaba el MISMO `ingest_source` salteando los dos topes.

    El camino HTTP tiene `upload_max_bytes` (413) y los topes por formato; este
    iba directo a `download()` y devolvia los bytes sin consultar `DriveFile.size`
    — un campo que el adapter ya trae y mapea. Con `max_jobs = 1` y el worker
    compartido entre tenants, un archivo grande mata la ingesta de todos, y como
    la fila quedaba `pending` era la primera del tick siguiente: un bucle de OOM
    cada 15 minutos.

    La fuente se FALLA por el camino terminal que ya existe, que es lo que saca
    la fila del `pending` y corta el bucle. Y `download` no se llama: el tamano
    viaja en la metadata, asi que los bytes grandes nunca entran al proceso.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    grande = DriveFile(
        file_id="big",
        name="dataset.pdf",
        mime_type="application/pdf",
        parents=(LINKED_FOLDER,),
        size=40 * 1024 * 1024,
    )
    drive = _FakeDrive(
        files={"big": grande, LINKED_FOLDER: _folder(LINKED_FOLDER, "Confidencial")},
        pages=_feed_for(grande),
        content={"big": b"x" * 100},
    )
    queue = _FakeQueue()
    storage = _FakeStorage()
    writer = _FakeSourceWriter()

    await _use_case(
        drive=drive,
        repository=repository,
        queue=queue,
        storage=storage,
        writer=writer,
        max_bytes_for=lambda _ct: 26 * 1024 * 1024,
    ).run(ORG, DRIVE)

    assert drive.download_calls == [], "el tamano viaja en la metadata: no hay por que bajarlo"
    assert queue.enqueued == [], "encolar esto es el bucle de OOM"
    assert storage.objects == {}
    fila = next(iter(writer.rows.values()))
    assert fila.status == "failed"
    assert "drive_too_large" in str(fila.config.get("error", ""))
    assert repository.file_states[(ORG, DRIVE, "big")].state != "pending", (
        "dejarla pendiente la pone primera en el tick siguiente: ese ES el bucle"
    )


@pytest.mark.asyncio
async def test_an_oversized_export_is_failed_even_though_drive_reports_no_size() -> None:
    """Un `size` nulo NO habilita saltear el chequeo.

    Los nativos de Google no traen `size` —solo existen como export—, asi que la
    unica cota posible es sobre los bytes exportados. Sin este backstop, la clase
    entera de archivos que el `size` no describe entraria sin techo.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    nativo = _doc("nat", "Planilla enorme", mime=GOOGLE_DOC_MIME)
    assert nativo.size is None, "setup: un nativo no reporta tamano"
    drive = _FakeDrive(
        files={"nat": nativo, LINKED_FOLDER: _folder(LINKED_FOLDER, "Confidencial")},
        pages=_feed_for(nativo),
        content={"nat": b"y" * 5000},
    )
    queue = _FakeQueue()
    writer = _FakeSourceWriter()

    await _use_case(
        drive=drive,
        repository=repository,
        queue=queue,
        writer=writer,
        max_bytes_for=lambda _ct: 1000,
    ).run(ORG, DRIVE)

    assert queue.enqueued == []
    fila = next(iter(writer.rows.values()))
    assert fila.status == "failed"
    assert "drive_too_large" in str(fila.config.get("error", ""))


@pytest.mark.asyncio
async def test_the_ceiling_is_the_one_of_the_destination_format_not_the_global_one() -> None:
    """`resolve_max_bytes` puede APRETAR el tope global, nunca aflojarlo.

    Un CSV de 8 MiB pasa el tope de transporte (26 MiB) y NO pasa el propio del
    formato (6 MiB). Un chequeo contra el global a secas lo dejaria entrar, y el
    worker fallaria despues con `parse_failed` — un mensaje que dice "corrupto o
    formato no soportado" y es falso. Esa es la ventana de rechazo silencioso que
    RESIL-001 cerro para el camino HTTP.
    """
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    planilla = DriveFile(
        file_id="csv1",
        name="ventas.csv",
        mime_type=CSV_MIME,
        parents=(LINKED_FOLDER,),
        size=8 * 1024 * 1024,
    )
    drive = _FakeDrive(
        files={"csv1": planilla, LINKED_FOLDER: _folder(LINKED_FOLDER, "Confidencial")},
        pages=_feed_for(planilla),
        content={"csv1": b"a,b\n"},
    )
    queue = _FakeQueue()
    writer = _FakeSourceWriter()
    caps = {CSV_MIME: 6 * 1024 * 1024}

    await _use_case(
        drive=drive,
        repository=repository,
        queue=queue,
        writer=writer,
        max_bytes_for=lambda ct: caps.get(ct, 26 * 1024 * 1024),
    ).run(ORG, DRIVE)

    assert queue.enqueued == [], "el tope del formato aprieta el global, y este archivo no entra"
    assert next(iter(writer.rows.values())).status == "failed"


# --------------------------------------------------------------------------- #
# ingesta-xls — spec text-parsers §xls-format-registration, Drive paragraph.
# No production change: registering the MIME is what makes Drive `.xls` files
# ingest, and `resolve_max_bytes` is what gives them the XLS cap.
# --------------------------------------------------------------------------- #

XLS_MIME = "application/vnd.ms-excel"


def _real_max_bytes_for(content_type: str) -> int:
    """The production wiring of `infrastructure/workers/sync_drive.py`."""
    from mobeats_kb.api.schemas.formats import resolve_max_bytes
    from mobeats_kb.api.settings import get_settings

    return resolve_max_bytes(content_type, get_settings())


def _xls_file(size: int | None = None) -> DriveFile:
    return DriveFile(
        file_id="xls1",
        name="ventas.xls",
        mime_type=XLS_MIME,
        parents=(LINKED_FOLDER,),
        size=size,
    )


@pytest.mark.asyncio
async def test_drive_xls_binary_is_dispatched_with_the_ms_excel_content_type() -> None:
    """A Drive `.xls` is downloaded (not exported) and its source carries the
    XLS content type, which the worker resolves to a genuine XLSParser."""
    from mobeats_kb.api.settings import get_settings
    from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory
    from mobeats_kb.infrastructure.parsers.xls_parser import XLSParser

    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    planilla = _xls_file(size=get_settings().xls_max_upload_bytes)
    drive = _FakeDrive(
        files={"xls1": planilla, LINKED_FOLDER: _folder(LINKED_FOLDER, "Confidencial")},
        pages=_feed_for(planilla),
        content={"xls1": b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1 xls bytes"},
    )
    queue = _FakeQueue()
    writer = _FakeSourceWriter()

    await _use_case(
        drive=drive,
        repository=repository,
        queue=queue,
        writer=writer,
        max_bytes_for=_real_max_bytes_for,
    ).run(ORG, DRIVE)

    assert drive.download_calls == ["xls1"]
    assert drive.export_calls == []
    assert len(queue.enqueued) == 1
    source_id = queue.enqueued[0][1]["source_id"]
    config = writer.rows[source_id].config
    assert config["content_type"] == XLS_MIME
    assert config["filename"] == "ventas.xls"
    assert isinstance(ParserFactory().get_parser(config["content_type"]), XLSParser)


@pytest.mark.asyncio
async def test_drive_xls_over_the_xls_cap_fails_as_too_large() -> None:
    """One byte over `xls_max_upload_bytes` — still well under the global
    `upload_max_bytes` — fails as too large before any download."""
    from mobeats_kb.api.settings import get_settings

    settings = get_settings()
    over = settings.xls_max_upload_bytes + 1
    assert over < settings.upload_max_bytes, "setup: only the XLS cap can reject this file"
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    planilla = _xls_file(size=over)
    drive = _FakeDrive(
        files={"xls1": planilla, LINKED_FOLDER: _folder(LINKED_FOLDER, "Confidencial")},
        pages=_feed_for(planilla),
        content={"xls1": b"x" * 100},
    )
    queue = _FakeQueue()
    writer = _FakeSourceWriter()

    await _use_case(
        drive=drive,
        repository=repository,
        queue=queue,
        writer=writer,
        max_bytes_for=_real_max_bytes_for,
    ).run(ORG, DRIVE)

    assert drive.download_calls == []
    assert queue.enqueued == []
    fila = next(iter(writer.rows.values()))
    assert fila.status == "failed"
    assert "drive_too_large" in str(fila.config.get("error", ""))
    assert str(settings.xls_max_upload_bytes) in str(fila.config.get("error", ""))


@pytest.mark.asyncio
async def test_drive_previously_failed_xls_with_unchanged_bytes_is_not_reingested() -> None:
    """A `.xls` that failed before this change (`parse_failed`, unsupported
    format) has an `ingested` file-state row holding the hash of that attempt.
    A Drive change that re-drains it with the SAME bytes ends in
    `skipped_same_hash`: no automatic retry, no backfill."""
    import hashlib

    from tests.support.drive_sync_doubles import FakeEventLog

    content = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1 unchanged xls bytes"
    repository = _FakeSyncRepository()
    _seed_cursor(repository)
    _seed_linked_folder(repository)
    writer = _FakeSourceWriter()
    writer.add_drive(INGESTED_ID, name="ventas.xls", status="failed")
    repository.file_states[(ORG, DRIVE, "xls1")] = DriveFileState(
        org_id=ORG,
        drive_id=DRIVE,
        file_id="xls1",
        collection_id=COLLECTION,
        state="ingested",
        relative_path="Confidencial/ventas.xls",
        source_id=INGESTED_ID,
        content_hash=hashlib.sha256(content).hexdigest(),
    )
    planilla = _xls_file(size=len(content))
    drive = _FakeDrive(
        files={"xls1": planilla, LINKED_FOLDER: _folder(LINKED_FOLDER, "Confidencial")},
        pages=_feed_for(planilla),
        content={"xls1": content},
    )
    queue = _FakeQueue()
    storage = _FakeStorage()
    events = FakeEventLog()

    await _use_case(
        drive=drive,
        repository=repository,
        queue=queue,
        storage=storage,
        writer=writer,
        event_log=events,
        max_bytes_for=_real_max_bytes_for,
    ).run(ORG, DRIVE)

    assert drive.download_calls == ["xls1"], "setup: the change re-drained and dispatched it"
    assert "skipped_same_hash" in events.codes
    assert queue.enqueued == []
    assert storage.objects == {}
    assert writer.rows[INGESTED_ID].status == "failed"
    assert repository.file_states[(ORG, DRIVE, "xls1")].state == "ingested"
