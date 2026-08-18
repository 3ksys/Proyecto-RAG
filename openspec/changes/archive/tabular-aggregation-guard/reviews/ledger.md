# Review Ledger — `tabular-aggregation-guard`

Bounded review, full 4R. Target: base HEAD `04b674a` plus the change's working tree.
Four read-only lens sweeps, one correction transaction, one scoped fix-delta validation
that **escalated** and was resolved by explicit maintainer authorization.

## Lens selection

HIGH tier → four initial lens sweeps. The trigger was NOT size: at ~507 authored
production lines the change is above the 400-line budget, but the mandating rule is that
`rag/graph.py` is a **chokepoint every chat query traverses**, and the repo's review rules
trigger 4R on a chokepoint at ANY size. The change also introduces a new failure mode — an
incorrect refusal — that is invisible when it fires.

## Evidence routing

Every severe finding was `deterministic` and became `corroborated` with proof. **No refuter
operation was required** — the contract routes only INFERENTIAL severe findings to the single
refuter batch, and none remained (the inferential findings were all WARNING-tier `info`).

## The CRITICAL — the fail-open was invisible on every active channel

Three lenses reached this independently, each contributing a layer the others lacked
(RESIL-001 at CRITICAL; RISK-001, READ-002 and RELI-003 as the same defect seen from
observability, state-contract and reliability angles). Three stacked facts, each verified:

1. `aggregate_guard.py`'s `except Exception` swallowed the failure with **no log line** — the
   module imported no logger at all, against the `retriever.py:86-89` precedent that
   `design.md` itself named as the pattern being reused. That precedent does BOTH halves:
   span attribute AND `_logger.warning`. The guard shipped only the span half.
2. The returned `guard_degraded` key was **not declared in `RAGState`**, and langgraph
   silently FILTERS undeclared keys out of merged state — verified against the installed
   library source (`langgraph/graph/state.py:1439-1449`: `output_keys = list(self.builder.channels)`).
   No downstream consumer could ever read it, while the node's docstring advertised it as
   returned state.
3. The sole surviving signal was therefore a span attribute — and `otel_enabled` defaults to
   **False** in code (`settings.py:195`), in the chart default (`values.yaml:337-338`) AND in
   the dev profile (`values-dev.yaml:124-125`). Only `values-aws.yaml` enables it. In the
   environment where this change was validated, the tracer is a no-op.

Net effect: the guard — the safety control this change exists to add — could be permanently
disabled (an un-injected reader, an erroring DB) with every request returning 200 and **zero
operator signal**. Fail-open is the correct design; MUTE fail-open is not.

**FIXED**: `guard_degraded: bool` declared in `RAGState` (which is `total=False`, so no
existing construction broke), a module logger plus `_logger.warning` inside the same `except`
block that sets the flag, and a RED test proven failing both ways first — `KeyError` on the
graph's final state, and an empty caplog. The state-survival assertion runs against
`ainvoke`'s final state, not the node's return value.

## WARNINGs and SUGGESTIONs — all `info`, all fixed

| id | severity | claim | disposition |
|---|---|---|---|
| READ-001 + RESIL-003 | WARNING | The kill-switch docstring promised an operator "no code change, no redeploy", but `AGGREGATE_GUARD_ENABLED` was plumbed into NO chart surface (zero hits under `charts/`), and `get_settings()` is `@lru_cache`, so even a plumbed change needs a pod restart. Doubly false mid-incident. | FIXED — env var plumbed into the ConfigMap, docstrings corrected to "no code change / no rebuild, restart required", flag logged at graph build. **Introduced SCOPED-001 — see below.** |
| RELI-001 | WARNING | The reconciled `rag-graph` spec prose required tabularity recorded BEFORE `route_after_rerank`; the code routes `aggregate` → guard node unconditionally and resolves tabularity downstream. **This error was the ORCHESTRATOR's**, introduced by its own post-apply reconciliation pass, not by apply. | FIXED — spec now describes the real two-function mechanism, with an erratum naming the prior wrong prose |
| RELI-002 | WARNING | The spec required source-format telemetry on every query "whether or not refused"; the implementation emits it only inside the guard (aggregate intent only), and the covering test asserted the OPPOSITE while verify recorded it COMPLIANT | FIXED — spec relaxed to match the correct, cheaper implementation; no per-query port call was added |
| RELI-004 | WARNING (inferential) | `/validate/test-case` built the graph with NO `source_format_reader` while the guard defaulted enabled and the shared enum now permits `aggregate`, so a validate request classified aggregate stranded as `is_valid=null` while masking a `None`-port programming error as a degraded lookup | FIXED — `aggregate_guard_enabled=False` on the validate build, pinned by a captured-kwargs test |
| RELI-005 | WARNING | The `_SYSTEM_PROMPT` TIEBREAK is the ONLY production mechanism keeping aggregate-sounding single-record questions out of the refusal path, and no test referenced it — the near-miss suite injects at the seam, so it cannot catch the prompt's deletion | FIXED — test asserts the tiebreak's marker, direction and rationale; proven able to fail by neutering the prompt |
| READ-003 | WARNING | Vacuous assertion: two tests asserted `llm.generate.assert_not_called()`, but NO node ever calls `generate` (the generator calls `generate_with_usage`, analyzer and validator call `generate_tool`), so it passed unconditionally — even if the decline path were rewired straight to the generator | FIXED — replaced with `generate_with_usage`, sensitivity proven |
| READ-004 | WARNING | i18n drift already observable: `es.json` said "Sin dato de concordancia" while the component rendered "Sin dato", and the keys are read by no component | FIXED — key values aligned to the rendered literals, deliberate non-wiring documented at the component. Wiring `useTranslations` remains pre-existing debt |
| READ-005 | WARNING | The `confidence` removal hazard was documented on the frontend test but not on the backend schema where a removal would be authored | FIXED — full hazard chain added at the schema site |
| RESIL-005 | WARNING | `verify.md` froze `build_exit_code: 1` for a ruff failure the orchestrator had already fixed — the record described a tree that no longer existed | FIXED by the orchestrator via an addendum that snapshot-scopes the frozen evidence |
| READ-006..009 | SUGGESTION | Docstring gaps (`query_knowledge.py`), the guard node's undocumented position dependency, a missing reverse backlink from the parser registry to the tabular tripwire, and a settings section header that orphaned `bedrock_embedding_model` under the guard's header | All FIXED |

## Scoped fix-delta validation — `escalate`, then resolved

Verdict: **`escalate`** on a fix-CAUSED CRITICAL.

**SCOPED-001 — the newly plumbed kill switch could not be turned off.** The W1 correction
added:

```yaml
AGGREGATE_GUARD_ENABLED: {{ (.Values.appConfig).aggregateGuardEnabled | default true | quote }}
```

Helm's `default` is sprig's `dfault`, which substitutes the default whenever the value is
**empty**, and sprig's emptiness check treats boolean `false` as empty. So
`false | default true` evaluates to `true`, always. Setting `aggregateGuardEnabled: false`
rendered `AGGREGATE_GUARD_ENABLED: "true"` with no warning and no lint or template error.

This was the change's documented emergency lever against its own highest-severity risk
(over-refusal in production). An operator following the documented mitigation exactly —
change the value, restart the pod — would have seen the build-time log still print
`aggregate_guard_enabled=True` with no indication their change was discarded. The correction
that made the switch's DOCSTRING honest simultaneously made the SWITCH inert.

The validator was read-only and labelled the claim `NOT VERIFIED by execution`, deriving it
from documented sprig semantics. The orchestrator ran the decisive command and reproduced it
exactly. Per the bounded-review contract the correction budget was consumed, so `escalate` was
terminal and the decision went to the maintainer.

**Resolution — explicit maintainer authorization.** `| default true` was dropped; the default
lives in `values.yaml` alone. Verified by execution in all three directions:

```
default        -> AGGREGATE_GUARD_ENABLED: "true"
--set ...=false -> AGGREGATE_GUARD_ENABLED: "false"
--set ...=true  -> AGGREGATE_GUARD_ENABLED: "true"
helm lint       -> 1 chart linted, 0 failed
```

A missing key now renders `""` and fails loudly at pod startup on a pydantic bool parse error,
chosen deliberately over re-introducing any defaulting in the template. The coverage gap that
let it through is recorded: the W1 evidence was a single `helm template` render of the DEFAULT
case — for a toggle, the only render that proves anything is the non-default one.

## What the lenses CLEARED with evidence

Recorded because a reasoned clearance is worth as much as a finding:

- **Org-boundary safety of the new SQL path**: parameterised `WHERE id = ANY(:ids)`, no
  interpolation; no `org_id` predicate by design because `sources` has FORCE ROW LEVEL
  SECURITY with a tenant policy, the runtime role lacks `BYPASSRLS`, and the reader is
  constructed after `set_tenant_guc` on the same request connection with `org_id` bound from
  claims. Fail-closed-without-GUC is proven at integration level against the real app role.
- **The near-miss suite genuinely bounds over-refusal**: it asserts the generator's exact
  answer text and non-empty `sources` / non-null confidence, and spies the port to prove it is
  never touched for `intent="query"` — not merely that nothing raised.
- **The tripwire imports the real `parser_factory._REGISTRY`** and asserts an exact partition.
- **`confidence=None` survives to the wire**: proven through the real router, adapter and
  Postgres, with `"confidence" in body` asserted alongside `is None`.
- **All four rolling-deploy combinations are safe** via `retrieval_agreement ?? confidence`.
- **The decline copy has zero interpolation** — the unbounded-attacker-string class of defect
  found in the XLSX review is absent here.
- Every failure shape of the new round trip (exception, timeout, empty result, absent id, NULL
  content_type) converges on `proceed`; `CancelledError` correctly propagates.

## Final evidence

Run by the orchestrator on the final tree, not taken from a phase report:

- `KB_REQUIRE_INTEGRATION=1 uv run pytest` → **1467 passed, 1 skipped, exit 0**, 2966.96s,
  coverage 89% (+4 tests versus the pre-correction baseline of 1463 — exactly the tests the
  correction added)
- `ruff check .`, `ruff format --check .` (289 files), `mypy src` (136 files),
  `lint-imports` (3 contracts) → all green
- Frontend suite → 489 passed, 2 pre-existing skips, 0 failures
- `helm lint` → clean; the kill switch verified in all three render directions

## Open items

- **Aggregate-query volume remains unmeasured** — and that is the point: this change's
  telemetry (`rag.intent`, already emitted on every query) is the instrument that will finally
  measure it. The four deferred options (retrieve-all-rows for a bounded source, ingest-time
  precomputed aggregates, a structured-query path, completeness-aware confidence
  recalibration) are gated on that measurement, with the decision criterion recorded in
  `design.md`.
- **Non-tabular aggregates stay unguarded by construction** — recorded exposure, not a defect.
  The same structural failure applies to, for example, counting over transcripts.
- Wiring `useTranslations` into `ConfidenceBadge` is pre-existing debt (the badge hardcoded
  its wording before this change).
- Two stale descriptive phrases remain inside `verify.md`'s frozen as-reviewed record,
  contradicted by later lines in the same file and by this ledger; recorded as `info`.

## Provenance note

This review was orchestrated directly with the four lens agents rather than through the native
review tooling, so **no content-bound `receipt.json` exists for it**. Lifecycle gates have no
receipt to validate, and durable receipt reuse must not be claimed. This file, together with
`verify.md`, `apply-progress.md` and the Engram records, is the review's evidence.
