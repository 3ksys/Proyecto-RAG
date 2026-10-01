# Review ledger — chat-markdown-y-desborde

- Lane: Chico → exactly one lens, `review-reliability` (dominant risk: rendering behavior of the
  markdown answer and the shell's horizontal layout; tests asserting the new per-element classes).
- Target: uncommitted working tree of `fix/chat-markdown-y-desborde` vs `dev`, 2026-10-01.
- Run: one sweep, read-only, model Opus, effort `medium`. The phase table recommends `high` for
  review lenses; this run used `medium`.
- Receipt: none. Review chains in this repo never advance past genesis, so no content-bound receipt
  is obtainable. This ledger is a non-authoritative record. No receipt was hand-authored.

| id | lens | location | severity | claim | evidence_class | status |
|---|---|---|---|---|---|---|
| RELIABILITY-001 | reliability | `apps/frontend/tests/unit/MessageBubble-markdown.test.tsx:103-112`; `apps/frontend/components/molecules/MessageBubble.tsx:217-223` | WARNING | The MUST "inline citations MUST keep resolving inside any of those elements (heading, list item, table cell, blockquote)" is only asserted for `h2` and `li`; the `td`/`th`/`blockquote` citation wrappers are untested, so dropping any of them keeps the suite green. | deterministic | info |

Severe findings: 0. No refuter batch, no correction transaction, no scoped validator.

Follow-ups (recorded in `tasks.md`):
- RELIABILITY-001: extend `test_citations_stay_inline_inside_a_list_item_and_a_heading` (or add a
  sibling test) with a table cell, a header cell and a blockquote carrying `[source: X]`; mutate by
  replacing each `makeCitationWrapper` for `td`/`th`/`blockquote` with a plain element and confirm red.
