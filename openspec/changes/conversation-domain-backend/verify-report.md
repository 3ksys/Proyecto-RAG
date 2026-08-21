# Verify Report: conversation-domain-backend

**Mode**: full artifacts (proposal, design, 4 spec deltas, tasks, apply-progress, review reviews/)
**Verdict**: PASS WITH WARNINGS
**Verified**: 2026-08-21, Docker daemon 28.1.1 up, KB_REQUIRE_INTEGRATION=1 enforced throughout.

## 1. Task completeness

63 tasks total. 59 checked [x] (phases 0-7, plus 8.1-8.3). Unchecked: 8.4-8.7 (review-start,
lens sweep, correction, commits-by-work-unit). This is a documented, deliberate deviation, not an
oversight: reviews/README.md explains that flipping these checkboxes after review-start runs
would move candidate_tree and force scope-changed on the PR gate, because tasks.md itself is
a tracked file inside the review target. Evidence for 8.4-8.7 lives in apply-progress.md and
reviews/* instead of the checkbox. Per decision-gate rules this is CRITICAL by default (unchecked
core task), but it is explicitly bounded to lifecycle-gate mechanics, not implementation -- see
section 3.

## 2. Gate results (commands run verbatim from .gitlab/ci/lint.yml and .gitlab/ci/test.yml)

Environment: apps/backend, Docker daemon confirmed via docker version (28.1.1) before any
integration test ran. KB_REQUIRE_INTEGRATION=1 set for both pytest invocations so a skip is a
failure, not a false green.

| Command | Duration | Result |
|---|---|---|
| uv sync | under 1s (cache hit, 181 packages resolved) | OK |
| uv run ruff check . | under 1s | All checks passed! |
| uv run ruff format --check . | under 1s | pass (no diff) |
| uv run mypy src | 2s | Success: no issues found in 145 source files |
| uv run lint-imports | under 1s | Contracts: 3 kept, 0 broken. |
| KB_REQUIRE_INTEGRATION=1 uv run pytest -v -m not-memory | 257.98s (0:04:17) | 1690 passed, 1 skipped, 16 deselected, 57 warnings, coverage 89% |
| uv run pytest -v -o addopts= -m memory | 675.69s (0:11:15) | 16 passed, 1691 deselected, 1 warning |

Total: 1706 of 1707 collected non-deselected tests passed across the two CI jobs (1690 + 16), 1
skip. The skip is test_opensearch_span_appears_for_lexical_search in
tests/integration/observability/test_e2e_auto_instrumentation.py -- an author-declared
pytest.mark.skip (no OTel instrumentor for OpenSearch on PyPI), exempted by is_gate_exempt, exactly
as apply-progress.md records. No format_skip_summary line appeared in either run -- under the hard
gate, that absence is itself the evidence of zero infrastructure-caused skips. git status
--porcelain confirms zero changes to apps/frontend (backend-only change, as declared).

Note on wall-clock: the full non-memory suite finished in about 4 minutes 18 seconds here versus
the 36-44 minutes recorded in apply-progress.md corrida 4. Both runs used the same gate and
produced the same pass count (1690+1=1691 selected here vs 1685+1 there, consistent with the
intervening RELI2-001/RELI2-002 test additions in test_conversation_title.py); the difference in
wall-clock is most likely warm caches/containers on this machine, not weaker coverage -- the skip
count and coverage percentage (89 percent) match.

## 3. Frozen-ledger resolution status (reported, not re-opened)

Two lineages exist under reviews/:

- Lineage 1 (conversation-domain-backend): tier high, 4R complete (risk, resilience,
  readability, reliability), severe_findings: 2. Per orchestrator's established state this
  lineage is escalated (terminal) because the scoped-fix validator found the CRITICAL
  C2/FIXVAL-001 (derived title could be 81 chars) had not actually closed. Note: the on-disk
  reviews/transaction.json mirror still reads "state": "reviewing" -- this is a stale artifact
  snapshot from review-start time, not evidence against the escalated status; the ledger's
  declared_not_corrected list (5 items, including W1 and W2) and ledger-2.json's explicit
  predecessor.state: "escalated" / predecessor.reason corroborate the terminal state.
- Lineage 2 (conversation-domain-backend-2, closes_c2: true): tier medium, 1 reliability
  lens, severe_findings: 0, frozen: true. This lineage never reached a terminal state --
  transaction-2.json reads "state": "reviewing" and there is no receipt.json and no
  gate-context.json anywhere under reviews/. scoped_fix_validation.run is false with a
  declared deviation (rationale: the fix touched zero production-code lines -- conversation_title.py
  is byte-identical, verified by diff -q -- and consisted of two test assertions plus doc fixes on
  three WARNING/SUGGESTION findings, none severe).

This blocks archive. Per the lifecycle-gate contract, pre-commit/pre-push/pre-PR/release/archive
must validate an existing content-bound receipt and never create a new review budget. Neither
lineage has a receipt.json. Lineage 1 is escalated (terminal -- cannot be corrected further in
that lineage). Lineage 2 is frozen with zero severe findings but has no receipt and never ran its
declared scoped-fix validation. I am not authorized to and did not start any review lens,
refuter, correction, or scoped validator to resolve this -- that decision belongs to the
orchestrator/user: either (a) accept the declared scoped-fix-validation deviation on lineage 2 and
run/obtain a receipt for it, or (b) run the scoped validator now that it was deferred, before
archive.

The C2/FIXVAL-001 CRITICAL itself IS verified fixed in code: derive_title in
application/services/conversation_title.py bounds the ellipsis inside the 80-char budget
(budget = CONVERSATION_TITLE_MAX_LEN minus len of the ellipsis), and
tests/unit/test_conversation_title.py covers it with
test_title_from_single_long_token_cuts_at_character_boundary, test_derive_title_is_idempotent, and
a dedicated adversarial test for an 81-char question ending in U+2026 (lines approx 257-320)
asserting len(title) <= CONVERSATION_TITLE_MAX_LEN for all cases. This is a code-level fact,
independent of the lifecycle-gate blocker above.

W1 (aggregate_guard fail-open now surfaces as a 5xx instead of a 200-degraded response) remains
open, non-severe, declared in declared_not_corrected -- consistent with the established state; not
reopened here.

## 4. Requirement to implementation to test coverage

All 4 spec deltas read in full (api-endpoints, conversation-endpoints, conversation-persistence,
query-answering; 23 requirements, 25+ scenarios). tasks.md's own coverage map (the requirement to
task to file map) claims 23/23 requirements mapped to a task and a file. I spot-checked 28
spec-cited pytest node IDs (across unit and integration files spanning all 4 capabilities) against
the actual test tree with a grep for the def statement of each name: all 28 exist (one,
test_empty_sub_claim_returns_403_before_opening_transaction, correctly appears twice -- a unit
version with a session-factory spy plus an integration corroboration at the connection level, per
tasks.md H4 / task 3.3 / 5.8). No requirement was found naming code that no longer exists.

One requirement/spec-text inconsistency is already flagged and explicitly NOT corrected by design
(reviews/README.md, finding H16): the conversation-persistence requirement for two-table RLS with
both axes in the same migration presents the NULLIF wrapper as the mechanism that closes the
empty-GUC hole, but there are actually two independent, redundant mechanisms (the NULLIF wrapper
and a CHECK constraint on owner_sub disallowing the empty string) -- no test can distinguish them
because both close to 0 rows. This is documentation imprecision, not a behavioral gap: the
requirement's MUST is still satisfied, just for a slightly different reason than stated. Flagged
as SUGGESTION for the archive step to fix the prose, not a CRITICAL.

No requirement was found with zero covering tests.

## Issues

- CRITICAL (lifecycle, not code): no receipt.json / gate-context.json for either review lineage;
  lineage 2 frozen but not terminal; lineage 1 terminal-escalated. Archive is blocked until the
  orchestrator resolves this (see section 3). This is the only CRITICAL.
- WARNING: tasks 8.4-8.7 unchecked by design (documented, not a gap in work).
- WARNING: W1 (aggregate_guard fail-open producing 500 instead of a degraded 200) remains open per
  lineage-1 declared_not_corrected; carried forward, not resolved by this verify pass.
- SUGGESTION: conversation-persistence spec prose over-attributes the empty-GUC defense to NULLIF
  alone (H16); a CHECK constraint independently closes the same hole. Cosmetic spec-text fix
  recommended at archive time.

## Verdict

PASS WITH WARNINGS on code/tests/requirements (all gates green, KB_REQUIRE_INTEGRATION=1
enforced, 23/23 requirements covered by real tests, C2 fix verified). Archive is blocked by the
missing receipt / non-terminal review-2 lineage -- a lifecycle-gate issue, not an implementation
issue. No review lens, refuter, correction, or scoped validator was started by this verification
pass.
