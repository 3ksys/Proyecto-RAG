"""DriveSourceWriterPort — the sync engine's ONLY door into ``sources``.

WHY A SEPARATE PORT INSTEAD OF ``SourceRepositoryPort``
-------------------------------------------------------
``SourceRepositoryPort`` receives an open connection whose transaction and
tenant GUC the CALLER already owns, because its caller is an HTTP request. The
sync engine has no request: its caller is a cron that loops over tenants, so
"did somebody set the GUC for THIS iteration?" must not be a convention to
remember. Same reasoning as ``DriveSyncRepositoryPort`` — the implementation
owns one transaction per org with ``set_config(..., true)``.

WHY IT IS NOT PART OF ``DriveSyncRepositoryPort``
--------------------------------------------------
Because the ROLE differs, and that is the whole point of tasks §0.8.
``mobeats_drive_sync`` — the role that can read cursors cross-tenant — MUST
NEVER write ``sources``. A role with cross-tenant read plus tenant-data write is
the combination this repo avoids everywhere else. Keeping the two contracts
apart makes the boundary visible in the type system instead of in a comment:
the cursor sweep takes ``DriveSyncRepositoryPort`` built on the sweep engine,
every tenant write takes THIS port built on the application engine.

If somebody wires it backwards, Postgres answers ``permission denied`` and the
integration test sees it. There is no silent failure mode here.

WHAT IT DELIBERATELY DOES NOT EXPOSE
------------------------------------
No destructive delete of any kind. ``drive-sync`` §retencion-r2 states that no
automatic route of this cycle may invoke the destructive source delete; a port
that cannot express it cannot be made to do it by a careless caller. The ONE
delete-shaped method here, ``soft_delete_source_chunks``, is the ADR-021
soft-delete of chunks — an ``UPDATE deleted_at = now()`` that never touches the
``sources`` row, the raw object or the ``sources.status`` column.

No ``overwrite``: ``repoint_drive_source`` is guarded by
``source_type = 'google_drive'``, so a name collision with a ``manual`` source
can only ever be resolved by suffix (spec ``source-duplicate-detection``), never
by replacing content a human uploaded.
"""

from __future__ import annotations

import abc
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from mobeats_kb.ports.source_repository_port import ActiveSourceRef


class DriveSourceWriterPort(abc.ABC):
    """Tenant-scoped writes to ``sources`` performed by the Drive sync engine."""

    @abc.abstractmethod
    async def find_active_by_name(self, collection_id: str, name: str) -> ActiveSourceRef | None:
        """Same contract and SAME SQL comparison as ``SourceRepositoryPort``.

        The signature is identical on purpose: ``suggest_available_name`` is
        reused verbatim, so the suffix the sync picks and the suffix the HTTP
        path picks can never disagree about whether two names collide.
        """
        ...

    @abc.abstractmethod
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
        """Insert one ``google_drive`` source row.

        ``status`` is a parameter — unlike ``SourceRepositoryPort.insert``,
        which hardcodes ``'queued'`` — because the engine has one terminal
        outcome that never reaches the queue: an unmapped Google-native MIME
        (D18). That row is created ``failed`` with its reason in ``config``,
        which is what makes it publish ``ingestion_error`` instead of silently
        ingesting an empty document.
        """
        ...

    @abc.abstractmethod
    async def fail_drive_source(self, *, org_id: str, source_id: str, error: str) -> bool:
        """Mark an EXISTING Drive source ``failed`` with its diagnostic.

        The other half of ``create_source(status='failed')``, and the half that
        was missing (review C-5). The engine has two terminal outcomes — a
        refused fetch and an unmapped native MIME — and both only wrote to
        ``sources`` when the row did not exist yet. For a file that HAD already
        been ingested nothing was written at all: ``status`` stayed
        ``completed``, the state row went to ``ingested``, and the projection
        published **``synced``** over a file the engine could not fetch, while
        the log line claimed "la fuente queda failed".

        ``config['error']`` and not a new column: it is the key the sources list
        already renders, and the one every transition away from ``failed``
        already clears (D22), so the diagnostic disappears by itself when the
        source recovers.

        NOT GUARDED BY ``collection_id``, unlike ``repoint``/``rename``, and the
        asymmetry is deliberate: those two write content and must refuse a row
        that drifted, while this one records that something went wrong. A guard
        that can silently skip the write is exactly the defect being fixed.

        Returns:
            ``False`` when no row matched — deleted, or not a Drive source.
        """
        ...

    @abc.abstractmethod
    async def rename_drive_source(
        self, *, org_id: str, source_id: str, collection_id: str, name: str
    ) -> bool:
        """Sync the DISPLAY name of an existing Drive source. Nothing else.

        Renaming a file in Drive MUST update the existing source rather than
        create another (spec ``reingestion``), and the correspondence is by
        ``file_id``, never by name.

        It does NOT touch ``storage_key``, ``config`` or ``status``, and that is
        the decision worth stating: the raw key embeds the filename, so keeping
        it in step would mean re-uploading the object under a new key and
        re-queueing the source — re-embedding a whole document because somebody
        changed a label. That is the same waste D7 refuses to pay for a moved
        ``modifiedTime``. The stored object and the citations keep the name the
        bytes were ingested under; the name the user sees follows Drive.

        Returns:
            ``False`` when no row matched. Guarded by
            ``source_type = 'google_drive'``, so a ``manual`` row can never be
            renamed by the engine.
        """
        ...

    @abc.abstractmethod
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
        """Point an EXISTING Drive source at new bytes, and re-queue it.

        This is the reingestion path (ADR-021 / spec ``reingestion``): the same
        ``source_id`` is reused, ``status`` goes back to ``'queued'`` and the
        ALREADY-TESTED worker branch does the soft-delete-old-chunks plus
        version bump. This port never writes ``chunks`` and never writes
        ``version``.

        Returns:
            ``False`` when no row matched — deleted, or not a Drive source. The
            caller MUST NOT fall back to overwriting: a ``manual`` row is
            exactly what this guard exists to protect.
        """
        ...

    @abc.abstractmethod
    async def is_ingestion_in_flight(self, *, org_id: str, source_id: str) -> bool:
        """Whether an ingest job was handed off for this source and has not landed.

        THE CUT IS NOT SERIALIZED AGAINST THE QUEUE, AND THIS IS WHAT MAKES IT SO
        (review C-6). The state row is marked ``ingested`` when the job is
        ENQUEUED, not when it finishes. A suspension or a 404 arriving in that
        window cuts chunks that do not exist yet; the job then runs, writes them
        and indexes them, and the result is a document the state machine calls
        ``suspended_by_move`` still answering semantic and BM25 queries. Neither
        delete-fence sees it — both read ``sources.deleted_at``, and the cut
        writes nothing to ``sources``.

        The predicate is deliberately narrow: ``status IN ('queued',
        'processing')`` AND no active chunk. That is exactly the window in which
        cutting would archive nothing, so deferring costs nothing either. A
        reingestion whose OLD chunks are still live does NOT match, because
        there the cut has real work to do.

        Returns:
            ``False`` for anything that is not a live Drive source, so an
            unknown row can never defer a cut for ever.
        """
        ...

    @abc.abstractmethod
    async def soft_delete_source_chunks(self, *, org_id: str, source_id: str) -> int:
        """Take a source's chunks out of retrieval. NEVER a physical delete.

        The Postgres half of the cut the state machine performs on a confirmed
        disappearance (404) and on a suspension by move. The OpenSearch half is
        the caller's ``delete_by_term``, and the order is not negotiable: the
        database first, the index second — the same ordering the DELETE endpoint
        uses, so the purge always stays behind RLS.

        WHAT IT MUST NOT TOUCH, AND WHY EACH ONE MATTERS:

        - ``sources.status``: C2. A suspension or a removal is a SYNC fact; the
          ingestion did complete. Writing it into the ingestion column
          reintroduces the "a header that does not name its data" defect the
          Estado/Sincronizacion split exists to close.
        - ``sources.collection_id``: that would be the automatic
          reclassification M2, out of scope.
        - the raw object in S3: R2. Purging it is exclusively a human action
          through the existing DELETE endpoint.

        Guarded by ``source_type = 'google_drive'``, for the same reason every
        other method here is: the engine must not be able to cut the chunks of a
        source a human uploaded by hand.

        Returns:
            How many chunks were archived. 0 is legal and idempotent — a second
            run over an already-cut source archives nothing.
        """
        ...
