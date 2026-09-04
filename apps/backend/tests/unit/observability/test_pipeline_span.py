"""Tests RED→GREEN para el span raíz rag.pipeline (B7 F2, tareas 2.11-2.13).

Cubre:
- query_knowledge_base emite span rag.pipeline con scope.kind, scope.area_id,
  org.id, rag.chunks_retrieved y rag.retrieval_latency_ms.
- en modo General el span NO emite scope.area_id, ni siquiera en None.
- rag.faithfulness_score NO se emite (RAGAS offline, R6).
- validate_test_case emite span rag.pipeline -- y ALLI project.id NO cambia.
- query_knowledge_base sin TracerProvider no lanza (no-op).

EL ATRIBUTO DE IDENTIDAD ES POR HANDLER, NO GLOBAL (PR3c unidad 3.5)
---------------------------------------------------------------------
``custom-spans-llm-rag`` §span-raiz-rag-pipeline-en-query-router retira
``project.id`` del span de ``/query`` -- no lo renombra. Despues de 3.5 un
scope de Area abarca N carpetas, y elegir una para llenar el atributo seria
telemetria falsa que ninguna suite puede detectar. Lo reemplazan ``scope.kind``
y ``scope.area_id``, los dos del ``AuthorizedScope`` que devolvio
``require_scope()`` -- o sea el scope DECLARADO en el request y ya autorizado
contra la base, nunca un claim del token.

``POST /validate/test-case`` NO esta en el alcance de 3.5: su body conserva
``project_id`` y su span sigue emitiendo ``project.id``. Por eso
``_make_validate_body`` conserva el campo y
``test_validate_router_emits_rag_pipeline_span`` queda verbatim.

Fixture span_exporter provisto por tests/unit/observability/conftest.py.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from mobeats_kb.ports.auth_port import Claims


def _make_claims(org_id: str = "org-xyz") -> Claims:
    return Claims(
        sub="user-1",
        org_id=org_id,
        project_ids=("proj-abc",),
        roles={"proj-abc": "viewer"},
        jti="jti-1",
        exp=9999999999,
    )


def _make_query_body(question: str = "¿Qué es SSO?") -> MagicMock:
    """El body de ``/query`` DESPUES de 3.5: sin ningun identificador de coleccion.

    ``project_id`` NO se setea, y su ausencia es deliberada: ``QueryRequest`` ya
    no lo declara, asi que un mock que siguiera ofreciendo el atributo dejaria
    verde a un handler que todavia lo leyera.
    """
    body = MagicMock()
    body.question = question
    body.top_k = 10
    # EXPLICIT `None`, and it has to be explicit: on a MagicMock every unset
    # attribute is a truthy mock, so without this line `body.conversation_id`
    # would send the handler down the "append to an existing conversation" path
    # and make it resolve an id that is not a string. A real `QueryRequest`
    # defaults it to None; this mock now says the same thing.
    body.conversation_id = None
    return body


def _make_authorized(
    *,
    scope: Any = None,
    org_id: str = "org-xyz",
    collection_ids: tuple[str, ...] = ("proj-abc",),
) -> Any:
    """El ``AuthorizedScope`` que ``require_scope()`` le habria dado al handler.

    Un ``AuthorizedScope`` REAL con un ``ConversationScope`` REAL, no un mock:
    las dos formas ilegales -- un area que no nombra area, un General que
    reclama una -- las rechaza ``ConversationScope.__post_init__``, asi que un
    mock dejaria aseverar un atributo de span para un scope que el sistema no
    puede producir.
    """
    from mobeats_kb.api.dependencies.rbac import AuthorizedScope
    from mobeats_kb.domain.value_objects.scope import ConversationScope

    return AuthorizedScope(
        claims=_make_claims(org_id=org_id),
        scope=scope if scope is not None else ConversationScope.general(),
        collection_ids=collection_ids,
    )


def _make_validate_body(project_id: str = "proj-abc") -> MagicMock:
    body = MagicMock()
    body.project_id = project_id
    body.test_case = {"title": "TC-1", "steps": []}
    return body


#: Ids the canned RETURNING rows below hand back. Fixed values so the span
#: assertions can name them instead of matching "some string".
_CANNED_CONVERSATION_ID = "33333333-3333-3333-3333-333333333333"
_CANNED_MESSAGE_ID = "44444444-4444-4444-4444-444444444444"
_CANNED_TURN_INDEX = 0


def _make_conn_mock() -> MagicMock:
    """A connection mock that can survive the conversation write block.

    Since #2b-1 the ``/query`` handler persists its turn through
    ``PostgresConversationRepository``, so the connection it is handed now
    receives real ``await conn.execute(...)`` calls and the repository reads
    ``RETURNING`` rows out of the results. Two things this mock must therefore
    get right, and both were silent failures before:

      * ``execute`` has to be awaitable at all — a bare ``MagicMock`` raises
        ``TypeError: object MagicMock can't be used in 'await' expression``;
      * ``fetchone()`` has to yield a ROW for the two INSERTs, because
        ``insert_conversation``/``insert_message`` treat an empty ``RETURNING``
        as a hard failure (that guard is deliberate: without it a dropped
        aggregate turns the turn INSERT into a silent no-op).

    The canned row is chosen PER STATEMENT rather than globally, so a read that
    should find nothing still finds nothing. No shared fixture: this is the
    third inline statement-aware connection mock in the suite, and keeping it
    local is what the earlier phases settled on.
    """
    conversation_row = (_CANNED_CONVERSATION_ID,)
    message_row = (_CANNED_MESSAGE_ID, _CANNED_TURN_INDEX)

    def _result_for(statement: Any) -> MagicMock:
        sql = str(statement).lower()
        result = MagicMock()
        result.fetchall = MagicMock(return_value=[])
        if "returning" in sql and "conversation_messages" in sql:
            result.fetchone = MagicMock(return_value=message_row)
        elif "returning" in sql and "conversations" in sql:
            result.fetchone = MagicMock(return_value=conversation_row)
        else:
            # Reads (and everything else) find nothing — including a
            # conversation resolve, which is the honest answer for a mock that
            # holds no rows.
            result.fetchone = MagicMock(return_value=None)
        return result

    conn_mock = MagicMock()
    conn_mock.__aenter__ = AsyncMock(return_value=conn_mock)
    conn_mock.__aexit__ = AsyncMock(return_value=None)
    conn_mock.execute = AsyncMock(side_effect=lambda statement, *a, **kw: _result_for(statement))
    return conn_mock


def _make_session_mock(result: dict[str, Any]) -> tuple[MagicMock, MagicMock]:
    """Retorna (sessionmaker_mock, uc_mock) para testear el router sin DB."""
    uc_mock = MagicMock()
    uc_mock.execute = AsyncMock(return_value=result)

    conn_mock = _make_conn_mock()

    session_mock = MagicMock()
    session_mock.begin = MagicMock(return_value=conn_mock)
    session_mock.connection = AsyncMock(return_value=conn_mock)
    session_mock.__aenter__ = AsyncMock(return_value=session_mock)
    session_mock.__aexit__ = AsyncMock(return_value=None)

    sm_mock = MagicMock(return_value=session_mock)

    return sm_mock, uc_mock


# ---------------------------------------------------------------------------
# test_query_router_emits_rag_pipeline_span_with_scope_and_org
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_router_emits_rag_pipeline_span_with_scope_and_org(
    span_exporter: Any,
) -> None:
    """El span raiz lleva el SCOPE del request, ``org.id`` y las dos medidas RAG.

    Reapuntado desde ``..._with_project_and_org``: lo que fijaba --que el span
    raiz lleva la dimension de identidad del request y la del tenant-- sobrevive
    intacto al cambio de eje. Lo que cambia es cual es esa dimension.

    ``project.id`` se asevera AUSENTE, y esa mitad es la que un renombre
    descuidado rompe: rellenar el atributo con una de las N carpetas del area
    produciria telemetria falsa que ninguna otra assertion puede ver.
    """
    from mobeats_kb.api.routers.query import query_knowledge_base
    from mobeats_kb.domain.value_objects.scope import ConversationScope

    sources = [{"source_url": "s1"}, {"source_url": "s2"}, {"source_url": "s3"}]
    uc_result = {
        "answer": "respuesta",
        "sources": sources,
        "confidence": 0.9,
        "is_valid": True,
    }

    sm_mock, uc_mock = _make_session_mock(uc_result)

    body = _make_query_body()
    authorized = _make_authorized(scope=ConversationScope.area("area-abc"), org_id="org-xyz")

    with (
        patch(
            "mobeats_kb.api.routers.query.QueryKnowledgeUseCase",
            return_value=uc_mock,
        ),
        patch("mobeats_kb.api.routers.query.PgVectorRetrievalAdapter"),
        patch("mobeats_kb.api.routers.query.set_tenant_guc", new=AsyncMock()),
    ):
        await query_knowledge_base(
            body=body,
            authorized=authorized,
            sm=sm_mock,
            llm=MagicMock(),
            fast_llm=MagicMock(),
            embedding=MagicMock(),
            search=MagicMock(),
        )

    spans = span_exporter.get_finished_spans()
    pipeline_spans = [s for s in spans if s.name == "rag.pipeline"]
    assert len(pipeline_spans) == 1, f"Esperaba 1 span rag.pipeline, got {[s.name for s in spans]}"

    span = pipeline_spans[0]
    assert span.attributes["scope.kind"] == "area"
    assert span.attributes["scope.area_id"] == "area-abc"
    assert span.attributes["org.id"] == "org-xyz"
    assert span.attributes["rag.chunks_retrieved"] == 3
    latency = span.attributes.get("rag.retrieval_latency_ms")
    assert latency is not None and latency >= 0
    assert "project.id" not in span.attributes, (
        "project.id MUST NOT seguir emitiendose en /query: un area abarca N "
        "colecciones y nombrar una seria telemetria que miente"
    )


# ---------------------------------------------------------------------------
# test_query_router_omits_scope_area_id_in_general_mode
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_router_omits_scope_area_id_in_general_mode(
    span_exporter: Any,
) -> None:
    """En General el atributo NO se emite -- y no se emite en ``None``.

    Control del test de arriba, y la parte que
    ``set_attribute('scope.area_id', None)`` rompe: OTel rechaza un valor
    ``None``, asi que una implementacion que lo seteara pasaria el escenario de
    area y reventaria en runtime. Por eso se asevera TAMBIEN que el handler
    retorno: "la clave no esta" y "la llamada exploto antes de llegar" son
    indistinguibles mirando solo los atributos.

    Mismo precedente interno que ``rag.faithfulness_score``, que ya se emite por
    ausencia en este mismo requirement.
    """
    from mobeats_kb.api.routers.query import query_knowledge_base
    from mobeats_kb.domain.value_objects.scope import ConversationScope

    uc_result = {
        "answer": "respuesta",
        "sources": [{"source_url": "s1"}],
        "confidence": 0.8,
        "is_valid": True,
    }

    sm_mock, uc_mock = _make_session_mock(uc_result)
    body = _make_query_body()
    authorized = _make_authorized(scope=ConversationScope.general())

    with (
        patch("mobeats_kb.api.routers.query.QueryKnowledgeUseCase", return_value=uc_mock),
        patch("mobeats_kb.api.routers.query.PgVectorRetrievalAdapter"),
        patch("mobeats_kb.api.routers.query.set_tenant_guc", new=AsyncMock()),
    ):
        response = await query_knowledge_base(
            body=body,
            authorized=authorized,
            sm=sm_mock,
            llm=MagicMock(),
            fast_llm=MagicMock(),
            embedding=MagicMock(),
            search=MagicMock(),
        )

    assert response is not None, "el handler MUST retornar, no lanzar, en modo General"

    spans = [s for s in span_exporter.get_finished_spans() if s.name == "rag.pipeline"]
    assert len(spans) == 1
    attributes = spans[0].attributes
    assert attributes["scope.kind"] == "general"
    assert "scope.area_id" not in attributes, (
        "en General el atributo MUST estar AUSENTE; setearlo en None es invalido "
        f"en OTel y hace que una ausencia parezca un valor faltante: {dict(attributes)}"
    )


# ---------------------------------------------------------------------------
# test_query_router_does_not_emit_faithfulness_score
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_router_does_not_emit_faithfulness_score(
    span_exporter: Any,
) -> None:
    """rag.faithfulness_score NO se setea en el span (RAGAS offline, R6)."""
    from mobeats_kb.api.routers.query import query_knowledge_base

    uc_result = {
        "answer": "respuesta",
        "sources": [{"source_url": "s1"}],
        "confidence": 0.8,
        "is_valid": True,
    }

    sm_mock, uc_mock = _make_session_mock(uc_result)
    body = _make_query_body()

    with (
        patch("mobeats_kb.api.routers.query.QueryKnowledgeUseCase", return_value=uc_mock),
        patch("mobeats_kb.api.routers.query.PgVectorRetrievalAdapter"),
        patch("mobeats_kb.api.routers.query.set_tenant_guc", new=AsyncMock()),
    ):
        await query_knowledge_base(
            body=body,
            authorized=_make_authorized(),
            sm=sm_mock,
            llm=MagicMock(),
            fast_llm=MagicMock(),
            embedding=MagicMock(),
            search=MagicMock(),
        )

    spans = span_exporter.get_finished_spans()
    pipeline_spans = [s for s in spans if s.name == "rag.pipeline"]
    assert len(pipeline_spans) == 1

    span = pipeline_spans[0]
    assert "rag.faithfulness_score" not in span.attributes


# ---------------------------------------------------------------------------
# test_validate_router_emits_rag_pipeline_span
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_validate_router_emits_rag_pipeline_span(span_exporter: Any) -> None:
    """validate_test_case emite span rag.pipeline con project.id y org.id."""
    from mobeats_kb.api.routers.validate import validate_test_case

    uc_result = {
        "is_valid": True,
        "issues": [],
        "suggestions": [],
        "confidence": 0.7,
    }

    sm_mock, uc_mock = _make_session_mock(uc_result)
    body = _make_validate_body(project_id="proj-abc")
    claims = _make_claims(org_id="org-xyz")

    with (
        patch("mobeats_kb.api.routers.validate.ValidateTestCaseUseCase", return_value=uc_mock),
        patch("mobeats_kb.api.routers.validate.PgVectorRetrievalAdapter"),
        patch("mobeats_kb.api.routers.validate.set_tenant_guc", new=AsyncMock()),
    ):
        await validate_test_case(
            body=body,
            claims=claims,
            sm=sm_mock,
            llm=MagicMock(),
            embedding=MagicMock(),
            search=MagicMock(),
        )

    spans = span_exporter.get_finished_spans()
    pipeline_spans = [s for s in spans if s.name == "rag.pipeline"]
    assert len(pipeline_spans) == 1, f"Esperaba 1 span rag.pipeline, got {[s.name for s in spans]}"

    span = pipeline_spans[0]
    assert span.attributes["project.id"] == "proj-abc"
    assert span.attributes["org.id"] == "org-xyz"
    # rag.chunks_retrieved NO se emite en /validate: ValidateTestCaseUseCase.execute()
    # solo retorna {is_valid, issues, suggestions, confidence} — sin conteo de chunks.
    assert "rag.chunks_retrieved" not in span.attributes


# ---------------------------------------------------------------------------
# test_query_router_works_without_tracer_provider
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_router_works_without_tracer_provider() -> None:
    """query_knowledge_base sin TracerProvider no lanza (no-op, R3)."""
    from mobeats_kb.api.routers.query import query_knowledge_base

    uc_result = {
        "answer": "respuesta",
        "sources": [{"source_url": "s1"}],
        "confidence": 0.8,
        "is_valid": True,
    }

    sm_mock, uc_mock = _make_session_mock(uc_result)
    body = _make_query_body()

    with (
        patch("mobeats_kb.api.routers.query.QueryKnowledgeUseCase", return_value=uc_mock),
        patch("mobeats_kb.api.routers.query.PgVectorRetrievalAdapter"),
        patch("mobeats_kb.api.routers.query.set_tenant_guc", new=AsyncMock()),
    ):
        response = await query_knowledge_base(
            body=body,
            authorized=_make_authorized(),
            sm=sm_mock,
            llm=MagicMock(),
            fast_llm=MagicMock(),
            embedding=MagicMock(),
            search=MagicMock(),
        )

    assert response is not None
    assert response.answer == "respuesta"


# ---------------------------------------------------------------------------
# Los tres atributos de conversación (#2b-1, tarea 6.5)
# ---------------------------------------------------------------------------


def _make_claims_with_distinctive_sub() -> Claims:
    """Claims whose ``sub`` is unmistakable, so "is it in the span?" is decidable.

    ``_make_claims`` uses ``"user-1"``, a string short and generic enough that
    finding it in an attribute value would prove nothing. This one cannot appear
    by coincidence.
    """
    return Claims(
        sub="auth0|owner-user-id-that-must-never-be-exported",
        org_id="org-xyz",
        project_ids=("proj-abc",),
        roles={"proj-abc": "viewer"},
        jti="jti-1",
        exp=9999999999,
    )


async def _invoke_query_router(claims: Claims, body: MagicMock) -> Any:
    """Call the handler with every infrastructure edge patched out.

    ``PostgresConversationRepository`` is deliberately NOT patched: the real
    adapter runs against the statement-aware connection mock, so the canned
    ``RETURNING`` rows are what the span attributes end up carrying — the same
    path production takes to learn a server-assigned ``turn_index``.
    """
    from mobeats_kb.api.routers.query import query_knowledge_base

    uc_result = {
        "answer": "respuesta",
        "sources": [{"source_url": "s1"}, {"source_url": "s2"}],
        "confidence": 0.9,
        "is_valid": True,
    }
    sm_mock, uc_mock = _make_session_mock(uc_result)

    with (
        patch("mobeats_kb.api.routers.query.QueryKnowledgeUseCase", return_value=uc_mock),
        patch("mobeats_kb.api.routers.query.PgVectorRetrievalAdapter"),
        patch("mobeats_kb.api.routers.query.PostgresSourceFormatReader"),
        patch("mobeats_kb.api.routers.query.set_tenant_guc", new=AsyncMock()),
    ):
        from mobeats_kb.api.dependencies.rbac import AuthorizedScope
        from mobeats_kb.domain.value_objects.scope import ConversationScope

        return await query_knowledge_base(
            body=body,
            authorized=AuthorizedScope(
                claims=claims,
                scope=ConversationScope.general(),
                collection_ids=("proj-abc",),
            ),
            sm=sm_mock,
            llm=MagicMock(),
            fast_llm=MagicMock(),
            embedding=MagicMock(),
            search=MagicMock(),
        )


@pytest.mark.asyncio
async def test_query_router_span_carries_the_three_conversation_attributes(
    span_exporter: Any,
) -> None:
    """El span ``rag.pipeline`` suma ``conversation.id``, ``.created`` y ``.turn_index``.

    ``turn_index`` sólo puede venir del ``RETURNING`` del INSERT (lo asigna el
    servidor con ``COALESCE(MAX+1, 0)``), y por eso los tres atributos se setean
    DESPUÉS de la escritura: un id en la traza para una fila que nunca se
    commiteó sería una mentira en el trace.
    """
    response = await _invoke_query_router(_make_claims(), _make_query_body())

    spans = [s for s in span_exporter.get_finished_spans() if s.name == "rag.pipeline"]
    assert len(spans) == 1, f"Esperaba 1 span rag.pipeline, got {spans}"
    attributes = spans[0].attributes
    assert attributes["conversation.id"] == _CANNED_CONVERSATION_ID
    assert attributes["conversation.created"] is True
    assert attributes["conversation.turn_index"] == _CANNED_TURN_INDEX
    # El id del span y el de la respuesta son el MISMO valor leído de la base.
    assert response.conversation_id == _CANNED_CONVERSATION_ID
    assert response.message_id == _CANNED_MESSAGE_ID


@pytest.mark.asyncio
async def test_query_router_span_never_exports_owner_user_id(span_exporter: Any) -> None:
    """``owner_user_id`` no va a ningún span: un span SALE del proceso (Decisión 8).

    Misma prohibición que rige las proyecciones de lectura y los modelos de
    respuesta. Se afirma sobre las claves Y sobre los valores, porque la fuga
    que importa es un ``owner_user_id`` metido bajo una clave de nombre inocente.
    """
    claims = _make_claims_with_distinctive_sub()

    await _invoke_query_router(claims, _make_query_body())

    for span in span_exporter.get_finished_spans():
        for key, value in (span.attributes or {}).items():
            assert "owner_user_id" not in key, f"el atributo {key!r} nombra owner_user_id"
            assert "sub" != key, f"el atributo {key!r} es el sub del solicitante"
            assert value != claims.sub, f"el atributo {key!r} lleva el sub del dueño"
