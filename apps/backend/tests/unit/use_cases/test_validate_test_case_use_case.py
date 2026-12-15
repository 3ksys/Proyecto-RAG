"""Tests for application/use_cases/validate_test_case.py — ValidateTestCaseUseCase.

TDD cycle (F5):
  RED  — these tests fail because the stub doesn't match the new contract.
  GREEN — replace the stub with a real implementation that uses build_graph.

Patch target: mobeats_kb.application.use_cases.validate_test_case.build_graph
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from tests.support.llm_stream import scripted_stream

# ---------------------------------------------------------------------------
# Constructor
# ---------------------------------------------------------------------------


def test_validate_use_case_constructor_accepts_four_ports():
    from mobeats_kb.application.use_cases.validate_test_case import ValidateTestCaseUseCase

    llm = MagicMock()
    embedding = MagicMock()
    search = MagicMock()
    retrieval = MagicMock()

    uc = ValidateTestCaseUseCase(embedding=embedding, search=search, llm=llm, retrieval=retrieval)

    assert uc._embedding is embedding
    assert uc._search is search
    assert uc._llm is llm
    assert uc._retrieval is retrieval


# ---------------------------------------------------------------------------
# execute — happy path
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_validate_use_case_execute_accepts_dict_test_case():
    from mobeats_kb.application.use_cases.validate_test_case import ValidateTestCaseUseCase

    fake_result = {
        "is_valid": True,
        "issues": [],
        "suggestions": None,
        "confidence": 0.9,
    }

    fake_graph = MagicMock()
    fake_graph.ainvoke = AsyncMock(return_value=fake_result)

    with patch(
        "mobeats_kb.application.use_cases.validate_test_case.build_graph",
        return_value=fake_graph,
    ):
        uc = ValidateTestCaseUseCase(
            embedding=MagicMock(),
            search=MagicMock(),
            llm=MagicMock(),
            retrieval=MagicMock(),
        )
        result = await uc.execute(
            test_case={"title": "TC-1", "steps": []},
            collection_ids=("proj-1",),
            org_id="org-1",
            top_k=10,
        )

    assert result["is_valid"] is True


@pytest.mark.asyncio
async def test_validate_use_case_execute_rejects_str_test_case():
    """Passing a string for test_case MUST raise TypeError."""
    from mobeats_kb.application.use_cases.validate_test_case import ValidateTestCaseUseCase

    uc = ValidateTestCaseUseCase(
        embedding=MagicMock(),
        search=MagicMock(),
        llm=MagicMock(),
        retrieval=MagicMock(),
    )
    with pytest.raises(TypeError):
        await uc.execute(
            test_case="not a dict",  # type: ignore[arg-type]
            collection_ids=("proj-1",),
            org_id="org-1",
        )


@pytest.mark.asyncio
async def test_validate_use_case_maps_full_graph_result():
    from mobeats_kb.application.use_cases.validate_test_case import ValidateTestCaseUseCase

    fake_result = {
        "is_valid": False,
        "issues": ["missing step", "wrong assertion"],
        "suggestions": ["add assertion"],
        "confidence": 0.75,
    }

    fake_graph = MagicMock()
    fake_graph.ainvoke = AsyncMock(return_value=fake_result)

    with patch(
        "mobeats_kb.application.use_cases.validate_test_case.build_graph",
        return_value=fake_graph,
    ):
        uc = ValidateTestCaseUseCase(
            embedding=MagicMock(),
            search=MagicMock(),
            llm=MagicMock(),
            retrieval=MagicMock(),
        )
        result = await uc.execute(
            test_case={"title": "TC-2"},
            collection_ids=("proj-1",),
            org_id="org-1",
        )

    assert result["is_valid"] is False
    assert result["issues"] == ["missing step", "wrong assertion"]
    assert result["suggestions"] == ["add assertion"]
    assert result["confidence"] == 0.75


@pytest.mark.asyncio
async def test_validate_use_case_returns_none_confidence_when_missing():
    """Graph result without 'confidence' key -> result confidence is None, no KeyError."""
    from mobeats_kb.application.use_cases.validate_test_case import ValidateTestCaseUseCase

    fake_result = {
        "is_valid": True,
        "issues": [],
        # no 'suggestions', no 'confidence' — test graceful .get()
    }

    fake_graph = MagicMock()
    fake_graph.ainvoke = AsyncMock(return_value=fake_result)

    with patch(
        "mobeats_kb.application.use_cases.validate_test_case.build_graph",
        return_value=fake_graph,
    ):
        uc = ValidateTestCaseUseCase(
            embedding=MagicMock(),
            search=MagicMock(),
            llm=MagicMock(),
            retrieval=MagicMock(),
        )
        result = await uc.execute(
            test_case={"title": "TC-3"},
            collection_ids=("proj-1",),
            org_id="org-1",
        )

    assert result["confidence"] is None
    assert result["suggestions"] is None


# ---------------------------------------------------------------------------
# Per-node LLM (cost optimization): fast_llm drives ONLY query_analyzer here;
# the validator stays on the primary/strict llm (the safety net).
# ---------------------------------------------------------------------------


def test_validate_use_case_accepts_fast_llm():
    from mobeats_kb.application.use_cases.validate_test_case import ValidateTestCaseUseCase

    llm = MagicMock()
    fast = MagicMock()
    uc = ValidateTestCaseUseCase(
        embedding=MagicMock(), search=MagicMock(), llm=llm, retrieval=MagicMock(), fast_llm=fast
    )
    assert uc._fast_llm is fast


def test_validate_use_case_fast_llm_defaults_to_llm():
    from mobeats_kb.application.use_cases.validate_test_case import ValidateTestCaseUseCase

    llm = MagicMock()
    uc = ValidateTestCaseUseCase(
        embedding=MagicMock(), search=MagicMock(), llm=llm, retrieval=MagicMock()
    )
    assert uc._fast_llm is llm


@pytest.mark.asyncio
async def test_validate_passes_fast_to_analyzer_keeps_validator_primary():
    """execute() wires query_analyzer_llm=fast; validator must stay on the primary llm."""
    from mobeats_kb.application.use_cases.validate_test_case import ValidateTestCaseUseCase

    llm = MagicMock()
    fast = MagicMock()
    captured: dict = {}

    def _fake_build_graph(**kwargs):
        captured.update(kwargs)
        g = MagicMock()
        g.ainvoke = AsyncMock(return_value={"is_valid": True, "issues": []})
        return g

    with patch(
        "mobeats_kb.application.use_cases.validate_test_case.build_graph",
        side_effect=_fake_build_graph,
    ):
        uc = ValidateTestCaseUseCase(
            embedding=MagicMock(),
            search=MagicMock(),
            llm=llm,
            retrieval=MagicMock(),
            fast_llm=fast,
        )
        await uc.execute(test_case={"title": "TC"}, collection_ids=("p",), org_id="o")

    assert captured["llm"] is llm
    assert captured["query_analyzer_llm"] is fast
    # The validator is the safety net — it must NOT be downgraded to the fast model.
    assert captured.get("validator_llm", llm) is llm
    assert captured.get("validator_llm", llm) is not fast


# ---------------------------------------------------------------------------
# tabular-aggregation-guard cross-endpoint wiring (post-apply-review W4)
#
# validate_test_case.py builds the graph with NO source_format_reader while
# aggregate_guard_enabled defaults to True and the SHARED analyzer enum now
# permits "aggregate". If a validate-flow question is ever classified
# "aggregate", the guard node would call `None.get_content_types(...)` ->
# AttributeError, masked by the guard's blanket except as guard_degraded=True
# (indistinguishable from a real DB failure), and the request strands at
# "generator" instead of "validator" (is_valid never gets set). Fix: the
# validate graph is built with aggregate_guard_enabled=False.
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_validate_use_case_builds_graph_with_guard_disabled():
    """execute() MUST pass aggregate_guard_enabled=False to build_graph.

    This is the actual fix: the validate endpoint never wires a
    source_format_reader, so the guard must never be armed for this graph at
    all, regardless of what the shared analyzer enum permits.
    """
    from mobeats_kb.application.use_cases.validate_test_case import ValidateTestCaseUseCase

    captured: dict = {}

    def _fake_build_graph(**kwargs):
        captured.update(kwargs)
        g = MagicMock()
        g.ainvoke = AsyncMock(return_value={"is_valid": True, "issues": []})
        return g

    with patch(
        "mobeats_kb.application.use_cases.validate_test_case.build_graph",
        side_effect=_fake_build_graph,
    ):
        uc = ValidateTestCaseUseCase(
            embedding=MagicMock(), search=MagicMock(), llm=MagicMock(), retrieval=MagicMock()
        )
        await uc.execute(test_case={"title": "TC"}, collection_ids=("p",), org_id="o")

    assert captured.get("aggregate_guard_enabled") is False
    assert captured.get("source_format_reader") is None


@pytest.mark.asyncio
async def test_validate_use_case_survives_aggregate_misclassification_with_no_reader_wired():
    """REAL build_graph (not mocked): an analyzer that classifies "aggregate" for a
    validate-flow question must NOT crash with an AttributeError from a None
    source_format_reader, and must NOT strand the request — it degrades to the
    generator exactly like a "query" misclassification already did before this
    change (recorded, pre-existing failure mode; not something this change
    introduces or is responsible for fixing).
    """
    from mobeats_kb.application.use_cases.validate_test_case import ValidateTestCaseUseCase
    from mobeats_kb.ports.llm_port import LLMPort, LLMResult
    from mobeats_kb.ports.retrieval_port import RetrievedChunk

    llm = AsyncMock(spec=LLMPort)
    # The shared analyzer tool call classifies this validate-flow question as
    # "aggregate" (a real possibility now that the enum is shared).
    llm.generate_tool = AsyncMock(return_value={"intent": "aggregate", "filters": {}})
    llm.stream_with_usage = scripted_stream(LLMResult(text="generator answer"))

    embedding = AsyncMock()
    embedding.embed = AsyncMock(return_value=MagicMock(values=(0.1,) * 1024))
    retrieval = AsyncMock()
    # A chunk WITH a source_id set — if the guard ran, it would call the (None)
    # source_format_reader and raise AttributeError.
    retrieval.semantic_search = AsyncMock(
        return_value=[
            RetrievedChunk(
                chunk_id="c1",
                text="t",
                source_url="s",
                chunk_index=0,
                score=0.9,
                source_id="src-1",
            )
        ]
    )
    search = AsyncMock()
    search.lexical_search = AsyncMock(return_value=[])

    uc = ValidateTestCaseUseCase(embedding=embedding, search=search, llm=llm, retrieval=retrieval)

    # Must NOT raise (no AttributeError from a None source_format_reader).
    result = await uc.execute(test_case={"title": "TC"}, collection_ids=("p",), org_id="o")

    # Degrades to generator (is_valid absent) — same class of pre-existing behavior
    # as a "query" misclassification, not a new crash.
    assert result["is_valid"] is None


@pytest.mark.asyncio
async def test_validate_test_case_builds_the_graph_without_inventory():
    """The validate flow wires no inventory reader, so the path MUST stay off: an
    ``inventory`` misclassification degrades to the generator, as it did before."""
    from mobeats_kb.application.use_cases.validate_test_case import ValidateTestCaseUseCase

    captured: dict = {}

    def _fake_build_graph(**kwargs):
        captured.update(kwargs)
        g = MagicMock()
        g.ainvoke = AsyncMock(return_value={"is_valid": True, "issues": []})
        return g

    with patch(
        "mobeats_kb.application.use_cases.validate_test_case.build_graph",
        side_effect=_fake_build_graph,
    ):
        uc = ValidateTestCaseUseCase(
            embedding=MagicMock(), search=MagicMock(), llm=MagicMock(), retrieval=MagicMock()
        )
        await uc.execute(test_case={"title": "TC"}, collection_ids=("p",), org_id="o")

    assert captured.get("inventory_enabled") is False
    assert captured.get("client_inventory_reader") is None
