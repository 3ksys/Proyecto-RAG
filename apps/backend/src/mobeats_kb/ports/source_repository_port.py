"""SourceRepositoryPort — abstract interface for persisting Source rows.

Port lives in mobeats_kb.ports so the API layer can depend on it WITHOUT
importing infrastructure. The SQLAlchemy implementation lives in
infrastructure/persistence/postgres/ and is injected by the caller (the
POST /sources endpoint), mirroring how the worker injects SQLAChunkRepository.

Deuda #1 / B3 refactor: extracted the raw ``INSERT INTO sources`` out of the
API router (api/routers/sources.py) so the HTTP adapter no longer knows the
sources table schema. This restores the hexagonal boundary: the driving adapter
(HTTP) speaks the domain (Source entity) + a port, never SQL.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mobeats_kb.domain.entities.source import Source


@dataclass(frozen=True)
class DeletedSourceRef:
    """Row data returned by a successful ``soft_delete()`` (web-source-upload-and-delete, D6).

    ``id`` is the CANONICAL row id — ``id::text`` read back from the very row
    ``soft_delete()`` just matched, NEVER the raw, possibly non-canonical
    caller-supplied path string (RISK-001 correction). asyncpg normalizes a
    UUID string CLIENT-SIDE before the ``WHERE id = :source_id`` comparison
    (accepts any of 32-36 chars, skips hyphens, upper/lower-case hex), so a
    non-canonical alias of a real id (upper-case, no hyphens) still matches
    the row while a purge built from that SAME raw string would miss the
    canonical-lower-case OpenSearch ``keyword`` term and derive a legacy S3 key
    that never existed. The router MUST use ``ref.id`` — not the path
    parameter — for both ``search.delete_by_term(...)`` and the legacy key
    derivation below.

    ``storage_key`` is the raw-bucket key the upload endpoint wrote (design.md
    D1/I-2) — ``None`` for the 4 legacy JSON source types. ``legacy_filename``
    is the RAW (never sanitized) ``config->>'filename'`` value, used ONLY to
    derive the fallback key for those legacy rows — byte-identical to
    ``infrastructure/workers/ingest.py``'s derivation (MF-01: there is
    NO ``sources.filename`` column; this comes from the opaque ``config`` jsonb).
    """

    id: str
    storage_key: str | None
    source_type: str
    legacy_filename: str | None


@dataclass(frozen=True)
class ActiveSourceRef:
    """Row data returned by ``find_active_by_name()`` (source-duplicate-detection).

    Represents the FIRST active (``deleted_at IS NULL``) row whose name matches
    the lookup's normalized comparison (design.md D1) within a collection, when at
    least one such row exists. Because there is no unique constraint on
    ``sources.name`` (design.md D2 — no retroactive dedup, no DB migration in
    this iteration), MORE than one row can match; ``id``/``name``/``source_type``/
    ``status`` are always read from the SAME deterministically-chosen row
    (``ORDER BY created_at ASC, id ASC LIMIT 1``), never an arbitrary one, so a
    caller who reads a conflict and later confirms it targets a row that cannot
    have silently swapped between the two requests.

    Fields are DELIBERATELY narrow (I-DUP-3): only non-sensitive columns.
    ``config`` — which can hold ``api_key`` for an ``openproject`` source
    (PRD §11.3; el invariante y su razón viven en el docstring de
    ``_LIST_SOURCES_SQL``, ``api/routers/sources.py``) — MUST NEVER be
    selected by the query that produces this dataclass.

    La cita anterior apuntaba a ``sources.py:219-229``, que es el final del
    ``raise DuplicateSourceNameError`` de ``create_source``: nada que ver con
    ``config``. Se cita el SÍMBOLO (``_LIST_SOURCES_SQL``) y no un rango de
    líneas a propósito — un número se pudre con el primer commit que agregue
    una línea más arriba, y esta cita respalda un invariante de SEGURIDAD, que
    es justo donde un puntero roto cuesta más caro.

    ``id`` is ``id::text``, canonical, read from the row itself (mirrors
    ``DeletedSourceRef.id``'s RISK-001 correction) — never echoed from the
    caller-supplied search term.
    """

    id: str
    name: str
    source_type: str
    status: str


@dataclass(frozen=True)
class RetryCandidate:
    """What ``find_retry_candidate()`` reads before a retry writes anything.

    Enough to tell a 404 (no row: absent, soft-deleted, another collection or — under
    RLS — another org) from a 409 (the row exists but is not ``failed``, or its code is
    not retryable) WITHOUT a write. ``diagnostic`` is the raw ``config->>'error'``,
    read only to be classified; it never reaches a response. ``id`` is the canonical
    ``id::text`` of the row, never the caller-supplied string.
    """

    id: str
    status: str
    diagnostic: str | None


@dataclass(frozen=True)
class RequeuedSource:
    """What a successful ``requeue_failed()`` flip returns.

    ``previous_diagnostic`` is the ``config->>'error'`` the row carried BEFORE the flip
    (the flip removes it), so a failed enqueue can put it back verbatim. The other
    fields are what the ingest job payload is rebuilt from — the same payload upload
    and the Drive sync enqueue. ``config`` is the row's config AFTER the flip, i.e.
    without the diagnostic.
    """

    id: str
    org_id: str
    collection_id: str
    source_type: str
    config: dict[str, object]
    storage_key: str | None
    previous_diagnostic: str | None


class SourceLockTimeoutError(Exception):
    """Raised by ``soft_delete()`` when the row lock is not acquired in time (CF-2).

    Fence B (``ChunkRepositoryPort.is_source_deleted(lock=True)``) holds a
    ``FOR UPDATE`` row lock through the tail of a concurrent ingest
    transaction (embeddings + the OpenSearch index loop) — Postgres row locks
    block INDEFINITELY by default. ``soft_delete()`` bounds the wait via
    ``Settings.delete_lock_timeout_ms``; the router catches this and returns
    409 — distinguishable from D13's 500 (a purge failure after commit) and
    safe to retry (D6's idempotent repeat-DELETE re-runs both purges).
    """

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message

    def __str__(self) -> str:
        return self.message


class SourceRepositoryPort(abc.ABC):
    """Abstract persistence interface for creating Source rows.

    Implementations MUST run inside an already-open transaction with the tenant
    GUC already set (``set_tenant_guc`` called before this method). The caller
    owns the transaction lifecycle and the GUC — the SAME contract as
    ``ChunkRepositoryPort``. The repo never opens its own transaction.
    """

    @abc.abstractmethod
    async def insert(self, source: Source) -> None:
        """Insert a new Source row with status='queued'.

        ``created_at`` is DB-generated (column default ``now()``); the entity's
        ``created_at`` is NOT persisted here. The INSERT is subject to RLS — the
        caller MUST have set the tenant GUC for the same ``org_id`` as the
        source, or the policy WITH CHECK rejects the row.

        ``source.storage_key`` is persisted as-is (``None`` for the 4 legacy
        JSON source types; the upload endpoint passes the raw bucket key —
        design.md D1/I-2).

        Args:
            source: The Source domain entity to persist. ``config`` is opaque
                    (``dict[str, object]``) and stored as ``jsonb``.

        Raises:
            Any database error (FK violation, RLS WITH CHECK) propagates to the
            caller, which owns error handling and the transaction.
        """

    @abc.abstractmethod
    async def soft_delete(self, source_id: str, collection_id: str) -> DeletedSourceRef | None:
        """Soft-delete a source: ``deleted_at = COALESCE(deleted_at, now())``.

        Deliberately NO ``AND deleted_at IS NULL`` guard (design.md D6): a
        repeat call on an already-deleted source RETURNS the same ref (the
        original timestamp is preserved by ``COALESCE``) instead of an empty
        RETURNING — the caller (the router) treats that as the SAME 204 +
        re-run-both-purges idempotent path, not a 404. The rejected
        alternative (``AND deleted_at IS NULL`` → empty RETURNING → 404 on the
        second call) is recorded in design.md and MUST NOT be substituted.

        Implementations MUST run inside an already-open transaction with the
        tenant GUC already set (same contract as ``insert()``) — the caller
        owns the transaction lifecycle. ``collection_id`` is part of the WHERE
        clause (defense in depth alongside RLS) so the RETURNING clause only
        ever exposes a row from the caller's own collection.

        Args:
            source_id: UUID string of the source to soft-delete.
            collection_id: UUID string of the collection the caller is scoped to.

        Returns:
            ``DeletedSourceRef`` if a row matched (id AND collection_id), else
            ``None`` — the caller maps that to 404 (unknown or foreign source).
            ``DeletedSourceRef.id`` is the row's OWN canonical id (``id::text``,
            RETURNING) — RISK-001 correction: the caller MUST use it, not the
            raw path parameter, to derive/pass any purge target downstream.

        Raises:
            SourceLockTimeoutError: the row lock was not acquired within
                ``Settings.delete_lock_timeout_ms`` (CF-2) — a concurrent
                ingest job's Fence B holds it. The caller maps this to 409.
        """

    @abc.abstractmethod
    async def find_active_by_name(self, collection_id: str, name: str) -> ActiveSourceRef | None:
        """Return the deterministically-chosen active source matching ``name``.

        source-duplicate-detection design.md D1/D2. The match is:
          - Scoped to ``collection_id`` (never cross-collection).
          - Case-insensitive and trim-insensitive
            (``lower(btrim(..., <explicit whitespace set>))`` on BOTH sides of
            the comparison — design.md D1: the SAME SQL expression is the ONLY
            normalization in the whole backend, I-DUP-5 — never re-implement
            this comparison in Python).

            THE TRIM CHARACTER SET MUST BE PASSED EXPLICITLY
            (SEV-NORMALIZATION-DIVERGENCE): ``btrim(x)`` with no second
            argument strips ASCII SPACES ONLY, while the frontend pre-check's
            ``String.prototype.trim()`` strips tab/CR/LF as well. With the bare
            form, ``"Informe\\t"`` collided in the browser and not on the
            server, and because the client pre-check returns before either
            mutation fires, no round trip ever corrected it — the user was
            blocked from creating a name the server would have accepted.

            The residual, KNOWN difference: SQL ``lower()`` is
            collation/ICU-dependent and JavaScript ``toLowerCase()`` is Unicode
            full case mapping, so they can still disagree on exotic code
            points. They agree for ASCII and ordinary accented Latin text. This
            is a bounded gap, deliberately not papered over — do not restate it
            as perfect equivalence.
          - Restricted to ``deleted_at IS NULL`` — a soft-deleted source is
            never a duplicate.
          - Deterministic when MORE than one row matches:
            ``ORDER BY created_at ASC, id ASC LIMIT 1``. There is NO unique
            constraint on ``(collection_id, name)`` (accepted limitation, rule
            7 — this iteration does not add a DB migration or a retroactive
            dedup pass), so duplicate rows can already exist; without a
            total order the row returned here could differ between the
            request that DETECTS a conflict and the request that CONFIRMS
            resolving it, silently redirecting the user's decision to a
            different row than the one they saw (design.md D2).

        Implementations MUST run inside an already-open transaction with the
        tenant GUC already set by the caller (same contract as ``insert()``
        and ``soft_delete()``) and MUST select ONLY ``id, name, source_type,
        status`` (I-DUP-3) — NEVER ``config``, which can hold ``api_key`` for
        an ``openproject`` source.

        This check is APPLICATION-level only (rule 7): no unique constraint
        backs it in the database, so two concurrent creates racing the same
        name can both pass this lookup and both commit — an accepted,
        documented limitation (see
        ``tests/integration/test_duplicate_name_race.py``), not a defect this
        change resolves.

        Args:
            collection_id: UUID string of the collection to scope the search to.
            name: The candidate name, as typed by the caller (untrimmed,
                any case) — normalization happens entirely in SQL.

        Returns:
            ``ActiveSourceRef`` for the matched row, or ``None`` when no
            active source in this collection matches.
        """

    @abc.abstractmethod
    async def repoint_manual_payload(
        self,
        source_id: str,
        collection_id: str,
        storage_key: str,
        config: dict[str, object],
    ) -> str | None:
        """Repoint an existing ``manual`` source's payload for an overwrite (design.md D8).

        ``UPDATE sources SET storage_key = ..., config = ..., status = 'queued'
        WHERE id = :id AND collection_id = :collection_id AND deleted_at IS NULL AND
        source_type = 'manual' RETURNING id::text`` — the SECOND, commit-time
        validation of an overwrite (design.md D7's caller-supplied-id check is
        the FIRST, pre-upload one). This is the ONLY router-owned write to
        ``sources`` for the overwrite path (I-DUP-1): it never touches
        ``chunks`` or bumps ``sources.version`` — that stays exclusively the
        worker's job, behind Fence B (``IngestDocumentUseCase.execute()``,
        ``ingest_document.py`` re-ingestion branch).

        WHY the router writes ``sources`` at all here (design.md "Preguntas
        abiertas"): ``DELETE`` purges S3 by ``sources.storage_key``
        (``api/routers/sources.py``'s ``delete_source``). Without this
        repoint, an overwrite that changes the filename would leave
        ``storage_key``/``config`` pointing at the OLD object — a later
        ``get_object`` during re-ingestion would read the wrong bytes, and a
        later DELETE would purge the wrong S3 key while orphaning the new one.

        The ``deleted_at IS NULL`` guard makes this write safe against a
        concurrent DELETE: if the target row was soft-deleted between the
        router's D7 validation and this UPDATE, the WHERE clause excludes it
        and 0 rows are returned — the caller (the router) MUST treat that as
        a 409 stale conflict and MUST NOT enqueue ``ingest_source``.
        ``source_type = 'manual'`` is defense in depth (D7 already checked it
        against the ``find_active_by_name`` row) against a TOCTOU where the
        row's type changed between the two checks — there is no UPDATE path
        that changes ``source_type`` today, so this can only ever be a
        redundant guard, never observed to trip.

        Latency (accepted, NOT a correctness issue): two concurrent overwrites
        of the SAME ``source_id`` both reach this UPDATE, and Postgres row
        locking means the second one BLOCKS until the first commits or rolls
        back — there is no ``lock_timeout`` on this statement (unlike
        ``soft_delete()``'s ``SET LOCAL lock_timeout``, CF-2 — see the
        ``set_config('lock_timeout')`` call in ``source_repository.py``). The
        second overwrite waits, it does not fail; this is a deliberate,
        documented, untouched trade-off for this change
        (design.md "Latencia (aceptado)").

        Args:
            source_id: Canonical id of the row to repoint — ALWAYS the id read
                back from ``ActiveSourceRef``/D7's validated match, NEVER the
                raw client-supplied ``overwrite_source_id`` string (I-DUP-4).
            collection_id: UUID string of the collection to scope the WHERE to
                (defense in depth alongside RLS).
            storage_key: The NEW raw-bucket key the fresh bytes were just
                written to (``put_object`` already succeeded when this runs —
                D4 ordering).
            config: The NEW ``ManualConfig`` dict (opaque, ``jsonb``) —
                REPLACES the old ``config`` wholesale, which also clears any
                stale ``config->>'error'`` from a prior failed attempt.

        Returns:
            The row's own ``id::text`` (always equal to ``source_id`` when a
            row matched — RETURNING, never echoed) if exactly one row was
            repointed, or ``None`` when the WHERE clause matched zero rows
            (the row died in between: soft-deleted, moved collection, or its
            ``source_type`` changed).
        """

    @abc.abstractmethod
    async def find_retry_candidate(
        self, source_id: str, collection_id: str
    ) -> RetryCandidate | None:
        """Read a live source of ``collection_id`` for a retry, writing nothing.

        ``None`` when no live (``deleted_at IS NULL``) row with that id exists in that
        collection — the caller's 404, the same for absent, soft-deleted, another
        collection or another org (RLS), so there is no existence oracle.
        """

    @abc.abstractmethod
    async def requeue_failed(self, source_id: str, collection_id: str) -> RequeuedSource | None:
        """Flip a ``failed`` source to ``queued`` CONDITIONALLY and drop its diagnostic.

        The write happens only if, at write time, the row is still ``failed``, live
        (``deleted_at IS NULL``) and in ``collection_id``; otherwise nothing changes
        and ``None`` is returned. The returned ``previous_diagnostic`` is the one the
        row carried BEFORE this write — read in the same statement, not from the
        post-update row, which no longer has it.

        Spec: ``ingestion-pipeline`` §reintento-de-fuente-fallida-con-lista-cerrada-de-codigos.
        """

    @abc.abstractmethod
    async def restore_failed(self, source_id: str, previous_diagnostic: str | None) -> bool:
        """Put a re-queued source back to ``failed`` with its previous diagnostic.

        Undoes ``requeue_failed()`` when the enqueue that followed it failed (or when
        the re-classification of the previous diagnostic refuses the retry).
        Conditional on the row still being ``queued`` and live: a source a worker
        already picked up, or one deleted in between, is left alone. ``None`` keeps
        the config without an ``error`` key, as it was. Returns whether a row changed.
        """
