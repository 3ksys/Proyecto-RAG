"""Re-enqueue `failed` sources, by hand, for an operator.

    python -m mobeats_kb.infrastructure.ops.reenqueue_failed_sources --org-id <uuid> \
        --source-id <uuid> [--source-id <uuid> ...] [--dry-run]
    python -m mobeats_kb.infrastructure.ops.reenqueue_failed_sources --org-id <uuid> \
        --collection-id <uuid> [--failure-code embedding_throttled] [--dry-run]

Spec: ``ingestion-pipeline`` §comando-de-reencolado-de-fuentes-fallidas.

WHY IT EXISTS
-------------
A source that ends `failed` is never revisited: the Drive sync marks a file ingested when
it ENQUEUES it, and there was no retry button then. On 2026-11-12 eight Drive sources failed
on embedding saturation and the only way back was re-running their jobs by hand. Saturation
is transient, so the same file re-ingests fine once the provider has headroom.

The per-row button (``POST .../sources/{source_id}/retry``) now covers one source at a
time; this command stays for bulk recovery by collection and failure code.

ISOLATION — same mechanism as ``reingest_letter_spaced_pdfs``
------------------------------------------------------------
Runs with the app role (``get_sessionmaker``: ``mobeats_app``, NOBYPASSRLS). Every
transaction sets ``app.current_org_id`` with ``set_config(..., true)`` (LOCAL: it dies at
COMMIT). The SELECTION also filters ``WHERE org_id = :org_id`` explicitly — not
redundant: a statement relying on the GUC alone would read every org under an
RLS-bypassing role. The writes go through ``SQLASourceRepository`` by source id AND
collection id, so they can only touch a row the org-scoped selection returned. The org
is declared with ``--org-id``: ``orgs`` has RLS and is never enumerated.

WHAT IT DOES
------------
* Selects with ``--source-id`` (repeatable; any status, so a non-failed id is REPORTED as
  not eligible) or ``--collection-id`` (only ``failed`` rows), optionally narrowed by
  ``--failure-code`` — the SAME closed-set classifier the API serves
  (``application/services/failure_codes.py::failure_code``). Soft-deleted sources are
  never selected.
* With EITHER selector, a ``failed`` source whose code is not in
  ``RETRYABLE_FAILURE_CODES`` is reported as not eligible and never enqueued — the same
  allowlist the retry endpoint applies (a Drive-engine failure may have no raw object,
  or an older one).
* ``--dry-run`` lists what would be re-enqueued and writes / enqueues nothing.
* Otherwise, each eligible source goes through ``RetryFailedSourceUseCase`` — the use
  case behind ``POST .../sources/{source_id}/retry``: a CONDITIONAL ``failed -> queued``
  flip (a source another actor moved in the meantime is skipped, never re-enqueued
  twice), then the ``ingest_source`` job with the payload rebuilt from the row (the same
  one upload and the Drive sync send; the stored diagnostic is not part of it). If the
  enqueue fails, the source goes back to ``failed`` with its previous diagnostic and the
  command exits 1. The command owns no SQL for those writes and no classifier.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, TextIO

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from mobeats_kb.application.services.failure_codes import failure_code, is_retryable
from mobeats_kb.application.use_cases.retry_failed_source import (
    INGEST_TASK,
    IngestJobQueue,
    RetryEnqueueError,
    RetryFailedSourceUseCase,
    SourceNotFoundError,
    SourceNotRetryableError,
)
from mobeats_kb.application.use_cases.retry_failed_source import (
    build_ingest_payload as _build_ingest_payload,
)
from mobeats_kb.infrastructure.persistence.postgres.session import get_sessionmaker
from mobeats_kb.infrastructure.persistence.postgres.source_repository import (
    SQLASourceRepository,
)
from mobeats_kb.ports.source_repository_port import RequeuedSource, SourceRepositoryPort

# INGEST_TASK is re-exported: callers and tests name the job through this module.
__all__ = [
    "INGEST_TASK",
    "Selection",
    "SourceRow",
    "build_ingest_payload",
    "build_parser",
    "main",
    "reenqueue",
    "run",
    "select_sources",
    "validate_args",
]


_SET_GUC = text("SELECT set_config('app.current_org_id', :org_id, true)")

_SELECT_BY_IDS = text(
    """
    SELECT id::text AS id, org_id::text AS org_id, collection_id::text AS collection_id,
           name, source_type, status, config, storage_key
    FROM sources
    WHERE org_id = :org_id AND id = ANY(CAST(:source_ids AS uuid[])) AND deleted_at IS NULL
    ORDER BY name, id
    """
)

_SELECT_FAILED_IN_COLLECTION = text(
    """
    SELECT id::text AS id, org_id::text AS org_id, collection_id::text AS collection_id,
           name, source_type, status, config, storage_key
    FROM sources
    WHERE org_id = :org_id AND collection_id = :collection_id
      AND status = 'failed' AND deleted_at IS NULL
    ORDER BY name, id
    """
)


_NO_ORG_MESSAGE = (
    "--org-id is required: orgs are never enumerated from the database (the orgs table has "
    "RLS and this command runs with the app role), so the scope is declared explicitly."
)
_SELECTOR_MESSAGE = "Pass either --source-id (repeatable) or --collection-id, not both."


@dataclass(frozen=True)
class SourceRow:
    id: str
    org_id: str
    collection_id: str
    name: str
    source_type: str
    status: str
    config: dict[str, Any]
    storage_key: str | None

    @property
    def diagnostic(self) -> str | None:
        error = self.config.get("error")
        return str(error) if error is not None else None

    @property
    def failure_code(self) -> str | None:
        return failure_code(self.status, self.diagnostic)


@dataclass
class Selection:
    eligible: list[SourceRow] = field(default_factory=list)
    # (source id, reason) — reported, never enqueued.
    not_eligible: list[tuple[str, str]] = field(default_factory=list)


def build_ingest_payload(source: SourceRow) -> dict[str, Any]:
    """The payload upload and the Drive sync enqueue, rebuilt from the stored row.

    Delegates to the use case's builder, so this listing and the real enqueue can never
    disagree on the payload. The stored diagnostic is left out.
    """
    return _build_ingest_payload(
        RequeuedSource(
            id=source.id,
            org_id=source.org_id,
            collection_id=source.collection_id,
            source_type=source.source_type,
            config=source.config,
            storage_key=source.storage_key,
            previous_diagnostic=source.diagnostic,
        )
    )


def _to_row(raw: Any) -> SourceRow:
    return SourceRow(
        id=raw.id,
        org_id=raw.org_id,
        collection_id=raw.collection_id,
        name=raw.name,
        source_type=raw.source_type,
        status=raw.status,
        config=dict(raw.config or {}),
        storage_key=raw.storage_key,
    )


async def select_sources(
    sessionmaker: async_sessionmaker[AsyncSession],
    *,
    org_id: str,
    source_ids: Sequence[str] = (),
    collection_id: str | None = None,
    failure_code: str | None = None,
) -> Selection:
    """Read the candidates and split them into eligible / not eligible. Writes nothing."""
    async with sessionmaker() as session, session.begin():
        conn = await session.connection()
        await conn.execute(_SET_GUC, {"org_id": org_id})
        if source_ids:
            result = await conn.execute(
                _SELECT_BY_IDS, {"org_id": org_id, "source_ids": list(source_ids)}
            )
        else:
            result = await conn.execute(
                _SELECT_FAILED_IN_COLLECTION, {"org_id": org_id, "collection_id": collection_id}
            )
        rows = [_to_row(r) for r in result.fetchall()]

    selection = Selection()
    found = {row.id for row in rows}
    for missing in source_ids:
        if missing not in found:
            selection.not_eligible.append((missing, "not found in this org (or deleted)"))
    for row in rows:
        if row.status != "failed":
            selection.not_eligible.append((row.id, f"status is {row.status}, not failed"))
        elif failure_code is not None and row.failure_code != failure_code:
            selection.not_eligible.append((row.id, f"failure code is {row.failure_code}"))
        elif not is_retryable(row.failure_code):
            selection.not_eligible.append(
                (row.id, f"failure code {row.failure_code} is not retryable")
            )
        else:
            selection.eligible.append(row)
    return selection


def _repository_scope(
    sessionmaker: async_sessionmaker[AsyncSession], org_id: str
) -> Callable[[], AbstractAsyncContextManager[SourceRepositoryPort]]:
    """One transaction per call, tenant GUC set inside it — the use case's unit of work."""

    @asynccontextmanager
    async def scope() -> AsyncIterator[SourceRepositoryPort]:
        async with sessionmaker() as session, session.begin():
            conn = await session.connection()
            await conn.execute(_SET_GUC, {"org_id": org_id})
            yield SQLASourceRepository(conn)

    return scope


async def reenqueue(
    sessionmaker: async_sessionmaker[AsyncSession],
    queue: IngestJobQueue,
    sources: Sequence[SourceRow],
    out: TextIO,
) -> int:
    """Retry each source through ``RetryFailedSourceUseCase``.

    Returns the exit code: 1 if any enqueue failed, else 0.
    """
    exit_code = 0
    for row in sources:
        use_case = RetryFailedSourceUseCase(
            repository_scope=_repository_scope(sessionmaker, row.org_id), queue=queue
        )
        try:
            accepted = await use_case.execute(collection_id=row.collection_id, source_id=row.id)
        except (SourceNotFoundError, SourceNotRetryableError):
            print(f"SKIPPED       {row.id}  no longer failed at write time", file=out)
            continue
        except RetryEnqueueError as exc:
            cause = exc.__cause__
            print(
                f"ENQUEUE_FAILED {row.id}  restored to failed: {type(cause).__name__}: {cause}",
                file=out,
            )
            exit_code = 1
            continue
        print(f"REQUEUED      {row.id}  job_id={accepted.job_id}  {row.name}", file=out)
    return exit_code


async def run(
    *,
    sessionmaker: async_sessionmaker[AsyncSession],
    queue: IngestJobQueue | None,
    org_id: str,
    source_ids: Sequence[str] = (),
    collection_id: str | None = None,
    failure_code: str | None = None,
    dry_run: bool,
    out: TextIO,
) -> int:
    selection = await select_sources(
        sessionmaker,
        org_id=org_id,
        source_ids=source_ids,
        collection_id=collection_id,
        failure_code=failure_code,
    )
    for source_id, reason in selection.not_eligible:
        print(f"NOT_ELIGIBLE  {source_id}  {reason}", file=out)
    for row in selection.eligible:
        print(f"ELIGIBLE      {row.id}  {row.failure_code}  {row.name}", file=out)
    if dry_run:
        print(f"dry-run: {len(selection.eligible)} source(s) would be re-enqueued", file=out)
        return 0
    if queue is None:
        raise ValueError("a queue is required unless dry_run is set")
    return await reenqueue(sessionmaker, queue, selection.eligible, out)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m mobeats_kb.infrastructure.ops.reenqueue_failed_sources",
        description="Re-enqueue failed sources of one org.",
    )
    parser.add_argument("--org-id", dest="org_id")
    parser.add_argument("--source-id", action="append", default=[], dest="source_ids")
    parser.add_argument("--collection-id", dest="collection_id")
    parser.add_argument("--failure-code", dest="failure_code")
    parser.add_argument("--dry-run", action="store_true")
    return parser


def validate_args(args: argparse.Namespace) -> str | None:
    """The error message for an invalid combination of arguments, or ``None``."""
    if not args.org_id:
        return _NO_ORG_MESSAGE
    if bool(args.source_ids) == bool(args.collection_id):
        return _SELECTOR_MESSAGE
    if args.failure_code and not args.collection_id:
        return "--failure-code narrows --collection-id; it is not used with --source-id."
    return None


async def _main_async(args: argparse.Namespace) -> int:
    sessionmaker = get_sessionmaker()
    if args.dry_run:
        return await run(
            sessionmaker=sessionmaker,
            queue=None,
            org_id=args.org_id,
            source_ids=args.source_ids,
            collection_id=args.collection_id,
            failure_code=args.failure_code,
            dry_run=True,
            out=sys.stdout,
        )

    # Imported here: a dry-run must not need (nor fail on) Redis.
    from mobeats_kb.api.settings import get_settings
    from mobeats_kb.infrastructure.adapters.queue.arq_adapter import (
        ArqQueueAdapter,
        create_arq_pool,
    )

    pool = await create_arq_pool(get_settings().redis_url)
    try:
        return await run(
            sessionmaker=sessionmaker,
            queue=ArqQueueAdapter(pool=pool),
            org_id=args.org_id,
            source_ids=args.source_ids,
            collection_id=args.collection_id,
            failure_code=args.failure_code,
            dry_run=False,
            out=sys.stdout,
        )
    finally:
        await pool.aclose()


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    error = validate_args(args)
    if error is not None:
        print(error, file=sys.stderr)
        return 2
    return asyncio.run(_main_async(args))


if __name__ == "__main__":
    sys.exit(main())
