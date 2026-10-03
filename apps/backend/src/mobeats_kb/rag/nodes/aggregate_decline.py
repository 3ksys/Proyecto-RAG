"""aggregate_decline — pure RAG node returning the explicit refusal shape.

Design D3/Interfaces (tabular-aggregation-guard): when the aggregate_guard node
decides "decline", this node produces the terminal response — a static decline
copy (no interpolation of any tenant value), sources=[], confidence=None.

confidence=None is DELIBERATELY distinct from the zero-hits case's confidence=0.0:
0.0 would claim the retrievers agreed on nothing (a different, false statement) —
here retrieval may have returned many relevant hits; the failure is that an
aggregate answer needs every row and only a sample was retrieved.

Pure node: no I/O, no LLM call, no port dependency. Deterministic regardless of
state contents.

Hexagonal rule: MUST NOT import mobeats_kb.infrastructure or any vendor SDK.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from mobeats_kb.rag.state import RAGState

_DECLINE_ANSWER = (
    "No puedo responder esta pregunta de forma confiable. Requiere un cálculo sobre "
    "todas las filas de una fuente tabular, y la búsqueda recupera solo una muestra de "
    "filas relevantes, no la totalidad: cualquier total, promedio o conteo estaría "
    "calculado sobre una parte. Consultá un valor puntual (por ejemplo, el débito de "
    "una fila o fecha específica) o revisá el archivo original para los totales."
)


def make_aggregate_decline() -> Callable[[RAGState], Awaitable[dict[str, Any]]]:
    """Return an async RAG node producing the static aggregate-refusal response.

    Returns:
        An async callable node returning {"answer": str, "sources": [],
        "confidence": None} — a full terminal state update, unconditionally.
    """

    async def aggregate_decline(state: RAGState) -> dict[str, Any]:
        return {
            "answer": _DECLINE_ANSWER,
            "sources": [],
            # No citations -> an empty provenance ('{}'), visible to every reader (D5).
            "source_collection_ids": (),
            "confidence": None,
        }

    return aggregate_decline
