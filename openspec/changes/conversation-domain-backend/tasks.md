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

- [x] 0.1 **RED por mutación sobre el árbol REAL** (así el RED falla por su razón declarada y no por
      un símbolo ausente): crear temporalmente `versions/_tmp_second_head.py` con
      `down_revision = "e6f7a8b9c0d1"`; escribir `tests/unit/test_alembic_single_head.py` con
      `test_alembic_has_exactly_one_head` resolviendo los heads con `ScriptDirectory` sobre
      `src/mobeats_kb/infrastructure/persistence/postgres`, y **la ruta construida desde
      `pathlib.Path(__file__)`, nunca desde el CWD** (`script_location` en `alembic.ini:11` es
      relativo: resolverlo desde el CWD hace que el test pase o falle según desde dónde se invoque
      `pytest`). Confirmar que falla y que el mensaje **enumera los dos identificadores de
      revisión**, no sólo su cantidad. Borrar el archivo temporal ⇒ GREEN. Registrar los dos
      mensajes reales.
- [x] 0.2 Crear `tests/fixtures/alembic_two_heads/` — dos revisiones con el mismo `down_revision` —
      y `test_alembic_single_head_guard_reports_the_offending_revisions`, que corre el **mismo
      helper** contra ese árbol y afirma 2 heads con sus ids en el mensaje. Sin este test, un helper
      que devuelva siempre 1 pasa para siempre (Decisión 12, gotcha 2).
- [x] 0.3 Agregar a `tests/unit/test_alembic_single_head.py` el test
      `test_alembic_env_target_metadata_stays_none` (escenario "no se agregan modelos declarativos"
      de `puerto-de-conversacion-corre-dentro-de-transaccion-ajena`). Vive acá **y no en la suite de
      integración** a propósito: es una aserción de configuración de Alembic, sin base, y en
      integración se auto-saltearía — un guard salteable no protege nada. No agrega archivo al
      ledger.
- [x] 0.4 `uv run pytest -v tests/unit/test_alembic_single_head.py` en verde (3 tests, unitarios,
      sin contenedor). `uv run ruff check . && uv run ruff format --check . && uv run mypy src`.

| Tarea | RED | Razón declarada del RED (por qué falla) | Mutación / prueba de que el guard carga peso | Mensaje real (lo completa apply) |
|---|---|---|---|---|
| 0.1 | `test_alembic_has_exactly_one_head` | Hay **dos** heads en el árbol real por el archivo temporal, y el mensaje debe nombrar los dos | El archivo temporal ES la mutación; se borra y el test vuelve a verde | **RED real:** `AssertionError: Expected exactly ONE Alembic head under ...postgres, found 2: deadbeef0001, e6f7a8b9c0d1.` **GREEN:** `3 passed in 0.38s`. **Corrección de la receta:** con `down_revision = "e6f7a8b9c0d1"` el árbol queda LINEAL (1 head) y el test pasa — se usó `d5e6f7a8b9c0`, ver §Hallazgos de apply |
| 0.2 | `test_alembic_single_head_guard_reports_the_offending_revisions` | El helper devuelve 2 sobre un árbol bifurcado de fixture | Un helper que devolviera siempre 1 falla este test | **Mutación corrida:** `resolve_alembic_heads` reemplazado por `return ("only-one-head",)` ⇒ `AssertionError: the fixture tree must report exactly its two forked heads, got ('only-one-head',)`. Restaurado ⇒ verde |
| 0.3 | `test_alembic_env_target_metadata_stays_none` | `target_metadata` deja de ser `None` si alguien agrega el primer modelo declarativo | Setear `target_metadata = MetaData()` temporalmente en `env.py` ⇒ falla | **Mutación corrida:** `AssertionError: target_metadata in ...env.py MUST stay literally None (found Call(func=Name(id='MetaData', args=[], keywords=[])))`. Restaurado ⇒ verde |

## Fase 1 (U1): dominio — `ConversationId`, entidades, puerto y proyecciones

- [x] 1.1 RED en `tests/unit/test_conversation_entity.py` (precedente `test_source_entity.py`):
      `test_conversation_id_generate_returns_uuid4_string`,
      `test_conversation_id_rejects_empty_value`, `test_conversation_entities_are_frozen`.
- [x] 1.2 GREEN: `+ ConversationId` en `domain/value_objects/ids.py` — mismo molde que los otros
      cinco (frozen, `value: str`, guarda de no-vacío en `__post_init__`, `generate()` con
      `uuid.uuid4()`, `__str__` → `value`). **No** se usa `UserId` ni se crea un VO para
      `owner_sub` (Decisión 7): `owner_sub` es un *subject* OIDC opaco que nunca acuñamos nosotros.
- [x] 1.3 GREEN: crear `domain/entities/conversation.py` con `Conversation` y `ConversationMessage`,
      `@dataclass(frozen=True)`, sólo stdlib, ids como VO tipados, `owner_sub: str` pelado, campos
      con default AL FINAL y con su razón en el docstring. `created_at`/`updated_at` existen en la
      entidad y **no** se persisten desde el caller.
- [x] 1.4 RED en `tests/unit/test_conversation_repository_port.py` (precedente
      `test_retrieval_port.py`), aserciones **por nombre de campo** sobre `dataclasses.fields`:
      `test_conversation_list_item_exposes_only_id_title_updated_at_message_count`,
      `test_conversation_projections_never_expose_owner_sub_or_org_id`,
      `test_conversation_projections_are_frozen`.
- [x] 1.5 RED en el mismo archivo, con la técnica del precedente
      `test_lint_imports_retriever_does_not_import_infrastructure`
      (`tests/unit/rag/test_retriever_node.py:250` — inspección de **líneas de import** del fuente,
      no subproceso): `test_lint_imports_conversation_domain_stays_pure` y
      `test_lint_imports_conversation_port_types_connection_under_type_checking` (ningún símbolo de
      `sqlalchemy` en una línea de import fuera del bloque `if TYPE_CHECKING:`).
- [x] 1.6 GREEN: crear `ports/conversation_repository_port.py` — `abc.ABC`, 7 métodos async
      (`find_own`, `insert_conversation`, `insert_message`, `touch`, `list_own`, `get_own_detail`,
      `rename`), 5 proyecciones frozen (`ConversationRef`, `InsertedMessageRef`,
      `ConversationSummary`, `ConversationTurn`, `ConversationDetail`) y
      `ConversationTurnConflictError`. **`AsyncConnection` y las entidades importados SÓLO bajo
      `TYPE_CHECKING`: tiparlos afuera rompe `uv run lint-imports`** por el contrato de pureza de
      `ports/` (`apps/backend/pyproject.toml:227-313`) — es el gate que rompe primero y rompe el
      build, no un test. Contrato de ciclo de vida repetido en el docstring de **cada** método
      (corre dentro de una transacción ya abierta con los GUCs ya seteados; el caller es dueño del
      ciclo de vida; nunca commitea, nunca hace rollback, nunca setea el GUC).
- [x] 1.7 Mutación obligatoria de 1.5/1.6: mover `from sqlalchemy.ext.asyncio import AsyncConnection`
      fuera de `TYPE_CHECKING`, confirmar que **falla el test Y falla `uv run lint-imports`**,
      restaurar. Registrar los dos mensajes.
- [x] 1.8 `uv run pytest -v tests/unit/test_conversation_entity.py tests/unit/test_conversation_repository_port.py`
      + los cuatro gates estáticos en verde.

| Tarea | RED | Razón declarada del RED | Mutación | Mensaje real (apply) |
|---|---|---|---|---|
| 1.1 | `test_conversation_id_rejects_empty_value` | `ConversationId("")` no levanta el error de valor vacío del módulo | — (guarda de construcción) | **RED 1 (símbolo ausente):** `ModuleNotFoundError: No module named 'mobeats_kb.domain.entities.conversation'`. **RED 2 (razón declarada):** con los VO ya creados pero SIN `__post_init__` ⇒ `Failed: DID NOT RAISE <class 'ValueError'>`. **GREEN:** `8 passed in 0.07s` |
| 1.4 | `test_conversation_projections_never_expose_owner_sub_or_org_id` | Una proyección declara `owner_sub`/`org_id` | Agregar `owner_sub: str` a `ConversationSummary` ⇒ falla | **RED:** `ModuleNotFoundError: No module named 'mobeats_kb.ports.conversation_repository_port'`. **Mutación corrida:** `AssertionError: ConversationSummary exposes ['owner_sub'] — an IdP subject identifies a real person across systems...` (3 failed / 9 passed). Restaurado ⇒ `12 passed` |
| 1.5 | `test_lint_imports_conversation_port_types_connection_under_type_checking` | `sqlalchemy` aparece en una línea de import de nivel de módulo | Tarea 1.7 (mutación real + `lint-imports`) | **Mutación A (import en runtime):** test ⇒ `AssertionError: conversation_repository_port.py:58 imports sqlalchemy — this breaks uv run lint-imports...`; gate ⇒ `mobeats_kb.ports is not allowed to import sqlalchemy: -> sqlalchemy (l.58)`. **Mutación B / hallazgo:** con el import BAJO `TYPE_CHECKING` el gate TAMBIÉN rompe (`l.61`) — import-linter 2.11/grimp 3.14 analizan los imports de `TYPE_CHECKING`. Forma final: el puerto no nombra `AsyncConnection`. **Gate final:** `Contracts: 3 kept, 0 broken` |

## Fase 2 (U2): migración `f7a8b9c0d1e2` — antes de todo lo que lea o escriba las tablas

Depende de Fase 0. Nada de las fases 3-6 puede correr antes de esta.

- [x] 2.1 RED en `tests/integration/test_conversations_migration.py` (precedente
      `test_vector_persistence.py:348`, baja explícita en `:385`, vuelta a head en `:435`):
      `test_conversation_migration_downgrade_removes_everything_and_upgrade_restores` y
      `test_conversation_downgrade_loses_persisted_rows_by_design`. El target del downgrade es la
      revisión **EXPLÍCITA** `e6f7a8b9c0d1`, **nunca `-1`** (un `-1` significa "revertí lo que sea
      el head ahora" y falla apuntando a nada el día que aterriza cualquier migración ajena).
- [x] 2.2 RED en el mismo archivo, aserciones de catálogo:
      `test_rls_enabled_and_forced_on_conversation_tables`,
      `test_conversation_policies_reference_both_gucs_with_nullif`,
      `test_conversation_messages_policy_includes_owner_sub_term`,
      `test_conversations_activity_index_covers_org_owner_project_updated_at`,
      `test_conversation_updated_at_trigger_is_depth_guarded`,
      `test_conversation_messages_composite_fk_has_three_columns`.
- [x] 2.3 GREEN: crear
      `versions/20260820_0001_f7a8b9c0d1e2_create_conversations.py` con `revision = "f7a8b9c0d1e2"`,
      `down_revision = "e6f7a8b9c0d1"`, plantilla `postgres/script.py.mako`, **todo
      `op.execute("""…""")`, sin autogenerate**. `upgrade()` en el orden de la Decisión 10: dos
      `CREATE TABLE` → `CREATE INDEX ix_conversations_owner_activity` → función
      `conversations_touch_updated_at()` + trigger `conversations_set_updated_at BEFORE UPDATE …
      FOR EACH ROW WHEN (pg_trigger_depth() = 0)` → `GRANT` → `ENABLE` **y** `FORCE ROW LEVEL
      SECURITY` en las dos → una política `FOR ALL` por tabla con `USING` y `WITH CHECK`
      **idénticos** y `NULLIF(current_setting(..., true), '')` en los dos ejes.
- [x] 2.4 GREEN: `downgrade()` en orden inverso — políticas (hija, después padre) → trigger →
      función → `DROP INDEX ix_conversations_owner_activity` (redundante frente al `DROP TABLE` y
      conservado a propósito, igual que `20260605_0001`, para que el orden inverso se lea) →
      `DROP TABLE conversation_messages` → `DROP TABLE conversations`. **Sin volcado a CSV**
      (desvío D): la pérdida se acepta y se declara; el mecanismo honesto es un
      `pg_dump -t conversations -t conversation_messages` operativo previo.
- [x] 2.5 RED+GREEN de grants: `test_conversation_delete_is_denied_by_grants` (precedente
      `tests/integration/test_reconciler_role_policy.py:293-300`, `test_cannot_delete_or_insert`).
      **`GRANT SELECT, INSERT, UPDATE` sin `DELETE`** — ver §Inconsistencias, fila 1: el texto de la
      spec cita la receta con `DELETE` y el diseño lo retira con razón; se resuelve por el diseño.
- [x] 2.6 **CUMPLIDA (corrida 4).** Verificación con el gate ON, y sin levantar el compose porque
      `testcontainers` publica en un puerto efímero:
      `KB_REQUIRE_INTEGRATION=1 uv run pytest -v --no-cov tests/integration/test_conversations_migration.py`
      (corrido junto con los otros dos archivos de integración del cambio) ⇒ **12 passed, cero
      skips**, `format_skip_summary` sin imprimir. Son los doce tests que la corrida 2 midió con 0%
      de cobertura y "sin correr ni una vez".

| Tarea | RED | Razón declarada del RED | Mutación | Mensaje real (apply) |
|---|---|---|---|---|
| 2.1 | `test_conversation_migration_downgrade_removes_everything_and_upgrade_restores` | Las tablas/políticas/trigger/función no existen todavía (o `downgrade` deja residuo) | Quitar el `DROP` de la función en `downgrade()` ⇒ falla nombrando `conversations_touch_updated_at` | **CORRIDA 4 — EJECUTADO Y VERDE** dentro de `12 passed, cero skips`. El test corre el CLI real por subproceso (`_run_alembic` ⇒ `python -m alembic downgrade e6f7a8b9c0d1` y después `upgrade head`) y verifica exactamente el residuo que dejaría un `downgrade` que sólo dropea tablas: la función `conversations_touch_updated_at` y el índice `ix_conversations_owner_activity` incluidos, más que al volver la revisión estampada sea `f7a8b9c0d1e2` y no "algún head". **Mutación NO corrida** (quitar el `DROP` de la función en `downgrade()`): el test la distingue con una aserción explícita sobre `pg_proc`, pero nadie la vio fallar. Queda declarado en vez de maquillado |
| 2.2 | `test_conversation_messages_policy_includes_owner_sub_term` | La política de la hija no nombra `owner_sub` | Quitar el término `owner_sub` de la política hija ⇒ falla (es el mismo defecto que 4.4 detecta por comportamiento) | **CORRIDA 4 — EJECUTADO Y VERDE** (`12 passed`) **y MUTACIÓN CORRIDA:** borrada la línea del eje de persona de `_TWO_AXIS_PREDICATE` ⇒ **2 failed, 10 passed**, y los dos que fallan son los guards de catálogo: `AssertionError: the child policy's USING must constrain owner_sub, not just org_id: (org_id = (NULLIF(current_setting('app.current_org_id'::text, true), ''::text))::uuid)` y `AssertionError: tenant_owner_isolation_conversations USING must reference app.current_user_sub: ...`. Restaurado, `md5sum -c` OK. Es la misma mutación que en la fase 4 produce `6 failed` por comportamiento: acá se ve el catálogo, allá el efecto |
| 2.2 | `test_conversation_updated_at_trigger_is_depth_guarded` | Falta la cláusula `WHEN (pg_trigger_depth() = 0)` | Crear el trigger sin `WHEN` ⇒ falla | **CORRIDA 4 — EJECUTADO Y VERDE** dentro de `12 passed`. **Mutación NO corrida, con razón declarada:** crear el trigger sin `WHEN (pg_trigger_depth() = 0)` no falla sólo este test — el `BEFORE UPDATE` que escribe `updated_at` se re-dispara y arrastra al resto del archivo con errores de recursión, así que el fallo no sería atribuible a la aserción. Sigue en pie el sustituto ya ejecutado (el render offline emite `WHEN (pg_trigger_depth() = 0)`) más esta aserción de catálogo; y la mutación quirúrgica del trigger que SÍ se corrió es la de 5.8b, que lo suprime sólo para el renombrado |
| 2.5 | `test_conversation_delete_is_denied_by_grants` | `mobeats_app` puede borrar si el `GRANT` incluyó `DELETE` | Agregar `DELETE` al `GRANT` ⇒ falla | **CORRIDA 4 — EJECUTADO Y VERDE** (`12 passed`) **y MUTACIÓN CORRIDA:** `GRANT SELECT, INSERT, UPDATE` → `GRANT SELECT, INSERT, UPDATE, DELETE` en las dos tablas ⇒ **2 failed, 10 passed**, y los dos son guards del desvío C: `Failed: DID NOT RAISE <class 'Exception'>` (el `DELETE` funcionó) y `AssertionError: mobeats_app must NOT hold DELETE on conversations (design deviation C)`. O sea el privilegio está cubierto por partida doble y no por un solo test. Restaurado, `md5sum -c` OK |

## Hallazgos de apply (fases 0-2)

Tres correcciones a insumos de planificación, encontradas al ejecutar y no al leer. Se registran acá
porque cambian instrucciones concretas de este mismo documento y del diseño.

**H1 — La receta del RED de la tarea 0.1 no produce dos heads.** El texto pide un archivo temporal
con `down_revision = "e6f7a8b9c0d1"`. Eso NO bifurca la cadena: `e6f7a8b9c0d1` es el head actual y
no tiene hijos, así que un hijo nuevo la EXTIENDE de forma lineal y `get_heads()` devuelve uno solo
— el test pasa y el RED es falso. Verificado: con esa receta, `3 passed`. Un fork exige un
`down_revision` que otra revisión ya reclame; se usó `d5e6f7a8b9c0` (el padre de `e6f7a8b9c0d1`) y
recién ahí apareció el RED con los dos ids. Dato adicional: el prefijo `_` del nombre de archivo es
irrelevante — el filtro de Alembic es
`_only_source_rev_file = re.compile(r"(?!\.\#|__init__)(.*\.py)$")`, así que `_tmp_second_head.py`
SÍ se carga.

**H2 — `TYPE_CHECKING` no salva a `ports/` de import-linter; el diseño asume que sí.** El diseño
(Decisión 8) y el requirement `puerto-de-conversacion-corre-dentro-de-transaccion-ajena` piden
importar `AsyncConnection` **bajo `TYPE_CHECKING`** *y*, en el mismo requirement, que
`uv run lint-imports` dé exit 0. Las dos cosas no pueden ser verdad a la vez: medido con el import
bajo `TYPE_CHECKING`, el gate rompe igual —
`mobeats_kb.ports is not allowed to import sqlalchemy: -> sqlalchemy (l.61)`. import-linter 2.11 /
grimp 3.14 recogen los imports de `TYPE_CHECKING` como cualquier otro, y el escape
(`exclude_type_checking_imports`) es un interruptor único para toda la sesión, `False` por defecto,
que relajaría los tres contratos del paquete entero. **Resolución tomada: se cumple la aceptación
(gate en verde) y se descarta el mecanismo.** El puerto no nombra `AsyncConnection` en ningún lado —
igual que `SourceRepositoryPort`, que tampoco declara constructor ni tipo de infraestructura — y el
tipo de la conexión queda para el adaptador de la Fase 4, que es la capa habilitada a importar el
SDK. El test `test_lint_imports_conversation_port_types_connection_under_type_checking` conserva su
nombre (es el id de verificación de la spec) y afirma el invariante real: `sqlalchemy` no aparece en
NINGÚN import del puerto. **`sdd-verify` debe leer el escenario del spec contra este hallazgo, no
contra la letra.**

**H3 — Faltaba un tipo para el id del turno.** Ni el diseño ni la tarea 1.2 dicen de qué tipo es
`ConversationMessage.id`; 1.2 sólo agrega `ConversationId`. Las tres salidas eran: (a) tipar el id
del turno con `ConversationId` — conflaciona dos espacios de ids que viajan juntos en el mismo
INSERT; (b) `str` pelado — contradice "ids como VO tipados" de 1.3 y rompe la paridad con
`Chunk.id: ChunkId`, que es la regla de todas las entidades del repo; (c) agregar
`ConversationMessageId` al mismo `ids.py` ya inventariado. **Se tomó (c)**: aditivo, sin archivos
nuevos en el ledger, mismo molde que los otros. Queda cubierto por
`test_conversation_message_id_follows_the_same_mould`.

### Verificación parcial que SÍ fue posible sin Postgres

`alembic upgrade e6f7a8b9c0d1:f7a8b9c0d1e2 --sql` y su inverso (modo offline, sin conexión)
renderizan la migración completa. Prueba el import del módulo, el encadenamiento de revisiones y el
ORDEN de statements; **no** prueba que PostgreSQL acepte el DDL ni que las políticas filtren. Orden
emitido, verificado uno a uno: `CREATE TABLE conversations` → `CREATE TABLE conversation_messages`
→ `CREATE INDEX ix_conversations_owner_activity` → `CREATE OR REPLACE FUNCTION
conversations_touch_updated_at()` → `CREATE TRIGGER conversations_set_updated_at ... WHEN
(pg_trigger_depth() = 0)` → los dos `GRANT SELECT, INSERT, UPDATE` (sin `DELETE`) → `ENABLE` y
`FORCE ROW LEVEL SECURITY` en las dos → las dos políticas `FOR ALL` con `USING` y `WITH CHECK`
idénticos y `NULLIF(current_setting(..., true), '')` en los dos ejes. El `downgrade` emite:
política hija → política padre → trigger → función → `DROP INDEX` → `DROP TABLE
conversation_messages` → `DROP TABLE conversations`.

---

## Fase 3 (U3): tercer GUC + guarda de `sub` vacío en el borde

- [x] 3.1 RED unitario (spy de conexión) en `tests/unit/test_require_dependency.py`:
      `test_set_tenant_guc_sets_current_user_sub_as_set_local` — `set_tenant_guc` ejecuta **tres**
      statements y el tercero lleva `claims.sub` **bindeado**, con `set_config(..., true)`
      (semántica `SET LOCAL`), nunca un `SET` global ni interpolación de string.
- [x] 3.2 GREEN: en `tenant_guc.py`, `_SET_USER_SUB = text("SELECT set_config('app.current_user_sub', :sub, true)")`
      y una ejecución más. **La firma no cambia** (`Claims.sub` ya existe en `ports/auth_port.py:18`
      y ya llega a todos los callers): cero cambios en
      `api/routers/{query,sources,generate,validate,projects}.py` y cero en
      `infrastructure/workers/ingest.py`. Consecuencia declarada: las transacciones del worker
      setean `app.current_user_sub = 'worker'` — inocuo (ninguna política de `sources`/`chunks`
      consume ese GUC y el worker nunca toca las tablas de conversación) y es la razón por la que la
      guarda de `sub` vacío **no** puede vivir dentro de `set_tenant_guc`.
- [x] 3.3 RED en `tests/unit/test_require_dependency.py`:
      `test_empty_sub_claim_returns_403_before_opening_transaction`. **Aserción primaria elegida —
      spy del session factory, no spy de statements**: se inyecta un `sm` que levanta
      `AssertionError` si se invoca, de modo que el test prueba lo que su nombre declara
      (*before opening transaction*), es **unitario** y no se auto-saltea. La corroboración a nivel
      de conexión va en 5.8. Ver §Correcciones de premisas, fila 2.
- [x] 3.4 GREEN: en `api/dependencies/rbac.py`, dentro de `_dep` y **antes** de
      `rbac.authorize(...)`: `if not claims.sub: raise ForbiddenError(...)` ⇒ 403
      `application/problem+json`. Mismo trato que `_resolve_project_id` le da a `project_id=""`
      (`:69-83`). Una sola guarda cubre `/query`, las tres rutas de conversación y todo endpoint
      protegido futuro.
- [x] 3.5 Verificación de no-regresión: los únicos literales `sub=` en `apps/backend/src` son
      `infrastructure/workers/ingest.py:142,176`, los dos `"worker"`, y el worker no pasa por
      `require`. Confirmar por `grep` real, no por lectura del diseño.
- [x] 3.6 `uv run pytest -v tests/unit/test_require_dependency.py` +
      `KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_guc_runtime_wiring.py`
      (`test_user_sub_guc_does_not_leak_across_pooled_connections`, precedente
      `test_guc_does_not_leak_across_pooled_connections` citado en `tenant_guc.py:16-17`).

| Tarea | RED | Razón declarada del RED | Mutación | Mensaje real (apply) |
|---|---|---|---|---|
| 3.1 | `test_set_tenant_guc_sets_current_user_sub_as_set_local` | Sólo se ejecutan dos statements; ninguno nombra `app.current_user_sub` | Cambiar el tercer statement a `SET` global ⇒ falla | **RED real:** `AssertionError: set_tenant_guc MUST execute THREE statements (org_id, project_ids, user_sub); got 2: ["SELECT set_config('app.current_org_id', :org, true)", "SELECT set_config('app.current_project_ids', :pids, true)"]`. **GREEN:** `12 passed in 6.35s`. **Mutación CORRIDA:** `_SET_USER_SUB = text("SET app.current_user_sub = :sub")` ⇒ `AssertionError: the user_sub GUC MUST be set with set_config(..., true) — the SET LOCAL form. Got: 'SET app.current_user_sub = :sub'`. Restaurado ⇒ verde |
| 3.3 | `test_empty_sub_claim_returns_403_before_opening_transaction` | Con `sub=""` el handler abre la transacción (el `sm` espiado se invoca) en vez de 403 | Quitar la guarda de `_dep` ⇒ el spy se invoca y el test falla | **RED real:** `AssertionError: an empty 'sub' claim MUST be refused with 403, got 500: {"type":"about:blank","title":"Internal Server Error",...}` más `RuntimeError: the transaction MUST NOT have been opened` del spy. **GREEN:** `14 passed in 3.38s`. **Mutación ≡ RED:** la guarda ES el delta de producción completo de 3.4, así que el estado sin guarda es exactamente el RED observado; no se corrió dos veces la misma cosa |
| 3.6 | `test_user_sub_guc_does_not_leak_across_pooled_connections` | El GUC sobrevive al reset de `SET LOCAL` y la request siguiente hereda la identidad | Usar `set_config(..., false)` ⇒ falla | **CORRIDA 4 — EJECUTADO Y VERDE.** `uv run pytest -v --no-cov tests/unit/test_require_dependency.py` (en un lote de tres archivos unitarios) ⇒ **60 passed**, y `KB_REQUIRE_INTEGRATION=1 uv run pytest -v --no-cov tests/integration/test_guc_runtime_wiring.py` ⇒ **18 passed, cero skips**, con `test_user_sub_guc_does_not_leak_across_pooled_connections` PASSED. **Mutación CORRIDA:** `_SET_USER_SUB` reescrito a `set_config('app.current_user_sub', :sub, false)` (SET global en vez de SET LOCAL) ⇒ **1 failed, 17 passed** con `AssertionError: app.current_user_sub survived the transaction boundary: 'auth0|leak-probe-47f9...'. That is a global SET, not SET LOCAL, and it hands the next request the previous caller's identity.` Restaurado, `md5sum -c` OK. **El RED original nunca se observó; esta mutación es evidencia MÁS FUERTE que ese RED**: prueba que el test falla exactamente por el defecto que declara, no por ausencia de infraestructura |

## Fase 4 (U4): adaptador Postgres + integración de RLS de dos ejes

Depende de U1, U2 y U3. Es la fase donde viven las tres trampas de §Trampas.

- [x] 4.1 RED unitario en `tests/unit/test_conversation_repository_port.py` (conexión espiada):
      `test_conversation_repository_never_commits_or_rollbacks` y
      `test_conversation_repository_does_not_set_tenant_guc` (ningún statement ejecutado contiene
      `set_config` ni `SET LOCAL` de `app.current_*`).
- [x] 4.2 GREEN: crear `infrastructure/persistence/postgres/conversation_repository.py` con las 8
      constantes `sa.text(...)` a nivel de módulo (`_FIND_OWN_CONVERSATION_SQL`,
      `_INSERT_CONVERSATION_SQL`, `_INSERT_MESSAGE_SQL`, `_TOUCH_CONVERSATION_SQL`,
      `_LIST_CONVERSATIONS_SQL`, `_GET_CONVERSATION_SQL`, `_LIST_TURNS_SQL`,
      `_RENAME_CONVERSATION_SQL`), `AsyncConnection` sólo bajo `TYPE_CHECKING`,
      `RETURNING id::text` en todo lo que devuelve un id (corrección RISK-001: el id canónico se lee
      de la fila, no se reusa el string del caller), `CAST(:x AS jsonb)` con `json.dumps` para
      `sources`/`usage` (precedente `_REPOINT_MANUAL_PAYLOAD_SQL`), `project_id` en el `WHERE` como
      defensa en profundidad junto a RLS (precedente `soft_delete`), traducción del SQLSTATE de
      unicidad a `ConversationTurnConflictError`, y **cero** modelos declarativos.
- [x] 4.3 GREEN — **agregado por esta fase, con su razón**: `insert_message` MUST levantar si el
      `RETURNING` no produjo fila. El diseño nombra el no-op silencioso del `INSERT ... SELECT`
      (Decisión 3) pero no fija quién lo detecta; sin esta aserción, un `SELECT` sin filas
      devuelve `None` y el router emitiría `message_id` vacío con HTTP 200 — exactamente la peor
      modalidad de falla del cambio. La aserción convierte el no-op en fallo ruidoso. Es lo que hace
      **no vacío** el test de la trampa 3.
- [x] 4.4 RED de integración en `tests/integration/test_conversation_persistence_rls.py`
      (precedentes `test_chunks_persistence_rls.py`, `test_list_sources_rls.py`,
      `test_reconciler_role_policy.py`) — los cuatro negativos obligatorios:
      `test_conversations_rls_isolates_orgs`,
      `test_owner_a_cannot_read_owner_b_conversation_or_messages_same_org` (usa el
      `conversation_id` y el `message_id` **exactos** del dueño B: el caso "adivinar el id"),
      `test_insert_with_foreign_owner_sub_rejected_by_with_check`,
      `test_conversations_without_user_sub_guc_returns_zero_rows_not_error`,
      `test_conversations_with_empty_user_sub_guc_returns_zero_rows`.
- [x] 4.5 RED de integración, FK e integridad:
      `test_composite_fk_prevents_message_with_foreign_owner_sub`,
      `test_composite_fk_prevents_cross_tenant_message`,
      `test_duplicate_turn_index_rejected_by_unique_constraint`,
      `test_current_user_sub_guc_is_consumed_by_at_least_one_policy` (D7: el GUC no queda
      decorativo como `app.current_project_ids`).
- [x] 4.6 RED de integración, actividad y contenido:
      `test_conversation_update_advances_updated_at_via_trigger`,
      `test_message_insert_alone_does_not_advance_parent_updated_at`,
      `test_list_orders_by_activity_after_new_turn_on_older_conversation`,
      `test_persisted_turn_keeps_confidence_and_retrieval_agreement`,
      `test_persist_turn_with_null_answer_succeeds_and_is_readable`,
      `test_insert_conversation_returns_id_from_returning_clause`.
- [x] 4.7 **Trampa 3 — `turn_index` en el `INSERT ... SELECT`** (la peor del cambio):
      `test_insert_message_into_brand_new_conversation_persists_turn_zero`. El agregado
      `COALESCE(MAX(m.turn_index) + 1, 0)` es lo que hace que el `SELECT` devuelva **exactamente una
      fila** cuando el `WHERE` no matchea nada. **Mutación obligatoria**: retirar el agregado
      (dejando `SELECT :id, …, 0, … FROM conversation_messages m WHERE m.conversation_id = :cid`),
      confirmar que el `INSERT` es un **no-op** (0 filas, `RETURNING` vacío) y que el test falla por
      la aserción de 4.3 y no por otra cosa; restaurar. Registrar los dos mensajes.
- [x] 4.8 **Trampa 1 — ventana de turnos**: `_LIST_TURNS_SQL` es
      `… WHERE conversation_id = :cid [AND turn_index < :before] ORDER BY turn_index DESC
      LIMIT :limit` y el adaptador **invierte** la tupla antes de armar `ConversationDetail`, para
      cumplir el contrato del puerto (`turn_index ASC`) **y** devolver la página más reciente.
      **Mutación obligatoria**: cambiar a `ORDER BY turn_index ASC LIMIT :limit` sin invertir y
      confirmar que `test_detail_window_is_the_most_recent_turns_not_the_oldest` (Fase 5) falla
      devolviendo los turnos 1 y 2 en vez de 2 y 3; restaurar.
- [x] 4.9 **Trampa 2 — `message_count`**: `_LIST_CONVERSATIONS_SQL` calcula el conteo con una
      **subconsulta escalar correlacionada**, no con `LEFT JOIN ... GROUP BY`. Ver §Trampas fila 2
      para lo que el test **sí** puede y **no** puede distinguir: se aterrizan las dos aserciones
      posibles — `test_list_conversations_sql_counts_with_correlated_subquery_not_group_by`
      (guard textual sobre la constante: sin `GROUP BY`, con subconsulta correlacionada; mutación:
      reescribir a `LEFT JOIN … GROUP BY` ⇒ falla) y
      `test_list_conversations_plan_scans_activity_index_without_aggregate_node` (`EXPLAIN` con
      `SET LOCAL enable_seqscan = off` y ≥200 conversaciones sembradas + `ANALYZE`; sin esas dos
      condiciones el plan de 3 filas no distingue nada).
- [x] 4.10 Verificación con el gate ON:
      `KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_conversation_persistence_rls.py`.
      Registrar `N passed / 0 skipped`.

| Tarea | RED | Razón declarada del RED | Mutación | Mensaje real (apply) |
|---|---|---|---|---|
| 4.4 | `test_owner_a_cannot_read_owner_b_conversation_or_messages_same_org` | Dentro de la MISMA organización, A lee la fila de B con el id exacto | Quitar el término `owner_sub` de la política de la hija ⇒ el `SELECT` sobre `conversation_messages` devuelve 1 fila y el test falla | **CORRIDA 4 — EJECUTADO Y VERDE:** los cinco negativos corren dentro de `17 passed, cero skips` con el gate ON. **Mutación CORRIDA, la decisiva del cambio:** borrar la línea `AND owner_sub = NULLIF(current_setting('app.current_user_sub', true), '')` de `_TWO_AXIS_PREDICATE` retira el eje de persona de las CUATRO expresiones a la vez (USING y WITH CHECK en las dos tablas) porque el predicado se escribe una sola vez y se reusa ⇒ **6 failed, 11 passed**, con `AssertionError: owner A read owner B's conversation row inside the same organization: [('b3c1e2d7-...',)]. The conversations policy lost its owner_sub term.` Restaurado ⇒ **17 passed**, migración byte-idéntica por `diff -q`. **El RED original nunca se observó; la mutación es evidencia MÁS FUERTE**: prueba que el test falla por la pérdida del término y no por otra causa |
| 4.4 | `test_conversations_without_user_sub_guc_returns_zero_rows_not_error` | Sin el GUC, la consulta levanta excepción en vez de devolver 0 filas | Quitar `NULLIF` del término `owner_sub` ⇒ `owner_sub = ''` matchea una fila de dueño vacío | **CORRIDA 4 — EJECUTADO Y VERDE** (dentro de `17 passed`). **La mutación que esta fila predecía es VACUA, y eso está MEDIDO, no razonado (hallazgo H16):** quitar el `NULLIF` del eje `owner_sub` (`owner_sub = current_setting('app.current_user_sub', true)`) ⇒ **17 passed**, el test no lo distingue. Razón: `CHECK (owner_sub <> '')` hace inexpresable la fila de dueño vacío, y con el GUC ausente el comparando es NULL con `NULLIF` o sin él. Ese `NULLIF` es defensa en profundidad cuyo modo de falla es inalcanzable mientras el CHECK viva, que es exactamente lo que dice el docstring de la migración (líneas 37-42). La mitad falsable de este test (cero filas) sí quedó cubierta por la mutación del eje de persona de la fila anterior |
| 4.7 | `test_insert_message_into_brand_new_conversation_persists_turn_zero` | Sin el agregado, el `INSERT` es un no-op silencioso: 0 filas, `message_id` vacío | Retirar `COALESCE(MAX(...)+1, 0)`; la aserción de 4.3 falla ruidoso | **CORRIDA 4 — MUTACIÓN CORRIDA CONTRA POSTGRES REAL, con el test que esta tarea nombra.** Agregado reemplazado por el literal `0` en el `INSERT ... SELECT` ⇒ **6 failed, 11 passed**, y `test_insert_message_into_brand_new_conversation_persists_turn_zero` entre los que fallan, con la causa raíz que la tarea exige: `RuntimeError: INSERT INTO conversation_messages stored NO row for conversation 837594fd-... The source SELECT matched nothing, which means the COALESCE(MAX(m.turn_index) + 1, 0) aggregate is missing: without it an INSERT ... SELECT over a conversation with no turns yet yields zero rows and the insert is a silent no-op.` (`conversation_repository.py:373`, la aserción de 4.3). Restaurado, `md5sum -c` OK. La fase 6 ya había medido la misma mutación desde `/query` (`9 failed`); esta corrida la cierra con el test que 4.7 asigna |
| 4.8 | `test_detail_window_is_the_most_recent_turns_not_the_oldest` | `ASC LIMIT 2` sobre tres turnos devuelve 1 y 2 en vez de 2 y 3 | Cambiar el `ORDER BY` a `ASC` sin invertir ⇒ falla | **CORRIDA 4 — MUTACIÓN CORRIDA contra Postgres real.** `_LIST_TURNS_SQL:239` `ORDER BY turn_index DESC` → `ASC` ⇒ **2 failed**, con `assert [2, 1, 0] == [0, 1, 2]` y `AssertionError: ?limit=2 over turns [1, 2, 3] MUST return the two most recent, ascending: expected [2, 3], got [2, 1]. Returning [1, 2] means the page is ORDER BY turn_index ASC LIMIT and opens the conversation at its oldest turns.` Restaurado ⇒ `3 passed`. **Matiz sobre la predicción de esta fila:** la mutación dejó la inversión del adaptador en su lugar, así que la página observada es el conjunto `{1, 2}` en orden descendente (`[2, 1]`), no `[1, 2]`; el defecto es el mismo (la conversación se abre en sus turnos más viejos) y el mensaje del test lo explica solo |
| 4.9 | `test_list_conversations_sql_counts_with_correlated_subquery_not_group_by` | La constante contiene `GROUP BY` | Reescribir la constante a `LEFT JOIN … GROUP BY` ⇒ falla | **RED real (el módulo del adaptador no existía):** `ModuleNotFoundError: No module named 'mobeats_kb.infrastructure.persistence.postgres.conversation_repository'`. **GREEN:** `21 passed`. **Mutación CORRIDA:** constante reescrita a `LEFT JOIN conversation_messages m ... GROUP BY c.id, c.title, c.updated_at` ⇒ `AssertionError: _LIST_CONVERSATIONS_SQL MUST NOT aggregate before the LIMIT.` Restaurado ⇒ verde. **Es un guard de FORMA, no de rendimiento** — y lo sigue siendo. **CORRIDA 4: el `EXPLAIN` de 4.9b YA CORRIÓ.** `test_list_conversations_plan_scans_activity_index_without_aggregate_node` verde dentro de `17 passed`, con sus dos condiciones de fixture presentes (`_PLAN_SEED_ROWS = 240` filas sembradas, `ANALYZE` de las dos tablas y `SET LOCAL enable_seqscan = off`), y además se lo vio FALLAR bajo la mutación del eje de persona: `the page must be readable by walking ix_conversations_owner_activity in order; the plan chain was ['Limit', 'Result', 'Sort', 'Bitmap Heap Scan', 'Bitmap Index Scan']`. **Lección de mutación, registrada:** un primer intento que sólo renombró el alias (`AS message_count` → `AS msg_cnt_group_by`) NO disparó el guard (`2 passed` mutado y restaurado). El guard se apoya en la FORMA del SQL, no en el alias, y una mutación tiene que atacar lo que la aserción realmente lee |
| 4.6 | `test_message_insert_alone_does_not_advance_parent_updated_at` | Un `INSERT` en la hija dispara (indebidamente) el `BEFORE UPDATE` del padre | — (fija la gotcha de D9 que obliga al *touch* explícito) | **CORRIDA 4 — EJECUTADO Y VERDE:** los seis tests de 4.6 corren dentro de `17 passed, cero skips`. Sin mutación propia, por diseño (fija la gotcha de D9). Corroboración incidental de la corrida 4: bajo la mutación de la trampa 3, cuatro de los seis fallan porque su siembra pasa por `insert_message`, o sea el archivo ejerce el camino de escritura real y no un atajo por SQL crudo |

## Fase 5 (U5): título, schemas, router de conversaciones, `include_router`

- [x] 5.1 RED en `tests/unit/test_conversation_title.py` (precedente `test_source_naming.py`):
      `test_title_from_short_question_is_trimmed_verbatim`,
      `test_title_from_long_question_cuts_at_word_boundary_with_ellipsis`,
      `test_title_from_single_long_token_cuts_at_character_boundary`,
      `test_conversation_title_derivation_does_not_invoke_llm_port` (spy de `LLMPort`, cero
      invocaciones), y **`test_title_from_blank_question_falls_back_to_constant`** — ver
      §Correcciones de premisas fila 3: `QueryRequest.question` **no** tiene `min_length` ni
      validador en el árbol actual, así que la pregunta en blanco es alcanzable y el fallback de la
      Decisión 11 es load-bearing, no defensivo.
- [x] 5.2 GREEN: crear `application/services/conversation_title.py` con
      `derive_title(question: str) -> str`, `CONVERSATION_TITLE_MAX_LEN = 80` y la constante de
      fallback. Reglas exactas del spec: ≤ 80 ⇒ recortada verbatim; > 80 ⇒ corte en el último límite
      de palabra que cabe en 80 + `…`; primer token > 80 ⇒ corte por carácter en 80 + `…`. La
      elipsis **sólo** cuando hubo truncado. Precedente de ubicación:
      `application/services/source_naming.py`.
- [x] 5.3 RED en `tests/unit/test_conversations_endpoint.py` (precedente
      `test_list_sources_endpoint.py`): `test_conversation_routes_are_nested_under_projects`,
      `test_conversation_router_is_included_and_documented_in_openapi` (401/403/404/422),
      `test_list_conversations_limit_out_of_range_returns_422`,
      `test_detail_limit_out_of_range_returns_422`,
      `test_patch_conversation_invalid_title_returns_422_and_does_not_change_row`,
      `test_conversation_responses_omit_owner_sub_and_org_id`,
      `test_conversation_handlers_set_guc_before_any_conversation_sql` (spies, forma de
      `test_set_tenant_guc_called_before_semantic_search`).
- [x] 5.4 GREEN: crear `api/schemas/conversations.py` — `ConversationSummaryOut`,
      `ListConversationsResponse`, `ConversationTurnOut`, `ConversationDetailResponse`,
      `RenameConversationRequest`. Cotas en constantes de módulo: listado `limit` `gt=0, le=100`
      default 20; detalle `limit` `gt=0, le=100` default 50 y `before` (`turn_index` exclusivo,
      opcional); `title` `1..CONVERSATION_TITLE_MAX_LEN` importando la constante de 5.2 (un solo
      dueño del largo). **Ningún schema declara `owner_sub` ni `org_id`.**
- [x] 5.5 GREEN: crear `api/routers/conversations.py` — listado, detalle y renombrado, los tres con
      `Depends(require(Action.READ))` (D5/Q1 confirmado; el docstring del handler del `PATCH`
      declara el desvío para que nadie lo lea como copy-paste). Los siete pasos del composition
      root en orden: `require` + guarda de `sub` → `sm()`/`session.begin()` → `conn` →
      `set_tenant_guc` → adaptador **por-request** → método del puerto → mapeo a schema. `None` del
      puerto ⇒ **404, nunca 403**.
- [x] 5.6 GREEN: `api/main.py` — `import` + `include_router(conversations.router, tags=["conversations"])`.
- [x] 5.7 RED de integración en `tests/integration/test_conversation_endpoints.py` (precedente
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
- [x] 5.8 RED de integración, los dos escenarios agregados por el orquestador después de la fase de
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
- [x] 5.9 Verificación: `uv run pytest -v tests/unit/test_conversation_title.py tests/unit/test_conversations_endpoint.py`
      y `KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_conversation_endpoints.py`
      (`N passed / 0 skipped`). Confirmar que el guardrail existente
      `test_no_protected_endpoint_allows_optional_project_id` sigue verde **sin modificarse**.

| Tarea | RED | Razón declarada del RED | Mutación | Mensaje real (apply) |
|---|---|---|---|---|
| 5.1 | `test_title_from_single_long_token_cuts_at_character_boundary` | Un token de 200 caracteres sin espacios rompe el corte por palabra | Quitar la rama de corte duro ⇒ título vacío o de 200 chars | **RED real:** `ModuleNotFoundError: No module named 'mobeats_kb.application.services.conversation_title'` (16 failed). **GREEN:** `16 passed in 0.06s`. **Mutación CORRIDA:** rama de corte duro anulada ⇒ `AssertionError: with no word boundary the cut is at exactly 80 characters; got 79 in 'aaa…a…'`. **Corrección a la predicción de este documento:** no produce título vacío ni de 200 chars — produce **79**, porque `window[:boundary]` con `boundary = -1` recorta un carácter. El test lo atrapa igual |
| 5.1 | `test_title_from_blank_question_falls_back_to_constant` | Sin fallback, una pregunta en blanco produce título vacío y `title text NOT NULL` + el `PATCH` de 1 char quedan inconsistentes | Quitar el fallback ⇒ falla (alcanzable: `question` no tiene `min_length`) | **RED real:** mismo `ModuleNotFoundError`. **GREEN:** `16 passed`. **Mutación CORRIDA:** fallback anulado ⇒ `AssertionError: assert '' == 'Untitled conversation'` y, en el parametrizado, `AssertionError: derive_title returned an empty title for '   '`. Restaurado ⇒ verde |
| 5.8a | `test_detail_window_is_the_most_recent_turns_not_the_oldest` | `ASC LIMIT 2` devuelve los turnos 1 y 2 | Tarea 4.8 | **CORRIDA 4 — EJECUTADO Y VERDE, con RED equivalente OBSERVADO** por la mutación de 4.8 (`DESC`→`ASC` ⇒ `expected [2, 3], got [2, 1]`; restaurado ⇒ `3 passed`). **Diferencia ilustración-vs-fixture, señalada y NO divergente:** el fixture fija `turn_index` 1/2/3 por SQL directo mientras el escenario de spec ilustra 0/1/2; el escenario declara la intención posicionalmente ("los dos más recientes de los tres sembrados") y permite explícitamente cualquiera de las dos numeraciones siempre que los valores queden fijados. Las dos lo satisfacen |
| 5.8b | `test_rename_lifts_conversation_to_top_of_activity_order` | Si alguien suprime el trigger en el `PATCH`, el orden no cambia | Deshabilitar el trigger en el `UPDATE` de renombrado ⇒ falla | **CORRIDA 4 — EJECUTADO Y VERDE, con MUTACIÓN CORRIDA.** El trigger se suprimió exactamente para el renombrado agregando `AND OLD.title IS NOT DISTINCT FROM NEW.title` al `WHEN (pg_trigger_depth() = 0)` ⇒ **1 failed, 16 passed**, y el único fallo es este test: `AssertionError: a rename MUST lift the conversation to the top (accepted trigger consequence); got ['0b306376-...', '735b22cb-...']`. Restaurado, `md5sum -c` OK. Que falle **sólo** este test prueba que la mutación es quirúrgica: aísla el acoplamiento renombrado→orden de actividad sin arrastrar a los otros dieciséis |
| 5.3 | `test_conversation_responses_omit_owner_sub_and_org_id` | Un schema o un objeto anidado de turno filtra identidad o tenant | Agregar `owner_sub` a `ConversationSummaryOut` ⇒ falla | **RED real:** la ruta no existía — `AssertionError: '/projects/{project_id}/conversations' is not registered. Registered paths: [...]` (28 failed). **GREEN:** `30 passed`. **Mutación CORRIDA:** `owner_sub: str \| None = None` agregado a `ConversationSummaryOut` ⇒ `AssertionError: the list response leaked ['owner_sub']: {'conversations': [{..., 'owner_sub': None}]}`. Restaurado ⇒ verde |
| 5.7 | `test_other_owner_conversation_returns_404_on_get_and_patch` | Devuelve 403 (oráculo de existencia) en vez de 404 | Mapear `None` a 403 ⇒ falla | **CORRIDA 4 — EJECUTADO Y VERDE:** los catorce tests de 5.7 corren dentro de `KB_REQUIRE_INTEGRATION=1 uv run pytest -v --no-cov tests/integration/test_conversation_endpoints.py` ⇒ **17 passed, cero skips**. El sustituto unitario (`test_invisible_conversation_returns_404_not_403`, con RED real por mutación del árbol) sigue siendo la evidencia del MAPEO `None`⇒404; el test de integración agrega lo que aquél no podía dar: que RLS efectivamente esconda la fila del dueño B. Su mutación específica (mapear `None` a 403) no se volvió a correr en integración porque ya fue observada en el unitario |

## Hallazgos de apply (fases 3-5)

Seis correcciones a insumos de planificación, encontradas al implementar y no al leer. Se registran
acá porque cambian instrucciones concretas de este documento o del diseño.

**H4 — La tarea 3.6 nombra un archivo que NO está en el ledger, y cita un precedente que vive en
otro archivo.** El test `test_user_sub_guc_does_not_leak_across_pooled_connections` es el id de
verificación de un escenario del spec (`guc-app-current-user-sub-aterriza-con-politica-que-lo-consume`),
pero `tests/integration/test_guc_runtime_wiring.py` **no figura** en §Cambios de archivos del diseño
(17 crear / 8 modificar). Escribirlo ahí lleva el ledger a **17 crear / 9 modificar**. Segunda
imprecisión: el precedente citado, `test_guc_does_not_leak_across_pooled_connections`, vive en
`tests/integration/test_rls_multitenancy.py:622`, no en `test_guc_runtime_wiring.py`. **Resolución:
se escribe el test en el archivo que la tarea nombra** — un requirement con escenario y sin test es
peor que un ledger corrido en uno — y se declara el desvío. `test_guc_runtime_wiring.py` sirve porque
su `pg_container` ya corre `alembic upgrade head`, así que las tablas de conversación existen sin
fixture nueva.

**H5 — El conflicto de `turn_index` NO es reproducible en serie; la tarea 4.5 asume que sí.** Con el
agregado `COALESCE(MAX+1, 0)`, reclamar el índice N por adelantado hace que `MAX` valga N y `MAX+1`
vuelva a estar libre: **no hay secuencia serial que produzca la colisión.** Sólo la produce la
concurrencia (dos transacciones leen el mismo `MAX`, la segunda bloquea en el índice único y falla al
commitear la primera), y reproducirla exige dos conexiones más un `sleep` para observar el bloqueo.
**Resolución, en tres partes:** (a) `test_duplicate_turn_index_rejected_by_unique_constraint` prueba
la **constraint** en serie, con dos inserts crudos al mismo `turn_index` explícito, afirmando
SQLSTATE `23505`; (b) la **traducción** del SQLSTATE a `ConversationTurnConflictError` tiene test
**unitario** (`test_insert_message_translates_unique_violation_into_conflict_error`) con su
triangulación (`23514` propaga sin traducirse) y **las dos mutaciones corridas**; (c) la **carrera**
queda SIN cubrir y declarada como tal en el docstring del archivo de integración, en vez de fingirla
con un test de dos conexiones y un `sleep` que sería frágil y que esta corrida no puede ejecutar.

**H6 — Ningún insumo fija el envoltorio JSON del listado.** Ni §HTTP contract de la propuesta, ni el
spec, ni el diseño nombran la clave que envuelve la lista. **Se eligió `{"conversations": [...]}`**,
siguiendo `ListSourcesResponse` (`{"sources": [...]}`). No es detalle de implementación: es contrato
que #2b-2 hereda, así que se registra como decisión. Razón para envolver en vez de devolver un array
pelado: un array de primer nivel no puede ganar un campo hermano (un cursor, un total) sin romper a
todo cliente existente.

**H7 — La constante de fallback del título quedó en inglés: `CONVERSATION_TITLE_FALLBACK =
"Untitled conversation"`.** El diseño (§Supuestos, 2) la declara "la única copia visible al usuario
que este backend posee" y pide que sea constante de módulo para que #2b-2 pueda renderizar su propio
placeholder — eso se respetó. El idioma se resolvió por evidencia: `grep` de strings de producto en
español sobre `apps/backend/src` da **cero** resultados, y el contrato de idioma del proyecto manda
inglés para artefactos generados. Si #2b-2 quiere copy en español, lo renderiza en la UI: es
exactamente el grado de libertad que la constante existe para dar.

**H8 — `before` se expresa como predicado tolerante a NULL, no como SQL condicional.** El diseño
escribe `_LIST_TURNS_SQL` con la cláusula opcional entre corchetes
(`[AND turn_index < :before]`). Sostener **ocho** constantes (no nueve) obliga a una sola sentencia,
así que el cursor viaja como
`AND (CAST(:before AS integer) IS NULL OR turn_index < CAST(:before AS integer))`. Una constante, un
plan, y ninguna segunda copia de la proyección que pueda divergir.

**H9 — El renombrado usa un CTE que modifica datos.** `rename()` debe devolver `message_count` y
seguir siendo **una** sentencia (ocho constantes). Se descartó la subconsulta escalar dentro del
`RETURNING` del `UPDATE` —también válida en PostgreSQL, pero un constructo que esta corrida **no
puede ejecutar** para confirmarlo— y se usó
`WITH renamed AS (UPDATE … RETURNING id, title, updated_at) SELECT r.id::text, r.title,
r.updated_at, (SELECT count(*) …) FROM renamed r`: el `SELECT` externo es una lista de selección
ordinaria, donde una subconsulta escalar no tiene ninguna ambigüedad de alcance. `r.updated_at` es el
valor que escribió el trigger, porque `RETURNING` refleja la fila **después** de los `BEFORE`
triggers — que es lo que hace verdadero el escenario 5.8b.

### Casts explícitos en el `INSERT ... SELECT`, y por qué sólo ahí

`SQLASourceRepository.insert` manda `:id`, `:org_id`… **sin** cast y funciona en producción: en un
`INSERT ... VALUES` PostgreSQL resuelve el tipo del parámetro desde la columna destino. En el
`SELECT` de un `INSERT ... SELECT` los tipos se resuelven **analizando el SELECT**, antes de que las
columnas destino entren en juego, y un parámetro sin resolver es error de parseo. Como esta corrida
no puede ejecutar la sentencia, **todos** los parámetros del `SELECT` de `_INSERT_MESSAGE_SQL` llevan
`CAST(... AS ...)` explícito; el resto del archivo sigue la forma sin casts que ya está probada
contra Postgres real.

### Verificación parcial que SÍ fue posible sin Postgres (fases 3-5)

Cuatro guards de **forma** sobre las constantes SQL, todos con mutación corrida: el agregado de
`turn_index`, el `ORDER BY … DESC` de la ventana, la subconsulta correlacionada del `message_count`,
y el `RETURNING`. Más tres guards de **comportamiento** que no necesitan base: el adaptador no
commitea/rollbackea/setea GUC (spy de conexión sobre los siete métodos), `insert_message` levanta con
`RETURNING` vacío, y `get_own_detail` invierte la página DESC a ASC. Y en el borde HTTP: la guarda de
`sub` vacío con spy del session factory, el mapeo `None`⇒404 (no 403), las cotas de `limit`/`title`,
y el barrido de claves que prueba que ninguna respuesta lleva `owner_sub` ni `org_id` a ninguna
profundidad. **Nada de esto prueba que RLS filtre.**

## Fase 6 (U6): `POST /query` — última entre las fases de backend

Depende de U4 (puerto, adaptador y schemas ya existen). No puede ir antes.

- [x] 6.1 RED en `tests/unit/test_query_schema.py`: `conversation_id` opcional de entrada
      (`str | None = None`), `conversation_id` y `message_id` de salida; `confidence` y
      `retrieval_agreement` intactos; el default `not_implemented_until_b5` del modelo Pydantic
      sigue existiendo (`test_query_schema.py:41-44`, `test_endpoint_schemas.py:113-119`) y **nunca**
      es respuesta del endpoint.
- [x] 6.2 GREEN: `api/schemas/query.py` — dos campos aditivos con default, misma disciplina que
      `retrieval_agreement`/`usage`. `str | None = None` por compatibilidad de schema, pero el
      contrato es más fuerte que el tipo: **en un 200 los dos vienen poblados**, incluido el turno
      con `answer: null`.
- [x] 6.3 GREEN: `api/routers/query.py` — la secuencia exacta de la Decisión 1: paso 0 (guarda de
      `sub`, fuera de la transacción) → 1-3 vigentes intactos → 4 con
      `PostgresConversationRepository(conn)` por-request → **4b resolución SÓLO LECTURA**
      (`find_own`, `SELECT` **sin `FOR UPDATE`**; `None` ⇒ 404 antes de gastar el LLM) → 5-6
      vigentes → **6b escrituras al final**: `INSERT conversations` (sólo si es nueva) →
      `INSERT conversation_messages` → `UPDATE … updated_at` (**último statement**, sólo si la
      conversación era preexistente) → 7 `COMMIT` → 7b re-lanzar la falla dura **después** del
      `COMMIT` → 8 `QueryResponse` con los dos campos nuevos. **Ningún paso se mueve antes de
      `set_tenant_guc`.**
- [x] 6.4 GREEN: el `except` del paso 6 captura la falla dura en una variable local y **NO re-lanza
      dentro del bloque** (re-lanzar haría `ROLLBACK` y la persistencia del turno fallido se
      desharía en silencio). **Excluye explícitamente `sqlalchemy.exc.DBAPIError` y subclases**: tras
      un statement fallido asyncpg deja la transacción abortada y cualquier `INSERT` posterior
      levanta `InFailedSQLTransaction` (25P02) — mecánica ya documentada en `api/routers/sources.py`
      (comentario de `_failure_code`). Ante error de base, la transacción entera se cae y el turno se
      pierde: declarado, no escondido.
- [x] 6.5 GREEN: span `rag.pipeline` suma `conversation.id`, `conversation.created` (bool) y
      `conversation.turn_index`. **`owner_sub` no va a ningún span ni a ningún log**: un span sale
      del proceso, así que aplica la misma prohibición que a las proyecciones (Decisión 8).
- [x] 6.6 RED de integración en `tests/integration/test_query_persists_turn.py`:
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
- [x] 6.7 RED de integración, **orden de statements**:
      `test_updated_at_touch_is_the_last_statement_of_the_query_transaction`, con un listener
      `before_cursor_execute` **inline** copiado de
      `tests/integration/test_guc_runtime_wiring.py:492-590` (filtrar `BEGIN`/`COMMIT`/`set_config`
      y afirmar que el último statement de **negocio** es el `UPDATE conversations SET updated_at`).
      **Mutación obligatoria**: mover el *touch* antes del `INSERT` del turno ⇒ el test falla
      nombrando el statement final real; restaurar.
- [x] 6.8 Confirmar que los cuatro escenarios vigentes de `query-answering` siguen verdes **sin
      renombrarse**: `test_post_query_with_analyst_jwt_returns_200_with_answer_sources_confidence`,
      `test_post_query_without_token_returns_401`, `test_post_query_with_viewer_role_returns_200`,
      `test_set_tenant_guc_called_before_semantic_search`. Y que
      `application/use_cases/query_knowledge.py` **no se toca** (desvío A) — su contrato de 4 claves
      lo fijan `query-answering:196-209` y `tests/unit/use_cases/test_query_knowledge_use_case.py`.
- [x] 6.9 Verificación:
      `KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_query_persists_turn.py`
      (`N passed / 0 skipped`).

| Tarea | RED | Razón declarada del RED | Mutación | Mensaje real (apply) |
|---|---|---|---|---|
| 6.1 | `test_query_request_rejects_a_malformed_conversation_id` | Sin validador de borde, un `conversation_id` no-UUID llega al `WHERE id = :conversation_id` de una columna `uuid` y sale 500 (22P02) en vez de 422 | Anular el validador ⇒ no levanta | **RED real:** `Failed: DID NOT RAISE <class 'pydantic_core._pydantic_core.ValidationError'>` (10 failed, 16 passed). **GREEN:** `42 passed in 0.13s` junto con `test_endpoint_schemas.py`. **Mutación CORRIDA:** validador anulado ⇒ `Failed: DID NOT RAISE` ×2 (el malformado y el vacío). Restaurado ⇒ verde |
| 6.1/6.2 | `test_query_response_conversation_fields_default_to_none` | Los dos campos nuevos de salida no existen | — | **RED real:** `AttributeError: 'QueryResponse' object has no attribute 'conversation_id'` |
| 6.3 | `test_success_path_emits_status_ok_alongside_the_conversation_ids` | **La trampa central de la fase.** `QueryResponse.status` tiene default `"not_implemented_until_b5"`; agregar dos campos al `return` es justo la edición que pierde un keyword, y perder `status` produce un 200 cuyo cuerpo dice que el endpoint no está implementado | Quitar `status="ok"` del `return` ⇒ falla | **RED real:** `AttributeError: <module 'mobeats_kb.api.routers.query'> does not have the attribute 'PostgresConversationRepository'` (16 failed, 3 passed). **GREEN:** `19 passed in 3.59s`. **Mutación CORRIDA:** `status="ok"` borrado ⇒ `AssertionError: the success path MUST emit status='ok'; got 'not_implemented_until_b5'` (2 failed, 17 passed). **Y LA MEDICIÓN QUE JUSTIFICA EL TEST:** con esa MISMA mutación, `test_query_schema.py` + `test_endpoint_schemas.py` dan **`42 passed`** — el test que fija el default del modelo no ve nada, porque construye el modelo y nunca llama al handler |
| 6.3 | `test_new_conversation_writes_after_generation_and_does_not_touch` | Las escrituras se adelantan a la generación (la alternativa (a) que la Decisión 1 rechaza) y la transacción deja de ser virtual | Mover el `INSERT` del padre antes de `uc.execute` ⇒ falla | **Mutación CORRIDA:** `AssertionError: unexpected sequence: ['set_tenant_guc', 'insert_conversation', 'uc.execute', 'insert_message', 'txn_exit_clean']`; falla también el test del turno fallido, con el mismo diff en el índice 1 |
| 6.3 | `test_existing_conversation_resolves_first_and_touches_last` | El *touch* no es la última llamada al puerto | Mover el *touch* antes del `insert_message` ⇒ falla | **Mutación CORRIDA:** `AssertionError: unexpected sequence: [..., 'touch', 'insert_message', 'txn_exit_clean']`, `At index 3 diff: 'touch' != 'insert_message'` |
| 6.3 | `test_invisible_conversation_returns_404_before_spending_generation` | Un 403 en vez de 404 convierte al endpoint en oráculo de existencia | Mapear `None` a 403 ⇒ falla | **Mutación CORRIDA:** `AssertionError: an invisible conversation MUST be 404, not 403 — a 403 would confirm the row exists` |
| 6.4 | `test_hard_generation_failure_persists_a_null_answer_turn_then_re_raises` | Re-lanzar dentro del bloque hace `ROLLBACK` y el turno fallido desaparece en silencio | Re-lanzar en el paso 6 en vez de 7b ⇒ falla | **Mutación CORRIDA (unitario):** `AssertionError: the failed turn must be written and the block left cleanly; got ['set_tenant_guc', 'uc.execute', 'txn_exit_error']`. El marcador `txn_exit_error` lo emite `_TxnRecorder.__aexit__` sólo cuando recibe una excepción, que es exactamente la condición en la que `AsyncSessionTransaction` hace `ROLLBACK` |
| 6.4 | `test_a_database_error_is_not_swallowed_and_no_turn_is_attempted` + `test_a_dbapi_subclass_is_excluded_too_not_just_the_base` | Capturar `DBAPIError` convierte un 25P02 garantizado en un 500 con traza confusa | Borrar la rama `except DBAPIError: raise` ⇒ falla | **Mutación CORRIDA:** `AssertionError: after a DBAPIError the transaction is aborted; attempting the write would raise InFailedSQLTransaction and bury the real cause` más `assert 'insert_message' not in [..., 'insert_message', 'txn_exit_clean']` (2 failed). La triangulación con `IntegrityError` prueba que la exclusión es por jerarquía de tipos, no por clase exacta |
| 6.5 | `test_query_router_span_carries_the_three_conversation_attributes` + `test_query_router_span_never_exports_owner_sub` | El span pierde `turn_index`, o gana el `sub` del dueño | Reemplazar el atributo `conversation.turn_index` por `conversation.owner = claims.sub` ⇒ fallan los dos | **Mutación CORRIDA:** `KeyError: 'conversation.turn_index'` y `AssertionError: el atributo 'conversation.owner' lleva el sub del dueño` (2 failed, 4 passed) |
| 6.6 | `test_foreign_conversation_id_rejected_before_retrieval_and_writes_nothing` | El 404 llega después de gastar retrieval, o queda una fila escrita | Mover `find_own` después de `uc.execute` ⇒ el spy de `semantic_search` registra invocación | **CORRIDO DE VERDAD — Docker SÍ estaba disponible (ver H10).** **Mutación CORRIDA:** resolución movida después de `uc.execute` ⇒ `AssertionError: retrieval MUST NOT run for a conversation the caller cannot see; got ['semantic_search']` (1 failed, 12 passed) |
| 6.6 | `test_failed_pipeline_persists_turn_with_null_answer_and_returns_problem_json` | Re-lanzar dentro del bloque hace `ROLLBACK` y el turno fallido desaparece | Re-lanzar en el paso 6 en vez de 7b ⇒ no hay fila y el test falla | **Mutación CORRIDA CONTRA POSTGRES REAL:** `AssertionError: the failed turn's conversation MUST have been committed; got []` / `assert 0 == 1`. La predicción de este documento se confirma empíricamente: el `ROLLBACK` borra el turno fallido |
| 6.6 | `test_post_query_with_conversation_id_appends_turn_to_same_conversation` (trampa 3) | Sin el agregado, el `INSERT ... SELECT` es un no-op silencioso | Reemplazar `COALESCE(MAX(m.turn_index) + 1, 0)` por el literal `0` ⇒ falla | **Mutación CORRIDA CONTRA POSTGRES REAL — primera vez en todo el cambio.** `9 failed, 4 passed`, todos con 500, y la causa raíz es el guard de la tarea 4.3: `RuntimeError: INSERT INTO conversation_messages stored NO row for conversation ...: the source SELECT matched nothing, which means the COALESCE(MAX(m.turn_index) + 1, 0) aggregate is missing`. **La peor trampa del cambio queda probada como falla RUIDOSA, no silenciosa** |
| 6.6 | `test_turn_persistence_failure_is_not_reported_as_saved` | Un 200 con `conversation_id`/`message_id` cuando la escritura falló | Construir `QueryResponse` **dentro** del `async with` ⇒ falla | **CORRIDO, verde.** La mutación de "construir adentro" NO se corrió: es indistinguible con este test, porque un `raise` anterior al `return` propaga igual esté el `QueryResponse` dentro o fuera del bloque. Lo que el test sí prueba con Postgres real es el `ROLLBACK`: el `INSERT` del padre, que ya había corrido en la misma transacción, tampoco sobrevive (`_count_rows(...) == 0` en las dos tablas). **Declarado, no maquillado** |
| 6.7 | `test_updated_at_touch_is_the_last_statement_of_the_query_transaction` | El *touch* no es el último statement de negocio | Reordenar el bloque 6b ⇒ falla | **CORRIDO A NIVEL DE STATEMENT.** **Mutación CORRIDA:** `AssertionError: the LAST business statement MUST be the parent touch; it was: INSERT INTO conversation_messages ...`. La secuencia real que capturó el listener con el orden correcto es: `SELECT id::text AS id FROM conversations WHERE id = $1 AND project_id = $2` → `SELECT ... FROM chunks ... ORDER BY embedding <=> ...` → `INSERT INTO conversation_messages ... COALESCE(MAX(m.turn_index) + 1, 0) ...` → `UPDATE conversations SET updated_at = now() ...`. Es la Decisión 1 verificada, no argumentada |
| — (agregada) | `test_a_turn_index_conflict_is_a_409_and_not_a_500` | El puerto documenta un mapeo a 409 que ninguna tarea de la fase asigna, y `/query` es su ÚNICO caller | Cambiar el tipo capturado ⇒ el error crudo sale como 500 | **RED real:** `ConversationTurnConflictError: two submits computed the same turn_index` propagando sin mapear. **GREEN:** `20 passed`. **Mutación CORRIDA:** `except RuntimeError` en lugar de `except ConversationTurnConflictError` ⇒ el mismo RED. Ver H12 |

## Hallazgos de apply (fase 6)

Seis correcciones, y la primera invalida una premisa que las dos corridas anteriores dieron por
cierta.

**H10 — Docker SÍ estaba disponible: los 13 tests de integración de la fase 6 CORRIERON.** Las
corridas 1 y 2 registraron "Docker Desktop apagado" a partir de los cuatro puertos fijos (5432,
6379, 9000, 9200) cerrados.

**Precisión del orquestador, porque este hallazgo dice medio verdad.** El *razonamiento* de las
corridas 1 y 2 era inválido, pero su *conclusión* era correcta EN SU MOMENTO. Al planificar el apply
el orquestador corrió `docker ps` y obtuvo
`error during connect: open //./pipe/dockerDesktopLinuxEngine: The system cannot find the file
specified` — ése es un daemon inalcanzable, no un puerto cerrado. El daemon estaba efectivamente
caído durante las corridas 1 y 2, y el usuario lo levantó entre la corrida 2 y la 3 (los pods de
`mobeats-kb-local` tenían segundos de vida cuando el orquestador los observó).

O sea: no se desperdiciaron dos corridas por un error de inferencia. Lo que sí fue ruido es haber
mirado los cuatro puertos fijos — **nunca fueron evidencia válida** para una suite basada en
testcontainers, y mirarlos le dio a una conclusión correcta un fundamento equivocado. La lección
transferible es probar el daemon (`docker version`), no los puertos.

Sobre el estado actual: el daemon responde
(`docker version --format '{{.Server.Version}}'` ⇒ **`28.1.1`**) y los cuatro puertos siguen cerrados
porque el compose del stack de desarrollo no está levantado — pero **`testcontainers` no usa esos
puertos**: levanta su propio contenedor y lo publica en un puerto efímero. Los puertos fijos cerrados
NO implican integración inejecutable. Resultado real de esta fase:
`KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_query_persists_turn.py` ⇒
**`13 passed, 3 warnings`, cero skips**, más `test_query_endpoint.py` ⇒ `11 passed`.
**Consecuencia para las tareas abiertas de las fases 2-5:** las once (2.6, 3.6, 4.4-4.10, 5.7-5.9)
son probablemente ejecutables también. Esta corrida NO las tocó — el alcance era la fase 6 y nada
más — pero la razón por la que quedaron abiertas ya no se sostiene, y quien retome debería intentar
correrlas antes de asumir lo contrario. `format_skip_summary` **no apareció** en ninguna corrida de
esta fase, y su ausencia es parte de la evidencia. La suite completa cerró en
**`1685 passed, 1 skipped, 55 warnings in 2609.64s (0:43:29)`** contra los `1334 passed, 305 skipped`
de la corrida 2: los 305 skips se volvieron ejecuciones, y el único skip que queda es un
`@pytest.mark.skip` declarado por el autor (sin instrumentor de OTel para OpenSearch en PyPI), exento
por diseño según `is_gate_exempt`. **Cero skips por infraestructura faltante.** La migración
`f7a8b9c0d1e2`, que la corrida 2 midió con 0% de cobertura, corrió.

**H11 — Cinco tests existentes rompían, no dos, y uno estaba verde por una razón distinta de su
nombre.** El inventario, con su RED observado:

1. `tests/unit/observability/test_pipeline_span.py`, **tres** tests
   (`test_query_router_emits_rag_pipeline_span_with_project_and_org`,
   `test_query_router_does_not_emit_faithfulness_score`,
   `test_query_router_works_without_tracer_provider`) ⇒
   `TypeError: object MagicMock can't be used in 'await' expression`. Dos causas: su `conn_mock` era
   un `MagicMock` pelado, no awaitable; y su `body` es un `MagicMock`, así que `body.conversation_id`
   era un mock **verdadero** y mandaba al handler por la rama de "agregar a una conversación
   existente". Arreglo quirúrgico: `body.conversation_id = None` explícito (lo que un `QueryRequest`
   real produce) y un `_make_conn_mock()` con `execute` awaitable y `fetchone()` **elegido por
   statement**. **Las aserciones originales de los tres tests no se tocaron.**
2. `tests/integration/test_api_endpoints.py::test_post_query_viewer_returns_200_contract` ⇒
   `Expected 200, got 500`, y la causa raíz es exactamente el guard de la fase 4:
   `conversation_repository.py:323`, `RuntimeError: INSERT INTO conversations returned no row ...`.
   Su `_make_mock_sessionmaker` estubaba `fetchone()` a `None` para TODO statement — necesario para
   la detección de duplicados de `sources` (su docstring lo explica) e imposible para un
   `RETURNING`. Arreglo: `fetchone()` por statement, con fila para los dos `INSERT` de conversación y
   `None` para el resto; el contrato de duplicados queda intacto porque su query lee `sources` y no
   nombra ninguna tabla de conversación. **Esto responde de paso la pregunta de si `/query` alcanza
   el guard de 4.3: sí, medido.**
3. `tests/integration/test_b3_e2e.py::test_e2e_query_returns_200_with_answer_and_sources` →
   **seguía verde, y ahí está el problema.** Su `_make_noop_sessionmaker` nunca estubaba `fetchone()`,
   y en un `MagicMock` eso no es un error: el atributo auto-creado devuelve un mock verdadero. El
   endpoint respondía 200 informando
   `conversation_id="<MagicMock name='mock.fetchone().__getitem__()' ...>"` y `turn_index=1`
   (`int()` de un `MagicMock` es 1, verificado). El test pasaba porque nunca miró esos campos.
   Arreglo: mismo `fetchone()` por statement, más dos aserciones nuevas sobre los ids exactos.
4. `tests/integration/test_query_endpoint.py::test_query_without_context_returns_no_info_declaration_and_zero_confidence`
   ⇒ `ForeignKeyViolationError: insert or update on table "conversations" violates foreign key
   constraint "conversations_project_id_org_id_fkey"`. Ver H13.

`tests/integration/test_guc_runtime_wiring.py` **no** necesitó cambio alguno: no toca `/query`
(monta su propia app de test) y la fase 6 no toca `set_tenant_guc`. Se verificó, no se asumió.

**H12 — El puerto promete un 409 que ninguna tarea de la fase 6 asigna, y `/query` es su ÚNICO
caller.** El docstring de `ConversationTurnConflictError` (Decisión 8) dice literalmente "translated
in the adapter and mapped to 409 **by the router**". El router de conversaciones nunca escribe
turnos, así que el único caller de `insert_message` es `POST /query` — y las tareas 6.3/6.4 no
mencionan el 409, ni hay escenario de spec para él. Sin el mapeo, un doble submit sale como 500 con
traza, que es exactamente lo que el docstring dice que no debe pasar ("a double click should not page
anyone"). **Resolución: se implementa el mapeo**, porque el diseño lo asigna explícitamente a esta
capa y omitirlo dejaba una responsabilidad declarada sin implementar. Se cubre el **MAPEO** con un
unitario determinista y su mutación; la **CARRERA** sigue sin cubrir por H5 (no es reproducible en
serie) y así queda declarado. Es la misma partición que la fase 4 usó para la traducción del
SQLSTATE.

**H13 — `/query` hereda la exposición de FK que todo endpoint de escritura de este repo ya
tenía.** `conversations` lleva `FOREIGN KEY (project_id, org_id) REFERENCES projects(id, org_id)`,
así que un `POST /query` con un `project_id` presente en los claims pero **ausente** de `projects`
(un token viejo para un proyecto borrado) ahora falla la FK y sale 500, donde antes daba 200 con
`sources: []`. **No es una clase de falla nueva:** `sources` y `chunks` cargan la FK idéntica desde
`20260605_0001` (verificado por `grep "REFERENCES projects"` sobre las migraciones), o sea que
`POST /sources` se comporta así desde siempre; `/query` pasa a ser consistente con el resto, no
nuevo. El test roto usaba un UUID al azar como stand-in de "un proyecto sin chunks", atajo que
funcionaba sólo mientras nada escribiera una fila que referenciara `projects`. **Arreglo: sembrar un
proyecto REAL de org-A sin chunks** (`seeded_query["empty_proj_a"]`), que es lo que el nombre y el
docstring del test siempre afirmaron ejercitar. El test queda más fuerte: deja de depender de la
ausencia de la FK. **Ningún insumo de la fase menciona esta consecuencia** — ni la propuesta, ni el
spec, ni el diseño.

**H14 — La tarea 6.6 exige un 422 para un `conversation_id` mal formado; la 6.1/6.2 piden
`str | None = None`. Solas, las dos cosas no se sostienen.** Un `str | None` pelado acepta
`"not-a-uuid"`, el valor llega a `WHERE id = :conversation_id` sobre una columna `uuid`, asyncpg
falla al coercionar y el resultado es 500 (22P02), no 422. El spec de `api-endpoints` es explícito
("MUST ser un UUID válido; un valor mal formado MUST responder 422"), así que **el spec gana**.
Resolución: el tipo declarado sigue siendo `str | None` — el tipo de OpenAPI se mantiene `string` y
el router entrega el valor al puerto sin conversión — y un `field_validator` hace cumplir la
UUID-idad. También se rechaza la cadena vacía: "ausente" (`None`) significa "creá una conversación
nueva", mientras que `""` es un bug de cliente que tomaría la rama de agregado con un id que no puede
matchear nada. **Decisión declarada:** una grafía NO canónica de un id real (sin guiones, o en
mayúsculas) **se acepta**, porque `uuid.UUID` la acepta, asyncpg la normaliza del lado del cliente y
la fila matchea igual — y nada aguas abajo se construye con esa cadena cruda: el id canónico que
vuelve al cliente es siempre el `id::text` leído de la base (RISK-001). Fijado por test, para que sea
una decisión y no un accidente.

**H15 — Se agrega un archivo al ledger: `tests/unit/test_query_router_conversation.py` (20 tests).**
El ledger pasa a **18 crear / 12 modificar** (desde 17/9 tras H4). La lista de tareas rutea toda la
verificación de comportamiento de la fase 6 al archivo de integración, lo que habría dejado la
edición más peligrosa del cambio — el `return` de un endpoint vivo — sin evidencia ejecutable
localmente. Este archivo cubre, con RED real y ocho mutaciones corridas: la trampa de `status="ok"`,
los dos campos de confianza, el orden de llamadas al puerto, el mecanismo commit-versus-rollback del
turno fallido, la exclusión de `DBAPIError`, los campos de identidad y el 409 de H12.
**Lo que NO prueba, dicho en su propio docstring:** el orden asserted es el de las LLAMADAS AL
PUERTO, no el de los statements SQL en el cable; esa prueba sigue siendo la 6.7. Los tests del span
(6.5) NO viven ahí sino en `test_pipeline_span.py`, porque el fixture `span_exporter` resetea el
`_TRACER_PROVIDER` global de OTel y duplicarlo pondría dos lugares mutando el mismo estado de
proceso.

### Verificación que SÍ fue posible en esta fase (a diferencia de las corridas 1 y 2)

Todo lo de abajo se ejecutó, no se declaró:

- `KB_REQUIRE_INTEGRATION=1 ... tests/integration/test_query_persists_turn.py` ⇒ **`13 passed`,
  cero skips**, los 13 node ids listados por `-v`.
- `tests/integration/test_query_endpoint.py` ⇒ **`11 passed`**, incluidos los cuatro escenarios
  vigentes de `query-answering` de la tarea 6.8, **sin renombrar**.
- La trampa 3 (el agregado de `turn_index`) mutada **contra PostgreSQL real** por primera vez en el
  cambio: `9 failed`, con el guard de 4.3 como causa raíz.
- El mecanismo del turno fallido mutado contra PostgreSQL real: el `ROLLBACK` borra el turno, medido.
- El orden de statements capturado por `before_cursor_execute` y mutado: la Decisión 1 verificada.
- `git status --porcelain -- apps/backend/src/mobeats_kb/application/use_cases/query_knowledge.py`
  ⇒ **0 líneas** (desvío A intacto). `git status --porcelain -- apps/frontend` ⇒ **0 líneas**.

Un defecto propio, declarado: la primera versión de
`test_foreign_conversation_id_rejected_before_retrieval_and_writes_nothing` afirmaba un conteo
ABSOLUTO (`== 0`) sobre `_OWNER_A`, que otros tests del mismo módulo ya habían poblado — falla con el
orden por defecto y pasa aislado. El contenedor es de scope módulo, así que las filas sobreviven
entre tests y el orden está randomizado. Corregido con un `sub` propio por test que escribe y
conteos por delta. Lo encontró la corrida, no la revisión.

## Fase 7 (U7): reversibilidad de punta a punta + los cinco gates

U7 no agrega archivos: su test nace en U2 y esta fase es la corrida completa.

- [x] 7.1 `uv run alembic downgrade e6f7a8b9c0d1` contra PostgreSQL real, con filas persistidas
      antes: confirmar que no quedan tablas, políticas, trigger ni función, y que el dato **no
      vuelve** después de `uv run alembic upgrade head` (pérdida aceptada y declarada, Q3).
- [x] 7.2 Los cinco gates desde `apps/backend`, en este orden: `uv run ruff check .` ·
      `uv run ruff format --check .` · `uv run mypy src` (strict) · `uv run lint-imports` ·
      `KB_REQUIRE_INTEGRATION=1 uv run pytest -v` (**suite completa, UNA vez**, no por unidad).
- [x] 7.3 `task ci:validate` antes de cualquier push.
- [x] 7.4 Confirmar los criterios de aceptación de la propuesta que no son de test: cero archivos de
      `apps/frontend` modificados (`git diff --name-only` filtrado), `target_metadata` sigue en
      `None`, cero modelos declarativos agregados, y los desvíos D1/D3/D5 documentados en el código
      donde viven.

| Tarea | Evidencia real (corrida 4) |
|---|---|
| 7.1 | `test_conversation_migration_downgrade_removes_everything_and_upgrade_restores` y `test_conversation_downgrade_loses_persisted_rows_by_design`, los dos verdes dentro de `12 passed, cero skips`. **No hacen menos que el comando de la tarea: hacen exactamente eso** — `_run_alembic` es un `subprocess` que corre `python -m alembic downgrade e6f7a8b9c0d1` y luego `upgrade head` contra el contenedor, "la forma en que lo corre producción" según su propio docstring. El primero confirma que no quedan tablas, políticas, trigger, función ni índice, que al volver RLS está `ENABLE`+`FORCE` en las dos tablas y que la revisión estampada es `f7a8b9c0d1e2`; el segundo siembra padre e hija, hace el ciclo y exige `count == 0` en las dos tablas: **el dato no vuelve, y es una aserción**. U7 no agregó archivos, tal como el documento anticipaba |
| 7.2 | `uv run ruff check .` ⇒ `All checks passed!` · `uv run ruff format --check .` ⇒ `311 files already formatted` · `uv run mypy src` ⇒ `Success: no issues found in 145 source files` · `uv run lint-imports` ⇒ `Contracts: 3 kept, 0 broken.` · `KB_REQUIRE_INTEGRATION=1 uv run pytest -v` ⇒ **`1685 passed, 1 skipped, 55 warnings in 2154.54s (0:35:54)`**, exit 0, cobertura 89%, **una sola vez y al final**. El único skip es el `@pytest.mark.skip` declarado por el autor (`test_opensearch_span_appears_for_lexical_search`, sin instrumentor de OTel para OpenSearch en PyPI), exento según `is_gate_exempt`; `format_skip_summary` no imprimió, y con el gate duro encendido ese silencio significa cero skips por infraestructura |
| 7.3 | `task ci:validate` ⇒ los 8 archivos de CI OK, `OK: todos los items de script son strings en 8 archivo(s)` |
| 7.4 | Cero rutas de `apps/frontend` en el árbol sucio; `target_metadata = None` en `env.py:46` con su docstring; **cero modelos declarativos** (grep de `DeclarativeBase\|declarative_base\|MetaData(\|sa.Table(\|Mapped[` sobre `src/mobeats_kb/` sin resultados); D1 documentado en `domain/entities/conversation.py:38-46`, D3 en `api/routers/query.py:67-71` y `:206-207`, D5 en `api/routers/conversations.py:34` y `:251-263` |

## Fase 8 (WU-8): lifecycle de revisión y commits — en este orden exacto

Este orden es la corrección de proceso que a este proyecto ya le costó un receipt. No se reordena.

- [x] 8.1 Implementar TODO lo anterior **acumulando trabajo sin commitear**. No hay commits durante
      las fases 0-7.
- [x] 8.2 Escribir y **proofread** `openspec/changes/conversation-domain-backend/reviews/policy.md`
      **ANTES** de correr `review-start`: sus bytes quedan ligados por `policy_hash`, así que
      editarla después fuerza un lineage nuevo.
- [x] 8.3 Generar el manifiesto de untracked: `git status --porcelain` filtrando `^??` hacia
      `openspec/changes/conversation-domain-backend/reviews/intended-untracked.txt`, y **verificar a
      ojo que los archivos nuevos figuran** (**21 rutas** al cierre de la corrida 4, contadas contra
      `git status --porcelain -uall`; el ledger declarado dice 18 porque cuenta el árbol de fixtures
      como una sola fila), incluido el árbol
      `tests/fixtures/alembic_two_heads/**`. **El manifiesto es obligatorio y no es obvio**:
      `review-start` arma su target **sólo con archivos trackeados** y descarta los untracked en
      silencio (`intended_untracked: []`), y el flag **no aparece en `--help`**. Sin él, el target de
      revisión omitiría la superficie nueva completa — migración, entidad, puerto, adaptador. El
      lote #2a chocó exactamente con esto y quemó dos lineages.
- [ ] 8.4 Con el árbol **SUCIO**:
      `gentle-ai review-start --cwd . --lineage conversation-domain-backend --policy-file openspec/changes/conversation-domain-backend/reviews/policy.md --intended-untracked-manifest openspec/changes/conversation-domain-backend/reviews/intended-untracked.txt`.
      Registrar `base_tree`, `candidate_tree`, cantidad de paths e `identity`.
      **Nota de la corrida 4 sobre este checkbox.** `tasks.md` es un archivo **trackeado**, así que
      forma parte del target que `review-start` congela. Flipear el checkbox antes de correr el
      comando sería marcar sobre evidencia no corrida; flipearlo después cambiaría el
      `candidate_tree` y forzaría un `scope-changed` en el gate de PR. Por eso esta corrida lo deja
      como está y registra la salida real del comando (`base_tree`, `candidate_tree`, cantidad de
      paths e `identity`) en `apply-progress.md` y en el topic de Engram, los dos **fuera** del
      target por el filtro de 8.3. La misma restricción aplica a 8.5-8.7: quien las cierre decide
      entre flipear los cuatro checkboxes de una sola vez y aceptar el `scope-changed`, o dejarlos
      abiertos y que la evidencia viva en el log.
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
