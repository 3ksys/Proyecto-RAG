# Análisis de implementación — eje de acceso Área × Sensibilidad

> [!WARNING]
> **Documento superado.** Las definiciones de Área / Sub-área / Sensibilidad de este archivo fueron
> reemplazadas por el requerimiento MVP1 de Tekiio de Septiembre 2026. Ante cualquier conflicto,
> gana la versión nueva:
>
> - [casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md](../requirements/casos-de-uso-areas-proyectos-roles-tekiio-v1.0.0.md)
> - [matriz-roles-permisos-por-area-tekiio-v1.0.0.md](../requirements/matriz-roles-permisos-por-area-tekiio-v1.0.0.md)
>
> Se conserva como registro histórico del razonamiento, **no como línea base**.

| | |
|---|---|
| **Versión** | 1.1.0 |
| **Fecha** | Agosto 2026 |
| **Estado** | Draft — pendiente de validación con analistas y de frames de Figma |
| **Requerimiento** | [modelo-roles-permisos-tekiio-v1.0.0.md](../requirements/modelo-roles-permisos-tekiio-v1.0.0.md) |
| **Estructura de Drive** | [propuesta-estructura-drive-sensibilidad.md](propuesta-estructura-drive-sensibilidad.md) |
| **Clasificación** | Confidencial |
| **Alcance** | Cómo implementar el modelo de roles y permisos de Tekiio sobre la plataforma actual |

> **Qué es este documento.** El análisis técnico previo al ciclo SDD. No es una especificación: no
> contiene requirements normativos ni escenarios. Su trabajo es que la discusión sobre entidades,
> servicios y pantallas arranque desde el estado real del código y no desde supuestos.
>
> Cada afirmación sobre el estado actual fue **verificada leyendo el árbol**, y se cita el archivo y
> la línea. Donde no se pudo verificar, dice explícitamente que es una pregunta abierta.

---

## 1. Por qué esto no es "agregar un campo"

La plataforma tiene hoy **dos ejes** de aislamiento. El requerimiento introduce un **tercero**.

| Eje | Estado | Dónde se aplica |
|---|---|---|
| `org_id` | ✅ existe | RLS de Postgres vía GUC `app.current_org_id` |
| `project_id` | ✅ existe | `WHERE` explícito + RBAC de aplicación |
| **Área × Sensibilidad** | ❌ **el nivel no existe en ninguna capa** | — |

Verificado: no hay campo de sensibilidad, clasificación ni nivel en `sources`, `chunks`, el mapping
de OpenSearch ni el frontend. El eje **coexiste** con los dos existentes; no reemplaza el RBAC por
proyecto.

Nótese además que el PRD ([prd-knowledge-platform-v1.0.0.md](../requirements/prd-knowledge-platform-v1.0.0.md))
**no menciona sensibilidad, áreas, clasificación ni niveles de acceso en ninguna línea**. Como
`openspec/config.yaml` → `rules.proposal` exige trazabilidad a una sección del PRD, el documento de
Tekiio pasa a ser esa fuente de trazabilidad.

---

## 2. Lo que ya está construido

La rama `feat/identity-authz-and-areas` se mergeó a `dev` y trae buena parte del sustrato:

| Ya existe | Dónde |
|---|---|
| Tabla `areas` (`id`, `org_id`, `name`) + RLS + `tenant_isolation_areas` | [20260824_0003](../../apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/versions/20260824_0003_d1e2f3a4b5c6_areas_and_role_grants_scope.py) |
| `projects.area_id` + FK compuesta `(area_id, org_id)` + `projects_area_idx` | idem |
| `role_grants` con alcances `org` / `area` / `collection` | 20260824_0002 + _0003 |
| Autorización resuelta **desde Postgres por request**, no desde el token | [identity_port.py](../../apps/backend/src/mobeats_kb/ports/identity_port.py), `identity_adapter.py` |
| `routers/users.py`, `routers/identity.py` (`GET /me`) | [api/routers/](../../apps/backend/src/mobeats_kb/api/routers/) |
| Pantalla de usuarios **real**, ya no mock | `app/(app)/users/page.tsx` + `lib/api/useUsers.ts` |

### 2.1 El mapeo que simplifica todo: Área = `areas`, Sub-área = `projects`

El §3 del requerimiento titula sus columnas *"Área | Sub-áreas | Fuentes típicas | Nivel"*. Ese
vocabulario mapea directo:

| Requerimiento | Repo | UI hoy |
|---|---|---|
| **Área** (ARCOR, Tecnología, …) | tabla `areas` | — |
| **Sub-área** (Roll Out, Template, …) | tabla `projects` — el `collection` del backend | "Proyecto" |
| Fuentes típicas | `sources` | "Documento" |
| **Nivel P/R/C** | ❌ | ❌ |

**La jerarquía Área → Sub-área ya está construida**: es `areas` → `projects.area_id`, con
profundidad exactamente 2 — la que el requerimiento describe.

Y `role_grants` ya tiene los tres alcances que el §4 necesita. Verificado en `20260824_0002:225-235`
(`collection_id uuid NULL`, `FOREIGN KEY (collection_id, org_id) REFERENCES projects(id, org_id)`) y
el CHECK de forma en `20260824_0003:124-133`:

```sql
   (scope_type = 'org'        AND area_id IS NULL     AND collection_id IS NULL)
OR (scope_type = 'area'       AND area_id IS NOT NULL AND collection_id IS NULL)
OR (scope_type = 'collection' AND area_id IS NULL     AND collection_id IS NOT NULL)
```

Es decir **Dirección / Área / Sub-área**.

**Consecuencias, todas reducciones de alcance:** no hace falta `parent_area_id`, ni CTE recursivo, ni
tope de profundidad, ni test de ciclos. Y **no hace falta `area_id` en `sources` ni en `chunks`**:
`project_id` ya existe `NOT NULL` en las dos, y un grant de Área se expande a la lista de sus
sub-áreas con **la misma query que `identity_adapter._fetch_org_collections` ya hace hoy**.

**La única columna nueva en `sources` y `chunks` es `sensitivity`.**

### 2.2 El §3 confirma que el eje correcto es la sub-área, no el área

En tres filas el nivel C aplica a un **subconjunto** de las sub-áreas:

| Área | Sub-áreas con acceso amplio | Sub-áreas con C |
|---|---|---|
| Tecnología | Producto, Desa, QA, Aplicaciones y Seguridad, IA & Microproductos | **solo Aplicaciones y Seguridad** |
| Talento Humano | RRHH, Selección, Capacitaciones | **solo RRHH, Selección** |
| Adm y Finanzas | Finanzas, Administración | **solo Finanzas** |

Colgar el nivel del **área** le daría a todo Tecnología acceso a configuraciones de seguridad.
Filtrar por sub-área es lo que el requerimiento pide, no una elección de conveniencia.

---

## 3. La colisión que hay que evitar

El `areas` existente y el del requerimiento **tienen el mismo nombre y distinto trabajo**: el
existente es un **alcance de grant que agrupa proyectos**; el del requerimiento **etiqueta
contenido**. Se reusa la tabla (un solo organigrama), pero hay una incompatibilidad de reglas.

En [permission_resolution.py:90-99](../../apps/backend/src/mobeats_kb/application/services/permission_resolution.py):

```python
# STRICTLY more specific replaces; equal-or-less-specific never does.
if current is None or rank > current[0]:
    resolved[collection_id] = (rank, grant.role)
```

Es **el más específico REEMPLAZA**, elegido a propósito para que un `viewer` acotado *degrade* a un
`org_admin` amplio — el docstring rechaza explícitamente "el más permisivo gana". El requerimiento
pide lo contrario: **un usuario tiene varios roles y sus grants se UNEN**.

**Meter la sensibilidad dentro de `role_grants` haría que un rol acotado revoque en silencio
visibilidad que un rol amplio otorgó.**

Por eso las tablas del nivel son propias. Y no es duplicación: `role_grants` responde *"qué rol RBAC
tiene este usuario en qué alcance"* y combina por **especificidad** (correcto para acciones); la
dimensión nueva responde *"hasta qué nivel puede LEER"* y combina por **unión** (correcto para
visibilidad). Dos preguntas con reglas opuestas piden dos mecanismos. Lo que sí se reusa es la
**forma del alcance**.

---

## 4. Modelo de datos propuesto

1. `access_roles (id, org_id, name)` — los 11 roles del §4.
2. `access_role_grants (id, org_id, access_role_id, scope_type, area_id NULL, collection_id NULL, level CHECK IN ('P','R','C'))`
   — la matriz. Copia el trío de alcances de `role_grants` y su CHECK de tres ramas, más
   `level='P'` ⇒ alcance `org` (P es global por definición del §2). Índices únicos **parciales**, no
   `UNIQUE`, por el motivo NULLS-distinct ya documentado en el repo.
3. `user_access_roles (org_id, user_id, access_role_id, granted_at, granted_by NULL)` — copia la
   forma de auditoría que `role_grants` ya tiene.
4. `sources.sensitivity NOT NULL CHECK IN ('P','R','C')`.
5. `chunks.sensitivity NOT NULL CHECK IN ('P','R','C')`.
6. **`documents (id, org_id, project_id, source_id, …)` — tabla nueva**, y `chunks.document_id`.

### 4.1 Por qué hace falta `documents`

La jerarquía acordada (ver [propuesta de estructura de Drive](propuesta-estructura-drive-sensibilidad.md))
tiene **cinco niveles**, y el schema tiene cuatro:

| Modelo acordado | Tabla | Estado |
|---|---|---|
| Área | `areas` | ✅ |
| Sub-área | `projects` | ✅ |
| Carpeta de fuente — **lleva el nivel** | `sources` | ✅ (gana `sensitivity`) |
| Archivo | `documents` | ❌ **no existe** |
| Fragmento | `chunks` | ✅ (gana `sensitivity`) |

Hoy un archivo **solo existe como el string `chunks.source_url`** repetido en cada fragmento — no hay
entidad `document` en `domain/entities/`. Con fuente = carpeta, eso rompe tres cosas:

1. **La re-ingesta es todo-o-nada por carpeta.** `soft_delete_active_chunks(source_id)` hace
   `UPDATE deleted_at=now() WHERE deleted_at IS NULL` **por `source_id`**. Si cambia un archivo de una
   carpeta de cincuenta, se re-embeddean los cincuenta. Con sincronización automática ese es el costo
   de cada corrida.
2. **No se puede dar de baja un archivo.** Sin fila, habría que borrar fragmentos matcheando el
   string `source_url`.
3. **No se pueden contar documentos.** La columna "Fragmentos" cuenta `chunks`; contar documentos
   sería `COUNT(DISTINCT source_url)`.

**Por qué ahora y no después:** ya se decidió purgar y reingestar el corpus, así que agregar
`documents` **no tiene backfill**. Agregarlo más tarde significa meter una FK nueva en `chunks` —la
tabla más grande— y backfillear `document_id` desde un string. Sale gratis hoy.

**Lo que ya encaja sin migración extra:** `source_url` es campo **del fragmento**, no de la fuente
([chunk.py:28](../../apps/backend/src/mobeats_kb/domain/entities/chunk.py#L28)), así que una fuente
puede abarcar muchos archivos y cada fragmento cita el suyo.

**Nota de alcance:** la ingesta de Drive **no está implementada** (`workers/ingest.py:20` — *"no real
google_drive/openproject download"*); el único camino real es `manual` vía `storage_key`. `documents`
se llena igual con la subida manual —un archivo, un documento— así que la tabla no espera al worker.

**Tres tablas y no una de grants por-usuario** porque el §4 es explícito: *"los permisos se definen
por rol, no por persona"*. Una tabla por-usuario haría que "cambiar qué ve el rol Tecnología" sea un
update de N filas, y garantiza divergencia.

**Por qué `sensitivity` va denormalizado en `chunks`** y no se lee de `sources` con un JOIN: **una
política RLS no puede pagar un JOIN** — un subquery a `sources` dentro de `USING` corre por cada
candidato *y* se filtra a su vez por `tenant_isolation_sources`, dando evaluación de políticas
anidada en el camino caliente.

**Decisión tomada: se purga y se reingesta.** El corpus actual se elimina y se reingesta con el nuevo
diseño, por prioridad de esquema. Eso elimina el problema más caro del cambio: `sensitivity` nace
`NOT NULL` sin backfill, sin columnas nullable, sin cola de clasificación y sin reindex de OpenSearch
legacy. Verificado que purgar **no rompe conversaciones persistidas**:
`conversation_messages.sources` es `jsonb` denormalizado **sin FK a `chunks`**
([20260820_0001:161](../../apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/versions/20260820_0001_f7a8b9c0d1e2_create_conversations.py#L161));
lo único que queda colgado son las citas viejas.

**Reclasificar sin reingestar queda fuera de v1**: `SearchPort` no tiene `update_by_query` y
`ChunkRepositoryPort` es pura-escritura por ISP. En v1, reclasificar = reingestar. Y una fuente de
sensibilidad mixta se **parte en dos**.

---

## 5. Resolución de grants

- **El token no lleva nada nuevo.** La identidad ya se resuelve desde Postgres por request; agregar
  el alcance de contenido es **un `SELECT` más dentro del `async with` que ya existe**. Contra un
  `POST /query` que después gasta segundos en el LLM, es ruido.
- **Consecuencia buena:** `keycloak-realm`, `oidc-jwks-validation` y `frontend-auth` no necesitan
  delta. Reducción real de blast radius.
- **`C ⇒ R` se resuelve en la función pura**: `subareas_r = grants_r ∪ grants_c`. Una línea, un test,
  monótona, y la política no necesita lógica de subsunción. Confiar en que el dato lo cumpla es el
  "guard verde por coincidencia" que este repo persigue.
- **El alcance se expande al resolver, nunca en SQL.** Sin CTE recursivo: la jerarquía es de dos
  niveles, y cualquier recorrido dentro de `USING` correría por cada candidato del ANN.
- **Semántica de UNIÓN**, distinta del `resolve_effective_grants` existente, y dicho normativamente
  para que nadie "unifique" los dos resolvers después.

### 5.1 Cómo se relacionan los roles de un usuario con lo que puede consultar

Son **dos compuertas independientes**, y hay que tenerlas separadas para razonar sobre esto.

```
COMPUERTA 1 — ¿a qué sub-áreas llego? (existe hoy)

users
 └─ role_grants (scope_type: org | area | collection, role)
     └─ resolve_effective_grants()        ← el MÁS ESPECÍFICO REEMPLAZA
         └─ {sub_area_id: role}
             ├─ project_ids   → qué sub-áreas EXISTEN para el usuario
             └─ roles         → qué puede HACER en cada una (READ/WRITE/DELETE/ADMIN)

COMPUERTA 2 — ¿qué leo dentro de ellas? (lo que agrega el requerimiento)

users
 └─ user_access_roles → access_roles → access_role_grants (alcance, nivel P/R/C)
     └─ resolve_content_scope()           ← UNIÓN entre roles, C ⇒ R
         └─ {sub-áreas con R}, {sub-áreas con C}
             └─ GUCs → política RLS sobre chunks y sources
                 └─ qué FRAGMENTOS puede leer
```

Verificado en [identity_adapter.py:142](../../apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/identity_adapter.py):
`project_ids=tuple(effective.keys())` — es decir, **hoy la lista de sub-áreas alcanzables se deriva
de `role_grants`**, expandida hacia abajo. Un grant de alcance Área se convierte en todas sus
sub-áreas; uno de alcance `org`, en todas las del tenant.

**Ejemplo con el rol Tecnología del §4** (R = Tecnología, Service Delivery Management; C = ninguna):

| | Resultado |
|---|---|
| Sub-áreas alcanzables | las 5 de Tecnología + las 3 de Service Delivery = **8** |
| Dentro de ellas, puede leer | contenido **P y R** |
| No puede leer | el C de *"Configuraciones de seguridad, accesos"* — **aunque la sub-área Aplicaciones y Seguridad sí sea alcanzable**. Llega a la sub-área y el fragmento no aparece |

Esa última fila es la que hay que tener clara: **alcanzar una sub-área no es leer todo lo que hay
adentro.** Las dos compuertas se aplican en orden, y la segunda es la que el requerimiento define.

### 5.2 Varios roles por usuario: sí — pero los dos sistemas lo resuelven al revés

El §4 dice *"cada usuario se asigna a uno o más roles"*. Los dos mecanismos difieren justo acá, y es
la razón de fondo por la que son dos y no uno:

| | `role_grants` (hoy) | Roles de acceso (nuevo) |
|---|---|---|
| ¿Varias filas por usuario? | Sí: **una** de alcance `org` + **una por** área + **una por** sub-área (índices `role_grants_org_uq`, `role_grants_area_uq`, `role_grants_collection_uq`) | Sí, sin tope: PK `(user_id, access_role_id)` |
| ¿Cómo combinan? | **El más específico REEMPLAZA.** Por sub-área queda **un** rol ganador | **UNIÓN.** Los alcances y niveles se suman |
| ¿Por qué así? | Para que un `viewer` acotado **degrade** a un `org_admin` amplio | Porque el requerimiento otorga acceso por rol y un usuario acumula roles |

Concretamente: hoy, `org_admin` a nivel org + `viewer` en una sub-área da **`viewer` en esa
sub-área** — el grant angosto gana. Con la semántica del requerimiento, un usuario con los roles
Tecnología y Talento Humano ve **la unión** de lo que cada rol habilita, no lo que habilita el más
angosto.

**Si el nivel se metiera en `role_grants`, un rol angosto revocaría en silencio lo que un rol amplio
otorgó.** Es el motivo por el cual las tablas del nivel son propias.

---

---

## 6. La política RLS — cuatro trampas concretas

```sql
CREATE POLICY sensitivity_chunks ON chunks
    AS RESTRICTIVE            -- (1)
    FOR SELECT                -- (2)
    USING (
        NULLIF(current_setting('app.current_scope_armed', true), '') = '1'   -- (3)
        AND (
              sensitivity = 'P'
           OR (sensitivity = 'R' AND project_id = ANY(string_to_array(
                 NULLIF(current_setting('app.current_subareas_r', true), ''), ',')::uuid[]))  -- (4)
           OR (sensitivity = 'C' AND project_id = ANY(string_to_array(
                 NULLIF(current_setting('app.current_subareas_c', true), ''), ',')::uuid[]))
        )
    );
```

1. **`AS RESTRICTIVE` o el cambio no hace nada.** Postgres **OR-ea** las políticas PERMISSIVE. Una
   política nueva junto a `tenant_isolation_chunks` da `org_match OR sensitivity_match`: la nueva
   queda **completamente bypasseada**. El repo ya se quemó con esto y lo dejó anotado en
   `20260824_0002`. Las RESTRICTIVE se AND-ean, y así los tests 4R de la política de tenant quedan
   intactos.
2. **`FOR SELECT`, no `FOR ALL`, o se rompe la ingesta.** `FOR ALL` reaplica `USING`/`WITH CHECK` en
   INSERT, y el worker construye `Claims(sub="worker", …)` sin GUCs de alcance: su
   `INSERT INTO chunks` sería rechazado. El repo ya tuvo que partir una política por esta razón
   exacta (`20260816_0001`). La alternativa —darle al worker un GUC "ve todo"— crea un god-token
   alcanzable, que es peor.
3. **`sensitivity = 'P'` sin término de GUC no es fail-closed, es fail-open-a-P.** Con los GUCs sin
   setear el predicado se reduce a `sensitivity='P'` y **todo el corpus "público interno" de la
   organización queda legible**. Hace falta una aserción **positiva** (`scope_armed`).
4. **Castear el array, no la columna.** `project_id::text = ANY(...)` inutiliza cualquier índice y
   paga un cast por fila. Con `::uuid[]` a la derecha es un ScalarArrayOp que un btree puede usar. El
   guard de crash va **en el resolver**: canonicalizar UUIDs y nunca emitir elemento vacío, porque
   `''::uuid` levanta excepción → 500 en vez de 0 filas.

**La misma política en `sources`.** Hoy `GET /projects/{id}/sources` lista **nombres y URLs** de toda
fuente del proyecto. Aplicar sensibilidad a nivel chunk sin aplicarla a nivel fuente deja pública
**la existencia y el nombre** de cada documento confidencial.

---

## 7. Un defecto preexistente que este cambio destapa

**El recall del ANN ya está roto hoy.** El SQL de
[retrieval_adapter.py](../../apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/retrieval_adapter.py)
ordena por distancia vectorial y filtra `project_id` **después**. Con pgvector < 0.8 un scan HNSW
rinde a lo sumo `hnsw.ef_search` candidatos (**default 40**), luego filtra, luego `LIMIT k`. Para
`top_k=10` en un proyecto con 2% de los chunks: 40 × 0,02 ≈ **0,8 filas**. Grepeado: **cero
apariciones de `ef_search` o `iterative_scan` en todo el repo**.

**El modo de falla es el peor posible.** `semantic_search` devuelve menos de `top_k`, el generador
recibe contexto flaco, y la respuesta es *"no tengo información suficiente"* — que es un **estado de
producto especificado y legítimo**. El defecto es **indistinguible del comportamiento correcto**: no
loguea, no paginea nada.

**Y por eso nadie lo vio.** En dev, sin índice sobre `project_id` y con tabla chica, el planner elige
seq scan y es **exacto**. Exacto y lento en dev, aproximado y con pérdida en producción, y nada te
dice cuál te tocó.

**Este cambio multiplica la selectividad, y el usuario cuyo retrieval se vacía es justo el de grants
angostos** — la feature de control de acceso degradaría el servicio más para quien más pretende
acotar, y en silencio.

**Fix:** `SET LOCAL hnsw.iterative_scan = 'strict_order'` (pgvector 0.8). `strict_order` y no
`relaxed_order` porque el `score` alimenta el orden de RRF. Verificado en
[variables.tf:47](../../infra/terraform/modules/data/variables.tf#L47): RDS está pineado a `>= 16.5`
*"requerido por pgvector 0.8/HNSW"*, así que en AWS está disponible. **Falta verificar la imagen CNPG
local**; en < 0.8 el `SET` levanta `unrecognized configuration parameter` → **500 en cada query**. Se
lee el `extversion` una vez al inicializar el engine y se gatea el `SET LOCAL`; no try/except por
request.

**El ítem de mayor valor de todo el cambio:** cuando `len(rows) < top_k`, contar cuántas filas había
realmente y emitir `rag.ann_recall_truncated` **más un log WARNING** — no solo un span, porque los
spans están muertos con `otel_enabled=False`, que es el default de dev. Convierte una respuesta
silenciosamente incorrecta en una señal.

**Particionar por `LIST (sensitivity)`** es la respuesta estructural (tres grafos HNSW, el
post-filtro sale gratis) pero exige meter la clave en la PK y reescribir la tabla: **escalación
conocida, no v1**.

### 7.1 El nivel P no entra en la forma actual de la consulta

El §2 define P como *"Público interno — **accesible por cualquier empleado**"*. Pero la consulta es
**de una sola sub-área**, y exige membresía en ella:

- `QueryRequest.project_id: str` — **singular** (`api/schemas/query.py:66`).
- `require(Action.READ)` exige que ese `project_id` esté en `claims.project_ids`, y `project_ids` se
  deriva de `role_grants` (`identity_adapter.py:142`).
- `RetrievalPort.semantic_search(query_vector, project_id, top_k)` — un `project_id`, no una lista.
- La pata léxica igual: `lexical_search` filtra con `{"term": {"project_id": …}}`, un valor.

**Consecuencia concreta:** un usuario del rol Tecnología **no puede consultar el manual de inducción**
(nivel P, sub-área de Talento Humano). No porque el nivel se lo impida —P es para cualquier
empleado— sino porque **el 403 de RBAC ocurre antes de que la sensibilidad se evalúe siquiera**. El
contenido P de un área a la que no pertenece es inalcanzable.

Y esto no es una omisión de este análisis: el `design.md` de la propia rama ya lo declaró fuera de
alcance (`openspec/changes/identity-authz-and-areas/design.md:416-422`) — *"una sola consulta que
barra un área entera. El retrieval es singular en las dos patas… el código de consulta sí. Cambio
aparte."* Lo que cambia es que ahora **el requerimiento lo vuelve obligatorio**: sin esto, el nivel P
existe en el schema y no se puede ejercer.

**Tres salidas, de mayor a menor fidelidad al requerimiento:**

| | Qué implica | Costo / riesgo |
|---|---|---|
| **A. Consulta multi-sub-área** — `project_id` pasa a ser opcional o plural y el retrieval abarca el conjunto habilitado | Es lo que el modelo pide de verdad: la compuerta de visibilidad pasa a ser el nivel, no la membresía | El más caro: toca el puerto, las dos patas del retrieval, el RBAC del endpoint y el frontend. Y **agrava el problema de recall del §7**, porque amplía el universo de candidatos |
| **B. Una sub-área "pública"** donde vive todo el contenido P | Barato, sin cambios de puerto | El contenido P tiene que **mudarse fuera de su área dueña**, y el §3 lo asigna explícitamente a Talento Humano y Adm y Finanzas. Se pierde la atribución y el §3 deja de describir la realidad |
| **C. Membresía universal** — `project_ids` incluye todas las sub-áreas del tenant y la visibilidad la decide **solo** el nivel | Colapsa las dos compuertas en una, que es conceptualmente más limpio | Cambia qué significa `role_grants` y hace que `GET /projects` liste todo a todos. El 403 deja de ser señal |

**Recomendación: A**, porque es la única que deja el §3 describiendo la realidad y no pide mover
contenido de área. Pero **no es gratis y debe entrar al presupuesto del Ciclo 1**, no aparecer a mitad
de camino: es un cambio de firma de puerto en el mismo ciclo que ya es carril Grande.

**Y hay una interacción con el §7 que conviene decir en voz alta:** ampliar el universo de candidatos
del ANN empeora la truncación silenciosa. Si se toma la opción A, el detector de truncamiento
(`rag.ann_recall_truncated` + WARNING) pasa de "el ítem de mayor valor" a **prerequisito**.

---

---

## 8. Dos riesgos que hay que declarar, no resolver

### 8.1 `RAGState.filters` es el peor lugar posible para la autorización

Parece el carril natural y no lo es. `rag/nodes/query_analyzer.py` lo **escribe** desde un tool call
del LLM cuyo schema es `{"type": "object"}` **sin `properties` ni `additionalProperties: false`**, y
`opensearch_adapter.lexical_search` convierte **cada clave** en un `term`. Es un dict arbitrario
influenciable por la pregunta del usuario. **La autorización no pasa nunca por ahí** — claves de
estado dedicadas que el analyzer no pueda escribir.

Relacionado: la pata léxica **no tiene RLS**, su única protección es ese dict. Y `retriever.py` se
**come** las excepciones de OpenSearch y devuelve `[]`. Un usuario de grants angostos durante un hipo
de OpenSearch obtiene retrieval casi nulo y una respuesta plausible.

### 8.2 Las conversaciones son un snapshot: la revocación es prospectiva

`conversation_messages` se aísla por `org_id` + `owner_user_id` y **no puede** llevar término de
sensibilidad: guarda `answer` como copia congelada de contenido que el usuario **sí** podía ver
entonces. **Bajar los grants de alguien no borra el contenido confidencial de sus conversaciones
viejas.**

Recomendación: **declararlo explícitamente en el spec** y dejar el resto como follow-up nombrado. Lo
que no puede pasar es embarcar el eje creyendo en silencio que la revocación es retroactiva.

---

## 9. Estado del frontend y el cuello de botella

`GET /me` es hoy la **única** fuente de permisos: `stores/authStore.ts` decodifica del JWT solo
identidad y trae `org_id`/`project_ids`/`roles` de `/me`; los custom claims del token se ignoran
deliberadamente.

**La cañería para recibir grants de área ya existe. Falta un campo:**

```ts
// types/api.ts:284 — verificado
export interface MeResponse {
  org_id: string;
  status: string;
  project_ids: string[];
  roles: Record<string, string>;
}                    // ← sin `grants`
```

**`MeResponse.grants` es la palanca más barata de todo el cambio.** Un campo aditivo y el frontend
entero puede razonar sobre áreas: `useCan` gana alcance, `ProjectSelector` puede agrupar, la pantalla
de usuarios puede mostrar alcance efectivo. Sin él, cada pantalla nueva pediría sus permisos por
separado. **Empezar por acá, no por las pantallas.**

Y hay una pieza ya tipada que nadie consume: `RoleGrant {scope_type, scope_id, role}`
(`types/api.ts:465`) llega dentro de `UserManagementRow.grants` y **`lib/api/useUsers.ts` lo
descarta**. El dato ya viaja; se tira. Renderizarlo no necesita backend nuevo.

**Ausente, verificado:** cero pantallas, rutas, hooks, stores, selectores o tipos de área; cero
ocurrencias de "Sensibilidad"; `useCan.ts` indexado **solo por `project_id`**; `ProjectSelector` es
un `<select>` plano y `ProjectInfo` es `{id, name}` sin área; sin e2e de usuarios, roles ni áreas.

---

## 10. Estructura organizacional: hoy es una tarea de kubectl

| Concepto | Tabla | API |
|---|---|---|
| `areas` | ✅ | ❌ **cero endpoints** |
| `projects` (sub-áreas) | ✅ con `area_id` | ⚠️ **solo `GET /projects`** |
| `role_grants` | ✅ | ⚠️ **solo lectura** |
| `users` | ✅ | ✅ `GET`/`POST /users`, `GET /users/directory` |

Orgs y proyectos se crean hoy con un Job que hace `INSERT` directo
(`infra/secrets/50-seed-org-project.yaml`), y el primer admin con otro Job. **Convertir eso en
producto es parte del alcance.**

Nótese la asimetría: el backend **devuelve** grants y no deja **cambiarlos**. Se puede shipear la
lectura antes que la escritura, pero mostrar un permiso que la UI no puede editar invita a que
alguien improvise un endpoint. Diseñar las dos mitades juntas aunque se entreguen en dos slices.

---

## 11. Inventario de pantallas

### Existe y está migrado — necesita extenderse

| Pantalla | Qué agregar | Costo |
|---|---|---|
| **Gestión de fuentes** | Columnas **Área** y **Sensibilidad** + filtros; campos requeridos en el modal | Bajo — `COLUMNS` en [SourcesTable.tsx:90-114](../../apps/frontend/components/molecules/SourcesTable.tsx) es una **tabla de datos**, no JSX |
| **Usuarios** | Renderizar los `grants` que ya llegan y se tiran | Bajo-medio |
| **ProjectSelector** | Agrupar por Área con `<optgroup>` | Bajo, pero necesita el área en `ProjectInfo` |

### Existe en Figma, NO migrado — reusar layout, rehacer contenido

Los 3 frames de `roles_y_permisos_section` (9 pts, fuera de alcance desde 2026-08-23). **No se
migran como están:** verificado con captura del frame `943:23176` que modelan un **CMS de
Localizaciones con checklists y cuestionarios** — otro producto.

| | Frames actuales | Requerimiento de Tekiio |
|---|---|---|
| Unidad de permiso | **booleano** por capability | **tres niveles ordenados** P/R/C |
| Agrupación | módulos de producto (CMS, Checklist, Cuestionario) | **Áreas del organigrama** |
| Acceso al contenido | por **carpetas** | por **Área × nivel** |

**Se reusa el layout** —izquierda identidad del rol, derecha tabla de permisos agrupada— que es
exactamente la forma que la matriz necesita: el grupo pasa a ser Área y la columna de checkbox pasa a
ser nivel. Y un patrón transfiere tal cual, ya validado con el cliente: *"ver todas las carpetas"* vs
*"ver carpetas asignadas"* es la distinción **alcance org vs alcance área**.

### No existe en Figma — hay que diseñarlo

| # | Pantalla | Por qué |
|---|---|---|
| 1 | **Estructura organizacional** — árbol Área → Sub-área, con CRUD | `areas` no tiene ni un endpoint |
| 2 | **Sub-áreas** — CRUD y reasignación de área | `projects` es solo `GET` |
| 3 | **Matriz de acceso** — rol × área × nivel | Es el §4 del requerimiento |
| 4 | **Asignación de varios roles a un usuario** | El modal actual tiene **un solo `<select>`** |
| 5 | **Cobertura de clasificación** | Indicador de si el modelo está realmente aplicado |

La clasificación de una fuente **no necesita pantalla propia**: por la decisión de purgar y
reingestar, Área y Sensibilidad son **campos requeridos en la creación**. Es la simplificación más
grande que compró esa decisión.

---

## 12. Recomendaciones de diseño

**La tabla de fuentes se queda plana; el árbol va aparte.** Tentador convertirla en árbol Área →
Sub-área → Fuente. No conviene: la tabla plana con filtros por columna ya está construida, testeada y
tiene su propio ciclo SDD. Convertirla en árbol es una reescritura; agregarle dos columnas es agregar
dos filas a un array. La navegación jerárquica va en el selector y en la pantalla de estructura.

**El nivel se elige al crear, sin default.** Un default en un campo de sensibilidad es exactamente el
mecanismo por el cual un documento confidencial termina marcado como público: nadie elige, y el
formulario elige por vos.

**Las pantallas nuevas se estructuran como el §3.** El cuadro *Área | Sub-áreas | Fuentes típicas |
Nivel* **es** la pantalla de estructura, y el §4 **es** la matriz. Cuando Tekiio revise las
pantallas va a estar mirando su propio cuadro, así que las discrepancias del modelo se ven a simple
vista en vez de esconderse en una traducción nuestra.

**Vocabulario en la UI:** se renombra **"Proyecto" → "Sub-área"** (etiquetas, i18n, `aria-label`s).
`collection` queda término interno del backend, nunca visible. El `<optgroup>` del selector es el
Área y las opciones las Sub-áreas — exactamente el cuadro del §3. Se arregla en el camino el único
mensaje de i18n que hoy dice "colección" (`messages/{es,en}.json:20`), que era el término raro.

---

## 13. Deltas de openspec

**Prerequisito:** `openspec/changes/identity-authz-and-areas/` **sigue sin archivar** con 14 spec
deltas, y `openspec/specs/` no tiene capability `identity-provisioning`. Hoy `dev` corre tablas
`areas`/`role_grants` y dos routers **sin requirement normativo que los describa** — la forma inversa
del "MUST colgado". **Se archiva antes de escribir cualquier delta nuevo.**

**ADDED:** `content-sensitivity-axis` — los tres niveles ordenados, la matriz rol→(alcance, nivel),
unión entre roles, `C ⇒ R` al resolver, la forma RESTRICTIVE-`FOR SELECT` y las propiedades
fail-closed.

**MODIFIED** — requirements que este cambio vuelve **falsos**:

| Capability | Requirement | Por qué |
|---|---|---|
| `hybrid-search-fusion` | *"`filters` NO contiene claves adicionales no documentadas"*, pineado por `test_retriever_passes_multitenant_filters_to_both_searches` | **Prohíbe literalmente** las claves nuevas |
| `opensearch-bm25-indexing` | `metadata-multi-tenant-en-cada-documento` + el mapping | campo `keyword` nuevo |
| `semantic-retrieval` | `...ordenados-por-cosine-similarity-desc` | **`top_k` pasa a ser best-effort** bajo filtro selectivo; sin decirlo, el requirement es falso en producción |
| `chunks-persistence-rls` | migración, `rls-habilitado…`, aislamiento | cambia la lista de columnas; "RLS habilitado" ahora son dos políticas de dos tipos |
| `rls-multitenancy`, `guc-runtime-wiring` | políticas y `set_tenant_guc` | crece el inventario y la lista de statements |
| `query-answering`, `ingestion-pipeline`, `sources-management`, `api-endpoints` | contratos | campos nuevos |
| `identity-provisioning` | contrato del resolver | ahora devuelve el alcance de contenido |

**NO se modifica, y se dice explícitamente:** `rbac-authorization` — `RbacService` queda intacto. La
sensibilidad es visibilidad de fila en retrieval, **no** una `Action`. Escribir en el spec que **no
existe `Action.READ_CONFIDENTIAL`** para que nadie la agregue.

**Puertos:** `RetrievalPort.semantic_search` **mantiene su firma de 3 argumentos**. Meter el alcance
como parámetro mueve el enforcement al texto SQL, y un adapter futuro que lo olvide filtra. Queda en
RLS, donde `NOBYPASSRLS` + `FORCE` hacen que olvidarlo sea imposible. Los campos nuevos van
**aditivos y con default** en `RetrievedChunk`, `ResolvedIdentity` y `Claims` — este último porque
`workers/ingest.py` construye `Claims` posicionalmente, y porque `set_tenant_guc` es la **única**
llamada que arma todos los GUCs.

---

## 14. Descomposición en ciclos

Los carriles están definidos en `CLAUDE.md` (raíz del repo) y se clasifican **por riesgo, nunca por
tamaño**.

**Ciclo 1 — Grande: motor de acceso** (migración + auth + RLS → ciclo completo + 4R)
- `sensitivity` en `sources` y `chunks`; las tres tablas de la matriz reusando el trío de alcances
- `resolve_content_scope` puro (unión, `C ⇒ R`, expansión Área → sub-áreas)
- GUCs + política RESTRICTIVE `FOR SELECT` en `chunks` **y** `sources`
- **`MeResponse.grants`**
- **La decisión del §7.1 sobre el nivel P** — si es la opción A, el cambio de firma del retrieval
  entra en ESTE ciclo, no en otro
- `iterative_scan` gateado por `extversion` + el detector de truncamiento con WARNING
  (**prerequisito**, no mejora, si se toma la opción A del §7.1)
- Tests RLS **negativos**: GUC vacío ⇒ 0 filas; R en sub-área A no ve B; C sin R ve R por la unión;
  el `INSERT` del worker sigue pasando

**Ciclo 2 — Medio: API de estructura y grants** (capabilities nuevas, sin migración ni auth)
CRUD de áreas y sub-áreas; mutación de grants; endpoint de cobertura de clasificación.

**Ciclo 3 — Medio: UI** (1 lente)
Renombre a Sub-área, selector de dos niveles, columnas Área/Sensibilidad, renderizar grants, y las
5 pantallas nuevas. Las mutaciones de grants pasan `onSuccess` **en el call site, no en el hook** —
el repo tiene un CRITICAL registrado de esa clase exacta, y una UI de permisos que miente es peor
que una lista que miente.

**Ciclo 4 — Chico, independiente, hacible ya**
Los 9 pts del flujo de compartir (F.26/F.27/F.28/F.30/F.31 del ledger de Figma), cuyo bloqueo
declarado ya no existe: `GET /users/directory` existe
([users.py:244](../../apps/backend/src/mobeats_kb/api/routers/users.py#L244)). Verificar primero qué
queda, porque `ToastHost.tsx` y `RecipientPickerList.tsx` ya están en el árbol.

**Orden recomendado:** cerrar primero las observaciones de esquema del requerimiento, después los
frames de Figma, y recién ahí abrir el Ciclo 1 — porque es carril Grande con 4R y entrar dos veces
cuesta el doble.

---

## 15. Preguntas abiertas

**Del requerimiento** — las 13 observaciones están en
[modelo-roles-permisos-tekiio-v1.0.0.md §5](../requirements/modelo-roles-permisos-tekiio-v1.0.0.md).
**Once abiertas**, y estas cuatro bloquean esquema:

| Obs. | Pregunta | Qué decide |
|---|---|---|
| 1 | "Procesos y Control Interno" está en el organigrama pero sin rol que lo cubra | Si se agrega un rol o si el área no se ingesta |
| 4 | *"sus proyectos asignados"* — ¿por rol o por persona? | El §4 dice "por rol, no por persona" y esa fila dice lo contrario. Es el único lugar donde el documento se contradice |
| 10 | Regla de combinación con varios roles | **La más importante**: si los analistas asumen unión y la plataforma ya hace lo contrario en el otro eje, un rol angosto revocará en silencio lo que un rol amplio otorgó |
| 13 | El §2 exige aprobación de Dirección/Legal para el nivel C, sin decir quién ni cómo se registra | Si alcanza `granted_by`/`granted_at` como auditoría o hace falta un estado `pending_approval` |

**Técnicas, que el código no puede responder:**

1. **Versión de pgvector en la imagen CNPG local** — todo §7 se bifurca acá.
   `SELECT extversion FROM pg_extension WHERE extname='vector'`.
2. **Si el planner foldea `string_to_array(current_setting(...))::uuid[]` una vez por query o por
   fila.** `current_setting` es `STABLE` así que *debería*, pero requiere
   `EXPLAIN (ANALYZE, VERBOSE)` contra cardinalidad real. Si re-evalúa por fila, la codificación del
   GUC cambia.
3. **Cuál es el valor de `hnsw.max_scan_tuples`** — necesita medición; no hay base en el repo para un
   número.
4. **Cómo se ejerce el nivel P** (§7.1) — la consulta es de una sola sub-área y exige membresía, así
   que hoy el contenido P de un área ajena es inalcanzable. Decide si el retrieval pasa a ser
   multi-sub-área (opción A, recomendada), si el contenido P se muda a una sub-área pública
   (opción B) o si la membresía se vuelve universal (opción C). **Cambia el presupuesto del
   Ciclo 1.**
