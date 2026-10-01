# Review ledger — rebrand-tekiio-ui

- Lane: Medio → exactly one lens, `review-reliability` (dominant risk: behavior/state of the new
  chat scope selector and the `cn()` chokepoint change).
- Target: uncommitted working tree of `feat/rebrand-tekiio-ui` vs `dev`, 2026-10-01, before
  commit `0c6e03b`.
- Run: one sweep, read-only, model Opus, effort `medium`. The table recommends `high` for review,
  but the user was asleep and could not be asked before launch.
- Receipt: none. Review chains in this repo never advance past genesis, so no content-bound receipt
  is obtainable. This ledger is a non-authoritative record. No receipt was hand-authored.

| id | lens | location | severity | claim | evidence_class | status |
|---|---|---|---|---|---|---|
| RELIABILITY-001 | reliability | `apps/frontend/lib/chat/scopeSelection.ts:82-100`; `apps/frontend/app/(app)/chat/page.tsx:367,418` | WARNING | On a `?new=1` tab whose conversation was adopted, the "Área de consulta" selector stays disabled until the page remounts. This happens when canonicalization is skipped because the collection changed mid-query. No test covers the selector after that skip. | inferential | info |

Severe findings: 0. No refuter batch, no correction transaction, no scoped validator.

Checked with no findings:
- Scope races: in-flight disable, existing conversation opens a new chat, follow-ups send the
  stored scope, `new=1` and `attach_project_id` preserved.
- The `cn()` tailwind-merge registration.
- Guard tests: token-contrast, token-ledger, the `shadow-m3-2` retirement.
- Test determinism.

Follow-up: RELIABILITY-001 (re-enable the selector, or navigate, when canonicalization is skipped).
