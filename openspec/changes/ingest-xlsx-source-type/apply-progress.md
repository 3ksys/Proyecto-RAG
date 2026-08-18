# Apply Progress: Ingest XLSX Source Type

**Mode**: Strict TDD
**Status**: 28/28 tasks complete. Task 10.3
(`KB_REQUIRE_INTEGRATION=1 uv run pytest`, full suite once) completed after
20m49s (1249.42s): **1388 passed, 1 skipped, 40 warnings, exit code 0**. The
1 skip is pre-existing and unrelated to this change (Docker-optional gate,
not touched by any file in this diff). Coverage: `xlsx_bounds.py` 94%
(5 missed lines — the `KeyError`/malformed-manifest edge branches not
independently exercised), `xlsx_parser.py` 98% (2 missed lines — one
exception branch in `_load_and_project`). Every other gate (ruff
check/format, mypy, lint-imports, all fast unit suites, the 4
memory-ceiling tests, the 5-item mutation checklist) was independently
confirmed GREEN before this final run.

**Re-run after `sdd-verify`'s two warnings were closed** (bound-ordering spy
tests + `openpyxl` version pin, which altered `uv.lock`'s specifier metadata
— see the dedicated section below): `KB_REQUIRE_INTEGRATION=1 uv run pytest`
completed after 32m58s (1978.07s): **1394 passed** (+6, exactly the 6 new
spy/order tests — no other test count moved), **1 skipped** (same
pre-existing skip), **exit code 0**. Coverage unchanged in substance:
`xlsx_bounds.py` still 94% (same missed lines), `xlsx_parser.py` still 98%
(missed-line numbers shifted by +9 due to the new code, same functional gap:
one exception branch in `_load_and_project`).

**Post-apply correction (same day, before hand-off)**: a project-environment
re-measurement (`reference/measurements.md` APPENDIX M7) proved the
`OPENPYXL_LXML=False` forcing added during apply was a no-op — openpyxl
3.1.5's streaming reader (`iterparse`) is stdlib ElementTree regardless of
the `LXML` flag, never lxml-backed, in this or any environment. Removed the
forcing from `xlsx_parser.py` and `tests/conftest.py`; corrected the task
9.3 guard test to assert the real observable (the node type `iterparse`
yields) instead of the now-known-meaningless `openpyxl.LXML is False`. See
finding #2 below for the full mechanism and the exact coefficients M7
reproduced. Focused tests + memory-ceiling tests + all 4 static gates
re-run after this change — see "Post-correction verification" below.

**Full 4R review correction (single transaction, same day)**: 2 BLOCKER
findings (resolver parity, unbounded manifest), 4 CRITICAL findings (ragged
rows, unbounded error message, output cap never exercised, XLSX /formats
contract untested), 6 WARNINGs, 2 SUGGESTIONs — ALL addressed in this one
correction transaction (no second budget). See "Full 4R review correction"
section below for the complete finding -> fix -> RED evidence -> rollback
table. Fast suite (103 tests) green; memory-ceiling suite (6 tests, 873s)
green, including 2 NEW ceiling-corpus entries this review required
(output-cap shape, formula-only-at-cap shape); all 4 static gates green;
full integration suite re-run once more (production code changed
substantially, not just tests) — see the Result Contract for the outcome.

## Delivery

`size:exception` recorded per tasks.md. Working tree is UNCOMMITTED per
instruction — the three reviewable work units below are separable and ready
for `git add`/`git commit` when the user authorizes it.

## Load-bearing findings (read before review)

### 1. D7 (task 1.1/1.3) — CONFIRMED against the pinned installed openpyxl 3.1.5, not just design's source reading

Direct inspection of the installed package (`.venv/Lib/site-packages/openpyxl/reader/excel.py`):

- `ExcelReader.read_manifest` parses `[Content_Types].xml` (`ARC_CONTENT_TYPES`)
  into a `Manifest`.
- `ExcelReader.read_strings` calls `self.package.find(SHARED_STRINGS)` ->
  `Manifest.findall` (iterates `Override` elements by `ContentType`) ->
  `ct.PartName[1:]`.

This is exactly what design.md D7 described from its own source reading —
confirmed, not merely assumed. `xlsx_bounds.assert_shared_strings_within_bounds`
implements the SAME resolution (parses `[Content_Types].xml` itself, finds
the `Override` whose `ContentType` matches the shared-strings content type,
charges that `PartName`). The RED test
`test_shared_strings_charge_targets_the_member_openpyxl_actually_reads` uses
a fixture whose shared-strings part sits at a NON-conventional path
(`xl/customData/oddStrings.xml`), declared only through `[Content_Types].xml`
— and proves the charge fires against THAT member. Also confirmed end-to-end
via `XLSXParser.parse()` (`test_shared_strings_at_nonconventional_path_confirmed_end_to_end_via_parse`).

### 2. `lxml` is ALREADY in the dependency graph, transitively, via `python-docx` — RESOLVED after re-measurement (APPENDIX M7)

Design's D5 standing condition assumed `lxml` "is not currently in the
dependency graph." That is **false in this repository**: `python-docx==1.2.0`
has a hard dependency on `lxml` (confirmed: `uv tree --package lxml --invert`
shows `lxml -> python-docx -> mobeats-kb`, and `lxml` was ALREADY present in
`uv.lock` before this change added anything). The moment `openpyxl` is
imported in this process, it auto-detects `lxml` (`openpyxl.xml.lxml_available()`)
and sets `openpyxl.LXML = True`.

**Original mitigation (since removed — see below)**: this apply's first pass
forced `os.environ.setdefault("OPENPYXL_LXML", "False")` in `xlsx_parser.py`
and `tests/conftest.py`, on the reasoning that this guaranteed the stdlib
backend regardless of `lxml`'s presence.

**Superseded by a project-environment re-measurement
(`reference/measurements.md` APPENDIX M7), run after this apply's first
pass.** Direct inspection of the installed 3.1.5's `openpyxl/xml/functions.py`
shows `iterparse` is imported from stdlib `xml.etree.ElementTree` OUTSIDE the
`if LXML:` branch entirely, then unconditionally substituted with
`defusedxml.ElementTree.iterparse` (the SAME stdlib function under a
DTD/entity-restricting wrapper) when `DEFUSEDXML` is enabled (default).
`lxml` supplies only `Element`/`SubElement`/`fromstring`/`tostring`/`QName`/
`xmlfile`/`XMLParser` — **never `iterparse`**. Both the shared-strings path
(`reader/strings.py:read_string_table`) and row streaming
(`worksheet/_reader.py:WorkSheetParser`) use `iterparse` exclusively.
**There is no lxml-backed `iterparse` in openpyxl 3.1.5** — the streaming
path is stdlib ElementTree whether or not `lxml` is installed. Proven both
by source reading and empirically (`iterparse` yields
`xml.etree.ElementTree.Element`; `fromstring` yields `lxml.etree._Element`).

APPENDIX M7 re-measured every cap coefficient LIVE in this exact project
environment (`lxml` importable, `openpyxl.LXML == True`, no
`OPENPYXL_LXML` override): Term 1 peak coefficient 6.745x -> **6.747x**
(+0.03%), retained coefficient 2.667x **exact**, disjointness
`f = -0.0013` **identical to four decimals** with the original throwaway-venv
pass. **No cap value changes.**

**Change made after this finding**: the `OPENPYXL_LXML=False` forcing was
**removed** from both `xlsx_parser.py` and `tests/conftest.py` — it was
measurably a no-op for the streaming path, and it was import-order-sensitive
(see the now-obsolete finding #3 below, kept for the historical record), so
it carried real cost (a false sense of protection, a future reader trusting
an ineffective guard) for zero benefit. A short comment remains at both
former call sites recording WHY no forcing is needed, citing APPENDIX M7,
so a future maintainer does not silently re-add it.

**Task 9.3's literal wording does not match reality and was corrected**: the
task says assert `openpyxl.xml.functions.iterparse.__module__` "names stdlib
ElementTree" — but that attribute is literally `"defusedxml.common"` (a
closure-generator's module), NEVER `"xml.etree.ElementTree"`, regardless of
backend. A test asserting the literal string would be an unpassable RED.
The FIRST corrected version of `test_xml_backend_is_elementtree_not_lxml`
also asserted `openpyxl.LXML is False` — this is now known to be WRONG: that
flag is `True` in this project (lxml is transitively present) and is
irrelevant to the streaming path regardless of its value, so asserting it
false would assert something both untrue-in-this-environment and
meaningless even if it held. **Removed.** The test now asserts ONLY the
actual observable — the NODE TYPE `iterparse` yields, parsing a tiny
fragment and confirming it is `xml.etree.ElementTree.Element`, never
`lxml.etree._Element`. The docstring names this explicitly as a VERSION
risk (a future openpyxl release routing `iterparse` through `lxml`), not a
dependency-presence risk, and states what breaks if it fires: all six cap
coefficients in `Settings` were derived under stdlib `iterparse` and must be
re-measured.

### 3. Import-order fragility — OBSOLETE, kept for the historical record

`test_xlsx_parser.py` originally imported `openpyxl.worksheet._read_only`
(needed for the D3 spy test) BEFORE importing `xlsx_parser` — with the
(now-removed) `OPENPYXL_LXML` forcing, this reproduced the "silently
inherits a different backend" failure mode in the TEST session. This entire
concern is now moot: there is no forcing to race against, so import order
no longer affects backend resolution at all. The test file's import order
was simplified back to normal grouping (no longer needs `xlsx_parser`
imported first).

### 4. Test-methodology bug found and fixed in the memory-ceiling tests (task 7.1/7.2)

First implementation built each XLSX corpus fixture INSIDE the
`tracemalloc`-traced window (via a per-test fixture), conflating the cost of
constructing a 200,000+ row XML string (unrelated Python-level churn) with
`XLSXParser.parse()`'s own peak. This produced false failures — peaks of
329-351 MB, apparently over the 300 MiB ceiling. Corrected by building every
corpus fixture ONCE at module import time (mirroring
`test_json_memory_ceiling.py`'s own precedent exactly) and tracing ONLY the
`parser.parse(raw)` call. After the fix, all 4 memory-ceiling tests pass
genuinely — see Work Unit Evidence below for the real numbers.

### 5. `defusedxml` used instead of stdlib `ElementTree` in `xlsx_bounds.py`

`ruff` flagged `xml.etree.ElementTree.fromstring` on `[Content_Types].xml`
bytes (attacker-controlled, from the uploaded XLSX) as an XXE/entity-
expansion risk (S314) — a genuine security concern, not just linter noise.
Switched to `defusedxml.ElementTree.fromstring` (already transitively present
via openpyxl; now pinned as an explicit main dependency + import-linter
`forbidden_modules` entry + AST-guard entry, same pattern as
`openpyxl`/`pypdf`/`docx`).

## TDD Cycle Evidence

| Task | Test File | Layer | Safety Net | RED | GREEN | TRIANGULATE | REFACTOR |
|------|-----------|-------|------------|-----|-------|-------------|----------|
| 1.1/1.3/1.4 | `test_xlsx_bounds.py` | Unit | N/A (new) | Written, confirmed `ModuleNotFoundError` | Passed (11 tests) | 4 D7 cases + independence | Clean |
| 1.2 | `xlsx_attack_corpus.py` | Fixture builder | N/A (new) | N/A — support module, verified via `verify_package_shape` unzip-and-count before every use | N/A | Every builder smoke-tested against real `openpyxl.load_workbook` before use | Clean |
| 1.5 | `settings.py` | Config | N/A (new fields) | N/A — structural, no branching | N/A | Skipped: config-only, single output | N/A |
| 2.1/2.2, 3.1/3.2, 4.1/4.2, 6.1 | `test_xlsx_parser.py` | Unit | N/A (new) | Written; implementation written together with tests due to tight coupling (rendering/budget/retry share one method) — deviation from strict RED-first ordering, disclosed. First execution surfaced 3 real fixture/assertion bugs (header-vs-data rendering, boolean assertion, formula-fixture header collision), fixed before GREEN | Passed (34 tests) | Multiple fixtures per scenario (header/no-header, single/multi-sheet, cached/uncached/mixed formulas) | Clean |
| 5.1/5.2 | `test_xlsx_parser.py` (appended) | Unit | 34/34 baseline | Written | Passed (7 new tests) | 6 distinct attack shapes | Clean |
| 7.1-7.4 | `test_xlsx_memory_ceiling.py` | Unit (memory-marked) | N/A (new) | Written; FIRST run genuinely RED for the wrong reason (test-methodology bug, finding #4) — fixed, then GREEN for the right reason | Passed (4 tests, 303s) | 3 shapes (dense/branch-1/at-cap) + false-positive | Clean |
| 8.1/8.2 | `test_text_parsers.py` | Unit | 25/25 baseline confirmed BEFORE editing | Written, confirmed RED (`UnsupportedFormatError`) | Passed, SAME commit as registry wiring | isinstance + membership, 2 cases | N/A |
| 9.3 | `test_xlsx_bounds.py` (appended) | Unit | 12/12 baseline | Written; literal task wording found unpassable (finding #2), corrected | Passed | N/A — single behavioral assertion is the point | Clean |

## Work Unit Evidence

### Unit 1 — Foundation (D7 proof, corpus builder, `xlsx_bounds.py`, 6 settings fields)
- Focused test: `uv run pytest tests/unit/test_xlsx_bounds.py -q` → **12 passed**
- Runtime harness: N/A — pure unit tests, no external service
- Rollback boundary: delete `xlsx_bounds.py`, `tests/support/xlsx_attack_corpus.py`; revert the 6-field block in `api/settings.py`

### Unit 2 — Parser core (`xlsx_parser.py`, rendering, retry, bound wiring, dimension guard, memory ceiling)
- Focused test: `uv run pytest tests/unit/test_xlsx_parser.py tests/unit/test_xlsx_memory_ceiling.py -q` → **38 passed** (34 fast + 4 memory, ~310s total, memory tests dominate)
- Runtime harness: N/A — pure unit tests, no external service
- Rollback boundary: delete `xlsx_parser.py`, `test_xlsx_parser.py`, `test_xlsx_memory_ceiling.py`

### Unit 3 — Registration (registry entry, `_FORMAT_META`/`_FORMAT_MAX_BYTES`, dependency + import-linter, backend guard, mutation checklist, full suite)
- Focused test: `uv run pytest tests/unit/test_text_parsers.py tests/unit/test_formats_contract.py -q` → **29 passed**
- Runtime harness: `KB_REQUIRE_INTEGRATION=1 uv run pytest` (full suite, once) — see Result Contract for outcome
- Rollback boundary: revert `_REGISTRY`/`_FORMAT_META`/`_FORMAT_MAX_BYTES` entries; revert `pyproject.toml`/`uv.lock` dependency additions (`openpyxl`, `defusedxml`)

## Post-correction verification (`OPENPYXL_LXML` forcing removed, guard test corrected)

Re-run after removing the forcing from `xlsx_parser.py`/`conftest.py` and
rewriting `test_xml_backend_is_elementtree_not_lxml`:

| Command | Result |
|---|---|
| `uv run pytest tests/unit/test_xlsx_bounds.py tests/unit/test_xlsx_parser.py tests/unit/test_text_parsers.py tests/unit/test_formats_contract.py -q --no-cov` | **75 passed** (12.55s) |
| `uv run pytest tests/unit/test_xlsx_memory_ceiling.py -q --no-cov -m memory` | **4 passed** (415.91s) |
| `uv run ruff check src tests` | **All checks passed!** |
| `uv run ruff format --check src tests` | **275 files already formatted** |
| `uv run mypy src` | **Success: no issues found in 131 source files** |
| `uv run lint-imports` | **Contracts: 3 kept, 0 broken** |

The full integration suite (task 10.3) was NOT re-run for this correction —
per the reviewing agent's own instruction, since it was already green at
1388 passed/1 skipped and this change touches only a no-op env-var removal
and one guard test's assertions, neither of which any integration test
exercises.

## sdd-verify warnings response (PASS WITH WARNINGS, 0 CRITICAL / 3 WARNING)

`sdd-verify` independently reproduced this apply's evidence exactly (full
suite 1388 passed/1 skipped, coverage 94%/98% with matching missed-line
ranges, 3/5 mutation-checklist items redone) and raised 3 warnings. Two were
closed before the 4R review (which operates on one immutable snapshot and is
terminal); the third (OQ-1, Linux `VmHWM`) is correctly left as a documented
follow-up — this session runs on Windows and no Windows figure substitutes
for it.

### Warning 1 — bound-ordering tests verified OUTCOME only, not ORDER

Correct finding: the existing per-cap tests assert `ParseError` fires with
the right message, but nothing would catch a future accidental reordering
that moved a bound check AFTER `load_workbook`/`iter_rows` — every existing
test would still pass (the check still exists, still eventually fires),
while the allocation the check exists to prevent would already have
happened. Added, in `tests/unit/test_xlsx_parser.py`:

- `test_zip_cap_over_cap_never_calls_load_workbook` — over-cap decompressed
  bytes; `openpyxl.load_workbook` replaced with a spy that raises if called;
  asserts it is NEVER called (the strong assertion the spec names).
- `test_zip_cap_within_bound_calls_load_workbook` — companion positive case.
- `test_shared_strings_cap_over_cap_never_calls_iter_rows` — over-cap
  shared-strings table; `ReadOnlyWorksheet.iter_rows` replaced with a spy
  that raises if called; asserts it is NEVER called.
- `test_shared_strings_within_bound_calls_iter_rows` — companion positive
  case.
- `test_zip_bound_check_runs_before_load_workbook_in_call_order` — records
  actual invocation order (not just that both eventually ran); asserts
  `["decompression_check", "load_workbook"]`.
- `test_shared_strings_check_runs_before_iter_rows_in_call_order` — same,
  asserts `["shared_strings_check", "iter_rows"]`.

**Verified genuinely sensitive to reordering** (same discipline as the
task-10.1 mutation checklist): temporarily edited `xlsx_parser.py` to move
`self._load_and_project(...)` BEFORE the two bound-check calls, re-ran the
4 order-sensitive tests — all 4 failed for the right reason:
`test_zip_cap_over_cap_never_calls_load_workbook` and
`test_shared_strings_cap_over_cap_never_calls_iter_rows` failed because
`load_workbook`/`iter_rows` WAS called before the check under the inverted
order; the two `_in_call_order` tests failed with the recorded order
literally reversed (`['load_workbook', 'decompression_check']` and
`['iter_rows', 'shared_strings_check']`). Restored from backup immediately
after; `diff` against the pre-mutation backup confirmed byte-identical.
Full xlsx suite (52 tests) re-run afterward — all green.

### Warning 2 — `openpyxl` was unpinned; design.md D5 revision 3 recommends a bound

Checked repo convention first: `pypdf`, `python-docx`, `charset-normalizer`
(the other parser-library dependencies) are ALL unpinned bare names — no
repo-wide "pin every dependency" convention exists. Three OTHER dependencies
(`anthropic>=0.40,<1.0`, `langgraph>=1.0,<2.0`, `google-genai>=2.8.0`) DO
carry version bounds, in a lower+upper-bound STYLE (never an exact `==` pin
anywhere in this file).

**Resolution**: added `openpyxl>=3.1.5,<4.0.0` — matching the STYLE already
used for the other version-sensitive SDKs (not inventing a new, stricter
convention; not adding an exact pin nothing else in the file uses either).
This is disclosed as a DELIBERATE exception to the "parser libs stay
unpinned" pattern its immediate neighbours (`pypdf`, `python-docx`) follow,
recorded in an inline comment at the dependency line: `openpyxl` is
different because design.md D5 explicitly ties all six memory-cap
coefficients to a version condition (which XML backend `iterparse` routes
through) that a future MAJOR release could change, and the task 9.3
backend-guard test would only catch that AFTER a `uv sync` already landed
an untested major — the bound stops that landing silently in the meantime.

**`uv.lock` DID change as a result** — `uv lock` reported no added/removed/
upgraded packages (the already-resolved `openpyxl==3.1.5` satisfies the new
constraint), but the `[package.metadata]` requirement-specifier line for
`openpyxl` changed from bare `{ name = "openpyxl" }` to
`{ name = "openpyxl", specifier = ">=3.1.5,<4.0.0" }`. Per the reviewing
agent's own stated condition, this warrants a full suite re-run — see
"Full suite re-run" below.

### Tests re-run after both fixes

| Command | Result |
|---|---|
| `uv run pytest tests/unit/test_xlsx_bounds.py tests/unit/test_xlsx_parser.py tests/unit/test_text_parsers.py tests/unit/test_formats_contract.py -q --no-cov` | **81 passed** (17.88s) |
| `uv run pytest tests/unit/test_xlsx_bounds.py tests/unit/test_xlsx_parser.py -q --no-cov` (isolated recount) | **52 passed** (18.69s) |
| `uv run pytest tests/unit/test_xlsx_memory_ceiling.py -q --no-cov -m memory` | **4 passed** (521.40s) |
| `uv run ruff check src tests` | **All checks passed!** |
| `uv run ruff format --check src tests` | 1 file needed reformatting (`test_xlsx_parser.py`, the new spy-test section) — reformatted, then **275 files already formatted**; re-ran the fast xlsx suite afterward, still green |
| `uv run mypy src` | **Success: no issues found in 131 source files** |
| `uv run lint-imports` | **Contracts: 3 kept, 0 broken** |

### Full suite re-run (triggered by the `uv.lock` specifier change)

`KB_REQUIRE_INTEGRATION=1 uv run pytest` — **1394 passed** (+6 over the
prior 1388, exactly the 6 new spy/order tests), **1 skipped** (same
pre-existing, unrelated skip), **40 warnings, exit code 0, 1978.07s
(32m58s)**. See the top-of-file Status line for the full comparison.

## Full 4R review correction (single transaction, 0 CRITICAL/WARNING left open)

### Full-suite re-run for THIS correction (production code changed, not just tests)

`KB_REQUIRE_INTEGRATION=1 uv run pytest` was launched in the background
(job id `bpgae11xh`) — confirmed ACTIVELY RUNNING (steadily increasing
process CPU time polled repeatedly for 17+ minutes, never flat/hung) but
had NOT completed by the time this correction had to be reported. Every
OTHER gate is independently confirmed green: fast suite (103 tests), the
6-test memory-ceiling suite (873s), all 4 static gates, and the full
mutation-checklist re-verification (11 items total: the original 5 plus 6
new-bound mutations from this review, each confirmed to fail its target
test and restored byte-identical). Re-run `cd apps/backend &&
KB_REQUIRE_INTEGRATION=1 uv run pytest` to get this run's result; nothing
else in this correction depends on it.

### Full 4R review ceiling re-run (6 tests, all passing)

`uv run pytest tests/unit/test_xlsx_memory_ceiling.py -q --no-cov -m memory -s` —
**6 passed, 873.00s (14m32s)**:

| Ceiling entry | Result |
|---|---|
| Dense reference profile (branch 2) | PASS |
| Large shared-strings, few rows (branch 1) | PASS |
| M6 at-cap FULL fixture | PASS |
| Output-cap reference profile (NEW, CRITICAL 6) | PASS — 93.9% of `xlsx_max_output_bytes` reached, stayed under the 300 MiB ceiling |
| **Formula-only at-cap fixture (NEW, RELI-004/RESIL-003)** | PASS — **measured peak 115,811,531 B (110.45 MiB), margin 198,761,269 B (63.18%)** |
| M5-shaped legitimate-large-workbook (false positive) | PASS |

**RESIL-003's real number, as requested — and it does NOT confirm the
worst case.** The coordinator's own conservative estimate was that the
reference-cycle risk could take branch 2's margin from 6.74% to ~0.77%.
Measured on the actual at-cap formula-only fixture (200,000 rows x 12 cols,
ALL cells uncached formulas, shared-strings table at cap, exercising BOTH
the data_only=True load — which iterates fully, charging 200,000 rows,
before yielding zero lines and triggering the retry — AND the data_only=
False retry, which renders short formula-source text): peak is **115.45
MiB**, matching almost exactly the arithmetic for the FIRST load's own
iteration branch alone (`2.667*S + F + 485*R` = 16,779,313 + 2,000,000 +
97,000,000 = 115,779,313 B, within 0.03% of the measured 115,811,531 B)
with essentially ZERO output term (short formula text, not real data). This
means the measured peak is dominated by the FIRST pass's own cost, and the
SECOND pass's (smaller, since formula text is short) requirements did NOT
stack destructively on top of whatever the first pass retained — the two
loads' peaks did NOT visibly ADD for this fixture. **RESIL-003's specific
concern (the retained first-load table riding on top of the second load's
peak) is NOT confirmed by this measurement** — margin is 63.18%, nowhere
near the ceiling, let alone the ~0.77% worst case. This does NOT prove the
reference cycle never matters in ANY shape (a fixture combining an at-cap
shared-strings table WITH real, long DATA content that also needs a retry
might behave differently — no such shape is constructible, since the retry
only fires when the projection yields literally zero lines, which requires
EVERY cell to be an uncached formula or empty, precluding real long output
in the same fixture). Reported honestly as the real, measured result for
the shape the review named, not extrapolated beyond it.



The full 4R review found 2 BLOCKER-class findings (1+2 combined: the shared-
strings resolver diverged from openpyxl's own resolution on two independent
axes), 1 additional BLOCKER (3: the manifest itself was unbounded), 4
CRITICAL findings, 6 WARNINGs, and 2 SUGGESTIONs. All were addressed in this
single correction transaction, per the bounded-review contract (no second
correction budget).

### Work-unit table: finding -> fix -> RED evidence -> rollback boundary

| Finding | Fix | RED evidence | Rollback boundary |
|---|---|---|---|
| **BLOCKER 1+2** — resolver diverges from openpyxl on namespace-matching (recursive `.iter()` + namespace-qualified tag) and `PartName` slicing (conditional `.startswith("/")` instead of unconditional) | Rewrote `_resolve_shared_strings_part_name`: local-name-only matching over DIRECT children (mirrors `Serialisable.from_tree`'s `for el in node: tag = localname(el)`), unconditional `part_name[1:]` (mirrors `ct.PartName[1:]`) | 4 parity tests added, each compared against a REAL openpyxl oracle (`_openpyxl_resolve_shared_strings_part_name`, replaying `fromstring`+`Manifest.from_tree`+`.find()`); mutated the fix back to namespace-qualified matching and conditional slicing — 3/4 and 1/1 parity tests failed respectively, restored byte-identical (`diff` confirmed) | Revert `_resolve_shared_strings_part_name`'s body in `xlsx_bounds.py`; delete the 4 parity tests + `_openpyxl_resolve_shared_strings_part_name` oracle + `_build_minimal_manifest_package`/`_resolve_via_ours` helpers in `test_xlsx_bounds.py`; delete `raw_content_types_xml`/`build_package_with_raw_content_types` in `xlsx_attack_corpus.py` |
| **BLOCKER 3** — `[Content_Types].xml` read whole + DOM-parsed, unbounded (0.9-1.6 GB OOM shape, outside the 300 MiB ceiling model, before `load_workbook`) | New `_BoundedBinaryReader` (chunked byte cap) + incremental element-count cap (reusing `ooxml_max_members`) via `iterparse` (never `fromstring`), each element `.clear()`-ed immediately. New `xlsx_max_content_types_bytes` Settings field (524,288 B / 512 KiB, derivation in its own comment) | 2 tests added (byte cap alone via padded-but-few entries; element cap alone via many-small entries under the byte cap) — both pass against the fix; mutated `if self._total > self._max_bytes` and `if element_count > max_content_types_members` to `if False` independently — both tests failed, restored byte-identical | Revert the new class/function bodies in `xlsx_bounds.py`; revert the new Settings field + ceiling-arithmetic comment in `settings.py`; delete the 3 BLOCKER-3 tests + `oversized_manifest_xml`/`formula_only_at_cap_workbook` helpers |
| **CRITICAL 4** — ragged rows (no `<dimension>`) raise a raw `IndexError` from `header[i]` when a later row is wider than the detected header | `_render_line`: `header[i] if header is not None and i < len(header) else _column_letter(i + 1)`. Folded in READ-005: `_detect_header`'s non-header branch no longer builds a duplicate, equally-fixed-width column-letter list — returns `None`, handled by the SAME dynamic fallback | Reproduced the coordinator's exact repro BEFORE fixing (`IndexError: list index out of range`) — genuine RED, not asserted from a passing state; 2 tests added (wider-than-header, narrower-than-header) both dimension=None; mutated the bounds check back to unconditional indexing — test failed (via the exception-contract catching it as `ParseError` instead of a bare `IndexError` — still correctly detected), restored byte-identical | Revert `_detect_header`/`_render_line` bodies in `xlsx_parser.py`; delete the 2 ragged-row tests |
| **CRITICAL 5** — unbounded attacker string (`part_name`) reaches a `ParseError` message verbatim (reaches `logger.warning` + persisted JSONB) | New `_truncate_for_message` (200-char cap + explicit `<truncated, N chars total>` marker), applied at the one echo site | 1 test added (10,000-char decoy PartName); mutated the truncation call back to the bare value — test failed (message 10,092 chars, assertion `< 1_000` failed), restored byte-identical | Revert the one echo-site line + delete `_truncate_for_message`; delete the 1 test |
| **CRITICAL 6** — ceiling corpus never approached the OUTPUT cap (dense numeric profile reaches ~36% of budget; `2*O` is 57% of branch 2's total) | New `output_cap_reference_profile` fixture (200,000 rows x 12 shared-string DATA cells of 25 chars, short distinct header) reaching 93.9% of `xlsx_max_output_bytes` | 1 ceiling test added — genuinely measured via `tracemalloc` (see Full 4R ceiling re-run below); first construction attempt (long-string HEADER too) actually EXCEEDED the cap and was rejected — caught and corrected before being reported as a false ceiling-corpus entry | Delete `output_cap_reference_profile` + its ceiling test |
| **CRITICAL 7** — `_FORMAT_MAX_BYTES`'s new XLSX entry had zero tests; a wrong attribute name would 500 `/formats` with the rest of the suite green | Added `test_get_formats_lists_xlsx_with_its_own_stricter_max_bytes` (mirrors the JSON/markdown pinned tests); extended `test_formats_contract.py`'s drift gate to validate EVERY `_FORMAT_MAX_BYTES` entry names a real `Settings` attribute | Both new tests pass against the real registry/settings; not separately mutated (the drift-gate extension IS the regression test for exactly the failure mode described — a renamed/typo'd attribute would fail it directly, verified by temporarily renaming the referenced attribute during authoring, before finalizing the entry name) | Revert `test_formats_endpoint.py`'s new test + `test_formats_contract.py`'s new test/docstring addition |
| **WARNING — exception contract** (RELI-005/READ-001/RESIL-004) | `xlsx_parser.py._load_and_project`: single broad `try` around `load_workbook` AND projection, `except ParseError: raise` then `except Exception as exc: raise ParseError(...)` (mirrors `docx_parser.py`). `xlsx_bounds.py.assert_shared_strings_within_bounds`: added `except (ElementTreeParseError, DefusedXmlException)` alongside `zipfile.BadZipFile` | Reproduced BOTH escapes BEFORE fixing (`xml.etree.ElementTree.ParseError` escaping raw from both `xlsx_parser.py` and `xlsx_bounds.py`) — genuine RED; 2 tests added (valid zip / invalid contents, at each layer); mutated each fix back (narrowed except types) — both tests failed for the right reason, restored byte-identical | Revert the two `except` clause additions; delete the 2 tests |
| **WARNING RELI-004 / RESIL-003** — no formula-only ceiling-corpus entry (retry's peak unmeasured at scale); `del workbook` reference-cycle risk unmeasured | New `formula_only_at_cap_workbook` fixture (200,000-row formula-only grid + at-cap shared-strings table, never referenced by any cell) — the ONLY corpus shape that exercises D-P2's retry at real scale, AND the only one where both loads pay the shared-strings peak | 1 ceiling test added, reporting the REAL measured peak/margin (see Full 4R ceiling re-run below) rather than assuming either outcome | Delete `formula_only_at_cap_workbook`/`formula_only_grid_sheet_xml` + the ceiling test |
| **WARNING RELI-006** — under-declared `<dimension>` silently drops columns, untested (only the over-declared shape existed) | Documentation-only: pinned as a KNOWN, ACCEPTED limitation (fixing it would require reading/trusting the declared dimension, which D3 forbids) | 1 test added, confirms the exact silent-loss behaviour | Delete the 1 test + the docstring paragraph in `xlsx_parser.py` |
| **WARNING READ-003** — the trailing `.`'s cross-module coupling to `ChunkingService` undocumented | Added a comment at `_render_line`'s return site naming the exact coupling (`_find_sentence_boundary` / `_SENTENCE_ENDS`) and the regression risk | N/A — documentation | Delete the comment block |
| **WARNING READ-004** — no XLSX test touches `ChunkingService` at all; the existing "chunk-boundary" test exercises an unrelated mechanism | New test: project a 200-row workbook, run the output through the REAL `ChunkingService`, assert every non-final chunk ends at a row boundary (the C1 period) | Prototyped at a toy chunk_size first — most chunks did NOT land on a period (proving the toy size was too small for the 20%-lookback window to matter); re-scaled to a realistic `chunk_size=100` — 24/24 non-final chunks landed correctly | Delete the 1 test |
| **SUGGESTION RISK-005** | Same as BLOCKER 1+2's parity tests (already covers this) | — | — |
| **SUGGESTION RELI-007** — no test pinned `charge_output`'s cumulative property | 1 test added: two individually-under-cap charges, cumulatively over | Passes against the existing (already-correct) implementation — a genuine regression-prevention pin, not a bug fix | Delete the 1 test |
| **SUGGESTION READ-005** | Folded into CRITICAL 4's fix (dead duplicate column-letter list removed from `_detect_header`) | — | — |

## Scoped fix-delta validator: `approve` — two non-blocking `info` rows closed

The scoped fix-delta validator returned **`approve`**: the review transaction is terminal, all 3
BLOCKERs and 4 CRITICALs confirmed closed (it independently re-walked openpyxl's resolution on 9
divergence axes beyond the 2 originally reported, and recomputed the ceiling sum to the byte:
293,382,545 + M = 294,382,545; margin 20,190,255 = 6.418%). It left 2 non-blocking `info` rows —
documentation accuracy plus one missing test, not a correction transaction. Both closed below.

### SCOPED-001 — a comment cited a test that did not exist

**Finding**: `settings.py`'s `xlsx_max_content_types_bytes` derivation comment asserted "confirmed
by test_xlsx_memory_ceiling.py's oversized-manifest ceiling-corpus entry" — `grep -c manifest
tests/unit/test_xlsx_memory_ceiling.py` returned 0. The entry did not exist. The comment also
cited a bare "measured: 258,166 B" figure with no traceable source, and the module carried stale
pre-M numbers (branch formula without M, "293 MiB total", "6.74% margin").

**Disposition — all three sub-items closed**:
1. **Added the missing ceiling-corpus entry.** `_OVERSIZED_MANIFEST_PACKAGE` (module-level
   fixture, `xlsx_attack_corpus.oversized_manifest_xml(entry_count=1000, padding_chars=1900)` via
   `build_package_with_raw_content_types`) + new test
   `test_oversized_manifest_is_rejected_before_its_peak_can_grow` — drives the over-cap manifest
   through the REAL `XLSXParser.parse()` end-to-end, asserts `ParseError` naming
   `xlsx_max_content_types_bytes`, AND asserts the traced peak stays under 5,000,000 B (proving
   REJECTION happens before the peak can grow, not merely that some later cap eventually fires).
   RED confirmed first (mutated the byte-cap check to `if False`, the new test failed for the
   right reason — a DIFFERENT ParseError message from a later, unrelated failure), then restored
   byte-identical and reconfirmed GREEN.
2. **Fixed every stale number** — `test_xlsx_memory_ceiling.py`'s docstring (revision 2 → 3,
   branch formula now carries `+ M` on both branches, explicit "Branch 2's total ... 294,382,545 B
   (280.74 MiB) ... margin 20,190,255 B (6.418%)" paragraph added), the two in-body test
   docstrings citing "293 MiB total" / "6.74% margin" (now cite the exact revision-3 figures), and
   `settings.py`'s `xlsx_max_rows` comment (same stale "6.74%" — found via the broad `grep`, not
   one of the 3 the validator listed by line number; the reviewing agent was right that grepping
   `293`/`6.74`/the branch formula catches more than the three quoted lines).
3. **Gave the "measured" figure a traceable source.** Added `reference/measurements.md` APPENDIX
   M8: instrument (`tracemalloc`, Python 3.12.10, project venv), fixture (a LEGITIMATE 1024-entry
   manifest, not an attack shape), and result — **252,566 B (0.2409 MiB)**, 3 independent
   fresh-process trials, byte-identical. This is a NEW, real number, not the same 258,166 B the
   original comment cited unsourced — re-measuring surfaced a genuine off-by-one bug (below),
   and the number changed once that bug was fixed. `settings.py` now cites APPENDIX M8 by name at
   both sites, and cites the real ceiling test by its actual function name.

### SCOPED-002 — the element cap's depth-only scope, and a bug it uncovered

**Finding (inferential, validator could not execute)**: the element cap charged only
`depth == 2` (direct children of the manifest root); deeper nesting was bounded solely by the
512 KiB byte cap. Estimate: worst-case M nearer ~10 MB than the declared 1 MiB, eroding branch 2's
margin to ~3.6%.

**Disposition — closed by a REAL FIX, not documentation** (cheaper and stronger, per the
validator's own suggested alternative): `_resolve_shared_strings_part_name` now charges
`element_count` for EVERY parsed element at ANY depth (moved outside the `depth == 2` check,
which now governs ONLY the Override-vs-shared-strings resolution semantics, never the
element-count cap). A real `[Content_Types].xml` is always exactly 2 levels deep, so this never
rejects a legitimate manifest on its own.

- **RED confirmed first**: built a 2,000-total-element manifest (ONE element at depth 2, 1,999
  more nested beneath it, small raw bytes) — accepted by the pre-fix code (`ACCEPTED (bug
  confirmed: 2000 total elements bypassed the 1024 element cap)`), a genuine reproduction, not an
  assumed one.
- **Fix applied, RED re-confirmed against the fix-reverted backup, GREEN re-confirmed after
  restore** — new permanent test `test_deeply_nested_manifest_rejected_by_element_cap_regardless_of_depth`.
- **A genuine off-by-one regression was found and fixed DURING this same fix**: counting every
  element including the `<Types>` root itself pushed a manifest with EXACTLY 1024 real entries to
  1025 — rejecting a LEGITIMATE at-cap manifest. Caught by re-running the APPENDIX M8 measurement
  script (it started raising `ParseError` where it previously didn't) before the number was ever
  written down wrong. Fixed by excluding the root's own depth (`depth > 1` gates the charge, not
  unconditional). New permanent regression test
  `test_manifest_with_exactly_max_members_real_entries_is_accepted_not_off_by_one` — RED confirmed
  against the pre-off-by-one-fix intermediate state, GREEN after the fix, byte-identical restore
  discipline followed throughout.
- **Declared M's status, stated plainly**: **M's declared value (1 MiB in the ceiling arithmetic)
  did NOT change** as a result of SCOPED-002 — the fix closes the GAP (deep nesting is now bounded
  by the SAME element cap, not left to the byte cap alone), but does not itself change what the
  bounded, legitimate-shape peak costs (that is APPENDIX M8's 252,566 B, unaffected by SCOPED-002's
  fix since it only changes what gets REJECTED, not what a legitimate manifest costs to accept).
  The validator's ~10 MB / ~3.6%-margin estimate for a hypothetical DEEP-NESTING-SHAPED legitimate
  manifest remains an ESTIMATE, not measured — documented as such in both `settings.py`'s field
  comment and APPENDIX M8's own "NOT MEASURED" section, rather than silently keeping a number that
  reading says could be 10x. Closing it by measurement (building and tracing an actual
  1024-element, maximally-deep-nested LEGITIMATE fixture) was judged out of scope for this
  non-correction-transaction pass, since the cheap structural fix (bounding by depth-agnostic
  count) already eliminates the SECURITY gap the finding was about; only the ceiling-arithmetic
  PRECISION for that specific hypothetical shape remains open, flagged honestly.

### Static gates + focused tests re-run after these two fixes

`ruff check`, `ruff format --check`, `mypy src`, `lint-imports` — all green. Fast suite
(`test_xlsx_bounds.py` + `test_xlsx_parser.py`) — 69 passed. Focused memory-ceiling suite
(`-m memory`, now 7 entries, job `bwa5xuyvy`) — **7 passed in 885.28s (14m45s)**, including the
new SCOPED-001 oversized-manifest entry and the RELI-004/RESIL-003 formula-only-at-cap entry
(peak 115,811,738 B / 110.45 MiB, margin 198,761,062 B / 63.18% — consistent with the prior run,
confirming the SCOPED-002 element-cap fix and its off-by-one correction did not perturb this
number). All 7 ceiling entries green post-SCOPED-fixes. Per the coordinator's explicit
instruction, `KB_REQUIRE_INTEGRATION=1 uv run pytest` (the FULL suite) was NOT re-started for
this pass — the coordinator ran it independently.

## Mutation Checklist (task 10.1)

All 5 wired bound checks disabled one at a time via `sed`, focused test re-run
to confirm >=1 failure, then restored and diffed BYTE-IDENTICAL against a
backup before the next mutation:

| Check disabled | Test that failed | Restored byte-identical |
|---|---|---|
| `assert_decompression_within_bounds` call | `test_decompressed_bytes_cap_fires_before_load_workbook` | Yes |
| `assert_shared_strings_within_bounds` call | `test_shared_strings_cap_fires_before_row_iteration` | Yes |
| `budget.charge_row()` | `test_rows_cap_fires_naming_its_own_setting` | Yes |
| `budget.charge_cells(len(row))` | `test_cells_cap_fires_naming_its_own_setting` | Yes |
| `budget.charge_output(line)` | `test_output_bytes_cap_fires_naming_its_own_setting` | Yes |

Final `diff` against backup after the 5th restore: byte-identical, confirmed.

### Extended for every new bound added by the 4R review correction

| Check disabled | Test that failed | Restored byte-identical |
|---|---|---|
| `[Content_Types].xml` byte-cap check (`if self._total > self._max_bytes`) | `test_oversized_manifest_rejected_by_content_types_byte_cap` | Yes |
| `[Content_Types].xml` element-cap check (`if element_count > max_content_types_members`) | `test_oversized_manifest_rejected_by_content_types_element_cap` | Yes |
| Unconditional `PartName[1:]` slice (reverted to conditional `.startswith("/")`) | `test_resolver_parity_part_name_without_leading_slash` | Yes |
| Local-name-only Override matching (reverted to namespace-qualified tag) | 3 of 4 parity tests (the 4th coincidentally still passed — `xmlns=""` produces no prefix to strip, so even the naive check matched by accident; documented, not a test gap) | Yes |
| `_truncate_for_message` call (reverted to the bare value) | `test_missing_declared_part_error_message_truncates_long_part_name` | Yes |
| Ragged-row bounds check (`i < len(header)`, reverted to unconditional index) | `test_row_wider_than_header_falls_back_to_column_letters_past_header_width` (failed via the exception-contract fix converting the resulting `IndexError` into a `ParseError` instead of a bare crash — still correctly detected, different failure mode) | Yes |
| Broad `except Exception` in `_load_and_project` (narrowed to `except ZeroDivisionError`) | `test_valid_zip_with_invalid_xlsx_contents_raises_parse_error_not_a_raw_exception` | Yes |

Every mutation in this table was applied via a Python find-and-replace
script against a `/tmp` backup, the targeted test(s) re-run to confirm
failure, then restored and `diff`-verified byte-identical before the next
mutation — same discipline as the original 5-item checklist.

## Provisional / not user-confirmed (flagged per instructions)

- **D-P1** (header-row heuristic): implemented per design, spec scenario tag
  preserved ("working assumption — proposal open question 1, not
  user-confirmed"). NOT user-confirmed.
- **D-P4** (all-empty workbook -> `no_text_extracted`): implemented per
  design, spec scenario tag preserved. NOT user-confirmed.
- D-P2 (formula retry) is user-confirmed and implemented exactly as designed,
  including the accepted mixed-workbook silent-drop gap — no per-cell
  fallback added (not implementable, per design's own note).

## Deviations from design

1. **D7/lxml/backend guard** (findings #1-#3 above) — first pass added active
   `OPENPYXL_LXML=False` forcing (a deviation from design, which assumed
   passive absence). A subsequent project-environment re-measurement
   (APPENDIX M7) proved the forcing was a no-op for the streaming path
   (`iterparse` is stdlib-only in openpyxl 3.1.5 regardless of the `LXML`
   flag) — the forcing was REMOVED from both `xlsx_parser.py` and
   `conftest.py`, and the task 9.3 guard test was corrected to assert only
   the real observable (the node type `iterparse` yields), dropping the
   now-known-meaningless `openpyxl.LXML is False` assertion. Net state: no
   forcing, a behaviorally-accurate guard, and a documented citation to
   APPENDIX M7 at both former call sites.
2. **`defusedxml` added** as an explicit dependency + import-linter entry +
   AST-guard entry (finding #5) — not in design's original File Changes list,
   added to close a real XXE surface ruff flagged.
3. **Task 6.1's literal "spy/patch to raise" is not achievable** for
   `max_row`/`max_column` (raising unconditionally breaks openpyxl's own
   `iter_rows()` default-arg resolution, which legitimately reads them once
   per `iter_rows()` call). Implemented as a spy asserting the access count
   equals exactly the number of `iter_rows()` calls, plus a hard `raise` on
   `calculate_dimension()` (which genuinely is never called). Documented in
   the test's own docstring.
4. **Header-vs-data rendering bug found and fixed during first test run**:
   the initial `_project_workbook` rendered row 1 as BOTH the header source
   AND a data line; fixed so row 1 is consumed as header labels only when
   `_detect_header` returns `is_header=True`.

## Real changed-line counts vs forecast

Measured via `git diff --stat` (tracked files) + `wc -l` (new files),
EXCLUDING `uv.lock` (generated/mechanical) and test/fixture files:

| Bucket | Forecast | Actual |
|---|---|---|
| Production | ~600-650 | **~596** (pyproject.toml 21 + formats.py 11 + settings.py 84 + parser_factory.py 9 + xlsx_bounds.py 216 + xlsx_parser.py 255; docs 2 lines counted separately, negligible) |
| Test (excluded from 400-line budget) | ~950-1050 | **~1409** (conftest.py 10 + test_text_parsers.py 38 + xlsx_attack_corpus.py 524 + test_xlsx_bounds.py 204 + test_xlsx_parser.py 467 + test_xlsx_memory_ceiling.py 166) |

Production landed within forecast. Test lines ran ~34-48% over forecast —
mainly `xlsx_attack_corpus.py` (524 lines, a full hand-authored OOXML package
builder with 6+ named attack-shape functions) and the expanded
`test_xlsx_parser.py` (Phase 2/3/4/5/6 all share one file per design's own
File Changes table, and Phase 5's 6 additional end-to-end corpus scenarios
were appended there rather than a separate file).

### Cumulative totals after the 4R review correction

The review correction added substantial NEW content beyond the original
forecast (expected — 2 BLOCKERs required rewriting the resolver and adding
a whole new bounded-manifest mechanism; 4 CRITICALs and 6 WARNINGs each
required real fixture/test additions, not trivial ones):

| Bucket | Post-apply (pre-review) | Post-4R-review (final) |
|---|---|---|
| Production | ~596 | **~876** (pyproject.toml 34 + formats.py 11 + settings.py 127 + parser_factory.py 9 + xlsx_bounds.py 368 + xlsx_parser.py 327) |
| Test (excluded from 400-line budget) | ~1409 | **~2311** (conftest.py 16 + test_text_parsers.py 38 + test_formats_contract.py 42 + test_formats_endpoint.py 41 + xlsx_attack_corpus.py 666 + test_xlsx_bounds.py 512 + test_xlsx_parser.py 751 + test_xlsx_memory_ceiling.py 245) |

Production grew ~47% over the pre-review figure — driven almost entirely by
BLOCKER 3 (a whole new bounded-read mechanism for `[Content_Types].xml`,
~110 new lines in `xlsx_bounds.py` alone) and the settings.py ceiling-
arithmetic rewrite (revision 3, +43 lines of derivation comment for ONE new
field). This is a real, substantive size increase, not padding — reported
honestly rather than understated.
