"""Re-ingesta, a mano de un operador, de PDFs que quedaron letra-espaciados.

    python -m mobeats_kb.infrastructure.ops.reingest_letter_spaced_pdfs --org-id <uuid> [...]
    python -m mobeats_kb.infrastructure.ops.reingest_letter_spaced_pdfs --org-id <uuid> --apply

Spec: ``pdf-letter-spaced-reingest``.
Runbook: ``docs/setup/reingest-letter-spaced-pdfs-runbook.md``.

POR QUÉ EXISTE
--------------
Antes del arreglo de ``PDFParser`` (spec ``text-parsers`` §pdf-parser), pypdf devolvía
``y  r e a l i z o`` para PDFs que posicionan cada glifo por separado (Engram #3099), y
esos chunks quedaron guardados así. No hay endpoint que re-ingiera una source existente
y drive-sync saltea un archivo con el mismo hash: sin este módulo no se corrigen nunca.

AISLAMIENTO — mismo mecanismo que ``backfill_search_index``
----------------------------------------------------------
Corre con el rol de la app (``get_sessionmaker``: ``mobeats_app``, NOBYPASSRLS). Cada
lectura abre SU transacción, setea ``app.current_org_id`` con ``set_config(..., true)``
(LOCAL: muere en el COMMIT) Y filtra ``WHERE org_id = :org_id`` explícito — ver
``persistence/postgres/chunk_index_reader.py``. El filtro no es redundante: en los tests
el owner bypassea RLS y un SQL que dependiera solo del GUC leería todas las orgs. Las orgs
se piden por ``--org-id``: la tabla ``orgs`` tiene RLS y no se enumera.

QUÉ DECIDE QUE UNA SOURCE SE RE-INGIERA — el ARCHIVO, no los chunks
-------------------------------------------------------------------
Los chunks guardados no tienen saltos de línea y tienen espacios simples
(``ChunkingService``), así que el predicado por línea del parser no se les puede aplicar:
juzgaba un chunk entero de una vez y perdía el texto letra-espaciado que era minoría de su
chunk (review RESILIENCE-002). La decisión es re-extraer el archivo guardado con la MISMA
extracción del parser (``extract_page_texts``) y marcar la source si el MISMO arreglo
(``rejoin_letter_spaced_lines``) la cambia. El archivo se baja con el adaptador de storage
del worker y la configuración de la app: ninguna credencial nueva.

Solo se baja el archivo de las sources PDF cuyos chunks activos tienen una corrida de más
de 5 tokens de una letra seguidos (``has_letter_spaced_run``). Eso es lo que hace converger
una nueva corrida: el archivo NO cambia al re-ingerir, así que sin ese filtro una source ya
corregida se volvería a marcar para siempre. Ya re-ingerida con el arreglo, sus chunks
pierden la corrida y no se vuelve a bajar.

Por source el reporte dice FLAGGED (se re-ingiere), UNCHANGED (el arreglo no cambia su
archivo: la corrida de sus chunks es otra cosa) o UNREADABLE (sin ``storage_key``, o el
archivo no se pudo bajar o leer; se reporta y la corrida sigue).

QUÉ HACE
--------
* Sin ``--apply`` (default): lista las sources afectadas y NO escribe ni encola nada.
* ``--limit N``: corta después de N sources FLAGGED (y avisa cuántas quedaron sin examinar).
* Con ``--apply``: encola el job existente ``ingest_source`` con el mismo payload que
  arman upload y drive-sync, tomado de la fila guardada (el archivo ya está en S3), sin
  más de ``--max-in-flight`` sources de la corrida sin terminar a la vez. Después compara
  chunks activos en pgvector contra documentos en OpenSearch (escritura best-effort) y
  sale con exit != 0 ante cualquier discrepancia, falla o source salteada.

"Terminada" se mide sin escribir nada: la source llegó a un estado terminal
(``completed`` o ``failed``) con ``updated_at`` POSTERIOR al instante en que esta corrida la
encoló (reloj de la DB, ``clock_timestamp()``; ``updated_at`` lo pone un trigger en cada
UPDATE). Ni el estado solo —recién encolada sigue ``completed``— ni la ``version`` sirven: el
worker solo incrementa la versión dentro de la transacción de datos, que en una falla se
revierte, y ``_mark_failed`` escribe ``failed`` con la versión VIEJA (review RESILIENCE-001).

Cada source se resuelve por separado: ``failed`` se reporta FAILED, una que no termina en
``--timeout-seconds`` se reporta TIMEOUT y libera su lugar, y una borrada mientras tanto se
reporta BORRADA. En ningún caso se deja de encolar el resto.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from collections.abc import Awaitable, Callable, Collection, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol, TextIO

from opentelemetry import trace
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from mobeats_kb.infrastructure.parsers.pdf_parser import (
    extract_page_texts,
    rejoin_letter_spaced_lines,
)
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.ports.search_port import DEFAULT_INDEX

INGEST_TASK = "ingest_source"
BACKFILL_REMEDY = "infrastructure/workers/backfill_search_index.py"
DEFAULT_MAX_IN_FLIGHT = 2
DEFAULT_POLL_SECONDS = 5.0
DEFAULT_TIMEOUT_SECONDS = 1800.0

_PDF_CONTENT_TYPE = "application/pdf"
_TERMINAL_STATUSES = ("completed", "failed")
_TRACER_NAME = "mobeats_kb.ops.reingest_letter_spaced_pdfs"

_SET_GUC = text("SELECT set_config('app.current_org_id', :org_id, true)")

# ONE statement on purpose: the explicit ``s.org_id = :org_id`` is the single filter
# that scopes the listing, and chunks are tied to the same org by the join. Two
# separately filtered queries would each mask the other's missing filter, and the
# isolation test (run as the RLS-bypassing owner) could no longer catch either.
_LIST_CANDIDATE_CHUNKS = text(
    """
    SELECT s.id::text AS id, s.org_id::text AS org_id,
           s.collection_id::text AS collection_id, s.name, s.source_type, s.config,
           s.storage_key, c.text AS chunk_text
    FROM sources s
    JOIN chunks c
      ON c.source_id = s.id AND c.org_id = s.org_id AND c.deleted_at IS NULL
    WHERE s.org_id = :org_id
      AND s.deleted_at IS NULL
      AND s.config->>'content_type' = :content_type
      AND s.status IN ('completed', 'failed')
    ORDER BY s.name, s.id
    """
)

_SOURCE_STATE = text(
    """
    SELECT status, updated_at > :enqueued_at AS touched_since_enqueue FROM sources
    WHERE org_id = :org_id AND id = :source_id AND deleted_at IS NULL
    """
)

_DB_NOW = text("SELECT clock_timestamp()")

_COUNT_ACTIVE_CHUNKS = text(
    """
    SELECT count(*) FROM chunks
    WHERE org_id = :org_id AND source_id = :source_id AND deleted_at IS NULL
    """
)

_ACTIVE_CHUNK_TEXTS = text(
    """
    SELECT text FROM chunks
    WHERE org_id = :org_id AND source_id = :source_id AND deleted_at IS NULL
    """
)

# Stored chunks have NO newlines and single spaces only (``ChunkingService`` splits on
# whitespace and joins with one space), so a stored chunk cannot be judged line by line.
# What survives storage is a RUN of single-letter tokens: MORE than this many in a row.
LETTER_SPACED_RUN_EXCLUSIVE = 5

_NO_ORG_MESSAGE = (
    "--org-id es obligatorio (repetible). Las orgs NO se enumeran desde la DB: la tabla "
    "orgs tiene RLS y este módulo corre con el rol de la app, así que el alcance de la "
    "corrida se declara explícitamente."
)


class QueueLike(Protocol):
    async def enqueue(
        self, task_name: str, payload: dict[str, Any], queue: str = "default"
    ) -> str: ...


class ObjectReader(Protocol):
    """The read half of ``StoragePort`` — what the ingest worker downloads with."""

    async def get_object(self, bucket: str, key: str) -> bytes: ...


class SearchCounter(Protocol):
    async def refresh(self, index_name: str) -> None: ...

    async def count(self, index_name: str, filters: dict[str, Any]) -> int: ...


Sleep = Callable[[float], Awaitable[None]]


@dataclass(frozen=True)
class AffectedSource:
    id: str
    org_id: str
    collection_id: str
    name: str
    source_type: str
    config: dict[str, Any]
    storage_key: str | None
    affected_chunks: int
    active_chunks: int


@dataclass
class Outcome:
    source: AffectedSource
    # completed | failed | timeout | deleted | enqueue_failed | not_enqueued
    state: str = "not_enqueued"
    pg_chunks: int | None = None
    search_docs: int | None = None
    still_spaced: bool = False


def has_letter_spaced_run(text_: str) -> bool:
    """True when ``text_`` holds MORE than 5 consecutive single-letter alphabetic tokens.

    Unlike the parser's per-line predicate, this does not depend on what share of the
    text is letter-spaced, so a short letter-spaced passage inside a long, ordinary
    chunk is still caught. Digits and punctuation break the run.
    """
    run = 0
    for token in text_.split():
        if len(token) == 1 and token.isalpha():
            run += 1
            if run > LETTER_SPACED_RUN_EXCLUSIVE:
                return True
        else:
            run = 0
    return False


@dataclass(frozen=True)
class Detection:
    source: AffectedSource
    verdict: str  # flagged | unchanged | unreadable
    detail: str = ""


async def find_candidate_sources(
    sessionmaker: async_sessionmaker[AsyncSession], org_id: str
) -> tuple[list[AffectedSource], int]:
    """PDF sources of ``org_id`` (terminal, not deleted) whose chunks hold a spaced run.

    Returns the candidates and how many PDF sources with active chunks were scanned.
    Only a pre-filter: the decision is :func:`detect_letter_spaced_files`.
    """
    candidates: list[AffectedSource] = []
    scanned = 0
    async with sessionmaker() as session, session.begin():
        conn = await session.connection()
        await conn.execute(_SET_GUC, {"org_id": org_id})
        # Streamed: chunk texts of every PDF of the org never sit in memory at once.
        result = await conn.stream(
            _LIST_CANDIDATE_CHUNKS, {"org_id": org_id, "content_type": _PDF_CONTENT_TYPE}
        )
        rows: list[Any] = []
        async for row in result:
            if rows and rows[-1].id != row.id:
                scanned += 1
                _append_if_candidate(candidates, rows)
                rows = []
            rows.append(row)
        if rows:
            scanned += 1
            _append_if_candidate(candidates, rows)
    return candidates, scanned


def _append_if_candidate(candidates: list[AffectedSource], rows: Sequence[Any]) -> None:
    """``rows`` are the active chunks of ONE source (same source columns on each)."""
    hits = sum(has_letter_spaced_run(row.chunk_text) for row in rows)
    if hits == 0:
        return
    row = rows[0]
    config = row.config if isinstance(row.config, dict) else json.loads(row.config)
    candidates.append(
        AffectedSource(
            id=row.id,
            org_id=row.org_id,
            collection_id=row.collection_id,
            name=row.name,
            source_type=row.source_type,
            config=config,
            storage_key=row.storage_key,
            affected_chunks=hits,
            active_chunks=len(rows),
        )
    )


def file_is_letter_spaced(raw: bytes) -> bool:
    """True when the parser fix changes the raw extraction of this file (authoritative)."""
    return any(rejoin_letter_spaced_lines(page) != page for page in extract_page_texts(raw))


async def _detect_one(storage: ObjectReader, raw_bucket: str, source: AffectedSource) -> Detection:
    if not source.storage_key:
        return Detection(source, "unreadable", "sin storage_key: el archivo no está en S3")
    try:
        raw = await storage.get_object(raw_bucket, source.storage_key)
        letter_spaced = file_is_letter_spaced(raw)
    except Exception as exc:  # noqa: BLE001 - reported per source, the run continues
        return Detection(source, "unreadable", f"{type(exc).__name__}: {exc}")
    return Detection(source, "flagged" if letter_spaced else "unchanged")


async def detect_letter_spaced_files(
    storage: ObjectReader,
    raw_bucket: str,
    candidates: Sequence[AffectedSource],
    *,
    limit: int | None,
) -> tuple[list[Detection], int]:
    """Re-extract each candidate's stored file; stop after ``limit`` flagged sources.

    Returns the detections and how many candidates were left unexamined by the limit.
    """
    detections: list[Detection] = []
    flagged = 0
    for position, source in enumerate(candidates):
        if limit is not None and flagged >= limit:
            return detections, len(candidates) - position
        detection = await _detect_one(storage, raw_bucket, source)
        flagged += detection.verdict == "flagged"
        detections.append(detection)
    return detections, 0


def build_ingest_payload(source: AffectedSource) -> dict[str, Any]:
    """The payload upload and drive-sync enqueue, rebuilt from the stored row."""
    return {
        "org_id": source.org_id,
        "project_ids": [source.collection_id],
        "source_id": source.id,
        "source_type": source.source_type,
        "config": source.config,
        "storage_key": source.storage_key,
    }


async def _db_now(sessionmaker: async_sessionmaker[AsyncSession]) -> datetime:
    """The DB clock: ``updated_at`` is stamped by the DB, so compare against the DB."""
    async with sessionmaker() as session, session.begin():
        conn = await session.connection()
        now: datetime = (await conn.execute(_DB_NOW)).scalar_one()
    return now


async def _settled_state(
    sessionmaker: async_sessionmaker[AsyncSession],
    source: AffectedSource,
    enqueued_at: datetime,
) -> str | None:
    """``completed``/``failed``/``deleted`` once settled after ``enqueued_at``; else None."""
    async with sessionmaker() as session, session.begin():
        conn = await session.connection()
        await conn.execute(_SET_GUC, {"org_id": source.org_id})
        row = (
            await conn.execute(
                _SOURCE_STATE,
                {"org_id": source.org_id, "source_id": source.id, "enqueued_at": enqueued_at},
            )
        ).fetchone()
    if row is None:  # soft-deleted meanwhile: the worker's fence writes nothing
        return "deleted"
    if row.status in _TERMINAL_STATUSES and row.touched_since_enqueue:
        return str(row.status)
    return None


async def apply_reingest(
    sessionmaker: async_sessionmaker[AsyncSession],
    queue: QueueLike,
    sources: Sequence[AffectedSource],
    *,
    max_in_flight: int,
    poll_interval: float,
    stuck_after: float,
    sleep: Sleep = asyncio.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> list[Outcome]:
    """Enqueue ``ingest_source`` per source, never more than ``max_in_flight`` unfinished.

    Every source is settled on its own: a failure or a timeout is recorded for THAT
    source and the run goes on with the rest.
    """
    outcomes = [Outcome(source=source) for source in sources]
    # outcome index -> (DB time at enqueue, local monotonic time at enqueue)
    in_flight: dict[int, tuple[datetime, float]] = {}

    async def settle_in_flight() -> None:
        for index, (enqueued_at, started) in list(in_flight.items()):
            state = await _settled_state(sessionmaker, outcomes[index].source, enqueued_at)
            if state is None and clock() - started > stuck_after:
                # Frees the slot: one stuck job must not stall every other source.
                state = "timeout"
            if state is not None:
                outcomes[index].state = state
                del in_flight[index]

    async def wait_until_below(limit: int) -> None:
        while len(in_flight) >= limit:
            await settle_in_flight()
            if len(in_flight) >= limit:
                await sleep(poll_interval)

    for index, outcome in enumerate(outcomes):
        await wait_until_below(max_in_flight)
        enqueued_at = await _db_now(sessionmaker)
        try:
            await queue.enqueue(INGEST_TASK, build_ingest_payload(outcome.source))
        except Exception:  # noqa: BLE001 - reported per source, the run continues
            outcome.state = "enqueue_failed"
            continue
        in_flight[index] = (enqueued_at, clock())
    await wait_until_below(1)
    return outcomes


async def verify_counts(
    sessionmaker: async_sessionmaker[AsyncSession],
    search: SearchCounter,
    outcomes: Sequence[Outcome],
    *,
    index_name: str = DEFAULT_INDEX,
) -> None:
    """Per completed source: pgvector vs OpenSearch counts, and whether it is still spaced.

    A worker image without the parser fix re-stores the same letter-spaced text and
    completes normally; only reading the new chunks back tells the two apart.
    """
    finished = [o for o in outcomes if o.state == "completed"]
    if not finished:
        return
    await search.refresh(index_name)
    for outcome in finished:
        source = outcome.source
        async with sessionmaker() as session, session.begin():
            conn = await session.connection()
            await conn.execute(_SET_GUC, {"org_id": source.org_id})
            scope = {"org_id": source.org_id, "source_id": source.id}
            outcome.pg_chunks = int((await conn.execute(_COUNT_ACTIVE_CHUNKS, scope)).scalar_one())
            chunk_texts = (await conn.execute(_ACTIVE_CHUNK_TEXTS, scope)).scalars()
            outcome.still_spaced = any(has_letter_spaced_run(t) for t in chunk_texts)
        outcome.search_docs = await search.count(
            index_name, {"org_id": source.org_id, "source_id": source.id}
        )


# Report flag of a source that did not complete, by the state it ended in.
_STATE_FLAGS = {
    "failed": "FAILED",
    "timeout": "TIMEOUT",
    "deleted": "BORRADA",
    "enqueue_failed": "ENCOLADO_FALLIDO",
    "not_enqueued": "NO_ENCOLADA",
}
# A source the user deleted while it was in flight has nothing left to fix.
_HARMLESS_FLAGS = frozenset({"OK", "BORRADA"})


def _flag(outcome: Outcome) -> str:
    if outcome.state != "completed":
        return _STATE_FLAGS[outcome.state]
    if outcome.still_spaced:
        return "STILL_SPACED"
    return "OK" if outcome.pg_chunks == outcome.search_docs else "DISCREPANCIA"


_VERDICT_FLAGS = {"flagged": "FLAGGED", "unchanged": "UNCHANGED", "unreadable": "UNREADABLE"}


def _write_detection(
    out: TextIO,
    *,
    scanned: int,
    detections: Sequence[Detection],
    unexamined: int,
    show_flagged: bool,
) -> None:
    flagged = sum(d.verdict == "flagged" for d in detections)
    print(
        f"DETECCIÓN — {scanned} source(s) PDF con chunks; {len(detections)} examinada(s) "
        f"re-extrayendo su archivo; {flagged} a re-ingerir.",
        file=out,
    )
    for d in detections:
        if d.verdict == "flagged" and not show_flagged:
            continue  # the apply report has its own line for each of them
        detail = f" motivo={d.detail}" if d.detail else ""
        print(
            f"  [{_VERDICT_FLAGS[d.verdict]}] source={d.source.id} org={d.source.org_id} "
            f"nombre={d.source.name!r} "
            f"chunks_con_corrida={d.source.affected_chunks}/{d.source.active_chunks}{detail}",
            file=out,
        )
    if unexamined:
        print(
            f"--limit alcanzado: {unexamined} candidata(s) sin examinar; volver a correr.",
            file=out,
        )


def _write_apply_report(out: TextIO, outcomes: Sequence[Outcome]) -> bool:
    problems = False
    print(f"APPLY — {len(outcomes)} source(s)", file=out)
    for o in outcomes:
        flag = _flag(o)
        problems = problems or flag not in _HARMLESS_FLAGS
        print(
            f"  [{flag}] source={o.source.id} org={o.source.org_id} nombre={o.source.name!r} "
            f"resultado={o.state} pgvector={o.pg_chunks} opensearch={o.search_docs}",
            file=out,
        )
    if problems:
        print(
            "Hay problemas. Si difieren pgvector y OpenSearch, el remedio del índice es el "
            f"Job de {BACKFILL_REMEDY} (la escritura en OpenSearch es best-effort). FAILED y "
            "TIMEOUT son por source: para seguir sin una source conocida como mala, volver a "
            "correr con --exclude-source-id.",
            file=out,
        )
    return problems


async def run(
    *,
    org_ids: Sequence[str],
    apply: bool,
    max_in_flight: int,
    sessionmaker: async_sessionmaker[AsyncSession],
    queue: QueueLike | None,
    search: SearchCounter | None,
    out: TextIO,
    poll_interval: float = DEFAULT_POLL_SECONDS,
    stuck_after: float = DEFAULT_TIMEOUT_SECONDS,
    sleep: Sleep = asyncio.sleep,
    index_name: str = DEFAULT_INDEX,
    exclude_source_ids: Collection[str] = (),
    storage: ObjectReader | None = None,
    raw_bucket: str = "",
    limit: int | None = None,
) -> int:
    tracer = trace.get_tracer(_TRACER_NAME)
    with tracer.start_as_current_span("ops.reingest_letter_spaced_pdfs") as span:
        span.set_attribute("reingest.apply", apply)
        span.set_attribute("reingest.org_count", len(org_ids))
        if storage is None:
            raise ValueError("la detección necesita el storage del archivo guardado")
        candidates: list[AffectedSource] = []
        scanned = 0
        for org_id in org_ids:
            org_candidates, org_scanned = await find_candidate_sources(sessionmaker, org_id)
            candidates.extend(org_candidates)
            scanned += org_scanned
        excluded = set(exclude_source_ids)
        candidates = [source for source in candidates if source.id not in excluded]
        detections, unexamined = await detect_letter_spaced_files(
            storage, raw_bucket, candidates, limit=limit
        )
        sources = [d.source for d in detections if d.verdict == "flagged"]
        unreadable = any(d.verdict == "unreadable" for d in detections)
        span.set_attribute("reingest.excluded_sources", len(excluded))
        span.set_attribute("reingest.candidate_sources", len(candidates))
        span.set_attribute("reingest.affected_sources", len(sources))
        _write_detection(
            out,
            scanned=scanned,
            detections=detections,
            unexamined=unexamined,
            show_flagged=not apply,
        )

        if not apply:
            print("DRY-RUN: nada se escribió ni encoló.", file=out)
            return 0
        if queue is None or search is None:
            raise ValueError("--apply necesita cola y buscador")

        outcomes = await apply_reingest(
            sessionmaker,
            queue,
            sources,
            max_in_flight=max_in_flight,
            poll_interval=poll_interval,
            stuck_after=stuck_after,
            sleep=sleep,
        )
        await verify_counts(sessionmaker, search, outcomes, index_name=index_name)
        problems = _write_apply_report(out, outcomes) or unreadable
        span.set_attribute("reingest.problems", problems)
        return 1 if problems else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m mobeats_kb.infrastructure.ops.reingest_letter_spaced_pdfs",
        description="Re-ingesta PDFs con chunks letra-espaciados. Dry-run por defecto.",
    )
    parser.add_argument("--org-id", action="append", default=[], dest="org_ids")
    parser.add_argument("--apply", action="store_true", help="Encolar (sin esto: solo listar)")
    parser.add_argument("--max-in-flight", type=int, default=DEFAULT_MAX_IN_FLIGHT)
    parser.add_argument("--poll-seconds", type=float, default=DEFAULT_POLL_SECONDS)
    parser.add_argument(
        "--timeout-seconds",
        type=float,
        default=DEFAULT_TIMEOUT_SECONDS,
        help="Por source: la que no termina en ese tiempo se reporta TIMEOUT y se sigue",
    )
    parser.add_argument(
        "--exclude-source-id",
        action="append",
        default=[],
        dest="exclude_source_ids",
        help="Source a dejar afuera de la corrida (repetible), p. ej. una que ya dio FAILED",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Cortar después de N sources a re-ingerir (las demás quedan para otra corrida)",
    )
    return parser


def _build_storage() -> tuple[ObjectReader, str]:
    """The adapter and raw bucket the ingest worker downloads with — same settings."""
    from mobeats_kb.api.settings import get_settings
    from mobeats_kb.infrastructure.adapters.storage.s3_adapter import S3StorageAdapter

    settings = get_settings()
    storage = S3StorageAdapter(
        endpoint_url=settings.storage_endpoint_url,
        access_key=settings.storage_access_key,
        secret_key=settings.storage_secret_key,
        region=settings.storage_region,
        bucket_raw=settings.storage_bucket_raw,
    )
    return storage, settings.storage_bucket_raw


async def _main_async(args: argparse.Namespace) -> int:
    # Imported here: a dry-run needs neither Redis nor OpenSearch (only the storage the
    # detection downloads from), and must not fail because one of them is unreachable.
    from mobeats_kb.api.settings import get_settings
    from mobeats_kb.infrastructure.adapters.queue.arq_adapter import (
        ArqQueueAdapter,
        create_arq_pool,
    )
    from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import (
        OpenSearchSearchAdapter,
    )

    sessionmaker = get_sessionmaker()
    storage, raw_bucket = _build_storage()
    if not args.apply:
        return await run(
            org_ids=args.org_ids,
            apply=False,
            max_in_flight=args.max_in_flight,
            sessionmaker=sessionmaker,
            queue=None,
            search=None,
            out=sys.stdout,
            exclude_source_ids=args.exclude_source_ids,
            storage=storage,
            raw_bucket=raw_bucket,
            limit=args.limit,
        )

    settings = get_settings()
    pool = await create_arq_pool(settings.redis_url)
    search = OpenSearchSearchAdapter(
        base_url=settings.opensearch_url,
        use_ssl=settings.opensearch_use_ssl,
        auth_mode=settings.opensearch_auth_mode,
        aws_region=settings.opensearch_aws_region,
    )
    try:
        return await run(
            org_ids=args.org_ids,
            apply=True,
            max_in_flight=args.max_in_flight,
            sessionmaker=sessionmaker,
            queue=ArqQueueAdapter(pool=pool),
            search=search,
            out=sys.stdout,
            poll_interval=args.poll_seconds,
            stuck_after=args.timeout_seconds,
            exclude_source_ids=args.exclude_source_ids,
            storage=storage,
            raw_bucket=raw_bucket,
            limit=args.limit,
        )
    finally:
        await pool.aclose()
        await search._client.close()  # noqa: SLF001 - the adapter exposes no close()


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not args.org_ids:
        print(_NO_ORG_MESSAGE, file=sys.stderr)
        return 2
    if args.max_in_flight < 1:
        print("--max-in-flight debe ser >= 1", file=sys.stderr)
        return 2
    if args.limit is not None and args.limit < 1:
        print("--limit debe ser >= 1", file=sys.stderr)
        return 2
    return asyncio.run(_main_async(args))


if __name__ == "__main__":
    sys.exit(main())
