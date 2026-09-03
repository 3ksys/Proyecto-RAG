# Apply Progress: areas-niveles-proyectos-mvp1

**Modo:** Strict TDD · **Carril:** Grande · **Artifact store:** hybrid
**Rama:** `feat/areas-niveles-proyectos-mvp1-pr1` · **Chain strategy:** stacked a `dev`
**Estado:** 5/35 unidades. **PR1 (1.1–1.5) COMPLETO.** PR2a no empezado.

---

## Lote #1 — PR1, unidades 1.1 a 1.5 (2026-09-03)

### Commits

| SHA | Unidades | Alcance |
|---|---|---|
| `65245f8` | 1.1 + 1.2 + 1.3 + 1.4 | Migración 1, renombre de identificadores de BD, reapuntado de los 6 tests RLS, verificación por ejecución del rename |
| (siguiente) | 1.5 | Deltas de spec + los dos renombres de test que los deltas exigían |

**Por qué 1.1–1.4 van en UN commit y no en cuatro.** Dropear `project_roles` y renombrar la tabla
rompen —en el mismo instante— la migración, el código que la consulta y los 27 módulos de test que
la siembran. Partirlo deja la suite roja entre dos commits, que es exactamente el estado en el que
un test rojo "por diseño" se vuelve indistinguible de uno roto de verdad (el mismo argumento de la
Decisión 4). Los tests de 1.3 y 1.4 van con el comportamiento que verifican, como pide
`work-unit-commits`.

---

## TDD Cycle Evidence

| Unidad | RED (test primero) | GREEN | REFACTOR |
|---|---|---|---|
| 1.1 | `test_tables_exist_after_migration` reescrito + `test_legacy_project_tables_are_gone` nuevo → **6 failed, 15 errors, 4 passed** (el fixture `seeded` explota porque `collections` no existe) | Migración `a4b5c6d7e8f9` → **25 passed** | Renames de constraint/índice/policy extraídos a `_CONSTRAINT_RENAMES` |
| 1.2 | mismo ciclo RED de 1.1 (el fixture no puede sembrar sin la tabla nueva) | 4 sentencias SQL de `src/` + 12 de `conversation_repository.py` + 47 sitios de test → **1460 unit + 398 integración passed** | Docstring del módulo reescrito: el nombre Python que sobrevive queda declarado con su fecha de vencimiento |
| 1.3 | los 2 CRITICAL y los 4 restantes reapuntados a `role_grants` → **ERROR** (tabla `collections` inexistente en el RED) | **25 passed**, sin skips | `_INSERT_COLLECTION_GRANT_SQL` escrito UNA vez; `_insert_grant_rolled_back` como control positivo compartido |
| 1.4 | ver "Mutación" abajo: el RED formal se sustituye por dos mutantes, que es la prueba más fuerte | **4 passed** | — |
| 1.5 | `grep` de las 44 citas de test de los dos deltas contra el código | 0 colgadas para PR1 | — |

**RED literal de 1.1/1.2/1.3** (`KB_REQUIRE_INTEGRATION=1 uv run pytest
tests/integration/test_rls_multitenancy.py --no-cov -q`):
`6 failed, 4 passed, 15 errors in 90.75s` — exit 1, **cero skips**.

**GREEN literal**: `25 passed, 2 warnings in 24.22s` — exit 0, cero skips.

---

## Work Unit Evidence

| Evidencia | Valor |
|---|---|
| **Test dirigido** | `KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_rls_multitenancy.py --no-cov -q -p no:randomly` → exit 0, `25 passed`. Suite dirigida completa: **1460 unit** (menos los dos `*_memory_ceiling.py`, que se pagan en gates) + **398 integración** en 6 lotes, todos exit 0 |
| **Harness runtime** | `alembic upgrade head` contra testcontainer `pgvector/pgvector:pg16` en cada módulo de integración. Además **ida y vuelta**: `test_conversation_migration_downgrade_removes_everything_and_upgrade_restores` corre `alembic downgrade e6f7a8b9c0d1` y `upgrade head`, así que el `downgrade()` de esta migración se ejecutó de verdad, no se declaró |
| **Gates estáticos** | `ruff format --check .` → 346 formateados; `ruff check .` → All checks passed; `uv run mypy src` (comando **verbatim** de `.gitlab/ci/lint.yml:21`) → 0 issues en 161 archivos; `uv run lint-imports` → 3 contratos, 0 rotos |
| **Rollback** | Un archivo de versión Alembic + `git revert 65245f8`. Sin cambio de comportamiento observable: ninguna ruta HTTP, ningún payload y ningún código de estado cambian |

**Docker verificado por daemon, no por puertos**: `docker version --format '{{.Server.Version}}'`
→ `28.1.1`. Todas las corridas con `KB_REQUIRE_INTEGRATION=1`, así que **un salteo habría sido un
fallo**. No hubo ninguno: los totales reportados son todos `passed`, sin `skipped`.

**Guards transversales del frontend** (`token-ledger`, `text-field`, contraste, `no-light-mode`,
`no-viewport-height-in-app-shell-pages`): **no corridos, y la razón es que no aplican** — este lote
no toca un solo archivo de `apps/frontend/`. Se declara en vez de omitirse en silencio.

---

## Ronda de mutación — unidad 1.4

Corrida contra el código que se embarca. Backup re-tomado inmediatamente antes
(`md5 70f1bb8a0efb04a172233182f3b6b17e`), verificado por hash **antes de mutar y después de
revertir**, y revertido con `cp`, nunca con `git checkout --`.

| Mutante | Qué se degradó | Resultado |
|---|---|---|
| M1 | La FK compuesta de `chunks` recreada como FK **simple** sobre `project_id` | **MUERTO** — `AssertionError: chunks's FK must stay COMPOSITE with org_id on both sides` |
| M2 | El loop de `ALTER TABLE ... RENAME CONSTRAINT` salteado | **MUERTO** — `constraints on collections still named after the old table: {'projects_pkey', 'projects_org_id_fkey', 'projects_area_id_org_id_fkey', 'projects_id_org_id_key'}` |

Los dos mutantes atacan afirmaciones distintas del mismo test, y cada uno mata una sola: la
aserción de FKs compuestas y la de nombres stale son independientes, no redundantes.

---

## Lo que se hizo y no estaba pedido — con la razón

1. **Control positivo en los 2 tests CRITICAL, y aserción sobre el NOMBRE de la constraint.** La
   unidad 1.3 solo pedía reapuntarlos; la nota de método de la unidad **2b.3** dice que reapuntar no
   es verificar, pero está escrita para el SEGUNDO reapuntado. `role_grants` tiene un CHECK de
   forma, un CHECK de `scope_type`, un CHECK de `role` y dos índices únicos parciales: hay al menos
   cinco maneras de que un `INSERT` sea rechazado sin tocar el eje de organización, y este repo ya
   midió cinco tests que pasaban por una razón distinta a su nombre. Cuesta ~10 líneas y convierte
   "hubo excepción" en "falló por la FK compuesta que lleva `org_id`".
2. **Delta nuevo de `conversation-persistence`.** La Migración 1 cambia la clave de
   `ix_conversations_owner_activity`, y `openspec/specs/conversation-persistence.md:220-229` la
   exigía con `project_id` adentro. Sin delta habría sido la **séptima** instancia de MUST colgado.
   Detalle importante: **el otro control de la unidad 1.5 no lo habría encontrado** — el grep de
   nombres de test resolvía perfecto, porque el test seguía existiendo mientras su aserción pasaba a
   ser otra.
3. **Un séptimo test reapuntado.** `test_project_area_id_cannot_cross_org` →
   `test_collection_area_id_cannot_cross_org`. El delta de `rls-multitenancy` lo pedía
   (`areas-y-collections-area-id-con-rls`); la tabla de unidades solo hablaba de 6.
4. **La guarda de la tabla hija cubre ahora los dos nombres.**
   `test_conversation_messages_still_has_no_project_id_column` aseveraba la ausencia de `project_id`
   cuando esa palabra significaba "colección". Ahora `conversations` **recupera** un `project_id`
   que significa otra cosa, así que la guarda vieja dejaba `collection_id` libre de aparecer.

---

## Contradicciones con el brief y con el design — traídas, no resueltas en silencio

### C1 — El design se contradice a sí mismo sobre `chunks.project_id` (ALTA)

`design.md:15-18` afirma que `chunks` lleva `project_id` "que el rename convierte en
`collection_id`". **El DDL de Migración 1 (`design.md:127-135`) no lo incluye**, y el de Migración 2
tampoco. Las dos columnas afectadas son `chunks.project_id` y `sources.project_id`.

No es cosmético: la unidad **3.1** escribe `collection_id = ANY(:cids)` contra `chunks`
(`design.md`, tabla de archivos), y esa columna no existe con ese nombre. **PR3 no compila sin
resolver esto.**

Implementé el DDL **literal** del design (sin renombrar `chunks`/`sources`) por tres razones, y la
decisión es del orquestador, no mía:
- el artefacto reconciliado es `tasks.md`, y su unidad 1.1 no lo menciona;
- el design pone `retrieval_adapter.py` explícitamente en **PR3**, no en PR1;
- el brief acota este lote a las unidades 1.1–1.5.

**Recomendación**: pagarlo en PR1 si todavía es barato (la rama está abierta y el mismo escritor
cubre PR1→PR3), o crearlo como primera unidad de PR3. Lo que **no** se puede es descubrirlo cuando
PR3 ya esté en vuelo. Anotado como N1 en `tasks.md`.

### C2 — Dos MUSTs quedan stale a propósito, con destino asignado (MEDIA)

`query-answering:240-241` fija literalmente `SELECT 1 FROM projects ...` y el código ya dice
`collections`. **No escribí el delta**: la unidad 3.5 borra ese paso completo, así que un `MODIFIED`
en PR1 duplicaría ~60 líneas de MUST para cambiar un identificador y PR3 tendría que modificar el
mismo bloque otra vez — dos deltas compitiendo sobre el mismo requirement es como se produce un
delta parcial, que "es peor que ninguno". Igual con `api-endpoints:211,234,327` y
`guc-runtime-wiring:20`, cuyos escenarios siguen siendo **verdaderos** (lo stale es el
identificador, no la propiedad). Anotados como N2 y N3 en `tasks.md` con su PR de cierre.

Es una decisión discutible y por eso está escrita: si el criterio del repo es que ningún MUST puede
estar stale ni un commit, hay que escribir los dos deltas ahora y aceptar el conflicto con PR3.

### C3 — El identificador Python `project_id` sobrevive significando "colección" (MEDIA)

Renombré la **columna** (`conversations.collection_id`) y los binds, no el parámetro Python: es el
valor del segmento HTTP `/projects/{project_id}`, cuyo renombre es la Decisión 5, todavía abierta.
Renombrar solo la mitad dejaría dos significados vivos de `project_id` dentro del mismo módulo, que
es peor que uno stale. Está documentado en el docstring de `conversation_repository.py` con su fecha
de vencimiento (PR4, cuando exista la tabla `projects` real). Un rename completo hoy tocaría ~350
sitios y arrastraría `claims.project_ids`, el GUC `app.current_project_ids`, `chunks`, `sources` y
`MeResponse.project_ids` — que el design asigna a PR2b y PR3.

### C4 — Un test retirado sin reemplazo (BAJA, documentada)

`test_persisted_role_none_grants_no_access` aseveraba que el CHECK de `project_roles.role` acepta
`'none'`. `role_grants` nunca admitió ese literal (`20260824_0002:226-227`), así que **no hay fila a
la que reapuntarlo**: lo que desaparece es el sujeto de la aserción. Verifiqué por grep que ningún
requirement vivo lo cita. La razón quedó escrita en el propio archivo de test y en el delta.

### C5 — Higiene del árbol antes de `review-start` (BAJA, acción del orquestador)

`.claude/settings.local.json` está modificado y **no pertenece a este cambio**. No lo commiteé. La
mitad trackeada del target de `review-start` se llena con cualquier archivo modificado, así que hay
que commitearlo aparte o guardarlo antes de arrancar el review. Ya pasó cuatro veces en este repo.

---

## Grep de citas de test (unidad 1.5)

44 citas únicas en los dos deltas de PR1. **30 resuelven** como función. **2 son nombres de archivo**
(`test_rls_multitenancy`, `test_areas_provisioning`) — clasificados antes de contarlos, que es el
falso positivo que el propio control tiene. **12 no resuelven**, y ninguna es deuda:

- **7 son nombres VIEJOS citados solo en prosa de procedencia** ("reapuntado desde X"):
  `test_project_roles_table_schema`, `test_rls_project_roles_filtered_by_org`,
  `test_project_roles_cross_tenant_project_id_rejected`,
  `test_project_roles_org_a_user_cross_org_project_rejected`, `test_project_area_id_cannot_cross_org`,
  `test_persisted_role_none_grants_no_access`,
  `test_conversations_activity_index_covers_org_owner_project_updated_at`. Que NO resuelvan es la
  evidencia de que el reapuntado se hizo.
- **1 más**: `test_rls_projects_filtered_by_org_id`, misma categoría.
- **4 pertenecen a PRs posteriores** y están rotuladas "a crear" en su delta:
  `test_new_mvp1_tables_have_rls_enabled_and_forced`, `test_new_mvp1_tables_fail_closed_without_guc`,
  `test_new_mvp1_foreign_keys_are_composite_with_org_id` (PR2a, unidad 2a.1) y
  `test_role_grants_has_no_role_column` (PR2b, unidad 2b.4).

`grep -rn "project_roles\|ProjectRole" apps/` fuera de las migraciones históricas: solo comentarios
que explican el retiro, más la aserción deliberada de `test_legacy_project_tables_are_gone`. Cero
código vivo.

---

## Archivos tocados

| Archivo | Acción | Qué |
|---|---|---|
| `.../postgres/versions/20260903_0001_a4b5c6d7e8f9_rename_projects_to_collections.py` | Crear | Migración 1 completa, con contrato de rollback declarado |
| `.../domain/entities/project_role.py` | Borrar | ADR-040 dec. 1: sin consumidor de producción |
| `.../domain/entities/__init__.py`, `user.py`, `conversation.py` | Modificar | Exports y docstrings que nombraban el modelo retirado o el índice viejo |
| `.../api/routers/conversations.py`, `projects.py`, `query.py` | Modificar | Las 3 sentencias que nombran la tabla renombrada |
| `.../persistence/postgres/identity_adapter.py` | Modificar | La 4ª sentencia |
| `.../persistence/postgres/conversation_repository.py` | Modificar | 12 sitios de SQL/bind + docstring del módulo con la deuda de nombre declarada |
| `.../ports/conversation_repository_port.py` | Modificar | Docstring del índice |
| 28 módulos de `apps/backend/tests/` | Modificar | 41 `INSERT INTO projects` + 7 sentencias de `conversations` + los 7 tests reapuntados + 2 tests nuevos |
| `openspec/changes/.../specs/conversation-persistence/spec.md` | Crear | Delta que el plan no contemplaba |
| `openspec/changes/.../specs/rls-multitenancy/spec.md` | Modificar | Controles de los CRITICAL, el 7º reapuntado, el retiro documentado, la fila stale del encabezado |
| `openspec/changes/.../tasks.md` | Modificar | Unidades 1.1–1.5 en `[x]`, Decisión 0.4 cerrada, sección "Deuda de nombres" |

---

## Unidades restantes

- [ ] 0.2 Decisión 5 (ruta `/projects/{id}/sources`) — bloquea PR4
- [ ] 0.3 Decisión 2, al cliente
- [ ] 0.5 Verificar por ejecución que no hay datos productivos
- [ ] **N1: resolver el rename de `chunks.project_id` / `sources.project_id` — bloquea PR3**
- [ ] 2a.1 – 2a.6 (PR2a)
- [ ] 2b.1 – 2b.6 (PR2b) · 3.1 – 3.6 (PR3) · 4.x, 5.x, 6a–6d
- [ ] 7.1 – 7.4 Gates de PR1: **la suite completa una sola vez todavía NO se corrió** (dentro de
      apply solo va el set dirigido). Falta también la mutación final de las tres fronteras de
      seguridad, que corresponde a PR3.

## PR boundary

- Modo: **stacked PR slice**, PR1 de 10, target `dev`.
- Empieza en: `6a5093e` (planificación completa del cambio).
- Termina en: rename mergeable, suite verde, sin cambio de comportamiento observable.
- Presupuesto de review: ~757 adiciones + ~306 borrados en el commit de 1.1–1.4, más el commit de
  1.5. Por encima de las 400 líneas, **cubierto por la chain strategy stacked ya acordada**: PR1 es
  la rebanada más chica que deja la suite verde, porque el rename de la tabla y la actualización de
  sus 47 llamadores no se pueden separar sin dejar commits rojos.
- Lente sugerida por el plan: **1, mecánica**. Coincido, con una salvedad: el diff toca los 2 tests
  CRITICAL de aislamiento cross-tenant, así que la lente que corresponde es `review-risk` y no
  `review-readability`.
