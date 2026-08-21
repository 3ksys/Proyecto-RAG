# Tasks: conversation-domain-backend (lote #2b-1)

> Mitad **backend** del lote #2b. **Cero UI** — ningún archivo de `apps/frontend` se toca.
> Espejo openspec del topic de Engram `sdd/conversation-domain-backend/tasks`.
> Insumos leídos completos: `proposal.md`, `design.md` (12 decisiones), los cuatro deltas de
> `specs/` (`conversation-persistence` 13 req · `conversation-endpoints` 8 req / 25 escenarios ·
> `api-endpoints` MODIFIED `post-query` · `query-answering` MODIFIED el requirement de 7 pasos) y
> `openspec/changes/figma-conversation-domain/exploration.md`.
> Rama: `feat/conversation-domain-backend`, 2 commits por delante de `dev`, árbol limpio.
> Rutas relativas a `apps/backend/` salvo indicación. Strict TDD: **ON**.
>
> **Aritmética del diseño: cierra.** La tabla §Unidades de trabajo suma
> crear `2+4+2+0+2+6+1+0 = 17` y modificar `0+1+0+3+0+1+3+0 = 8` = **25 filas con acción**, idéntico
> al inventario de §Cambios de archivos (17 crear / 8 modificar / 0 borrar) más 3 filas declaradas
> sin cambios. Se verificó fila por fila, no por la prosa. **Se toma ese split; no se inventa otro.**
> Este documento **no agrega ni quita archivos** al ledger: donde hizo falta un helper de test se
> reusa el precedente inline en un archivo ya inventariado (ver §Correcciones de premisas).
>
> **Desvío de tamaño de artefacto declarado.** El contrato genérico pide un `tasks.md` bajo 530
> palabras. Se anula deliberadamente: la instrucción del proyecto pide la forma de
> `openspec/changes/archive/figma-support-agent-migration/tasks.md` — fases numeradas, tabla de
> evidencia TDD por fase y mapa de cobertura requirement→tarea→archivo. Esa forma no cabe en 530
> palabras y es la que hace visible un requirement sin mapear.

## Pronóstico de carga de revisión

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: pending

**Anulación explícita, igual que en #2a.** Se omite deliberadamente la línea
`400-line budget risk` del contrato genérico: el presupuesto por líneas fue retirado de este setup y
producir esa línea reintroduciría el criterio de tamaño que la instrucción prohíbe. El corte se
decide por **intención revisable**. Lectura propia: este cambio tiene **una sola** intención — darle
a `/query` una memoria por persona con dueño, orden y actividad, expuesta por un contrato HTTP.
Migración, GUC, puerto, adaptador, endpoints y el delta de `/query` son partes necesarias de esa
intención, no intenciones separadas. `delivery_strategy` recibido: **single-pr**. `Chain strategy`
queda en `pending` porque **ninguna cadena aplica**: #2b-2 (`figma-conversation-domain-ui`) es un
change SDD **separado**, no un slice apilado de este.

### Unidades de trabajo sugeridas

| Unidad | Objetivo | PR | Test enfocado | Arnés de runtime | Frontera de rollback |
|---|---|---|---|---|---|
| Fase 0 (U0) | Guard de head único de Alembic (+ fixture de 2 heads) | único | `uv run pytest -v tests/unit/test_alembic_single_head.py` | N/A — unitario, sin contenedor por diseño (Decisión 12) | `tests/unit/test_alembic_single_head.py`, `tests/fixtures/alembic_two_heads/` |
| Fase 1 (U1) | `ConversationId`, entidades, puerto y 5 proyecciones | único | `uv run pytest -v tests/unit/test_conversation_entity.py tests/unit/test_conversation_repository_port.py` | `uv run lint-imports` (gate real, no test) | `domain/entities/conversation.py`, `ports/conversation_repository_port.py`, `+ConversationId` en `ids.py` |
| Fase 2 (U2) | Migración `f7a8b9c0d1e2` (tablas, FK de 3 columnas, RLS de 2 ejes, trigger, grants) | único | `KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_conversations_migration.py` | `uv run alembic upgrade head` contra PostgreSQL real | `versions/20260820_0001_f7a8b9c0d1e2_create_conversations.py` + `alembic downgrade e6f7a8b9c0d1` |
| Fase 3 (U3) | Tercer GUC `app.current_user_sub` + guarda de `sub` vacío en `require()` | único | `uv run pytest -v tests/unit/test_require_dependency.py -k sub` | `KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_guc_runtime_wiring.py` | `tenant_guc.py`, `api/dependencies/rbac.py` (dos ediciones aditivas, revertibles solas) |
| Fase 4 (U4) | Adaptador Postgres + integración de RLS de dos ejes | único | `KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_conversation_persistence_rls.py` | mutaciones de SQL de §Trampas (3 corridas) | `infrastructure/persistence/postgres/conversation_repository.py` |
| Fase 5 (U5) | Título, schemas, router de conversaciones, `include_router` | único | `uv run pytest -v tests/unit/test_conversation_title.py tests/unit/test_conversations_endpoint.py` | `KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_conversation_endpoints.py` | `application/services/conversation_title.py`, `api/schemas/conversations.py`, `api/routers/conversations.py`, 1 línea de `main.py` |
| Fase 6 (U6) | `POST /query`: entrada, secuencia de escritura, salida ampliada | único | `uv run pytest -v tests/unit/test_query_schema.py` | `KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_query_persists_turn.py` | `api/schemas/query.py`, `api/routers/query.py` (revert deja el contrato de 4 campos) |
| Fase 7 (U7) | Reversibilidad de punta a punta + los cinco gates | único | `KB_REQUIRE_INTEGRATION=1 uv run pytest -v` (suite completa, una vez) | `alembic downgrade e6f7a8b9c0d1` → `alembic upgrade head` | 0 archivos: es corrida de verificación |
| Fase 8 (WU-8) | `review-start` sobre árbol SUCIO → 4R → correcciones → validador acotado → commits | único | — | gate de lifecycle, no test | — |

### Cómo se prueba que los tests de integración CORRIERON (no que se saltearon)

Esto no es nota al pie: **una suite verde en local no significa que los tests de RLS corrieron.**
Todo `tests/integration/**` se auto-saltea cuando Docker/testcontainers no responde, y `pytest`
sale 0. Este repo ya mató un falso verde por esta vía (`KB_REQUIRE_INTEGRATION=1`, mergeado
2026-07-27). Mecánica real, verificada en `tests/support/integration_gate.py`:

- `format_skip_summary` imprime SIEMPRE una línea de resumen cuando hubo skips; **su ausencia** es
  parte de la evidencia.
- `strict_integration_enabled` + `integration_gate_failure`: con `KB_REQUIRE_INTEGRATION` truthy,
  cualquier test de integración salteado **falla la sesión** enumerando node ids.

Procedimiento obligatorio para toda tarea cuya verificación sea de integración:

1. Levantar los cuatro servicios reales: **pgvector, valkey, minio, opensearch**.
2. PowerShell: `$env:KB_REQUIRE_INTEGRATION=1; uv run pytest -v <ruta>` — POSIX:
   `KB_REQUIRE_INTEGRATION=1 uv run pytest -v <ruta>`.
3. Registrar en la tabla de evidencia el conteo **`N passed`** de esos node ids y confirmar
   **`0 skipped`** y ausencia de la línea de `format_skip_summary`.
4. Un `skipped` en una tarea de integración es **tarea no cumplida**, no "verde local".

Excepción declarada: `requires_docker_cluster` está exento del gate (roles de Postgres son de
cluster). Si un test de RLS necesita pre-crear `mobeats_app`, lleva ese marker y su evidencia es la
corrida con testcontainers, no el gate.

---

## Fase 0 (U0): guard de head único de Alembic — ANTES de escribir la migración

Orden no negociable: el guard va antes de la deuda que previene. `grep` de `alembic heads` sobre el
árbol da cero resultados: no existe cobertura hoy.

- [ ] 0.1 **RED por mutación sobre el árbol REAL** (así el RED falla por su razón declarada y no por
      un símbolo ausente): crear temporalmente `versions/_tmp_second_head.py` con
      `down_revision = "e6f7a8b9c0d1"`; escribir `tests/unit/test_alembic_single_head.py` con
      `test_alembic_has_exactly_one_head` resolviendo los heads con `ScriptDirectory` sobre
      `src/mobeats_kb/infrastructure/persistence/postgres`, y **la ruta construida desde
      `pathlib.Path(__file__)`, nunca desde el CWD** (`script_location` en `alembic.ini:11` es
      relativo: resolverlo desde el CWD hace que el test pase o falle según desde dónde se invoque
      `pytest`). Confirmar que falla y que el mensaje **enumera los dos identificadores de
      revisión**, no sólo su cantidad. Borrar el archivo temporal ⇒ GREEN. Registrar los dos
      mensajes reales.
- [ ] 0.2 Crear `tests/fixtures/alembic_two_heads/` — dos revisiones con el mismo `down_revision` —
      y `test_alembic_single_head_guard_reports_the_offending_revisions`, que corre el **mismo
      helper** contra ese árbol y afirma 2 heads con sus ids en el mensaje. Sin este test, un helper
      que devuelva siempre 1 pasa para siempre (Decisión 12, gotcha 2).
- [ ] 0.3 Agregar a `tests/unit/test_alembic_single_head.py` el test
      `test_alembic_env_target_metadata_stays_none` (escenario "no se agregan modelos declarativos"
      de `puerto-de-conversacion-corre-dentro-de-transaccion-ajena`). Vive acá **y no en la suite de
      integración** a propósito: es una aserción de configuración de Alembic, sin base, y en
      integración se auto-saltearía — un guard salteable no protege nada. No agrega archivo al
      ledger.
- [ ] 0.4 `uv run pytest -v tests/unit/test_alembic_single_head.py` en verde (3 tests, unitarios,
      sin contenedor). `uv run ruff check . && uv run ruff format --check . && uv run mypy src`.

| Tarea | RED | Razón declarada del RED (por qué falla) | Mutación / prueba de que el guard carga peso | Mensaje real (lo completa apply) |
|---|---|---|---|---|
| 0.1 | `test_alembic_has_exactly_one_head` | Hay **dos** heads en el árbol real por el archivo temporal, y el mensaje debe nombrar los dos | El archivo temporal ES la mutación; se borra y el test vuelve a verde | |
| 0.2 | `test_alembic_single_head_guard_reports_the_offending_revisions` | El helper devuelve 2 sobre un árbol bifurcado de fixture | Un helper que devolviera siempre 1 falla este test | |
| 0.3 | `test_alembic_env_target_metadata_stays_none` | `target_metadata` deja de ser `None` si alguien agrega el primer modelo declarativo | Setear `target_metadata = MetaData()` temporalmente en `env.py` ⇒ falla | |

## Fase 1 (U1): dominio — `ConversationId`, entidades, puerto y proyecciones

- [ ] 1.1 RED en `tests/unit/test_conversation_entity.py` (precedente `test_source_entity.py`):
      `test_conversation_id_generate_returns_uuid4_string`,
      `test_conversation_id_rejects_empty_value`, `test_conversation_entities_are_frozen`.
- [ ] 1.2 GREEN: `+ ConversationId` en `domain/value_objects/ids.py` — mismo molde que los otros
      cinco (frozen, `value: str`, guarda de no-vacío en `__post_init__`, `generate()` con
      `uuid.uuid4()`, `__str__` → `value`). **No** se usa `UserId` ni se crea un VO para
      `owner_sub` (Decisión 7): `owner_sub` es un *subject* OIDC opaco que nunca acuñamos nosotros.
- [ ] 1.3 GREEN: crear `domain/entities/conversation.py` con `Conversation` y `ConversationMessage`,
      `@dataclass(frozen=True)`, sólo stdlib, ids como VO tipados, `owner_sub: str` pelado, campos
      con default AL FINAL y con su razón en el docstring. `created_at`/`updated_at` existen en la
      entidad y **no** se persisten desde el caller.
- [ ] 1.4 RED en `tests/unit/test_conversation_repository_port.py` (precedente
      `test_retrieval_port.py`), aserciones **por nombre de campo** sobre `dataclasses.fields`:
      `test_conversation_list_item_exposes_only_id_title_updated_at_message_count`,
      `test_conversation_projections_never_expose_owner_sub_or_org_id`,
      `test_conversation_projections_are_frozen`.
- [ ] 1.5 RED en el mismo archivo, con la técnica del precedente
      `test_lint_imports_retriever_does_not_import_infrastructure`
      (`tests/unit/rag/test_retriever_node.py:250` — inspección de **líneas de import** del fuente,
      no subproceso): `test_lint_imports_conversation_domain_stays_pure` y
      `test_lint_imports_conversation_port_types_connection_under_type_checking` (ningún símbolo de
      `sqlalchemy` en una línea de import fuera del bloque `if TYPE_CHECKING:`).
- [ ] 1.6 GREEN: crear `ports/conversation_repository_port.py` — `abc.ABC`, 7 métodos async
      (`find_own`, `insert_conversation`, `insert_message`, `touch`, `list_own`, `get_own_detail`,
      `rename`), 5 proyecciones frozen (`ConversationRef`, `InsertedMessageRef`,
      `ConversationSummary`, `ConversationTurn`, `ConversationDetail`) y
      `ConversationTurnConflictError`. **`AsyncConnection` y las entidades importados SÓLO bajo
      `TYPE_CHECKING`: tiparlos afuera rompe `uv run lint-imports`** por el contrato de pureza de
      `ports/` (`apps/backend/pyproject.toml:227-313`) — es el gate que rompe primero y rompe el
      build, no un test. Contrato de ciclo de vida repetido en el docstring de **cada** método
      (corre dentro de una transacción ya abierta con los GUCs ya seteados; el caller es dueño del
      ciclo de vida; nunca commitea, nunca hace rollback, nunca setea el GUC).
- [ ] 1.7 Mutación obligatoria de 1.5/1.6: mover `from sqlalchemy.ext.asyncio import AsyncConnection`
      fuera de `TYPE_CHECKING`, confirmar que **falla el test Y falla `uv run lint-imports`**,
      restaurar. Registrar los dos mensajes.
- [ ] 1.8 `uv run pytest -v tests/unit/test_conversation_entity.py tests/unit/test_conversation_repository_port.py`
      + los cuatro gates estáticos en verde.

| Tarea | RED | Razón declarada del RED | Mutación | Mensaje real (apply) |
|---|---|---|---|---|
| 1.1 | `test_conversation_id_rejects_empty_value` | `ConversationId("")` no levanta el error de valor vacío del módulo | — (guarda de construcción) | |
| 1.4 | `test_conversation_projections_never_expose_owner_sub_or_org_id` | Una proyección declara `owner_sub`/`org_id` | Agregar `owner_sub: str` a `ConversationSummary` ⇒ falla | |
| 1.5 | `test_lint_imports_conversation_port_types_connection_under_type_checking` | `sqlalchemy` aparece en una línea de import de nivel de módulo | Tarea 1.7 (mutación real + `lint-imports`) | |

## Fase 2 (U2): migración `f7a8b9c0d1e2` — antes de todo lo que lea o escriba las tablas

Depende de Fase 0. Nada de las fases 3-6 puede correr antes de esta.

- [ ] 2.1 RED en `tests/integration/test_conversations_migration.py` (precedente
      `test_vector_persistence.py:348`, baja explícita en `:385`, vuelta a head en `:435`):
      `test_conversation_migration_downgrade_removes_everything_and_upgrade_restores` y
      `test_conversation_downgrade_loses_persisted_rows_by_design`. El target del downgrade es la
      revisión **EXPLÍCITA** `e6f7a8b9c0d1`, **nunca `-1`** (un `-1` significa "revertí lo que sea
      el head ahora" y falla apuntando a nada el día que aterriza cualquier migración ajena).
- [ ] 2.2 RED en el mismo archivo, aserciones de catálogo:
      `test_rls_enabled_and_forced_on_conversation_tables`,
      `test_conversation_policies_reference_both_gucs_with_nullif`,
      `test_conversation_messages_policy_includes_owner_sub_term`,
      `test_conversations_activity_index_covers_org_owner_project_updated_at`,
      `test_conversation_updated_at_trigger_is_depth_guarded`,
      `test_conversation_messages_composite_fk_has_three_columns`.
- [ ] 2.3 GREEN: crear
      `versions/20260820_0001_f7a8b9c0d1e2_create_conversations.py` con `revision = "f7a8b9c0d1e2"`,
      `down_revision = "e6f7a8b9c0d1"`, plantilla `postgres/script.py.mako`, **todo
      `op.execute("""…""")`, sin autogenerate**. `upgrade()` en el orden de la Decisión 10: dos
      `CREATE TABLE` → `CREATE INDEX ix_conversations_owner_activity` → función
      `conversations_touch_updated_at()` + trigger `conversations_set_updated_at BEFORE UPDATE …
      FOR EACH ROW WHEN (pg_trigger_depth() = 0)` → `GRANT` → `ENABLE` **y** `FORCE ROW LEVEL
      SECURITY` en las dos → una política `FOR ALL` por tabla con `USING` y `WITH CHECK`
      **idénticos** y `NULLIF(current_setting(..., true), '')` en los dos ejes.
- [ ] 2.4 GREEN: `downgrade()` en orden inverso — políticas (hija, después padre) → trigger →
      función → `DROP INDEX ix_conversations_owner_activity` (redundante frente al `DROP TABLE` y
      conservado a propósito, igual que `20260605_0001`, para que el orden inverso se lea) →
      `DROP TABLE conversation_messages` → `DROP TABLE conversations`. **Sin volcado a CSV**
      (desvío D): la pérdida se acepta y se declara; el mecanismo honesto es un
      `pg_dump -t conversations -t conversation_messages` operativo previo.
- [ ] 2.5 RED+GREEN de grants: `test_conversation_delete_is_denied_by_grants` (precedente
      `tests/integration/test_reconciler_role_policy.py:293-300`, `test_cannot_delete_or_insert`).
      **`GRANT SELECT, INSERT, UPDATE` sin `DELETE`** — ver §Inconsistencias, fila 1: el texto de la
      spec cita la receta con `DELETE` y el diseño lo retira con razón; se resuelve por el diseño.
- [ ] 2.6 Verificación con el gate ON, cuatro servicios arriba:
      `KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_conversations_migration.py`.
      Registrar `N passed / 0 skipped`.

| Tarea | RED | Razón declarada del RED | Mutación | Mensaje real (apply) |
|---|---|---|---|---|
| 2.1 | `test_conversation_migration_downgrade_removes_everything_and_upgrade_restores` | Las tablas/políticas/trigger/función no existen todavía (o `downgrade` deja residuo) | Quitar el `DROP` de la función en `downgrade()` ⇒ falla nombrando `conversations_touch_updated_at` | |
| 2.2 | `test_conversation_messages_policy_includes_owner_sub_term` | La política de la hija no nombra `owner_sub` | Quitar el término `owner_sub` de la política hija ⇒ falla (es el mismo defecto que 4.4 detecta por comportamiento) | |
| 2.2 | `test_conversation_updated_at_trigger_is_depth_guarded` | Falta la cláusula `WHEN (pg_trigger_depth() = 0)` | Crear el trigger sin `WHEN` ⇒ falla | |
| 2.5 | `test_conversation_delete_is_denied_by_grants` | `mobeats_app` puede borrar si el `GRANT` incluyó `DELETE` | Agregar `DELETE` al `GRANT` ⇒ falla | |

## Fase 3 (U3): tercer GUC + guarda de `sub` vacío en el borde

- [ ] 3.1 RED unitario (spy de conexión) en `tests/unit/test_require_dependency.py`:
      `test_set_tenant_guc_sets_current_user_sub_as_set_local` — `set_tenant_guc` ejecuta **tres**
      statements y el tercero lleva `claims.sub` **bindeado**, con `set_config(..., true)`
      (semántica `SET LOCAL`), nunca un `SET` global ni interpolación de string.
- [ ] 3.2 GREEN: en `tenant_guc.py`, `_SET_USER_SUB = text("SELECT set_config('app.current_user_sub', :sub, true)")`
      y una ejecución más. **La firma no cambia** (`Claims.sub` ya existe en `ports/auth_port.py:18`
      y ya llega a todos los callers): cero cambios en
      `api/routers/{query,sources,generate,validate,projects}.py` y cero en
      `infrastructure/workers/ingest.py`. Consecuencia declarada: las transacciones del worker
      setean `app.current_user_sub = 'worker'` — inocuo (ninguna política de `sources`/`chunks`
      consume ese GUC y el worker nunca toca las tablas de conversación) y es la razón por la que la
      guarda de `sub` vacío **no** puede vivir dentro de `set_tenant_guc`.
- [ ] 3.3 RED en `tests/unit/test_require_dependency.py`:
      `test_empty_sub_claim_returns_403_before_opening_transaction`. **Aserción primaria elegida —
      spy del session factory, no spy de statements**: se inyecta un `sm` que levanta
      `AssertionError` si se invoca, de modo que el test prueba lo que su nombre declara
      (*before opening transaction*), es **unitario** y no se auto-saltea. La corroboración a nivel
      de conexión va en 5.8. Ver §Correcciones de premisas, fila 2.
- [ ] 3.4 GREEN: en `api/dependencies/rbac.py`, dentro de `_dep` y **antes** de
      `rbac.authorize(...)`: `if not claims.sub: raise ForbiddenError(...)` ⇒ 403
      `application/problem+json`. Mismo trato que `_resolve_project_id` le da a `project_id=""`
      (`:69-83`). Una sola guarda cubre `/query`, las tres rutas de conversación y todo endpoint
      protegido futuro.
- [ ] 3.5 Verificación de no-regresión: los únicos literales `sub=` en `apps/backend/src` son
      `infrastructure/workers/ingest.py:142,176`, los dos `"worker"`, y el worker no pasa por
      `require`. Confirmar por `grep` real, no por lectura del diseño.
- [ ] 3.6 `uv run pytest -v tests/unit/test_require_dependency.py` +
      `KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_guc_runtime_wiring.py`
      (`test_user_sub_guc_does_not_leak_across_pooled_connections`, precedente
      `test_guc_does_not_leak_across_pooled_connections` citado en `tenant_guc.py:16-17`).

| Tarea | RED | Razón declarada del RED | Mutación | Mensaje real (apply) |
|---|---|---|---|---|
| 3.1 | `test_set_tenant_guc_sets_current_user_sub_as_set_local` | Sólo se ejecutan dos statements; ninguno nombra `app.current_user_sub` | Cambiar el tercer statement a `SET` global ⇒ falla | |
| 3.3 | `test_empty_sub_claim_returns_403_before_opening_transaction` | Con `sub=""` el handler abre la transacción (el `sm` espiado se invoca) en vez de 403 | Quitar la guarda de `_dep` ⇒ el spy se invoca y el test falla | |
| 3.6 | `test_user_sub_guc_does_not_leak_across_pooled_connections` | El GUC sobrevive al reset de `SET LOCAL` y la request siguiente hereda la identidad | Usar `set_config(..., false)` ⇒ falla | |

## Fase 4 (U4): adaptador Postgres + integración de RLS de dos ejes

Depende de U1, U2 y U3. Es la fase donde viven las tres trampas de §Trampas.

- [ ] 4.1 RED unitario en `tests/unit/test_conversation_repository_port.py` (conexión espiada):
      `test_conversation_repository_never_commits_or_rollbacks` y
      `test_conversation_repository_does_not_set_tenant_guc` (ningún statement ejecutado contiene
      `set_config` ni `SET LOCAL` de `app.current_*`).
- [ ] 4.2 GREEN: crear `infrastructure/persistence/postgres/conversation_repository.py` con las 8
      constantes `sa.text(...)` a nivel de módulo (`_FIND_OWN_CONVERSATION_SQL`,
      `_INSERT_CONVERSATION_SQL`, `_INSERT_MESSAGE_SQL`, `_TOUCH_CONVERSATION_SQL`,
      `_LIST_CONVERSATIONS_SQL`, `_GET_CONVERSATION_SQL`, `_LIST_TURNS_SQL`,
      `_RENAME_CONVERSATION_SQL`), `AsyncConnection` sólo bajo `TYPE_CHECKING`,
      `RETURNING id::text` en todo lo que devuelve un id (corrección RISK-001: el id canónico se lee
      de la fila, no se reusa el string del caller), `CAST(:x AS jsonb)` con `json.dumps` para
      `sources`/`usage` (precedente `_REPOINT_MANUAL_PAYLOAD_SQL`), `project_id` en el `WHERE` como
      defensa en profundidad junto a RLS (precedente `soft_delete`), traducción del SQLSTATE de
      unicidad a `ConversationTurnConflictError`, y **cero** modelos declarativos.
- [ ] 4.3 GREEN — **agregado por esta fase, con su razón**: `insert_message` MUST levantar si el
      `RETURNING` no produjo fila. El diseño nombra el no-op silencioso del `INSERT ... SELECT`
      (Decisión 3) pero no fija quién lo detecta; sin esta aserción, un `SELECT` sin filas
      devuelve `None` y el router emitiría `message_id` vacío con HTTP 200 — exactamente la peor
      modalidad de falla del cambio. La aserción convierte el no-op en fallo ruidoso. Es lo que hace
      **no vacío** el test de la trampa 3.
- [ ] 4.4 RED de integración en `tests/integration/test_conversation_persistence_rls.py`
      (precedentes `test_chunks_persistence_rls.py`, `test_list_sources_rls.py`,
      `test_reconciler_role_policy.py`) — los cuatro negativos obligatorios:
      `test_conversations_rls_isolates_orgs`,
      `test_owner_a_cannot_read_owner_b_conversation_or_messages_same_org` (usa el
      `conversation_id` y el `message_id` **exactos** del dueño B: el caso "adivinar el id"),
      `test_insert_with_foreign_owner_sub_rejected_by_with_check`,
      `test_conversations_without_user_sub_guc_returns_zero_rows_not_error`,
      `test_conversations_with_empty_user_sub_guc_returns_zero_rows`.
- [ ] 4.5 RED de integración, FK e integridad:
      `test_composite_fk_prevents_message_with_foreign_owner_sub`,
      `test_composite_fk_prevents_cross_tenant_message`,
      `test_duplicate_turn_index_rejected_by_unique_constraint`,
      `test_current_user_sub_guc_is_consumed_by_at_least_one_policy` (D7: el GUC no queda
      decorativo como `app.current_project_ids`).
- [ ] 4.6 RED de integración, actividad y contenido:
      `test_conversation_update_advances_updated_at_via_trigger`,
      `test_message_insert_alone_does_not_advance_parent_updated_at`,
      `test_list_orders_by_activity_after_new_turn_on_older_conversation`,
      `test_persisted_turn_keeps_confidence_and_retrieval_agreement`,
      `test_persist_turn_with_null_answer_succeeds_and_is_readable`,
      `test_insert_conversation_returns_id_from_returning_clause`.
- [ ] 4.7 **Trampa 3 — `turn_index` en el `INSERT ... SELECT`** (la peor del cambio):
      `test_insert_message_into_brand_new_conversation_persists_turn_zero`. El agregado
      `COALESCE(MAX(m.turn_index) + 1, 0)` es lo que hace que el `SELECT` devuelva **exactamente una
      fila** cuando el `WHERE` no matchea nada. **Mutación obligatoria**: retirar el agregado
      (dejando `SELECT :id, …, 0, … FROM conversation_messages m WHERE m.conversation_id = :cid`),
      confirmar que el `INSERT` es un **no-op** (0 filas, `RETURNING` vacío) y que el test falla por
      la aserción de 4.3 y no por otra cosa; restaurar. Registrar los dos mensajes.
- [ ] 4.8 **Trampa 1 — ventana de turnos**: `_LIST_TURNS_SQL` es
      `… WHERE conversation_id = :cid [AND turn_index < :before] ORDER BY turn_index DESC
      LIMIT :limit` y el adaptador **invierte** la tupla antes de armar `ConversationDetail`, para
      cumplir el contrato del puerto (`turn_index ASC`) **y** devolver la página más reciente.
      **Mutación obligatoria**: cambiar a `ORDER BY turn_index ASC LIMIT :limit` sin invertir y
      confirmar que `test_detail_window_is_the_most_recent_turns_not_the_oldest` (Fase 5) falla
      devolviendo los turnos 1 y 2 en vez de 2 y 3; restaurar.
- [ ] 4.9 **Trampa 2 — `message_count`**: `_LIST_CONVERSATIONS_SQL` calcula el conteo con una
      **subconsulta escalar correlacionada**, no con `LEFT JOIN ... GROUP BY`. Ver §Trampas fila 2
      para lo que el test **sí** puede y **no** puede distinguir: se aterrizan las dos aserciones
      posibles — `test_list_conversations_sql_counts_with_correlated_subquery_not_group_by`
      (guard textual sobre la constante: sin `GROUP BY`, con subconsulta correlacionada; mutación:
      reescribir a `LEFT JOIN … GROUP BY` ⇒ falla) y
      `test_list_conversations_plan_scans_activity_index_without_aggregate_node` (`EXPLAIN` con
      `SET LOCAL enable_seqscan = off` y ≥200 conversaciones sembradas + `ANALYZE`; sin esas dos
      condiciones el plan de 3 filas no distingue nada).
- [ ] 4.10 Verificación con el gate ON:
      `KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_conversation_persistence_rls.py`.
      Registrar `N passed / 0 skipped`.

| Tarea | RED | Razón declarada del RED | Mutación | Mensaje real (apply) |
|---|---|---|---|---|
| 4.4 | `test_owner_a_cannot_read_owner_b_conversation_or_messages_same_org` | Dentro de la MISMA organización, A lee la fila de B con el id exacto | Quitar el término `owner_sub` de la política de la hija ⇒ el `SELECT` sobre `conversation_messages` devuelve 1 fila y el test falla | |
| 4.4 | `test_conversations_without_user_sub_guc_returns_zero_rows_not_error` | Sin el GUC, la consulta levanta excepción en vez de devolver 0 filas | Quitar `NULLIF` del término `owner_sub` ⇒ `owner_sub = ''` matchea una fila de dueño vacío | |
| 4.7 | `test_insert_message_into_brand_new_conversation_persists_turn_zero` | Sin el agregado, el `INSERT` es un no-op silencioso: 0 filas, `message_id` vacío | Retirar `COALESCE(MAX(...)+1, 0)`; la aserción de 4.3 falla ruidoso | |
| 4.8 | `test_detail_window_is_the_most_recent_turns_not_the_oldest` | `ASC LIMIT 2` sobre tres turnos devuelve 1 y 2 en vez de 2 y 3 | Cambiar el `ORDER BY` a `ASC` sin invertir ⇒ falla | |
| 4.9 | `test_list_conversations_sql_counts_with_correlated_subquery_not_group_by` | La constante contiene `GROUP BY` | Reescribir la constante a `LEFT JOIN … GROUP BY` ⇒ falla | |
| 4.6 | `test_message_insert_alone_does_not_advance_parent_updated_at` | Un `INSERT` en la hija dispara (indebidamente) el `BEFORE UPDATE` del padre | — (fija la gotcha de D9 que obliga al *touch* explícito) | |

## Fase 5 (U5): título, schemas, router de conversaciones, `include_router`

- [ ] 5.1 RED en `tests/unit/test_conversation_title.py` (precedente `test_source_naming.py`):
      `test_title_from_short_question_is_trimmed_verbatim`,
      `test_title_from_long_question_cuts_at_word_boundary_with_ellipsis`,
      `test_title_from_single_long_token_cuts_at_character_boundary`,
      `test_conversation_title_derivation_does_not_invoke_llm_port` (spy de `LLMPort`, cero
      invocaciones), y **`test_title_from_blank_question_falls_back_to_constant`** — ver
      §Correcciones de premisas fila 3: `QueryRequest.question` **no** tiene `min_length` ni
      validador en el árbol actual, así que la pregunta en blanco es alcanzable y el fallback de la
      Decisión 11 es load-bearing, no defensivo.
- [ ] 5.2 GREEN: crear `application/services/conversation_title.py` con
      `derive_title(question: str) -> str`, `CONVERSATION_TITLE_MAX_LEN = 80` y la constante de
      fallback. Reglas exactas del spec: ≤ 80 ⇒ recortada verbatim; > 80 ⇒ corte en el último límite
      de palabra que cabe en 80 + `…`; primer token > 80 ⇒ corte por carácter en 80 + `…`. La
      elipsis **sólo** cuando hubo truncado. Precedente de ubicación:
      `application/services/source_naming.py`.
- [ ] 5.3 RED en `tests/unit/test_conversations_endpoint.py` (precedente
      `test_list_sources_endpoint.py`): `test_conversation_routes_are_nested_under_projects`,
      `test_conversation_router_is_included_and_documented_in_openapi` (401/403/404/422),
      `test_list_conversations_limit_out_of_range_returns_422`,
      `test_detail_limit_out_of_range_returns_422`,
      `test_patch_conversation_invalid_title_returns_422_and_does_not_change_row`,
      `test_conversation_responses_omit_owner_sub_and_org_id`,
      `test_conversation_handlers_set_guc_before_any_conversation_sql` (spies, forma de
      `test_set_tenant_guc_called_before_semantic_search`).
- [ ] 5.4 GREEN: crear `api/schemas/conversations.py` — `ConversationSummaryOut`,
      `ListConversationsResponse`, `ConversationTurnOut`, `ConversationDetailResponse`,
      `RenameConversationRequest`. Cotas en constantes de módulo: listado `limit` `gt=0, le=100`
      default 20; detalle `limit` `gt=0, le=100` default 50 y `before` (`turn_index` exclusivo,
      opcional); `title` `1..CONVERSATION_TITLE_MAX_LEN` importando la constante de 5.2 (un solo
      dueño del largo). **Ningún schema declara `owner_sub` ni `org_id`.**
- [ ] 5.5 GREEN: crear `api/routers/conversations.py` — listado, detalle y renombrado, los tres con
      `Depends(require(Action.READ))` (D5/Q1 confirmado; el docstring del handler del `PATCH`
      declara el desvío para que nadie lo lea como copy-paste). Los siete pasos del composition
      root en orden: `require` + guarda de `sub` → `sm()`/`session.begin()` → `conn` →
      `set_tenant_guc` → adaptador **por-request** → método del puerto → mapeo a schema. `None` del
      puerto ⇒ **404, nunca 403**.
- [ ] 5.6 GREEN: `api/main.py` — `import` + `include_router(conversations.router, tags=["conversations"])`.
- [ ] 5.7 RED de integración en `tests/integration/test_conversation_endpoints.py` (precedente
      `test_list_sources_rls.py`):
      `test_list_conversations_returns_narrow_projection_ordered_by_updated_at_desc`,
      `test_list_conversations_is_scoped_per_project`,
      `test_list_conversations_excludes_other_owners_same_org`,
      `test_list_conversations_without_token_returns_401`,
      `test_get_conversation_detail_returns_turns_ordered_by_turn_index_asc`,
      `test_detail_turn_emits_both_confidence_and_retrieval_agreement`,
      `test_detail_includes_failed_turn_with_null_answer`,
      `test_patch_conversation_title_returns_200_with_new_title`,
      `test_patch_conversation_title_with_viewer_role_returns_200`,
      `test_other_owner_conversation_returns_404_on_get_and_patch`,
      `test_nonexistent_and_foreign_conversation_are_indistinguishable`,
      `test_conversation_route_with_foreign_project_id_returns_403`,
      `test_conversation_handlers_ignore_client_supplied_org_id`,
      `test_non_empty_sub_claim_passes_the_edge_guard`.
- [ ] 5.8 RED de integración, los dos escenarios agregados por el orquestador después de la fase de
      spec — **los dos son obligatorios**:
      **(a)** `test_detail_window_is_the_most_recent_turns_not_the_oldest` con `?limit=2` sobre
      **tres** turnos, exigiendo los turnos **2 y 3** y **NO** el 1. Su RED es real: una
      implementación `ASC LIMIT 2` devuelve 1 y 2 (mutación en 4.8). **Precaución de fixture, o el
      escenario se vuelve ambiguo**: el spec numera los turnos 1, 2 y 3, pero el adaptador numera
      desde 0 (`COALESCE(MAX+1, 0)`); la siembra MUST fijar `turn_index` 1/2/3 por SQL directo, o
      bien afirmar "los dos últimos índices de los tres sembrados" — no mezclar las dos numeraciones.
      **(b)** `test_rename_lifts_conversation_to_top_of_activity_order`: el trigger `BEFORE UPDATE`
      no distingue qué columna cambió, así que un `PATCH` de título mueve `updated_at` y reordena la
      lista. Comportamiento **aceptado**, fijado por escenario para que #2b-2 no lo lea como bug.
      **También en 5.8**: corroboración a nivel de conexión de
      `test_empty_sub_claim_returns_403_before_opening_transaction` sobre las cuatro rutas, con un
      listener `before_cursor_execute` **inline** copiado de
      `tests/integration/test_guc_runtime_wiring.py:290-352` (no se crea fixture compartida: ver
      §Correcciones de premisas fila 2).
- [ ] 5.9 Verificación: `uv run pytest -v tests/unit/test_conversation_title.py tests/unit/test_conversations_endpoint.py`
      y `KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_conversation_endpoints.py`
      (`N passed / 0 skipped`). Confirmar que el guardrail existente
      `test_no_protected_endpoint_allows_optional_project_id` sigue verde **sin modificarse**.

| Tarea | RED | Razón declarada del RED | Mutación | Mensaje real (apply) |
|---|---|---|---|---|
| 5.1 | `test_title_from_single_long_token_cuts_at_character_boundary` | Un token de 200 caracteres sin espacios rompe el corte por palabra | Quitar la rama de corte duro ⇒ título vacío o de 200 chars | |
| 5.1 | `test_title_from_blank_question_falls_back_to_constant` | Sin fallback, una pregunta en blanco produce título vacío y `title text NOT NULL` + el `PATCH` de 1 char quedan inconsistentes | Quitar el fallback ⇒ falla (alcanzable: `question` no tiene `min_length`) | |
| 5.8a | `test_detail_window_is_the_most_recent_turns_not_the_oldest` | `ASC LIMIT 2` devuelve los turnos 1 y 2 | Tarea 4.8 | |
| 5.8b | `test_rename_lifts_conversation_to_top_of_activity_order` | Si alguien suprime el trigger en el `PATCH`, el orden no cambia | Deshabilitar el trigger en el `UPDATE` de renombrado ⇒ falla | |
| 5.3 | `test_conversation_responses_omit_owner_sub_and_org_id` | Un schema o un objeto anidado de turno filtra identidad o tenant | Agregar `owner_sub` a `ConversationSummaryOut` ⇒ falla | |
| 5.7 | `test_other_owner_conversation_returns_404_on_get_and_patch` | Devuelve 403 (oráculo de existencia) en vez de 404 | Mapear `None` a 403 ⇒ falla | |

## Fase 6 (U6): `POST /query` — última entre las fases de backend

Depende de U4 (puerto, adaptador y schemas ya existen). No puede ir antes.

- [ ] 6.1 RED en `tests/unit/test_query_schema.py`: `conversation_id` opcional de entrada
      (`str | None = None`), `conversation_id` y `message_id` de salida; `confidence` y
      `retrieval_agreement` intactos; el default `not_implemented_until_b5` del modelo Pydantic
      sigue existiendo (`test_query_schema.py:41-44`, `test_endpoint_schemas.py:113-119`) y **nunca**
      es respuesta del endpoint.
- [ ] 6.2 GREEN: `api/schemas/query.py` — dos campos aditivos con default, misma disciplina que
      `retrieval_agreement`/`usage`. `str | None = None` por compatibilidad de schema, pero el
      contrato es más fuerte que el tipo: **en un 200 los dos vienen poblados**, incluido el turno
      con `answer: null`.
- [ ] 6.3 GREEN: `api/routers/query.py` — la secuencia exacta de la Decisión 1: paso 0 (guarda de
      `sub`, fuera de la transacción) → 1-3 vigentes intactos → 4 con
      `PostgresConversationRepository(conn)` por-request → **4b resolución SÓLO LECTURA**
      (`find_own`, `SELECT` **sin `FOR UPDATE`**; `None` ⇒ 404 antes de gastar el LLM) → 5-6
      vigentes → **6b escrituras al final**: `INSERT conversations` (sólo si es nueva) →
      `INSERT conversation_messages` → `UPDATE … updated_at` (**último statement**, sólo si la
      conversación era preexistente) → 7 `COMMIT` → 7b re-lanzar la falla dura **después** del
      `COMMIT` → 8 `QueryResponse` con los dos campos nuevos. **Ningún paso se mueve antes de
      `set_tenant_guc`.**
- [ ] 6.4 GREEN: el `except` del paso 6 captura la falla dura en una variable local y **NO re-lanza
      dentro del bloque** (re-lanzar haría `ROLLBACK` y la persistencia del turno fallido se
      desharía en silencio). **Excluye explícitamente `sqlalchemy.exc.DBAPIError` y subclases**: tras
      un statement fallido asyncpg deja la transacción abortada y cualquier `INSERT` posterior
      levanta `InFailedSQLTransaction` (25P02) — mecánica ya documentada en `api/routers/sources.py`
      (comentario de `_failure_code`). Ante error de base, la transacción entera se cae y el turno se
      pierde: declarado, no escondido.
- [ ] 6.5 GREEN: span `rag.pipeline` suma `conversation.id`, `conversation.created` (bool) y
      `conversation.turn_index`. **`owner_sub` no va a ningún span ni a ningún log**: un span sale
      del proceso, así que aplica la misma prohibición que a las proyecciones (Decisión 8).
- [ ] 6.6 RED de integración en `tests/integration/test_query_persists_turn.py`:
      `test_post_query_returns_200_with_conversation_and_message_ids`,
      `test_post_query_without_conversation_id_creates_one_and_returns_ids`,
      `test_post_query_with_conversation_id_appends_turn_to_same_conversation` (`turn_index` 0 y 1),
      `test_post_query_with_foreign_conversation_id_returns_404_and_writes_nothing`,
      `test_post_query_with_malformed_conversation_id_returns_422`,
      `test_post_query_with_viewer_role_persists_its_own_turn`,
      `test_post_query_keeps_confidence_and_retrieval_agreement_with_conversation_ids`,
      `test_post_query_persists_turn_readable_through_detail_endpoint`,
      `test_set_tenant_guc_called_before_any_conversation_sql`,
      `test_foreign_conversation_id_rejected_before_retrieval_and_writes_nothing` (spy de
      `semantic_search`: **no** fue invocado),
      `test_failed_pipeline_persists_turn_with_null_answer_and_returns_problem_json` (fake de LLM
      que levanta),
      `test_turn_persistence_failure_is_not_reported_as_saved`.
- [ ] 6.7 RED de integración, **orden de statements**:
      `test_updated_at_touch_is_the_last_statement_of_the_query_transaction`, con un listener
      `before_cursor_execute` **inline** copiado de
      `tests/integration/test_guc_runtime_wiring.py:492-590` (filtrar `BEGIN`/`COMMIT`/`set_config`
      y afirmar que el último statement de **negocio** es el `UPDATE conversations SET updated_at`).
      **Mutación obligatoria**: mover el *touch* antes del `INSERT` del turno ⇒ el test falla
      nombrando el statement final real; restaurar.
- [ ] 6.8 Confirmar que los cuatro escenarios vigentes de `query-answering` siguen verdes **sin
      renombrarse**: `test_post_query_with_analyst_jwt_returns_200_with_answer_sources_confidence`,
      `test_post_query_without_token_returns_401`, `test_post_query_with_viewer_role_returns_200`,
      `test_set_tenant_guc_called_before_semantic_search`. Y que
      `application/use_cases/query_knowledge.py` **no se toca** (desvío A) — su contrato de 4 claves
      lo fijan `query-answering:196-209` y `tests/unit/use_cases/test_query_knowledge_use_case.py`.
- [ ] 6.9 Verificación:
      `KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_query_persists_turn.py`
      (`N passed / 0 skipped`).

| Tarea | RED | Razón declarada del RED | Mutación | Mensaje real (apply) |
|---|---|---|---|---|
| 6.6 | `test_foreign_conversation_id_rejected_before_retrieval_and_writes_nothing` | El 404 llega después de gastar retrieval, o queda una fila escrita | Mover `find_own` después de `uc.execute` ⇒ el spy de `semantic_search` registra invocación | |
| 6.6 | `test_failed_pipeline_persists_turn_with_null_answer_and_returns_problem_json` | Re-lanzar dentro del bloque hace `ROLLBACK` y el turno fallido desaparece | Re-lanzar en el paso 6 en vez de 7b ⇒ no hay fila y el test falla | |
| 6.6 | `test_turn_persistence_failure_is_not_reported_as_saved` | Un 200 con `conversation_id`/`message_id` cuando la escritura falló | Construir `QueryResponse` **dentro** del `async with` ⇒ falla | |
| 6.7 | `test_updated_at_touch_is_the_last_statement_of_the_query_transaction` | El *touch* no es el último statement de negocio | Reordenar el bloque 6b ⇒ falla | |

## Fase 7 (U7): reversibilidad de punta a punta + los cinco gates

U7 no agrega archivos: su test nace en U2 y esta fase es la corrida completa.

- [ ] 7.1 `uv run alembic downgrade e6f7a8b9c0d1` contra PostgreSQL real, con filas persistidas
      antes: confirmar que no quedan tablas, políticas, trigger ni función, y que el dato **no
      vuelve** después de `uv run alembic upgrade head` (pérdida aceptada y declarada, Q3).
- [ ] 7.2 Los cinco gates desde `apps/backend`, en este orden: `uv run ruff check .` ·
      `uv run ruff format --check .` · `uv run mypy src` (strict) · `uv run lint-imports` ·
      `KB_REQUIRE_INTEGRATION=1 uv run pytest -v` (**suite completa, UNA vez**, no por unidad).
- [ ] 7.3 `task ci:validate` antes de cualquier push.
- [ ] 7.4 Confirmar los criterios de aceptación de la propuesta que no son de test: cero archivos de
      `apps/frontend` modificados (`git diff --name-only` filtrado), `target_metadata` sigue en
      `None`, cero modelos declarativos agregados, y los desvíos D1/D3/D5 documentados en el código
      donde viven.

## Fase 8 (WU-8): lifecycle de revisión y commits — en este orden exacto

Este orden es la corrección de proceso que a este proyecto ya le costó un receipt. No se reordena.

- [ ] 8.1 Implementar TODO lo anterior **acumulando trabajo sin commitear**. No hay commits durante
      las fases 0-7.
- [ ] 8.2 Escribir y **proofread** `openspec/changes/conversation-domain-backend/reviews/policy.md`
      **ANTES** de correr `review-start`: sus bytes quedan ligados por `policy_hash`, así que
      editarla después fuerza un lineage nuevo.
- [ ] 8.3 Generar el manifiesto de untracked: `git status --porcelain` filtrando `^??` hacia
      `openspec/changes/conversation-domain-backend/reviews/intended-untracked.txt`, y **verificar a
      ojo que los 17 archivos nuevos figuran**, incluido el árbol
      `tests/fixtures/alembic_two_heads/**`. **El manifiesto es obligatorio y no es obvio**:
      `review-start` arma su target **sólo con archivos trackeados** y descarta los untracked en
      silencio (`intended_untracked: []`), y el flag **no aparece en `--help`**. Sin él, el target de
      revisión omitiría la superficie nueva completa — migración, entidad, puerto, adaptador. El
      lote #2a chocó exactamente con esto y quemó dos lineages.
- [ ] 8.4 Con el árbol **SUCIO**:
      `gentle-ai review-start --cwd . --lineage conversation-domain-backend --policy-file openspec/changes/conversation-domain-backend/reviews/policy.md --intended-untracked-manifest openspec/changes/conversation-domain-backend/reviews/intended-untracked.txt`.
      Registrar `base_tree`, `candidate_tree`, cantidad de paths e `identity`.
- [ ] 8.5 Clasificación de riesgo y barrida de lentes. **Expectativa declarada: tier High ⇒ 4R
      completo** (`review-risk`, `review-resilience`, `review-readability`, `review-reliability`),
      no una lente. El delta toca políticas de RLS, un GUC nuevo, una decisión de autorización
      (`Action.READ` que escribe, D3 y D5) y aislamiento multitenant: son categorías de riesgo, y el
      tamaño no entra en la clasificación. Si la clasificación real diera Medium, registrar por qué
      con evidencia; no bajar de tier por conveniencia.
- [ ] 8.6 Correcciones **dentro de la misma transacción**, por unidades de trabajo atómicas, cada una
      con evidencia de test enfocado y mutación donde la mutación tenga sentido. Después, **un**
      validador acotado del fix delta (`approve` | `escalate`).
- [ ] 8.7 Commits **por unidad de trabajo** (U0, U1, U2, U3, U4, U5, U6, U7), en el orden de este
      documento, y sólo ahora. Conventional commits, sin atribución de IA.

---

## Trampas que una suite verde NO atrapa — y qué prueba cada guard

| # | Trampa | Qué la vuelve invisible | Qué hace el test | ¿Distingue las dos implementaciones? |
|---|---|---|---|---|
| 1 | **Ventana del detalle** (`ASC LIMIT` vs `DESC LIMIT` + invertir) | Con menos turnos que `limit`, las dos formas devuelven lo mismo. El escenario preexistente siembra 3 turnos con `limit` default 50: guard vacío por construcción | `?limit=2` sobre 3 turnos exige los turnos 2 y 3 (tarea 5.8a) | **Sí.** `ASC LIMIT 2` devuelve 1 y 2 y falla. Mutación en 4.8 |
| 2 | **`message_count` por subconsulta correlacionada** vs `LEFT JOIN … GROUP BY` | Los dos devuelven el **mismo resultado**; sólo difiere el plan. Con 3 filas de fixture son igual de rápidos | (a) guard textual sobre `_LIST_CONVERSATIONS_SQL`: sin `GROUP BY`, con subconsulta correlacionada; (b) `EXPLAIN` con `SET LOCAL enable_seqscan = off` y ≥200 filas + `ANALYZE`, exigiendo `Index Scan` sobre `ix_conversations_owner_activity` y **ningún** nodo de agregación previo al `LIMIT` | **No por resultado — se declara.** Ninguna aserción sobre filas devueltas puede distinguirlas: son equivalentes en salida. (a) es un guard de forma, no de rendimiento; (b) es la única aserción que ve el plan, y sólo con las dos condiciones de fixture. Sin ellas, un plan de 3 filas no prueba nada y el test sería vacuo |
| 3 | **El agregado del `INSERT ... SELECT`** | Sin `COALESCE(MAX(m.turn_index) + 1, 0)`, un `SELECT` sin filas convierte el `INSERT` en **no-op silencioso**: HTTP 200, `message_id` vacío, ningún turno persistido | `test_insert_message_into_brand_new_conversation_persists_turn_zero` + la aserción de 4.3 (`insert_message` levanta si `RETURNING` no dio fila) | **Sí, y con mutación.** Retirar el agregado ⇒ 0 filas ⇒ falla ruidoso. Es la peor modalidad de falla del cambio y la única con guard doble (SQL + aserción del adaptador) |

## Correcciones de premisas — verificadas contra el árbol, no asumidas

| # | Premisa recibida | Qué dice el árbol | Consecuencia para las tareas |
|---|---|---|---|
| 1 | Aritmética del diseño podría no cerrar (un lote anterior shippeó "6 aterrizan, los otros 7" con 7 en su propia tabla) | **Cierra.** `2+4+2+0+2+6+1+0 = 17` crear y `0+1+0+3+0+1+3+0 = 8` modificar, verificado fila por fila contra §Cambios de archivos | Se toma el split del diseño tal cual. Sin ledger nuevo |
| 2 | "No existe fixture de event-listener de SQLAlchemy en `tests/` hoy" | **Parcialmente falso.** No hay fixture **compartida**, pero sí **tres precedentes inline** de `before_cursor_execute`: `test_guc_runtime_wiring.py:290-352` y `:492-590`, `test_reingestion.py:777-779`, `test_source_repository.py:701-724` | **Decisión: no se crea fixture compartida** (mantiene el ledger en 17/8). Se copia el listener inline en los dos archivos que lo necesitan (5.8 y 6.7). Además, para `test_empty_sub_claim_returns_403_before_opening_transaction` la **aserción primaria es un spy del session factory** (tarea 3.3): es unitaria, no se auto-saltea y prueba literalmente *before opening transaction*; el spy de statements queda como corroboración de integración |
| 3 | `conversation-persistence` afirma que "`QueryRequest.question` ya está validada como no vacía" | **Falso.** `api/schemas/query.py:54` declara `question: str` **sin** `min_length` y sin `field_validator`/`model_validator` en el módulo | El fallback de título de la Decisión 11 es **load-bearing**, no defensivo: la pregunta en blanco es alcanzable hoy. Se agrega `test_title_from_blank_question_falls_back_to_constant` (5.1). **No** se agrega `min_length` a `question`: sería cambiar el contrato de un endpoint vivo (422 donde hoy hay 200), fuera de alcance por decisión del diseño |
| 4 | Numeración de turnos | `api-endpoints` fija `turn_index` 0 y 1 para dos turnos (consistente con `COALESCE(MAX+1, 0)`), pero el escenario de ventana de `conversation-endpoints` numera 1, 2, 3 | La siembra de 5.8a MUST fijar `turn_index` 1/2/3 por SQL directo o afirmar "los dos últimos de los tres sembrados". Mezclar las dos numeraciones vuelve ambiguo el escenario más importante de la fase |

## Inconsistencias spec↔design detectadas — resueltas para planificar, señaladas para apply/verify

| # | Conflicto | Resolución adoptada | Por qué |
|---|---|---|---|
| 1 | `dos-tablas-con-rls-de-dos-ejes-en-la-misma-migracion` cita la receta con `GRANT SELECT, INSERT, UPDATE, DELETE`; el desvío C del diseño retira `DELETE`, y la tabla de testing del diseño incluye "`mobeats_app` no puede `DELETE` una conversación" | **Gana el diseño: `GRANT SELECT, INSERT, UPDATE`, sin `DELETE`** (tarea 2.5) | El borrado está Out of Scope en la propuesta con una decisión de producto abierta (soft vs. hard). Otorgar `DELETE` habilitaría una capacidad que **ningún** requirement pide, y que Postgres rechace el statement es más fuerte que una convención (precedente exacto `test_reconciler_role_policy.py:293-300`). **Al archivar, esa frase del spec necesita una corrección de una línea** — se señala acá para que `sdd-apply`/`sdd-verify` no lo reabran como descubrimiento tardío |
| 2 | La propuesta lista `application/use_cases/query_knowledge.py` como **Modified**; el diseño (desvío A) lo declara **sin cambios** | **Gana el diseño** (tarea 6.8 lo verifica explícitamente) | El diseño ya declara que su inventario reemplaza el de la propuesta, y la secuencia de la Decisión 2 sólo la puede ejecutar quien es dueño de la transacción |
| 3 | La propuesta pide índice `(conversation_id, turn_index)` en la hija; el diseño (desvío B) no lo crea | **Gana el diseño**: `UNIQUE (conversation_id, turn_index)` ya materializa ese índice | Un segundo índice sobre las mismas columnas es peso muerto en cada `INSERT` |

## Mapa de cobertura requirement → tarea → archivo

**23 requirements** (13 `conversation-persistence` + 8 `conversation-endpoints` + 1 `api-endpoints`
MODIFIED + 1 `query-answering` MODIFIED). Un requirement sin tarea aparece con `—`, no ausente.

| Capacidad | Requirement | Tarea | Archivo principal |
|---|---|---|---|
| persistence | `alembic-un-solo-head-verificado-por-test` | 0.1–0.4 | `tests/unit/test_alembic_single_head.py`, `tests/fixtures/alembic_two_heads/` |
| persistence | `conversation-id-value-object-mismo-molde-que-los-cinco-existentes` | 1.1–1.2 | `domain/value_objects/ids.py` |
| persistence | `entidades-conversation-frozen-y-puras` | 1.1, 1.3, 1.5 | `domain/entities/conversation.py` |
| persistence | `puerto-de-conversacion-corre-dentro-de-transaccion-ajena` | 0.3, 1.4–1.7, 4.1–4.2 | `ports/conversation_repository_port.py`, `conversation_repository.py` |
| persistence | `proyecciones-frozen-angostas-sin-exponer-identidad-ni-transcripcion` | 1.4, 1.6 | `ports/conversation_repository_port.py` |
| persistence | `dos-tablas-con-rls-de-dos-ejes-en-la-misma-migracion` | 2.2–2.3, 2.5 | `versions/20260820_0001_f7a8b9c0d1e2_create_conversations.py` |
| persistence | `aislamiento-por-organizacion-y-por-persona-verificado-por-comportamiento` | 4.4, 4.10 | `tests/integration/test_conversation_persistence_rls.py` |
| persistence | `fk-compuesta-de-tres-columnas-cierra-los-dos-ejes` | 2.2, 4.5 | migración + `test_conversation_persistence_rls.py` |
| persistence | `guc-app-current-user-sub-aterriza-con-politica-que-lo-consume` | 3.1–3.2, 3.6, 4.5 | `infrastructure/persistence/postgres/tenant_guc.py` |
| persistence | `updated-at-por-trigger-mas-touch-explicito-del-padre` | 2.2–2.3, 4.6, 6.3, 6.7 | migración + `conversation_repository.py` + `api/routers/query.py` |
| persistence | `turno-persistido-conserva-los-dos-campos-de-confianza-y-admite-respuesta-nula` | 4.6, 6.2 | `conversation_repository.py`, `api/schemas/query.py` |
| persistence | `titulo-derivado-de-la-primera-pregunta-truncado-sin-llm` | 5.1–5.2 | `application/services/conversation_title.py` |
| persistence | `reversibilidad-de-la-migracion-a-revision-explicita-con-perdida-declarada` | 2.1, 2.4, 7.1 | `tests/integration/test_conversations_migration.py` |
| endpoints | `rutas-de-conversacion-anidadas-bajo-projects` | 5.3, 5.5–5.6, 5.9 | `api/routers/conversations.py`, `api/main.py` |
| endpoints | `guarda-de-sub-vacio-en-el-borde-antes-de-abrir-la-transaccion` | 3.3–3.4, 5.8 | `api/dependencies/rbac.py` |
| endpoints | `listado-de-conversaciones-propias-por-proyecto-ordenado-por-actividad` | 4.9, 5.3–5.5, 5.7 | `api/routers/conversations.py`, `conversation_repository.py` |
| endpoints | `detalle-de-conversacion-con-turnos-acotados-por-limit` | 4.8, 5.7, **5.8a** | `conversation_repository.py`, `api/routers/conversations.py` |
| endpoints | `renombrado-autoriza-con-action-read-desvio-declarado` | 5.3–5.5, 5.7, **5.8b** | `api/routers/conversations.py` |
| endpoints | `conversacion-invisible-por-rls-responde-404-no-403` | 5.5, 5.7, 6.6 | `api/routers/conversations.py`, `api/routers/query.py` |
| endpoints | `esquemas-de-conversacion-no-exponen-owner-sub-ni-org-id` | 5.3–5.4 | `api/schemas/conversations.py` |
| endpoints | `handlers-de-conversacion-setean-el-guc-antes-de-cualquier-sql-de-negocio` | 5.3, 5.5 | `api/routers/conversations.py` |
| api-endpoints | `post-query` (MODIFIED) | 6.1–6.6 | `api/schemas/query.py`, `api/routers/query.py` |
| query-answering | `router-composition-root-set-tenant-guc-antes-de-retrieval` (MODIFIED) | 6.3–6.8 | `api/routers/query.py` |

**Cobertura: 23/23 requirements con ≥1 tarea y archivo concreto. Sin gaps.** Los 25 escenarios de
`conversation-endpoints` quedan cubiertos por 5.3, 5.7, 5.8 y 3.3–3.4; los dos escenarios agregados
por el orquestador después de la fase de spec son **5.8a** y **5.8b**, con tarea propia y mutación
propia.

## Verificación no automatizable — y qué se checkea en su lugar

- **La duración real del lock del padre y la ausencia de XID durante la generación** (Decisión 1):
  ninguna aserción de test observa `pg_stat_activity` de forma determinista en una suite. Lo que sí
  se verifica es el **orden de statements** (6.7): el `UPDATE` es el último statement de negocio.
  El resto es razonamiento de diseño registrado, no test — no se finge lo contrario.
- **El plan del `message_count`** (trampa 2): un plan de PostgreSQL sobre 3 filas no distingue las
  dos formas. Se checkea con el guard textual y, opcionalmente, con `EXPLAIN` bajo
  `enable_seqscan = off` y ≥200 filas. Declarado como guard de forma, no prueba de rendimiento.
- **Que el `downgrade` no pierda dato que importa**: la pérdida es el comportamiento **declarado**
  (Q3). El test la fija (`test_conversation_downgrade_loses_persisted_rows_by_design`); el respaldo
  real es un `pg_dump -t` operativo previo al rollback, que es procedimiento, no código.
- **Fidelidad del receipt de revisión**: el contenido del target lo determina `review-start`. La
  única verificación previa posible es la inspección del manifiesto de 8.3 contra
  `git status --porcelain`. Si `review-start` reporta `intended_untracked: []`, el lineage está
  quemado y hay que abrir uno nuevo — no se corrige editando.
