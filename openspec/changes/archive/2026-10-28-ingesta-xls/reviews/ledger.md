# Review ledger — ingesta-xls

Ordinary bounded review of the change at `96847eee` (branch `feat/ingesta-xls`), one `review-risk`
lens. Findings froze after the initial sweep; one correction transaction fixed RISK-001 and
RISK-002 in `8ebf0cef`.

| id | lens | location | severity | evidence_class | status |
|---|---|---|---|---|---|
| RISK-001 | risk | `apps/backend/src/mobeats_kb/infrastructure/parsers/xls_parser.py` (xlrd `Sheet.handle_hlink` dispatch) | CRITICAL | deterministic | verified (fixed in `8ebf0cef`) |
| RISK-002 | risk | `apps/backend/src/mobeats_kb/infrastructure/parsers/xls_parser.py` (xlrd `Book.get_record_parts` / `handle_boundsheet`) | CRITICAL | inferential → corroborated | verified (fixed in `8ebf0cef`) |
| RISK-003 | risk | `apps/backend/tests/unit/test_xls_memory_ceiling.py` (256 MiB ceiling omits eagerly loaded globals) | WARNING | inferential | info |

## RISK-001 — HLINK hyperlink map is not bounded and not gated by `formatting_info`

**Claim.** `xlrd/sheet.py:1105-1106` dispatches the `HLINK` record to `handle_hlink`
unconditionally — NOT gated by `formatting_info=False`, unlike `ROW`, `COLINFO`, `MERGEDCELLS` and
`CF`. A ~36-byte `HLINK` with `frowx=0, lrowx=65535, fcolx=0, lcolx=65535`, the fixed GUID,
`dummy=02 00 00 00` and `options=0` reaches `type='unknown'` and then runs
`hyperlink_map[rowx, colx] = h` over the whole 65536×65536 range (`sheet.py:1853-1856`). No
`put_cell_ragged`, `ProjectionBudget` or `xls_max_sheets` assert applies. One upload, or one
auto-ingested Drive `.xls`, OOMs or stalls the worker.

**Corroboration (before the fix).** The attack built with the new
`xls_corpus.with_hyperlink_over_range` helper (an `HLINK` spliced before the sheet's EOF, same
Workbook-stream size), parsed by the CURRENT `XLSParser.parse` in bounded child processes. The map
build is super-linear in the range and never bounded:

| range | map entries | elapsed |
|---|---|---|
| 1025 × 1025 | 1,050,625 | 0.329 s |
| 2049 × 2049 | 4,198,401 | 2.131 s |
| 4097 × 4097 | 16,785,409 | 13.499 s |

The full attack is 65536 × 65536 = 4.29e9 entries. Measured dict cost for `(rowx, colx) → obj`
entries is ~128 B/entry, so the full map is ≈ **512 GiB** — it OOM-kills the 1536 MiB worker long
before finishing, and extrapolated CPU would be tens of minutes. CRITICAL, deterministic by code
reading, confirmed by measurement.

**Fix (`8ebf0cef`).** Hyperlinks are never rendered, so `xls_parser.py` neutralises xlrd's
hyperlink handling at module import: `Sheet.handle_hlink` and `Sheet.handle_quicktip` are both
replaced with no-ops. `handle_quicktip` is required too — HLINKTOOLTIP reads `hyperlink_list[-1]`,
so with `handle_hlink` a no-op a legitimate file carrying a tooltip would otherwise raise
`AssertionError` and be rejected. xlrd is imported only by this module (import-linter) and pinned
`==2.0.2`; the existing tripwire now also asserts the patched attributes are in place.

Design choice: the module-import no-op was compared to a pre-scan that rejects any `HLINK` whose
range area exceeds a cap. The no-op is strictly simpler (no per-record parsing, no threshold to
tune), loses nothing we use (hyperlinks are never projected), and cannot be bypassed by a crafted
range; the pre-scan would add a knob and a parser for a feature with no legitimate output. No
contradiction with the brief.

**RED → GREEN.** After the fix, `test_xls_full_grid_hyperlink_record_is_neutralised_and_the_file_still_parses`
parses the full-grid bomb in **0.005 s** (child, timeout guard), and
`test_xls_legitimate_hyperlink_with_tooltip_still_parses` parses a legitimate HLINK+tooltip file.
Both fail without the fix (mutations a, b below).

## RISK-002 — overlapping / duplicated substreams amplify record-reading work

**Claim.** `handle_boundsheet` (`book.py:753-783`) does not deduplicate sheet offsets. About 1024
`BOUNDSHEET` records (within `xls_max_sheets`) can all point at one `BOF`, or `BOF`s can overlap, so
each `sheet_by_index` re-reads the same multi-MB substream to EOF. `nrows` stays 0, so no row/cell/
output budget fires, and parsing is synchronous in the single-job worker (`ingest_document.py:275`,
`max_jobs=1`), so `job_timeout` does not bound it. The general form is OVERLAPPING substreams, not
only identical offsets, so deduplicating offsets alone would not close it.

**Corroboration (before the fix).** The attack built with the new
`xls_corpus.duplicate_boundsheet_offsets` helper (N `BOUNDSHEET` all pointing at one substream of
unhandled filler records; `nrows` stays 0), parsed by the CURRENT `XLSParser.parse`. Work grows
with the sheet count, with no budget firing (`res: "ok len=0"`):

| nsheets (filler 20000) | elapsed |
|---|---|
| 128 | 6.147 s |
| 256 | 10.496 s |
| 512 | 24.652 s |

At 1024 sheets × a 12 MB substream the single-upload cost is enormous, while the file itself stays
tiny. The inferential finding is thereby corroborated by measurement.

**Fix (`8ebf0cef`).** Total record work is bounded at the source: `Book.get_record_parts` (the one
per-record reader for globals and every sheet) is wrapped with a per-parse counter, and parsing
raises `ParseError` once more records are read than a non-overlapping stream of this size can hold
(`book.stream_len // 4`, one 4-byte header per record). A legitimate on-demand parse reads globals
once and each sheet once (measured: ~24,108 records against a ~129,024 cap on a 3×2000 workbook,
~5× headroom), so it never trips; a duplicated or overlapping stream exceeds the cap in proportion
to the amplification. The counter is per-parse state on the `Book` instance (`_mobeats_record_cap`
/ `_mobeats_records_read`), armed AFTER the open so the globals read is not charged, so no state
leaks between parses or threads. The refusal is a fixed message with no input-derived content.

Design choice: the record budget was preferred over the alternative (validating that BOUNDSHEET
substreams are disjoint before loading). The budget is simpler, provably linear (each record
counted once, capped at `stream_len // 4`), and closes the GENERAL overlapping-substream form; a
disjointness check over offsets alone does not (the brief notes this), and would need to reason
about every substream's extent. No new setting — the bound is structural. No contradiction with the
brief.

**RED → GREEN.** After the fix,
`test_xls_duplicate_boundsheet_offsets_are_rejected_by_the_record_budget` rejects the attack with
`ParseError` in **0.043 s** (down from 24 s+ and climbing). The
`duplicate_boundsheet_offsets(1024, 10000)` file (108,544 bytes) is rejected in 0.043 s.
`test_xls_legitimate_multi_sheet_workbook_is_not_rejected_by_the_record_budget` proves a
legitimate workbook still parses in full. Both fail without the fix (mutations c, d below).

## Mutations

Each mutant used a fresh `cp` backup, a single-match edit, ran the targeted tests with `--no-cov`,
then restored with `cp` and verified the sha256 (`sha-ok` throughout). rc=1 means the targeted test
failed, as required.

| id | mutation | targeted test | result |
|---|---|---|---|
| a | remove the `handle_hlink` no-op | full-grid hyperlink test | rc=1 — hung; the subprocess timeout guard failed it in 94 s |
| b | remove the `handle_quicktip` no-op | legitimate hyperlink+tooltip test | rc=1 — 1 failed |
| c | remove the record budget (`cap = None`) | duplicate-BOUNDSHEET test | rc=1 — 1 failed |
| d | off-by-a-factor budget (`stream_len // 40`) | legitimate multi-sheet test | rc=1 — 1 failed |

Because `xls_parser.py` changed, batch B's harness (`scratchpad/xls-apply-b-mutants.py`) was
re-run: **all of M1–M14 (incl. M4a, M4b, M6b, M12, M12b) still die** (rc=1, sha-ok), so no existing
guard regressed.

## Gates

- Focused tests (`--no-cov`): `test_xls_parser.py`, `test_text_parsers.py`,
  `test_formats_contract.py`, `rag/test_tabular_formats.py`, `test_xlsx_parser.py`,
  `test_xlsx_bounds.py` — **259 passed**. (`test_xls_parser.py` alone: 69 passed.)
- Static gates (verbatim from `.gitlab/ci/lint.yml`): `ruff check .`, `ruff format --check .`,
  `mypy src`, `lint-imports` — all clean.
- `task ci:validate` — OK (metrics health strict OK; spec-citations: no new unresolved citation).
- The `*memory_ceiling*` files were NOT run here (they run in the gates phase).

## RISK-003 — the 256 MiB ceiling omits eagerly loaded global structures (non-blocking)

`test_xls_memory_ceiling.py` declares a 256 MiB peak ceiling but measures only parse-plus-projection
of worksheet shapes; it does not count the global structures xlrd loads while OPENING the workbook,
before the first row is projected. The lens's allocation-size estimates at 12 MiB of input: `NAME`
~450-550 MiB, SST rich-text runs ~360 MiB, `EXTERNSHEET` ~300 MiB, `LABELRANGES` ~290 MiB,
`BOUNDSHEET` lists ~100-180 MiB. All are under the spec's 768 MiB and the 1536 MiB pod limit, so
this is WARNING / `info`, non-blocking, and NOT corrected here. Tracked as `S-10` in
`docs/planning/pendientes.md`.

## SCOPED-001 — BIFF4W reads sheets inside `open_workbook`, before the record budget is armed

The scoped fix-delta validator returned **escalate**: RISK-001 verified, RISK-002 NOT verified.
For a BIFF4W workbook (BOF 0x0409, streamtype 0x0100 → biff 45, in xlrd's `SUPPORTED_VERSIONS`),
`open_workbook` forces `on_demand=False` and reads sheets inside `parse_globals` via
`handle_sheethdr`, whose next position comes from an untrusted `sheet_len`
(`xlrd/book.py:88-102, 1133-1152`). `xls_parser.py` arms the record budget only after the open, so
that work is uncounted. CRITICAL, inferential (code reading; two later correction agents confirmed
the mechanism by reading).

The user authorized correction 2 and accepted the finding on code reading. Two delegated attempts
were halted by a safety classifier before any edit (the first while building an amplifying
reproduction, the second while reading xlrd's source). By user decision the orchestrator then wrote
the structural fix inline, with NO amplifying payload: the tests use a minimal BOF+EOF file and a
forced-low cap. The one execution-level fact established: a BIFF4W workbook inside an OLE2
container passes the magic gate and is parsed by the pre-fix code without error (the RED of the
version test), so the path is reachable; the amplification itself was never measured.

**Fix (`913066e7`).**
1. The record budget is a `ContextVar` set BEFORE `open_workbook` and reset in `finally`, so the
   globals read is charged and nothing read inside the open escapes it. The cap is computed at the
   first read (`stream_len` is set by `biff2_8_load` before any `get_record_parts`). The per-Book
   attributes from `8ebf0cef` are gone.
2. `Book.getbof` is wrapped: a workbook-globals BOF that decodes to a version below 50 (BIFF2-4,
   BIFF4W) raises `ParseError` before xlrd reads a record. Excel 95 and 97-2003 stay accepted.

**Headroom with the globals charged** (records read / cap): 3×1000 mixed 0.189, 1×20000 numbers
0.190, 50 sheets × 200 0.252, BIFF5 0.008. A new boundary test (`dense_minimal_records_workbook`,
header-only records filling the stream) parses at the exact `stream_len // 4` bound, which is what
kills a tighter cap.

**RED → GREEN.** Before the fix: 6 failed (the 4 pre-BIFF5 cases, the globals-charged test, the
no-leak test). After: 269 passed across the focused set.

**Mutations** (`scratchpad/xls-corr2-mutants.py`; a MISS counts as a failure; fresh `cp` backup,
single match asserted, sha256 restored every time):

| id | mutation | result |
|---|---|---|
| a | remove the HLINK no-op | rc=1 |
| b | remove the QUICKTIP no-op | rc=1 |
| c | cap unreachable | rc=1 |
| d | cap `// 40` | rc=1 |
| e | arm the budget after the open | rc=1 |
| f | remove the pre-BIFF5 refusal | rc=1 (4 failed) |
| g | cap `// 8` | rc=1 |
| h | never reset the `ContextVar` | rc=1 |

Batch B's harness (M1–M14, incl. M4a, M4b, M6b, M12, M12b) re-run against the final code: all
rc=1, sha-ok.

**Correction to the RISK-001/002 mutation table above.** Correction 1's harness searched mutants a
and b with a `# type: ignore[method-assign]` suffix that the file does not carry, and c/d with the
per-Book attribute lines; its harness printed MISS and skipped instead of failing. Mutants a–d were
therefore not actually executed by correction 1. They were executed for the first time here, against
the final code, and all die.

**Gates.** `ruff check`, `ruff format --check`, `mypy src`, `lint-imports`: all clean. Focused set
(`test_xls_parser`, `test_text_parsers`, `test_formats_contract`, `rag/test_tabular_formats`,
`test_xlsx_parser`, `test_xlsx_bounds`, `test_settings_xls`): 269 passed.

**Interim state (superseded by the section below): pending** — correction 2 authorized by the user after the scoped validator
escalated; the fix awaits its scoped validation (mirror only; no native content-bound receipt
exists for this lineage — see MEMORY.md "Review chains never advance past genesis").

## Scoped validation of correction 2 (`913066e7` + `abe852c6`)

Second scoped fix-delta validator: **approve**. SCOPED-001 → `verified`. No new SCOPED findings.

| id | lens | severity | status |
|---|---|---|---|
| RISK-001 | risk | CRITICAL | verified (correction 1, first scoped validator) |
| RISK-002 | risk | CRITICAL | NOT verified by the first validator because of SCOPED-001; its residual is SCOPED-001, closed below |
| RISK-003 | risk | WARNING | info — tracked as S-10 in `docs/planning/pendientes.md` |
| SCOPED-001 | scoped-fix-validator | CRITICAL | verified (second scoped validator) |

**Non-blocking gap (info).** No test covers the `_RECORD_BUDGET.get() is not None` condition in
`_versioned_getbof` (`xls_parser.py`). Dropping it would make plain xlrd used outside `parse()`
refuse BIFF2-4 workbooks too; nothing else in the codebase imports xlrd (import-linter confines it
to `infrastructure/parsers/`), so no caller is affected today.

**Gates at `abe852c6`.** Backend 4110 collected: 1105 passed / 1 failed / 1 skipped, 2978 passed,
25 memory-ceiling passed (6 XLS). The one failure,
`tests/integration/test_reingest_letter_spaced_pdfs.py::test_reingest_apply_times_out_per_source_and_keeps_enqueuing`,
is load-sensitive (`stuck_after=0.5`), passed 3/3 in isolation, and the branch does not touch that
file (`git diff --name-only origin/dev...HEAD`): pre-existing flake, not a regression. Frontend 213
files, 2332 passed, 2 skipped, coverage 94.57%. Static gates (ruff, format, mypy, lint-imports,
eslint, typecheck, typecheck:e2e), citations at the 27-unresolved baseline and `ci:validate`: pass.

**Terminal state: approved** — mirror only; no native content-bound receipt exists for this
lineage (see MEMORY.md "Review chains never advance past genesis").
