"""Unit tests for the conversation persistence wired into ``POST /query``.

Spec: `api-endpoints::post-query` (MODIFIED),
      `query-answering::router-composition-root-set-tenant-guc-antes-de-retrieval` (MODIFIED)
Design: Decision 1 (statement order), Decision 2 (the failed turn), Decision 3
        (write block), Decision 8 (`owner_user_id` never leaves the process)
Tasks: 6.3, 6.4, 6.5

WHY THIS FILE EXISTS AT ALL — IT IS NOT IN THE PLANNED LEDGER
-------------------------------------------------------------
The task list routes ALL of phase 6's behavioural verification into
``tests/integration/test_query_persists_turn.py``, which needs pgvector,
valkey, minio and opensearch. That would have left the single most dangerous
edit of this change — a live endpoint's ``return`` statement — with zero
locally executable evidence. Everything in this file runs with no Docker, and
it covers, with real observed RED:

  * the success path emits ``status="ok"`` TOGETHER WITH the two new ids (the
    trap: ``QueryResponse.status`` defaults to ``"not_implemented_until_b5"``,
    so a return path that forgets ``status`` answers 200 with a body claiming
    the endpoint is not implemented, and the model-level default test keeps
    passing because it never calls the handler);
  * both confidence fields keep being emitted;
  * the ORDER of the port calls relative to generation (Decision 1);
  * the failed-turn mechanism, by observing whether the transaction block was
    left CLEANLY (a COMMIT) or with an exception (a ROLLBACK) — see
    ``_TxnRecorder`` below;
  * that ``sqlalchemy.exc.DBAPIError`` is NOT swallowed;
  * that ``Action.READ`` survives and the resolve read takes no row lock.

WHAT IT DOES NOT PROVE, STATED SO NOBODY READS MORE INTO IT
-----------------------------------------------------------
The order asserted here is the order of PORT CALLS, not the order of SQL
statements on the wire. A repository that reordered its own statements
internally would still satisfy these tests. The statement-level proof is
``test_updated_at_touch_is_the_last_statement_of_the_query_transaction`` in
the integration file, with a ``before_cursor_execute`` listener; it is
unrunnable without Docker and is declared as such. Nor does anything here
prove that PostgreSQL accepts the SQL, that RLS hides another owner's row, or
that the parent row's lock window is short.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import sqlalchemy as sa
import sqlalchemy.exc as sa_exc

from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.application.use_cases.query_knowledge import Completed
from mobeats_kb.domain.value_objects.scope import ConversationScope as _PersistedScope
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.conversation_repository_port import (
    ConversationRef,
    InsertedMessageRef,
)

_ORG = "org-xyz"
_PROJECT = "proj-abc"
_OWNER_SUB = "auth0|the-asker"
_EXISTING_CONVERSATION = "11111111-1111-1111-1111-111111111111"
_DB_CONVERSATION_ID = "33333333-3333-3333-3333-333333333333"
_DB_MESSAGE_ID = "44444444-4444-4444-4444-444444444444"

# The four call names the write block and the resolve produce, plus the two
# transaction-boundary markers. Kept as constants so an assertion that mentions
# them cannot drift from what the recorder writes.
_FIND_OWN = "find_own"
_INSERT_CONVERSATION = "insert_conversation"
_INSERT_MESSAGE = "insert_message"
_TOUCH = "touch"
_LIST_HISTORY = "list_history"
_GENERATE = "uc.stream"
_GUC = "set_tenant_guc"
_TXN_EXIT_CLEAN = "txn_exit_clean"
_TXN_EXIT_ERROR = "txn_exit_error"


def _make_claims() -> Claims:
    return Claims(
        sub=_OWNER_SUB,
        org_id=_ORG,
        project_ids=(_PROJECT,),
        roles={_PROJECT: "viewer"},  # a viewer CAN query (D3) and therefore writes turns
        jti="jti-1",
        exp=9999999999,
    )


def _make_body(conversation_id: str | None = None, question: str = "what is a chord?") -> Any:
    """A real ``QueryRequest``, not a mock.

    Deliberate: a ``MagicMock`` body would make ``body.conversation_id`` a
    truthy mock and silently send every test down the append path.

    PR3c unidad 3.5: the body no longer carries a collection id. The SCOPE it
    declares is read by ``require_scope()`` from the raw request, not by the
    handler from this model, so the tests here inject the already-authorized
    scope through ``_call_handler`` instead.
    """
    from mobeats_kb.api.schemas.query import QueryRequest

    return QueryRequest(question=question, top_k=5, conversation_id=conversation_id)


class _RecordingRepo:
    """A ``ConversationRepositoryPort`` stand-in that records the calls it receives.

    Not derived from the ABC on purpose: it implements only the four methods
    ``/query`` may use, so if the handler ever reaches for ``list_own``,
    ``get_own_detail`` or ``rename`` the test fails with ``AttributeError``
    instead of silently passing.
    """

    def __init__(
        self,
        calls: list[str],
        *,
        find_own_result: ConversationRef | None = None,
        insert_message_error: BaseException | None = None,
    ) -> None:
        self.calls = calls
        self._find_own_result = find_own_result
        self._insert_message_error = insert_message_error
        self.inserted_conversations: list[Any] = []
        self.inserted_messages: list[Any] = []
        self.touched: list[str] = []

    async def find_own(self, conversation_id: str) -> ConversationRef | None:
        self.calls.append(_FIND_OWN)
        return self._find_own_result

    async def insert_conversation(self, conversation: Any) -> str:
        self.calls.append(_INSERT_CONVERSATION)
        self.inserted_conversations.append(conversation)
        return _DB_CONVERSATION_ID

    async def insert_message(self, message: Any) -> InsertedMessageRef:
        self.calls.append(_INSERT_MESSAGE)
        self.inserted_messages.append(message)
        if self._insert_message_error is not None:
            raise self._insert_message_error
        return InsertedMessageRef(id=_DB_MESSAGE_ID, turn_index=7)

    async def touch(self, conversation_id: str) -> bool:
        self.calls.append(_TOUCH)
        self.touched.append(conversation_id)
        return True

    async def list_history(
        self, conversation_id: str, limit: int, *, readable: tuple[str, ...]
    ) -> tuple[Any, ...]:
        # T0 of a follow-up reads the thread (streaming-e-hilo-de-conversacion D5).
        self.calls.append(_LIST_HISTORY)
        return ()


class _TxnRecorder:
    """Records HOW the ``session.begin()`` block was left, which is the whole point.

    ``async with session.begin():`` COMMITS when the block exits with no
    exception and ROLLS BACK when an exception propagates out of it. So
    "was the failed turn actually committed?" reduces to "did the block exit
    cleanly?", and that is observable here without a database:

      * ``txn_exit_clean``  -> the real session would have COMMITTED
      * ``txn_exit_error``  -> the real session would have ROLLED BACK

    A handler that re-raises the generation failure INSIDE the block produces
    ``txn_exit_error`` and the persisted failed turn is silently undone. That is
    exactly the defect Decision 2 exists to prevent, and it is what these
    assertions detect.
    """

    def __init__(self, calls: list[str]) -> None:
        self.calls = calls

    async def __aenter__(self) -> None:
        return None

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        self.calls.append(_TXN_EXIT_ERROR if exc_type is not None else _TXN_EXIT_CLEAN)
        return False  # never suppress — mirrors AsyncSessionTransaction


def _make_sm(calls: list[str], *, conn_holder: list[Any] | None = None) -> Any:
    """Build a sessionmaker mock whose transaction exit is recorded.

    `conn.execute` stays an `AsyncMock` even though PR3c unidad 3.5 retired the
    only statement the handler ran on it directly (the `SELECT 1 FROM
    collections` existence probe of step 6). It is what lets
    `test_the_handler_no_longer_probes_a_collection_row` assert ZERO awaits: a
    bare `MagicMock` would raise `TypeError` on the first `await` instead, which
    is a less specific failure than the count. `conn_holder` hands the same
    connection object back to that test.

    The history is worth keeping: this mock USED to be documented as inert
    -- "only ever handed to (patched) adapter constructors" -- and that comment
    is what let 18 tests here break silently when the probe was added.
    """
    conn = MagicMock()
    conn.execute = AsyncMock(return_value=MagicMock())
    if conn_holder is not None:
        conn_holder.append(conn)

    session = MagicMock()
    session.connection = AsyncMock(return_value=conn)
    session.begin = MagicMock(return_value=_TxnRecorder(calls))

    session_ctx = MagicMock()
    session_ctx.__aenter__ = AsyncMock(return_value=session)
    session_ctx.__aexit__ = AsyncMock(return_value=False)
    return MagicMock(return_value=session_ctx)


def _uc_result(
    answer: str | None = "a chord is three notes",
    confidence: float | None = 0.78,
) -> dict[str, Any]:
    return {
        "answer": answer,
        "sources": [{"source_url": "s1", "text": "..."}, {"source_url": "s2", "text": "..."}],
        "confidence": confidence,
        "is_valid": True,
        "usage": {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15, "cost_usd": 0.001},
    }


def _make_uc(
    calls: list[str], *, result: dict[str, Any], error: BaseException | None = None
) -> Any:
    """A use case whose ``stream()`` runs the pipeline as ONE step (T0/T1/T2, D4).

    The orchestrator consumes ``uc.stream(...)`` -- for ``/query`` too -- and
    keeps the ``Completed`` state. No ``Sources`` is yielded here, so T1 lasts
    until the end of the graph, exactly like the validator path.
    """

    async def _stream(**kwargs: Any) -> Any:
        calls.append(_GENERATE)
        if error is not None:
            raise error
        yield Completed(result)

    uc = MagicMock()
    uc.stream = _stream
    return uc


async def _call_handler(
    *,
    calls: list[str],
    body: Any,
    uc: Any,
    repo: _RecordingRepo,
    scope: Any = None,
    collection_ids: tuple[str, ...] = (_PROJECT,),
    sm: Any = None,
    profile: Any = None,
) -> Any:
    """Invoke the handler with every infrastructure edge patched out.

    PR3c unidad 3.5: the handler receives an ``AuthorizedScope`` -- identity AND
    authorized set -- instead of bare ``Claims``, because ``require_scope()`` is
    the only one of the four factories that hands the handler a VALUE. Building
    the real dataclass here (not a mock) is deliberate: a mock would make
    ``authorized.collection_ids`` a truthy ``MagicMock`` and every retrieval
    assertion below would pass without meaning anything.

    ``collection_ids`` defaults to the one-element set the old ``require()``
    path effectively authorized, so the pre-existing tests in this file keep
    exercising the same behaviour they always did.
    """
    from mobeats_kb.api.dependencies.rbac import AuthorizedScope
    from mobeats_kb.api.in_flight import InFlightTurns
    from mobeats_kb.api.routers.query import query_knowledge_base
    from mobeats_kb.domain.value_objects.scope import ConversationScope
    from mobeats_kb.ports.identity_port import AccessProfile

    async def _spy_guc(conn: Any, claims: Any) -> None:
        calls.append(_GUC)

    authorized = AuthorizedScope(
        claims=_make_claims(),
        scope=scope if scope is not None else ConversationScope.general(),
        collection_ids=collection_ids,
        # REQUIRED desde `ef7f623`, que expuso el AccessProfile resuelto para que un
        # router pueda gatear por permiso nombrado. Mismos `collection_ids` que el
        # `require_scope()` real entregaria: los dos salen de una sola resolucion.
        profile=profile if profile is not None else AccessProfile(collection_ids=collection_ids),
    )

    with (
        patch("mobeats_kb.api.query_turn.QueryKnowledgeUseCase", return_value=uc),
        patch("mobeats_kb.api.query_turn.PgVectorRetrievalAdapter"),
        patch("mobeats_kb.api.query_turn.PostgresSourceFormatReader"),
        patch("mobeats_kb.api.query_turn.PostgresConversationRepository", return_value=repo),
        patch("mobeats_kb.api.query_turn.set_tenant_guc", new=_spy_guc),
    ):
        return await query_knowledge_base(
            body=body,
            authorized=authorized,
            rbac=RbacService(),
            sm=sm if sm is not None else _make_sm(calls),
            llm=MagicMock(),
            fast_llm=MagicMock(),
            embedding=MagicMock(),
            search=MagicMock(),
            tuning_port=_FixedTuning(),
            in_flight=InFlightTurns(),
        )


class _FixedTuning:
    """``QueryTuningPort`` stand-in: the defaults, resolved once per request."""

    async def for_org(self, org_id: str) -> Any:
        from mobeats_kb.ports.query_tuning_port import QueryTuning

        return QueryTuning()


# ---------------------------------------------------------------------------
# The response contract — the `status="ok"` trap first
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_success_path_emits_status_ok_alongside_the_conversation_ids() -> None:
    """A 200 carries ``status="ok"`` AND both new ids, in the same response object.

    THE TRAP THIS TEST EXISTS FOR: ``QueryResponse.status`` defaults to
    ``"not_implemented_until_b5"`` and the handler is what overrides it. Adding
    two fields to that ``return`` is exactly the edit that drops a keyword
    argument, and dropping ``status`` produces a 200 whose body says the
    endpoint is not implemented. ``test_endpoint_schemas.py``'s default-shape
    test cannot see it: it constructs the MODEL, never the handler. Asserting
    ``status`` and the ids TOGETHER is what makes the omission loud.
    """
    calls: list[str] = []
    repo = _RecordingRepo(calls)
    uc = _make_uc(calls, result=_uc_result())

    response = await _call_handler(calls=calls, body=_make_body(), uc=uc, repo=repo)

    assert response.status == "ok", (
        f"the success path MUST emit status='ok'; got {response.status!r}. "
        f"'not_implemented_until_b5' here means the return dropped `status=`."
    )
    assert response.conversation_id == _DB_CONVERSATION_ID
    assert response.message_id == _DB_MESSAGE_ID


@pytest.mark.asyncio
async def test_success_path_still_emits_both_confidence_fields() -> None:
    """`confidence` AND `retrieval_agreement`, same value — deprecated is not gone.

    ``api/schemas/query.py`` documents the exact failure chain if ``confidence``
    stops being emitted (an already-open browser tab reads ``undefined``, the
    ``!== null`` guard passes, ``.toFixed(2)`` throws), and
    ``apps/frontend/tests/unit/ChatPanel.test.tsx`` pins it. This change touches
    the very ``return`` that emits both, so the pairing is re-asserted here.
    """
    calls: list[str] = []
    repo = _RecordingRepo(calls)
    uc = _make_uc(calls, result=_uc_result(confidence=0.78))

    response = await _call_handler(calls=calls, body=_make_body(), uc=uc, repo=repo)

    assert response.confidence == 0.78
    assert response.retrieval_agreement == 0.78


@pytest.mark.asyncio
async def test_post_query_returns_fragment_text_in_sources() -> None:
    """Each citation's ``text`` reaches the JSON body AND the persisted turn untouched.

    ``query-answering §las-citas-transportan-el-texto-que-vio-el-modelo-y-se-persisten-tal-cual``:
    the graph resolves with ``{source_url, chunk_index, text}`` and neither the
    response nor the written turn may project it back to the old two-key shape.
    """
    calls: list[str] = []
    repo = _RecordingRepo(calls)
    cited = {"source_url": "a.pdf", "chunk_index": 2, "text": "Do, Mi, Sol"}
    result = _uc_result()
    result["sources"] = [dict(cited)]
    uc = _make_uc(calls, result=result)

    response = await _call_handler(calls=calls, body=_make_body(), uc=uc, repo=repo)

    body = response.model_dump(mode="json")
    assert body["sources"] == [cited]
    assert body["sources"][0]["text"] == "Do, Mi, Sol"
    assert list(repo.inserted_messages[0].sources) == [cited]


@pytest.mark.asyncio
async def test_returned_ids_come_from_the_database_not_from_the_request() -> None:
    """RISK-001: the ids handed back are read out of the database, never echoed.

    The caller supplies a NON-CANONICAL spelling of an existing id; the response
    MUST carry the canonical ``id::text`` the repository returned instead.
    """
    calls: list[str] = []
    repo = _RecordingRepo(
        calls,
        find_own_result=ConversationRef(id=_DB_CONVERSATION_ID, scope=_PersistedScope.general()),
    )
    uc = _make_uc(calls, result=_uc_result())
    non_canonical = _EXISTING_CONVERSATION.replace("-", "").upper()

    response = await _call_handler(
        calls=calls, body=_make_body(conversation_id=non_canonical), uc=uc, repo=repo
    )

    assert response.conversation_id == _DB_CONVERSATION_ID
    assert response.conversation_id != non_canonical


# ---------------------------------------------------------------------------
# Decision 1 — the order
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_new_conversation_writes_after_generation_and_does_not_touch() -> None:
    """No ``conversation_id`` -> no T0 at all, and the writes are LAST, in T2.

    Since streaming-e-hilo-de-conversacion D4 the turn runs in short
    transactions: T1 (retrieval + generation) and T2 (writes), each arming the
    GUC first. Two properties in one order assertion:
      * ``insert_conversation``/``insert_message`` come AFTER ``uc.stream`` and
        in their own transaction: no writer transaction is ever open while the
        model generates, and writing the parent early would buy zero durability.
      * ``touch`` is NOT called: the INSERT already set ``updated_at`` to the
        transaction timestamp, so touching would rewrite an identical value and
        leave a dead tuple behind.
    """
    calls: list[str] = []
    repo = _RecordingRepo(calls)
    uc = _make_uc(calls, result=_uc_result())

    await _call_handler(calls=calls, body=_make_body(), uc=uc, repo=repo)

    assert calls == [
        _GUC,
        _GENERATE,
        _TXN_EXIT_CLEAN,  # T1
        _GUC,
        _INSERT_CONVERSATION,
        _INSERT_MESSAGE,
        _TXN_EXIT_CLEAN,  # T2
    ], f"unexpected sequence: {calls}"
    assert _FIND_OWN not in calls, "no conversation_id was sent — nothing to resolve"
    assert _TOUCH not in calls, (
        "a brand-new conversation was just inserted with updated_at = now(); "
        "touching it rewrites the same value and only produces a dead tuple"
    )


@pytest.mark.asyncio
async def test_existing_conversation_resolves_first_and_touches_last() -> None:
    """With a ``conversation_id``: resolve BEFORE generation, touch as the LAST call.

    ``find_own`` before ``uc.execute`` is what makes a 404 cheap — it fails
    before spending the LLM. ``touch`` last is Decision 3: it is the only
    statement that locks a row other sessions can see, so its lock lives until
    the immediately following COMMIT.
    """
    calls: list[str] = []
    repo = _RecordingRepo(
        calls,
        find_own_result=ConversationRef(id=_DB_CONVERSATION_ID, scope=_PersistedScope.general()),
    )
    uc = _make_uc(calls, result=_uc_result())

    await _call_handler(
        calls=calls, body=_make_body(conversation_id=_EXISTING_CONVERSATION), uc=uc, repo=repo
    )

    assert calls == [
        _GUC,
        _FIND_OWN,
        _LIST_HISTORY,
        _TXN_EXIT_CLEAN,  # T0: resolve, re-authorize, read the thread
        _GUC,
        _GENERATE,
        _TXN_EXIT_CLEAN,  # T1
        _GUC,
        _INSERT_MESSAGE,
        _TOUCH,
        _TXN_EXIT_CLEAN,  # T2: the touch is its LAST statement
    ], f"unexpected sequence: {calls}"
    assert _INSERT_CONVERSATION not in calls, "the conversation already existed"
    # PR3c: `touch` identifies the row by id alone. Asserting the id it was
    # given still matters — it MUST be the id the DATABASE returned, never the
    # one the request carried (RISK-001), which is what `_DB_CONVERSATION_ID`
    # differing from the request's id makes observable here.
    assert repo.touched == [_DB_CONVERSATION_ID]


@pytest.mark.asyncio
async def test_the_guc_is_set_before_any_conversation_sql() -> None:
    """`set_tenant_guc` precedes the FIRST repository call, on both paths.

    A read of ``conversations`` with the GUCs unset is a read without RLS: the
    policy compares against ``NULLIF(current_setting(...), '')``, so an unset
    GUC means the predicate is NULL and the row is invisible — fail-closed, but
    the resolve would then answer 404 for the caller's own conversation.
    """
    for conversation_id, first_repo_call in (
        (None, _INSERT_CONVERSATION),
        (_EXISTING_CONVERSATION, _FIND_OWN),
    ):
        calls: list[str] = []
        repo = _RecordingRepo(
            calls,
            find_own_result=ConversationRef(
                id=_DB_CONVERSATION_ID, scope=_PersistedScope.general()
            ),
        )
        uc = _make_uc(calls, result=_uc_result())

        await _call_handler(
            calls=calls, body=_make_body(conversation_id=conversation_id), uc=uc, repo=repo
        )

        assert calls.index(_GUC) < calls.index(first_repo_call), (
            f"set_tenant_guc must precede {first_repo_call}; got {calls}"
        )


# ---------------------------------------------------------------------------
# The invisible conversation — 404, cheap, and nothing written
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_invisible_conversation_returns_404_before_spending_generation() -> None:
    """``find_own`` -> ``None`` is a 404 raised BEFORE ``uc.execute`` and before any write.

    404 and not 403: "does not exist" and "belongs to somebody else" are
    indistinguishable through RLS, and a 403 would confirm the row exists,
    turning the endpoint into an existence oracle over other people's
    conversations.
    """
    from fastapi import HTTPException

    calls: list[str] = []
    repo = _RecordingRepo(calls, find_own_result=None)
    uc = _make_uc(calls, result=_uc_result())

    with pytest.raises(HTTPException) as exc_info:
        await _call_handler(
            calls=calls, body=_make_body(conversation_id=_EXISTING_CONVERSATION), uc=uc, repo=repo
        )

    assert exc_info.value.status_code == 404, (
        f"an invisible conversation MUST be 404, not {exc_info.value.status_code} — "
        f"a 403 would confirm the row exists"
    )
    assert _GENERATE not in calls, f"the 404 MUST land before generation is paid for; got {calls}"
    assert _INSERT_CONVERSATION not in calls
    assert _INSERT_MESSAGE not in calls
    assert _TOUCH not in calls
    assert calls[-1] == _TXN_EXIT_ERROR, (
        "the 404 must leave the transaction with an exception, i.e. a ROLLBACK, "
        f"so nothing can be written; got {calls}"
    )


# ---------------------------------------------------------------------------
# The phantom scope -- 403, before any spend, and now EARLIER than step 6 was
#
# `test_a_project_that_no_longer_exists_is_a_403_before_generation` lived here
# and is RETIRED WITH THE STEP IT COVERED, not lost. The property it asserted
# -- an unreachable scope costs neither a search nor a generation token -- is
# repointed to `test_phantom_area_id_rejected_before_retrieval_and_llm`
# (`tests/integration/test_query_endpoint.py`), with the SAME instrument (an
# `LLMPort` that raises on invocation plus a `semantic_search` spy).
#
# The guard moved EARLIER and to a stronger instrument. Step 6 ran inside
# `session.begin()`; `require_scope()` is a FastAPI dependency, so it refuses
# before the handler opens the session at all. And the defect class closes BY
# DERIVATION rather than by a later check: `AccessProfile` is resolved against
# the database on every request, so an id that is not a row cannot enter the
# authorized set. The probe existed only because the old axis came from the
# TOKEN, which can name a deleted row.
#
# There is no unit-level twin because there is no branch left in the handler to
# exercise: the refusal is the dependency's, and its own unit coverage lives in
# `tests/unit/test_require_dependency.py`.
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Decision 2 — the failed turn
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_hard_generation_failure_persists_a_null_answer_turn_then_re_raises() -> None:
    """The subtlest guarantee in this change, asserted in three parts.

    A hard failure of the LLM/embedding/search adapter MUST:
      1. still write the turn, with ``answer = NULL``;
      2. leave the transaction block CLEANLY, so the real session COMMITS —
         re-raising inside the block would ROLLBACK and undo the very row the
         requirement asks for, silently;
      3. re-raise AFTER that exit, so the HTTP response is an error and not a
         200 shaped like a success.

    ``_TXN_EXIT_CLEAN`` in the recorded sequence is what proves (2): it is
    emitted only when ``__aexit__`` receives no exception, which is precisely
    the condition under which ``AsyncSessionTransaction`` commits.
    """
    calls: list[str] = []
    repo = _RecordingRepo(calls)
    boom = RuntimeError("the model adapter exploded")
    uc = _make_uc(calls, result=_uc_result(), error=boom)

    with pytest.raises(RuntimeError) as exc_info:
        await _call_handler(calls=calls, body=_make_body(), uc=uc, repo=repo)

    assert exc_info.value is boom, "the ORIGINAL failure must reach the client, not a substitute"
    assert calls == [
        _GUC,
        _GENERATE,
        _TXN_EXIT_ERROR,  # T1 rolls back: it only read
        _GUC,
        _INSERT_CONVERSATION,
        _INSERT_MESSAGE,
        _TXN_EXIT_CLEAN,  # T2 COMMITS the failed turn; the failure is re-raised after
    ], f"the failed turn must be written and T2 left cleanly; got {calls}"

    assert len(repo.inserted_messages) == 1
    persisted = repo.inserted_messages[0]
    assert persisted.answer is None, "a failed turn is persisted with answer = NULL"
    assert persisted.confidence is None
    assert persisted.retrieval_agreement is None
    assert persisted.sources == ()
    assert persisted.question == "what is a chord?", (
        "the question is what makes the failed turn retriable — it must survive"
    )


@pytest.mark.asyncio
async def test_a_database_error_is_not_swallowed_and_no_turn_is_attempted() -> None:
    """``DBAPIError`` is EXCLUDED from the failed-turn ``except``, deliberately.

    After a failed statement asyncpg leaves the transaction ABORTED, so a
    subsequent INSERT raises ``InFailedSQLTransaction`` (25P02). This repo
    documents that exact mechanic in ``application/services/failure_codes.py``
    (the ``failure_code`` comment). Catching it here would turn a guaranteed 25P02
    into a 500 with a confusing traceback while pretending to cover a case it
    cannot cover. On a database error the turn is LOST — declared, not hidden.
    """
    calls: list[str] = []
    repo = _RecordingRepo(calls)
    db_error = sa_exc.DBAPIError("SELECT 1", {}, Exception("connection reset"))
    uc = _make_uc(calls, result=_uc_result(), error=db_error)

    with pytest.raises(sa_exc.DBAPIError):
        await _call_handler(calls=calls, body=_make_body(), uc=uc, repo=repo)

    assert _INSERT_CONVERSATION not in calls, (
        "after a DBAPIError the transaction is aborted; attempting the write would "
        "raise InFailedSQLTransaction and bury the real cause"
    )
    assert _INSERT_MESSAGE not in calls
    assert calls[-1] == _TXN_EXIT_ERROR, (
        f"a database error must ROLL the transaction back, not commit it; got {calls}"
    )


@pytest.mark.asyncio
async def test_a_dbapi_subclass_is_excluded_too_not_just_the_base() -> None:
    """Triangulation: the exclusion is by TYPE HIERARCHY, not by exact class.

    ``IntegrityError`` is the subclass an ``INSERT`` actually raises. If the
    ``except`` were written against the exact ``DBAPIError`` class, this would
    be swallowed and the handler would try a second INSERT on an aborted
    transaction.
    """
    calls: list[str] = []
    repo = _RecordingRepo(calls)
    integrity = sa_exc.IntegrityError("INSERT ...", {}, Exception("duplicate key"))
    uc = _make_uc(calls, result=_uc_result(), error=integrity)

    with pytest.raises(sa_exc.IntegrityError):
        await _call_handler(calls=calls, body=_make_body(), uc=uc, repo=repo)

    assert _INSERT_MESSAGE not in calls
    assert calls[-1] == _TXN_EXIT_ERROR


@pytest.mark.asyncio
async def test_a_write_failure_is_never_reported_as_a_saved_200() -> None:
    """If the turn cannot be persisted, there is no 200 with ids in it.

    The write failure propagates, the block is left with an exception (a
    ROLLBACK), and no ``QueryResponse`` is produced at all — which is stronger
    than "a response without ids".
    """
    calls: list[str] = []
    write_failure = sa_exc.IntegrityError("INSERT ...", {}, Exception("WITH CHECK violated"))
    repo = _RecordingRepo(calls, insert_message_error=write_failure)
    uc = _make_uc(calls, result=_uc_result())

    with pytest.raises(sa_exc.IntegrityError):
        await _call_handler(calls=calls, body=_make_body(), uc=uc, repo=repo)

    assert calls[-1] == _TXN_EXIT_ERROR, f"a failed write must roll back; got {calls}"


@pytest.mark.asyncio
async def test_a_soft_failure_answer_none_is_an_ordinary_200() -> None:
    """``answer = None`` from the graph is NOT the hard-failure path.

    The aggregate-guard refusal and the "no answer produced" path already
    return 200 with ``answer: null``. That row is written with a null answer for
    the same reason, but the response is a normal success and no exception is
    re-raised — which is what makes the nullable column load-bearing rather
    than defensive.
    """
    calls: list[str] = []
    repo = _RecordingRepo(calls)
    uc = _make_uc(calls, result=_uc_result(answer=None, confidence=None))

    response = await _call_handler(calls=calls, body=_make_body(), uc=uc, repo=repo)

    assert response.status == "ok"
    assert response.answer is None
    assert response.conversation_id == _DB_CONVERSATION_ID
    assert response.message_id == _DB_MESSAGE_ID
    assert calls[-1] == _TXN_EXIT_CLEAN


# ---------------------------------------------------------------------------
# What gets written — identity comes from the claims, never from the body
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_the_written_rows_take_org_and_owner_from_the_claims() -> None:
    """`org_id` from the JWT and `owner_user_id` from ``claims.sub``, never from the body.

    ``owner_user_id`` is one half of the RLS predicate: a row whose ``owner_user_id``
    came from client input would be a row the client chose the visibility of.
    ``WITH CHECK`` would refuse it in PostgreSQL, but the value must never be
    client-controlled in the first place.
    """
    calls: list[str] = []
    repo = _RecordingRepo(calls)
    uc = _make_uc(calls, result=_uc_result())

    await _call_handler(calls=calls, body=_make_body(), uc=uc, repo=repo)

    conversation = repo.inserted_conversations[0]
    assert str(conversation.org_id) == _ORG
    assert conversation.owner_user_id == _OWNER_SUB
    # The third assertion here used to be `str(project_id) == _PROJECT`, i.e.
    # "the collection came from the body". PR3c unidad 3.5 removed that field
    # from the body, so the assertion is repointed to the property that is now
    # true and load-bearing: the row claims NO collection. It is not dropped —
    # "where did this column's value come from" is exactly what this test is
    # about, and "from nowhere, on purpose" is an answer worth pinning.
    # Since unit 2.6 the entity has no `collection_id` FIELD at all.
    assert not hasattr(conversation, "collection_id")

    message = repo.inserted_messages[0]
    assert str(message.org_id) == _ORG
    assert message.owner_user_id == _OWNER_SUB
    assert str(message.conversation_id) == _DB_CONVERSATION_ID, (
        "the turn must hang off the id the DATABASE returned, so parent and child "
        "cannot disagree about the spelling the three-column FK compares"
    )


@pytest.mark.asyncio
async def test_a_new_conversation_is_titled_from_the_question_without_an_llm() -> None:
    """The title is ``derive_title(question)`` — a pure function, no second model call."""
    from mobeats_kb.application.services.conversation_title import derive_title

    calls: list[str] = []
    repo = _RecordingRepo(calls)
    uc = _make_uc(calls, result=_uc_result())
    question = "How do I reconcile the ledger for the third quarter?"

    await _call_handler(calls=calls, body=_make_body(question=question), uc=uc, repo=repo)

    assert repo.inserted_conversations[0].title == derive_title(question)


@pytest.mark.asyncio
async def test_a_blank_question_still_produces_a_non_empty_title() -> None:
    """Reachable, not hypothetical: ``question`` has no ``min_length``.

    ``title text NOT NULL`` plus the rename schema's 1-character floor mean an
    empty derived title would produce a row the endpoint itself could not
    rename. The fallback constant is what keeps that from happening.
    """
    from mobeats_kb.application.services.conversation_title import (
        CONVERSATION_TITLE_FALLBACK,
    )

    calls: list[str] = []
    repo = _RecordingRepo(calls)
    uc = _make_uc(calls, result=_uc_result())

    await _call_handler(calls=calls, body=_make_body(question="   "), uc=uc, repo=repo)

    assert repo.inserted_conversations[0].title == CONVERSATION_TITLE_FALLBACK


@pytest.mark.asyncio
async def test_the_persisted_turn_carries_both_confidence_fields_and_the_sources() -> None:
    """What is stored is what the owner already saw — the read path re-emits it verbatim."""
    calls: list[str] = []
    repo = _RecordingRepo(calls)
    result = _uc_result(confidence=0.62)
    uc = _make_uc(calls, result=result)

    await _call_handler(calls=calls, body=_make_body(), uc=uc, repo=repo)

    message = repo.inserted_messages[0]
    assert message.answer == "a chord is three notes"
    assert message.confidence == 0.62
    assert message.retrieval_agreement == 0.62, "both fields carry the identical value"
    assert message.sources == tuple(result["sources"])
    assert message.usage == result["usage"]


# ---------------------------------------------------------------------------
# The span (task 6.5) lives NEXT DOOR, on purpose
# ---------------------------------------------------------------------------
# `conversation.id` / `conversation.created` / `conversation.turn_index`, the
# survival of the four pre-existing `rag.pipeline` attributes, and the
# prohibition on `owner_user_id` reaching a span are asserted in
# `tests/unit/observability/test_pipeline_span.py`. The `span_exporter` fixture
# they need resets OTel's global `_TRACER_PROVIDER` and its set-once flag; that
# fixture belongs to `tests/unit/observability/conftest.py` and copying it into a
# second directory would mean two places mutating the same process-wide OTel
# state. One owner for that fixture, and the span assertions go where it lives.

# ---------------------------------------------------------------------------
# Static guards — cheap, and they catch a class of regression a mock cannot
# ---------------------------------------------------------------------------


def test_the_router_still_demands_no_named_permission() -> None:
    """D3: ``POST /query`` no exige NINGUN permiso nombrado, aunque escriba.

    La fila que escribe es el turno propio del que pregunta — un efecto de una
    accion que ya esta autorizado a hacer. Exigirle una capacidad de escritura
    dejaria sin poder consultar a un sujeto que solo puede leer, una regresion
    de producto real. La frontera de escritura es RLS sobre ``owner_user_id``,
    no un eje de capacidad.

    PR2b: el argumento sobrevive intacto y solo cambia su vocabulario. Antes se
    escribia ``require(Action.READ)`` —el tier mas bajo de una escalera— y ahora
    ``require()`` sin permiso, que es la ausencia del eje.
    """
    import inspect

    from mobeats_kb.api.routers import query as query_router

    source = inspect.getsource(query_router.query_knowledge_base)
    assert "Depends(require_scope())" in source, (
        "POST /query MUST demand no named permission (D3). Any capability would "
        "leave a read-only subject unable to query, which its scenario forbids. "
        "PR3c unidad 3.5 moved the factory from require() to require_scope(); the "
        "ABSENCE of a named permission is what this test is about and it survives."
    )
    # Matcheado como la EXPRESION exacta de la dependencia, no como palabra
    # suelta: el docstring tiene permitido DISCUTIR la alternativa rechazada.
    # El patron con parentesis-y-comilla cubre CUALQUIER permiso nombrado de una
    # sola vez, en vez de enumerar los 11 y quedar ciego ante el 12.o.
    assert 'Depends(require_scope("' not in source, (
        "POST /query MUST NOT be gated on any named permission"
    )
    assert 'Depends(require("' not in source
    assert "require_admin_subject()" not in source


def test_the_resolve_read_does_not_lock_the_parent_row() -> None:
    """No ``FOR UPDATE`` anywhere in the resolve statement.

    A row lock taken at resolve time would be held for the whole 5-30 s
    generation that follows, blocking a concurrent title PATCH on the same row
    — and it protects nothing: ``turn_index`` is computed in SQL and its
    uniqueness is enforced by a constraint, so there is no
    read-modify-write here.
    """
    from mobeats_kb.infrastructure.persistence.postgres import conversation_repository

    statement = str(conversation_repository._FIND_OWN_CONVERSATION_SQL)
    assert "FOR UPDATE" not in statement.upper(), (
        f"the resolve read MUST NOT lock the parent row; got: {statement}"
    )
    assert isinstance(
        conversation_repository._FIND_OWN_CONVERSATION_SQL, sa.sql.elements.TextClause
    )


def test_the_turn_index_aggregate_is_still_in_the_insert() -> None:
    """The aggregate is what makes the ``INSERT ... SELECT`` yield exactly one row.

    Without ``COALESCE(MAX(m.turn_index) + 1, 0)`` the source SELECT returns
    zero rows for a brand-new conversation, the INSERT becomes a SILENT no-op,
    and ``/query`` answers 200 with an empty ``message_id`` and no stored turn.
    Re-asserted from the ``/query`` side because this is the path that reaches
    it first, and because ``insert_message``'s empty-RETURNING guard is only the
    second half of the pair.
    """
    from mobeats_kb.infrastructure.persistence.postgres import conversation_repository

    statement = str(conversation_repository._INSERT_MESSAGE_SQL)
    assert "COALESCE(MAX(m.turn_index) + 1, 0)" in statement, (
        f"the turn number MUST come from the aggregate; got: {statement}"
    )


# ---------------------------------------------------------------------------
# The 409 the port promises — a gap the phase-6 task list does not assign
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_turn_index_conflict_is_a_409_and_not_a_500() -> None:
    """A double submit is a 409, because a double click should not page anyone.

    ``ConversationTurnConflictError``'s own docstring (design Decision 8) says
    it is "translated in the adapter and mapped to 409 BY THE ROUTER, exactly as
    ``source_repository.py`` translates 55P03 into ``SourceLockTimeoutError``".
    ``POST /query`` is the ONLY caller of ``insert_message`` — the conversations
    router never writes turns — so if this handler does not map it, nothing does
    and the documented 409 is a 500 with a traceback.

    WHAT THIS TEST COVERS AND WHAT IT CANNOT: the MAPPING, deterministically.
    The RACE that produces the conflict is not reproducible in series — with
    ``COALESCE(MAX + 1, 0)``, claiming index N makes ``MAX`` equal N so ``MAX +
    1`` is free again — and it is declared uncovered in the integration file
    rather than faked with two connections and a sleep. Same split the earlier
    phases settled on for the SQLSTATE translation.
    """
    from fastapi import HTTPException

    from mobeats_kb.ports.conversation_repository_port import (
        ConversationTurnConflictError,
    )

    calls: list[str] = []
    conflict = ConversationTurnConflictError("two submits computed the same turn_index")
    repo = _RecordingRepo(calls, insert_message_error=conflict)
    uc = _make_uc(calls, result=_uc_result())

    with pytest.raises(HTTPException) as exc_info:
        await _call_handler(calls=calls, body=_make_body(), uc=uc, repo=repo)

    assert exc_info.value.status_code == 409, (
        f"a turn_index conflict MUST be 409, not {exc_info.value.status_code} — "
        f"an unmapped conflict reaches the client as a 500 with a traceback"
    )
    assert calls[-1] == _TXN_EXIT_ERROR, (
        "the conflicting submit MUST roll back: it wrote nothing the caller can "
        f"observe, so no partial conversation may survive. Got {calls}"
    )


# ---------------------------------------------------------------------------
# conversation-hard-delete, U4 — the 410 the design creates alongside the 409
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_conflict_and_gone_are_distinguishable() -> None:
    """spec §Scenario: 409 y 410 son distinguibles en el mismo endpoint.

    A ``turn_index`` double submit (``ConversationTurnConflictError``) is
    RETRYABLE and stays mapped inline, exactly like the test above. A
    conversation hard-deleted mid-generation
    (``ConversationVanishedError`` — SQLSTATE 23503 on the composite FK) is
    TERMINAL and design D3 is explicit the two MUST NOT collapse into one
    status: retrying a 410 can never succeed, retrying a 409 can.

    WHAT THIS TEST PROVES AND WHAT IT DOES NOT. It proves the router does
    NOT catch ``ConversationVanishedError`` inline (unlike
    ``ConversationTurnConflictError`` above) — the exception propagates raw
    out of the handler, exactly as ``DuplicateSourceNameError`` /
    ``StaleOverwriteConflictError`` already do from the sources router
    (``api/error_handlers.py``). It deliberately does NOT prove the two
    responses carry different ``problem+json`` ``type`` values: that needs a
    REAL FastAPI exception-handler dispatch, which a direct function call
    (this file's whole technique — see the module docstring) bypasses by
    construction. That half of the scenario is
    ``test_conversation_vanished_error_maps_to_410_with_a_type_distinct_from_409``
    in ``tests/unit/test_rfc7807_handlers.py``, against the REAL registered
    handler.
    """
    from fastapi import HTTPException

    from mobeats_kb.ports.conversation_repository_port import (
        ConversationTurnConflictError,
        ConversationVanishedError,
    )

    # Half 1 — the turn_index conflict, same mapping as the test above.
    calls_conflict: list[str] = []
    conflict = ConversationTurnConflictError("two submits computed the same turn_index")
    repo_conflict = _RecordingRepo(calls_conflict, insert_message_error=conflict)
    uc_conflict = _make_uc(calls_conflict, result=_uc_result())

    with pytest.raises(HTTPException) as conflict_info:
        await _call_handler(
            calls=calls_conflict, body=_make_body(), uc=uc_conflict, repo=repo_conflict
        )
    assert conflict_info.value.status_code == 409

    # Half 2 — the parent vanished mid-generation. The router MUST NOT swallow
    # or re-wrap it: it propagates raw, for the app-level handler to map to
    # 410 (see the cross-referenced test above for the actual HTTP mapping).
    calls_gone: list[str] = []
    vanished = ConversationVanishedError(
        "the parent conversation was hard-deleted before the turn INSERT"
    )
    repo_gone = _RecordingRepo(calls_gone, insert_message_error=vanished)
    uc_gone = _make_uc(calls_gone, result=_uc_result())

    with pytest.raises(ConversationVanishedError):
        await _call_handler(calls=calls_gone, body=_make_body(), uc=uc_gone, repo=repo_gone)

    assert calls_gone[-1] == _TXN_EXIT_ERROR, (
        "a vanished parent MUST roll back too: nothing the caller can observe may "
        f"survive a turn that could never be written. Got {calls_gone}"
    )

    # The two failure MODES are distinguishable at the exception-type level,
    # which is what lets the router route them to different statuses at all.
    assert type(conflict) is not type(vanished)


def test_openapi_documents_410_gone_on_post_query() -> None:
    """spec §Scenario: OpenAPI documenta el 410 de POST /query.

    410 MUST be documented alongside the existing 409, with a description
    that names its terminality — a client generator reading only the schema
    must be able to tell the two apart before ever making the call.
    """
    from mobeats_kb.api.main import app

    responses = app.openapi()["paths"]["/query"]["post"]["responses"]
    assert "410" in responses, (
        f"POST /query does not document 410; it documents {sorted(responses)!r}"
    )
    assert "409" in responses, (
        "the existing 409 (turn_index double submit) MUST still be documented "
        f"alongside the new 410; it documents {sorted(responses)!r}"
    )
    description = responses["410"].get("description", "")
    assert "terminal" in description.lower() or "not retry" in description.lower(), (
        f"the 410 description MUST say it is terminal (never retry); got {description!r}"
    )


def test_query_router_does_not_catch_conversation_vanished_inline() -> None:
    """RISK-001: the 410 depends on the turn's code NOT catching this exception.

    The name is kept (it is cited by the conversation-hard-delete spec), but the
    scan follows the code: since streaming-e-hilo-de-conversacion the turn is
    persisted by ``api/query_turn.py`` (T2, ``QueryTurn._persist``), not by the
    router, so the guard scans BOTH files. Scanning only ``routers/query.py`` had
    gone blind: an inline except added to ``query_turn.py`` passed it
    (READABILITY-001, proven by mutation).

    The terminal-410 contract is delivered by a GLOBAL handler, not by an inline
    ``except`` in the router. That makes the contract depend on an ABSENCE, and an
    absence is exactly what no behavioural test notices when it stops holding: an
    inline ``except ConversationVanishedError: raise HTTPException(410, ...)``
    would still answer 410 while silently forcing ``type="about:blank"``, which
    collapses the 409/410 distinction the spec requires and which a client uses to
    decide whether to retry.

    The 4R risk lens found that the two halves of this contract were each proven
    separately -- the DB mechanism against the repository, the handler against a
    fixture app -- and never joined against the real router. This guard closes the
    first of the two regression windows it named. Source inspection is the right
    instrument here for the same reason it is used by the destructive-route guard
    and the text-field guard in this suite: the property is the absence of code,
    which nothing can observe at runtime.
    """
    api = Path(__file__).resolve().parents[2] / "src" / "mobeats_kb" / "api"
    turn_owner = api / "query_turn.py"
    assert "insert_message" in turn_owner.read_text(encoding="utf-8"), (
        "query_turn.py no longer persists the turn: re-target this guard to whoever does"
    )
    for path in (turn_owner, api / "routers" / "query.py"):
        source = path.read_text(encoding="utf-8")
        assert "except ConversationVanishedError" not in source, (
            f"{path.name} catches ConversationVanishedError inline. The 410 MUST reach "
            "the dedicated handler registered by register_exception_handlers, or its "
            "RFC 7807 `type` collapses to about:blank and becomes indistinguishable "
            "from the 409."
        )


def test_real_app_registers_the_conversation_vanished_handler() -> None:
    """RISK-001, second window: the global registration must reach the REAL app.

    ``test_conversation_vanished_error_maps_to_410_with_a_type_distinct_from_409``
    proves the handler behaves correctly, but it proves it on a throwaway fixture
    app. If the registration were dropped from, or misordered in, the real app's
    startup, that test would stay green while POST /query answered a generic 500.
    """
    from mobeats_kb.api.main import app
    from mobeats_kb.ports.conversation_repository_port import ConversationVanishedError

    assert ConversationVanishedError in app.exception_handlers, (
        "the real app does not register a handler for ConversationVanishedError; "
        f"it registers {sorted(str(k) for k in app.exception_handlers)!r}"
    )


# ---------------------------------------------------------------------------
# PR3c unidad 3.5 -- `/query` authorizes by SCOPE, and the scope is persisted
#
# Spec: `query-answering`
#   §router-composition-root-set-tenant-guc-antes-de-retrieval (MODIFIED)
# Spec: `general-query-scope`
#   §la-autorizacion-de-scope-es-explicita-y-fail-closed
# ---------------------------------------------------------------------------


def test_the_router_authorizes_with_require_scope_and_not_with_require() -> None:
    """Step 1 is ``require_scope()``, and ``require()`` MUST NOT survive on this route.

    Asserted by INTROSPECTION of the live route rather than by reading the
    source: the property is "this endpoint's authorization decision is the scope
    one", and a grep over the module would also match a comment. Both
    directions matter -- leaving ``require()`` in place would keep resolving a
    scalar collection id from the body, which is the exact axis this unit
    separates.
    """
    from fastapi.routing import APIRoute

    from mobeats_kb.api.main import app

    route = next(
        r
        for r in app.routes
        if isinstance(r, APIRoute) and r.path == "/query" and "POST" in r.methods
    )
    qualnames = [
        getattr(d.call, "__qualname__", "") for d in route.dependant.dependencies if d.call
    ]

    assert any(q.startswith("require_scope.") for q in qualnames), (
        f"POST /query MUST authorize with require_scope(); dependencies were {qualnames!r}"
    )
    assert not any(q.startswith("require.") for q in qualnames), (
        "POST /query MUST NOT keep require(): it resolves a scalar collection id from "
        f"the body, which is the axis 3.5 retires. Dependencies were {qualnames!r}"
    )


def test_the_request_body_no_longer_carries_a_collection_id() -> None:
    """``QueryRequest`` MUST NOT keep ``project_id``, and MUST declare its scope.

    A field that no longer authorizes anything but still looks like it does is
    worse than a removed one: a client would keep sending it and would silently
    get a scope it did not ask for. ``query-answering`` states it as a MUST --
    *"el endpoint MUST NOT tomar ninguna decision de autorizacion ni de filtrado
    de retrieval a partir de un identificador de coleccion escalar del body"*.
    """
    from mobeats_kb.api.schemas.query import QueryRequest

    fields = QueryRequest.model_fields

    assert "project_id" not in fields, (
        "project_id MUST be gone from the body: it stopped being the authorization "
        "axis and stopped filtering the retrieval, so keeping it would be a field "
        "that lies about what it does"
    )
    assert "scope_kind" in fields and "entries" in fields, (
        f"the body MUST be able to declare its scope; got {sorted(fields)!r}"
    )


@pytest.mark.asyncio
async def test_the_retrieval_set_is_the_one_the_dependency_authorized() -> None:
    """The handler filters retrieval by ``AuthorizedScope.collection_ids``, verbatim.

    NOT re-derived from the profile. The comment this replaces already argued
    why: deriving the set in the handler *"seria autorizar por alcance ahi, que
    es exactamente el eje que este cambio separa"*. With the decision and the
    set coming out of the same call, the two cannot disagree.
    """
    calls: list[str] = []
    seen: dict[str, Any] = {}

    async def _stream(**kwargs: Any) -> Any:
        calls.append(_GENERATE)
        seen.update(kwargs)
        yield Completed(_uc_result())

    uc = MagicMock()
    uc.stream = _stream
    authorized_set = ("col-1", "col-2", "col-3")

    await _call_handler(
        calls=calls,
        body=_make_body(),
        uc=uc,
        repo=_RecordingRepo(calls),
        collection_ids=authorized_set,
    )

    assert seen["collection_ids"] == authorized_set, (
        "the retrieval MUST be filtered by exactly the set require_scope() returned; "
        f"got {seen.get('collection_ids')!r}"
    )


@pytest.mark.asyncio
async def test_an_authorized_but_empty_set_means_zero_chunks_never_no_filter() -> None:
    """An empty authorized set is passed THROUGH, not treated as "unfiltered".

    ``general-query-scope`` §general-con-conjunto-vacio... makes the empty set a
    legitimate scope that answers 200 with 0 chunks. The failure mode this
    catches is the opposite of a 403: a handler that read the empty tuple as
    falsy and omitted the filter would return EVERY chunk in the organization.
    """
    calls: list[str] = []
    seen: dict[str, Any] = {}

    async def _stream(**kwargs: Any) -> Any:
        calls.append(_GENERATE)
        seen.update(kwargs)
        yield Completed(_uc_result(answer=None, confidence=0.0))

    uc = MagicMock()
    uc.stream = _stream

    response = await _call_handler(
        calls=calls, body=_make_body(), uc=uc, repo=_RecordingRepo(calls), collection_ids=()
    )

    assert seen["collection_ids"] == (), (
        "an empty authorized set MUST reach the use case as an empty set -- 0 chunks, "
        f"NEVER 'no filter'; got {seen.get('collection_ids')!r}"
    )
    assert response.status == "ok"


@pytest.mark.asyncio
async def test_the_created_conversation_persists_the_scope_that_authorized_it() -> None:
    """The row carries the scope from the dependency, and NO invented collection.

    Both halves are asserted because they fail independently: persisting a
    different scope than the one authorized is invisible to every other test
    (the two are observable separately and nothing compares them), and inventing
    a ``collection_id`` is the "lying row" ADR-040 rejected.
    """
    from mobeats_kb.domain.value_objects.scope import ConversationScope, ScopeEntry

    calls: list[str] = []
    repo = _RecordingRepo(calls)
    area = "77777777-7777-7777-7777-777777777777"

    await _call_handler(
        calls=calls,
        body=_make_body(),
        uc=_make_uc(calls, result=_uc_result()),
        repo=repo,
        scope=ConversationScope.selection((ScopeEntry(area_id=area, sensitivities=None),)),
    )

    written = repo.inserted_conversations[0]
    assert written.scope == ConversationScope.selection(
        (ScopeEntry(area_id=area, sensitivities=None),)
    ), f"the row MUST carry the scope the dependency authorized; got {written.scope!r}"
    assert not hasattr(written, "collection_id"), (
        "/query MUST NOT invent a collection_id -- an area spans N folders (design.md Addendum 2)"
    )


@pytest.mark.asyncio
async def test_a_general_request_persists_general_and_no_area() -> None:
    """Triangulation for the test above: the General form is not the area one.

    Without this, a handler that hard-coded one scope kind would pass whichever
    single test was written.
    """
    from mobeats_kb.domain.value_objects.scope import ConversationScope

    calls: list[str] = []
    repo = _RecordingRepo(calls)

    await _call_handler(
        calls=calls,
        body=_make_body(),
        uc=_make_uc(calls, result=_uc_result()),
        repo=repo,
        scope=ConversationScope.general(),
    )

    written = repo.inserted_conversations[0]
    assert written.scope.kind == "general"
    assert written.scope.entries == ()
    assert not hasattr(written, "collection_id")


@pytest.mark.asyncio
async def test_the_handler_no_longer_probes_a_collection_row() -> None:
    """Step 6 is GONE -- the ``SELECT 1 FROM collections`` existence probe.

    It existed because the axis came from the TOKEN (``claims.project_ids``),
    which can name a deleted row. With ``require_scope()`` the set is DERIVED
    from the database on every request, so an id that is not a row cannot enter
    it, and an area that is absent from the resolved map is refused with 403 IN
    THE DEPENDENCY -- before the handler opens the session, i.e. EARLIER than
    the probe ever ran.

    Asserted as "the handler runs no raw SQL of its own", which is the shape of
    the thing removed rather than the text of it.
    """
    calls: list[str] = []
    conn_holder: list[Any] = []
    sm = _make_sm(calls, conn_holder=conn_holder)

    await _call_handler(
        calls=calls,
        body=_make_body(),
        uc=_make_uc(calls, result=_uc_result()),
        repo=_RecordingRepo(calls),
        sm=sm,
    )

    conn = conn_holder[0]
    assert conn.execute.await_count == 0, (
        "the handler MUST NOT execute raw SQL any more: the collection existence probe "
        f"is retired with the axis it verified; it executed {conn.execute.await_count} "
        "statement(s)"
    )


# ---------------------------------------------------------------------------
# consulta-multi-area-coleccion 3.3/3.4 — step 4c re-authorization (design D3)
# ---------------------------------------------------------------------------

_AREA_A = "aaaaaaaa-0000-0000-0000-00000000000a"
_AREA_B = "bbbbbbbb-0000-0000-0000-00000000000b"
_COL_A = "aaaaaaaa-1111-1111-1111-11111111111a"
_COL_B = "bbbbbbbb-1111-1111-1111-11111111111b"


def _profile_over(area_map: dict[str, tuple[str, ...]], folders: dict[Any, tuple[str, ...]]) -> Any:
    """An ``AccessProfile`` whose three views come from the same two maps."""
    from mobeats_kb.ports.identity_port import AccessProfile

    return AccessProfile(
        collection_ids=tuple(sorted({c for ids in area_map.values() for c in ids})),
        area_collection_ids=area_map,
        folder_collection_ids=folders,
    )


def _capturing_uc(calls: list[str], seen: dict[str, Any], result: dict[str, Any]) -> Any:
    async def _stream(**kwargs: Any) -> Any:
        calls.append(_GENERATE)
        seen.update(kwargs)
        yield Completed(result)

    uc = MagicMock()
    uc.stream = _stream
    return uc


def _persisted(*entries: Any) -> Any:
    return _PersistedScope.selection(tuple(entries))


@pytest.mark.asyncio
async def test_a_follow_up_retrieves_from_the_reauthorized_persisted_scope_only() -> None:
    """The follow-up retrieves from the PERSISTED scope, never from ``authorized``.

    Step 0 authorizes an innocuous General on a follow-up (P5), so
    ``authorized.collection_ids`` is the caller's whole readable set {A, B}. The
    conversation was created over A alone: retrieving from {A, B} would widen
    it silently. ONE local ``collection_ids`` is assigned in both branches, and
    this is the test that kills "use ``authorized.collection_ids`` in the
    follow-up branch".
    """
    from mobeats_kb.domain.value_objects.scope import ScopeEntry

    calls: list[str] = []
    seen: dict[str, Any] = {}
    repo = _RecordingRepo(
        calls,
        find_own_result=ConversationRef(
            id=_DB_CONVERSATION_ID, scope=_persisted(ScopeEntry(area_id=_AREA_A))
        ),
    )
    profile = _profile_over({_AREA_A: (_COL_A,), _AREA_B: (_COL_B,)}, {})

    response = await _call_handler(
        calls=calls,
        body=_make_body(conversation_id=_EXISTING_CONVERSATION),
        uc=_capturing_uc(calls, seen, _uc_result()),
        repo=repo,
        collection_ids=(_COL_A, _COL_B),
        profile=profile,
    )

    assert seen["collection_ids"] == (_COL_A,), (
        f"a follow-up MUST retrieve from its persisted scope only; got {seen['collection_ids']!r}"
    )
    assert response.scope_notice is None


@pytest.mark.asyncio
async def test_a_revoked_follow_up_spends_no_generation_and_writes_nothing() -> None:
    """No available part -> ``ScopeRevokedError`` BEFORE step 5, and the block rolls back."""
    from mobeats_kb.application.services.rbac import ScopeRevokedError
    from mobeats_kb.domain.value_objects.scope import ScopeEntry

    calls: list[str] = []
    repo = _RecordingRepo(
        calls,
        find_own_result=ConversationRef(
            id=_DB_CONVERSATION_ID,
            scope=_persisted(
                ScopeEntry(area_id=_AREA_A, sensitivities=frozenset({"confidencial"}))  # type: ignore[arg-type]
            ),
        ),
    )
    profile = _profile_over({_AREA_B: (_COL_B,)}, {})

    with pytest.raises(ScopeRevokedError):
        await _call_handler(
            calls=calls,
            body=_make_body(conversation_id=_EXISTING_CONVERSATION),
            uc=_capturing_uc(calls, {}, _uc_result()),
            repo=repo,
            collection_ids=(_COL_B,),
            profile=profile,
        )

    assert calls == [_GUC, _FIND_OWN, _TXN_EXIT_ERROR], (
        f"a revoked follow-up MUST NOT generate nor write (nor touch); got {calls}"
    )
    assert repo.inserted_messages == [] and repo.touched == []


@pytest.mark.asyncio
async def test_a_degraded_follow_up_answers_with_a_counts_only_scope_notice() -> None:
    from mobeats_kb.api.schemas.query import ScopeNotice
    from mobeats_kb.domain.value_objects.scope import ScopeEntry

    calls: list[str] = []
    seen: dict[str, Any] = {}
    repo = _RecordingRepo(
        calls,
        find_own_result=ConversationRef(
            id=_DB_CONVERSATION_ID,
            scope=_persisted(ScopeEntry(area_id=_AREA_A), ScopeEntry(area_id=_AREA_B)),
        ),
    )
    profile = _profile_over({_AREA_B: (_COL_B,)}, {})

    response = await _call_handler(
        calls=calls,
        body=_make_body(conversation_id=_EXISTING_CONVERSATION),
        uc=_capturing_uc(calls, seen, _uc_result()),
        repo=repo,
        collection_ids=(_COL_B,),
        profile=profile,
    )

    assert seen["collection_ids"] == (_COL_B,)
    assert response.scope_notice == ScopeNotice(
        unavailable_folder_count=0, unavailable_area_count=1
    )
    assert _AREA_A not in response.model_dump_json(), "the notice MUST NOT name what was lost"


@pytest.mark.asyncio
async def test_a_new_conversation_never_carries_a_scope_notice() -> None:
    calls: list[str] = []
    response = await _call_handler(
        calls=calls,
        body=_make_body(),
        uc=_make_uc(calls, result=_uc_result()),
        repo=_RecordingRepo(calls),
    )

    assert response.scope_notice is None


@pytest.mark.asyncio
async def test_the_turn_is_written_with_the_provenance_of_its_citations() -> None:
    calls: list[str] = []
    repo = _RecordingRepo(calls)
    result = {**_uc_result(), "source_collection_ids": (_COL_A,)}

    await _call_handler(
        calls=calls, body=_make_body(), uc=_make_uc(calls, result=result), repo=repo
    )

    assert repo.inserted_messages[0].source_collection_ids == (_COL_A,)


@pytest.mark.asyncio
async def test_a_failed_generation_writes_an_empty_provenance() -> None:
    """The failed turn cites nothing: ``'{}'``, visible -- never NULL (hidden)."""
    calls: list[str] = []
    repo = _RecordingRepo(calls)

    with pytest.raises(RuntimeError):
        await _call_handler(
            calls=calls,
            body=_make_body(),
            uc=_make_uc(calls, result=_uc_result(), error=RuntimeError("provider down")),
            repo=repo,
        )

    assert repo.inserted_messages[0].source_collection_ids == ()


@pytest.mark.asyncio
async def test_a_cited_result_without_provenance_is_written_uncertain_not_empty() -> None:
    """Sources but no provenance -> NULL (hidden). ``'{}'`` would expose cited content."""
    calls: list[str] = []
    repo = _RecordingRepo(calls)

    await _call_handler(
        calls=calls, body=_make_body(), uc=_make_uc(calls, result=_uc_result()), repo=repo
    )

    assert repo.inserted_messages[0].sources, "precondition: the result cites sources"
    assert repo.inserted_messages[0].source_collection_ids is None


@pytest.mark.asyncio
async def test_an_uncited_result_without_provenance_is_written_empty() -> None:
    calls: list[str] = []
    repo = _RecordingRepo(calls)
    result = {**_uc_result(), "sources": []}

    await _call_handler(
        calls=calls, body=_make_body(), uc=_make_uc(calls, result=result), repo=repo
    )

    assert repo.inserted_messages[0].source_collection_ids == ()
