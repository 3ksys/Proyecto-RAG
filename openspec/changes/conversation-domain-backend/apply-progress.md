# Apply progress: conversation-domain-backend (lote #2b-1)

> Espejo openspec del topic de Engram `sdd/conversation-domain-backend/apply-progress`.
>
> **Este archivo es un LOG APENDIZADO, una sección por corrida de apply. No se sobrescribe.**
> Estado acumulado al cierre de la última corrida: **59 de 63 tareas** marcadas; las cuatro abiertas
> son 8.4 a 8.7 (ver la corrida 4: 8.4 se ejecutó, su checkbox queda en `[ ]` a propósito porque
> `tasks.md` está dentro del target congelado por `review-start`). Las secciones son "Fases 0-2"
> (corrida 1, abajo), "# Corrida 2 — Fases 3, 4 y 5", "# Corrida 3 — Fase 6" y
> "# Corrida 4 — fases 2-5 verificadas, fase 7 y fase 8 hasta el `review-start`". Cada una reporta lo
> que SU corrida midió; los números de una no se actualizan retroactivamente con los de otra, a
> propósito, para que la evidencia quede fechada.
>
> **AVISO SOBRE UNA PREMISA DE LAS CORRIDAS 1 Y 2, corregida en la 3 (H10).** Las dos primeras
> secciones afirman "Docker Desktop APAGADO", inferido de los cuatro puertos fijos (5432, 6379, 9000,
> 9200) cerrados. La inferencia es incompleta: el daemon responde (`docker version` ⇒ `28.1.1`) y
> `testcontainers` **no usa esos puertos** — levanta su propio contenedor en uno efímero. La corrida
> 3 ejecutó su capa de integración completa, con cero skips. **El texto histórico se conserva sin
> tocar**, pero no debe leerse como evidencia de que la integración era inejecutable: las tareas
> que quedaron abiertas por ese motivo (2.6, 3.6, 4.4-4.10, 5.7-5.9 — que son **doce**, no once: el
> rótulo venía mal contado en tres artefactos) merecen un intento antes de asumir lo contrario.
> **La corrida 4 las corrió: las doce quedaron cerradas con ejecución real.**

# Corrida 1 — Fases 0, 1 y 2

> Alcance de esta corrida: **Fases 0, 1 y 2**. La Fase 3 NO se empezó.
> Rama `feat/conversation-domain-backend`. **Cero commits**: el trabajo queda sin commitear a
> propósito, porque la Fase 8 corre `review-start` sobre el árbol SUCIO antes del primer commit.
> Strict TDD: **ON**. Comentarios y docstrings de `apps/backend` en inglés (precedente verificado
> abriendo `domain/entities/source.py` y `ports/source_repository_port.py`); artefactos openspec en
> español neutro.
>
> **Estado del stack de integración: Docker Desktop APAGADO, los cuatro puertos (5432, 6379, 9000,
> 9200) cerrados.** Decisión aprobada para esta corrida: implementar ahora y dejar que la capa de
> integración tenga su primera ejecución real en CI, donde `KB_REQUIRE_INTEGRATION=1` corre con los
> cuatro servicios arriba. Todo lo que verifica un test de integración se reporta como **escrito,
> no ejecutado**. Ninguna evidencia de RED fue fabricada.

## Resumen

**17 de 63 tareas** completas. Las fases 0 y 1 están verificadas de punta a punta con RED real
observado y GREEN real. La fase 2 está **implementada pero no verificada**: sus seis tareas se
apoyan en 12 tests de integración que se saltearon.

| Fase | Tareas | Estado | Verificación |
|---|---|---|---|
| Fase 0 (U0) | 0.1-0.4 (4/4) | Completa y verificada | 3 tests unitarios, RED real + GREEN real, 2 mutaciones corridas |
| Fase 1 (U1) | 1.1-1.8 (8/8) | Completa y verificada | 20 tests unitarios, RED real + GREEN real, 3 mutaciones corridas, `lint-imports` 3/3 |
| Fase 2 (U2) | 2.1-2.5 (5/6) | Implementada, **sin verificar** | 12 tests de integración `SKIPPED`. 2.6 queda **abierta** |

## Archivos tocados

| Archivo (relativo a `apps/backend/`) | Acción | Qué se hizo |
|---|---|---|
| `tests/unit/test_alembic_single_head.py` | Crear | Guard de head único + fixture de dos heads + `target_metadata is None`. Helper `resolve_alembic_heads` / `assert_single_alembic_head` inline, ruta desde `pathlib.Path(__file__)` |
| `tests/fixtures/alembic_two_heads/` | Crear | `README.md` + `versions/{0001_base,0002_fork_left,0003_fork_right}.py` — base más dos hijos con el mismo `down_revision` |
| `src/mobeats_kb/domain/value_objects/ids.py` | Modificar | `+ ConversationId` y `+ ConversationMessageId` (ver desvío D3) |
| `src/mobeats_kb/domain/entities/conversation.py` | Crear | `Conversation` (7 campos, ninguno con default) y `ConversationMessage` (6 requeridos + 5 con default al final) |
| `src/mobeats_kb/ports/conversation_repository_port.py` | Crear | 7 métodos abstractos async, 5 proyecciones frozen, `ConversationTurnConflictError`. **Sin `AsyncConnection`** (ver desvío D2) |
| `src/mobeats_kb/infrastructure/persistence/postgres/versions/20260820_0001_f7a8b9c0d1e2_create_conversations.py` | Crear | Migración completa: 2 tablas, FK de 3 columnas, índice de actividad, par función+trigger, grants sin `DELETE`, `ENABLE`+`FORCE` RLS, 2 políticas `FOR ALL` de dos ejes |
| `tests/unit/test_conversation_entity.py` | Crear | 8 tests |
| `tests/unit/test_conversation_repository_port.py` | Crear | 12 tests |
| `tests/integration/test_conversations_migration.py` | Crear | 12 tests — **ninguno ejecutado localmente** |

`src/mobeats_kb/infrastructure/persistence/postgres/env.py` fue mutado y **restaurado**: el árbol no
lo muestra modificado.

---

## Fase 0 (U0): guard de head único de Alembic

Tareas 0.1, 0.2, 0.3, 0.4 marcadas `[x]`.

### Evidencia TDD — Fase 0

| Test | Tipo | RED real (mensaje) | GREEN real |
|---|---|---|---|
| `test_alembic_has_exactly_one_head` | unitario | `AssertionError: Expected exactly ONE Alembic head under ...\postgres, found 2: deadbeef0001, e6f7a8b9c0d1. Two heads mean two migrations share a down_revision; alembic upgrade head will refuse to run.` | `3 passed in 0.38s` tras borrar el archivo temporal |
| `test_alembic_single_head_guard_reports_the_offending_revisions` | unitario | Mutación del helper a `return ("only-one-head",)` ⇒ `AssertionError: the fixture tree must report exactly its two forked heads, got ('only-one-head',)` | `3 passed` tras restaurar |
| `test_alembic_env_target_metadata_stays_none` | unitario | Mutación de `env.py` a `target_metadata = MetaData()` ⇒ `AssertionError: target_metadata in ...env.py MUST stay literally None (found Call(func=Name(id='MetaData', args=[], keywords=[])))` | `3 passed` tras restaurar |

El RED de 0.1 **enumera los dos identificadores de revisión**, no sólo su cantidad, que es lo que el
requirement exige.

### Corrección a la receta de la tarea 0.1 (H1)

La tarea pide un archivo temporal con `down_revision = "e6f7a8b9c0d1"`. **Eso no bifurca nada**:
`e6f7a8b9c0d1` es el head actual y no tiene hijos, así que un hijo nuevo extiende la cadena de forma
lineal y `get_heads()` devuelve `['deadbeef0001']` — un solo head. Corrido literalmente: `3 passed`,
o sea RED falso. Se apuntó el archivo temporal a `d5e6f7a8b9c0` (el padre de `e6f7a8b9c0d1`), que
`e6f7a8b9c0d1` ya reclama, y recién ahí hay dos heads.

Segundo dato, contra la intuición: el prefijo `_` del nombre **no** excluye el archivo. El filtro de
Alembic es `_only_source_rev_file = re.compile(r"(?!\.\#|__init__)(.*\.py)$")`, así que
`_tmp_second_head.py` se carga igual. La primera hipótesis del falso verde (que Alembic ignoraba el
archivo) era equivocada y se descartó mirando el fuente de la librería.

El archivo temporal fue borrado y su `__pycache__` también; `git status` no lo muestra.

---

## Fase 1 (U1): dominio — `ConversationId`, entidades, puerto y proyecciones

Tareas 1.1 a 1.8 marcadas `[x]`.

### Evidencia TDD — Fase 1

| Test | Tipo | RED real (mensaje) | GREEN real |
|---|---|---|---|
| `test_conversation_id_rejects_empty_value` | unitario | **RED 1** (símbolo ausente): `ModuleNotFoundError: No module named 'mobeats_kb.domain.entities.conversation'`. **RED 2** (razón declarada): con los VO creados pero SIN `__post_init__` ⇒ `Failed: DID NOT RAISE <class 'ValueError'>` | `8 passed in 0.07s` |
| `test_conversation_id_generate_returns_uuid4_string` | unitario | idem RED 1 | `8 passed` |
| `test_conversation_entities_are_frozen` | unitario | idem RED 1 | `8 passed` |
| `test_conversation_message_id_follows_the_same_mould` | unitario | `Failed: DID NOT RAISE <class 'ValueError'>` (mismo RED 2) | `8 passed` |
| `test_conversation_projections_never_expose_owner_sub_or_org_id` | unitario | **RED**: `ModuleNotFoundError: No module named 'mobeats_kb.ports.conversation_repository_port'`. **Mutación**: `owner_sub: str` agregado a `ConversationSummary` ⇒ `AssertionError: ConversationSummary exposes ['owner_sub'] — an IdP subject identifies a real person across systems...` (3 failed / 9 passed) | `12 passed in 0.09s` tras restaurar |
| `test_conversation_list_item_exposes_only_id_title_updated_at_message_count` | unitario | Misma mutación ⇒ `AssertionError: ConversationSummary must expose exactly those four fields, got ['id', 'message_count', 'owner_sub', 'title', 'updated_at']` | `12 passed` |
| `test_lint_imports_conversation_port_types_connection_under_type_checking` | unitario + gate | **Mutación A** (import en runtime): test ⇒ `AssertionError: conversation_repository_port.py:58 imports sqlalchemy — this breaks uv run lint-imports (the ports purity contract)...`; gate ⇒ `mobeats_kb.ports is not allowed to import sqlalchemy: - mobeats_kb.ports.conversation_repository_port -> sqlalchemy (l.58)`. **Mutación B**: import BAJO `TYPE_CHECKING` ⇒ el gate rompe igual, `-> sqlalchemy (l.61)` | `12 passed` y `Contracts: 3 kept, 0 broken` con el puerto sin `sqlalchemy` |
| `test_lint_imports_conversation_domain_stays_pure` | unitario | idem RED del módulo | `12 passed` |
| `test_conversation_repository_port_is_abstract_with_seven_methods` | unitario | idem RED del módulo | `12 passed` |
| `test_every_port_method_repeats_the_transaction_lifecycle_contract` | unitario | idem RED del módulo | `12 passed` |

Suite de la fase: `uv run pytest -v tests/unit/test_conversation_entity.py tests/unit/test_conversation_repository_port.py` ⇒ **`20 passed in 0.19s`**.

---

## Fase 2 (U2): migración `f7a8b9c0d1e2`

Tareas 2.1, 2.2, 2.3, 2.4, 2.5 marcadas `[x]`. **La 2.6 queda SIN marcar**: es la verificación con
el gate ON y los cuatro servicios arriba, y no se pudo correr.

### Evidencia TDD — Fase 2: doce tests escritos, cero ejecutados

**Strict TDD no puede producir un RED real para un test que se saltea.** Todas las filas de abajo
dicen lo mismo y lo dicen explícitamente: escrito, no ejecutable localmente, sin RED observado,
primera ejecución en CI. No se corrió ninguna de las mutaciones declaradas para estas tareas.

| Test (`tests/integration/test_conversations_migration.py`) | Requirement / escenario | Estado local |
|---|---|---|
| `test_rls_enabled_and_forced_on_conversation_tables` | RLS habilitada y forzada en las dos tablas | escrito, no ejecutable localmente — sin RED observado, primera ejecución en CI |
| `test_conversation_policies_reference_both_gucs_with_nullif` | las dos políticas nombran los dos GUC con NULLIF | escrito, no ejecutable localmente — sin RED observado, primera ejecución en CI |
| `test_conversation_messages_policy_includes_owner_sub_term` | la política de la hija incluye el término `owner_sub` | escrito, no ejecutable localmente — sin RED observado, primera ejecución en CI |
| `test_conversations_activity_index_covers_org_owner_project_updated_at` | el índice de actividad con las columnas esperadas | escrito, no ejecutable localmente — sin RED observado, primera ejecución en CI |
| `test_conversation_updated_at_trigger_is_depth_guarded` | el trigger está guardado por `pg_trigger_depth` | escrito, no ejecutable localmente — sin RED observado, primera ejecución en CI |
| `test_conversation_messages_composite_fk_has_three_columns` | la FK de la hija tiene exactamente tres columnas | escrito, no ejecutable localmente — sin RED observado, primera ejecución en CI |
| `test_conversations_unique_tuple_backs_the_composite_fk` | (agregado) `UNIQUE (id, org_id, owner_sub)` en el padre | escrito, no ejecutable localmente — sin RED observado, primera ejecución en CI |
| `test_turn_index_unique_constraint_admits_zero` | (agregado) `UNIQUE (conversation_id, turn_index)` admite `turn_index = 0` | escrito, no ejecutable localmente — sin RED observado, primera ejecución en CI |
| `test_conversation_delete_is_denied_by_grants` | `GRANT` sin `DELETE` (desvío C) | escrito, no ejecutable localmente — sin RED observado, primera ejecución en CI |
| `test_conversation_select_insert_update_are_granted` | (agregado) el negativo de arriba no pasa en vacío | escrito, no ejecutable localmente — sin RED observado, primera ejecución en CI |
| `test_conversation_migration_downgrade_removes_everything_and_upgrade_restores` | downgrade explícito a `e6f7a8b9c0d1` y vuelta a head | escrito, no ejecutable localmente — sin RED observado, primera ejecución en CI |
| `test_conversation_downgrade_loses_persisted_rows_by_design` | la pérdida de datos es un hecho declarado | escrito, no ejecutable localmente — sin RED observado, primera ejecución en CI |

Salida verbatim de la corrida, con la línea del `format_skip_summary` incluida:

```
tests/integration/test_conversations_migration.py::test_rls_enabled_and_forced_on_conversation_tables SKIPPED [  8%]
... (12 de 12 SKIPPED)
============================ integration coverage =============================

12 integration test(s) were SKIPPED - Docker/testcontainers unavailable. The suite reported success WITHOUT exercising them. Set KB_REQUIRE_INTEGRATION=1 to make this a failure.
============================= 12 skipped in 6.07s =============================
```

**Conteo: 0 passed / 12 skipped.** Una suite verde acá no significa nada.

Se verificó además que el gate duro haría fallar CI si los servicios no estuvieran:
`KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_conversations_migration.py` ⇒
**exit code 1**, con `12 integration test(s) did not run while KB_REQUIRE_INTEGRATION is enabled:`
y los 12 node ids enumerados. Es decir: estos tests no pueden colarse salteados en el pipeline.

### Verificación parcial que SÍ fue posible sin PostgreSQL

`alembic upgrade e6f7a8b9c0d1:f7a8b9c0d1e2 --sql` (modo offline, sin conexión) renderiza la
migración entera. **Qué prueba:** que el módulo importa, que la revisión se encadena sobre
`e6f7a8b9c0d1`, y el ORDEN exacto de statements. **Qué NO prueba:** que PostgreSQL acepte el DDL, ni
que las políticas filtren, ni que los grants nieguen. No sustituye a un solo test de integración.

Orden emitido, verificado statement por statement: `CREATE TABLE conversations` (con
`org_id uuid NOT NULL REFERENCES orgs(id)`, `CHECK (owner_sub <> '')`,
`UNIQUE (id, org_id, owner_sub)`, `FOREIGN KEY (project_id, org_id) REFERENCES projects(id, org_id)`)
→ `CREATE TABLE conversation_messages` (con `UNIQUE (conversation_id, turn_index)` y
`FOREIGN KEY (conversation_id, org_id, owner_sub) REFERENCES conversations(id, org_id, owner_sub)`)
→ `CREATE INDEX ix_conversations_owner_activity ON conversations (org_id, owner_sub, project_id, updated_at DESC)`
→ `CREATE OR REPLACE FUNCTION conversations_touch_updated_at()`
→ `CREATE TRIGGER conversations_set_updated_at BEFORE UPDATE ... FOR EACH ROW WHEN (pg_trigger_depth() = 0)`
→ `GRANT SELECT, INSERT, UPDATE ON conversations TO mobeats_app` y el mismo para la hija, **sin
`DELETE`** → `ENABLE` y `FORCE ROW LEVEL SECURITY` en las dos → las dos políticas `FOR ALL` con
`USING` y `WITH CHECK` **idénticos** y `NULLIF(current_setting(..., true), '')` en los dos ejes.

El `downgrade` renderiza en orden inverso: política hija → política padre → trigger → función →
`DROP INDEX ix_conversations_owner_activity` → `DROP TABLE conversation_messages` →
`DROP TABLE conversations`.

`turn_index` es **base 0** y la migración lo respeta: no lleva `CHECK` alguno (un `> 0` rechazaría
el primer turno de toda conversación) y la constraint `UNIQUE (conversation_id, turn_index)` admite
el 0. `test_turn_index_unique_constraint_admits_zero` lo fija — cuando corra.

El `NULLIF` de `owner_sub` lleva su razón real en el comentario de la propia migración: no es
defensa contra un cast que revienta (`text` no necesita cast), es que `owner_sub = ''` **matchearía**
una fila cuyo dueño sea literalmente la cadena vacía, mientras `owner_sub = NULL` es falso para
todas. El comentario dice explícitamente que no se "simplifique".

---

## Los cinco gates

| Gate | Resultado real |
|---|---|
| `uv run ruff check .` | `All checks passed!` |
| `uv run ruff format --check .` | `301 files already formatted` (tres archivos nuevos necesitaron `ruff format`; se corrió y se re-verificó) |
| `uv run mypy src` | `Success: no issues found in 141 source files` |
| `uv run lint-imports` | `Contracts: 3 kept, 0 broken.` |
| `uv run pytest -v` (suite completa) | `1274 passed, 270 skipped, 9 warnings in 1532.34s (0:25:32)`, exit code **0**, cero `FAILED` y cero `ERROR`. **Y la línea que importa:** `268 integration test(s) were SKIPPED - Docker/testcontainers unavailable. The suite reported success WITHOUT exercising them. Set KB_REQUIRE_INTEGRATION=1 to make this a failure.` |

**Cómo hay que leer ese "1274 passed".** De los 270 salteados, 268 son de integración y 12 de esos
268 son los de esta fase 2. La suite salió 0 sin haber ejercitado una sola política de RLS, ni un
grant, ni el round-trip de la migración. La línea de `format_skip_summary` está reproducida arriba
verbatim justamente porque su presencia es la evidencia de que el verde es parcial.

Cobertura de los módulos nuevos, que dice lo mismo con otro instrumento:

| Módulo | Cobertura | Lectura |
|---|---|---|
| `domain/entities/conversation.py` | **100%** | ejercitado por los tests unitarios |
| `ports/conversation_repository_port.py` | **100%** | ídem |
| `domain/value_objects/ids.py` | 78% | las 15 líneas sin cubrir son de los **cinco VO preexistentes** (`OrgId`…`UserId`, líneas 20-104); `ConversationId` y `ConversationMessageId` quedan cubiertos |
| `versions/20260820_0001_f7a8b9c0d1e2_create_conversations.py` | **0%** (30 de 30 statements sin ejecutar, líneas 90-270) | **la migración no corrió ni una vez.** Es el número más honesto de esta corrida |

---

## Desvíos respecto del diseño y de tasks.md

**D1 — La receta del RED de la tarea 0.1 no bifurca la cadena.** Corregida usando
`d5e6f7a8b9c0`. Detalle arriba y en `tasks.md` §Hallazgos de apply (H1). Sin impacto en el
entregable; sí en la instrucción.

**D2 — El puerto no importa `AsyncConnection`, ni siquiera bajo `TYPE_CHECKING`.** El diseño
(Decisión 8) y el requirement `puerto-de-conversacion-corre-dentro-de-transaccion-ajena` piden dos
cosas incompatibles: importar `AsyncConnection` bajo `TYPE_CHECKING` **y** que `uv run lint-imports`
dé exit 0. Medido: con el import bajo `TYPE_CHECKING` el gate rompe igual
(`mobeats_kb.ports is not allowed to import sqlalchemy: -> sqlalchemy (l.61)`). import-linter 2.11 /
grimp 3.14 recogen los imports de `TYPE_CHECKING` como cualquier otro, y el escape
`exclude_type_checking_imports` es un interruptor único de sesión, `False` por defecto, que relajaría
los tres contratos del paquete entero — y `pyproject.toml` no está en el ledger de archivos de este
cambio.

Resolución: se cumple la **aceptación** (gate en verde, contrato hexagonal intacto) y se descarta el
**mecanismo**. El puerto no nombra ningún tipo de conexión, igual que `SourceRepositoryPort`, que
tampoco declara constructor ni tipo de infraestructura. El tipo de la conexión pasa al adaptador de
la Fase 4, la capa habilitada a importar el SDK. Las entidades siguen bajo `TYPE_CHECKING` por la
razón ordinaria (`mobeats_kb.domain` sí es dependencia permitida de `ports`).

El test conserva el nombre `test_lint_imports_conversation_port_types_connection_under_type_checking`
porque es el id de verificación de la spec, pero su cuerpo afirma el invariante real: `sqlalchemy`
no aparece en NINGÚN import del puerto. **`sdd-verify` debe evaluar ese escenario contra este
hallazgo, no contra la letra del texto.** Consecuencia para la Fase 4: el contrato de ciclo de vida
del constructor vive en el docstring de la clase del puerto y el `__init__` real es del adaptador.

**D3 — Se agregó `ConversationMessageId`.** La tarea 1.2 nombra sólo `ConversationId`, y ni el
diseño ni la spec dicen de qué tipo es `ConversationMessage.id`. Alternativas: (a) tipar el id del
turno con `ConversationId` — conflaciona dos espacios de ids que viajan juntos en el mismo INSERT y
que la FK compuesta no distingue si se los intercambia en un `WHERE`; (b) `str` pelado — contradice
"ids como VO tipados" de la tarea 1.3 y rompe la paridad con `Chunk.id: ChunkId`, que es la regla de
todas las entidades del repo; (c) agregar el VO al `ids.py` ya inventariado. Se tomó **(c)**: es
aditivo, no agrega archivos al ledger y usa el mismo molde. Cubierto por
`test_conversation_message_id_follows_the_same_mould`.

**D4 — `ConversationMessage.sources` es `tuple[dict[str, object], ...]`, no `list`.** La proyección
`ConversationTurn.sources` sí es `list[dict[str, object]]`, como pide el diseño. En la ENTIDAD un
default de lista exige `field(default_factory=list)`, que le entrega un atributo mutable a todo el
que tenga una instancia "frozen"; la tupla mantiene honesta la inmutabilidad que el escenario
`las entidades son inmutables` afirma.

**D5 — Tests agregados más allá de los nombrados.** Fase 0 y 1 tienen tests extra (defaults al
final, ausencia de `turn_index`, `owner_sub` sin VO, `ConversationRef` con un solo campo, los siete
métodos abstractos, el contrato de ciclo de vida en cada docstring). Fase 2 agrega tres
(`test_conversations_unique_tuple_backs_the_composite_fk`,
`test_turn_index_unique_constraint_admits_zero`,
`test_conversation_select_insert_update_are_granted`; el último existe para que el negativo del
`GRANT` no pase en vacío). Ningún archivo nuevo: todos viven en los tres archivos ya inventariados.

---

## Frontera de rollback

Tres unidades revertibles por separado, en este orden inverso:

1. **Fase 2**: borrar `versions/20260820_0001_f7a8b9c0d1e2_create_conversations.py` y
   `tests/integration/test_conversations_migration.py`. Contra una base ya migrada, primero
   `alembic downgrade e6f7a8b9c0d1` (**borra las conversaciones persistidas**, pérdida declarada) y
   después el revert de código.
2. **Fase 1**: borrar `domain/entities/conversation.py`, `ports/conversation_repository_port.py`,
   los dos archivos de test, y quitar los dos VO de `ids.py`. Nada consume nada de esto todavía.
3. **Fase 0**: borrar `tests/unit/test_alembic_single_head.py` y `tests/fixtures/alembic_two_heads/`.
   Cero producción tocada.

Ninguna de las tres toca código vivo: no hay una sola línea modificada en un módulo que ya tuviera
consumidores. `env.py` fue mutado y restaurado.

## Frontera de PR

- Modo: **single PR** (`delivery_strategy: single-pr`, `Chain strategy: pending` — ninguna cadena
  aplica; #2b-2 es un change SDD separado).
- Unidad de trabajo de esta corrida: U0 + U1 + U2 de un PR que abarcará las nueve fases.
- **Cero commits creados**, por instrucción: la Fase 8 corre `review-start` sobre el árbol sucio.

## Lo que falta

Fases 3 a 8 (46 tareas), más la tarea **2.6**, que sólo se cierra corriendo
`KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_conversations_migration.py`
con pgvector, valkey, minio y opensearch arriba, y registrando `12 passed / 0 skipped`.

---

# Corrida 2 — Fases 3, 4 y 5

> Alcance de esta corrida: **Fases 3 (U3), 4 (U4) y 5 (U5)**. La Fase 6 **NO se empezó**, por
> instrucción explícita.
> **Cero commits** otra vez: la Fase 8 corre `review-start` sobre el árbol SUCIO antes del primer
> commit, y adelantar un commit destruye ese orden.
> Strict TDD: **ON**. Comentarios y docstrings de `apps/backend` en inglés; artefactos openspec en
> español neutro.
>
> **Estado del stack de integración: sin cambios respecto de la corrida 1.** Docker Desktop
> APAGADO; los cuatro puertos (5432, 6379, 9000, 9200) verificados **cerrados** al empezar. Decisión
> aprobada para esta corrida: implementar ahora, primera ejecución real de la capa de integración en
> CI con `KB_REQUIRE_INTEGRATION=1` y los cuatro servicios arriba. **Ninguna evidencia de RED fue
> fabricada.** Todo test de integración se reporta como *escrito, no ejecutado*.

## Resumen de la corrida 2

**31 de 63 tareas** marcadas (eran 17). Se agregaron **14**: 3.1-3.5, 4.1-4.3 y 5.1-5.6.

| Fase | Tareas marcadas | Tareas abiertas | Estado |
|---|---|---|---|
| Fase 3 (U3) | 3.1-3.5 (5/6) | **3.6** | Implementada y verificada en su mitad unitaria. 3.6 abierta: su mitad de integración no corrió |
| Fase 4 (U4) | 4.1-4.3 (3/10) | **4.4-4.10** | Adaptador implementado. Lo unitario está verificado con RED real y 5 mutaciones corridas; los 17 tests de RLS quedaron **escritos y salteados** |
| Fase 5 (U5) | 5.1-5.6 (6/9) | **5.7-5.9** | Título, schemas, router e `include_router` implementados y verificados. Los 17 tests de endpoints quedaron **escritos y salteados** |

**Lectura honesta del reparto.** La Fase 5 es la mejor verificada de todo el cambio: `derive_title`
es una función pura y sus 16 tests corren en 0.06 s sin nada montado. La Fase 4 es la peor: es casi
enteramente verificada por integración, y lo que se pudo probar localmente son **guards de forma**
sobre las constantes SQL más el comportamiento del adaptador con una conexión simulada. Ninguno de
esos guards prueba que una política de RLS filtre una fila.

## Archivos tocados en la corrida 2

| Archivo (relativo a `apps/backend/`) | Acción | Qué se hizo |
|---|---|---|
| `src/mobeats_kb/infrastructure/persistence/postgres/tenant_guc.py` | Modificar | `+ _SET_USER_SUB` y una tercera ejecución. **Firma intacta** — `Claims.sub` ya existía y ya llegaba a todos los callers, así que cero cambios en los cinco routers y cero en el worker |
| `src/mobeats_kb/api/dependencies/rbac.py` | Modificar | Guarda de `sub` vacío dentro de `_dep`, **antes** de `rbac.authorize` ⇒ 403 `problem+json` |
| `tests/unit/test_require_dependency.py` | Modificar | `+ 3` tests (spy de conexión para el tercer GUC; spy del session factory para la guarda; triangulación de que el spy es alcanzable). **Append puro**: `git diff --stat` da `217 insertions(+), 0 deletions` — el guardrail existente no se tocó |
| `tests/integration/test_guc_runtime_wiring.py` | Modificar | `+ 1` test: `test_user_sub_guc_does_not_leak_across_pooled_connections`. **Desvío de ledger declarado — ver H4** |
| `src/mobeats_kb/infrastructure/persistence/postgres/conversation_repository.py` | Crear | Adaptador: 8 constantes `sa.text` a nivel de módulo, `AsyncConnection` sólo bajo `TYPE_CHECKING`, `RETURNING id::text`, `CAST(:x AS jsonb)` + `json.dumps`, `project_id` en el `WHERE`, traducción de SQLSTATE `23505`, cero modelos declarativos |
| `tests/unit/test_conversation_repository_port.py` | Modificar | `+ 11` tests de la Fase 4 (spy de ciclo de vida, detector de `RETURNING` vacío, traducción del conflicto y su triangulación, 3 guards de forma, inversión de la página, `None` sin segunda lectura) |
| `tests/integration/test_conversation_persistence_rls.py` | Crear | **17 tests — ninguno ejecutado.** Los cuatro negativos de RLS, la FK de tres columnas por los dos ejes, la constraint de unicidad, el consumidor del GUC, actividad/`updated_at`, contenido del turno, la trampa 3 y el `EXPLAIN` del plan |
| `src/mobeats_kb/application/services/conversation_title.py` | Crear | `derive_title` (pura, total, idempotente), `CONVERSATION_TITLE_MAX_LEN = 80`, `CONVERSATION_TITLE_FALLBACK` |
| `tests/unit/test_conversation_title.py` | Crear | **16 tests, todos ejecutados y verdes** |
| `src/mobeats_kb/api/schemas/conversations.py` | Crear | Los cinco modelos + las cuatro constantes de cota. `title` se recorta ANTES de validar el largo |
| `src/mobeats_kb/api/routers/conversations.py` | Crear | Listado, detalle y renombrado, los tres con `Depends(require(Action.READ))`; siete pasos del composition root; `None` ⇒ 404 |
| `src/mobeats_kb/api/main.py` | Modificar | `+ conversations` en el import y `+ include_router(conversations.router, tags=["conversations"])` |
| `tests/unit/test_conversations_endpoint.py` | Crear | **30 tests, todos ejecutados y verdes** |
| `tests/integration/test_conversation_endpoints.py` | Crear | **17 tests — ninguno ejecutado.** Listado, detalle, renombrado, 404-no-403, tenencia desde los claims y la corroboración a nivel de statement de la guarda de `sub` |

`apps/frontend/**`: **cero archivos tocados**, confirmado por `git status --porcelain` (ninguna ruta
de `apps/frontend` figura). `env.py` sigue intacto: `target_metadata = None`, cero modelos
declarativos.

---

## Fase 3 (U3): tercer GUC + guarda de `sub` vacío

Tareas 3.1, 3.2, 3.3, 3.4 y 3.5 marcadas `[x]`. **3.6 queda abierta.**

### Evidencia TDD — Fase 3

| Test | Tipo | Safety net | RED real (mensaje) | GREEN real | Mutación |
|---|---|---|---|---|---|
| `test_set_tenant_guc_sets_current_user_sub_as_set_local` | unitario | 11/11 previos verdes | `AssertionError: set_tenant_guc MUST execute THREE statements (org_id, project_ids, user_sub); got 2: ["SELECT set_config('app.current_org_id', :org, true)", "SELECT set_config('app.current_project_ids', :pids, true)"]` | `12 passed in 6.35s` | **CORRIDA:** tercer statement a `SET` global ⇒ `AssertionError: the user_sub GUC MUST be set with set_config(..., true) — the SET LOCAL form. Got: 'SET app.current_user_sub = :sub'`. Restaurado ⇒ `12 passed` |
| `test_empty_sub_claim_returns_403_before_opening_transaction` | unitario | 12/12 verdes | `AssertionError: an empty 'sub' claim MUST be refused with 403, got 500: {"type":"about:blank","title":"Internal Server Error",...}` + `RuntimeError: the transaction MUST NOT have been opened` (el spy del session factory SÍ se invocó) | `14 passed in 3.38s` | **≡ RED:** la guarda es el delta de producción completo, así que el árbol sin guarda ES la mutación |
| `test_non_empty_sub_claim_reaches_the_session_factory` | unitario | — | pasa desde el principio: describe el comportamiento correcto preexistente | `14 passed` | Es la **triangulación** del anterior: sin él, `spy.calls == []` también valdría si el handler nunca tocara el factory |
| `test_user_sub_guc_does_not_leak_across_pooled_connections` | integración | — | **Escrito, NO ejecutable localmente — sin RED observado, primera ejecución en CI.** `1 skipped` | — | NO corrida |

### Verificación de no-regresión (tarea 3.5) — `grep` real, no lectura del diseño

```
grep -rn 'sub=' apps/backend/src --include=*.py
  src/mobeats_kb/api/dependencies/rbac.py:171          ← comentario nuevo, no código
  src/mobeats_kb/infrastructure/adapters/auth/oidc_adapter.py:323   sub=str(payload["sub"])
  src/mobeats_kb/infrastructure/persistence/postgres/tenant_guc.py:56  ← comentario nuevo
  src/mobeats_kb/infrastructure/workers/ingest.py:142  sub="worker"
  src/mobeats_kb/infrastructure/workers/ingest.py:176  sub="worker"

grep -rn 'sub=""' apps/backend/tests --include=*.py
  tests/unit/test_require_dependency.py:754   ← el test nuevo, y nada más
```

Los dos únicos literales de valor son los `"worker"` del worker, y `grep -rn 'require(' src/mobeats_kb/infrastructure/workers/`
da **cero** resultados: el worker no pasa por `require`, así que la guarda no lo puede alcanzar.
Confirmado además por el safety net completo de `tests/unit`: **`1180 passed in 983.89s`** después de
las dos ediciones de la Fase 3, sin un solo fallo.

**Consecuencia declarada y aceptada:** las transacciones del worker ahora setean
`app.current_user_sub = 'worker'`. Inocuo — ninguna política de `sources`/`chunks` consume ese GUC y
el worker nunca toca las tablas de conversación — y es exactamente la razón por la que la guarda de
`sub` vacío vive en `require(action)` y **no** dentro de `set_tenant_guc`: un `raise` ahí acoplaría un
worker de fondo a un código de estado HTTP.

### Por qué la aserción primaria de 3.3 es un spy del session factory

El requirement dice "antes de abrir la transacción". Un spy de **statements** sólo puede probar "no
corrió ningún statement de negocio", que también es verdad si la transacción se abrió y se cerró
vacía — una afirmación más débil que la que el escenario hace. Invocar el `sessionmaker` **es** el
instante en que empieza la frontera transaccional, así que espiarlo prueba literalmente lo que el
nombre del test declara. Y es unitario: no se auto-saltea. La corroboración a nivel de conexión sobre
las cuatro rutas quedó escrita en la Fase 5 (5.8) y **no se ejecutó**.

---

## Fase 4 (U4): adaptador Postgres + integración de RLS de dos ejes

Tareas 4.1, 4.2 y 4.3 marcadas `[x]`. **4.4 a 4.10 quedan abiertas** — su verificación es de
integración y no corrió.

### Evidencia TDD — Fase 4, parte ejecutada (unitaria)

RED común de los 8 tests escritos antes del adaptador:
`ModuleNotFoundError: No module named 'mobeats_kb.infrastructure.persistence.postgres.conversation_repository'`
⇒ **`8 failed, 12 passed`**. GREEN tras crear el adaptador: **`20 passed in 0.45s`**; con los tres
guards y la traducción del conflicto agregados después, **`23 passed`**.

| Test | Qué prueba | Mutación corrida y mensaje real |
|---|---|---|
| `test_conversation_repository_never_commits_or_rollbacks` | Los siete métodos, con `commit`/`rollback`/`begin` EXPUESTOS en el spy a propósito, no los tocan; y emiten exactamente 8 statements | — |
| `test_conversation_repository_does_not_set_tenant_guc` | Ningún statement contiene `set_config`, `SET LOCAL` ni `app.current_` | — |
| `test_insert_message_raises_when_returning_yields_no_row` | **Tarea 4.3.** `RETURNING` vacío ⇒ `RuntimeError` que nombra el agregado | **CORRIDA:** `raise` reemplazado por `return InsertedMessageRef(id="", turn_index=0)` ⇒ `Failed: DID NOT RAISE <class 'RuntimeError'>` |
| `test_insert_message_reports_the_server_assigned_turn_index` | Triangulación: el camino feliz lee las DOS columnas; `turn_index == 0` es valor legítimo, no ausencia | — |
| `test_insert_message_translates_unique_violation_into_conflict_error` | SQLSTATE `23505` ⇒ `ConversationTurnConflictError` | **CORRIDA:** traducción anulada ⇒ `sqlalchemy.exc.DBAPIError: (…_FakeOrig) driver error, SQLSTATE 23505` sube sin traducir |
| `test_insert_message_does_not_swallow_other_database_errors` | Triangulación: `23514` (check violation) propaga como sí mismo | **CORRIDA:** `except` a manta ⇒ `ConversationTurnConflictError: A turn with the computed turn_index already exists…` para un error que no es de unicidad |
| `test_insert_message_sql_numbers_the_turn_with_the_aggregate` | **Trampa 3, mitad de forma.** El agregado está presente y no hay `GROUP BY` | **CORRIDA (RED real por mutación del árbol):** agregado ⇒ literal `0` ⇒ `AssertionError: the turn number MUST come from COALESCE(MAX(m.turn_index) + 1, 0). Without the aggregate the source SELECT yields ZERO rows…` |
| `test_list_conversations_sql_counts_with_correlated_subquery_not_group_by` | **Trampa 2, guard de forma.** Sin `GROUP BY`, sin `JOIN`, con subconsulta correlacionada en `m.conversation_id = c.id`, orden `c.updated_at DESC` | **CORRIDA:** reescrita a `LEFT JOIN … GROUP BY c.id, c.title, c.updated_at` ⇒ `AssertionError: _LIST_CONVERSATIONS_SQL MUST NOT aggregate before the LIMIT.` |
| `test_list_turns_sql_reads_the_most_recent_page_descending` | **Trampa 1, guard de forma.** `ORDER BY turn_index DESC` + `LIMIT :limit` | **CORRIDA:** `DESC`→`ASC` ⇒ `AssertionError: _LIST_TURNS_SQL MUST read the page DESC (newest first) and let the adapter reverse it.` |
| `test_get_own_detail_returns_turns_in_ascending_order` | **Trampa 1, mitad de comportamiento.** Filas simuladas DESC (2,1,0) ⇒ proyección `[0, 1, 2]`, y `turns` es `tuple` | — |
| `test_get_own_detail_returns_none_when_no_visible_conversation` | Cabecera invisible ⇒ `None` **y una sola sentencia**: no se leen los turnos de un padre que el caller no ve | — |
| `test_find_own_returns_none_when_the_row_is_not_visible` | La rama de la que dependen TODOS los 404 del cambio: fila invisible ⇒ `None`, un solo `SELECT`, y **sin `FOR UPDATE`** (tomarlo lo dejaría tomado durante los 5-30 s de generación) | **CORRIDA (RED real por mutación del árbol):** `return None` ⇒ `return ConversationRef(id="")` ⇒ `AssertionError: an invisible conversation MUST be reported as None, not as an empty projection; got ConversationRef(id='')`. Restaurado ⇒ verde |
| `test_find_own_returns_the_canonical_id_from_the_row` | Triangulación: el caso visible lee el id **de la fila**, no del string del caller (RISK-001). Sin él, un adaptador que devolviera siempre `None` pasaría el anterior | — |

### Evidencia TDD — Fase 4, parte NO ejecutada (integración)

`tests/integration/test_conversation_persistence_rls.py`: **17 tests escritos, 0 ejecutados.**
Línea de `format_skip_summary`, verbatim:

`17 integration test(s) were SKIPPED - Docker/testcontainers unavailable. The suite reported success WITHOUT exercising them. Set KB_REQUIRE_INTEGRATION=1 to make this a failure.`

Verificado que el gate duro los enforcea:
`KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_conversation_persistence_rls.py` ⇒
**exit code 1**, con los 17 node ids enumerados.

Los 17, **todos escritos, no ejecutados — sin RED observado, primera ejecución en CI**:
`test_conversations_rls_isolates_orgs`,
`test_owner_a_cannot_read_owner_b_conversation_or_messages_same_org`,
`test_insert_with_foreign_owner_sub_rejected_by_with_check`,
`test_conversations_without_user_sub_guc_returns_zero_rows_not_error`,
`test_conversations_with_empty_user_sub_guc_returns_zero_rows`,
`test_composite_fk_prevents_message_with_foreign_owner_sub`,
`test_composite_fk_prevents_cross_tenant_message`,
`test_duplicate_turn_index_rejected_by_unique_constraint`,
`test_current_user_sub_guc_is_consumed_by_at_least_one_policy`,
`test_conversation_update_advances_updated_at_via_trigger`,
`test_message_insert_alone_does_not_advance_parent_updated_at`,
`test_list_orders_by_activity_after_new_turn_on_older_conversation`,
`test_persisted_turn_keeps_confidence_and_retrieval_agreement`,
`test_persist_turn_with_null_answer_succeeds_and_is_readable`,
`test_insert_conversation_returns_id_from_returning_clause`,
`test_insert_message_into_brand_new_conversation_persists_turn_zero`,
`test_list_conversations_plan_scans_activity_index_without_aggregate_node`.

**Las tres mutaciones de §Trampas que exigían Postgres NO se corrieron.** Lo que se corrió en su
lugar son los guards de forma de la tabla anterior, y la distinción importa: retirar el agregado del
`INSERT ... SELECT` hace fallar el guard **textual**, pero **nadie observó** que Postgres inserte
cero filas.

---

## Fase 5 (U5): título, schemas, router de conversaciones, `include_router`

Tareas 5.1, 5.2, 5.3, 5.4, 5.5 y 5.6 marcadas `[x]`. **5.7, 5.8 y 5.9 quedan abiertas.**

### Evidencia TDD — Fase 5, `derive_title` (16 tests, todos ejecutados)

RED: `ModuleNotFoundError: No module named 'mobeats_kb.application.services.conversation_title'` ⇒
**`16 failed in 0.25s`**. GREEN: **`16 passed in 0.06s`**.

| Test | Qué prueba | Mutación corrida |
|---|---|---|
| `test_title_from_short_question_is_trimmed_verbatim` | `"  ¿Qué es un acorde?  "` ⇒ `"¿Qué es un acorde?"` | — |
| `test_title_from_short_question_carries_no_ellipsis` | La elipsis SÓLO cuando hubo truncado | — |
| `test_title_at_exactly_the_maximum_length_is_not_truncated` | El borde exacto: 80 es verbatim. El off-by-one es el defecto más probable de la función y es invisible sin aserción en el límite | — |
| `test_title_from_long_question_cuts_at_word_boundary_with_ellipsis` | Cuerpo ≤ 80, prefijo de la pregunta, sin espacio final, y el carácter siguiente en la pregunta es un espacio (o sea el corte cayó en frontera de palabra) | — |
| `test_title_from_single_long_token_cuts_at_character_boundary` | 200 caracteres sin espacios ⇒ cuerpo de **exactamente** 80 + `…` | **CORRIDA:** rama de corte duro anulada ⇒ `AssertionError: with no word boundary the cut is at exactly 80 characters; got 79 in 'aaa…'`. **La predicción de `tasks.md` era otra** ("título vacío o de 200 chars"): el defecto real es 79, porque `window[:boundary]` con `boundary = -1` recorta un carácter. El test lo atrapa igual |
| `test_title_from_blank_question_falls_back_to_constant` | `""`, `"   "`, `"\t\n  \r"` ⇒ la constante de fallback | **CORRIDA:** fallback anulado ⇒ `AssertionError: assert '' == 'Untitled conversation'` |
| `test_title_fallback_fits_the_schema_bounds` | El fallback satisface las mismas cotas que un título del cliente (`1..80`), o sería un título que el servidor puede escribir y el cliente no puede reenviar | — |
| `test_title_collapses_internal_whitespace` | `"¿Qué  es\tun\nacorde?"` ⇒ `"¿Qué es un acorde?"` | — |
| `test_derive_title_is_idempotent` | Re-derivar no cambia nada y **no agrega una segunda elipsis** | — |
| `test_conversation_title_derivation_does_not_invoke_llm_port` | Spy que implementa `LLMPort` y levanta si se lo llama: **cero** invocaciones. Se afirma además que el spy ES un `LLMPort`, así que el test no puede pasar porque el puerto no se pudiera implementar | — |
| `test_derive_title_takes_only_the_question_and_returns_a_string` | La firma es parte del contrato: un parámetro, síncrona (una firma `async` implicaría I/O que no hace) | — |
| `test_derive_title_never_returns_empty_or_over_length` | Parametrizado sobre 5 entradas que cubren las cuatro ramas: nunca vacío, nunca más de 80 + la elipsis | **CORRIDA (con la del fallback):** `AssertionError: derive_title returned an empty title for '   '` |

### Evidencia TDD — Fase 5, endpoints (30 tests unitarios, todos ejecutados)

RED: la ruta no existía —
`AssertionError: '/projects/{project_id}/conversations' is not registered. Registered paths: ['/auth/logout', '/documents/generate', '/health', '/projects', '/projects/{project_id}/sources', …]`
⇒ **`28 failed in 4.50s`**. GREEN tras schemas + router + `include_router`: **`30 passed`**.

| Test | Qué prueba | Mutación corrida |
|---|---|---|
| `test_conversation_routes_are_nested_under_projects` | Las tres rutas existen y **toda** ruta con `conversations` empieza con `/projects/{project_id}/` | — |
| `test_conversation_router_is_included_and_documented_in_openapi` | 401/403/422 en el listado; 401/403/404/422 en detalle y `PATCH`. #2b-2 genera cliente de este schema | — |
| `test_conversation_routes_are_tagged_conversations` | El tag agrupa las tres | — |
| `test_list_conversations_limit_out_of_range_returns_422` (×4) | `0`, `-1`, `101`, `1000` ⇒ 422 **y cero statements de negocio** | — |
| `test_detail_limit_out_of_range_returns_422` (×4) | Ídem en el detalle | — |
| `test_list_and_detail_accept_the_documented_default_limits` | Triangulación: los defaults están DENTRO del rango y la request sin parámetros llega a la base | — |
| `test_patch_conversation_invalid_title_returns_422_and_does_not_change_row` (×5) | `""`, `"   "`, `"\t\n"`, 81 chars, 500 chars ⇒ 422 y **cero SQL**, que es la única forma honesta en que un unitario afirma "no cambió la fila" | — |
| `test_patch_conversation_title_is_trimmed_before_persisting` | `"  Onboarding  "` ⇒ `"Onboarding"` | — |
| `test_patch_conversation_missing_title_returns_422` | `title` es requerido: body vacío ⇒ 422, nunca un 200 no-op | — |
| `test_conversation_responses_omit_owner_sub_and_org_id` | Barrido de claves a **toda profundidad** en las tres respuestas, más la aserción de no-vacuidad (los bodies SÍ llevan las claves que deben) | **CORRIDA:** `owner_sub: str \| None = None` en `ConversationSummaryOut` ⇒ `AssertionError: the list response leaked ['owner_sub']: {'conversations': [{…, 'owner_sub': None}]}` |
| `test_detail_turn_carries_both_confidence_fields` | Los dos campos de confianza, con el mismo valor | — |
| `test_conversation_routes_without_token_return_401` | Las tres rutas, 401 `problem+json`, cero SQL | — |
| `test_conversation_routes_with_viewer_role_are_allowed` | Un `viewer` lista **y renombra** — la capacidad exacta que `Action.READ` preserva (Q1/D5) | — |
| `test_conversation_route_with_foreign_project_id_returns_403` | La regla de `api-endpoints` no cambia: `project_id` fuera de los claims ⇒ 403, cero SQL | — |
| `test_conversation_handlers_set_guc_before_any_conversation_sql` | Sobre las tres rutas: **los tres** GUC armados, y el último de ellos ANTES del primer statement de negocio. Con aserción de no-vacuidad (si el spy no engancha, falla) | — |
| `test_conversation_handlers_ignore_client_supplied_org_id` | `?org_id=…&owner_sub=…` no cambia ni la respuesta ni los statements de GUC | — |
| `test_invisible_conversation_returns_404_not_403` | **Sustituto de 5.7 ejecutable localmente.** `GET` y `PATCH` con la fila invisible ⇒ 404 con el cuerpo genérico, y el handler SÍ consultó antes de responder | **CORRIDA (RED real por mutación del árbol):** los dos `HTTPException(404, …)` a 403 ⇒ `AssertionError: expected 404, got 403. Body: {"title":"Forbidden","status":403,…}` en las dos rutas |
| `test_nonexistent_and_foreign_conversation_bodies_are_identical` | Dos ids distintos, un solo cuerpo (salvo `instance`, que hace eco del path) | — |
| `test_rename_schema_imports_the_title_length_constant` | El `max_length` del schema **es** `CONVERSATION_TITLE_MAX_LEN`, leído de `model_fields[...].metadata`. Un número copiado a mano dejaría al servidor derivando títulos que el cliente no puede reenviar | — |
| `test_conversation_schemas_declare_no_identity_or_tenancy_fields` | Los cinco modelos, estructuralmente: el campo no existe, así que no puede filtrarse para NINGUNA fila | **CORRIDA:** la misma mutación de `owner_sub` |

### Evidencia TDD — Fase 5, integración (17 tests escritos, 0 ejecutados)

Línea de `format_skip_summary`, verbatim:

`17 integration test(s) were SKIPPED - Docker/testcontainers unavailable. The suite reported success WITHOUT exercising them. Set KB_REQUIRE_INTEGRATION=1 to make this a failure.`

Gate duro: `KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_conversation_endpoints.py`
⇒ **exit code 1** con los 17 node ids.

Los 17, **todos escritos, no ejecutados — sin RED observado, primera ejecución en CI**:
`test_list_conversations_returns_narrow_projection_ordered_by_updated_at_desc`,
`test_list_conversations_is_scoped_per_project`,
`test_list_conversations_excludes_other_owners_same_org`,
`test_list_conversations_without_token_returns_401`,
`test_get_conversation_detail_returns_turns_ordered_by_turn_index_asc`,
**`test_detail_window_is_the_most_recent_turns_not_the_oldest`** (5.8a),
`test_detail_turn_emits_both_confidence_and_retrieval_agreement`,
`test_detail_includes_failed_turn_with_null_answer`,
`test_patch_conversation_title_returns_200_with_new_title`,
`test_patch_conversation_title_with_viewer_role_returns_200`,
**`test_rename_lifts_conversation_to_top_of_activity_order`** (5.8b),
`test_other_owner_conversation_returns_404_on_get_and_patch`,
`test_nonexistent_and_foreign_conversation_are_indistinguishable`,
`test_conversation_route_with_foreign_project_id_returns_403`,
`test_conversation_handlers_ignore_client_supplied_org_id`,
`test_non_empty_sub_claim_passes_the_edge_guard`,
`test_empty_sub_claim_returns_403_before_opening_transaction` (la corroboración a nivel de statement,
con listener `before_cursor_execute` **inline** copiado de `test_guc_runtime_wiring.py`, sobre las
cuatro rutas).

**5.8a se sembró con `turn_index` 1/2/3 fijos por SQL directo** y su aserción es **posicional** ("los
dos últimos de los tres sembrados"), como pide §Correcciones de premisas fila 4: el spec numera desde
1 y el adaptador desde 0, y mezclar las dos numeraciones volvería ambiguo el escenario más importante
de la fase.

**Tarea 5.9, mitad ejecutada:** `uv run pytest -v tests/unit/test_conversation_title.py tests/unit/test_conversations_endpoint.py`
⇒ **`46 passed`**. Y el guardrail existente `test_no_protected_endpoint_allows_optional_project_id`
sigue verde **sin modificarse** (`1 passed`; `git diff --stat` de su archivo:
`217 insertions(+), 0 deletions` — append puro, con tres rutas protegidas nuevas que el guardrail
ahora inspecciona y acepta). La otra mitad —
`KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_conversation_endpoints.py` — **no
corrió**, y por eso 5.9 queda abierta.

---

## Los cinco gates — corrida 2

| Gate | Resultado real |
|---|---|
| `uv run ruff check .` | `All checks passed!` |
| `uv run ruff format --check .` | `309 files already formatted` (cinco archivos nuevos necesitaron `ruff format`; se corrió y se re-verificó) |
| `uv run mypy src` | `Success: no issues found in 145 source files` |
| `uv run lint-imports` | `Contracts: 3 kept, 0 broken.` — corrido inmediatamente después de crear el adaptador, que es el archivo que podía romperlo |
| `uv run pytest -v` (suite completa) | `1334 passed, 305 skipped, 23 warnings in 2776.61s (0:46:16)`, exit code **0**, cero `FAILED` y cero `ERROR`. Corrida **una** vez al final del batch, no por fase. **Los 305 salteados salen todos de `tests/integration`** (la corrida sólo de ese directorio da el mismo `305 skipped`), y **303 de ellos son tests de integración gateados**. La línea de `format_skip_summary`, verbatim: `303 integration test(s) were SKIPPED - Docker/testcontainers unavailable. The suite reported success WITHOUT exercising them. Set KB_REQUIRE_INTEGRATION=1 to make this a failure.` **Error de instrumentación propio, declarado:** la corrida completa se canalizó por `tail -60` y la tabla de cobertura empujó esa línea fuera de la captura, así que se recuperó con `uv run pytest tests/integration -q --no-cov` (`93 passed, 305 skipped in 20.99s`, mismo conteo de skips). La ausencia era de mi captura, no de la salida |

### Cobertura de los módulos nuevos — el mismo instrumento, leído sin adornos

Cuatro filas rescatadas de la corrida completa (las demás quedaron fuera de la ventana de captura por
el mismo `tail -60`; **no se sustituyen por una medición de otra corrida**, que sería otro
instrumento y no es comparable):

| Módulo | Cobertura | Lectura |
|---|---|---|
| `ports/conversation_repository_port.py` | **100%** | sin cambios respecto de la corrida 1 |
| `infrastructure/persistence/postgres/tenant_guc.py` | **100%** | la tercera ejecución queda ejercitada por el unitario de 3.1 |
| `infrastructure/persistence/postgres/conversation_repository.py` | **95%** (2 de 63 statements sin cubrir: líneas 299 y 323) | ver abajo |
| `versions/20260820_0001_f7a8b9c0d1e2_create_conversations.py` | **0%** (30 de 30 statements sin ejecutar, líneas 90-270) | **la migración sigue sin correr ni una vez.** Es el número más honesto de las dos corridas |

Las dos líneas sin cubrir del adaptador, nombradas en vez de resumidas en un porcentaje:

- **Línea 299** era `return None` en `find_own` — la rama de la que dependen **todos** los 404 del
  cambio. Se cubrió en esta corrida con dos tests nuevos y una mutación (ver la tabla de la Fase 4).
  El porcentaje de arriba es el de la corrida completa, o sea **anterior** a esos dos tests.
- **Línea 323** es el `raise RuntimeError` de `insert_conversation`, declarado **inalcanzable** para
  un `INSERT ... VALUES` que no levantó. Queda sin cubrir a propósito: es una aserción de invariante,
  no una rama de control, y fabricar un test que la alcance exigiría un fake que miente sobre lo que
  PostgreSQL hace.

**Lo que la cobertura NO dice.** `conversation_repository.py` al 95% se logró con una conexión
simulada: el 95% mide que las **líneas de Python** corrieron, no que PostgreSQL haya aceptado una sola
de las ocho sentencias `sa.text`. Ninguna política de RLS se evaluó nunca en estas dos corridas.

## Desvíos de la corrida 2 respecto del diseño y de `tasks.md`

Los seis hallazgos están desarrollados en `tasks.md` §Hallazgos de apply (fases 3-5) (H4 a H9). En
resumen:

- **H4 — Ledger a 17 crear / 9 modificar.** La tarea 3.6 pide un test en
  `tests/integration/test_guc_runtime_wiring.py`, archivo que **no** está en §Cambios de archivos.
  Se escribió igual (es el id de verificación de un escenario del spec) y el desvío se declara. La
  tarea también cita mal el precedente: vive en `test_rls_multitenancy.py:622`.
- **H5 — El conflicto de `turn_index` no es reproducible en serie.** La constraint se prueba en
  serie, la traducción del SQLSTATE tiene test unitario con dos mutaciones, y **la carrera queda sin
  cubrir y declarada** en vez de fingida con dos conexiones y un `sleep`.
- **H6 — El envoltorio del listado no lo fijaba ningún insumo.** Se eligió
  `{"conversations": [...]}` por el precedente `{"sources": [...]}`. Es contrato para #2b-2.
- **H7 — `CONVERSATION_TITLE_FALLBACK = "Untitled conversation"`**, en inglés, por evidencia
  (`grep` de copy en español en `apps/backend/src` da cero) y por el contrato de idioma del
  proyecto. Sigue siendo constante de módulo, como pide el diseño, para que #2b-2 pueda renderizar
  su propio placeholder.
- **H8 — `before` como predicado tolerante a NULL**, para sostener ocho constantes y un solo plan.
- **H9 — El renombrado usa un CTE que modifica datos**, elegido sobre la subconsulta en el
  `RETURNING` porque esta corrida no puede ejecutar ninguna de las dos y el CTE deja la subconsulta
  en una lista de selección ordinaria.

Y una decisión de riesgo que no es un desvío pero conviene leer junta con ellos: **todos** los
parámetros del `SELECT` de `_INSERT_MESSAGE_SQL` llevan `CAST(... AS ...)` explícito, mientras el
resto del adaptador sigue la forma sin casts ya probada en producción por
`SQLASourceRepository.insert`. Razón en `tasks.md` §Casts explícitos.

## Frontera de rollback — corrida 2

Tres unidades más, revertibles por separado y en este orden inverso:

1. **Fase 5**: borrar `api/routers/conversations.py`, `api/schemas/conversations.py`,
   `application/services/conversation_title.py`, los dos archivos de test nuevos, y quitar las dos
   líneas de `api/main.py` (import + `include_router`). Nada más consume nada de esto: el revert deja
   la app exactamente con las rutas que tenía.
2. **Fase 4**: borrar `infrastructure/persistence/postgres/conversation_repository.py` y
   `tests/integration/test_conversation_persistence_rls.py`, y revertir el bloque de la Fase 4 de
   `tests/unit/test_conversation_repository_port.py`. Sólo la Fase 5 lo consume, así que este revert
   exige el anterior.
3. **Fase 3**: revertir las dos ediciones aditivas (`tenant_guc.py`, `rbac.py`) y los tres tests de
   `test_require_dependency.py` más el de `test_guc_runtime_wiring.py`. **Es la única de las tres que
   toca código vivo**: quitar el tercer GUC deja las políticas de conversación sin su consumidor, y
   quitar la guarda devuelve el 500/404 engañoso del `sub` vacío. Ninguna de las dos ediciones cambia
   comportamiento de un camino preexistente — el safety net de `1180 passed` es la evidencia.

## Frontera de PR

- Modo: **single PR** (`delivery_strategy: single-pr`, `Chain strategy: pending`).
- Unidad de trabajo de esta corrida: U3 + U4 + U5, sobre U0/U1/U2 de la corrida 1.
- **Cero commits creados**, por instrucción: la Fase 8 corre `review-start` sobre el árbol sucio.
- Árbol sucio al cerrar: **26 rutas** (13 al empezar).

## Lo que falta después de la corrida 2

**32 tareas.** La Fase 6 (U6, `POST /query`) entera, la Fase 7 (U7, reversibilidad + los cinco
gates), la Fase 8 (WU-8, lifecycle de revisión y commits), y **nueve tareas de verificación de las
fases ya implementadas** que sólo cierran con los cuatro servicios arriba:

| Tarea | Qué falta ejecutar |
|---|---|
| 2.6 | `KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_conversations_migration.py` ⇒ `12 passed / 0 skipped` |
| 3.6 | `KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_guc_runtime_wiring.py` ⇒ incluyendo el test nuevo |
| 4.4 – 4.7 | Los cuatro negativos de RLS, la FK por los dos ejes, actividad/contenido, y la trampa 3 con su mutación |
| 4.8 | La mutación `DESC`→`ASC` confirmando que 5.8a falla devolviendo los turnos viejos |
| 4.9 | El `EXPLAIN` con `enable_seqscan = off` y ≥200 filas sembradas |
| 4.10 | `KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_conversation_persistence_rls.py` ⇒ `17 passed / 0 skipped` |
| 5.7 – 5.8 | Los 17 tests de endpoints, incluidos 5.8a y 5.8b |
| 5.9 | `KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_conversation_endpoints.py` ⇒ `17 passed / 0 skipped` |

## Qué significa exactamente "terminar" las 10 tareas que quedan de las fases 3-5

**No queda código por escribir en las fases 3, 4 y 5.** Se verificó nombre por nombre: los 17 tests
que nombran las tareas 4.4-4.7 y 4.9b existen en
`tests/integration/test_conversation_persistence_rls.py`, y los 17 que nombran 5.7 y 5.8 existen en
`tests/integration/test_conversation_endpoints.py`, incluidos 5.8a, 5.8b y la corroboración de la
guarda de `sub`. El test de 3.6 existe en `tests/integration/test_guc_runtime_wiring.py`.

Lo que falta en esas 10 tareas es **ejecución**, y la ejecución necesita los cuatro servicios. Por
eso quedan `[ ]`, con el mismo criterio con el que la corrida 1 dejó abierta la 2.6: *una tarea cuya
verificación no corrió no está cumplida, aunque su código esté escrito.* Marcarlas sería reportar
verde sobre 34 tests que nadie ejecutó nunca.

| Tarea | Código escrito | Qué falta correr |
|---|---|---|
| 3.6 | sí (1 test) | `KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_guc_runtime_wiring.py` |
| 4.4 | sí (5 tests) | los cinco negativos de RLS, más la mutación del término `owner_sub` de la política hija |
| 4.5 | sí (4 tests) | FK de tres columnas por los dos ejes, unicidad, y el consumidor del GUC |
| 4.6 | sí (6 tests) | trigger, no-disparo desde la hija, reordenamiento por actividad, contenido del turno |
| 4.7 | sí (1 test) | la trampa 3 contra Postgres **y su mutación obligatoria** (retirar el agregado, confirmar 0 filas) |
| 4.8 | sí (SQL + inversión, unit-verificados) | la mutación `DESC`→`ASC` confirmando que 5.8a falla devolviendo los turnos viejos |
| 4.9 | sí (las dos aserciones) | el `EXPLAIN` con `enable_seqscan = off` y ≥200 filas sembradas |
| 4.10 | — (es corrida) | `KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_conversation_persistence_rls.py` ⇒ `17 passed / 0 skipped` |
| 5.7 | sí (14 tests) | los 14, contra Postgres real |
| 5.8 | sí (3 tests) | 5.8a, 5.8b y la corroboración a nivel de statement sobre las cuatro rutas |
| 5.9 | mitad corrida (`46 passed` + guardrail verde) | `KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_conversation_endpoints.py` ⇒ `17 passed / 0 skipped` |

### Ninguna tarea marcada se desmarcó, y por qué se pudo sostener

Las 14 marcadas se revisaron una por una contra la evidencia observada antes de cerrar. Las 14 tienen
mensaje de RED real o mutación corrida, ambos reproducidos verbatim en las tablas de arriba. Además
se verificaron por `git` las tres afirmaciones de "sin cambios" que la tarea 3.2 hace y que no son de
test: `api/routers/{query,sources,generate,validate,projects}.py`,
`infrastructure/workers/ingest.py`, `application/use_cases/query_knowledge.py` y
`infrastructure/persistence/postgres/env.py` figuran **todos** como no modificados, y
`git status --porcelain -- apps/frontend` devuelve **0 líneas**. `api/main.py` es append puro
(`9 insertions(+), 0 deletions`), igual que `tests/unit/test_require_dependency.py`
(`217 insertions(+), 0 deletions`), así que el guardrail preexistente no se tocó.

### Dos tests agregados DESPUÉS de la corrida completa

`test_find_own_returns_none_when_the_row_is_not_visible` y
`test_find_own_returns_the_canonical_id_from_the_row` se escribieron al leer la cobertura, para cubrir
la línea 299 del adaptador. Entraron **después** del `uv run pytest -v` de 46 minutos, así que el
`1334 passed` de la tabla de gates **no los incluye**: una corrida nueva daría `1336`. Se declara en
vez de re-correr 46 minutos por dos tests unitarios que ya se verificaron aislados
(`25 passed in 0.41s`, con `mypy` y `lint-imports` re-corridos en verde después).

## Requirements cuya verificación NO se ejecutó en la corrida 2

Además de los que ya listaba la corrida 1:

- `guc-app-current-user-sub-aterriza-con-politica-que-lo-consume` — **parcial**: el escenario
  `set_tenant_guc setea el tercer GUC con semántica SET LOCAL` **sí** se verificó (unitario, con
  mutación). Los otros dos —no fuga entre conexiones de pool, y "el GUC nuevo no queda decorativo"—
  **no**.
- `aislamiento-por-organizacion-y-por-persona-verificado-por-comportamiento` — **entero sin
  verificar**. Es el requirement central del cambio y todos sus escenarios son de integración.
- `fk-compuesta-de-tres-columnas-cierra-los-dos-ejes` — sin verificar en su mitad de comportamiento.
- `updated-at-por-trigger-mas-touch-explicito-del-padre` — sin verificar en su mitad de
  comportamiento (trigger, ausencia de disparo desde la hija, reordenamiento por actividad).
- `turno-persistido-conserva-los-dos-campos-de-confianza-y-admite-respuesta-nula` — verificado en la
  **forma** del schema y en la respuesta HTTP con filas simuladas; **no** en el round-trip real por
  `jsonb`.
- `listado-de-conversaciones-propias-por-proyecto-ordenado-por-actividad` — cotas y proyección
  verificadas; **orden real, aislamiento por proyecto y exclusión de otro dueño, no**.
- `detalle-de-conversacion-con-turnos-acotados-por-limit` — cotas y orden ASC verificados con filas
  simuladas; **la ventana más reciente con `turnos > limit`, no**. Es la trampa 1.
- `renombrado-autoriza-con-action-read-desvio-declarado` — `Action.READ` y la validación de `title`
  verificados; el avance de `updated_at` por trigger y el salto al tope, **no**.
- `conversacion-invisible-por-rls-responde-404-no-403` — el **mapeo** `None`⇒404 verificado con
  mutación; que **RLS esconda** la fila de otro dueño, no.
- `guarda-de-sub-vacio-en-el-borde-antes-de-abrir-la-transaccion` — verificado con la aserción
  primaria (spy del session factory, unitario); la corroboración a nivel de statement sobre las
  cuatro rutas, no.

Verificados **sin** deuda de integración, y son los únicos:
`titulo-derivado-de-la-primera-pregunta-truncado-sin-llm`,
`esquemas-de-conversacion-no-exponen-owner-sub-ni-org-id`,
`rutas-de-conversacion-anidadas-bajo-projects`,
`handlers-de-conversacion-setean-el-guc-antes-de-cualquier-sql-de-negocio`, y la mitad del puerto que
habla del ciclo de vida de la transacción (`puerto-de-conversacion-corre-dentro-de-transaccion-ajena`),
cuyo escenario del `RETURNING` sigue dependiendo de Postgres.

# Corrida 3 — Fase 6 (U6): `POST /query` persiste su turno

Rama `feat/conversation-domain-backend`, HEAD sigue en `62da462`, **cero commits** (la fase 8 corre
`review-start` sobre el árbol SUCIO antes del primer commit). Strict TDD ON. Código de
`apps/backend` en inglés; artefactos openspec en español neutro.

**Estado: 40 de 63 tareas.** Las nueve de la fase 6 (6.1-6.9) quedan marcadas, y **las nueve están
verificadas de verdad** — incluidas las de integración.

| Fase | Marcadas | Abiertas | Estado |
|---|---|---|---|
| 0 (U0) | 0.1-0.4 (4/4) | — | Completa y VERIFICADA |
| 1 (U1) | 1.1-1.8 (8/8) | — | Completa y VERIFICADA |
| 2 (U2) | 2.1-2.5 (5/6) | 2.6 | Implementada, sin verificar (ver H10) |
| 3 (U3) | 3.1-3.5 (5/6) | 3.6 | Verificada en su mitad unitaria |
| 4 (U4) | 4.1-4.3 (3/10) | 4.4-4.10 | Adaptador implementado; 17 tests de RLS escritos, no corridos |
| 5 (U5) | 5.1-5.6 (6/9) | 5.7-5.9 | Título/schemas/router verificados; 17 tests de endpoints escritos, no corridos |
| **6 (U6)** | **6.1-6.9 (9/9)** | **—** | **Completa y VERIFICADA, integración incluida** |
| 7, 8 | — | todas | NO empezadas |

## H10 primero, porque invalida la premisa de las dos corridas anteriores

**Docker SÍ estaba disponible. Los 13 tests de integración de esta fase CORRIERON.**

Las corridas 1 y 2 concluyeron "Docker Desktop apagado" desde los cuatro puertos fijos (5432, 6379,
9000, 9200) cerrados. La inferencia es incompleta:

```
docker version --format '{{.Server.Version}}'   =>  28.1.1
5432 closed · 6379 closed · 9000 closed · 9200 closed
```

El daemon responde; los puertos fijos están cerrados porque el compose del stack de desarrollo no
está levantado. **`testcontainers` no usa esos puertos**: levanta su propio contenedor y lo publica
en uno efímero. Puertos fijos cerrados NO implica capa de integración inejecutable.

Resultado real, con el gate duro:

```
KB_REQUIRE_INTEGRATION=1 uv run pytest -v tests/integration/test_query_persists_turn.py
=> 13 passed, 3 warnings in 10.67s          (los 13 node ids listados, CERO skips)

KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_query_endpoint.py
=> 11 passed
```

**`format_skip_summary` NO apareció en ninguna corrida de esta fase, y su ausencia es parte de la
evidencia** — es exactamente el criterio que `tests/support/integration_gate.py` define.

**Consecuencia para las once tareas abiertas de las fases 2-5** (2.6, 3.6, 4.4-4.10, 5.7-5.9):
probablemente son ejecutables también. Esta corrida NO las tocó — el alcance era la fase 6 y nada
más, por instrucción explícita — pero la razón por la que quedaron abiertas ya no se sostiene. Quien
retome debería intentar correrlas antes de asumir lo contrario.

## Archivos

**Crear (2):** `tests/unit/test_query_router_conversation.py` (20 tests, ver H15),
`tests/integration/test_query_persists_turn.py` (13 tests).

**Modificar (7):** `api/routers/query.py` (la secuencia de la Decisión 1 completa),
`api/schemas/query.py` (`conversation_id` de entrada con validador + `conversation_id`/`message_id`
de salida), `tests/unit/test_query_schema.py` (+10 tests),
`tests/unit/observability/test_pipeline_span.py` (mock arreglado + 2 tests de span),
`tests/integration/test_api_endpoints.py`, `tests/integration/test_b3_e2e.py`,
`tests/integration/test_query_endpoint.py` (los tres, tests existentes; ver H11 y H13).

Verificado por git como SIN CAMBIOS: `application/use_cases/query_knowledge.py` (**desvío A
intacto**, 0 líneas), `tests/integration/test_guc_runtime_wiring.py` sin cambios NUEVOS de esta fase,
y `git status --porcelain -- apps/frontend` ⇒ **0 líneas**. 35 rutas sucias en total (eran 26 al
entrar: +9). HEAD sin mover.

## La trampa central, y la medición que la vuelve un hecho

`QueryResponse.status` tiene default `"not_implemented_until_b5"`, fijado por
`tests/unit/test_endpoint_schemas.py::test_query_response_defaults_contract`, y el handler lo
sobreescribe con `"ok"`. Agregar dos campos a ese `return` es justo la edición que pierde un keyword.

Se agregó `test_success_path_emits_status_ok_alongside_the_conversation_ids`, que afirma `status` y
los dos ids **juntos**. Y se midió el punto ciego:

- Mutación: borrar `status="ok"` del `return`.
- El test nuevo: `AssertionError: the success path MUST emit status='ok'; got
  'not_implemented_until_b5'` (2 failed, 17 passed).
- **`test_query_schema.py` + `test_endpoint_schemas.py` bajo la MISMA mutación: `42 passed`.**

El test que fija el default del modelo no ve nada, porque construye el modelo y nunca llama al
handler. Eso ya no es una hipótesis.

## Ocho mutaciones corridas sobre el router (unitarias)

1. `status="ok"` borrado ⇒ `got 'not_implemented_until_b5'`.
2. Re-lanzar DENTRO del bloque ⇒ `the failed turn must be written and the block left cleanly; got
   ['set_tenant_guc', 'uc.execute', 'txn_exit_error']`.
3. `except DBAPIError: raise` borrado ⇒ `after a DBAPIError the transaction is aborted; attempting
   the write would raise InFailedSQLTransaction and bury the real cause` (2 failed).
4. *Touch* movido antes del `insert_message` ⇒ `At index 3 diff: 'touch' != 'insert_message'`.
5. `INSERT` del padre movido antes de `uc.execute` (la alternativa (a) rechazada) ⇒ `At index 1 diff:
   'insert_conversation' != 'uc.execute'`.
6. 404 ⇒ 403 ⇒ `an invisible conversation MUST be 404, not 403 — a 403 would confirm the row exists`.
7. `conversation.turn_index` reemplazado por `conversation.owner = claims.sub` ⇒
   `KeyError: 'conversation.turn_index'` **y** `el atributo 'conversation.owner' lleva el sub del
   dueño`.
8. `except ConversationTurnConflictError` cambiado a `except RuntimeError` ⇒ el conflicto propaga sin
   mapear.

## Cuatro mutaciones corridas CONTRA POSTGRES REAL

Ninguna de estas era posible en las corridas 1 y 2.

- **La trampa 3, por primera vez en todo el cambio.** `COALESCE(MAX(m.turn_index) + 1, 0)`
  reemplazado por el literal `0` ⇒ **`9 failed, 4 passed`**, todos 500, y la causa raíz es el guard
  que la tarea 4.3 agregó: `RuntimeError: INSERT INTO conversation_messages stored NO row for
  conversation ...: the source SELECT matched nothing, which means the COALESCE(MAX(m.turn_index) +
  1, 0) aggregate is missing`. **Respuesta a la pregunta abierta de si `/query` alcanza ese guard:
  sí, medido.** La peor falla del cambio es RUIDOSA, no silenciosa.
- **El mecanismo del turno fallido.** Re-lanzar dentro del bloque ⇒ `AssertionError: the failed
  turn's conversation MUST have been committed; got []` / `assert 0 == 1`. El `ROLLBACK` borra el
  turno fallido: verificado, no argumentado.
- **La resolución temprana.** `find_own` movido después de `uc.execute` ⇒ `retrieval MUST NOT run for
  a conversation the caller cannot see; got ['semantic_search']`.
- **El orden de statements en el cable** (tarea 6.7, `before_cursor_execute`). Con el *touch* movido
  ⇒ `the LAST business statement MUST be the parent touch; it was: INSERT INTO
  conversation_messages ...`. Y la secuencia REAL capturada con el orden correcto:

```
SELECT id::text AS id FROM conversations WHERE id = $1 AND project_id = $2
SELECT id, text, source_url, chunk_index, source_id, 1 - (embedding <=> CAST($1 AS vector)) ...
INSERT INTO conversation_messages (...) SELECT ... COALESCE(MAX(m.turn_index) + 1, 0) ... RETURNING ...
UPDATE conversations SET updated_at = now() WHERE id = $1 AND project_id = $2 RETURNING id::text
```

Lectura sin `FOR UPDATE` primero, retrieval después, escrituras al final, *touch* último. La Decisión
1 verificada.

## Cinco tests existentes rompían, no dos — y uno estaba verde por otra razón (H11)

- **`tests/unit/observability/test_pipeline_span.py`, tres tests** ⇒ `TypeError: object MagicMock
  can't be used in 'await' expression`. Dos causas: `conn_mock` era un `MagicMock` pelado (no
  awaitable) y `body` es un `MagicMock`, así que `body.conversation_id` era un mock **verdadero** y
  mandaba al handler por la rama de agregado. Arreglo: `body.conversation_id = None` explícito (lo
  que un `QueryRequest` real produce) y un `_make_conn_mock()` con `execute` awaitable y `fetchone()`
  **elegido por statement**. **Las aserciones originales de los tres tests: intactas.**
- **`test_api_endpoints.py::test_post_query_viewer_returns_200_contract`** ⇒ `Expected 200, got 500`,
  causa raíz `conversation_repository.py:323`. Su mock estubaba `fetchone()` a `None` para TODO
  statement — necesario para la detección de duplicados de `sources`, imposible para un `RETURNING`.
  Arreglo: `fetchone()` por statement. El contrato de duplicados queda intacto porque su query lee
  `sources` y no nombra tabla de conversación. Aserciones AGREGADAS: los dos ids exactos, y que
  `confidence`/`retrieval_agreement` siguen presentes. Antes afirmaba 200 + `status ok` + `sources`
  es lista; ahora eso **más** cuatro cosas. No es más débil.
- **`test_b3_e2e.py::test_e2e_query_returns_200_with_answer_and_sources`** ⇒ **seguía VERDE, y ahí
  está el problema.** Su mock nunca estubaba `fetchone()`, y en un `MagicMock` eso no es error: el
  atributo auto-creado devuelve un mock verdadero. El endpoint respondía 200 informando
  `conversation_id="<MagicMock name='mock.fetchone().__getitem__()' ...>"` y `turn_index=1` (`int()`
  de un `MagicMock` es 1 — verificado ejecutando). Pasaba porque nunca miró esos campos. Arreglo:
  mismo `fetchone()` por statement, más dos aserciones sobre los ids exactos.
- **`test_query_endpoint.py::test_query_without_context_returns_no_info_declaration_and_zero_confidence`**
  ⇒ `ForeignKeyViolationError ... "conversations_project_id_org_id_fkey"`. Ver H13.
- **`test_guc_runtime_wiring.py` NO necesitó cambios.** No toca `/query` (monta su propia app de
  test) y la fase 6 no toca `set_tenant_guc`. Verificado, no asumido — la instrucción de entrada lo
  listaba como candidato.

## H13 — `/query` hereda una exposición de FK que todo endpoint de escritura ya tenía

`conversations` lleva `FOREIGN KEY (project_id, org_id) REFERENCES projects(id, org_id)`. Entonces un
`POST /query` con un `project_id` presente en los claims pero **ausente** de `projects` (token viejo
para un proyecto borrado) ahora falla la FK y sale 500, donde antes daba 200 con `sources: []`.

**No es una clase de falla nueva:** `sources` y `chunks` cargan la FK idéntica desde
`20260605_0001` (verificado con `grep "REFERENCES projects"` sobre las migraciones), así que
`POST /sources` se comporta así desde siempre. `/query` pasa a ser consistente, no novedoso.

El test roto usaba un UUID al azar como stand-in de "un proyecto sin chunks" — atajo que funcionaba
sólo mientras nada escribiera una fila que referenciara `projects`. Arreglo: sembrar un proyecto REAL
de org-A sin chunks (`seeded_query["empty_proj_a"]`), que es lo que el nombre y el docstring del test
siempre afirmaron ejercitar. Queda más fuerte: deja de depender de la ausencia de la FK.

**Ningún insumo de la fase menciona esta consecuencia** — ni la propuesta, ni el spec, ni el diseño.

## H12 — el 409 que el puerto promete y ninguna tarea asigna

El docstring de `ConversationTurnConflictError` (Decisión 8) dice "translated in the adapter and
mapped to 409 **by the router**". El router de conversaciones nunca escribe turnos: el único caller
de `insert_message` es `POST /query`. Las tareas 6.3/6.4 no mencionan el 409 y no hay escenario de
spec. Sin el mapeo, un doble submit sale 500 con traza — exactamente lo que el docstring dice que no
debe pasar.

**Se implementó**, porque el diseño lo asigna explícitamente a esta capa. Se cubre el **MAPEO** con
un unitario determinista y su mutación; la **CARRERA** sigue sin cubrir por H5 (no es reproducible en
serie: reclamar el índice N hace que `MAX+1` vuelva a estar libre) y así queda declarado. Misma
partición que la fase 4 usó para la traducción del SQLSTATE.

## H14 — 6.6 pide 422; 6.1/6.2 piden `str | None`. Solas no se sostienen

Un `str | None` pelado acepta `"not-a-uuid"`, el valor llega a `WHERE id = :conversation_id` sobre
una columna `uuid`, asyncpg falla al coercionar y sale 500 (22P02), no 422. El spec de
`api-endpoints` es explícito ("MUST ser un UUID válido; un valor mal formado MUST responder 422"):
**el spec gana**. El tipo declarado sigue siendo `str | None` — OpenAPI mantiene `string` y el router
entrega el valor al puerto sin conversión — y un `field_validator` hace cumplir la UUID-idad. La
cadena vacía también se rechaza: "ausente" (`None`) significa "creá una conversación nueva", `""` es
un bug de cliente que tomaría la rama de agregado con un id que no puede matchear nada.

**Decisión declarada y fijada por test:** una grafía NO canónica de un id real (sin guiones, o en
mayúsculas) **se acepta**, porque `uuid.UUID` la acepta, asyncpg la normaliza del lado del cliente y
la fila matchea igual — y nada aguas abajo se construye con esa cadena cruda: el id canónico que
vuelve al cliente es siempre el `id::text` leído de la base (RISK-001).

Y **`question` sigue sin `min_length`**, deliberadamente: es el contrato de un endpoint vivo y
apretarlo pertenece a su propio delta. Por eso la constante de fallback de `derive_title` es
*load-bearing*, y hay un test del router que lo prueba con `question="   "`.

## H15 — un archivo más en el ledger: 18 crear / 12 modificar

`tests/unit/test_query_router_conversation.py`, 20 tests, NO estaba en el plan. La lista de tareas
rutea toda la verificación de comportamiento de la fase 6 al archivo de integración, lo que habría
dejado la edición más peligrosa del cambio — el `return` de un endpoint vivo — sin evidencia
ejecutable localmente.

La pieza que lo hace posible es `_TxnRecorder`: un context manager que registra si el bloque
`session.begin()` se dejó LIMPIO (`txn_exit_clean`) o con excepción (`txn_exit_error`). Como
`AsyncSessionTransaction` commitea exactamente cuando `__aexit__` no recibe excepción, "¿se commiteó
el turno fallido?" se vuelve observable sin base de datos.

**Lo que NO prueba, dicho en su propio docstring:** el orden que afirma es el de las LLAMADAS AL
PUERTO, no el de los statements SQL en el cable. Un repositorio que reordenara sus statements
internamente pasaría igual. Esa prueba es la 6.7, y sí se corrió.

Los tests del span (6.5) NO viven ahí sino en `test_pipeline_span.py`: el fixture `span_exporter`
resetea el `_TRACER_PROVIDER` global de OTel y su flag `_done`, y duplicarlo pondría dos directorios
mutando el mismo estado de proceso. Un solo dueño para ese fixture.

## Un defecto propio, declarado

La primera versión de `test_foreign_conversation_id_rejected_before_retrieval_and_writes_nothing`
afirmaba un conteo ABSOLUTO (`== 0`) sobre `_OWNER_A`, que otros tests del mismo módulo ya habían
poblado: `1 failed, 12 passed` con el orden por defecto, y **verde aislado**. El contenedor es de
scope módulo, así que las filas sobreviven entre tests, y el orden de este repo está randomizado.
Corregido con un `sub` propio por test que escribe y conteos por delta. **Lo encontró la corrida, no
la revisión** — y es precisamente la clase de test que habría pasado en CI hasta el día en que el
orden cambiara.

## Requirements de la fase 6 y su estado de verificación

**Verificados con ejecución real (no declarados):** `post-query` completo — los siete escenarios del
delta de `api-endpoints`, incluidos el 422 del id mal formado, el 404 del id ajeno sin escribir nada,
el `turn_index` 0 y 1, el viewer que conserva la consulta, y los dos campos de confianza junto a los
ids nuevos. `router-composition-root-set-tenant-guc-antes-de-retrieval` completo — los cuatro
escenarios vigentes **sin renombrar** más los cinco nuevos, incluidos el turno fallido con `answer:
null`, la escritura que no se reporta como guardada, y el *touch* como último statement.

**Sin cubrir y declarado:** la CARRERA de `turn_index` (H5, no reproducible en serie); que la
transacción no sostenga un XID real durante la generación (sólo se afirma el ORDEN, que es el proxy
observable — la afirmación sobre la duración del lock es un argumento sobre PostgreSQL, no una
medición de esta suite); y la mutación "construir `QueryResponse` dentro del `async with`", que es
indistinguible con el test que la tabla le asigna, porque un `raise` anterior al `return` propaga
igual esté dentro o fuera del bloque.

## Los cinco gates (corrida 3)

`ruff check .` → `All checks passed!` · `ruff format --check .` → `311 files already formatted`
(5 archivos necesitaron `ruff format` primero; corregido y re-chequeado) · `mypy src` → `Success: no
issues found in 145 source files` · `lint-imports` → **`Contracts: 3 kept, 0 broken.`** (corrido
inmediatamente después de tocar el router, como manda la instrucción, y de nuevo al final) ·
`uv run pytest -v` → **`1685 passed, 1 skipped, 55 warnings in 2609.64s (0:43:29)`**, exit 0, una
sola vez al final del batch. Cobertura total 89% (4498 statements, 443 sin cubrir).

**El contraste con la corrida 2 es la prueba definitiva de H10:** esa corrida reportó
`1334 passed, 305 skipped`; esta reporta `1685 passed, 1 skipped`. Los 305 skips se volvieron
ejecuciones. **`format_skip_summary` no imprimió nada, y esta vez su ausencia significa algo
concreto:** el gate imprime su línea ante cualquier skip de integración no exento, y el único skip
que quedó —
`tests/integration/observability/test_e2e_auto_instrumentation.py::test_opensearch_span_appears_for_lexical_search`
— es un `@pytest.mark.skip` DECLARADO POR EL AUTOR (no existe instrumentor de OTel para OpenSearch en
PyPI), o sea exento por diseño según `is_gate_exempt`. **Cero skips por infraestructura faltante en
toda la suite.** La migración `f7a8b9c0d1e2`, que la corrida 2 midió con **0% de cobertura y "sigue
sin correr ni una vez"**, corrió en esta.

Además, la batería completa de lo tocado, con el gate duro de integración:

```
KB_REQUIRE_INTEGRATION=1 uv run pytest --no-cov \
  tests/unit/test_query_schema.py tests/unit/test_endpoint_schemas.py \
  tests/unit/test_query_router_conversation.py tests/unit/observability/test_pipeline_span.py \
  tests/integration/test_query_persists_turn.py tests/integration/test_query_endpoint.py \
  tests/integration/test_api_endpoints.py tests/integration/test_b3_e2e.py
=> 125 passed, 8 warnings in 23.39s        (cero skips)
```

---

# Corrida 4 — verificación de las fases 2-5 con Docker arriba, Fase 7 completa y Fase 8 hasta el `review-start`

Alcance recibido: registrar la evidencia que el orquestador acababa de medir, decidir cuáles de las
tareas abiertas de las fases 2-5 quedan satisfechas por esa evidencia, **correr lo que faltara**, y
ejecutar las fases 7 y 8. Cero commits, otra vez: el `review-start` de la fase 8 corre sobre el árbol
sucio y los commits van después del validador acotado.

## Estado al cierre: 60 de 63 tareas

| Fase | Marcadas | Abiertas | Estado |
|---|---|---|---|
| 0 (U0) | 0.1-0.4 (4/4) | — | completa y verificada |
| 1 (U1) | 1.1-1.8 (8/8) | — | completa y verificada |
| 2 (U2) | 2.1-2.6 (6/6) | — | **cerrada en esta corrida** |
| 3 (U3) | 3.1-3.6 (6/6) | — | **cerrada en esta corrida** |
| 4 (U4) | 4.1-4.10 (10/10) | — | **cerrada en esta corrida** |
| 5 (U5) | 5.1-5.9 (9/9) | — | **cerrada en esta corrida** |
| 6 (U6) | 6.1-6.9 (9/9) | — | completa desde la corrida 3 |
| 7 (U7) | 7.1-7.4 (4/4) | — | **completa** |
| 8 (WU-8) | 8.1-8.4 (4/7) | 8.5, 8.6, 8.7 | frontera de ejecutor: ver §Fase 8 |

## Corrección de conteo: las tareas abiertas eran DOCE, no once (H17)

Tanto el encabezado de este archivo como el espejo en Engram y el prompt de esta corrida hablan de
"las once tareas abiertas (2.6, 3.6, 4.4-4.10, 5.7-5.9)". La enumeración suma **doce**: 1 + 1 + 7 + 3.
La aritmética global cierra igual (40 marcadas + 23 abiertas = 63, donde 23 = 12 de las fases 2-5 + 4
de la fase 7 + 7 de la fase 8), así que el desliz estaba sólo en el rótulo. Se corrige acá porque
"once" repetido en tres artefactos se vuelve un hecho por inercia.

## Lo que midió el orquestador y esta corrida sólo REGISTRA

Cuatro mediciones, todas con `KB_REQUIRE_INTEGRATION=1`, o sea con un `skip` como fallo de sesión:

1. **Los tres archivos de integración del cambio, juntos: `46 passed, 2 warnings in 29.53s`, cero
   skips.** Incluye los doce tests de migración que la corrida 2 midió con **0% de cobertura y "sin
   correr ni una vez"**: corrieron y pasaron.
2. **Trampa 1 (ventana de detalle), mutación contra Postgres real.** `_LIST_TURNS_SQL:239`
   `ORDER BY turn_index DESC` → `ASC` ⇒ **2 failed**, con `assert [2, 1, 0] == [0, 1, 2]` y
   `AssertionError: ?limit=2 over turns [1, 2, 3] MUST return the two most recent, ascending: expected
   [2, 3], got [2, 1]. Returning [1, 2] means the page is ORDER BY turn_index ASC LIMIT and opens the
   conversation at its oldest turns.` Restaurado ⇒ `3 passed`.
3. **Trampa 2 (`message_count`), mutación.** Constante reescrita a `count(m.id) ... LEFT JOIN ...
   GROUP BY c.id, c.title, c.updated_at` ⇒ **1 failed**: `_LIST_CONVERSATIONS_SQL MUST NOT aggregate
   before the LIMIT.` Restaurado ⇒ `1 passed`, archivo byte-idéntico por `diff -q`. **Es un guard de
   FORMA, no una prueba de rendimiento.** Y el dato más útil de esa medición es el intento fallido
   previo: renombrar sólo el alias (`AS message_count` → `AS msg_cnt_group_by`) **no** disparó el
   guard (`2 passed` mutado y restaurado). El guard se apoya en la forma del SQL, no en el alias — una
   mutación tiene que atacar lo que la aserción realmente lee.
4. **El eje de persona de RLS, mutación, la decisiva del cambio.** Borrar la línea
   `AND owner_sub = NULLIF(current_setting('app.current_user_sub', true), '')` de
   `_TWO_AXIS_PREDICATE` retira el eje de las **cuatro** expresiones a la vez (USING y WITH CHECK en
   las dos tablas) porque el predicado se escribe una sola vez y se reusa ⇒ **6 failed, 11 passed**,
   con `owner A read owner B's conversation row inside the same organization`, `NO policy consumes
   app.current_user_sub. The GUC is decorative, exactly like app.current_project_ids, and per-person
   isolation is not actually enforced.` y el test de plan cayendo con `the plan chain was ['Limit',
   'Result', 'Sort', 'Bitmap Heap Scan', 'Bitmap Index Scan']`. Restaurado ⇒ **17 passed**, migración
   byte-idéntica por `diff -q`.

**Sobre la numeración de turnos del escenario 5.8a**: el fixture fija `turn_index` 1/2/3 por SQL
directo y el escenario de spec ilustra 0/1/2. El escenario declara la intención **posicionalmente**
("los dos más recientes de los tres sembrados") y permite explícitamente cualquiera de las dos
numeraciones siempre que los valores queden fijados. Es una diferencia ilustración-vs-fixture, **no
una divergencia**.

## Cómo se decidió qué marcar: RED observado vs test que pasa

La regla aplicada, tarea por tarea: una tarea que pide **un test que pase** se cierra con la corrida
verde y el gate duro. Una tarea que pide un **RED observado** no se cierra con un test verde, y donde
nadie observó ese RED en su momento se corrió una **mutación** que produce el fallo equivalente. Eso
no es un sustituto degradado: **es evidencia más fuerte que el RED original**, porque el RED de un
módulo que todavía no existe falla por `ModuleNotFoundError` —una razón compartida por cualquier
defecto— mientras que la mutación falla por el defecto exacto que el test declara, con el resto del
sistema en su estado final. Donde ninguna de las dos cosas existía, la tarea no se marcó.

## Lo que esta corrida corrió porque la evidencia recibida no lo cubría

Ocho ejecuciones nuevas. Cada mutación se restauró y se verificó byte a byte con `md5sum -c`.

| # | Qué | Resultado |
|---|---|---|
| 1 | `uv run pytest -v --no-cov tests/unit/test_require_dependency.py tests/unit/test_conversation_title.py tests/unit/test_conversations_endpoint.py` | **60 passed**, con `test_no_protected_endpoint_allows_optional_project_id` PASSED |
| 2 | `KB_REQUIRE_INTEGRATION=1 uv run pytest -v --no-cov tests/integration/test_guc_runtime_wiring.py` | **18 passed**, cero skips, con `test_user_sub_guc_does_not_leak_across_pooled_connections` PASSED |
| 3 | **Mutación M0** — `_SET_USER_SUB` a `set_config('app.current_user_sub', :sub, false)` (SET global en vez de SET LOCAL) | **1 failed, 17 passed**: `AssertionError: app.current_user_sub survived the transaction boundary: 'auth0\|leak-probe-...'. That is a global SET, not SET LOCAL, and it hands the next request the previous caller's identity.` |
| 4 | **Mutación M1** — agregado `COALESCE(MAX(m.turn_index) + 1, 0)` → literal `0`, corrida contra el archivo de RLS (la fase 6 la había medido desde `/query`, no con el test que la tarea 4.7 asigna) | **6 failed, 11 passed**, `test_insert_message_into_brand_new_conversation_persists_turn_zero` entre ellos, con la causa raíz exigida: `RuntimeError: INSERT INTO conversation_messages stored NO row ... the COALESCE(MAX(m.turn_index) + 1, 0) aggregate is missing ... the insert is a silent no-op.` (`conversation_repository.py:373`) |
| 5 | **Mutación M2** — `NULLIF` retirado del eje `owner_sub` de la política | **17 passed**: la mutación es **vacua**. Ver H16 |
| 6 | **Mutación M3** — trigger suprimido sólo para el renombrado, agregando `AND OLD.title IS NOT DISTINCT FROM NEW.title` al `WHEN (pg_trigger_depth() = 0)` | **1 failed, 16 passed**, y el único fallo es `test_rename_lifts_conversation_to_top_of_activity_order`: `a rename MUST lift the conversation to the top (accepted trigger consequence)`. Que falle sólo ése prueba que la mutación es quirúrgica |
| 7 | **Mutación M4** — el mismo borrado del eje de persona, pero medido contra los guards de CATÁLOGO de la migración, que la mutación del orquestador no había ejercido (corrió sólo el archivo de comportamiento) | **2 failed, 10 passed**, y los dos que caen son los guards de catálogo: `the child policy's USING must constrain owner_sub, not just org_id` y `tenant_owner_isolation_conversations USING must reference app.current_user_sub`. La misma mutación, vista desde el catálogo en vez del comportamiento |
| 8 | **Mutación M5** — `GRANT SELECT, INSERT, UPDATE` → `... , DELETE` en las dos tablas | **2 failed, 10 passed**: `Failed: DID NOT RAISE <class 'Exception'>` (el `DELETE` funcionó) y `AssertionError: mobeats_app must NOT hold DELETE on conversations (design deviation C)`. El desvío C está cubierto por partida doble, no por un solo test |

Además, la verificación de no-regresión que pide la tarea 5.9: `test_no_protected_endpoint_allows_optional_project_id`
vive en `tests/unit/test_require_dependency.py:512`, archivo que **sí** aparece modificado en el árbol
sucio. `git diff --stat` sobre él: **217 insertions(+), 0 deletions**, y el único hunk arranca en la
línea 585, después del cierre de esa función. El guardrail está verde y sin tocar, y eso está
verificado por el diff, no supuesto.

## H16 — una mutación que `tasks.md` declaraba obligatoria es VACUA, y está medida

La fila 4.4 de la tabla de evidencia prometía: "Quitar `NULLIF` del término `owner_sub` ⇒
`owner_sub = ''` matchea una fila de dueño vacío". **No pasa.** Con
`owner_sub = current_setting('app.current_user_sub', true)` el archivo de RLS da **17 passed**.

La razón ya estaba escrita en el docstring de la propia migración (líneas 37-42) y nadie la conectó
con la fila de la tabla: `owner_sub` es `text`, **no hay cast que reviente**, y
`CHECK (owner_sub <> '')` hace **inexpresable** la fila de dueño vacío que la mutación necesitaría
para distinguirse. Ese `NULLIF` es defensa en profundidad cuyo modo de falla es inalcanzable mientras
el CHECK viva. La mitad falsable de ese test —cero filas— sí queda cubierta, por la mutación del eje
de persona.

Se registra por dos razones: porque una fila de tabla que promete un RED inalcanzable erosiona la
confianza en todas las demás, y porque es el mismo patrón que el intento del alias en la trampa 2 —
**una mutación sólo vale si ataca lo que la aserción lee**.

## Fase 7 (U7) — reversibilidad y los cinco gates

- **7.1 reversibilidad de punta a punta.** Cubierta por los dos tests que nacieron en U2 y que esta
  vez corrieron: `test_conversation_migration_downgrade_removes_everything_and_upgrade_restores` y
  `test_conversation_downgrade_loses_persisted_rows_by_design`, los dos verdes dentro de
  `12 passed, cero skips`. **No hacen menos que el comando de la tarea: hacen exactamente eso.**
  `_run_alembic` es un `subprocess` que corre `python -m alembic downgrade e6f7a8b9c0d1` y después
  `upgrade head` con el `DATABASE_URL` del contenedor — "la forma en que lo corre producción", dice su
  docstring, y por eso no se duplicó a mano. El primero verifica que no queden tablas, políticas,
  trigger, **función** ni **índice** (los dos últimos son el residuo que deja un `downgrade` que sólo
  dropea tablas), que al volver RLS esté `ENABLE`+`FORCE` en las dos tablas y que la revisión estampada
  sea `f7a8b9c0d1e2` y no "algún head". El segundo siembra un padre y una hija, hace el ciclo completo
  y exige `count == 0` en las dos tablas: **el dato no vuelve, y eso es una aserción, no una nota al
  pie**. El target del `downgrade` es la revisión EXPLÍCITA, nunca `-1`, por el precedente
  `test_vector_persistence.py:348`. Fase 7 no necesitó archivos nuevos: es la corrida de un test de U2,
  tal como el documento anticipaba.
- **7.2 los cinco gates**, desde `apps/backend`, en orden, una sola vez la suite completa:
  `uv run ruff check .` ⇒ `All checks passed!` · `uv run ruff format --check .` ⇒
  `311 files already formatted` · `uv run mypy src` ⇒ `Success: no issues found in 145 source files` ·
  `uv run lint-imports` ⇒ `Contracts: 3 kept, 0 broken.` · `KB_REQUIRE_INTEGRATION=1 uv run pytest -v`
  ⇒ **`1685 passed, 1 skipped, 55 warnings in 2154.54s (0:35:54)`**, exit 0, cobertura 89%. El único skip es `test_opensearch_span_appears_for_lexical_search`, un `@pytest.mark.skip` declarado por el autor (no existe instrumentor de OTel para OpenSearch en PyPI), exento por diseño según `is_gate_exempt`. `format_skip_summary` **no imprimió**, y con el gate duro encendido su silencio significa cero skips por infraestructura faltante. Mismos números que la corrida 3, que es lo esperable: esta corrida no agregó tests, verificó los que ya existían.
- **7.3** `task ci:validate` ⇒ los 8 archivos de CI OK,
  `OK: todos los items de script son strings en 8 archivo(s)`.
- **7.4 criterios de aceptación que no son de test**, los cuatro verificados y ninguno supuesto:
  cero rutas de `apps/frontend` en el árbol sucio (`git status --porcelain -uall` filtrado);
  `target_metadata = None` en `env.py:46`, con su docstring explicando que la migración es DDL escrito
  a mano; **cero modelos declarativos**: el grep de `DeclarativeBase|declarative_base|MetaData(|sa.Table(|Mapped[`
  sobre `src/mobeats_kb/` no devuelve nada; y D1, D3 y D5 documentados donde viven —
  `domain/entities/conversation.py:38-46` (por qué `owner_sub` es un `str` pelado sin FK a `users`),
  `api/routers/query.py:67-71` y `:206-207` (`Action.READ` sobrevive aunque el endpoint escriba, con el
  argumento del `viewer`), y `api/routers/conversations.py:34` y `:251-263` (las tres rutas, el `PATCH`
  incluido, y su lectura conjunta con D3).

## Fase 8 (WU-8) — hasta dónde llega esta corrida, y por qué se detiene ahí

- **8.1** cumplida por construcción: cuatro corridas, cero commits de código. `HEAD` sigue en
  `62da462`.
- **8.2** `reviews/policy.md` escrito y proofread **antes** de `review-start`, con la clasificación
  determinista (tier **High** ⇒ 4R completo, con la tabla de categorías y su evidencia), los nueve
  ítems declarados para las lentes, el estado de evidencia y el alcance no cubierto. Sus bytes quedan
  ligados por `policy_hash`: no se toca después.
- **8.3** `reviews/intended-untracked.txt` generado de `git status --porcelain -uall` filtrando `^??`,
  **excluyendo `openspec/changes/conversation-domain-backend/**`**: esos son salidas de la propia
  revisión y ligarlos garantiza `scope-changed` en el gate de PR en cuanto se escriba el ledger o el
  receipt.
- **8.4** `gentle-ai review-start` sobre el árbol **sucio**, con el manifiesto. El resultado —
  `base_tree`, `candidate_tree`, cantidad de paths e `identity` — queda registrado abajo.
- **8.5, 8.6 y 8.7 quedan ABIERTAS, y no por falta de tiempo.** Un ejecutor de fase de SDD no lanza
  lentes 4R, refuters, actores de corrección ni validadores acotados: eso lo arranca el orquestador
  padre dentro de una única operación `review/start(target)`. Y los commits van **después** del
  validador acotado, por el orden que este documento declara no negociable. Inventar un estado de
  lifecycle o commitear antes de la revisión habría costado el lineage, que es exactamente el error que
  este orden existe para prevenir.

## Salida real de `review-start` (tarea 8.4)

```
gentle-ai review-start --cwd . --lineage conversation-domain-backend \
  --policy-file openspec/changes/conversation-domain-backend/reviews/policy.md \
  --intended-untracked-manifest openspec/changes/conversation-domain-backend/reviews/intended-untracked.txt
=> exit 0
```

| Campo | Valor |
|---|---|
| `lineage_id` | `conversation-domain-backend` |
| `mode` | `ordinary_4r` |
| `generation` | `1` |
| `state` | `reviewing` |
| `base_tree` | `41f9ad4e7f75c0da21244c194c5cff5a420f6a2b` |
| `candidate_tree` / `initial_review_tree` / `final_candidate_tree` | `d81fb528f251052945503609434634c78ac05aee` (los tres iguales: todavía no hubo fix delta) |
| `paths_digest` | `sha256:b5abd9bdf6c783c257abeebcaeeb9c9c806294c9c28276200861d50b5845999d` |
| `intended_untracked_proof` | `sha256:2d88732981d1b20c04ae2269be4efc68253bb350e6a33a07bce854c7f88fbe92` |
| `identity` | `sha256:ef59a37e4744a2cad967063973f1a88ce046e807818153cb3e405df92b620d1c` |
| `policy_hash` | `sha256:0390200fa05a7ef7a98772140471e366b147f15b221dca829140463b73637bac` |
| `fix_delta_hash` | `sha256:e3b0c442...b7852b855` (el hash del vacío) |
| `store_authority` | `repository-git-common-dir` |
| `store_revision` | `sha256:9a5e75b6a5ffc972ee726e65dfdb516ec6dbcdd8b7c5000327205e1cd8ab6d20` |
| `counters` | `full_reviews: 1`, todo lo demás en 0 |
| **paths del target** | **37 = 21 untracked del manifiesto + 16 trackeados modificados** |

**El manifiesto funcionó: `intended_untracked` trae las 21 rutas, no `[]`.** Es la trampa que le costó
dos lineages al lote #2a y la razón por la que el flag —ausente de `--help`— es obligatorio. Las 21
rutas incluyen el árbol completo `tests/fixtures/alembic_two_heads/**` (README más tres revisiones),
que es lo que la tarea 8.3 pedía verificar a ojo.

Los 16 trackeados del target son los 13 de `apps/backend` (`rbac.py`, `main.py`, `routers/query.py`,
`schemas/query.py`, `ids.py`, `tenant_guc.py`, `test_api_endpoints.py`, `test_b3_e2e.py`,
`test_guc_runtime_wiring.py`, `test_query_endpoint.py`, `test_pipeline_span.py`, `test_query_schema.py`,
`test_require_dependency.py`) más tres artefactos openspec: `design.md`,
`specs/conversation-persistence/spec.md` y `tasks.md`.

**Consecuencia operativa, y es la razón por la que 8.4-8.7 quedan en `[ ]`:** `tasks.md` está DENTRO
del `final_candidate_tree`. Cualquier edición posterior a este `review-start` —incluido flipear un
checkbox— cambia el candidate y produce `scope-changed` en el gate de PR. Este archivo
(`apply-progress.md`), la política, el manifiesto y este mirror de la transacción están **fuera** del
target por el filtro de 8.3, así que registrar acá es seguro y editar `tasks.md` no lo es. Quien cierre
8.5-8.7 decide entre aceptar el `scope-changed` (y abrir lineage nuevo) o dejar los checkboxes y que la
evidencia viva en este log.

El espejo no autoritativo de la transacción queda en
`openspec/changes/conversation-domain-backend/reviews/transaction.json`. **La única fuente autoritativa
es el CAS append-only** bajo `<git-common-dir>/gentle-ai/review-transactions/v1/conversation-domain-backend/`
(`HEAD`, `LOCK`, `events`). Si la próxima operación falla por salida de máquina, se usa `review-resume`,
no se vuelve a correr `review-start`.

## Frontera de esta corrida

Lo que **no** se hizo, y no por falta de tiempo: 8.5 (barrida de las cuatro lentes), 8.6 (correcciones
en una única transacción más un validador acotado del fix delta) y 8.7 (commits por unidad de trabajo).
Un ejecutor de fase de SDD no lanza lentes 4R, refuters, actores de corrección ni validadores acotados
—eso lo arranca el orquestador padre dentro de la operación `review/start(target)` que ya está abierta
en `state: reviewing`, `generation: 1`— y los commits van después del validador, por el orden que este
documento declara no negociable. La transacción está abierta y bien formada: el siguiente paso legal es
la barrida de lentes, no otro `review-start`.

## Nada se marcó sobre evidencia no corrida

Es la única razón por la que el cambio es auditable hasta acá, así que se deja explícito: las doce
tareas de las fases 2-5 se cerraron con ejecución real —46 tests de integración con el gate duro, más
ocho ejecuciones nuevas de esta corrida— y no con la inferencia de que "probablemente corran".

Quedan **dos** filas de evidencia sin mutación observada, las dos declaradas en su celda en vez de
maquilladas: la de 2.1 (quitar el `DROP` de la función en `downgrade()`, que el test ya distingue con una
aserción explícita sobre `pg_proc`) y la del trigger en 2.2 — crear el trigger sin
`WHEN (pg_trigger_depth() = 0)` no falla sólo ese test: el `BEFORE UPDATE` que escribe `updated_at` se
re-dispara y arrastra al archivo entero con errores de recursión, así que el fallo no sería atribuible a
la aserción. La mutación quirúrgica del trigger que SÍ se corrió es la M3.

# Corrida 5 — transacción de corrección

> Alcance de esta corrida: **la única transacción de corrección** del review acotado de
> `conversation-domain-backend` (#2b-1), siete unidades de trabajo atómicas. Rama
> `feat/conversation-domain-backend`. **Cero commits**: el commit lo hace el orquestador después de
> correr el validador acotado del fix delta. Strict TDD: **ON**. Docker **arriba**, así que toda la
> capa de integración se ejecutó con `KB_REQUIRE_INTEGRATION=1`. Comentarios y docstrings de
> `apps/backend` en inglés; artefactos openspec en español neutro.
>
> **`tasks.md` NO se tocó.** Está dentro del target del review y editarlo movería el
> `candidate_tree` por razones de contabilidad. Las tareas 8.4-8.7 siguen sin marcar a propósito; la
> razón está en `reviews/README.md`.
>
> Alcance = exactamente el array `correction_scope` del ledger congelado: C1, C2, W3, W4, W5, W6 y
> S1+S4. El array `declared_not_corrected` (W1, W2, W7, W8, S2, S3) **no se tocó**.

> **Nota sobre el preámbulo del archivo.** No se tocó: este log es apendizado y las corridas 1 a 4
> quedan byte a byte idénticas, preámbulo incluido. Su índice de secciones por lo tanto no menciona
> esta quinta, y su recuento de "59 de 63 tareas" sigue siendo el del cierre de la corrida 4 —esta
> corrida no marca ninguna tarea, porque `tasks.md` está congelado dentro del target—.

## Método de mutación

`cp` a backup más `md5sum -c` y `diff -q` para revertir. **Nunca `git checkout --`**: el árbol está
sin commitear y `checkout` destruiría trabajo no commiteado junto con la mutación. Cinco mutaciones
corridas (M1 a M5), las cinco revertidas y verificadas por hash.

## Unidades de trabajo

| U | Hallazgo | RED observado (mensaje real) | GREEN | Mutación |
|---|---|---|---|---|
| WU-1 | C1 (CRITICAL) | **500** medido, no inferido — ver abajo | 404 en las dos rutas de path | el propio RED es la mutación (delta idéntico) |
| WU-2 | C2 (CRITICAL) | `assert 81 == 80`, `assert 81 <= 80`, `ValidationError: String should have at most 80 characters` | título derivado ≤ 80 en las tres ramas | M1: revertir el budget ⇒ 422 en el round trip |
| WU-3 | W3 (WARNING) | tres invocaciones de `pg_dump` medidas en contenedor | texto del plan de rollback corregido | N/A (documentación) — la medición reemplaza la mutación |
| WU-4 | W4 (WARNING) | M2: borrar la rama ⇒ **106 tests verdes** | comentario corregido + test que ejercita la rama | M2b: borrar la rama ⇒ 1 fallo, el nuevo test |
| WU-5 | W5 (WARNING) | `AttributeError: '_SpyConnection' object has no attribute 'business_parameters'` | el spy registra `parameters`; el test lee el título enlazado | M3a: borrar `_strip_title` ⇒ el test falla |
| WU-6 | W6 (WARNING) | M4: borrar el predicado ⇒ 2 fallos, los dos nuevos | cobertura de `before` en los dos niveles | M4, la que nombra el ledger |
| WU-7 | S1+S4 (SUGGESTION) | M5: quitar el `touch` ⇒ el nuevo test falla | coda vacua reemplazada por un test de dos conversaciones | M5 |

### WU-1 — C1: la guarda de UUID, y la medición que ninguna lente pudo hacer

El ledger clasificó C1 como `corroborated-cross-lens` y anotó explícitamente que *"el comportamiento
exacto del driver ante un uuid malformado por path"* no era verificable por lectura estática. **Medido**:

`GET /projects/{pid}/conversations/not-a-uuid-at-all` con token válido responde

```
500 Internal Server Error
{"type":"about:blank","title":"Internal Server Error","status":500,
 "detail":"An unexpected error occurred. Please try again later.", ...}
```

y en el log, `ERROR mobeats_kb.auth unhandled exception on /projects/{pid}/conversations/not-a-uuid-at-all`
con esta cadena de excepciones:

```
ValueError: invalid UUID 'not-a-uuid-at-all': length must be between 32..36 characters, got 17
  (asyncpg/pgproto/uuid.pyx: pg_uuid_bytes_from_str)
→ asyncpg.exceptions.DataError: invalid input for query argument $1: 'not-a-uuid-at-all'
→ sqlalchemy.dialects.postgresql.asyncpg.AsyncAdapt_asyncpg_dbapi.Error
```

**Refinamiento del mecanismo, y es una corrección al ledger.** `schemas/query.py:88-91` —citado como
proof_ref— dice que *"a malformed string surfaces as SQLSTATE 22P02"*. La medición muestra que **no
llega a haber SQLSTATE**: asyncpg falla del lado del CLIENTE al codificar el parámetro `$1`, antes de
que el statement salga hacia PostgreSQL. El resultado observable (500 genérico) es idéntico, así que
la conclusión del hallazgo se sostiene; el mecanismo que la produce es uno más temprano.

El fix espeja el precedente vivo de `sources.py:1160-1167`, factorizado en un helper porque son DOS
rutas y el razonamiento no debe duplicarse: `_canonical_conversation_id` hace
`str(uuid.UUID(conversation_id))` dentro de un `try` y levanta `HTTPException(404)` en `ValueError`.
Se preserva la asimetría declarada: el `conversation_id` del **body** de `POST /query` sigue en 422
por su `field_validator`, y `test_post_query_with_malformed_conversation_id_returns_422` sigue verde.

### WU-2 — C2: 80 es la única cota

Medición previa del orquestador: `derive_title('a'*200)` ⇒ **81 caracteres**. Verificado además que
las **tres** ramas de truncado devolvían 81, no dos: la de límite de palabra
(`normalized[80] == " "`), la de corte duro (`boundary <= 0`) y —la única que ya cumplía— la de corte
en boundary interior. El RED las cubre a las tres (`"a"*200`, `"a"*81`, `"y"*80 + " tail"`).

Arreglado en `derive_title` y **no** en el schema: `budget = CONVERSATION_TITLE_MAX_LEN - len(_ELLIPSIS)`.

**Aserciones existentes modificadas — antes / después / por qué no es más débil:**

1. `test_title_from_single_long_token_cuts_at_character_boundary`
   - **antes**: `len(body) == CONVERSATION_TITLE_MAX_LEN` y `body == "a" * CONVERSATION_TITLE_MAX_LEN`
     (o sea, un título total de 81).
   - **después**: `len(title) == CONVERSATION_TITLE_MAX_LEN` **más**
     `len(body) == CONVERSATION_TITLE_MAX_LEN - len("…")` **más** `body == "a" * (MAX_LEN - 1)`.
   - **por qué es más fuerte**: pasa de fijar UN número exacto (el body) a fijar DOS (el total y el
     body), e incluye el que el defecto violaba. Sigue siendo igualdad exacta, no una desigualdad.

2. `test_derive_title_never_returns_empty_or_over_length`
   - **antes**: `len(title) <= CONVERSATION_TITLE_MAX_LEN + 1`.
   - **después**: `len(title) <= CONVERSATION_TITLE_MAX_LEN`.
   - **por qué es más fuerte**: la cota se aprieta en un carácter y ahora coincide con lo que el
     docstring del propio test ya afirmaba —que un título más largo que la cota "is a row the system
     can write and then cannot validate"—. El docstring no cambió de sentido; la aserción se puso a
     la altura.

Agregado, porque comparar dos números no es lo mismo que verificar que el schema acepta el valor:
`test_every_derived_title_is_accepted_verbatim_by_the_rename_schema`, que pasa cada rama de
derivación por el modelo pydantic real; y el round trip de punta a punta
`test_derived_title_is_accepted_verbatim_by_the_rename_endpoint`, que hace `POST /query` con 200
caracteres sin espacios, lee el título por el detalle y lo devuelve por `PATCH`.

**Mutación M1** (volver a `budget = CONVERSATION_TITLE_MAX_LEN`):

```
AssertionError: the server derived a title its own rename endpoint refuses: got 422 for
'aaaa…' (81 characters). Body: {"status":422,
"detail":"body -> title: String should have at most 80 characters", ...}
```

**Texto de spec corregido junto con el código** (y es una edición trackeada dentro del target, ver
Riesgos): `specs/conversation-persistence/spec.md` decía "se corta en el límite de carácter (80)" y
"su largo sin la elipsis es exactamente 80", o sea describía los 81. Corregido a 79 + elipsis = 80,
con el párrafo que explica por qué la elipsis cuenta adentro.

### WU-3 — W3: el respaldo, medido en vez de inferido

El ledger marcó W3 como `inferential`. Se convirtió en medición: contenedor `pgvector/pgvector:pg16`
con la migración aplicada y una conversación sembrada.

| Invocación | Resultado |
|---|---|
| `pg_dump -U mobeats_app -t conversations -t conversation_messages` | **exit 1**: `pg_dump: error: query failed: ERROR: query would be affected by row-level security policy for table "conversation_messages"` |
| idem `--enable-row-security`, sin GUCs | **exit 0**, `COPY` presentes, **0 filas de datos** |
| `pg_dump -U postgres` (el `SUPERUSER` LOCAL-ONLY) | **exit 0**, **1 fila** |

La fila del medio es la peligrosa y es la que el texto viejo del plan habilitaba sin decirlo: un
comando que **termina bien** y produce un archivo sin datos. `design.md` ahora trae la tabla, la
distinción local (CNPG con el `SUPERUSER` de `postInitSQL`, rotulado LOCAL-ONLY) versus gestionado
(RDS externo, ese `Cluster` CR deshabilitado, rol `NOSUPERUSER / NOBYPASSRLS`), los dos caminos que
un operador gestionado sí tiene (snapshot/PITR del proveedor; `--enable-row-security` con los dos
GUCs por `PGOPTIONS`, que rescata una sola persona en una sola organización) y, dicho sin
eufemismos, lo que **no** puede hacer: un volcado lógico completo con las credenciales de la
aplicación.

### WU-4 — W4: el comentario falso, y la rama que nadie ejercitaba

**Medición del defecto (M2, sobre el código ya corregido por WU-2)**: borrar las cuatro líneas de la
rama `normalized.endswith(_ELLIPSIS)` deja **106 tests verdes** —toda la superficie de conversación,
unitaria e integración incluida—. Exactamente el escenario de falla que W4 describe.

**El comentario decía algo falso y ahora dice algo que además cambió de contenido tras WU-2.** Antes
del fix de C2, la rama era alcanzable por la salida de la propia función (81 caracteres terminados en
elipsis). Después del fix **ya no lo es**: todo título derivado mide ≤ 80 y sale por el retorno
temprano. Entonces la rama no es código muerto ni "texto de un tercero": es el **camino de
compatibilidad para las filas que la versión PRE-C2 ya escribió** en `conversations.title`. Por eso
la cota interna se queda en `CONVERSATION_TITLE_MAX_LEN` y no se aprieta al `budget`: apretarla
volvería a cortar justo las filas que la rama existe para proteger.

**Cómo se confirmó que el test nuevo pega en la rama y no en el retorno temprano**, dos formas
independientes:
1. Aritmética: el input es `"a"*80 + "…"` = **81** caracteres, y el retorno temprano exige `<= 80`,
   así que no puede disparar.
2. Mutación M2b: con la rama borrada, falla **exactamente un** test —el nuevo— con
   `re-deriving a pre-C2 over-length title changed it: 'aaa…'(81) -> 'aaa…'(80)`.

Se agregó también `test_derive_title_still_cuts_an_over_length_title_whose_head_is_too_long`, la
triangulación que impide reescribir la rama como un `endswith` pasa-todo (que convertiría la cota de
largo en una sugerencia).

**Consecuencia registrada y deliberadamente no maquillada**: una fila legacy de 81 caracteres vuelve
tal cual, y `RenameConversationRequest` la sigue rechazando. Hacer renombrables esas filas es un
backfill de datos, no una propiedad de esta función; el docstring del test nuevo y el del test de
round trip lo dicen para que nadie lea la idempotencia como una garantía de largo.

### WU-5 — W5: el spy ciego

**RED real**: `AttributeError: '_SpyConnection' object has no attribute 'business_parameters'`.

`_SpyConnection` ahora guarda `executions: list[tuple[str, Any]]` como único registro y expone cuatro
vistas derivadas (`statements`, `guc_statements`, `business_statements`, `business_parameters`), así
que los tests que indexaban `spy.statements` por posición siguen funcionando sin tocarse. El spy es
local a `test_conversations_endpoint.py` (verificado por grep en todo `apps/backend`): ningún otro
test dependía de que `parameters` se descartara, y los 30 del archivo pasan.

El test de trim conserva sus dos aserciones anteriores —la del 200 y la del body— con un comentario
que dice que la del body es la fila enlatada volviendo y **no** evidencia sobre el recorte, y agrega
la portante sobre `spy.business_parameters[0]["title"]`.

**Mutación M3a** (borrar `_strip_title`): 3 fallos, entre ellos

```
AssertionError: the handler bound '  Onboarding  ' into the UPDATE. The title MUST be trimmed
BEFORE it reaches SQL, otherwise '  Onboarding  ' and 'Onboarding' become two different stored
titles for the same intent
```

**Mutación M3b** (`mode="before"` → `mode="after"`): 2 fallos, y **ninguno de ellos es el test de
trim**. El ledger la ofrecía como equivalente a M3a; medida, no lo es: con un validador `after` el
recorte igual ocurre, así que el valor enlazado sigue recortado. Lo que rompe es
`test_patch_conversation_invalid_title_returns_422_and_does_not_change_row["   "]`, porque las cotas
de largo corren antes del validador y `"   "` pasa `min_length=1`. Se registra la diferencia en vez
de reportar la mutación del ledger como corroborada.

### WU-6 — W6: `before` deja de ser un parámetro público sin cobertura

Tres tests nuevos, dos niveles:

- **No salteable (sin Docker)**:
  `test_list_turns_sql_applies_before_as_a_null_tolerant_exclusive_predicate` —el guard textual que
  antes sólo miraba `DESC` y `LIMIT`, ahora exige el predicado, su tolerancia a NULL y que el cursor
  sea **exclusivo** (`<`, no `<=`)—, y
  `test_get_own_detail_binds_before_as_a_parameter_on_both_shapes`, que prueba que el cursor llega
  enlazado y no interpolado, para el valor real **y** para `None` (el predicado NULL-tolerante sólo
  funciona si `None` se enlaza en vez de omitirse del mapping). Más
  `test_detail_negative_before_returns_422`, la cota `ge=0` declarada que tampoco tenía test.
- **Conductual (integración, real Postgres)**:
  `test_detail_before_cursor_pages_backwards_through_the_turns`, con cuatro turnos sembrados
  (0, 1, 2, 3) y los cuatro comportamientos: `before` ausente ⇒ ventana completa; `before=2` ⇒
  `[0, 1]` (estrictamente menores); `before=3&limit=2` ⇒ `[1, 2]` (los dos más recientes **debajo**
  del cursor, que es lo que atrapa una implementación que aplique el cursor DESPUÉS del LIMIT);
  `before=0` ⇒ página vacía **con el header presente**.

**Mutación M4** (borrar `AND (CAST(:before AS integer) IS NULL OR turn_index < CAST(:before AS integer))`):
2 fallos, y son los dos nuevos —los 26 tests preexistentes de esos dos archivos siguen verdes, que es
la prueba de que la cobertura nueva es la que trabaja—.

```
AssertionError: _LIST_TURNS_SQL MUST filter turns STRICTLY below the bound :before parameter
AssertionError: before=2 MUST return only the turns strictly below 2; got [0, 1, 2, 3]
```

### WU-7 — S1 y S4: la coda vacua

Se eligió **el test propio**, que era la preferencia declarada. La coda de
`test_updated_at_touch_is_the_last_statement_of_the_query_transaction` se borró y su línea de resumen
dejó de prometer "and the list re-orders"; **la aserción principal (último statement = el touch del
padre) no se debilitó**, y el docstring ahora dice por qué la coda no podía fallar: un dueño con UNA
conversación hace que `conversations[0]["id"]` coincida bajo cualquier orden.

Nuevo: `test_a_new_turn_lifts_its_conversation_above_another_in_the_activity_order`. Dos
conversaciones del mismo dueño, **se afirma el orden inicial `[B, A]` antes** de la tercera request
—sin eso, la aserción final pasaría sobre una lista que nunca se movió, que es el defecto que este
test reemplaza— y después un turno nuevo sobre A tiene que dejar `[A, B]`.

No se tocó la firma de `touch` ni el llamador: si el `bool` descartado debe afirmarse es una pregunta
de diseño que el ledger dejó **declarada**.

**Mutación M5** (quitar `await conversations.touch(...)`):

```
AssertionError: a new turn on 3b5e294e-… MUST lift it above 7a2f132e-… in the activity-ordered
list; got ['7a2f132e-…', '3b5e294e-…']. An unchanged order means the parent touch did not move
updated_at
```

## Gates, una sola vez al final

| Gate | Resultado |
|---|---|
| `uv run ruff check .` | `All checks passed!` |
| `uv run ruff format --check .` | `311 files already formatted` (dos archivos de test necesitaron `ruff format`; se corrió y se re-verificó) |
| `uv run mypy src` | `Success: no issues found in 145 source files` |
| `uv run lint-imports` | `Contracts: 3 kept, 0 broken.` (corrido además después de WU-1 y de WU-6) |
| `KB_REQUIRE_INTEGRATION=1 uv run pytest -v` | **1703 passed, 1 skipped**, coverage **89%**, 2040.97s, exit 0 |

Baseline pre-corrección: `1685 passed, 1 skipped`, coverage 89%. Delta: **+18 tests**, cero fallos,
cobertura sostenida.

**El único skip.** Es `tests/integration/observability/test_e2e_auto_instrumentation.py::test_opensearch_span_appears_for_lexical_search`,
el mismo de la baseline —no es de conversaciones—. En los archivos de conversación bajo el gate duro:
**156 passed, 0 skipped**, que es la condición que esta corrida tenía que cumplir. La salida completa
se leyó sin `tail`, a propósito: la tabla de cobertura empuja la línea del resumen de skips fuera de
cualquier captura corta.

**Nota de higiene descubierta al cerrar.** Los archivos untracked de este lote usan LF; los scripts
de parcheo de esta corrida los reescribieron con `write_text` de Python, que en Windows traduce a
CRLF y habría convertido cada línea de ocho archivos en una línea cambiada del fix delta. Se detectó
comparando bytes contra un backup y se normalizó de vuelta a LF. Los dos artefactos openspec
trackeados (`design.md`, `specs/conversation-persistence/spec.md`) ya eran CRLF en el working tree
por `core.autocrlf=true`, así que ahí no hubo churn: su `git diff --numstat` es 59/6 y 41/9, o sea
sólo los hunks de esta corrida.

## Archivos tocados

| Archivo | Unidad | Qué cambió |
|---|---|---|
| `src/mobeats_kb/api/routers/conversations.py` | WU-1 | `import uuid`, helper `_canonical_conversation_id`, las dos rutas de path lo usan, sección nueva del docstring de módulo y una línea en cada docstring de handler |
| `src/mobeats_kb/application/services/conversation_title.py` | WU-2, WU-4 | `budget = MAX_LEN - len(_ELLIPSIS)`; comentario del `_ELLIPSIS`, `Returns:` y tabla de reglas actualizados; comentario de la rama de elipsis reescrito |
| `src/mobeats_kb/api/schemas/conversations.py` | WU-2 | nota en el docstring de `RenameConversationRequest`: compartir la constante es necesario y no suficiente, y no hay que ensanchar la cota |
| `tests/unit/test_conversation_title.py` | WU-2, WU-4 | dos aserciones existentes apretadas (ver arriba), tres tests nuevos |
| `tests/unit/test_conversations_endpoint.py` | WU-5, WU-6 | `_SpyConnection` registra `parameters` con cuatro vistas; el test de trim lee el título enlazado; test de `before` negativo |
| `tests/unit/test_conversation_repository_port.py` | WU-6 | guard del predicado `before` y prueba de enlazado en las dos formas |
| `tests/integration/test_conversation_endpoints.py` | WU-1, WU-6 | test de `conversation_id` malformado en GET y PATCH; test del cursor `before` con sus cuatro casos |
| `tests/integration/test_query_persists_turn.py` | WU-2, WU-7 | round trip del título derivado; coda vacua borrada; test de reordenamiento con dos conversaciones |
| `openspec/changes/conversation-domain-backend/design.md` | WU-3 | plan de rollback corregido con las tres mediciones y los dos caminos del entorno gestionado |
| `openspec/changes/conversation-domain-backend/specs/conversation-persistence/spec.md` | WU-2 | la regla de truncado pasa a 79 + elipsis = 80, con su párrafo de razón |

## Frontera de rollback

Cada unidad es reversible por separado: WU-1 revirtiendo el helper y sus dos call sites; WU-2
revirtiendo la línea de `budget` (más el texto del spec); WU-3 sólo texto de `design.md`; WU-4 el
comentario y sus dos tests; WU-5 el spy y su test; WU-6 los tres tests nuevos; WU-7 el test nuevo más
la coda. Ningún cambio de una unidad es precondición de otra, con una sola excepción declarada: el
comentario de WU-4 describe el estado POSTERIOR a WU-2, así que revertir WU-2 sin revertir WU-4
dejaría el comentario describiendo un mundo que no es.

## Lo que esta corrida NO hizo

- **No commiteó.** El commit va después del validador acotado del fix delta, que lo corre el
  orquestador.
- **No tocó `tasks.md`**, y por lo tanto 8.4-8.7 siguen en `[ ]`.
- **No tocó los seis hallazgos de `declared_not_corrected`** (W1, W2, W7, W8, S2, S3). En particular
  W1 —el WARNING más serio del ledger, la regresión de 200 degradado a 500— sigue abierto y exige su
  propia decisión de diseño.
- **No lanzó lentes, refuters ni validadores.** Un ejecutor de fase no arranca operaciones de review.
