# Review ledger (NON-AUTHORITATIVE MIRROR) — consulta-multi-area-coleccion

> This file is a human-readable mirror written by the final verify phase from the review state the
> orchestrator handed over. It is **not** a receipt and **not** authoritative state.
>
> **No content-bound receipt exists for this change and none is obtainable in this repo**: the
> native store (`<git-common-dir>/gentle-ai/review-transactions/v1/`) has no lineage for
> `consulta-multi-area-coleccion` (checked 2026-10-02), and every lineage in this repo stays at
> genesis — chains never advance. Do NOT hand-author `receipt.json`, `transaction.json`,
> `chain-bundle.json` or `gate-context.json`. Pre-commit / pre-PR receipt validation for this change
> therefore cannot succeed and must be reported as `missing`, not faked.

## Transaction summary

| Item | Value |
|---|---|
| Lane / tier | Grande — full 4R (migration, authorization over N entries, new RLS, retroactive revocation on read) |
| Initial lenses | risk, resilience, readability, reliability (one sweep each) |
| Refuter | 1 batch (RESILIENCE-001 the only inferential severe finding) |
| Correction transactions | 1 (2 work units: C1, C2) — commit `982faa4` |
| Scoped fix-delta validator | 1 run — `approve`; C1 and C2 verified; no fix-caused rows appended |
| Final mutation round | 47 mutants, 42 killed; 3 real gaps closed by tests in `de54bc4` (M1a, M1h, M3a, now killed); 2 equivalent (M10a, C1c), documented in `tasks.md` |
| Effort | lenses, refuter, correction, validator: `high`; apply, BM, gates: `medium` |
| Terminal state | approved by scoped validator (mirror only; no native receipt) |

## Frozen findings

| id | lens | severity | evidence_class | status | claim (neutral) | resolution |
|---|---|---|---|---|---|---|
| RISK — | risk | — | — | — | Empty ledger: no findings | — |
| RESILIENCE-001 | resilience | CRITICAL | inferential | corroborated (refuter) → fixed → verified | Migration `a6b7c8d9e0f1` could wait unboundedly on locks and the rollback path (return to previous image / downgrade) was not safe or documented | C2 (user option B): `SET LOCAL lock_timeout = '5s'` first in `upgrade()`/`downgrade()`; fix-forward runbook `docs/setup/consulta-multi-area-coleccion-deploy-runbook.md`; downgrade refusal message points to it. Tests `test_upgrade_fails_fast_behind_a_lock_on_areas_and_leaves_the_schema_untouched`, `test_downgrade_fails_fast_behind_a_lock_on_areas_and_leaves_the_schema_untouched` |
| RESILIENCE-002 | resilience | WARNING | — | info | (non-blocking) | not corrected by design |
| RELIABILITY-001 (= READABILITY-002) | reliability / readability | CRITICAL | deterministic | corroborated → fixed → verified | On bare `/chat` resuming the latest conversation, entry availability was read from the listing row (no `available`), so no entry was marked unavailable and the composer never closed | C1: `ChatPanel.tsx` reads `available` only from the detail scope; listing row is a placeholder. Tests `test_resuming_the_latest_conversation_disables_the_composer_when_no_entry_is_available`, `test_resuming_the_latest_conversation_marks_only_the_revoked_entry`, `test_resuming_the_latest_general_conversation_keeps_the_composer_enabled_when_blocked` |
| RELIABILITY-002 | reliability | WARNING | — | info | (non-blocking) | — |
| RELIABILITY-003 | reliability | WARNING | — | info | (non-blocking) | — |
| READABILITY (4 WARNING) | readability | WARNING | — | info | (non-blocking; individual IDs not handed to verify) | — |
| READABILITY (2 SUGGESTION) | readability | SUGGESTION | — | info | (non-blocking) | — |

WARNING/SUGGESTION rows are `info`: they never drove correction and do not block approval.

## Mutation survivors (final round, against code that ships)

| Mutant | Kind | Outcome |
|---|---|---|
| M1a | real gap (`if self.kind not in LEGAL_KINDS` → `if False`) | closed in `de54bc4` by `test_conversation_scope_rejects_an_illegal_kind_when_built_directly` |
| M1h | real gap (unknown sensitivity dropped in a mixed set) | closed in `de54bc4` by `test_a_mixed_set_with_an_unknown_sensitivity_is_rejected_not_trimmed` |
| M3a | real gap (folder count per entry) | closed in `de54bc4` by `test_reauthorize_counts_lost_folders_not_entries_that_lost_any` |
| M10a | equivalent (`key={draftId}` unmounts the old panel before a late answer) | documented, no test |
| C1c | equivalent (availability reads detail entries in either order) | documented, no test |

## Open item blocking merge (not a review finding)

- Task **2.5** — dev-DB backfill classification measurement and max-areas-per-org vs the 100 cap.
  Needs the user with a role that bypasses RLS (BYPASSRLS); script ready at
  `apps/backend/scripts/measure_scope_selection_backfill.py`.
