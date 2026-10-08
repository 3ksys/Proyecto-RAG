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

QUÉ HACE
--------
* Sin ``--apply`` (default): lista las sources afectadas y NO escribe ni encola nada.
* Con ``--apply``: encola el job existente ``ingest_source`` con el mismo payload que
  arman upload y drive-sync, tomado de la fila guardada (el archivo ya está en S3), sin
  más de ``--max-in-flight`` sources de la corrida sin terminar a la vez. Después compara
  chunks activos en pgvector contra documentos en OpenSearch (escritura best-effort) y
  sale con exit != 0 ante cualquier discrepancia, falla o source salteada.

"Sin terminar" se mide sin escribir nada: una source encolada sigue en vuelo hasta que su
``version`` supera la que tenía al encolarla (el worker la incrementa al tomarla) Y su
estado es terminal. Mirar solo el estado no alcanza: recién encolada sigue ``completed``.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Any, Protocol, TextIO

from opentelemetry import trace
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from mobeats_kb.infrastructure.parsers.pdf_parser import is_letter_spaced_line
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
           s.storage_key, s.version, c.text AS chunk_text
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
    SELECT status, version FROM sources
    WHERE org_id = :org_id AND id = :source_id
    """
)

_COUNT_ACTIVE_CHUNKS = text(
    """
    SELECT count(*) FROM chunks
    WHERE org_id = :org_id AND source_id = :source_id AND deleted_at IS NULL
    """
)

_NO_ORG_MESSAGE = (
    "--org-id es obligatorio (repetible). Las orgs NO se enumeran desde la DB: la tabla "
    "orgs tiene RLS y este módulo corre con el rol de la app, así que el alcance de la "
    "corrida se declara explícitamente."
)


class QueueLike(Protocol):
    async def enqueue(
        self, task_name: str, payload: dict[str, Any], queue: str = "default"
    ) -> str: ...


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
    version: int
    affected_chunks: int
    active_chunks: int


@dataclass
class Outcome:
    source: AffectedSource
    state: str  # finished | skipped_no_storage_key | enqueue_failed | timeout | not_enqueued
    final_status: str | None = None
    pg_chunks: int | None = None
    search_docs: int | None = None


def chunk_is_letter_spaced(chunk_text: str) -> bool:
    """A chunk is affected when ANY of its lines matches the parser's predicate."""
    return any(is_letter_spaced_line(line) for line in chunk_text.split("\n"))


async def find_affected_sources(
    sessionmaker: async_sessionmaker[AsyncSession], org_id: str
) -> list[AffectedSource]:
    """PDF sources of ``org_id``, terminal and not deleted, with >= 1 letter-spaced chunk."""
    affected: list[AffectedSource] = []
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
                _append_if_affected(affected, rows)
                rows = []
            rows.append(row)
        _append_if_affected(affected, rows)
    return affected


def _append_if_affected(affected: list[AffectedSource], rows: Sequence[Any]) -> None:
    """``rows`` are the active chunks of ONE source (same source columns on each)."""
    if not rows:
        return
    hits = sum(chunk_is_letter_spaced(row.chunk_text) for row in rows)
    if hits == 0:
        return
    row = rows[0]
    config = row.config if isinstance(row.config, dict) else json.loads(row.config)
    affected.append(
        AffectedSource(
            id=row.id,
            org_id=row.org_id,
            collection_id=row.collection_id,
            name=row.name,
            source_type=row.source_type,
            config=config,
            storage_key=row.storage_key,
            version=int(row.version),
            affected_chunks=hits,
            active_chunks=len(rows),
        )
    )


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


async def _source_state(
    sessionmaker: async_sessionmaker[AsyncSession], source: AffectedSource
) -> tuple[str | None, int]:
    async with sessionmaker() as session, session.begin():
        conn = await session.connection()
        await conn.execute(_SET_GUC, {"org_id": source.org_id})
        row = (
            await conn.execute(_SOURCE_STATE, {"org_id": source.org_id, "source_id": source.id})
        ).fetchone()
    if row is None:  # deleted meanwhile: nothing left in flight
        return None, source.version
    return str(row.status), int(row.version)


async def _finished(
    sessionmaker: async_sessionmaker[AsyncSession], source: AffectedSource
) -> tuple[bool, str | None]:
    status, version = await _source_state(sessionmaker, source)
    if status is None:
        return True, None
    return version > source.version and status in _TERMINAL_STATUSES, status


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
    """Enqueue ``ingest_source`` per source, never more than ``max_in_flight`` unfinished."""
    outcomes = [Outcome(source=source, state="not_enqueued") for source in sources]
    in_flight: dict[int, float] = {}  # outcome index -> enqueued at

    async def drain(until_below: int) -> bool:
        while len(in_flight) >= until_below:
            for index in list(in_flight):
                done, status = await _finished(sessionmaker, outcomes[index].source)
                if done:
                    outcomes[index].state = "finished"
                    outcomes[index].final_status = status
                    del in_flight[index]
            if len(in_flight) < until_below:
                return True
            if any(clock() - started > stuck_after for started in in_flight.values()):
                for index in in_flight:
                    outcomes[index].state = "timeout"
                in_flight.clear()
                return False
            await sleep(poll_interval)
        return True

    for index, outcome in enumerate(outcomes):
        if outcome.source.storage_key is None:
            outcome.state = "skipped_no_storage_key"
            continue
        if not await drain(max_in_flight):
            # A stuck source still holds its slot: stop enqueuing rather than exceed the
            # ceiling. Whatever was not enqueued stays "not_enqueued" in the report.
            return outcomes
        try:
            await queue.enqueue(INGEST_TASK, build_ingest_payload(outcome.source))
        except Exception:  # noqa: BLE001 - reported per source, the run continues
            outcome.state = "enqueue_failed"
            continue
        in_flight[index] = clock()
    await drain(1)
    return outcomes


async def verify_counts(
    sessionmaker: async_sessionmaker[AsyncSession],
    search: SearchCounter,
    outcomes: Sequence[Outcome],
    *,
    index_name: str = DEFAULT_INDEX,
) -> None:
    """Fill pgvector vs OpenSearch counts for every finished source."""
    finished = [o for o in outcomes if o.state == "finished" and o.final_status is not None]
    if not finished:
        return
    await search.refresh(index_name)
    for outcome in finished:
        source = outcome.source
        async with sessionmaker() as session, session.begin():
            conn = await session.connection()
            await conn.execute(_SET_GUC, {"org_id": source.org_id})
            outcome.pg_chunks = int(
                (
                    await conn.execute(
                        _COUNT_ACTIVE_CHUNKS, {"org_id": source.org_id, "source_id": source.id}
                    )
                ).scalar_one()
            )
        outcome.search_docs = await search.count(
            index_name, {"org_id": source.org_id, "source_id": source.id}
        )


def _is_problem(outcome: Outcome) -> bool:
    return (
        outcome.state != "finished"
        or outcome.final_status != "completed"
        or outcome.pg_chunks != outcome.search_docs
    )


def _write_dry_run(out: TextIO, sources: Sequence[AffectedSource]) -> None:
    print(f"DRY-RUN — {len(sources)} source(s) afectada(s); nada se escribió ni encoló.", file=out)
    for s in sources:
        print(
            f"  source={s.id} org={s.org_id} nombre={s.name!r} "
            f"chunks_afectados={s.affected_chunks}/{s.active_chunks}",
            file=out,
        )


def _write_apply_report(out: TextIO, outcomes: Sequence[Outcome]) -> bool:
    problems = False
    print(f"APPLY — {len(outcomes)} source(s)", file=out)
    for o in outcomes:
        flag = "DISCREPANCIA" if _is_problem(o) else "OK"
        problems = problems or flag != "OK"
        reason = "sin storage_key, salteada" if o.state == "skipped_no_storage_key" else o.state
        print(
            f"  [{flag}] source={o.source.id} org={o.source.org_id} nombre={o.source.name!r} "
            f"resultado={reason} estado={o.final_status} "
            f"pgvector={o.pg_chunks} opensearch={o.search_docs}",
            file=out,
        )
    if problems:
        print(
            "Hay discrepancias. Si difieren pgvector y OpenSearch, el remedio del índice es "
            f"el Job de {BACKFILL_REMEDY} (la escritura en OpenSearch es best-effort).",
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
) -> int:
    tracer = trace.get_tracer(_TRACER_NAME)
    with tracer.start_as_current_span("ops.reingest_letter_spaced_pdfs") as span:
        span.set_attribute("reingest.apply", apply)
        span.set_attribute("reingest.org_count", len(org_ids))
        sources: list[AffectedSource] = []
        for org_id in org_ids:
            sources.extend(await find_affected_sources(sessionmaker, org_id))
        span.set_attribute("reingest.affected_sources", len(sources))

        if not apply:
            _write_dry_run(out, sources)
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
        problems = _write_apply_report(out, outcomes)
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
    parser.add_argument("--timeout-seconds", type=float, default=DEFAULT_TIMEOUT_SECONDS)
    return parser


async def _main_async(args: argparse.Namespace) -> int:
    # Imported here: a dry-run needs neither Redis nor OpenSearch, and must not fail
    # because one of them is unreachable.
    from mobeats_kb.api.settings import get_settings
    from mobeats_kb.infrastructure.adapters.queue.arq_adapter import (
        ArqQueueAdapter,
        create_arq_pool,
    )
    from mobeats_kb.infrastructure.adapters.search.opensearch_adapter import (
        OpenSearchSearchAdapter,
    )

    sessionmaker = get_sessionmaker()
    if not args.apply:
        return await run(
            org_ids=args.org_ids,
            apply=False,
            max_in_flight=args.max_in_flight,
            sessionmaker=sessionmaker,
            queue=None,
            search=None,
            out=sys.stdout,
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
    return asyncio.run(_main_async(args))


if __name__ == "__main__":
    sys.exit(main())
