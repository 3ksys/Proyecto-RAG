# Design: areas-niveles-proyectos-mvp1

Artefacto de la fase `design` (2026-09-02). Copia canónica en Engram
`sdd/areas-niveles-proyectos-mvp1/design`. Corrió **en paralelo** con `sdd-spec`: no leyó ni
escribió el artefacto de spec. Lo que acá se marca como **supuesto** es lo que la propuesta no
cerraba y `sdd-tasks` tiene que reconciliar.

Excede el presupuesto de 800 palabras del skill, deliberadamente: son tres problemas de
autorización acoplados y el corte en PRs depende de resolverlos juntos.

---

## Enfoque técnico

**La sensibilidad no es un eje nuevo: es una propiedad de la colección.** Las 3 carpetas fijas de
un área **son** 3 filas de `collections` (ex-`projects`), que ya tiene `area_id` con FK compuesta
(`20260824_0003:103-110`). `chunks` ya lleva `project_id` con FK compuesta
(`20260605_0001:86,96`), que el rename convierte en `collection_id`. Entonces el filtro de
sensibilidad **no agrega una dimensión a la consulta**: convierte la que ya existe de **escalar a
conjunto**. Cero columnas nuevas en `chunks`, cero backfill, cero GUC nueva.

Todo el resto del diseño cuelga de eso: la matriz P/R/C se resuelve a un **conjunto de
`collection_id`** una vez por request, y ese mismo conjunto alimenta las dos ramas del retrieval y
el payload de `/me`. Una función, dos consumidores — es lo que impide que un checkbox quede
decorativo.

---

## Decisiones de arquitectura

### D1 — La sensibilidad vive en `collections.sensitivity`, no en `chunks`

| Opción | Costo / por qué se descarta |
|---|---|
| **`collections.sensitivity`** (elegida) | El chunk ya apunta a la colección. Mover un documento de carpeta reclasifica todos sus chunks atómicamente, sin job de backfill. |
| `chunks.sensitivity` denormalizada | Segunda fuente de verdad; exige backfill y re-clasificación en cada movimiento de documento — el modo de falla silencioso que el explore ya señaló (`exploration.md`, hueco 1, decisión abierta 3). |
| Tabla `sensitivities` + join por chunk | Un join extra en el path caliente del retrieval para 3 valores fijos. |

Consecuencia: `(area_id, sensitivity)` es **biyectivo** con una colección, y ese par es la clave del
checkbox de la UI.

### D2 — El filtro vive en la consulta, en las DOS ramas, no en RLS

**Elegida**: el conjunto resuelto viaja en `RAGState` y lo consumen
`retrieval_adapter.py:49` (`AND collection_id = ANY(:cids)`) y `retriever.py:80-83`
(`filters={"org_id":…, "collection_id": [...]}`).

| Alternativa | Por qué NO |
|---|---|
| **RLS con GUC `app.current_collection_ids`** | Tres razones, la primera es dirimente: **OpenSearch no tiene RLS**, así que la rama léxica quedaría sin filtrar — la mitad del retrieval filtrando y la otra no es peor que no filtrar, porque parece cubierto. Segunda: es literalmente la forma de `app.current_project_ids`, la GUC que se setea en cada request y que **ninguna policy lee** (`tenant_guc.py:38,47-52`). Tercera: el worker de ingesta comparte `set_tenant_guc` (`tenant_guc.py:64`) y necesitaría una exención. |
| **Post-filtro después del retrieval** | `top_k` se consume con chunks que el usuario no puede ver → pérdida de recall **silenciosa**. Y el conteo/score filtra la existencia del material oculto. |

**Dos guardas que este diseño exige, no sugiere:**

1. `opensearch_adapter.py:386-387` hoy solo construye `term` (escalar). Debe aprender `terms` para
   valores lista. Y **debe rechazar** un filtro de colección ausente o `None`, con el precedente
   textual de `count()` en el mismo archivo (`:317-321`: *"contar sin filtros recorre el índice
   completo, que es multi-tenant"*). Si la key desaparece cuando el conjunto es vacío, la búsqueda
   devuelve el índice entero: fail-open cross-tenant.
2. Conjunto vacío = 0 resultados, no "sin filtro". `ANY('{}')` devuelve 0 filas y `terms: []` no
   matchea nada. Así §5.3 degrada a 0 chunks sin 500.

### D3 — `require_scope()`: separar el eje de scope del eje de autorización

`require()` queda **intacto** — su fail-closed incondicional (`rbac.py:249-261`) no se toca, y su
propio comentario (`:260`) indica la salida. Se agrega un tercer hermano de `require_org()`
(`rbac.py:269-318`):

```python
require_scope(action) -> QueryScope(kind: 'area'|'general', area_id: str|None,
                                    collection_ids: tuple[str, ...])
```

- `kind='area'`: 403 si el área no existe en la org **o** si el conjunto resuelto para esa área es
  vacío (≥1 carpeta habilitada — la regla de §1). Esto **subsume** el `SELECT 1 FROM projects` de
  `query.py:283-287`, que se borra: no se fabrica ninguna fila centinela en `collections`.
- `kind='general'`: siempre autorizado; el conjunto puede ser vacío.
- 403 y no 404, preservando la propiedad de no-oráculo que `query.py:288-294` ya argumenta.

El guardrail `test_no_protected_endpoint_allows_optional_project_id` **no se debilita: se
generaliza** a "todo endpoint protegido usa exactamente uno de `require` / `require_org` /
`require_scope`", conservando el invariante "nunca ninguno" de `rbac.py:286`.

Descartado: `project_id = NULL` (rompe tres capas) y el centinela (`exploration.md`, hueco 2) — la
fila mentirosa que ADR-040 rechaza al descartar `subareas`.

### D4 — Sujeto polimórfico {nivel, admin}, almacenamiento disperso

El Admin es un sujeto de la misma tabla (§7.2), no un `if es_admin`. La tabla **no** se indexa solo
por `(área, nivel)`: lleva `subject_kind` + shape CHECK, exactamente el patrón que el repo ya usa en
`role_grants_scope_shape` (`20260824_0003:127-133`). Fila presente = acceso; ausencia = sin acceso.
85 de 729 celdas en la matriz de seed.

**Sin escalera de especificidad.** `resolve_effective_grants` (`permission_resolution.py:54-101`)
resuelve `collection → role` con most-specific-wins; el modelo nuevo no lo necesita porque P/R/C son
booleanos independientes: el JSON de la matriz lo declara (`semantics.hierarchical: false`,
*"Do not fill down"*) y ARCOR/Nivel 1 lo prueba — `P=true, R=false, C=true` no es monótono.

### D5 — El permiso mínimo de Admin NO es una fila

El acceso a la pantalla de configuración de Admin es una **constante del resolver**, no un grant.
Razón: el invariante del modelo es "ausencia de fila = sin acceso", y una fila que puede existir
puede faltar. La UI lo dibuja tildado y **deshabilitado** (no es decorativo: es honesto), y la API
rechaza con 400 cualquier payload que intente quitarlo.

Descartado: trigger `BEFORE DELETE` (mecanismo nuevo para este repo y pelea con el teardown de
tests) y `if es_admin: ver_todo` (R2).

### D6 — El retiro del enum `Role` sale de PR1

`role_grants.role` persiste ese enum (`20260824_0002:226-227`) y es lo que
`RbacService.authorize` lee para los 13 endpoints con `require()`. Retirarlo en PR1 convierte un PR
**mecánico y sin cambio de comportamiento** en un cambio de modelo de autorización. `project_roles`
y la entidad `ProjectRole` sí se retiran en PR1 (no tienen consumidor de producción, Enmienda 1),
con su delta de `rls-multitenancy`. El enum se retira en PR2b junto con el modelo que lo reemplaza.
Sigue siendo el mismo ciclo, que es lo que ADR-040 dec. 4 exige.

---

## Modelo de datos

### Migración 1 (PR1) — rename + forma final del índice, un solo paso

```sql
ALTER TABLE projects RENAME TO collections;
ALTER TABLE conversations RENAME COLUMN project_id TO collection_id;
ALTER TABLE conversations ALTER COLUMN collection_id DROP NOT NULL;
ALTER TABLE conversations ADD COLUMN project_id uuid NULL;  -- Proyecto personal
-- índices en su forma FINAL, creados una sola vez:
DROP INDEX ix_conversations_owner_activity;
CREATE INDEX ix_conversations_owner_activity
    ON conversations (org_id, owner_user_id, updated_at DESC);
CREATE INDEX ix_conversations_project_activity
    ON conversations (org_id, owner_user_id, project_id, updated_at DESC)
    WHERE project_id IS NOT NULL;
-- higiene: ALTER INDEX / ALTER TABLE ... RENAME CONSTRAINT / ALTER POLICY ... RENAME
```

**Corrección a la restricción cerrada 2 y a `ADR-040:97-99`.** Dos cosas que cambian el costo de PR1:

1. En Postgres, `ALTER TABLE ... RENAME COLUMN` **preserva** índices y FKs (siguen la columna por
   `attnum`), y `RENAME TO` de la tabla **preserva las 5 FKs compuestas** (ligan el OID de la
   relación). Lo que NO se renombra solo son los **nombres** de índices, constraints y policies
   (`tenant_isolation_projects`). O sea: no hay que recrear las constraints, contra lo que dice
   `ADR-040:97-99`. **No verificado por ejecución** — se prueba corriendo la migración contra un
   testcontainer en PR1, y es barato.
2. Por lo tanto el índice de actividad **no** se recrea por el rename: se recrea porque su **clave**
   cambia (sale `collection_id`, entra el `project_id` personal). Si PR1 lo recrea conservando
   `collection_id` en la clave, PR2 lo recrea otra vez — exactamente lo que la restricción quería
   evitar. La forma final tiene que decidirse acá, y son **dos** índices: el historial es por
   persona, el detalle de proyecto es por persona+proyecto.

### Migración 2 (PR2a) — áreas, niveles, grants

```sql
ALTER TABLE collections ADD COLUMN sensitivity text NULL
  CHECK (sensitivity IN ('publico_interno','restringido','confidencial'));
CREATE UNIQUE INDEX collections_area_sensitivity_uq
  ON collections (org_id, area_id, sensitivity) WHERE sensitivity IS NOT NULL;

CREATE TABLE subareas (              -- informativa: no filtra nada (§1, UC-A3)
  id uuid PRIMARY KEY, org_id uuid NOT NULL REFERENCES orgs(id),
  area_id uuid NOT NULL, name text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (org_id, area_id, name),
  FOREIGN KEY (area_id, org_id) REFERENCES areas(id, org_id));

CREATE TABLE area_levels (
  id uuid PRIMARY KEY, org_id uuid NOT NULL REFERENCES orgs(id),
  area_id uuid NOT NULL, level_number smallint NOT NULL CHECK (level_number IN (1,2,3)),
  alias text NULL,                    -- sin efecto funcional (§3)
  UNIQUE (id, org_id), UNIQUE (org_id, area_id, level_number),
  FOREIGN KEY (area_id, org_id) REFERENCES areas(id, org_id));

CREATE TABLE level_area_access (      -- la matriz dispersa; fila presente = acceso
  id uuid PRIMARY KEY, org_id uuid NOT NULL REFERENCES orgs(id),
  subject_kind text NOT NULL CHECK (subject_kind IN ('level','admin')),
  subject_level_id uuid NULL,
  area_id uuid NOT NULL,
  sensitivity text NOT NULL CHECK (sensitivity IN ('publico_interno','restringido','confidencial')),
  granted_at timestamptz NOT NULL DEFAULT now(), granted_by uuid NULL,
  FOREIGN KEY (subject_level_id, org_id) REFERENCES area_levels(id, org_id),
  FOREIGN KEY (area_id, org_id) REFERENCES areas(id, org_id),
  CONSTRAINT level_area_access_subject_shape CHECK (
      (subject_kind = 'level' AND subject_level_id IS NOT NULL)
   OR (subject_kind = 'admin' AND subject_level_id IS NULL)));
CREATE UNIQUE INDEX level_area_access_level_uq
  ON level_area_access (subject_level_id, area_id, sensitivity) WHERE subject_level_id IS NOT NULL;
CREATE UNIQUE INDEX level_area_access_admin_uq
  ON level_area_access (org_id, area_id, sensitivity) WHERE subject_kind = 'admin';

CREATE TABLE platform_permission_grants (  -- 5 de nivel + los de Admin; fila = habilitado
  id uuid PRIMARY KEY, org_id uuid NOT NULL REFERENCES orgs(id),
  subject_kind text NOT NULL CHECK (subject_kind IN ('level','admin')),
  subject_level_id uuid NULL, permission_key text NOT NULL,
  FOREIGN KEY (subject_level_id, org_id) REFERENCES area_levels(id, org_id),
  CONSTRAINT ppg_subject_shape CHECK (
      (subject_kind = 'level' AND subject_level_id IS NOT NULL)
   OR (subject_kind = 'admin' AND subject_level_id IS NULL)));
CREATE UNIQUE INDEX ppg_level_uq ON platform_permission_grants (subject_level_id, permission_key)
  WHERE subject_level_id IS NOT NULL;
CREATE UNIQUE INDEX ppg_admin_uq ON platform_permission_grants (org_id, permission_key)
  WHERE subject_kind = 'admin';

ALTER TABLE users
  ADD COLUMN is_admin boolean NOT NULL DEFAULT false,
  ADD COLUMN level_id uuid NULL,
  ADD COLUMN subarea_id uuid NULL,
  ADD FOREIGN KEY (level_id, org_id) REFERENCES area_levels(id, org_id),
  ADD CONSTRAINT users_subject_shape CHECK (is_admin <> (level_id IS NOT NULL));

ALTER TABLE conversations
  ADD COLUMN scope_kind text NOT NULL DEFAULT 'area' CHECK (scope_kind IN ('area','general')),
  ADD COLUMN area_id uuid NULL,
  ADD CONSTRAINT conversations_scope_shape CHECK (
      (scope_kind = 'area' AND area_id IS NOT NULL)
   OR (scope_kind = 'general' AND area_id IS NULL));
```

Cada tabla nueva: `ENABLE` + `FORCE ROW LEVEL SECURITY`, policy `tenant_isolation_*` con el lenguaje
exacto de `20260824_0003:92-99` (`NULLIF(current_setting('app.current_org_id', true), '')::uuid`),
`GRANT` a `mobeats_app`, y alta en `_TENANT_TABLES` (`20260603_0001:186,198`).

**PR2b** dropea `role_grants`, el enum `Role`, `permission_resolution.py` y
`conversations.collection_id` (ya sin índice que la nombre).

---

## Resolución por request — una consulta, ≤300 filas

```sql
SELECT c.id, c.area_id, c.sensitivity
FROM collections c
JOIN level_area_access g
  ON g.org_id = c.org_id AND g.area_id = c.area_id AND g.sensitivity = c.sensitivity
WHERE c.org_id = :org AND c.sensitivity IS NOT NULL
  AND ( (:level_id::uuid IS NOT NULL AND g.subject_level_id = :level_id)
     OR (:is_admin AND g.subject_kind = 'admin') )
  AND (:area_id::uuid IS NULL OR c.area_id = :area_id)   -- scope 'area'
```

El usuario tiene **un solo** `(área, nivel)`, así que su conjunto de grants es a lo sumo
`n_áreas × 3` y en la matriz real ~12% denso. Con 100 áreas: ≤300 filas, indexadas por
`level_area_access_level_uq`. `/me` no es camino caliente y `/query` paga una consulta que comparte
transacción con el resto del handler.

```
  JWT ──> users.level_id / is_admin ──> resolve_access_set() ──┬──> MeResponse (áreas + permisos)
                                                               │
                                                               └──> QueryScope.collection_ids
                                                                      │
                                        ┌─────────────────────────────┴───────────────┐
                                        v                                             v
                          retrieval_adapter (ANY(:cids))            opensearch (terms collection_id)
```

**La misma función alimenta los dos consumidores.** Es la garantía estructural contra R1: no hay
forma de que `/me` muestre una sensibilidad que el filtro SQL no aplique, porque no hay dos fuentes.

---

## Impacto en `MeResponse` (`identity.py:29-64`)

```python
class MeResponse(BaseModel):
    org_id: str; status: str; email: str; display_name: str
    is_admin: bool
    level: LevelRef | None            # {area_id, area_name, level_number, alias}
    area_access: list[AreaAccess]     # SOLO áreas con >=1 sensibilidad; [] es válido (§5.3)
    platform_permissions: list[str]
    admin_permissions: list[str]      # incluye siempre el mínimo; vacío si not is_admin
    # RETIRADOS en PR2b: project_ids, roles
```

`AreaAccess = {area_id, area_name, sensitivities: list[str]}`. **Los `collection_id` NO viajan al
frontend**: no los necesita (elige área o General) y mandarlos serían 300 UUIDs por usuario. Los 300
booleanos tampoco viajan: la ausencia es dispersa también en el cable. `authStore.ts` y sus
consumidores pasan de `project_ids` a `area_access` + `platform_permissions`.

Supuesto explícito (la propuesta no lo cierra): `GET /me` sigue con `Depends(get_current_claims)`
sin `require()`, por la razón de `identity.py:6-10`.

---

## Cambios de archivo

| Archivo | Acción | Qué |
|---|---|---|
| `.../postgres/versions/` (2 migraciones) | Crear | Rename+índices; áreas/niveles/grants |
| `.../postgres/retrieval_adapter.py:44-53` | Modificar | `collection_id = ANY(:cids)` |
| `.../rag/nodes/retriever.py:7,68,80-83` | Modificar | El invariante *"EXACTLY {org_id, project_id}"* deja de valer; pasa a conjunto |
| `.../adapters/search/opensearch_adapter.py:382-397` | Modificar | `terms` para listas + rechazo de filtro de colección ausente |
| `.../api/dependencies/rbac.py` | Modificar | `require_scope()` nuevo; `require()` intacto |
| `.../api/routers/query.py:213,283-294,306-316` | Modificar | Sale `require()`, sale el `SELECT 1`, entra `scope_kind`/`area_id` |
| `.../application/services/access_resolution.py` | Crear | Resolver único (reemplaza `permission_resolution.py`) |
| `.../api/routers/identity.py:29-64` | Modificar | `MeResponse` nuevo |
| `.../api/routers/areas.py`, `levels.py`, `admin_permissions.py` | Crear | UC-A1/A3, UC-R2, UC-R2b |
| `domain/entities/project_role.py`, enum `Role` | Borrar | PR1 / PR2b respectivamente |
| `openspec/specs/rls-multitenancy/spec.md` | Modificar | Delta obligatorio (`:40,:46,:56-61,:67,:117,:155-161`) |

---

## Estrategia de test

| Capa | Qué | Cómo |
|---|---|---|
| Unit | Resolver: P sin R (no fill-down), conjunto vacío, sujeto admin | Tabla de casos con ARCOR/N1 (`P,¬R,C`) como fixture |
| Unit | `opensearch_adapter` emite `terms` y **rechaza** filtro de colección ausente | RED primero |
| Integración | **Destildar una sensibilidad cambia el conjunto de chunks devuelto** | Testcontainers; asserta ids de chunk, no el payload de `/me` |
| Integración | General con conjunto vacío → 0 chunks, 200 | §5.3 |
| Integración | 6 tests RLS reapuntados a `role_grants` (2 CRITICAL cross-tenant) | `20260824_0003:113-119` |
| Integración | Compartir a otro Nivel → error explícito vía API directa | UC-R4 |
| Mutación | `ANY(:cids)` → sin filtro; `terms` → `term` del primer id; el mínimo de Admin | Al final, contra el código que se embarca |
| Guardrail | Todo endpoint protegido usa exactamente uno de los tres `require*` | Generaliza `test_no_protected_endpoint_allows_optional_project_id` |

---

## Threat Matrix

N/A — este cambio no toca comandos de shell, subprocesos, automatización de VCS/PR, clasificación de
archivos ejecutables ni integración de procesos. El riesgo es de **frontera de autorización**, y está
cubierto por la fila de guardrail y las dos de mutación de arriba, no por esa matriz.

---

## Migración / rollout

Sin datos productivos (`openspec/config.yaml:14`, **a confirmar por ejecución**): un solo paso, sin
expand-contract ni vistas de compatibilidad. Rollback = revert del PR; `alembic downgrade` del
rename hereda la clase de pérdida declarada en `20260824_0003:158-160`.

### Corte en PRs — 6 no cierra, son 7

| PR | Contenido | Cambio vs. propuesta |
|---|---|---|
| 1 | Rename + índices finales + retiro de `project_roles` + delta `rls-multitenancy` + 6 tests reapuntados | **Sale el retiro del enum `Role`** (D6) |
| 2a | Migración 2 + resolver + `/me` nuevo. Aditivo: `role_grants` sigue siendo la autoridad | **Nuevo** |
| 2b | Los 13 endpoints con `require()` migran al modelo nuevo; se dropean `role_grants` y `Role` | **Nuevo** |
| 3 | Eje de sensibilidad en retrieval + General (`require_scope`) | 4R |
| 4 | Proyectos personales + pin | igual |
| 5 | Compartir por Área+Nivel | igual |
| 6+ | Las 4 pantallas | igual |

PR2 se parte porque juntar "modelo nuevo" con "13 endpoints cambian de autorización" en un solo PR
hace irrevisable justamente el cambio de frontera de seguridad.

---

## Preguntas abiertas

- [ ] §5.4 — "fuentes propias": ¿en qué colección aterriza una fuente que sube un Miembro? El modelo
      obliga a elegir una de las 3 sensibilidades; no hay lugar para "ninguna".
- [ ] §7.4 — reglas del pin (máximo, orden, si es permiso). No bloquea el modelo de acceso.
- [ ] UI de "Acceso a otras áreas" a escala 100 (búsqueda, paginación, default explícito).
- [ ] Los `permission_key` exactos de los 5 permisos de nivel y de los de Admin: el requerimiento
      los enumera en prosa (§3) y cierra con "etc.". `sdd-spec` debería fijarlos como enum.
- [ ] ¿La conversación en curso re-resuelve el conjunto en cada turno? Este diseño dice **sí**
      (el snapshot es solo al compartir); confirmar que no contradice el spec.
---

## Addendum 1 (2026-09-03) — el eje de identidad de `conversations`

> **Este addendum existe porque el diseño original subestimó un costo.** La unidad 3.5 (persistir el
> modo General) se declaró implementable con `scope_kind`/`area_id` y `collection_id` nullable. No lo
> es sin mover el eje de identidad, y eso se descubrió en `apply`, no acá.

### El problema, probado por ejecución

**Ocho sentencias de `conversation_repository.py` identifican la conversación por el par
`(id, collection_id)`**: `find_own:163`, `insert:176`, `touch`, `list_own:262`, `get_turns`, el
`PATCH` de título, el `DELETE` y `share`.

Una conversación en modo General tiene `collection_id IS NULL` — no pertenece a una carpeta, cruza
todas las áreas a las que el Nivel tiene acceso. Una sonda contra Postgres devolvió:

```
PAIRED_PREDICATE=0   BY_ID_ALONE=1
```

O sea que una conversación General **se crearía y quedaría ilegible, incontinuable, inrenombrable,
imborrable e incompartible: un 404 a su propio dueño**, con los tests de creación en verde. El
síntoma no sería un error al escribir, sería la ausencia al leer.

### Decisión

**El eje de identidad de `conversations` pasa de `(id, collection_id)` a `(id)`, bajo la RLS de
`owner_user_id` que ya existe.**

El fundamento no es la conveniencia: `id` es UUID PK, y **el propio docstring del módulo
(`conversation_repository.py:74-85`) llama a la cláusula de colección *defense-in-depth*, no
identidad**. Quitarla no debilita la identificación — quita una segunda capa que la RLS de
propietario ya cubre para el eje de pertenencia.

La política vigente (`tenant_owner_isolation_conversations`) filtra por `org_id` **y**
`owner_user_id`, así que una conversación sigue siendo inalcanzable para otro tenant y para otro
usuario sin el par de colección.

### Alternativa descartada

**Un centinela en `collection_id`** para que el par siga cerrando. Es exactamente la **fila
mentirosa** que el ADR-040 rechazó al descartar `subareas` como nombre: una fila que existe solo
para que un predicado pase, sin significar nada. Y el costo se paga después, cuando alguien lea esa
colección y trate de averiguar qué contiene.

### Radio de impacto

| Superficie | Detalle |
|---|---|
| Sentencias SQL | 8 en `conversation_repository.py` |
| Firmas de puerto | 6 en `ports/conversation_repository_port.py` |
| Endpoints | los 5 de conversación. Su `require()` resuelve el `project_id` del **path**, así que su guard cambia |
| Compartir | el camino de `share_as_copy` |
| Frontend | los hooks de conversación |

### Consecuencia de orden

**Esto va antes de PR5.** Compartir exige coincidencia exacta de Área **y** Nivel, y una
conversación General no tiene una sola área. Construir PR5 antes de fijar esta representación sería
escribir su predicado de autorización contra algo que todavía no existe.

### Una contradicción preexistente que este addendum NO resuelve

`ix_conversations_owner_activity` está keyeado por persona desde PR1, mientras el listado sigue
siendo por colección. **El índice y el endpoint ya se contradicen**, y no lo introdujo este cambio.
Mover el eje de identidad los reconcilia como efecto secundario, pero conviene decirlo: la
reconciliación es un beneficio, no el objetivo.

---

## Addendum 2 (2026-09-03) — `conversations.collection_id` queda LEGADO

> **Este addendum existe porque la decisión vivía SOLO en la conversación del orquestador**, y una
> decisión que vive solo en una conversación es exactamente cómo nace un MUST colgado. Este ciclo ya
> lleva ocho instancias de esa clase.

### La decisión, tomada por el usuario

**Una conversación en modo Área lleva `collection_id IS NULL`, igual que una General.** Solo existen
dos scope kinds (`area`, `general`). Un área abarca N carpetas —sus 3 niveles de sensibilidad— y
elegir UNA para guardarla en la fila es la **fila mentirosa** que el ADR-040 rechazó. El scope
honesto es el par `(scope_kind, area_id)`, y es el que la unidad 3.5 persiste.

**Consecuencia directa: `conversations.collection_id` queda LEGADO.** Poblado en las filas
históricas —las creadas antes de PR3c—, y **NULL en toda fila nueva**. No se dropea la columna en
este cambio: las filas viejas la tienen poblada y su valor sigue siendo el único scope que
declararon.

Dónde deja de ser el eje, ya embarcado por la unidad A (`0725721`):

- **Identidad**: los siete predicados de `conversation_repository.py` identifican por `id` solo.
- **Listado**: la unidad 3.5 lo convierte en un **filtro opcional**, no en la partición
  (`conversation-endpoints §listado-de-conversaciones-propias-por-persona-ordenado-por-actividad`).
- **Escritura**: `_INSERT_CONVERSATION_SQL` deja de recibir un valor desde `/query`; la columna
  queda NULL y el scope va en `scope_kind`/`area_id`.

### El predicado de compartir de PR5 pasa a ser Área+Nivel, NO colección

Y esto reencuadra un fix que la unidad A **acaba de embarcar**. `_FIND_OWN_FOR_SHARE_SQL:419`
proyecta el `collection_id` de la fila origen, y `share_as_copy` verifica al destinatario contra ÉSE
y no contra el path — el cierre del downgrade de sensibilidad que la unidad A encontró.

**Ese fix es TRANSICIONAL, y las dos mitades de la frase importan:**

1. **Protege las filas viejas.** Una conversación creada antes de PR3c tiene `collection_id`
   poblado, y ese valor sigue siendo el único scope que la fila declaró. Sin el fix, compartirla
   desde el path de una colección de sensibilidad menor degradaba la copia.
2. **Queda superado para las filas nuevas.** Una fila nueva tiene `collection_id IS NULL`, así que
   no hay colección origen contra la que verificar: el predicado que PR5 tiene que construir se
   apoya en `(scope_kind, area_id)` más el Nivel del destinatario.

**NO se toca en este cambio.** Retirarlo ahora dejaría a las filas históricas sin la única guarda
que tienen, y construir ya el predicado Área+Nivel es el trabajo de PR5, no de PR3c. Lo que queda
escrito es que es transicional, para que PR5 no lo lea como el eje definitivo ni lo borre sin
reemplazo.
