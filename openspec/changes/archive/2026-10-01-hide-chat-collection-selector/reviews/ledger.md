# Review ledger — hide-chat-collection-selector

- Lane: Chico → exactly one lens, `review-reliability` (dominant risk: behavior/state of the two
  chat pages after removing the collection selector and its auto-selection).
- Target: uncommitted working tree of `feat/hide-chat-collection-selector` vs `dev`, 2026-10-01.
- Run: one sweep, read-only, model Opus, effort `medium`. The phase table recommends `high` for
  review lenses; this run used `medium`.
- Receipt: none. Review chains in this repo never advance past genesis, so no content-bound receipt
  is obtainable. This ledger is a non-authoritative record. No receipt was hand-authored.

| id | lens | location | severity | claim | evidence_class | status |
|---|---|---|---|---|---|---|
| RELIABILITY-001 | reliability | `apps/frontend/tests/unit/ChatPage.test.tsx:113-115`; `apps/frontend/tests/unit/ChatConversationPage.test.tsx:61-62` | WARNING | The MUST "the two chat routes MUST NOT call `GET /collections`" has no verifier capable of failing: `useCollections` is a plain mock (not a spy) in both test files, so reintroducing the call keeps the suite green. | deterministic | info |
| RELIABILITY-002 | reliability | `apps/frontend/stores/collectionStore.ts:4-5`; `apps/frontend/components/organisms/ChatPanel.tsx:263`; `apps/frontend/types/api.ts:1220`; `apps/frontend/tests/unit/app/sources-page.test.tsx:8,16`; `apps/frontend/tests/unit/components/SourcesFilterBar.test.tsx:6` | SUGGESTION | Doc comments still describe the deleted `CollectionSelector` as a live writer/consumer of the active collection. | deterministic | info |

Severe findings: 0. No refuter batch, no correction transaction, no scoped validator.

Follow-ups (recorded in `tasks.md`):
- RELIABILITY-001: turn the `useCollections` mock into a `vi.fn()` and assert it is never called
  from either chat route; mutate by reintroducing the call and confirm red.
- RELIABILITY-002: rewrite the six stale comments so none names `CollectionSelector` as existing.
