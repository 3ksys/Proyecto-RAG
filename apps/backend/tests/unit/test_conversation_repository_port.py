"""Unit tests: ``ConversationRepositoryPort`` — shape, projection narrowness, purity.

Spec: conversation-persistence
  §puerto-de-conversacion-corre-dentro-de-transaccion-ajena
  §proyecciones-frozen-angostas-sin-exponer-identidad-ni-transcripcion
Design: Decision 8 plus `conversation-hard-delete` (eight methods, five projections,
and an explicit list of
what a projection MUST NEVER expose)

Precedent for this file's shape: ``tests/unit/test_retrieval_port.py`` — pure
structural inspection, NO database, NO asyncpg, NO containers.

STRICT TDD: written FIRST (RED), then ``ports/conversation_repository_port.py``
is created (GREEN).

WHY PROJECTION NARROWNESS IS TESTED BY FIELD NAME
-------------------------------------------------
It is a live security precedent, not style. ``ActiveSourceRef`` omits ``config``
because ``config`` can hold an ``api_key`` for an ``openproject`` source. The
conversation analogue is ``owner_user_id``: an IdP subject identifies one real
person across systems, and handing it back to a client both turns a listing into
a directory of internal identifiers and gives anyone who finds ANY write path
the exact literal string needed to satisfy the policy's WITH CHECK. Asserting on
``dataclasses.fields`` — not on a hand-maintained comment — is what makes adding
the field back a test failure.

ONE ``sqlalchemy`` IMPORT, AND IT IS NOT A DATABASE
---------------------------------------------------
``sqlalchemy.exc`` is imported so the Fase 4 section can BUILD a wrapped driver
error (``DBAPIError`` carrying a SQLSTATE) and assert that the adapter translates
23505 and only 23505. Constructing an exception object opens no connection, needs
no driver and starts no container: everything in this file still runs in
milliseconds with nothing installed but the package itself.
"""

from __future__ import annotations

import ast
import dataclasses
import inspect
import pathlib
import re
from datetime import UTC, datetime

import pytest
from sqlalchemy import exc as sa_exc

from mobeats_kb.domain.value_objects.scope import ConversationScope
from mobeats_kb.ports.conversation_repository_port import (
    ConversationDetail,
    ConversationHistoryTurn,
    ConversationRef,
    ConversationRepositoryPort,
    ConversationSummary,
    ConversationTurn,
    ConversationTurnConflictError,
    InsertedMessageRef,
)

_BACKEND_DIR = pathlib.Path(__file__).resolve().parents[2]
_SRC = _BACKEND_DIR / "src" / "mobeats_kb"
_PORT_PATH = _SRC / "ports" / "conversation_repository_port.py"
_DOMAIN_PATHS = (
    _SRC / "domain" / "entities" / "conversation.py",
    _SRC / "domain" / "value_objects" / "ids.py",
)

#: Every projection the port exposes. Enumerated ONCE so a sixth projection
#: added without a test is a visible omission rather than an invisible one.
_ALL_PROJECTIONS = (
    ConversationRef,
    InsertedMessageRef,
    ConversationSummary,
    ConversationTurn,
    ConversationDetail,
    ConversationHistoryTurn,
)

#: The ten methods: Decision 8's seven, plus `delete_own` (conversation-hard-delete),
#: plus `share_as_copy` (identity-authz-and-areas, design §7 S3b / D10), plus
#: `find_own_for_share` (PR3c).
_EXPECTED_METHODS = frozenset(
    {
        "find_own",
        "insert_conversation",
        "insert_message",
        "touch",
        "list_own",
        "get_own_detail",
        "rename",
        # Added by `conversation-hard-delete` U2. The count in this test's NAME is
        # part of its contract: a name asserting "seven" while the body asserts
        # eight is a test that passes for a different reason than it claims.
        "delete_own",
        # Added by `identity-authz-and-areas` S3b (task 5.5-5.8, D10). Same
        # contract-in-the-name discipline: a name asserting "eight" while the
        # body asserts nine is exactly the defect this test exists to prevent.
        "share_as_copy",
        # Added by PR3c. NOT a convenience split of `find_own`: the recipient's
        # authorization decision sits BETWEEN this read and the copy, and it
        # needs this read's `collection_id` — the source row's, never the
        # request path's — to decide. Reading the row once and threading the
        # value through both halves is what makes "checked against X, copied
        # into Y" structurally impossible.
        "find_own_for_share",
        # Added by `streaming-e-hilo-de-conversacion` (design D5): the last N
        # VISIBLE answered turns a follow-up may see, oldest first.
        "list_history",
        # Added by `streaming-e-hilo-de-conversacion` (design D6): the owner's
        # vote, the FIRST runtime UPDATE of `conversation_messages`.
        "set_feedback",
    }
)

#: Modules that must never appear in an import line of the domain modules.
_FORBIDDEN_IN_DOMAIN = ("sqlalchemy", "asyncpg", "mobeats_kb.infrastructure")


def _import_lines(path: pathlib.Path) -> list[str]:
    """Return only the import STATEMENT lines of ``path``.

    Same technique as the precedent
    ``test_lint_imports_retriever_does_not_import_infrastructure``: comments and
    docstrings that mention a forbidden module (this file's own docstrings do)
    must not produce a false positive.
    """
    source = path.read_text(encoding="utf-8")
    return [line for line in source.splitlines() if line.lstrip().startswith(("import ", "from "))]


# ---------------------------------------------------------------------------
# Requirement: puerto-de-conversacion-corre-dentro-de-transaccion-ajena
# ---------------------------------------------------------------------------


def test_conversation_repository_port_is_abstract_with_twelve_methods() -> None:
    """Decision 8, plus `delete_own`, `share_as_copy`, `find_own_for_share`,
    `list_history` and `set_feedback`: exactly twelve abstract async methods,
    no more, no fewer.

    Renamed from ``..._with_ten_methods`` (streaming-e-hilo-de-conversacion),
    itself renamed from ``..._with_nine_methods`` (itself renamed from eight, and
    before that seven): no live requirement pins any older name — the only
    references are ARCHIVED apply-progress records of past runs — and leaving a
    factual count in the name that the body contradicts is the defect this test
    exists to prevent.
    """
    assert inspect.isabstract(ConversationRepositoryPort)
    assert set(ConversationRepositoryPort.__abstractmethods__) == _EXPECTED_METHODS, (
        "the port must declare exactly the seven methods of Decision 8, the "
        "hard-delete addition, S3b's share_as_copy, PR3c's find_own_for_share and the "
        "thread's list_history and set_feedback; got "
        f"{sorted(ConversationRepositoryPort.__abstractmethods__)}"
    )
    for name in sorted(_EXPECTED_METHODS):
        method = getattr(ConversationRepositoryPort, name)
        assert inspect.iscoroutinefunction(method), f"{name} must be async"


def test_conversation_repository_port_cannot_be_instantiated() -> None:
    with pytest.raises(TypeError):
        ConversationRepositoryPort()  # type: ignore[abstract]


def test_every_port_method_repeats_the_transaction_lifecycle_contract() -> None:
    """The lifecycle contract is repeated in EVERY method docstring, on purpose.

    Spec: "El contrato de ciclo de vida MUST repetirse en el docstring de cada
    método". One shared sentence on the class is what lets a reader implement
    method six without ever seeing it — and the failure mode (an adapter that
    commits, or sets the GUC itself) turns tenant isolation from a property of
    the composition root into something every adapter has to remember.
    """
    for name in sorted(_EXPECTED_METHODS):
        doc = inspect.getdoc(getattr(ConversationRepositoryPort, name)) or ""
        lowered = doc.lower()
        assert "already-open transaction" in lowered, (
            f"{name}'s docstring must state it runs inside an already-open transaction"
        )
        assert "owns the transaction lifecycle" in lowered, (
            f"{name}'s docstring must state the caller owns the transaction lifecycle"
        )


def test_conversation_turn_conflict_error_is_an_exception() -> None:
    """The 23505 translation exists in the PORT, so the router can map it to 409.

    Without a port-level exception a double submit on
    ``UNIQUE (conversation_id, turn_index)`` reaches the client as a 500 — a
    double click should not page anyone.
    """
    assert issubclass(ConversationTurnConflictError, Exception)


def test_lint_imports_conversation_domain_stays_pure() -> None:
    """Spec §Scenario: la capa de dominio sigue pura.

    Source-line inspection rather than a subprocess (precedent:
    ``tests/unit/rag/test_retriever_node.py``): this runs in milliseconds inside
    the unit suite, so it fails next to the change that caused it instead of
    later in a CI lint step.
    """
    for path in _DOMAIN_PATHS:
        assert path.exists(), f"{path} not found"
        for line in _import_lines(path):
            for forbidden in _FORBIDDEN_IN_DOMAIN:
                assert forbidden not in line, (
                    f"{path.name} MUST NOT import {forbidden} — domain purity contract "
                    f"(pyproject.toml import-linter). Offending line: {line!r}"
                )


def test_lint_imports_conversation_port_types_connection_under_type_checking() -> None:
    """``sqlalchemy`` MUST NOT appear in the port at all — not even under TYPE_CHECKING.

    Spec §Scenario: el puerto no rompe los contratos de import-linter. The
    scenario's ACCEPTANCE is "``uv run lint-imports`` exit code 0"; the
    mechanism the design proposed for it (guard the import with
    ``TYPE_CHECKING``) does not achieve it, so this test pins the acceptance
    rather than the mechanism.

    MEASURED, not assumed: with ``from sqlalchemy.ext.asyncio import
    AsyncConnection`` inside ``if TYPE_CHECKING:``, ``uv run lint-imports``
    reported

        mobeats_kb.ports is not allowed to import sqlalchemy:
        -   mobeats_kb.ports.conversation_repository_port -> sqlalchemy (l.61)

    import-linter 2.11 / grimp 3.14 collect type-checking-only imports like any
    other, and ``exclude_type_checking_imports`` is one session-wide switch
    (default ``False``) that would relax all three contracts for the whole
    package. So the connection type belongs to the adapter, in the layer that is
    allowed to import the SDK.

    Every import node is checked — module level AND every nested block —
    because the distinction that mattered in the design turns out not to exist
    for the linter. Parsed with ``ast`` so a docstring mentioning
    ``sqlalchemy`` (this file has several) cannot produce a false positive, and
    reported by source line so the failure names the offending statement.
    """
    source = _PORT_PATH.read_text(encoding="utf-8")
    lines = source.splitlines()
    tree = ast.parse(source, filename=str(_PORT_PATH))

    for node in ast.walk(tree):
        if not isinstance(node, ast.Import | ast.ImportFrom):
            continue
        rendered = lines[node.lineno - 1].strip()
        assert "sqlalchemy" not in rendered, (
            f"{_PORT_PATH.name}:{node.lineno} imports sqlalchemy — this breaks "
            f"`uv run lint-imports` (the ports purity contract) whether or not the import "
            f"sits under `if TYPE_CHECKING:`, and with it the hexagonal boundary. The "
            f"connection type belongs to the adapter. Offending line: {rendered!r}"
        )

    assert "TYPE_CHECKING" in source, (
        "the port is still expected to guard its domain-entity imports with TYPE_CHECKING "
        "(the SourceRepositoryPort precedent); if that block disappeared, re-check what "
        "this module now imports at runtime"
    )


# ---------------------------------------------------------------------------
# Requirement: proyecciones-frozen-angostas-sin-exponer-identidad-ni-transcripcion
# ---------------------------------------------------------------------------


def test_conversation_list_item_exposes_exactly_the_projection_fields() -> None:
    """Spec §Scenario: la proyección de listado expone exactamente sus campos.

    Repointed from ``..._exposes_exactly_the_eight_projection_fields``
    (consulta-multi-area-coleccion 2.10). The property is unchanged -- the
    projection is CLOSED, and a field appearing here is a contract decision
    rather than an accident -- but the single-area pair ``area_id``/``area_name``
    gave way to ``scope_entries`` (every entry, resolved, in ``position``
    order) and ``access_state`` joined (design D9).

    ``collection_id``, ``area_id`` and ``area_name`` are asserted ABSENT as
    scalar fields of the row as well: the equality already implies it, and the
    message names the fields a future reader is most likely to bring back.
    """
    from mobeats_kb.ports.conversation_repository_port import ConversationScopeEntryView

    names = {f.name for f in dataclasses.fields(ConversationSummary)}
    assert names == {
        "id",
        "title",
        "updated_at",
        "message_count",
        "project_id",
        "scope_kind",
        "scope_entries",
        "access_state",
    }, f"ConversationSummary must expose exactly those fields, got {sorted(names)}"
    assert not names & {"collection_id", "area_id", "area_name"}, (
        "the listing row MUST NOT carry a collection nor a single-area scalar: the areas travel "
        "as scope_entries (conversation-persistence §proyecciones-frozen-angostas-...)"
    )
    assert {f.name for f in dataclasses.fields(ConversationScopeEntryView)} == {
        "area_id",
        "area_name",
        "sensitivities",
    }


def test_conversation_projections_never_expose_owner_user_id_or_org_id() -> None:
    """Spec §Scenario: ninguna proyección expone owner_user_id ni org_id.

    ``source_collection_ids`` joined the forbidden set with the per-turn
    provenance (consulta-multi-area-coleccion D5): collection ids never travel
    to the client, and a turn's provenance is how the read decides visibility,
    not something it reports.

    ONE declared exception (streaming-e-hilo-de-conversacion, RISK-001):
    ``ConversationHistoryTurn`` carries ``source_collection_ids`` because a
    follow-up's provenance is the union of its citations and the provenance of
    the history in its prompt. It is a SERVER-ONLY read -- it feeds
    ``rag/history.py`` and nothing in ``api/`` may even name it -- so the
    exception is pinned below instead of being a hole in the guard.
    """
    from pathlib import Path

    from mobeats_kb.ports.conversation_repository_port import ConversationScopeEntryView

    for projection in (*_ALL_PROJECTIONS, ConversationScopeEntryView):
        forbidden = {"owner_user_id", "org_id", "source_collection_ids"}
        if projection is ConversationHistoryTurn:
            forbidden -= {"source_collection_ids"}
        names = {f.name for f in dataclasses.fields(projection)}
        leaked = names & forbidden
        assert not leaked, (
            f"{projection.__name__} exposes {sorted(leaked)} — an IdP subject identifies a "
            f"real person across systems, a tenant id is a fact the client must not "
            f"learn or echo back (Decision 8), and collection ids never leave the server (D7)"
        )

    api = Path(__file__).resolve().parents[2] / "src" / "mobeats_kb" / "api"
    naming = sorted(
        str(path.relative_to(api))
        for path in api.rglob("*.py")
        if "ConversationHistoryTurn" in path.read_text(encoding="utf-8")
    )
    assert naming == [], (
        f"ConversationHistoryTurn carries collection ids and MUST stay server-side: {naming}"
    )


def test_conversation_projections_are_frozen() -> None:
    """Spec §Scenario: las proyecciones son inmutables."""
    from mobeats_kb.ports.conversation_repository_port import ConversationScopeEntryView

    entry = ConversationScopeEntryView(area_id="a1", area_name="Tecnología", sensitivities=None)
    instances = (
        ConversationRef(id="c1", scope=ConversationScope.general()),
        InsertedMessageRef(id="m1", turn_index=0),
        ConversationSummary(
            id="c1",
            title="t",
            updated_at=_A_DATETIME,
            message_count=1,
            project_id=None,
            scope_kind="selection",
            scope_entries=(entry,),
            access_state="ok",
        ),
        _a_turn(),
        ConversationDetail(
            id="c1",
            title="t",
            updated_at=_A_DATETIME,
            access_state="ok",
            scope_kind="general",
            scope_entries=(),
            turns=(_a_turn(),),
        ),
    )
    for instance in instances:
        with pytest.raises(dataclasses.FrozenInstanceError):
            instance.id = "mutated"  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        entry.area_name = "mutated"  # type: ignore[misc]


def test_a_hidden_turn_is_a_marker_that_carries_no_content() -> None:
    """D8: the turn projection is discriminated by ``hidden`` and its content is nullable.

    A hidden turn keeps ``id``, ``turn_index`` and ``created_at`` so it holds its
    place in the window, and its six content fields are ``None`` — nulled in
    SQL, so the projection must be able to carry the absence.
    """
    names = {f.name for f in dataclasses.fields(ConversationTurn)}
    assert names == {
        "id",
        "turn_index",
        "hidden",
        "question",
        "answer",
        "confidence",
        "retrieval_agreement",
        "sources",
        "usage",
        "created_at",
        # streaming-e-hilo-de-conversacion D6: the owner's vote, nulled IN SQL on a
        # marker like the other content fields.
        "feedback",
    }, f"unexpected ConversationTurn fields: {sorted(names)!r}"
    marker = ConversationTurn(
        id="m1",
        turn_index=3,
        hidden=True,
        question=None,
        answer=None,
        confidence=None,
        retrieval_agreement=None,
        sources=None,
        usage=None,
        created_at=_A_DATETIME,
        feedback=None,
    )
    assert marker.hidden is True and marker.sources is None and marker.feedback is None


def test_conversation_detail_carries_the_access_state_and_the_scope_entries() -> None:
    """D8/D10: the detail header reports ``access_state`` and the persisted entries.

    The single-area ``area_id`` is gone; ``scope_entries`` is what the
    read-only selector paints (availability is computed by the router).
    """
    names = {f.name for f in dataclasses.fields(ConversationDetail)}
    assert names == {
        "id",
        "title",
        "updated_at",
        "access_state",
        "scope_kind",
        "scope_entries",
        "turns",
    }, f"unexpected ConversationDetail fields: {sorted(names)!r}"


def test_conversation_detail_orders_turns_as_an_immutable_sequence() -> None:
    """``turns`` is a tuple: the ASC ordering contract cannot be re-sorted in place."""
    annotations = {f.name: f.type for f in dataclasses.fields(ConversationDetail)}
    assert "tuple" in str(annotations["turns"]), (
        f"ConversationDetail.turns must be a tuple (ordered, immutable), got "
        f"{annotations['turns']!r}"
    )


def test_inserted_message_ref_carries_the_server_assigned_turn_index() -> None:
    """``turn_index`` is computed by the server, so the caller can only read it back.

    Base 0 for the first turn (``COALESCE(MAX(m.turn_index) + 1, 0)``), which is
    why the projection's type is a plain ``int`` and 0 is a valid value rather
    than a sentinel.
    """
    names = {f.name for f in dataclasses.fields(InsertedMessageRef)}
    assert names == {"id", "turn_index"}
    assert InsertedMessageRef(id="m1", turn_index=0).turn_index == 0


def test_conversation_ref_carries_the_id_and_the_persisted_scope() -> None:
    """Decision 8 narrowed by design D3 (consulta-multi-area-coleccion).

    ``POST /query`` re-authorizes a follow-up against the ROW's persisted scope
    (step 4c), so the existence probe now carries that scope and nothing else:
    still no title, no owner, no tenant.
    """
    assert {f.name for f in dataclasses.fields(ConversationRef)} == {"id", "scope"}


# ---------------------------------------------------------------------------
# Local builders (kept at the bottom: they are scaffolding, not assertions)
# ---------------------------------------------------------------------------

_A_DATETIME = datetime(2026, 8, 20, 12, 0, tzinfo=UTC)

#: An area id usable at IMPORT time (inside ``pytest.mark.parametrize``), before
#: ``_AREA`` further down is bound.
_AREA_LITERAL = "66666666-6666-6666-6666-666666666666"


def _a_turn() -> ConversationTurn:
    return ConversationTurn(
        id="m1",
        turn_index=0,
        hidden=False,
        question="q",
        answer=None,
        confidence=None,
        retrieval_agreement=None,
        sources=[],
        usage=None,
        created_at=_A_DATETIME,
        feedback=None,
    )


# ===========================================================================
# Fase 4 (U4) — the ADAPTER, tested where a container is not required
#
# `test_conversation_persistence_rls.py` is where the adapter's SQL meets real
# Postgres and real policies. Everything below is what can be proven WITHOUT
# one, and each item is here because it would otherwise have no non-skippable
# guard at all:
#
#   4.1  the adapter never commits, never rolls back, never sets a GUC — a
#        statement/lifecycle spy sees this directly, and it is the port's whole
#        lifecycle contract.
#   4.3  `insert_message` RAISES when RETURNING produced no row. This is the
#        detector for the worst failure mode in the change (a silent no-op
#        INSERT answering 200 with an empty message id), and it is pure
#        control flow — no database needed to exercise it.
#   4.9a the `message_count` SHAPE guard. Declared honestly: a correlated
#        scalar subquery and a `LEFT JOIN ... GROUP BY` return IDENTICAL rows,
#        so no assertion over results can tell them apart. This is a guard over
#        the SQL text, not a performance proof.
#   4.8a the turn-window SHAPE guard, same caveat: `DESC` + reverse and plain
#        `ASC` differ only when turns > limit, which needs seeded rows. The
#        behavioural proof is `test_detail_window_is_the_most_recent_turns_not_
#        the_oldest` (integration).
# ===========================================================================


class _FakeResult:
    """The three accessors the adapter uses on a SQLAlchemy result.

    ``rowcount`` exists for ``delete_own``, which reports how many turns the child
    DELETE removed. Without it that method cannot be exercised here at all, which
    is why the newest and most destructive method was missing from the
    adapter-level guarantees below until the verify phase caught it.
    """

    def __init__(self, rows: list[tuple[object, ...]]) -> None:
        self._rows = rows

    def fetchone(self) -> tuple[object, ...] | None:
        return self._rows[0] if self._rows else None

    def fetchall(self) -> list[tuple[object, ...]]:
        return list(self._rows)

    @property
    def rowcount(self) -> int:
        return len(self._rows)


class _RecordingConnection:
    """Duck-typed ``AsyncConnection`` that records statements and lifecycle calls.

    ``commit``/``rollback``/``begin`` are present ON PURPOSE: an adapter that
    called them would fail against a mock that lacked them only with an
    ``AttributeError``, which is a less specific failure than the contract
    violation this is meant to name.
    """

    def __init__(self, results: list[list[tuple[object, ...]]] | None = None) -> None:
        self._results: list[list[tuple[object, ...]]] = list(results or [])
        self.statements: list[str] = []
        self.params: list[object] = []
        self.lifecycle: list[str] = []

    async def execute(self, statement: object, parameters: object = None) -> _FakeResult:
        self.statements.append(str(statement))
        self.params.append(parameters)
        rows = self._results.pop(0) if self._results else []
        return _FakeResult(rows)

    async def commit(self) -> None:
        self.lifecycle.append("commit")

    async def rollback(self) -> None:
        self.lifecycle.append("rollback")

    async def begin(self) -> None:
        self.lifecycle.append("begin")

    async def close(self) -> None:
        self.lifecycle.append("close")


_ORG = "11111111-1111-1111-1111-111111111111"
_PROJECT = "22222222-2222-2222-2222-222222222222"
_CONVERSATION = "33333333-3333-3333-3333-333333333333"
_MESSAGE = "44444444-4444-4444-4444-444444444444"
_OWNER = "auth0|owner-a"
#: The PERSONAL grouper. Deliberately a different literal from _PROJECT,
#: which is the COLLECTION: the two axes share a column name in Python and
#: nothing else, so a test that reused one value could not tell a swapped bind
#: from a correct one.
_PERSONAL_PROJECT = "55555555-5555-5555-5555-555555555555"
_OTHER_CONVERSATION = "77777777-7777-7777-7777-777777777777"


def _a_conversation() -> object:
    from mobeats_kb.domain.entities.conversation import Conversation
    from mobeats_kb.domain.value_objects.ids import ConversationId, OrgId
    from mobeats_kb.domain.value_objects.scope import ConversationScope

    return Conversation(
        id=ConversationId(_CONVERSATION),
        org_id=OrgId(_ORG),
        owner_user_id=_OWNER,
        title="Onboarding",
        created_at=_A_DATETIME,
        updated_at=_A_DATETIME,
        scope=ConversationScope.general(),
    )


def _a_message() -> object:
    from mobeats_kb.domain.entities.conversation import ConversationMessage
    from mobeats_kb.domain.value_objects.ids import (
        ConversationId,
        ConversationMessageId,
        OrgId,
    )

    return ConversationMessage(
        id=ConversationMessageId(_MESSAGE),
        org_id=OrgId(_ORG),
        owner_user_id=_OWNER,
        conversation_id=ConversationId(_CONVERSATION),
        question="what is a chord?",
        created_at=_A_DATETIME,
        answer="a set of notes",
        confidence=0.78,
        retrieval_agreement=0.78,
        sources=({"id": "c1", "text": "..."},),
        usage={"total_tokens": 42},
        # A cited turn MUST carry its provenance (D5); `()` would be refused.
        source_collection_ids=(_PROJECT,),
    )


async def _exercise_every_method(conn: _RecordingConnection) -> None:
    """Call all eight port methods once, with canned rows for each.

    ``delete_own`` was absent until the verify phase found it: the newest and most
    destructive method was the one NOT covered by the never-commits and
    never-arms-the-tenant-GUC guarantees asserted below.
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    repo = PostgresConversationRepository(conn)  # type: ignore[arg-type]
    await repo.find_own(_CONVERSATION)
    await repo.insert_conversation(_a_conversation())  # type: ignore[arg-type]
    await repo.insert_message(_a_message())  # type: ignore[arg-type]
    await repo.touch(_CONVERSATION)
    await repo.list_own(project_id=None, limit=20, readable=())
    await repo.get_own_detail(_CONVERSATION, 50, None, readable=())
    await repo.rename(_CONVERSATION, "New title", readable=())
    await repo.delete_own(_CONVERSATION)
    await repo.list_history(_CONVERSATION, 3, readable=())
    await repo.set_feedback(_CONVERSATION, _MESSAGE, value="down", comment="x", readable=())


def _canned_results() -> list[list[tuple[object, ...]]]:
    """One result set per statement, in the order ``_exercise_every_method`` issues them."""
    return [
        [(_CONVERSATION, "general")],  # find_own: id, scope_kind
        [],  # find_own: the scope entries (none for General)
        [(_CONVERSATION,)],  # insert_conversation RETURNING id::text (General: no entry INSERT)
        [(_MESSAGE, 0)],  # insert_message RETURNING id::text, turn_index
        [(_CONVERSATION,)],  # touch RETURNING id::text
        # list_own — id, title, updated_at, message_count, project_id, scope_kind,
        # scope_entries (jsonb), visible_count (consulta-multi-area-coleccion D9).
        [(_CONVERSATION, "Onboarding", _A_DATETIME, 3, None, "general", [], 3)],
        # get_own_detail header — id, title, updated_at, scope_kind, turn_count,
        # visible_count; then its entries.
        [(_CONVERSATION, "Onboarding", _A_DATETIME, "general", 1, 1)],
        [],
        # get_own_detail page — id, turn_index, hidden, then the six content
        # columns (NULL when hidden) and created_at.
        [(_MESSAGE, 0, False, "q", "a", 0.5, 0.5, [], None, _A_DATETIME, None, None)],
        # rename — same 8-column shape as list_own.
        [(_CONVERSATION, "New title", _A_DATETIME, 3, None, "general", [], 3)],
        [("5000",)],  # delete_own: the lock_timeout bound (RESI-001)
        [(_CONVERSATION,)],  # delete_own: the FOR UPDATE gate matches
        [(1,), (1,), (1,)],  # delete_own: child DELETE, rowcount 3
        [],  # delete_own: the scope-entry DELETE RETURNING area_id (General: none)
        # delete_own: parent DELETE RETURNING id::text, scope_kind.
        [(_CONVERSATION, "general")],
        [(0, "q", "a", [])],  # list_history: turn_index, question, answer, provenance
        [(_MESSAGE, "down", "x")],  # set_feedback RETURNING id::text, value, comment
    ]


async def test_conversation_repository_never_commits_or_rollbacks() -> None:
    """spec §puerto-de-conversacion-corre-dentro-de-transaccion-ajena.

    All eight methods run inside a transaction the CALLER owns. A commit here
    would publish a partially-written turn while the router still believes it can
    fail the request; a rollback here would silently discard the caller's other
    work in the same transaction. Neither may happen — so the spy exposes both
    and asserts nothing touched them.
    """
    conn = _RecordingConnection(_canned_results())
    await _exercise_every_method(conn)
    assert conn.lifecycle == [], (
        f"the adapter MUST NOT drive the transaction lifecycle; it called: {conn.lifecycle!r}"
    )
    assert len(conn.statements) == 17, (
        f"expected 17 statements for the 10 methods (find_own is row + entries, the detail "
        f"read is header + entries + page, delete_own is lock_timeout + gate + turns + "
        f"entries + parent, list_history and set_feedback are one each); "
        f"got {len(conn.statements)}: {conn.statements!r}"
    )


async def test_conversation_repository_does_not_set_tenant_guc() -> None:
    """spec §puerto-de-conversacion-corre-dentro-de-transaccion-ajena.

    The GUCs are armed once by the composition root. If an adapter set them
    itself, tenant isolation would stop being a property of the router and start
    depending on every adapter remembering — and on every adapter agreeing about
    WHICH identity to use.
    """
    # `lock_timeout` is the ONE transaction-local knob an adapter may arm itself
    # (RESI-001: it bounds delete_own's gate so a queued delete fails fast rather
    # than hanging on a shared pooled connection). Allowlisted BY NAME rather than
    # by loosening the predicate: the invariant here is about tenant IDENTITY --
    # `app.current_*`, armed once by the composition root -- not about `set_config`
    # as a syntax. This is the SECOND place in the suite where that conflation had
    # to be narrowed; the other is the router spy's `guc_statements`. Anything not
    # on this list still fails, so no second knob can ride in under the same cover.
    allowed_local_knobs = ("lock_timeout",)

    conn = _RecordingConnection(_canned_results())
    await _exercise_every_method(conn)
    offenders = [
        sql
        for sql in conn.statements
        if (
            "app.current_" in sql.lower()
            or (
                ("set_config" in sql.lower() or "set local" in sql.lower())
                and not any(knob in sql.lower() for knob in allowed_local_knobs)
            )
        )
    ]
    assert offenders == [], (
        f"the adapter MUST NOT arm any tenant GUC, nor any transaction-local knob "
        f"outside {allowed_local_knobs!r}; these statements do: {offenders!r}"
    )


async def test_insert_message_raises_when_returning_yields_no_row() -> None:
    """Task 4.3 — the detector for the worst failure mode in this change.

    ``insert_message`` is an ``INSERT ... SELECT``. The aggregate
    ``COALESCE(MAX(m.turn_index) + 1, 0)`` is what makes the source SELECT yield
    exactly one row for a conversation that has no turns yet. Drop the aggregate
    and the SELECT returns ZERO rows for a brand-new conversation, so the INSERT
    inserts nothing and RETURNING produces nothing — and a caller reading
    ``row[0]`` off a ``None`` either crashes with an obscure ``TypeError`` or,
    if written defensively, answers HTTP 200 with an empty message id and no
    turn stored anywhere.

    So the empty RETURNING MUST be an explicit, loud failure. This assertion is
    what makes the integration mutation in task 4.7 fail for its declared reason
    instead of by accident.
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    conn = _RecordingConnection([[]])  # the INSERT ... SELECT matched nothing
    repo = PostgresConversationRepository(conn)  # type: ignore[arg-type]

    with pytest.raises(RuntimeError, match="turn_index"):
        await repo.insert_message(_a_message())  # type: ignore[arg-type]


async def test_insert_message_reports_the_server_assigned_turn_index() -> None:
    """Triangulation for the test above: the happy path must read BOTH columns back.

    Without this, an implementation that always raised would satisfy the no-row
    test. ``turn_index`` 0 is a legitimate value (base 0), so it is asserted
    explicitly rather than through a truthiness check.
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    conn = _RecordingConnection([[(_MESSAGE, 0)]])
    repo = PostgresConversationRepository(conn)  # type: ignore[arg-type]

    ref = await repo.insert_message(_a_message())  # type: ignore[arg-type]

    assert ref.id == _MESSAGE, "the id MUST come from RETURNING, not be echoed from the entity"
    assert ref.turn_index == 0, (
        "turn_index 0 is the first turn of a conversation, not a missing value"
    )


def test_list_conversations_sql_counts_with_correlated_subquery_not_group_by() -> None:
    """Task 4.9a — trap 2, and a SHAPE guard, which is all it can honestly be.

    A correlated scalar subquery and a ``LEFT JOIN conversation_messages ...
    GROUP BY`` produce the SAME ROWS. No assertion over returned data can
    distinguish them, and with three fixture rows they are equally fast, which
    is exactly why the wrong one would ship unnoticed.

    What differs is the PLAN. Grouping has to aggregate EVERY conversation the
    owner has in the project before ``ORDER BY updated_at DESC LIMIT`` can be
    applied, discarding the ordering
    ``ix_conversations_owner_activity (org_id, owner_user_id, updated_at DESC)``
    already provides. With the subquery the planner can walk
    the index in order, cut at LIMIT, and count only the surviving rows.

    This test therefore asserts the SQL TEXT. It is mutation-provable (rewrite
    the constant to a GROUP BY and it fails) and it is NOT a performance proof;
    the plan assertion lives in the integration file and needs >= 200 seeded
    rows plus ``SET LOCAL enable_seqscan = off`` to mean anything.
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        _LIST_CONVERSATIONS_SQL,
    )

    sql = str(_LIST_CONVERSATIONS_SQL)
    normalized = " ".join(sql.split()).lower()

    assert "group by" not in normalized, (
        f"_LIST_CONVERSATIONS_SQL MUST NOT aggregate before the LIMIT. Got: {sql!r}"
    )
    assert "join conversation_messages" not in normalized, (
        f"the count MUST come from a correlated subquery, not a join. Got: {sql!r}"
    )
    # B2 (`conversation-persistence
    # §una-conversacion-general-aparece-en-el-listado-con-area_name-nulo`): a
    # General conversation MUST keep its row. Since `a6b7c8d9e0f1` the area
    # label comes from correlated SCALAR subqueries over the entries (a missing
    # entry yields NULL, never a missing row), so the OUTER FROM carries NO join
    # at all — an INNER join there is exactly what would drop General rows.
    outer_from = normalized[normalized.rindex(" from conversations c ") :]
    assert " join " not in outer_from, (
        f"the listing's OUTER FROM MUST NOT join anything: a join there can drop every "
        f"General conversation (no entries) from the page. Got: {outer_from!r}"
    )
    assert "'area_name', a.name" in normalized and "join areas a" in normalized, (
        f"each entry's area_name MUST still be resolved from areas on every read. Got: {sql!r}"
    )
    # D9: the entries come back as ONE aggregated value per row, in persisted
    # order, and an empty selection (General) yields `[]`, never NULL.
    assert "order by e.position" in normalized and "'[]'::jsonb" in normalized, (
        f"scope_entries MUST be aggregated in position order with an empty-array default. "
        f"Got: {sql!r}"
    )
    assert "(select count(*) from conversation_messages" in normalized, (
        f"expected a correlated scalar subquery counting conversation_messages. Got: {sql!r}"
    )
    assert "m.conversation_id = c.id" in normalized, (
        f"the subquery MUST correlate on the outer conversation's id, otherwise it counts every "
        f"turn in the table. Got: {sql!r}"
    )
    assert "order by c.updated_at desc" in normalized, (
        f"the listing order is activity, descending — the tuple the index exists for. Got: {sql!r}"
    )


def test_list_turns_sql_reads_the_most_recent_page_descending() -> None:
    """Task 4.8a — trap 1, also a SHAPE guard and labelled as one.

    The port's contract says ``ConversationDetail.turns`` is ``turn_index`` ASC.
    Getting there with ``ORDER BY turn_index ASC LIMIT`` opens a long
    conversation at its OLDEST turns; the page a chat needs is the newest one.
    So the SQL reads DESC and the adapter reverses.

    A test with fewer turns than ``limit`` passes either way — which is why the
    behavioural proof is the integration scenario with 3 turns and ``limit=2``.
    This one only pins the shape so a refactor cannot quietly flip it.
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        _LIST_TURNS_SQL,
    )

    normalized = " ".join(str(_LIST_TURNS_SQL).split()).lower()
    assert "order by turn_index desc" in normalized, (
        f"_LIST_TURNS_SQL MUST read the page DESC (newest first) and let the adapter reverse it. "
        f"Got: {str(_LIST_TURNS_SQL)!r}"
    )
    assert "limit :limit" in normalized, f"the page MUST be bounded. Got: {str(_LIST_TURNS_SQL)!r}"


def test_list_turns_sql_applies_before_as_a_null_tolerant_exclusive_predicate() -> None:
    """W6 — the SHAPE half of the ``before`` cursor, and labelled as one.

    ``before`` is optional, so it is expressed as a NULL-tolerant predicate rather
    than by branching into a second statement: one constant, one plan. This guard
    is what makes deleting that predicate a red build WITHOUT Docker — it used to
    check only ``ORDER BY`` and ``LIMIT``, so the deletion was silent everywhere.

    ``<`` and not ``<=``: the cursor is EXCLUSIVE, which is what lets a client pass
    the ``min(turn_index)`` of the page it holds without re-reading that turn. The
    behavioural proof, edges included, is
    ``test_detail_before_cursor_pages_backwards_through_the_turns``.
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        _LIST_TURNS_SQL,
    )

    raw = str(_LIST_TURNS_SQL)
    normalized = " ".join(raw.split()).lower()

    assert "turn_index < cast(:before as integer)" in normalized, (
        f"_LIST_TURNS_SQL MUST filter turns STRICTLY below the bound :before parameter. Got: {raw!r}"
    )
    assert "cast(:before as integer) is null or" in normalized, (
        f"the predicate MUST tolerate a NULL cursor, so an absent 'before' returns the full window "
        f"instead of an empty page. Got: {raw!r}"
    )
    assert "turn_index <= " not in normalized, (
        f"the cursor is EXCLUSIVE; an inclusive one re-serves the turn the client already has. "
        f"Got: {raw!r}"
    )


def test_list_turns_sql_nulls_every_content_column_of_a_hidden_turn_in_sql() -> None:
    """D8 — the SHAPE half of "the hidden content never leaves the database".

    Each of the six content columns is projected through ``CASE WHEN visible``,
    so a hidden turn's question, answer, citations, consumption and confidence
    are NULL in the result set itself, not dropped later in Python. The
    predicate is the reader's CURRENT readable set as a bound ``uuid[]``, and a
    NULL provenance is hidden (``IS NOT NULL``) — never visible by default.
    The behavioural half is ``test_an_own_turn_citing_a_revoked_folder_is_hidden_on_read``.
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        _LIST_TURNS_SQL,
    )

    raw = str(_LIST_TURNS_SQL)
    normalized = " ".join(raw.split()).lower()
    for column in ("question", "answer", "confidence", "retrieval_agreement", "sources", "usage"):
        assert f"case when v.visible then {column} end as {column}" in normalized, (
            f"{column} MUST be nulled by the SQL for a hidden turn. Got: {raw!r}"
        )
    assert "not v.visible as hidden" in normalized, raw
    assert "source_collection_ids is not null" in normalized, (
        f"a NULL provenance MUST read as hidden for every reader (Q2). Got: {raw!r}"
    )
    assert "source_collection_ids <@ cast(:readable as uuid[])" in normalized, (
        f"visible iff EVERY cited collection is readable now (containment, not overlap). "
        f"Got: {raw!r}"
    )


@pytest.mark.parametrize(
    ("turn_count", "visible_count", "expected"),
    [
        pytest.param(0, 0, "ok", id="no-turns-is-ok"),
        pytest.param(3, 3, "ok", id="all-visible"),
        pytest.param(3, 1, "partial", id="some-hidden"),
        pytest.param(2, 0, "blocked", id="none-visible"),
    ],
)
def test_access_state_follows_the_counts_over_every_turn(
    turn_count: int, visible_count: int, expected: str
) -> None:
    """D8: ``ok`` / ``partial`` / ``blocked`` from the two counts over ALL turns.

    ``blocked`` needs at least one turn: a conversation with none hides nothing.
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        _access_state,
    )

    assert _access_state(turn_count=turn_count, visible_count=visible_count) == expected


async def test_get_own_detail_binds_before_as_a_parameter_on_both_shapes() -> None:
    """The cursor reaches SQL as a BOUND parameter, for a real value and for ``None``.

    Same reasoning as ``limit``: a value interpolated into the statement text
    would be an injection surface and would also defeat plan reuse. ``None`` is
    asserted too, because the NULL-tolerant predicate only works if ``None`` is
    actually bound rather than dropped from the mapping.
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    header = [(_CONVERSATION, "Onboarding", _A_DATETIME, "general", 1, 1)]
    turns = [("m1", 0, False, "q1", "a1", 0.5, 0.5, [], None, _A_DATETIME, None, None)]

    for cursor in (7, None):
        conn = _RecordingConnection([list(header), [], list(turns)])
        repo = PostgresConversationRepository(conn)  # type: ignore[arg-type]
        await repo.get_own_detail(_CONVERSATION, 5, cursor, readable=(_PROJECT,))

        page_params = conn.params[-1]
        assert isinstance(page_params, dict), f"expected a parameter mapping, got {page_params!r}"
        assert "before" in page_params, (
            f"'before' MUST be bound even when it is None; parameters were {page_params!r}"
        )
        assert page_params["before"] == cursor, (
            f"expected before={cursor!r} bound, got {page_params['before']!r}"
        )
        # D8: the reader's readable set reaches BOTH the page and the header's
        # counts as a bound list, never as interpolated text.
        assert page_params["readable"] == [_PROJECT], page_params
        assert conn.params[0]["readable"] == [_PROJECT], conn.params[0]  # type: ignore[index]
        assert _PROJECT not in conn.statements[-1], conn.statements[-1]
        if cursor is not None:
            assert str(cursor) not in conn.statements[-1], (
                f"the cursor MUST NOT be interpolated into the statement text: "
                f"{conn.statements[-1]!r}"
            )


async def test_get_own_detail_returns_turns_in_ascending_order() -> None:
    """The other half of task 4.8a: the adapter actually reverses the DESC page.

    The canned rows arrive DESC (2, 1, 0) exactly as Postgres would hand them
    over, and the projection MUST come out ASC. Without this, the SQL shape
    guard above would be satisfied by an adapter that forgot to reverse and
    returned the newest turn first.
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    header = [(_CONVERSATION, "Onboarding", _A_DATETIME, "general", 3, 3)]
    turns_desc = [
        ("m3", 2, False, "q3", "a3", 0.5, 0.5, [], None, _A_DATETIME, None, None),
        ("m2", 1, False, "q2", "a2", 0.5, 0.5, [], None, _A_DATETIME, None, None),
        ("m1", 0, False, "q1", "a1", 0.5, 0.5, [], None, _A_DATETIME, None, None),
    ]
    conn = _RecordingConnection([header, [], turns_desc])
    repo = PostgresConversationRepository(conn)  # type: ignore[arg-type]

    detail = await repo.get_own_detail(_CONVERSATION, 3, None, readable=())

    assert detail is not None
    assert [t.turn_index for t in detail.turns] == [0, 1, 2], (
        f"turns MUST be handed to the caller in ASC order; got "
        f"{[t.turn_index for t in detail.turns]!r}"
    )
    assert isinstance(detail.turns, tuple), "turns MUST be an immutable tuple"


async def test_get_own_detail_returns_none_when_no_visible_conversation() -> None:
    """Unknown and foreign are the same answer, and the router turns it into 404.

    The header read comes back empty (RLS filtered it, or it never existed), so
    the adapter MUST return ``None`` and MUST NOT go on to read the turn page —
    a second statement here would be a read of turns whose parent the caller
    cannot see.
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    conn = _RecordingConnection([[]])
    repo = PostgresConversationRepository(conn)  # type: ignore[arg-type]

    detail = await repo.get_own_detail(_CONVERSATION, 50, None, readable=())

    assert detail is None
    assert len(conn.statements) == 1, (
        f"MUST NOT read the turn page once the header is invisible; issued {conn.statements!r}"
    )


async def test_get_own_detail_projects_the_scope_entries_and_the_hidden_markers() -> None:
    """D8/D10: the header's kind and entries come off the ROW, and a hidden turn is a marker.

    Re-pointed from ``test_get_own_detail_projects_the_conversations_own_scope_kind_and_area_id``
    (unit 2.9): the single-area ``area_id`` label is gone and the detail carries
    every entry, resolved, in ``position`` order. Two entries of different
    shapes so neither a reversed read nor a dropped ``sensitivities`` passes;
    the page mixes a visible turn and a hidden one so the ``hidden`` column is
    read off the row, not defaulted.
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )
    from mobeats_kb.ports.conversation_repository_port import ConversationScopeEntryView

    area_id = "a1111111-1111-1111-1111-111111111111"
    other_area = "a2222222-2222-2222-2222-222222222222"
    header = [(_CONVERSATION, "Consulta de área", _A_DATETIME, "selection", 2, 1)]
    entries = [(area_id, None, "Tecnología"), (other_area, ["confidencial"], "Marketing")]
    page_desc = [
        ("m2", 1, True, None, None, None, None, None, None, _A_DATETIME, None, None),
        ("m1", 0, False, "q1", "a1", 0.5, 0.5, [{"id": "c"}], None, _A_DATETIME, None, None),
    ]
    conn = _RecordingConnection([header, entries, page_desc])
    detail = await PostgresConversationRepository(conn).get_own_detail(  # type: ignore[arg-type]
        _CONVERSATION, 50, None, readable=()
    )

    assert detail is not None
    assert detail.scope_kind == "selection"
    assert detail.access_state == "partial", detail.access_state
    assert detail.scope_entries == (
        ConversationScopeEntryView(area_id=area_id, area_name="Tecnología", sensitivities=None),
        ConversationScopeEntryView(
            area_id=other_area, area_name="Marketing", sensitivities=("confidencial",)
        ),
    ), detail.scope_entries
    visible, hidden = detail.turns
    assert (visible.hidden, visible.question, visible.sources) == (False, "q1", [{"id": "c"}])
    assert (hidden.hidden, hidden.turn_index, hidden.question, hidden.sources) == (
        True,
        1,
        None,
        None,
    ), hidden

    general_header = [(_CONVERSATION, "Consulta general", _A_DATETIME, "general", 0, 0)]
    conn = _RecordingConnection([general_header, [], []])
    detail = await PostgresConversationRepository(conn).get_own_detail(  # type: ignore[arg-type]
        _CONVERSATION, 50, None, readable=()
    )
    assert detail is not None
    assert detail.scope_kind == "general"
    assert detail.scope_entries == (), detail.scope_entries
    assert detail.access_state == "ok"


@pytest.mark.parametrize(
    ("kind", "entries"),
    [
        pytest.param("selection", [], id="selection-without-entries"),
        pytest.param("general", [(_AREA_LITERAL, None, "Tecnología")], id="general-with-entries"),
    ],
)
async def test_get_own_detail_maps_an_unbuildable_persisted_scope_to_scope_revoked(
    kind: str, entries: list[tuple[object, ...]]
) -> None:
    """The detail fails CLOSED on a stored scope the domain cannot build, like ``find_own``.

    It reports ``available`` per entry from these rows, so a shape the domain
    refuses must not reach the router as a half-built scope.
    """
    from mobeats_kb.application.services.rbac import ScopeRevokedError
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    header = [(_CONVERSATION, "t", _A_DATETIME, kind, 0, 0)]
    conn = _RecordingConnection([header, entries, []])
    with pytest.raises(ScopeRevokedError):
        await PostgresConversationRepository(conn).get_own_detail(  # type: ignore[arg-type]
            _CONVERSATION, 50, None, readable=()
        )


def test_insert_message_sql_numbers_the_turn_with_the_aggregate() -> None:
    """Task 4.7a — trap 3's SHAPE half, and the reason the detector in 4.3 is not empty.

    ``COALESCE(MAX(m.turn_index) + 1, 0)`` carries TWO jobs:

    1. It numbers the turn server-side, base 0, so no caller can compute the
       index in Python and widen the race the ``UNIQUE (conversation_id,
       turn_index)`` constraint exists to close.
    2. Being an AGGREGATE with no GROUP BY, it makes the source SELECT return
       EXACTLY ONE ROW even when the WHERE matches nothing — which is the case
       for the FIRST turn of a brand-new conversation. Replace it with a
       constant and that SELECT returns zero rows for a new conversation, the
       INSERT stores nothing, and the endpoint answers 200 with an empty message
       id.

    This is a guard over the SQL TEXT. The behavioural proof needs Postgres
    (``test_insert_message_into_brand_new_conversation_persists_turn_zero``);
    what this one buys is a check that runs on every commit, with no container,
    and that fails the moment the aggregate is edited out.

    RED WAS OBSERVED BY MUTATING THE REAL TREE (the technique task 0.1 used):
    the aggregate was replaced with the literal ``0`` in
    ``_INSERT_MESSAGE_SQL``, this test was written against that tree and failed
    naming the offending statement, and the aggregate was then restored.
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        _INSERT_MESSAGE_SQL,
    )

    sql = str(_INSERT_MESSAGE_SQL)
    normalized = " ".join(sql.split()).lower()

    assert "coalesce(max(m.turn_index) + 1, 0)" in normalized, (
        "the turn number MUST come from COALESCE(MAX(m.turn_index) + 1, 0). Without the aggregate "
        "the source SELECT yields ZERO rows for a conversation with no turns yet and the INSERT is "
        f"a silent no-op. Got: {sql!r}"
    )
    assert "insert into conversation_messages" in normalized and " select " in normalized, (
        f"expected an INSERT ... SELECT so the index is computed inside the statement. Got: {sql!r}"
    )
    assert "group by" not in normalized, (
        f"a GROUP BY would reintroduce the zero-row case the aggregate exists to avoid. Got: {sql!r}"
    )
    assert "returning" in normalized and "turn_index" in normalized.split("returning")[-1], (
        f"turn_index is server-assigned, so it MUST be read back in RETURNING. Got: {sql!r}"
    )


class _FakeOrig(Exception):
    """Stands in for the driver exception SQLAlchemy wraps, carrying a SQLSTATE."""

    def __init__(self, sqlstate: str) -> None:
        super().__init__(f"driver error, SQLSTATE {sqlstate}")
        self.sqlstate = sqlstate


class _RaisingConnection:
    """A connection whose ``execute`` always raises a wrapped driver error."""

    def __init__(self, sqlstate: str) -> None:
        self._sqlstate = sqlstate

    async def execute(self, statement: object, parameters: object = None) -> object:
        raise sa_exc.DBAPIError.instance(
            statement="INSERT ...",
            params={},
            orig=_FakeOrig(self._sqlstate),
            dbapi_base_err=Exception,
        )


async def test_insert_message_translates_unique_violation_into_conflict_error() -> None:
    """The 409 half of the double-submit story, WITHOUT a container.

    The RACE that produces a duplicate ``turn_index`` needs two concurrent
    transactions and is documented as uncovered in
    ``tests/integration/test_conversation_persistence_rls.py``. The
    TRANSLATION, though, is pure control flow: SQLSTATE 23505 has to become
    ``ConversationTurnConflictError`` so the router can answer 409. Left
    untranslated, a double click surfaces as a 500 with a traceback and pages
    somebody.

    Same treatment ``source_repository.py`` gives 55P03.
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    repo = PostgresConversationRepository(_RaisingConnection("23505"))  # type: ignore[arg-type]
    with pytest.raises(ConversationTurnConflictError):
        await repo.insert_message(_a_message())  # type: ignore[arg-type]


async def test_insert_message_does_not_swallow_other_database_errors() -> None:
    """Triangulation: only 23505 is translated, everything else propagates.

    A blanket ``except DBAPIError`` that returned a conflict would turn a
    connection failure, a WITH CHECK violation (RLS refusing a forged
    ``owner_user_id``) or a foreign-key error into a polite 409 — telling the caller
    "you clicked twice" when the truth is that the write was refused. 23514 is
    a check violation and MUST come out as itself.
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    repo = PostgresConversationRepository(_RaisingConnection("23514"))  # type: ignore[arg-type]
    with pytest.raises(sa_exc.DBAPIError):
        await repo.insert_message(_a_message())  # type: ignore[arg-type]


async def test_find_own_returns_none_when_the_row_is_not_visible() -> None:
    """The branch every 404 in this change depends on.

    ``find_own`` answers ``None`` for BOTH "no such conversation" and "somebody
    else's conversation" — RLS makes the two indistinguishable and the caller MUST
    answer 404 for both, because a 403 would confirm the row exists.

    Worth a container-free test because the alternative failure is quiet: an
    adapter that returned an empty ``ConversationRef`` instead of ``None`` would
    make every `if ref is None` check downstream false, so ``POST /query`` would
    accept a foreign ``conversation_id``, spend the LLM on it, and then fail on a
    foreign-key violation — or worse, succeed against a conversation the caller
    cannot see.

    RED WAS OBSERVED BY MUTATION on the real tree: ``return None`` was changed to
    ``return ConversationRef(id="")``, this test failed, and it was restored.
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    conn = _RecordingConnection([[]])
    repo = PostgresConversationRepository(conn)  # type: ignore[arg-type]

    ref = await repo.find_own(_CONVERSATION)

    assert ref is None, (
        f"an invisible conversation MUST be reported as None, not as an empty projection; got "
        f"{ref!r}. Anything truthy here defeats every `is None` check that produces the 404."
    )
    assert len(conn.statements) == 1, "exactly one SELECT, and no FOR UPDATE follow-up"
    assert "for update" not in conn.statements[0].lower(), (
        "find_own MUST NOT take a row lock: it is followed by a 5-30 s generation that would hold "
        f"it. Statement: {conn.statements[0]!r}"
    )


async def test_find_own_returns_the_canonical_id_from_the_row() -> None:
    """Triangulation: the visible case reads the id BACK from the matched row.

    Without this, an adapter that always returned ``None`` would satisfy the test
    above. The id asserted is the one the row carried, not the one passed in —
    RISK-001.
    """
    from mobeats_kb.domain.value_objects.scope import ConversationScope
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    conn = _RecordingConnection([[("canonical-id-from-row", "general")], []])
    repo = PostgresConversationRepository(conn)  # type: ignore[arg-type]

    ref = await repo.find_own(_CONVERSATION)

    assert ref is not None
    assert ref.id == "canonical-id-from-row", (
        f"the id MUST come from the matched row, never be echoed from the caller's string; got "
        f"{ref.id!r}"
    )
    assert ref.scope == ConversationScope.general()
    assert conn.params[1] == {"conversation_id": "canonical-id-from-row"}, (
        "the entries MUST be read by the canonical id the row gave back (RISK-001)"
    )


async def test_find_own_reads_the_persisted_selection_entries_in_order() -> None:
    """Design D3 step 4c: the row brings its scope AND its entries, in ``position`` order.

    Two entries of different shapes (whole area, explicit folder) so neither a
    reversed read nor a dropped ``sensitivities`` column can pass.
    """
    from mobeats_kb.domain.value_objects.access import Sensitivity
    from mobeats_kb.domain.value_objects.scope import ConversationScope, ScopeEntry
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    conn = _RecordingConnection(
        [[(_CONVERSATION, "selection")], [(_AREA, None), (_OTHER_AREA, ["confidencial"])]]
    )
    ref = await PostgresConversationRepository(conn).find_own(_CONVERSATION)  # type: ignore[arg-type]

    assert ref is not None
    assert ref.scope == ConversationScope.selection(
        (
            ScopeEntry(area_id=_AREA, sensitivities=None),
            ScopeEntry(area_id=_OTHER_AREA, sensitivities=frozenset({Sensitivity.CONFIDENCIAL})),
        )
    ), f"got {ref.scope!r}"
    assert "order by position" in conn.statements[1].lower(), conn.statements[1]


@pytest.mark.parametrize(
    ("kind", "entries"),
    [
        pytest.param("selection", [], id="selection-without-entries"),
        pytest.param("general", [(_AREA_LITERAL, None)], id="general-with-entries"),
        pytest.param("selection", [(_AREA_LITERAL, ["secreto"])], id="unknown-folder-literal"),
    ],
)
async def test_find_own_maps_an_unbuildable_persisted_scope_to_scope_revoked(
    kind: str, entries: list[tuple[object, ...]]
) -> None:
    """A stored scope the domain cannot build fails CLOSED, as a typed 403 — never a 500.

    ``conversation-persistence``: "un lector que encuentre una selección sin
    entradas MUST fallar cerrado". The domain raises ``ValidationError`` for
    those shapes, which no handler maps (a 500); the repository translates it
    into ``ScopeRevokedError`` so the follow-up is refused with nothing
    retrieved, generated or written. Never a General fallback: that would WIDEN.
    """
    from mobeats_kb.application.services.rbac import ScopeRevokedError
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    conn = _RecordingConnection([[(_CONVERSATION, kind)], entries])
    with pytest.raises(ScopeRevokedError):
        await PostgresConversationRepository(conn).find_own(_CONVERSATION)  # type: ignore[arg-type]


# ===========================================================================
# PR3c unidad 3.5 — the scope is a PERSISTED value, and the listing filter is
# OPTIONAL
#
# Spec: `general-query-scope` §el-scope-de-conversacion-es-un-valor-persistido
# Spec: `conversation-endpoints`
#   §listado-de-conversaciones-propias-por-persona-ordenado-por-actividad
# ===========================================================================

_AREA = "66666666-6666-6666-6666-666666666666"
_OTHER_AREA = "88888888-8888-8888-8888-888888888888"


def _a_scoped_conversation(scope: object) -> object:
    from mobeats_kb.domain.entities.conversation import Conversation
    from mobeats_kb.domain.value_objects.ids import ConversationId, OrgId

    return Conversation(
        id=ConversationId(_CONVERSATION),
        org_id=OrgId(_ORG),
        owner_user_id=_OWNER,
        title="Onboarding",
        created_at=_A_DATETIME,
        updated_at=_A_DATETIME,
        scope=scope,  # type: ignore[arg-type]
    )


async def test_the_conversation_insert_persists_the_scope_of_a_general_row() -> None:
    """A General conversation is ONE statement: ``scope_kind='general'`` and no entry.

    The legacy pair is gone (``a6b7c8d9e0f1``), so the statement names neither
    ``area_id`` nor ``collection_id``, and no entry INSERT follows: a General
    conversation has zero entries by definition.
    """
    from mobeats_kb.domain.value_objects.scope import ConversationScope
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    conn = _RecordingConnection([[(_CONVERSATION,)]])
    repo = PostgresConversationRepository(conn)  # type: ignore[arg-type]

    await repo.insert_conversation(_a_scoped_conversation(ConversationScope.general()))

    statement = conn.statements[0]
    params = conn.params[0]
    assert isinstance(params, dict)
    assert "scope_kind" in statement, f"the INSERT MUST name scope_kind; got {statement!r}"
    assert "area_id" not in statement and "collection_id" not in statement, statement
    assert params["scope_kind"] == "general"
    assert "collection_id" not in params and "area_id" not in params, params
    assert len(conn.statements) == 1, f"a General row writes no entries: {conn.statements!r}"


async def test_the_conversation_insert_writes_one_entry_row_per_area_in_order() -> None:
    """Triangulation: a selection writes its parent row AND one entry per area, in order.

    Design D7 / §la-seleccion-se-persiste-con-integridad-referencial-al-area.
    Two entries of different shapes, bound as three parallel arrays the
    statement ``unnest``s: positions from 0, the areas, and the folders as a
    comma-joined literal list in enum order (``None`` = whole area). The entry
    statement is bound to the id ``RETURNING`` gave back, never to the entity's
    raw string.
    """
    from mobeats_kb.domain.value_objects.access import Sensitivity
    from mobeats_kb.domain.value_objects.scope import ConversationScope, ScopeEntry
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    conn = _RecordingConnection([[("canonical-from-returning",)], [(1,), (1,)]])
    repo = PostgresConversationRepository(conn)  # type: ignore[arg-type]

    await repo.insert_conversation(
        _a_scoped_conversation(
            ConversationScope.selection(
                (
                    ScopeEntry(area_id=_AREA, sensitivities=None),
                    ScopeEntry(
                        area_id=_OTHER_AREA,
                        sensitivities=frozenset(
                            {Sensitivity.CONFIDENCIAL, Sensitivity.PUBLICO_INTERNO}
                        ),
                    ),
                )
            )
        )
    )

    assert conn.params[0]["scope_kind"] == "selection"  # type: ignore[index]
    assert len(conn.statements) == 2, conn.statements
    assert "conversation_scope_entries" in conn.statements[1]
    assert "unnest" in conn.statements[1].lower()
    assert conn.params[1] == {
        "conversation_id": "canonical-from-returning",
        "org_id": _ORG,
        "owner_user_id": _OWNER,
        "positions": [0, 1],
        "area_ids": [_AREA, _OTHER_AREA],
        "sensitivities": [None, "publico_interno,confidencial"],
    }, conn.params[1]


async def test_the_entry_insert_raises_when_it_stored_fewer_rows_than_entries() -> None:
    """The entry ``INSERT ... SELECT`` is the second silent-no-op trap of this module.

    An ``unnest`` that yields fewer rows inserts fewer entries WITHOUT raising,
    and a selection persisted with fewer entries than it declared resolves a
    NARROWER — or, with zero, an unreadable — scope. The row count is checked,
    and a shortfall is a loud failure inside the caller's transaction, which
    rolls the conversation back with it.
    """
    from mobeats_kb.domain.value_objects.scope import ConversationScope, ScopeEntry
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    conn = _RecordingConnection([[(_CONVERSATION,)], [(1,)]])
    repo = PostgresConversationRepository(conn)  # type: ignore[arg-type]
    with pytest.raises(RuntimeError, match="scope entr"):
        await repo.insert_conversation(
            _a_scoped_conversation(
                ConversationScope.selection(
                    (
                        ScopeEntry(area_id=_AREA, sensitivities=None),
                        ScopeEntry(area_id=_OTHER_AREA, sensitivities=None),
                    )
                )
            )
        )


async def test_list_own_binds_no_collection_filter_at_all() -> None:
    """A3.4: the collection filter is RETIRED, not merely defaulted to ``None``.

    Re-pointed from the pair
    ``test_list_own_without_a_collection_filter_binds_none_and_does_not_restrict``
    / ``test_list_own_with_a_collection_filter_binds_it``. The second is not
    expressible any more -- there is no argument to pass -- and the first would
    keep passing over a statement that still carried the predicate with ``None``
    bound into it, which is exactly the inert axis the requirement retires.

    So the property flips: the bind dictionary MUST NOT mention a collection at
    all. That is what a leftover ``:collection_id`` in the statement could not
    survive, because ``sa.text()`` raises for an unbound parameter the moment the
    statement executes for real.
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    conn = _RecordingConnection([[]])
    repo = PostgresConversationRepository(conn)  # type: ignore[arg-type]

    await repo.list_own(project_id=None, limit=20, readable=(_PROJECT,))

    params = conn.params[0]
    assert isinstance(params, dict)
    assert "collection_id" not in params, (
        f"the listing MUST NOT bind a collection filter -- A3.4 retires the axis instead of "
        f"passing None through it, because a bound None keeps the predicate alive in the "
        f"statement. Got: {params!r}"
    )
    assert set(params) == {"project_id", "limit", "readable"}, (
        f"the listing binds EXACTLY the personal-project filter, the limit and the reader's "
        f"readable set (D9: access_state is computed on every read); anything else is an axis "
        f"nobody decided on. Got: {params!r}"
    )
    assert params["limit"] == 20
    assert params["readable"] == [_PROJECT], (
        f"the readable set MUST be bound as a list for CAST(... AS uuid[]); got {params!r}"
    )


# ---------------------------------------------------------------------------
# Requirement: listado-de-conversaciones-propias-por-persona-ordenado-por-actividad
# (personal-projects §el-par-que-uc-p3-necesita-viaja-en-la-respuesta) — the
# personal grouper travels in the projection AND is an independent, optional
# filter.
# ---------------------------------------------------------------------------


def test_list_conversations_sql_projects_the_personal_project_and_filters_by_it() -> None:
    """SHAPE guard over the listing constant, and honest about being one.

    Four separate properties, because four separate mutants exist:

    1. ``c.project_id`` is in the SELECT list. Without it the adapter cannot
       populate the field at all and UC-P3 stays inconstructible.
    2. The filter predicate is NULL-tolerant, so ``project_id=None`` does NOT
       restrict — the unfiltered history MUST stay a strict superset.
    3. The bind is written ``CAST(:project_id AS uuid)`` and NOT
       ``:project_id`` followed by a double colon. ``sa.text()`` cannot parse the
       latter: the cast operator following a bindparam reaches the driver
       verbatim. A MEASURED gotcha in this repo, so it gets an assertion.
    4. The COLLECTION is not named at all (A3.4). Property 4 used to be the
       OPPOSITE -- *"the collection filter survives"* -- and the requirement
       reverses it: ``/query`` writes no ``collection_id``, so the predicate
       could only ever hit legacy rows. Asserting its ABSENCE is what stops the
       axis from being restored by a copy-paste, and it is textual precisely
       because a behavioural test cannot see a predicate that is always true.

    The behavioural halves live in the integration file (null-when-ungrouped,
    the project filter, the strict-superset control, and the EXPLAIN plan over
    the partial index).
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        _LIST_CONVERSATIONS_SQL,
    )

    sql = str(_LIST_CONVERSATIONS_SQL)
    normalized = " ".join(sql.split()).lower()
    colon_cast = ":project_id" + ":" + ":"

    assert "c.project_id::text as project_id" in normalized, (
        f"the listing MUST project the personal grouper — UC-P3 needs the pair "
        f"(project, conversation) and the client cannot reconstruct the first half. Got: {sql!r}"
    )
    assert "cast(:project_id as uuid) is null" in normalized, (
        f"the project filter MUST be NULL-tolerant: absent means 'do not restrict', so the "
        f"unfiltered history stays a strict superset of any filtered one. Got: {sql!r}"
    )
    assert "c.project_id = cast(:project_id as uuid)" in normalized, (
        f"a present project filter MUST actually narrow. Got: {sql!r}"
    )
    assert colon_cast not in normalized, (
        f"MUST NOT write the bindparam followed by a cast operator — sa.text() cannot parse it "
        f"and hands it to the driver verbatim. Use CAST(... AS uuid). Got: {sql!r}"
    )
    # Word-bounded: `source_collection_ids` (the per-turn provenance the
    # access_state count reads, D5) contains the substring and is a different
    # column. The retired axis is the WHOLE identifier.
    assert not re.search(r"collection_id", normalized), (
        f"the listing MUST NOT name collection_id at all (A3.4). /query is the only writer of "
        f"conversations and binds no collection, so the predicate could only ever match LEGACY "
        f"rows -- an axis ageing towards zero. Got: {sql!r}"
    )
    # B2 widened the SELECT list to project `area_id`/`area_name` for the per-row
    # label, so `area_id` legitimately appears in the SQL text now. What A3.4
    # actually forbids is a FILTER on it — a bound `:area_id` parameter — and
    # that assertion still holds: no requirement, use case or frame asks for a
    # history filtered by area, so adding one would swap an inert axis for
    # another one with a new name.
    assert ":area_id" not in normalized, (
        f"NO area FILTER may exist (A3.4): the area travels as a per-ROW label "
        f"(`c.area_id`/`a.name`, projected, never bound as a parameter), which is a "
        f"different thing from restricting the result set by it. Got: {sql!r}"
    )


def test_rename_conversation_sql_returns_the_personal_project_too() -> None:
    """The rename body is THE SAME projection, so it MUST carry the same field.

    ``conversation-endpoints`` says it in one sentence: *"El mismo esquema es el
    cuerpo del renombrado (PATCH), que devuelve esa misma proyeccion."* A rename
    answering with four fields while the listing answers with five would be two
    shapes behind one response model — the drift this repo keeps paying for.

    Read from the RENAMED row, not echoed: the CTE's ``RETURNING`` is what makes
    the value the row's own rather than something the handler assumed.
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        _RENAME_CONVERSATION_SQL,
    )

    sql = str(_RENAME_CONVERSATION_SQL)
    normalized = " ".join(sql.split()).lower()

    assert "returning id, title, updated_at, project_id" in normalized, (
        f"the data-modifying CTE MUST return the grouper from the UPDATED row, so the body "
        f"reports the row's own value and not a re-read or an assumption. Got: {sql!r}"
    )
    assert "r.project_id::text as project_id" in normalized, (
        f"the rename body MUST carry project_id — it is the same projection as the listing. "
        f"Got: {sql!r}"
    )


async def test_list_own_without_a_project_filter_binds_none_and_does_not_restrict() -> None:
    """``project_id=None`` MUST bind NULL, which the NULL-tolerant predicate ignores."""
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    conn = _RecordingConnection([[]])
    repo = PostgresConversationRepository(conn)  # type: ignore[arg-type]

    await repo.list_own(project_id=None, limit=20, readable=())

    params = conn.params[0]
    assert isinstance(params, dict)
    assert params["project_id"] is None


async def test_list_own_with_a_project_filter_binds_it() -> None:
    """POSITIVE CONTROL: without this, an implementation that drops the argument
    on the floor passes the test above exactly like the correct one."""
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    conn = _RecordingConnection([[]])
    repo = PostgresConversationRepository(conn)  # type: ignore[arg-type]

    await repo.list_own(project_id=_PERSONAL_PROJECT, limit=20, readable=())

    params = conn.params[0]
    assert isinstance(params, dict)
    assert params["project_id"] == _PERSONAL_PROJECT
    assert "collection_id" not in params, (
        "the personal project MUST NOT be bound into a collection slot -- A3.4 removed that "
        "slot, and the transposition bug it used to enable is now unrepresentable instead of "
        "merely unlikely"
    )


async def test_list_own_takes_exactly_one_filter_and_it_is_the_personal_project() -> None:
    """Re-pointed from ``test_list_own_binds_the_two_filters_as_independent_axes``.

    That test fixed *"los dos filtros son ejes distintos y MUST poder combinarse
    sin que uno anule al otro"*, and after A3.4 there is no second filter left to
    combine with -- the scenario is not expressible. What replaces it is the
    property the retirement actually needs: the signature admits ONE filter, so
    the transposition the old test guarded against cannot be written at all.

    Read off the SIGNATURE and not off a comment, because a comment cannot fail,
    and off BOTH the port and the adapter, because a port that narrowed while its
    adapter kept the old keyword would type-check and diverge in silence.
    """
    import inspect

    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )
    from mobeats_kb.ports.conversation_repository_port import ConversationRepositoryPort

    for owner in (ConversationRepositoryPort, PostgresConversationRepository):
        params = inspect.signature(owner.list_own).parameters
        # `readable` is NOT a filter: it is the reader's current readable set,
        # which only decides `access_state` (D9) and never drops a row.
        assert set(params) == {"self", "project_id", "limit", "readable"}, (
            f"{owner.__name__}.list_own MUST take exactly the personal-project filter, the "
            f"limit and the readable set; a collection parameter is the retired axis coming "
            f"back. Got {set(params)!r}"
        )
        assert params["readable"].kind is inspect.Parameter.KEYWORD_ONLY, owner.__name__
        assert params["readable"].default is inspect.Parameter.empty, (
            f"{owner.__name__}.list_own's readable set MUST have NO default: a forgotten one "
            f"would compute every access_state against the empty set"
        )
        assert params["project_id"].kind is inspect.Parameter.KEYWORD_ONLY, (
            f"{owner.__name__}.list_own's filter MUST stay keyword-only: positionally, 'every "
            f"conversation of this person' and 'only this project's' are indistinguishable at "
            f"the call site"
        )
        assert params["project_id"].default is inspect.Parameter.empty, (
            f"{owner.__name__}.list_own's filter MUST have NO default, or a call site can forget "
            f"the axis and still compile while silently meaning 'unfiltered'"
        )


async def test_list_own_reads_the_project_id_off_the_row_not_a_default() -> None:
    """The adapter MUST read the projected column, not hardcode ``None``.

    The mutant this kills is the cheapest one available: ``project_id=None`` in
    the constructor. It passes the field-enumeration test, passes the SQL shape
    tests, and makes every conversation look ungrouped — which is precisely the
    state in which UC-P3 offers nothing at all.
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    conn = _RecordingConnection(
        [
            [
                (
                    _CONVERSATION,
                    "Grouped",
                    _A_DATETIME,
                    2,
                    _PERSONAL_PROJECT,
                    "general",
                    [],
                    2,
                ),
                (_OTHER_CONVERSATION, "Loose", _A_DATETIME, 0, None, "general", [], 0),
            ]
        ]
    )
    repo = PostgresConversationRepository(conn)  # type: ignore[arg-type]

    rows = await repo.list_own(project_id=None, limit=20, readable=())

    assert [r.project_id for r in rows] == [_PERSONAL_PROJECT, None], (
        f"the grouped row MUST carry its project and the loose one MUST carry None; got "
        f"{[r.project_id for r in rows]!r}"
    )


async def test_list_own_builds_the_entries_and_the_access_state_off_each_row() -> None:
    """D9: ``scope_entries`` and ``access_state`` are read off the row, never defaulted.

    Three rows with three different states so a hardcoded ``"ok"`` or a
    hardcoded ``()`` cannot pass: a two-entry selection with one turn hidden
    (``partial``), a General row with no entries and every turn hidden
    (``blocked``), and a conversation with no turns at all (``ok``).
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )
    from mobeats_kb.ports.conversation_repository_port import ConversationScopeEntryView

    entries = [
        {"area_id": _AREA, "area_name": "Tecnología", "sensitivities": None},
        {"area_id": _OTHER_AREA, "area_name": "Marketing", "sensitivities": ["confidencial"]},
    ]
    conn = _RecordingConnection(
        [
            [
                (_CONVERSATION, "Mixed", _A_DATETIME, 3, None, "selection", entries, 2),
                (_OTHER_CONVERSATION, "Blocked", _A_DATETIME, 2, None, "general", [], 0),
                (_MESSAGE, "Empty", _A_DATETIME, 0, None, "general", [], 0),
            ]
        ]
    )
    rows = await PostgresConversationRepository(conn).list_own(  # type: ignore[arg-type]
        project_id=None, limit=20, readable=()
    )

    assert [r.access_state for r in rows] == ["partial", "blocked", "ok"], rows
    assert [r.message_count for r in rows] == [3, 2, 0], (
        "message_count is the count of EVERY turn, hidden ones included"
    )
    assert rows[0].scope_entries == (
        ConversationScopeEntryView(area_id=_AREA, area_name="Tecnología", sensitivities=None),
        ConversationScopeEntryView(
            area_id=_OTHER_AREA, area_name="Marketing", sensitivities=("confidencial",)
        ),
    ), rows[0].scope_entries
    assert rows[1].scope_entries == ()


async def test_rename_reads_the_project_id_off_the_renamed_row() -> None:
    """Same mutant, other route: the PATCH body is the same projection."""
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    conn = _RecordingConnection(
        [[(_CONVERSATION, "New title", _A_DATETIME, 2, _PERSONAL_PROJECT, "general", [], 2)]]
    )
    repo = PostgresConversationRepository(conn)  # type: ignore[arg-type]

    summary = await repo.rename(_CONVERSATION, "New title", readable=())

    assert summary is not None
    assert summary.project_id == _PERSONAL_PROJECT, (
        f"the rename body MUST report the grouper the renamed row actually has; got "
        f"{summary.project_id!r}"
    )


# ---------------------------------------------------------------------------
# consulta-multi-area-coleccion 3.1 — the turn INSERT writes its provenance
# ---------------------------------------------------------------------------


def test_the_turn_insert_names_and_casts_the_provenance_column() -> None:
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        _INSERT_MESSAGE_SQL,
    )

    normalized = " ".join(str(_INSERT_MESSAGE_SQL).split()).lower()
    column_list = normalized.split(" select ", 1)[0]
    assert "source_collection_ids" in column_list, normalized
    assert "cast(:source_collection_ids as uuid[])" in normalized, normalized


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("provenance", "bound"),
    [
        (("55555555-5555-5555-5555-555555555555",), ["55555555-5555-5555-5555-555555555555"]),
        (None, None),
    ],
)
async def test_insert_message_binds_the_provenance_verbatim(
    provenance: tuple[str, ...] | None, bound: list[str] | None
) -> None:
    """A tuple binds as a list (``uuid[]``); ``None`` binds as NULL, never as ``'{}'``."""
    import dataclasses as _dc

    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    conn = _RecordingConnection(results=[[(_MESSAGE, 0)]])
    message = _dc.replace(_a_message(), source_collection_ids=provenance)  # type: ignore[type-var]
    await PostgresConversationRepository(conn).insert_message(message)  # type: ignore[arg-type]

    params = conn.params[0]
    assert isinstance(params, dict)
    assert params["source_collection_ids"] == bound


@pytest.mark.asyncio
async def test_insert_message_binds_an_uncited_turn_as_an_empty_array() -> None:
    import dataclasses as _dc

    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    conn = _RecordingConnection(results=[[(_MESSAGE, 0)]])
    message = _dc.replace(_a_message(), sources=(), source_collection_ids=())  # type: ignore[type-var]
    await PostgresConversationRepository(conn).insert_message(message)  # type: ignore[arg-type]

    params = conn.params[0]
    assert isinstance(params, dict)
    assert params["source_collection_ids"] == []


# ---------------------------------------------------------------------------
# streaming-e-hilo-de-conversacion — the thread (D5) and the vote (D6) read and
# write through THE SAME visibility predicate as the detail (D8)
# ---------------------------------------------------------------------------


def test_detail_history_and_feedback_share_one_visibility_predicate() -> None:
    """spec conversation-endpoints §Scenario: lectura, historial y voto comparten el predicado.

    Three implementations of "is this turn visible to this reader" can drift,
    and the one that drifts is the one that leaks: a correct detail read next
    to a history or a vote that lets a hidden turn through. So every statement
    that decides visibility MUST embed the exact text ``_visible_turn`` builds
    for its alias, and NO statement may spell the containment test any other
    way -- mutating ``_visible_turn`` then turns the detail, history and
    feedback tests red together.
    """
    from mobeats_kb.infrastructure.persistence.postgres import conversation_repository as repo

    statements = {
        "detail page": (str(repo._LIST_TURNS_SQL), "conversation_messages"),
        "detail header": (str(repo._GET_CONVERSATION_SQL), "m"),
        "history": (str(repo._LIST_HISTORY_SQL), "m"),
        "feedback": (str(repo._SET_FEEDBACK_SQL), "m"),
    }
    for name, (sql, alias) in statements.items():
        assert repo._visible_turn(alias) in sql, (
            f"the {name} statement MUST build its visibility test with _visible_turn({alias!r}); "
            f"got: {sql}"
        )
        assert sql.count("<@") == sql.count(repo._visible_turn(alias)), (
            f"the {name} statement spells a containment test outside _visible_turn: {sql}"
        )


def test_list_history_sql_filters_before_the_limit_and_reads_the_newest_first() -> None:
    """D5: membership, ``answer IS NOT NULL`` and visibility live in the WHERE of ONE
    statement whose ``ORDER BY turn_index DESC`` precedes the ``LIMIT`` -- the
    last N VISIBLE turns. The page is inverted to ASC in Python (the behavioural
    proof is ``test_history_limit_applies_after_the_visibility_filter``).
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        _LIST_HISTORY_SQL,
    )

    sql = " ".join(str(_LIST_HISTORY_SQL).split())
    where = sql[sql.index(" WHERE ") : sql.index(" ORDER BY ")]
    assert "m.conversation_id = :conversation_id" in where, sql
    assert "m.answer IS NOT NULL" in where, sql
    assert sql.index(" WHERE ") < sql.index("ORDER BY m.turn_index DESC") < sql.index("LIMIT"), sql
    assert "conversations" not in sql.replace("conversation_messages", ""), (
        f"the history reads the turns only: {sql}"
    )
    # RISK-001: each turn's provenance, for the follow-up's union.
    assert "m.source_collection_ids" in sql[: sql.index(" FROM ")], sql


async def test_list_history_returns_the_page_in_ascending_order() -> None:
    """The adapter reverses the DESC page: oldest first, as a multi-turn prompt needs."""
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    conn = _RecordingConnection([[(4, "q4", "a4", [_PROJECT]), (2, "q2", "a2", [])]])
    turns = await PostgresConversationRepository(conn).list_history(  # type: ignore[arg-type]
        _CONVERSATION, 2, readable=(_PROJECT,)
    )

    assert [(t.turn_index, t.question, t.answer, t.source_collection_ids) for t in turns] == [
        (2, "q2", "a2", ()),
        (4, "q4", "a4", (_PROJECT,)),
    ]
    assert conn.params[0] == {
        "conversation_id": _CONVERSATION,
        "limit": 2,
        "readable": [_PROJECT],
    }


def test_set_feedback_sql_carries_identity_visibility_and_non_null_answer() -> None:
    """spec conversation-persistence §Scenario: el UPDATE de feedback lleva identidad,
    visibilidad y respuesta no nula en un solo WHERE.

    Frontera de seguridad. ``id`` alone would let a vote land on a turn of
    ANOTHER conversation of the same owner; without ``_visible_turn`` a turn
    hidden by D8 would accept a vote (and echo its state back); without
    ``answer IS NOT NULL`` a failed turn would. All of them MUST sit in the SAME
    statement's WHERE, so a zero-row result is the single 404 signal. The
    statement MUST NOT touch ``conversations``: voting is not activity and MUST
    NOT reorder the sidebar.
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        _SET_FEEDBACK_SQL,
        _visible_turn,
    )

    sql = " ".join(str(_SET_FEEDBACK_SQL).split())
    assert sql.startswith("UPDATE conversation_messages "), sql
    where = sql[sql.index(" WHERE ") : sql.index(" RETURNING ")]
    for term in (
        "m.id = :message_id",
        "m.conversation_id = :conversation_id",
        "m.answer IS NOT NULL",
        _visible_turn("m"),
    ):
        assert term in where, f"the feedback UPDATE's WHERE MUST carry {term!r}; got: {sql}"
    assert "conversations" not in sql.replace("conversation_messages", ""), (
        f"the vote MUST NOT touch the parent row (no touch, no updated_at): {sql}"
    )
    set_clause = sql[sql.index(" SET ") : sql.index(" WHERE ")]
    assert set(re.findall(r"(\w+) =", set_clause)) == {
        "feedback_value",
        "feedback_comment",
        "feedback_updated_at",
    }, f"the vote MUST write the three feedback columns and nothing else: {set_clause}"


async def test_set_feedback_reports_the_persisted_state_or_none() -> None:
    """One row back -> the persisted state; zero rows -> ``None`` (the 404 signal)."""
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    conn = _RecordingConnection([[(_MESSAGE, "up", None)], []])
    repo = PostgresConversationRepository(conn)  # type: ignore[arg-type]

    recorded = await repo.set_feedback(
        _CONVERSATION, _MESSAGE, value="up", comment=None, readable=(_PROJECT,)
    )
    assert recorded is not None
    assert (recorded.message_id, recorded.value, recorded.comment) == (_MESSAGE, "up", None)
    assert conn.params[0] == {
        "conversation_id": _CONVERSATION,
        "message_id": _MESSAGE,
        "value": "up",
        "comment": None,
        "readable": [_PROJECT],
    }

    missing = await repo.set_feedback(
        _CONVERSATION, _MESSAGE, value=None, comment=None, readable=(_PROJECT,)
    )
    assert missing is None, "zero rows affected MUST be reported as None, never as a state"


async def test_get_own_detail_projects_the_vote_of_a_visible_turn_only() -> None:
    """D6: the page carries ``feedback_value``/``feedback_comment`` (already NULL on a
    hidden marker, by the SQL); the adapter builds ``TurnFeedback`` from them and
    ``None`` when there is no vote. ``feedback_updated_at`` is never read.
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )
    from mobeats_kb.ports.conversation_repository_port import TurnFeedback

    header = [(_CONVERSATION, "Onboarding", _A_DATETIME, "general", 3, 2)]
    page = [
        ("m3", 2, True, None, None, None, None, None, None, _A_DATETIME, None, None),
        ("m2", 1, False, "q2", "a2", 0.5, 0.5, [], None, _A_DATETIME, None, None),
        ("m1", 0, False, "q1", "a1", 0.5, 0.5, [], None, _A_DATETIME, "down", "why"),
    ]
    conn = _RecordingConnection([header, [], page])

    detail = await PostgresConversationRepository(conn).get_own_detail(  # type: ignore[arg-type]
        _CONVERSATION, 10, None, readable=()
    )

    assert detail is not None
    assert [turn.feedback for turn in detail.turns] == [
        TurnFeedback(value="down", comment="why"),
        None,
        None,
    ]


def test_list_turns_sql_nulls_the_vote_of_a_hidden_turn_in_sql() -> None:
    """D6 + D8: the two vote columns go through ``CASE WHEN v.visible`` like the
    rest of the content, and the vote's date is not projected at all."""
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        _LIST_TURNS_SQL,
    )

    sql = " ".join(str(_LIST_TURNS_SQL).split())
    for column in ("feedback_value", "feedback_comment"):
        assert f"CASE WHEN v.visible THEN {column} END AS {column}" in sql, sql
    assert "feedback_updated_at" not in sql, sql
