# Proposal: Ingest Markdown + JSON, and bound archive decompression

> Builds on `exploration.md` (same folder). Every claim below is either cited there
> with `path:line` or re-verified here.

> ## Scope update (post-implementation, 2026-08-14) — JSON descoped
>
> **Delivered**: Markdown ingestion (`text/markdown` alias of `TXTParser`) and the
> OOXML decompression bound (`RISK-002-CAP`, `archive_bounds.py`).
> **Not delivered**: `application/json` ingestion. It was implemented, including a
> verify-phase correction that added `json_max_output_bytes`/`json_max_leaves` size
> caps, but a bounded 4R review of that correction **escalated**: the fix-delta
> validator found — and the orchestrator independently re-measured — that the
> key-path flattener's recursion builds `child_prefix = f"{prefix}.{key}"` OUTSIDE
> any budget, and every level's prefix stays alive on the call stack. With keys of
> `L` bytes and depth `D` that is `L·D(D+1)/2` live prefix bytes against an input of
> only `L·D` — an amplification of `(D+1)/2` (50.5x at the shipped `json_max_depth=100`).
> Neither new cap sees it: `json_max_leaves` counts leaves (this shape has **one**),
> and `json_max_output_bytes` bounds output that, for this attack shape, is **≤ the
> input by construction**, so the cap is arithmetically unreachable. Measured: a
> 24.89 MiB upload with a single leaf was **accepted** and peaked at **1331 MiB** —
> worse than the 994 MiB many-tiny-leaves attack the original caps were built to
> stop. JSON ingestion is deferred to `openspec/changes/ingest-json-source-type/`,
> which starts from this history rather than re-discovering it. This proposal's body
> below is left as originally written (including JSON) so the reasoning that led to
> both the feature and its removal stays legible; do not read the "In Scope" list
> below as current.

## Intent

Two problems, one seam (`parser_factory.py:57` + `formats.py:24`).

**Product.** `.md` and `.json` are the two most common formats in an engineering
knowledge base — READMEs, ADRs, runbooks, API payloads, exports. Today both return
**415** (`api/routers/sources.py:751-752`), so users must convert to PDF/DOCX/TXT
before uploading. That conversion is manual, lossy and silent: the knowledge exists
but the product refuses it.

**Security — not optional, and not future.** The 25 MiB cap
(`api/settings.py:215`) is applied by `assert_within_limit()`
(`upload_policy.py:151-161`) to the **incoming** stream, i.e. compressed bytes.
Nothing in `apps/backend/src/` bounds expansion. Measured in this repo: a trivially
compressible zip reaches **1026x** (49.9 KiB → 50 MiB), so a 25 MiB upload can
expand to **~25 GiB** in the worker. **DOCX is already OOXML and already in
production**, so this vector is live today — any authenticated `WRITE` uploader can
fire it.

### Identifier: `RISK-002` → `RISK-002-CAP`

`archive/sources-debt-paydown/reviews/verify.md:310-315` records that `RISK-002`
denotes **two distinct findings** across archived artifacts: a resilience one
already FIXED (`ledger.json:50`) and the compressed-vs-decompressed bound DEFERRED
(`receipt.json:83`). That verify recommended disambiguating "in a future lineage";
it never happened. This change renames the bound to **`RISK-002-CAP`** and leaves
the FIXED finding's ID alone.

### Deliberate deviation from the recorded plan

Four artifacts defer the bound to the XLSX/PPTX change
(`docs/architecture/estado-actual.md:631`, `sources-debt-paydown/design.md:468` and
`proposal.md:36`, `source-duplicate-detection/proposal.md:57`). We pull it forward.
Reason: that wording frames a **future** risk; DOCX makes it a **present** one.
Stated here so it reads as a decision, not an oversight.

## Scope

### In Scope

1. **`text/markdown`** — registry alias to the existing `TXTParser`. No new parser
   class, no new dependency.
2. **`application/json`** — new parser producing **key-path flattening**: one
   `path.to.key: value` line per leaf, arrays index-addressed
   (`items.0.name: ...`).
3. **`RISK-002-CAP`** — a governed-read decompression bound applied before
   `docx.Document(...)`.
4. **JSON nesting-depth guard** — a bound on recursion during flattening.
5. `_FORMAT_META` entries for both new types (the drift gate
   `tests/unit/test_formats_contract.py` fails without them).

### Out of Scope — named explicitly

- **XLSX** and **PPTX** ingestion. **Image OCR.** All later changes.
- A Markdown **stripper** (`#`, `**`, code fences reach the chunker verbatim) and
  any Markdown-aware or JSON-aware **chunking**.
- JSON schema inference, type coercion, or `$ref` resolution.
- Any **retroactive** scan of DOCX objects already in S3 — the bound is applied at
  parse time, so re-ingestion covers them; no backfill job.
- **Frontend changes.** Confirmed, not assumed: zero `accept=` attributes exist in
  `apps/frontend/`; `SourceConfigFields.tsx:227-233` is a bare `<input type="file">`
  and `deriveContentType()` (`CreateSourceForm.tsx:96-108`) matches only against the
  `/formats` payload, which derives from the live registry.
- Changing the 25 MiB upload cap or the `SourceType` enum.

**The bound must be designed for reuse.** XLSX and PPTX are OOXML too and will
consume it unchanged. It ships as a shared helper, not as a private branch inside
`DOCXParser`.

## Capabilities

> No `openspec/specs/` exists in this repo; capability specs live under
> `openspec/changes/*/specs/`.

### New Capabilities

- `archive-decompression-bound`: a governed-read expansion cap for zip-container
  formats, reusable by any future OOXML parser.

### Modified Capabilities

- `text-parsers`: registry gains `text/markdown` (alias) and `application/json`
  (flattening parser); `DOCXParser` gains the bound.
- `api-endpoints`: the 415 rejection set narrows — `.md` and `.json` now accepted;
  `/formats` gains two entries with no endpoint code change.

## Approach

### D1 — Markdown aliases `TXTParser` (decided, not open)

`TXTParser` never raises and returns decoded text. Markdown *is* plain text, and
neither PDF nor DOCX preserves structure either, so a stripper would be the only
parser in the codebase doing semantic cleanup. Its retrieval benefit is **unmeasured**
— this repo has no eval harness — so it cannot justify a dependency. Rejecting a
dedicated pass-through class too: an extension point with nothing behind it.

### D2 — JSON flattens by key-path (decided, not open)

`ChunkingService` splits on whitespace and sentence boundaries
(`chunking.py:143-144`). It has no structural awareness and none is planned. A
`key: value` line therefore survives a chunk cut with the association intact, while
pretty-printed JSON scatters braces and can separate a key from its value across
chunks. Pretty-print is rejected on that mechanism, not on taste.

### D3 — Governed read, and `ZipInfo.file_size` is rejected on the record

There is **no injection point**. Verified against the installed library, not assumed
— `.venv/Lib/site-packages/docx/opc/phys_pkg.py:79-83`:

```python
def blob_for(self, pack_uri):
    return self._zipf.read(pack_uri.membername)
```

A direct stdlib call: no hook, no callback, no bound. The only non-monkeypatching
option is to **pre-validate the raw bytes with our own `zipfile` pass** before
handing them to `python-docx`.

**`ZipInfo.file_size` is theatre and must stay rejected.** It is a *header* field,
i.e. attacker-controlled data. Worse, `ZipExtFile.read()` does not truncate at the
declared size — it inflates the whole DEFLATE stream and validates CRC-32
*afterwards*, so by the time a mismatch is detectable the damage is done. A bound
that trusts it protects nothing. Written down so nobody quietly reconsiders it.

The mechanism is `.open(entry)` plus chunked reads (e.g. 64 KiB), summing **bytes
actually produced** and aborting the instant the cap is crossed — before the payload
is materialized.

**The cap must be cumulative across members, not per member.** A per-member cap is
trivially defeated by N members just under it. A member-count bound belongs in the
same helper.

### D4 — Depth guard is this change's problem, not a later one

Recursive flattening is a DoS of our own making (`RecursionError` / stack
exhaustion), distinct from the zip bomb and unreachable by the zip bound. `json.loads()`
has no nesting cap. Same authenticated `WRITE` attacker, same request. It ships here.

### D5 — Failure mode is already correct, for free

`ingest_document.py:249-269` wraps `parser.parse()` and converts any exception into
`status=failed` with `PARSE_FAILURE_PREFIX`, classified as `parse_failed`. Bound and
depth-guard rejections inherit that path: no worker crash, no retry storm, an
operator-visible diagnostic. Likewise `sanitize_text()` at `:279` runs after **every**
parse, so both new formats inherit NUL sanitization (`I-NUL-1`) with zero new code.

## Affected Areas

| Area | Impact | Change |
|---|---|---|
| `infrastructure/parsers/parser_factory.py` | Modified | 2 `_REGISTRY` entries |
| `api/schemas/formats.py` | Modified | 2 `_FORMAT_META` entries (drift gate requires) |
| `infrastructure/parsers/json_parser.py` | New | key-path flattening + depth guard |
| `infrastructure/parsers/` (bound helper) | New | governed-read zip cap, OOXML-reusable |
| `infrastructure/parsers/docx_parser.py` | Modified | invoke bound before `docx.Document(...)` |
| `api/settings.py` | Modified | cap + depth settings (env-configurable, like `upload_max_bytes`) |
| `tests/unit/test_text_parsers.py`, `test_formats_contract.py` | Modified | new cases |
| `docs/architecture/estado-actual.md:631` | Modified | close `RISK-002-CAP` (docs, non-blocking) |
| `apps/frontend/` | **None** | confirmed above |
| `pyproject.toml` / `uv.lock` | **None** | `json` and `zipfile` are stdlib |

## Risks

| Risk | Likelihood | Mitigation |
|---|---|---|
| Cap set too low rejects legitimate large DOCX (image-heavy decks expand a lot) | Med | Pick the value against real corpus measurement in design, not by feel; env-configurable like `upload_max_bytes`; rejection is a classified `parse_failed`, not a crash |
| Double decompression makes every legitimate DOCX parse ~2x slower | Med | Accepted, and bounded by the cap; ingestion is async in a worker, off the request path |
| Per-member-only cap ships and leaves the vector open | Med | Cumulative-total requirement stated in D3; a "1000 members just under the cap" test is a required case |
| Deviating from the recorded XLSX/PPTX plan looks like scope creep | High | Justified above and in `exploration.md`; the bound ships reusable so the XLSX/PPTX change inherits it instead of redoing it |
| `RISK-002-CAP` rename orphans references in archived artifacts | Med | Archived artifacts are immutable; the rename is documented here and in `estado-actual.md`, mapping old → new |
| Flattening separator collides with real key content (a key literally containing `.` or `: `) | Med | Design must pick an escaping/quoting convention and property-test round-trip distinguishability |
| Empty/degenerate JSON (`{}`, `[]`, `null`) flattens to `""` and hits the `no_text_extracted` guard (`ingest_document.py:281`) | Med | Expected behaviour, not a bug — but it must be an explicit test so it is never "fixed" into a crash |
| A browser reports `text/plain` for a `.md` file, so `deriveContentType` matches `text/plain` first | Low | Harmless by construction: both types resolve to the same `TXTParser`, so the extracted text is identical |

## Rollback Plan

Pure code revert; no migration, no dependency, no data change.

- Formats: remove the 2 `_REGISTRY` + 2 `_FORMAT_META` entries and delete the JSON
  parser module. `/formats` and the UI selector shrink automatically.
- Bound: remove the call in `docx_parser.py`; DOCX returns to today's unbounded
  behaviour, i.e. the revert **reopens `RISK-002-CAP`** — that is the cost of the
  revert and must be stated when taken.
- Already-ingested `.md`/`.json` sources keep their chunks (chunks are plain text),
  but **re-ingesting** them after a revert returns 415. Reverting therefore leaves
  recoverable-but-degraded rows, not corruption.

## Dependencies

None new. `json` and `zipfile` are stdlib; `TXTParser` and the drift gate already
exist. No prerequisite change.

## Success Criteria

Each criterion names the test that proves it. The previous change in this repo
shipped criteria no test covered, plus one unsatisfiable by construction, so
anything **not** executable is marked as such instead of being smuggled through.

- [ ] **SC-1** A `.md` upload reaches `completed` with `chunk_count > 0`, and the
      extracted text equals the file's decoded text exactly (no stripping).
      *Test*: unit — `ParserFactory.get_parser("text/markdown")` is the `TXTParser`
      instance and `parse()` is identity on decoded bytes; integration — full ingest
      of a `.md` fixture asserting status and `chunk_count`.
- [ ] **SC-2** A nested JSON object yields exactly one `path.to.key: value` line per
      leaf, with arrays index-addressed.
      *Test*: unit table-driven parser cases over nested-object, array-of-scalars,
      array-of-objects, mixed and unicode fixtures, asserting the exact output text.
- [ ] **SC-3** A `key: value` line whose length fits the chunk budget appears in a
      single chunk, key and value together.
      *Test*: integration — flatten a fixture, run `ChunkingService.chunk()`, assert
      the pair is co-located in one chunk. **Scoped honestly**: this is *not*
      claimed for lines exceeding the chunk budget, which will still be split.
- [ ] **SC-4** JSON nested beyond the configured depth raises `ParseError`; the
      source lands `failed` with the `parse_failed` code and **no** `RecursionError`
      escapes.
      *Test*: unit — synthetic deep document asserting `ParseError`; use-case test on
      `ingest_document` asserting status and `PARSE_FAILURE_PREFIX`.
- [ ] **SC-5** A DOCX whose members cumulatively expand past the cap is rejected,
      and the governed reader stops after at most `cap + one read chunk` bytes.
      *Test*: parser unit test with a crafted zip-bomb fixture asserting `ParseError`,
      plus an instrumented-reader assertion on bytes consumed. **Note**: the byte-count
      assertion is the executable proxy — peak process memory is deliberately *not*
      asserted, because that measurement is not reliable in CI.
- [ ] **SC-6** A zip whose header **lies** (`ZipInfo.file_size` declares a small
      value, actual inflation is large) is still rejected.
      *Test*: unit — fixture with a forged `file_size`. This is what makes "we do not
      trust `file_size`" executable rather than a comment.
- [ ] **SC-7** A zip with many members each individually under the cap, but
      cumulatively over it, is rejected.
      *Test*: unit — N-member fixture. Guards the per-member-cap failure mode.
- [ ] **SC-8** Every existing DOCX/PDF/TXT parser test stays green **unmodified**.
      *Test*: the existing `tests/unit/test_text_parsers.py` cases, unchanged.
- [ ] **SC-9** `/formats` lists `text/markdown` and `application/json` with labels
      and extensions, and the drift gate reports zero registry keys lacking metadata.
      *Test*: existing `test_formats_contract.py` + `test_formats_endpoint.py`.
- [ ] **SC-10** `deriveContentType()` resolves `.md` and `.json` files against a
      formats payload containing the new entries, with **zero** frontend source edits.
      *Test*: existing vitest suite extended with fixtures. **Scoped honestly**: this
      exercises our derivation logic, not the browser's MIME reporting, which is
      environment-dependent.
- [ ] **SC-11** Gates green: `ruff check`, `ruff format --check`, `mypy src`,
      `lint-imports` at 3 kept / 0 broken, and `KB_REQUIRE_INTEGRATION=1 uv run pytest`
      with no pre-existing test deleted or weakened.

**Not executable — say so rather than fake it.** "The bound is reusable by XLSX/PPTX
without modification" cannot be tested while no XLSX/PPTX parser exists. It is a
**design-review** item (signature takes bytes/stream + cap, no DOCX-specific
knowledge), verified by reading code, and it is recorded here as such.

## Proposal question round

Written here because this executor cannot prompt interactively. These assumptions
hold unless corrected; each one changes the spec if answered differently.

1. **Cap value.** Assumed a fixed byte cap (e.g. 200-500 MiB) measured against real
   documents, *not* a compression ratio — this repo has zero ratio precedent, only
   flat byte caps (`upload_max_bytes`, `_MAX_NAME_LENGTH`). Confirm flat-bytes over
   ratio.
2. **Depth limit.** Assumed a fixed nesting depth (e.g. 100) applied during
   flattening. Confirm that exceeding it is a hard **reject**, rather than truncating
   the document and ingesting what fits.
3. **Key-path syntax.** Assumed `.` as separator and `: ` as the key/value delimiter,
   with arrays as `items.0`. Confirm; keys containing those characters need an
   escaping rule.
4. **Non-object JSON roots.** Assumed a top-level array or scalar is valid and
   flattens with `0.`-style roots, rather than being rejected.
5. **Malformed JSON.** Assumed `ParseError` → `parse_failed`, consistent with a
   corrupt DOCX. Confirm no partial/lenient parsing.
