"""Rescue sources that no running job will ever finish.

WHY THIS EXISTS
---------------
A source can be left NON-TERMINAL (`queued` / `processing`) forever:

  * OOMKill — SIGKILL runs no handler, so neither the dead-letter nor
    `update_source_status('failed')` gets a chance. Observed in dev 2026-08-16.
  * arq exhausting `max_tries` — the queue drops the job and moves on.

Both leave the UI reporting work in progress with nothing in the system that will
ever revisit the row. A dying process cannot record its own death, so the rescue
has to come from outside the job. That is this.

THE TWO-ROLE DANCE
------------------
This connects as `mobeats_reconciler`, NOT `mobeats_app`. The app role is
NOBYPASSRLS on purpose (guard R7) and every policy filters by the tenant GUC, so
it cannot scan across orgs. The reconciler role has one narrow policy instead:
undeleted, non-terminal, and untouched for longer than a floor baked into the
policy itself (migration e6f7a8b9c0d1).

But the READ is cross-tenant while every WRITE is scoped to a single org:

    SELECT  -> no GUC. The reconciler policy alone decides visibility.
    UPDATE  -> GUC set to that row's own org, one transaction per org.

That is not decoration. `tenant_isolation_sources` participates in the UPDATE's
WITH CHECK, so an unscoped write is refused by Postgres — proven by experiment
when this was built. The upshot is a component whose cross-tenant power is
limited to looking: a bug in the WHERE clause below cannot write outside the org
it has currently named.
"""

from __future__ import annotations

import logging
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import create_async_engine

from mobeats_kb.api.settings import get_settings
from mobeats_kb.application.use_cases.ingest_document import ORPHANED_FAILURE_PREFIX

logger = logging.getLogger("mobeats_kb.worker.reconcile")

# Bounded so one sweep cannot hold a transaction open over an unbounded set after
# an incident that stranded thousands of rows. The remainder is picked up by the
# next run — this is a janitor, not a migration.
_MAX_PER_RUN = 500

_SELECT_ORPHANS = sa.text(
    """
    SELECT id::text AS id, org_id::text AS org_id, status,
           EXTRACT(EPOCH FROM (now() - updated_at))::bigint AS stale_seconds
    FROM sources
    WHERE status IN ('queued', 'processing')
      AND deleted_at IS NULL
      AND updated_at < now() - make_interval(secs => :stale_after)
    ORDER BY updated_at
    LIMIT :limit
    """
)

_MARK_FAILED = sa.text(
    """
    UPDATE sources
       SET status = 'failed',
           config = config || jsonb_build_object('error', CAST(:diagnostic AS text))
     WHERE id = CAST(:source_id AS uuid)
    """
)


async def reconcile_orphaned_sources(ctx: dict[str, Any]) -> dict[str, Any]:
    """Mark `failed` every source whose job can no longer be running.

    Returns a small summary so the arq result is useful in `logs:worker-dev`
    without having to correlate log lines.
    """
    settings = get_settings()
    dsn = settings.reconciler_database_url
    if not dsn:
        # Absent DSN DISABLES the sweep rather than crashing the worker. The role
        # ships NOLOGIN (see the migration), so an environment that has not yet
        # been wired for it is the expected state, not an error.
        logger.info("reconcile: skipped — RECONCILER_DATABASE_URL is not configured")
        return {"status": "disabled", "reconciled": 0}

    stale_after = settings.reconcile_stale_after_seconds
    engine = create_async_engine(dsn, poolclass=sa.pool.NullPool)
    try:
        # PHASE 1 — read, cross-tenant, in its own connection which is then closed.
        # Deliberately NOT the same connection as the writes: SQLAlchemy autobegins
        # a transaction on the first execute(), so reusing it for the per-org
        # `begin()` blocks raises InvalidRequestError. Separate connections also
        # match the design — the scan and the scoped writes are different
        # operations under different tenant contexts.
        async with engine.connect() as read_conn:
            result = await read_conn.execute(
                _SELECT_ORPHANS, {"stale_after": stale_after, "limit": _MAX_PER_RUN}
            )
            orphans = [dict(row) for row in result.mappings()]

        if not orphans:
            logger.debug("reconcile: nothing stale beyond %ss", stale_after)
            return {"status": "ok", "reconciled": 0}

        # Group by org so each UPDATE runs under that org's own tenant GUC.
        by_org: dict[str, list[dict[str, Any]]] = {}
        for row in orphans:
            by_org.setdefault(row["org_id"], []).append(row)

        reconciled = 0
        for org_id, rows in by_org.items():
            # PHASE 2 — one connection AND one transaction per org. The GUC is set
            # with `set_config(..., true)` (LOCAL), so it dies with the transaction
            # and cannot leak into another org's writes.
            async with engine.begin() as write_conn:
                await write_conn.execute(
                    sa.text("SELECT set_config('app.current_org_id', :org, true)"),
                    {"org": org_id},
                )
                for row in rows:
                    diagnostic = (
                        f"{ORPHANED_FAILURE_PREFIX}no job left in the queue; the worker "
                        f"stopped without reporting a result "
                        f"(stuck in '{row['status']}' for {row['stale_seconds']}s)"
                    )
                    await write_conn.execute(
                        _MARK_FAILED,
                        {"source_id": row["id"], "diagnostic": diagnostic},
                    )
                    reconciled += 1

            logger.warning(
                "reconcile: marked %d orphaned source(s) failed for org_id=%s",
                len(rows),
                org_id,
            )

        if len(orphans) == _MAX_PER_RUN:
            # Say it rather than let a truncated sweep read as a complete one.
            logger.warning(
                "reconcile: hit the per-run cap of %d — more may remain, "
                "the next run will continue",
                _MAX_PER_RUN,
            )
        return {"status": "ok", "reconciled": reconciled, "orgs": len(by_org)}
    finally:
        await engine.dispose()
