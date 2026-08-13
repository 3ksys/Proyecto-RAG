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

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mobeats_kb.ports.source_repository_port import SourceRepositoryPort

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
