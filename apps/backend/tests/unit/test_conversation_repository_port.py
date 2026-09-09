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
from datetime import UTC, datetime

import pytest
from sqlalchemy import exc as sa_exc

from mobeats_kb.ports.conversation_repository_port import (
    ConversationDetail,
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


def test_conversation_repository_port_is_abstract_with_ten_methods() -> None:
    """Decision 8, plus `delete_own`, `share_as_copy` and `find_own_for_share`:
    exactly ten abstract async methods, no more, no fewer.

    Renamed from ``..._with_nine_methods`` (itself renamed from eight, and
    before that seven): no live requirement pins any older name — the only
    references are ARCHIVED apply-progress records of past runs — and leaving a
    factual count in the name that the body contradicts is the defect this test
    exists to prevent.
    """
    assert inspect.isabstract(ConversationRepositoryPort)
    assert set(ConversationRepositoryPort.__abstractmethods__) == _EXPECTED_METHODS, (
        "the port must declare exactly the seven methods of Decision 8, the "
        "hard-delete addition, S3b's share_as_copy and PR3c's find_own_for_share; got "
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


def test_conversation_list_item_exposes_exactly_the_eight_projection_fields() -> None:
    """Spec §Scenario: la proyección de listado expone exactamente ocho campos.

    Repointed from ``..._exposes_exactly_the_five_projection_fields``. The
    property is unchanged -- the projection is CLOSED, and a field appearing here
    is a contract decision rather than an accident -- but the closed set grew by
    three: ``scope_kind``, ``area_id`` and ``area_name``, the scope axis the
    per-row area label needs and which no client can reconstruct from anything
    else the API returns (``sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve``).

    ``collection_id`` is asserted ABSENT as well. The equality above already
    implies it; the second assertion still earns its place because it names the
    field a future reader is most likely to add "for symmetry", and its message
    says why symmetry is the wrong argument.
    """
    names = {f.name for f in dataclasses.fields(ConversationSummary)}
    assert names == {
        "id",
        "title",
        "updated_at",
        "message_count",
        "project_id",
        "scope_kind",
        "area_id",
        "area_name",
    }, f"ConversationSummary must expose exactly those eight fields, got {sorted(names)}"
    assert "collection_id" not in names, (
        "collection_id MUST NOT enter the listing projection: nothing in this cycle reads it "
        "there, and adding it for symmetry with project_id would be inert structure "
        "(conversation-persistence §proyecciones-frozen-angostas-...)"
    )


def test_conversation_projections_never_expose_owner_user_id_or_org_id() -> None:
    """Spec §Scenario: ninguna proyección expone owner_user_id ni org_id."""
    for projection in _ALL_PROJECTIONS:
        names = {f.name for f in dataclasses.fields(projection)}
        leaked = names & {"owner_user_id", "org_id"}
        assert not leaked, (
            f"{projection.__name__} exposes {sorted(leaked)} — an IdP subject identifies a "
            f"real person across systems and a tenant id is a fact the client must not "
            f"learn or echo back (Decision 8)"
        )


def test_conversation_projections_are_frozen() -> None:
    """Spec §Scenario: las proyecciones son inmutables."""
    instances = (
        ConversationRef(id="c1"),
        InsertedMessageRef(id="m1", turn_index=0),
        ConversationSummary(
            id="c1",
            title="t",
            updated_at=_A_DATETIME,
            message_count=1,
            project_id=None,
            scope_kind="general",
            area_id=None,
            area_name=None,
        ),
        _a_turn(),
        ConversationDetail(
            id="c1",
            title="t",
            updated_at=_A_DATETIME,
            scope_kind="general",
            area_id=None,
            turns=(_a_turn(),),
        ),
    )
    for instance in instances:
        with pytest.raises(dataclasses.FrozenInstanceError):
            instance.id = "mutated"  # type: ignore[misc]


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


def test_conversation_ref_carries_only_the_id() -> None:
    """Decision 8: a projection that has no field cannot filter it wrongly."""
    assert {f.name for f in dataclasses.fields(ConversationRef)} == {"id"}


# ---------------------------------------------------------------------------
# Local builders (kept at the bottom: they are scaffolding, not assertions)
# ---------------------------------------------------------------------------

_A_DATETIME = datetime(2026, 8, 20, 12, 0, tzinfo=UTC)


def _a_turn() -> ConversationTurn:
    return ConversationTurn(
        id="m1",
        turn_index=0,
        question="q",
        answer=None,
        confidence=None,
        retrieval_agreement=None,
        sources=[],
        usage=None,
        created_at=_A_DATETIME,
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
    from mobeats_kb.domain.value_objects.ids import CollectionId, ConversationId, OrgId
    from mobeats_kb.domain.value_objects.scope import ConversationScope

    return Conversation(
        id=ConversationId(_CONVERSATION),
        org_id=OrgId(_ORG),
        collection_id=CollectionId(_PROJECT),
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
    await repo.list_own(project_id=None, limit=20)
    await repo.get_own_detail(_CONVERSATION, 50, None)
    await repo.rename(_CONVERSATION, "New title")
    await repo.delete_own(_CONVERSATION)


def _canned_results() -> list[list[tuple[object, ...]]]:
    """One result set per statement, in the order ``_exercise_every_method`` issues them."""
    return [
        [(_CONVERSATION,)],  # find_own
        [(_CONVERSATION,)],  # insert_conversation RETURNING id::text
        [(_MESSAGE, 0)],  # insert_message RETURNING id::text, turn_index
        [(_CONVERSATION,)],  # touch RETURNING id::text
        # list_own — id, title, updated_at, message_count, project_id, scope_kind,
        # area_id, area_name (B2: LEFT JOIN areas widened the projection to 8).
        [(_CONVERSATION, "Onboarding", _A_DATETIME, 3, None, "general", None, None)],
        # get_own_detail header — id, title, updated_at, scope_kind, area_id.
        [(_CONVERSATION, "Onboarding", _A_DATETIME, "general", None)],
        [(_MESSAGE, 0, "q", "a", 0.5, 0.5, [], None, _A_DATETIME)],  # get_own_detail page
        # rename — same 8-column shape as list_own.
        [(_CONVERSATION, "New title", _A_DATETIME, 3, None, "general", None, None)],
        [("5000",)],  # delete_own: the lock_timeout bound (RESI-001)
        [(_CONVERSATION,)],  # delete_own: the FOR UPDATE gate matches
        [(1,), (1,), (1,)],  # delete_own: child DELETE, rowcount 3
        # delete_own: parent DELETE RETURNING id::text, scope_kind, area_id::text.
        # THREE columns since A3 moved the audit line off the path's project_id and
        # onto the row's own declared scope.
        [(_CONVERSATION, "general", None)],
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
    assert len(conn.statements) == 12, (
        f"expected 12 statements for the 8 methods (the detail read is header + page, "
        f"and delete_own is lock_timeout + gate + child + parent); "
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
    # §una-conversacion-general-aparece-en-el-listado-con-area_name-nulo`): the
    # ONLY join this statement may carry is the `LEFT JOIN areas` that resolves
    # `area_name`, and it MUST be LEFT — an INNER join would silently drop
    # every General conversation (`area_id IS NULL`) from the result instead of
    # merely leaving its label unset.
    assert "left join areas" in normalized, (
        f"expected a LEFT JOIN areas to resolve area_name. Got: {sql!r}"
    )
    assert "inner join" not in normalized, (
        f"the areas join MUST be LEFT, never INNER — an INNER join would drop every "
        f"General conversation (area_id IS NULL) from the listing. Got: {sql!r}"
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

    header = [(_CONVERSATION, "Onboarding", _A_DATETIME, "general", None)]
    turns = [("m1", 0, "q1", "a1", 0.5, 0.5, [], None, _A_DATETIME)]

    for cursor in (7, None):
        conn = _RecordingConnection([list(header), list(turns)])
        repo = PostgresConversationRepository(conn)  # type: ignore[arg-type]
        await repo.get_own_detail(_CONVERSATION, 5, cursor)

        page_params = conn.params[-1]
        assert isinstance(page_params, dict), f"expected a parameter mapping, got {page_params!r}"
        assert "before" in page_params, (
            f"'before' MUST be bound even when it is None; parameters were {page_params!r}"
        )
        assert page_params["before"] == cursor, (
            f"expected before={cursor!r} bound, got {page_params['before']!r}"
        )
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

    header = [(_CONVERSATION, "Onboarding", _A_DATETIME, "general", None)]
    turns_desc = [
        ("m3", 2, "q3", "a3", 0.5, 0.5, [], None, _A_DATETIME),
        ("m2", 1, "q2", "a2", 0.5, 0.5, [], None, _A_DATETIME),
        ("m1", 0, "q1", "a1", 0.5, 0.5, [], None, _A_DATETIME),
    ]
    conn = _RecordingConnection([header, turns_desc])
    repo = PostgresConversationRepository(conn)  # type: ignore[arg-type]

    detail = await repo.get_own_detail(_CONVERSATION, 3, None)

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

    detail = await repo.get_own_detail(_CONVERSATION, 50, None)

    assert detail is None
    assert len(conn.statements) == 1, (
        f"MUST NOT read the turn page once the header is invisible; issued {conn.statements!r}"
    )


async def test_get_own_detail_projects_the_conversations_own_scope_kind_and_area_id() -> None:
    """general-query-scope §el-scope-de-conversacion-es-un-valor-persistido.

    ``get_own_detail`` MUST read ``scope_kind``/``area_id`` off the header row
    it already queries, not default or hardcode them — the whole point of the
    widened projection is that a caller has a source for the conversation's
    OWN declared scope on this response. Two rows (area, general) rather than
    one: a hardcoded ``"general"`` default would pass a single-row test.
    """
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    area_id = "a1111111-1111-1111-1111-111111111111"
    area_header = [(_CONVERSATION, "Consulta de área", _A_DATETIME, "area", area_id)]
    conn = _RecordingConnection([area_header, []])
    repo = PostgresConversationRepository(conn)  # type: ignore[arg-type]
    detail = await repo.get_own_detail(_CONVERSATION, 50, None)
    assert detail is not None
    assert detail.scope_kind == "area", f"expected 'area', got {detail.scope_kind!r}"
    assert detail.area_id == area_id, f"expected {area_id!r}, got {detail.area_id!r}"

    general_header = [(_CONVERSATION, "Consulta general", _A_DATETIME, "general", None)]
    conn = _RecordingConnection([general_header, []])
    repo = PostgresConversationRepository(conn)  # type: ignore[arg-type]
    detail = await repo.get_own_detail(_CONVERSATION, 50, None)
    assert detail is not None
    assert detail.scope_kind == "general", f"expected 'general', got {detail.scope_kind!r}"
    assert detail.area_id is None, (
        f"a General conversation MUST project area_id as None, not omitted; got {detail.area_id!r}"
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
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    conn = _RecordingConnection([[("canonical-id-from-row",)]])
    repo = PostgresConversationRepository(conn)  # type: ignore[arg-type]

    ref = await repo.find_own(_CONVERSATION)

    assert ref is not None
    assert ref.id == "canonical-id-from-row", (
        f"the id MUST come from the matched row, never be echoed from the caller's string; got "
        f"{ref.id!r}"
    )


# ===========================================================================
# PR3c unidad 3.5 — the scope is a PERSISTED value, and the listing filter is
# OPTIONAL
#
# Spec: `general-query-scope` §el-scope-de-conversacion-es-un-valor-persistido
# Spec: `conversation-endpoints`
#   §listado-de-conversaciones-propias-por-persona-ordenado-por-actividad
# ===========================================================================

_AREA = "66666666-6666-6666-6666-666666666666"


def _a_scoped_conversation(scope: object, collection_id: object = None) -> object:
    from mobeats_kb.domain.entities.conversation import Conversation
    from mobeats_kb.domain.value_objects.ids import ConversationId, OrgId

    return Conversation(
        id=ConversationId(_CONVERSATION),
        org_id=OrgId(_ORG),
        collection_id=collection_id,  # type: ignore[arg-type]
        owner_user_id=_OWNER,
        title="Onboarding",
        created_at=_A_DATETIME,
        updated_at=_A_DATETIME,
        scope=scope,  # type: ignore[arg-type]
    )


async def test_the_conversation_insert_persists_the_scope_of_a_general_row() -> None:
    """A General conversation is written with ``scope_kind='general'`` and NO collection.

    Reading the scope back off ``collection_id IS NULL`` would be the absence
    ``general-query-scope`` forbids, so both halves are asserted: the scope
    columns carry the value, and ``collection_id`` binds to ``None`` rather
    than to an invented folder.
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
    assert "scope_kind" in statement and "area_id" in statement, (
        f"the INSERT MUST name both scope columns; got {statement!r}"
    )
    assert params["scope_kind"] == "general"
    assert params["area_id"] is None
    assert params["collection_id"] is None, (
        "/query MUST NOT invent a collection_id: an area spans N folders and picking "
        "one is the lying row ADR-040 rejected (design.md Addendum 2)"
    )


async def test_the_conversation_insert_persists_the_area_of_an_area_scoped_row() -> None:
    """Triangulation: the AREA form writes its area, and still no collection.

    Without this, an adapter that hard-coded ``'general'``/``None`` would pass
    the test above — the exact shape of a test that goes green for a reason
    other than its name.
    """
    from mobeats_kb.domain.value_objects.scope import ConversationScope
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    conn = _RecordingConnection([[(_CONVERSATION,)]])
    repo = PostgresConversationRepository(conn)  # type: ignore[arg-type]

    await repo.insert_conversation(_a_scoped_conversation(ConversationScope.area(_AREA)))

    params = conn.params[0]
    assert isinstance(params, dict)
    assert params["scope_kind"] == "area"
    assert params["area_id"] == _AREA
    assert params["collection_id"] is None


async def test_a_legacy_row_can_still_be_inserted_with_its_collection() -> None:
    """POSITIVE CONTROL: ``collection_id`` is LEGACY, not removed from the write path.

    ``_INSERT_CONVERSATION_SQL`` MUST keep binding whatever the entity carries.
    An adapter that hard-bound ``None`` would satisfy both tests above and would
    make the historical rows — whose populated ``collection_id`` is the only
    scope they ever declared, and the value the share guard reads — impossible
    to express.
    """
    from mobeats_kb.domain.value_objects.ids import CollectionId
    from mobeats_kb.domain.value_objects.scope import ConversationScope
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    conn = _RecordingConnection([[(_CONVERSATION,)]])
    repo = PostgresConversationRepository(conn)  # type: ignore[arg-type]

    await repo.insert_conversation(
        _a_scoped_conversation(ConversationScope.general(), collection_id=CollectionId(_PROJECT))
    )

    params = conn.params[0]
    assert isinstance(params, dict)
    assert params["collection_id"] == _PROJECT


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

    await repo.list_own(project_id=None, limit=20)

    params = conn.params[0]
    assert isinstance(params, dict)
    assert "collection_id" not in params, (
        f"the listing MUST NOT bind a collection filter -- A3.4 retires the axis instead of "
        f"passing None through it, because a bound None keeps the predicate alive in the "
        f"statement. Got: {params!r}"
    )
    assert set(params) == {"project_id", "limit"}, (
        f"the listing binds EXACTLY the personal-project filter and the limit; anything else "
        f"is an axis nobody decided on. Got: {params!r}"
    )
    assert params["limit"] == 20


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
    assert "collection_id" not in normalized, (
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

    await repo.list_own(project_id=None, limit=20)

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

    await repo.list_own(project_id=_PERSONAL_PROJECT, limit=20)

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
        assert set(params) == {"self", "project_id", "limit"}, (
            f"{owner.__name__}.list_own MUST take exactly the personal-project filter and the "
            f"limit; a collection parameter is the retired axis coming back. Got {set(params)!r}"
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
                    None,
                    None,
                ),
                (_OTHER_CONVERSATION, "Loose", _A_DATETIME, 0, None, "general", None, None),
            ]
        ]
    )
    repo = PostgresConversationRepository(conn)  # type: ignore[arg-type]

    rows = await repo.list_own(project_id=None, limit=20)

    assert [r.project_id for r in rows] == [_PERSONAL_PROJECT, None], (
        f"the grouped row MUST carry its project and the loose one MUST carry None; got "
        f"{[r.project_id for r in rows]!r}"
    )


async def test_rename_reads_the_project_id_off_the_renamed_row() -> None:
    """Same mutant, other route: the PATCH body is the same projection."""
    from mobeats_kb.infrastructure.persistence.postgres.conversation_repository import (
        PostgresConversationRepository,
    )

    conn = _RecordingConnection(
        [[(_CONVERSATION, "New title", _A_DATETIME, 2, _PERSONAL_PROJECT, "general", None, None)]]
    )
    repo = PostgresConversationRepository(conn)  # type: ignore[arg-type]

    summary = await repo.rename(_CONVERSATION, "New title")

    assert summary is not None
    assert summary.project_id == _PERSONAL_PROJECT, (
        f"the rename body MUST report the grouper the renamed row actually has; got "
        f"{summary.project_id!r}"
    )
