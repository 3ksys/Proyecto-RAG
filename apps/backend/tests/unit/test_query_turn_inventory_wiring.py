"""T1 composes the client-inventory reader on ITS connection, after the GUC.

Spec: query-answering §el-reader-del-inventario-corre-sobre-la-conexion-de-t1 and
§los-tunables-del-turno-se-resuelven-una-vez-por-request-detras-de-un-puerto
(``inventory_enabled`` reaches the use case as a value from the resolved tuning).

No database: a recording fake session stands in for T1's transaction, and the use case
is a spy, so the test pins ORDER and IDENTITY (same connection object), which is what
RLS depends on.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from mobeats_kb.ports.query_tuning_port import QueryTuning


class _Conn:
    """The T1 connection: only its identity matters."""


class _Session:
    def __init__(self, conn: _Conn) -> None:
        self._conn = conn

    async def __aenter__(self) -> _Session:
        return self

    async def __aexit__(self, *exc: Any) -> None:
        return None

    @asynccontextmanager
    async def begin(self) -> AsyncIterator[None]:
        yield

    async def connection(self) -> _Conn:
        return self._conn


class _SpyUseCase:
    def __init__(self, sink: dict[str, Any], **kwargs: Any) -> None:
        sink["kwargs"] = kwargs

    async def stream(self, **_kwargs: Any) -> AsyncIterator[Any]:
        from mobeats_kb.application.use_cases.query_knowledge import Completed

        yield Completed({"answer": "a", "sources": [], "confidence": None})


@pytest.mark.asyncio
@pytest.mark.parametrize("enabled", [True, False])
async def test_inventory_reader_runs_on_the_t1_connection_after_the_guc(enabled: bool) -> None:
    from mobeats_kb.api.query_turn import QueryTurn, TurnPlan
    from mobeats_kb.ports.auth_port import Claims

    conn = _Conn()
    order: list[str] = []
    guc_conns: list[Any] = []
    reader_conns: list[Any] = []
    sink: dict[str, Any] = {}

    async def _guc(c: Any, _claims: Any) -> None:
        order.append("guc")
        guc_conns.append(c)

    def _reader(c: Any) -> Any:
        order.append("reader")
        reader_conns.append(c)
        return SimpleNamespace(tag="inventory-reader")

    claims = Claims(sub="auth0|u", org_id="org", project_ids=(), roles={}, jti="j", exp=0, raw={})
    turn = QueryTurn(
        authorized=MagicMock(claims=claims),
        rbac=MagicMock(),
        sm=lambda: _Session(conn),  # type: ignore[arg-type]
        llm=MagicMock(),
        fast_llm=MagicMock(),
        embedding=MagicMock(),
        search=MagicMock(),
        tuning=QueryTuning(inventory_enabled=enabled),
        transport="json",
    )
    plan = TurnPlan(
        question="q",
        top_k=5,
        conversation_id="c",
        conversation_created=False,
        new_conversation=None,
        collection_ids=("col",),
        reauthorization=None,
        history=(),
    )
    with (
        patch("mobeats_kb.api.query_turn.set_tenant_guc", _guc),
        patch("mobeats_kb.api.query_turn.PostgresClientInventoryReader", _reader),
        patch("mobeats_kb.api.query_turn.PgVectorRetrievalAdapter"),
        patch("mobeats_kb.api.query_turn.PostgresSourceFormatReader"),
        patch(
            "mobeats_kb.api.query_turn.QueryKnowledgeUseCase",
            lambda **kw: _SpyUseCase(sink, **kw),
        ),
    ):
        await turn._retrieve_and_generate(plan, lambda _e: None)
    turn.finish()

    assert order == ["guc", "reader"], "the reader is built only after the GUC is armed"
    assert guc_conns == reader_conns == [conn], "one connection: T1's"
    assert sink["kwargs"]["client_inventory_reader"].tag == "inventory-reader"
    assert sink["kwargs"]["inventory_enabled"] is enabled
