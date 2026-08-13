"""Source naming — duplicate-conflict resolution helpers (source-duplicate-detection).

design.md D5: the server SUGGESTS a free name, the client RE-SUBMITS a normal
create with that name — there is no server-side "suffix mode". This module
owns the SUGGESTION half of that contract.

PURE with respect to SQL (design.md I-DUP-5): the only place a "duplicate"
comparison is EVALUATED is ``SourceRepositoryPort.find_active_by_name()``
(``lower(btrim(...))`` in SQL). This module calls that port method — it never
re-implements or approximates the comparison in Python. That is what makes it
IMPOSSIBLE for the suggestion loop and the original detection to disagree.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mobeats_kb.ports.source_repository_port import ActiveSourceRef, SourceRepositoryPort

# design.md D5: bounded loop, " (2)".." (100)" — 99 candidates. Unbounded would
# let a pathological project (someone scripting collisions) turn one create
# request into an unbounded number of duplicate-lookup queries.
_FIRST_SUFFIX = 2
_LAST_SUFFIX = 100


class DuplicateSourceNameError(Exception):
    """Raised when a create/upload request's name conflicts with an active source.

    APPLICATION-level exception (source-duplicate-detection design.md D3) — NOT
    a domain error and NOT an ``HTTPException``. It is caught by a DEDICATED
    handler registered in ``api/error_handlers.py``, never by
    ``_http_exception_handler``: that handler REPLACES any ``HTTPException``
    detail with a generic whitelist string and forces ``type="about:blank"``
    (`error_handlers.py`'s ``_GENERIC_HTTP_DETAIL``/``_http_exception_handler``)
    — an ``HTTPException(409, detail={...})`` CANNOT carry this payload to the
    client by construction. The dedicated handler builds a
    ``DuplicateSourceNameProblem`` from the fields below and serializes it
    directly as ``application/problem+json``.

    Attributes:
        existing_source_id: Canonical ``id`` of the conflicting row, read from
            ``ActiveSourceRef`` (never echoed from client input — I-DUP-4-style
            row-derived identity).
        existing_source_type: The conflicting row's ``source_type`` — the
            router/UI uses it to decide whether overwrite is EVER a candidate
            (only ``manual`` vs ``manual`` via multipart, design.md D6; this
            batch hardcodes ``overwrite_available=False`` on both call sites
            regardless — D1b makes it conditional).
        overwrite_available: Whether the resolving client MAY confirm
            overwrite. Hardcoded ``False`` in this batch (Commit B) on BOTH
            call sites — the seam design.md documents becoming real in D1b.
        suggested_name: The first free ``"<name> (N)"`` candidate (design.md
            D5), or ``None`` when all 99 candidates (2..100) are taken.
    """

    def __init__(
        self,
        *,
        existing_source_id: str,
        existing_source_type: str,
        overwrite_available: bool,
        suggested_name: str | None,
    ) -> None:
        self.existing_source_id = existing_source_id
        self.existing_source_type = existing_source_type
        self.overwrite_available = overwrite_available
        self.suggested_name = suggested_name
        super().__init__(
            f"Duplicate source name conflicts with existing source "
            f"{existing_source_id!r} (source_type={existing_source_type!r})"
        )


class StaleOverwriteConflictError(Exception):
    """Raised when a client-supplied ``overwrite_source_id`` fails fail-closed
    validation (source-duplicate-detection design.md D7).

    APPLICATION-level exception, same pattern as ``DuplicateSourceNameError``
    (D3) — caught by a DEDICATED handler in ``api/error_handlers.py``, never
    an ``HTTPException``. Maps to 409
    ``type="https://mobeats.io/problems/duplicate-source-conflict-stale"``,
    ``overwrite_available: false``, no ``suggested_name`` (a stale conflict is
    not a "pick a free name" situation — the client asked to replace a
    SPECIFIC row and that intention can no longer be honored).

    THE CRITICAL THIS PREVENTS (I-DUP-4): the previous change
    (web-source-upload-and-delete) shipped a CRITICAL where a client-supplied
    non-canonical UUID drove a purge against a row the listing hid. This
    exception is the fail-CLOSED response to the analogous situation here — a
    client-supplied id that does not independently verify against the
    authoritative row is REJECTED, never silently accepted, never silently
    downgraded to "proceed as if no overwrite was requested" (that would
    create a brand-new source under a name the client meant to overwrite,
    surprising them with two rows instead of one).

    Raised by ``resolve_overwrite_target()`` for EVERY one of its checks —
    the caller (the router) cannot distinguish which check failed from the
    exception alone, by design: the client-facing contract is uniform ("this
    overwrite can no longer be honored, retry"), never a bespoke error per
    internal reason (that would let a caller probe which specific check
    tripped — a stale conflict is not an oracle).

    SERVER-SIDE DIAGNOSTICS (SEV-OVERWRITE-UNOBSERVABLE): ``stage`` and
    ``storage_key`` are OPTIONAL and exist ONLY so the dedicated handler can
    emit a WARNING an operator can act on. They are NEVER serialized into the
    response body — the uniform, non-oracle client contract above is
    unchanged. ``storage_key`` is not sensitive (it is
    ``{org_id}/{source_id}/{sanitized filename}``, all values the same caller
    already holds), and it is the one datum an operator needs to enumerate a
    key that might have been left behind.

    Attributes:
        stage: Which half of the overwrite validation rejected the request —
            ``"d7-precheck"`` (before any byte was written) or ``"d8-repoint"``
            (the commit-time re-check). Free-form, log-only.
        storage_key: The raw-bucket key this request was going to write, when
            the caller knows it. ``None`` from ``resolve_overwrite_target()``,
            which runs before the key is even derived.
    """

    def __init__(self, *, stage: str = "d7-precheck", storage_key: str | None = None) -> None:
        self.stage = stage
        self.storage_key = storage_key
        super().__init__("Overwrite target is stale, invalid, or no longer eligible for overwrite.")


def resolve_overwrite_target(conflicting: ActiveSourceRef | None, overwrite_source_id: str) -> str:
    """Fail-closed validation of a client-supplied overwrite intention (D7).

    PURE and SYNCHRONOUS — no I/O. ``conflicting`` is the row
    ``find_active_by_name(project_id, name)`` ALREADY returned in the SAME
    transaction the caller (the router) is inside (design.md's flow diagram:
    "find_active_by_name -> hit con overwrite_source_id -> validar D7"). This
    function does NOT re-query — reusing the already-fetched row is what
    makes "coincide con la fila autoritativa" a single row, not two lookups
    that could theoretically race each other within the same transaction.

    Every check below is fail-CLOSED: any failure raises
    ``StaleOverwriteConflictError``, never falls through to "proceed as a
    normal create" (I-DUP-4 — never trust the raw client-supplied id):

      1. ``overwrite_source_id`` MUST parse as a UUID (``uuid.UUID(value)``,
         same defensive pattern as ``api/routers/sources.py``'s
         ``delete_source`` path-parameter canonicalization).
      2. ``conflicting`` MUST NOT be ``None`` — the client says "overwrite
         THIS name's existing source", but no active source in this project
         matches that name (any more) to overwrite.
      3. ``conflicting.source_type`` MUST be ``"manual"`` — overwrite is
         scoped exclusively to manual/manual (design.md D6, decision 4); a
         cross-type "overwrite" would try to reuse a row this pipeline cannot
         safely repoint.
      4. The canonicalized ``overwrite_source_id`` MUST equal
         ``conflicting.id`` — the id the client sent must name the SAME row
         ``find_active_by_name`` (project-scoped, name-scoped) authoritatively
         resolved, never an id merely syntactically valid.

    ``deleted_at IS NULL`` is NOT re-checked here — ``find_active_by_name``'s
    own WHERE clause already guarantees ``conflicting`` (when not ``None``)
    is active. The SECOND, commit-time re-validation of ``deleted_at`` against
    a DELETE that commits AFTER this check happens inside
    ``repoint_manual_payload``'s own ``WHERE ... AND deleted_at IS NULL``
    (design.md D8) — this function only ever runs BEFORE the file is uploaded.

    Args:
        conflicting: The row ``find_active_by_name`` returned for this
            request's ``(project_id, name)``, or ``None`` when no active
            source matches.
        overwrite_source_id: The RAW, UNTRUSTED string the client sent —
            never assumed to be a canonical UUID, never assumed to reference
            ``conflicting`` without this function's checks.

    Returns:
        ``conflicting.id`` — the ROW's own canonical id (I-DUP-4: everything
        downstream, storage key and queue payload alike, anchors on this
        value, never on ``overwrite_source_id`` itself, even when they are
        textually equal).

    Raises:
        StaleOverwriteConflictError: any of the 4 checks above failed.
    """
    try:
        canonical_overwrite_id = str(uuid.UUID(overwrite_source_id))
    except (ValueError, AttributeError, TypeError) as exc:
        raise StaleOverwriteConflictError() from exc

    if (
        conflicting is None
        or conflicting.source_type != "manual"
        or conflicting.id != canonical_overwrite_id
    ):
        raise StaleOverwriteConflictError()

    return conflicting.id


async def suggest_available_name(
    repo: SourceRepositoryPort, project_id: str, base: str
) -> str | None:
    """Return the first free ``"<base> (N)"`` candidate, N in 2..100, else ``None``.

    Reuses the SAME ``find_active_by_name`` the original detection used
    (design.md D5) — each candidate is re-checked against the live table
    inside the SAME transaction the caller opened, so the winning name is
    re-validated by the very next request's INSERT path with zero additional
    algorithm to keep in sync.

    ``base`` is trimmed once, up front — mirrors ``btrim`` on the SQL side
    (design.md D1), so ``" Informe.pdf "`` and ``"Informe.pdf"`` produce the
    same candidate sequence.

    Args:
        repo: The SAME repository the caller's transaction already has open
            (already-set tenant GUC — same contract as every other
            ``SourceRepositoryPort`` method).
        project_id: UUID string of the project to scope candidates to.
        base: The name that conflicted (untrimmed is fine — trimmed here).

    Returns:
        The first available ``"<base> (N)"``, or ``None`` when all 99
        candidates (2..100) are taken — an accepted, documented edge case
        (design.md "Preguntas abiertas"): the caller surfaces
        ``suggested_name: null`` and the UI does not offer that action.
    """
    trimmed_base = base.strip()
    for suffix in range(_FIRST_SUFFIX, _LAST_SUFFIX + 1):
        candidate = f"{trimmed_base} ({suffix})"
        existing = await repo.find_active_by_name(project_id, candidate)
        if existing is None:
            return candidate
    return None
