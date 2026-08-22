# Tasks: query-project-existence-check (fix W8)

> Fresh review lineage required — `conversation-domain-backend`'s prior lineage is
> `escalated`, terminal, cannot reopen.


## Orchestrator addition: the placement mutation must be read by MESSAGE, not by colour

Task 3.3 correctly records "whichever fails" rather than predicting one symptom, since it was not
executed. That honesty leaves one trap open, and it is the trap that has bitten twice in this repo
already: **a red for the wrong reason is not evidence.**

The two possible reds are NOT equivalent:

1. **The `semantic_search` spy list is non-empty.** This is the red we want: retrieval ran before the
   check, which is exactly the defect.
2. **The response is no longer a clean 403.** This may mean the router's own `except Exception`
   swallowed `_NeverCalledLLM`'s `AssertionError` and reshaped it into a 500. That is a red, but it
   proves the fake fired — not that the ORDER is wrong in the way the test claims to measure. It also
   means the test's own assertion never got to run.

So task 3.3 MUST read the failure message and record WHICH mechanism fired. If only (2) occurs, the
test is measuring the fake's blast radius rather than the ordering property, and it needs
restructuring — assert on the spy FIRST, so the ordering claim is checked before any exception path
can reshape the response.

Related, and the reason this matters here: `_http_exception_handler` replaces a 403's detail with the
generic `"Forbidden"` string (`api/error_handlers.py:204-238`, verified). So response BODIES cannot
discriminate much on this path — the spy is the load-bearing assertion, not the status text.


## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | ~130-170 (prod ~20, tests ~110-150) |
| 400-line budget risk | Low |
| Chained PRs recommended | No |
| Suggested split | Single PR |
| Delivery strategy | ask-on-risk |
| Chain strategy | pending |

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: pending
400-line budget risk: Low

### Suggested Work Units

| Unit | Goal | Likely PR | Focused test command | Runtime harness | Rollback boundary |
|------|------|-----------|----------------------|-----------------|-------------------|
| 1 | Fix W8: order project-existence check before retrieval/generation | PR 1 | `KB_REQUIRE_INTEGRATION=1 uv run pytest apps/backend/tests/integration/test_query_persists_turn.py apps/backend/tests/integration/test_query_endpoint.py -v -o addopts=""` (from `apps/backend`) | Real Postgres testcontainer `pgvector/pgvector:pg16`; Docker via `docker version` — same command | Revert the new check + 3 new tests; no migration, isolated to `query.py` + 2 test files |

## Phase 1: RED — failing tests, written first

- [ ] 1.1 `test_query_persists_turn.py` (~L122): add `_PHANTOM_PROJECT_ID = str(uuid.uuid4())`, never inserted by `_seed_tenancy`.
- [ ] 1.2 Same file (~L164): add `_NeverCalledLLM(_FakeLLM)` near `_ExplodingLLM`, same subclassing pattern, overriding `generate` AND `generate_tool` to `raise AssertionError(...)` — reuses `_AggregateFakeLLM`'s raise idiom (`test_query_endpoint.py:266-289`).
- [ ] 1.3 Same file (~L668): add `test_phantom_project_id_rejected_before_retrieval_and_llm` (query-answering, MODIFIED). Claims via `make_claims(_ORG_ID, (_PHANTOM_PROJECT_ID,), roles={_PHANTOM_PROJECT_ID: "analyst"}, sub=asker)` — not `_claims()` — so RBAC passes and only the DB check can 403. `client_factory(claims, llm=_NeverCalledLLM())`; spy on `semantic_search` via the `patch(...)` idiom at L650-661. Call `_post_query(client, project_id=_PHANTOM_PROJECT_ID)` with and without `conversation_id`; assert 403 + empty spy list both times.
- [ ] 1.4 Same file (~L631): add `test_post_query_with_phantom_project_id_returns_403_and_writes_nothing` (api-endpoints, MODIFIED); same phantom claims as 1.3, default `_FakeLLM`; assert 403 + zero rows (`_count_rows`) in both tables.
- [ ] 1.5 `test_query_endpoint.py` (~L794): add `test_query_with_nonexistent_project_id_returns_403`, reviving the pre-#2b-1 input — `_mint_token` with a fresh UUID never inserted into `projects`, same shape as L757-789; assert 403. Do not rename the existing test.
- [ ] 1.6 Run `KB_REQUIRE_INTEGRATION=1 uv run pytest apps/backend/tests/integration/test_query_persists_turn.py apps/backend/tests/integration/test_query_endpoint.py -v -o addopts=""` from `apps/backend`. Record the 3 new tests failing RED (403 expected, 500/200 actual), zero skips.

## Phase 2: GREEN — the fix

- [ ] 2.1 `apps/backend/src/mobeats_kb/api/routers/query.py`: between `conversations = PostgresConversationRepository(conn)` (L244) and the `4b` comment (L246), add `SELECT 1 FROM projects WHERE id = :project_id AND org_id = :org_id` (mirrors `api/routers/projects.py:43-44`); no row ⇒ `HTTPException(403, detail=_PROJECT_NOT_FOUND)`.
- [ ] 2.2 Add `from sqlalchemy import text`; add `_PROJECT_NOT_FOUND` beside `_CONVERSATION_NOT_FOUND`/`_TURN_CONFLICT` (~L143-147). Skip `ForbiddenError` — `_http_exception_handler` already forces any 403 detail to the same generic "Forbidden" body RBAC uses.
- [ ] 2.3 Update the docstring's ordered sequence (L10-34) and the `4b` comment (L246): insert the new check as its own step before conversation resolution; renumber the old "4b" (resolve conversation) to "4c".
- [ ] 2.4 Re-run the 1.6 command. Confirm the 3 new tests plus all pre-existing ones pass GREEN, zero skips.

## Phase 3: MUTATION — prove the ORDER, not the status

- [ ] 3.1 `cp` a backup of `query.py` BEFORE mutating.
- [ ] 3.2 Move the 2.1 check (unchanged) to just before the `6b: the writes` block — after `uc.execute(...)` succeeds (~L316).
- [ ] 3.3 Re-run `test_phantom_project_id_rejected_before_retrieval_and_llm` alone; confirm RED (non-empty spy list or non-403 response) — placement, not status, is what this test pins.
- [ ] 3.4 Restore `query.py` with `cp` from the 3.1 backup; verify with `diff -q`. Never `git checkout --`.
- [ ] 3.5 Re-run the 1.6 command once more. Confirm GREEN post-revert.

## Phase 4: Regression + static gates

- [ ] 4.1 With `KB_REQUIRE_INTEGRATION=1`, run the full `test_query_persists_turn.py`, `test_query_endpoint.py`, `test_api_endpoints.py` suites; confirm all 18 pre-existing scenarios still pass, zero skips.
- [ ] 4.2 From `apps/backend`: `uv run ruff check .`, `uv run ruff format --check .` (fix-and-reverify expected), `uv run mypy src`, `uv run lint-imports`.
