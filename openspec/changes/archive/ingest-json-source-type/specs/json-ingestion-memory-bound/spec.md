# json-ingestion-memory-bound Specification

## Purpose

Bounds worker peak memory for `application/json` ingestion across BOTH phases
that allocate memory — `json.loads` parsing and key-path flattening — closing
a measured gap where two prior caps (`json_max_leaves`, `json_max_output_bytes`)
governed only the flattener's output and were structurally blind to cost paid
before flattening even starts, or paid on the recursion stack rather than in
the output. New capability — no existing spec.

## Requirements

### Requirement: json-preparse-input-byte-cap

The system MUST reject any `application/json` upload whose raw byte length
exceeds `json_max_input_bytes` (`6_291_456`, 6 MiB — review Unit 1/RISK-001:
lowered from `8_388_608` after a NESTED-container shape was measured at a
STRUCTURAL ~45x amplification ceiling, not the 25.1x a sibling-array-only
corpus had suggested) with `ParseError`, and this check MUST run BEFORE any
call to `json.loads` — a document over the cap MUST NOT be handed to the
JSON decoder at all. This is the only layer that can bound `json.loads`'s
own parse-time allocation, which materializes the full parsed tree
independent of anything the flattener later does — including
`json_max_depth`, which is checked only in `_flatten`, strictly AFTER
`json.loads` has already built the tree.

#### Scenario: an oversized array-of-arrays is rejected before decoding

- GIVEN a raw JSON payload shaped `[[0],[0],...]` (a sibling-array shape,
  measured parse amplification ~25.1x) whose byte length exceeds
  `json_max_input_bytes`
- WHEN `JSONParser.parse()` is called on it
- THEN `ParseError` is raised and `json.loads` is never invoked (asserted via
  a `json.loads` spy that fails the test if called)

#### Scenario: an oversized deeply-nested single-element-list chain is rejected before decoding

- GIVEN a raw JSON payload shaped `[[[...[]...]]]` (nested, not sibling —
  the STRUCTURAL worst-case shape, review Unit 1/RISK-001: ~45x measured
  amplification, because each nesting level costs 2 raw bytes with no
  separator while CPython allocates a full list object per level) whose
  byte length exceeds `json_max_input_bytes`
- WHEN `JSONParser.parse()` is called on it
- THEN `ParseError` is raised and `json.loads` is never invoked, exactly as
  for the sibling-array shape above

#### Scenario: an oversized array-of-small-objects is rejected before decoding

- GIVEN a raw JSON payload shaped `[{"a":1},{"a":1},...]` exceeding
  `json_max_input_bytes`
- WHEN `JSONParser.parse()` is called on it
- THEN `ParseError` is raised before `json.loads` runs

#### Scenario: an oversized single-array-of-strings is rejected before decoding

- GIVEN a raw JSON payload shaped `["ab","ab",...]` — a single top-level
  container, exceeding `json_max_input_bytes` — the shape that a
  container-counting pre-scan cannot see (one container, high per-element
  amplification)
- WHEN `JSONParser.parse()` is called on it
- THEN `ParseError` is raised before `json.loads` runs, because the check is
  a plain byte-length comparison, not a structural pre-scan

#### Scenario: a payload at or under the cap proceeds to parsing

- GIVEN a well-formed JSON document whose raw byte length is at or under
  `json_max_input_bytes`
- WHEN `JSONParser.parse()` is called on it
- THEN `json.loads` is invoked and parsing proceeds normally

### Requirement: json-flatten-prefix-byte-charge

While flattening, an INDEPENDENT cumulative byte budget — with its own cap
(`json_max_prefix_bytes`) and its own counter, separate from the leaf-count
and rendered-output budgets — MUST be charged for the bytes of each
recursively constructed key-path prefix (`child_prefix = f"{prefix}.{key}"`)
at the moment it is constructed — not only when a leaf line is finally
rendered and appended. `ParseError` MUST be raised within one
prefix-construction step of crossing the budget, before the over-budget
prefix is retained as a live object on the recursion stack for any further
descent.

Review Unit 6 correction: an earlier revision of this requirement said "the
SAME cumulative budget that already caps rendered leaf lines", which
contradicts the shipped design (design.md D3): `FlattenBudget` charges
`charge_prefix`/`charge_leaf`/`charge_output` as THREE independent counters
DELIBERATELY, precisely so a cap crossed for one reason names the RIGHT
setting in its error message rather than a generic, potentially misleading
one. This requirement now describes the counter that was actually built.

#### Scenario: the escalated deep-nesting, large-key, single-leaf attack is rejected

- GIVEN a JSON document nested 100 levels deep, where every level's key is a
  ~261,000-byte string, with exactly one scalar leaf at depth 100 — the exact
  shape that a prior 4R review escalated because it has one leaf and small
  final output, yet drove a measured 1331 MiB worker peak from a 24.89 MiB
  upload
- WHEN `JSONParser.parse()` is called on it (with a raw size at or under
  `json_max_input_bytes`, so the pre-parse cap alone does not explain the
  rejection)
- THEN `ParseError` is raised during flattening, before the full chain of
  100 live prefixes accumulates

#### Scenario: ordinary, shallow key-paths are unaffected

- GIVEN a JSON document with normal-length keys and a depth well under
  `json_max_depth`
- WHEN it is flattened
- THEN it flattens successfully with no prefix-budget rejection

### Requirement: json-flatten-leaf-and-output-caps

The flattening budget MUST continue to enforce a maximum leaf count
(`json_max_leaves`) and a maximum cumulative flattened-output byte count
(`json_max_output_bytes`), both checked incrementally as each leaf is
produced — never by accumulating the full output and measuring it at the
end. Exceeding either MUST raise `ParseError`. These caps are carried
forward from the prior correction and MUST be revalidated against
`json_max_input_bytes` so that a document at the input cap cannot still
produce leaves or output bytes past either limit.

#### Scenario: many tiny leaves exceed the leaf cap

- GIVEN a JSON array shaped `[0,0,0,...]` — depth 2, so the depth guard does
  not fire — sized so its leaf count exceeds `json_max_leaves`
- WHEN it is flattened
- THEN `ParseError` is raised once the leaf count crosses `json_max_leaves`,
  without first materializing the full output

### Requirement: json-large-benign-document-not-rejected

A JSON document that is large only because it contains one legitimately
large, cheap-to-render scalar (e.g. a single long string leaf) — with no
excessive nesting, no excessive key-prefix accumulation, and no excessive
leaf count — MUST NOT be rejected by any part of the bound, as long as its
raw size is at or under `json_max_input_bytes` and its rendered output is at
or under `json_max_output_bytes`. This guards against false positives from
any structural heuristic in place of a direct byte-budget check.

#### Scenario: a single large string value is accepted

- GIVEN a JSON document `{"body": "<one long string, cheap to parse and
  render>"}` at or under `json_max_input_bytes`, whose single rendered line
  is at or under `json_max_output_bytes`
- WHEN it is parsed and flattened
- THEN it succeeds and returns the expected `body: <string>` line — no cap
  in the bound rejects it

### Requirement: json-peak-memory-ceiling

The three parts of the bound (pre-parse input cap, flatten-time prefix
charge, leaf/output caps) MUST together guarantee that no input accepted by
`json_max_input_bytes` can drive `application/json` parsing-plus-flattening
peak worker memory above a declared ceiling below the worker pod's memory
limit. This is a claim about the combined bound, not about any one shape:
it MUST hold for every shape in the attack corpus (array-of-arrays,
array-of-small-objects, single-array-of-strings, many-tiny-leaves,
deep-nesting/large-key/single-leaf) when each is sized up to
`json_max_input_bytes`, not only at the smaller sizes convenient to test.

#### Scenario: every corpus shape stays under the declared ceiling at the input cap

- GIVEN each attack shape in the corpus above (INCLUDING the deeply-nested
  single-element-list shape — review Unit 1/RISK-001), each constructed at a
  raw size at or just under `json_max_input_bytes`
- WHEN each is parsed and flattened, measured via `tracemalloc` in-process
  (design.md D6: `tracemalloc.start()` / `get_traced_memory()`, NOT a
  subprocess or `resource`-based peak-RSS probe — review Unit 6 correction:
  an earlier revision of this scenario required the latter, which contradicts
  the shipped D6 decision; `tracemalloc` counts Python-allocation peaks
  accurately and is what `tests/unit/test_json_memory_ceiling.py` actually
  uses, reconciling the excluded ~100 MiB native/tokenizer baseline
  separately, per D6/D5)
- THEN the measured peak memory for every shape stays under the declared
  ceiling, checked PER-SHAPE (never summed across shapes — design.md D5's
  Unit-1 correction)
