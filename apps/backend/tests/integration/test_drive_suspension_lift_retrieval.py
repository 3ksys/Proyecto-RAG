"""Integration (task 4.2): la suspension y su LEVANTADO, en las dos direcciones,
con consulta semantica en los TRES momentos, contra Postgres y OpenSearch reales.

POR QUE ESTA ES LA MAYOR DEUDA DE EVIDENCIA DEL CICLO
-----------------------------------------------------
El levantado automatico (D26) es el camino mas sensible a seguridad de todo el
cambio, y hasta esta tarea estaba verificado UNICAMENTE contra dobles. Un doble
contesta lo que el doble fue escrito para contestar: no puede probar que los
chunks salieron del retrieval, porque en un doble el retrieval no existe.

Lo que aca se ejercita de verdad:

- **Postgres real** — el corte es ``soft_delete_active_chunks`` y lo que decide
  si un chunk responde es la clausula ``deleted_at IS NULL`` del adapter de
  pgvector. Las dos son propiedades del motor, no del codigo Python.
- **OpenSearch real** — ``delete_by_term`` sobre el indice compartido. Es la
  mitad del corte que NO tiene RLS: si falla, el documento sigue contestando
  BM25 despues de haber salido del retrieval semantico, y eso es invisible.
- **Consulta semantica en los tres momentos** — antes del movimiento, con el
  documento suspendido, y despues del levantado. Asertar solo el estado de la
  fila probaria que la maquina cree que corto, no que corto.

EL DOBLE QUE SI SE USA, Y POR QUE NO DEBILITA NADA
---------------------------------------------------
Drive es una API de un tercero: no hay forma de moverle una carpeta a la unidad
de prueba desde un test. ``FakeDrive`` provee la metadata; TODO lo demas —el
estado, el corte, el indice, la reingesta y la consulta— es real. El embedding
tambien es un doble determinista: lo que se mide es si el chunk ESTA, no si el
modelo lo ubica bien, y un vector real haria el test dependiente de un servicio
que no aporta a la propiedad.

LA TRAMPA DEL CACHE, SEMBRADA A PROPOSITO
------------------------------------------
Antes de cada levantado se envenena ``drive_folder_map`` con una entrada que
apunta a la coleccion EQUIVOCADA. Es la unica forma que tiene este ciclo de
sobre-exponer un documento (D26): un levantado que creyera el mapa restituiria
un Confidencial como Publico interno. Con la trampa puesta, un levantado que
leyera el cache resolveria una coleccion distinta de ``suspended_from`` y
``should_lift`` diria que no — o sea que los chunks NO volverian, y el tercer
momento fallaria. La trampa hace fallar al test, no lo hace pasar.

THESE TESTS DO NOT RUN WITHOUT DOCKER (Postgres + OpenSearch)::

    KB_REQUIRE_INTEGRATION=1 uv run pytest -v \\
        tests/integration/test_drive_suspension_lift_retrieval.py --no-cov
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from dataclasses import replace
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from mobeats_kb.application.services.chunking import ChunkingService
from mobeats_kb.application.use_cases.ingest_document import IngestDocumentUseCase
from mobeats_kb.application.use_cases.sync_drive_corpus import SyncDriveCorpusUseCase
from mobeats_kb.domain.value_objects.embedding import Embedding
from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import OpenSearchSearchAdapter
from mobeats_kb.infrastructure.parsers.parser_factory import ParserFactory
from mobeats_kb.infrastructure.persistence.postgres.chunk_repository import SQLAChunkRepository
from mobeats_kb.infrastructure.persistence.postgres.drive_source_writer import (
    PostgresDriveSourceWriter,
)
from mobeats_kb.infrastructure.persistence.postgres.drive_sync_repository import (
    PostgresDriveSyncRepository,
)
from mobeats_kb.infrastructure.persistence.postgres.retrieval_adapter import (
    PgVectorRetrievalAdapter,
)
from mobeats_kb.infrastructure.persistence.postgres.tenant_guc import set_tenant_guc
from mobeats_kb.ports.drive_port import ChangePage, DriveChange, DriveFile
from mobeats_kb.ports.drive_sync_repository_port import DriveFolderMapping
from mobeats_kb.ports.embedding_port import EmbeddingPort
from mobeats_kb.ports.search_port import COLLECTION_FILTER_FIELD, DEFAULT_INDEX
from tests.conftest import make_claims
from tests.support.drive_sync_doubles import (
    NO_SIZE_CEILING,
    FakeEventLog,
    FakeQueue,
    FakeStorage,
)
from tests.support.postgres_endpoint import (
    PostgresEndpoint,
    postgres_endpoint,
    run_alembic_upgrade,
)

pytestmark = pytest.mark.integration

_PG_IMAGE = "pgvector/pgvector:0.8.1-pg16"
_OWNER_USER = "postgres"
_OWNER_PASSWORD = "postgres"  # noqa: S105 - throwaway test container credential
_DB_NAME = "mobeats_kb"
_APP_USER = "mobeats_app"
_APP_PASSWORD = "mobeats_app_local"  # noqa: S105 - throwaway test container credential

_DRIVE_ID = "0AUnidadTekiio"
_RAW_BUCKET = "mobeats-kb-raw"
_EMBED_DIM = 1024
_TEXT = (
    "El acuerdo marco fija la responsabilidad del proveedor y la vigencia del "
    "contrato firmado entre las partes. " * 8
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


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
def owner_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.owner_url()


@pytest.fixture(scope="module")
def app_engine_url(pg_container: PostgresEndpoint) -> str:
    return pg_container.async_url(_APP_USER, _APP_PASSWORD)


class _ConstantEmbedding(EmbeddingPort):
    """Un vector unitario fijo. Determinista a proposito.

    La propiedad bajo prueba es si el chunk ESTA o NO en el retrieval, no si el
    modelo lo ubica bien. Un embedding real haria depender el resultado de un
    servicio externo sin agregar nada a la pregunta.
    """

    def __init__(self) -> None:
        self.calls = 0

    @staticmethod
    def _vector() -> list[float]:
        values = [0.0] * _EMBED_DIM
        values[0] = 1.0
        return values

    async def embed(self, text: str, model: str = "bge-m3") -> Embedding:
        del text
        self.calls += 1
        return Embedding(values=self._vector(), model=model)

    async def embed_batch(self, texts: list[str], model: str = "bge-m3") -> list[Embedding]:
        self.calls += 1
        return [Embedding(values=self._vector(), model=model) for _ in texts]


class _MovableDrive:
    """Drive en memoria cuya ESTRUCTURA se puede mover entre corridas.

    ``tests.support.drive_sync_doubles.FakeDrive`` no sirve tal cual: consume su
    lista de paginas y no expone una forma de re-parentar un archivo, que es
    justo el evento que este test tiene que producir tres veces.
    """

    def __init__(self, *, folders: dict[str, DriveFile], file: DriveFile, content: bytes) -> None:
        self._folders = dict(folders)
        self._file = file
        self._content = content
        self._page: ChangePage = ChangePage()
        self.get_file_calls: list[str] = []

    # -- control del test ---------------------------------------------------- #

    def move_file_to(self, folder_id: str) -> None:
        self._file = replace(self._file, parents=(folder_id,))

    def announce_file_change(self) -> None:
        self._page = ChangePage(
            changes=(DriveChange(file_id=self._file.file_id, removed=False),),
            new_start_page_token=f"t-{uuid.uuid4().hex[:8]}",
        )

    # -- DrivePort ----------------------------------------------------------- #

    async def get_start_page_token(self, drive_id: str) -> str:
        del drive_id
        return "t0"

    async def list_changes(self, drive_id: str, page_token: str) -> ChangePage:
        del drive_id, page_token
        page, self._page = self._page, ChangePage()
        return page

    async def list_folder_children(
        self, drive_id: str, folder_id: str, page_token: str | None = None
    ) -> Any:
        raise NotImplementedError("4.2 no ejercita la sincronizacion inicial")

    async def get_file(self, file_id: str) -> DriveFile:
        self.get_file_calls.append(file_id)
        if file_id == self._file.file_id:
            return self._file
        return self._folders[file_id]

    async def get_parents(self, file_id: str) -> list[str]:
        raise NotImplementedError

    async def download(self, file_id: str) -> tuple[bytes, str]:
        del file_id
        return self._content, "text/plain"

    async def export(self, file_id: str, export_mime: str) -> tuple[bytes, str]:
        raise NotImplementedError("el archivo de prueba no es un nativo de Google")

    async def resolve_link(self, link: str) -> Any:
        raise NotImplementedError


# ---------------------------------------------------------------------------
# Seed + harness
# ---------------------------------------------------------------------------


async def _seed(owner_engine_url: str, *, org_id: str, folders: dict[str, str]) -> None:
    """One org and one collection per linked Drive folder."""
    engine = create_async_engine(owner_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
            )
            await conn.execute(
                sa.text("INSERT INTO orgs (id, name) VALUES (:id, :n) ON CONFLICT DO NOTHING"),
                {"id": org_id, "n": f"Org {org_id[:8]}"},
            )
            for folder_id, collection_id in folders.items():
                await conn.execute(
                    sa.text(
                        "INSERT INTO collections (id, org_id, name, drive_id, drive_folder_id, "
                        "drive_link, drive_sync_state) "
                        "VALUES (:id, :org, :n, :drv, :fid, :link, 'pendiente')"
                    ),
                    {
                        "id": collection_id,
                        "org": org_id,
                        "n": folder_id,
                        "drv": _DRIVE_ID,
                        "fid": folder_id,
                        "link": f"https://drive.google.com/drive/folders/{folder_id}",
                    },
                )
    finally:
        await engine.dispose()


async def _run_ingest_job(
    *,
    app_engine_url: str,
    storage: FakeStorage,
    search: OpenSearchSearchAdapter,
    embedding: EmbeddingPort,
    payload: dict[str, Any],
) -> None:
    """Run the SAME use case the ingest worker runs, on the job the sync enqueued.

    The engine hands off through the queue (D14) and stops there; without running
    this half, "the chunks come back into retrieval" could not be observed at all
    — the lift only puts the row back to ``pending``.
    """
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    config = payload["config"]
    try:
        async with sessionmaker() as session, session.begin():
            conn = await session.connection()
            await set_tenant_guc(
                conn, make_claims(payload["org_id"], tuple(payload["project_ids"]))
            )
            use_case = IngestDocumentUseCase(
                storage=storage,
                parser_factory=ParserFactory(),
                chunking_service=ChunkingService(),
                chunk_repo=SQLAChunkRepository(conn),
                raw_bucket=_RAW_BUCKET,
                embedding_port=embedding,
                search_port=search,
            )
            await use_case.execute(
                org_id=payload["org_id"],
                project_id=payload["project_ids"][0],
                source_id=payload["source_id"],
                source_type=payload["source_type"],
                storage_key=payload["storage_key"],
                content_type=config.get("content_type", "text/plain"),
                filename=config.get("filename", "nota.txt"),
            )
    finally:
        await engine.dispose()
    await search.refresh(DEFAULT_INDEX)


async def _semantic_hits(app_engine_url: str, *, org_id: str, collection_id: str) -> list[Any]:
    """Consulta semantica REAL (pgvector) acotada a UNA coleccion."""
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.connect() as conn, conn.begin():
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
            )
            adapter = PgVectorRetrievalAdapter(conn)
            query_vector = [0.0] * _EMBED_DIM
            query_vector[0] = 1.0
            return await adapter.semantic_search(query_vector, [collection_id], top_k=20)
    finally:
        await engine.dispose()


async def _lexical_hits(
    search: OpenSearchSearchAdapter, *, source_id: str, collection_id: str
) -> list[dict[str, Any]]:
    """La otra mitad del corte: el indice compartido, que no tiene RLS."""
    await search.refresh(DEFAULT_INDEX)
    hits = await search.lexical_search(
        DEFAULT_INDEX,
        "acuerdo marco responsabilidad proveedor",
        size=20,
        filters={COLLECTION_FILTER_FIELD: [collection_id]},
    )
    return [hit for hit in hits if hit.get("source_id") == source_id]


async def _file_state_row(app_engine_url: str, *, org_id: str, file_id: str) -> Any:
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
            )
            return (
                await conn.execute(
                    sa.text(
                        "SELECT state, collection_id::text AS collection_id, "
                        "suspended_from_collection_id::text AS suspended_from, relative_path "
                        "FROM drive_file_state WHERE file_id = :f"
                    ),
                    {"f": file_id},
                )
            ).one()
    finally:
        await engine.dispose()


async def _source_collection(app_engine_url: str, *, org_id: str, source_id: str) -> str:
    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    try:
        async with engine.begin() as conn:
            await conn.execute(
                sa.text("SELECT set_config('app.current_org_id', :o, true)"), {"o": org_id}
            )
            return str(
                (
                    await conn.execute(
                        sa.text("SELECT collection_id::text FROM sources WHERE id = :s"),
                        {"s": source_id},
                    )
                ).scalar_one()
            )
    finally:
        await engine.dispose()


async def _round_trip(
    *,
    app_engine_url: str,
    owner_engine_url: str,
    opensearch_url: str,
    home_label: str,
    away_label: str,
) -> None:
    """Un ida y vuelta completo: ingesta -> mudanza -> regreso, con las tres consultas.

    ``home`` es la carpeta donde el documento vive y donde sus chunks pertenecen;
    ``away`` es la otra sensibilidad. La funcion no sabe cual es mas restrictiva,
    y ese es el punto: D9 suspende ante CUALQUIER cambio de coleccion atribuida,
    no solo ante uno que suba de sensibilidad.
    """
    org_id = str(uuid.uuid4())
    home_folder = f"folder-{home_label}-{uuid.uuid4().hex[:6]}"
    away_folder = f"folder-{away_label}-{uuid.uuid4().hex[:6]}"
    home_collection = str(uuid.uuid4())
    away_collection = str(uuid.uuid4())
    file_id = f"file-{uuid.uuid4().hex[:8]}"

    await _seed(
        owner_engine_url,
        org_id=org_id,
        folders={home_folder: home_collection, away_folder: away_collection},
    )

    drive = _MovableDrive(
        folders={
            home_folder: DriveFile(
                file_id=home_folder,
                name=home_label,
                mime_type="application/vnd.google-apps.folder",
                parents=(),
            ),
            away_folder: DriveFile(
                file_id=away_folder,
                name=away_label,
                mime_type="application/vnd.google-apps.folder",
                parents=(),
            ),
        },
        file=DriveFile(
            file_id=file_id, name="acuerdo.txt", mime_type="text/plain", parents=(home_folder,)
        ),
        content=_TEXT.encode("utf-8"),
    )

    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    repository = PostgresDriveSyncRepository(engine)
    writer = PostgresDriveSourceWriter(engine, org_id=org_id)
    storage = FakeStorage()
    queue = FakeQueue()
    search = OpenSearchSearchAdapter(base_url=opensearch_url)
    embedding = _ConstantEmbedding()
    use_case = SyncDriveCorpusUseCase(
        drive=drive,  # type: ignore[arg-type] - doble estructural del port
        repository=repository,
        source_writer=writer,
        queue=queue,
        search=search,
        storage=storage,
        # La bitacora NO es lo que este test fija, pero el motor la exige sin
        # default: un no-op por omision seria una via de olvido silencioso (D9).
        event_log=FakeEventLog(),
        raw_bucket=_RAW_BUCKET,
        max_bytes_for=lambda _ct: NO_SIZE_CEILING,
    )

    try:
        # El indice compartido tiene que existir y tener `collection_id` MAPEADO
        # antes de la primera busqueda: sin el mapeo, el filtro que separa a un
        # tenant de otro no filtraria nada.
        await search.ensure_index(DEFAULT_INDEX)
        await repository.create_cursor_if_absent(org_id, _DRIVE_ID, "t0")

        # --- MOMENTO 1: el documento vive en su carpeta y responde ---------- #
        drive.announce_file_change()
        first = await use_case.run(org_id, _DRIVE_ID)
        assert first.dispatched == 1, (
            f"la primera corrida tiene que materializar el archivo: {first}"
        )
        job = queue.enqueued[0][1]
        source_id = job["source_id"]
        await _run_ingest_job(
            app_engine_url=app_engine_url,
            storage=storage,
            search=search,
            embedding=embedding,
            payload=job,
        )

        hits = await _semantic_hits(app_engine_url, org_id=org_id, collection_id=home_collection)
        assert hits, "momento 1: el documento ingerido tiene que contestar la consulta semantica"
        lexical = await _lexical_hits(search, source_id=source_id, collection_id=home_collection)
        assert lexical, "momento 1: y tambien la lexica — el corte tiene que sacarlo de LAS DOS"

        # --- MOMENTO 2: se lo mueve, y deja de responder -------------------- #
        drive.move_file_to(away_folder)
        drive.announce_file_change()
        await use_case.run(org_id, _DRIVE_ID)

        row = await _file_state_row(app_engine_url, org_id=org_id, file_id=file_id)
        assert row.state == "suspended", f"el movimiento tiene que suspender, quedo {row.state!r}"
        assert row.suspended_from == home_collection, (
            "la suspension tiene que recordar de DONDE venian los chunks: es lo unico "
            "contra lo que el levantado puede comparar"
        )
        assert await _source_collection(app_engine_url, org_id=org_id, source_id=source_id) == (
            home_collection
        ), "una suspension NUNCA mueve `sources.collection_id` (seria la reclasificacion M2)"

        for scope in (home_collection, away_collection):
            assert not await _semantic_hits(app_engine_url, org_id=org_id, collection_id=scope), (
                "momento 2: un documento suspendido no contesta en NINGUNA de las dos carpetas"
            )
        assert not await _lexical_hits(
            search, source_id=source_id, collection_id=home_collection
        ), "momento 2: y tampoco en BM25, que es la mitad del corte sin RLS"

        # --- la trampa: el mapa apunta a la coleccion equivocada ------------ #
        await repository.upsert_folder_mapping(
            DriveFolderMapping(
                org_id=org_id,
                folder_id=home_folder,
                collection_id=away_collection,
                parent_folder_id=None,
            )
        )

        # --- MOMENTO 3: vuelve a su carpeta y responde otra vez -------------- #
        drive.move_file_to(home_folder)
        drive.announce_file_change()
        third = await use_case.run(org_id, _DRIVE_ID)
        assert third.dispatched == 1, f"el levantado se reingesta por el camino de siempre: {third}"
        assert len(queue.enqueued) == 2, "y por la MISMA cola, no por un mecanismo nuevo"
        second_job = queue.enqueued[1][1]
        assert second_job["source_id"] == source_id, (
            "el levantado NO es un alta: ADR-021 reingesta la MISMA fuente"
        )
        await _run_ingest_job(
            app_engine_url=app_engine_url,
            storage=storage,
            search=search,
            embedding=embedding,
            payload=second_job,
        )

        row = await _file_state_row(app_engine_url, org_id=org_id, file_id=file_id)
        assert row.state == "ingested", (
            f"tras el despacho la fila queda ingerida, quedo {row.state!r}"
        )
        assert row.collection_id == home_collection, (
            "la atribucion tiene que salir de la API, no del mapa envenenado"
        )
        assert row.suspended_from is None, "una fila levantada ya no recuerda una suspension"

        repaired = await repository.get_folder_mapping(org_id, home_folder)
        assert repaired is not None and repaired.collection_id == home_collection, (
            "la corrida que re-resuelve contra la API tambien REPARA la entrada rancia, "
            "asi que la proxima lectura del mapa ya no miente"
        )

        hits = await _semantic_hits(app_engine_url, org_id=org_id, collection_id=home_collection)
        assert hits, "momento 3: los chunks vuelven al retrieval de la carpeta REAL"
        assert not await _semantic_hits(
            app_engine_url, org_id=org_id, collection_id=away_collection
        ), (
            "momento 3: y NO aparecen en la otra sensibilidad — restituir ahi seria "
            "exactamente la sobre-exposicion que D26 existe para impedir"
        )
        lexical = await _lexical_hits(search, source_id=source_id, collection_id=home_collection)
        assert lexical, "momento 3: BM25 tambien tiene que recuperarlos"
    finally:
        await engine.dispose()


# ---------------------------------------------------------------------------
# Las dos direcciones
# ---------------------------------------------------------------------------


async def test_suspension_lift_round_trip_from_publico_interno_to_confidencial_and_back(
    app_engine_url: str,
    owner_engine_url: str,
    opensearch_container: dict[str, Any],
) -> None:
    """P -> C -> P, con consulta semantica en los tres momentos."""
    await _round_trip(
        app_engine_url=app_engine_url,
        owner_engine_url=owner_engine_url,
        opensearch_url=opensearch_container["url"],
        home_label="publico-interno",
        away_label="confidencial",
    )


async def test_suspension_lift_round_trip_from_confidencial_to_publico_interno_and_back(
    app_engine_url: str,
    owner_engine_url: str,
    opensearch_container: dict[str, Any],
) -> None:
    """C -> P -> C, la direccion en la que equivocarse SOBRE-EXPONE.

    Es la misma mecanica que la de arriba y no es redundante: aca el documento
    pertenece a Confidencial, y un levantado que restituyera contra la carpeta
    de paso lo dejaria contestando consultas de Publico interno. Por eso el
    tercer momento aserta ADEMAS que la otra sensibilidad sigue vacia.
    """
    await _round_trip(
        app_engine_url=app_engine_url,
        owner_engine_url=owner_engine_url,
        opensearch_url=opensearch_container["url"],
        home_label="confidencial",
        away_label="publico-interno",
    )


# ---------------------------------------------------------------------------
# Correccion del review 4R — C-6: el corte contra un job que todavia esta en vuelo
# ---------------------------------------------------------------------------


async def test_a_suspension_that_races_the_ingest_job_never_leaves_it_retrievable(
    app_engine_url: str,
    owner_engine_url: str,
    opensearch_container: dict[str, Any],
) -> None:
    """La fila se marca `ingested` AL ENCOLAR, no al terminar — y esa es la carrera.

    El orden de este test es el defecto: despachar, suspender en una SEGUNDA
    corrida, y recien entonces correr el job encolado. Con el corte sin
    serializar, `_cut_chunks` archiva cero (todavia no hay chunks), la fila queda
    `suspended`, el job corre despues y escribe e indexa el documento. Queda algo
    que dice `suspended_by_move` contestando semantica y BM25, y ninguna
    delete-fence lo ve: las dos leen `sources.deleted_at` y el corte no escribe
    nada en `sources`.

    Por eso las dos aserciones finales son sobre RETRIEVAL REAL y no sobre la
    fila: asertar el estado probaria que la maquina cree que corto.

    El `announce_file_change` antes de la tercera corrida no es una concesion:
    el cursor NO avanzo —se asevera— asi que el feed real volveria a reportar el
    mismo cambio. `_MovableDrive` consume su pagina, y hay que volver a ponersela.
    """
    org_id = str(uuid.uuid4())
    home_folder = f"folder-home-{uuid.uuid4().hex[:6]}"
    away_folder = f"folder-away-{uuid.uuid4().hex[:6]}"
    home_collection = str(uuid.uuid4())
    away_collection = str(uuid.uuid4())
    file_id = f"file-{uuid.uuid4().hex[:8]}"

    await _seed(
        owner_engine_url,
        org_id=org_id,
        folders={home_folder: home_collection, away_folder: away_collection},
    )

    drive = _MovableDrive(
        folders={
            home_folder: DriveFile(
                file_id=home_folder,
                name="home",
                mime_type="application/vnd.google-apps.folder",
                parents=(),
            ),
            away_folder: DriveFile(
                file_id=away_folder,
                name="away",
                mime_type="application/vnd.google-apps.folder",
                parents=(),
            ),
        },
        file=DriveFile(
            file_id=file_id, name="acuerdo.txt", mime_type="text/plain", parents=(home_folder,)
        ),
        content=_TEXT.encode("utf-8"),
    )

    engine = create_async_engine(app_engine_url, poolclass=sa.pool.NullPool)
    repository = PostgresDriveSyncRepository(engine)
    writer = PostgresDriveSourceWriter(engine, org_id=org_id)
    storage = FakeStorage()
    queue = FakeQueue()
    search = OpenSearchSearchAdapter(base_url=opensearch_container["url"])
    use_case = SyncDriveCorpusUseCase(
        drive=drive,  # type: ignore[arg-type] - doble estructural del port
        repository=repository,
        source_writer=writer,
        queue=queue,
        search=search,
        storage=storage,
        # La bitacora NO es lo que este test fija, pero el motor la exige sin
        # default: un no-op por omision seria una via de olvido silencioso (D9).
        event_log=FakeEventLog(),
        raw_bucket=_RAW_BUCKET,
        max_bytes_for=lambda _ct: NO_SIZE_CEILING,
    )

    try:
        await search.ensure_index(DEFAULT_INDEX)
        await repository.create_cursor_if_absent(org_id, _DRIVE_ID, "t0")

        # --- corrida 1: se despacha, y el job queda EN COLA sin correr ------ #
        drive.announce_file_change()
        first = await use_case.run(org_id, _DRIVE_ID)
        assert first.dispatched == 1, f"setup: el archivo tiene que despacharse: {first}"
        job = queue.enqueued[0][1]
        source_id = job["source_id"]
        token_after_dispatch = await repository.get_cursor(org_id, _DRIVE_ID)
        assert token_after_dispatch is not None

        # --- corrida 2: se mueve mientras el job sigue en vuelo ------------- #
        drive.move_file_to(away_folder)
        drive.announce_file_change()
        await use_case.run(org_id, _DRIVE_ID)

        row = await _file_state_row(app_engine_url, org_id=org_id, file_id=file_id)
        assert row.state == "ingested", (
            "la suspension se DIFIERE mientras el job no aterrizo; quedo "
            f"{row.state!r}, que es el estado a medias que deja el documento expuesto"
        )
        held = await repository.get_cursor(org_id, _DRIVE_ID)
        assert held is not None
        assert held.page_token == token_after_dispatch.page_token, (
            "una decision diferida solo vuelve si el cursor se queda quieto"
        )

        # --- el job aterriza DESPUES de la decision diferida ---------------- #
        await _run_ingest_job(
            app_engine_url=app_engine_url,
            storage=storage,
            search=search,
            embedding=_ConstantEmbedding(),
            payload=job,
        )
        assert await _semantic_hits(app_engine_url, org_id=org_id, collection_id=home_collection), (
            "setup: el job escribio los chunks, que es lo que el corte prematuro no veia"
        )

        # --- corrida 3: el tick siguiente SI suspende, y ahora hay que cortar #
        drive.announce_file_change()
        await use_case.run(org_id, _DRIVE_ID)

        row = await _file_state_row(app_engine_url, org_id=org_id, file_id=file_id)
        assert row.state == "suspended", "diferir es POSPONER, no cancelar"
        assert row.suspended_from == home_collection

        for scope in (home_collection, away_collection):
            assert not await _semantic_hits(app_engine_url, org_id=org_id, collection_id=scope), (
                "el documento suspendido NO puede seguir contestando la consulta semantica"
            )
        assert not await _lexical_hits(
            search, source_id=source_id, collection_id=home_collection
        ), "ni BM25, que es la mitad del corte que no tiene RLS"
    finally:
        await engine.dispose()
