"""The identity axis of ``conversations`` is ``id``, and the two delete halves agree on it.

Spec: ``conversation-endpoints``
  §compuerta-de-identidad-con-for-update-antes-de-cualquier-statement-destructivo
  §borrado-duro-de-conversacion-propia-devuelve-204-y-elimina-sus-turnos
Spec: ``conversation-persistence``
  §el-eje-de-coleccion-no-lo-cubre-rls-y-la-tabla-hija-no-lo-tiene

WHY A TEXTUAL GUARD AND NOT ONLY BEHAVIOUR
------------------------------------------
The property the delta makes normative is a property OF THE STATEMENTS, not of
one request: *the two halves of the delete MUST carry exactly the same identity
predicate*. A behavioural test can only observe the halves TOGETHER, so it goes
green for a pair that agrees AND for a pair whose disagreement happens not to be
reachable by the fixture that test chose. The measured history of this repo is
the argument: ``_DELETE_CONVERSATION_SQL`` carried the collection axis with ZERO
coverage of it for the whole life of the statement, and the only reason a mutant
of it died at all was that the GATE above it still carried the axis — one guard
rescuing the other, which is exactly the shape of a mismatch this file exists to
make impossible.

So: this file compares the two predicates AGAINST EACH OTHER, by text. The
behavioural half lives in ``tests/integration/test_conversation_endpoints.py``
(a 204 from another collection's path, and a 204 on a General conversation whose
``collection_id`` is NULL) and neither half replaces the other.

THE POSITIVE CONTROL IS THE POINT OF THE SECOND TEST
----------------------------------------------------
"No statement names ``collection_id``" would also pass if somebody deleted the
column from the module entirely — including from the two INSERTs that populate
it and from the listing filter, which is the whole purpose of the listing query.
So the collection-axis test asserts BOTH directions: absent from the seven
IDENTITY predicates, and still present in the three statements where the column
means membership or filtering.
"""

from __future__ import annotations

import re

from mobeats_kb.infrastructure.persistence.postgres import conversation_repository as repo

#: The seven statements whose WHERE clause identifies ONE conversation row.
#: Measured, not assumed: ``_LIST_TURNS_SQL`` never had a collection axis, and
#: the three statements in ``_MEMBERSHIP_STATEMENTS`` below are not identity.
_IDENTITY_STATEMENTS = (
    "_FIND_OWN_CONVERSATION_SQL",
    "_TOUCH_CONVERSATION_SQL",
    "_GET_CONVERSATION_SQL",
    "_RENAME_CONVERSATION_SQL",
    "_DELETE_GATE_SQL",
    "_DELETE_CONVERSATION_SQL",
    "_FIND_OWN_FOR_SHARE_SQL",
)

#: Where ``collection_id`` legitimately survives. The two INSERTs WRITE the
#: membership column; the listing FILTERS by it, which is what the listing is
#: for. Removing it from any of these would not be "finishing the axis move", it
#: would be a different (and wrong) change.
_MEMBERSHIP_STATEMENTS = (
    "_INSERT_CONVERSATION_SQL",
    "_INSERT_SHARED_CONVERSATION_SQL",
    "_LIST_CONVERSATIONS_SQL",
)

#: Everything that can END a WHERE clause in this module's statements.
_WHERE_TERMINATORS = ("FOR UPDATE", "RETURNING", "ORDER BY", "LIMIT", ")")


def _sql(name: str) -> str:
    """The shipped statement text, whitespace-normalized to one line."""
    return re.sub(r"\s+", " ", str(getattr(repo, name))).strip()


def _first_where_clause(name: str) -> str:
    """The FIRST ``WHERE`` predicate of a statement, without its terminator.

    First, deliberately: in every statement here the first WHERE is the one that
    identifies the row. ``_RENAME_CONVERSATION_SQL`` has a second one inside its
    correlated ``count(*)`` subquery (``m.conversation_id = r.id``), and that one
    is not an identity predicate — reading it as such would make this guard
    assert the wrong clause and pass for the wrong reason.
    """
    statement = _sql(name)
    start = statement.upper().index("WHERE ") + len("WHERE ")
    tail = statement[start:]
    cut = len(tail)
    for terminator in _WHERE_TERMINATORS:
        found = tail.upper().find(terminator)
        if found != -1:
            cut = min(cut, found)
    return tail[:cut].strip()


def test_delete_gate_and_parent_delete_share_the_same_identity_predicate() -> None:
    """spec §Scenario: las dos mitades del borrado llevan el mismo predicado de identidad.

    THE anti-mismatch guard, and the property that REPLACES the retired
    collection axis. The data-loss bug design D2 exists to prevent was never
    "the gate lacks an axis" — it was the ASYMMETRY: a gate carrying
    ``collection_id`` above a child delete that CANNOT carry it (
    ``conversation_messages`` has no such column, and that absence is
    deliberate). With a wrong collection the turns were destroyed, the parent
    matched nothing, the destruction committed, and the caller was told 404.

    So the guard is an EQUALITY between the two predicates, not a description of
    either. A future that returns ``collection_id`` to the gate without
    returning it to the parent delete — impossible in the child — turns this
    test red at the exact moment the asymmetry is written, instead of at the
    moment somebody loses turns.
    """
    gate = _first_where_clause("_DELETE_GATE_SQL")
    parent = _first_where_clause("_DELETE_CONVERSATION_SQL")

    assert gate == parent, (
        "the delete gate and the parent delete MUST carry EXACTLY the same identity "
        f"predicate; gate={gate!r} parent={parent!r}"
    )
    assert gate == "id = :conversation_id", (
        f"both halves MUST identify the row by id alone; got {gate!r}"
    )

    child = _first_where_clause("_DELETE_CONVERSATION_MESSAGES_SQL")
    assert child == "conversation_id = :conversation_id", (
        "the child delete MUST identify its rows by conversation_id alone — it has no "
        f"collection column to filter by, and that is the whole reason; got {child!r}"
    )

    # The gate keeps its lock. `test_delete_blocks_until_inflight_query_turn_commits_
    # then_returns_204` is the behavioural proof; this is the cheap textual one, so a
    # rewrite of the statement cannot drop `FOR UPDATE` while staying green here.
    assert "FOR UPDATE" in _sql("_DELETE_GATE_SQL").upper(), (
        "the gate MUST keep its FOR UPDATE — it is what serializes the delete against "
        "an in-flight /query turn"
    )


def test_no_identity_predicate_names_the_collection_axis() -> None:
    """The seven identity predicates identify by ``id``; the three membership ones keep the column.

    Both directions are asserted on purpose. The first alone would also pass for
    a module that dropped ``collection_id`` everywhere — including from the two
    INSERTs that populate it and from the listing filter — which is a different
    and wrong change, and one no behavioural test in the delete path would see.
    """
    for name in _IDENTITY_STATEMENTS:
        clause = _first_where_clause(name)
        assert "collection_id" not in clause, (
            f"{name}'s identity predicate MUST NOT filter by collection — a General "
            f"conversation has collection_id IS NULL and would be invisible to its own "
            f"owner; got {clause!r}"
        )
        assert "project_id" not in clause, (
            f"{name} MUST NOT name project_id either: since a4b5c6d7e8f9 that name "
            f"designates the PERSONAL grouper, a different axis; got {clause!r}"
        )
        assert "id = :conversation_id" in clause, (
            f"{name} MUST still identify exactly one row by its id; got {clause!r}"
        )

    for name in _MEMBERSHIP_STATEMENTS:
        assert "collection_id" in _sql(name), (
            f"{name} MUST keep collection_id: it WRITES the membership column or FILTERS "
            f"the listing by it. Removing it there is not part of the identity-axis move."
        )


def test_the_share_source_read_projects_the_collection_of_the_row() -> None:
    """spec §compartir…: the collection that governs a share comes from the SOURCE ROW.

    Without the ``(id, collection_id)`` pair, reading the conversation by ``id``
    no longer forces the path to equal the row's collection — so a sharer with
    access to a restricted collection and to a permissive one could
    ``POST /projects/LOW/conversations/{id-in-HIGH}/share`` and land HIGH's
    content in LOW. Projecting ``collection_id`` here is what lets BOTH the
    recipient check and the copy's destination read the same, correct value; the
    behavioural pair lives in ``test_conversation_sharing.py``.
    """
    statement = _sql("_FIND_OWN_FOR_SHARE_SQL")
    assert "collection_id" in statement.split(" FROM ")[0], (
        "the share source read MUST project collection_id alongside id and title; "
        f"got {statement!r}"
    )
