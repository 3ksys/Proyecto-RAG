# Delivery decision — sources-debt-paydown

| Field | Value |
|---|---|
| `delivery_strategy` | `single-pr` |
| `chain_strategy` | N/A — not chained |
| `size:exception` | **RECORDED** |
| Decided by | User, 2026-08-12, after being shown the forecast and the cost of each option |
| Forecast at decision time | ~1150 authored lines across 4 logical slices; 25 Strict-TDD steps |
| Review budget | 400 authored lines → ~2.9x over |

## The exception, stated plainly

Four logical slices ship as ONE pull request:

| Slice | Lines | What |
|---|---|---|
| C1 | ~260 | The live `content_type` desync + name auto-fill + clean banners across submits |
| A | ~400 | The `fetch` timeout chokepoint + the dialog's dismissal bound |
| B | ~380 | Failure classification (`failure_code`) + surfacing |
| C2 | ~110 | Bake `tokenizer.json` into the image; remove the runtime HF dependency |

The orchestrator recommended shipping **C1 alone to `dev` first** (it has zero dependency on A or B, is ~260 lines — inside budget — and fixes a defect that is LIVE in AWS today), with A→B→C2 chained separately. The user chose the single PR instead. This is the second change in a row where the single-PR option was chosen over chaining; it is recorded as decided, not pending.

**What the exception costs here, specifically:**
1. The live-bug fix ships when the WHOLE PR ships, not when its own ~260 lines are reviewed.
2. Frontend branch coverage sits at **80.03% (413/516) with roughly zero headroom**, and break-even across this change is **18 of ~22 new branches**. In a single PR, a threshold drop tells you the change broke it but not WHICH slice did.

## Compensating controls — required, not optional

1. **C1 MUST be the first commit.** That keeps it independently cherry-pickable: if review of the other three stalls, the live-bug fix can be extracted and shipped on its own. This recovers most of what the rejected option offered, at zero branch-coordination cost.
2. **The per-slice coverage gate stays per-slice.** `tasks.md` steps 1.9 / 2.9 / 3.9 run `npm run test:coverage` after each slice's tasks. Becoming a single PR does NOT license collapsing these into one end-of-change run — they are the only thing that localises a coverage regression to a slice.
3. **Work-unit commits.** Commit boundaries = slice boundaries, governed by the registry skill `work-unit-commits`. One merge, four readable steps.
4. **Slice A must be ONE atomic commit.** A partial revert of A restores the dialog's dismissal block WITHOUT its time bound — i.e. exactly the FCD-1 trap this change exists to remove. Do not scatter A across commits that could be reverted independently.
5. **If part of C1 must ever be reverted, keep the placeholder `<option value="">`** (task 1.7). Those three lines alone stop the UI from lying about the selected content type.
6. **The full six-command lint gate runs before push**: backend `ruff check .`, `ruff format --check .`, `mypy src`, `lint-imports`; frontend `npm run lint`, `npm run typecheck`. The previous change failed CI on `ruff format --check` precisely because only three of the four backend commands had been run locally.
7. **Post-apply implementation review is still a gate.** The planning artefacts are reviewed; the code is not. Neither of the two approved receipts from `web-source-upload-and-delete` covers this change's diff.

## Commit order

`C1 → A → B → C2`. This inverts `design.md`'s default (A→B→C1→C2), which the design itself sanctioned: "no design change — only the branch parents move". C1 goes first so it stays cherry-pickable, and because it is the only slice fixing something users are hitting right now.
