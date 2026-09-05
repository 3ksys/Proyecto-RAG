# Apply Progress: areas-niveles-proyectos-mvp1

**Modo:** Strict TDD · **Carril:** Grande · **Artifact store:** hybrid
**Rama:** `feat/areas-niveles-proyectos-mvp1-pr2a` (PR1 mergeado abajo) · **Chain strategy:** stacked a `dev`
**Estado:** 11/35 unidades. **PR1 (1.1–1.5) y PR2a (2a.1–2a.6) COMPLETOS**, más la transacción de corrección de los 4 CRITICAL del 4R (C1–C4, sección al final). PR2b no empezado — salvo la parte de 2b.5 que migra el gate de `authStore`, adelantada en C1 porque un PR no puede romper el login al mergearse solo.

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


---

# Lote #2 — PR2a, unidades 2a.1 a 2a.6 (2026-09-03)

**Rama:** `feat/areas-niveles-proyectos-mvp1-pr2a` · **Estado tras el lote:** 11/35 unidades.
**PR1 (1.1–1.5) y PR2a (2a.1–2a.6) COMPLETOS.** PR2b no empezado.

## Commits

| SHA | Unidades | Alcance |
|---|---|---|
| `fc9b719` | — (hallazgo de PR1) | `seed_tenant.py` insertaba en `projects`, tabla que la Migración 1 renombró |
| `1d72165` | 2a.1 + 2a.2 | Migración 2 + catálogo de sensibilidades y `permission_key` |
| `53a26e5` | 2a.3 | `access_resolution.py`: resolver único, puro, unión sin jerarquía |
| `6998c78` | 2a.4 + 2a.6 | `MeResponse` nuevo **y** cierre del fail-open del self-service |
| `42da5f1` | 2a.5 | Semilla de la matriz: 85 celdas concedidas, idempotente |

**Por qué 2a.4 y 2a.6 van en UN commit.** Comparten el adapter, el puerto, el middleware y el
MISMO archivo de tests (`test_identity_provisioning.py`). Separarlas exigiría partir ese archivo
por hunks entre dos commits, y un test que queda sin su código es exactamente el commit rojo que
la Decisión 4 existe para evitar.

**Advertencia honesta sobre los commits intermedios.** Cada commit es autónomo por contenido, pero
la suite se ejecutó contra el **árbol final**, no contra cada commit por separado: verificar cinco
puntos intermedios cuesta cinco corridas de integración (~6 min cada una) y el valor es un
`git bisect` limpio, no la corrección del entregable. Se declara en vez de dejarlo implícito.

---

## TDD Cycle Evidence

| Unidad | RED (test primero) | GREEN | REFACTOR |
|---|---|---|---|
| 2a.2 | `test_access_catalog.py` → **1 error de colección** (`No module named ...value_objects.access`) | `access.py` → **4 passed** | Se agregó `SENSITIVITY_BY_MATRIX_CODE` al catálogo en vez de dejar la traducción P/R/C dentro de la semilla: el sentido de las abreviaturas es del dominio, no de un script |
| 2a.1 | `test_mvp1_access_model.py` → **6 failed, 1 passed** (`relation "area_levels" does not exist`). El único que pasaba lo hacía por vacuidad — ver abajo | Migración `b5c6d7e8f9a0` → **7 passed**, luego **10 passed** con los 3 tests agregados | `_harden(table)` recorre la lista de tablas una vez: olvidarle la política a una tabla nueva exige dos omisiones, no una |
| 2a.3 | `test_access_resolution.py` → **1 error de colección** | `access_resolution.py` → **10 passed**, luego **12** | Se retiró el parámetro `is_admin` de `resolve_platform_permissions`: un parámetro que la función ignora es una invitación a que alguien lo lea mañana |
| 2a.4 | 3 tests de `/me` → **3 failed** (`KeyError: 'area_access'`) | `AccessProfile` + adapter + router → **3 passed** | `AccessProfile` como UN objeto y no cinco campos sueltos en `ResolvedIdentity`: los cinco se calculan del mismo recorrido |
| 2a.5 | `test_access_matrix_seed.py` → **1 error de colección** | loader + `seed_statements` → **6 passed** | Los ids se derivan con `uuid5` en vez de aleatorios: es lo que vuelve idempotente la re-ejecución, y tiene su propio test |
| 2a.6 | 3 tests invertidos → **3 failed** (`assert 'viewer' is None`, `assert <cid> not in (<cid>,)`, `assert 1 == 0`) | INSERT del grant retirado → **41 passed** en el módulo | El bloque de comentario reemplaza a la constante SQL borrada: sin él, un lector futuro no encuentra rastro del default y lo reintroduce como "falta el grant inicial" |
| bootstrap | 2 tests nuevos → **2 failed** (`assert False is True`) | `UPDATE users SET is_admin` → **4 passed** | El UPDATE va fuera del INSERT: la rama "el usuario ya existía" es donde están todos los entornos ya bootstrapeados |

**Un RED que pasaba por vacuidad, y cómo se detectó.**
`test_new_mvp1_foreign_keys_are_composite_with_org_id` fue el único test del módulo 2a.1 que pasó
en el RED. La razón: las FKs viejas de `conversations` ya son compuestas, así que el bucle no
tenía nada que reprobar. Se agregó `assert set(_NEW_TENANT_TABLES) <= sources` y volvió a rojo.
Es la misma familia que los tres tests vacuos que este repo ya midió: **la aserción pasaba con la
implementación correcta Y con la ausente**.

---

## Work Unit Evidence

| Evidencia | Valor |
|---|---|
| **Test dirigido** | Unit completa menos los dos `*_memory_ceiling.py`: **1472 passed**, exit 0, 164 s. Integración completa en 2 lotes: **216 passed** (lote 1) + **296 passed, 1 skipped** (lote 2), exit 0 |
| **Harness runtime** | `alembic upgrade head` sobre testcontainer `pgvector/pgvector:pg16` en cada módulo. Además **ida y vuelta**: `test_mvp1_migration_downgrade_removes_everything_and_upgrade_restores` corre `alembic downgrade a4b5c6d7e8f9` y `upgrade head`, así que el `downgrade()` de esta migración se ejecutó de verdad. `GET /me` contra la app real con el adapter real (sin el resolver passthrough de `conftest`) |
| **Gates estáticos** | `ruff format --check .` → 355 formateados; `ruff check .` → All checks passed; `uv run mypy src` (verbatim de `.gitlab/ci/lint.yml:21`) → 0 issues en 165 archivos; `uv run lint-imports` → 3 contratos, 0 rotos |
| **Rollback** | Cinco commits independientes. El más grande —`6998c78`— revierte solo: `role_grants` sigue existiendo y el grant vuelve a escribirse. La migración es un archivo de versión con `downgrade()` ejecutado |

**Docker verificado por daemon, no por puertos**: `docker version --format '{{.Server.Version}}'`
→ `28.1.1`. Todas las corridas con `KB_REQUIRE_INTEGRATION=1`, así que un salteo habría sido un
fallo.

**El único `skipped` de la corrida está declarado y es preexistente**:
`observability/test_e2e_auto_instrumentation.py:495` — *"OpenSearch has no OTel auto-instrumentor
on PyPI"*. Es un `skip` incondicional por una librería que no existe, no un auto-salteo por falta
de daemon. No lo introduce este lote.

**Guards transversales del frontend** (`token-ledger`, `text-field`, contraste, `no-light-mode`,
`no-viewport-height-in-app-shell-pages`): **no corridos, y la razón es que no aplican** — este
lote no toca un solo archivo de `apps/frontend/`. Se declara en vez de omitirse en silencio.

**Mutación**: no corrida en este lote. La regla del repo la fija **al final, contra el código que
se embarca**, y las tres fronteras que `7.3` nombra (`ANY(:cids)`, `terms` de OpenSearch, el
mínimo de Admin en el resolver) todavía no están todas escritas — las dos primeras son PR3. El
mínimo de Admin sí lo está y es candidato de la ronda de gates de este PR.

---

## Correcciones al DDL del design — traídas, no aplicadas en silencio

### M1 — `users_subject_shape` del design es imposible de satisfacer (ALTA)

`design.md` escribe `CHECK (is_admin <> (level_id IS NOT NULL))`. Ese predicado es **falso** para
un usuario sin sujeto (`is_admin=false`, `level_id NULL` → `false <> false`), y eso rompe dos
cosas a la vez:

1. **La migración misma.** `ADD CONSTRAINT` valida contra TODA fila existente de `users`, y todas
   entran sin sujeto. La migración habría fallado en cualquier base con un usuario.
2. **El requisito de seguridad de esta misma entrega.** El delta de `identity-provisioning` exige
   que un usuario auto-aprovisionado quede *"sin Área, sin Nivel y sin marca de administrador"*.
   Con el CHECK del design ese estado es **inexpresable**, o sea que el fail-open **no se podría
   cerrar**.

Lo que §3 exige es que los tipos de sujeto sean mutuamente **excluyentes**, no que todo usuario
tenga uno — y UC-R1 asigna el sujeto DESPUÉS de crear la fila. Implementado:
`CHECK (NOT (is_admin AND level_id IS NOT NULL))`, con `test_a_user_without_subject_is_allowed_but_admin_with_level_is_not`
cubriendo las dos direcciones.

### M2 — `DEFAULT 'area'` rompe la creación de conversaciones (ALTA, medida)

Con `scope_kind text NOT NULL DEFAULT 'area'` y `conversations_scope_shape` exigiendo
`area_id NOT NULL`, **todo INSERT que no nombre las dos columnas nuevas es rechazado**. Ese es el
único camino de creación que existe hoy, tanto en producción (`conversation_repository.py`) como
en los tests. **Medido: 56 tests de integración en rojo** con
`violates check constraint "conversations_scope_shape"`. El código que puebla el scope es la
unidad **3.5**, en PR3.

`DEFAULT 'general'` además es la dirección segura de forma permanente, no solo transitoria: una
conversación cuyo scope nadie declaró no debería reclamar en silencio un área que no tiene. En
General el conjunto puede ser vacío y eso degrada a 0 chunks sin error.

### M3 — `conversations.area_id` sin FK (MEDIA, aditiva)

El design agrega la columna sin clave foránea. Una `area_id` sin FK compuesta puede nombrar un
área de OTRA organización — el vector cross-tenant exacto que los 2 tests CRITICAL cubren para
`role_grants`. Se agregó `FOREIGN KEY (area_id, org_id) REFERENCES areas (id, org_id)`. No
contradice al design, lo completa.

Menores de la misma familia: `subareas` gana `UNIQUE (id, org_id)` porque Postgres lo exige para
que `users.subarea_id` pueda ser FK compuesta, y esa FK también se agrega.

### M4 — `_TENANT_TABLES` no es un lugar donde dar de alta nada (BAJA)

`design.md` pide "alta en `_TENANT_TABLES` (`20260603_0001:186,198`)". Esa constante es **local a
la primera migración** y es historia inmutable: no se puede editar retroactivamente. Se siguió el
precedente vigente (`20260824_0003`), que hace `ENABLE`+`FORCE`+policy+`GRANT` por tabla en su
propia migración, y el test recorre la lista de las 4 tablas nuevas.

---

## Lo que quedó abierto, con destino

| # | Qué | Por qué no acá | Cierra en |
|---|---|---|---|
| **N1** | El rename de `chunks.project_id` / `sources.project_id`. **Sigue bloqueando PR3** | Heredado de PR1, sin cambios | **Decisión antes de PR3** |
| **N4** | El bootstrap CLI sigue creando el grant `('org', NULL, 'org_admin')`, y su test conserva el nombre viejo en vez del `..._without_area_or_level` que pide el delta | `role_grants` es todavía la autoridad de los 13 endpoints con `require()`. Sacarlo hoy deja al primer administrador sin acceso, a cambio de nada. **El nombre viejo sigue siendo VERDADERO**; renombrarlo ahora sería un nombre que miente en la otra dirección | **PR2b**, con el commit que migra los 13 endpoints |
| **N5** | Los 5 permisos de plataforma de cada Nivel se siembran en CERO, aunque el spec pide "una configuración default pre-cargada" | La matriz —única fuente que entregó el cliente— no trae ese eje. Elegir cuáles vienen tildados es conceder capacidades que nadie pidió, que es el modo de falla que el resto de este cambio cierra. Cero es fail-closed y reversible | **Decisión del cliente**, junto a la 0.3 |
| **N6** | `permission_resolution.py` (most-specific-wins) convive con `access_resolution.py` (unión) | El eje viejo sigue vivo hasta PR2b. Las dos suites coexisten a propósito y ninguna contradice a la otra: describen ejes distintos | **PR2b, unidad 2b.4** |

---

## Grep de citas de test (control barato, corrido)

94 citas únicas en los 5 deltas del cambio. **60 resuelven**, 2 son nombres de archivo, y las
**32** que no resuelven se clasifican así, ninguna es deuda:

- **6 son nombres VIEJOS citados solo como procedencia** (`..._with_self_service_grant`,
  `test_self_service_viewer_sees_collections_created_after_provisioning`,
  `test_conversations_activity_index_covers_org_owner_project_updated_at`,
  `test_project_area_id_cannot_cross_org`, `test_rls_project_roles_filtered_by_org`,
  `test_rls_projects_filtered_by_org_id`). Que NO resuelvan es la evidencia de que el reapuntado
  se hizo.
- **25 pertenecen a PR2b, PR3 o PR4** y están rotuladas "a crear": todas las de
  `areas-folders-levels` (necesitan los routers `areas.py`/`levels.py`, que el design pone en
  PR2b), las de administración de `level-access-grants` (necesitan el endpoint de permisos), y
  `test_unchecking_admin_sensitivity_changes_retrieved_chunks` (necesita el filtro de PR3).
- **1 es la divergencia N4**, declarada arriba.

**El control tiene un modo de falla que casi me atrapa.** La primera corrida reportó **91 de 94 sin
resolver** — un número absurdo que, de haberlo escrito en el informe, habría declarado una deuda
inexistente. La causa: llamé a `grep` por `subprocess` sin shell y el binario no resolvió, así que
el conjunto "nombres en el código" quedó **vacío** y todo pareció colgado. Un conjunto vacío
produce un resultado que se ve exactamente igual que un hallazgo. La defensa es una línea:
`assert len(have) > 500` antes de comparar.

---

## Archivos tocados

| Archivo | Acción | Qué |
|---|---|---|
| `.../postgres/versions/20260903_0002_b5c6d7e8f9a0_mvp1_access_model.py` | Crear | Migración 2, con las tres correcciones al DDL documentadas en su docstring |
| `.../domain/value_objects/access.py` | Crear | Los 3 literales + los 11 `permission_key` + el mínimo de Admin |
| `.../application/services/access_resolution.py` | Crear | Resolver único, puro |
| `.../application/services/access_matrix.py` | Crear | Loader puro de la matriz + emisor de sentencias de semilla |
| `.../ports/identity_port.py` | Modificar | `AccessProfile`/`AreaAccess`/`LevelRef` + `ResolvedIdentity.access` |
| `.../persistence/postgres/identity_adapter.py` | Modificar | 5 consultas nuevas + `_access_profile`; retiro del INSERT del grant por default |
| `.../api/middleware/auth.py` | Modificar | `request.state.identity_access` + `get_current_access_profile` |
| `.../api/routers/identity.py` | Modificar | `MeResponse` con los 5 campos nuevos; los viejos sobreviven hasta PR2b |
| `scripts/seed_access_matrix.py` | Crear | CLI idempotente de configuración inicial |
| `scripts/bootstrap_admin.py` | Modificar | Marca `is_admin`; el grant sobrevive hasta PR2b |
| `scripts/seed_tenant.py` | Modificar | Fix: insertaba en `projects` |
| `tests/unit/test_access_catalog.py`, `tests/unit/services/test_access_resolution.py` | Crear | 4 + 12 tests |
| `tests/integration/test_mvp1_access_model.py`, `test_access_matrix_seed.py` | Crear | 10 + 6 tests |
| `tests/integration/test_identity_provisioning.py` | Modificar | 3 tests de `/me` nuevos, 2 invertidos y renombrados, 2 modificados |
| `tests/integration/test_bootstrap_admin_cli.py` | Modificar | 2 tests nuevos del sujeto Admin |
| `tests/integration/test_conversations_migration.py` | Modificar | El guard de columnas declara `scope_kind` y `area_id` con su procedencia |
| `openspec/changes/.../specs/conversation-persistence/spec.md` | Modificar | 3 escenarios del eje de scope, incluida la razón del default |
| `openspec/config.yaml` | Modificar | La línea que afirmaba el default `org`/`viewer` |
| `openspec/changes/.../tasks.md` | Modificar | 2a.1–2a.6 en `[x]`, las 3 correcciones al DDL, N4–N6 y el gotcha de encoding |

## PR boundary

- Modo: **stacked PR slice**, PR2a de 10, target `dev` (rama `feat/...-pr2a`, encima de la de PR1).
- Empieza en: `0fa3987` (cierre de PR1).
- Termina en: modelo de acceso completo y **fail-open cerrado**, sin cambio de comportamiento para
  un usuario que ya tiene grants.
- Presupuesto de review, **medido** (`git diff --numstat 0fa3987..HEAD`): **3.490 adiciones +
  85 borrados = 3.575 líneas** sobre 6 commits. De ellas **1.759 son tests** (49%) y **325 son
  artefactos de `openspec/`** (9%), así que el código de producción a revisar son ~1.490. Muy por
  encima de las 400, **cubierto por la chain strategy stacked ya acordada**.
  Nota de honestidad: mi primera estimación fue "~1.900 + ~90" y estaba **corta por 1,9×**. El
  número de arriba es el medido; la estimación se descarta en vez de conservarse al lado.
- Lente: el plan pide **4R** por ser frontera de auth. Coincido sin salvedad — este PR retira un
  grant por default, agrega el CHECK que decide qué sujetos son expresables y cambia la única
  fuente de permisos del frontend.

---

## Transacción de corrección — los 4 CRITICAL del 4R sobre PR2a (2026-09-03)

**UNA transacción**, cuatro unidades atómicas, un commit por unidad. Alcance cerrado en los cuatro
hallazgos: ningún WARNING, ningún refactor de paso. Docker 28.1.1 arriba, todo corrido con
`KB_REQUIRE_INTEGRATION=1` (cero salteos).

### Diagnóstico: los cuatro estaban bien diagnosticados

Verifiqué los cuatro antes de corregir. **Ninguno era un falso positivo**, y en tres de ellos la
evidencia del hallazgo se reprodujo tal cual: el gate del frontend exige `project_ids` no vacío
(`authStore.ts`) mientras el self-service ya no escribe ningún `role_grants`; el test de la semilla
no tiene ni una aserción que lea el contenido de una fila; y las dos cláusulas de sujeto Admin del
SQL no tenían cobertura — con las dos borradas el archivo entero de identidad queda en
`1 failed, 41 passed`, y el único rojo es el test que este lote agrega.

### Commits

| SHA | Unidad | Alcance |
|---|---|---|
| `0eb9738` | C1 | Gate de `authStore` migrado al eje de Áreas + sujeto Admin; causa renombrada; copy de los dos locales; delta de `frontend-auth` |
| `228f39b` | C2 | Verificación de CONTENIDO de la semilla (conjunto + literales), con prueba de mutación |
| `0a8eac4` | C3 | Test de integración de la rama de sujeto Admin del SQL de grants |
| `8932a60` | C4 | Instrumentación que distingue las tres causas de cero-acceso |

### C1 — una desviación del brief, con su razón

El brief pedía **migrar** el gate de `project_ids` a `area_access`. Lo implementé como **unión de
los dos ejes más el sujeto Admin**, y la diferencia importa:

| Sujeto | Tiene acceso cuando |
|---|---|
| Admin (`is_admin`) | siempre, con la cuenta `active`. No tiene Área ni Nivel por definición y en el arranque en frío existe ANTES de cualquier configuración de accesos |
| Área+Nivel | `area_access` no vacío — el eje nuevo, que es lo que la asignación de un Admin puebla |
| Eje viejo | `project_ids` no vacío. **Sobrevive hasta PR2b** |

Razón de conservar el tercer disyunto: `role_grants` es todavía la autoridad de los 13 endpoints
con `require()`, y un reemplazo puro habría dejado sin login a cualquier usuario que hoy entra con
un grant explícito y sin Nivel asignado. El mandato del hallazgo era "un PR no puede romper el
login al mergearse solo", y el reemplazo puro lo habría roto para otra población. La unión no es un
agujero: este gate no es una decisión de autorización —el backend sigue siendo la autoridad final
por endpoint— sino la respuesta a "esta persona puede usar la aplicación". El disyunto viejo muere
en 2b.5, y el requirement nuevo lo dice normativamente.

`is_admin` NO pasa por encima de `status`: un Admin inactivo sigue siendo rechazado, con su propio
test.

### TDD Cycle Evidence — transacción de corrección

| Unidad | RED (test primero) | GREEN | REFACTOR |
|---|---|---|---|
| C1 | `3 failed | 35 passed` en `authStore.test.ts` antes de tocar el gate | `113 passed` en los 7 archivos de auth del frontend | Ninguno — el gate es una expresión |
| C2 | El RED es el mutante: con `_level_number` invertido, `2 failed | 6 passed` | `8 passed` en `test_access_matrix_seed.py` | `ruff format` (un reajuste de envoltura) |
| C3 | El RED es el mutante: sin las dos cláusulas, `1 failed | 41 passed` | `4 passed` en los tests de `/me` | Ninguno |
| C4 | `3 failed | 1 passed` en `-k zero_access` antes de instrumentar | `4 passed`; archivo completo `46 passed` | `ruff format` (una envoltura) |

### Evidencia de mutación — la parte que el brief exigía probar

Todas revertidas por `cp` desde backup **re-tomado inmediatamente antes de cada ronda**, con hash
verificado antes de mutar y después de revertir. Nunca `git checkout --`.

| Mutación | Archivo | Resultado |
|---|---|---|
| `hasAnyAccess = hasProjects` (borra los dos disyuntos nuevos) | `authStore.ts` | `2 failed` — los dos tests de sujeto |
| borra solo `hasAreaAccess` | `authStore.ts` | `1 failed` — `..._admits_a_level_subject_...` |
| borra solo `isAdminSubject` | `authStore.ts` | `1 failed` — `..._admits_an_admin_...` |
| `_level_number` → `return 4 - number` | `access_matrix.py` | `2 failed, 6 passed` — mueren los dos tests nuevos, los 6 viejos siguen verdes |
| `"R"`/`"C"` intercambiados | `access.py` | `2 failed, 6 passed` — ídem |
| borra `OR (:is_admin AND subject_kind = 'admin')` de las **dos** consultas | `identity_adapter.py` | `1 failed, 41 passed` — solo el test nuevo |
| incidente `org_not_seeded`: `.error` → `.debug` | `identity_adapter.py` | `1 failed` — `..._unseeded_org_...` |
| incidente `subject_row_invisible`: `.error` → `.debug` | `identity_adapter.py` | `1 failed` — `..._invisible_users_row_...` |
| esperable `no_subject_assigned`: `.debug` → `.warning` | `identity_adapter.py` | `1 failed` — `..._is_not_noisy` |

Las tres últimas son la razón por la que estos tests **no pueden usar `caplog`** (invariante
I-LOG-1): `caplog` instala su propio handler y sortea la configuración real del proceso, así que
sobreviviría justo a la mutación que deja la app muda en producción. Los tests afirman sobre lo que
efectivamente llega al logger raíz tras `configure_logging()`, sin tocar ningún nivel después — y
por eso "el caso esperable NO aparece" es una aserción con contenido y no un silencio trivial.

**Y el script de mutación lleva conteo OK/MISS con `assert`.** Se ganó el lugar en la primera
corrida: el patrón tenía `\n` y el archivo es CRLF, así que matcheó **cero** — un reemplazo que no
matchea se ve exactamente igual que uno exitoso.

### Work Unit Evidence

| Unidad | Test dirigido y resultado exacto | Runtime | Límite de rollback |
|---|---|---|---|
| C1 | `npx vitest run` sobre los 7 archivos de auth → `113 passed`; guards transversales (`token-ledger`, `text-field`, `no-light-mode`, `no-viewport-height`, `no-hardcoded-colors`, `native-control-themed-background`) → `32 passed`; `tsc --noEmit` limpio; `next lint` limpio | N/A — no hay frontera de runtime nueva; el gate se ejercita con `fetch` stubbeado, que es la frontera real | `git revert 0eb9738`: gate, tipos, copy y delta de spec |
| C2 | `KB_REQUIRE_INTEGRATION=1 pytest tests/integration/test_access_matrix_seed.py` → `8 passed` | testcontainer pgvector + Alembic real: la aserción se lee de Postgres, no de un mock | `git revert 228f39b`: solo tests y spec, cero producción |
| C3 | `pytest tests/integration/test_identity_provisioning.py -k me_response` → `4 passed` | `GET /me` contra la app real con el adapter real y el contenedor | `git revert 0a8eac4`: solo tests y spec |
| C4 | `pytest ... -k zero_access` → `4 passed`; archivo completo → `46 passed` | ídem: `resolve_by_user_id` contra los dos engines reales bajo el GUC de org | `git revert 8932a60`: `_report_zero_access` + su constante + tests |

### Gates estáticos (los cuatro, al cierre)

| Gate | Resultado |
|---|---|
| `ruff check src tests` | `All checks passed!` |
| `ruff format --check src tests` | `349 files already formatted` |
| `mypy src` | `Success: no issues found in 165 source files` |
| `lint-imports` | `Contracts: 3 kept, 0 broken` |

Frontend: `tsc --noEmit` limpio, `next lint` limpio sobre los tres archivos tocados.

### Lo que NO se hizo, dicho

- **La suite completa no se corrió**: es un gate del ciclo, no de una transacción de corrección, y
  el brief pidió set dirigido. Falta correrla una vez antes del cierre de PR2a.
- **La mutación de PR2a no se re-corrió entera.** Las nueve mutaciones de arriba son dirigidas a lo
  que esta transacción tocó. La evidencia de mutación del lote 2a caduca con estos commits.
- **`commit-guard` deja dos alertas, y ninguna es de este lote.** (1) `project_role` sigue nombrado
  en `openspec/specs/rls-multitenancy/spec.md` — es el MUST colgado que dejó PR1, preexistente.
  (2) `.claude/settings.local.json` y `openspec/metrics/sdd-cycle-times.jsonl` están modificados y
  son ajenos al cambio: **hay que commitearlos o guardarlos aparte ANTES de `review-start`**, porque
  la mitad trackeada del target se llena con cualquier archivo modificado.
- **La copy conserva la clave `errorNoProjectAccess` y el código `no_project_access`.** Renombrarlos
  arrastraría las claves de mensaje y los dos locales sin cambio de conducta; lo que estaba mal era
  la acción que nombraban.

### Archivos tocados en la transacción

| Archivo | Acción | Qué |
|---|---|---|
| `apps/frontend/stores/authStore.ts` | Modificar | Gate por tipo de sujeto; causa `no_access_grants` |
| `apps/frontend/types/api.ts` | Modificar | `is_admin`/`level`/`area_access`/`platform_permissions`/`admin_permissions` + `LevelRef` y `AreaAccessEntry` |
| `apps/frontend/lib/auth/oidc.ts` | Modificar | Doc del código de error y el remedio que el log nombra |
| `apps/frontend/messages/{es,en}.json` | Modificar | El remedio pasa a "asignar un Área y un Nivel" |
| `apps/frontend/tests/unit/stores/authStore.test.ts` | Modificar | 4 tests de sujeto + 1 renombrado por la causa |
| `apps/frontend/tests/unit/messages/login-copy.test.ts` | Modificar | La aserción pasa de `/acceso|access/` al VERBO `/asign|assign/` |
| `apps/frontend/tests/unit/lib/auth/oidc.test.ts` | Modificar | Título del test alineado con el gate nuevo |
| `apps/backend/tests/integration/test_access_matrix_seed.py` | Modificar | 2 tests de contenido + oráculo local; docstring del módulo corregido |
| `apps/backend/src/.../identity_adapter.py` | Modificar | `ZERO_ACCESS_CAUSES`, `_ORG_HAS_ANY_CONTENT_GRANT_SQL`, `_report_zero_access` y el log de la rama muda |
| `apps/backend/tests/integration/test_identity_provisioning.py` | Modificar | 1 test del sujeto Admin + 4 de cero-acceso, sin `caplog` |
| `openspec/changes/.../specs/frontend-auth/spec.md` | Modificar | Requirement nuevo del gate + MODIFIED de la copy |
| `openspec/changes/.../specs/level-access-grants/spec.md` | Modificar | Escenario de contenido de la semilla, del sujeto Admin, y requirement nuevo de los logs de cero-acceso |

---

## PR2b — corte de autorización: unidades 2b.2 y 2b.3 (2026-09-03)

**Lote PARCIAL, y el motivo es un bloqueo del propio plan, no falta de tiempo.** Se entregan las
dos unidades que el orden interno obligatorio pone primero (2b.2 → 2b.3); **2b.1 quedó bloqueada**
por una decisión de producto que los specs declaran bloqueante, y 2b.4, 2b.5 y 2b.6 cuelgan de ella.
El detalle está en "Por qué 2b.1 no se implementó" más abajo.

Docker 28.1.1 arriba, todo corrido con `KB_REQUIRE_INTEGRATION=1`. **Cero salteos** en las tres
corridas (2 / 26 / 36 tests): ningún resultado de este lote viene de un test auto-salteado.

### Commits

| SHA | Unidad | Alcance |
|---|---|---|
| `fc1d66c` | 2b.2 | Segundo reapuntado de los 2 CRITICAL a `level_area_access` + `REMOVED` del requirement de `role_grants` |
| (este) | 2b.3 | Evidencia de verificación: control positivo/negativo, nombre de constraint y las dos rondas de mutación |

### 2b.2 — el reapuntado, y una desviación del brief con su razón

El brief pedía que **una** mutación —relajar la FK compuesta a una simple sobre `area_id`— pusiera
**rojos los dos** tests. **Eso no es alcanzable, y la razón es estructural, no de implementación.**

`level_area_access` tiene DOS FKs compuestas, no una:

- `(subject_level_id, org_id) → area_levels (id, org_id)` — el eje del **sujeto**
- `(area_id, org_id) → areas (id, org_id)` — el eje del **objeto**

Si los dos negativos cruzaran los dos ejes a la vez (que es la forma que traía el par sobre
`role_grants`: "sujeto y objeto de la otra org bajo un `org_id` forjado"), al relajar la FK de
`area_id` **la FK del nivel sigue rechazando la fila**. El test queda verde, la mutación
**sobrevive**, y el reporte diría "la guarda está cubierta" sin haber probado nada sobre el eje que
se mutó. Es el mismo modo de falla que la nota de 2b.3 existe para cerrar, un nivel más arriba: no
un test que pasa por otra razón, sino una **mutación que muere por otra guarda**.

Lo implementado, entonces: **un eje por test**, cada negativo difiere de su control positivo en
**exactamente un campo**.

| Test | Negativo cruza | Constraint aseverada |
|---|---|---|
| `test_level_area_access_cross_org_subject_level_rejected` | solo `subject_level_id` (Nivel de org B, área propia) | `level_area_access_subject_level_id_org_id_fkey` |
| `test_level_area_access_cross_org_area_rejected` | solo `area_id` (Nivel propio, área de org B) | `level_area_access_area_id_org_id_fkey` |

Con esa forma, **cada FK compuesta tiene matador propio y exclusivo**, que es una afirmación más
fuerte que la del brief: no solo "algún test se pone rojo", sino "esta guarda concreta, si se
relaja, deja este test concreto rojo". Verificado en las dos direcciones abajo.

El `seeded` del módulo gana un `areas` + su Nivel 1 por organización (`_seed_area_with_level`). Es
el mínimo que permite un negativo que difiera del positivo en un solo campo; sin él el positivo
falla también y el rechazo ya no prueba nada sobre el cruce de org.

### 2b.3 — las tres comprobaciones, las tres corridas

**1. Control positivo y negativo que difieren en UN campo.** `_insert_level_area_access_rolled_back`
inserta la fila válida (misma forma, mismo `subject_kind='level'`, misma `sensitivity`) y **revierte
la transacción**, para que las cuentas de filas del seed module-scoped no se muevan. Los dos tests
lo llaman antes de su negativo. Si el positivo fallara, el rechazo del negativo lo estaría causando
la forma de la fila y no el cruce de organización.

**2. Aserción sobre el NOMBRE de la constraint.** No `pytest.raises(Exception)` a secas.
`level_area_access` tiene cinco maneras de rechazar un `INSERT` mal armado sin tocar nunca el eje de
organización: `level_area_access_subject_shape`, el CHECK de `subject_kind`, el CHECK de
`sensitivity`, y los dos índices únicos parciales (`_level_uq`, `_admin_uq`). Cada test asevera el
nombre EXACTO de su FK compuesta, y con un solo eje cruzado por test ese nombre es **determinístico**
(una fila que viola las dos FKs deja a Postgres elegir cuál reporta).

**3. Mutación, contra el código que se embarca, en DOS rondas.** Backup por `cp` a ruta absoluta,
re-tomado inmediatamente antes de cada ronda, con hash antes y después. Nunca `git checkout --`.

| Ronda | Mutación en `20260903_0002_..._mvp1_access_model.py` | md5 mutado | Resultado |
|---|---|---|---|
| A | `FOREIGN KEY (area_id, org_id) REFERENCES areas (id, org_id)` → `FOREIGN KEY (area_id) REFERENCES areas (id)` | `40742e5c…` | **`test_level_area_access_cross_org_area_rejected` FALLA** con `Failed: DID NOT RAISE`. El otro test pasa (no toca esa FK) |
| B | `FOREIGN KEY (subject_level_id, org_id) REFERENCES area_levels (id, org_id)` → `FOREIGN KEY (subject_level_id) REFERENCES area_levels (id)` | `4d97ef7c…` | **`test_level_area_access_cross_org_subject_level_rejected` FALLA** con `Failed: DID NOT RAISE`. El otro pasa |

`DID NOT RAISE` es la evidencia fuerte, no un `AssertionError` sobre el nombre: con la FK relajada
Postgres **acepta** la fila cross-tenant. O sea que el test no está aseverando el nombre de una
constraint que rechazaría igual por otro motivo — está probando que sin esa FK compuesta **el vector
se abre**.

Hash del archivo original `79ae8a15…`, verificado idéntico después de los dos `cp` de vuelta.
`git status` limpio tras revertir (salvo `.claude/settings.local.json`, ajeno y preexistente).

**El script de mutación cuenta OK/MISS con `assert`, y hacía falta.** El patrón de la FK de área
matchea **1 vez en todo el archivo**, pero el de la FK de nivel matchea **2** (la otra está en
`platform_permission_grants`): un `.replace()` global habría mutado dos tablas y la ronda B habría
medido otra cosa. El reemplazo se acota al bloque `CREATE TABLE level_area_access` y asevera
`== 1` dentro del bloque.

### El `REMOVED` de 2b.2, y un test vacuo planificado que corrige

`role-grants-alcance-polimorfico-org-area-collection-con-rls` pasa de `MODIFIED` a `REMOVED` en el
delta de `rls-multitenancy`. Estaba escrito para una `role_grants` que **sobrevivía** sin la columna
`role`; PR2b la dropea, así que un `MODIFIED` que describe su DDL mientras la migración la borra es
una contradicción interna del propio delta. Los 4 escenarios llevan destino explícito.

**Uno de esos destinos corrige un test vacuo que el plan traía escrito.** La unidad 2b.4 nombra
`test_role_grants_has_no_role_column` como su test dirigido. Con la **tabla** borrada, "la columna
`role` no existe" es trivialmente cierto: el test **no puede fallar**, que es exactamente la clase
de defecto que este ciclo ya midió tres veces. Queda declarado que 2b.4 debe aseverar la ausencia de
la TABLA (`test_role_grants_table_is_gone`).

**Un tercer escenario no se puede reapuntar y se dice por qué.** `test_cross_tenant_join_isolation`
hace `users JOIN role_grants ON users.id = role_grants.user_id`. `level_area_access` **no tiene
`user_id`** —su sujeto es un Nivel o la marca Admin— así que ese JOIN no es expresable sobre ella.
Su destino queda en 2b.4, con el drop, no acá.

### TDD Cycle Evidence — 2b.2 / 2b.3

| Unidad | RED | GREEN | REFACTOR |
|---|---|---|---|
| 2b.2 | **RED diferido a propósito, y declarado.** Es un reapuntado: no agrega código de producción, así que no existe un estado "implementación ausente" que ponga el test rojo. Los tests pasaron en su primera corrida contra el DDL que PR2a ya embarcó. El RED real de esta unidad son las dos rondas de mutación de 2b.3, que es lo que prueba que estos tests **pueden** fallar | `2 passed` dirigido; `26 passed, 0 skipped` el módulo completo | Sin refactor: el helper del control positivo se reescribió para la tabla nueva en el mismo paso |
| 2b.3 | Ronda A: 1 failed / 1 passed. Ronda B: 1 failed / 1 passed | Tras revertir: `36 passed` (`test_rls_multitenancy.py` + `test_mvp1_access_model.py`) | N/A — unidad de verificación, sin código propio |

**Por qué el RED diferido no es una excusa.** Un reapuntado con RED inventado (borrar la FK, ver
rojo, restaurarla) es exactamente la ronda de mutación, sólo que corrida antes y sin registrar el
hash. Se corrió después, contra el código que se embarca, que es donde la regla de este repo dice
que la evidencia de mutación vale.

### Work Unit Evidence — 2b.2 / 2b.3

| Evidencia | 2b.2 | 2b.3 |
|---|---|---|
| Comando dirigido y resultado exacto | `KB_REQUIRE_INTEGRATION=1 uv run pytest tests/integration/test_rls_multitenancy.py --no-cov -q -p no:randomly` → `26 passed` (exit 0) | el mismo con `-k "level_area_access_cross_org"` → `2 passed` (exit 0) |
| Harness runtime y resultado exacto | testcontainer Postgres 16 + `alembic upgrade head` real, 21,30 s. Las dos rondas de mutación reconstruyen el schema desde cero (14,59 s y 14,14 s) | ídem, más `36 passed` en 29,40 s tras revertir |
| Frontera de rollback | Sólo `tests/integration/test_rls_multitenancy.py` y el delta `specs/rls-multitenancy/spec.md`. Cero código de producción tocado: revertir `fc1d66c` deja el árbol exactamente como PR2a lo dejó | Sólo este bloque de `apply-progress.md` |

Guards transversales del frontend: **N/A en este lote** — no toca ningún archivo de
`apps/frontend`. Se corren en 2b.5, que es la unidad que sí lo hace.

### Por qué 2b.1 no se implementó, y qué decisión la desbloquea

**3 de los 13 endpoints con `require()` no tienen ningún permiso nombrado al que migrar, y los
specs declaran esa falta BLOQUEANTE de forma explícita**, no como una nota:

> «**Bloquea a `sdd-tasks`**: si el design no lo resuelve, hay que preguntarle al cliente antes de
> implementar el endpoint.» — `specs/rbac-authorization/spec.md`, §Hueco abierto
>
> «Van tres endpoints sin permiso asignado en el modelo nuevo; el conteo pertenece a la decisión de
> producto que `rbac-authorization` deja abierta, **no a apply**.» — `specs/api-endpoints/spec.md`

Verifiqué si el design lo resolvió: **no**. `design.md:350` deja §5.4 abierto y ninguna fila de la
tabla de reconciliación (D1–D12) asigna un permiso a estos tres. Y la Fase 0 de `tasks.md` sigue con
`- [ ] 0.3 Elevar al cliente la Decisión 2 (/documents/generate, /validate/test-case)` **sin
cerrar**.

| Endpoint | Hoy | Ninguno de los 11 permisos lo nombra porque |
|---|---|---|
| `DELETE /projects/{id}/sources/{id}` | `require(Action.DELETE)` — `org_admin` y `project_manager` | Los 5 de plataforma llegan a "agregar/desactivar fuentes **propias**"; "desactivar" no es "borrar" y "propias" no es "ajenas". Los 6 de administración no mencionan fuentes |
| `POST /documents/generate` | `require(Action.WRITE)` — 4 roles | Ningún permiso del requerimiento nombra generación de documentos |
| `POST /validate/test-case` | `require(Action.WRITE)` — 4 roles | ídem |

**Por qué no elegí yo la opción fail-closed y seguí.** Restringirlos al sujeto Admin es la dirección
segura y reversible, y para `DELETE` el propio spec la prescribe. Pero para los otros dos **es una
pérdida de capacidad medible**: hoy cuatro roles generan documentos y validan casos de prueba, y
mañana nadie salvo un administrador. Ésa es literalmente la primera de las tres preguntas de
`CLAUDE.md` («¿qué pierde el usuario que hoy tiene?»), un `git blame` no la contestaría, y ningún
gate la haría fallar: la suite quedaría verde con la capacidad apagada. Elegirla en silencio dentro
de un commit que dice "migrar 13 endpoints" es cómo se pierde una capacidad sin que nadie lo decida.

**La decisión que desbloquea:** ¿los tres endpoints quedan restringidos al sujeto Admin
(fail-closed, reversible, y lo que el spec pide para `DELETE`), o `/documents/generate` y
`/validate/test-case` reciben un permiso de plataforma nuevo —un 12º `permission_key`— que hay que
sembrar? La segunda opción NO es gratis: `test_level_exposes_exactly_five_platform_permissions`
(unidad 2a.2) fija el catálogo en 5 y se pondría rojo, así que el spec de `level-access-grants`
necesitaría su propio delta.

### Alcance escondido que 2b.1 arrastra, encontrado al leer el código

Tres cosas que la descripción de la unidad ("los 13 endpoints con `require()` migran a permiso
nombrado") no dice y que el diff sí va a incluir:

1. **`POST /users` cambia de contrato de API**, no de guard. El delta de `api-endpoints` lo renombra
   (`...-con-rol` → `...-con-area-y-nivel-o-admin`) y exige body con nombre, apellido, email y
   Área/Sub-área/Nivel obligatorios salvo marca de administrador, con **4 escenarios nuevos** (dos
   422 nuevos). Hoy el handler valida `{email, role}` y escribe un `role_grants`.
2. **`GET /users` deja de poder responder lo que responde.** Su payload lleva `role` y `grants[]`
   leídos de `role_grants` (`_GRANTS_FOR_USERS_SQL`, `RoleGrantOut`, `_role_for_grants`). Con la
   tabla dropeada tiene que devolver el **sujeto** (Área/Sub-área/Nivel o la marca), que es un JOIN
   nuevo contra `users`/`subareas`/`area_levels`.
3. **`conversations.py` resuelve grants por su cuenta.** `_has_effective_grant` llama a
   `resolve_effective_grants` de `permission_resolution.py`, el módulo que 2b.4 borra. Y el
   bootstrap CLI sigue creando el grant `('org', NULL, 'org_admin')` (N4), que muere con la tabla.

Nada de esto contradice el plan: es alcance real de PR2b que la fila de la unidad no enumera, y por
eso la estimación de 900–1.150 líneas del forecast parece baja.

### Unidades de PR2b restantes

- [x] 2b.2 — segundo reapuntado de los 2 CRITICAL + `REMOVED`
- [x] 2b.3 — verificación de los 2 CRITICAL (positivo/negativo, nombre de constraint, 2 mutaciones)
- [ ] 2b.1 — **BLOQUEADA** por la Decisión 0.3 ampliada a `DELETE /sources` (3 de 13 endpoints)
- [ ] 2b.4 — bloqueada por 2b.1 (los 13 endpoints todavía leen `role_grants`)
- [ ] 2b.5 — el retiro del disyunto `hasProjects` MUST ir DESPUÉS de 2b.4: hoy `project_ids` sigue
      poblándose, y sacarlo antes reabre el CRITICAL C1 para todo usuario legacy durante los commits
      intermedios
- [ ] 2b.6 — necesita un endpoint que **no existe**: no hay router de permisos de Admin
      (`admin_permissions.py` figura como "Crear" en la tabla de archivos del design, sin PR
      asignado). El rechazo 400 no tiene dónde vivir todavía. La primera defensa —la constante
      `MINIMUM_ADMIN_PERMISSION_KEY` del resolver— **ya funciona** y su docstring
      (`access_resolution.py:164-166`) ya declara la segunda como "la API además rechaza con 400":
      esa afirmación **sigue siendo falsa** y hay que corregirla o implementarla en el mismo commit

---

## PR2b — unidades 2b.1, 2b.4, 2b.5 y 2b.6 (2026-09-03)

**Decisión que desbloqueó 2b.1, tomada por el orquestador CON MEDICIÓN.** Los tres
endpoints sin permiso nombrado van restringidos al sujeto Admin. No fue criterio: se midió que
`POST /documents/generate` tiene **cero referencias** en `apps/frontend/` y que de
`POST /validate/test-case` sólo quedan **definiciones de tipo** (`types/api.ts:147-157`), sin función
cliente, hook ni e2e. O sea que la respuesta a «¿qué pierde el usuario que hoy tiene?» es **nada que
pueda hacer desde la aplicación**. Se descartó el 12º `permission_key` porque el documento del
cliente lista exactamente 5 de plataforma: agregar un sexto sería inventar un requerimiento, y que
`test_level_exposes_exactly_five_platform_permissions` se pusiera rojo era el síntoma correcto, no
el problema.

### Commits

| SHA | Unidad | Alcance |
|---|---|---|
| `d8f46ce` | 2b.1 | 13 endpoints a sujeto + permiso nombrado; retiro de `Action`; contrato de `POST`/`GET /users`; `/me` sin `project_ids`/`roles`; R11 con `resolve_access` |
| `d54feea` | 2b.4 | Drop de `role_grants` + enum `Role` + `permission_resolution.py` + `test_realm_roles_consistency.py`, **un commit** |
| `d5a4af5` | 2b.5 + 2b.6 | `useCan` sin tabla local; retiro del disyunto `hasProjects`; corrección del docstring del mínimo de Admin |

---

### 2b.1 — lo que cambió, y las cuatro cosas que el plan no enumeraba

La matriz `rol × acción` no se renombró: se retiró por su **forma**. Era monótona
(`org_admin ⊇ project_manager ⊇ analyst/qa ⊇ viewer`), o sea la derivación por jerarquía que §3
prohíbe. Las dos preguntas que conflaba quedan separadas: **qué contenido** se lee lo decide la
pertenencia al conjunto resuelto; **qué capacidad** se ejerce lo decide un `permission_key`.

`Action` tampoco sobrevivió como verbo. El delta lo PERMITÍA pero no lo exige, y una vez que los 13
endpoints nombran su permiso nadie lo lee: sería código muerto con un nombre que sugiere autoridad.

**El orden de las dos puertas es normativo y tiene test propio.** La pertenencia se verifica
PRIMERO. `test_membership_is_checked_before_the_named_permission` construye el caso donde los dos
chequeos discrepan (permiso concedido, colección fuera del conjunto) — el único que distingue el
orden, porque `test_non_member_raises_forbidden` pasa igual con el orden invertido.

| Endpoint (15 protegidos: 13 `require()` + 2 `require_org()`) | Antes | Ahora |
|---|---|---|
| 4 rutas de conversación | `require(Action.READ)` | `require()` — sin permiso nombrado |
| `POST .../conversations/{id}/share` | `require(Action.READ)` | `require("compartir_conversaciones")` — **el único que GANA un gate**: antes alcanzaba con READ |
| `POST /query` | `require(Action.READ)` | `require()` |
| 2 lecturas de fuentes | `require(Action.READ)` | `require()` |
| 2 altas de fuentes | `require(Action.WRITE)` | `require("gestionar_fuentes_propias")` |
| `DELETE .../sources/{id}` | `require(Action.DELETE)` | `require_admin_subject()` — hueco declarado |
| `POST /documents/generate` | `require(Action.WRITE)` | `require_admin_subject()` — hueco declarado |
| `POST /validate/test-case` | `require(Action.WRITE)` | `require_admin_subject()` — hueco declarado |
| `GET /users`, `POST /users` | `require_org(Action.ADMIN)` | `require_org("crear_editar_desactivar_usuarios")` |

**`require_admin_subject()` es una TERCERA factory y no un flag de `require()`.** Con un booleano,
los 3 endpoints del hueco quedarían indistinguibles del resto en una auditoría; así,
`grep require_admin_subject` los devuelve exactos. El guardrail se generalizó a las tres y sigue
prohibiendo que un endpoint protegido no use NINGUNA.

**Alcance que la fila de la unidad no enumeraba y el diff sí incluye — los cuatro:**

1. **`POST /users` cambió de contrato de API.** Nombre, apellido, email y la disyunción
   Admin / Área+Sub-área+Nivel (UC-R1), con 4 escenarios nuevos. Y **una verificación que ninguna
   constraint puede hacer**: `area_levels` y `subareas` apuntan a `areas` por SEPARADO, así que un
   alta con el Nivel 2 de Tecnología y la Sub-área de Marketing pasa las dos FKs compuestas y deja
   una fila cuyo sujeto no significa nada. Se rechaza con 422 (no 500: el cuerpo es incoherente, no
   el servidor; no 404: un 404 sobre `POST /users` diría que el endpoint no existe).
2. **`GET /users` devuelve el SUJETO.** `role` y `grants[]` salieron. `LEFT JOIN` y no `INNER` en los
   tres: un usuario **sin sujeto asignado** es el estado normal de un alta self-service, y un INNER
   lo haría DESAPARECER del listado de gestión — o sea que el Admin no podría verlo para asignarle
   Área y Nivel, que es exactamente lo que tiene que hacer con él. Ningún contador de filas
   atraparía eso: la lista sería más corta y nada más.
3. **`/me` retiró `project_ids` y `roles`** (`design.md:271`).
4. **`GET /projects` y los payloads de los workers** dejaron de leer `claims.project_ids`.

**Los cuatro últimos NO podían esperar a 2b.4, y la razón es de orden:** cuando `role_grants` se
dropea, `claims.project_ids` queda en `()` para todos. Ninguno habría **fallado** — habrían devuelto
listas vacías con 200, que un cliente lee como "esta persona no tiene acceso a nada".

**La traducción de los tests viejos vive en UN lugar y traduce por TRAMO, no por rol.**
`tests/conftest.py::_legacy_access_profile`: `org_admin` → sujeto Admin; `analyst`/`qa`/
`project_manager` (tenían WRITE) → Miembro con sus 5 permisos; `viewer`/`none`/ausente → Miembro
**sin ninguno**. Ese último tramo es el que mantiene verdaderos los tests de "un rol insuficiente
recibe 403": con el conjunto completo se habrían vuelto 200, verdes por accidente y afirmando lo
contrario de su nombre. La única pérdida de capacidad de la traducción está dicha:
`project_manager` pierde el borrado de fuentes.

---

### 2b.4 — el drop, y un guard que encontró un defecto en su primera corrida

**Un solo commit por RESTRICCIÓN DE COLECCIÓN, no por estilo.**
`test_realm_roles_consistency.py:23` importaba `Role` a nivel de módulo: borrar el enum sin borrar
ese archivo no da un test rojo, da un **error de recolección** que tumba la suite entera.

Se dropea la TABLA y no sólo su columna `role` —la otra rama que el spec dejaba abierta— porque lo
que `role_grants` expresaba era `(usuario, alcance) → rol`: un TIER por alcance. El modelo nuevo no
tiene tiers y su sujeto no es una persona sino un NIVEL, así que **no queda ninguna columna con
significado**, ni `user_id`.

**El test dirigido NO es el que el plan traía escrito.** `test_role_grants_has_no_role_column` es
VACUO con la tabla borrada: "la columna no existe" es trivialmente cierto. Lo reemplaza
`test_role_grants_table_is_gone`, que asevera la ausencia de la TABLA, de su política y de sus tres
índices — el EFECTO, no la sintaxis del DDL: si alguien cambia el `DROP TABLE` por un `RENAME`, lo
dice.

**`test_no_production_module_authorizes_on_claims_project_ids` encontró un defecto real en su
primera corrida.** `Claims.project_ids`/`roles` se conservan como passthrough del token (retirarlas
del dataclass son ~29 archivos de churn que enterrarían el cambio de autorización), así que se
escribió un guard de AST que falla si cualquier módulo de `src/` las lee. Encontró
`tenant_guc.py` seteando `app.current_project_ids` en TODO request — un GUC que el propio
comentario del archivo ya llamaba decorativo ("ninguna política lo lee") y cuyo valor, tras el drop,
tampoco significaba nada. Se retiró. **No lo encontró una revisión: lo encontró el guard**, que es
la razón de escribirlo en vez de confiar en un comentario. El guard tiene su propia no-vacuidad
(corre el detector contra fuente sintética que reintroduce el patrón) y su control positivo (leer
el `AccessProfile` no es ofensa).

**Cada test retirado lleva razón y destino, y ninguno se retira por comodidad.** Los que perdieron
su TABLA se reapuntaron: el aislamiento por org va por `level_area_access`, y el JOIN cross-tenant
por `users.level_id → area_levels` — **no** por el eje obvio, porque `level_area_access` NO tiene
`user_id` (su sujeto es un Nivel), tal como el delta lo declaraba. Los que perdieron su SUJETO se
retiran diciéndolo: no hay alcance `org` en el modelo nuevo, la tabla nueva no tiene
`collection_id`, y los tres tests del adapter probaban una EXPANSIÓN y un most-specific-wins que el
modelo nuevo reemplaza por una UNIÓN sin jerarquía —
`test_sensitivity_grants_are_independent_not_hierarchical` afirma lo CONTRARIO a propósito.

Dos reapuntados ganaron una aserción de **no-vacuidad** que no tenían: el seed de
`test_rls_multitenancy.py` no escribe filas de `level_area_access` ni asigna Niveles, así que
`all(...)` sobre una lista vacía es `True` — los dos tests siembran su fila y la revierten.

El bootstrap CLI deja de escribir el grant `('org', NULL, 'org_admin')` (punto N4). Y los 5 roles
vestigiales del realm de Keycloak salen del JSON: ADR-038 y `config.yaml:13` ya establecían que la
autorización se resuelve en Postgres, así que eran estructura sin consumidor desde antes. Se editó
**por texto y no re-serializando el JSON**: el round-trip de `json.dumps` reformateó 25 líneas de
una sección ajena y dejaba el diff irrevisable.

**Destructivo y declarado**: `downgrade()` recrea la tabla con su forma final exacta pero VACÍA. Los
datos no tienen representación en el modelo nuevo (un tier no se deriva de una sensibilidad).

---

### 2b.5 — la tabla local, el disyunto muerto, y tres tests invertidos

`useCan` tenía un `ROLE_PERMISSIONS: Record<string, Set<Action>>` copiado a mano del backend. El
defecto que importa no es que fuera una escalera: es que era una **segunda fuente de verdad**, y su
divergencia produce un control que la UI dibuja y el endpoint rechaza — o, peor, uno que la UI
esconde aunque el permiso esté concedido, que se reporta como "no funciona" y nadie encuentra por
qué.

`test_frontend_has_no_local_permission_table` es un guard de **FUENTE**, y lo es por una razón
precisa: una tabla recién copiada da las MISMAS respuestas que el conjunto resuelto, así que ningún
test de comportamiento la distingue. Excluye los comentarios — el docstring CITA la tabla retirada
para explicarla, y un guard que se dispara con su propia explicación castiga documentar la
decisión.

`useCan` perdió el `projectId`: el conjunto `collection_ids` NO viaja (design D7), así que la
pertenencia no es decidible en el frontend y el parámetro sólo podía dar una respuesta inventada. El
borrado usa `useIsAdminSubject()`, función aparte y no una clave inventada — una clave que el
catálogo no tiene es una mentira que el typecheck no puede cazar.

**El tercer disyunto del gate murió, y tenía fecha.** Con `role_grants` dropeada, `project_ids` dejó
de poblarse y de viajar: el disyunto se habría vuelto un eje MUERTO decidiendo el login, y su modo
de falla no es un error sino un `[]` que el gate lee como "sin acceso" — la misma expulsión total
que el disyunto se agregó para evitar, esta vez sin que nada lo diga.

**Mutación del gate, las dos rondas.** Backup por `cp` a ruta absoluta, re-tomado antes de cada
ronda, hash verificado en las dos puntas (`d699b9fa` original, idéntico al volver).

| Ronda | Mutación en `stores/authStore.ts` | md5 mutado | Resultado |
|---|---|---|---|
| A | quitar `isAdminSubject` del `||` | `78e8086e…` | **1 test rojo** (`test_set_session_admits_an_admin_without_areas_or_projects`) |
| B | quitar `hasAreaAccess` del `||` | `617fdc34…` | **17 tests rojos** |

Los dos sujetos tienen matador. La asimetría (1 vs 17) no es un problema: el Admin es un caso
puntual con su test dedicado, y `hasAreaAccess` es el camino que casi todas las fixtures usan.

**Tres tests se INVIRTIERON, no se aflojaron.** El que admitía un usuario legacy sin `area_access`
ahora exige que se lo niegue; y los dos de visibilidad de módulos ("cero tarjetas sin un rol
reconocido") pasan a exigir las dos tarjetas, porque los módulos declaran `requires: null` — leer
contenido no es una capacidad, es la ausencia de una. La propiedad que T2 protegía (sidebar y
tarjetas no pueden discrepar) queda intacta. **El empty state del hallazgo C3 sigue vivo** y su test
se reapunta al único camino que le queda (`claims === null`, la ventana de `resolving`), en vez de
escribirse con un sujeto pobre que ahora renderiza las dos tarjetas y lo volvería incapaz de fallar.

`roleLabel` deja de ser "tu rol en este proyecto": los dos ejes de esa frase se retiraron (no hay
rol, y un Nivel es del ÁREA). Pasa a etiquetar el SUJETO, con el alias del Nivel ganando sobre el
número y un test para el `alias: ""` que la columna acepta y que dejaría el guion colgado.

---

### 2b.6 — se corrigió la afirmación, y se dice por qué no se creó el endpoint

El docstring de `access_resolution.py:164-166` afirmaba que «la API además rechaza con 400 cualquier
intento de quitarlo». **Es falso**: no existe ningún endpoint que escriba permisos de administración
—el router de la pantalla de configuración (UC-R2b) no existe— así que no hay nada que pueda
rechazar un payload que nadie puede mandar. El 4R marcó exactamente esa línea.

Se eligió **corregir la afirmación** y no crear el endpoint: crearlo sería inventar una capability
que ninguna unidad de PR2b asigna (`admin_permissions.py` figura como "Crear" en la tabla de
archivos del design, sin PR). El docstring ahora dice qué defensa existe (la constante se agrega al
conjunto ANTES de filtrar, así que ningún estado de la base produce un Admin sin ella), qué no
existe, y qué MUST cumplir el endpoint cuando llegue.

---

### TDD Cycle Evidence — 2b.1 / 2b.4 / 2b.5 / 2b.6

| Unidad | RED | GREEN | REFACTOR |
|---|---|---|---|
| 2b.1 (decisión pura) | `ImportError: cannot import name 'is_permission_granted'` — el test se escribió antes de la función | `62 passed` en `test_access_resolution.py` | La disyunción de sujetos se escribió UNA vez y la consumen los tres métodos de `RbacService` |
| 2b.1 (`RbacService`) | `15 failed` con la firma nueva contra la implementación vieja | `1490 passed` unit + `522 passed` integración | `_require_collection_in_set` extraído: escrito dos veces divergiría, y el síntoma sería un 200 sobre contenido ajeno |
| 2b.4 | `test_role_grants_table_is_gone` rojo antes de la migración (la tabla existía); el guard de `claims` rojo en su primera corrida, con un ofensor REAL | `1483 passed` unit + `511 passed` integración | Se retiró `app.current_project_ids`, que el guard encontró |
| 2b.5 | `58 failed` en el frontend tras el cambio de contrato; el guard de fuente rojo por su propia prosa (se corrigió el guard, no la fuente) | `1243 passed / 130 archivos`, `tsc` y `lint` limpios | Dos rondas de mutación sobre el gate |
| 2b.6 | N/A — corrección de documentación; su "RED" es que la afirmación era falsa y verificable por `grep` | `66 passed` en los tests del catálogo y del resolver | — |

### Work Unit Evidence

| Evidencia | Valor |
|---|---|
| Comando dirigido y resultado exacto | Backend: `KB_REQUIRE_INTEGRATION=1 uv run pytest tests --no-cov -q -p no:randomly` (partido: todo menos los dos `*_memory_ceiling.py`, y esos aparte). Frontend: `npm run test -- --run` → `1243 passed / 2 skipped / 130 archivos` |
| Harness runtime y resultado exacto | testcontainer Postgres 16 + `alembic upgrade head` real en cada módulo de integración; `511 passed, 1 skipped` con Docker 28.1.1 y `KB_REQUIRE_INTEGRATION=1`. El único skip es un `pytest.skip` documentado y ajeno (no existe auto-instrumentor de OTel para OpenSearch en PyPI) |
| Frontera de rollback | Cuatro commits, uno por unidad, revertibles en orden inverso. `d54feea` (el drop) es el único con migración: revertirlo exige `alembic downgrade b5c6d7e8f9a0`, y la tabla vuelve VACÍA |

Guards transversales del frontend, los cinco: `token-ledger`, `token-contrast`,
`no-light-mode-tokens`, `no-viewport-height-in-app-shell-pages`, `components/text-field` →
**43 passed / 5 archivos**.

> **Gotcha medido en este lote, y vale registrarlo.** La primera invocación de esos cinco guards usó
> rutas `tests/unit/lib/design/...` que NO EXISTEN, y vitest reportó `13 passed` sin decir que cuatro
> de los cinco archivos no habían matcheado nada. Un set dirigido que no matchea se ve igual que uno
> que corrió. Se verificó con `find` y se re-corrió: 43, no 13.

### Lo que NO se cerró, con destino

| # | Qué | Por qué no acá | Cierra en |
|---|---|---|---|
| P1 | **La pantalla de Usuarios habla el vocabulario retirado.** `GET /users` devuelve `subject` desde 2b.1, y `useUsers.ts` sigue mapeando `row.role`; `UsersFilterBar`, `UserTableRow`, `RoleSelectField`, `EditUserModal` y `lib/users/usersFilter.ts` filtran y renderizan por los 5 roles. **Degrada, no crashea** (`ROLE_LABELS[undefined]` → nada), y la pantalla es sólo para administradores | Es una superficie de UI de escala PR6 (7 archivos + sus tests), no un ajuste de 2b.5. Meterla acá habría duplicado un diff que ya es grande, y a medio hacer sería peor que no empezada | Su propia unidad, antes de que la pantalla se considere entregable |
| P2 | `Claims.project_ids`/`Claims.roles` siguen en el dataclass (backend y frontend), como passthrough del token | Retirarlas son ~29 archivos y ~49 sitios de construcción de puro churn mecánico que enterraría el cambio de autorización. Lo que impide que alguien vuelva a autorizar con ellas NO es un comentario: es `test_no_production_module_authorizes_on_claims_project_ids` | Unidad propia de limpieza |
| P3 | El endpoint de permisos de Admin (UC-R2b) y su rechazo 400 | Ninguna unidad de PR2b lo asigna; crearlo sería inventar capability. El docstring falso YA está corregido | La unidad que implemente UC-R2b |
| P4 | Los 3 endpoints del hueco quedan Admin-only, **reversible** | Decisión del orquestador con medición (cero llamadores de producto). Si el cliente los quiere abiertos a Miembros, es un permiso más y un grant | Decisión de producto |

---

## PR3 — eje de sensibilidad en el retrieval (unidades N1, 3.1, 3.2, 3.3, 3.6) — PARCIAL

Rama `feat/areas-niveles-proyectos-mvp1-pr3`. Cuatro unidades del brief cerradas mas la decision
N1; **3.4 y 3.5 quedan BLOQUEADAS** con la razon probada por ejecucion.

Commits: `b765e9a` (N1, el rename del eje de contenido), `c33cd4e` (3.1+3.2+3.3, el scope pasa a
conjunto en las dos ramas), `daec498` (3.6, los escenarios imposibles), `1089c7b` (tasks + dos
MUSTs colgados preexistentes).

### La premisa del brief no se sostiene, y cambia la urgencia (no el trabajo)

El brief decia que hoy *"cualquier rol lee todos los chunks de la coleccion"* y que los grants
P/R/C *"no llegan a ninguna consulta"*. **Verificado contra el codigo: es falso desde PR2b.**
`rbac.authorize` rechaza si la coleccion pedida no esta en `AccessProfile.collection_ids`
(`rbac.py:205`, `_require_collection_in_set`), y ese conjunto lo construye `resolve_access`
quedandose **solo** con las colecciones cuya sensibilidad el sujeto tiene concedida en esa area
(`access_resolution.py:129-133`). Una coleccion **es** una carpeta de sensibilidad, asi que leer
todos los chunks de una coleccion autorizada es exactamente lo correcto bajo este modelo.

La redaccion venia del lado del **spec** de D1, donde la sensibilidad era una columna de `chunks`;
con esa representacion si habria fuga. Con la del **design**, no. Entonces PR3 es un corte de
**capacidad y endurecimiento**: habilita el conjunto de mas de un elemento (un area = 3 carpetas, y
General) y cierra el fail-open de la rama lexica, que hoy no esta explotado porque `filters`
siempre viaja poblado, pero esta a un refactor de distancia.

### TDD Cycle Evidence

| Unidad | RED | GREEN | REFACTOR |
|---|---|---|---|
| N1 | `test_chunks_and_sources_name_the_collection_axis_collection_id` + `test_composite_fks_survive_rename` fallan contra el esquema viejo: `Expected 'FOREIGN KEY (collection_id, org_id)...', got 'FOREIGN KEY (project_id, org_id)...'` (55 s, testcontainer real) | Migracion `20260903_0004_d7e8f9a0b1c2` + 23 sitios de SQL en `src/` y 41 en `tests/`. `28 passed` en `test_rls_multitenancy.py` | Nota de precedente de nombres en los dos docstrings de repositorio |
| 3.1 | `test_semantic_search_signature_matches_design` y `test_retrieval_port_scope_is_not_a_scalar_collection_id` fallan: `assert 'project_id' not in mappingproxy(...)` | `ANY(CAST(:cids AS uuid[]))` + `Sequence[str]`. `14 passed` en `test_pgvector_retrieval.py` | `_uuid_scope` extraida, con el gotcha de asyncpg documentado en su docstring |
| 3.2 | `ImportError: cannot import name 'COLLECTION_FILTER_FIELD'` — el archivo de test no colecta | `terms`/`term` por tipo de valor + rechazo + verificacion del mapping. `7 passed` unit, `12 passed` integracion | La constante se movio a `ports/search_port.py` (contrato de `lint-imports`), con el precedente de `DEFAULT_INDEX` |
| 3.3 | 20 tests de `tests/unit/rag/` fallan al leer `state["collection_ids"]` inexistente | El scope se lee UNA vez y va a las dos ramas; `RAGState.project_id` borrado. `108 passed` | `test_retriever_passes_the_same_scope_to_both_searches` agregado: compara las ramas entre si, no contra un literal |
| 3.6 | N/A — spec | 4 escenarios reescritos, 3 tests fantasma retirados nombrados, 1 requirement nuevo | 2 escenarios ganan la condicion que les faltaba para poder fallar |

### Work Unit Evidence

| Evidencia | Valor |
|---|---|
| Comando dirigido y resultado exacto | `KB_REQUIRE_INTEGRATION=1 TESTCONTAINERS_RYUK_DISABLED=true uv run pytest tests/unit tests/integration/{test_api_endpoints,test_b3_e2e,test_delete_source_endpoint,test_ingest_delete_race}.py --no-cov -q` -> **1533 passed** tras las correcciones (los 27 fallos intermedios eran los tests que construian el estado del grafo con `project_id`). Modulos de integracion tocados, re-corridos aparte: `test_rls_multitenancy` 28, `test_pgvector_retrieval` 14, `test_opensearch_adapter` 12, `chunks/sources/list_sources/vector/reingestion/delete_source` 82, `ingestion_pipeline+b3_e2e` 25, `query/validate/query_persists_turn` 46 |
| Harness runtime y resultado exacto | testcontainer Postgres 16 (pgvector) con `alembic upgrade head` real, y OpenSearch de test para los 12 del adapter. Docker 28.1.1 arriba, `KB_REQUIRE_INTEGRATION=1` en toda corrida, asi que un salteo habria sido un fallo |
| Frontera de rollback | Cuatro commits revertibles en orden inverso. `b765e9a` es el unico con migracion: revertirlo exige `alembic downgrade c6d7e8f9a0b1`, y es un rename de columna, asi que no hay perdida de datos |

Guards transversales del frontend, los cinco: **43 passed / 5 archivos** — y las cinco rutas se
verificaron con `ls` ANTES de correr, por el gotcha que este mismo archivo registra mas arriba (un
set que no matchea se ve igual que uno que corrio). **Cero archivos de `apps/frontend/` cambiados
en este PR**, asi que ninguno de los cinco podia romperse por este lote; se corren igual porque
cruzan archivos. `npx tsc --noEmit` limpio.

Gates del backend, los cuatro: `ruff check` **All checks passed**, `ruff format --check` **355
files already formatted**, `mypy src` **no issues in 166 source files**, `lint-imports` **3 kept,
0 broken**.

### Mutacion — obligatoria, las dos ramas, al final

Backup por `cp` con rutas ABSOLUTAS, re-tomado inmediatamente antes de cada ronda, hash verificado
en las dos puntas. Nunca `git checkout --`.

| Rama | Mutacion | Resultado | Clase de evidencia |
|---|---|---|---|
| Semantica | borrar `AND collection_id = ANY(CAST(:cids AS uuid[]))` de `_SQL_SEMANTIC_SEARCH` | **6 rojos**, entre ellos `test_semantic_search_filters_by_collection_set` y `test_semantic_search_sensitivity_set_changes_returned_chunks` | **FUERTE**: un chunk de otra coleccion **aparece** (`assert 'ad3d6df0-...' not in {...}`), y el scope vacio devuelve **10 chunks** en vez de 0 |
| Lexica | reemplazar el rechazo del filtro de coleccion por `if False:` | **3 rojos**: los tres tests de rechazo | **FUERTE**: `Failed: DID NOT RAISE <class 'ValueError'>` — un fallo **distinto** del de la rama semantica |

Reverts verificados por hash: semantica `c55baba971e8b071` -> `fa6cee297bd5838f` -> `c55baba971e8b071`;
lexica `0c2f1ece059856eb` -> `274a67ba76757400` -> `0c2f1ece059856eb`.

**Un eje por test, y se comprobo que se cumple.** La mutacion lexica **NO** mata
`test_opensearch_emits_terms_for_a_list_valued_filter` ni `test_opensearch_keeps_term_for_scalar_filters`,
que es lo correcto: si los matara, no sabria cual de los dos ejes —el rechazo o la traduccion a
`terms`— probe realmente. Es la clase de falla que PR2b midio (una mutacion que muere en otra
guarda) evitada por construccion.

### Hallazgos que ninguna unidad pedia

1. **`indices.create(ignore=400)` NO aplica el mapping a un indice existente.** Renombrar el campo
   indexado a `collection_id` habria dejado un indice viejo sin ese campo, y un `terms` sobre un
   campo no mapeado matchea **nada**: 0 hits lexicos, sin excepcion, sin log y sin span — el
   atributo `rag.lexical_degraded` solo se emite si la llamada **lanza**. `ensure_index` ahora
   verifica el mapping y falla con la remediacion. **Un despliegue existente necesita recrear el
   indice y reindexar** (`backfill_search_index`): es un paso operativo, declarado aca en vez de
   descubierto como "BM25 dejo de aportar".
2. **`RAGState.project_id` quedo muerto y se borro.** Tras 3.3, un grep de `state["project_id"]`
   sobre `src/` no devuelve nada. Dejarlo habria sido una segunda ortografia del scope —la que
   nadie filtra— esperando al proximo lector.
3. **`ruff check` venia ROJO en HEAD**: `conversation_repository.py:20` con E501 (115 > 100), en un
   archivo que este lote no habia tocado. O sea que el gate estatico de PR2b no cubrio lo que se
   commiteo. Corregido.
4. **D6 ya estaba generalizado a TRES, no a dos.** El brief pedia generalizar el guardrail "de dos
   a tres", pero PR2b ya habia agregado `require_admin_subject()` como tercera factory
   (`test_require_dependency.py:707`). `require_scope()` seria la **cuarta**, y los sitios que
   repiten el invariante son cuatro, no dos: el docstring de modulo de `rbac.py:19-29`, el de
   `require_admin_subject` (`:285-287`), el de `require_org` (`:337-340`) y `api-endpoints`. Queda
   anotado para cuando 3.4 se desbloquee.
5. **El escenario imposible de D1 eran CUATRO, no tres.** El cuarto vivia en `hybrid-search-fusion`
   (`test_lexical_search_applies_sensitivity_filter` sobre *"chunks indexados de col-1 en
   sensibilidades P, R y C"*) y ninguna unidad lo enumeraba. Sin reescribirlo quedaba un MUST que
   ningun test podia satisfacer.
6. **El control de nombres de test citados encontro 2 MUSTs colgados PREEXISTENTES** y tiene un
   tercer modo de falla propio que hay que nombrar. De 34 citas unicas en los dos deltas, 6 no
   resuelven, y **no son 6 deudas**: 3 son retiros NOMBRADOS por este mismo PR (el delta dice
   explicitamente "este test no se crea"), 1 es una cita historica en una nota de Migration, y 2
   eran deuda real preexistente —`test_semantic_search_rls_org_a_cannot_see_org_b_chunks` (el real
   es `test_rls_isolates_org_a_from_org_b`) y `test_lint_imports_ports_do_not_import_infrastructure`
   (no existe ni deberia: un test de pytest no puede aseverar la ausencia de un import mejor que el
   analizador que corre sobre todo el arbol — la clase de falso positivo "instrumento equivocado")—.
   Las dos se corrigieron. **Y el control mismo fallo primero**: reporto 34/34 sin resolver porque
   el `grep` por subprocess devolvio vacio, y un control que no resuelve nada se ve igual que un
   corpus roto. Se le puso una asercion de no-vacuidad (`len(defined) > 500`).
7. **Gotcha de asyncpg, medido:** el scope NO puede bindearse como literal de array `'{a,b}'`.
   asyncpg lee el tipo esperado de `CAST($n AS uuid[])` y lanza `DataError: a sized iterable
   container expected (got type 'str')`. El literal de pgvector dos lineas mas abajo se ve igual y
   no lo es — `vector` es un tipo de entrada textual, `uuid[]` no.

### Por que 3.4 y 3.5 NO se entregaron — probado, no deducido

Van juntas: `require_scope()` no tiene ningun consumidor sin 3.5 (una factory de dependencia con
cero call sites es codigo muerto, justo lo que `commit-guard` marca) y el test que 3.4 pide
(`test_query_on_unauthorized_area_is_forbidden`) necesita el scope de area en `/query`.

Y 3.5 no se puede entregar como esta especificada. Persistir `scope_kind='general'` deja
`collection_id IS NULL` —PR1 ya hizo la columna nullable, la migracion esta lista— pero **las OCHO
sentencias de `conversation_repository.py` identifican la conversacion por `(id, collection_id)`**:
`find_own` (`:163`), `insert` (`:176`), `touch`, `list_own` (`:262`), `get_turns`, el PATCH del
titulo, el DELETE y el share.

**Medido contra Postgres con una sonda temporal, no deducido de la semantica de SQL:** con la fila
en NULL, el predicado del par devuelve **0** filas y el predicado por `id` solo devuelve **1**
(`PAIRED_PREDICATE=0  BY_ID_ALONE=1`). La sonda se borro despues de correr. Consecuencia exacta:
una conversacion General se crea y **despues no se puede leer, ni continuar, ni renombrar, ni
borrar, ni compartir** — 404 para su propio dueno, con los tests de creacion en verde. Es la
"estructura mentirosa" en su peor forma, la misma clase que ADR-040 rechazo al descartar
`subareas`.

Arreglarlo es mover el eje de identidad de `(id, collection_id)` a `(id)` bajo la RLS de
`owner_user_id`. Es defendible —el `id` es UUID PK y la policy ya aisla por persona y por org, asi
que la clausula de coleccion es defensa en profundidad y no la guarda primaria, como el propio
docstring del modulo dice (`:74-85`)— pero toca 8 sentencias, 6 firmas del puerto, los 5 endpoints
de conversaciones (cuyo `require()` resuelve el `project_id` **del path**, asi que cambia su
guarda), el camino de compartir y los hooks del frontend. **Es su propio PR, de escala Grande, y
necesita una decision del usuario, no una inferencia mia.**

**Costo de diferirlo: ninguno.** Sin 3.5, `/query` sigue tomando `project_id` y el conjunto
resuelto es `{project_id}` —una tupla de un elemento que `require()` ya autorizo contra el conjunto
sensibilidad-resuelto—, asi que nada se relaja. La unidad 3.5 reemplaza **una linea** en cada
router, y la nota con el razonamiento completo ya esta puesta en los dos call sites
(`query.py`, `validate.py`) para que quien la implemente no tenga que redescubrirlo.

### Lo que NO se cerro en PR3, con destino

| # | Que | Por que no aca | Cierra en |
|---|---|---|---|
| Q1 | **3.4 + 3.5**: `require_scope()`, modo General, el `SELECT 1` de `query.py:283-287` | El eje de identidad de las conversaciones es `(id, collection_id)` en 8 sentencias; con `collection_id IS NULL` la conversacion General es inalcanzable. Probado por ejecucion | Su propio PR, con la decision del usuario sobre mover el eje a `(id)` bajo RLS |
| Q2 | El listado de conversaciones sigue keyeado por coleccion (`GET /projects/{project_id}/conversations`), mientras `ix_conversations_owner_activity` ya es por PERSONA desde PR1 | El indice y el endpoint ya se contradicen desde PR1, y `conversation-persistence` declara normativo que *"el historial del MVP1 es por persona"*. No lo introduce PR3 y arreglarlo es el mismo PR que Q1 | Junto con Q1 |
| Q3 | El indice de OpenSearch de un despliegue existente no tiene `collection_id` en su mapping | Recrear el indice y reindexar es un paso OPERATIVO, no de codigo. `ensure_index` ahora falla ruidoso con la remediacion en vez de degradar en silencio | Runbook de despliegue de este PR |
| Q4 | La 4.a factory de autorizacion (`require_scope`) y los **cuatro** sitios que repiten el invariante del guardrail | Depende de 3.4 | Con 3.4 |

> **`.claude/settings.local.json` esta modificado y NO se commiteo** (queda fuera del alcance del
> cambio). Es la misma alerta que dejo PR2b: **MUST commitearse aparte o guardarse antes de
> `review-start`**, porque la mitad trackeada del target se llena con cualquier archivo modificado
> y el manifest solo cubre los untracked.

---

## PR3b — la mitad frontend de 2b.1 (unidad 2b.1-fe) — BLOQUEADA, cero código (2026-09-03)

**Rama**: `feat/areas-niveles-proyectos-mvp1-pr3b-users-screen`. **Sin commits de código.** Los
únicos archivos tocados son este par de artefactos (`tasks.md` + `apply-progress.md`).

### Por qué no se implementó

El brief pedía rehacer la pantalla de Usuarios sobre el sujeto (Área + Nivel o Admin), con la
disyunción de UC-R1 como núcleo: la marca de administrador, o los tres campos de Miembro de área.
**La rama de Miembro no puede funcionar en ningún despliegue**, y eso la hace no implementable, no
cara.

`subareas` se **LEE en dos lugares y no se ESCRIBE en ninguno**. Verificado por grep sobre
`apps/backend`: cero `INSERT INTO subareas` en `src/`, en `scripts/` y en las 16 versiones de
Alembic. La tabla la crea `20260903_0002_b5c6d7e8f9a0` y nada la puebla — ni migración, ni semilla,
ni endpoint, ni CLI.

Y `POST /users` la hace obligatoria: `CreateUserRequest._subject_shape` exige los tres ids para un
Miembro (*"a member requires area, subarea and level"*), y `_verified_member_subject` los verifica
contra la base con `JOIN subareas sa ON sa.id = :subarea_id` (`_SUBJECT_COHERENCE_SQL`,
`api/routers/users.py:120-122`). Con la tabla vacía ese JOIN devuelve 0 filas y el handler responde
**422 `unknown area, subarea or level`** — para cualquier cuerpo.

Construir los tres selectores habría producido un formulario que **siempre** da 422. Es peor que la
rotura actual porque se ve correcto, y es exactamente lo que la fila P1 de PR2b ya advertía sobre
esta pantalla: *"a medio hacer seria peor que no empezada"*.

Asimetría que importa para el desbloqueo: `areas` y `area_levels` **sí** tienen fuente de datos —
`scripts/seed_access_matrix.py` los siembra con 3 niveles y 3 colecciones por área—, así que para
esos dos lo único que falta es el endpoint de lectura. `subareas` no tiene ninguna fuente. El
permiso `crear_editar_subareas` existe en `domain/value_objects/access.py:73`: el CRUD está
**previsto y no implementado**, y es trabajo de PR6.

### Refutación de la premisa de urgencia del brief

El brief afirma que tras PR2b *"no hay ningún camino en la interfaz para darle acceso a nadie, ni
para desbloquear a un usuario auto-aprovisionado"*, y que esta pantalla es ese camino. Lo primero
es **cierto**. Lo segundo **no**, por dos razones independientes:

1. **No existe `PATCH /users/{id}`.** `api/routers/users.py` declara TRES rutas — `GET /users`,
   `POST /users`, `GET /users/directory` (grep de `@router.`: líneas 196, 241, 390). Asignarle
   sujeto a una fila que YA existe no tiene endpoint, así que **desbloquear a un usuario
   auto-aprovisionado es imposible por API**, con pantalla o sin ella. Por eso `EditUserModal` y
   `DeactivateUserModal` siguen sin poder cablearse — la misma razón por la que ya estaban sin
   cablear desde su batch original.
2. `POST /users` solo crea filas **nuevas** en `pending`, y de las dos ramas de la disyunción solo
   la de **Admin** es alcanzable. El único acceso que esta pantalla puede otorgar hoy es *crear
   otro Admin*, que es lo que `scripts/bootstrap_admin.py` ya hace por CLI.

**PR2b no es deployable, y en eso el brief tiene razón. Pero lo que falta no es esta pantalla: es
`PATCH /users/{id}` y el CRUD de áreas/sub-áreas.** Los dos son backend y ninguna unidad de
`tasks.md` los asigna.

### Los defectos que SÍ existen y sí se pueden cerrar acá

1. **La columna Rol se renderiza vacía.** `useUsers.ts` mapea `row.role`, campo que
   `UserManagementItem` ya no emite desde 2b.1; `UserTableRow` renderiza `ROLE_LABELS[user.role]`,
   o sea `ROLE_LABELS[undefined]` → `undefined`, que React dibuja como celda vacía. El brief lo
   describía como "cadena vacía": el valor real es `undefined`, y el efecto visible es idéntico —
   una fila que se ve normal y no dice nada.
2. **El test que cubría ese mapeo es verde contra un payload que no existe.**
   `tests/unit/lib/api/useUsers.test.ts:56-57` construye a mano el fixture
   `{ role: "org_admin", grants: [{ scope_type: "org", scope_id: null, role: "org_admin" }] }` — la
   forma de cable de ANTES de 2b.1. El test se llama
   `test_use_users_fetches_get_users_and_maps_to_user_record` y prueba que el mapper copia `role`;
   en producción su entrada nunca trae `role`. Es otra instancia de la clase **"un test que pasa
   por una razón distinta a su nombre"** que este repo ya midió cinco veces, y la primera que
   aparece en el frontend. Un fixture escrito a mano no caduca cuando el contrato cambia.
3. `types/api.ts` sigue declarando `UserManagementRow.role`/`.grants`, `RoleGrant` y
   `CreateUserRequest = {email, role}`. El contrato de cable de PR2b nunca se espejó al frontend, y
   `types/api.ts` **no estaba en la lista de 17 archivos del brief** aunque es la raíz del 422.

### El 422 del alta, confirmado

La cadena del brief se verifica entera: `NewUserModal` arma `{email, role}` (`CreateUserFormInput`,
`types/users.ts`), `page.tsx:handleCreateUser` lo pasa tal cual a `useCreateUser`, y
`CreateUserRequest` del backend exige `first_name`, `last_name`, `email` más la disyunción. Todo
alta desde la UI da 422 hoy. Lo que el brief no decía es que **arreglar el cuerpo no alcanza para
la rama de Miembro**.

### Corte propuesto para desbloquear — decisión del usuario

| Slice | Contenido | Alcanzable hoy |
|---|---|---|
| **3b-i** | Lectura: `types/api.ts` al contrato del sujeto, `useUsers` mapea `subject`, `UserTableRow` con etiqueta de sujeto y señal explícita de "sin asignar", filtro por sujeto con opciones derivadas de las filas cargadas, retiro de `ROLE_LABELS`/`UserRole`/`RoleSelectField` | **Sí, entero** |
| **3b-ii** | Alta de Admin: nombre + apellido + email + marca de administrador, y los tres campos de Miembro **no se muestran** cuando está tildada (UC-R1) | **Sí** — no necesita catálogo |
| **3b-iii** | Alta de Miembro: los tres selectores | **No** — necesita `GET /areas` (+ niveles) y una fuente de `subareas` |
| **3b-iv** | Editar / desactivar usuario | **No** — necesita `PATCH /users/{id}` |

Nota de método sobre el filtro, porque las dos derivaciones se parecen y solo una es válida: las
opciones del **filtro** se derivan de la lista ya cargada, y eso es correcto — solo se puede
filtrar lo que se cargó. Las opciones **asignables** del alta NO se pueden derivar igual: la
primera persona de un área nunca sería creable y un área nueva sería invisible. Misma trampa de
arranque, con la firma de funcionar.

### TDD Cycle Evidence

| Unidad | RED | GREEN | REFACTOR |
|---|---|---|---|
| 2b.1-fe | **N/A — no se escribió código** | N/A | N/A |

Strict TDD está activo (`openspec/config.yaml: strict_tdd: true`) y no se violó: no hay
implementación sin test porque no hay implementación. Un test RED escrito contra la rama de Miembro
habría quedado rojo permanentemente por el bloqueo de `subareas`, no por falta de código.

### Work Unit Evidence

| Evidencia | Valor |
|---|---|
| Test dirigido y resultado exacto | **No corrido** — cero cambios de código. `docker version` = 28.1.1 (daemon arriba, verificado), pero ninguna unidad de integración aplica |
| Harness de runtime | **N/A** — no hay código nuevo que ejercitar. El hallazgo se obtuvo por lectura de `api/routers/users.py`, `api/schemas/users.py`, las 16 versiones de Alembic y `scripts/` |
| Frontera de rollback | Un solo revert del commit de documentación. Ningún archivo de `apps/` quedó modificado |

### Alcance verificado del brief — dos correcciones de ruta

1. **Las 14 rutas del brief no existen tal como estaban escritas.** Venían con prefijo `src/`
   (`src/lib/api/useUsers.ts`, ...) y `apps/frontend` no tiene `src/`: los directorios reales son
   `lib/`, `components/`, `types/`, `app/`, `tests/`. Un `ls` de las 14 falló 14 veces. Es la misma
   defensa que este ciclo ya pagó una vez —vitest reportando `13 passed` con 4 de 5 rutas
   inexistentes— y por eso se corrió antes de escribir nada.
2. **El alcance real son 4 archivos más de los enumerados**, todos de la misma pantalla y todos
   acoplados al enum retirado: `lib/api/useCreateUser.ts`, `lib/users/userEditDirtyCheck.ts`
   (compara `role`), `components/molecules/UserIdentityBlock.tsx`, `types/api.ts` (la raíz del 422).
   Y `lib/auth/roleLabel.ts` ya avisaba en su propio docstring que `ROLE_LABELS` sobrevive solo
   porque borrarlo *"rompería la compilación de seis archivos sin arreglar ninguno"*.
