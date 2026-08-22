# Apply Progress: query-project-existence-check (fix W8)

Status: 17/17 tasks complete (all 4 phases: 6+4+5+2). Tree left dirty, nothing committed, per instructions.

## Timing table

| Phase | Wall clock | Notes |
|---|---|---|
| Context read (tasks/specs/router/tests) | ~6 min | Read query.py, projects.py, error_handlers.py, both test files, both spec deltas |
| Phase 1 (RED) | ~10 min | Includes one design correction — see Deviations |
| Phase 2 (GREEN) | ~2 min | Fix re-applied from a `git stash`, not re-typed |
| Phase 3 (MUTATION) | ~3 min | 2 edits + 1 targeted run + restore + 1 verify run |
| Phase 4 (regression + gates) | ~4 min | 1 full-suite run + 4 static gates |
| **Total** | **~25 min** | |

Container cost paid per invocation (module-scoped Postgres testcontainer, shared across the file's
tests but rebuilt per pytest process): isolated single-test runs took 6-12s, full three-file runs
took 18-24s — consistent with the "13-22s per invocation" baseline noted for this repo.

## Deviation #1 (self-caught, corrected before any test ran): GREEN written before RED

I implemented the Phase 2 router fix first, then noticed I had violated Strict TDD ordering before
writing a single test. Corrected by `git stash push -m "..." -- apps/backend/src/mobeats_kb/api/routers/query.py`
(scoped to that one file only — the tree had unrelated dirty files from a parallel frontend agent
that MUST NOT be touched), confirmed `git diff --stat` on the file was empty, then wrote Phase 1's
tests against the genuinely unmodified router, and only then `git stash pop` to bring the fix back.
No `git checkout --` was used (repo rule). This means the RED evidence below is against the real,
untouched pre-fix code, not a re-derived approximation.

## Deviation #2 (design correction, found via the RED run itself): the ordering test's original spy was insufficient

Tasks 1.2/1.3 as written proposed `_NeverCalledLLM` with no call-tracking and a test that spies only
on `PgVectorRetrievalAdapter.semantic_search`. Before running anything, I read
`QueryKnowledgeUseCase`'s own docstring (`apps/backend/src/mobeats_kb/application/use_cases/query_knowledge.py`):
the RAG graph's flow is `1. query_analyzer (LLM tool call) -> 2. retriever -> 3. reranker -> ...`.
Intent classification runs BEFORE retrieval. That means once `uc.execute()` runs at all,
`_NeverCalledLLM.generate_tool()` raises immediately, and `semantic_search` is NEVER reached —
identically whether the project check is missing entirely, correctly placed, or WRONGLY placed
right after `uc.execute()`. A retrieval-only spy is empty in all three cases and cannot discriminate
placement, which defeats the whole point of the mutation test.

Fix: `_NeverCalledLLM` now takes a `calls: list[str]` constructor argument and appends to it
(`"generate"` / `"generate_tool"`) BEFORE raising `AssertionError`. This is the earliest possible
observable signal that `uc.execute()` started running — strictly earlier than the retrieval spy,
and unaffected by however the router or LangGraph reshapes the resulting exception. The test asserts
`llm_calls == []` FIRST, then `retrieval_calls == []`, then the status code — confirmed empirically
below to be exactly the assertion that catches the Phase 3 mutation.

This was caught and fixed BEFORE the RED run (i.e., during test authoring, not after a false-negative
mutation result), so no test evidence was ever produced against the flawed design.

## Phase 1: RED

Files touched: `apps/backend/tests/integration/test_query_persists_turn.py`,
`apps/backend/tests/integration/test_query_endpoint.py`.

Command:
```
cd apps/backend
KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_query_persists_turn.py tests/integration/test_query_endpoint.py -v -o addopts=""
```

Result: **3 failed, 28 passed, 0 skipped, 22.89s**.

- `test_post_query_with_phantom_project_id_returns_403_and_writes_nothing` — FAILED: `AssertionError: Expected 403, got 500: {"type":"about:blank","title":"Internal Server Error",...}`. Traceback: `sqlalchemy.exc.IntegrityError` / `ForeignKeyViolationError` on `conversations_project_id_org_id_fkey` — the exact W8 defect (FK violation reaching the client as a raw 500).
- `test_phantom_project_id_rejected_before_retrieval_and_llm` — FAILED at the `llm_calls == []` assertion (not the retrieval spy, not the status code): `got ['generate_tool']`. Same underlying FK 500 downstream, but the informative failure is the LLM having been touched at all.
- `test_query_with_nonexistent_project_id_returns_403` — FAILED: same 500/FK pattern as the first, in `test_query_endpoint.py`'s own client/fixture setup.

Zero skips (`KB_REQUIRE_INTEGRATION=1` would turn any skip into a failure; none occurred — Docker
28.1.1 was up and used, never inferred from ports).

## Phase 2: GREEN

File touched: `apps/backend/src/mobeats_kb/api/routers/query.py`.

Change: added `from sqlalchemy import text`; added module constant `_PROJECT_NOT_FOUND`; inserted a
new step between per-request adapter construction and conversation resolution:
```python
project_exists = await conn.execute(
    text("SELECT 1 FROM projects WHERE id = :project_id AND org_id = :org_id"),
    {"project_id": body.project_id, "org_id": claims.org_id},
)
if project_exists.first() is None:
    raise HTTPException(403, detail=_PROJECT_NOT_FOUND)
```
Updated the module docstring's ordered sequence and every "step 4b" cross-reference (4 occurrences:
the ordered list itself, the `ConversationVanishedError` note referencing "step 4b's probe", the
function docstring's "(step 4b)" call-out, and the code comment) — the project check is now 4b, the
conversation resolve is renumbered to 4c.

Command: same as Phase 1.

Result: **31 passed, 0 skipped, 17.54s.**

## Phase 3: MUTATION

- Backup: `cp apps/backend/src/mobeats_kb/api/routers/query.py <scratchpad>/query.py.pre-mutation-backup`
  (outside the repo, per the "no placeholders / never checkout --" rules).
- Mutation: removed the check from its 4b position and re-inserted the SAME code, unchanged, right
  before the `# --- 6b: the writes` comment — i.e. after the `uc.execute()` try/except, before the
  conversation/message INSERTs.
- Command: `KB_REQUIRE_INTEGRATION=1 uv run pytest "tests/integration/test_query_persists_turn.py::test_phantom_project_id_rejected_before_retrieval_and_llm" -v -o addopts=""`
- Result: **1 failed, 6.39s.**
- **Mechanism, read from the message**: `AssertionError: the LLM MUST NOT be touched for a phantom project_id; got ['generate_tool'] ... assert ['generate_tool'] == []`. This is mechanism (1) from the orchestrator's own framing (a genuine ordering-violation signal — retrieval-adjacent LLM work ran before the 403), NOT mechanism (2) (a reshaped/swallowed exception producing a non-403 status). The response's status code was never even reached by the assertion chain since `llm_calls` failed first — which is exactly the intended behavior: the spy-equivalent signal is what's load-bearing, not the status text. No test restructuring was needed at mutation time because the design correction (Deviation #2) had already moved the LLM self-report ahead of the status-code check before this run.
- Restore: `cp <backup> apps/backend/src/mobeats_kb/api/routers/query.py`, then `diff -q <backup> apps/backend/src/mobeats_kb/api/routers/query.py` → **byte-identical, no output** (confirmed restored, not `git checkout --`).
- Verify: re-ran the Phase-1/2 command → **31 passed, 0 skipped, 18.30s.**

## Phase 4: Regression + static gates

Command:
```
KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_query_persists_turn.py tests/integration/test_query_endpoint.py tests/integration/test_api_endpoints.py -v -o addopts=""
```
Result: **58 passed, 0 failed, 0 skipped, 32.57s.** (Era 57 al correr esta task; el test cruzado de tenants de RELI-001 se agrego en la correccion posterior del review.) Covers the 18 pre-existing scenarios across both
MODIFIED requirements (8 in `api-endpoints` §post-query + 10 in `query-answering`
§router-composition-root-set-tenant-guc-antes-de-retrieval, counting only scenarios NOT tagged `(new)`
by this specific delta) plus the 3 new tests plus every test in `test_api_endpoints.py`.

Static gates (from `apps/backend`), exit codes captured directly (never through a pipe to `tail`):

| Gate | Command | Exit | Result |
|---|---|---|---|
| Lint | `uv run ruff check .` | 0 | clean |
| Format | `uv run ruff format --check .` | 0 | 313 files already formatted — no fix-and-reverify pass needed this time |
| Types | `uv run mypy src` | 0 | Success: no issues found in 146 source files |
| Import boundaries | `uv run lint-imports` | 0 | 3 contracts kept, 0 broken |

## Rollback boundary

Revert is isolated to 3 files, no migration:
- `apps/backend/src/mobeats_kb/api/routers/query.py` (the fix: +38/-4 lines)
- `apps/backend/tests/integration/test_query_persists_turn.py` (+156 lines: 1 constant, 1 fake LLM
  class, 2 new tests)
- `apps/backend/tests/integration/test_query_endpoint.py` (+51/-10 lines: 1 new test, 1 stale-comment
  correction on the pre-existing `test_query_without_context_...` test)

Total diff: 239 insertions, 10 deletions across the 3 files (`git diff --stat`). Above the tasks
document's own ~130-170 estimate (mostly due to the extensive docstrings justifying the Deviation #2
design correction), still well inside the 400-line/Low-risk budget from the Review Workload Forecast
— no chained/stacked PR decision was triggered.

## What was explicitly NOT done, and why

- **Existing-conversation branch for the phantom-project scenario**: not tested, per the task's own
  verified scope note — a conversation genuinely tied to a phantom project cannot exist (it would
  have failed the identical composite FK at its own creation time), so there is no real row to
  construct such a test against. The ordering test (1.3) does exercise the `conversation_id`-present
  CODE PATH using a freshly generated, never-seeded UUID (not a real existing conversation) to prove
  the check gates both branches of the conversation-resolution step identically.
- **`ForbiddenError`**: not introduced. Verified `_http_exception_handler` (`api/error_handlers.py:204-238`)
  replaces every `HTTPException(403, ...)`'s detail with the same generic `"Forbidden"` string
  regardless of what detail is passed, so a dedicated exception type would carry a detail nothing
  downstream can surface — ceremony with no observable effect.
- **`rbac-authorization` capability**: no delta, no code change. `RbacService.authorize` remains pure,
  no I/O, confirmed unchanged by inspection — it only checks `claims.project_ids` membership.
- **`DELETE /projects/{project_id}/conversations/{conversation_id}`**: not touched. Confirmed (per
  the spec delta's own verified-scope note and independently by reading `conversation_repository.py`)
  that route operates on an already-existing row via a `WHERE id = :id AND project_id = :project_id`
  read, never an `INSERT`, so it cannot hit this FK and was out of scope.
- **`apps/frontend`**: not touched, per explicit instruction to stay within `apps/backend` while a
  parallel agent works there. Its dirty files (`stores/authStore.ts`,
  `tests/unit/stores/authStore.test.ts`, `openspec/changes/frontend-claims-shape-guard/tasks.md`)
  were present in `git status` throughout this session and were never read, staged, or modified —
  confirmed via `git stash push -- <path>` scoped strictly to the one backend file being corrected
  in Deviation #1.
- **Commit/push/branch**: not done, per instruction (agents commit only when asked; push/PR/merge
  are the user's).
- **Full backend test suite / other integration files beyond the three named**: not run — task 4.1
  names exactly `test_query_persists_turn.py`, `test_query_endpoint.py`, `test_api_endpoints.py`, and
  the orchestrator's own guidance reserves the complete gate suite for a single run elsewhere in the
  larger cycle.

## Work Unit Evidence

| Evidence | Value |
|---|---|
| Focused test command and exact result | `KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_query_persists_turn.py tests/integration/test_query_endpoint.py -v -o addopts=""` (from `apps/backend`) — 31 passed, 0 skipped (post-fix, post-revert) |
| Runtime harness command/scenario and exact result | Real Postgres testcontainer `pgvector/pgvector:pg16` via `tests/support/postgres_endpoint.py`, exercised by every command above; Docker 28.1.1 confirmed via `docker version` before starting |
| Rollback boundary | See "Rollback boundary" section above — 3 files, no migration, `cp`-based mutation revert already exercised and verified byte-identical |

## TDD Cycle Evidence (Strict TDD Mode)

| Task | RED | GREEN | REFACTOR |
|---|---|---|---|
| Project-existence check (2.1/2.2) | 3 tests written first (1.1-1.5), confirmed failing against untouched code (3 failed / 28 passed, 22.89s) — see Deviation #1 for how genuine RED was preserved after a self-caught ordering mistake | Fix applied, same 3 tests + all pre-existing pass (31 passed, 17.54s) | Docstring/comment renumbering (2.3) for internal consistency; no behavior change |
| Ordering/placement property (task 3, mutation) | N/A — this is a mutation test on already-GREEN code, not a fresh RED→GREEN task | N/A | Mutation run confirmed the property is real (1 failed with the correct mechanism), reverted byte-identical, re-verified GREEN (31 passed, 18.30s) |

## Contradictions / corrections found vs. tasks.md or spec (stated plainly)

1. **Path prefix in the two literal test commands** (Suggested Work Units table, tasks 1.6/2.4/3.5):
   written as `apps/backend/tests/integration/...` while also saying "from `apps/backend`" — that
   combination looks for `apps/backend/apps/backend/tests/...`, which does not exist. Ran instead
   from `apps/backend` with the `apps/backend/` prefix stripped (`tests/integration/...`), matching
   where `apps/backend/pyproject.toml` / `uv.lock` actually live.
2. **Design correction documented as Deviation #2 above** — the originally proposed spy design
   (retrieval-only) would not have caught the Phase 3 mutation, given `QueryKnowledgeUseCase`'s
   documented graph order (`query_analyzer` before `retriever`). Caught and fixed during test
   authoring, before any RED evidence was produced against the flawed version.
3. **`ruff format --check .` needed no fix-and-reverify pass** this time (tasks.md said to expect
   one) — passed clean on the first run, 313 files already formatted.
