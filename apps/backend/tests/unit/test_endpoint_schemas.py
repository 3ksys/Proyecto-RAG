"""Unit tests for the 4 endpoint Pydantic schemas (B3.2, Fase 3.3 — RED first).

Tests MUST fail on first run because the schemas do not exist yet.

Reconciliation note (spec vs design):
  - POST /sources: response is 201 + {source_id, job_id, status="queued"} (NOT 202+status_url)
  - POST /query: request has "question" (NOT "query_text"); response has status="not_implemented_until_b5"
  - POST /validate/test-case: response has "is_valid" (NOT "valid"); status="not_implemented_until_b5"
  - POST /documents/generate: response has job_id + status_url (202)
  - SourceConfig: discriminated union is Fase 4 (B3.6 DEFERRED). B3.2 uses a simple dict placeholder.

Traces to:
  design §2.1 (table of schemas), RECONCILIATION section in task prompt
  tasks.md Fase 3 (3.3 RED, 3.4 GREEN)
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

# ---------------------------------------------------------------------------
# CreateSourceRequest / CreateSourceResponse
# ---------------------------------------------------------------------------


def test_create_source_request_requires_name() -> None:
    """CreateSourceRequest requires 'name' field."""
    from mobeats_kb.api.schemas.sources import CreateSourceRequest

    with pytest.raises(ValidationError):
        CreateSourceRequest(config={})  # missing name


def test_create_source_request_valid_minimal() -> None:
    """CreateSourceRequest with name + valid SourceConfig is valid (Fase 4 / B3.6).

    Reconciliation: config is now a typed discriminated union (SourceConfig),
    NOT a plain dict. body.config resolves to the correct Pydantic model.
    The handler calls config.model_dump() before enqueueing so Source.config
    stays dict[str, object] opaque in the domain.
    """
    from mobeats_kb.api.schemas.source_config import ManualConfig
    from mobeats_kb.api.schemas.sources import CreateSourceRequest

    req = CreateSourceRequest(
        name="My Source",
        config={"type": "manual", "filename": "a.pdf", "content_type": "application/pdf"},
    )
    assert req.name == "My Source"
    # B3.6: config is a typed SourceConfig model, not a plain dict
    assert isinstance(req.config, ManualConfig)
    assert req.config.filename == "a.pdf"


def test_create_source_response_defaults() -> None:
    """CreateSourceResponse default status is 'queued'."""
    from mobeats_kb.api.schemas.sources import CreateSourceResponse

    resp = CreateSourceResponse(source_id="src-1", job_id="job-1")
    assert resp.source_id == "src-1"
    assert resp.job_id == "job-1"
    assert resp.status == "queued"


def test_create_source_response_has_required_fields() -> None:
    """CreateSourceResponse requires source_id and job_id."""
    from mobeats_kb.api.schemas.sources import CreateSourceResponse

    with pytest.raises(ValidationError):
        CreateSourceResponse(source_id="src-1")  # missing job_id


# ---------------------------------------------------------------------------
# QueryRequest / QueryResponse
# RECONCILIATION: field is "question" (NOT "query_text") per design §2.1
# ---------------------------------------------------------------------------


def test_query_request_requires_question_and_declared_scope() -> None:
    """``question`` sigue siendo obligatorio; ``project_id`` deja de existir.

    Reapuntado desde ``test_query_request_requires_project_id_and_question``,
    que aseveraba literalmente lo contrario --que omitir ``project_id`` lanza
    ``ValidationError``-- y es el test que la unidad 3.5 falsifica de frente.

    La tercera assertion es la que impide que el eje viejo sobreviva como campo
    residual: si ``project_id`` volviera al modelo como requerido, construir sin
    el volveria a lanzar y este test lo diria.
    """
    from mobeats_kb.api.schemas.query import QueryRequest

    # Sin `question` sigue siendo invalido.
    with pytest.raises(ValidationError):
        QueryRequest(scope_kind="general")

    # Con `question` y un scope declarado NO lanza, y los campos son accesibles.
    general = QueryRequest(question="What is X?", scope_kind="general")
    assert general.question == "What is X?"
    assert general.scope_kind == "general"
    assert general.entries is None
    # consulta-multi-area-coleccion D2: the scalar `area_id` is gone with the
    # `area` kind; a selection travels as `entries`.
    assert "area_id" not in QueryRequest.model_fields

    # An EMPTY selection is NOT a validation error here: an unresolvable scope
    # is an AUTHORIZATION decision (403 in `require_scope()`), never a 422 — a
    # 422 would reveal the scope's shape before authorizing.
    empty = QueryRequest(question="What is X?", scope_kind="selection", entries=[])
    assert empty.entries == []

    # A legal selection is accessible as declared, in order.
    mixed = QueryRequest(
        question="What is X?",
        scope_kind="selection",
        entries=[
            {"area_id": "a", "sensitivities": None},
            {"area_id": "b", "sensitivities": ["confidencial"]},
        ],
    )
    assert mixed.entries is not None
    assert [(e.area_id, e.sensitivities) for e in mixed.entries] == [
        ("a", None),
        ("b", ["confidencial"]),
    ]

    # Y la ausencia de `project_id` NO es un error de validacion.
    assert QueryRequest(question="What is X?").question == "What is X?"


def test_query_request_field_is_question_not_query_text() -> None:
    """QueryRequest uses 'question' field (design §2.1) — NOT 'query_text' (old spec).

    El ``project_id`` ausente es el control que impide que el eje viejo
    sobreviva como campo aceptado y silenciosamente ignorado: Pydantic descarta
    las claves desconocidas, asi que un cliente que siga mandandolo obtiene un
    request valido -- lo que NO puede pasar es que el modelo lo exponga como
    atributo, porque entonces algo podria volver a leerlo.
    """
    from mobeats_kb.api.schemas.query import QueryRequest

    req = QueryRequest(question="What is X?", scope_kind="general")
    assert req.question == "What is X?"
    # Should NOT have query_text
    assert not hasattr(req, "query_text")
    assert not hasattr(req, "project_id"), (
        "project_id MUST NOT volver al schema: el eje de autorizacion es el "
        "scope, y un identificador de coleccion escalar seria un segundo eje "
        "vivo y no observado"
    )


def test_query_request_default_top_k() -> None:
    """``top_k`` conserva su default 10 y sus dos cotas.

    Las cotas existen para que un valor invalido se rechace en el borde (422) y
    no llegue al ``LIMIT :k`` de Postgres como un 500.
    """
    from mobeats_kb.api.schemas.query import QueryRequest

    req = QueryRequest(question="test", scope_kind="general")
    assert req.top_k == 10

    with pytest.raises(ValidationError):
        QueryRequest(question="test", scope_kind="general", top_k=0)
    with pytest.raises(ValidationError):
        QueryRequest(question="test", scope_kind="general", top_k=101)


def test_query_response_sources_contain_source_url_and_chunk_index() -> None:
    """Cada elemento de ``sources`` lleva ``source_url`` y ``chunk_index`` (D-citas).

    Cita colgada PREEXISTENTE: el requirement la nombraba y el test no existia.
    El nombre se conserva porque describe exactamente la propiedad; lo que
    faltaba era el test.

    Se asevera sobre ``model_dump()`` y no sobre el objeto: lo que el cliente
    recibe es el JSON serializado, y un campo que sobrevive en el modelo pero se
    pierde al serializar es indistinguible de uno presente si solo se mira el
    atributo.
    """
    from mobeats_kb.api.schemas.query import QueryResponse

    resp = QueryResponse(
        sources=[
            {"source_url": "s3://b/f.pdf", "chunk_index": 3, "text": "..."},
            {"source_url": "s3://b/g.pdf", "chunk_index": 0, "text": "..."},
        ]
    )

    dumped = resp.model_dump()
    assert len(dumped["sources"]) == 2
    for element in dumped["sources"]:
        assert "source_url" in element
        assert "chunk_index" in element


def test_query_response_omits_org_id_and_collection_identifiers() -> None:
    """La respuesta NO filtra ``org_id`` ni ningun identificador de coleccion.

    Control positivo-por-ausencia del parrafo de campos privados de
    ``query-answering §contrato-completo-post-query-json-schema``. Sin el, la
    prohibicion es un MUST que solo existe en prosa.

    ``org_id`` sale del claim JWT y nunca del body ni de la respuesta; un
    identificador de coleccion escalar en el nivel superior seria la "fila
    mentirosa" de ADR-040, porque un scope de Area abarca N carpetas.

    Se afirma sobre el NIVEL SUPERIOR a proposito: los elementos de ``sources``
    describen chunks concretos y pueden nombrar su origen; lo prohibido es que
    la RESPUESTA declare una coleccion como si fuera el scope.
    """
    from mobeats_kb.api.schemas.query import QueryResponse, ScopeNotice

    dumped = QueryResponse(
        answer="una respuesta",
        sources=[{"source_url": "s3://b/f.pdf", "chunk_index": 1}],
        status="ok",
        conversation_id="33333333-3333-3333-3333-333333333333",
        message_id="44444444-4444-4444-4444-444444444444",
        scope_notice=ScopeNotice(unavailable_folder_count=1, unavailable_area_count=0),
    ).model_dump()

    assert "org_id" not in dumped
    # consulta-multi-area-coleccion: the degradation notice is COUNTS only; it
    # never names an area or a folder, so no identifier rides inside it either.
    assert set(dumped["scope_notice"]) == {"unavailable_folder_count", "unavailable_area_count"}
    for forbidden in (
        "project_id",
        "collection_id",
        "collection_ids",
        "source_collection_ids",
        "area_id",
        "scope_kind",
        "entries",
    ):
        assert forbidden not in dumped, (
            f"{forbidden!r} MUST NOT viajar en el nivel superior de QueryResponse: "
            "un scope de Area abarca N carpetas y nombrar una seria una fila que miente"
        )


def test_query_response_scope_notice_is_null_without_degradation() -> None:
    """`scope_notice` is PRESENT and null when nothing is missing (not omitted).

    Triangulated with a degraded response, whose notice carries the two counts
    and nothing else — no names, no ids.
    """
    from mobeats_kb.api.schemas.query import QueryResponse, ScopeNotice

    plain = QueryResponse(answer="a", status="ok").model_dump(mode="json")
    assert "scope_notice" in plain
    assert plain["scope_notice"] is None

    degraded = QueryResponse(
        answer="a",
        status="ok",
        scope_notice=ScopeNotice(unavailable_folder_count=1, unavailable_area_count=2),
    ).model_dump(mode="json")
    assert degraded["scope_notice"] == {"unavailable_folder_count": 1, "unavailable_area_count": 2}


def test_query_response_defaults_contract() -> None:
    """QueryResponse default shape: answer=None, sources=[], status=not_implemented_until_b5."""
    from mobeats_kb.api.schemas.query import QueryResponse

    resp = QueryResponse()
    assert resp.answer is None
    assert resp.sources == []
    assert resp.status == "not_implemented_until_b5"


# ---------------------------------------------------------------------------
# GenerateRequest / GenerateResponse
# ---------------------------------------------------------------------------


def test_generate_request_requires_collection_id() -> None:
    """GenerateRequest requires collection_id."""
    from mobeats_kb.api.schemas.generate import GenerateRequest

    with pytest.raises(ValidationError):
        GenerateRequest()  # missing required fields


def test_generate_request_valid() -> None:
    """GenerateRequest accepts collection_id and template."""
    from mobeats_kb.api.schemas.generate import GenerateRequest

    req = GenerateRequest(collection_id="proj-1", template="report")
    assert req.collection_id == "proj-1"


def test_generate_response_has_job_id_and_status_url() -> None:
    """GenerateResponse has job_id and status_url."""
    from mobeats_kb.api.schemas.generate import GenerateResponse

    resp = GenerateResponse(job_id="job-1", status_url="/jobs/job-1")
    assert resp.job_id == "job-1"
    assert resp.status_url == "/jobs/job-1"


def test_generate_response_requires_job_id() -> None:
    """GenerateResponse requires job_id."""
    from mobeats_kb.api.schemas.generate import GenerateResponse

    with pytest.raises(ValidationError):
        GenerateResponse(status_url="/jobs/job-1")  # missing job_id


# ---------------------------------------------------------------------------
# ValidateRequest / ValidateResponse
# RECONCILIATION: field is "is_valid" (NOT "valid") per design §2.1
# ---------------------------------------------------------------------------


def test_validate_request_requires_collection_id() -> None:
    """ValidateRequest requires collection_id."""
    from mobeats_kb.api.schemas.validate import ValidateRequest

    with pytest.raises(ValidationError):
        ValidateRequest()  # missing required fields


def test_validate_request_valid() -> None:
    """ValidateRequest accepts collection_id."""
    from mobeats_kb.api.schemas.validate import ValidateRequest

    req = ValidateRequest(collection_id="proj-1")
    assert req.collection_id == "proj-1"


def test_validate_response_defaults_contract() -> None:
    """ValidateResponse: is_valid=None, issues=[], status=not_implemented_until_b5.

    RECONCILIATION: field is 'is_valid' (design §2.1) — NOT 'valid' (old spec).
    """
    from mobeats_kb.api.schemas.validate import ValidateResponse

    resp = ValidateResponse()
    # RECONCILIATION: must be is_valid (not valid)
    assert resp.is_valid is None
    assert resp.issues == []
    assert resp.status == "not_implemented_until_b5"
    # Must NOT have a "valid" field — that was the old spec
    assert not hasattr(resp, "valid")


def test_validate_response_field_is_is_valid_not_valid() -> None:
    """ValidateResponse uses 'is_valid' field — this test pins the reconciliation."""
    from mobeats_kb.api.schemas.validate import ValidateResponse

    resp = ValidateResponse(is_valid=True, issues=[], status="not_implemented_until_b5")
    assert resp.is_valid is True
