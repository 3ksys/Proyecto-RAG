"""Permission resolution — three scope levels, most-specific-wins (design.md §2).

Pure function, no I/O: the adapter (``identity_adapter.py``) fetches the raw
rows from Postgres and hands them here as plain data. ``RbacService``
(``application/services/rbac.py``) is UNCHANGED by this module — it still
consumes ``claims.project_ids`` / ``claims.roles`` and has no idea where those
two fields came from.

THE RULE, IN ONE SENTENCE
--------------------------
A grant expands to a set of ``(collection_id, role)`` pairs; when two grants
disagree about the same collection, the MORE SPECIFIC scope wins —
``collection > area > org`` — never the more permissive role. Giving someone
``org_admin`` globally and then ``viewer`` on one collection MUST degrade them
on that collection, not silently no-op the narrower grant.

WHY NOT "MOST PERMISSIVE WINS" (the rejected alternative, design §2)
------------------------------------------------------------------------
``max(permissions)`` would make a narrower, MORE RESTRICTIVE grant a silent
no-op whenever a broader, more permissive one already covers the same
collection — exactly the failure class this repo hunts for elsewhere (a
guard that looks like it does something and does nothing). Specificity, not
permissiveness, decides the winner.

AREA SUPPORT IS HERE ALREADY, THE DATA IS NOT (YET)
------------------------------------------------------------------------
This function accepts an ``areas`` mapping and an ``"area"`` scope type even
though S1's ``role_grants`` CHECK only allows ``org``/``collection`` — the
areas table and the ``area_id`` column both land in S4 (design §1.2). Nothing
about the RESOLUTION RULE depends on the schema; it is pure data-shuffling
over whatever grants and area memberships the caller passes in, so writing it
against all three levels now costs nothing and avoids a second rewrite when
S4 lands. Until S4 ships a migration that can populate ``scope_type='area'``,
no caller passes one in — the CHECK constraint prevents it at the source.
"""

from __future__ import annotations

from dataclasses import dataclass

#: Specificity rank — HIGHER wins. Never used to compare permissiveness.
_SCOPE_RANK: dict[str, int] = {"org": 0, "area": 1, "collection": 2}


@dataclass(frozen=True)
class Grant:
    """One row of ``role_grants``, already fetched — no ORM, no session."""

    scope_type: str  # "org" | "area" | "collection"
    scope_id: str | None  # None only for scope_type == "org"
    role: str


def resolve_effective_grants(
    grants: tuple[Grant, ...],
    areas: dict[str, tuple[str, ...]],
    all_collection_ids: tuple[str, ...],
) -> dict[str, str]:
    """Expand ``grants`` to ``{collection_id: role}``, most-specific-wins.

    Args:
        grants: the user's raw ``role_grants`` rows.
        areas: ``area_id -> (collection_id, ...)`` membership, read from
            ``projects.area_id``. An area with no collections assigned to it
            is absent from this mapping rather than present-and-empty, so an
            ``"area"`` grant pointing at it expands to nothing instead of
            raising — an area nobody has filled yet is a real state, not an
            error.
        all_collection_ids: every collection in the org — what an ``"org"``
            grant expands to.

    Returns:
        A dict ready to become ``claims.project_ids`` (its keys) and
        ``claims.roles`` (the dict itself) — see ``design.md`` §2, Paso 3.
    """
    resolved: dict[str, tuple[int, str]] = {}

    for grant in grants:
        rank = _SCOPE_RANK.get(grant.scope_type)
        if rank is None:
            continue  # unknown scope_type — defensively ignored, never trusted

        if grant.scope_type == "org":
            targets: tuple[str, ...] = all_collection_ids
        elif grant.scope_type == "area":
            targets = areas.get(grant.scope_id or "", ())
        else:  # "collection"
            targets = (grant.scope_id,) if grant.scope_id else ()

        for collection_id in targets:
            current = resolved.get(collection_id)
            # STRICTLY more specific replaces; equal-or-less-specific never
            # does. Two grants at the SAME rank for the SAME collection are
            # impossible by construction (design §2 Paso 2 — the partial
            # unique indexes in §1.1 allow at most one grant per (user,
            # scope-level, scope) tuple), so this is not a tie-break rule,
            # it is the specificity rule and nothing else.
            if current is None or rank > current[0]:
                resolved[collection_id] = (rank, grant.role)

    return {collection_id: role for collection_id, (_rank, role) in resolved.items()}
