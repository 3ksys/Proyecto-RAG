"""Unit tests: the Area+Nivel share predicate (``api/routers/conversations.py``).

Spec: conversation-sharing-area-level
  §compartir-exige-coincidencia-exacta-de-area-y-nivel

WHY THIS FILE EXISTS ALONGSIDE THE INTEGRATION SUITE, AND IT IS NOT DUPLICATION
-------------------------------------------------------------------------------
``tests/integration/test_conversation_sharing.py`` proves the OUTCOME — 403 and
zero rows written. It cannot prove the CAUSE, and not because of how it is
written: ``api/error_handlers.py`` replaces the ``detail`` of EVERY 403 with the
generic ``"Forbidden"`` before it reaches the wire, because
``rbac-authorization §forbidden-error-bien-definido`` says a 403 response "MUST
NOT exponer detalles internos del usuario, del Area, del Nivel ni del permiso
denegado". So the response body is, by design, incapable of distinguishing
"other area" from "other level".

That collides head-on with this capability's own scenario, which asks for "un
error explicito que identifica la causa (no coincide el Nivel)". The stricter,
globally-enforced rule wins on the wire; the precise cause survives where it can
be checked — the value ``_share_refusal`` returns, which is also what gets
logged. These tests assert on that value.

THE TWO CONJUNCTS HAVE SEPARATE KILLERS, WHICH IS THE POINT
-------------------------------------------------------------
``_share_refusal`` compares ``area_id`` and ``level_number`` as two statements
rather than one ``level_id`` equality. The two are logically equivalent —
``UNIQUE (org_id, area_id, level_number)`` on ``area_levels`` means a matching
pair IS the same row — but only the two-statement form has a half to remove.
``test_relaxing_the_level_conjunct_would_allow_a_different_level`` and its Area
mirror are what make each removal an observable mutation.

NO DOCKER: the connection is a fake that answers ``_SHARE_SUBJECT_SQL`` from a
dict, same shape as ``tests/unit/test_users_router.py``'s ``_FakeResult``/``_Row``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pytest

from mobeats_kb.api.routers.conversations import (
    _RECIPIENT_NOT_ELIGIBLE,
    _RECIPIENT_OTHER_AREA,
    _RECIPIENT_OTHER_LEVEL,
    _SHARER_HAS_NO_SUBJECT,
    _share_refusal,
    _share_subject,
)

_AREA_TEC = "11111111-1111-4111-8111-111111111111"
_AREA_MKT = "22222222-2222-4222-8222-222222222222"

_SHARER = "sharer-user-id"
_RECIPIENT = "recipient-user-id"


@dataclass(frozen=True)
class _SubjectRow:
    """One row of ``_SHARE_SUBJECT_SQL``, read by NAME exactly as the code does."""

    is_admin: bool
    area_id: str | None
    level_number: int | None


class _FakeResult:
    def __init__(self, row: _SubjectRow | None) -> None:
        self._row = row

    def first(self) -> _SubjectRow | None:
        return self._row


class _FakeConn:
    """Answers ``_SHARE_SUBJECT_SQL`` from ``subjects``; anything else is a failure.

    A missing key returns ``None`` — a user id that resolves to no visible row —
    rather than raising, because that IS one of the four situations the
    predicate has to handle. An unexpected STATEMENT, on the other hand, raises:
    a fake that silently answers a query the test did not anticipate is how a
    unit test ends up green against code that does something else.
    """

    def __init__(self, subjects: dict[str, _SubjectRow]) -> None:
        self._subjects = subjects
        self.calls: list[str] = []

    async def execute(self, statement: Any, params: dict[str, Any]) -> _FakeResult:
        text = str(statement)
        if "FROM users u LEFT JOIN area_levels lv" not in text:
            raise AssertionError(f"unexpected statement in the share predicate: {text!r}")
        user_id = str(params["user_id"])
        self.calls.append(user_id)
        return _FakeResult(self._subjects.get(user_id))


def _member(area_id: str, level_number: int) -> _SubjectRow:
    return _SubjectRow(is_admin=False, area_id=area_id, level_number=level_number)


_ADMIN = _SubjectRow(is_admin=True, area_id=None, level_number=None)
_UNASSIGNED = _SubjectRow(is_admin=False, area_id=None, level_number=None)


async def test_share_is_allowed_when_area_and_level_match_exactly() -> None:
    """spec §Scenario: mismo área y mismo nivel es válido — the positive control.

    Without it every assertion below is satisfied by a predicate that refuses
    unconditionally, which is the single most likely way this function breaks.
    """
    conn = _FakeConn(
        {_SHARER: _member(_AREA_TEC, 1), _RECIPIENT: _member(_AREA_TEC, 1)},
    )

    refusal = await _share_refusal(
        conn,  # type: ignore[arg-type]
        sharer_user_id=_SHARER,
        recipient_user_id=_RECIPIENT,
    )

    assert refusal is None, f"an exact Area+Nivel match MUST be allowed — got {refusal!r}"


async def test_relaxing_the_level_conjunct_would_allow_a_different_level() -> None:
    """spec §Scenario: mismo área y distinto nivel es rechazado (UC-R4).

    NAMED MUTATION: delete ``sharer.level_number != recipient.level_number`` and
    this test goes red while every Area test stays green. That asymmetry is the
    evidence the two conjuncts are really independent rather than two spellings
    of one comparison.

    The returned value is asserted, not just its falsiness: a predicate that
    returned the AREA message here would be refusing for a reason that is not
    true, which is precisely the defect the message this replaces had.
    """
    conn = _FakeConn(
        {_SHARER: _member(_AREA_TEC, 1), _RECIPIENT: _member(_AREA_TEC, 2)},
    )

    refusal = await _share_refusal(
        conn,  # type: ignore[arg-type]
        sharer_user_id=_SHARER,
        recipient_user_id=_RECIPIENT,
    )

    assert refusal == _RECIPIENT_OTHER_LEVEL, (
        "the same Area at a different Nivel MUST be refused, and the refusal MUST name "
        f"the Nivel — got {refusal!r}"
    )


async def test_relaxing_the_area_conjunct_would_allow_a_different_area() -> None:
    """spec §Scenario: mismo nivel y distinta área es rechazado.

    The MIRROR of the test above: both subjects are Nivel 1, so a predicate that
    compared only ``level_number`` would let Marketing read Tecnologia's
    conversation and only THIS test would notice.
    """
    conn = _FakeConn(
        {_SHARER: _member(_AREA_TEC, 1), _RECIPIENT: _member(_AREA_MKT, 1)},
    )

    refusal = await _share_refusal(
        conn,  # type: ignore[arg-type]
        sharer_user_id=_SHARER,
        recipient_user_id=_RECIPIENT,
    )

    assert refusal == _RECIPIENT_OTHER_AREA, (
        f"a different Area MUST be refused, naming the Area — got {refusal!r}"
    )


async def test_the_area_is_checked_before_the_level_when_both_differ() -> None:
    """Both conjuncts fail: the message names ONE cause, and the same one every time.

    Not a preference about which. It is that a refusal whose wording depends on
    evaluation order is a refusal nobody can write a stable assertion against —
    and the first thing that breaks is the mutation evidence above, silently.
    """
    conn = _FakeConn(
        {_SHARER: _member(_AREA_TEC, 1), _RECIPIENT: _member(_AREA_MKT, 3)},
    )

    refusal = await _share_refusal(
        conn,  # type: ignore[arg-type]
        sharer_user_id=_SHARER,
        recipient_user_id=_RECIPIENT,
    )

    assert refusal == _RECIPIENT_OTHER_AREA, (
        f"with both halves wrong the Area is the reported cause — got {refusal!r}"
    )


@pytest.mark.parametrize(
    ("recipient_row", "why"),
    [
        (_ADMIN, "an Admin has neither Area nor Nivel (§3)"),
        (_UNASSIGNED, "a Miembro with no Nivel assigned yet — the PR2a self-service state"),
        (None, "a user id that resolves to no visible row (unknown, or another org under RLS)"),
    ],
)
async def test_a_recipient_without_a_subject_is_refused_generically(
    recipient_row: _SubjectRow | None, why: str
) -> None:
    """spec §Scenario: compartir con un Admin es rechazado — plus its two siblings.

    THE THREE SHARE ONE MESSAGE ON PURPOSE. Distinguishing "this person is an
    Admin" from "this id does not exist here" would turn the endpoint into an
    existence oracle over the org's user table, which is the same reasoning that
    makes an invisible conversation a 404 rather than a 403 two functions away.
    Area-vs-Nivel is different: reaching that branch already required a real,
    visible, subject-carrying user of the caller's own organization.
    """
    subjects = {_SHARER: _member(_AREA_TEC, 1)}
    if recipient_row is not None:
        subjects[_RECIPIENT] = recipient_row
    conn = _FakeConn(subjects)

    refusal = await _share_refusal(
        conn,  # type: ignore[arg-type]
        sharer_user_id=_SHARER,
        recipient_user_id=_RECIPIENT,
    )

    assert refusal == _RECIPIENT_NOT_ELIGIBLE, f"{why} MUST be refused — got {refusal!r}"


async def test_a_sharer_without_a_subject_is_refused_before_the_recipient_is_read() -> None:
    """An Admin, or an unassigned Miembro, cannot SHARE either (§3).

    The ordering assertion is the load-bearing half. Reading the recipient first
    would answer "that recipient is not eligible" to a caller whose own subject
    is the problem — a message that sends somebody to fix the wrong account —
    and it would perform a lookup the decision never needed.
    """
    conn = _FakeConn({_SHARER: _ADMIN, _RECIPIENT: _member(_AREA_TEC, 1)})

    refusal = await _share_refusal(
        conn,  # type: ignore[arg-type]
        sharer_user_id=_SHARER,
        recipient_user_id=_RECIPIENT,
    )

    assert refusal == _SHARER_HAS_NO_SUBJECT, (
        f"a sharer with no Area/Nivel MUST be told so, about themselves — got {refusal!r}"
    )
    assert conn.calls == [_SHARER], (
        "the recipient MUST NOT be looked up once the sharer has already failed — "
        f"statements ran for {conn.calls!r}"
    )


async def test_share_subject_returns_none_rather_than_half_a_subject() -> None:
    """``_ShareSubject`` is both fields or nothing — the shape the comparison relies on.

    A row with an Area and no ``level_number`` (or the reverse) is not a partial
    subject to compare leniently; it is no subject. Returning one would let the
    predicate match a present Area against an absent Nivel and call it a match,
    which is the failure ``ConversationScope`` refuses for the same reason two
    modules away.
    """
    conn = _FakeConn(
        {
            "area-but-no-level": _SubjectRow(is_admin=False, area_id=_AREA_TEC, level_number=None),
            "level-but-no-area": _SubjectRow(is_admin=False, area_id=None, level_number=1),
        }
    )

    assert await _share_subject(conn, user_id="area-but-no-level") is None  # type: ignore[arg-type]
    assert await _share_subject(conn, user_id="level-but-no-area") is None  # type: ignore[arg-type]
