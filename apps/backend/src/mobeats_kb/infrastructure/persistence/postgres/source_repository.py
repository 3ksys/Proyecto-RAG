"""SQLAlchemy implementation of SourceRepositoryPort (deuda #1 / B3 refactor).

This module is INFRA-ONLY. It imports sqlalchemy. It MUST NOT be imported from
domain/, application/, or ports/.

Mirrors ``SQLAChunkRepository``: the caller (the POST /sources endpoint) owns
the transaction and sets the tenant GUC; this repo only executes SQL on the
connection it receives. It never commits/rolls back and never sets the GUC.

The raw ``INSERT INTO sources`` previously lived inline in api/routers/sources.py
(B3.11/B3.12); moving it here keeps the HTTP adapter free of SQL and the table
schema, restoring the hexagonal boundary.

THE COLUMN IS ``collection_id``; THE METHOD PARAMETERS NOW SAY SO TOO
----------------------------------------------------------------------
PR3 of ``areas-niveles-proyectos-mvp1`` (decision N1) renamed the content axis
of ``sources`` from ``project_id`` to ``collection_id`` — the FK had pointed at
``collections`` since PR1, so the old name asserted a table that no longer
exists. Every statement below names ``collection_id``, because that is what the
database now calls it.

ADR-040 (rename restante, PR1) renamed this module's own ``project_id``
parameters to ``collection_id`` — every caller in ``api/routers/sources.py``
passes them POSITIONALLY, so this is a pure internal rename with zero wire
change. **UPDATE (PR3a): the two things PR1 deferred are now BOTH resolved**
— task 3.9 renamed the ``ProjectId`` value object to ``CollectionId`` (its
TYPE, not the field name it types), and task 3.3 renamed the ROUTE path
segment from ``/projects/{project_id}`` to ``/collections/{collection_id}``.
What remains STILL ``project_id``, deliberately, and out of PR3a's enumerated
scope: the ``Source``/``Chunk`` domain entities' ``project_id`` FIELD NAME
itself — only its value-object TYPE changed. The translation between the two
now happens at the call boundary: ``{"collection_id": str(source.project_id.value)}``.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy import exc as sa_exc

from mobeats_kb.api.settings import get_settings
from mobeats_kb.ports.source_repository_port import (
    ActiveSourceRef,
    DeletedSourceRef,
    RequeuedSource,
    RetryCandidate,
    SourceLockTimeoutError,
    SourceRepositoryPort,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncConnection

    from mobeats_kb.domain.entities.source import Source

# web-source-upload-and-delete (D6/MF-01): the RETURNING clause reads
# config->>'filename' as `legacy_filename` — there is NO `sources.filename`
# column (verified against the CREATE TABLE in
# versions/20260605_0001_b3c4d5e6f7a8_create_sources_chunks.py).
# RISK-001 correction: `id::text AS id` is RETURNING's first column — the
# canonical row id, read back from the row this statement ITSELF matched
# (never the raw, possibly non-canonical caller-supplied path string). The
# router uses `DeletedSourceRef.id` (not the path parameter) for both the
# OpenSearch purge term and the legacy S3 key derivation.
_SOFT_DELETE_SQL = sa.text(
    "UPDATE sources SET deleted_at = COALESCE(deleted_at, now()) "
    "WHERE id = :source_id AND collection_id = :collection_id "
    "RETURNING id::text AS id, storage_key, source_type, "
    "config->>'filename' AS legacy_filename"
)

# 55P03 = lock_not_available — the SQLSTATE Postgres raises when a statement's
# `lock_timeout` elapses while it waits for a row lock (CF-2).
_LOCK_NOT_AVAILABLE_SQLSTATE = "55P03"

# source-duplicate-detection (design.md D1/D2, I-DUP-3/I-DUP-5): the ONLY
# normalization in the whole backend — `lower(btrim(..., _TRIM_CHARS))` on BOTH
# sides of the comparison, applied identically to the needle and the stored
# name. Selects ONLY non-sensitive columns; NEVER `config` (can hold `api_key`
# for an `openproject` source). Deterministic under multiple matches (no unique
# constraint on (collection_id, name) — accepted limitation, rule 7):
# ORDER BY created_at ASC, id ASC LIMIT 1.
#
# THE EXPLICIT CHARACTER SET IS LOAD-BEARING (SEV-NORMALIZATION-DIVERGENCE).
# `btrim(x)` with NO second argument strips ASCII SPACES ONLY. The client
# pre-check uses `String.prototype.trim()`, which strips tab/CR/LF too, so the
# bare form made `"Informe\t"` collide in the browser and NOT collide here —
# and the client pre-check returns before either mutation fires, so no server
# round trip ever corrected it: the user was blocked from creating a name the
# server would have accepted. Passing the set explicitly is what makes D1's
# "one comparison" claim true instead of aspirational. Do NOT drop the second
# argument.
#
# THE SET COVERS UNICODE SPACES, NOT JUST ASCII (FIXD-2). An earlier version
# of this set was `" \t\r\n\v\f"` and this comment claimed it "aligns
# WHITESPACE TRIMMING exactly with the client". That was FALSE: both
# `String.prototype.trim()` and Python's `str.strip()` also remove U+00A0 and
# the other Unicode space separators, so `"Informe\u00a0"` matched in the
# browser and NOT here — the same user-facing block as the ASCII case, on a
# ROUTINE Word/Excel/web paste artifact rather than an exotic code point.
# Verified by execution: `'Informe\u00a0'.trim()` -> `"Informe"` in Node,
# `'Informe\u00a0'.strip()` -> `'Informe'` in Python. Postgres accepts the full
# set as a bound parameter under UTF8 and keeps trimming an EDGE operation
# (an interior U+00A0 still distinguishes two names).
#
# SCOPE, STATED HONESTLY: whitespace trimming now agrees with the client for
# every separator above. Two bounded residuals remain, deliberately:
#   1. U+FEFF (BOM/zero-width no-break space) is stripped by JS `trim()` but
#      NOT by Python's `str.strip()` (verified: `'X\ufeff'.strip()` ->
#      `'X\ufeff'`). It is therefore NOT in this set: adding it would align the
#      SQL with the browser while DIVERGING from `suggest_available_name`'s
#      `base.strip()`, trading one asymmetry for another. It is also not a
#      space separator (category Cf, not Zs).
#   2. SQL `lower()` and JavaScript `toLowerCase()` are not byte-identical for
#      every code point — `lower()` is collation/ICU-dependent, `toLowerCase()`
#      is Unicode full case mapping, and they can still differ on exotic input
#      (e.g. Turkish dotted/dotless I under some collations). For ASCII and
#      ordinary accented Latin text — every name this product realistically
#      sees — they agree.
# Both are KNOWN, BOUNDED gaps, not claims of perfect equivalence; see
# `ports/source_repository_port.py`'s `find_active_by_name` docstring.
#
# KEEP IN SYNC: `application/services/source_naming.py`'s `base.strip()` and
# `tests/unit/test_source_naming.py`'s `_FakeSourceRepository` both assume this
# set matches Python's `str.strip()`. Changing it means changing them too.
_TRIM_CHARS = (
    " \t\r\n\v\f"  # ASCII: space, tab, CR, LF, VT, FF
    "\u00a0"  # NO-BREAK SPACE (the routine Word/Excel/web paste artifact)
    "\u1680"  # OGHAM SPACE MARK
    "\u2000\u2001\u2002\u2003\u2004\u2005"  # EN QUAD .. FOUR-PER-EM SPACE
    "\u2006\u2007\u2008\u2009\u200a"  # SIX-PER-EM .. HAIR SPACE
    "\u2028\u2029"  # LINE / PARAGRAPH SEPARATOR
    "\u202f"  # NARROW NO-BREAK SPACE
    "\u205f"  # MEDIUM MATHEMATICAL SPACE
    "\u3000"  # IDEOGRAPHIC SPACE
)
_FIND_ACTIVE_BY_NAME_SQL = sa.text(
    "SELECT id::text AS id, name, source_type, status "
    "FROM sources "
    "WHERE collection_id = :collection_id AND deleted_at IS NULL "
    "AND lower(btrim(name, :trim_chars)) = lower(btrim(:name, :trim_chars)) "
    "ORDER BY created_at ASC, id ASC "
    "LIMIT 1"
)

# source-duplicate-detection (design.md D7/D8, I-DUP-1): the ONLY router-owned
# write to `sources` on the overwrite path — never `chunks`, never `version`.
# `deleted_at IS NULL` + `source_type = 'manual'` are the SECOND, commit-time
# validation (D7's find_active_by_name check is the first, pre-upload one):
# a concurrent DELETE that soft-deletes the row between the two checks makes
# this UPDATE match zero rows, which the caller MUST map to a 409 stale
# conflict WITHOUT enqueueing `ingest_source`.
_REPOINT_MANUAL_PAYLOAD_SQL = sa.text(
    "UPDATE sources SET storage_key = :storage_key, config = CAST(:config AS jsonb), "
    "status = 'queued' "
    "WHERE id = :id AND collection_id = :collection_id AND deleted_at IS NULL "
    "AND source_type = 'manual' "
    "RETURNING id::text"
)

# reintentar-fuentes-fallidas: the read that lets a retry answer 404 vs 409 WITHOUT a
# write. Selects ONLY `config->>'error'`, never the whole `config` (it can hold
# `api_key` for an `openproject` source) — the diagnostic is read to be classified.
_FIND_RETRY_CANDIDATE_SQL = sa.text(
    "SELECT id::text AS id, status, config->>'error' AS diagnostic "
    "FROM sources "
    "WHERE id = :source_id AND collection_id = :collection_id AND deleted_at IS NULL"
)

# reintentar-fuentes-fallidas: the conditional flip. Every predicate is a guard and is
# repeated in the UPDATE itself: `status = 'failed'` (a row another actor moved since
# the read is never re-enqueued), `deleted_at IS NULL` (a deleted source never comes
# back to the queue) and `collection_id` (a source of another collection is never
# touched through this one's path).
#
# The PREVIOUS diagnostic is read in the CTE, from the row BEFORE the update — the
# `RETURNING` of an UPDATE sees the NEW row, which no longer has `config.error`.
# `FOR UPDATE` locks the row for the rest of the statement, so the value read and the
# row flipped are the same version.
_REQUEUE_FAILED_SQL = sa.text(
    "WITH prev AS ("
    "  SELECT id, config->>'error' AS previous_diagnostic "
    "  FROM sources "
    "  WHERE id = :source_id AND collection_id = :collection_id "
    "    AND status = 'failed' AND deleted_at IS NULL "
    "  FOR UPDATE"
    ") "
    "UPDATE sources s SET status = 'queued', config = s.config - 'error' "
    "FROM prev "
    "WHERE s.id = prev.id AND s.collection_id = :collection_id "
    "  AND s.status = 'failed' AND s.deleted_at IS NULL "
    "RETURNING s.id::text AS id, s.org_id::text AS org_id, "
    "  s.collection_id::text AS collection_id, s.source_type, s.config, s.storage_key, "
    "  prev.previous_diagnostic"
)

# reintentar-fuentes-fallidas: undo of `_REQUEUE_FAILED_SQL` after a failed enqueue.
# Conditional on `queued` + live: a source a worker already picked up, or one deleted
# meanwhile, is left alone. A NULL previous diagnostic keeps `config` without `error`.
_RESTORE_FAILED_SQL = sa.text(
    "UPDATE sources SET status = 'failed', "
    "  config = CASE WHEN CAST(:error AS text) IS NULL THEN config "
    "                ELSE config || jsonb_build_object('error', CAST(:error AS text)) END "
    "WHERE id = :source_id AND status = 'queued' AND deleted_at IS NULL "
    "RETURNING id::text"
)


def _is_lock_timeout(exc: sa_exc.DBAPIError) -> bool:
    return getattr(exc.orig, "sqlstate", None) == _LOCK_NOT_AVAILABLE_SQLSTATE


class SQLASourceRepository(SourceRepositoryPort):
    """Persist Source rows using a SQLAlchemy async connection.

    Args:
        conn: An open AsyncConnection (the request transaction). The caller owns
              the transaction lifecycle and has already set the tenant GUC — this
              repo never commits/rolls back and never sets the GUC.
    """

    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def insert(self, source: Source) -> None:
        """INSERT a new source row with status='queued'.

        ``created_at`` is left to the column default (``now()``). The GUC must be
        set by the caller for the same org_id, or RLS WITH CHECK rejects the row.
        ``config`` is the opaque domain dict, serialized to jsonb.
        ``storage_key`` is written as-is (``None`` for the 4 legacy JSON source
        types; the upload endpoint passes the raw bucket key — design.md D1/I-2).
        """
        await self._conn.execute(
            sa.text(
                "INSERT INTO sources "
                "(id, org_id, collection_id, name, source_type, config, status, storage_key) "
                "VALUES (:id, :org_id, :collection_id, :name, :source_type, "
                "CAST(:config AS jsonb), :status, :storage_key)"
            ),
            {
                "id": str(source.id.value),
                "org_id": str(source.org_id.value),
                "collection_id": str(source.project_id.value),
                "name": source.name,
                "source_type": str(source.source_type),
                "config": json.dumps(source.config),
                "status": "queued",
                "storage_key": source.storage_key,
            },
        )

    async def soft_delete(self, source_id: str, collection_id: str) -> DeletedSourceRef | None:
        """UPDATE ... RETURNING (design.md D6) with a bounded row-lock wait (CF-2).

        ``SET LOCAL lock_timeout`` is scoped to the CALLER's transaction only
        (same ``is_local`` pattern as ``set_tenant_guc`` — never a
        session-global ``SET``, which would leak onto a pooled connection's
        NEXT transaction). Bounds how long this UPDATE waits for a row lock
        held by a concurrent ingest job's Fence B before raising
        ``SourceLockTimeoutError`` instead of hanging indefinitely.
        """
        settings = get_settings()
        try:
            await self._conn.execute(
                sa.text("SELECT set_config('lock_timeout', :ms, true)"),
                {"ms": str(settings.delete_lock_timeout_ms)},
            )
            result = await self._conn.execute(
                _SOFT_DELETE_SQL,
                {"source_id": source_id, "collection_id": collection_id},
            )
        except sa_exc.DBAPIError as exc:
            if _is_lock_timeout(exc):
                raise SourceLockTimeoutError(
                    f"Timed out after {settings.delete_lock_timeout_ms}ms waiting for "
                    f"the row lock on source {source_id} (CF-2)."
                ) from exc
            raise

        row = result.fetchone()
        if row is None:
            return None
        return DeletedSourceRef(
            id=row[0], storage_key=row[1], source_type=row[2], legacy_filename=row[3]
        )

    async def find_active_by_name(self, collection_id: str, name: str) -> ActiveSourceRef | None:
        """SELECT the deterministically-chosen active source matching ``name``.

        source-duplicate-detection design.md D1/D2.
        ``lower(btrim(..., _TRIM_CHARS))`` is applied to BOTH the stored
        ``name`` and the caller-supplied needle — the ONLY normalization
        anywhere in the backend (I-DUP-5): there is no Python-side
        ``.strip().lower()`` equivalent, so lookup and re-check can never
        diverge by construction.

        The trim character set is passed EXPLICITLY (SEV-NORMALIZATION-
        DIVERGENCE) so it matches the client pre-check's ``trim()`` on
        whitespace; the bare ``btrim(x)`` this used to call strips ASCII spaces
        only. See ``_FIND_ACTIVE_BY_NAME_SQL``'s comment for the full rationale
        and for the one residual, bounded difference that remains (SQL
        ``lower()`` vs JS ``toLowerCase()`` on exotic code points).

        APPLICATION-LEVEL ONLY (accepted limitation, rule 7): this check is
        NOT backed by a unique constraint or index. No DB migration is added
        in this iteration, and no retroactive dedup runs over existing rows —
        two sources with the same normalized name may already coexist. When
        that happens, ``ORDER BY created_at ASC, id ASC LIMIT 1`` makes the
        match DETERMINISTIC (design.md D2): the same query always returns the
        same row for the same inputs, so a conflict a caller detects and later
        confirms resolving cannot silently target a DIFFERENT row between the
        two requests. Two concurrent creates racing the same name can still
        both pass this lookup and both commit (TOCTOU, documented — see
        ``tests/integration/test_duplicate_name_race.py`` — not a defect this
        change resolves).
        """
        result = await self._conn.execute(
            _FIND_ACTIVE_BY_NAME_SQL,
            {"collection_id": collection_id, "name": name, "trim_chars": _TRIM_CHARS},
        )
        row = result.fetchone()
        if row is None:
            return None
        return ActiveSourceRef(id=row[0], name=row[1], source_type=row[2], status=row[3])

    async def repoint_manual_payload(
        self,
        source_id: str,
        collection_id: str,
        storage_key: str,
        config: dict[str, object],
    ) -> str | None:
        """UPDATE the row's payload in place for an overwrite (design.md D8).

        See ``SourceRepositoryPort.repoint_manual_payload`` for the full
        contract, the I-DUP-1 write-boundary reasoning, and the accepted
        blocking-latency trade-off (no ``lock_timeout`` on this UPDATE,
        unlike ``soft_delete()``).
        """
        result = await self._conn.execute(
            _REPOINT_MANUAL_PAYLOAD_SQL,
            {
                "id": source_id,
                "collection_id": collection_id,
                "storage_key": storage_key,
                "config": json.dumps(config),
            },
        )
        row = result.fetchone()
        return row[0] if row is not None else None

    async def find_retry_candidate(
        self, source_id: str, collection_id: str
    ) -> RetryCandidate | None:
        """Read a live source for a retry, writing nothing (see the port)."""
        result = await self._conn.execute(
            _FIND_RETRY_CANDIDATE_SQL,
            {"source_id": source_id, "collection_id": collection_id},
        )
        row = result.fetchone()
        if row is None:
            return None
        return RetryCandidate(id=row.id, status=row.status, diagnostic=row.diagnostic)

    async def requeue_failed(self, source_id: str, collection_id: str) -> RequeuedSource | None:
        """Conditional ``failed -> queued`` flip returning the previous diagnostic."""
        result = await self._conn.execute(
            _REQUEUE_FAILED_SQL,
            {"source_id": source_id, "collection_id": collection_id},
        )
        row = result.fetchone()
        if row is None:
            return None
        raw_config = row.config
        config = json.loads(raw_config) if isinstance(raw_config, str) else dict(raw_config or {})
        return RequeuedSource(
            id=row.id,
            org_id=row.org_id,
            collection_id=row.collection_id,
            source_type=row.source_type,
            config=config,
            storage_key=row.storage_key,
            previous_diagnostic=row.previous_diagnostic,
        )

    async def restore_failed(self, source_id: str, previous_diagnostic: str | None) -> bool:
        """Put a re-queued source back to ``failed`` with its previous diagnostic."""
        result = await self._conn.execute(
            _RESTORE_FAILED_SQL,
            {"source_id": source_id, "error": previous_diagnostic},
        )
        return result.fetchone() is not None
