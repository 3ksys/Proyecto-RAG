"""aggregate_guard — RAG node that declines aggregate questions over tabular sources.

Design D2/D3 (tabular-aggregation-guard):
  - Calls SourceFormatReaderPort.get_content_types ONLY when intent == "aggregate"
    (zero cost/regression risk on every other query).
  - Decision: "decline" iff intent == "aggregate" AND at least one reranked
    chunk's resolved source content_type is in TABULAR_CONTENT_TYPES; else
    "proceed". Unknown/missing content_type degrades to "proceed".
  - Fail-open (D3): if the port raises ANY exception, the guard sets "proceed"
    AND rag.guard_degraded=True — a guard failure must NEVER manufacture a
    refusal (over-refusal is the highest-severity risk this change avoids).
  - Telemetry (D5): rag.source_formats, rag.tabular_source_present,
    rag.guard_decision, rag.guard_degraded on the rag.aggregate_guard span.
    No tenant data (question text, source names, ids, cell values) attached.

Hexagonal rule: MUST NOT import mobeats_kb.infrastructure or any vendor SDK.
Only the injected SourceFormatReaderPort is used (duck-typed).
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from opentelemetry import trace

from mobeats_kb.rag.state import RAGState
from mobeats_kb.rag.tabular_formats import TABULAR_CONTENT_TYPES

_TRACER_NAME = __name__
_logger = logging.getLogger(__name__)


def make_aggregate_guard(
    source_format_reader: Any,
) -> Callable[[RAGState], Awaitable[dict[str, Any]]]:
    """Return an async RAG node deciding whether to decline an aggregate question.

    Args:
        source_format_reader: An injected SourceFormatReaderPort implementation
            (or duck-typed fake), built by the composition root on the
            already-GUC-armed request connection.

    Returns:
        An async callable suitable for use as a LangGraph node. The node
        returns a partial state dict: {"guard_decision": "decline"|"proceed",
        "source_formats": list[str], "guard_degraded": bool}.
    """

    async def aggregate_guard(state: RAGState) -> dict[str, Any]:
        with trace.get_tracer(_TRACER_NAME).start_as_current_span("rag.aggregate_guard") as span:
            span.set_attribute("rag.node", "aggregate_guard")

            intent = state.get("intent")
            if intent != "aggregate":
                # Zero cost on every other query — the port is never called.
                return {
                    "guard_decision": "proceed",
                    "source_formats": [],
                    "guard_degraded": False,
                }

            # READ-007 (post-apply-review SUGGESTION): this node's format lookup depends
            # on being wired AFTER the reranker in the graph — it reads "reranked_chunks",
            # not "semantic_hits"/"lexical_hits". If ever rewired to run before rerank, this
            # silently no-ops (empty source_ids -> content_types={} -> proceed), not an error.
            chunks = state.get("reranked_chunks") or []
            source_ids = sorted({c.source_id for c in chunks if getattr(c, "source_id", "")})

            guard_degraded = False
            content_types: dict[str, str] = {}
            try:
                if source_ids:
                    content_types = await source_format_reader.get_content_types(source_ids)
            except Exception as exc:  # noqa: BLE001 — D3 fail-open: never let a lookup failure refuse
                guard_degraded = True
                content_types = {}
                # Post-apply-review CRITICAL fix: previously this except swallowed the
                # exception with NO log line at all — the span attribute below was the
                # ONLY surviving signal, and spans are a no-op whenever otel_enabled=False
                # (the code and chart default; only dev exports traces, to signoz-dev).
                # Mirrors retriever.py's _lexical_or_degrade precedent
                # exactly (span attribute AND _logger.warning, never one without the other).
                _logger.warning(
                    "aggregate_guard: get_content_types failed — degrading to proceed "
                    "(guard_degraded=True): %s",
                    exc,
                )

            resolved_formats = sorted(set(content_types.values()))
            tabular_present = any(ct in TABULAR_CONTENT_TYPES for ct in content_types.values())
            decision = "decline" if (not guard_degraded and tabular_present) else "proceed"

            span.set_attribute("rag.source_formats", ",".join(resolved_formats))
            span.set_attribute("rag.tabular_source_present", tabular_present)
            span.set_attribute("rag.guard_decision", decision)
            span.set_attribute("rag.guard_degraded", guard_degraded)

            return {
                "guard_decision": decision,
                "source_formats": resolved_formats,
                "guard_degraded": guard_degraded,
            }

    return aggregate_guard
