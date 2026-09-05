"""Unit tests for the aggregate_decline RAG node — tabular-aggregation-guard.

Spec: aggregate-query-guard §refusal-response-declines-explicitly-and-guides-reformulation

Pure node, no fakes: static decline copy, sources=[], confidence=None (distinct from
the zero-hits case where confidence=0.0 — a number attached to a non-answer would
repeat the exact misreading this change exists to fix).
"""

from __future__ import annotations

from typing import Any

import pytest


@pytest.mark.asyncio
async def test_decline_node_returns_explicit_answer_empty_sources_and_none_confidence() -> None:
    from mobeats_kb.rag.nodes.aggregate_decline import make_aggregate_decline

    decline = make_aggregate_decline()
    state: dict[str, Any] = {"question": "¿Cuál es el total de débitos del período?"}
    result = await decline(state)  # type: ignore[arg-type]

    assert isinstance(result["answer"], str)
    assert result["answer"]  # non-empty
    assert result["sources"] == []
    assert result["confidence"] is None


@pytest.mark.asyncio
async def test_decline_node_answer_states_the_limitation_and_a_reformulation() -> None:
    """The decline copy must explain WHY (sample, not full row set) and point to an
    answerable reformulation (a specific row/filter or the original file)."""
    from mobeats_kb.rag.nodes.aggregate_decline import make_aggregate_decline

    decline = make_aggregate_decline()
    result = await decline({"question": "any"})  # type: ignore[arg-type]

    answer = result["answer"].lower()
    # States the limitation: needs every row / only a sample was retrieved.
    assert "fila" in answer or "row" in answer
    # Points to a reformulation.
    assert "consult" in answer or "pregunt" in answer or "revis" in answer


@pytest.mark.asyncio
async def test_decline_node_output_does_not_interpolate_any_state_value() -> None:
    """Multi-tenancy/RBAC binding item: the decline copy is a static literal — no
    tenant value (question text, org/project ids) is ever interpolated into it."""
    from mobeats_kb.rag.nodes.aggregate_decline import make_aggregate_decline

    decline = make_aggregate_decline()
    tenant_marker = "ORG_SECRET_MARKER_should_never_leak"
    state: dict[str, Any] = {
        "question": tenant_marker,
        "collection_ids": (tenant_marker,),
        "org_id": tenant_marker,
    }
    result = await decline(state)  # type: ignore[arg-type]

    assert tenant_marker not in result["answer"]


@pytest.mark.asyncio
async def test_decline_node_output_is_deterministic() -> None:
    """Same static copy regardless of state contents (pure node, no I/O)."""
    from mobeats_kb.rag.nodes.aggregate_decline import make_aggregate_decline

    decline = make_aggregate_decline()
    r1 = await decline({"question": "q1"})  # type: ignore[arg-type]
    r2 = await decline({"question": "q2"})  # type: ignore[arg-type]

    assert r1["answer"] == r2["answer"]
