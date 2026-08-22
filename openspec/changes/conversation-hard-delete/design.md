# Design: Conversation Hard Delete (backend only)

> **Lane GRANDE.** Migration + widened privilege + a destructive statement under two-axis RLS.
> **Base.** Alembic head `f7a8b9c0d1e2` — verified: no migration in
> `infrastructure/persistence/postgres/versions/` declares it as `down_revision`.
> **Size note.** This exceeds the 800-word design budget deliberately: the lane mandates ADR
> rationale, multi-tenancy/RBAC impact, and answers to three named questions. Density is carried by
> tables, not prose.

## Technical Approach

A fourth route on the existing nested router, one new port method, three ordered statements in the
adapter, and a migration that widens the grant by exactly one privilege on two tables. **No new RLS
policy, no FK change, no new index, no new column.** The existing `FOR ALL` policies already scope
DELETE through their `USING` clause on both axes (`WITH CHECK` is never consulted for a delete), and
`UNIQUE (conversation_id, turn_index)` already serves the child delete's `conversation_id` predicate.

The whole risk of this change collapses into one question: **can a statement in this handler touch a
row outside `(org_id, owner_sub, project_id)`?** Every decision below is chosen to make the answer
structurally no, rather than conventionally no.

## Architecture Decisions

### D1 — Cascade: three explicit statements, gated by `SELECT … FOR UPDATE`

| Option | Tradeoff | Decision |
|---|---|---|
| `ON DELETE CASCADE` on the child FK | Requires ALTERing a shipped FK that three normative scenarios pin; deletes children through an RI action whose RLS exposure is unmeasured (below); removes `NO ACTION`'s loud failure for a future writer that forgets the child. | Rejected |
| Two explicit deletes, children first | Correct on the two RLS axes, **wrong on the third**: `conversation_messages` has no `project_id`, so a right `conversation_id` with a wrong `project_id` deletes the turns and matches zero parents. See D2. | Rejected |
| **`SELECT … FOR UPDATE` gate, then child delete, then parent delete** | Three statements instead of one. | **Chosen** |

The child FK declares no `ON DELETE` clause, so it defaults to `NO ACTION`: deleting a parent that
still has turns raises 23503. **The cascade is mandatory, not an optimization** — granting DELETE
without it ships a broken endpoint.

**The measurement this design was asked to run, and did not.** Whether a referential-integrity
cascade is subject to `FORCE ROW LEVEL SECURITY` was NOT measured: this phase had no shell or
container tool, so no `docker`/`psql` could be executed, and no prior measurement exists in the tree
(grepped) or in Engram (searched). **It is not asserted here in either direction.** The decision does
not rest on that unmeasured ground: D1 was chosen for reasons independent of the answer (the pinned
FK, the loud-failure property), and with three explicit statements **no RI cascade participates at
all**, so the question becomes moot for this change rather than answered by it. It stays open as a
prerequisite for anyone who later proposes `ON DELETE CASCADE`.

### D2 — The gate runs BEFORE anything destructive, and it carries the project axis

```sql
-- 1. gate: existence + all three axes + serialization, before any destruction
SELECT id::text FROM conversations
 WHERE id = :conversation_id AND project_id = :project_id FOR UPDATE;   -- None ⇒ 404
-- 2. children (RLS closes org+owner; the gate already closed project)
DELETE FROM conversation_messages WHERE conversation_id = :conversation_id;
-- 3. parent
DELETE FROM conversations
 WHERE id = :conversation_id AND project_id = :project_id RETURNING id::text;
```

Without statement 1, the ordering is a **data-loss bug on a 404 path**: a caller passing a real
`conversation_id` with a different `project_id` they are a member of deletes every turn (statement 2
cannot filter a column the table does not have), matches zero parents, and the handler returns 404
**after the transaction commits**. Turns destroyed, caller told nothing happened.

`FOR UPDATE` here is not a contradiction of `find_own`'s deliberate absence of it. The reason stated
there is that a row lock would be held across a 5–30 s generation. This handler has no generation
phase, so the lock lives for microseconds — and it buys D3.

### D3 — The `/query` race: 410 on `/query`, 409 on DELETE, and they are not the same event

`/query` probes with `find_own` (no lock), generates for 5–30 s, then inserts the turn. A delete
inside that window leaves `insert_message` violating the composite FK → 23503.

| Path | Cause | Status | Client instruction |
|---|---|---|---|
| `POST /query` | Parent deleted during generation | **410 Gone** | Terminal. Never retry; the conversation is gone. |
| `POST /query` | `UNIQUE (conversation_id, turn_index)` (existing) | 409 | Retryable. |
| `DELETE …/{id}` | A turn committed mid-delete | **409 Conflict** | Retryable. |

**Why 410 and not 409:** 409 is already taken on this endpoint by the double-submit conflict, and the
two demand **opposite** client behaviour — one is retryable, the other cannot ever succeed. Collapsing
them into one status makes "may I retry?" unanswerable from the response. **410 leaks nothing** despite
this module's 404-not-403 posture: only a caller whose own RLS-scoped `find_own` already matched the
row can reach the branch, so it learns nothing it did not already know.

**Where it lives: this change, standing alone — with a forward reference to W7.** This change creates
the failure mode, so it owns its contract; a new scenario on `/query`'s requirement in the
`conversation-endpoints` delta. W7's retry-policy delta owns only the guidance layered on top, and
MUST inherit "410 is terminal" instead of re-deciding it. Folding the mapping into W7 would file
contradictory retry advice under one requirement.

The DELETE-side 409 is expected to be **unreachable** under the `FOR UPDATE` gate (an in-flight
`/query` holds `FOR KEY SHARE` on the parent via its FK check; the gate blocks until it commits, so
statement 2 then sees and removes that turn). It is translated anyway: three lines against a paged
500 if the reasoning is wrong. `touch()`'s documented "`False` is unreachable by construction" stays
true — once `insert_message` succeeds the parent is FK-locked for the rest of that transaction.

### D4 — `Action.READ`: the third deviation is accepted, but the framing has expired

`Action.DELETE` is **not viable**, and not merely inconsistent. It is held only by `ORG_ADMIN` and
`PROJECT_MANAGER` (`application/services/rbac.py:25-31`) while RLS scopes the row to `owner_sub`. An
`ANALYST`, `QA` or `VIEWER` can create conversations through `/query` (READ suffices) and would then
hold **permanently undeletable rows**: they lack the action, and no admin can delete what RLS makes
invisible. That is the exact inverse of W2's intent.

So the answer to "is a third deviation a de facto convention?" is **yes, and pretending otherwise is
now the actual defect.** After this change all four conversation handlers authorize with
`Action.READ`; there is no longer a rule with three exceptions, there is a rule. Two consequences
this design accepts as obligations rather than notes:

1. **The spec delta states it ONCE as a rule** — "operations on a resource whose only boundary is
   `owner_sub` authorize with `Action.READ`, listing all four handlers" — replacing three scattered
   "declared deviation" notes. A fourth note is where a corpus starts lying.
2. **A guard makes the dangerous case detectable.** `Action.READ` now authorizes an *irreversible*
   operation, and the codebase's only other DELETE endpoint (`delete_source`) uses `Action.DELETE`.
   A route-table test MUST assert that the conversation DELETE is the *only* destructive route
   authorized with `Action.READ`, so the next destructive endpoint cannot inherit the pattern
   silently.

**The owner-scoped action tier is deferred, not dismissed.** It fixes legibility and nothing else —
the enforcing boundary is RLS, not the action name — while changing the RBAC matrix, the single
chokepoint every protected endpoint crosses, and re-opening two settled deviations. Doing that inside
a migration change makes RBAC a second 4R target. **Trigger to revisit:** a fourth owner-scoped
surface, or any owner-scoped endpoint touching a resource that is not exclusively the owner's.

### D5 — Response contract, and the empty `sub`

204 on success (no body), 404 for unknown / already-deleted / another person's / malformed-UUID —
the `DELETE …/sources/{id}` shape, and this module's "invisible ⇒ 404, never 403" rule.
`_canonical_conversation_id` is reused unchanged.

**The 404 is raised INSIDE `session.begin()`** — a declared deviation from the three existing handlers,
which raise after the block. For a read or a rename, leaving the block commits nothing harmful; for a
delete, any future divergence between the gate and the statements MUST roll back rather than commit.

An empty `claims.sub` is refused with 403 by `require(Action.READ)` **before the transaction opens**,
inherited unchanged — the guard is in one place and now covers five handlers.

### D6 — Audit trail: one `logger.info`, adopted as a stated assumption

`logger.info("delete_conversation: OK org_id=%s project_id=%s conversation_id=%s turns_deleted=%d")`,
after the commit, mirroring `delete_source`'s log lines. **The user has not ruled on this**; it is
adopted because adding a line later is trivial. **Two caveats recorded, not settled:**

- The line cannot answer **who**. `owner_sub` is what would, and it is barred from projections,
  responses and spans on privacy grounds (`ports/conversation_repository_port.py` module docblock).
  A trail that cannot name the actor is a weak trail, and this is a deliberate, declared weakness.
- A product persisting user questions may carry a **retention obligation** a log line does not
  satisfy. Out of scope here; flagged for the follow-up that owns retention policy.

`turns_deleted` comes from statement 2's rowcount — no extra query.

## Data Flow

```
DELETE /projects/{pid}/conversations/{cid}
  │
  ├─ require(Action.READ)  ── 401 / 403 (role, membership, EMPTY sub)  ← no txn yet
  ├─ _canonical_conversation_id ── 404 on unparseable UUID            ← no txn yet
  │
  └─ async with sm() as session, session.begin():        ┐
       conn = await session.connection()                 │
       set_tenant_guc(conn, claims)   # 3 GUCs, BEFORE any business SQL
       repo = PostgresConversationRepository(conn)  # per-request
       ref = await repo.delete_own(cid, pid)              │
         ├ 1. SELECT … FOR UPDATE  → None ⇒ raise 404 ────┼─→ ROLLBACK (nothing destroyed)
         ├ 2. DELETE children      → turns_deleted        │
         └ 3. DELETE parent        → RETURNING id::text   │
     ← leaving the block COMMITs                          ┘
  └─ logger.info(...); 204 No Content
```

Composition-root order is byte-for-byte the module's existing seven steps. `org_id` and `sub` always
come from verified claims; `project_id` from the path. The adapter is never a singleton.

## File Changes

| File | Action | Description |
|---|---|---|
| `…/postgres/versions/20260821_0001_a8b9c0d1e2f3_conversation_hard_delete.py` | Create | `revision = "a8b9c0d1e2f3"`, `down_revision = "f7a8b9c0d1e2"`. `GRANT DELETE ON {conversations, conversation_messages} TO mobeats_app`. Nothing else. |
| `ports/conversation_repository_port.py` | Modify | `delete_own()` (8th method) + `DeletedConversationRef` + `ConversationVanishedError`. |
| `…/postgres/conversation_repository.py` | Modify | Three module-level statement constants + `delete_own()`; 23503 translation in `insert_message`. |
| `api/routers/conversations.py` | Modify | Fourth route; module docstring "three routes" → four. |
| `api/routers/query.py` | Modify | `except ConversationVanishedError → HTTPException(410)`. |
| `api/schemas/problem.py` consumers / `_AUTH_AND_NOT_FOUND_RESPONSES` | Modify | Add 204/409/410 OpenAPI response entries. |
| `tests/integration/test_conversations_migration.py` | Modify | Invert both grant assertions (see below). |
| `openspec/specs/conversation-endpoints/spec.md` | Delta | 2 MODIFIED requirements + 1 ADDED. |
| `openspec/specs/conversation-persistence/spec.md` | Delta | 1 MODIFIED requirement + 1 ADDED. |

## Interfaces

```python
@dataclass(frozen=True)
class DeletedConversationRef:
    """What a successful delete_own() reports. `id` is RETURNING id::text read
    off the deleted row, never the caller's string (RISK-001)."""
    id: str
    turns_deleted: int

class ConversationVanishedError(Exception):
    """SQLSTATE 23503 on the composite FK: the parent was hard-deleted between
    /query's find_own probe and its turn INSERT. /query maps it to 410 Gone —
    terminal, unlike the 409 a turn_index collision produces."""

async def delete_own(self, conversation_id: str, project_id: str) -> DeletedConversationRef | None:
    """Delete the caller's own conversation and every turn it has.
    Runs inside an already-open transaction with the tenant GUCs already set;
    the caller owns the transaction lifecycle. `None` ⇒ nothing visible matched
    (unknown, foreign, or wrong project) ⇒ 404, never 403."""
```

## The two dangling MUSTs, and how each is closed

| Dangling MUST | Mechanism |
|---|---|
| `conversation-endpoints/spec.md:32` "las **tres** rutas" — plus its table (`:34-38`), its scenario (`:50-55`), and a third count at `:73`/`:78-85` ("los **cuatro** handlers … las tres rutas") | **MODIFIED** `rutas-de-conversacion-anidadas-bajo-projects` (four rows in the table) **and** MODIFIED `guarda-de-sub-vacio-…` ("los **cinco** handlers … las **cuatro** rutas"). OpenSpec MODIFIED replaces the whole requirement, so both are restated in full — the count lives in the MUST, the table *and* the scenario. The two pinned test names (`test_conversation_routes_are_nested_under_projects`, `test_empty_sub_claim_returns_403_before_opening_transaction`) are **extended, never renamed**: the spec references them by name. |
| `conversation-persistence/spec.md:232` `GRANT SELECT, INSERT, UPDATE … sin DELETE` | **MODIFIED** `dos-tablas-con-rls-de-dos-ejes-…`: the `— sin DELETE` clause and its justification leave the normative text and become a historical note (it explains *why* the grant started narrow); the requirement then states the composed current state. An ADD-only new requirement would be wrong — it would leave `sin DELETE` standing and make the corpus assert both. |

**The guard is inverted, never deleted.** `test_conversation_delete_is_denied_by_grants` becomes
`test_conversation_delete_is_granted_and_filtered_by_rls`, and the mechanism it asserts changes with
it: from a **privilege** failure (`permission denied`) to a **policy** outcome (statement accepted,
zero rows). Its positive control `test_conversation_select_insert_update_are_granted` flips its
`has_table_privilege(..., 'DELETE') is False` assertion to `True` while keeping the other three, so
"granted everything by accident" still cannot pass.

> **Gotcha the inversion creates.** The existing test runs a bare `DELETE FROM {table}` with no
> `WHERE`, which was harmless only because the privilege denial aborted it. Once DELETE is granted,
> that same statement under the caller's *own* GUCs destroys every row the caller owns. The inverted
> test MUST use a foreign-GUC probe for the zero-rows assertion and an explicit rollback — it can no
> longer rely on an exception to abort the transaction.

## Testing Strategy

| Layer | What to test | Approach |
|---|---|---|
| Unit | Route registered with `Action.READ`; `_canonical_conversation_id` 404s; 404 raised before commit; the destructive-route guard from D4; 23503→410 and 23503→409 mapping | pytest, no DB |
| Integration (**needs the Docker daemon** — testcontainers) | Owner deletes own conversation: gone from list and detail, turns gone. **Another person's and another org's each delete zero rows, with a positive control.** **Wrong `project_id` + right `conversation_id` destroys NOTHING** (D2's data-loss case). `has_table_privilege(DELETE)` true on both tables. Migration up/down/up reversibility. Inverted grant guard + positive control. | `uv run pytest tests/integration` |
| Concurrency (integration) | Two sessions: `/query` probe → delete commits → turn INSERT ⇒ **410**, not 500 | Two connections, explicit interleave |
| Mutation (**mandatory** — this is a security boundary) | Drop statement 2 ⇒ a test MUST fail (23503). Drop `FOR UPDATE` ⇒ concurrency test MUST fail. Drop the gate's `project_id` term, or statement 3's ⇒ the wrong-project test MUST fail. Drop `owner_sub` from either policy ⇒ a cross-owner test MUST fail. Swap 410→409 ⇒ a test MUST fail. | Manual mutation; revert with `cp` from backup, **never** `git checkout --` |

Integration tests self-skip without the daemon and the suite still reports success, so apply runs
with `KB_REQUIRE_INTEGRATION=1`.

## Threat Matrix

**N/A** — no shell command, subprocess, VCS/PR automation, executable-file classification or
process-integration boundary. Every row in `references/threat-matrix.md` concerns those surfaces.
This change's adversarial surface is the privilege/RLS/permission axis, covered by the integration
and mutation rows above rather than by an inapplicable matrix.

## Migration / Rollout

One migration, two `GRANT` statements; `downgrade()` is `REVOKE DELETE ON … FROM mobeats_app` on
both tables, in child-then-parent order for symmetry with `f7a8b9c0d1e2`. **The DDL is symmetric; the
DATA is not** — rows already deleted are gone, and per W3 `pg_dump` on these tables needs a
`BYPASSRLS` role plus `--enable-row-security`, unavailable on the managed deployment. **The honest
statement is that there is no restore path for a deleted conversation.**

**Rollback order: code revert first, then `alembic downgrade f7a8b9c0d1e2`.** The inverse of
`f7a8b9c0d1e2`'s contract, and deliberately so: revoking DELETE while the route is still deployed
turns every delete into a `permission denied` 500. No feature flag — the privilege *is* the flag.

## Open Questions

- [ ] **User:** is one `logger.info` an acceptable audit trail (D6), given that it cannot name the
      actor and does not satisfy a retention obligation? Adopted as an assumption; reversible in one
      line.
- [ ] **User:** W2 is narrowed, not closed — no operator purge path, no source→turn cascade, and a
      departed employee's conversations remain unreachable by any admin. Confirm narrowing over
      closing.
- [ ] **Deferred, not blocking:** is an RI cascade subject to `FORCE ROW LEVEL SECURITY`? Unmeasured
      (no shell in the design phase). Required before anyone proposes `ON DELETE CASCADE`; moot for
      this change.
- [ ] **Deferred:** the owner-scoped action tier (D4), with its trigger condition recorded.
