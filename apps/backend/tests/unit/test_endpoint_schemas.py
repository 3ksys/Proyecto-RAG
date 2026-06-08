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


def test_query_request_requires_project_id_and_question() -> None:
    """QueryRequest requires both project_id and question fields."""
    from mobeats_kb.api.schemas.query import QueryRequest

    # Missing question
    with pytest.raises(ValidationError):
        QueryRequest(project_id="proj-1")

    # Missing project_id
    with pytest.raises(ValidationError):
        QueryRequest(question="What is X?")


def test_query_request_field_is_question_not_query_text() -> None:
    """QueryRequest uses 'question' field (design §2.1) — NOT 'query_text' (old spec)."""
    from mobeats_kb.api.schemas.query import QueryRequest

    req = QueryRequest(project_id="proj-1", question="What is X?")
    assert req.question == "What is X?"
    assert req.project_id == "proj-1"
    # Should NOT have query_text
    assert not hasattr(req, "query_text")


def test_query_request_default_top_k() -> None:
    """QueryRequest has top_k with default 10."""
    from mobeats_kb.api.schemas.query import QueryRequest

    req = QueryRequest(project_id="proj-1", question="test")
    assert req.top_k == 10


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


def test_generate_request_requires_project_id() -> None:
    """GenerateRequest requires project_id."""
    from mobeats_kb.api.schemas.generate import GenerateRequest

    with pytest.raises(ValidationError):
        GenerateRequest()  # missing required fields


def test_generate_request_valid() -> None:
    """GenerateRequest accepts project_id and template."""
    from mobeats_kb.api.schemas.generate import GenerateRequest

    req = GenerateRequest(project_id="proj-1", template="report")
    assert req.project_id == "proj-1"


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


def test_validate_request_requires_project_id() -> None:
    """ValidateRequest requires project_id."""
    from mobeats_kb.api.schemas.validate import ValidateRequest

    with pytest.raises(ValidationError):
        ValidateRequest()  # missing required fields


def test_validate_request_valid() -> None:
    """ValidateRequest accepts project_id."""
    from mobeats_kb.api.schemas.validate import ValidateRequest

    req = ValidateRequest(project_id="proj-1")
    assert req.project_id == "proj-1"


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
