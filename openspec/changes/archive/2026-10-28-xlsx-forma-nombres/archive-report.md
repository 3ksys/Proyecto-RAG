# Archive report — `xlsx-forma-nombres`

- Date: 2026-10-28. **Medio** lane, one lens (`risk`) and one correction transaction. Branch
  `feat/ingesta-pptx`. Backlog item S-07.
- Store: openspec. Files live in this directory. There is no `proposal` or `design` (Medio lane).
- Moved with `git mv` from `openspec/changes/xlsx-forma-nombres/`, and the source no longer exists
  (`test ! -e` returned OK).
  - `tasks.md` and both deltas are unmodified renames.
  - `reviews/ledger.md` received the scoped validation result before the move.
  - `verify-report.md` and this report were added after the move.

## Archive gates

| gate | result |
|---|---|
| Tasks | `tasks.md` has no `- [ ]` (8 checked: 1.1 to 1.8) |
| Verify | **PASS WITH WARNINGS**: 0 open CRITICAL, W1 no native receipt |
| Native receipt | None exists (W1). Approval is in the `reviews/ledger.md` mirror, terminal `approved` |
| Citation gate | before: rc=0, 2327 typed citations, 27 unresolved. After: rc=0, 2347 typed citations, 27 unresolved (baseline) |
| `task ci:validate` | rc=0 |

## Specs merged

| capability | requirement | action |
|---|---|---|
| `xlsx-ingestion-memory-bound` | `xlsx-xml-name-shape-bound` | ADDED: transcribed verbatim, in Spanish as in the delta, at the end of `## Requirements` |
| `xlsx-ingestion-memory-bound` | `xlsx-zip-container-bound-reuse` | MODIFIED: whole block replaced. The bound runs before `_load_workbook`, the spies target `_load_workbook`, and two `_Verificación pytest:_` citations were added |
| `text-parsers` | `xlsx-parser` | MODIFIED: whole block replaced. Only the first paragraph changed: three-step open over a guarded zip, MUST NOT call `openpyxl.load_workbook` |

- **Provenance notes.** `text-parsers` got a "Modified by `xlsx-forma-nombres`" note in its header.
  `xlsx-ingestion-memory-bound` got one in its archived-provenance section.
- **Archive note applied.** The `## Purpose` of `xlsx-ingestion-memory-bound` now lists the XML
  name-shape bound.
- **EOL preserved** with `io.open(newline="")`: `text-parsers` stays CRLF and
  `xlsx-ingestion-memory-bound` stays LF. `git diff --stat` is proportional: +137 for the ADDED
  block, plus the notes.

## Normative-reference sweep

Before the merge, `openpyxl.load_workbook` appeared 5 times in `openspec/specs`. All 5 were inside
the two replaced requirements, and no other main spec names it. The PPTX name-shape text in
`text-parsers` (`pptx-projection-bounds`) still holds, because the guard semantics are unchanged.
No spec mentions expat reparse deferral, so the RISK-001 fix leaves no dangling MUST.

## Other files

`docs/planning/pendientes.md`: S-07 is closed and moved to "Cerrados", citing `e3d56e3b`, `75a2e4b7`,
`4c0bbee5` and `cb99f1d7` and the path of this archive. S-08 (RISK-003) and S-09 (RISK-002) stay
open.
