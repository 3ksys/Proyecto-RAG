"""Backfill the client catalog for the sources an org already has, by hand, for an operator.

    python -m mobeats_kb.infrastructure.ops.backfill_client_catalog --org-id <uuid> \
        [--collection-id <uuid>] [--limit N] [--max-rpm 20] [--include-failed] [--dry-run]

Spec: client-catalog-extraction §backfill-reanudable-sin-reembedding. Design: D12.

WHY NOT 3000 ARQ JOBS
---------------------
The worker runs ONE job at a time. Enqueuing the whole backlog would leave ingestion about
two hours behind it. This command runs the extraction IN ITS OWN PROCESS, with the SAME use
case the job runs (``ExtractSourceClientsUseCase``): same read, same LLM call, same guard,
same fenced write. It shares ``fast_llm`` quota with ``/query``, hence ``--max-rpm`` and the
backoff on an unavailable LLM.

IDEMPOTENT AND RESUMABLE BY CONSTRUCTION
----------------------------------------
It selects live, completed sources with no ``done`` extraction at their CURRENT version BY
the CURRENT ``EXTRACTOR_VERSION`` (``failed`` ones only with ``--include-failed``). A source
whose extraction wrote ``done`` — even with zero links — is never selected again by the same
extractor, so re-running it after an interruption, or twice, costs nothing and calls the LLM
for nothing. Bumping ``EXTRACTOR_VERSION`` makes every source selectable again.

IT NEVER RE-EMBEDS OR RE-INDEXES
--------------------------------
It has no embedding port and no search port: it only reads ``sources`` / ``chunks`` /
``drive_file_state`` and writes the four catalog tables.

``--dry-run`` lists what would be extracted and calls neither the LLM nor any write. The kill
switch ``CLIENT_EXTRACTION_ENABLED`` governs the job and the ingest hook, not this explicit
operator command.

ISOLATION. App role (``get_engine``: ``mobeats_app``, NOBYPASSRLS); every transaction of the
repository arms ``app.current_org_id`` and every query filters by ``org_id``. The org is
declared with ``--org-id``: ``orgs`` has RLS and is never enumerated.

COST. The tool-call API does not report usage, so the cost is ESTIMATED from the characters
sent (about 4 per token, plus the fixed prompt) and ~150 output tokens per call, priced with
``estimate_generation_cost_usd``. It is an order of magnitude, not a bill.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from mobeats_kb.application.services.pricing import estimate_generation_cost_usd
from mobeats_kb.application.use_cases.extract_source_clients import (
    EXTRACTOR_VERSION,
    OUTCOME_DONE,
    OUTCOME_FAILED,
    OUTCOME_RETRYABLE,
    OUTCOME_SKIPPED,
    ExtractSourceClientsUseCase,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Sequence
    from typing import TextIO

    from mobeats_kb.ports.client_catalog_port import ClientCatalogRepositoryPort

#: Tries per source, the same as the worker's ``max_tries``.
MAX_TRIES = 4

#: Rough sizing for the estimate: chars per token, fixed prompt + tool schema, output per call.
_CHARS_PER_TOKEN = 4
_FIXED_PROMPT_TOKENS = 450
_OUTPUT_TOKENS_PER_CALL = 150


@dataclass
class BackfillReport:
    selected: int = 0
    processed: int = 0
    done: int = 0
    failed: int = 0
    skipped: int = 0
    llm_calls: int = 0
    input_tokens_estimated: int = 0
    estimated_cost_usd: float = 0.0


async def run_backfill(
    *,
    catalog: ClientCatalogRepositoryPort,
    use_case: ExtractSourceClientsUseCase,
    org_id: str,
    collection_id: str | None,
    limit: int | None,
    max_rpm: int,
    include_failed: bool,
    dry_run: bool,
    out: TextIO,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    clock: Callable[[], float] = time.monotonic,
    model: str | None = None,
) -> BackfillReport:
    report = BackfillReport()
    source_ids = await catalog.list_sources_needing_extraction(
        org_id,
        collection_id=collection_id,
        limit=limit,
        include_failed=include_failed,
        extractor_version=EXTRACTOR_VERSION,
    )
    report.selected = len(source_ids)
    if dry_run:
        for source_id in source_ids:
            print(f"WOULD_EXTRACT  {source_id}", file=out)
        print(
            f"dry-run: {len(source_ids)} source(s) would be extracted; nothing was written",
            file=out,
        )
        return report

    interval = 60.0 / max_rpm
    last_call: float | None = None
    output_tokens = 0
    for source_id in source_ids:
        outcome = OUTCOME_SKIPPED
        for job_try in range(1, MAX_TRIES + 1):
            if last_call is not None:
                wait = interval - (clock() - last_call)
                if wait > 0:
                    await sleep(wait)
            last_call = clock()
            result = await use_case.execute(
                org_id=org_id, source_id=source_id, job_try=job_try, max_tries=MAX_TRIES
            )
            if result.input_chars:
                report.llm_calls += 1
                report.input_tokens_estimated += (
                    result.input_chars // _CHARS_PER_TOKEN + _FIXED_PROMPT_TOKENS
                )
                output_tokens += _OUTPUT_TOKENS_PER_CALL
            outcome = result.outcome
            if outcome == OUTCOME_RETRYABLE and result.retry_defer_seconds is not None:
                print(
                    f"BACKOFF       {source_id}  LLM unavailable, "
                    f"waiting {result.retry_defer_seconds}s (try {job_try}/{MAX_TRIES})",
                    file=out,
                )
                await sleep(result.retry_defer_seconds)
                last_call = clock()
                continue
            break
        report.processed += 1
        if outcome == OUTCOME_DONE:
            report.done += 1
        elif outcome == OUTCOME_FAILED:
            report.failed += 1
        else:
            report.skipped += 1
        print(f"{outcome.upper():<13} {source_id}", file=out)

    report.estimated_cost_usd = estimate_generation_cost_usd(
        model, report.input_tokens_estimated, output_tokens
    )
    print(
        f"summary: selected={report.selected} processed={report.processed} done={report.done} "
        f"failed={report.failed} skipped={report.skipped} llm_calls={report.llm_calls}",
        file=out,
    )
    print(
        f"estimated cost: ~US${report.estimated_cost_usd:.2f} "
        f"({report.input_tokens_estimated} in / {output_tokens} out tokens, estimated)",
        file=out,
    )
    return report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m mobeats_kb.infrastructure.ops.backfill_client_catalog",
        description="Extract the clients of an org's existing sources into the catalog.",
    )
    parser.add_argument("--org-id", dest="org_id")
    parser.add_argument("--collection-id", dest="collection_id")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--max-rpm", type=int, default=20, dest="max_rpm")
    parser.add_argument("--include-failed", action="store_true", dest="include_failed")
    parser.add_argument("--dry-run", action="store_true", dest="dry_run")
    return parser


def _is_uuid(value: str) -> bool:
    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True


def validate_args(args: argparse.Namespace) -> str | None:
    """The error message for an invalid combination of arguments, or ``None``."""
    if not args.org_id or not _is_uuid(args.org_id):
        return "--org-id <uuid> is required (the org is declared, never enumerated)."
    if args.collection_id and not _is_uuid(args.collection_id):
        return f"--collection-id is not a UUID: {args.collection_id!r}"
    if args.max_rpm < 1:
        return "--max-rpm must be at least 1."
    if args.limit is not None and args.limit < 1:
        return "--limit must be at least 1."
    return None


async def _main_async(args: argparse.Namespace) -> int:
    from mobeats_kb.infrastructure.persistence.postgres.client_catalog_repository import (
        PostgresClientCatalogRepository,
    )
    from mobeats_kb.infrastructure.persistence.postgres.session import get_engine

    catalog = PostgresClientCatalogRepository(get_engine())
    llm: Any = None
    model: str | None = None
    if not args.dry_run:
        # Imported here: a dry-run must not need (nor fail on) the LLM credentials.
        from mobeats_kb.api.dependencies import get_fast_llm_adapter
        from mobeats_kb.api.settings import get_settings

        llm = get_fast_llm_adapter()
        settings = get_settings()
        model = settings.bedrock_fast_model_id if settings.llm_provider == "bedrock" else None
    use_case = ExtractSourceClientsUseCase(catalog=catalog, llm=llm)
    report = await run_backfill(
        catalog=catalog,
        use_case=use_case,
        org_id=args.org_id,
        collection_id=args.collection_id,
        limit=args.limit,
        max_rpm=args.max_rpm,
        include_failed=args.include_failed,
        dry_run=args.dry_run,
        out=sys.stdout,
        model=model,
    )
    return 1 if report.failed else 0


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    error = validate_args(args)
    if error is not None:
        print(error, file=sys.stderr)
        return 2
    return asyncio.run(_main_async(args))


if __name__ == "__main__":
    sys.exit(main())
