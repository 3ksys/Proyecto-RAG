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

## Explicitly NOT done, and why

- U2 (the endpoint), U3 (destructive-route guard), U4 (`/query` race), U5 (audit line), U6 (stale-count
  reconciliation + full gates) — not started. No `ports/conversation_repository_port.py`,
  `infrastructure/persistence/postgres/conversation_repository.py`, `api/routers/conversations.py`, or
  `api/routers/query.py` changes exist. `delete_own()` does not exist yet.
- No commit, no branch created — per instruction, the tree is left dirty for the orchestrator.
- Phase 7 (review-start, 4R) — orchestrator-owned, not an apply task.
