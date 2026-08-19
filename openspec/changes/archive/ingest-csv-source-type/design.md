# Design: Ingest `text/csv` (CSV source type)

> Inputs: `proposal.md` (frozen decisions, speed posture) and `exploration.md` (verified
> `file:line` contract surface) in this folder; `specs/text-parsers/spec.md` (written in
> parallel — three wording reconciliations are flagged in Open Questions).

## Honesty declaration — NO instrument ran for this change

No measurement pass, no profiler, no execution tool. **Every number below is ANALYTICAL** and
carries the label `NOT MEASURED — conservative` plus its revisit condition. Three specific
CPython behaviours are used as premises and are `STDLIB KNOWLEDGE, NOT VERIFIED HERE`:
`io.StringIO` copies its initial value into an internal UCS-4 buffer; `csv.field_size_limit`
counts **characters**, not bytes; `csv.reader` re-joins physical lines inside an open quoted
field. Each premise is used in the conservative direction (assuming the more expensive
behaviour), so a wrong premise makes the bound tighter than modelled, never looser.

Two facts WERE verified by the orchestrator and are load-bearing:

1. **C1 output amplification is QUADRATIC.** Header width and row count both scale with the
   input, and C1 repeats the header on every line, so output grows as `rows x header_size`.
   Executed check: 1,000 columns x 3,000-char names (a ~2.86 MiB header) plus ~1,572 rows of
   2-byte fields — a ~6 MiB input — projects to **4.39 GiB, 750x amplification**. XLSX's worst
   MEASURED amplification was 6.7x. **The output cap is the binding constraint, not the input
   cap.**
2. **`csv.field_size_limit()` is process-global and mutable** — a new value persists across
   calls, so a per-`parse()` write would race between concurrent worker tasks.

## Technical Approach

`CSVParser.parse(raw) -> str`, one new bound module, no new dependency:

1. **Input cap** on `len(raw)` before decode (`csv_max_upload_bytes`), outside `try/except` so
   the diagnostic reaches the operator verbatim (XLSX precedent).
2. **Decode** by CALLING `TXTParser().parse(raw)` — reuse, not duplication; `txt_parser.py` is
   not modified. That path never raises and never returns non-`str`. Then strip exactly one
   leading BOM (`text[1:]` if `text.startswith("﻿")`).
3. **Delimiter** via `_detect_delimiter(sample)` — an O(n), quote-aware frequency count over
   the closed candidate set `,;\t|`, over the first 65,536 chars, with a comma fallback that
   emits `_logger.warning` (see D3; `csv.Sniffer` was used originally, then REMOVED as a
   confirmed DoS vector — do not reintroduce it).
4. **Stream** `csv.reader(io.StringIO(text), delimiter=delimiter)`, `del text` immediately
   after constructing the stream, charging the budget **per logical row** and the output **per
   rendered fragment, before the allocation**.
5. **Project** C1 (`Producto: Widget A | Precio: 120 | Stock: 45.`), no sheet-name prefix.

---

## Architecture Decisions (ADR)

### D1 — `csv_bounds.py` with `RowProjectionBudget`; `archive_bounds` and the manifest cap are NOT reused

**Choice**: a new `infrastructure/parsers/csv_bounds.py` exposing `RowProjectionBudget` with
three independent counters (`charge_row`, `charge_width`, `charge_output`), each with its own
cap and its own `ParseError` naming its own setting — the `json_bounds.FlattenBudget` /
`xlsx_bounds.ProjectionBudget` shape, format-agnostic, no `Settings` import (the parser reads
`Settings` and passes numbers in).
**Rejected**: reusing `archive_bounds.assert_decompression_within_bounds` or the
`[Content_Types].xml` cap — both exist ONLY because OOXML is a zip with a manifest. CSV has
neither; wiring them in would charge nothing and imply a bound that does not exist.
**Rejected**: importing `xlsx_bounds.ProjectionBudget` — its `ParseError` messages name
`xlsx_max_*` settings, which would misdirect an operator debugging a CSV failure.
**Distinct class name** (`RowProjectionBudget`, not `ProjectionBudget`) so a wrong-module
import is visible in review rather than shape-compatible and silent.

### D2 — Per-row WIDTH cap, and NO cumulative cell counter

**Choice**: `charge_width(len(row))` against `csv_max_columns` (16,384), charged per row.
**Rejected**: XLSX's cumulative `charge_cells`. XLSX needs it because a declared
`A1:XFD1048576` dimension SYNTHESISES cells from nothing (measured 8,192x). **CSV has no
declared-dimension lie vector**: every field costs at least one input byte plus a delimiter, so
total fields across the whole file are already bounded at ~3.1M by `csv_max_upload_bytes`
alone. A cumulative counter would be decoration; the per-row width cap is what makes "6 MiB of
commas on one line" fail fast and legibly.

### D3 — Delimiter: O(n) frequency count over a CLOSED candidate set, comma fallback that LOGS

> **REPLACED post-apply (RISK-003, review-risk CRITICAL 2, corroborated by execution)**:
> `csv.Sniffer().sniff(...)` is NO LONGER USED anywhere in this module — it shipped in the
> first apply pass, then was REMOVED as a confirmed DoS vector. Do not reintroduce it, and do
> not reintroduce anything with a lazy/backtracking regex quantifier in this code path.

**Choice**: `_detect_delimiter(sample)` — an O(n), allocation-light, quote-aware frequency
count over the closed candidate set `,;\t|`, implemented in `csv_parser.py`. For each candidate,
count its occurrences per LOGICAL line (`_split_into_logical_lines`, never a bare physical-line
split — see the SCOPED-001 note below) over the first 10 probed lines, ignoring anything inside
quotes (`_count_delimiter_outside_quotes`). A candidate wins only if it is present on EVERY
probed line with an IDENTICAL count; among winners, the highest count is chosen. On no winner,
fall back to comma (`csv.excel`'s own default delimiter) AND emit `_logger.warning(...)` — the
log line is MANDATORY and primary. A span attribute is set only
`if trace.get_current_span().is_recording()`, never instead of the log line: the aggregation
guard's 4R CRITICAL was a fail-open whose only signal was a span, and `otel_enabled` defaults
to `False` in code, in the chart default AND in the dev profile. `csv_parser.py` becomes the
first parser module with a logger (`logging.getLogger("mobeats_kb.parsers.csv")`); no parser
owns a span today and the ingest job already emits `arq.job.*`, so no new span is created.

**Rejected (originally shipped, then removed)**: `csv.Sniffer().sniff(sample,
delimiters=",;\t|")`. Its regex-based heuristic (`_guess_quote_and_delimiter`'s lazy `.*?` under
`DOTALL`, closing on a backreference) backtracks catastrophically on a crafted sample — measured
13.72s-15.25s on a 65,535-char adversarial input matching this function's own sample window.
`CSVParser.parse()` runs SYNCHRONOUSLY inside the async worker (`max_jobs=1`), so 64 KiB of
upload bought over 13 seconds of exclusive worker time — a real resource-exhaustion vector, not
a theoretical one, and this repo already carries a documented incident for a synchronous section
blocking the event loop and defeating `job_timeout` (migration `20260816_0001`).

**SCOPED-001 (scoped-fix-validator, confirmed by execution, fixed in the SAME correction
transaction)**: the first replacement counted per PHYSICAL line
(`sample.splitlines()`), resetting quote-tracking state at every line start. A quoted cell
spanning a physical newline (ordinary in es-AR/European Excel semicolon exports — this D3's own
named population, and `_THOUSANDS_DOT_RE`'s) desynced that per-line quote state: the real
delimiter scored 0 on the physical line landing inside the quoted span, and the all-or-nothing
consistency rule discarded it — hard-rejecting a valid file with a `ParseError` that named the
CORRECT delimiter in its own message. Fixed by splitting on LOGICAL lines instead
(`_split_into_logical_lines`, quote state carried continuously across the whole sample, only
breaking a line where the scanner is unquoted). A second, related trigger: `sample =
text[:_SNIFF_SAMPLE_CHARS]` can truncate mid-row, and the resulting partial trailing line
(fewer delimiters than any complete line) poisoned the same consistency check — fixed by
dropping a probable partial trailing line before probing.

### D4 — Single-column sanity check: hard `ParseError`, decided on the PROBE, with a consistency requirement

**Choice**: after buffering the probe rows (D5), if **every** probe row yields exactly one
field, re-parse the same sample with each other candidate delimiter. If some candidate yields
**>= 2 fields with an IDENTICAL field count on every non-empty probe row**, raise `ParseError`
naming both the active and the candidate delimiter. Otherwise accept the file as a legitimate
single-column CSV.
**Why the consistency requirement**: a genuine one-column CSV of prose splits on commas into
RAGGED widths, so it never satisfies "same count on every row" and is correctly ingested. A
mis-detected semicolon export splits into a constant width. That asymmetry is the whole
discriminator.
**Rejected**: warn-and-ingest — silent bad retrieval is worse than a loud reject (proposal
risk 3). This is product decision P2 and remains **USER-UNCONFIRMED**.

### D5 — Header detection: type inference over a BOUNDED probe, with an explicit tie rule

XLSX's `_detect_header` is **vacuous for CSV**: its discriminator
`all(isinstance(v, str) for v in non_empty)` (`xlsx_parser.py:147`) is trivially true for every
CSV row, because `csv.reader` returns only `str`. It is not reused, and `xlsx_parser.py` is not
refactored (frozen).

**Probe**: buffer row 1 plus up to 5 following rows, stopping early at 65,536 buffered
characters. Every probed row is charged (`charge_row`, `charge_width`) BEFORE it is buffered,
and is later rendered normally — probing consumes no row.

**Predicates** (both cheap, both short-circuited by a digit test):
- `_parses_as_number(s)`: `s.strip()` non-empty, contains **at least one digit** (this rejects
  `"NaN"`/`"Inf"`/`"Infinity"`, which `float()` accepts — a real header-label collision), then
  `float(s)` succeeds, or `s` matches `[+-]?\d{1,3}(\.\d{3})+(,\d+)?` (the es-AR / European
  thousands-dot, decimal-comma shape produced by the same Excel locale that exports semicolon
  CSVs).
- `_parses_as_date(s)`: `len(s) <= 32`, contains a digit, and `strptime` succeeds for one of
  `%Y-%m-%d`, `%d/%m/%Y`, `%m/%d/%Y`, `%d-%m-%Y`. Which date it is never matters — only that
  it is one.

**Decision rule** — row 1 is a header iff ALL of:
1. it has >= 1 non-empty (stripped) cell;
2. NO non-empty cell of row 1 parses as number or date;
3. all non-empty stripped cells of row 1 are distinct;
4. there is **>= 1 type-mismatch column** — a column `i` where the probe has >= 1 non-empty
   value at `i` and **every** non-empty probe value at `i` parses as number or date, while
   row 1's cell at `i` does not.

**Tie / no-evidence rule**: zero mismatch columns — including a single-row file, an all-text
CSV, or a probe that is entirely empty — means `is_header = False`. Row 1 is then rendered as
DATA and every label falls back to `_column_letter(i + 1)`. **Direction chosen deliberately**:
mislabelling every line with row 1's data corrupts the whole document, while column letters
merely lose semantics and still preserve per-chunk locality (accepted cost, frozen decision 7).
Ragged rows index past `labels` and fall back to column letters per column (XLSX CRITICAL 4).

`_column_letter` is **duplicated** (6 pure lines) rather than imported from `xlsx_parser`:
the proposal froze "no shared extraction, `xlsx_parser.py` untouched". Revisit when a THIRD
row-oriented parser appears — that is when `tabular_projection.py` earns its existence.

### D6 — Output charged per FRAGMENT, not per line — because one C1 line is itself unbounded

The spec requires the output charge to be incremental and pre-allocation. This design charges
**finer than per line**: each `"{label}: {value}"` fragment plus its separator is charged
before it joins the parts list.
**Why**: a single C1 line's size is `header_bytes + row_bytes`, and `header_bytes` is bounded
only by the input cap — the verified adversarial header is **2.86 MiB on line 1**. A per-line
charge would let peak overshoot the cap by one such line (up to ~2x the input cap of content,
~50 MiB as a UCS-4 `str`). Fragment charging bounds the overshoot to one fragment:
`2 x csv_max_field_chars x 4 B/char = 1 MiB`.
**CORRECTED post-apply (RISK-001, review-risk CRITICAL 1, corroborated by execution)**: the
cumulative counter does NOT equal the emitted UTF-8 output bytes — it charges
`len(fragment) * 4`, a conservative worst-case RETAINED-byte estimate (CPython's PEP 393
promotes an entire `str` to 4-byte-per-char UCS-4 the instant ONE astral code point appears
anywhere in it), which over-counts pure-ASCII content by up to 4x relative to its UTF-8 size.
The `"\n"` join separators are still excluded from the charge (unaffected by this correction),
exactly as XLSX's per-line charge excludes them.
**On the verified quadratic shape, re-derived at the corrected cap and exchange rate**: the
cap is now 72 MiB (`csv_max_output_bytes`, corrected from 36 MiB — see the Declared ceiling
section), and each line charges 4x its true content size, so the cap's true-content-equivalent
capacity is `72 / 4 = 18 MiB` (half of the original 36 MiB true-content capacity). At 2.86 MiB
of header content per line, the cap fires during **line ~7 of 1,572** (`18 / 2.86 ≈ 6.29`) —
peak stays at the cap plus one fragment instead of 4.39 GiB, sooner than the original ~line 13
because the corrected charge is more conservative per byte of true content, not less.

### D7 — `csv.field_size_limit` is set ONCE at module scope, never per parse

**Choice**: `csv_parser.py` sets `csv.field_size_limit(_MAX_FIELD_CHARS)` at module import,
and `parse()` performs an idempotent re-assert only when the effective value has drifted.
**Why**: the limit is process-global and mutable (verified). Writing it per parse from a
per-call argument is a genuine race. It stays safe here because the value comes from the
cached process-wide `Settings` singleton, so every writer writes the **identical** number —
that is what makes the write benign, not the absence of concurrency. No other module in
`apps/backend` imports `csv` (grep: zero hits), so the knob is uncontested today.
**Ban to carry into code comments**: never call `csv.field_size_limit(x)` with a per-tenant,
per-request, or per-call value.
**Naming**: the stdlib limit counts **characters**, so the setting is `csv_max_field_chars`,
not the proposal's `csv_max_field_bytes` (worst case 131,072 chars = 512 KiB of UTF-8). This
is the ONLY pre-allocation guard available: an unterminated opening quote makes `csv.reader`
buffer the rest of the file as one field, and a budget charge can only run after the field
already exists.

### D8 — Whole-decode then stream; `del text` after `io.StringIO`

**Choice**: decode the whole input (`charset_normalizer` needs the complete byte string, like
JSON), then stream logical rows. `io.StringIO(text)` **copies** into an internal UCS-4 buffer,
so `text` is deleted immediately after construction — one copy live instead of two (the
`del`-before-the-next-peak discipline XLSX uses at `xlsx_parser.py:296-299`).
**Memory consequence, stated plainly**: raw bytes and the decoded buffer coexist, which is why
`csv_max_upload_bytes` — not the row cap — is what bounds the decode stage.
**A streaming reader CAN honour multi-line quoted fields while bounding memory**, because
`csv.reader` owns the physical-to-logical line joining and every charge is per LOGICAL row.
**Rejected**: `text.splitlines()` (materialises a full list copy — strictly worse peak, and
pre-splitting is the naive trap that corrupts embedded-newline records);
`raw.count(b"\n")` as a row pre-check (miscounts any file with embedded newlines).

### D9 — Exception contract

`parse()` raises `ParseError` and nothing else. `csv.Error` — including the field-limit error,
which is how an unterminated quote terminates the loop — is mapped to `ParseError` naming
`csv_max_field_chars`. Own bound failures are re-raised unrelabelled (`except ParseError:
raise` before the broad handler), mirroring `xlsx_parser.py:290-295`. Anything else becomes
`ParseError(f"Invalid or corrupt CSV: {exc}")`. **No cell content, header label, or sample
text ever enters a `ParseError` message** — those strings are persisted verbatim into a
tenant's `sources.config->>'error'` JSONB (`xlsx_bounds` CRITICAL 5).

### D10 — Multi-tenancy and RBAC (`rules.design` (c))

| Concern | Assessment |
|---|---|
| Tenant isolation | `CSVParser` is a pure `bytes -> str` function: no tenant identity, no DB, no storage. Upload enforces `require(Action.WRITE)` and the tenant GUC; the worker sets its own GUC from the job payload. **No new tenant-scoped surface.** |
| RBAC | Unchanged. CSV becomes visible through `GET /projects/{id}/sources/formats`, which already requires `Action.READ` and derives from the live registry — no new authorisation branch. |
| Per-tenant caps | **Deliberately none.** All five caps are global `Settings`; `/formats` advertises the identical `csv_max_upload_bytes` to every tenant via `resolve_max_bytes`. |
| **The new log line** | The delimiter-fallback WARNING is the only new output surface. It MAY contain: the active and candidate delimiter names (a closed 4-member set), the sniff exception's class and message (`"Could not determine delimiter"` — content-free), and non-identifying counters (sample length, probe row count, field counts). It MUST NOT contain any decoded cell value, header label, or sample text. Structural guarantee, not a promise: the `Parser` port passes only `raw: bytes`, so no `source_id`, `project_id`, or `org_id` is reachable at this layer even if someone wanted to log one. |
| Aggregate refusal | Classifying `text/csv` tabular makes the guard DECLINE aggregate queries over CSV sources for every tenant equally. Intended (proposal risk 2), user-visible, release-note material. |
| Noisy neighbour | Worker `max_jobs = 1`: one at-cap CSV job occupies the worker and delays other tenants' queues. Recorded, not solved here — same property JSON and XLSX named. |

---

## Declared ceiling — ANALYTICAL, `NOT MEASURED`, with the header-repetition term explicit

> **POST-APPLY CORRECTION (review-risk lens, 2 CRITICALs corroborated by execution + 1
> WARNING; then a scoped-fix-validator SCOPED-001 CRITICAL on the fix itself, also corroborated
> by execution, and SCOPED-002/SCOPED-003 info-level items)**: the table and cap value below
> REPLACE the original derivation, retained further down under "Superseded — original
> (pre-correction) derivation" for the audit trail. `csv_max_output_bytes` itself is UNCHANGED
> by the SCOPED-001/002/003 round (72 MiB stands; SCOPED-001 was a delimiter-DETECTION
> correctness bug in `_detect_delimiter`, not a bound; SCOPED-002 is a disclosed margin
> tightening within the existing 300 MiB ceiling, not a cap change). Corrections, all
> evidence-based:
>
> 1. **RISK-001 (CRITICAL)**: `charge_output` charged UTF-8 ENCODED bytes, not CPython's
>    actual RETAINED bytes. One astral code point (>= U+10000) anywhere in a string forces
>    the WHOLE string to PEP 393's 4-byte-per-char UCS-4 kind — measured (`sys.getsizeof`) a
>    1,000,001-char string (1,000,000 ASCII + 1 astral) retains 4,000,064 B vs 1,000,004 B
>    UTF-8-encoded, a 4.00x gap. Because C1 repeats the header on every line, one astral char
>    in a header label taints every line. Fixed: `charge_output` now charges
>    `len(fragment) * 4` (`csv_bounds.py`).
> 2. **RISK-002 (WARNING)**: `charge_width` cannot precede its allocation — `csv.reader`
>    yields a fully materialised `list[str]` row BEFORE `charge_width(len(row))` can reject
>    it; there is no stdlib hook to inspect a row's width mid-construction. Structural, not
>    fixed in code. The real worst case ("W") is not "one giant field" (the original 24.0 MiB)
>    but MANY tiny, individually-allocated fields maximizing per-object overhead — measured at
>    ~136.0 MiB (below).
> 3. **L_ovh's per-line object-overhead constant was wrong** for non-ASCII content: 49 B
>    assumed a compact-ASCII `str` header; the worst case (UCS-4) measures 60 B
>    (`sys.getsizeof`, Python 3.12.10, confirmed linear: `60 + 4*len`).
>
> These three corrections are folded into a TWO-BRANCH `max()` ceiling (mirroring
> `xlsx_max_output_bytes`'s own branch-based precedent), because RISK-002's worst case (one
> pathological wide row consuming virtually the entire 6 MiB input budget) and the
> output-accumulation worst case (many narrow rows, each within `csv_max_columns`,
> maximizing header-repetition amplification) are MUTUALLY EXCLUSIVE — both draw from the
> SAME finite `csv_max_upload_bytes` budget, and maximizing one leaves ~nothing for the other.

Declared ceiling **300 MiB = 314,572,800 B** of `tracemalloc`-equivalent peak per `parse()` —
the SAME number JSON and XLSX declare, deliberately not a new looser one.

### Branch A — wide-row-dominated (maximizes `W`, output stays ~0)

A single logical row consumes the raw input cap: ~2,097,152 distinct 1-char fields, each a
non-Latin1-cached UCS-2 code point (defeats CPython's single-char interning cache — a 1-char
Latin1/ASCII field of ANY value 0-255 is a shared singleton and costs ~0 marginal memory,
measured) requiring exactly 2 UTF-8 bytes, plus a 1-byte delimiter (3 raw B/field — matches
`csv_max_upload_bytes / 3 = 2,097,152` exactly). `charge_width` rejects the row the INSTANT
`csv.reader` yields it — before any output is charged for it — so `L_cnt`/`J`/`F` are ~0 here.

| Term | Bytes | MiB | Derivation |
|---|---|---|---|
| `R` raw bytes | 6,291,456 | 6.0 | `csv_max_upload_bytes`, held by the caller for the whole parse |
| `S` StringIO buffer | 25,165,824 | 24.0 | UCS-4 internal buffer, 4 B/char at 1 B/char input |
| `W_max` one pathological wide row | 142,606,336 | 136.0 | 2,097,152 fields x (60 B UCS-2 `str` base + 8 B list slot) — measured bases, see note below |
| **Branch A total** | **174,063,616** | **166.0** | **55.3% of the ceiling; never the binding branch** |

### Branch B — output-accumulation-dominated (maximizes `L_cnt`/`J`, `W` stays small)

Every row stays within `csv_max_columns` (16,384) — the header-repetition amplification
scenario the ORIGINAL derivation modeled, unaffected by RISK-002. Charged units now directly
model worst-case RETAINED bytes (RISK-001 fix), so `L_cnt` is bounded by the cap directly
(no separate "2x" fudge factor), and `J`'s only addition beyond the cap is the un-charged "."
and newline characters at worst-case 4 B/char.

| Term | Bytes | MiB | Derivation |
|---|---|---|---|
| `R` raw bytes | 6,291,456 | 6.0 | `csv_max_upload_bytes`, held by the caller for the whole parse |
| `S` StringIO buffer | 25,165,824 | 24.0 | UCS-4 internal buffer, 4 B/char at 1 B/char input |
| `W` one legitimate max-width row | 1,114,112 | 1.1 | 16,384 fields (`csv_max_columns`) x 68 B each, same worst-case field shape as Branch A |
| `L_ovh` rendered-line objects | 71,303,168 | 68.0 | (60 B UCS-4 `str` base + 8 B list slot) x `csv_max_rows` — corrected from a wrong 49 B ASCII-only base |
| `L_cnt` rendered-line content | <= 75,497,472 | <= 72.0 | **<= the output cap directly** — RISK-001 fix means the charge already assumes worst-case 4 B/char, so no separate multiplier is needed |
| `J` the `"\n".join(...)` duplicate | <= 83,886,080 | <= 80.0 | <= (output cap + ~8.0 MiB for `csv_max_rows` uncharged `.`/`\n` chars at worst-case 4 B/char) |
| `F` in-flight fragment + reader buffer | 2,097,152 | 2.0 | 2 x `csv_max_field_chars` x 4 B/char, plus slack — unchanged, already assumed 4 B/char |
| **Branch B total** | **265,355,264** | **253.1** | **84.4% of the ceiling; 46.9 MiB margin (15.6%)** |

**Ceiling = `max`(Branch A, Branch B) = 253.1 MiB (Branch B binds)**, at `csv_max_output_bytes`
**72 MiB (75,497,472 B)** — see the corrected cap table below.

> **SCOPED-002 (scoped-fix-validator, inferential, non-blocking, disclosed rather than
> re-derived)**: Branch B's `W` term above (1.1 MiB, "one legitimate max-width row") is NOT
> `W`'s true maximum reachable under Branch B's own stated shape. `charge_row()` — like
> `charge_width()` (RISK-002) — only rejects a row AFTER `csv.reader` has already yielded
> (fully materialised) it; the (`csv_max_rows` + 1)-th row is READ IN FULL before
> `charge_row()` can reject the parse for exceeding the row cap, and NOTHING constrains that
> specific row's WIDTH to `csv_max_columns` — that constraint describes the ACCEPTED rows
> Branch B counts, not the row that finally trips the cap. A joint shape — `csv_max_rows`
> (1,048,576) cheap, minimal-content rows (to reach the row-count cap while leaving raw input
> budget spare) followed by ONE final row using the SAME pathological many-tiny-distinct-field
> shape as Branch A's `W_max` — reaches **~269 MiB total (confirmed by execution)**, a **~10.3%
> margin** rather than the 15.6% stated above (independently sanity-checked here at ~262.7 MiB
> / ~12.4% margin with a simpler minimal-row construction — same order of magnitude, same
> conclusion). This does NOT breach the 300 MiB ceiling. Note the correction's own two-branch
> framing is LESS conservative here than a naive flat-additive model would have been for this
> SPECIFIC joint shape, because Branch A and Branch B were treated as mutually exclusive
> (correctly, for the row WIDTH dimension) without accounting for the SAME "materialise before
> reject" gap recurring on the row COUNT dimension — the joint shape exploits both at once. Not
> re-derived into a new cap or a formally re-optimised Branch B (a full constrained
> joint-optimisation over the shared raw budget, row count, and row width simultaneously is a
> materially larger undertaking than this fix); recorded here as the honest, corrected number
> rather than left unqualified. **The stated margin for Branch B is therefore ~10.3%, not
> 15.6%, under the more adversarial joint shape** — both are cited below; do not quote 15.6%
> without this qualification.

**`W_max`'s measured field-object bases** (Python 3.12.10, `sys.getsizeof`, this environment):
a 1-char compact-ASCII `str` (any Latin1 codepoint 0-255) is a CPython-cached singleton — cost
~0 marginal, confirmed via `id()` identity across repeated fields — so the worst case needs a
codepoint > 255 (defeats the cache) that still costs only 2 UTF-8 bytes (codepoints
U+0100-U+07FF): `sys.getsizeof(single_such_char) == 60`; `+ 8` B list slot = 68 B/field.
2,097,152 fields x 68 B = 142,606,336 B = 136.0 MiB exactly.

**Terms deliberately EXCLUDED, and why**: the internal peak of `charset_normalizer.from_bytes`
(candidate decodes + mess detection) is `NOT MEASURED`. It is excluded because `TXTParser`
**already carries that exact exposure in production at the 25 MiB global transport cap** —
4x looser than CSV's 6 MiB — so this change strictly REDUCES that existing exposure rather than
adding a new one. The margin on each branch exists to absorb it, plus CPython allocator
overhead. **No `test_csv_memory_ceiling.py` is written** (speed cut, declared): the ceiling is
an ANALYTICAL declaration, not a verified one.

**Known imprecision, disclosed rather than silently smoothed over**: `L_ovh`'s
`csv_max_rows`-based term and `L_cnt`/`J`'s cap-based terms are added as if BOTH
simultaneously reachable at their individual maxima. Whether a single input shape can
actually drive row count to `csv_max_rows` AND output to the full cap simultaneously (a
constrained joint-optimisation over the shared `csv_max_upload_bytes` budget and the
quadratic header-repetition amplification) was not solved to exact joint-optimality — this
was ALREADY true of the original (pre-correction) derivation, is conservative (over-estimates
rather than under-estimates, the safe direction), and is unchanged by this correction. Revisit
if a real measurement pass ever runs. **Related, but the OPPOSITE direction (SCOPED-002
above)**: Branch B's `W` term specifically is NOT conservative enough as stated — the joint
"many cheap rows + one poison final row" shape (exploiting `charge_row`'s own
materialise-before-reject gap, the row-count analogue of RISK-002) reaches ~269 MiB / ~10.3%
margin, still under 300 MiB but tighter than the 253.1 MiB / 15.6% figure quoted for Branch B
in isolation.

### The five caps — every one `NOT MEASURED — chosen conservatively`

| Setting | Value | Analytical derivation | Revisit when |
|---|---|---|---|
| `csv_max_upload_bytes` | 6,291,456 (6 MiB) | Matches `json_max_input_bytes` — CSV, like JSON, decodes whole before iteration. Worst decode amplification 4x (one astral char forces UCS-4) → <= 24 MiB resident. Enforced twice: router pre-enqueue via `_FORMAT_MAX_BYTES` (RESIL-001) and `len(raw)` in `parse()`. | a legitimate business CSV is rejected |
| `csv_max_columns` | 16,384 | Excel's own hard column limit, charged PER ROW. A CSV from the dominant producing tool cannot legitimately exceed it. | a non-Excel producer legitimately exceeds it |
| `csv_max_rows` | 1,048,576 | Excel's own hard row limit. Reachable inside the input cap (~6 B/row), so a real guard, not decoration. Contributes the corrected 68.0 MiB `L_ovh` term (was 57.0 MiB under a wrong 49 B/line assumption). | same |
| `csv_max_field_chars` | 131,072 | CPython's `csv.field_size_limit` default, set EXPLICITLY rather than inherited. 4x XLSX's 32,767-char format ceiling, so no spreadsheet export can legitimately exceed it. Characters, not bytes (D7). | a legitimate long-text field is rejected |
| `csv_max_output_bytes` | **75,497,472 (72 MiB) — CORRECTED, was 36 MiB** | Re-derived from the two-branch ceiling above (RISK-001 fix changes the exchange rate from "charged bytes" to "worst-case retained bytes"). Branch B <= 300 MiB solves to cap <= 95.45 MiB (zero margin); 72 MiB gives Branch B = 253.1 MiB, 15.6% margin, comfortably under Branch A's 166.0 MiB too. **ACCEPTED CONSEQUENCE**: the original ~25.7 MiB "legitimate header-heavy shape" (100 columns x 30-char ASCII labels, ~5,700 rows) charged ~1x under the old (UTF-8) model; under the new 4x-always charge that SAME pure-ASCII shape charges ~102.8 MiB and would now be REJECTED, even though its TRUE retained memory is still only ~25.7 MiB. A revised legitimate lower bound at the new cap: ~70 columns x 25-char ASCII labels x ~4,000 rows charges close to the 72 MiB cap. This is a genuine, disclosed tightening of legitimate capacity traded for closing the RISK-001 memory-safety gap — the reviewing lens's own explicit instruction. | a legitimate header-heavy file within the NEW, smaller shape is rejected, or a real measurement pass runs (which could justify a per-fragment "actual PEP 393 kind" charge instead of the always-4x conservative one — rejected here because it would under-count whenever a later, wider fragment on the same line retroactively forces the whole line, and every earlier already-charged-as-narrow fragment in it, to the wider kind) |

#### Superseded — original (pre-correction) derivation, kept for the audit trail

The original single-table, additive-only derivation assumed `charge_output` charged UTF-8
encoded bytes and used a 49 B ASCII-only per-line object overhead constant. Both are WRONG
per the corrections above; the table below is retained ONLY as a historical record of what
shipped before the review-risk lens's execution-corroborated findings:

| Term | Bytes | MiB | Derivation |
|---|---|---|---|
| `R` raw bytes | 6,291,456 | 6.0 | `csv_max_upload_bytes`, held by the caller for the whole parse |
| `S` StringIO buffer | 25,165,824 | 24.0 | UCS-4 internal buffer, 4 B/char at 1 B/char input |
| `W` one live logical row | 25,165,824 | 24.0 | worst case: one row is the whole file, 4 B/char — WRONG, see RISK-002 above |
| `L_ovh` rendered-line objects | 59,768,832 | 57.0 | (49 B `str` header + 8 B list slot) x `csv_max_rows` — WRONG 49 B base, see above |
| `L_cnt` rendered-line content | 75,497,472 | 72.0 | 2 x the output cap — WRONG exchange rate, see RISK-001 above |
| `J` the `"\n".join(...)` duplicate | 77,594,624 | 74.0 | 2 x (output cap + one newline per line) — WRONG exchange rate |
| `F` in-flight fragment + reader buffer | 2,097,152 | 2.0 | 2 x `csv_max_field_chars` x 4 B/char, plus slack — unaffected by the corrections |
| **Total** | **271,581,184** | **259.0** | **86.3% of the ceiling; 41.0 MiB margin (13.7%) — SUPERSEDED** |

Original cap derivation (also superseded): "`csv_max_output_bytes` 37,748,736 (36 MiB) —
Exactly 6x the input cap. Lower bound: the worst modelled LEGITIMATE header-heavy shape (100
columns x 30-char labels, ~5,700 rows) projects to ~25.7 MiB → 1.47x headroom. Upper bound:
the cap enters the ceiling FOUR times (`L_cnt` 2x + `J` 2x), and the non-output terms total
113 MiB, so `4 x cap <= 187 MiB` → cap <= 47 MiB. 36 MiB sits between them with a 13.7%
ceiling margin."

**Deviation from the proposal's illustrative 48 MiB, stated**: 48 MiB puts `L_cnt + J` at
192 MiB and the (superseded) ceiling at ~294 MiB — a 2% margin with an unmeasured excluded
term. The proposal's figure predated the 4x-into-the-ceiling accounting; design owns
finalisation. This note is itself superseded by the corrected derivation above but kept for
continuity of the historical record.

---

## Sequence Diagram (`rules.design` (a))

```
Worker         CSVParser                TXTParser        csv_bounds        stdlib csv
  |                |                        |                |                 |
  |-- parse(raw) ->|                        |                |                 |
  |                |-- len(raw) > csv_max_upload_bytes -> ParseError  (outside try/except:
  |                |                                                   verbatim to the operator)
  |                |-- parse(raw) --------->|  charset_normalizer + UTF-8 fallback; NEVER raises
  |                |<-- text ---------------|
  |                |-- text = text[1:] if text.startswith("﻿")   (BOM, one transient copy)
  |                |-- delimiter = _detect_delimiter(text[:65536])         (O(n), quote-aware
  |                |                                                        frequency count —
  |                |                                                        NOT csv.Sniffer,
  |                |                                                        removed as a DoS
  |                |                                                        vector, RISK-003)
  |                |     on None (no consistent candidate): delimiter = ","
  |                |                  _logger.warning(...)   <- MANDATORY, otel_enabled=False safe
  |                |                  span.set_attribute(...) only if is_recording()
  |                |-- stream = io.StringIO(text); del text     (StringIO copies; drop original)
  |                |-- reader = csv.reader(stream, delimiter=delimiter)  [field limit already set at import]
  |                |                        |                |                 |
  |                | PROBE: buffer <= 5 rows / <= 64 KiB, each charged BEFORE buffering:
  |                |   budget.charge_row() ------------------>| ParseError (csv_max_rows)
  |                |   budget.charge_width(len(row)) -------->| ParseError (csv_max_columns)
  |                |-- single-column sanity check on the probe -> ParseError (mis-delimited, D4)
  |                |-- header = type_inference(row1, probe[1:])  -> labels | None  (D5)
  |                |
  |                | for row in chain(buffered_probe, reader):     [logical rows, never physical]
  |                |   charge_row / charge_width  (already paid for probe rows)
  |                |   for each non-empty cell:
  |                |     fragment = f"{label}: {value}" (+ " | ")
  |                |     budget.charge_output(fragment) ----->| ParseError (csv_max_output_bytes)
  |                |     parts.append(fragment)                 <- charge PRECEDES the allocation
  |                |   line = "".join(parts) + "."   ; lines.append(line)   [None if no parts]
  |                |
  |<-- "\n".join(lines) ---|      ("" -> the existing no_text_extracted path upstream)
```

Nothing pre-splits the text; `csv.reader` alone decides how many physical lines make a logical
row. Every charge precedes the allocation it pays for.

---

## Product Decisions — **NOT USER-CONFIRMED**

Execution mode is automatic; none could be asked interactively. Each is open to objection
before apply.

| # | Question | Decision | Rationale |
|---|---|---|---|
| **P1** | Aggregate refusal over CSV | **Decline** — add `"text/csv"` to `TABULAR_CONTENT_TYPES` | Consistent with JSON and XLSX; the tripwire (`test_tabular_formats.py:34-50`) fails closed otherwise. Real aggregation is a separate change. Reversal cost: one frozenset line, but it re-opens the tabularity decision. |
| **P2** | Single-column result | **Hard `ParseError`** with D4's consistency evidence | Silent bad retrieval is the worse outcome; the consistency requirement is what protects a legitimate one-column file. |
| **P3** | `.tsv` files | **Out** — no registry key, no extension entry | Tab is in `_detect_delimiter`'s candidate set, so a `.tsv` uploaded as `text/csv` parses correctly. **Real UX cost, stated**: `.tsv` will not be selectable in the frontend picker, because `deriveContentType` matches on the registered extension list. Reversal: add `".tsv"` to `_FORMAT_META["text/csv"]`'s extensions — one line, no new registry key. |
| **P4** | Per-format upload cap | **Tighter 6 MiB** in `_FORMAT_MAX_BYTES` | RESIL-001 precedent: without it a file between 6 MiB and the 25 MiB global cap uploads 201, enqueues, and fails in the worker with a misleading "corrupted or unsupported format". |

---

## File Changes

| File | Action | Description |
|---|---|---|
| `src/mobeats_kb/infrastructure/parsers/csv_parser.py` | Create | Decode + BOM strip + sniff + probe + header inference + C1 projection; module-scope `csv.field_size_limit`; module logger |
| `src/mobeats_kb/infrastructure/parsers/csv_bounds.py` | Create | `RowProjectionBudget` — `charge_row` / `charge_width` / `charge_output`, each naming its own setting |
| `src/mobeats_kb/infrastructure/parsers/parser_factory.py` | Modify | `import CSVParser` + `_REGISTRY["text/csv"] = CSVParser()` (+ the roadmap comment at `:63-69` updated) |
| `src/mobeats_kb/rag/tabular_formats.py` | Modify | `"text/csv"` into `TABULAR_CONTENT_TYPES` — **same commit**, mandatory |
| `src/mobeats_kb/api/schemas/formats.py` | Modify | `_FORMAT_META["text/csv"] = ("CSV", (".csv",))` + `_FORMAT_MAX_BYTES["text/csv"] = "csv_max_upload_bytes"` — **same commit** (drift gate) |
| `src/mobeats_kb/api/settings.py` | Modify | Five `csv_max_*` fields, each with its derivation comment AND its `NOT MEASURED — conservative` label and revisit condition |
| `tests/unit/test_text_parsers.py` | Modify | Behaviour tests + the two `isinstance`-pinned registry assertions |
| `src/mobeats_kb/infrastructure/parsers/txt_parser.py`, `xlsx_parser.py`, `archive_bounds.py`, `pyproject.toml`, `uv.lock`, frontend, DB, Helm, Terraform | **Unchanged** | Decode is reused by CALL; stdlib `csv` needs no dependency and no import-linter entry |

## Interfaces / Contracts

```python
# csv_bounds.py — format-agnostic, no Settings import, numbers passed in
class RowProjectionBudget:
    def __init__(self, *, max_rows: int, max_columns: int, max_output_bytes: int) -> None: ...
    def charge_row(self) -> None: ...            # -> ParseError "... (csv_max_rows exceeded)."
    def charge_width(self, n: int) -> None: ...  # len(row), PER ROW, before any render
    def charge_output(self, fragment: str) -> None: ...  # len(fragment) * 4 (worst-case retained bytes, RISK-001 fix), BEFORE the append

# csv_parser.py — module scope, executed once at import (D7)
_MAX_FIELD_CHARS: int = 131_072
csv.field_size_limit(_MAX_FIELD_CHARS)   # process-global; never call this per parse

class CSVParser(Parser):
    def parse(self, raw: bytes) -> str: ...  # raises ParseError ONLY
```

## Testing Strategy (standard TDD — not strict, declared deviation)

| Layer | What to test | Approach |
|---|---|---|
| Unit — registry | `isinstance(ParserFactory().get_parser("text/csv"), CSVParser)`; `"text/csv" in list_supported_types()` | RELI-001 lineage; `isinstance`, never truthiness |
| Unit — projection | C1 line exact incl. the terminal `.`; a chunk boundary snaps to a row edge through the real `ChunkingService` | The `.` is load-bearing cross-module coupling, not decoration |
| Unit — header | header + typed column detected; header-less unique IDs NOT misclassified; all-text falls back to letters; ragged row wider than the header; BOM absent from label 1 | Table-driven |
| Unit — delimiter | semicolon detected; sniff failure falls back to comma AND emits a record observable via `caplog` with `otel_enabled=False`; mis-delimited single column raises; legitimate one-column CSV ingests | `caplog`, not a span assertion |
| Unit — quoting | quoted field with embedded newline AND delimiter = ONE logical row, ONE line, charged once | The classic CSV trap |
| Unit — caps | each of the five raises `ParseError` naming its own setting and no other; a legitimate mid-size CSV is NOT rejected | Hand-built inline fixtures |
| Drift gates | `test_formats_contract.py`, `tests/unit/rag/test_tabular_formats.py` (all four) | Must be green; neither is edited |
| **Deliberately NOT written** | memory-ceiling test, XLSX-scale attack corpus builder | Speed cut, declared — the ceiling above stays ANALYTICAL |

## Threat Matrix

`N/A` — no routing, shell, subprocess, VCS/PR automation, executable-file classification, or
process-integration boundary. The change is one leaf parser plus a registry entry; untrusted
input is handled by the five caps and the exception contract (D9), not by a process boundary.

## Migration / Rollout

No migration, no feature flag, no infrastructure change. CSV never reaches production before
this change, so there is nothing to un-ingest. Rollback is the proposal's five steps, whose
load-bearing property is that the registry entry, `_FORMAT_META`/`_FORMAT_MAX_BYTES`, and
`TABULAR_CONTENT_TYPES` are added and reverted **in the same commit** — any partial revert
turns one of the two drift gates red.

## Open Questions

- [ ] **Spec reconciliation (1)**: the spec says "individual field **bytes**"; this design names
      the setting `csv_max_field_chars`, because CPython's limit counts characters (D7).
- [ ] **Spec reconciliation (2)**: the spec says the output charge is "per emitted line"; this
      design charges per FRAGMENT, which is strictly stronger and satisfies the spec's scenario
      a fortiori (D6). Verify should read it as a strengthening, not a divergence.
- [ ] **Spec reconciliation (3)**: the spec says "**several** columns in later rows parse as
      number or date"; this design requires **>= 1 consistently-typed mismatch column** (D5).
      Requiring two false-rejects the very common `producto, categoria, precio` shape, and the
      fallback direction loses the user's real labels.
- [ ] P1-P4 above remain user-unconfirmed working assumptions.
- [ ] This artifact exceeds the generic 800-word design budget. `openspec/config.yaml`'s binding
      `rules.design` (sequence diagram, ADR with justification, multi-tenancy/RBAC) plus the
      ceiling arithmetic and five cap derivations do not compress below it honestly; the XLSX
      design set the same precedent.
