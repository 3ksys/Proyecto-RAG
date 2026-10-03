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
it and from the share source read that reproduces it into the copy. So the
collection-axis test asserts BOTH directions: absent from the seven IDENTITY
predicates, and still present in the three statements where the column means
membership or fidelity.

A3.4 MOVED ``_LIST_CONVERSATIONS_SQL`` OUT OF THE POSITIVE HALF, AND THAT IS NOT
A WEAKENING
--------------------------------------------------------------------------------
It used to be listed as a statement that legitimately FILTERS by the column.
The requirement retires that filter without replacement — ``/query`` is the only
caller of ``insert_conversation`` and writes no ``collection_id``, so the
predicate could only ever match legacy rows. The statement therefore moves to
the third list below, which asserts the column is ABSENT: it is not enough for
the filter to be defaulted to NULL, because a predicate that is always true is
invisible to every behavioural test and is exactly how the inert axis would come
back.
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

#: The statements that USED to keep ``collection_id`` (they wrote it, or
#: projected it so a shared copy landed where its source lived). The column was
#: DROPPED by ``a6b7c8d9e0f1`` (consulta-multi-area-coleccion, design D7), so the
#: assertion over them flipped from presence to absence: a statement still
#: naming it would fail at runtime, and only against a real database.
_FORMER_MEMBERSHIP_STATEMENTS = (
    "_INSERT_CONVERSATION_SQL",
    "_INSERT_SHARED_CONVERSATION_SQL",
    "_FIND_OWN_FOR_SHARE_SQL",
)

#: ``collection_id`` as a WHOLE identifier: ``source_collection_ids`` (the
#: per-turn provenance, D5) contains the substring and is a different column.
_COLLECTION_ID_COLUMN = re.compile(r"\bcollection_id\b")

#: Statements from which the column is RETIRED, asserted by absence (A3.4).
#: ``_LIST_CONVERSATIONS_SQL`` moved here from ``_MEMBERSHIP_STATEMENTS``: its
#: collection filter is gone and no area filter replaces it, so the honest
#: assertion is that neither name appears at all.
_RETIRED_COLLECTION_STATEMENTS = ("_LIST_CONVERSATIONS_SQL",)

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
    """The seven identity predicates identify by ``id``; no statement names the dropped column.

    The second half used to be the opposite — the three membership statements
    MUST keep ``collection_id`` — and flipped with ``a6b7c8d9e0f1``, which drops
    the column: what was "a different and wrong change" became the migration.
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

    for name in _FORMER_MEMBERSHIP_STATEMENTS:
        assert not _COLLECTION_ID_COLUMN.search(_sql(name)), (
            f"{name} MUST NOT name conversations.collection_id: a6b7c8d9e0f1 dropped it, and a "
            f"statement that still binds it fails only against a real database. Got: "
            f"{_sql(name)!r}"
        )

    for name in _RETIRED_COLLECTION_STATEMENTS:
        statement = _sql(name)
        # Word-bounded since consulta-multi-area-coleccion 2.10: the listing now
        # reads `source_collection_ids` (the per-turn provenance its
        # access_state count needs, D9), which contains the substring and is a
        # different column. `_COLLECTION_ID_COLUMN` exists for exactly this.
        assert not _COLLECTION_ID_COLUMN.search(statement), (
            f"{name} MUST NOT name collection_id at all (A3.4): the filter is RETIRED, not "
            f"defaulted to NULL. A predicate left in place with NULL bound is always true, so "
            f"no behavioural test can see it and the inert axis comes back by copy-paste. "
            f"Got: {statement!r}"
        )
        # ACOTADO al WHERE. Esta asercion buscaba en la sentencia ENTERA, y B2
        # (`48d6edc`) volvio falso ese proxy sin tocar la propiedad que representaba:
        # el listado ahora PROYECTA `scope_kind`/`area_id`/`area_name` para que el
        # sidebar pueda etiquetar cada fila. El propio mensaje lo dice -- prohibe un
        # historial FILTRADO por area, no uno que la NOMBRE.
        #
        # `rindex` y no `index`: `_LIST_CONVERSATIONS_SQL` lleva una subconsulta
        # correlacionada para `message_count` cuyo WHERE viene PRIMERO, y cortar ahi
        # devuelve la proyeccion en vez del filtro. Insensible a mayusculas y
        # tolerante a sentencias sin WHERE, porque este bucle recorre varias.
        upper = statement.upper()
        where_clause = (
            statement[upper.rindex(" WHERE ") + len(" WHERE ") :] if " WHERE " in upper else ""
        )
        assert "area_id" not in where_clause.lower(), (
            f"{name} MUST NOT gain an area filter either (A3.4): no requirement, use case or "
            f"frame asks for a history filtered by area, and adding one would swap an inert "
            f"axis for another with a new name. La proyeccion PUEDE nombrar el eje; el WHERE "
            f"no. Got WHERE: {where_clause!r}"
        )


def test_the_share_source_read_projects_the_whole_declared_scope_of_the_row() -> None:
    """spec §Scenario: la lectura de la fila origen proyecta su scope declarado completo (A4).

    Re-pointed from ``test_the_share_source_read_projects_the_collection_of_the_row``,
    which asserted ``collection_id`` ALONE and whose docstring attributed the
    projection to the RECIPIENT CHECK — a reason PR5 retired. The recipient is
    now decided by exact (Area, Nivel) and no collection participates in that
    decision at all.

    What survives is FIDELITY OF THE COPY'S DESTINATION, and it covers three
    columns rather than one. Without ``scope_kind``/``area_id`` in the
    projection, ``share_as_copy`` cannot name them and every copy is born
    ``('general', NULL)`` — the WIDEST scope, with no symptom until something
    reads it.

    This guard is TEXTUAL because the two behavioural halves
    (``test_shared_copy_preserves_the_source_scope_kind_and_area`` and
    ``test_share_a_general_conversation_succeeds_for_the_same_area_and_level``)
    are integration tests that SELF-SKIP without Docker: without this assertion,
    dropping ``scope_kind`` from the projection leaves the suite green on any
    machine with no daemon.

    Since ``a6b7c8d9e0f1`` the declared scope is ``scope_kind`` on the row plus
    its ``conversation_scope_entries``: the row read projects the kind, and the
    entries come from ``_LIST_SCOPE_ENTRIES_SQL`` — area AND folders, in
    ``position`` order — so the copy reproduces both verbatim.
    """
    projection = _sql("_FIND_OWN_FOR_SHARE_SQL").split(" FROM ")[0]
    for column in ("id", "title", "scope_kind"):
        assert column in projection, (
            f"the share source read MUST project the row's whole declared scope so the copy "
            f"can reproduce it verbatim; {column!r} is missing from {projection!r}"
        )
    entries = _sql("_LIST_SCOPE_ENTRIES_SQL")
    entries_projection = entries.split(" FROM ")[0]
    for column in ("area_id", "sensitivities", "area_name"):
        assert column in entries_projection, (
            f"the entry read MUST project {column!r}; got {entries_projection!r}"
        )
    assert "ORDER BY position" in entries, f"the entries MUST come back in order: {entries!r}"
