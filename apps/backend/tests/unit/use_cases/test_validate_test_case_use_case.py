"""Tests for application/use_cases/validate_test_case.py — ValidateTestCaseUseCase.

TDD cycle (F5):
  RED  — these tests fail because the stub doesn't match the new contract.
  GREEN — replace the stub with a real implementation that uses build_graph.

Patch target: mobeats_kb.application.use_cases.validate_test_case.build_graph
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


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
            project_id="proj-1",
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
            project_id="proj-1",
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
            project_id="proj-1",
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
            project_id="proj-1",
            org_id="org-1",
        )

    assert result["confidence"] is None
    assert result["suggestions"] is None
