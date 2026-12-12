"""Run the REAL query_analyzer node over the labeled set and score the routing.

Spec: client-document-inventory §el-ruteo-al-inventario-se-acepta-con-un-set-etiquetado.

No retrieval, no database, no generation: only the analyzer's tool call, which is what
classifies the intent. Each question is classified ``runs`` times (the model is not
deterministic), as a FIRST question (no history).

ACCEPTANCE CRITERION (every clause must hold)
---------------------------------------------
1. No ``query``-labeled question is classified ``inventory`` in ANY run.
2. Every ``must_pass`` positive (the two of the original report) is ``inventory`` in
   EVERY run.
3. The rest of the positives are ``inventory`` in at least 80% of their runs, pooled.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from mobeats_kb.rag.nodes.query_analyzer import make_query_analyzer

if TYPE_CHECKING:
    from collections.abc import Sequence

    from mobeats_kb.infrastructure.ops.evaluate_intents.dataset import LabeledQuestion
    from mobeats_kb.ports.llm_port import LLMPort

#: Minimum pooled rate of the non-``must_pass`` positives, as a fraction (4/5).
_OTHER_POSITIVE_MIN = (4, 5)


@dataclass(frozen=True, slots=True)
class IntentEvaluation:
    runs: int
    #: ``query``-labeled questions classified ``inventory`` in at least one run.
    false_inventory: tuple[str, ...]
    #: ``must_pass`` positives that missed ``inventory`` in at least one run.
    must_pass_failures: tuple[str, ...]
    #: Pooled ``inventory`` rate of the remaining positives (1.0 when there are none).
    other_positive_rate: float
    other_positives_ok: bool

    @property
    def accepted(self) -> bool:
        return not self.false_inventory and not self.must_pass_failures and self.other_positives_ok


async def evaluate(
    questions: Sequence[LabeledQuestion], llm: LLMPort, *, runs: int
) -> IntentEvaluation:
    """Classify every question ``runs`` times with the real analyzer node on ``llm``."""
    analyzer = make_query_analyzer(llm)
    inventory_hits: dict[str, int] = {}
    for question in questions:
        hits = 0
        for _ in range(runs):
            result = await analyzer({"question": question.question})
            hits += result["intent"] == "inventory"
        inventory_hits[question.question] = hits

    false_inventory = tuple(
        q.question for q in questions if q.label == "query" and inventory_hits[q.question] > 0
    )
    must_pass_failures = tuple(
        q.question
        for q in questions
        if q.label == "inventory" and q.must_pass and inventory_hits[q.question] < runs
    )
    others = [q for q in questions if q.label == "inventory" and not q.must_pass]
    total = len(others) * runs
    hits_total = sum(inventory_hits[q.question] for q in others)
    numerator, denominator = _OTHER_POSITIVE_MIN
    return IntentEvaluation(
        runs=runs,
        false_inventory=false_inventory,
        must_pass_failures=must_pass_failures,
        other_positive_rate=(hits_total / total) if total else 1.0,
        # Integer arithmetic: 4 hits in 5 is EXACTLY the limit, not 0.7999999.
        other_positives_ok=hits_total * denominator >= numerator * total,
    )
