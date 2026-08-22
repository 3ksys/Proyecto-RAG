# Tasks: conversation-hard-delete (backend only)

> **Inputs read in full**: `proposal.md`, `design.md`, and BOTH deltas under `specs/` — **14
> operations**: `conversation-endpoints` 4 MODIFIED + 6 ADDED, `conversation-persistence`
> 1 MODIFIED + 3 ADDED. **Where proposal and design disagree, design wins**: the proposal's
> "two explicit deletes, children then parent" is a data-loss bug on the 404 path; design D2 adds the
> `SELECT … FOR UPDATE` gate that makes it a no-op. Every task below follows design.
>
> **Lane GRANDE** — migration + widened privilege + a destructive statement under two-axis RLS.
> Full cycle plus 4R after apply. Base: Alembic head `f7a8b9c0d1e2`. Branch from `dev`.
>
> **Paths are relative to `apps/backend/`** unless prefixed `openspec/`.
>
> **Strict TDD: ON, honored literally.** RED → run it → record the real failure **message** →
> GREEN → (MUTATION). A red for the wrong reason is not evidence. A RED that passes on first run is
> not evidence either: prove non-vacuity by disabling the covered logic, confirm red, revert, record.
>
> **This is Python/uv, not the frontend.** Gates, from `apps/backend`: `uv run ruff check .`,
> `uv run ruff format --check .`, `uv run mypy src`, `uv run lint-imports`, `uv run pytest`.
>
> **Docker daemon is UP (28.1.1, verified with `docker version`)**. Integration runs under
> testcontainers need only the daemon. **Every integration command below sets
> `KB_REQUIRE_INTEGRATION=1`** so a SKIP is a FAILURE: a skipped integration test is
> indistinguishable from a passing one, and this change's whole risk surface is database behaviour.
>
> **Artifact size override, declared.** The generic 530-word cap is overridden, same precedent as
> `openspec/changes/archive/conversation-domain-backend/tasks.md`. A 14-operation coverage map plus a
> five-mutation protocol does not fit in 530 words, and the map is the only thing that makes an
> unmapped MUST visible.


## Delivery: ONE PR with size:exception (decided 2026-08-21)

Forecast ~1,930 authored lines. The tasks phase recommended a single PR over a 2-PR cut, and the
orchestrator ACCEPTS it — on the correctness argument, not on convenience.

The load-bearing invariant is *no statement touches a row outside `(org_id, owner_sub, project_id)`*,
and it spans the migration AND the adapter, because `conversation_messages` has no `project_id`
column. Split at U1: PR 1's reviewer sees a widened destructive privilege with no gate anywhere in
the diff, and PR 2's reviewer sees a gate whose privilege premise is already merged. Neither reviewer
ever holds the whole invariant — which is precisely the invariant whose absence is a data-loss bug.

Size never escalates the review tier in this project; the tier here is already the maximum (4R) for
risk reasons — migration, permissions, RLS, a destructive route. So the `size:exception` costs
reviewer attention, not review depth.


## Review Workload Forecast

```text
Decision needed before apply: Yes
Chained PRs recommended: No
Chain strategy: size-exception
400-line budget risk: High
```

| Field | Value |
|---|---|
| Estimated changed lines | **~1,930** authored (additions + deletions, tests included) |
| 400-line budget risk | High — **informational only** |
| Chained PRs recommended | No |
| Suggested split | Single PR with `size:exception` |
| Delivery strategy | **Not supplied to this phase**; `ask-on-risk` assumed |
| Chain strategy | `size-exception` (maintainer acceptance required before apply) |

**High risk does NOT escalate the review tier and does not by itself justify a split.** Per
`CLAUDE.md`, size never escalates the tier; the tier is already GRANDE/4R by risk, and a change is
split by **reviewable intent**, not by growth.

**Why one PR and not a chain.** The 2-PR cut I considered was U1 (migration + privilege + RLS proof)
then U2–U6 (endpoint). I reject it: the load-bearing invariant of this change — *no statement can
touch a row outside `(org_id, owner_sub, project_id)`* — **spans the migration and the adapter**.
`conversation_messages` has no `project_id`, so the widened privilege is only safe because of the
gate. Split, PR 1's reviewer evaluates a widened destructive privilege with no gate in the diff, and
PR 2's reviewer evaluates a gate whose privilege premise is already merged. **Neither reviewer holds
the whole invariant**, which is the opposite of what 4R is for. Deploy order is unaffected:
`alembic upgrade head` precedes app start inside one merge anyway.

**The migration cannot be split, so U1 is indivisible.** One revision file, two `GRANT`s, one
`downgrade()`; a partial migration is not a migration.

### Suggested Work Units — split by deliverable behaviour, never by layer

| Unit | Deliverable behaviour (one purpose) | Focused test command (from `apps/backend`) | Runtime harness | Rollback boundary |
|---|---|---|---|---|
| **U1** | The database permits `DELETE` on both tables and provably scopes it to `(org_id, owner_sub)`. Indivisible — contains the migration. | `KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_conversations_migration.py tests/integration/test_conversation_persistence_rls.py` | `uv run alembic upgrade head` → `downgrade f7a8b9c0d1e2` → `upgrade head` against real PostgreSQL | delete `versions/20260821_0001_a8b9c0d1e2f3_*.py`; `cp` back the two test files |
| **U2** | An owner deletes their own conversation and its turns (204); anything invisible or in the wrong project is 404 **and destroys nothing**. | `uv run pytest -v tests/unit/test_conversations_endpoint.py` + `KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_conversation_endpoints.py` | the 204/404 flows against real PostgreSQL; M1 + M3 mutation runs | `ports/conversation_repository_port.py`, `.../postgres/conversation_repository.py`, `api/routers/conversations.py` — revert leaves three routes |
| **U3** | A second destructive route authorized with `Action.READ` fails the build. | `uv run pytest -v tests/unit/test_destructive_route_authorization.py` | N/A — unit by spec mandate: no DB, no container, so it cannot self-skip on a contributor's branch | new file `tests/unit/test_destructive_route_authorization.py` |
| **U4** | A conversation deleted mid-generation answers **410 (terminal)**, discriminable from the **409 (retryable)** already on `/query`. | `KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_query_persists_turn.py` | two-connection explicit interleave; M2 + M5 mutation runs | `ConversationVanishedError` + the `except` in `api/routers/query.py` — revert restores the 409-only contract |
| **U5** | A successful delete emits exactly one audit line; a 404 emits none. | `KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_conversation_endpoints.py -k audit` | caplog against a real delete | one `logger.info` in `api/routers/conversations.py` + 3 tests |
| **U6** | No stale count survives the archive merge; all five gates green once. | the five gates (task 6.2) | full suite ONCE with `KB_REQUIRE_INTEGRATION=1` | verification only — 0 production lines |

Sequential U1 → U2 → {U3, U5} → U4 → U6. U3 and U5 are the only pair with no shared file
(U3 is tests-only), so they are parallel-**eligible**; single-writer is still recommended, because
U5 edits the same handler U2 just wrote.

### How we prove the integration tests RAN

`KB_REQUIRE_INTEGRATION=1` on every integration command, and the run's own summary line must show
`passed` with **0 skipped** for the named files. A `skipped` count above zero on an integration file
is a FAILURE of that task, not a caveat.

---

## Phase 1 (U1) — grant `DELETE` and prove RLS scopes it on both axes — DONE (2026-08-21)

- [x] 1.1 **RED batch A** — everything that requires the privilege, authored **before** the
      migration so the red is real. In `tests/integration/test_conversations_migration.py`: add
      `test_conversation_delete_privilege_is_granted_on_both_tables`; flip the `DELETE` assertion in
      `test_conversation_select_insert_update_are_granted` (**:465-492**, currently
      `is False` at :490) to `is True` while **keeping the other three** privilege assertions —
      **name kept, pinned tests are extended, never renamed**; add
      `test_hard_delete_migration_is_reversible_and_downgrade_revokes_only_delete`. In
      `tests/integration/test_conversation_persistence_rls.py`: add
      `test_owner_a_cannot_delete_owner_b_conversation_or_messages_same_org` (mirror the fixture
      shape of `test_owner_a_cannot_read_owner_b_conversation_or_messages_same_org` at **:339** —
      do not invent helpers), `test_own_delete_removes_exactly_the_owned_rows` (positive control:
      child affects exactly **2**, parent exactly **1**), and
      `test_child_delete_by_conversation_id_is_not_project_scoped` (characterization, **explicit
      ROLLBACK**). **Record the failure message** — it must be `permission denied` / `denegado`, not
      an assertion diff.
- [x] 1.2 **The guard inversion** at `tests/integration/test_conversations_migration.py:443-462`.
      Rewrite `test_conversation_delete_is_denied_by_grants` →
      `test_conversation_delete_is_granted_and_filtered_by_rls`: from a **privilege** failure to a
      **policy** outcome (statement accepted, **0 rows**). **Do NOT delete it.** The mine it
      activates: line **:462** runs `DELETE FROM {table}` with **no `WHERE`** under the caller's own
      GUCs — harmless today only because the privilege denial aborts it; once `DELETE` is granted
      that line destroys every row the GUC pair owns **and the test still passes**. Therefore the
      inverted test MUST (a) probe with **foreign GUCs** for the 0-rows assertion, never its own,
      (b) end in an **explicit ROLLBACK** — there is no exception left to abort the transaction, and
      (c) leave **no `DELETE` without `WHERE` under own GUCs anywhere in the suite**. Add
      `test_inverted_delete_guard_rolls_back_and_leaves_seeded_rows_intact`. The rename is argued in
      the delta: the old name appears in no live requirement, only in the immutable archive.
- [x] 1.3 **GREEN** — create
      `src/mobeats_kb/infrastructure/persistence/postgres/versions/20260821_0001_a8b9c0d1e2f3_conversation_hard_delete.py`
      with `revision = "a8b9c0d1e2f3"`, `down_revision = "f7a8b9c0d1e2"`. `upgrade()`:
      `GRANT DELETE ON conversations TO mobeats_app` and
      `GRANT DELETE ON conversation_messages TO mobeats_app` — **nothing else**. `downgrade()`:
      `REVOKE DELETE`, **child before parent**, for symmetry with `f7a8b9c0d1e2`. **No policy, no FK
      change, no index, no column.** Docstring MUST state that the DDL is symmetric and the **data is
      not**: per W3, `pg_dump` here needs a `BYPASSRLS` role plus `--enable-row-security`,
      unavailable on the managed deployment, so **there is no restore path for a deleted
      conversation**. Rerun 1.1 and 1.2 → GREEN.
- [x] 1.4 **Single-head guard** — run
      `uv run pytest -v tests/unit/test_alembic_single_head.py::test_alembic_has_exactly_one_head`
      (existing, not renamed). Two heads means `down_revision` is wrong. This guard is unit-only by
      design so it cannot self-skip locally.
- [x] 1.5 **RED batch B** — the pure guards, which pass before *and* after the migration and
      therefore get their non-vacuity from **M6**, not from a first-run red. In
      `tests/integration/test_conversations_migration.py`:
      `test_hard_delete_migration_adds_no_policy_and_leaves_qual_unchanged` (exactly **one** policy
      per table, `cmd = ALL`, `qual`/`with_check` byte-identical to `f7a8b9c0d1e2`),
      `test_conversation_messages_still_has_no_project_id_column` (and the FK is still exactly
      `(conversation_id, org_id, owner_sub)`), `test_conversation_tables_have_no_soft_delete_column`.
- [x] 1.6 **MUTATION M4** (see protocol) — two runs, one per policy.
- [x] 1.7 **MUTATION M6** (non-vacuity of 1.5) — see protocol.

> **U1 status: DONE, apply stopped here per instruction.** See
> `apply-progress.md` for exact commands, failure messages and revert
> verification. U2 is NOT started.

## Phase 2 (U2) — the endpoint: three-axis gate, ordered cascade, 404 that destroys nothing — DONE (2026-08-22)

- [x] 2.1 **RED (unit)** in `tests/unit/test_conversations_endpoint.py`: extend the four pinned tests
      for the fourth route — `test_conversation_routes_are_nested_under_projects` (**:241**),
      `test_conversation_router_is_included_and_documented_in_openapi` (**:274**, add **204** and
      **409**), `test_conversation_handlers_set_guc_before_any_conversation_sql` (**:619**, and the
      GUC precedes **the gate**, which is the handler's first business SQL),
      `test_conversation_handlers_ignore_client_supplied_org_id` (**:668**). Add
      `test_delete_gate_miss_rolls_back_and_never_commits` (session double recording
      commit/rollback), `test_delete_executes_gate_before_any_destructive_statement` (statement
      recorder: gate first, then child, then parent, no `DELETE` before the gate),
      `test_delete_conversation_with_malformed_uuid_returns_404_and_destroys_nothing`,
      `test_owner_scoped_conversation_handlers_all_authorize_with_action_read`.
- [x] 2.2 **RED (empty `sub`, the fifth handler)** — extend
      `tests/unit/test_require_dependency.py:733` **and**
      `tests/integration/test_conversation_endpoints.py:1028`, both named
      `test_empty_sub_claim_returns_403_before_opening_transaction` (extended, not renamed), to cover
      the DELETE route: 403 `application/problem+json`, **no business SQL**, and **no row removed
      from either table**. Today the guard lives in `require(Action.READ)` and fires **before the
      transaction opens**; **no production edit is expected here** — if one turns out to be needed,
      the guard was not actually in one place and that is a finding to report, not to patch locally.
- [x] 2.3 **RED (integration)** in `tests/integration/test_conversation_endpoints.py`, reusing that
      file's existing fixture pattern:
      `test_delete_own_conversation_returns_204_and_removes_it_from_list_and_detail` (seed **three
      turns** — that is what makes M1 detectable),
      `test_delete_conversation_removes_only_its_own_turns` (sibling survives = positive control),
      `test_second_delete_of_same_conversation_returns_404`,
      `test_delete_nonexistent_foreign_and_already_deleted_are_indistinguishable`,
      `test_other_owner_conversation_delete_returns_404_and_leaves_it_intact` (with its positive
      control: B's own DELETE returns 204 and leaves zero turns), and
      **`test_delete_with_wrong_project_id_destroys_nothing_and_returns_404`** — real
      `conversation_id`, a `proj-2` the caller is a member of; the parent and its **three** turns
      MUST still exist after the request transaction ended, **plus the positive control** (the same
      DELETE against `proj-1` returns 204 and leaves zero turns). Without that control the test
      passes even if the fixture never seeded anything. **Record the RED status: an unregistered
      DELETE on an existing path yields 405, not 404** — a 404-expecting test that reds at 404 is red
      for the wrong reason and must be investigated, not accepted.
- [x] 2.4 **GREEN (port)** — `ports/conversation_repository_port.py`: `DeletedConversationRef`
      (`id: str`, `turns_deleted: int`) and `delete_own(conversation_id, project_id) ->
      DeletedConversationRef | None` as the **8th** method. Its docstring MUST carry the same
      "runs inside an already-open transaction, the caller owns the lifecycle" clause every other
      method carries — `puerto-de-conversacion-corre-dentro-de-transaccion-ajena` requires it of
      **each** method and is deliberately left unmodified, so an omission here makes that
      requirement false. `None` ⇒ nothing visible matched ⇒ 404, never 403. `owner_sub` stays barred
      from the projection.
- [x] 2.5 **GREEN (adapter)** — `.../postgres/conversation_repository.py`, pure adapter, following
      the existing module-level `_*_SQL` constant pattern (precedent `_RENAME_CONVERSATION_SQL`
      **:253**). Three ordered statements inside the caller's transaction: **(1)** gate
      `SELECT id::text FROM conversations WHERE id = :conversation_id AND project_id = :project_id
      FOR UPDATE` → `None` ⇒ return `None`; **(2)** `DELETE FROM conversation_messages WHERE
      conversation_id = :conversation_id` → rowcount is `turns_deleted`; **(3)** `DELETE FROM
      conversations WHERE id = :conversation_id AND project_id = :project_id RETURNING id::text` —
      the reported id comes from `RETURNING`, never from the caller's string (RISK-001). Never
      `ON DELETE CASCADE`.
- [x] 2.6 **GREEN (router)** — fourth route in `api/routers/conversations.py`, `status_code=204`, no
      response model, `Action.READ`, `_canonical_conversation_id` reused unchanged. **The 404 is
      raised INSIDE `session.begin()`** — a declared deviation: the three existing handlers raise at
      **:272-273** and **:328-329**, *outside* blocks that open at **:266** and **:322**, and the
      delete handler MUST NOT copy that shape, so a future divergence between the gate and the
      statements rolls back instead of committing. Update the module docstring: **:1** "the three
      conversation routes" → four, and the **:34** "ALL THREE AUTHORIZE WITH `Action.READ`" heading →
      four, pointing at the single rule instead of repeating a per-route deviation note. Add 204 and
      409 to the OpenAPI responses alongside `_AUTH_AND_NOT_FOUND_RESPONSES`.
- [x] 2.7 Rerun 2.1–2.3 → GREEN, 0 skipped.
- [x] 2.8 **MUTATION M1** and **MUTATION M3 (two runs)** — see protocol.

> **U2 status: DONE, apply stopped here per instruction.** See
> `apply-progress.md` for exact commands, failure messages, the two coverage
> gaps found (M3(b) kills nothing; M3(a) kills with a different failure shape
> than predicted), and revert verification. U3 is NOT started.

## Phase 3 (U3) — the destructive-route authorization guard — DONE (2026-08-22)

- [x] 3.1 New unit file `tests/unit/test_destructive_route_authorization.py` with
      `test_conversation_delete_is_the_only_destructive_route_authorized_with_action_read` and
      `test_destructive_route_guard_reports_the_offending_routes`. Walk each route's dependency tree
      with the technique already used by `tests/unit/test_require_dependency.py:512`
      (`test_no_protected_endpoint_allows_optional_project_id`). Among all routes whose method
      includes `DELETE`, exactly one authorizes with `Action.READ` — the conversation delete — and
      every other authorizes with `Action.DELETE` (`delete_source`, `api/routers/sources.py`
      **:1100-1103**). The failure message MUST **enumerate the offending routes**, not count them.
      **No DB, no container** — by spec mandate, same reasoning as `test_alembic_has_exactly_one_head`.
- [x] 3.2 **Non-vacuity without a mutation**: the guard passes on first run by construction, so its
      proof is its own second scenario — a fixture app carrying a second `DELETE` route authorized
      with `Action.READ` MUST make it fail. Record that failure message.
- [x] 3.3 **RED → GREEN (integration)** in `tests/integration/test_conversation_endpoints.py`:
      `test_delete_own_conversation_with_viewer_role_returns_204` and
      `test_analyst_created_conversation_is_deletable_by_its_owner` — the exact capability
      `Action.READ` preserves and `Action.DELETE` would have destroyed. No production change expected.

## Phase 4 (U4) — the `/query` race: 410 terminal vs 409 retryable — DONE (2026-08-22)

- [x] 4.1 **RED (integration)** in `tests/integration/test_query_persists_turn.py`, two connections
      with an explicit interleave: `test_query_returns_410_when_conversation_is_deleted_during_generation`
      (A probes `find_own` → B deletes and **commits** → A inserts its turn ⇒ **410**, never 500 or
      200; no row left in either table) and
      **`test_delete_blocks_until_inflight_query_turn_commits_then_returns_204`** — the reverse
      interleave, which pins `compuerta-de-tres-ejes…`'s explicit "MUST NOT be simplified away" for
      `FOR UPDATE`: the gate blocks on the in-flight `/query`'s FK `FOR KEY SHARE`, so statement 2
      then sees and removes that turn and the caller gets **204, not 409**. This second test is not
      in the delta's scenario list; a scenario list is not exhaustive, and it is the only reliable
      executioner for M2 (see the protocol caveat). **Renamed** the first test to
      `test_query_persistence_raises_conversation_vanished_when_deleted_during_generation` — see
      `apply-progress.md` for why (repository-level, not HTTP-level; the HTTP mapping moved to a
      DEDICATED handler, see 4.3's deviation).
- [x] 4.2 **RED (unit)** — `test_query_conflict_and_gone_are_distinguishable` (different
      problem+json `type`, so the client can decide whether to retry),
      `test_openapi_documents_410_gone_on_post_query` (410 documented with its terminality note
      beside the existing 409), `test_delete_conversation_translates_fk_violation_to_409_not_500`.
      **Plus one test not in this plan**, added to close a gap the plan did not anticipate (see
      `apply-progress.md`): `test_conversation_vanished_error_maps_to_410_with_a_type_distinct_from_409`
      in `tests/unit/test_rfc7807_handlers.py`.
- [x] 4.3 **GREEN, with a DEVIATION** — `ConversationVanishedError` in
      `ports/conversation_repository_port.py` (SQLSTATE 23503 on the composite FK); in
      `.../postgres/conversation_repository.py` added `_FK_VIOLATION_SQLSTATE = "23503"` mirroring
      `_UNIQUE_VIOLATION_SQLSTATE` and raised it from `insert_message` (beside the existing
      `_is_unique_violation` branch) and from `delete_own`'s parent-delete statement (23503 → 409 on
      the delete path). **DEVIATION from this task's literal words, reported plainly**: `api/routers/
      query.py` does **NOT** catch `ConversationVanishedError` inline with a bare
      `HTTPException(410)`. A bare `HTTPException` is *always* forced to `type="about:blank"` by
      `_http_exception_handler`, and the spec's own scenario ("409 y 410 son distinguibles") requires
      the two bodies to carry a DIFFERENT `type`, not merely a different `status` — so a bare
      `HTTPException(410)` would satisfy the status-code half of the requirement and silently fail
      the `type` half. Fixed by giving `ConversationVanishedError` a DEDICATED, globally-registered
      handler in `api/error_handlers.py` (mirroring the existing `DuplicateSourceNameError` /
      `StaleOverwriteConflictError` precedent), which `POST /query` reaches by **not** catching the
      exception at all, while `api/routers/conversations.py`'s DELETE handler catches the SAME
      exception class inline first and maps it to 409 — consuming it before it would ever reach the
      410 handler. The 410 response entry was still added to `responses={}` exactly as this task
      says. `touch()`'s documented "`False` is unreachable by construction" was NOT reworded.
- [x] 4.4 **MUTATION M2** and **MUTATION M5 (two directions)** — see `apply-progress.md`. M2's
      executioner is exactly the reverse-interleave test, as the protocol's own caveat predicted; the
      forward test stayed green. M5's two runs were re-targeted to match 4.3's deviation (run 1
      mutates the DEDICATED handler's status in `error_handlers.py`, not an inline clause in
      `query.py`, which no longer exists) — see `apply-progress.md` for the exact executioners.

## Phase 5 (U5) — the audit line (STATED ASSUMPTION, not a user ruling) — DONE (2026-08-22)

- [x] 5.1 **RED** in `tests/integration/test_conversation_endpoints.py` with a log capture:
      `test_delete_conversation_logs_one_audit_line_with_org_project_id_and_turn_count` (exactly
      **one** INFO line, turn count **2** for a two-turn conversation),
      `test_delete_conversation_audit_line_omits_owner_sub_and_transcript`,
      `test_delete_conversation_gate_miss_emits_no_audit_line`.
- [x] 5.2 **GREEN** — one `logger.info` in `api/routers/conversations.py` **after the commit**,
      carrying `org_id`, `project_id`, `conversation_id` and `turns_deleted` (already returned by
      `DeletedConversationRef` from 2.4 — no extra query). Mirrors `delete_source`'s lines.
- [x] 5.3 Record the assumption **in the handler docstring**: **the user has NOT ruled on D6.** The
      line cannot answer *who* — `owner_sub` is what would, and it is barred from projections,
      responses and spans on privacy grounds (module docblock of
      `ports/conversation_repository_port.py`) — and a product persisting user questions may carry a
      **retention obligation** a log line does not satisfy. Deliberate, declared weakness; reversible
      in one line if the user rules otherwise.

## Phase 6 (U6) — stale-count reconciliation, then the gates

- [x] 6.1 **Stale-count reconciliation.** Deltas merge into `openspec/specs/` at **archive**, so this
      task edits nothing there — it **proves every stale site is claimed by a MODIFIED block**, and
      fails loudly if one is not. A stale count left standing is the dangling-MUST defect this repo
      has already hit four times.

      | Stale site | Claimed by |
      |---|---|
      | `openspec/specs/conversation-endpoints/spec.md` **:32**, **:50**, **:54** ("las tres rutas" in the MUST, the scenario title and its THEN) | MODIFIED `rutas-de-conversacion-anidadas-bajo-projects` — **verified** |
      | same file **:73**, **:81** ("cuatro handlers … las tres rutas") | MODIFIED `guarda-de-sub-vacio-en-el-borde-antes-de-abrir-la-transaccion` (→ cinco / cuatro) — **verified** |
      | same file **:296** ("las tres rutas de conversación") | MODIFIED `conversacion-invisible-por-rls-responde-404-no-403` — **verified** |
      | same file **:374**, **:375**, **:382**, **:388** (three scenarios counting three routes) | MODIFIED `handlers-de-conversacion-setean-el-guc-antes-de-cualquier-sql-de-negocio` — **verified** |
      | `openspec/specs/conversation-persistence/spec.md` **:232** (`GRANT SELECT, INSERT, UPDATE … ` **sin `DELETE`**) | MODIFIED `dos-tablas-con-rls-de-dos-ejes-en-la-misma-migracion` — the clause leaves the normative text and becomes a historical note — **verified** |

      All five claimed sites checked against the delta's actual MODIFIED block text (not just its
      presence): every one genuinely rewrites the count, not a placeholder. **No unclaimed site
      found in `openspec/specs/`.**

      **Beyond the inventory — own grep found seven more stale counts, all on the CODE/TEST side no
      delta touches, all fixed** (production comment: 1, test docstrings/comments: 6):
      - `src/mobeats_kb/api/dependencies/rbac.py` (`require()`'s own docstring) — "three conversation
        routes … Four per-router copies" to "four conversation routes … Five per-router copies". This
        is the exact code-side twin of the `guarda-de-sub-vacio` spec fix above; no delta reaches it.
      - `tests/unit/test_require_dependency.py` (`test_empty_sub_claim_returns_403_before_opening_transaction`
        docstring) — "the three conversation routes" to "the four conversation routes".
      - `tests/unit/test_conversations_endpoint.py`: module docstring ("three" to "four" conversation
        routes); the `_LIST_TEMPLATE`/`_DETAIL_TEMPLATE` comment ("three routes" to "four routes");
        `test_conversation_routes_are_nested_under_projects`'s docstring spec-quote ("las tres rutas
        estan registradas" to "las cuatro rutas estan registradas", matching the delta's renamed
        scenario title); `test_conversation_routes_are_tagged_conversations` — docstring "three" to
        "four" AND the loop extended with `(_DETAIL_TEMPLATE, "delete")` (was untested: the sibling
        OpenAPI-response test right above it was already extended for DELETE, this one was not).
      - `tests/integration/test_conversation_endpoints.py` — module docstring ("three" to "four"
        conversation routes).

      **Reviewed and deliberately left unchanged, with reason** (same discipline as the delta's own
      declared non-modifications):
      - `src/mobeats_kb/api/schemas/conversations.py:1` ("Pydantic schemas for the three conversation
        routes") — verified correct AS-IS: `delete_conversation` uses zero schema classes from this
        module (no `response_model`, no request body); only 3 of 4 routes ever use a schema here.
        Changing this to "four" would make it FALSE.
      - "the other three handlers" language in `api/routers/conversations.py` (:408) and
        `test_conversations_endpoint.py` (:942, :1078) — contrastive ("3 others + this 1 = 4"), true
        as written, not a total-count claim.
      - `test_conversation_routes_with_viewer_role_are_allowed` (:628, "All three routes authorize
        with Action.READ") — a true subset statement, not a total-scope claim; the DELETE+viewer+
        Action.READ case is separately covered by the dedicated integration test
        `test_delete_own_conversation_with_viewer_role_returns_204`. Left alone to avoid scope creep.
      - `test_destructive_route_authorization.py:167` (`len(routes) >= 2`) — tolerant bound, not an
        exact stale count.
      - Several unrelated Spanish "tres/cuatro/cinco" hits (the three-column composite FK, the
        three-axis gate, three OTel span attributes, five value-object siblings, four listing-
        projection fields, five Keycloak roles, three arq/uvicorn namespaces, four readiness
        services) — read in context and confirmed unrelated to conversation route/handler counts;
        false positives from the broad grep.

- [x] 6.2 **Verify the two deliberate non-modifications are still true**, otherwise they become
      dangling MUSTs by omission: (a) `esquemas-de-conversacion-no-exponen-owner-sub-ni-org-id`
      (**:338**, **:346**, "las tres rutas") stays literally true only because the DELETE answers
      **204 with no body** — confirmed the new route declares **no** `response_model` (router source
      inspected directly); (b)
      `conversation-persistence/puerto-de-conversacion-corre-dentro-de-transaccion-ajena` says "cada
      método" with no count — confirmed `delete_own`'s docstring carries the exact lifecycle
      sentence every other method has ("Runs inside an already-open transaction with the tenant GUCs
      already set; the caller owns the transaction lifecycle."). Also confirmed `api/main.py` still
      satisfies the `include_router` MUST **without an edit** (the router object is already wired at
      `app.include_router(conversations.router, tags=["conversations"], ...)`; the new route rides
      it) — no code change made for this task, verification only.
- [x] 6.3a **Four static gates, from `apps/backend`**: `uv run ruff check .` →
      `uv run ruff format --check .` → `uv run mypy src` → `uv run lint-imports` — all four green on
      the first try (no fix-and-reverify pass needed this time, unlike U1-U5). Exact output in
      `apply-progress.md`.
- [ ] 6.3b `KB_REQUIRE_INTEGRATION=1 uv run pytest -v` (**full suite ONCE**, per project policy) —
      **explicitly NOT run in this batch**: reserved for the orchestrator's single global run per
      this batch's own instruction ("Do NOT run the full suite, the coverage gate, or `task
      ci:validate`"). Targeted/focused runs only (see apply-progress.md): the two unit files touched
      by this unit's edits (51 passed, 0 skipped) and the integration empty-sub guard test with
      `KB_REQUIRE_INTEGRATION=1` (1 passed, 0 skipped).
- [ ] 6.4 `task ci:validate` from the repo root before handing off — a broken yml runs 0 jobs.
      **Orchestrator-owned, explicitly out of scope for this batch** (same instruction as 6.3b).
- [ ] 6.5 Append the phase rows to `openspec/metrics/sdd-cycle-times.jsonl` (`duration_ms`,
      `subagent_tokens`, `tool_uses` arrive in the completion notification; record `levers` on the
      `cycle` row). **Not done here**: those three fields are only known to the caller AFTER this
      sub-agent's own completion notification fires, so this row cannot be self-authored from inside
      the run that produces the data it needs.

> **U6 status: PARTIAL.** 6.1 and 6.2 (the actual "stale-count reconciliation" deliverable) are
> DONE — verified, not just checked off. 6.3 is split: the four static gates (6.3a) are DONE and
> green; the full suite (6.3b) is deliberately NOT run here, matching this batch's explicit
> instruction and the work-unit table's own "inside apply only the focused sets above" caveat.
> 6.4 and 6.5 are orchestrator-scope, same as Phase 7, and were never assigned to this batch. See
> `apply-progress.md` for exact commands and results.

---

## Mandatory mutation protocol

**Backup FIRST, revert with `cp`, verify with `diff -q`, NEVER `git checkout --`** — the tree will
hold uncommitted work and checkout destroys it along with the mutation. Via the Bash tool, per
mutation: `cp <file> <file>.bak` → mutate → run the focused test → **record the failure message, not
the colour** → `cp <file>.bak <file>` → `diff -q <file> <file>.bak` (**must print nothing**) →
`rm <file>.bak`. M4 mutates a shipped migration, so the testcontainer must be recreated for that run
(the schema is built by `alembic upgrade head`).

| # | Mutate | Expected kill, and what the failure proves |
|---|---|---|
| **M1** | Delete **statement 2** (the child `DELETE`) from `delete_own()` in `.../postgres/conversation_repository.py`. | `test_delete_own_conversation_returns_204_and_removes_it_from_list_and_detail` and `test_delete_conversation_removes_only_its_own_turns` MUST fail **with SQLSTATE 23503 / "violates foreign key constraint"** — the child FK is `NO ACTION`, so a parent delete with turns raises. That message, not a bare `500 != 204`, is the proof the cascade is covered. **Second path**: `test_delete_conversation_logs_one_audit_line…` must also fail, because `turns_deleted` has no source without statement 2. Record both. |
| **M2** | Delete `FOR UPDATE` from the gate constant. | **Caveat this plan will not paper over**: the design names the 410 interleave as the executioner, but dropping only `FOR UPDATE` plausibly leaves it **green** — the parent `DELETE` takes its own row lock, so the race still ends in 23503 → 410. The reliable executioner is task 4.1's reverse interleave, `test_delete_blocks_until_inflight_query_turn_commits_then_returns_204`, which flips **204 → 409**. Run the mutation, record **which** test actually dies. **If none dies, that is a coverage gap to report, not to accept.** |
| **M3** | Drop the `project_id` term — **two runs, because two statements carry it and one run proves only one path.** (a) from the **gate**; (b) from **statement 3** (the parent `DELETE`). | Both kill `test_delete_with_wrong_project_id_destroys_nothing_and_returns_404`, **by opposite assertions**: (a) the gate matches on id alone, statement 2 destroys all three turns, statement 3 still matches zero parents → the "three turns still exist" assertion fails **and the destruction commits** — this is the data-loss bug reproduced; (b) the parent in the **wrong** project is deleted → the endpoint answers **204 instead of 404**. If both runs produce the *same* failure, one path is unproven. |
| **M4** | Drop `owner_sub` from a policy `USING` predicate in `versions/20260820_0001_f7a8b9c0d1e2_create_conversations.py` — **two runs**: (a) `tenant_owner_isolation_conversations`; (b) `tenant_owner_isolation_conversation_messages`. | (a) `test_owner_a_cannot_delete_owner_b_conversation_or_messages_same_org` MUST fail because the parent `DELETE` affects **1 row instead of 0**; (b) the same test's child assertion MUST fail for the message row. **Do not accept the text-inspection test alone**: `test_conversation_messages_policy_includes_owner_sub_term` also dies on (b), and a dead text assertion does not prove isolation is covered **behaviourally**. Record the behavioural kill for each run. |
| **M5** | Swap **410 → 409** in `api/routers/query.py`'s `except ConversationVanishedError`. **Second run**: swap the turn-index **409 → 410** (**:342**). | Run 1: `test_query_returns_410_when_conversation_is_deleted_during_generation` and `test_query_conflict_and_gone_are_distinguishable` MUST fail — the two demand **opposite** client behaviour (terminal vs retryable), so collapsing them makes "may I retry?" unanswerable. Run 2 proves the discrimination is **symmetric**: a suite that only pins 410 would pass with both mapped to 410. Note whether `test_openapi_documents_410_gone_on_post_query` dies too — it does only if the OpenAPI entry derives from the same constant. |
| **M6** | *(Non-vacuity proof, not a sixth mandate — required because task 1.5's guards pass on first run.)* In the **new** migration, add a `FOR DELETE` policy; separately, add a `project_id` column to `conversation_messages`. | `test_hard_delete_migration_adds_no_policy_and_leaves_qual_unchanged` and `test_conversation_messages_still_has_no_project_id_column` MUST fail. Without this, three green guards are indistinguishable from three tests that assert nothing. |

---

## Coverage map — all 14 operations, each to a task naming a concrete file

| # | Operation (delta / kind) | Task | Concrete file |
|---|---|---|---|
| E1 | `rutas-de-conversacion-anidadas-bajo-projects` (MODIFIED) | 2.6, 2.1, 6.1, 6.2 | `api/routers/conversations.py`; `tests/unit/test_conversations_endpoint.py:241`; `openspec/specs/conversation-endpoints/spec.md:32,50,54` |
| E2 | `guarda-de-sub-vacio-…` (MODIFIED) | 2.2, 6.1 | `tests/unit/test_require_dependency.py:733`; `tests/integration/test_conversation_endpoints.py:1028`; spec `:73,81` |
| E3 | `conversacion-invisible-por-rls-responde-404-no-403` (MODIFIED) | 2.3, 6.1 | `tests/integration/test_conversation_endpoints.py`; spec `:296` |
| E4 | `handlers-de-conversacion-setean-el-guc-…` (MODIFIED) | 2.1, 2.6, 6.1 | `tests/unit/test_conversations_endpoint.py:274,619,668`; `api/routers/conversations.py`; spec `:374-388` |
| E5 | `borrado-duro-…-204-y-elimina-sus-turnos` (ADDED) | 2.3–2.7, **M1** | `.../postgres/conversation_repository.py`; `api/routers/conversations.py`; `tests/integration/test_conversation_endpoints.py`; `tests/integration/test_conversations_migration.py` (no-soft-delete column, 1.5) |
| E6 | `compuerta-de-tres-ejes-con-for-update-…` (ADDED) | 2.1, 2.3, 2.5, 2.6, 4.1, **M2**, **M3** | `.../postgres/conversation_repository.py`; `api/routers/conversations.py`; `tests/unit/test_conversations_endpoint.py`; `tests/integration/test_conversation_endpoints.py`; `tests/integration/test_query_persists_turn.py` |
| E7 | `autorizacion-owner-scoped-es-action-read-…` (ADDED) | 2.1, 3.3, 2.6 | `tests/unit/test_conversations_endpoint.py`; `tests/integration/test_conversation_endpoints.py`; docstring at `api/routers/conversations.py:34` |
| E8 | `unica-ruta-destructiva-autorizada-con-action-read` (ADDED) | 3.1, 3.2 | **new** `tests/unit/test_destructive_route_authorization.py` |
| E9 | `conversacion-borrada-durante-la-generacion-…-410` (ADDED) | 4.1–4.4, **M5** | `api/routers/query.py`; `ports/conversation_repository_port.py`; `.../postgres/conversation_repository.py`; `tests/integration/test_query_persists_turn.py` |
| E10 | `rastro-de-auditoria-…-una-sola-linea-de-log` (ADDED) | 5.1–5.3 | `api/routers/conversations.py`; `tests/integration/test_conversation_endpoints.py` |
| P1 | `dos-tablas-con-rls-de-dos-ejes-en-la-misma-migracion` (MODIFIED) | 1.1, 6.1 | `tests/integration/test_conversations_migration.py:465-492` (name kept, `DELETE` assertion flipped); `openspec/specs/conversation-persistence/spec.md:232` |
| P2 | `migracion-a8b9c0d1e2f3-amplia-el-grant-…-sin-politica-nueva` (ADDED) | 1.1, 1.3, 1.4, 1.5, **M6** | **new** `versions/20260821_0001_a8b9c0d1e2f3_conversation_hard_delete.py`; `tests/unit/test_alembic_single_head.py`; `tests/integration/test_conversations_migration.py` |
| P3 | `borrado-acotado-por-rls-en-los-dos-ejes-verificado-por-comportamiento` (ADDED) | 1.1, 1.2, **M4** | `tests/integration/test_conversations_migration.py:443-462` (inverted guard); `tests/integration/test_conversation_persistence_rls.py` |
| P4 | `el-eje-de-proyecto-no-lo-cubre-rls-y-la-tabla-hija-no-lo-tiene` (ADDED) | 1.1, 1.5, **M6** | `tests/integration/test_conversations_migration.py`; `tests/integration/test_conversation_persistence_rls.py` |

**Unmapped operations: none.** 14 of 14 map to a task naming a concrete file.

**Threat matrix: N/A** — per design, no shell/subprocess/VCS/executable-classification boundary. The
adversarial surface here is privilege/RLS/permission, covered by the integration and mutation rows.

---

## Phase 7 — orchestrator-owned (not implementation tasks)

- [ ] 7.1 Before `review-start`: the tree must hold **no modification unrelated to this change** —
      the tracked half of the target absorbs any modified file. Commit or stash the unrelated first.
- [ ] 7.2 `review-start` **silently discards untracked files** and this change creates several (the
      migration, `tests/unit/test_destructive_route_authorization.py`). Pass
      `--intended-untracked-manifest <path>` — a flag absent from `--help`. Without it the receipt
      lies. Write the review policy **before** `review-start`: `policy_hash` binds its bytes.
- [ ] 7.3 4R (risk + resilience + readability + reliability): destructive statement, widened
      privilege, RLS/permission boundary.

## Open items still needing the user

1. **D6, the audit line** — adopted as a stated assumption, not a ruling. It cannot name the actor
   and does not satisfy a retention obligation. Reversible in one line (task 5.2).
2. **W2 is NARROWED, not closed** — no operator purge path, no source→turn cascade, and a departed
   employee's conversations stay unreachable by any admin under RLS. Confirm narrowing over closing.
3. **`size:exception`** — one PR is recommended above with its argument; a maintainer must accept the
   exception before apply, and the delivery strategy was not supplied to this phase.
