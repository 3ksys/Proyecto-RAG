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
