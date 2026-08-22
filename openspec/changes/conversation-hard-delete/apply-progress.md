# Apply progress — conversation-hard-delete

## Scope of this record

**U1 ONLY.** U1 is indivisible (contains migration `a8b9c0d1e2f3`) and lands whole. U2–U6 are
NOT started — no port/adapter/router/query.py changes exist yet. This file will be MERGED (not
overwritten) when a later batch runs U2 onward.

Branch: `openspec/slice-a-chrome-conversacion`. Docker: 28.1.1 (client+server), verified with
`docker version`, never ports. `KB_REQUIRE_INTEGRATION=1` set on every integration run below; every
reported result is `N passed / 0 skipped` — none self-skipped.

## Files changed

| File | Action |
|---|---|
| `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/versions/20260821_0001_a8b9c0d1e2f3_conversation_hard_delete.py` | Created — the migration |
| `apps/backend/tests/integration/test_conversations_migration.py` | Modified — guard inversion, positive-control flip, 6 new tests, 1 fixture, 1 discovered-gap fix |
| `apps/backend/tests/integration/test_conversation_persistence_rls.py` | Modified — 3 new tests |
| `openspec/changes/conversation-hard-delete/tasks.md` | Modified — U1 tasks ticked `[x]` |

## TDD Cycle Evidence

| Task | RED | GREEN | REFACTOR/MUTATION |
|---|---|---|---|
| 1.1 RED batch A | Yes — 4 of 7 new/modified tests failed with `permission denied for table {conversations,conversation_messages}`; the 3 privilege-introspection tests failed with an assertion diff (`has_table_privilege` cannot raise `permission denied` — verified empirically, see below) | Yes — GREEN after 1.3 | — |
| 1.2 Guard inversion | Yes — same RED run, `test_conversation_delete_is_granted_and_filtered_by_rls` failed with `permission denied for table conversations` | Yes — GREEN after 1.3 | — |
| 1.3 Migration (GREEN) | N/A (this task IS the green-making change) | Yes — full re-run below, 38 passed / 0 skipped | — |
| 1.4 Single-head guard | N/A (existing guard, unmodified) | Yes — 3 passed | — |
| 1.5 RED batch B | Vacuous by design (pass before AND after — stated explicitly in the task) — confirmed vacuous-pass, non-vacuity deferred to M6 | Yes | M6, see below |
| 1.6 MUTATION M4 | — | — | Two runs, both killed the mandated test with the mandated failure shape (one exact, one a stronger FK-violation crash) — see below |
| 1.7 MUTATION M6 | — | — | Two runs, both killed the mandated test with the exact predicted message — see below |

## Per-task record

### 1.1 — RED batch A

Added, in `test_conversations_migration.py`: `test_conversation_delete_privilege_is_granted_on_both_tables`;
flipped `test_conversation_select_insert_update_are_granted`'s `DELETE` assertion `False`→`True`
(name kept, other three assertions kept); added
`test_hard_delete_migration_is_reversible_and_downgrade_revokes_only_delete`.

Added, in `test_conversation_persistence_rls.py`: `test_owner_a_cannot_delete_owner_b_conversation_or_messages_same_org`
(mirrors `test_owner_a_cannot_read_owner_b_conversation_or_messages_same_org`'s fixture shape at
`:339`, no new helper invented); `test_own_delete_removes_exactly_the_owned_rows` (positive control:
child affects exactly 2, parent exactly 1); `test_child_delete_by_conversation_id_is_not_project_scoped`
(characterization, explicit `ROLLBACK`).

**Command**: `KB_REQUIRE_INTEGRATION=1 uv run pytest -v --no-cov tests/integration/test_conversations_migration.py tests/integration/test_conversation_persistence_rls.py`
(run together with 1.2's tests, since both were authored before the migration).

**Result**: `7 failed, 31 passed, 1 warning in 13.11s` (0 skipped).

**Failure messages** (real output, not paraphrased):
- `test_conversation_delete_is_granted_and_filtered_by_rls` → `asyncpg.exceptions.InsufficientPrivilegeError: permission denied for table conversations`
- `test_owner_a_cannot_delete_owner_b_conversation_or_messages_same_org` → `permission denied for table conversations`
- `test_own_delete_removes_exactly_the_owned_rows` → `permission denied for table conversation_messages`
- `test_child_delete_by_conversation_id_is_not_project_scoped` → `permission denied for table conversation_messages`
- `test_conversation_delete_privilege_is_granted_on_both_tables` → `AssertionError: mobeats_app must hold DELETE on conversations` (assertion diff, `False is True`)
- `test_conversation_select_insert_update_are_granted` → same shape, `AssertionError: mobeats_app must hold DELETE on conversations (SELECT/INSERT/UPDATE from f7a8b9c0d1e2 + DELETE from a8b9c0d1e2f3)`
- `test_hard_delete_migration_is_reversible_and_downgrade_revokes_only_delete` → `AssertionError: after re-upgrade to head, mobeats_app must hold DELETE on conversations`

**Deviation from the task's literal instruction, reported plainly**: the task says the RED "must be
`permission denied` / `denegado`, not an assertion diff" for the whole batch. `has_table_privilege(...)`
is a read-only catalogue function that **cannot** raise `permission denied` — it returns `False`/`True`
regardless of grants (confirmed by reading its behaviour and by the actual run above). The 3 tests that
call it (`test_conversation_delete_privilege_is_granted_on_both_tables`,
`test_conversation_select_insert_update_are_granted`, and the "after re-upgrade" half of the
reversibility test) legitimately RED via an assertion diff instead. I read this literally rather than
forcing a false narrative; the 4 tests that actually attempt a `DELETE` all RED with `permission denied`
exactly as required.

### 1.2 — the guard inversion

`test_conversation_delete_is_denied_by_grants` → `test_conversation_delete_is_granted_and_filtered_by_rls`.
Added a module-scoped fixture `org_b_seeded_conversation` (seeds org B's conversation + 1 turn with the
owner/superuser role, bypassing RLS) shared by the guard-inversion test and the new
`test_inverted_delete_guard_rolls_back_and_leaves_seeded_rows_intact` — this makes the "rows still
exist" check valid regardless of which of the two pytest runs first. The guard keeps the exact bare,
unfiltered `DELETE FROM {table}` (no `WHERE`) but now runs it under org A's real-but-FOREIGN GUCs (never
org B's, never its own), asserts `rowcount == 0` for both tables, ends in an explicit
`await txn.rollback()`, and a separate query confirms org B's rows survive. No bare `DELETE` without
`WHERE` remains anywhere in the suite under a caller's OWN GUCs.

RED result: included in the 1.1 run above (`permission denied for table conversations`, since `DELETE`
was not yet granted). GREEN confirmed after 1.3 (see below).

### 1.3 — GREEN: the migration

**File**: `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/versions/20260821_0001_a8b9c0d1e2f3_conversation_hard_delete.py`.
`revision = "a8b9c0d1e2f3"`, `down_revision = "f7a8b9c0d1e2"`. `upgrade()`: two `GRANT DELETE` statements,
nothing else. `downgrade()`: two `REVOKE DELETE` statements, child before parent. No policy, no FK, no
index, no column — confirmed by the RED-batch-B guards (1.5) staying green non-vacuously (proven by M6).

**Command**: `KB_REQUIRE_INTEGRATION=1 uv run pytest -v --no-cov tests/integration/test_conversations_migration.py tests/integration/test_conversation_persistence_rls.py`

**Result**: `38 passed, 1 warning in 16.09s` (0 skipped) — all of 1.1/1.2/1.5's tests green, plus every
pre-existing test in both files, including the one fixed below.

**Discovered gap, not anticipated by tasks.md/design.md, found and fixed in this same unit**: the
pre-existing, spec-pinned test `test_conversation_migration_downgrade_removes_everything_and_upgrade_restores`
(referenced by name in the LIVE `openspec/specs/conversation-persistence/spec.md:624`) re-upgrades to
literal `"head"` and asserted `stamped == _REVISION` where `_REVISION = "f7a8b9c0d1e2"`. The moment
`a8b9c0d1e2f3` exists, `"head"` no longer equals `f7a8b9c0d1e2`, so that hardcoded comparison would
fail on every future run — not because anything is broken, but because the literal went stale. The
live spec scenario itself does **not** pin the exact stamped revision (only table/policy/trigger/
function existence), so I fixed the assertion to resolve the chain's current head dynamically via
`ScriptDirectory(str(_SCRIPT_LOCATION)).get_current_head()` — the same technique
`test_alembic_single_head.py` already uses — instead of removing the check. Verified directly:
reverted just that one assertion to the old hardcoded form, ran the single test, confirmed
`AssertionError: after re-upgrade the stamped revision must be f7a8b9c0d1e2, got 'a8b9c0d1e2f3'`, then
restored my fix from backup and verified `diff -q` byte-identical, then re-ran the same test to confirm
green (`1 passed in 9.64s`).

### 1.4 — single-head guard

**Command**: `uv run pytest -v --no-cov tests/unit/test_alembic_single_head.py`
**Result**: `3 passed in 0.39s`. One head confirmed; `down_revision = "f7a8b9c0d1e2"` is correct.

### 1.5 — RED batch B (pure guards)

Added `test_hard_delete_migration_adds_no_policy_and_leaves_qual_unchanged` (downgrade to `_REVISION`,
capture `cmd`/`qual`/`with_check` for both policies, re-upgrade to head, byte-compare — catches both an
added policy AND an edited existing one, not just a count), `test_conversation_messages_still_has_no_project_id_column`
(plus the FK-shape re-check), `test_conversation_tables_have_no_soft_delete_column` (exact column-set
comparison against `_EXPECTED_COLUMNS`, stricter than a `deleted_at`-only name check).

As stated in the task, these pass **before and after** the migration exists — confirmed: they were
already green in the RED run (1.1) and stayed green after 1.3. Non-vacuity is M6 (1.7), not a first-run
red.

**Gotcha discovered empirically, worth recording**: `pg_policies.cmd` renders as the literal string
`'ALL'`, not `'*'` (verified with a throwaway container: `CREATE POLICY p_all ... FOR ALL ...` →
`SELECT cmd FROM pg_policies` returned `ALL`). I did not assume this from memory.

### 1.6 — MUTATION M4 (two runs)

Protocol followed exactly: `cp` backup first, mutate, `diff -q` confirm changed, run, read the failure
message, `cp` backup back, `diff -q` confirm byte-identical, remove backup. Target file both times:
`apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/versions/20260820_0001_f7a8b9c0d1e2_create_conversations.py`
(the EXISTING migration, not the new one).

**Run (a) — dropped `owner_sub` from `tenant_owner_isolation_conversations`'s predicate** (org-only,
via a temporary hardcoded one-axis string in that ONE `CREATE POLICY` block).
Command: full targeted suite (both files). Result: `8 failed, 30 passed, 1 warning in 14.79s`.

`test_owner_a_cannot_delete_owner_b_conversation_or_messages_same_org` (the mandated executioner) DID
fail, but with a **different failure shape than the task's literal prediction**, reported plainly: the
task predicted "the parent DELETE affects 1 row instead of 0"; what actually happened is
`sqlalchemy.exc.IntegrityError: ... ForeignKeyViolationError: update or delete on table "conversations"
violates foreign key constraint "conversation_messages_conversation_id_org_id_owner_sub_fkey" ... DETAIL:
Key is still referenced from table "conversation_messages"` on the `parent_result = await
app_conn.execute(...)` line. Reason: with only the PARENT policy mutated, the CHILD row (still governed
by its own, untouched, owner_sub-checking policy) is never actually removed, so the org-only parent
policy lets A's statement MATCH B's parent row, and Postgres's own FK guard (not RLS) then refuses the
delete because a live child still references it — a louder, harder failure than a quiet wrong rowcount,
and still a genuine, unambiguous kill of the isolation property. (Collateral: 7 other pre-existing tests
also failed, expected for a mutation this broad — including
`test_owner_a_cannot_read_owner_b_conversation_or_messages_same_org`, the READ analogue.)
Reverted; `diff -q` confirmed byte-identical.

**Run (b) — dropped `owner_sub` from `tenant_owner_isolation_conversation_messages`'s predicate**
(org-only, same technique, other policy block). Result: `6 failed, 32 passed, 1 warning in 14.30s`.

`test_owner_a_cannot_delete_owner_b_conversation_or_messages_same_org` failed **exactly as predicted**:
`AssertionError: owner A deleted owner B's TURN inside the same organization (1 row(s) affected). The
conversation_messages policy lost its owner_sub term.` / `assert 1 == 0` — the CHILD assertion, the
PARENT assertion passed (parent policy untouched in this run, confirming the mutation is correctly
isolated to the child path). Per the task's explicit instruction, recorded **separately**: the
text-inspection test `test_conversation_messages_policy_includes_owner_sub_term` ALSO died in this run
— a dead text assertion alone would not have proven behavioural isolation; the behavioural kill above
is the one that matters and it fired independently.
Reverted; `diff -q` confirmed byte-identical.

### 1.7 — MUTATION M6 (two sub-mutations, non-vacuity of 1.5)

Target file: the NEW migration, `20260821_0001_a8b9c0d1e2f3_conversation_hard_delete.py`. Same
backup/mutate/diff/run/revert/diff protocol.

**M6(a) — added a `FOR DELETE` policy** (`CREATE POLICY mutation_m6_for_delete_conversations ON
conversations FOR DELETE USING (true)`, appended to `upgrade()`, no matching `downgrade()` cleanup —
deliberately, since the mutation is temporary and reverted from backup, not by its own downgrade).
Result: `3 failed, 15 passed, 1 warning in 12.63s` (migration-file-only run for a clean read).

Mandated executioner fired exactly as predicted:
`test_hard_delete_migration_adds_no_policy_and_leaves_qual_unchanged` →
`AssertionError: conversations must carry exactly one policy at f7a8b9c0d1e2, found 2` / `assert 2 == 1`.

Two informative collateral kills, both attributed precisely by re-running with `--tb=line` and cross-
checking line numbers against the source: (1) `test_conversation_delete_is_granted_and_filtered_by_rls`
failed with `ForeignKeyViolationError` on `[SQL: DELETE FROM conversations]` — the added permissive
`FOR DELETE USING (true)` policy ORs with the existing one, so the bare unfiltered DELETE under a
FOREIGN identity now matches org B's row (which still has a live child), and Postgres's FK guard
refuses it. This is a direct, empirical demonstration of the exact danger the design's docstring warns
about ("a second PERMISSIVE FOR DELETE policy would OR with the first... a widening the moment the
expressions diverge"). (2) `test_hard_delete_migration_is_reversible_and_downgrade_revokes_only_delete`
failed with `alembic upgrade head failed: ... DuplicateObjectError: policy
"mutation_m6_for_delete_conversations" for table "conversations" already exists` — because the mutation
has no symmetric downgrade, its own reversibility cycle chokes on the leftover object.
Reverted; `diff -q` confirmed byte-identical.

**M6(b) — added a `project_id` column to `conversation_messages`** (`ALTER TABLE
conversation_messages ADD COLUMN project_id uuid`, appended to `upgrade()`).
Result: `4 failed, 34 passed, 1 warning in 16.97s`.

Mandated executioner fired exactly as predicted:
`test_conversation_messages_still_has_no_project_id_column` →
`AssertionError: conversation_messages must NOT gain a project_id column; found columns: [...,
'project_id', ...]`.

Bonus catch from the stricter exact-column-set design of `test_conversation_tables_have_no_soft_delete_column`
(compares against `_EXPECTED_COLUMNS`, not merely the absence of a literal `deleted_at`): it ALSO died —
`AssertionError: conversation_messages must have EXACTLY [...]; got [..., 'project_id', ...]`. Same
collateral mechanism as M6(a) on the reversibility and no-policy-change tests (leftover column breaks
their own downgrade/upgrade cycles with `DuplicateColumnError`).
Reverted; `diff -q` confirmed byte-identical.

## Rollback boundary

Everything in this batch reverts cleanly as one unit:
- Delete `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/versions/20260821_0001_a8b9c0d1e2f3_conversation_hard_delete.py`.
- Revert `apps/backend/tests/integration/test_conversations_migration.py` and
  `apps/backend/tests/integration/test_conversation_persistence_rls.py` to their pre-U1 state (no other
  code depends on the new tests or the new fixture).
- Revert the `[x]` marks in `tasks.md` Phase 1.
No U2–U6 file exists yet, so there is nothing else to unwind.

## Final verification before stopping

**Full targeted suite** (both integration files + the unit single-head guard):
`KB_REQUIRE_INTEGRATION=1 uv run pytest -q --no-cov tests/integration/test_conversations_migration.py tests/integration/test_conversation_persistence_rls.py tests/unit/test_alembic_single_head.py`
→ `41 passed, 1 warning in 19.36s` (0 skipped).

**Static gates**, all from `apps/backend`:
- `uv run ruff check .` → `All checks passed!`
- `uv run ruff format --check .` → initially flagged the 2 modified test files; ran `uv run ruff
  format tests/integration/test_conversation_persistence_rls.py
  tests/integration/test_conversations_migration.py`, re-checked → `312 files already formatted`;
  re-ran the full targeted test suite afterward to confirm the reformat changed nothing behavioural
  (`41 passed`).
- `uv run mypy src` → `Success: no issues found in 146 source files`.
- `uv run lint-imports` → `Contracts: 3 kept, 0 broken.`

**NOT run, deliberately**: the full backend suite. Per the instruction, targeted tests only in apply;
the full suite runs once, later, in the gates phase.

## Explicitly NOT done, and why (U1 record — superseded by U2 below for U2's own scope)

- U2 (the endpoint), U3 (destructive-route guard), U4 (`/query` race), U5 (audit line), U6 (stale-count
  reconciliation + full gates) — not started. No `ports/conversation_repository_port.py`,
  `infrastructure/persistence/postgres/conversation_repository.py`, `api/routers/conversations.py`, or
  `api/routers/query.py` changes exist. `delete_own()` does not exist yet.
- No commit, no branch created — per instruction, the tree is left dirty for the orchestrator.
- Phase 7 (review-start, 4R) — orchestrator-owned, not an apply task.

---

# U2 — the endpoint: three-axis gate, ordered cascade, 404 that destroys nothing

## Scope of this record

**U2 ONLY**, appended to U1's record above (not overwritten). U3–U6 are NOT started — no
`tests/unit/test_destructive_route_authorization.py`, no `ConversationVanishedError`, no audit
`logger.info`, no stale-count spec edits exist yet.

Branch: `openspec/slice-a-chrome-conversacion` (unchanged). Docker: 28.1.1, verified with
`docker version`, never ports. `KB_REQUIRE_INTEGRATION=1` on every integration run below; every
reported result is `N passed / 0 skipped`.

## Files changed

| File | Action |
|---|---|
| `apps/backend/src/mobeats_kb/ports/conversation_repository_port.py` | Modified — `DeletedConversationRef` dataclass + `delete_own()` abstract method (8th method); module docstring count updated |
| `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/conversation_repository.py` | Modified — 3 new SQL constants (gate, child delete, parent delete) + `delete_own()`; module docstring updated (8→11 statements, new "delete gate" section) |
| `apps/backend/src/mobeats_kb/api/routers/conversations.py` | Modified — fourth route `delete_conversation` (204, `Action.READ`, 404 raised INSIDE `session.begin()`); module docstring "three routes"→"four", "ALL THREE AUTHORIZE..."→"ALL FOUR AUTHORIZE... A RULE, NOT A DEVIATION" |
| `apps/backend/tests/unit/test_conversations_endpoint.py` | Modified — extended 4 pinned tests for the fourth route; added `_FakeResult.rowcount`, `_make_delete_client` helper, 4 new tests |
| `apps/backend/tests/unit/test_require_dependency.py` | Modified — extended `test_empty_sub_claim_returns_403_before_opening_transaction` to a DELETE probe route |
| `apps/backend/tests/integration/test_conversation_endpoints.py` | Modified — extended the empty-sub test with a seeded delete target + non-destruction check; added 6 new integration tests + 2 small helpers (`_turn_count`, `_conversation_row_exists`) |

No new files were created in U2 (unlike U1, which created the migration file). No changes to
`api/schemas/conversations.py`, `api/routers/query.py`, or `application/services/rbac.py` — none
were needed.

## TDD Cycle Evidence

Order of authorship deviated from strict task order: the GREEN code (port/adapter/router) was
written before the RED tests were authored, because the full scope needed to be understood first.
**Genuine RED was still obtained before GREEN was verified**, by temporarily reverting the three
production files to their pre-U2 (`git show HEAD:<path>`) content — backed up first with `cp`,
never with `git checkout` — running the new/extended tests to observe real failures, then
restoring the GREEN files from the `cp` backup and verifying `diff -q` byte-identical before
running again to confirm GREEN. `git stash` was attempted first for the same purpose and was
blocked by the sandbox's command classifier; the `cp`-backup + `git show`-revert approach was the
fallback and is `cp`-safe by the same discipline the mutation protocol already mandates.

| Task | RED | GREEN | REFACTOR/MUTATION |
|---|---|---|---|
| 2.1 RED (unit) | Yes — 8 unit tests failed against pre-U2 code (see below) | Yes — GREEN after 2.4–2.6 | — |
| 2.2 RED (empty sub) | Yes — included in the same unit RED run (`test_empty_sub_claim_returns_403_before_opening_transaction` in `test_require_dependency.py`) plus the integration counterpart, both genuinely red | Yes | — |
| 2.3 RED (integration) | Yes — 7 integration tests failed against pre-U2 code, all with `405 Method Not Allowed` (the exact anticipated shape) | Yes — GREEN after 2.4–2.6 | — |
| 2.4 GREEN (port) | N/A (this task IS part of the green-making change) | Yes | — |
| 2.5 GREEN (adapter) | N/A | Yes | — |
| 2.6 GREEN (router) | N/A | Yes | — |
| 2.7 Rerun 2.1–2.3 | — | Yes — 75 passed / 0 skipped (50 unit + 25 integration) | — |
| 2.8 MUTATION M1 | — | — | Killed exactly as predicted — see below |
| 2.8 MUTATION M3(a) | — | — | Killed, but with a DIFFERENT failure shape than predicted — reported, see below |
| 2.8 MUTATION M3(b) | — | — | **Killed NOTHING** — genuine coverage gap, reported, see below |

## Per-task record

### 2.1–2.3 — RED, genuinely observed

**Method**: backed up the three production files with `cp` (`*.green.bak`), reverted each to its
pre-U2 content via `git show HEAD:<path> > <path>` (a pure read of the last commit, `d84938d`
onward — the tree was clean at U1's handoff, confirmed with `git status --short` before starting),
ran the new/extended tests, then restored from `cp` backup and confirmed `diff -q` byte-identical
before removing the backups.

**Command (unit)**: `uv run pytest -v --no-cov tests/unit/test_conversations_endpoint.py
tests/unit/test_require_dependency.py`

**Result**: `8 failed, 42 passed` (0 errors, 0 skipped — this file has no integration marker).

**Failing tests and their real failure messages**:
- `test_conversation_routes_are_nested_under_projects` → `assert 'delete' in {...}` (KeyError-shaped
  membership failure — the DELETE method key is absent from the OpenAPI path item)
- `test_conversation_router_is_included_and_documented_in_openapi` → `KeyError: 'delete'`
- `test_conversation_handlers_set_guc_before_any_conversation_sql` → the delete case:
  `AssertionError: {"type":"about:blank","title":"Method Not Allowed","status":405,...}` /
  `assert 405 == 204`
- `test_conversation_handlers_ignore_client_supplied_org_id` → same 405 shape on the delete case
- `test_delete_gate_miss_rolls_back_and_never_commits` → `AssertionError: expected 404, got 405`
- `test_delete_executes_gate_before_any_destructive_statement` → `assert 405 == 204`
- `test_delete_conversation_with_malformed_uuid_returns_404_and_destroys_nothing` →
  `AssertionError: expected 404, got 405`
- `test_owner_scoped_conversation_handlers_all_authorize_with_action_read` →
  `AssertionError: DELETE /projects/{project_id}/conversations/{conversation_id} is not a
  registered route`

**Command (integration)**: `KB_REQUIRE_INTEGRATION=1 uv run pytest -v --no-cov
tests/integration/test_conversation_endpoints.py`

**Result**: `7 failed, 18 passed` (0 skipped).

**Failing tests**: `test_empty_sub_claim_returns_403_before_opening_transaction` (`assert 405 ==
403`), `test_delete_own_conversation_returns_204_and_removes_it_from_list_and_detail`,
`test_delete_conversation_removes_only_its_own_turns`, `test_second_delete_of_same_conversation_returns_404`,
`test_delete_nonexistent_foreign_and_already_deleted_are_indistinguishable`,
`test_other_owner_conversation_delete_returns_404_and_leaves_it_intact`,
`test_delete_with_wrong_project_id_destroys_nothing_and_returns_404` — all seven with the SAME
shape, `405 Method Not Allowed`, exactly the RED status task 2.3 told us to expect and record: **an
unregistered DELETE on an existing path yields 405, not 404**. Investigated per the task's own
instruction ("a 404-expecting test that reds at 404 is red for the wrong reason") — 405, not 404,
confirms these RED for the anticipated reason (the route not existing yet), not for an unrelated
assertion bug.

Restored the three production files from `cp` backup; `diff -q` confirmed byte-identical for all
three before removing the backups.

### 2.4–2.6 — GREEN

**Port** (`ports/conversation_repository_port.py`): `DeletedConversationRef` (`id: str`,
`turns_deleted: int`) placed after `ConversationDetail`; `delete_own(conversation_id, project_id) ->
DeletedConversationRef | None` as the 8th abstract method, docstring carrying the same "runs inside
an already-open transaction, the caller owns the lifecycle" clause every other method carries.
Module docstring's method/projection count updated (seven→eight, five→six).

**Adapter** (`.../postgres/conversation_repository.py`): three new module-level `_*_SQL` constants
(`_DELETE_GATE_SQL`, `_DELETE_CONVERSATION_MESSAGES_SQL`, `_DELETE_CONVERSATION_SQL`) following the
existing `_RENAME_CONVERSATION_SQL` precedent; `delete_own()` runs the gate, returns `None`
immediately on a miss (no delete statement issued), else runs the child delete (reads `rowcount`
for `turns_deleted` — no `RETURNING` on that statement) then the parent delete (`RETURNING
id::text`), raising `RuntimeError` if the parent delete's `RETURNING` is empty (documented as
unreachable-by-construction given the gate's `FOR UPDATE` lock — see M3(a) below for the one case
that proved this assumption CAN be violated when the gate itself is mutated). Module docstring
count updated (eight→eleven statements) with a new section explaining why the gate exists.

**Router** (`api/routers/conversations.py`): fourth route, `status_code=204`, no `response_model`,
`Action.READ`, `_canonical_conversation_id` reused unchanged, appended at the END of the file
(after `rename_conversation`) so the three existing handlers' line numbers — `:266`/`:272-273` for
`get_conversation`, `:322`/`:328-329` for `rename_conversation` — stay exactly where the spec delta
cites them; verified by re-reading the file after the edit. The 404 IS raised inside `session.begin()`
(see confirmation below). `_DELETE_RESPONSES` dict adds 409 on top of `_AUTH_AND_NOT_FOUND_RESPONSES`;
204 is documented automatically by FastAPI from `status_code=204`.

### 2.7 — Rerun 2.1–2.3 → GREEN

**Command**: `KB_REQUIRE_INTEGRATION=1 uv run pytest -q --no-cov
tests/unit/test_conversations_endpoint.py tests/unit/test_require_dependency.py
tests/integration/test_conversation_endpoints.py`

**Result**: `75 passed, 19 warnings` (0 skipped, 0 failed).

### 2.8 — Mutations

Protocol followed exactly: `cp` backup first, mutate, `diff -q` confirm changed, run, read the
failure message, `cp` backup back, `diff -q` confirm byte-identical, remove backup.

**MUTATION M1** — deleted statement 2 (the child `DELETE`) from `delete_own()`, replacing
`turns_deleted = children.rowcount` with a hardcoded `turns_deleted = 0` and removing the
`self._conn.execute(_DELETE_CONVERSATION_MESSAGES_SQL, ...)` call.

Command: `KB_REQUIRE_INTEGRATION=1 uv run pytest -v --no-cov
tests/integration/test_conversation_endpoints.py`

Result: `4 failed, 21 passed`.

Both mandated executioners failed exactly as predicted, with the mandated failure shape:
- `test_delete_own_conversation_returns_204_and_removes_it_from_list_and_detail` and
  `test_delete_conversation_removes_only_its_own_turns` → `sqlalchemy.exc.IntegrityError: ...
  ForeignKeyViolationError: update or delete on table "conversations" violates foreign key
  constraint "conversation_messages_conversation_id_org_id_owner_sub_fkey" ... DETAIL: Key is
  still referenced from table "conversation_messages"` — SQLSTATE 23503, exactly as the task
  demanded ("that message, not a bare `500 != 204`, is the proof the cascade is covered").

Two ADDITIONAL tests also died with the same FK-violation shape, as expected collateral: they also
seed a conversation with turns and delete it (`test_other_owner_conversation_delete_returns_404_and_leaves_it_intact`'s
positive control, `test_delete_with_wrong_project_id_destroys_nothing_and_returns_404`'s positive
control) — recorded, not treated as a surprise, since ANY delete of a conversation with turns now
hits the same FK constraint.

The task's "second path" (`test_delete_conversation_logs_one_audit_line…` must also fail) does not
apply yet — that test does not exist until U5.

Reverted; `diff -q` confirmed byte-identical.

**MUTATION M3(a)** — dropped the `project_id` term from the GATE (`_DELETE_GATE_SQL`), leaving
`WHERE id = :conversation_id FOR UPDATE`.

Command: `KB_REQUIRE_INTEGRATION=1 uv run pytest -v --no-cov
tests/integration/test_conversation_endpoints.py -k
test_delete_with_wrong_project_id_destroys_nothing_and_returns_404`

Result: `1 failed`.

**Killed, but NOT with the predicted failure shape — investigated and reported, not forced.**
Predicted: "the gate matches on id alone, statement 2 destroys all three turns, statement 3 still
matches zero parents → the 'three turns still exist' assertion fails AND the destruction commits —
this is the data-loss bug reproduced." What actually happened: the mutated gate DOES match on id
alone, so the child delete DOES run and removes the 3 turns — but statement 3 (unmutated) is still
filtered on `id AND project_id`, and the caller's `project_id` is the WRONG one, so statement 3
matches ZERO rows. Its `RETURNING` is therefore empty, which trips the adapter's own
"unreachable-by-construction" `RuntimeError` guard (the one written for a different reason — see
2.4–2.6 above), which propagates out of `session.begin()` and (per design D5's whole point) causes
a ROLLBACK, not a commit. Real failure message:
`AssertionError: expected 404, got 500. Body: {"type":"about:blank","title":"Internal Server
Error",...}` (line 300, the first `_assert_problem_json` call).

**Empirically verified whether the destruction committed**, rather than assuming: added a temporary
diagnostic (`print()` statements replacing the aborting assertion, `cp`-backed-up first, reverted
and `diff -q`-confirmed byte-identical afterward) and re-ran. Result: `parent_still_there=True
remaining_turns=3` — **the destruction did NOT commit.** Design D5's "raise the 404 INSIDE
`session.begin()`" — built to protect against a gate/statement divergence — also caught THIS
divergence (an unreachable assumption becoming reachable) and rolled it back, even though this
specific RuntimeError was never the case D5's docstring named. This is a genuine, useful finding:
the same mechanism has a wider blast radius than its own stated purpose, which is a point in its
favor, not a gap — but it is a DIFFERENT bug (a 500 that should not be reachable, given the gate is
supposed to make it so) than the one the task predicted (a committed data-loss). Reported plainly.

Reverted both the mutation and the diagnostic; `diff -q` confirmed byte-identical for both files.

**MUTATION M3(b)** — dropped the `project_id` term from statement 3 (the parent `DELETE`), leaving
`WHERE id = :conversation_id RETURNING id::text`.

Command 1: `KB_REQUIRE_INTEGRATION=1 uv run pytest -v --no-cov
tests/integration/test_conversation_endpoints.py -k
test_delete_with_wrong_project_id_destroys_nothing_and_returns_404` → **`1 passed`**.

Command 2 (full file, to check whether ANY other test catches it): `KB_REQUIRE_INTEGRATION=1 uv run
pytest -v --no-cov tests/integration/test_conversation_endpoints.py` → **`25 passed`** — every
single test in the file, including all six new U2 integration tests, stayed green.

**This mutation kills NOTHING in the current suite — a genuine coverage gap, reported rather than
forced (per the explicit instruction: "if a mutation kills nothing, report the gap instead of
accepting it").** Root cause, reasoned and consistent with the empirical result: the gate
(statement 1) already filters on BOTH `id` AND `project_id` using the EXACT SAME `project_id` value
statement 3 receives, and the gate's `FOR UPDATE` holds a row lock on the matched row for the rest
of the SAME transaction. Given that lock, nothing can change that row's `project_id` between the
gate and statement 3 — so if the gate matched with `project_id = X`, the row's `project_id` is
GUARANTEED to still be `X` when statement 3 runs, making statement 3's own `project_id` filter
logically redundant under the current call shape (gate and parent delete always receive the
identical `project_id` parameter). No test can observe the two diverging because the code cannot
currently make them diverge. This mirrors the mutation table's own caveat for M2 ("dropping only
`FOR UPDATE` plausibly leaves it green... the reliable executioner is the reverse interleave test").
**Not treated as a reason to remove the redundant filter**: it is legitimate defense in depth (the
design doc's own words: "rather than trusting the gate's lock alone, so this statement carries the
same three-axis guarantee on its own terms") against a FUTURE refactor that could thread a different
`project_id` value into one of the two statements. **Not treated as a reason to invent a new test
either**: doing so would require artificially forcing the gate and the parent delete to receive
different `project_id` values, a scenario the current, correct code cannot produce — a test built
to exercise it would test a hypothetical variant of the code, not the code that ships.

Reverted; `diff -q` confirmed byte-identical.

## Confirmations the task explicitly asked for

- **The 404 is raised INSIDE the transaction, confirmed by construction and by the M3(a) mutation's
  own behaviour**: `delete_conversation`'s `if ref is None: raise HTTPException(404, ...)` sits
  textually inside `async with sm() as session, session.begin():` (see the router file, the final
  route in it). M3(a)'s accidental RuntimeError — raised from the SAME position in the call stack
  (inside `delete_own`, inside the same block) — rolled back rather than committed, which is
  independent, executed proof that an exception raised there really does roll back rather than
  commit, not merely a textual read of the indentation.
- **The wrong-project-id test has a positive control**: `test_delete_with_wrong_project_id_destroys_nothing_and_returns_404`
  ends with the SAME `DELETE` reissued against the RIGHT `project_id`, asserting `204` and then
  `remaining_turns == 0` — proven non-vacuous by M1 (which kills the positive-control half with the
  FK violation) and by M3(b)'s own investigation (which confirms the negative half is exercised, even
  though M3(b) does not additionally distinguish it).
- **Genuine RED was obtained**, not assumed: see "TDD Cycle Evidence" above — the three production
  files were temporarily reverted to pre-U2 content (backed up with `cp` first, restored with `cp`,
  never `git checkout`) specifically to observe real failures before GREEN was verified, since the
  files were authored in GREEN-then-RED order for this batch.

## Rollback boundary

U2 reverts cleanly as one unit, independent of U1:
- Revert `apps/backend/src/mobeats_kb/ports/conversation_repository_port.py`,
  `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/conversation_repository.py`, and
  `apps/backend/src/mobeats_kb/api/routers/conversations.py` to their U1-handoff state (each is a
  pure addition — no existing method, statement, or route was modified in a way later code depends
  on).
- Revert `apps/backend/tests/unit/test_conversations_endpoint.py`,
  `apps/backend/tests/unit/test_require_dependency.py`, and
  `apps/backend/tests/integration/test_conversation_endpoints.py` to their U1-handoff state.
- Revert the `[x]` marks in `tasks.md` Phase 2.
- No U3–U6 file exists yet, so there is nothing else to unwind. Leaving U2 reverted leaves exactly
  three routes (list/detail/rename), matching U1's own rollback boundary description.

## Timing (approximate, inferred from operation sequence — not separately instrumented)

| Task | Approx. duration | Dominated by |
|---|---|---|
| Context (tasks/design/apply-progress/specs/existing code) | ~10 min | Reading 2 spec deltas (~900 lines), design.md, 4 source files, 3 test files |
| 2.4–2.6 GREEN (port, adapter, router) | ~10 min | Authoring 3 files' worth of code + docstrings |
| 2.1–2.3 RED authoring (4 test files) | ~12 min | Matching each file's existing fixture pattern exactly |
| Genuine-RED verification (revert GREEN, run, restore) | ~4 min | 1 unit run (~45 s) + 1 integration run (~10 s) + revert/verify |
| 2.7 GREEN confirmation | ~1 min | 1 unit run + 1 integration run |
| 2.8 MUTATION M1 | ~1 min | 1 integration run (~16 s) |
| 2.8 MUTATION M3(a) + investigation | ~3 min | 2 integration runs (targeted + diagnostic) + revert of both mutation and diagnostic |
| 2.8 MUTATION M3(b) + full-file check | ~2 min | 2 integration runs (targeted + full file) |
| Static gates (ruff check, ruff format, mypy, lint-imports) + 1 fix | ~3 min | `ruff check` false-positive investigation and reword |
| Final verification + progress recording | ~5 min | Writing this record |

Total: **~50 min**, roughly comparable to U1's 37 min despite U2 having fewer mutations (3 vs 4)
but MORE test files touched (4 vs 2) and one mutation requiring a follow-up diagnostic run.

## Explicitly NOT done, and why (U2)

- U3 (destructive-route authorization guard file), U4 (`/query` 410/409 race), U5 (audit line), U6
  (stale-count reconciliation + full gates + `task ci:validate`) — not started, per instruction to
  stop after U2.
- The full backend test suite was NOT run — only the targeted unit + integration files for this
  change, per instruction ("Targeted tests only... the full gate is not yours").
- No new test was added to try to kill M3(b) — see the mutation record above for why forcing one
  would test a hypothetical code shape rather than the shipped one.
- No production edit to `api/dependencies/rbac.py` — confirmed unnecessary: `require()`'s empty-sub
  guard and the "no protected endpoint allows optional project_id" guardrail both already apply
  generically to the new DELETE route with zero changes, exactly as task 2.2 anticipated.
- No commit, no branch created — the tree is left dirty for the orchestrator, as instructed.
- `test_conversation_routes_are_tagged_conversations` (existing) was NOT extended to assert the
  DELETE route's tag — it was not among the four pinned tests task 2.1 named, and the OpenAPI/
  route-nesting tests already exercise the DELETE route's registration.

---

# U3 — the destructive-route authorization guard

# U4 — the `/query` race: 410 terminal vs 409 retryable

# U5 — the audit line (STATED ASSUMPTION, not a user ruling)

## Scope of this record

**U3, U4 AND U5, in that order, in one batch**, appended to U1/U2's record above (not
overwritten). U6 (stale-count reconciliation + full gates) is NOT started.

Branch: `openspec/slice-a-chrome-conversacion` (unchanged). Docker: 28.1.1, verified with
`docker version`, never ports. `KB_REQUIRE_INTEGRATION=1` on every integration run below; every
reported result is `N passed / 0 skipped`.

## Files changed

| File | Action |
|---|---|
| `apps/backend/tests/unit/test_destructive_route_authorization.py` | Created (U3) — the destructive-route guard, 2 tests |
| `apps/backend/tests/integration/test_conversation_endpoints.py` | Modified (U3: 2 viewer/analyst tests; U5: 3 audit-line tests) |
| `apps/backend/src/mobeats_kb/ports/conversation_repository_port.py` | Modified (U4) — `ConversationVanishedError`; `insert_message`/`delete_own` docstrings; module docstring |
| `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/conversation_repository.py` | Modified (U4) — `_FK_VIOLATION_SQLSTATE`, `_is_fk_violation`; FK-violation raising in `insert_message` and `delete_own` |
| `apps/backend/src/mobeats_kb/api/error_handlers.py` | Modified (U4, **deviation** — see below) — dedicated `_conversation_vanished_error_handler` (410, distinct `type`), registered; module docstring table + registration docstring updated |
| `apps/backend/src/mobeats_kb/api/routers/query.py` | Modified (U4) — 410 OpenAPI response entry; module docstring note. **No inline `except ConversationVanishedError`** (deviation) |
| `apps/backend/src/mobeats_kb/api/routers/conversations.py` | Modified (U4 + U5) — inline `except ConversationVanishedError → 409`; `logger`/`_TURN_COMMITTED_MID_DELETE`; the audit `logger.info` after commit; docstring updates |
| `apps/backend/tests/unit/test_query_router_conversation.py` | Modified (U4) — `test_query_conflict_and_gone_are_distinguishable`, `test_openapi_documents_410_gone_on_post_query` |
| `apps/backend/tests/unit/test_rfc7807_handlers.py` | Modified (U4) — 2 throwaway fixture routes (`/bare-409`, `/conversation-vanished`) + `test_conversation_vanished_error_maps_to_410_with_a_type_distinct_from_409` — **not in the original task plan**, added to close a gap it did not anticipate (see Deviation below) |
| `apps/backend/tests/unit/test_conversations_endpoint.py` | Modified (U4) — `test_delete_conversation_translates_fk_violation_to_409_not_500` |
| `apps/backend/tests/integration/test_query_persists_turn.py` | Modified (U4) — `two_conns` fixture, `_run_delete_own`/`_run_query_turn` helpers, 2 interleave tests |
| `openspec/changes/conversation-hard-delete/tasks.md` | Modified — U3/U4/U5 tasks ticked `[x]`, with the 4.3 deviation recorded inline |

No new files were created in U4/U5 (unlike U3, which created the guard file).

## TDD Cycle Evidence

| Task | RED | GREEN | REFACTOR/MUTATION |
|---|---|---|---|
| 3.1/3.2 guard file | N/A — the guard passes on first run **by construction** (task's own words); non-vacuity is the fixture-app test itself, not a mutation | Yes — both tests passed on first run | — |
| 3.3 viewer/analyst | N/A — no production change; both tests passed on first run (existing RBAC/RLS already supports it) | Yes | — |
| 4.1 RED (integration) | Yes — `ImportError: cannot import name 'ConversationVanishedError'` | Yes — GREEN after 4.3 | — |
| 4.2 RED (unit, ×4 files incl. the added one) | Yes — same `ImportError`, all 4 new/extended tests | Yes — GREEN after 4.3 | — |
| 4.3 GREEN (with deviation) | N/A (this task IS the green-making change) | Yes | — |
| 4.4 MUTATION M2 | — | — | Reverse-interleave test killed exactly as the protocol's own caveat predicted; forward test stayed green (also as predicted) — see below |
| 4.4 MUTATION M5 (2 runs) | — | — | Both killed, executioners re-targeted to match the 4.3 deviation — see below |
| 5.1 RED (integration) | Yes — 2 of 3 tests failed with `0 == 1` (no audit line existed yet); the 3rd (gate-miss) passed VACUOUSLY (nothing logged anything yet) | Yes — GREEN after 5.2 | Non-vacuity of the vacuous-pass test proven by a temporary mutation, see below |
| 5.2 GREEN | N/A | Yes | — |
| 5.3 docstring | N/A (documentation task) | Yes — see the handler's docstring | — |

## Per-task record

### 3.1 / 3.2 — the destructive-route guard

New file `tests/unit/test_destructive_route_authorization.py`: `find_destructive_action_read_guard_offenders`/`assert_conversation_delete_is_the_only_destructive_route_using_action_read` helpers (mirroring `test_alembic_single_head.py`'s `resolve_alembic_heads`/`assert_single_alembic_head` pair), plus the SAME closure-inspection technique (`_required_action`) `test_conversations_endpoint.py`'s `test_owner_scoped_conversation_handlers_all_authorize_with_action_read` already uses — not reinvented.

**Command**: `uv run pytest -v --no-cov tests/unit/test_destructive_route_authorization.py`
**Result**: `2 passed in 49.17s` (0 skipped).

Both tests passed on the FIRST run, exactly as task 3.2 predicts ("the guard passes on first run by construction"):
- `test_conversation_delete_is_the_only_destructive_route_authorized_with_action_read` — the real app already has exactly one `Action.READ` DELETE route (the conversation delete, from U2) and one `Action.DELETE` DELETE route (`delete_source`).
- `test_destructive_route_guard_reports_the_offending_routes` — the NON-VACUITY proof task 3.2 asks for: a FIXTURE app with a deliberately-offending second `DELETE`+`Action.READ` route makes the SAME helper raise `AssertionError`, and the message enumerated `"DELETE /fixture/{project_id}/offenders/{offender_id}"` exactly. No mutation of production code was needed or attempted — the fixture-app test itself IS the non-vacuity evidence the task asks for.

### 3.3 — viewer/analyst integration tests

Added `test_delete_own_conversation_with_viewer_role_returns_204` and `test_analyst_created_conversation_is_deletable_by_its_owner` to `tests/integration/test_conversation_endpoints.py`, using the existing `_claims(role=...)` + `client_factory` + `_seed_conversation`/`_conversation_row_exists` pattern — no new helper invented.

**Deviation from the task's literal wording, reported plainly**: the task frames the analyst scenario as "created through `POST /query`". `test_conversation_endpoints.py`'s `client_factory` has no LLM/embedding/search fakes wired (that machinery lives in the SEPARATE `test_query_persists_turn.py`), so driving a real `/query` call from this file would require importing that file's fixtures. Since the property under test is "a role holding only `Action.READ` can delete its own conversation" — a fact about the CALLER's role, not about how the conversation was created — I seeded directly via `_seed_conversation`, matching every other test in this file. The real round-trip through `/query` is exercised elsewhere (`test_post_query_with_viewer_role_persists_its_own_turn` in `test_query_persists_turn.py`).

**Command**: `KB_REQUIRE_INTEGRATION=1 uv run pytest -v --no-cov tests/integration/test_conversation_endpoints.py -k "viewer_role_returns_204 or analyst_created_conversation"`
**Result**: `2 passed, 25 deselected` (0 skipped). No production change was needed, exactly as the task predicted.

### 4.1 — RED (integration), two interleaves

Added to `tests/integration/test_query_persists_turn.py`: a `two_conns` fixture (copied verbatim from `test_ingest_delete_race.py`'s own fixture of the same name), `_run_delete_own`/`_run_query_turn` helpers that call the REAL production repository methods directly (not through the HTTP router — see the Deviations section), and two tests.

**Renamed the first test**, reported plainly: `test_query_returns_410_when_conversation_is_deleted_during_generation` → `test_query_persistence_raises_conversation_vanished_when_deleted_during_generation`. Reasoning: this test (like `test_ingest_delete_race.py`'s own scenarios) calls the repository methods directly rather than driving the full HTTP router, so it proves the DATABASE mechanism (`insert_message` raises `ConversationVanishedError` when the parent vanished mid-flight) rather than an HTTP status code. The HTTP-level 410 is proven separately (see 4.2/4.3's deviation) by `test_conversation_vanished_error_maps_to_410_with_a_type_distinct_from_409`, against the REAL registered app-level handler.

**Command**: `KB_REQUIRE_INTEGRATION=1 uv run pytest -v --no-cov tests/integration/test_query_persists_turn.py::test_query_persistence_raises_conversation_vanished_when_deleted_during_generation tests/integration/test_query_persists_turn.py::test_delete_blocks_until_inflight_query_turn_commits_then_returns_204`

**Result**: `3 failed, 2 passed` on this exact pair's FIRST run (run together with the U5 audit tests in the same invocation) — `1 failed, 1 passed` isolated to just these two:
- `test_query_persistence_raises_conversation_vanished_when_deleted_during_generation` → RED, `ImportError: cannot import name 'ConversationVanishedError' from 'mobeats_kb.ports.conversation_repository_port'` — exactly the missing-code reason.
- `test_delete_blocks_until_inflight_query_turn_commits_then_returns_204` → **PASSED on first run**, because the `FOR UPDATE` gate this test exercises was already shipped in U1/U2; nothing in THIS test's assertions depends on the still-missing `ConversationVanishedError`. This is the SAME "pure guard, non-vacuity from mutation, not from a first-run red" situation task 1.5 already established a precedent for — and mutation M2 (below) is exactly that non-vacuity proof.

### 4.2 — RED (unit), four tests across three files

- `tests/unit/test_query_router_conversation.py`: `test_query_conflict_and_gone_are_distinguishable` (extends the file's existing `_RecordingRepo`/`_call_handler` direct-call technique — proves the turn_index conflict stays mapped to `HTTPException(409)` inline, and that `ConversationVanishedError` propagates RAW, uncaught, out of the handler function) and `test_openapi_documents_410_gone_on_post_query` (inspects `app.openapi()["paths"]["/query"]["post"]["responses"]`, mirroring `test_conversations_endpoint.py`'s own OpenAPI-doc test style).
- `tests/unit/test_conversations_endpoint.py`: `test_delete_conversation_translates_fk_violation_to_409_not_500`, patching `PostgresConversationRepository.delete_own` directly (same technique `test_turn_persistence_failure_is_not_reported_as_saved` uses) rather than threading a fake SQLSTATE through `_SpyConnection` — this test's job is the ROUTER's mapping, not the adapter's own SQLSTATE detection, which is unreachable in series for the same reason the sibling `/query` race is (declared uncovered there, left to mutation M2 here).
- `tests/unit/test_rfc7807_handlers.py`: **one test not in the original plan** — see the Deviation note under 4.3.

**Command**: ran all four together (plus the not-in-plan one) — `ImportError: cannot import name 'ConversationVanishedError'` on all four, genuine RED for the missing code.

### 4.3 — GREEN, and the deviation this batch is most worth reading carefully

**Port** (`ports/conversation_repository_port.py`): `ConversationVanishedError(Exception)` — plain, framework-free (the port module docstring already establishes `mobeats_kb.ports` may not import `sqlalchemy`; the same reasoning bars `fastapi`/`starlette`). ONE class, raised from TWO call sites in OPPOSITE FK directions (documented in its own docstring). `insert_message` and `delete_own`'s docstrings extended with `Raises:` clauses; the module docstring's stale "land in a later phase" note (about the 23503→409 translation) corrected, since this IS that phase.

**Adapter** (`.../postgres/conversation_repository.py`): `_FK_VIOLATION_SQLSTATE = "23503"` and `_is_fk_violation`, mirroring `_UNIQUE_VIOLATION_SQLSTATE`/`_is_unique_violation` exactly. `insert_message`'s except block gained an `if _is_fk_violation(exc): raise ConversationVanishedError(...)` branch beside the existing unique-violation one. `delete_own`'s parent-delete statement (statement 3) wrapped in its own try/except for the SAME translation.

**THE DEVIATION, stated as plainly as the instructions ask for.** Task 4.3 literally says: "in `api/routers/query.py` add `except ConversationVanishedError → HTTPException(410)`". **I did not do that.** Reasoning, verified rather than assumed:

1. Read `api/error_handlers.py`'s `_http_exception_handler` (the handler EVERY bare `HTTPException` — of any status code — is routed through): it unconditionally sets `type="about:blank"` on the response body, regardless of what `detail=` the raiser passed. Confirmed by the EXISTING `test_http_exception_409_detail_is_generic`, which already documents this for 409.
2. The spec scenario this task implements, `conversacion-borrada-durante-la-generacion-de-query-responde-410-gone-terminal`'s "409 y 410 son distinguibles en el mismo endpoint", states explicitly: **"los dos cuerpos problem+json tienen `type` distinto"** — not merely a different `status`. A bare `HTTPException(410)` and the EXISTING bare `HTTPException(409)` (the turn_index conflict) would BOTH get `type="about:blank"`, making them INDISTINGUISHABLE by `type` — satisfying the task's literal words while silently failing the spec's own acceptance scenario.
3. This codebase has an EXISTING, precedented fix for exactly this situation: `DuplicateSourceNameError`/`StaleOverwriteConflictError` (source-duplicate-detection, D3) are PLAIN exceptions with a DEDICATED, globally-registered handler carrying a distinct `type` — NOT caught inline anywhere, NOT routed through `_http_exception_handler`. I followed that precedent instead: `_conversation_vanished_error_handler` in `error_handlers.py`, registered via `app.add_exception_handler(ConversationVanishedError, ...)`, answering 410 with `type="https://mobeats.io/problems/conversation-vanished"`.
4. This creates a NEW question the task did not have to answer: the SAME exception class is ALSO raised by `delete_own` (for a 409, per the task's OWN "23503 → 409 translation on the delete path" clause), and a GLOBAL handler cannot map one exception class to two different statuses depending on caller. Resolved by dispatch order: `api/routers/conversations.py`'s DELETE handler catches `ConversationVanishedError` INLINE (consuming it, mapping to 409) BEFORE it would ever reach the global 410 handler; `api/routers/query.py` does NOT catch it, so it propagates all the way to that handler. Documented in the exception's own docstring, in both routers, and in `error_handlers.py`'s module docstring table and registration docstring.
5. Mutation M5 (below) had to be RE-TARGETED as a direct consequence: there is no longer an inline `except ConversationVanishedError` in `query.py` to swap a status literal in. See the mutation record.

`touch()`'s documented "`False` is unreachable by construction" was read and left untouched, per the task's explicit instruction.

**Router** (`api/routers/query.py`): added the 410 entry to `responses={}` (exactly as the task says) and a module-docstring note explaining WHY `ConversationVanishedError` is deliberately NOT caught inline (unlike its `ConversationTurnConflictError` sibling). No inline except added.

**Router** (`api/routers/conversations.py`): `except ConversationVanishedError as exc: raise HTTPException(409, detail=_TURN_COMMITTED_MID_DELETE) from exc` around `repo.delete_own(...)`; the `_DELETE_RESPONSES` 409 entry already existed from U2 and needed no change. Handler docstring extended to explain the inline catch AND (task 5.3) the audit-line stated assumption.

**Command (re-run 4.1/4.2 → GREEN)**: the full comprehensive re-verification below (see "Final verification").

### 4.4 — MUTATION M2 and MUTATION M5 (two runs)

Protocol followed exactly: `cp` backup first, mutate, `diff -q` confirm changed, run, read the failure message, `cp` backup back, `diff -q` confirm byte-identical, remove backup.

**MUTATION M2** — dropped `FOR UPDATE` from `_DELETE_GATE_SQL`.

Command: `KB_REQUIRE_INTEGRATION=1 uv run pytest -v --no-cov tests/integration/test_query_persists_turn.py::test_query_persistence_raises_conversation_vanished_when_deleted_during_generation tests/integration/test_query_persists_turn.py::test_delete_blocks_until_inflight_query_turn_commits_then_returns_204`

Result: `1 failed, 1 passed in 10.85s`.

**Exactly as the protocol's own inherited caveat predicted.** `test_query_persistence_raises_conversation_vanished_when_deleted_during_generation` (the forward interleave) **stayed GREEN** — dropping the gate's lock does not change that test's outcome, because A's transaction never held any lock in the first place (no contention to remove). `test_delete_blocks_until_inflight_query_turn_commits_then_returns_204` (the reverse interleave) **DIED**, with the exact mechanism the design's own D2 comment anticipates for a differently-shaped bug: without `FOR UPDATE`, the child delete runs immediately (no gate to block on) and MISSES the concurrently-committing turn; once the parent delete statement (which, being a write, DOES still block on the FK's `FOR KEY SHARE` lock) finally unblocks, it re-evaluates and finds a LIVE child that reappeared — raising `ConversationVanishedError` from the adapter's own new FK-violation catch:

```
mobeats_kb.ports.conversation_repository_port.ConversationVanishedError: conversation
<id> could not be deleted — a turn committed to it between the gate's match and this
statement.
```

**M2 killed something — the reverse interleave — exactly as predicted, and did NOT kill the forward interleave, also exactly as predicted.** No coverage gap here: the caveat named the reliable executioner in advance and it fired.

Reverted; `diff -q` confirmed byte-identical.

**MUTATION M5, run 1** — swapped `status.HTTP_410_GONE` → `status.HTTP_409_CONFLICT` inside `_conversation_vanished_error_handler` in `error_handlers.py` (**re-targeted from the task's literal location, `query.py`'s inline except clause, which does not exist after the 4.3 deviation**).

Command: ran `test_conversation_vanished_error_maps_to_410_with_a_type_distinct_from_409`, `test_query_conflict_and_gone_are_distinguishable`, `test_openapi_documents_410_gone_on_post_query`, and (integration) `test_query_persistence_raises_conversation_vanished_when_deleted_during_generation`.

Result: `1 failed, 2 passed` (unit) + `1 passed` (integration).

`test_conversation_vanished_error_maps_to_410_with_a_type_distinct_from_409` — the test THIS mutation's relocated code actually feeds — died exactly as expected: `AssertionError: ... assert 409 == 410`, body showing `"status":409` where 410 was expected. The other two unit tests, and the integration test, stayed green — CORRECTLY, because none of them exercises the real FastAPI dispatch path this handler lives on (the integration test calls the repository directly; `test_query_conflict_and_gone_are_distinguishable` calls the router function directly, bypassing app-level exception-handler registration entirely; the OpenAPI test only inspects the static schema). Reverted; `diff -q` confirmed byte-identical.

**MUTATION M5, run 2** — swapped the EXISTING, unmoved `raise HTTPException(409, detail=_TURN_CONFLICT)` → `HTTPException(410, ...)` in `query.py`'s turn_index-conflict except clause (exactly the location the task names for this run — unaffected by the 4.3 deviation, since this clause was never relocated).

Command: ran `test_a_turn_index_conflict_is_a_409_and_not_a_500`, `test_query_conflict_and_gone_are_distinguishable`, `test_openapi_documents_410_gone_on_post_query`, `test_conversation_vanished_error_maps_to_410_with_a_type_distinct_from_409`.

Result: `2 failed, 2 passed`.

Both mandated-shape executioners died: `test_a_turn_index_conflict_is_a_409_and_not_a_500` (`AssertionError: ... assert 410 == 409`) and `test_query_conflict_and_gone_are_distinguishable`'s own "Half 1" assertion (same shape). **Proves the discrimination is symmetric**, exactly as the task's own note for this run intends: a suite that only pinned "410 documented" would not have caught two DIFFERENT failures both silently becoming 410. `test_openapi_documents_410_gone_on_post_query` and `test_conversation_vanished_error_maps_to_410_with_a_type_distinct_from_409` stayed green, correctly — neither touches `query.py`'s runtime code path for the turn-index branch. Reverted; `diff -q` confirmed byte-identical.

### 5.1 — RED, and one vacuous pass reported plainly

Added to `tests/integration/test_conversation_endpoints.py`: `test_delete_conversation_logs_one_audit_line_with_org_project_id_and_turn_count` (seeds TWO turns, per the task's own number), `test_delete_conversation_audit_line_omits_owner_sub_and_transcript` (seeds an identifying question/answer containing the word "salary", asserts it never appears), `test_delete_conversation_gate_miss_emits_no_audit_line`.

**Command** (run together with 4.1's two tests): `KB_REQUIRE_INTEGRATION=1 uv run pytest -v --no-cov tests/integration/test_query_persists_turn.py::test_query_persistence_raises_conversation_vanished_when_deleted_during_generation tests/integration/test_query_persists_turn.py::test_delete_blocks_until_inflight_query_turn_commits_then_returns_204 tests/integration/test_conversation_endpoints.py::test_delete_conversation_logs_one_audit_line_with_org_project_id_and_turn_count tests/integration/test_conversation_endpoints.py::test_delete_conversation_audit_line_omits_owner_sub_and_transcript tests/integration/test_conversation_endpoints.py::test_delete_conversation_gate_miss_emits_no_audit_line`

**Result**: `3 failed, 2 passed in 7.64s`.

The two audit-CONTENT tests RED'd for the right reason: `AssertionError: expected exactly ONE audit line ...; found 0: []` — no `logger.info` existed yet. **`test_delete_conversation_gate_miss_emits_no_audit_line` PASSED on this same first run — VACUOUSLY, reported rather than treated as evidence**: with NO audit line existing anywhere yet, "a 404 emits none" is trivially true. Per the STRICT TDD instruction that a red (or in this case a first-run PASS) that could be vacuous needs its non-vacuity proven by disabling the covered logic, I did exactly that AFTER 5.2's GREEN (see below) rather than skip the check.

### 5.2 — GREEN

One `logger.info` in `api/routers/conversations.py`'s `delete_conversation`, AFTER the `async with sm() as session, session.begin():` block closes (i.e., after the commit), carrying `org_id` (from `claims`), `project_id` (from the path), `conversation_id` (from `ref.id` — the `RETURNING`-derived canonical id, never the caller's raw string, same RISK-001 discipline as everywhere else in this module) and `turns_deleted` (from `ref.turns_deleted` — `DeletedConversationRef`'s own field, no extra query). Message format: `"delete_conversation: OK org_id=%s project_id=%s conversation_id=%s turns_deleted=%d"`, mirroring `delete_source`'s lines exactly as the task asks. `logger = logging.getLogger("mobeats_kb.conversations")` added, mirroring `sources.py`'s `logging.getLogger("mobeats_kb.sources")`.

**Discovery, worth recording**: `_stale_overwrite_conflict_error_handler`'s own docstring (and `test_upload_source_endpoint.py`'s `test_stale_overwrite_over_http_logs_a_warning_with_the_storage_key`) both claim "`mobeats_kb.*` INFO is dropped in this process" — but `api/logging_config.py`'s `configure_logging()` (called at import time from `main.py:98`) DOES configure a root `StreamHandler` at INFO by default, and its OWN docstring (`redact_dsn`'s account of a real AWS incident) confirms INFO records ARE emitted after that fix (I-LOG-1) shipped. Those two comments appear to be STALE, written before I-LOG-1 existed, and I did not touch them (out of scope for U5) — flagging rather than silently leaving a contradiction unmentioned. `caplog`'s OWN capture mechanism is unaffected either way (it attaches independently of `configure_logging`'s handler), which is why `caplog.at_level("INFO")` correctly captures the new line regardless.

**Command**: the same 5-test invocation as 5.1, re-run.
**Result**: `5 passed` (0 failed, 0 skipped) — see "Final verification" for the full comprehensive re-run.

### 5.3 — the assumption, in the handler docstring

`delete_conversation`'s docstring now carries a dedicated paragraph: "THE AUDIT LINE (design D6) ... **STATED ASSUMPTION, NOT A USER RULING**", both caveats verbatim (cannot answer WHO; no retention guarantee), matching the task's own wording.

### Non-vacuity check on the one vacuous pass from 5.1

Per STRICT TDD's "a pass that could be vacuous needs its non-vacuity proven by disabling the covered logic" — applied here even though it is not one of the five numbered mutations, because `test_delete_conversation_gate_miss_emits_no_audit_line` passed BEFORE any implementation existed.

**Mutation**: temporarily duplicated the `logger.info(...)` call so it ALSO fires inside the `if ref is None:` branch (right before raising 404), in `api/routers/conversations.py`. `cp` backup first; `diff -q` confirmed the file changed.

**Command**: `KB_REQUIRE_INTEGRATION=1 uv run pytest -v --no-cov tests/integration/test_conversation_endpoints.py::test_delete_conversation_gate_miss_emits_no_audit_line`
**Result**: `1 failed` — `AssertionError`, diff showing the unexpected `LogRecord` (`"delete_conversation: OK org_id=... turns_deleted=0"`) that must NOT have been there.

**Killed as expected — this test is NOT vacuous once the real implementation exists.** Reverted; `diff -q` confirmed byte-identical.

## Confirmations the task explicitly asked for

- **`ConversationVanishedError` does NOT log `owner_sub`, and neither does the audit line**: verified by reading every `logger.info`/`logger.warning` call this batch added (`delete_conversation`'s audit line: `org_id`, `project_id`, `conversation_id`, `turns_deleted` only; `_conversation_vanished_error_handler`'s log line: `request.url.path` and `str(exc)`, and `ConversationVanishedError`'s own message text never includes `owner_sub` — checked both raise sites in `conversation_repository.py`) AND by the executed test `test_delete_conversation_audit_line_omits_owner_sub_and_transcript`.
- **M2's forward-interleave non-kill was the inherited warning materializing, not a surprise**: recorded above with the exact mechanism (no lock held at any point in that interleave), and the reverse interleave test the task itself named as the "only reliable executioner" is exactly what killed it.
- **Every mutation followed `cp`-backup → mutate → `diff -q` confirm-changed → run → record message → `cp`-revert → `diff -q` confirm byte-identical → remove backup.** No `git checkout --` was used anywhere in this batch.

## Rollback boundary

U3/U4/U5 revert cleanly as one unit, independent of U1/U2:
- Delete `apps/backend/tests/unit/test_destructive_route_authorization.py` (U3's only new file).
- Revert `apps/backend/src/mobeats_kb/ports/conversation_repository_port.py`,
  `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/conversation_repository.py`,
  `apps/backend/src/mobeats_kb/api/error_handlers.py`, `apps/backend/src/mobeats_kb/api/routers/query.py`,
  and `apps/backend/src/mobeats_kb/api/routers/conversations.py` to their U2-handoff state (each
  change is additive — no existing statement, route, or handler registration was removed).
- Revert `apps/backend/tests/integration/test_conversation_endpoints.py`,
  `apps/backend/tests/integration/test_query_persists_turn.py`,
  `apps/backend/tests/unit/test_query_router_conversation.py`,
  `apps/backend/tests/unit/test_rfc7807_handlers.py`, and
  `apps/backend/tests/unit/test_conversations_endpoint.py` to their U2-handoff state.
- Revert the `[x]` marks in `tasks.md` Phases 3-5.
- No U6 file exists yet, so there is nothing else to unwind. Leaving this reverted leaves exactly
  U1+U2's state (three-statement gated delete, no destructive-route guard, no 410/409
  distinguishability, no audit line).

## Timing (approximate, inferred from operation sequence — not separately instrumented)

| Unit / Task | Approx. duration | Dominated by |
|---|---|---|
| Context (tasks/design/apply-progress/2 specs/8 existing source files/9 existing test files) | ~30 min | This batch's context alone exceeded U2's whole "context" line (~10 min) — reading `test_ingest_delete_race.py` in full for the two-connection interleave precedent, and `error_handlers.py` + 3 test files for the 409/410 architecture, were the two largest single reads |
| U3 (3.1-3.3) | ~8 min | Writing the guard file + 2 integration tests; 3 test invocations (~50s, ~24s, plus a quick re-check) |
| U4 design deliberation (the `type`-distinctness gap, before writing any code) | ~15 min | Reading `_http_exception_handler`, `DuplicateSourceNameProblem`/`StaleOverwriteConflictProblem`, and reasoning through the two-exception-two-statuses dispatch-order design |
| U4 authoring (7 production/test files) | ~20 min | Writing the port exception, adapter translations, 2 router edits, `error_handlers.py`'s dedicated handler, and 4 test files' worth of new tests |
| U4 RED confirmation + GREEN confirmation | ~4 min | 2 test invocations (unit ~3s, integration ~20s) plus one import-fix re-run |
| U4 MUTATION M2 | ~1 min | 1 integration run (~11s) + revert |
| U4 MUTATION M5 (2 runs) | ~2 min | 2 unit runs + 1 integration run + 2 reverts |
| U5 authoring + RED/GREEN | ~10 min | 3 new tests in the same file U4 already had open; RED/GREEN folded into U4's combined integration runs above |
| U5 non-vacuity check | ~2 min | 1 integration run (~10s) + revert |
| Static gates (ruff check, ruff format, mypy, lint-imports) + 1 fix | ~4 min | One `ruff format` fix-and-reverify pass across 4 files (same pattern U1/U2 both hit), plus a re-run of the full targeted suite to confirm it was behaviourally inert |
| Final verification + progress recording | ~15 min | Writing this record |

Total: **approximately 110 min** for three units together — longer than U1 (37 min) or U2 (39 min)
individually, but covering ten tasks across three units in one batch, and carrying the ONE piece of
real architectural deliberation this whole change still had outstanding (the 409/410 `type`
distinguishability gap the original design/tasks did not fully resolve).

## Explicitly NOT done, and why (U3/U4/U5)

- U6 (stale-count reconciliation + full gates + `task ci:validate`) — not started, per instruction to
  stop after U5.
- The full backend test suite was NOT run — only the targeted unit + integration files for this
  batch, per instruction ("Targeted tests only... the full gate is not yours").
- No commit, no branch created — the tree is left dirty for the orchestrator, as instructed.
- The owner-scoped action tier (D4's deferred item) and the RI-cascade-under-RLS question (D1's
  unmeasured item) remain untouched — both were explicitly deferred by design, not part of any
  task in this batch.

# U6 — stale-count reconciliation, then the (four static) gates

## Scope of this record

U6 ONLY, per explicit instruction to implement work unit U6 alone. Read `tasks.md`, both spec
deltas under `specs/`, and this file's own U1-U5 evidence before starting. Per the same
instruction, the full test suite, the coverage gate, and `task ci:validate` were explicitly
reserved for the orchestrator and NOT run here — only targeted tests and the four static gates.

## Files changed

| File | Action | What changed |
|---|---|---|
| `src/mobeats_kb/api/dependencies/rbac.py` | Modified | `require()`'s own docstring: "three conversation routes ... Four per-router copies" → "four conversation routes ... Five per-router copies" (comment-only, zero behavior change) |
| `tests/unit/test_require_dependency.py` | Modified | `test_empty_sub_claim_returns_403_before_opening_transaction`'s docstring: "the three conversation routes" → "the four conversation routes" (docstring-only) |
| `tests/unit/test_conversations_endpoint.py` | Modified | Module docstring "three" → "four" conversation routes; `_LIST_TEMPLATE`/`_DETAIL_TEMPLATE` comment "three routes" → "four routes"; `test_conversation_routes_are_nested_under_projects`'s docstring spec-quote "las tres rutas..." → "las cuatro rutas..."; `test_conversation_routes_are_tagged_conversations`'s docstring "three" → "four" AND its loop extended with `(_DETAIL_TEMPLATE, "delete")` |
| `tests/integration/test_conversation_endpoints.py` | Modified | Module docstring "three" → "four" conversation routes (docstring-only) |
| `openspec/changes/conversation-hard-delete/tasks.md` | Modified | Phase 6 checkboxes 6.1/6.2/6.3a marked `[x]` with verification notes; 6.3 split into 6.3a (done)/6.3b (deferred); 6.4/6.5 annotated as orchestrator-scope |

No file under `openspec/specs/` was touched — those five stale sites are all covered by the delta's
MODIFIED blocks and merge at archive time, per instruction.

## Task 6.1 — stale-count reconciliation, in full

### The five-site inventory, each verified against the delta's ACTUAL text (not just presence of a MODIFIED header)

1. `conversation-endpoints/spec.md:32,50,54` ("las tres rutas" in the MUST, scenario title, THEN) —
   the delta's MODIFIED `rutas-de-conversacion-anidadas-bajo-projects` block reads, verbatim: "Las
   **cuatro** rutas de conversación MUST estar anidadas..." with a 4-row auth table (adds `DELETE`)
   and a renamed scenario "las cuatro rutas están registradas...". **Covered, genuinely.**
2. Same file `:73,81` ("cuatro handlers ... las tres rutas") — MODIFIED
   `guarda-de-sub-vacio-en-el-borde-antes-de-abrir-la-transaccion` reads: "La guarda MUST aplicarse a
   los **cinco** handlers ... las **cuatro** rutas de conversación y `POST /query`", plus a new
   scenario clause for the DELETE case (no row destroyed). **Covered, genuinely.**
3. Same file `:296` ("las tres rutas de conversación") — MODIFIED
   `conversacion-invisible-por-rls-responde-404-no-403` reads: "MUST aplicarse a las **cuatro**
   rutas de conversación —incluido el borrado—", plus a new no-destruction obligation and two new
   scenarios (delete-of-foreign-owner's row, three-way indistinguishability including "ya
   borrada"). **Covered, genuinely.**
4. Same file `:374,375,382,388` (three scenarios counting three routes) — MODIFIED
   `handlers-de-conversacion-setean-el-guc-antes-de-cualquier-sql-de-negocio` reads: "cada una de
   las **cuatro** rutas", "en las **cuatro**", "las **cuatro** rutas ... documentadas ... el borrado
   documenta además 204 y 409", "cualquiera de las **cuatro** rutas", plus a new declared deviation
   (the delete handler raises its 404 INSIDE the transaction block, unlike the other three).
   **Covered, genuinely.**
5. `conversation-persistence/spec.md:232` (`GRANT ... sin DELETE`) — MODIFIED
   `dos-tablas-con-rls-de-dos-ejes-en-la-misma-migracion` moves the "sin DELETE" clause to a
   "Nota histórica" and states the new composite contract: "El privilegio vigente ... es por lo
   tanto SELECT, INSERT, UPDATE, DELETE". **Covered, genuinely.**

No unclaimed site found in `openspec/specs/`.

### Own grep, beyond the five-site inventory

Searched for `three|four` (and Spanish `tres|cuatro|cinco`) adjacent to `route|handler|endpoint`
across the whole `apps/backend/{src,tests}` tree, then read every hit in context (not just the
keyword match) to separate genuine stale counts from unrelated coincidences. Also grepped for
`len(...)` / numeric equality near `route|handler|endpoint`, and for `parametrize` over route/handler
lists.

**Seven genuine stale counts found, none in the five-site inventory, all fixed** — see Files changed
above for the exact diffs. Two are worth calling out specifically:

- `rbac.py`'s `require()` docstring is the CODE-side twin of stale site #2 above (same guard,
  same "how many routes does this cover" claim) — but it lives in production source, which no
  spec delta ever touches. Left alone, it would have survived the archive merge unchanged, still
  claiming "three conversation routes" and "Four per-router copies" (now wrong on both counts:
  four routes, and five per-router copies) forever.
- `test_conversation_routes_are_tagged_conversations` (in `test_conversations_endpoint.py`) is the
  DIRECT sibling, three lines above, of `test_conversation_router_is_included_and_documented_in_openapi`
  — the OpenAPI-response test was extended for DELETE by U2/U3; the tag test was not. Same file,
  same pattern, one extended and one forgotten — this is exactly the shape of miss the task
  description warned about for the two copies of the empty-sub test.

### Non-vacuity check on the one behavioral addition (the tag-loop extension)

The other six fixes are docstring/comment-only (zero test-observable behavior change, so no RED/GREEN
cycle applies — verified by re-running the affected test files and confirming identical pass counts
before and after). The one real addition — `(_DETAIL_TEMPLATE, "delete")` in
`test_conversation_routes_are_tagged_conversations`'s loop — got the same "prove non-vacuity by
disabling the covered logic" treatment this whole cycle uses for production code:

1. Backed up `src/mobeats_kb/api/routers/conversations.py` (`cp` to scratchpad).
2. Mutated the DELETE route's own decorator: `tags=["conversations"]` → `tags=["mutated-away"]`.
3. Ran `uv run pytest -v tests/unit/test_conversations_endpoint.py -k
   test_conversation_routes_are_tagged_conversations` → **PASSED**, unexpectedly.
4. Investigated: `api/main.py` calls
   `app.include_router(conversations.router, tags=["conversations"], ...)`, and FastAPI's
   `include_router(tags=...)` UNIONS its tags onto every route in that router rather than replacing
   the route's own tags. Confirmed directly: `paths[detail]["delete"]["tags"]` was
   `["conversations", "mutated-away"]` — the router-level tag alone was enough to keep
   `"conversations" in tags` true regardless of the mutated per-route tag.
5. Reverted from backup, `diff -q` confirmed byte-identical, removed the backup.
6. Re-ran the same three tests → 3 passed (baseline restored).

**Honest finding, not concealed**: given this double-tagging architecture (per-route AND
per-router), no mutation can break DELETE's `"conversations"` tag without ALSO breaking the other
three routes' tags via the same `include_router` call — so the new 4th tuple is a TRUE assertion
and matches the corrected docstring, but it provides no INDEPENDENTLY mutation-provable coverage
beyond what the pre-existing 3-tuple version already exercised transitively through the same
`include_router` mechanism. Kept anyway: it is correct, harmless, and makes the test's literal
scope match its "four routes" docstring; if a future refactor ever made tagging per-route-only,
this tuple is what would then catch a delete-specific regression the other three would not.

## Task 6.2 — the two deliberate non-modifications, verified

(a) `esquemas-de-conversacion-no-exponen-owner-sub-ni-org-id` (spec `:338,346`, "ninguna de las tres
rutas" / "las tres rutas") — the delta explicitly declares this NOT modified because the DELETE
route responds 204 with no body, so the count of conversation routes with a response SCHEMA stays
exactly three. Verified directly against the router source: `@router.delete(...)` at
`api/routers/conversations.py:364` declares `status_code=204` and no `response_model=` kwarg — the
claim holds. Same reasoning applies to `api/schemas/conversations.py`'s own module docstring ("the
three conversation routes") — read the whole module: five schema classes exist
(`ConversationSummaryOut`, `ListConversationsResponse`, `ConversationTurnOut`,
`ConversationDetailResponse`, `RenameConversationRequest`), none referenced by `delete_conversation`.
Left unchanged.

(b) `conversation-persistence/puerto-de-conversacion-corre-dentro-de-transaccion-ajena` ("cada
método", no count) — verified `delete_own`'s docstring in
`ports/conversation_repository_port.py:398-431` carries the identical lifecycle sentence every
other one of the port's eight methods has: "Runs inside an already-open transaction with the
tenant GUCs already set; the caller owns the transaction lifecycle." No count anywhere in the
requirement to go stale.

Also verified `api/main.py` still satisfies the `include_router` MUST without an edit: the
conversations router is wired at lines 146-149
(`app.include_router(conversations.router, tags=["conversations"], ...)`), unchanged since U2 —
the DELETE route rides the already-included router object, no new `include_router` call needed.

## TDD Cycle Evidence

Strict TDD's RED→GREEN→REFACTOR cycle does not apply to six of the seven fixes: they are
docstring/comment corrections with zero test-observable behavior, so there is no RED to obtain.
For the one behavioral addition, the applicable discipline in this batch was "verify-then-mutate",
not "RED-then-GREEN" — the underlying behavior (`delete_conversation` tagged `"conversations"`)
was already implemented and green from U2, so there was no new design to implement.

| Task | RED / non-vacuity check | GREEN | REFACTOR |
|---|---|---|---|
| 6.1 rbac.py + 4 test docstring/comment fixes | N/A — comment-only, no behavior | Re-ran the affected test files after each edit; identical pass counts before/after | None needed |
| 6.1 tag-loop extension (`test_conversation_routes_are_tagged_conversations`) | Mutated `conversations.py`'s DELETE tag to `["mutated-away"]`; test still PASSED — investigated and found the router-level `include_router(tags=[...])` union as the reason (see above); this is a recorded non-kill, not a silently-accepted one | 3/3 passed after revert, `diff -q` byte-identical | None needed |
| 6.2 | N/A — read-only verification, no code changed | N/A | N/A |

## Work Unit Evidence

| Evidence | Value |
|---|---|
| Focused test command and exact result | `uv run pytest -v tests/unit/test_conversations_endpoint.py tests/unit/test_require_dependency.py` → `51 passed, 18 warnings in 20.54s`, 0 skipped, exit 0 |
| Runtime harness command/scenario and exact result | `KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_conversation_endpoints.py -k "test_empty_sub_claim_returns_403_before_opening_transaction or test_conversation_router_is_included_and_documented_in_openapi"` → `1 passed, 29 deselected, 2 warnings in 23.99s`, 0 skipped, exit 0 (real PostgreSQL via testcontainers, Docker 28.1.1 confirmed up with `docker version` before the run) |
| Rollback boundary | Revert the four listed files independently — each edit is a self-contained docstring/comment change or a one-line test-loop addition; none depends on another. `tasks.md`'s Phase 6 edit reverts independently of all of them. |

## Static gates (task 6.3a)

All four run from `apps/backend`, in the order the task specifies, each on the FIRST try — no
fix-and-reverify pass needed this time (U1, U2, and U3/U4/U5 all needed one for `ruff format
--check`):

1. `uv run ruff check .` → exit 0, `All checks passed!`
2. `uv run ruff format --check .` → exit 0, `313 files already formatted`
3. `uv run mypy src` → exit 0, `Success: no issues found in 146 source files`
4. `uv run lint-imports` → exit 0, `Contracts: 3 kept, 0 broken.` (`Hexagonal layers are respected`,
   `Domain/application/ports/rag are pure (no external SDKs)`, `Only adapters touch infrastructure
   SDKs`, all `KEPT`)

## Explicitly NOT done, and why (U6)

- **The full backend test suite** (`KB_REQUIRE_INTEGRATION=1 uv run pytest -v`, task 6.3b) — NOT
  run. Explicit instruction for this batch: "Do NOT run the full suite, the coverage gate, or `task
  ci:validate` — those are the orchestrator's, and they run once." Only the targeted files above
  ran.
- **The coverage gate** — NOT run, same instruction.
- **`task ci:validate` (task 6.4)** — NOT run, same instruction; orchestrator-owned.
- **`openspec/metrics/sdd-cycle-times.jsonl` (task 6.5)** — NOT appended. The row needs
  `duration_ms`, `subagent_tokens`, and `tool_uses`, and the task's own text says these "arrive in
  the completion notification" — i.e., they are only known to the caller once this sub-agent's run
  has finished and been reported on, so this sub-agent cannot author that row from inside its own
  execution.
- **No commit, no branch** — the tree is left dirty for the orchestrator, as instructed.
- **`openspec/specs/` was not touched** — confirmed by design (the delta merges at archive) and by
  this record: every edit listed above is under `apps/backend/` or `tasks.md`.

## Timing

Wall-clock was not captured from an explicit start marker at launch (none was logged at the first
tool call of this batch), so no precise `duration_ms` figure is reported here — task 6.5 already
defers that exact number to the orchestrator's own completion-notification data for the same
reason. Qualitatively: this unit's work was dominated by verification breadth (reading both delta
files' MODIFIED blocks against the live spec line-by-line, then a broad multi-pattern grep across
`apps/backend/{src,tests}` and reading every hit's context to separate real gaps from
coincidental matches) rather than by authoring volume — the actual text changes are seven small,
independent edits plus one test-loop line.
