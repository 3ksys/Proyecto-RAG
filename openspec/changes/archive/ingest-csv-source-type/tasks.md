# Tasks: Ingest `text/csv` (CSV source type)

> **Size-budget deviation, declared** (matches `design.md`'s own declared deviation and the
> XLSX precedent's `tasks.md`): the generic 530-word budget is exceeded. This change carries
> the RELI-001 registry-resolution pin, a mandatory same-commit tabular-classification drift
> gate, a mandatory same-commit `_FORMAT_META` drift gate, a process-global `csv.field_size_limit`
> race hazard, a load-bearing per-fragment output charge, and three spec/design wording
> reconciliations — each needs explicit traceability that compresses dishonestly below budget.

## Review Workload Forecast

| Field | Value |
|---|---|
| Estimated changed lines (production only, tests excluded) | Slice 1: ~150-180 · Slice 2: ~260-300 · **Total: ~410-480** |
| 400-line budget risk | High (total crosses 400; matches design's own ~450-500 projection: code-only ~280 lines x this repo's observed docstring factor, 1.35x-1.8x) |
| Chained PRs recommended | Yes |
| Suggested split | PR 1 -> PR 2 (chained, sequential) |
| Delivery strategy | ask-on-risk (default; orchestrator to confirm) |
| Chain strategy | pending |

Decision needed before apply: Yes
Chained PRs recommended: Yes
Chain strategy: pending
400-line budget risk: High

Own estimate does NOT land comfortably under 400 in total, so the two-slice split design
recommended is carried forward rather than collapsed to a single PR/lens. Splitting keeps each
slice at ONE review lens (2 lens sweeps total) instead of escalating to full 4R on line count
alone — no risk-category (auth/payments/data-loss/shell/chokepoint) applies here.

### Suggested Work Units

| Unit | Goal | Likely PR | Focused test command | Runtime harness | Rollback boundary |
|---|---|---|---|---|---|
| 1 | `csv_bounds.py` (`RowProjectionBudget`) + five `csv_max_*` `Settings` fields | PR 1 | `uv run pytest tests/unit/test_text_parsers.py -k csv_bounds -q` | N/A — pure unit tests, no external service, no I/O | Delete `csv_bounds.py`; revert the five-field block in `api/settings.py` |
| 2 | `csv_parser.py` + registry entry + `_FORMAT_META`/`_FORMAT_MAX_BYTES` + `TABULAR_CONTENT_TYPES` (chained on PR 1) | PR 2 | `uv run pytest tests/unit/test_text_parsers.py tests/unit/rag/test_tabular_formats.py tests/unit/test_formats_contract.py -q` | `KB_REQUIRE_INTEGRATION=1 uv run pytest` (full suite, once, before merge) | Revert `_REGISTRY`/`_FORMAT_META`/`_FORMAT_MAX_BYTES`/`TABULAR_CONTENT_TYPES` entries (same-commit scope, tasks 3.2-3.4) + delete `csv_parser.py` |

---


### Delivery decision — RESOLVED 2026-08-18: single PR, ONE lens, two exceptions recorded

The `ask-on-risk` gate fired (High budget risk, ~410-480 authored production lines, two-slice
split recommended by design). The user was shown three options with their costs and chose a
**single PR reviewed by ONE lens**. Two explicit exceptions are hereby recorded:

1. **`size:exception`** — the change exceeds the 400-line review budget and ships as one PR.
2. **Review-tier exception** — the repo's rules escalate >400 authored production lines to the
   full 4R set. This change runs **ONE lens** instead. This is a deliberate deviation from
   `openspec/config.yaml`'s review rules, taken under the user's standing directive to
   prioritize development time.

**Why a single PR was faster than two slices**, correcting design's recommendation: design
optimized lens-sweep count (2 slices = 2 sweeps vs 1 PR = 4 sweeps). The user optimizes
DEVELOPMENT TIME, and the 4R lenses run in PARALLEL — measured on the two prior changes, four
concurrent sweeps completed in the time of the slowest, 5-11 minutes. Two slices instead mean
two SEQUENTIAL cycles of apply/verify/review/merge/deploy, roughly doubling wall clock. Slice 1
would also have delivered dead code: `csv_bounds.py` plus five settings that no caller reaches
until slice 2.

**The accepted risk, recorded so it can be checked against what happens**: on the two prior
changes the 4R set found 3 BLOCKERs (XLSX) and 1 CRITICAL (aggregation guard) that had each
survived a green full suite, a passing verify, and prior correction rounds — and in both cases
DIFFERENT lenses found different defects, with little overlap. One lens covers one of those
angles.

**Lens selection: `review-risk`.** With no ceiling test written (an accepted cost of the speed
posture), the only thing standing between the verified 750x quadratic output amplification and
the pod is the per-fragment charge. Whether that charge is bypassable is a resource-exhaustion
question, which is `review-risk`'s territory — and it is the lens that found XLSX's two
bound-bypass BLOCKERs.

Apply runs with `delivery_strategy: single-pr`, `chain_strategy: N/A`, `size:exception: recorded`,
`review_tier_exception: recorded (one lens instead of 4R)`.

## Phase 1: Foundation — bounds module + settings (PR 1)

- [x] 1.1 RED: `tests/unit/test_text_parsers.py` — `RowProjectionBudget.charge_row` /
      `charge_width` / `charge_output` each raise `ParseError` naming their OWN setting at cap,
      pass at/under cap (D1, D2).
- [x] 1.2 GREEN: create `src/mobeats_kb/infrastructure/parsers/csv_bounds.py` —
      `RowProjectionBudget`, three independent counters, format-agnostic (no `Settings` import,
      numbers passed in). Distinct class name from `xlsx_bounds.ProjectionBudget` — a
      wrong-module import must be visible in review, not silent (D1).
- [x] 1.3 Add five `csv_max_*` fields to `api/settings.py` in one block: `csv_max_upload_bytes`
      (6,291,456), `csv_max_columns` (16,384), `csv_max_rows` (1,048,576), `csv_max_field_chars`
      (131,072), `csv_max_output_bytes` (37,748,736 as originally shipped — CORRECTED
      post-apply to 75,497,472 / 72 MiB by the review-risk remediation cycle, see
      `apply-progress.md`; do not cite 37,748,736 as current). Each field carries its design
      derivation AND `NOT MEASURED — conservative` label plus revisit condition, verbatim from
      design's cap table — do not re-derive or round beyond what that remediation already did.
- [x] 1.4 Reconciliation note (spec vs design, carry design's wording): the setting is named
      `csv_max_field_chars`, not the spec's "field **bytes**" wording — CPython's
      `csv.field_size_limit` counts characters, not bytes (D7). Comment this in `settings.py` so
      `sdd-verify` reads it as a documented reconciliation, not a mismatch.

## Phase 2: Core parser — decode, delimiter, header, projection (PR 2, depends on Phase 1)

- [x] 2.1 RED: `tests/unit/test_text_parsers.py` — CSV decode reuses `TXTParser().parse()`
      (never duplicated); a leading UTF-8 BOM is stripped and absent from header label 1.
- [x] 2.2 RED: semicolon-delimited CSV is detected via `csv.Sniffer(delimiters=",;\t|")`; sniff
      failure falls back to comma AND emits a log record observable via `caplog` with
      `otel_enabled=False` (task-must-exist #6 — the log is MANDATORY and primary; a span
      attribute alone is invisible where `otel_enabled` defaults False in code/chart/dev
      profile).
- [x] 2.3 RED: a mis-delimited file where an alternate candidate yields a CONSISTENT >=2-field
      width on every probe row raises `ParseError` naming both delimiters (D4, product decision
      P2 — tagged NOT user-confirmed); a genuine single-column prose CSV (ragged split on the
      wrong delimiter) still ingests.
- [x] 2.4 RED: header detected when row 1 is all non-numeric/non-date text AND >= 1 probe column
      is consistently number/date-typed (reconciliation: spec says "several columns", design
      requires only **one** consistently-typed mismatch column — two would false-reject the
      common `producto, categoria, precio` shape; carry design's wording, not a mismatch); an
      all-text CSV with zero mismatch columns falls back to column-letter labels (accepted-cost
      fallback, D5).
- [x] 2.5 RED: a quoted field spanning two physical lines with an embedded delimiter is one
      logical row, rendered on one line, charged once against the row cap (D8).
- [x] 2.6 RED: C1 line format exact including the terminal sentence-ending character; a chunk
      boundary snaps at a row edge via the real `ChunkingService`.
- [x] 2.7 RED (load-bearing, task-must-exist #5): output cap fires per RENDERED FRAGMENT, before
      the allocation — NOT per line. Assert on an adversarial wide-header shape that peak
      overshoot stays bounded to one fragment (`2 x csv_max_field_chars x 4 B/char`), not one
      full C1 line (a single line can be 2.86 MiB). Reconciliation: spec says "per emitted
      line"; design's per-fragment charge is strictly stronger and satisfies the spec scenario a
      fortiori (D6) — `sdd-verify` should read this as a strengthening, not a divergence.
- [x] 2.8 RED: malformed/undecodable input raises `ParseError`; each of the five caps raises
      `ParseError` naming only its own setting, never another's.
- [x] 2.9 GREEN: create `src/mobeats_kb/infrastructure/parsers/csv_parser.py` — `CSVParser.parse()`:
      input-cap check on `len(raw)` outside `try/except` -> decode via `TXTParser().parse()` ->
      BOM strip -> `Sniffer` (fallback + log per 2.2) -> `io.StringIO(text); del text` -> probe
      buffer (<=5 rows / <=65,536 chars, each charged before buffering) -> D4 single-column check
      -> D5 header inference -> stream remaining rows via `chain(probe, reader)` -> C1 projection
      charging each fragment before append -> exceptions mapped to `ParseError` (own `ParseError`
      re-raised unrelabelled, per D9).
- [x] 2.10 GREEN (task-must-exist #4): set `csv.field_size_limit(_MAX_FIELD_CHARS)` ONCE at
      module import in `csv_parser.py`; `parse()` performs only an idempotent re-assert if the
      effective value drifted. Code comment: NEVER call `csv.field_size_limit()` with a
      per-tenant/per-request/per-call value — the limit is process-global and mutable, and a
      per-parse write would race between concurrent worker tasks (D7, verified).
- [x] 2.11 GREEN: add module logger `logging.getLogger("mobeats_kb.parsers.csv")` — first parser
      module with a logger. The delimiter-fallback log line MUST NOT contain any decoded cell
      value, header label, or sample text (D10 RBAC/tenant-isolation note); a span attribute is
      set only `if trace.get_current_span().is_recording()`, additive to the log, never instead
      of it.

## Phase 3: Registration — atomic same-commit wiring (depends on Phase 2)

- [x] 3.1 RED (task-must-exist #1, RELI-001 lineage): `tests/unit/test_text_parsers.py` —
      `test_parser_factory_returns_csv_parser_for_text_csv` asserts
      `isinstance(ParserFactory().get_parser("text/csv"), CSVParser)` — not merely truthy — AND
      `test_list_supported_types_includes_csv` asserts `"text/csv" in list_supported_types()`.
- [x] 3.2 GREEN — SAME commit as 3.1: add `import CSVParser` +
      `_REGISTRY["text/csv"] = CSVParser()` to `parser_factory.py`; update the roadmap comment at
      `:63-69`.
- [x] 3.3 SAME commit as 3.2 (task-must-exist #2, mandatory): add `"text/csv"` to
      `TABULAR_CONTENT_TYPES` in `rag/tabular_formats.py`. `tests/unit/rag/test_tabular_formats.py`
      fails until this lands — that failure is the drift gate, not a bug. Intended consequence
      (product decision P1, tagged NOT user-confirmed): the aggregation guard declines
      aggregate-style queries over CSV sources, consistent with JSON and XLSX.
- [x] 3.4 SAME commit (task-must-exist #3, drift gate): add
      `_FORMAT_META["text/csv"] = ("CSV", (".csv",))` and
      `_FORMAT_MAX_BYTES["text/csv"] = "csv_max_upload_bytes"` to `api/schemas/formats.py`
      (product decision P4 — tighter 6 MiB per-format cap, tagged NOT user-confirmed). Note: no
      `.tsv` extension entry is added anywhere (product decision P3, tagged NOT user-confirmed —
      `.tsv` stays unselectable in the frontend picker by deliberate omission).
- [x] 3.5 Confirm `test_formats_contract.py` and `tests/unit/rag/test_tabular_formats.py` both
      green only after 3.2-3.4 land together — a partial land turns one of the two drift gates
      red (no partial-commit path is valid).

## Phase 4: Quality gates + docs

- [x] 4.1 Run the four static gates (not cut by the speed posture): `ruff check`,
      `ruff format --check`, `mypy src`, `lint-imports`.
- [ ] 4.2 Full suite once: `cd apps/backend && KB_REQUIRE_INTEGRATION=1 uv run pytest` — compare
      against the pre-change baseline, zero regressions. No memory-ceiling test, no XLSX-scale
      attack corpus (speed cut, declared in design — accepted).
      **Deliberately NOT run in this apply batch** — the orchestrator's explicit speed-posture
      override said "Local test runs: focused only. Do NOT run the full suite — it takes
      ~50-72 minutes locally. The full suite runs in GitLab CI (`test:backend` with pre-warmed
      services, `test:backend:memory`, `test:frontend`), which is the authoritative gate." This
      literal task instruction conflicts with that override; the override wins per the
      orchestrator's own directive. Ran instead: the four static gates (4.1) plus the three
      focused commands from the Suggested Work Units table above (66 tests, all green) plus a
      broad (non-integration) `tests/unit` sweep for extra safety on the shared files touched
      (`parser_factory.py`, `settings.py`) — left running in background, result not required for
      this gate and not blocking. CI's `test:backend`/`test:backend:memory` remain the
      authoritative full-suite gate before merge.
- [x] 4.3 Update `docs/architecture/estado-actual.md` roadmap line for CSV support
      (non-blocking).

## Product decisions carried — NOT user-confirmed

P1 (decline aggregates over CSV via `TABULAR_CONTENT_TYPES`), P2 (hard `ParseError` on the
single-column mis-delimited shape), P3 (`.tsv` out of scope), P4 (tighter 6 MiB per-format
cap) — all four remain open to objection before apply; none is silently promoted to confirmed.

## Deferred — NOT blocking this apply

No memory-ceiling test, no attack-corpus builder at XLSX scale (speed cut, declared). The
300 MiB ceiling — CORRECTED post-apply by the review-risk remediation cycle to a two-branch
`max()` of 166.0 MiB / 253.1 MiB (15.6% margin); the original single-table 259.0 MiB / 13.7%
margin figure is superseded, see `design.md`'s Declared ceiling section and
`apply-progress.md` — stays an ANALYTICAL bound, not a verified one — design's largest
residual risk, accepted per the speed directive.
