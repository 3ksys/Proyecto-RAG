# Delivery decision — web-source-upload-and-delete

| Field | Value |
|---|---|
| `delivery_strategy` | `single-pr` |
| `chain_strategy` | N/A — not chained |
| `size:exception` | **RECORDED** |
| Decided by | User, 2026-08-11, after being shown the forecast and the cost of each option |
| Forecast at decision time | ~2,200–2,600 authored lines (excluding `uv.lock`), ~75 tasks in 20 phases |
| Review budget | 400 authored lines → this change is ~5.5–6.5x over |

## The exception, stated plainly

This change ships as **one pull request** whose size exceeds the 400-line review budget by roughly six times.
The chained-PR alternative (5 slices: backend foundation → upload → delete + fences → frontend plumbing → frontend UI)
was proposed by `sdd-tasks` and recommended by the orchestrator; the user chose the single PR instead.

**What the exception costs.** At ~2,400 lines a single review reliably finds shape and style problems and
reliably misses silently-failing defects. That matters more than usual here, because the four defects the
design review already caught in this exact change were all of the silent kind:

- the size cap not actually bounding the upload (`SEV-001`),
- a purge that leaves the full document behind a `204` (`SEV-002`),
- a delete that a racing ingest job resurrects into a retrievable state (`SEV-003`),
- a `File` silently replaced by a `C:\fakepath\...` string that typechecks clean (`SEV-004`).

None of those would surface from reading a large diff quickly.

## Compensating controls

The exception is taken with these already in place or required:

1. **The design was adversarially reviewed before any code exists.** 4 independent lenses + a fresh-context
   phase-contract validator, one corrective revision, verdict `approve`. See `reviews/ledger.json` and
   `reviews/receipt.json`. Most of the architectural risk was retired before implementation, not during review.
2. **Post-apply review is still a gate.** Per the lifecycle rules, implementation review runs after apply when no
   valid receipt exists for the code target. The design receipt does NOT cover the code diff.
3. **REQUIRED — work-unit commits.** The PR must be structured as reviewable work units rather than one
   undifferentiated diff, keeping each unit's tests with its code. The registry skill `work-unit-commits`
   (`C:\Users\HP\.config\opencode\skills\work-unit-commits\SKILL.md`) governs this. This is what recovers most of
   the review focus the single-PR choice gives up, without any branch coordination: one merge, many readable steps.
   The natural unit boundaries are the 5 rejected slice boundaries.
4. **Strict TDD is active**, so every unit lands with its RED test first — the reviewer reads a test that failed
   before the change alongside the change.

## Sequencing note carried from the forecast

Phase 6 (upload) and Phase 9 (delete + fences) both modify `api/routers/sources.py`. In a single PR this stops
being a rebase problem, but the commits must still land backend-before-frontend, per the design's explicit
"ship backend before frontend" ordering — otherwise intermediate commits leave the UI calling endpoints that
do not exist yet.
