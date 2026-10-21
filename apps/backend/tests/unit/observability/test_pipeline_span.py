"""Tests RED→GREEN para el span raíz rag.pipeline (B7 F2, tareas 2.11-2.13).

Cubre:
- query_knowledge_base emite span rag.pipeline con scope.kind, scope.area_id,
  org.id, rag.chunks_retrieved y rag.retrieval_latency_ms.
- en modo General el span NO emite scope.area_id, ni siquiera en None.
- rag.faithfulness_score NO se emite (faithfulness offline en evaluate_answers, R6).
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

``POST /validate/test-case`` NO esta en el alcance de 3.5: su span sigue
emitiendo ``project.id`` sin cambios (ADR-040 rename-restante no toca nombres
de atributo de observabilidad). Su BODY si cambio en rename-restante PR3a
(task 3.4): el campo paso de ``project_id`` a ``collection_id`` — por eso
``_make_validate_body`` setea ``body.collection_id`` y no ``body.project_id``,
mientras ``test_validate_router_emits_rag_pipeline_span`` sigue verbatim en lo
que afirma (el atributo del span, no el body).

Fixture span_exporter provisto por tests/unit/observability/conftest.py.
"""

from __future__ import annotations

import contextlib
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from mobeats_kb.api.in_flight import InFlightTurns
from mobeats_kb.application.services.rbac import RbacService
from mobeats_kb.application.use_cases.query_knowledge import Completed
from mobeats_kb.ports.auth_port import Claims
from mobeats_kb.ports.query_tuning_port import QueryTuning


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
    from mobeats_kb.ports.identity_port import AccessProfile

    return AuthorizedScope(
        claims=_make_claims(org_id=org_id),
        scope=scope if scope is not None else ConversationScope.general(),
        collection_ids=collection_ids,
        # `profile` is REQUIRED since `ef7f623`, which exposed the resolved
        # AccessProfile so a router can gate by named permission (`ver_consumo`).
        # Mirrors the same `collection_ids` the real `require_scope()` would hand
        # over: the two come from one resolution and must not diverge.
        profile=AccessProfile(collection_ids=collection_ids),
    )


def _make_validate_body(collection_id: str = "proj-abc") -> MagicMock:
    body = MagicMock()
    body.collection_id = collection_id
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

    def _result_for(statement: Any, params: Any = None) -> MagicMock:
        sql = str(statement).lower()
        result = MagicMock()
        result.fetchall = MagicMock(return_value=[])
        if "insert into conversation_scope_entries" in sql:
            # `a6b7c8d9e0f1`: a selection's entries are ONE statement whose
            # row count the repository checks against the entries it sent.
            result.rowcount = len((params or {}).get("area_ids", []))
            result.fetchone = MagicMock(return_value=None)
        elif "returning" in sql and "conversation_messages" in sql:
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
    conn_mock.execute = AsyncMock(
        side_effect=lambda statement, *a, **kw: _result_for(statement, a[0] if a else None)
    )
    return conn_mock


class _FixedTuning:
    """``QueryTuningPort`` stand-in: the defaults, resolved once per request."""

    async def for_org(self, org_id: str) -> QueryTuning:
        return QueryTuning()


def _completed_stream(result: dict[str, Any]) -> Any:
    """``uc.stream`` of a pipeline that resolves in one step (T0/T1/T2 consume it)."""

    async def _stream(**kwargs: Any) -> Any:
        yield Completed(result)

    return _stream


def _make_session_mock(result: dict[str, Any]) -> tuple[MagicMock, MagicMock]:
    """Retorna (sessionmaker_mock, uc_mock) para testear el router sin DB."""
    uc_mock = MagicMock()
    uc_mock.stream = _completed_stream(result)  # /query (the turn orchestrator)
    uc_mock.execute = AsyncMock(return_value=result)  # /validate/test-case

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
    from mobeats_kb.domain.value_objects.scope import ConversationScope, ScopeEntry

    sources = [{"source_url": "s1"}, {"source_url": "s2"}, {"source_url": "s3"}]
    uc_result = {
        "answer": "respuesta",
        "sources": sources,
        "confidence": 0.9,
        "is_valid": True,
    }

    sm_mock, uc_mock = _make_session_mock(uc_result)

    body = _make_query_body()
    # consulta-multi-area-coleccion 3.5 (design D11): the entries are sent in
    # an order that is NOT sorted, so the attribute's own ordering is observable.
    authorized = _make_authorized(
        scope=ConversationScope.selection(
            (
                ScopeEntry(area_id="area-def", sensitivities=frozenset({"confidencial"})),  # type: ignore[arg-type]
                ScopeEntry(area_id="area-abc", sensitivities=None),
            )
        ),
        org_id="org-xyz",
    )

    with (
        patch(
            "mobeats_kb.api.query_turn.QueryKnowledgeUseCase",
            return_value=uc_mock,
        ),
        patch("mobeats_kb.api.query_turn.PgVectorRetrievalAdapter"),
        patch("mobeats_kb.api.query_turn.set_tenant_guc", new=AsyncMock()),
    ):
        await query_knowledge_base(
            body=body,
            authorized=authorized,
            rbac=RbacService(),
            sm=sm_mock,
            llm=MagicMock(),
            fast_llm=MagicMock(),
            embedding=MagicMock(),
            search=MagicMock(),
            tuning_port=_FixedTuning(),
            in_flight=InFlightTurns(),
        )

    spans = span_exporter.get_finished_spans()
    pipeline_spans = [s for s in spans if s.name == "rag.pipeline"]
    assert len(pipeline_spans) == 1, f"Esperaba 1 span rag.pipeline, got {[s.name for s in spans]}"

    span = pipeline_spans[0]
    assert span.attributes["scope.kind"] == "selection"
    assert span.attributes["scope.area_ids"] == ("area-abc", "area-def"), (
        "scope.area_ids is sorted and unique, not in entry order"
    )
    assert span.attributes["scope.entry_count"] == 2
    assert span.attributes["scope.reauthorized"] is False
    assert "scope.area_id" not in span.attributes, "the scalar attribute is RETIRED (D11)"
    assert "scope.unavailable_count" not in span.attributes, "emitted only when > 0"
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
async def test_query_router_omits_scope_area_ids_in_general_mode(
    span_exporter: Any,
) -> None:
    """En General el atributo NO se emite -- y la assertion es sobre la LLAMADA.

    SE ASEVERA SOBRE ``set_attribute``, NO SOBRE ``span.attributes``, Y ESA
    ELECCION ES EL TEST
    ---------------------------------------------------------------------------
    El delta justificaba este escenario diciendo que una implementacion que
    seteara el atributo en ``None`` "reventaria en runtime, porque OTel rechaza
    un valor ``None``". **Es falso, y esta medido**: el SDK NO lanza --  loguea
    ``Invalid type NoneType for attribute ... value`` y DESCARTA el atributo.

    La consecuencia es la que importa: ``'scope.area_id' not in
    span.attributes`` es verdadero con la guarda Y sin ella, asi que un test
    escrito contra los atributos NO PUEDE FALLAR. Verificado con una mutacion
    que quita el ``if``: el test escrito de esa forma sobrevive (7 passed).
    Es exactamente la clase de test vacuo que este repo ya midio tres veces --
    la asercion pasa con la implementacion correcta y con la incorrecta.

    Lo unico observable es la LLAMADA, asi que eso es lo que se espia. Y el
    defecto que atrapa es real aunque no lance: un ``None`` seteado convierte
    cada consulta en modo General en una linea de log de error, y hace que la
    distincion entre las dos formas legales del scope dependa de que OTel las
    limpie por su cuenta.

    La assertion sobre los atributos se conserva DEBAJO, pero como documentacion
    de la forma observable, no como la guarda: ya se sabe que no discrimina.
    """
    from opentelemetry.sdk.trace import Span as SdkSpan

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

    # Envuelve el ``set_attribute`` REAL en vez de reemplazarlo: el span tiene que
    # seguir poblandose para que las assertions de abajo signifiquen algo.
    set_calls: list[tuple[str, Any]] = []
    real_set_attribute = SdkSpan.set_attribute

    def _recording_set_attribute(self: Any, key: str, value: Any) -> Any:
        set_calls.append((key, value))
        return real_set_attribute(self, key, value)

    with (
        patch("mobeats_kb.api.query_turn.QueryKnowledgeUseCase", return_value=uc_mock),
        patch("mobeats_kb.api.query_turn.PgVectorRetrievalAdapter"),
        patch("mobeats_kb.api.query_turn.set_tenant_guc", new=AsyncMock()),
        patch.object(SdkSpan, "set_attribute", _recording_set_attribute),
    ):
        response = await query_knowledge_base(
            body=body,
            authorized=authorized,
            rbac=RbacService(),
            sm=sm_mock,
            llm=MagicMock(),
            fast_llm=MagicMock(),
            embedding=MagicMock(),
            search=MagicMock(),
            tuning_port=_FixedTuning(),
            in_flight=InFlightTurns(),
        )

    assert response is not None, "el handler MUST retornar, no lanzar, en modo General"

    # LA ASSERTION QUE DISCRIMINA. Sin ella este test es verde con la guarda y
    # sin ella -- medido con una mutacion que quita el `if`.
    assert ("scope.kind", "general") in set_calls, (
        f"el espia tiene que estar viendo las llamadas reales; vio {set_calls!r}"
    )
    forbidden = {"scope.area_ids", "scope.entry_count", "scope.area_id"}
    assert not [key for key, _ in set_calls if key in forbidden], (
        f"en General el handler MUST NO LLAMAR set_attribute con {sorted(forbidden)} en "
        "absoluto. Setearlo en None no lanza -- OTel loguea un error y descarta el "
        f"atributo -- asi que mirar span.attributes no lo detecta; llamadas: {set_calls!r}"
    )

    # Forma observable, documentada. NO discrimina por si sola (ver el docstring).
    spans = [s for s in span_exporter.get_finished_spans() if s.name == "rag.pipeline"]
    assert len(spans) == 1
    attributes = spans[0].attributes
    assert attributes["scope.kind"] == "general"
    assert "scope.area_ids" not in attributes


# ---------------------------------------------------------------------------
# test_query_router_does_not_emit_faithfulness_score
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_query_router_does_not_emit_faithfulness_score(
    span_exporter: Any,
) -> None:
    """rag.faithfulness_score NO se setea en el span (faithfulness offline, R6)."""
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
        patch("mobeats_kb.api.query_turn.QueryKnowledgeUseCase", return_value=uc_mock),
        patch("mobeats_kb.api.query_turn.PgVectorRetrievalAdapter"),
        patch("mobeats_kb.api.query_turn.set_tenant_guc", new=AsyncMock()),
    ):
        await query_knowledge_base(
            body=body,
            authorized=_make_authorized(),
            rbac=RbacService(),
            sm=sm_mock,
            llm=MagicMock(),
            fast_llm=MagicMock(),
            embedding=MagicMock(),
            search=MagicMock(),
            tuning_port=_FixedTuning(),
            in_flight=InFlightTurns(),
        )

    spans = span_exporter.get_finished_spans()
    pipeline_spans = [s for s in spans if s.name == "rag.pipeline"]
    assert len(pipeline_spans) == 1

    span = pipeline_spans[0]
    assert "rag.faithfulness_score" not in span.attributes


@pytest.mark.asyncio
async def test_json_turn_span_sets_no_stream_attributes(span_exporter: Any) -> None:
    """A first question by ``/query``: ``query.transport == "json"``, no thread, no stream.

    Asserted on the CALLS to ``set_attribute`` for the ``rag.stream.*`` keys, not on
    the finished attributes: OTel drops a ``None`` value silently, so an
    attribute-level check could not tell "never set" from "set to None".
    """
    from opentelemetry.sdk.trace import Span as SdkSpan

    from mobeats_kb.api.routers.query import query_knowledge_base

    sm_mock, uc_mock = _make_session_mock(
        {"answer": "respuesta", "sources": [{"source_url": "s1"}], "confidence": 0.8}
    )
    calls: list[tuple[str, str]] = []
    original = SdkSpan.set_attribute

    def _spy(self: Any, key: str, value: Any) -> None:
        calls.append((self.name, key))
        original(self, key, value)

    with (
        patch.object(SdkSpan, "set_attribute", _spy),
        patch("mobeats_kb.api.query_turn.QueryKnowledgeUseCase", return_value=uc_mock),
        patch("mobeats_kb.api.query_turn.PgVectorRetrievalAdapter"),
        patch("mobeats_kb.api.query_turn.set_tenant_guc", new=AsyncMock()),
    ):
        await query_knowledge_base(
            body=_make_query_body(),
            authorized=_make_authorized(),
            rbac=RbacService(),
            sm=sm_mock,
            llm=MagicMock(),
            fast_llm=MagicMock(),
            embedding=MagicMock(),
            search=MagicMock(),
            tuning_port=_FixedTuning(),
            in_flight=InFlightTurns(),
        )

    span = next(s for s in span_exporter.get_finished_spans() if s.name == "rag.pipeline")
    assert span.attributes.get("query.transport") == "json"
    assert span.attributes.get("rag.history.turns") == 0
    assert span.attributes.get("rag.history.chars") == 0
    pipeline_keys = [key for name, key in calls if name == "rag.pipeline"]
    assert "query.transport" in pipeline_keys, "the spy sees the pipeline span's calls"
    assert not [k for k in pipeline_keys if k.startswith("rag.stream.")], pipeline_keys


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
    body = _make_validate_body(collection_id="proj-abc")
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
    assert span.attributes.get("project.id") == "proj-abc"
    assert span.attributes.get("org.id") == "org-xyz"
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
        patch("mobeats_kb.api.query_turn.QueryKnowledgeUseCase", return_value=uc_mock),
        patch("mobeats_kb.api.query_turn.PgVectorRetrievalAdapter"),
        patch("mobeats_kb.api.query_turn.set_tenant_guc", new=AsyncMock()),
    ):
        response = await query_knowledge_base(
            body=body,
            authorized=_make_authorized(),
            rbac=RbacService(),
            sm=sm_mock,
            llm=MagicMock(),
            fast_llm=MagicMock(),
            embedding=MagicMock(),
            search=MagicMock(),
            tuning_port=_FixedTuning(),
            in_flight=InFlightTurns(),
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
        patch("mobeats_kb.api.query_turn.QueryKnowledgeUseCase", return_value=uc_mock),
        patch("mobeats_kb.api.query_turn.PgVectorRetrievalAdapter"),
        patch("mobeats_kb.api.query_turn.PostgresSourceFormatReader"),
        patch("mobeats_kb.api.query_turn.set_tenant_guc", new=AsyncMock()),
    ):
        from mobeats_kb.api.dependencies.rbac import AuthorizedScope
        from mobeats_kb.domain.value_objects.scope import ConversationScope
        from mobeats_kb.ports.identity_port import AccessProfile

        return await query_knowledge_base(
            body=body,
            authorized=AuthorizedScope(
                claims=claims,
                scope=ConversationScope.general(),
                collection_ids=("proj-abc",),
                # REQUIRED desde `ef7f623`. Mismos collection_ids: el
                # `require_scope()` real deriva los dos de una resolucion.
                profile=AccessProfile(collection_ids=("proj-abc",)),
            ),
            rbac=RbacService(),
            sm=sm_mock,
            llm=MagicMock(),
            fast_llm=MagicMock(),
            embedding=MagicMock(),
            search=MagicMock(),
            tuning_port=_FixedTuning(),
            in_flight=InFlightTurns(),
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


# ---------------------------------------------------------------------------
# consulta-multi-area-coleccion 3.5 — the span of a selection (design D11)
# ---------------------------------------------------------------------------

_SPAN_COL_ABC = "c0c0c0c0-0000-0000-0000-0000000000ab"
_SPAN_COL_DEF = "c0c0c0c0-0000-0000-0000-0000000000de"


class _FollowUpRepo:
    """Stands in for the repository on a FOLLOW-UP: ``find_own`` returns ``scope``."""

    def __init__(self, scope: Any) -> None:
        self._scope = scope

    async def find_own(self, conversation_id: str) -> Any:
        from mobeats_kb.ports.conversation_repository_port import ConversationRef

        return ConversationRef(id=_CANNED_CONVERSATION_ID, scope=self._scope)

    async def insert_message(self, message: Any) -> Any:
        from mobeats_kb.ports.conversation_repository_port import InsertedMessageRef

        return InsertedMessageRef(id=_CANNED_MESSAGE_ID, turn_index=1)

    async def touch(self, conversation_id: str) -> bool:
        return True

    async def list_history(
        self, conversation_id: str, limit: int, *, readable: tuple[str, ...]
    ) -> tuple[Any, ...]:
        return ()


def _follow_up_body() -> MagicMock:
    body = _make_query_body()
    body.conversation_id = _CANNED_CONVERSATION_ID
    return body


async def _run_query(
    *, body: Any, authorized: Any, uc_result: dict[str, Any], repo: Any = None
) -> Any:
    from mobeats_kb.api.routers.query import query_knowledge_base
    from mobeats_kb.application.services.rbac import RbacService

    sm_mock, uc_mock = _make_session_mock(uc_result)
    patches = [
        patch("mobeats_kb.api.query_turn.QueryKnowledgeUseCase", return_value=uc_mock),
        patch("mobeats_kb.api.query_turn.PgVectorRetrievalAdapter"),
        patch("mobeats_kb.api.query_turn.set_tenant_guc", new=AsyncMock()),
    ]
    if repo is not None:
        patches.append(
            patch("mobeats_kb.api.query_turn.PostgresConversationRepository", return_value=repo)
        )
    with contextlib.ExitStack() as stack:
        for p in patches:
            stack.enter_context(p)
        return await query_knowledge_base(
            body=body,
            authorized=authorized,
            sm=sm_mock,
            llm=MagicMock(),
            fast_llm=MagicMock(),
            embedding=MagicMock(),
            search=MagicMock(),
            tuning_port=_FixedTuning(),
            in_flight=InFlightTurns(),
            rbac=RbacService(),
        )


def _pipeline_span(span_exporter: Any) -> Any:
    spans = [s for s in span_exporter.get_finished_spans() if s.name == "rag.pipeline"]
    assert len(spans) == 1, [s.name for s in span_exporter.get_finished_spans()]
    return spans[0]


@pytest.mark.asyncio
async def test_query_router_span_never_carries_a_collection_id(span_exporter: Any) -> None:
    """Neither the authorized set nor the turn's provenance reaches any attribute (D7)."""
    from mobeats_kb.domain.value_objects.scope import ConversationScope, ScopeEntry

    authorized = _make_authorized(
        scope=ConversationScope.selection(
            (ScopeEntry(area_id="area-abc"), ScopeEntry(area_id="area-def"))
        ),
        collection_ids=(_SPAN_COL_ABC, _SPAN_COL_DEF),
    )
    uc_result = {
        "answer": "respuesta",
        "sources": [{"source_url": "s1", "chunk_index": 0}],
        "confidence": 0.9,
        "source_collection_ids": (_SPAN_COL_ABC,),
    }

    await _run_query(body=_make_query_body(), authorized=authorized, uc_result=uc_result)

    values = " ".join(str(v) for v in _pipeline_span(span_exporter).attributes.values())
    for collection_id in (_SPAN_COL_ABC, _SPAN_COL_DEF):
        assert collection_id not in values, f"a collection id leaked into the span: {values}"


@pytest.mark.asyncio
async def test_query_router_span_emits_only_the_available_entries_on_a_degraded_follow_up(
    span_exporter: Any,
) -> None:
    from mobeats_kb.api.dependencies.rbac import AuthorizedScope
    from mobeats_kb.domain.value_objects.access import Sensitivity
    from mobeats_kb.domain.value_objects.scope import ConversationScope, ScopeEntry
    from mobeats_kb.ports.identity_port import AccessProfile

    persisted = ConversationScope.selection(
        (
            ScopeEntry(area_id="area-abc"),
            ScopeEntry(area_id="area-def", sensitivities=frozenset({Sensitivity.CONFIDENCIAL})),
        )
    )
    # The user lost `area-abc` entirely and kept (area-def, C).
    profile = AccessProfile(
        collection_ids=(_SPAN_COL_DEF,),
        area_collection_ids={"area-def": (_SPAN_COL_DEF,)},
        folder_collection_ids={("area-def", Sensitivity.CONFIDENCIAL): (_SPAN_COL_DEF,)},
    )
    authorized = AuthorizedScope(
        claims=_make_claims(),
        scope=ConversationScope.general(),
        collection_ids=(_SPAN_COL_DEF,),
        profile=profile,
    )
    uc_result = {"answer": "r", "sources": [], "confidence": 0.5}

    await _run_query(
        body=_follow_up_body(),
        authorized=authorized,
        uc_result=uc_result,
        repo=_FollowUpRepo(persisted),
    )

    attributes = _pipeline_span(span_exporter).attributes
    assert attributes["scope.kind"] == "selection", "the PERSISTED scope governs a follow-up"
    assert attributes["scope.area_ids"] == ("area-def",)
    assert attributes["scope.entry_count"] == 2
    assert attributes["scope.reauthorized"] is True
    assert attributes["scope.unavailable_count"] == 1
    assert "scope.revoked" not in attributes


@pytest.mark.asyncio
async def test_query_router_span_marks_a_scope_revocation(span_exporter: Any) -> None:
    from opentelemetry.trace import StatusCode

    from mobeats_kb.api.dependencies.rbac import AuthorizedScope
    from mobeats_kb.application.services.rbac import ScopeRevokedError
    from mobeats_kb.domain.value_objects.access import Sensitivity
    from mobeats_kb.domain.value_objects.scope import ConversationScope, ScopeEntry
    from mobeats_kb.ports.identity_port import AccessProfile

    persisted = ConversationScope.selection(
        (ScopeEntry(area_id="area-abc", sensitivities=frozenset({Sensitivity.CONFIDENCIAL})),)
    )
    authorized = AuthorizedScope(
        claims=_make_claims(),
        scope=ConversationScope.general(),
        collection_ids=(),
        profile=AccessProfile(),
    )

    with pytest.raises(ScopeRevokedError):
        await _run_query(
            body=_follow_up_body(),
            authorized=authorized,
            uc_result={"answer": "never", "sources": [], "confidence": None},
            repo=_FollowUpRepo(persisted),
        )

    span = _pipeline_span(span_exporter)
    assert span.attributes["scope.revoked"] is True
    assert span.status.status_code == StatusCode.ERROR
