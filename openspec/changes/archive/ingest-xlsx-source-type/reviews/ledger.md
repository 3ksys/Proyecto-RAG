# Review Ledger — `ingest-xlsx-source-type`

Bounded review, full 4R. Target: base HEAD `a79457e` plus the change's working tree
(now commits `092b87e`, `05e4ffb`, `827da72`). Read-only lens sweeps, one correction
transaction, one scoped fix-delta validation.

## Lens selection

HIGH tier → four initial lens sweeps (risk, resilience, reliability, readability).
Two independent triggers: ~596 authored PRODUCTION lines at review time (above the
400-line budget; test lines are excluded by policy), and a resource-exhaustion / DoS
surface in a worker that parses attacker-supplied files.

## Evidence routing

Every severe finding was `deterministic` and became `corroborated` with proof.
**No refuter operation was required** — the contract routes only INFERENTIAL severe
findings to the single refuter batch, and none remained. READ-002 arrived `inferential`
from the readability lens, but the reliability lens derived it deterministically from
openpyxl source and the orchestrator confirmed it by execution.

## Frozen findings

### BLOCKER

**RISK-001** (risk, deterministic) — The shared-strings resolver matched `Override`
namespace-qualified, while openpyxl matches by LOCAL NAME only (`localname(el)` in
`descriptors/serialisable.py`). A differently-namespaced or unnamespaced Override made
the resolver return `None` → charge 0 → the bound read zero bytes, while
`ExcelReader.read_strings()` still resolved it and materialized the table.
**FIXED** — local-name-only matching, pinned by parity tests that use openpyxl's own
code as the oracle.

**RISK-002** (risk, deterministic) — The resolver stripped the leading slash
CONDITIONALLY; openpyxl does `ct.PartName[1:]` UNCONDITIONALLY (`reader/excel.py:145`).
A manifest declaring a slashless PartName made the bound charge a decoy member of a few
bytes while openpyxl opened the real oversized one.
**FIXED** — unconditional slice; covered by the same parity tests.

**RESIL-001** (resilience, deterministic; = RISK-003 at CRITICAL) —
`[Content_Types].xml` was read whole and DOM-parsed with no cap. The `archive_bounds`
cap is cumulative across members with no per-member limit, so a single 176 MiB manifest
of repeated Override elements was admissible, deflated to roughly 180 KB (under the
upload cap), and cost on the order of 0.9–1.6 GB of heap before `load_workbook`. With
`max_jobs=1` at a 1536Mi pod limit that is an OOMKill, i.e. SIGKILL: no handler runs, no
error is persisted, and arq redelivers — one upload yields multiple pod kills, each
stalling the single-slot queue for every tenant.
**FIXED** — chunked byte cap (`xlsx_max_content_types_bytes`) plus an element cap
charged at ANY depth; the new ceiling term M was added explicitly, not absorbed.

### CRITICAL

**READ-002 / RELI-002** (readability + reliability, deterministic — reproduced by
execution) — `_render_line` indexed `header[i]`, assuming every emitted row has row 1's
width. openpyxl guarantees constant width only when the sheet declares a `<dimension>`;
absent it, `_get_row` falls back to a per-row width and rows are ragged. Repro: row
widths `[1, 2]`, `builtins.IndexError: list index out of range` escaping `parse()`. Not
an attack-only shape — tools routinely omit `<dimension>` — and the caller mislabelled
it `parse_failed` (corrupted or unsupported format) for a perfectly valid file.
**FIXED** — ragged rows handled in both directions; READ-005 folded in.

**RESIL-002** (resilience, deterministic; = RISK-004 at WARNING) — Attacker-controlled
`PartName` was interpolated unbounded into a `ParseError`, then logged and written
untruncated into the tenant's `sources.config` error field.
**FIXED** — truncation at 200 characters.

**RELI-001** (reliability, deterministic) — No ceiling-corpus shape drove projected
output near `xlsx_max_output_bytes`. The `2*O` term is 57% of the branch-2 total but was
exercised at roughly 36% of budget, so the ceiling was not tested at the shape it was
derived for.
**FIXED** — new fixture reaching 93.9% of the cap.

**RELI-003** (reliability, deterministic) — The new `_FORMAT_MAX_BYTES` XLSX entry
changed two externally visible contracts (the value the formats endpoint advertises and
the upload 413 threshold) with zero test coverage, while markdown and JSON had theirs
pinned. A wrong attribute name there would have 500'd the formats endpoint with the whole
suite green.
**FIXED** — pinned test plus drift-gate extension to `_FORMAT_MAX_BYTES`.

### WARNING and SUGGESTION (info — never blocked approval)

All were fixed; several share a root cause with the severe findings.

- **RELI-004** — The spec names a formula-only workbook among the ceiling corpus shapes;
  none existed. It is the only shape exercising the D-P2 retry, so that path's peak was
  unmeasured. `sdd-verify` had recorded the scenario COMPLIANT. FIXED; measured
  115,811,738 B (110.45 MiB), 63.18% margin.
- **RESIL-003** (inferential) — `del workbook` cannot force release, because
  `Workbook._sheets → ReadOnlyWorksheet.parent → Workbook` is a reference cycle, so the
  retry's second peak might ride on the first load's retained table and cut the margin
  from 6.74% to about 0.77%. MEASURED; the worst case was NOT confirmed — 63.18% margin.
- **RELI-005 / READ-001 / RESIL-004** — Non-`ParseError` types escaped `parse()`,
  contradicting its own docstring and the `Parser` ABC. FIXED — exception boundary
  widened following the `docx_parser.py` precedent.
- **RELI-006** — An under-declared `<dimension>` makes openpyxl silently drop cells
  beyond the declared max column; untested. FIXED — documented and tested.
- **READ-003** — The trailing period is load-bearing cross-module coupling: it is the
  only signal that snaps a chunk boundary to a row edge, because `ChunkingService`
  tokenizes with `text.split()` before checking the last character of a token. It was
  documented only in artifacts that get archived. FIXED — documented at `_render_line`.
- **READ-004** — The test standing in for the row-edge chunk-boundary scenario redefined
  chunk boundary as the 64 KiB governed-READ chunking, an unrelated mechanism, and no
  XLSX test touched `ChunkingService` — so the property C1 was chosen for was untested.
  FIXED — a real `ChunkingService` boundary test.
- **RISK-005** — No test asserted PARITY between the resolver and openpyxl's own
  resolution, and the corpus could emit exactly one manifest shape. This is the mechanism
  by which RISK-001 and RISK-002 passed CI green. FIXED — parity tests over adversarial
  manifests.
- **RELI-007** — No test pinned the output cap's charge-before-allocate property. FIXED.
- **READ-005** — A dead duplicate column-letter fallback was computed and discarded.
  FIXED — folded into READ-002.

## Scoped fix-delta validation

Verdict: **`approve`**.

The validator re-walked openpyxl's resolution on NINE divergence axes beyond the two
reported — first-match order, Override versus Default, a manifest with no direct-child
Override, nested Override, missing or empty PartName, namespaced attributes, duplicate
zip members, and others — and found parity or fail-closed on every one. The single real
divergence is fail-CLOSED: a DTD/entity-bearing manifest is rejected here (defusedxml)
where openpyxl would accept it, which rejects a file rather than admitting a bypass. It
also recomputed the ceiling to the byte and confirmed the new term M was ADDED rather
than absorbed into the prior margin.

Two `info` rows were raised, both closed:

- **SCOPED-001** (deterministic) — The new M term's comment cited a
  `test_xlsx_memory_ceiling.py` oversized-manifest corpus entry that did not exist, its
  measured figure appeared in no appendix, and the module docstring still carried pre-M
  numbers. FIXED — the entry was added so the citation is true, the figure corrected to
  252,566 B and traced to APPENDIX M8, and every stale number updated.
- **SCOPED-002** (inferential) — The element cap charged only direct children of the
  manifest root, so deeper nesting was bounded by the byte cap alone; the estimated real
  worst-case M was nearer 10 MB than the declared 1 MiB. FIXED structurally — every
  element is charged at any depth. An off-by-one that this fix itself introduced was
  caught and pinned with a regression test. The deep-nesting ceiling COST remains NOT
  MEASURED; the bypass is closed.

## Ceiling model

```
max( 6.745*S + F + M , 2.667*S + F + M + 485*R + 2*O + 131,072 )
= 294,382,545 B against a 300 MiB tracemalloc anchor, margin 20,190,255 B (6.418%)
```

Verified to the byte. `M` is a floor for legitimate manifests, not a bound under deep
nesting — see SCOPED-002.

## Final evidence

Run by the orchestrator on the final tree, not taken from a phase report:

- `KB_REQUIRE_INTEGRATION=1 uv run pytest` → **1416 passed, 1 skipped, exit 0**,
  2269.68s, coverage 89%
- memory-ceiling suite (`-m memory`, 7 entries) → 7 passed, 885.28s
- `ruff check`, `ruff format --check` (275 files), `mypy src` (131 files),
  `lint-imports` (3 contracts) → all green

## Open items

- **OQ-1 — Linux `VmHWM` for one at-cap job: NOT MEASURED.** Every RSS-class figure on
  record is Windows `PeakWorkingSetSize`, which is not comparable to the 1536Mi pod limit
  or the 851.3 MiB Linux baseline. The 300 MiB ceiling is a policy anchor on
  `tracemalloc`, not a pod-verified guarantee. Closeable only in a Linux environment.
- D-P1 (header-row heuristic) and D-P4 (all-empty workbook → `no_text_extracted`) remain
  NOT user-confirmed; implemented per design with their spec scenarios tagged as such.
- SCOPED-002's deep-nesting manifest ceiling cost remains an estimate.

## Provenance note

This review was orchestrated directly with the four lens agents rather than through the
native review tooling, so **no content-bound `receipt.json` exists for it**. Lifecycle
gates have no receipt to validate, and durable receipt reuse must not be claimed. This
file, together with the Engram records, is the review's evidence.
