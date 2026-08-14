# Proposal: Ingest `application/json` (deferred from ingest-markdown-json-and-decompression-bound)

> Read `exploration.md` in this same folder before starting. It contains the exact
> attack case, the measured amplification table, the arithmetic, and the required
> bound shape. This proposal does not repeat that detail — it states scope and status.

## Status

**Not started.** This change exists to preserve the reasoning and evidence that led
to descoping `application/json` from `ingest-markdown-json-and-decompression-bound`
on 2026-08-14, so a future implementation does not have to rediscover it.

## Why this exists

`ingest-markdown-json-and-decompression-bound` shipped a `JSONParser` (key-path
flattening), then a verify-phase correction added `Settings.json_max_output_bytes`
and `Settings.json_max_leaves` to close a measured OOM (25 MiB upload of
many-tiny-leaves → 994 MiB worker peak). A bounded 4R review of that correction
**escalated**: both new caps are structurally blind to a worse attack shape — deep
nesting with large keys and a single leaf, where the flattener's own recursive
prefix-construction (`child_prefix = f"{prefix}.{key}"`) amplifies the input by
`(D+1)/2` before either cap can see it. Measured: 24.89 MiB in, 1331 MiB peak,
**accepted** by both caps. See `exploration.md` for the full derivation.

Given this was the second time a JSON size cap turned out to be blind to an
unanticipated attack shape, the orchestrator chose to descope rather than ship a
third patch under time pressure. JSON never reached production — no rollback, no
migration, no user-facing change from removing it.

## Scope (to be filled in when this change starts)

### In Scope (carried forward, still valid)

- `application/json` parser producing key-path flattening: `key.path: value`, one
  line per leaf, arrays dot-indexed, no escaping (see exploration.md's "Decisions
  already made that still hold").
- A depth guard consistent with `json_max_depth`'s original intent (hard reject,
  not truncation).
- **A size/memory bound that charges recursion-time prefix construction to the
  budget as it happens** — not a leaf-count or final-output-byte cap alone. This is
  the actual new work this change must do; everything else already exists in
  `reference/json_parser.py.txt` as a starting point (with its defect fixed).
- `ValueError` handling in `parse()` for the CPython int-string-digit-limit edge
  case documented in exploration.md, wrapped into `ParseError`.
- `_REGISTRY` / `_FORMAT_META` entries for `application/json`, added together (the
  `test_formats_contract.py` drift gate requires it).
- A new test asserting the exact measured attack shape (deep nesting, large keys,
  few leaves) is rejected — not just the many-tiny-leaves shape the previous
  correction targeted.

### Out of Scope

- Everything `ingest-markdown-json-and-decompression-bound` already scoped out:
  XLSX/PPTX ingestion, image OCR, a Markdown stripper, JSON schema
  inference/type-coercion/`$ref` resolution, retroactive re-scan of already-ingested
  sources, frontend changes (the `/formats`-driven derivation already handles a new
  registry entry with zero source changes, per the prior change's SC-10).
- Reopening the key-path convention, no-escaping decision, or root-null-handling
  decision — those are carried forward as-is (see exploration.md).

## Before implementing

1. Re-read `exploration.md`'s measured table and confirm the new bound rejects the
   exact attack shape at the depths and key sizes recorded there, not just at a
   convenient smaller scale.
2. Do not reuse `reference/json_parser.py.txt` verbatim — its header states why.
3. Get the new bound's design reviewed BEFORE a verify pass, given this shape's
   history of passing a first review and failing a second, deeper one.

## Dependencies

None new. Builds on `text/plain`/`text/markdown` already being registered and on
`archive_bounds.py`'s governed-read discipline as the pattern to mirror (incremental
accounting, abort within one unit of crossing — never accumulate-then-measure).

## Rollback Plan

N/A until implemented — this proposal currently changes no code.
