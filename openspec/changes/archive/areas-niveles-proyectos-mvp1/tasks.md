# Tasks: areas-niveles-proyectos-mvp1

Excede el presupuesto de 530 palabras del skill, deliberadamente: `sdd-spec` y `sdd-design`
corrieron en paralelo y la reconciliación de sus supuestos es la primera entrega de esta fase, no
un preámbulo. Sin la tabla de divergencias, apply elige en silencio.

---

## Reconciliación spec ↔ design

Regla aplicada: gana el design donde decidió explícitamente. Cada fila dice **qué texto de spec hay
que editar y en qué PR**, porque una divergencia resuelta solo en la cabeza del orquestador es un
MUST colgado esperando (sería la 7ª instancia — riesgo R3 de la propuesta).

| # | Spec dice | Design dice | Resolución | Editar en |
|---|---|---|---|---|
| D1 | `chunks` gana columna de sensibilidad `{P,R,C}`; el SQL lleva **dos** cláusulas (`semantic-retrieval:105-114`) | La sensibilidad es propiedad de `collections`; `(area_id, sensitivity)` es biyectivo con una colección; **cero columnas nuevas en `chunks`** (`design.md:15-20, 31-41`) | **Design.** El propio spec cede: *"lo normativo es la propiedad verificable de cada escenario, no el nombre de la columna"* (`semantic-retrieval:13-17`) | PR3 |
| D2 | El scope viaja como **par** de conjuntos (colecciones, sensibilidades) | `QueryScope(kind, area_id, collection_ids)` — **un** conjunto (`design.md:71-73`) | **Design.** El par colapsa porque la colección ya codifica la sensibilidad | PR3 |
| D3 | Tablas `area_subareas`, `area_folders`, `level_access_grants`, `admin_permissions`, `project_conversations`, `conversation_shares` (`rls-multitenancy:281-283`) | `subareas`, `area_levels`, `level_area_access`, `platform_permission_grants` (`design.md:161-202`) | **Design.** El spec cede los nombres (`:285-287`). **`area_folders` no existe como tabla**: las carpetas *son* filas de `collections` | PR2a |
| D4 | `Action` puede sobrevivir como verbo; la decisión NO se resuelve contra un orden (`rbac-authorization:32-36`) | No lo contradice; `require_org(action)` sigue tomando un verbo (`rbac.py:269,301-302`) | **Compatible.** `Action` sobrevive como nombre de operación; la decisión resuelve contra permiso nombrado | — |
| D5 | `gestionar_fuentes_propias` gatea el alta de fuente (`sources-management:39-42`) | No lo contradice | **Confirmado** | — |
| D6 | Todo endpoint protegido usa `require()` **o** `require_org()` — dos (`api-endpoints:80-82`) | Tres: `require` / `require_org` / `require_scope` (`design.md:80-82`) | **Design.** El guardrail se generaliza a tres | PR3 |
| D7 | `MeResponse` MUST llevar *"el conjunto de colecciones accesibles"* (`level-access-grants:232-235`) | Los `collection_id` **NO** viajan al frontend (`design.md:274-277`) | **Design en el cable, spec en el resolver.** El conjunto existe (`QueryScope.collection_ids`) y es lo que asertan los tests de `identity-provisioning:75,95`; lo que se retira es el campo del **payload** | PR2a |
| D8 | `role_grants` **sobrevive** sin la columna `role`, con RLS y FKs compuestas, y recibe los 2 tests CRITICAL reapuntados (`rls-multitenancy:217-270, 169-181`) | PR2b **dropea `role_grants`** (`design.md:223-224`) | **Design, vía doble reapuntado — RESUELTA (Decisión 4).** PR1 mueve los 2 CRITICAL a `role_grants`; PR2b los mueve a `level_area_access` y agrega un `REMOVED` para el requirement | PR1 **y** PR2b |
| D9 | Sensibilidad como `P`/`R`/`C` (abreviatura) | `('publico_interno','restringido','confidencial')` (`design.md:157`) | **Design.** Los tres literales se fijan una sola vez y el frontend consume esos | PR2a |
| D10 | Fija los **5** `permission_key` de plataforma (`level-access-grants:105-113`); los **6** de administración quedan en prosa (`:138-141`) | Pide que el spec los fije (`design.md:354-355`) | **Hueco vivo**: solo 2 de los 6 aparecen como literal. Se fijan en PR2a antes de sembrar | PR2a |
| D11 | Propuesta: PR1 incluye frontend (`proposal.md:128`) | La fila de PR1 no lo menciona (`design.md:335`) | **Design.** `MeResponse.project_ids` se retira en PR2b, no en PR1 → el frontend no tiene nada que renombrar en PR1 | — |
| D12 | `DELETE /projects/{project_id}/sources/{source_id}` normativo (`api-endpoints:28`) | No lo menciona | **Decisión abierta 5.** Tras PR4 la ruta `/projects/...` nombra colecciones mientras existe un recurso `projects` real que es otra cosa | — |

### Consecuencia de D1 que apply NO debe inferir sola

Con un solo filtro, tres escenarios del spec quedan **imposibles o vacuos** y hay que reescribirlos,
no reinterpretarlos:

- `semantic-retrieval:237` — *"una colección con 2 chunks `P`, 2 `R` y 2 `C`"*: imposible; una
  colección tiene exactamente una sensibilidad. Se reescribe con 3 colecciones de la misma área.
- `semantic-retrieval:221` — *"los dos filtros son independientes y los dos MUST aplicarse"*: falso;
  colapsan en uno. Y `test_semantic_search_sql_filters_collection_set_and_sensitivity_set` asevera
  dos cláusulas que nunca existirán.
- `semantic-retrieval:261-266` — la nota de mutación apunta a *"la cláusula de sensibilidad"*, que
  no existe. La mutación va sobre `ANY(:cids)` (`design.md:312`), o **no cubre nada**.

### Nota de método — verificar un nombre de columna es leer la ÚLTIMA migración, no la primera

Esta fase produjo un falso positivo y vale registrarlo, porque su dirección era la peligrosa.
Afirmé que `conversations.owner_user_id` no existía y que el design tenía un error de DDL. Leí
`20260820_0001:127` —la migración de **creación**, donde la columna es `owner_sub`— y nunca busqué
si algo la renombraba después. Sí lo hacía:
`20260824_0001_b9c0d1e2f3a4_rename_owner_sub_to_owner_user_id.py:103-104` ejecuta
`ALTER TABLE conversations RENAME COLUMN owner_sub TO owner_user_id`, está en la cadena viva
(`revision = "b9c0d1e2f3a4"`, y `20260824_0002:111` la tiene como `down_revision`) y su propia
policy nueva (`:82`) ya constriñe `owner_user_id` contra el GUC `app.current_user_id`.

**El design y la propuesta estaban bien; la "corrección" era lo que habría roto la migración.** Un
esquema no se lee en la migración que crea la tabla: se lee en la última que toca esa columna, o
—más barato— en el código de producción vigente, donde 12 archivos usan `owner_user_id` contra 5
menciones históricas de `owner_sub`, una de ellas un docstring que dice literalmente *"a column
`b9c0d1e2f3a4` renamed away"* (`identity_preflight.py:13`).

Es la misma familia que el `REMOVED` que no matchea ningún requirement: **una lectura parcial se ve
exactamente igual que una completa**, y produce una afirmación con la misma confianza. La defensa es
barata — grepear el nombre de la columna sobre TODO el directorio de versiones, no sobre un archivo.

---

## Decisiones a cerrar ANTES de apply

1. **`DELETE /sources` → fail-closed (solo Admin): CONFIRMADO.** Es destructivo e irreversible
   (purga OpenSearch y S3, `api-endpoints:30-33`); abrir después es barato, cerrar después es fuga.
2. **`/documents/generate` y `/validate/test-case` → PREGUNTA AL CLIENTE, no confirmado.** No son
   destructivos y hoy los alcanza `Action.WRITE`, o sea `analyst` y `qa` (`api-endpoints:230-233`).
   Restringirlos a Admin es una **pérdida de capacidad vigente**, que es exactamente lo que la
   primera pregunta de `CLAUDE.md` existe para atrapar. Se embarcan fail-closed como default
   reversible, pero la pregunta se hace.
3. **Orden de merge forzado (no negociable).** El fail-open del aprovisionamiento self-service
   (`scope_type='org', role='viewer'`, expande a collections futuras) vive en `role_grants`, y su
   cierre necesita el sujeto nuevo (`users.is_admin/level_id`), que llega en Migración 2.
   → **El delta de `identity-provisioning` va DENTRO de PR2a, el mismo PR que agrega
   `collections.sensitivity`.** PR3 (eje de sensibilidad) MUST ir después. Tras PR1 el fail-open
   sigue vivo y es tolerable: todavía no existe ninguna columna de sensibilidad que clasificar.
4. **RESUELTA (2026-09-03) — `role_grants` muere, con doble reapuntado** (D8).
   **Resolución**: PR1 mueve los 2 tests CRITICAL cross-tenant a `role_grants` (única tabla con esa
   forma en ese momento); PR2b los mueve a `level_area_access`, que tiene las mismas FKs compuestas
   (`design.md:181-182`), y agrega un bloque `REMOVED` para
   `role-grants-alcance-polimorfico-org-area-collection-con-rls`.

   **Razón, y no es una excepción a ADR-040 Enmienda 1 pto. 2 — es aplicarla dos veces**, porque la
   tabla destino del primer reapuntado también muere. La alternativa —que PR1 no los toque y esperen
   a PR2b— deja los dos CRITICAL **rotos en el medio de la cadena** durante varios PRs, y ese es
   exactamente el estado en el que alguien los borra "porque ya estaban rojos". **Un test CRITICAL
   rojo por diseño transitorio es indistinguible de uno roto de verdad**, igual que un test salteado
   es indistinguible de uno que pasa. El trabajo repetido en PR1 es el precio de que la suite quede
   verde en **cada** commit, que es la única propiedad que hace utilizable un `git bisect`.

   **Consecuencia de contenido**: PR1 no cambia (la unidad 1.3 ya contemplaba el primer reapuntado);
   PR2b gana la unidad de verificación **2b.3**, porque reapuntar no es verificar, y el drop de
   `role_grants` baja a 2b.4 para no dejar los CRITICAL rojos entre dos commits.
5. **`/projects/{id}/sources` (D12).** Recomendación: renombrar la ruta a `/collections/...` en PR1,
   que es el momento más barato. Si no, PR4 introduce un recurso `projects` real que colisiona
   semánticamente con una ruta que significa otra cosa. Decisión antes de PR4.
6. **`keycloak-realm` — restricción de commit, no de PR.** `test_realm_roles_consistency.py:23`
   **importa** `Role` a nivel de módulo: borrar el enum da **error de colección**, no un test rojo.
   El borrado del archivo y el del enum van en el **mismo commit** de PR2b; cualquier commit
   intermedio deja la suite entera irrecolectable.

---

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | ~5.100–7.150 (`additions + deletions`), autoradas |
| 400-line budget risk | High |
| Chained PRs recommended | Yes |
| Suggested split | PR1 → PR2a → PR2b → PR3 → {PR4 ∥ PR5} → {PR6a ∥ PR6b ∥ PR6c ∥ PR6d} |
| Delivery strategy | ask-on-risk |
| Chain strategy | **stacked a `dev`** (decidida 2026-09-03): cada PR es rama propia y mergea a `dev` en orden, como `self-service-tekiio-provisioning-pr1/2/3` |

Decision needed before apply: Yes
Chained PRs recommended: Yes
Chain strategy: stacked-to-dev
400-line budget risk: High

**El corte del design son 7; propongo 10, y la diferencia es una sola fila.** "PR6+ — las 4
pantallas" (`design.md:341`) no es un PR: son 4 pantallas net-new (§6.1), independientes entre sí,
de ~300-500 líneas cada una. Contarlas como una entrada subestima la cola en 3 PRs y esconde que
son el único tramo verdaderamente paralelizable. Los otros 6 cortes del design se aceptan sin
cambios.

| PR | Contenido | Líneas est. | Lentes |
|---|---|---|---|
| 1 | Migración 1 (rename + índices finales) + retiro `project_roles` + 6 tests RLS reapuntados | 700–1.100 | 1 (mecánico) |
| 2a | Migración 2 + resolver + `MeResponse` + semilla + **delta `identity-provisioning`** | 900–1.200 | **4R** (frontera de auth) |
| 2b | 13 endpoints al modelo nuevo + drop `role_grants`/`Role`/`permission_resolution` + frontend `useCan` + 2º reapuntado de los CRITICAL con su verificación (Decisión 4) | 900–1.150 | **4R** |
| 3 | Eje de sensibilidad (2 ramas) + `require_scope` + modo General | 500–700 | **4R** |
| 4 | Proyectos personales + pin | 400–600 | 1 |
| 5 | Compartir por Área+Nivel | 400–500 | 1 |
| 6a–6d | 1 pantalla por PR | 300–500 c/u | 1 c/u |

**Riesgo de cronograma**: la pantalla "Acceso a otras áreas" (6c) está **bloqueada por diseño** —
no existe en el Figma V2 y el spec fija solo propiedades funcionales, prohibiendo asumir layout
(`areas-folders-levels:161-164`). No puede arrancar con las otras tres.

### Suggested Work Units

Piso de lote: **≥4 unidades por agente de apply** (batchear mide 2,14× más barato por unidad).
Cada lote de abajo cumple el piso. Estándar transversal, aplica a **toda** fila: el set dirigido
MUST incluir siempre los guards que cruzan archivos (`token-ledger`, `text-field`, contraste,
`no-light-mode`, `no-viewport-height-in-app-shell-pages`), y toda unidad de integración exige
`docker version` OK antes de correr — sin daemon los tests se auto-saltean y la suite miente.

| Unit | Objetivo | PR | Test dirigido (RED primero) | Harness runtime | Rollback |
|---|---|---|---|---|---|
| 1.1 | Migración 1: rename + `project_id` nullable + los **dos** índices en forma final. La clave de actividad usa `owner_user_id`, tal como el design la escribe | 1 | `test_tables_exist_after_migration`, `test_legacy_project_tables_are_gone` (integración) | `uv run alembic upgrade head` sobre testcontainer | Un archivo de versión Alembic |
| 1.2 | Renombre de identificadores en backend + borrado de `ProjectRole`/`project_roles` | 1 | `test_collections_table_schema` (integración) | Import de la app + `uv run lint-imports` | Revert del commit; sin cambio de comportamiento |
| 1.3 | 6 tests RLS reapuntados a `role_grants`, incl. los 2 CRITICAL. **Primero de dos movimientos** (Decisión 4): la tabla destino muere en PR2b | 1 | `test_role_grants_cross_tenant_collection_id_rejected`, `test_role_grants_org_a_user_cross_org_collection_rejected` (integración) | testcontainer Postgres | Solo `test_rls_multitenancy.py` |
| 1.4 | Verificar por ejecución que `RENAME` preserva FKs/índices (`design.md:139-146`, no verificado) | 1 | `test_composite_fks_survive_rename` (integración, a crear) | testcontainer | Test aislado |
| 1.5 | Delta `rls-multitenancy` aplicado al spec + grep de cada nombre de test citado | 1 | `grep -r "project_roles\|ProjectRole" openspec/specs/ apps/` sin MUSTs vivos | N/A — verificación estática | Solo archivos de spec |
| 2a.1 | Migración 2: 4 tablas nuevas + `collections.sensitivity` + alters, con RLS `ENABLE`+`FORCE` y FKs compuestas | 2a | `test_new_mvp1_tables_have_rls_enabled_and_forced`, `test_new_mvp1_tables_fail_closed_without_guc` (integración) | `alembic upgrade head` sobre testcontainer | Un archivo de versión |
| 2a.2 | Fijar los 3 literales de sensibilidad (D9) y los 11 `permission_key` (D10) en un módulo único | 2a | `test_level_exposes_exactly_five_platform_permissions` (unit) | N/A — constantes puras | Un módulo |
| 2a.3 | `access_resolution.py`: resolver único, lógica pura, sin I/O, unión sin jerarquía | 2a | `test_sensitivity_grants_are_independent_not_hierarchical`, `test_overlapping_grants_are_unioned_not_ranked`, `test_permission_resolution_is_pure_without_io` (unit) | N/A — función pura | Un módulo nuevo |
| 2a.4 | `MeResponse` nuevo **sin** `collection_id` en el payload (D7) | 2a | `test_me_response_reflects_area_sensitivity_grants`, `test_me_response_empty_sets_for_user_without_grants` (integración) | `GET /me` contra la app | `identity.py` |
| 2a.5 | Semilla desde el JSON de la matriz: exactamente 85 filas, ninguna `false` | 2a | `test_seed_loads_only_granted_cells_from_matrix_json` (integración) | Script de semilla contra testcontainer | Script + fixture |
| 2a.6 | **Delta `identity-provisioning`**: default vacío + invertir el test de no-expansión | 2a | `test_self_service_user_does_not_see_collections_created_after_provisioning` (integración) — **MUST NOT borrarse** | Login self-service contra testcontainer | `identity` service |
| 2b.1 | Los 13 endpoints con `require()` migran a permiso nombrado | 2b | `test_subject_without_grant_row_is_forbidden`, `test_collection_in_set_without_permission_is_forbidden` (unit) | Suite de routers | Revert del commit |
| 2b.2 | **Segundo** reapuntado de los 2 CRITICAL a `level_area_access` + `REMOVED` de `role-grants-alcance-polimorfico-...` (Decisión 4). **MUST ir antes de 2b.4** | 2b | Los 2 tests CRITICAL, sobre la tabla nueva (integración) | testcontainer | `test_rls_multitenancy.py` |
| 2b.3 | **Verificar que los 2 CRITICAL siguen probando el aislamiento cross-tenant**, no otra cosa — ver nota de abajo | 2b | Control positivo + negativo por test, aserción sobre el **nombre** de la constraint, y ronda de mutación sobre la FK compuesta (integración) | testcontainer | Aserciones dentro de `test_rls_multitenancy.py` |
| 2b.4 | Drop `role_grants` + enum `Role` + `permission_resolution.py` + **borrado de `test_realm_roles_consistency.py` en el MISMO commit** (Decisión 6) | 2b | `test_role_grants_has_no_role_column` (integración) + recolección limpia de la suite | `uv run pytest --collect-only` | Un commit atómico |
| 2b.5 | Frontend: `useCan` por permiso nombrado, sin tabla local; `authStore` de `project_ids` a `area_access` | 2b | `test_use_can_does_not_infer_permissions`, `test_frontend_has_no_local_permission_table` (vitest) | `npm run typecheck` + `npm run test` | `useCan.ts` + `authStore.ts` |
| 2b.6 | Permiso mínimo de Admin como constante del resolver, rechazo 400 por API | 2b | `test_minimum_admin_permission_cannot_be_disabled_via_api` (integración), `the minimum admin permission is not togglable` (vitest) | `PATCH` de permisos contra la app | Resolver + router |

> **Orden interno de PR2b, no negociable.** 2b.2 y 2b.3 van **antes** de 2b.4. Si el drop de
> `role_grants` se ejecuta primero, los 2 CRITICAL quedan rojos contra una tabla inexistente entre
> dos commits — el mismo estado transitorio que la Decisión 4 existe para evitar. `level_area_access`
> ya existe desde PR2a, así que el reapuntado no tiene por qué esperar al drop.
| 3.1 | `retrieval_adapter.py:49`: `project_id = :pid` → `collection_id = ANY(:cids)` | 3 | `test_semantic_search_filters_by_collection_set`, `test_semantic_search_returns_empty_for_empty_scope` (integración) | testcontainer pgvector | Una constante SQL |
| 3.2 | `opensearch_adapter.py:385-387`: aprender `terms` para listas **y rechazar** filtro de colección ausente o `None` | 3 | `test_opensearch_rejects_missing_collection_filter` (unit, **RED primero**) | OpenSearch de test | Un método |
| 3.3 | `retriever.py:7,80-83`: el invariante "EXACTLY {org_id, project_id}" pasa a conjunto; **mismo** scope a las dos ramas | 3 | `test_retriever_passes_same_scope_to_both_searches` (unit) | Grafo RAG con mocks | Un nodo |
| 3.4 | `require_scope()` + guardrail generalizado a **tres** (D6) + edición del docstring `rbac.py:284-286` | 3 | `test_no_protected_endpoint_allows_optional_project_id` (existente, **no se relaja**) + `test_query_on_unauthorized_area_is_forbidden` | Suite de routers | `rbac.py` |
| 3.5 | Modo General: `scope_kind`/`area_id` persistidos; sale el `SELECT 1` de `query.py:283-287` | 3 | `test_general_scope_applies_per_area_sensitivity`, `test_general_with_empty_scope_returns_zero_chunks_not_500` (integración) | `POST /query` en General | `query.py` |
| 3.6 | Reescritura de los 3 escenarios imposibles de `semantic-retrieval` (consecuencia de D1) | 3 | `test_semantic_search_sensitivity_set_changes_returned_chunks` reescrito sobre 3 colecciones | N/A — spec | Archivos de spec |
| 4.1–4.4 | Proyectos personales: CRUD, pin, orden en el payload, gating por `crear_proyectos` | 4 | `test_deleting_project_preserves_its_conversations`, `test_project_list_exposes_the_ordering_field`, `test_create_project_forbidden_when_permission_is_off`, `sidebar lists only pinned projects` | `POST/DELETE /projects` | Router + tabla |
| 5.1–5.4 | Compartir: coincidencia exacta, buscador server-side, snapshot, gating | 5 | `test_share_rejected_for_same_area_different_level`, `test_share_recipient_search_filters_server_side`, `test_snapshot_does_not_grant_new_retrieval_access`, `test_share_forbidden_when_permission_is_off` | `POST /conversations/{id}/share` | Router + tabla |
| 6a–6d | Una pantalla por PR (6c bloqueada por diseño) | 6a–6d | Los escenarios vitest de cada capability | `npm run test` en `apps/frontend` | Un árbol de componentes |

### Nota para 2b.3 — cómo se comprueba que un test reapuntado sigue probando lo mismo

Los 2 CRITICAL prueban que Postgres **rechaza** un `INSERT` que cruza de organización. Un test así
tiene un modo de falla propio y silencioso: después de reapuntarlo, el `INSERT` puede ser rechazado
por **otro** motivo y el test queda verde probando otra cosa. `level_area_access` es fértil para eso
—tiene `level_area_access_subject_shape`, `sensitivity NOT NULL` con su `CHECK`, dos índices únicos
parciales y **dos** FKs compuestas (`design.md:174-189`)— así que hay al menos cinco maneras de que
un `INSERT` mal armado falle sin tocar nunca el eje de organización. Este repo ya midió **cinco
tests que pasaban por una razón distinta a su nombre**; "no lanza" y "lanza por lo que yo creo" son
afirmaciones diferentes.

Tres comprobaciones, y las tres son necesarias:

1. **Control positivo y negativo que difieren en UN solo campo.** La fila válida —misma forma, mismo
   `subject_kind`, misma `sensitivity`— con un `area_id` de la **misma** org MUST insertar bien; la
   idéntica con un `area_id` de **otra** org MUST ser rechazada. Si el positivo también falla, el
   rechazo no lo causa el cruce de org: lo causa la forma de la fila, y el test no prueba nada.
2. **Aserción sobre el NOMBRE de la constraint, no sobre "hubo excepción".** El error de Postgres
   expone el `constraint_name`; el test MUST aseverar que es la FK compuesta
   `(area_id, org_id) → areas(id, org_id)`, y no `level_area_access_subject_shape` ni un único
   parcial. Sin esto, la comprobación 1 se puede satisfacer por casualidad.
3. **Mutación, al final y contra el código que se embarca**: relajar la FK compuesta a una FK simple
   sobre `area_id` en la migración. **Los dos tests MUST ponerse rojos.** Si sobreviven, el
   reapuntado perdió la propiedad y el `REMOVED` de 2b.2 borró una guarda sin reemplazo real —
   exactamente lo que ADR-040 Enmienda 1 pto. 2 prohíbe. Revertir la mutación con `cp` desde un
   backup **re-tomado inmediatamente antes** de esta ronda, verificando por hash antes y después.

---

## Paralelización

```
PR1 ─> PR2a ─> PR2b ─> PR3 ─┬─> PR4 ──┐
                            └─> PR5 ──┼─> PR6a ∥ PR6b ∥ PR6d
                                      └─> PR6c (BLOQUEADA: sin diseño)
```

- **Un solo escritor de PR1 a PR3.** El eje de sensibilidad y el modo General convergen en las
  mismas líneas (`retrieval_adapter.py:49`, `retriever.py:80-83`, `rbac.py:248-261`): son un
  escritor, no dos (`proposal.md:81-83`). Partirlos produce conflictos en las líneas críticas.
- **PR4 y PR5 sí son paralelos entre sí**: dependen del contrato de PR2a, no uno del otro. Ninguno
  necesita PR3 — pueden arrancar apenas PR2b mergea.
- **PR6a/b/d paralelos**; 6c espera diseño.

---

## Fases de ejecución

### Fase 0 — Decisiones (sin código)

- [x] 0.1 ~~Confirmar la Decisión 4 (D8: destino de `role_grants` y de los 2 CRITICAL)~~ — **CERRADA
      el 2026-09-03**: doble reapuntado. PR1 ya no está bloqueado.
- [x] 0.2 ~~Confirmar la Decisión 5 (renombre de la ruta `/projects/{id}/sources`)~~ —
      **CERRADA el 2026-09-07: NO se renombra en este ciclo, y la deuda pasa a ADR-040.**
      El encuadre "bloquea PR4" venció: PR4 ya salió. El segmento HTTP
      `/projects/{project_id}` significa **colección**, no proyecto, y así queda: el renombre
      de base ya se hizo (`conversations.collection_id`), pero el identificador Python y la
      ruta sobreviven con el nombre viejo, documentado con fecha de vencimiento en el
      docstring de `conversation_repository.py`.
      **Por qué no ahora, con el número medido**: un rename completo toca **~350 sitios** y
      arrastra `claims.project_ids`, el GUC `app.current_project_ids`, `chunks`, `sources` y
      `MeResponse.project_ids`. Es además un **breaking change de API** y un cambio de
      **escritor único** —dos worktrees renombrando el mismo símbolo colisionan en casi
      todos los archivos y el merge cuesta más que la ejecución—. Hacerlo en la última hora
      de un archivado es cuándo menos conviene. **ADR-040 ya cubre `projects → collections`
      como su propio ciclo**; la deuda vive ahí, con nombre y apellido, no acá.
- [x] 0.3 ~~Elevar al cliente la Decisión 2 (`/documents/generate`, `/validate/test-case`)~~ —
      **CERRADA el 2026-09-07: la decisión técnica YA SE TOMÓ e implementó fail-closed; lo
      que queda es un aviso al cliente, no un bloqueo de ingeniería.**
      Los tres endpoints que ninguno de los 11 `permission_key` nombra usan hoy
      `require_admin_subject()`, la tercera forma de decisión de autorización creada
      exactamente para este hueco (`api/dependencies/rbac.py:460-478`):

      | Endpoint | Antes | Hoy |
      |---|---|---|
      | `DELETE /projects/{id}/sources/{id}` | `require(Action.DELETE)` — 2 roles | sujeto Admin |
      | `POST /documents/generate` (`routers/generate.py:39`) | `require(Action.WRITE)` — 4 roles | sujeto Admin |
      | `POST /validate/test-case` (`routers/validate.py:71`) | `require(Action.WRITE)` — 4 roles | sujeto Admin |

      Para el `DELETE` es lo que el spec prescribe. **Para los otros dos es una pérdida de
      capacidad medible y hay que decirlo así**: cuatro roles generaban documentos y
      validaban casos de prueba, hoy solo un administrador. Es la primera de las tres
      preguntas de `CLAUDE.md` —«¿qué pierde el usuario que hoy tiene?»— y ningún gate la
      haría fallar: la suite queda verde con la capacidad apagada.
      **Es reversible por diseño** y la alternativa está dimensionada: un 12º
      `permission_key` pondría rojo a `test_level_exposes_exactly_five_platform_permissions`
      y exigiría su propio delta en `level-access-grants`.
      **PENDIENTE NO TÉCNICO**: avisarle al cliente. Lo reversible no es el problema; que
      nadie se entere, sí.
- [x] 0.4 ~~Elegir chain strategy~~ — **CERRADA el 2026-09-03**: stacked a `dev`, una rama por PR.
- [x] 0.5 ~~Verificar por ejecución que no hay datos productivos (`openspec/config.yaml:14`)~~ —
      **CERRADA el 2026-09-07 REESCRIBIENDO la tarea, no marcándola: la cita era FALSA y el
      alcance verificado es dev.**
      **La cita estaba mal, verificado**: `openspec/config.yaml:14` es la línea de **Auth**
      (OIDC, Google Workspace, revocación por `users.status`), y en todo el archivo no hay
      ninguna afirmación sobre datos productivos. La tarea apuntaba a un lugar que no dice
      lo que ella decía que decía.
      **Lo que SÍ se verificó**: el ambiente es **dev**, y ahí se ejecutó el arranque en
      frío completo —`bootstrap_admin` para el primer Admin, el auto-aprovisionamiento de un
      usuario de Workspace, y la asignación de Área+Nivel— con el diseño validado contra
      Figma sobre el despliegue. Las migraciones destructivas de este ciclo
      (`projects → collections`, drop de `role_grants`) corrieron ahí.
      **Lo que NO se verificó, y queda declarado**: no se ejecutó ninguna comprobación sobre
      un ambiente con datos reales, porque no existe uno todavía. Para cuando exista, esta
      verificación **sigue pendiente** y hay que rehacerla antes de replicar estas
      migraciones. **No se marca como hecha lo que no se ejecutó**; se declara el alcance.

### Fase 1 — PR1: rename (unidades 1.1–1.5) — COMPLETA (2026-09-03)

- [x] 1.1 Migración 1: `projects → collections`, `conversations.project_id → collection_id`
      nullable, `conversations.project_id` nuevo, y los **dos** índices de actividad en forma final
      (`20260903_0001_a4b5c6d7e8f9`). Verificada por ejecución sobre testcontainer, ida y vuelta:
      el test de reversibilidad de `conversation-persistence` ejercita `downgrade` + `upgrade head`.
- [x] 1.2 Renombre de identificadores **de base de datos** en el backend (4 sentencias que nombran
      la tabla, todas las de `conversation_repository.py` que nombran la columna) + borrado de
      `ProjectRole`. El identificador **Python** `project_id` sobrevive a propósito y con fecha de
      vencimiento — ver "Deuda de nombres" abajo.
- [x] 1.3 Los 6 tests RLS reapuntados a `role_grants` (+1 séptimo, `test_project_area_id_cannot_cross_org`
      → `test_collection_area_id_cannot_cross_org`, que el delta pedía y la tabla de unidades no
      listaba). Los 2 CRITICAL ganaron control positivo y aserción sobre el **nombre** de la
      constraint ofendida.
- [x] 1.4 `test_composite_fks_survive_rename`: la propiedad del motor que `design.md:139-146`
      declaraba NO verificada por ejecución, ahora verificada. Dos mutantes la matan (degradar la FK
      de `chunks` a simple; saltear los renames de constraint).
- [x] 1.5 Delta de `rls-multitenancy` completado + **delta nuevo de `conversation-persistence`**
      (MUST que la Migración 1 falsifica y que el plan no contemplaba) + grep de las 44 citas de
      test de los dos deltas: 0 colgadas para PR1.

### Deuda de nombres detectada en PR1 — con destino asignado, no abierta

Tres hallazgos de la unidad 1.5 que NO se arreglan en PR1, cada uno con la razón y el PR que lo
cierra. Se anotan acá porque una deuda que solo vive en la cabeza del que la encontró es
indistinguible de una que nadie vio.

| # | Qué queda diciendo el nombre viejo | Por qué no en PR1 | Cierra en |
|---|---|---|---|
| N1 | `chunks.project_id` y `sources.project_id` siguen llamándose así, aunque su FK ya apunta a `collections`. El texto del design lo da por renombrado (`design.md:15-18`) pero **su DDL de Migración 1 no lo incluye** (`:127-135`) | La tabla de unidades y la tabla de archivos del design ponen `retrieval_adapter.py` en **PR3**; renombrar la columna en PR1 obliga a tocarlo dos veces. **Pero la unidad 3.1 escribe `collection_id = ANY(:cids)` contra `chunks`, así que sin este rename PR3 no compila.** Es una decisión, no un olvido: hay que tomarla antes de PR3 | **PR3** (o PR1 si el orquestador prefiere pagarlo ahora) |
| N2 | `query-answering:240-241` fija literalmente `SELECT 1 FROM projects WHERE id = :project_id AND org_id = :org_id`. El código ya dice `collections` | La unidad **3.5 borra ese paso entero** (`design.md`: sale el `SELECT 1` de `query.py:283-287`). Un `MODIFIED` en PR1 duplicaría ~60 líneas de MUST para cambiar un identificador, y PR3 tendría que volver a modificar el mismo bloque: dos deltas compitiendo sobre el mismo requirement es como se produce un delta parcial | **PR3, unidad 3.5** |
| N3 | `api-endpoints:211,234,327` y `guc-runtime-wiring:20` nombran la tabla `projects` en prosa | La **propiedad** que asevera cada escenario no cambió y sus tests siguen verdes; lo stale es el identificador. `api-endpoints` ya tiene delta en este ciclo | **PR2b**, dentro del delta de `api-endpoints` que ya existe |

`test_persisted_role_none_grants_no_access` se retiró sin reemplazo, con la razón escrita en el
delta de `rls-multitenancy` y en el propio archivo de test: su sujeto —el literal `'none'` en el
CHECK— es irrepresentable en `role_grants`, así que no hay adónde reapuntarlo.

### Fase 2 — PR2a: modelo de acceso (unidades 2a.1–2a.6) — COMPLETA (2026-09-03)

- [x] 2a.1 Migración 2 (`20260903_0002_b5c6d7e8f9a0`): `collections.sensitivity` + el índice
      único parcial que hace biyectivo `(area_id, sensitivity)`, las 4 tablas nuevas con
      `ENABLE`+`FORCE` y FKs compuestas, y las columnas de sujeto/scope en `users` y
      `conversations`. **Dos correcciones obligatorias al DDL del design** y una adición —
      ver "Correcciones al DDL de la Migración 2" abajo. `downgrade()` verificado por ejecución.
- [x] 2a.2 `domain/value_objects/access.py`: los 3 literales de sensibilidad (D9) y los **11**
      `permission_key` (D10, 5 de plataforma + 6 de administración), con el mínimo no destildable
      identificado como `configurar_roles_y_permisos`. Un test ata los literales del catálogo a los
      del CHECK de la migración, que los repite a propósito.
- [x] 2a.3 `application/services/access_resolution.py`: resolver único, puro, unión sin jerarquía.
      Los tres tests que el plan pedía, más el de la carpeta sin crear y el del scope de área.
- [x] 2a.4 `MeResponse` nuevo **sin** `collection_id` en el payload (D7): `is_admin`, `level`,
      `area_access`, `platform_permissions`, `admin_permissions`. `project_ids`/`roles`
      **sobreviven** — se retiran en PR2b, con el commit que migra los 13 endpoints.
- [x] 2a.5 Semilla desde el JSON: **85** filas de Nivel (ninguna `false`), 27 del sujeto Admin y
      los 6 permisos de administración. Idempotente por ids derivados (`uuid5`).
      `scripts/seed_access_matrix.py` + el loader puro en `application/services/access_matrix.py`.
- [x] 2a.6 **Fail-open cerrado**: el aprovisionamiento self-service ya no escribe ningún grant y
      deja al usuario sin sujeto. El test de expansión se **invirtió**, no se borró. El bootstrap
      CLI gana `is_admin` (además del grant `org_admin`, que muere en PR2b): con el default
      retirado, es el único camino de arranque en frío.

#### Transacción de corrección — los 4 CRITICAL del 4R sobre PR2a (2026-09-03)

Los cuatro se verificaron antes de corregir y **ninguno era un falso positivo**. Una sola
transacción, cuatro unidades atómicas, un commit por unidad. Detalle completo —evidencia TDD,
las nueve mutaciones y los gates— en `apply-progress.md`.

- [x] **C1** `authStore` bloqueaba a todo usuario self-service: el gate exigía `project_ids` no
      vacío y 2a.6 dejó ese eje vacío por diseño, así que asignar Área y Nivel no desbloqueaba
      nada. **Adelanta de 2b.5 la mitad que migra el gate** — un PR no puede romper el login al
      mergearse solo. Tres sujetos con acceso: Admin siempre (no tiene Área ni Nivel y existe
      antes de toda configuración), Área+Nivel por `area_access`, y el eje viejo por
      `project_ids` **hasta PR2b**. `is_admin` no pasa por encima de `status`. Causa
      `empty_project_ids` → `no_access_grants`; la copy de los dos locales pasa a nombrar la
      acción que sí desbloquea.
- [x] **C2** La semilla se verificaba solo por `count(*) == 85`. Se agrega verificación de
      CONTENIDO (igualdad de conjuntos de las 85 triplas + anclajes literales con su espejo
      ausente), y el oráculo **no importa** la traducción que vigila. Las dos mutaciones
      —`_level_number` invertido y `R`/`C` intercambiados— mueren; los 6 tests viejos siguen
      verdes, que es la prueba de que la suite anterior no podía verlas.
- [x] **C3** La rama `OR (:is_admin AND subject_kind = 'admin')` de las dos consultas de grants
      no tenía cobertura: borrarla dejaba 51 tests verdes. El test de Admin que existía verifica
      el permiso MÍNIMO, que el resolver concede como constante sin tocar el SQL. El test nuevo
      siembra filas de sujeto `admin` y lleva su mitad negativa (un grant de Nivel ajeno NO
      viaja), para que un `OR true` no lo satisfaga.
- [x] **C4** Tres causas de cero-acceso producían el mismo silencio. Se clasifican por
      `zero_access_cause`: `org_not_seeded` y `subject_row_invisible` como incidentes (`ERROR`,
      nombrando la acción del operador), `no_subject_assigned` a `DEBUG` porque es el flujo
      normal y masivo. Tests **sin `caplog`** (invariante I-LOG-1): afirman sobre el logger raíz
      real, que es lo único que sobrevive a bajar un `ERROR` a `DEBUG`.

> **Antes de `review-start`**: `.claude/settings.local.json` y
> `openspec/metrics/sdd-cycle-times.jsonl` están modificados y son **ajenos** al cambio. La mitad
> trackeada del target se llena con cualquier archivo modificado, así que hay que commitearlos o
> guardarlos aparte primero. Y `project_role` sigue nombrado en
> `openspec/specs/rls-multitenancy/spec.md`: MUST colgado **preexistente**, dejado por PR1.

#### Correcciones al DDL de la Migración 2 — las tres, con su razón

| # | Design | Implementado | Por qué |
|---|---|---|---|
| M1 | `users_subject_shape CHECK (is_admin <> (level_id IS NOT NULL))` | `CHECK (NOT (is_admin AND level_id IS NOT NULL))` | El predicado del design es **falso** para un usuario sin sujeto (`false <> false`). Rompe dos cosas a la vez: la migración valida el CHECK contra toda fila existente de `users` —y todas entran sin sujeto—, y vuelve **inexpresable** el estado que 2a.6 necesita ("sin Área, sin Nivel y sin marca de administrador"). §3 pide que los tipos sean mutuamente EXCLUYENTES, no que todo usuario tenga uno |
| M2 | `conversations.scope_kind ... DEFAULT 'area'` | `DEFAULT 'general'` | Con `'area'` el CHECK de forma exige `area_id NOT NULL` y rechaza **todo** INSERT que no nombre las dos columnas nuevas: el único camino de creación que existe hasta 3.5. **Medido: 56 tests de integración en rojo.** `'general'` además es la dirección segura de forma permanente — una conversación cuyo scope nadie declaró no debe reclamar un área en silencio |
| M3 | `conversations.area_id` sin FK | FK compuesta `(area_id, org_id) → areas(id, org_id)` | Una `area_id` sin FK compuesta puede nombrar un área de OTRA organización: el mismo vector cross-tenant que los 2 tests CRITICAL cubren para `role_grants`. Aditivo, no contradice al design |

Menores, en la misma línea: `subareas` gana `UNIQUE (id, org_id)` (Postgres lo exige para que
`users.subarea_id` pueda ser FK compuesta) y `users.subarea_id` gana esa FK, que el design no
escribía. El backfill `UPDATE conversations SET scope_kind = 'general'` va **antes** del CHECK.

#### Lo que PR2a NO cerró, con destino

| # | Qué | Por qué no acá | Cierra en |
|---|---|---|---|
| N4 | El bootstrap CLI sigue creando el grant `('org', NULL, 'org_admin')`. El delta de `identity-provisioning` declara que se retira, y pide renombrar `test_bootstrap_cli_creates_first_admin_pending_with_org_grant` a `..._without_area_or_level` | `role_grants` es todavía la autoridad de los 13 endpoints con `require()`. Sacarle el grant hoy deja al primer administrador sin acceso a nada, a cambio de nada. El test conserva su nombre viejo porque **sigue siendo verdadero**; renombrarlo ahora sería un nombre que miente en la otra dirección | **PR2b**, con el commit que migra los 13 endpoints |
| N5 | Los 5 permisos de **plataforma** de cada Nivel se siembran en CERO. El spec pide "una configuración default pre-cargada" | La matriz —única fuente que entregó el cliente— no trae ese eje: solo trae acceso de contenido. Inventar cuáles vienen tildados es conceder capacidades que nadie pidió, que es el modo de falla que el resto de este cambio cierra. Cero es fail-closed y reversible | **Decisión del cliente**, elevada junto a la 0.3 |
| N6 | `permission_resolution.py` (most-specific-wins) convive con `access_resolution.py` | El eje viejo sigue vivo hasta PR2b. Los dos módulos y sus dos suites coexisten a propósito | **PR2b, unidad 2b.4** |

#### Hallazgos fuera del alcance, arreglados acá por baratos

1. **`scripts/seed_tenant.py:94` insertaba en `projects`**, tabla que la Migración 1 renombró.
   Rotura viva del sembrado local desde PR1; ninguna suite lo cubre porque es un script de dev.
   Un `grep "INTO projects"` sobre `scripts/` lo habría atrapado en PR1 — el grep de PR1 se corrió
   sobre `openspec/specs/` y `apps/`, y `scripts/` está dentro de `apps/backend/`, así que la
   omisión fue del patrón (`project_roles|ProjectRole`), no del alcance.
2. **`openspec/config.yaml:14`** afirmaba que el aprovisionamiento self-service "auto-creates its
   users row with an org-scoped viewer grant". Este PR lo vuelve falso; se corrigió en el mismo
   commit que cambia la conducta.

#### Gotcha de tooling que costó una hora, y no estaba en la lista

**Un carácter acentuado en el stdout de un script rompe `subprocess.run(text=True)` en Windows y
el síntoma no nombra la causa.** `scripts/bootstrap_admin.py` hace
`sys.stdout.reconfigure(encoding="utf-8")`; la "A" con tilde sale como `C3 81`, y el byte `0x81`
**no existe en cp1252**, que es lo que el padre usa para decodificar. `subprocess` devuelve
`returncode=0` y **`stdout=None`**, así que el test murió con
`TypeError: argument of type 'NoneType' is not iterable`, apuntando a una aserción que no tenía
nada que ver. El "✓" que el mismo script ya imprimía sobrevive porque su UTF-8 (`E2 9C 93`) sí
decodifica en cp1252. Regla: **la salida de un script que un test lee por subprocess va en ASCII.**
### Fase 3 — PR2b: corte de autorizacion (unidades 2b.1–2b.6) — COMPLETA (2026-09-03)

> El orden interno obligatorio se respeto: 2b.2 → 2b.3 → 2b.4. El reapuntado de los 2
> CRITICAL fue ANTES del drop, asi que en ningun commit intermedio quedaron rojos contra
> una tabla inexistente.

- [x] 2b.1 Los 15 endpoints protegidos (13 `require()` + 2 `require_org()`) autorizan por
      SUJETO + PERMISO NOMBRADO (`d8f46ce`). Se retiro tambien `Action`: el delta permitia
      que sobreviviera como verbo pero no lo exige, y sin lectores seria codigo muerto con
      un nombre que sugiere autoridad. **El orden de las dos puertas es normativo** y tiene
      test propio: la pertenencia al conjunto resuelto se verifica ANTES del permiso.
      Los 3 endpoints sin permiso nombrado van al sujeto Admin (`require_admin_subject()`,
      TERCERA factory y no un flag, para que `grep` los devuelva exactos), por decision del
      orquestador tomada CON MEDICION: cero llamadores de producto. **Alcance que la fila no
      enumeraba y el diff incluye**: contrato de `POST /users`, payload de `GET /users`,
      `/me` sin `project_ids`/`roles`, `GET /projects` y los payloads de los workers. Los
      cuatro eran obligatorios ACA: tras 2b.4 habrian devuelto listas vacias con 200
- [x] 2b.2 **Segundo** reapuntado de los 2 CRITICAL a `level_area_access` (`fc1d66c`), con
      `REMOVED` de `role-grants-alcance-polimorfico-...`. Los dos negativos cruzan ejes
      DISTINTOS: un negativo que viola las dos FKs lo rescata la que quede en pie, o sea que
      SOBREVIVE la mutacion de la otra
- [x] 2b.3 Verificado que los 2 CRITICAL siguen probando el aislamiento cross-tenant:
      control positivo/negativo que difieren en UN campo, asercion sobre el NOMBRE de la
      constraint, y **dos** rondas de mutacion (una por FK compuesta). Las dos matan a su
      test con `Failed: DID NOT RAISE` — sin la FK compuesta, Postgres ACEPTA la fila
      cross-tenant
- [x] 2b.4 Drop de `role_grants` + enum `Role` + `permission_resolution.py` + borrado de
      `test_realm_roles_consistency.py`, **un commit** (`d54feea`) por restriccion de
      COLECCION: ese test importa `Role` a nivel de modulo, asi que un commit intermedio
      deja la suite irrecolectable. El test dirigido NO fue el del plan:
      `test_role_grants_has_no_role_column` es VACUO con la tabla borrada, y lo reemplaza
      `test_role_grants_table_is_gone`. **Un guard nuevo encontro un defecto real en su
      primera corrida**: `app.current_project_ids` se seteaba en TODO request, ninguna
      politica lo leia, y su valor ya no significaba nada. Retirado
- [x] 2b.5 Frontend: `useCan` por permiso nombrado y SIN tabla local (`d5a4af5`), con guard
      de FUENTE porque una tabla recien copiada da las MISMAS respuestas que el conjunto
      resuelto. El disyunto `hasProjects` se retiro —su fecha era esta unidad— y se verifico
      POR MUTACION que los dos que quedan tienen matador (1 y 17 tests rojos). Tres tests
      se INVIRTIERON, no se aflojaron, y cada uno lo dice
- [x] 2b.6 Minimo de Admin: la primera defensa (la constante del resolver) ya funcionaba, y
      se corrigio el docstring que afirmaba en FALSO que existe la segunda (`d5a4af5`). No
      se creo el endpoint porque ninguna unidad de PR2b lo asigna: crearlo seria inventar
      capability. El docstring dice ahora que defensa existe, que no, y que MUST cumplir el
      endpoint cuando llegue

#### Lo que PR2b NO cerro, con destino

| # | Que | Por que no aca | Cierra en |
|---|---|---|---|
| P1 | **La pantalla de Usuarios habla el vocabulario retirado.** `GET /users` devuelve `subject` desde 2b.1 y `useUsers.ts` sigue mapeando `row.role`; cinco componentes filtran y renderizan por los 5 roles. Degrada, no crashea, y es solo para administradores | Es una superficie de UI de escala PR6 (7 archivos + tests), no un ajuste de 2b.5. A medio hacer seria peor que no empezada | Su propia unidad, antes de que la pantalla se considere entregable |
| P2 | `Claims.project_ids`/`roles` siguen en el dataclass, como passthrough del token | ~29 archivos y ~49 sitios de puro churn que enterrarian el cambio de autorizacion. Lo que impide reintroducir la autorizacion por ahi NO es un comentario: es `test_no_production_module_authorizes_on_claims_project_ids` | Unidad propia de limpieza |
| P3 | El endpoint de permisos de Admin (UC-R2b) y su rechazo 400 | Ninguna unidad lo asigna. El docstring falso YA esta corregido | La unidad que implemente UC-R2b |
| P4 | Los 3 endpoints del hueco quedan Admin-only, **reversible** | Decision del orquestador con medicion. Abrirlo despues es un permiso y un grant | Decision de producto |

### Fase 4 — PR3: eje de sensibilidad + General (unidades 3.1–3.6) — PARCIAL (2026-09-03)

> **Cuatro unidades cerradas, dos BLOQUEADAS con la razón medida.** El brief pedía 3.1–3.6; 3.4 y
> 3.5 no se implementaron y el motivo NO es presupuesto: es una dependencia que ninguna unidad
> declara y que vuelve el par no entregable en este PR. Está en la nota de abajo.

- [x] **N1** `chunks.project_id` / `sources.project_id` → `collection_id`
      (`20260903_0004_d7e8f9a0b1c2`). La FK ya apuntaba a `collections` desde PR1, así que el
      nombre viejo afirmaba una tabla inexistente — y ninguna herramienta lo veía:
      `FOREIGN KEY (project_id, org_id) REFERENCES collections(id, org_id)` es una constraint
      válida, así que `test_composite_fks_survive_rename` pasaba con las dos ortografías. Lo cubre
      `test_chunks_and_sources_name_the_collection_axis_collection_id`, cuya aserción principal es
      la NEGATIVA (que no sobreviva ninguna columna `project_id`): agregar la nueva y dejar la
      vieja satisface todas las positivas del módulo. Las dos tablas van en la misma migración
      porque renombrar solo una deja dos ortografías para un eje, lo que se lee como dos ejes.
      El lado Python conserva `project_id` con el criterio que `conversation_repository` ya fijó.
- [x] **3.1** `retrieval_adapter.py`: `project_id = :pid` → `collection_id = ANY(:cids)`, y la
      firma del puerto de escalar a `Sequence[str]`. **Sin ninguna rama `if not collection_ids`**:
      `= ANY` sobre array vacío ya es falso para toda fila, y una rama que saltee la cláusula es
      cómo un filtro fail-closed se vuelve fail-open. El scope viaja como UN parámetro ligado
      (`uuid[]`), no como lista interpolada.
      **Gotcha medido:** el array NO puede ser un literal `'{a,b}'`. asyncpg lee el tipo esperado
      de `CAST($n AS uuid[])` y lanza `DataError: a sized iterable container expected (got type
      'str')`. El literal de pgvector dos líneas más abajo se ve igual y no lo es — `vector` es un
      tipo de entrada textual, `uuid[]` no. Se bindea `list[uuid.UUID]`.
- [x] **3.2** `opensearch_adapter.lexical_search`: `terms` para listas, `term` para escalares
      (por TIPO DE VALOR, no por nombre de campo) **y rechazo** del filtro de colección ausente o
      `None`, antes de construir el request. Tres casos que no se colapsan: ausente/`None`
      rechaza; **vacío corre y no matchea nada** (§5.3); con ids emite `terms`.
      El campo indexado se renombra a `collection_id` y vive en UNA constante en
      `ports/search_port.py` (criterio de `DEFAULT_INDEX`: la ingesta lo escribe desde
      `application/`, que no puede importar `infrastructure`).
      **Hallazgo que ninguna unidad pedía:** `indices.create(ignore=400)` es un no-op sobre un
      índice existente, así que el rename NO se aplica a un índice viejo, `collection_id` queda sin
      mapear y un `terms` sobre un campo no mapeado matchea **nada**. Fail-closed y MUDO: 0 hits
      léxicos sin excepción, sin log y sin span (`rag.lexical_degraded` solo se emite si la llamada
      LANZA). `ensure_index` ahora verifica el mapping y falla con la remediación.
      **Un despliegue existente necesita recrear el índice y reindexar** (`backfill_search_index`).
- [x] **3.3** `retriever.py`: el invariante *"EXACTLY {org_id, project_id}"* se retira y lo
      reemplaza uno más fuerte — **las dos ramas reciben el MISMO scope, leído UNA vez**. No "el
      mismo valor": la misma expresión, resuelta en un lugar y entregada a las dos.
      `RAGState.project_id` **se borra** en vez de conservarse: una vez que el retriever lee el
      conjunto, un grep de `state["project_id"]` sobre `src/` no devuelve nada, así que dejarlo
      habría sido una segunda ortografía del scope —la que nadie filtra— esperando al próximo
      lector. `collection_ids` MUST estar declarado en el TypedDict: langgraph descarta en silencio
      cualquier clave no declarada, y un scope descartado deja `[]`, o sea 0 chunks para todos.
      El test propio compara las ramas **entre sí** con un scope de 3 elementos, no cada una contra
      un literal: con un conjunto de uno, leer el scope de dos lugares distintos pasa igual.
- [x] **3.4** `require_scope()` + guardrail generalizado + docstring de `rbac.py`.  **[cerrada 2026-09-05]** `require_scope()` vive en `api/dependencies/rbac.py:379`; el guardrail quedo por igualdad exacta de conjuntos (13 rutas hoy) y no por conteo absoluto, ver `39edd59`.
      **BLOQUEADA — ver la nota de abajo.**
- [x] **3.5** Modo General: `scope_kind`/`area_id` persistidos; sale el `SELECT 1` de  **[cerrada 2026-09-05]** `scope_kind`/`area_id` persistidos y el `SELECT 1` retirado; el fantasma lo rechaza `require_scope()` en el paso 1, mas temprano que el paso 6 que reemplaza.
      `query.py:283-287`. **BLOQUEADA — ver la nota de abajo.**
- [x] **3.6** Reescritura de los escenarios que D1 vuelve imposibles. Eran **cuatro**, no tres: la
      cuarta vivía en `hybrid-search-fusion` (`test_lexical_search_applies_sensitivity_filter`
      sobre *"chunks indexados de col-1 en sensibilidades P, R y C"*) y ninguna unidad la
      enumeraba. Los tres tests que aseveraban el eje inexistente se retiran **nombrados**, no en
      silencio. Se agrega el requirement
      `la-rama-lexica-rechaza-una-consulta-sin-filtro-de-coleccion`, el único normativo que cubre
      que OpenSearch no tiene RLS.
      **Y dos escenarios ganan una condición cuya ausencia los hacía pasar con el mecanismo roto:**
      el de scope vacío exige un CONTROL de que el scope no-vacío sí devuelve resultados (sobre una
      base vacía pasa con el filtro ausente), y el del mismo scope exige comparar las ramas entre sí
      con más de un elemento.

#### Por qué 3.4 y 3.5 NO se entregaron, y por qué no es una cuestión de presupuesto

**La premisa del brief ya no se sostiene, y esto cambia la urgencia pero no el trabajo.** El brief
dice que hoy *"cualquier rol lee todos los chunks de la colección"* y que los grants P/R/C *"no
llegan a ninguna consulta"*. Verificado contra el código: **es falso desde PR2b.**
`rbac.authorize` rechaza si la colección pedida no está en `AccessProfile.collection_ids`
(`rbac.py:205`, `_require_collection_in_set`), y ese conjunto lo construye `resolve_access`
quedándose **solo** con las colecciones cuya sensibilidad el sujeto tiene concedida en esa área
(`access_resolution.py:129-133`). Y una colección **es** una carpeta de sensibilidad. Así que leer
todos los chunks de una colección autorizada es exactamente lo correcto bajo este modelo: la
sensibilidad YA se aplica en `/query`.

La redacción del brief venía del lado del spec de D1 —donde la sensibilidad era una columna de
`chunks`— y con esa representación sí habría fuga. Con la del design, no. **PR3 es un corte de
CAPACIDAD y de endurecimiento, no el cierre de una fuga viva:** habilita el conjunto de más de un
elemento (un área = 3 carpetas, y General), y cierra el fail-open de la rama léxica, que hoy no
está explotado porque `filters` siempre viaja poblado — pero está a un refactor de distancia.

**Lo que bloquea a 3.4 + 3.5 es la identidad de las conversaciones, y son inseparables.**
`require_scope()` no tiene ningún consumidor sin 3.5 (una factory de dependencia con cero call
sites es código muerto, justo lo que `commit-guard` marca), y el test que 3.4 pide
(`test_query_on_unauthorized_area_is_forbidden`) necesita el scope de área en `/query`. Así que
van juntas.

Y 3.5 no se puede entregar como está especificada. Persistir `scope_kind='general'` deja
`collection_id IS NULL` —PR1 ya hizo la columna nullable, así que la migración está lista— pero
**las 8 sentencias de `conversation_repository.py` identifican la conversación por
`(id, collection_id)`**: `find_own` (`:163`), `insert` (`:176`), `touch`, `list_own` (`:262`),
`get_turns`, el PATCH del título, el DELETE y el share. En SQL, `collection_id = :cid` contra
`NULL` es NULL, o sea nunca verdadero. Consecuencia exacta: una conversación General se crea y
**después no se puede leer, ni continuar, ni renombrar, ni borrar, ni compartir** — 404 para su
propio dueño. Es la "estructura mentirosa" en su peor forma, porque los tests de creación pasarían.

Arreglarlo es mover el eje de identidad de `(id, collection_id)` a `(id)` bajo RLS de
`owner_user_id`. Es defendible —el `id` es UUID PK y la policy ya aísla por persona y por org, así
que la cláusula de colección es defensa en profundidad y no la guarda primaria, como el propio
docstring del módulo dice (`:74-85`)— pero toca 8 sentencias, 6 firmas del puerto, los 5 endpoints
de conversaciones (cuyo `require()` resuelve el `project_id` **del path**, así que cambia su
guarda), el camino de compartir, y los hooks del frontend. **Es su propio PR, del tamaño de un
Grande, y necesita una decisión del usuario, no una inferencia mía.**

**Costo de no hacerlo ahora: ninguno.** Sin 3.5, `/query` sigue tomando `project_id` y el conjunto
resuelto es `{project_id}` —una tupla de un elemento que `require()` ya autorizó contra el conjunto
sensibilidad-resuelto—, así que nada se relaja y el frontend sigue funcionando sin tocarlo (cero
archivos de `apps/frontend/` en este PR). La unidad 3.5 reemplaza **una línea** en cada router, con
la nota puesta en el call site.

> **ESA PREMISA CADUCÓ CUANDO 3.5 SE EJECUTÓ (2026-09-04).** *"El frontend sigue funcionando sin
> tocarlo"* era verdad **mientras 3.5 estaba diferida**, y dejó de serlo el día que se hizo. Lo que
> efectivamente pasó, verificado contra el código:
>
> 1. **La consulta se ensanchó en silencio.** `useQueryKnowledge.ts` mandaba `{project_id, question,
>    top_k, conversation_id}` y no declaraba scope. Pydantic descarta la clave desconocida, así que
>    **toda consulta de la UI resolvía a General** — más ancha que la que el usuario eligió. **No es
>    una fuga** (General se acota igual a los grants del usuario), es una regresión silenciosa: un
>    General accidental era indistinguible de uno correcto.
> 2. **El listado quedó ciego, y esto es PEOR que lo anterior.** `/query` escribe `collection_id
>    IS NULL` en **toda** conversación nueva, sea Área o General (`api/routers/query.py:95`), y en
>    SQL `collection_id = :cid` contra NULL nunca es verdadero. Los dos hooks de listado
>    (`useConversations.ts`, `useLatestConversation.ts`) pegan a
>    `GET /projects/{id}/conversations`, que filtra por esa columna. **Ninguna conversación creada
>    desde la UI vuelve a aparecer jamás en la barra lateral, ni recargando.** El listado por
>    persona `GET /conversations` —el que sí las ve— existe en el backend y **nadie lo llama desde
>    el frontend**.
>
> **Lo que se cerró en este pase (`apps/frontend/`)**: (1). El hook manda `scope_kind: "general"`
> **a propósito** y deja de mandar el `project_id` que se descartaba en silencio; `QueryRequest`
> refleja el contrato nuevo (`scope_kind` + `area_id`, sin `project_id`) con un `@ts-expect-error`
> que impide que vuelva. Convierte un bug que parecía funcionar en una decisión declarada.
>
> **Lo que NO se cerró, y queda para PR6a**: (a) **restaurar la intención del usuario** — hace
> falta el selector "Área de consulta" (`general-query-scope`, escenario *"el selector de área no
> ofrece áreas sin ninguna carpeta habilitada"*, marcado *a crear*), que es el que hace que
> `scope_kind` sea un valor elegido y que `area_id` viaje; (b) **el listado ciego de (2)** —
> repuntar `useConversations`/`useLatestConversation` a `GET /conversations` cambia el eje de la
> barra lateral de por-proyecto a por-persona, que es una decisión de producto y no una corrección
> de invalidación de caché. Ver el registro de `apply` del 2026-09-04 para la evidencia.
>
> **La invalidación de caché NO era el problema, y conviene dejarlo escrito para que nadie la
> vuelva a mirar.** `useQueryKnowledge` invalida `["conversations", project_id]`; los únicos
> queries de conversaciones que existen en el frontend son `["conversations", projectId]` y
> `["conversations", projectId, "latest"]`, así que el prefijo los alcanza a los dos bajo el
> matching no-exacto de TanStack. La invalidación está **completa**; lo que está roto es el
> endpoint que refetchea.
### Fase 4b — PR3b: `GET /areas` + la pantalla de Usuarios (unidades 3b.1–3b.4)

> **El bloqueo de la primera pasada quedó cerrado, y no por el frontend.** El diagnóstico de
> 2026-09-03 (conservado abajo, y sigue siendo la razón por la que no se escribió código entonces)
> decía que el alta de un Miembro era inalcanzable en todo despliegue porque `subarea_id` era
> obligatorio contra una tabla sin escritor, y que faltaba `PATCH /users/{id}`. Los dos ejes los
> cerró el backend en `9c7fd67` y `a44e764`: el sujeto del alta pasó a **opcional** con el par
> `(Área, Nivel)` atómico y la Sub-área opcional pero nunca sola, y el `PATCH` existe, gateado con
> `asignar_area_subarea_nivel`. Lo único que seguía faltando era **de dónde traer las opciones**.

- [x] 3b.1 **`GET /areas` — el catálogo asignable** (backend). Devuelve las Áreas de la organización
      con sus Niveles y sus Sub-áreas, gateado con `asignar_area_subarea_nivel` (el piso lo fija un
      test: el permiso MUST NOT ser más restrictivo que ése, porque quien asigna sujeto necesita ver
      las Áreas). Tres consultas y no un JOIN — `area_levels` y `subareas` son **dos** relaciones
      1-a-N sobre la misma Área, así que un JOIN devolvería su producto cartesiano y el defecto es
      invisible mientras haya 0 o 1 Sub-área, que es el estado de todo despliegue hoy.
      Requirement nuevo: `api-endpoints` §get-areas-catalogo-asignable-con-niveles-y-subareas.
- [x] 3b.2 **La mitad de LECTURA de la pantalla**: `types/api.ts` al contrato real del sujeto,
      `useUsers` mapea `subject`, columna de sujeto con señal explícita de "sin asignar", filtro por
      sujeto con opciones **derivadas de las filas cargadas**, y retiro de `ROLE_LABELS`/`UserRole`.
- [x] 3b.3 **El alta**: nombre + apellido + email + marca de administrador, y los tres campos de
      Miembro **no se muestran** cuando está tildada (UC-R1). Las opciones asignables salen de
      `GET /areas`, **nunca derivadas de la lista** — la primera persona de un Área no sería creable
      y un Área nueva sería invisible.
- [x] 3b.4 **La asignación**: el `PATCH` cableado para asignar, cambiar o **limpiar** el sujeto de
      una fila que ya existe — el único camino para desbloquear a un usuario auto-aprovisionado.
- [x] 3b.5 **Montar `EditUserModal` y corregir la prosa que quedó falsa.** `page.tsx` seguía
      justificando ambos modales sin montar con "tres rutas, no una cuarta" — dejó de ser cierto
      para `EditUserModal` cuando `PATCH /users/{id}` (3b.4, `a44e764`) landeó. Se re-usa la ÚNICA
      acción de fila que dibuja Figma (`arrow_forward`, antes "ver detalle", siempre deshabilitada)
      para abrir "Asignar acceso" en vez de inventar un control nuevo al lado; deshabilitada sigue
      la ausencia de `onEditUser`, mismo idioma que D.3. `DeactivateUserModal` se queda sin montar
      — su razón (sin endpoint de desactivar) sigue vigente — y su docstring más el de
      `types/users.ts` se corrigieron para no repetir el "tres rutas" que ya es falso.

#### Diagnóstico de la primera pasada (2026-09-03) — SUPERADO por `9c7fd67`/`a44e764`

> Se conserva porque explica por qué no se escribió código entonces, y porque su lección de método
> —las dos derivaciones que se ven iguales y sólo una es válida— sigue vigente. Lo que ya **no**
> aplica: la obligatoriedad de `subarea_id` y la ausencia de `PATCH /users/{id}`.

#### El bloqueo, verificado por lectura del código (no deducido)

`subareas` se **LEE en dos lugares y no se ESCRIBE en ninguno**: cero `INSERT INTO subareas` en
`src/`, en `scripts/` y en las 16 versiones de Alembic. La tabla nace vacía en
`20260903_0002_b5c6d7e8f9a0` y nada la puebla.

Y `POST /users` hace `subarea_id` **obligatorio** para un Miembro
(`CreateUserRequest._subject_shape`: *"a member requires area, subarea and level"*), y después lo
verifica contra la base con `JOIN subareas sa ON sa.id = :subarea_id`
(`_SUBJECT_COHERENCE_SQL`, `api/routers/users.py:120-122`). Con la tabla vacía ese JOIN devuelve 0
filas y el handler responde **422 `unknown area, subarea or level`** — para **cualquier** cuerpo.

Consecuencia: **el alta de un Miembro de área es inalcanzable en todo despliegue**, y ninguna
cantidad de trabajo de frontend lo cambia. Construir los tres selectores produciría un formulario
que **siempre** da 422, lo cual es peor que la rotura actual: se vería correcto.

`areas` y `area_levels` **sí** tienen fuente de datos (`scripts/seed_access_matrix.py` los siembra,
con 3 niveles y 3 colecciones por área), así que para esos dos lo único que falta es el endpoint de
lectura. `subareas` no tiene ninguna. El permiso `crear_editar_subareas` existe en
`domain/value_objects/access.py:73`, o sea que el CRUD está **previsto y no implementado**: es
trabajo de PR6, no de esta unidad.

#### Lo que además refuta la premisa de urgencia del brief

El brief afirma que tras PR2b *"no hay ningún camino en la interfaz para darle acceso a nadie, ni
para desbloquear a un usuario auto-aprovisionado"*, y que esta pantalla es ese camino. Lo primero
es **cierto**; lo segundo **no**, por dos razones independientes:

1. **No existe `PATCH /users/{id}`.** `api/routers/users.py` declara TRES rutas (`GET /users`,
   `POST /users`, `GET /users/directory`) — verificado por grep de `@router.`. Asignarle sujeto a
   una fila que YA existe no tiene endpoint, así que **desbloquear a un usuario auto-aprovisionado
   es imposible por API**, con pantalla o sin ella. `EditUserModal` y `DeactivateUserModal` no se
   pueden cablear por el mismo motivo — es la misma razón por la que ya estaban sin cablear.
2. `POST /users` solo crea filas **nuevas** en `pending`, y de las dos ramas de la disyunción solo
   la de **Admin** es alcanzable (ver el bloqueo de arriba). O sea que el único acceso que esta
   pantalla puede otorgar hoy es *crear otro Admin* — que es exactamente lo que
   `scripts/bootstrap_admin.py` ya hace por CLI.

**PR2b no es deployable, pero lo que falta no es esta pantalla: es `PATCH /users/{id}` y el CRUD de
áreas/sub-áreas.** Los dos son backend y ninguna unidad de `tasks.md` los asigna.

#### El defecto que SÍ se puede cerrar acá, y su evidencia

1. **La tabla renderiza una columna Rol vacía.** `useUsers.ts` mapea `row.role`, campo que
   `UserManagementItem` ya no emite; `UserTableRow` renderiza `ROLE_LABELS[user.role]`, o sea
   `ROLE_LABELS[undefined]` → `undefined`, que React dibuja como celda vacía. Degrada en silencio.
2. **Y el test que cubría ese mapeo es verde contra un payload que no existe.**
   `tests/unit/lib/api/useUsers.test.ts:56-57` construye a mano el fixture
   `{ role: "org_admin", grants: [{...}] }` — la forma de cable de ANTES de 2b.1. El test prueba
   que el mapper copia `role`; en producción su entrada nunca trae `role`. Es otra instancia de la
   clase **"un test que pasa por una razón distinta a su nombre"** de este repo, y la primera que
   aparece en el frontend.
3. `types/api.ts` sigue declarando `UserManagementRow.role`/`.grants`, `RoleGrant` y
   `CreateUserRequest = {email, role}` — el contrato de cable de PR2b nunca se espejó al frontend.

#### Corte propuesto para desbloquear (decisión del usuario, no del agente)

| Slice | Contenido | Alcanzable hoy |
|---|---|---|
| **3b-i** | Lectura: `types/api.ts` al contrato del sujeto, `useUsers` mapea `subject`, `UserTableRow` con etiqueta de sujeto y señal explícita de "sin asignar", filtro por sujeto con opciones DERIVADAS de las filas cargadas, retiro de `ROLE_LABELS`/`UserRole`/`RoleSelectField` | **Sí, entero** |
| **3b-ii** | Alta de Admin: nombre + apellido + email + marca de administrador, y los tres campos de Miembro **no se muestran** cuando está tildada (UC-R1) | **Sí** — no necesita catálogo |
| **3b-iii** | Alta de Miembro: los tres selectores | **No** — necesita `GET /areas` (+ niveles) y una fuente de `subareas` |
| **3b-iv** | Editar / desactivar usuario | **No** — necesita `PATCH /users/{id}` |

Las opciones del **filtro** se derivan de la lista ya cargada y eso es correcto: solo se puede
filtrar lo que se cargó. Las opciones **asignables** del alta NO se pueden derivar igual — la
primera persona de un área nunca sería creable y un área nueva sería invisible. Es la misma trampa
de arranque, con la firma de funcionar.


### Fase 5 — PR4 ∥ PR5 (unidades 4.1–4.4, 5.1–5.4)
### Fase 6 — PR6: los seis bloques (Áreas, Roles y permisos, regresiones, piezas sueltas, auditoría de Proyectos, hueco de diseño)

> **Reemplaza este encabezado, que estaba vacío.** No es "no implementado" por default —
> Fase 5 también estaba vacía y PR4/PR5 sí se embarcaron, registrados en las Fases 4d–4f— pero acá
> sí falta todo: `apps/backend/src/mobeats_kb/api/routers/areas.py` tiene **una** ruta (`GET /areas`,
> verificado por grep de `@router.`), no existe `roles_permissions.py`, y no hay rutas
> `app/(app)/areas/` ni `app/(app)/roles-permissions/` en el frontend (verificado por `Glob`).
> `apps/frontend/app/(app)/projects/` y `personal_projects.py` (7 rutas) sí existen, confirmando
> que el Bloque E es auditoría y no construcción.

**Piso de lote ≥4, techo ~250k tokens — igual que el resto del cambio.** La secuencia backend→
frontend es forzada porque las pantallas de A y B cablean contra 13 endpoints que hoy no existen.

```
PR6-A-BE (Áreas, 7u) ──┬──> PR6-A-FE (Áreas, 6u) ──┐
                       │                            ├──> PR6-C (regresiones, 4u)
PR6-B-BE (Roles, 6u) ──┴──> PR6-B-FE (Roles, 4u) ──┘

PR6-D (auditoría, 6u) ─── paralelo, sin dependencia de A/B
PR6-E (auditoría, 4u) ─── paralelo, sin dependencia de A/B
PR6-F ─── BLOQUEADO, sin frame de Figma
```

**Un solo escritor para A-BE y B-BE.** Las dos añaden rutas al mismo router (`areas.py`) o a un
router hermano que importa el mismo `access_resolution.py` y las mismas 11 constantes de
`domain/value_objects/access.py:59-77`; dos escritores concurrentes sobre esas líneas colisionan,
igual que el motivo por el que PR1–PR3 fueron de escritor único. Corren **secuenciales dentro del
mismo PR**, dos lotes de ≥4.

**A y B son carril Grande por riesgo** (escritura de permisos y autorización): **4R** en las cuatro
sub-fases BE y FE. C, D y E son UI de lectura/regresión sobre permisos ya resueltos por el backend:
**1 lente** cada una.

#### Cluster PR6-A-BE — API de Áreas (7 unidades, 4R)

Gate: `crear_editar_eliminar_areas` (CRUD de área), `vincular_carpetas_drive` (link),
`crear_editar_subareas` (subáreas). Fail-closed de borrado: **no negociable**, confirmado.

| Unit | Objetivo | Test dirigido (RED primero) | Harness runtime | Rollback |
|---|---|---|---|---|
| A-BE.1 | `POST /areas`: crea área + 3 carpetas (`collections`) + 3 niveles (`area_levels`) en una transacción | `test_post_areas_creates_area_with_three_folders_and_three_levels`, `test_post_areas_duplicate_name_returns_409_without_orphan_row` (integración) | `POST /areas` contra testcontainer | Router + migración de constraint única si aplica |
| A-BE.2 | `PATCH /areas/{id}`: renombrar | `test_patch_areas_renames_and_returns_200`, `test_patch_areas_unknown_id_returns_404`, `test_patch_areas_name_collision_returns_409` (integración) | `PATCH /areas/{id}` | Router |
| A-BE.3 | `DELETE /areas/{id}`: **fail-closed**, sin cascada — rechaza si hay usuario asignado a un Nivel del área, un grant propio, o un grant cruzado de OTRA área apuntándole | `test_delete_areas_without_use_returns_204`, `test_delete_areas_blocked_by_assigned_user`, `test_delete_areas_blocked_by_own_grant`, `test_delete_areas_blocked_by_cross_area_grant`, `test_delete_areas_unknown_id_returns_404_not_409` (integración) — los 5, citados por nombre en `api-endpoints:896-960` | `DELETE /areas/{id}` × 5 escenarios | Router; ninguna migración destructiva que revertir |
| A-BE.4 | `POST /areas/{area_id}/subareas`: crear, sin impacto de acceso | `test_subareas_crud_create_returns_201` (integración) | `POST /areas/{area_id}/subareas` | Router |
| A-BE.5 | `PATCH /subareas/{id}`: editar nombre | `test_subareas_crud_patch_returns_200` | `PATCH /subareas/{id}` | Router |
| A-BE.6 | `DELETE /subareas/{id}`: limpia la referencia en `users.subarea_id` (SET NULL) sin tocar el acceso del usuario | `test_subareas_crud_delete_clears_user_reference_without_touching_access` | `DELETE /subareas/{id}` | Router; verificar el `ON DELETE SET NULL` de la FK |
| A-BE.7 | `PUT /areas/{area_id}/folders/{sensitivity}/link`: vincula o cambia el link de Drive de una carpeta; no valida accesibilidad (declarado); `sensitivity` fuera de P/R/C es 422 | `test_put_folder_link_creates_link_without_previous_value`, `test_put_folder_link_changes_an_already_linked_folder`, `test_put_folder_link_invalid_sensitivity_returns_422` | `PUT /areas/{area_id}/folders/{sensitivity}/link` | Router |

**MODIFIED `GET /areas`** (ya existe): agrega `folders_linked_count` — es la unidad A-FE.1 la que
consume el campo, pero el campo se agrega acá porque toca el mismo endpoint que A-BE trabaja.


> **Corregido el 2026-09-06 contra el codigo embarcado (`422364f`).** Estas dos filas nombraban
> rutas que el spec normativo no dice y que la implementacion no expone: `POST /subareas` y
> `PUT /collections/{id}/folder-link`. La clave de direccionamiento del modelo es
> `(area_id, sensitivity)` -- lo fija `collections_area_sensitivity_uq` en `design.md:159` --,
> asi que no hay ruta natural por id de coleccion sin exponerlo antes en otro endpoint. El
> agente de apply reporto la contradiccion y siguio al spec, que es la fuente normativa.
> Los nombres de test de A-BE.3 tambien diferian y valen los del spec, que son los citados
> por nombre y los que existen en `test_areas_write_surface.py`.

#### Cluster PR6-B-BE — API de Roles y Permisos (6 unidades, 4R)

Gate único para las 6: `configurar_roles_y_permisos` — el mismo permiso mínimo no destildable
(D5, `MINIMUM_ADMIN_PERMISSION_KEY`), así que quien entra a esta pantalla siempre puede operarla.

| Unit | Objetivo | Test dirigido (RED primero) | Harness runtime | Rollback |
|---|---|---|---|---|
| B-BE.1 | `PUT` content-access de un Nivel: otorga/revoca una celda `(area_id, level_id, sensitivity)`. Otorgar inserta la fila; revocar la BORRA (nunca `false`); idempotente | `test_put_content_access_grant_creates_row`, `test_put_content_access_revoke_deletes_row_not_sets_false`, `test_put_content_access_grant_twice_is_idempotent` (integración) | `PUT` content-access | Router |
| B-BE.2 | `PUT` content-access del Admin: misma forma, pero afecta a TODOS los administradores | `test_put_admin_content_access_toggle_changes_what_every_admin_retrieves` | `PUT` content-access admin | Router |
| B-BE.3 | `PUT` platform-permissions de un Nivel: los 5 exactos, ninguno de más ni de menos | `test_put_platform_permissions_updates_all_five`, `test_put_platform_permissions_admin_key_in_body_returns_422`, `test_put_platform_permissions_missing_one_of_five_returns_422` (integración, `extra=forbid`) | `PUT` platform-permissions | Router |
| B-BE.4 | `PUT` admin-permissions globales: destildar afecta a todos los admins; el mínimo en el payload es 422 estructural, no un runtime check (D5) | `test_put_admin_permissions_disables_for_every_admin`, `test_put_admin_permissions_naming_the_minimum_returns_422_not_silent_downgrade` | `PUT` admin-permissions | Router |
| B-BE.5 | `GET` configuración de un Nivel: la tabla de "otras áreas" pagina y busca contra este endpoint; un Nivel recién creado devuelve los 5 en default y cero content-access | `test_get_level_config_paginates_and_searches`, `test_get_level_config_new_level_has_five_defaults_and_zero_grants` | `GET` level-config | N/A — solo lectura |
| B-BE.6 | `GET` permisos de administración: un Admin con todo lo demás destildado sigue leyendo esta pantalla (mínimo); un sujeto Nivel no-Admin no puede | `test_get_admin_permissions_admin_with_everything_else_off_still_reads`, `test_get_admin_permissions_level_subject_is_403` | `GET` admin-permissions | N/A — solo lectura |

#### Cluster PR6-A-FE — pantallas de Áreas (6 unidades, 4R, depende de PR6-A-BE)

| Unit | Objetivo | Test dirigido (RED primero) | Harness runtime | Rollback |
|---|---|---|---|---|
| A-FE.1 | `app/(app)/areas/page.tsx` + `useAreasList` (consume el `GET /areas` ampliado): buscador, filtro, columna "estado de conexión de carpetas" (`folders_linked_count`) | `test_areas_list_renders_connection_status_column`, `test_areas_list_filters_by_search_term` (vitest) | `npm run test -- AreasList` | `app/(app)/areas/page.tsx` + `useAreasList.ts` |
| A-FE.2 | `app/(app)/areas/[areaId]/page.tsx`: 3 tarjetas de carpeta (P/R/C) + lista de subáreas | `test_area_detail_renders_three_folder_cards_and_subareas` | `npm run test -- AreaDetail` | Un árbol de componentes |
| A-FE.3 | `NewAreaModal.tsx` — **cuidado con Figma**: el frame `2413:35220` está **mal nombrado** como "nuevo proyecto - modal"; el contenido (nombre de área) es lo normativo, no el nombre del frame | `test_new_area_modal_submits_name_and_closes_on_success` | `npm run test -- NewAreaModal` | Un componente |
| A-FE.4 | `NewSubareaModal.tsx` — mismo cuidado: `2413:36013` también dice "nuevo proyecto - modal" en Figma | `test_new_subarea_modal_submits_name_and_area_id` | `npm run test -- NewSubareaModal` | Un componente |
| A-FE.5 | `LinkFolderModal.tsx`: 3 estados de Figma (`2419:36271` sin vínculo, `2422:45866` vinculada, `2419:36321` error) como un solo componente parametrizado por estado, no tres componentes | `test_link_folder_modal_renders_unlinked_state`, `test_link_folder_modal_renders_linked_state`, `test_link_folder_modal_renders_error_state` | `npm run test -- LinkFolderModal` | Un componente |
| A-FE.6 | `EditFolderModal.tsx` (`2422:46211`) | `test_edit_folder_modal_submits_new_link` | `npm run test -- EditFolderModal` | Un componente |

#### Cluster PR6-B-FE — pantallas de Roles y permisos (4 unidades, 4R, depende de PR6-B-BE)

| Unit | Objetivo | Test dirigido (RED primero) | Harness runtime | Rollback |
|---|---|---|---|---|
| B-FE.1 | `app/(app)/roles-permissions/page.tsx`: lista por área (`943:23078`) | `test_roles_list_renders_one_row_per_area` | `npm run test -- RolesList` | `page.tsx` |
| B-FE.2 | `app/(app)/roles-permissions/area/[areaId]/page.tsx`: shell de tabs Nivel 1/2/3 + edición de P/R/C **propias** (`943:23176`) | `test_role_area_detail_tabs_switch_level_and_edit_own_prc` | `npm run test -- RoleAreaDetail` | Un árbol de componentes |
| B-FE.3 | `ContentAccessMatrix.tsx`: tabla Área × P/R/C para **otras** áreas, paginada/buscable contra B-BE.5, + `PlatformPermissionsPanel.tsx` (los 5) | `test_content_access_matrix_renders_other_areas_paginated`, `test_platform_permissions_panel_toggles_all_five` | `npm run test -- ContentAccessMatrix PlatformPermissionsPanel` | Dos componentes |
| B-FE.4 | `app/(app)/roles-permissions/admin/page.tsx` (UC-R2b, `2436:47719`): los 6 permisos de administración, el mínimo no destildable visualmente deshabilitado | `test_admin_role_detail_renders_six_permissions_minimum_disabled` | `npm run test -- RoleAdminDetail` | `page.tsx` |

#### Cluster PR6-C — regresiones de Home/Sidebar/menú (4 unidades, 1 lente, depende de A-FE y B-FE)

| Unit | Objetivo | Test dirigido (RED primero) | Harness runtime | Rollback |
|---|---|---|---|---|
| C.1 | `HomeClient.tsx` → General + una tarjeta por área concedida, badge "Tu área" en la propia, Admin ve todas sin badge (`home-cards-son-general-y-una-por-area`) | `test_home_cards_exact_one_per_granted_area_plus_general`, `test_home_area_without_access_has_no_card`, `test_home_own_area_card_has_tu_area_badge_and_only_that_one`, `test_home_admin_sees_org_wide_with_no_badge` | `npm run test -- HomeClient` | `HomeClient.tsx` |
| C.2 | `AppSidebar.tsx` — variante `tipo=inicio`: `+ Nueva consulta`, `Proyectos`, sección PROYECTOS, sección CONSULTAS con subtítulo de área (`sidebar-consultas-shell`, `1080:21062`). Retira "TUS MÓDULOS" | `test_sidebar_home_variant_renders_new_query_projects_and_two_sections`, `test_sidebar_conversations_section_shows_area_subtitle` | `npm run test -- AppSidebar` | `AppSidebar.tsx` |
| C.3 | `UserMenuClient.tsx`: entradas **Áreas** y **Roles y permisos**, **gateadas por permiso** — cierra la deuda que el propio comentario (`:196-201`) declaraba pendiente. Áreas gatea con `asignar_area_subarea_nivel` (ya usado para el catálogo), Roles y permisos con `configurar_roles_y_permisos` | `test_user_menu_shows_areas_and_roles_entries_when_permitted`, `test_user_menu_hides_both_entries_for_a_member_without_either_permission` (`user-menu-navigation-surface`) | `npm run test -- UserMenuClient` | `UserMenuClient.tsx` |
| C.4 | Retirar el código huérfano que apuntaba al frame BORRADO `1868:17219` (B.6 del ledger) | `grep -r "1868:17219" apps/frontend/` sin resultados | N/A — verificación estática | Solo el código huérfano |

#### Cluster PR6-D — auditoría de piezas faltantes en pantallas que el ledger da al 100% (6 unidades, 1 lente, paralelo a A/B/C)

Cada unidad empieza por **verificar contra el código si la pieza existe**, no por asumir que falta
— el mismo criterio que este brief pide para Fase 5/6.

| Unit | Objetivo | Test dirigido (RED primero) | Harness runtime | Rollback |
|---|---|---|---|---|
| D.1 | `2448:20195` "nueva fuente - modal" (600×448) contra el modal de alta de fuente ya migrado en `sources/page.tsx`: auditar tamaño/campos, corregir divergencia | Test existente de la pantalla de fuentes + uno nuevo si hay divergencia real | `npm run test -- sources` | Un componente |
| D.2 | `2448:7210` "nivel carpeta": pieza de UI que etiqueta el Nivel de una carpeta — **auditar primero si es una vista de solo lectura ya cubierta por A-FE.2/B-FE.2 o una pieza aparte**; si depende de B-BE.5 (`GET level-config`), documentarlo como bloqueo de orden, no asumir paralelismo | A definir tras la auditoría | A definir | A definir |
| D.3 | `2436:48427` "nuevo usuario - modal" (600×508) contra `NewUserModal.tsx`: auditar dimensiones y campos exactos | Test existente de `NewUserModal` + ajuste si diverge | `npm run test -- NewUserModal` | Un componente |
| D.4 | `2437:48742` "usuario - backoffice - row" contra `UserTableRow.tsx`: auditar variante de fila | Test existente + ajuste si diverge | `npm run test -- UserTableRow` | Un componente |
| D.5 | `1873:17397` y `1875:20292`, variantes de navbar, contra el navbar ya migrado por `figma-conversation-chrome` | Test existente de navbar + ajuste si diverge | `npm run test -- navbar` | Un componente |
| D.6 | `2408:32656` "Opciones agregar proyectos" contra el flujo de alta de proyecto personal | Test existente + ajuste si diverge | `npm run test -- projects` | Un componente |

#### Cluster PR6-E — auditoría de Proyectos (4 unidades, 1 lente, paralelo a A/B/C/D)

Backend completo (`personal_projects.py`, 7 rutas) y rutas `/projects`, `/projects/[projectId]`
existentes — verificado por `Glob`. Es cotejo contra las 17 piezas de Figma, no construcción.

| Unit | Objetivo | Test dirigido (RED primero) | Harness runtime | Rollback |
|---|---|---|---|---|
| E.1 | Auditoría completa: cotejar las 17 piezas de `2392:16823` contra el código y producir la lista de gaps reales (no asumidos) | N/A — auditoría, produce la tabla de gaps | N/A | N/A |
| E.2 | `2408:32918` "eliminar conversación del proyecto": implementar si el gap de E.1 lo confirma | Test a nombrar tras E.1 | `npm run test -- projects` | Un componente |
| E.3 | `2408:32713` "kebab de consulta en proyecto": implementar si el gap de E.1 lo confirma | Test a nombrar tras E.1 | `npm run test -- projects` | Un componente |
| E.4 | `2400:26376` banner "Nueva consulta para este proyecto": implementar si el gap de E.1 lo confirma | Test a nombrar tras E.1 | `npm run test -- projects` | Un componente |

#### PR6-F — hueco de diseño, BLOQUEADO

Sin frame de Figma para el retorno del SSO de Google ni para "dominio no autorizado". El spec ya
fija la propiedad funcional exigible (`el-retorno-de-google-distingue-dominio-no-autorizado-de-otras-fallas`,
`el-callback-oidc-muestra-un-mensaje-distinto-para-dominio-no-autorizado`), declarando el layout
bloqueado explícitamente — mismo precedente que "Acceso a otras áreas" en PR6c del corte anterior.
**No se abre ninguna unidad hasta que exista diseño.**

#### Control de avance

Las tablas de arriba llevan el detalle de cada unidad; esto es el espejo **contable**, y existe
porque el resto del archivo se cuenta con `- [ ]`. Sin estas cajas las 37 unidades son invisibles
para el contador que dice que falta, que es exactamente el defecto del encabezado vacio que esta
fase vino a reparar.

**Ninguna caja se tilda sin evidencia ejecutada.** Un test salteado es indistinguible de uno que
pasa; con `KB_REQUIRE_INTEGRATION=1` un salteo es un fallo.

**PR6-A-BE** — API de Areas (7 unidades)

- [x] A-BE.1
- [x] A-BE.2
- [x] A-BE.3
- [x] A-BE.4
- [x] A-BE.5
- [x] A-BE.6
- [x] A-BE.7
- [x] A-BE.8 — test del caso 2 del borrado bloqueado: un Nivel DE ESTA AREA con grant a OTRA area.
      Agregado `test_delete_areas_blocked_by_own_level_granted_to_another_area`
      (`test_areas_write_surface.py`). Mutacion verificada: restringir el eje 2
      a auto-grants (`AND laa.area_id = :area_id`) hace que el test falle
      (500 por FK violation en vez de 409) — confirmado y revertido.

**PR6-B-BE** — API de Roles y Permisos (6 unidades)

- [x] B-BE.1
- [x] B-BE.2
- [x] B-BE.3
- [x] B-BE.4
- [x] B-BE.5
- [x] B-BE.6

**PR6-A-FE** — pantallas de Areas (6 unidades)

- [x] A-FE.1 — `AreasList.tsx` + `app/(app)/areas/page.tsx`, `useAreas` extendido
      (tipo `Area.folders_linked_count`), `lib/areas/areasFilter.ts`. 9/9 tests
      (`AreasList.test.tsx`), buscador + filtro por estado de conexion + columna
      "Estado de conexion" verificados.
- [x] A-FE.2 — `AreaDetail.tsx` + `app/(app)/areas/[areaId]/page.tsx`. 6/6 tests
      (`AreaDetail.test.tsx`). **Gap de backend reportado**: no existe ningun
      endpoint que exponga el estado VINCULADA/PENDIENTE de una carpeta
      individual (`GET /areas` lo excluye a proposito — api-endpoints:814-816 —
      y no hay `GET /areas/{area_id}` ni `.../folders` en `areas.py`); las 3
      tarjetas se renderizan con `linked=false` fijo (placeholder honesto, ver
      docstring de `AreaDetail.tsx`/`AreaFolderCard.tsx`) hasta que se agregue
      esa unidad de backend.
- [x] A-FE.3 — `NewAreaModal.tsx`. 10/10 tests (`NewAreaModal.test.tsx`).
- [x] A-FE.4 — `NewSubareaModal.tsx`. 5/5 tests (`NewSubareaModal.test.tsx`).
- [x] A-FE.5 — `LinkFolderModal.tsx`, 3 estados por prop `state`. 6/6 tests
      (`LinkFolderModal.test.tsx`).
- [x] A-FE.6
- [x] A-FE.7 — backend `GET /areas/{area_id}`: el detalle por carpeta (sensitivity, drive_link, linked).
      Spec: `api-endpoints` §`get-detalle-de-area`. 4/4 tests nuevos en `test_areas_write_surface.py`
      (`test_get_area_detail_returns_three_folders_with_real_link_state`,
      `test_get_area_detail_of_a_fresh_area_lists_three_unlinked_folders`,
      `test_get_area_detail_without_permission_returns_403`,
      `test_get_area_detail_unknown_area_returns_404`), 23/23 del archivo completo verdes.
      Gateado con `crear_editar_eliminar_areas`, mismo precedente que `get-areas`.
- [x] A-FE.8 — cablear `AreaDetail`/`AreaFolderCard` al detalle real via `useAreaDetail()`
      (`GET /areas/{area_id}`). Las 3 tarjetas reflejan el `linked` real; una carpeta vinculada
      abre `EditFolderModal` precargado con su `drive_link`, una sin vincular abre `LinkFolderModal`
      en `state="unlinked"`. `useLinkFolder` invalida tambien `["areaDetail", areaId]`.
      9/9 tests (`AreaDetail.test.tsx`, reescrito).

**PR6-B-FE** — pantallas de Roles y permisos (4 unidades)

- [x] B-FE.1 — `RolesList.tsx` + `app/(app)/roles-permissions/page.tsx`: lista por area (`943:23078`),
      banner a `/areas`, boton "Configuracion Admin" a `/roles-permissions/admin`. 4/4 tests
      (`RolesList.test.tsx`).
- [x] B-FE.2 — `RoleAreaDetail.tsx` + `app/(app)/roles-permissions/area/[areaId]/page.tsx`: tabs
      Nivel 1/2/3 contra `useLevelConfig` (`GET /areas/{area_id}/levels/{level_number}`), edicion de
      P/R/C propias via `usePutLevelContentAccess`. 3/3 tests (`RoleAreaDetail.test.tsx`).
- [x] B-FE.3 — `ContentAccessMatrix.tsx` (tabla Area x P/R/C para otras areas, paginada/buscable) +
      `PlatformPermissionsPanel.tsx` (los 5 permisos). 4/4 + 3/3 tests
      (`ContentAccessMatrix.test.tsx`, `PlatformPermissionsPanel.test.tsx`).
- [x] B-FE.4 — `RoleAdminDetail.tsx` + `app/(app)/roles-permissions/admin/page.tsx` (UC-R2b): los 6
      permisos de administracion, el minimo (`configurar_roles_y_permisos`) siempre tildado y
      `disabled`, NUNCA incluido en el body del `PUT` (`AdminPermissionsRequest` no declara el campo).
      3/3 tests (`RoleAdminDetail.test.tsx`).

**PR6-C** — regresiones de Home/Sidebar/menu (4 unidades)

- [x] C.1 — `HomeClient.tsx` reescrito: `General` + una tarjeta por
      `claims.area_access`, badge "Tu área" via `is_own_area`. **Gap de backend
      cerrado en esta unidad** (no asignado a ningún cluster): `is_own_area` no
      existia en ningun lado del codigo (`ports/identity_port.py`,
      `identity_adapter.py`, `api/routers/identity.py`) pese a que
      `level-access-grants` ya lo exigia. Agregado + 2 tests pytest nuevos
      (`test_me_response_marks_the_subjects_own_area_not_cross_area_grants`,
      `test_me_response_admin_has_no_own_area`). **Segundo gap cerrado**:
      `Claims.area_access` no existia en el frontend — `/me`'s `area_access` se
      leia en `authStore.setSession` solo para el gate de sesion y se
      descartaba. Agregado a `types/api.ts` y `authStore.ts` + 1 test nuevo
      (`test_set_session_carries_area_access_onto_claims_including_is_own_area`).
      `ModuleCardList.tsx`/su test RETIRADOS, reemplazados por
      `ScopeCardList.tsx`. `GreetingHeader.tsx` pierde `hasModules` y la
      tercera linea ("Elegi un modulo..."). 9/9 tests nuevos de `HomeClient`,
      2/2 nuevos de `ModuleCard` (badge), 4/4 de `GreetingHeader`.
- [x] C.2 — `AppSidebar.tsx` variante `tipo=inicio` reescrita: `+ Nueva
      consulta`, link `Proyectos` (`/projects`), seccion PROYECTOS
      (`SidebarPinnedProjects`, sin cambios), seccion CONSULTAS (historial por
      persona, mismo origen que `agente-de-soporte`). Retira "TUS MÓDULOS" y el
      nav de modulos. **Gap declarado, NO resuelto en esta unidad**: la
      etiqueta de area por fila (`chat-query
      §sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve`) sigue
      sin contrato en NINGUN lado del cable —
      `Conversation`/`ListConversationsResponse` no llevan
      `scope_kind`/`area_id`/`area_name` (verificado por grep, cero
      resultados) — deuda ya declarada en "Fase 4f" de este mismo archivo antes
      de este cluster. Filas de CONSULTAS renderizan sin subtitulo. 6/6 tests
      nuevos de `AppSidebar`, 3/3 nuevos de `AppSidebarClient`.
- [x] C.3 — `UserMenuClient.tsx`: entradas Áreas (`/areas`,
      `asignar_area_subarea_nivel`) y Roles y permisos (`/roles-permissions`,
      `configurar_roles_y_permisos`) agregadas. Cierra TAMBIEN la deuda de
      "Usuarios" que el propio comentario (`:196-201`) declaraba pendiente,
      gateada con `crear_editar_desactivar_usuarios`. **Contradiccion
      encontrada y resuelta a favor del codigo real**: `frontend-app-shell`
      spec:308-314 pide gatear Áreas con la OR de
      `crear_editar_eliminar_areas`/`crear_editar_subareas`/`vincular_carpetas_drive`
      y un href `/roles-y-permisos` que no existe; el brief y este mismo tasks.md
      **RESUELTO el 2026-09-06**: la ruta del spec se corrigio a `/roles-permissions`, y el gate
      de Areas se cambio al OR de los tres permisos que el spec pide. El brief del orquestador
      se contradecia: nombraba `asignar_area_subarea_nivel` y a la vez decia que gana el spec.
      El spec tenia razon: con solo ese permiso se ve la entrada y despues se recibe 403 en el
      detalle, que `get-detalle-de-area` gatea con `crear_editar_eliminar_areas`.
      piden `asignar_area_subarea_nivel` y la ruta real es `/roles-permissions`
      (confirmado por `find`). Se siguio brief+tasks.md+ruta real. 6/6 tests
      nuevos.
- [x] C.4 — variante `tipo=asistente-de-proyecto` (frame `1868:17219`, B.6 del
      ledger) retirada de `AppSidebar.tsx`/`AppSidebarClient.tsx`.
      `ProjectAssistantConversationItem.tsx` + su test borrados (unico
      consumidor). `grep -r "1868:17219" apps/frontend/` sin resultados de
      codigo (solo prosa historica). `/project-assistant` ahora cae en la
      misma variante `inicio` redisenada que cualquier otra ruta.
- **ADICIONAL** — gateado de páginas `/roles-permissions/area/[areaId]` y
      `/roles-permissions/admin` con `configurar_roles_y_permisos` (mismo
      permiso que exige el backend), cerrando el riesgo que el cluster
      PR6-B-FE declaro pendiente. 4/4 tests nuevos.

**PR6-D** — piezas faltantes en pantallas al 100% (6 unidades)

- [x] D.1 — **HECHO**. `2448:20195` auditado por screenshot: V2 pivotea el alta a **Área +
      Tipo de carpeta + CSV**, con cero solapamiento de campos contra el flujo por conector.
      `NewAreaSourceModal.tsx` (`e2804da`) y cableado al boton de `/sources` (`dba00c9`,
      decision del usuario: opcion A). **El backend no cambio**: una coleccion ES la tupla
      (Area, sensibilidad) desde PR1, asi que el selector resuelve a una coleccion y
      `POST /projects/{project_id}/sources/upload` ya existia.
- [x] D.2 — **HECHO**. `2448:7210` NO era una vista: es un component set de 3 variantes con
      icono + texto en gris muted. Atomo `LevelLabel.tsx` (`e2804da`), consumido por
      `AreaFolderCard` y `ContentAccessMatrix`, donde el array de sensibilidad estaba
      hardcodeado. **No dependia de `B-BE.5`**, que era la otra mitad de la ambiguedad.
- [x] D.3 — **HECHO, y parcial a proposito**. Se agrego la sub-linea del checkbox de
      administrador. Las otras tres divergencias son **ERRORES DE FIGMA**, no deuda de codigo:
      (a) el bloque "Atencion" promete un email de invitacion que **no existe** —verificado,
      `api/routers/users.py` no manda ningun mail—; (b) el switch "Activo" es imposible por
      `users_active_requires_idp_subject`; (c) el campo unico `Nombre` contradice
      `first_name`/`last_name` del backend. Ninguna se implementa.
- [ ] D.4 — **BLOQUEADO, y por un motivo DISTINTO al que decia esta entrada.** La auditoria
      confirmo la divergencia: la fila V2 abre el sujeto en **tres** columnas donde el codigo
      lo colapsa en **una** (`subjectLabel`). Pero `943:23527` —el frame que
      `UserTableRow.tsx` cita en su docstring como "verified"— **FUE BORRADO del archivo**, y
      los rotulos de las dos columnas nuevas no se leen del frame de fila (muestran `-` para
      un Admin). **Falta el id del frame V2 de la pagina de usuarios.** Y hay que corregir ese
      docstring: cita como verificado un nodo que ya no existe.
- [x] D.5 — auditado, **sin divergencia**. `1873:17397` ("tipo=solo nombre", 1572x54) y
      `1875:20292` ("tipo=editar nombre", 1572x54) estan documentados byte a byte en el spec
      vivo `frontend-app-shell` (`navbar-conversation-title-renders-in-left-slot`,
      `navbar-inline-rename-commits-on-enter-or-blur-cancels-on-escape`) con las MISMAS
      dimensiones, y ya fueron migrados por `figma-conversation-chrome`
      (`ConversationTitleClient.tsx`). A diferencia de D.1/D.3/D.4, estos son los MISMOS ids
      que el codigo cita — sin senal de reescritura V2 — asi que no hace falta re-mirar el
      frame para concluir paridad. Evidencia ejecutada: `ConversationTitleClient` 11/11 tests
      verdes, sin tocar codigo.
- [x] D.6 — **HECHO, y el brief apuntaba al componente equivocado.** `2408:32656` no es el
      alta de proyecto: es el **picker** de "a que proyecto agrego esta conversacion" (UC-P2),
      con los proyectos existentes listados. Su contraparte real era
      `AssignConversationToProjectModal.tsx` (modal + `role="radiogroup"`), reemplazada por
      `ConversationProjectPickerMenu.tsx` (submenu) en `dba00c9`. Cambio de patron de
      interaccion, no de capacidad.

**PR6-E** — auditoria de Proyectos (4 unidades)

- [x] E.1 — **HECHO**. Auditoria de las 23 piezas con el MCP de Figma, **relanzada en un
      agente `Explore`** porque `sdd-apply` tiene la lista de herramientas acotada y no lo
      incluye — error de direccion del orquestador, no del agente. Resultado: **4 sin
      divergencia, 2 duplicados** (`2402:26928` y `2408:32938`, que no son unidades de
      trabajo) y **13 divergencias reales**, ordenadas por costo.
- [x] E.2 — **HECHO como SIN DIVERGENCIA**. `2408:32918` contra
      `RemoveConversationFromProjectDialog.tsx`: estructura, alcance y acciones coinciden, y
      el titulo del codigo es mas especifico que el generico del frame, a favor del usuario.
      El cuerpo del frame es **lorem**, asi que la copy del cuerpo es incomparable por diseno,
      no por falta de acceso.
- [ ] E.3 — **ABIERTO por DECISION DE DISENO, no por bloqueo tecnico.** `2408:32713` tiene 3
      items; `ConversationRowMenu.tsx` tiene 5 y es un **superset**: estan todas las
      capacidades del frame. Lo unico que difiere es el **orden** de "Compartir" vs "Quitar
      del proyecto", y el docstring del componente ya justifica su orden por ejes (personal →
      grupal → sale del caller → destructivo). No se cambia sin que alguien decida.
- [ ] E.4 — **BLOQUEADO por BACKEND, no por Figma.** `2400:26376` es la barra "Nueva consulta
      para este proyecto". Necesita que `POST /query` acepte el proyecto personal, y
      `api/schemas/query.py` no tiene ese campo. Ya estaba declarado con esta misma razon en
      el docstring de `PersonalProjectDetailPanel.tsx`: la auditoria lo **confirmo desde
      Figma**, no lo descubrio.

> **Trabajo hecho que esta numeracion no cubre.** Los briefs de los ultimos dos batches usaron
> la numeracion de la AUDITORIA (E.1-E.17), que no mapea 1:1 con esta (E.1-E.4). Ademas de las
> cajas de arriba se embarcaron, en `e2804da` y `dba00c9`: el atomo `LastUpdatedLabel`, la copy
> V2 del empty state de consulta, el estilo del modal de nuevo proyecto, la auditoria del
> dialogo de borrado (ya usaba `bg-destructive`: **Figma pinta verde una accion destructiva** y
> es el diseno el que esta mal), el modal de renombrar proyecto, la fila de proyecto como card
> con kebab, la pantalla `/projects` con grilla y orden en cliente, el heading "Consultas" del
> detalle, y el delta de `sources-management` que declara el alta por conector **retenida sin
> punto de entrada**.

**PR6-F** — hueco de diseno: **sin unidades a proposito**. No existe frame para el retorno del SSO
de Google ni para el rechazo por dominio. El spec ya fija la propiedad funcional exigible y declara
el layout bloqueado; abrir una caja aca invitaria a inventar una pantalla.
### Orden de ejecución recomendado

1. **PR6-A-BE y PR6-B-BE**, un solo escritor, secuenciales (7u luego 6u) — 4R.
2. **PR6-A-FE ∥ PR6-B-FE**, dos escritores en paralelo si se aprueban worktrees aislados
   (`9_parallel_writers`, con `--note`); si no, secuenciales — 4R cada una.
3. **PR6-C**, tras 2 — 1 lente.
4. **PR6-D ∥ PR6-E**, en cualquier momento desde el arranque de PR6, salvo D.2 si la auditoría
   confirma dependencia de B-BE.5 — 1 lente cada una.
5. **PR6-F**, bloqueado indefinidamente.

### Fase 7 — Gates, por PR

- [x] 7.1 Suite completa **una vez** por PR, con `--no-cov` en local (el coverage cuesta 2,4× y no  **[cerrada 2026-09-05]** Particion exacta verificada: 2232+1+16 = 2249 = 16+2233, nada sin correr. Frontend 143 en disco = 143 ejecutados.
      es gate; el número lo produce CI). Backend partido por lista ordenada de archivos: los dos
      `*_memory_ceiling.py` se corren aparte.
- [x] 7.2 Gates estáticos verbatim del CI: `ruff check`, `ruff format --check`, mypy,  **[cerrada 2026-09-05]** Los seis en verde, con `mypy` re-corrido DESPUES de `ruff format` y cero reescrituras, asi que los bytes que vio `mypy` son los post-format.
      `lint-imports`, lint del frontend. Ninguno se saltea.
- [x] 7.3 **Mutación al final, contra el código que se embarca**, en las tres fronteras de  **[cerrada 2026-09-05]** 10 mutaciones, todas `rc == 1`. Evidencia VIGENTE: el unico commit posterior (`2af1dac`) toca tests y un spec, cero lineas de `src/`.
      seguridad: `ANY(:cids)` en `retrieval_adapter.py` (quitarlo debe matar un test); `terms` →
      `term` del primer id en `opensearch_adapter.py`; el mínimo de Admin en el resolver.
      Re-tomar el backup por hash antes de cada ronda y verificar por hash tras revertir.
- [x] 7.4 Grep de cada nombre de test citado en los specs tocados contra el código, clasificando  **[cerrada 2026-09-05]** 20 archivos de delta. El 39% crudo es artefacto: cuatro modos de falso positivo dejan 366/482 resueltas.
      archivos y fixtures antes de reportar un número.

### Fase 4c — PR3c, el eje de identidad de `conversations`

**Estado: A CERRADA y embarcada (`0725721`, `46d07aa`). B y C siguen BLOQUEADAS por TERCERA vez, y
otra vez por un bloqueo DISTINTO: dos requirements normativos VIVOS, en dos capabilities más, que
ningún delta de este cambio toca. `8fa2c41` cerró el de `query-answering` y no grepeó las otras dos
capabilities que describen el mismo endpoint.**

**La implementación de B y C está ESCRITA, verde en unit y en los cuatro gates, y guardada en
`git stash` (`stash@{0}`) en vez de commiteada.** No se commitea porque commitearla embarca las
instancias novena y décima de la clase MUST-colgado, y porque ponerla en verde exige editar dos
tests que requirements VIVOS citan por nombre con la aserción que ellos mismos dictan — exactamente
lo que las dos pasadas anteriores se negaron a hacer, con razón. Detalle abajo, en «El tercer
bloqueo».

**Y una decisión del usuario que hasta ahora vivía SOLO en la conversación del orquestador quedó
escrita**: `conversations.collection_id` es LEGADO y el predicado de compartir de PR5 pasa a ser
Área+Nivel. Está en `design.md` Addendum 2 (`8a331bc`), con la consecuencia explícita de que el fix
del downgrade que embarcó la unidad A (`_FIND_OWN_FOR_SHARE_SQL`) protege las filas viejas, queda
superado para las nuevas, y es transicional — no se toca en PR3c.

#### A — el eje de identidad: CERRADO

- [x] **A** Los **siete** predicados de identidad de `conversation_repository.py` pasan a `id`
      solo, bajo los dos ejes de la política. Los otros tres usos de la columna se conservan
      porque no son identidad: los dos INSERT escriben la pertenencia y `_LIST_CONVERSATIONS_SQL`
      filtra el listado, que es su propósito. `_LIST_TURNS_SQL` nunca la tuvo.
      Autorizado por el delta de spec `d142a7c`.
- [x] **A.1** La propiedad que reemplaza al eje —**las dos mitades del borrado llevan exactamente
      el mismo predicado**— tiene su guarda anti-desajuste
      (`test_delete_gate_and_parent_delete_share_the_same_identity_predicate`), y **compara los dos
      predicados entre sí**, no los describe. Es textual a propósito: un test de comportamiento solo
      puede observar las dos mitades JUNTAS, así que no ve un desajuste que su propio fixture no
      alcance — que es exactamente cómo `_DELETE_CONVERSATION_SQL` vivió cubierto por la compuerta
      de arriba. Va con control positivo (las tres sentencias de pertenencia **conservan** la
      columna), sin el cual el guard pasaría también si alguien borrara la columna del módulo entero.
- [x] **A.2** El CRITICAL de `share` cerrado por las **dos** puntas con un solo valor leído una
      sola vez: `_FIND_OWN_FOR_SHARE_SQL` proyecta `collection_id`, `find_own_for_share` lo entrega
      al router, y con ÉSE —no con el path— se verifica al destinatario y se escribe el destino.
      Arreglar solo el destino deja el mismo agujero con la forma opuesta. Escenario negativo
      **con** su control positivo.
- [x] **A.3** Una conversación General (`collection_id IS NULL`) se rechaza al compartir con **403,
      no 404**, y no cae al path. El 404 afirmaría "no existe" al propio dueño de una fila visible.
- [x] **A.4** Reescrita la prosa que argumentaba a favor del eje —módulo, puerto y router—. Quedaba
      **falsa**, que es peor que obsoleta: induce a reintroducir el defecto.
- [x] **A.5** `test_delete_with_wrong_project_id_destroys_nothing_and_returns_404` **reapuntado**, no
      borrado, a `test_delete_own_conversation_from_another_collection_path_returns_204_and_destroys_only_that_row`.
      Era el único matador que el eje tenía: borrarlo habría retirado el eje y su única cobertura de
      un solo movimiento.

**Mutación al final, contra el código que se embarca. DOCE mutantes, un eje por mutante, backup
re-tomado y hash verificado antes de aplicar y después de revertir en las doce rondas, `cp` y nunca
`git checkout --`. Harness de comportamiento (endpoints + sharing + query-persists-turn), baseline
`64 passed` rc=0 — el guard textual se EXCLUYE a propósito, para que ningún kill se le pueda
acreditar.**

| # | Mutante | rc | Lo mata |
|---|---|---|---|
| M1 | `_FIND_OWN_CONVERSATION_SQL` + `AND collection_id IS NOT NULL` | 1 | `test_post_query_appends_a_turn_to_a_general_conversation_with_null_collection` |
| M2 | `_TOUCH_CONVERSATION_SQL` idem | 1 | el mismo (por la aserción de `updated_at`, que es lo que cubre el `touch`) |
| M3 | `_GET_CONVERSATION_SQL` idem | 1 | `test_read_and_rename_a_general_conversation_with_null_collection_succeed` |
| M4 | `_RENAME_CONVERSATION_SQL` idem | 1 | el mismo |
| M5 | `_DELETE_GATE_SQL` idem | 1 | `test_delete_a_general_conversation_with_null_collection_returns_204` |
| M6 | `_DELETE_CONVERSATION_SQL` idem | 1 | el mismo |
| M7 | `_FIND_OWN_FOR_SHARE_SQL` idem | **0 → 1** | **sobrevivió**; ver abajo |
| M8 | `share` verifica al destinatario contra el **path** | 1 | `test_share_from_a_lower_collection_path_does_not_downgrade_the_copy` |
| M9 | solo el **destino** de la copia sale del path | 1 | `test_share_copy_takes_collection_id_from_the_source_row_not_the_path` |
| M10 | el eje vuelve **solo a la compuerta** (asimetría) | 1 | 4 rojos, entre ellos los dos del borrado |
| M11 | el eje vuelve **solo al DELETE del padre** (asimetría) | 1 | 4 rojos, los mismos |
| M12 | `FOR UPDATE` fuera de la compuerta | 1 | `test_delete_blocks_until_inflight_query_turn_commits_then_returns_204` |

**Los seis que no tenían matador quedan cubiertos**: M1, M2, M3, M4, M6 y M7 son exactamente esos
seis, y los seis mueren ahora con rc=1 y **un solo rojo cada uno** (M10/M11 dan cuatro, y eso es
información, no ruido: la asimetría rompe más de una propiedad a la vez).

**M7 SOBREVIVIÓ en la primera vuelta y ese fue el hallazgo más barato de la unidad.** Con el eje de
vuelta en la lectura de share, una conversación General resolvía a `None` y el endpoint contestaba
**404 en vez de 403** — y ningún test tenía opinión sobre cuál. No es cosmético: el 404 le afirma a
su propio dueño que la conversación no existe. Se escribió
`test_share_a_general_conversation_is_refused_with_403_not_404` y M7 pasó a rc=1. Sin la mutación,
la distinción se embarcaba sin cubrir.

**M12 no es parte del movimiento del eje**: se corrió para probar que el cambio no retiró en
silencio al único matador del interlock. No lo retiró.

#### B (3.4) y C (3.5) — BLOQUEADAS por DOS requirements normativos más

Los dos bloqueos anteriores se levantaron: el eje de identidad con `d142a7c`, y
`query-answering` + el listado por persona con `8fa2c41`. **Aparecen dos más, de la misma clase, y
esta vez en capabilities que el delta de `8fa2c41` no grepeó.**

`8fa2c41` cerró `query-answering §router-composition-root-set-tenant-guc-antes-de-retrieval`. Pero
`/query` está descripto normativamente en **tres** capabilities, no en una, y las otras dos siguen
vivas y sin delta en este cambio. Verificado por ejecución:
`ls openspec/changes/areas-niveles-proyectos-mvp1/specs/` tiene 17 entradas y **no** incluye
`custom-spans-llm-rag`; y `grep -c post-query` sobre el delta de `api-endpoints` devuelve **0**.

**Bloqueo 1 — `openspec/specs/api-endpoints/spec.md` §`post-query`, VIVO y sin delta.**
La unidad 3.5 falsifica **cinco** de sus cláusulas:

1. *"MUST validar el payload (`question`, `project_id`, `top_k`, …)"* — `project_id` sale del body.
2. *"autorizar con `Action.READ`"* — pasa a `require_scope()` sin permiso nombrado.
3. *"un `project_id` fuera de `claims.project_ids` sigue respondiendo 403 …, sin cambio"* — ya no
   hay `project_id` en el body sobre el cual decidir.
4. *"Un `project_id` … AUSENTE como fila real en `projects` MUST responder también 403 … ANTES de
   invocar retrieval o generación (fix de W8; ver … `query-answering`, **paso 6**)"* — el párrafo
   cita el paso 6 **por número**, que es exactamente el que `8fa2c41` retiró. Tiene **escenario
   propio** (*"POST /query con project_id fantasma en projects responde 403 y no escribe nada"*) con
   test **vivo y verde**: `test_post_query_with_phantom_project_id_returns_403_and_writes_nothing`
   (`tests/integration/test_query_persists_turn.py:754`). Es un escenario DISTINTO del que
   `8fa2c41` reapuntó, en otra capability.
5. *"El endpoint conserva `Action.READ` aunque ahora escriba (D3)"* — misma cláusula 2.

**Bloqueo 2 — `openspec/specs/custom-spans-llm-rag/spec.md`
§`span-raiz-rag-pipeline-en-query-router`, VIVO y sin delta.**

6. *"`project.id` — string, **de `body.project_id`** (NEVER del token/claims para este campo —
   invariante del contrato)"*. No hay `body.project_id`. Escenario propio con test vivo y verde:
   `test_query_router_emits_rag_pipeline_span_with_project_and_org`, que asevera literalmente
   `span.attributes['project.id'] == 'proj-abc'`.
7. *"MUST NOT cambiar el contrato del endpoint `/query` (schema de request/response congelado — B7
   es aditivo)"*. Esta séptima es **la más débil de las siete y se declara como tal**: leída en
   contexto restringe a B7 —"esta capacidad de observabilidad no debe tocar el contrato"— y no
   congela `/query` para siempre. La 6 no admite esa lectura.

**Por qué esto frena `apply` en vez de resolverse acá.** Ponerlo en verde exige editar la aserción
de dos tests que requirements vivos citan por nombre y cuyo contenido esos mismos requirements
dictan. Es el movimiento que las dos pasadas anteriores se negaron a hacer. El desbloqueo son dos
deltas `MODIFIED` —uno de `api-endpoints §post-query`, uno de `custom-spans-llm-rag
§span-raiz-…`—, del mismo tamaño y forma que el que `8fa2c41` ya escribió. Es `sdd-spec`.

**Lección de proceso, para que el cuarto bloqueo no exista:** *"un delta por capability es UNO"* no
alcanza cuando **N capabilities describen el mismo endpoint**. Antes de escribir el delta de un
endpoint, grepear el nombre de la ruta (`POST /query`) en `openspec/specs/**` y tratar CADA
capability que la nombre normativamente como candidata a delta. Acá eran tres y se escribió una.

#### Lo que SÍ está hecho, y dónde está

**En `git stash@{0}`, no commiteado**: la implementación completa de C y B. 12 archivos,
+1272/−193, **verde**: `1561 passed` en la suite unit completa salvo los 7 rojos que SON los dos
MUSTs de arriba, y los cuatro gates limpios (`ruff check`, `ruff format --check`, `mypy src`
—re-corrido DESPUÉS del formateo—, `lint-imports` 3 kept / 0 broken). Contiene:

- El scope PERSISTIDO: `Conversation.scope: ConversationScope` (requerido) y
  `project_id: ProjectId | None`; `_INSERT_CONVERSATION_SQL` nombra `scope_kind`/`area_id` aunque la
  columna tenga DEFAULT —omitirlos haría aterrizar un scope de Área como General, que es MÁS ancho,
  en silencio—; `collection_id` se liga desde la entidad y `/query` liga `None`.
- `/query` con `require_scope()`, sin el `SELECT 1`, filtrando por `authorized.collection_ids`
  literal y persistiendo `authorized.scope` sin re-derivarlo.
- El listado POR PERSONA: `GET /conversations` con `require_scope()`,
  `list_own(*, collection_id: str | None, limit)` keyword-only, y
  `WHERE (:collection_id IS NULL OR c.collection_id = …)`. Las dos rutas son **la misma función**
  (`_list_conversations`), no dos implementaciones.
- El guardrail `test_require_scope_routes_declare_a_scope_or_are_allowlisted` **con su aserción de
  no-vacuidad** y **con un control positivo** que construye la ruta ofensora y verifica que el
  predicado la rechaza. Ese control positivo se ganó el lugar: falló primero, y por una razón real
  —con `from __future__ import annotations`, un modelo Pydantic definido DENTRO del test no se
  resuelve y `body_field` sale `None`, así que el predicado contestaba `False` para las dos
  fixtures y el guard habría sido verde por un motivo falso—.

**Commiteado (`8a331bc`)**: `design.md` Addendum 2 — `collection_id` legado, PR5 comparte por
Área+Nivel, y el fix del downgrade de la unidad A declarado transicional.

**NO hecho, y no se empezó**: los tests de integración (el fantasma reapuntado, el control positivo
del conjunto vacío, el scope irresoluble, el scope persistido, el listado por persona end-to-end,
`test_query_on_unauthorized_area_is_forbidden`), las tres citas del slug viejo, y **la ronda de
mutación**. La mutación se corre al final contra el código que se embarca, y no hay código
embarcado.

> **DESBLOQUEADAS Y CERRADAS** con los cuatro deltas (`8fa2c41`, `6972b01`). Commits:
> `a6e7a19` (implementación + span), `cd8afcc` (integración + historial por persona),
> `af5f3c0` (la cita colgada del área sin acceso), `88c38ef` (el mutante de General).

- [x] **B (3.4)** `test_query_on_unauthorized_area_is_forbidden` + el guardrail. El guardrail dejó
      de ser verde por vacuidad: `POST /query` es su primer call site. El test nuevo fija lo que
      ningún otro decía — la diferencia entre **403 y un 200 vacío**: un resultado vacío afirma algo
      sobre el ÁREA, el 403 afirma algo sobre el LLAMANTE, y contestar vacío volvería
      indistinguible un área sin concesión de una concedida que no clasifica ninguna carpeta.
- [x] **C (3.5)** Modo General persistido. `require_scope()` es el paso 1, el `SELECT 1` salió, y el
      span deja de emitir `project.id` para emitir `scope.kind`/`scope.area_id`.
- [x] **C.1** El listado por persona, **verificado end-to-end contra Postgres**: una fila con
      `collection_id IS NULL` aparece de verdad en `GET /conversations` por HTTP, y NO aparece en el
      listado filtrado por colección — ese control negativo es la mitad que importa, porque sin él
      una implementación que ignore el filtro pasa la mitad positiva. Más el superconjunto
      **estricto** y la igualdad byte a byte entre la ruta anidada y el listado por persona filtrado.

### Verificación de la tanda final (B + C)

| Gate | Resultado |
|---|---|
| `ruff check` | All checks passed |
| `ruff format --check` | 363 files already formatted |
| `mypy src` (re-corrido DESPUÉS de formatear) | Success, 169 files |
| `lint-imports` | Contracts: 3 kept, 0 broken |
| unit (sin memoria) | **1570 passed** |
| unit (memoria) | **16 passed** (27,5 min) |
| integración, `KB_REQUIRE_INTEGRATION=1` | **537 passed, 1 skipped** |

El único `skipped` es un `@pytest.mark.skip` declarado y permanente
(`test_e2e_auto_instrumentation.py:495`: no existe auto-instrumentor de OTel para `opensearch-py`
en PyPI). NO es un salteo por Docker: con `KB_REQUIRE_INTEGRATION=1` ése habría sido un fallo.

**Los 27 fallos de integración que la tanda anterior no vio.** Declaró "verde en unit + gates" y
corrió cero integración. Los 27: **18** por `Conversation.__init__` sin `scope` (el campo pasó a
obligatorio a propósito — General es un VALOR, nunca una ausencia, así que no lleva default), **7**
del eje de `/query`, **1** preexistente y ajeno (ver abajo), y **1** del listado que no puede ver una
fila General — que es exactamente el defecto que esta unidad existe para cerrar.

### Ronda de mutación — 5 mutantes, 5 muertos, uno de ellos con hallazgo

Corrida AL FINAL contra el código que se embarca. Backup re-tomado inmediatamente antes de cada
ronda, hash verificado antes de mutar y después de revertir, revert por `cp` y **jamás**
`git checkout --`. Cada mutante deja el archivo parseable (se `compile()` antes de correr) y se
exige **exit code 1**: pytest sale **2** en error de colección, y una mutación que muere de sintaxis
no prueba nada.

| # | Mutante | Exit | Resultado |
|---|---|---|---|
| M1 | El rechazo del área ausente sale de `authorize_scope()` | **1** | KILLED — 3 tests |
| M2 | `in` → `if not ...get(area)` (colapsa **ausente** con **vacío**) | **1** | KILLED — muere SÓLO el del conjunto vacío, que es la discriminación buscada |
| M3 | El filtro del listado vuelve a ser incondicional | **1** | KILLED — 2 tests, incluido el de la conversación General |
| M4 | La ruta anidada deja de ligar su colección (implementación aparte) | **1** | KILLED — 2 tests |
| M5 | `scope.area_id` se emite incondicionalmente (o sea `None` en General) | **0 → 1** | **SOBREVIVIÓ primero**; ver abajo |

**M5 es el hallazgo, y contradice al delta.** `custom-spans-llm-rag` justifica el escenario diciendo
que setear el atributo en `None` *"reventaría en runtime, porque OTel rechaza un valor `None`"*.
**Es falso, y está medido ejecutándolo**: el SDK NO lanza — loguea `Invalid type NoneType for
attribute ... value` y DESCARTA el atributo. Entonces `'scope.area_id' not in span.attributes` es
verdadero con la guarda Y sin ella, y el test que el delta especifica **no puede fallar**: la misma
forma de test vacuo que este repo ya midió tres veces.

Se reescribió para aseverar sobre la **LLAMADA** (espía sobre `set_attribute`) en vez de sobre los
atributos resultantes. Con eso el mutante muere (1 failed / 6 passed). El defecto sigue siendo real
aunque no lance: un `None` seteado convierte cada consulta en modo General en una línea de log de
error. **La prosa del delta necesita corrección en su propio cambio** — el escenario es correcto, su
razón no.

### Lo que se retiró, y por qué no deja nada colgado

Dos tests murieron con la sonda que verificaban (`SELECT 1 FROM collections`):
`test_post_query_with_project_id_from_a_different_org_returns_403_and_writes_nothing` y
`test_query_with_nonexistent_project_id_returns_403`. El eje dejó de venir del token, así que no
queda un valor de token que verificar y su entrada ya no es expresable. **Ningún spec vivo los cita**
(grepeado sobre `openspec/` fuera de `archive/` antes de borrarlos), y lo que los reemplaza es más
fuerte: el fantasma y la ajena se comparan **byte a byte** en el mismo test, que fija la propiedad de
no-oráculo que el retirado sólo insinuaba.

### Dos cosas ABIERTAS que esta tanda encontró y NO arregló

1. **MUST colgado ajeno (el séptimo de la clase).**
   `openspec/specs/embedding-pipeline-integration/spec.md` sigue diciendo que el doc de OpenSearch
   lleva `project_id`; el código emite `collection_id` desde el rename de PR3 (`b765e9a`), y el
   adaptador **falla ruidosamente** si encuentra un índice viejo que todavía mapee el nombre viejo.
   `test_embedding_pipeline.py` estaba **en rojo desde entonces** — fallo PREEXISTENTE, ajeno a B y
   C. Se alineó el test con el código (un `assert`) porque un suite rojo bloquea el gate; **el spec
   NO se tocó**: ningún delta de este cambio autoriza esa capacidad. Necesita su propio cambio.
2. **El frontend manda `project_id` y ya no significa nada.**
   `apps/frontend/lib/api/useQueryKnowledge.ts` envía `{project_id, question, top_k,
   conversation_id}` y **no declara scope**. Pydantic descarta la clave desconocida, así que el
   request resuelve a **General** — un scope MÁS ANCHO que el que el usuario eligió, en silencio.
   Y `useConversations.ts` lista por `GET /projects/{projectId}/conversations`, que **no puede ver**
   una conversación creada por `/query` (nace con `collection_id IS NULL`): el backend ya expone
   `GET /conversations`, pero todavía nadie lo llama.
   `tasks.md:540` decía que el costo de no hacer 3.5 era cero porque *"el frontend sigue funcionando
   sin tocarlo"* — esa premisa **caduca con esta tanda**. `general-query-scope` ya tiene el escenario
   vitest del selector de área como *a crear*, así que el trabajo está previsto en PR6a–6d; lo que
   NO estaba dicho es que entre este merge y esa pantalla el usuario consulta en General creyendo que
   consulta en su proyecto. **Cero archivos de `apps/frontend/` en esta tanda** (no asignados), y
   queda como decisión del usuario.
---

## Fase 4d — la siembra de los 5 permisos, y el cierre del abierto nº2

### Siembra de los 5 permisos de plataforma (commit `9b1715c`)

El requirement `level-access-grants` exigia *"una configuracion default pre-cargada"* y **no decia
cual**; la matriz de Excel de Tekiio tampoco trae ese eje. Se fijo en `86210ea`: **los 5 concedidos a
todo Nivel**, quitables por el Admin, porque ninguno de los 5 expande lo que alguien puede LEER.

Se siembra el **producto completo**: 9 areas x 3 Niveles x 5 claves = **135 filas**, y no la lista de
grants de contenido. Un Nivel sin ninguna celda concedida en la matriz igual tiene que poder crear
proyectos y ver su consumo.

**Evidencia ejecutada:**

| Paso | Resultado |
|---|---|
| RED | `pytest -k platform_permission` -> exit **1**, 2 failed |
| GREEN | exit **0**, 10 passed |
| Set dirigido (9 archivos, grepeados por simbolo) | exit **0**, **195 passed**, `KB_REQUIRE_INTEGRATION=1` |
| Docker | server 28.1.1, verificado con `docker version` |

**Mutacion — 3 mutantes, un eje cada uno, las tres `rc == 1`** (no 2: el archivo quedo parseable,
verificado con `ast.parse`):

| Mutacion | Exit | Que murio |
|---|---|---|
| Borrar el loop de siembra | 1 | test 1 |
| El resolvedor contesta los 5 siempre | 1 | **test 2 FAILED, test 1 PASSED** |
| Quitar `ON CONFLICT (id) DO NOTHING` | 1 | idempotencia |

**La segunda fila es el punto.** `1 failed, 1 passed` en la misma corrida prueba que el control
positivo mata algo que el primer test **no puede** matar. Sin el, el primero pasaba con la
implementacion correcta y con una que concede todo a todos — la forma exacta de los tres tests
vacuos que este repo ya midio.

**Dos correcciones del propio agente, ambas contra evidencia:**

1. El docstring de `seed_statements` tenia una seccion *"LO QUE ESTA SEMILLA NO HACE, Y LA RAZON"*
   que argumentaba **lo contrario** del requirement: que los 5 quedaban en cero por fail-closed. Se
   reescribio con la decision y su fundamento, no se borro. Un docstring que contradice al
   requirement es la misma clase de MUST colgado que este repo ya conto diez veces.
2. Su primer comentario afirmaba que la no-idempotencia duplicaria filas en silencio. **Es falso, y
   lo corrigio contra la salida medida**: como el id es derivado, la segunda corrida reinserta la
   MISMA clave primaria y revienta con `duplicate key value violates unique constraint`. El modo de
   falla es ruidoso, no silencioso.

**Nota de verificacion del orquestador:** el agente reporto como riesgo que
`test_level_exposes_exactly_five_platform_permissions` y
`test_admin_permission_cannot_be_granted_to_a_level` seguian sin cubrir. **Grepeados: los dos
existen.** La nota de riesgo era incorrecta y no hay deuda ahi.

### El abierto nº2 de la Fase 4c queda CERRADO — con una correccion al diagnostico

Decia que el frontend mandaba `project_id` sin declarar scope y que el listado no veia las
conversaciones nuevas, y lo dejaba *"como decision del usuario"*. El usuario decidio: **declarar
General explicito**. Cerrado en `9c493c4`.

Pero el diagnostico tenia una mitad equivocada, y la correccion importa: se sospechaba que la
**invalidacion de cache** estaba incompleta. **Estaba completa** — hay exactamente dos query keys y
el prefijo alcanza a las dos bajo el matching no-exacto de TanStack. El defecto real es peor: como
**toda** conversacion nace sin `collection_id` y los dos hooks leen el listado por coleccion,
**ninguna conversacion creada desde la UI vuelve a aparecer en el sidebar, ni recargando**.

Eso NO era una decision de producto: `docs/requirements/...:610` ya dice que el historial del sidebar
lleva **una etiqueta de area por conversacion**, con una opcion que cruza todas. Un listado por
coleccion no puede producir eso. El delta esta en `115568d`, y desbloqueo **cinco** requirements, no
dos: dos de los tres extra —la clave de invalidacion y el stub del mock de E2E— habrian roto el
arreglo **en silencio**.

**Queda vivo, y es la unica instancia de la clase que se embarco en vez de cazarse antes:**
`chat-query:133` exige que `QueryRequest` lleve `project_id`, y `9c493c4` ya lo saco. Delta en curso.

---

## Fase 4e — PR3c, mitad FRONTEND: el eje de identidad de `conversations`

Cierra el defecto que el abierto nº2 de la Fase 4c dejó vivo y que `115568d` especificó: **ninguna
conversación creada desde la UI volvía a aparecer en el sidebar, ni recargando**. Cero archivos de
`apps/backend/` en esta tanda.

### Unidades

- [x] **4e.1** `useConversations()` pierde `projectId` — **no queda opcional**. Clave
  `["conversations", "me"]`, URL `/conversations`, `enabled` atado al token de `authStore`.
- [x] **4e.2** `useLatestConversation()` pierde `projectId`. Clave `["conversations", "me", "latest"]`,
  URL `/conversations?limit=1`.
- [x] **4e.3** `useCollectionConversations(collectionId)` — hook NUEVO, clave
  `["conversations", "collection", collectionId]`, URL `/conversations?collection_id={id}`. Sin
  consumidor de producto: es el **control positivo** del listado por persona.
- [x] **4e.4** La clave de invalidación pasa al prefijo `["conversations"]` **entero** en
  `useQueryKnowledge`, `useRenameConversation` y —extensión declarada, ver abajo—
  `useDeleteConversation`.
- [x] **4e.5** Call sites: `AppSidebarClient` (`useConversations()` sin argumentos),
  `ConversationTitleClient`, `ChatPanel`. El tercer estado del panel pasa de "proyecto sin resolver"
  a **"sesión sin resuelta"**, y la prop de `AppSidebar` se renombra `isProjectResolved` →
  `isPreconditionResolved`.
- [x] **4e.6** `tests/e2e/fixtures/mock-backend.ts` intercepta `GET **/conversations*` (la ruta NO
  anidada, con y sin query string) y honra `limit`.
- [x] **4e.7** Los dos controles negativos de la etiqueta de área:
  `test_conversation_list_item_renders_no_area_label_without_contract_support` y
  `test_sidebar_history_does_not_fetch_per_row`. La etiqueta **NO se implementa** — el contrato del
  listado no transporta el eje de scope.

### El nombre del query param NO se inventó: se leyó del backend

`collection_id`. `api/routers/conversations.py`, `list_person_conversations`, declara
`collection_id: str | None = Query(default=None, ...)` con la doc *"Absent returns the caller's whole
history, including General conversations, which belong to no collection."* El delta de
`conversation-endpoints` decía "un filtro de colección" sin nombrarlo.

### Extensión declarada sobre el delta: `useDeleteConversation`

El requirement `conversation-mutations-invalidate-sidebar-list-query` nombra `useQueryKnowledge` y
`useRenameConversation`. `useDeleteConversation` invalidaba `["conversations", projectId]` en tres
sitios (éxito, 404-como-éxito, timeout) y esa entrada de caché **ya no existe**: dejarla habría
hecho que borrar una conversación no la sacara del sidebar. Se corrigió con el mismo prefijo. Es una
extensión del alcance del delta, no una desviación de su decisión.

### Consecuencia aceptada: dos requests de listado por visita a `/chat`

Sin parámetro, `useLatestConversation()` fetchea también en `/chat/{id}`, donde antes estaba
deshabilitado. Son dos claves distintas, así que es un GET extra. La alternativa —un parámetro
`enabled`— reintroduce una superficie de API que el delta acaba de cerrar, y el ahorro es un request
cacheable. Se deja documentado en vez de resolverse en silencio.

### Verificación ejecutada

| Gate | Resultado |
|---|---|
| `npm run lint` (`next lint`) | ✔ 0 warnings, 0 errors |
| `npm run typecheck` (`tsc --noEmit`) | exit **0** |
| Suite completa (`npx vitest run`) | **137 archivos, 1361 passed, 2 skipped**, exit 0 |
| Set dirigido (25 archivos, incluye los 5 guards transversales) | **200 passed, 2 skipped**, exit 0 |

Los guards transversales del set dirigido: `token-ledger`, `token-contrast`, `text-field`,
`no-light-mode-tokens`, `no-viewport-height-in-app-shell-pages`, `no-hardcoded-colors`,
`native-control-themed-background`.

### Ronda de mutación — 4 mutantes, 4 muertos

Contra el código que se embarca, con backup re-tomado inmediatamente antes de cada ronda, md5
verificado antes y después, y revertido con `cp`. Criterio de aceptación: `rc == 1` **Y**
`failed_tests > 0` **Y** sin `Failed Suites` / `no tests` — la trampa medida en este repo es un
`rc=1` con cero tests fallando porque las suites mueren en colección.

| Mutante | Exit | Tests rojos | Qué murió |
|---|---|---|---|
| M1 — devolver el filtro por colección al historial | **1** | **9** | los 6 del sidebar end-to-end, 2 de `useCollectionConversations`, 1 de `useConversations` |
| M2 — angostar la invalidación a `["conversations", "me"]` | **1** | **2** | las dos aserciones de clave de `useQueryKnowledge` |
| M3 — volver a gatear la lista con `activeProjectId` | **1** | **1** | `test_sidebar_renders_the_empty_state_with_a_resolved_session_and_no_active_project` |
| M4 — mandar resume-latest a la ruta anidada | **1** | **2** | los dos de `useLatestConversation` |

**El stub del test end-to-end HONRA `collection_id`, y sin eso M1 sobrevivía.** Un backend mockeado
que contesta lo mismo con filtro y sin filtro vuelve indistinguible al hook correcto del que
re-adjunta la colección. Es la misma forma de los tres tests vacuos que este repo ya midió.

**M2 mata 2 y no mata el end-to-end del sidebar, y eso es correcto:** `["conversations", "me"]`
sigue siendo prefijo de la lista por persona. Lo que rompe es la cobertura de
`["conversations", "collection", ...]`, que es exactamente la propiedad que la clave ancha existe
para garantizar.

### Un flake real que la ronda de mutación encontró, y se arregló

`test_sidebar_renders_the_person_scoped_history_not_the_active_project_list` moría en **las tres
primeras** corridas mutadas y pasaba en aislamiento. No era el mutante: `findBy*`/`waitFor` usan
1000 ms por defecto, y ese archivo maneja hooks de query REALES, así que bajo la carga de 25
archivos en paralelo el timeout se agotaba. Se subió a 5000 ms explícitos y M3 pasó a matar
**exactamente 1** test en vez de 2. **Un test cuyo veredicto depende de la carga de la máquina no es
señal**, y confundirlo con un mutante habría atribuido mal las tres rondas.

### Lo que NO se tocó, a propósito

- `useProjects`, `projectStore`, `ProjectSelector`, `ProjectTitleClient` — son de **colección**, no
  de proyecto personal. Su shape `{id, name}` es idéntico, así que repuntarlos compila limpio y deja
  la pantalla de fuentes ofreciendo destinos que dan 403 al subir.
- La sección de proyectos del sidebar — es PR4.
- La etiqueta de área por fila — el contrato del listado no la transporta
  (`sidebar-area-label-requires-a-contract-that-today-does-not-exist`).
- `project-selector-populado-desde-claims` — Clase B, PR6a.
---

## Fase 4f — lo que quedo ESPECIFICADO y SIN IMPLEMENTAR

Esta seccion existe porque el orden del SDD es spec-antes-que-codigo, y cuando un ciclo se corta al
medio **el spec queda afirmando cosas que el codigo todavia no hace**. No es deuda oculta: es deuda
declarada, y este es su lugar.

### El contrato de la etiqueta de area — delta `ac6ee61` — CERRADO (B2)

El delta reescribio `sidebar-area-label-requires-a-contract-that-today-does-not-exist` como
`sidebar-area-label-se-lee-de-la-fila-y-general-no-se-resuelve`, el contrato que **si** existe: la
proyeccion lleva `scope_kind`, `area_id` y `area_name` resuelto server-side con `LEFT JOIN areas`.

**B2 implemento el contrato de punta a punta.** Backend: `ConversationSummary` (puerto) y
`ConversationSummaryOut` (schema HTTP) crecieron de cinco a ocho campos;
`_LIST_CONVERSATIONS_SQL`/`_RENAME_CONVERSATION_SQL` ganaron `LEFT JOIN areas`. Frontend:
`Conversation` (types/api.ts) lleva los tres campos como REQUERIDOS (nunca opcionales);
`ConversationListItem` renderiza la etiqueta (`General` literal o `area_name`) como HERMANA del
`Link`, nunca anidada — así el nombre accesible/`textContent` del link no cambia y las decenas de
asserts `getByRole("link", { name: title })` existentes en el repo siguen intactos.

Lo que quedaba declarado como riesgo, verificado al cerrar:

- **El `JOIN` es `LEFT`, pinneado por texto** (`test_list_conversations_sql_counts_with_correlated_subquery_not_group_by`
  ahora también afirma `"left join areas" in normalized` y `"inner join" not in normalized`) y por
  comportamiento (`test_list_projection_keeps_general_conversations_with_a_null_area_name` cuenta
  filas: con `INNER` la fila General desaparecería en vez de solo perder la etiqueta).
- **`area_name` es `string | null` y NUNCA opcional**, en las tres capas (puerto, schema Pydantic,
  tipo TS) — mismo criterio que `project_id`.
- **`Todas` queda prohibido explicitamente y verificado**
  (`test_conversation_list_item_labels_general_scope_as_general_not_todas`).
- **El riesgo de dos consultas NO se materializó.** `GET /projects/{project_id}/conversations` ya
  había sido RETIRADO por A3 antes de este cluster (`_list_conversations` en
  `api/routers/conversations.py` es explícitamente "ONE route calls it, and there is only one on
  purpose") — no hay una segunda ruta que pudiera divergir del `LEFT JOIN`.

**Nota de correccion, resuelta.** La marca previa de `4e.7`
(`test_conversation_list_item_renders_no_area_label_without_contract_support`) como cita colgada era
prematura porque el contrato aún no existía. Ahora sí existe: B2 RETIRÓ ese test (afirmaba la
ausencia de una etiqueta que el código ahora produce) y lo reemplazó por
`test_conversation_list_item_renders_its_own_area_label_now_that_the_contract_exists`, que pinnea el
comportamiento correcto — la fila muestra su propia `area_name`, nunca derivada del proyecto activo.
Un segundo test con el mismo defecto de clase, no citado en el delta original, apareció durante el
apply: `project detail renders no area label on any row` (`project-detail-page.test.tsx`), también
retirado y repuntado a `project detail shows each row's own area label, General for both fixture
rows`.

### Deuda de spec que quedo declarada y sin resolver

- **El `MODIFIED` de `tipos-ts-espejan-contrato-backend-frozen` es PARCIAL.** Al archivar reemplaza
  el requirement entero y se lleva puestos los espejos de `QueryRequest`, `QueryResponse`,
  `CreateSourceRequest` y `ProblemDetail`, mas el MUST del test de drift. No se reescribio porque la
  forma nueva de `QueryRequest` la fija la unidad 3.5 y adivinarla seria inventar.
- **`empty_corpus_cause` y `classify_collection.py` no tienen requirement.** Necesitan un delta en
  `level-access-grants`.
- **La contradiccion de `silentRenew`** en `openspec/specs/frontend-auth/spec.md` sigue viva, con
  tres referencias que contradicen a `un-401-termina-la-sesion-en-vez-de-intentar-recuperarla`.
  Ningun delta la autoriza; es anterior a este ciclo.
- **FALTA EL GATE DE UI DEL ALTA DE FUENTES, y es un MUST que hoy cumple solo codigo muerto.**
  Encontrado en el lote 7 auditando por que el E2E `viewer_accede_sources_page_pero_no_ve_form`
  era un no-op. Cuando PR6 cambio el punto de entrada de `CreateSourceModal` a
  `NewAreaSourceModal`, el gate quedo DEBAJO del componente que se dejo de montar:
  `CreateSourceForm.tsx:272` sigue llamando `useCan("gestionar_fuentes_propias")` --por eso sus
  unit tests estan verdes-- pero no lo monta nadie. El control vivo, el boton "+ Nueva fuente" de
  `SourcesFilterBar.tsx:124`, se renderiza incondicionalmente. El requirement
  `alta-de-fuente-gateada-por-permiso-nombrado` (`specs/sources-management/spec.md:25`) exige el
  gate y dice explicito que MUST NOT bastar con deshabilitarlo.
  **No es un agujero de seguridad**: el backend exige el permiso en `POST /sources`
  (`api/routers/sources.py:142`, `:634`). El sintoma es de UX y de contrato: el usuario sin
  permiso ve el boton, llena el formulario y recien ahi recibe 403.
  **Diferido a proposito (decision del usuario, 2026-09-07)**: es un cambio de permisos, o sea
  carril Grande con 4R completo sin importar el tamano del diff, y el modulo de ingesta de Google
  Drive va a tocar este mismo flujo. Va con un segundo bloqueo independiente:
  `tests/e2e/helpers/auth.ts` mockea el JWT por ROL y no mockea el `GET /me` que resuelve
  permisos nombrados, asi que el E2E verificaria un eje retirado aunque el gate existiera. Los
  dos se levantan juntos o ninguno.
