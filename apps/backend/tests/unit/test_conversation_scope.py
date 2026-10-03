"""Unit: ``ConversationScope`` — General, or a selection of per-area entries.

Strict TDD — RED first: ``ScopeEntry``, ``ConversationScope.selection`` and
``MAX_SCOPE_ENTRIES`` do not exist yet (consulta-multi-area-coleccion, unit 1.1).

Spec: query-scope-selection §el-alcance-es-general-o-una-seleccion-de-entradas-por-area
Spec: general-query-scope §el-scope-de-conversacion-es-un-valor-persistido (MODIFIED)
Design: `openspec/changes/archive/2026-10-02-consulta-multi-area-coleccion/design.md` D1, D2

WHAT THIS VALUE EXISTS TO PREVENT
---------------------------------
Two things, and both are illegal SHAPES rather than unauthorized content:

1. General represented as an ABSENCE (an empty selection, a sentinel area). The
   spec says General MUST be a value of its own, never "a selection that names
   nothing" nor "a selection that names every area".
2. An ambiguous selection: the same area twice (``A`` whole plus ``A {C}`` —
   which one wins?), an entry with no folders, a folder outside the enum. Every
   one of those is a ``ValidationError`` that the edge turns into a 403, never a
   silent merge: merging would pick a meaning the caller did not state.

THE LEGAL KINDS ARE THE DATABASE CHECK'S, NOT A SEPARATE CONVENTION
-------------------------------------------------------------------
``test_the_legal_shapes_are_exactly_the_ones_the_database_check_allows`` reads
the CHECK of the migration that introduces ``selection`` and compares it with
``LEGAL_KINDS``. That migration is unit 2.1 (batch B2a): until it exists this
ONE test is RED by design, and the B1 checkpoint declares it instead of faking
it green.
"""

from __future__ import annotations

import pathlib
import re

import pytest

from mobeats_kb.domain.exceptions import ValidationError
from mobeats_kb.domain.value_objects.access import Sensitivity
from mobeats_kb.domain.value_objects.scope import (
    MAX_SCOPE_ENTRIES,
    ConversationScope,
    ScopeEntry,
)

_TEC = "3f1c9a5e-0b2d-4d7e-9a1f-8c6b5d4e3f21"
_MKT = "8a2b7c6d-1e0f-4a3b-9c8d-7e6f5a4b3c21"

P = Sensitivity.PUBLICO_INTERNO
R = Sensitivity.RESTRINGIDO
C = Sensitivity.CONFIDENCIAL


def _whole(area_id: str) -> ScopeEntry:
    return ScopeEntry(area_id=area_id, sensitivities=None)


# --------------------------------------------------------------------------- #
# The two legal forms                                                         #
# --------------------------------------------------------------------------- #


def test_general_is_a_value_not_an_absence() -> None:
    """General is named; it is NOT "the empty selection".

    Spec scenario: "la respuesta lo expone como un valor, no como una ausencia".
    """
    scope = ConversationScope.general()

    assert scope.kind == "general"
    assert scope.entries == ()
    assert scope.is_general is True


def test_a_mixed_selection_keeps_its_entries_and_their_order() -> None:
    """P8: a whole area and an explicit folder subset combine, in the sent order.

    Two orders are asserted: with a single one, "keeps the order" and "sorts by
    area id" are indistinguishable whenever the fixture happens to be sorted.
    """
    tec_whole = _whole(_TEC)
    mkt_c = ScopeEntry(area_id=_MKT, sensitivities=frozenset({C}))

    forward = ConversationScope.selection((tec_whole, mkt_c))
    backward = ConversationScope.selection((mkt_c, tec_whole))

    assert forward.kind == "selection"
    assert forward.is_general is False
    assert forward.entries == (tec_whole, mkt_c)
    assert backward.entries == (mkt_c, tec_whole)
    assert forward.area_ids == (_TEC, _MKT)
    assert backward.area_ids == (_MKT, _TEC)


def test_a_whole_area_entry_is_not_an_explicit_entry() -> None:
    """``None`` (whole area, dynamic — P2) and a folder set (static — P8) differ."""
    whole = _whole(_TEC)
    explicit = ScopeEntry(area_id=_TEC, sensitivities=frozenset({P}))

    assert whole.is_whole_area is True
    assert explicit.is_whole_area is False
    assert whole != explicit


def test_every_folder_marked_by_hand_stays_explicit_not_whole_area() -> None:
    """Same principle as P6 with General: no normalization to "whole area".

    Normalizing would turn a STATIC choice into a DYNAMIC one — the conversation
    would silently start reading a fourth folder if one existed.
    """
    entry = ScopeEntry(area_id=_TEC, sensitivities=frozenset({P, R, C}))

    assert entry.is_whole_area is False
    assert entry.sensitivity_values == ("publico_interno", "restringido", "confidencial")


# --------------------------------------------------------------------------- #
# Illegal shapes — every one a ValidationError (403 at the edge)              #
# --------------------------------------------------------------------------- #


def test_empty_selection_and_empty_folder_entry_are_rejected() -> None:
    """A selection with no entries, and an entry with no folders, are both illegal.

    The empty selection would be General disguised as a selection — or, worse,
    a scope that authorizes nothing and reads as valid. The empty folder set
    is the same absence one level down.
    """
    with pytest.raises(ValidationError):
        ConversationScope.selection(())
    with pytest.raises(ValidationError):
        ScopeEntry(area_id=_TEC, sensitivities=frozenset())


def test_general_carrying_entries_is_rejected() -> None:
    """General combined with entries is illegal, not "General plus a filter"."""
    with pytest.raises(ValidationError):
        ConversationScope(kind="general", entries=(_whole(_TEC),))


def test_the_same_area_in_two_entries_is_rejected() -> None:
    """Rejection, not merge: ``A`` whole plus ``A {C}`` is ambiguous.

    Triangulated with two explicit entries too: a guard that only compared
    whole-vs-explicit would let ``A {P}`` plus ``A {C}`` through.
    """
    with pytest.raises(ValidationError):
        ConversationScope.selection(
            (_whole(_TEC), ScopeEntry(area_id=_TEC, sensitivities=frozenset({C})))
        )
    with pytest.raises(ValidationError):
        ConversationScope.selection(
            (
                ScopeEntry(area_id=_TEC, sensitivities=frozenset({P})),
                ScopeEntry(area_id=_TEC, sensitivities=frozenset({C})),
            )
        )
    # Positive control: two DIFFERENT areas are legal.
    assert len(ConversationScope.selection((_whole(_TEC), _whole(_MKT))).entries) == 2


def test_an_unknown_sensitivity_is_rejected() -> None:
    """Only the three DDL literals are folders; ``"secreto"`` is not one."""
    with pytest.raises(ValidationError):
        ScopeEntry(area_id=_TEC, sensitivities=frozenset({"secreto"}))  # type: ignore[arg-type]


def test_a_mixed_set_with_an_unknown_sensitivity_is_rejected_not_trimmed() -> None:
    """``{publico_interno, secreto}`` is ILLEGAL, never an entry with only ``publico_interno``.

    The all-unknown case above cannot tell "reject" from "drop the unknowns":
    dropping ``secreto`` from ``{secreto}`` leaves an empty set, which the
    empty-entry guard rejects anyway. Only a MIXED set separates them — a
    trimming constructor would silently narrow what the caller declared.
    Checked at the wire too, since ``from_wire`` delegates the conversion.
    """
    with pytest.raises(ValidationError):
        ScopeEntry(
            area_id=_TEC,
            sensitivities=frozenset({"publico_interno", "secreto"}),  # type: ignore[arg-type]
        )
    with pytest.raises(ValidationError):
        ConversationScope.from_wire(
            kind="selection",
            entries=[{"area_id": _TEC, "sensitivities": ["publico_interno", "secreto"]}],
        )
    # Positive control: the known half alone is a legal explicit entry.
    assert ScopeEntry(area_id=_TEC, sensitivities=frozenset({P})).sensitivities == frozenset({P})


@pytest.mark.parametrize("kind", ["area", "galaxy"])
def test_conversation_scope_rejects_an_illegal_kind_when_built_directly(kind: str) -> None:
    """The CONSTRUCTOR guards ``kind`` too, not only ``from_wire``.

    ``from_wire`` checks ``LEGAL_KINDS`` before building, so every wire test
    stays green if ``__post_init__`` stops checking. A direct construction —
    the path any internal caller (the repository rehydrating a row) takes —
    is what that guard exists for. ``"area"`` is the legacy kind (D2).
    """
    with pytest.raises(ValidationError):
        ConversationScope(kind=kind, entries=(_whole(_TEC),))  # type: ignore[arg-type]


def test_an_entry_with_a_blank_area_id_is_rejected() -> None:
    """A falsy identity is INVALID, not "absent" — an entry that names no area."""
    with pytest.raises(ValidationError):
        _whole("")


def test_a_repeated_sensitivity_is_deduplicated_not_rejected() -> None:
    """A folder listed twice is ONE folder: no rejection, no duplicate entry.

    Asserted through the wire parser, which is where a list (the only shape
    that CAN repeat) arrives; the set-typed constructor cannot even express it.
    """
    scope = ConversationScope.from_wire(
        kind="selection",
        entries=[{"area_id": _TEC, "sensitivities": ["confidencial", "confidencial"]}],
    )

    assert scope.entries == (ScopeEntry(area_id=_TEC, sensitivities=frozenset({C})),)
    assert scope.entries[0].sensitivity_values == ("confidencial",)


def test_selection_entry_cap_accepts_100_and_rejects_101() -> None:
    """The cap is verified AT its limit, on both sides (spec: 100 and 101)."""
    assert MAX_SCOPE_ENTRIES == 100

    def _entries(count: int) -> tuple[ScopeEntry, ...]:
        return tuple(_whole(f"area-{index:03d}") for index in range(count))

    assert len(ConversationScope.selection(_entries(100)).entries) == 100
    with pytest.raises(ValidationError):
        ConversationScope.selection(_entries(101))


# --------------------------------------------------------------------------- #
# from_wire — the shape exactly as it arrives in the body of POST /query      #
# --------------------------------------------------------------------------- #


def test_from_wire_parses_a_mixed_selection_in_order() -> None:
    scope = ConversationScope.from_wire(
        kind="selection",
        entries=[
            {"area_id": _TEC, "sensitivities": None},
            {"area_id": _MKT, "sensitivities": ["restringido", "confidencial"]},
        ],
    )

    assert scope == ConversationScope.selection(
        (_whole(_TEC), ScopeEntry(area_id=_MKT, sensitivities=frozenset({R, C})))
    )


def test_from_wire_parses_general_with_no_entries() -> None:
    """General arrives without ``entries``; ``null`` and ``[]`` say the same."""
    assert ConversationScope.from_wire(kind="general", entries=None) == (
        ConversationScope.general()
    )
    assert ConversationScope.from_wire(kind="general", entries=[]) == (ConversationScope.general())


@pytest.mark.parametrize("kind", ["organizacion", "area", None])
def test_from_wire_rejects_an_unknown_kind_including_the_legacy_area(kind: str | None) -> None:
    """``"area"`` STOPS being legal (D2): a stale client fails visibly.

    ``None`` does not degrade to General here either: an absent discriminator
    is handled by the dependency, which knows the body had no scope at all.
    """
    with pytest.raises(ValidationError):
        ConversationScope.from_wire(kind=kind, entries=[{"area_id": _TEC, "sensitivities": None}])


@pytest.mark.parametrize(
    "entries",
    [
        None,
        [],
        "not-a-list",
        ["not-a-dict"],
        [{"sensitivities": None}],
        [{"area_id": 7, "sensitivities": None}],
        [{"area_id": _TEC, "sensitivities": "confidencial"}],
        [{"area_id": _TEC, "sensitivities": []}],
        [{"area_id": _TEC, "sensitivities": ["secreto"]}],
        [{"area_id": _TEC, "sensitivities": [3]}],
    ],
)
def test_from_wire_rejects_a_malformed_selection(entries: object) -> None:
    """Every malformed wire shape is a ValidationError, never a TypeError (500)."""
    with pytest.raises(ValidationError):
        ConversationScope.from_wire(kind="selection", entries=entries)


def test_from_wire_rejects_general_carrying_entries() -> None:
    with pytest.raises(ValidationError):
        ConversationScope.from_wire(
            kind="general", entries=[{"area_id": _TEC, "sensitivities": None}]
        )


def test_the_scope_is_frozen_and_hashable() -> None:
    """Compared by value and used as a key; a mutable scope is a rewritable one."""
    scope = ConversationScope.selection((_whole(_TEC),))

    with pytest.raises(AttributeError):
        scope.entries = ()  # type: ignore[misc]
    assert {ConversationScope.general(), scope} == {
        ConversationScope.general(),
        ConversationScope.selection((_whole(_TEC),)),
    }


def test_the_legal_shapes_are_exactly_the_ones_the_database_check_allows() -> None:
    """TWO GUARDS THAT SAY THE SAME THING CAN DIVERGE, so they are compared.

    Reads the ``scope_kind IN (...)`` CHECK of the migration that introduces
    ``selection`` (design "Migración / rollout", step 3) and confirms it names
    exactly ``LEGAL_KINDS``.

    EXPECTED RED UNTIL UNIT 2.1 (batch B2a) creates that migration — declared at
    the B1 checkpoint, not faked green.
    """
    versions = pathlib.Path("src/mobeats_kb/infrastructure/persistence/postgres/versions")
    candidates = sorted(versions.glob("*_conversation_scope_selection.py"))
    assert len(candidates) == 1, (
        f"expected exactly one *_conversation_scope_selection.py migration under {versions}, "
        f"found {[c.name for c in candidates]} (unit 2.1 creates it)"
    )
    text = candidates[0].read_text(encoding="utf-8")
    # Only the UPGRADE half: the downgrade legitimately recreates the old
    # ('area', 'general') CHECK, and reading it would compare the wrong pair.
    upgrade_text = text.split("def downgrade", 1)[0]

    checks = re.findall(r"scope_kind\s+IN\s*\(([^)]*)\)", upgrade_text)
    # Non-vacuity: an empty findall would compare two empty sets.
    assert checks, f"{candidates[0].name} upgrade declares no `scope_kind IN (...)` CHECK"
    for check in checks:
        assert set(re.findall(r"'(\w+)'", check)) == set(ConversationScope.LEGAL_KINDS)
