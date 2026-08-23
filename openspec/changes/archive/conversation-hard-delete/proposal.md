# Proposal: Conversation Hard Delete (backend only)

> **Lane: GRANDE** — a migration, a DELETE surface under RLS, and a permission decision. Full cycle
> plus 4R review. The tier is risk-driven, not size-driven: a delete scoped wrongly on one axis lets
> one person destroy another person's conversation.
>
> **Traceability.** PRD v1.0.0 still does not cover conversation persistence
> (`docs/requirements/prd-knowledge-platform-v1.0.0.md:89` asserts stateless services); the gap
> declared by `conversation-domain-backend` persists and is not invented away here. Anchors:
> `docs/planning/use-cases/06-desarrollo-it.md:420-428` (BB1/BB14) and review finding **W2** in
> `openspec/changes/archive/conversation-domain-backend/reviews/ledger.json`.
>
> **Base.** Alembic head `f7a8b9c0d1e2`. Branch from `dev`.

## Intent

Nothing can delete a persisted conversation. The grant omits `DELETE` on both tables and no endpoint
exists, so Postgres refuses the statement outright — deliberate in `conversation-domain-backend`,
with the product decision left open. Two costs today: a person cannot retract their own question, and
content derived from a source that was deleted and purged from S3 and OpenSearch stays servable
indefinitely (**W2**).

## Settled decision — not reopened

**Deletion is HARD.** Decided 2026-08-21. The rejected alternative was a `deleted_at` column
mirroring `sources`: reversible and auditable, but it pushes a filter into every query and every RLS
policy, permanently. Recorded as history; design proceeds for hard delete.

## Scope

**In scope**

- `DELETE /projects/{project_id}/conversations/{conversation_id}` on the existing nested router.
- A migration on head `f7a8b9c0d1e2` widening the grant to include `DELETE` on both tables.
- Removal of the deleted conversation's turns.
- An authorization decision, argued rather than inherited.
- Delta specs for the two requirements that today forbid exactly this.

**Out of scope**

- **The UI.** The navbar chevron that would expose deletion is UNDESIGNED in Figma. A follow-up UI
  change owns the menu, its confirmation step and its error handling.

  > **NOTA AGREGADA 2026-08-23: la afirmacion de arriba es FALSA, y no quedo vieja — era
  > incorrecta cuando se escribio.** El menu SI estaba diseñado, en el frame `1873:18819`, que
  > muestra "Renombrar" + "Compartir" con iconos de lapiz y de compartir. Sobrevivio sin detectarse
  > porque el frame se llama `Opciones proyecto`, y a nadie se le ocurre buscar un menu de
  > conversacion ahi. En ese archivo de Figma hay TRES instancias con ese mismo nombre y son tres
  > menus sin relacion: `1873:17598` es un switcher de proyectos, `1873:18819` es este menu, y
  > `1873:18820` es un selector de personas.
  >
  > No se reescribe la decision, que fue correcta por otras razones: el split backend/UI se
  > sostiene solo. Se anota porque esta linea justifica un diferimiento, y quien la lea para
  > entender por que el menu no existia heredaria una premisa equivocada.
  >
  > Consecuencia real: el menu se construyo despues como "Renombrar" + "Eliminar", sin conocer
  > este frame. "Eliminar" es defendible —el borrado se pidio explicitamente y el endpoint ya
  > existia— pero "Compartir" quedo afuera, y esta bloqueado: abre el modal de compartir, que
  > necesita un endpoint de destinatarios inexistente. Detalle completo en
  > `openspec/metrics/figma-migration-ledger.json`, items F.30/F.31. The backend/UI split already
  worked twice here (`conversation-domain-backend` → `figma-conversation-domain` /
  `figma-conversation-chrome`); keeping a migration out of a UI slice is the point.
- Per-turn deletion. It would let `turn_index` be reused inside a surviving conversation and reopen
  W7's collision surface.
- Cascading *source* deletion into the turns that cite it, and any operator-side purge path.
- Soft delete, restore, undo, retention windows.

## Capabilities

**New capabilities:** None.

**Modified capabilities**

- `conversation-endpoints` — `rutas-de-conversacion-anidadas-bajo-projects` says "las **tres** rutas"
  in its MUST, its table and its scenario. A fourth route leaves that MUST dangling.
- `conversation-persistence` — `dos-tablas-con-rls-de-dos-ejes-en-la-misma-migracion` normatively
  requires `GRANT SELECT, INSERT, UPDATE … sin DELETE`, and two live integration tests assert the
  privilege is absent (`test_conversations_migration.py:443`, `:465`). Its own escape clause
  anticipated this change; the text and both tests still have to be inverted.

## Approach

| Decision | Choice | Reason |
|---|---|---|
| RLS policy | **No new policy.** | The existing `FOR ALL` policy already scopes DELETE on both axes through its `USING` clause, and `WITH CHECK` is never consulted for a delete. A second PERMISSIVE `FOR DELETE` policy would be OR'ed with the first: redundant at best, a widening the moment the two expressions diverge. |
| Cascade | **Explicit and ordered inside one transaction** (children, then parent) — not `ON DELETE CASCADE`. | The child FK declares no `ON DELETE` action, so it defaults to `NO ACTION`: a parent delete with turns present raises 23503. The cascade is mandatory, not an optimization. Explicit keeps both statements under the caller's policies and GUCs; leaves the three-column FK — pinned by three normative scenarios — untouched; and `NO ACTION` makes a future writer that forgets the child fail loudly instead of orphaning silently. **Design MUST measure** whether an RI cascade is subject to `FORCE ROW LEVEL SECURITY`; that measurement is the only input that could flip this. |
| Authorization | **`Action.READ`** — a THIRD declared deviation, stated as such. | `Action.DELETE` is held only by `org_admin` and `project_manager`, while the RLS policy scopes the row to `owner_sub`. So an analyst, qa or viewer would create conversations through `/query` that **nobody** — admin included — could ever delete, because no other principal can even see the row. That is the opposite of W2's intent. Design must weigh the alternative it makes tempting: an owner-scoped action tier, which fixes the semantics but changes the RBAC model and re-opens two existing deviations. |
| Not found | Reuse `_canonical_conversation_id`; a malformed or invisible id is 404, never 403. | Settled precedent in this module — a 403 would confirm the row exists. |

## Affected areas

| Area | Impact | Change |
|---|---|---|
| `.../postgres/versions/20260821_0001_a8b9c0d1e2f3_conversation_hard_delete.py` | New | Widen the grant on both tables; `down_revision = "f7a8b9c0d1e2"` (id confirmed in design) |
| `api/routers/conversations.py` | Modified | Fourth route |
| `ports/conversation_repository_port.py` | Modified | One `delete_own()` method — one place to get the ordering right |
| `.../postgres/conversation_repository.py` | Modified | Two ordered statements, both two-axis scoped |
| `tests/integration/test_conversations_migration.py` | Modified | Inverts both grant assertions |
| `openspec/specs/conversation-endpoints`, `openspec/specs/conversation-persistence` | Modified | The two delta specs above |

## Needs a user decision before spec

1. **Response contract and idempotency.** A delete that matches nothing yields row count 0 — RLS
   filters, it does not error — so the endpoint chooses the status. 404 matches `DELETE /sources` and
   this module's "invisible ⇒ 404" posture; 204 is idempotent and survives a double-click.
   **Recommendation: 404**, with the follow-up UI change treating 404 on delete as success.
2. **Whether deletion is auditable at all.** Hard delete destroys the row by definition, so any trail
   must be a deliberate addition. **Recommendation:** one `logger.info` line carrying `org_id`,
   `project_id`, `conversation_id` and the turn count, mirroring `delete_source`. Two things for the
   user to weigh: `owner_sub` is what would make such a line answer *who*, and it is barred from
   projections and spans on privacy grounds; and a product that persists user questions may carry a
   retention obligation that a log line does not satisfy.
3. **W2 is NOT fully closed by this change** — see the second risk. Recommendation: narrow W2 rather
   than close it.

## Risks

| Risk | Likelihood | Mitigation |
|---|---|---|
| **New race this change creates.** `/query` calls `find_own` with no `FOR UPDATE`, generates for 5–30 s, then inserts the turn. A delete in that window makes the composite FK violate → 500 after a paid generation. Impossible today, because the row cannot disappear. | Med | Design MUST choose the answer — a discriminable 409/410, never a generic 500 — and decide whether it folds into W7's retry-policy delta. |
| **W2 stays partly open.** Only the owner can delete; source deletion does not cascade into turns; and no operator can reach another person's turns under RLS. The privacy scenario in the finding survives. | High | Narrow W2 to "no operator purge path and no source→turn cascade"; the follow-up owns the retention policy. |
| Deletion is self-service only — a departed employee's conversations are unreachable by any admin. | Med | Declare it explicitly; an operational purge path is its own change. |
| A widened grant plus a statement missing one axis destroys another person's row. | Low | 4R review; behavioural tests on both axes with a positive control so "zero rows" cannot pass vacuously. |

**W8 is untouched.** A phantom `project_id` on a DELETE inserts nothing, so there is no composite-FK
validation against `projects`: it filters to zero rows and answers 404.

## Rollback

Code revert first, then `alembic downgrade f7a8b9c0d1e2`; `downgrade()` re-narrows the grant to
`SELECT, INSERT, UPDATE`. **Not symmetric — rows already deleted are gone.** Per W3, `pg_dump` on
these tables needs a `BYPASSRLS` role and `--enable-row-security`, unavailable on the managed
deployment, so the honest statement is that there is no restore path for a deleted conversation.

## Dependencies

None external. The Docker daemon MUST be up before apply: every RLS and grant assertion here is a
testcontainers integration test, and without the daemon they self-skip and the suite reports success.

## Success criteria

- [ ] An owner deletes their own conversation; it leaves list and detail, and its turns are gone.
- [ ] Another person's conversation and another org's conversation each delete **zero rows**, proven
      with a positive control so the assertion cannot pass vacuously.
- [ ] `has_table_privilege('mobeats_app', <table>, 'DELETE')` is true on both tables.
- [ ] Both amended requirements carry scenarios; no MUST still names the absent grant or "las tres
      rutas".
- [ ] Mutation testing: removing the child statement, or dropping an axis from the WHERE clause,
      fails at least one test.
