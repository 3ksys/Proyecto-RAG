# Review ledger — chat-shell-unificado

**Status: non-authoritative mirror.** No content-bound receipt is obtainable in this repo: review
chains never advance past genesis, so `receipt.json` / `transaction.json` / `chain-bundle.json` do not
exist and were NOT hand-authored. This file records the review outcome as handed off by the
orchestrator; it is not a lifecycle-gate input.

## Transaction

| Step | Actor | Outcome |
|---|---|---|
| Lane / tier | Chico, standard diff | exactly ONE lens: `review-reliability` |
| Initial sweep | review-reliability | 1 CRITICAL, 2 WARNING (frozen below) |
| Refuter (single batch) | review-refuter | RELIABILITY-001 **inconclusive** |
| Corroboration | orchestrator browser experiment (Chromium) | RELIABILITY-001 **corroborated**: 91 stuck/unstuck transitions in 1500 ms with no input |
| Correction | one transaction, unit **C1** (`tasks.md`) | fixed 001, 002, 003 |
| Scoped fix-delta validator | review-scoped-fix-validator | **approve**; 001/002/003 verified; appended SCOPED-001 (WARNING, info) |
| Final verification | sdd-verify | see `../verify-report.md` |

Counters: lenses 1, refuter batches 1, correction transactions 1, scoped validations 1. Budget spent;
no further review, refuter, correction or validation may start for this lineage.

## Frozen findings

| id | lens | location | severity | claim | evidence_class | status |
|---|---|---|---|---|---|---|
| RELIABILITY-001 | reliability | `apps/frontend/components/organisms/ChatPanel.tsx` (`TranscriptTurn`, sticky question row) | CRITICAL | Sticking toggled the in-flow height of the sticky row (`line-clamp-2`); Chromium scroll anchoring shifted `scrollTop`, the sentinel re-intersected and the turn unstuck, looping every frame with no input | inferential -> corroborated by execution | verified |
| RELIABILITY-002 | reliability | `ChatPanel.tsx` (pinned button name) | WARNING | Accessible name did not carry the turn's question, so pinned buttons of different turns were indistinguishable | inferential | verified (fixed: `Ir al inicio de la consulta: {pregunta}`) |
| RELIABILITY-003 | reliability | `ChatPanel.tsx` (unstick path) | WARNING | Unsticking while focus was inside the pinned control unmounted it and dropped focus to `<body>` | inferential | verified (fixed: focus moves to the turn before unmount) |
| SCOPED-001 | scoped-fix-validator | `ChatPanel.tsx:174` / `tests/unit/ChatPanel.test.tsx:2221` | WARNING | No test asserts the stuck bar actually renders the question text: removing `before:content-[attr(data-question)]` leaves every test green (unit asserts only the `data-question` attribute; the e2e clamp anti-vacuity check would still pass with an empty compact bubble) | deterministic (grep) | info -> follow-up F5 in `tasks.md` |

WARNING/SUGGESTION rows are non-blocking `info`.
