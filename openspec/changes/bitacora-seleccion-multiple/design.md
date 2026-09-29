# Design: bitacora-seleccion-multiple

**Carril**: Grande (una decisión de autorización nueva sobre **varias** colecciones por request; sin
migración). **Insumos**: `proposal.md` (P1–P4 ya contestadas) y la exploración
`sdd/selector-multiple-de-colecciones/explore` (Engram 2861). La numeración D1–D9 es la del brief
del orquestador; la tabla del final del proposal remite a estas decisiones.

> **Nota de tamaño**: el skill fija 800 palabras. Se excede a propósito, igual que los designs
> anteriores: `openspec/config.yaml` §rules.design exige ADRs, diagramas e impacto en RBAC.

---

## Enfoque técnico en una frase

Una ruta nueva `GET /drive-sync-events?collection_id=a&collection_id=b`, que **reemplaza** a la
colección-scopeada y se gatea con una quinta factory, `require_admin_subject_many()`. La factory
valida **cada** id contra el conjunto resuelto, exige el sujeto Admin y devuelve el conjunto
autorizado sin duplicados. El handler le pasa ese conjunto al puerto, que lista con
`unnest(...) CROSS JOIN LATERAL` y un `ORDER BY/LIMIT` por rama y otro externo, con el mismo cursor
global `(occurred_at, seq)`. En el frontend, la pantalla monta `CollectionMultiSelector` sobre un
store propio (default `"all"`) y deja de leer y de escribir `collectionStore`.

## Verificaciones contra el brief y el árbol

| # | Afirmación | Veredicto |
|---|---|---|
| **V1** | `seq` sirve como desempate entre colecciones | **Sí.** Es `bigint GENERATED ALWAYS AS IDENTITY` de la tabla (`20260918_0001:216`): una sola secuencia para todas las orgs y colecciones. `(occurred_at, seq)` es un **orden total global** y no hace falta un tercer desempate. No hay `UNIQUE` declarado, pero `GENERATED ALWAYS` rechaza valores explícitos salvo con `OVERRIDING SYSTEM VALUE` |
| **V2** | Cada rama usa `ix_drive_sync_file_events_listing` | **Sin filtro de archivo, sí. Con filtro, no.** El filtro por `file_id` hoy lo resuelve `ix_drive_sync_file_events_file` `(org_id, file_id, occurred_at DESC)`, sin `seq`. Está medido en `test_the_page_boundary_holds_when_the_filter_changes_the_plan` (`test_drive_sync_event_log_listing.py`). El `EXPLAIN` tiene dos variantes (D4) |
| **V3** | Los guards de rutas son los de C5 | **Falta uno.** `test_openapi_exposes_no_manual_sync_trigger_endpoint` (`test_list_sources_endpoint.py:904-909`) barre solo las rutas que contienen `sources` o `collections` **y** `sync`, y ancla sobre `"GET /collections/{collection_id}/drive-sync-events"`. Una ruta bare escapa a ese barrido y además rompe el ancla |
| **V4** | Basta con leer `collection_id` de la query | **No alcanza.** `DriveSyncEventsQuery` tiene `extra="forbid"` (`schemas/drive_sync_events.py:89`). Si el campo no se declara en el modelo, **todo** request responde 422 |
| **V5** | "Un id en blanco da 403" | **Solo si no se construye `CollectionId`.** `CollectionId("")` lanza `ValueError` (`ids.py:37-39`), que termina en 500. La factory nueva valida por pertenencia, y `""` nunca pertenece al conjunto |
| **V6** | `CollectionMultiSelector` sale de otra rama | Ya está en el árbol de esta rama (`components/molecules/CollectionMultiSelector.tsx`, `lib/sourcesSelection.ts`, `stores/sourcesSelectionStore.ts`). No pude verificar si `feat/selector-multiple-de-colecciones` ya está en `dev` |
| **V7** | El spec cita `rbac.py:459` para `require_admin_subject()` | Deriva: la línea ya no es esa (`api-endpoints` §la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin). Se corrige en el delta citando el símbolo, `rbac.py::require_admin_subject` |
| **V8** | Cambiar la selección obliga a vaciar la pila "por corrección" (`drive-sync-event-log:762-765`) | **Con orden total global, un cursor es válido sobre cualquier subconjunto**: pide "lo anterior a `(t, s)`". Vaciar la pila ante un cambio **del usuario** sigue siendo obligatorio (la página "más recientes" dejaría de ser la previa). Ante un cambio **implícito** (el conjunto de vinculadas se achica al refetchear), no vaciarla no produce una página falsa. Ver D8 |

---

## Decisiones arquitectónicas (ADR)

### D1 — Ruta: `GET /drive-sync-events` bare, que reemplaza a la colección-scopeada

| Opción | A favor | En contra |
|---|---|---|
| **(a) Bare con `collection_id` repetido, y se retira la vieja** | Una sola ruta y una sola forma de autorizar. Con una colección, es la misma secuencia | Reescribe `api-endpoints:2291-2293`. Hay que ampliar **tres** guards para que no quede ciega (D2, V3) |
| (b) Mantener la scopeada y sumar la multi | La vieja sigue cubierta gratis | Dos rutas para la misma lectura, con el mismo alcance de autorización. La vieja queda sin llamador de producto (el grep solo encuentra el hook), con tests propios que mantener |
| (c) `/collections/{id}/drive-sync-events?also=b` | Conserva `{collection_id}` | El conjunto es simétrico ("Todas"), y el primer id tendría otro rol. Engaña al guard sin cubrir los ids extra |
| (d) `POST` con cuerpo `{collection_ids}` | Encaja con `_resolve_collection_id` | Es una lectura hecha con un verbo de escritura, y el barrido anti-disparo (V3) la trataría como disparo |
| (e) `/collections/drive-sync-events` | El barrido de V3 la ve | Se lee como la colección "drive-sync-events" y choca con cualquier `GET /collections/{collection_id}` futuro |

**Elegida: (a).** La condición del spec ("colección-scopeada para que el guardrail la cubra") era un
**medio**. El fin es que ninguna ruta de colecciones quede sin guard. D2 mantiene ese fin con un
guard propio de la factory nueva. Retirar la ruta vieja exige un grep de referencias en el mismo
commit: `useDriveSyncEvents.ts`, `lib/pagination.ts:16`, `types/api.ts`, `main.py:212`, los tests
de V3 y de C5, `test_drive_sync_events_api.py`, `test_sources_admin_subject_gate.py`,
`test_drive_sync_events_endpoint.py` y `api-endpoints:2286,2338,2455,2512,2721,2767`.

### D2 — Una factory nueva, `require_admin_subject_many()`, que devuelve el conjunto autorizado

- **Servicio** (`application/services/rbac.py`): `authorize_admin_subject_many(*, profile, collection_ids) -> tuple[str, ...]`.
  1. Lista vacía → `ForbiddenError`. Es un chequeo **explícito**, porque `all(...)` sobre una lista
     vacía da `True`: sin esta rama, la lista vacía pasaría la puerta de pertenencia.
  2. Deduplica y conserva el orden (`dict.fromkeys`).
  3. `_require_collection_in_set` para **cada** id. Es la misma primera puerta, escrita una vez.
  4. `profile.is_admin` o `ForbiddenError`. El orden (pertenencia antes que sujeto) es el mismo que
     en `authorize_admin_subject`.
  5. Devuelve la tupla única. Mismo mensaje genérico, sin oráculo.
- **Dependencia** (`api/dependencies/rbac.py`): `_dep` exige `claims.sub`, lee **solo**
  `request.query_params.getlist("collection_id")` (ni el path ni el cuerpo), **no** construye
  `CollectionId` (V5) y devuelve `AuthorizedCollections(claims, collection_ids)`. El molde es
  `AuthorizedScope`: con la decisión y el conjunto saliendo de la misma llamada, el handler no
  tiene cómo armar otro.
- **Descartadas**: un flag en `require_admin_subject()` (volvería indistinguibles las rutas en una
  auditoría, que es el argumento del docstring de `rbac.py::require_admin_subject`, "Es una TERCERA forma de decision de autorizacion, no un `require()` con un flag"), y **intersecar en silencio** (P3: un id
  ajeno es 403).
- **Cómo lo ven los guards** (`test_require_dependency.py`):
  - `_uses_require_admin_subject_many` busca el prefijo `"require_admin_subject_many."`. El punto
    final evita que se confunda con `"require_admin_subject."`, igual que `:883-887`. Entra en
    `_is_protected` (`:889-894`), que pasa de cuatro factories a cinco. Sin esto,
    `test_every_route_carries_an_authorization_decision` (`:1054`) falla. Es el comportamiento
    correcto y se usa como primera señal RED.
  - El piso `>= 8` (`:1036`) baja a `>= 7`: la bitácora deja `require_admin_subject()`.
  - **Guard nuevo**: `test_every_multi_collection_route_requires_a_collection_id_list`. Toda ruta con
    la factory nueva MUST declarar un parámetro de query `collection_id` requerido de tipo lista.
    Lleva piso `>= 1` y un fixture mal gateado (la factory sin el campo) que el detector reporta.
    Es el hermano de `test_no_protected_endpoint_allows_optional_project_id` (`:982`).
- **`test_sources_routes_require_admin_subject.py`**: el escaneo pasa de `startswith(prefijos)` a
  "prefijo de fuentes **o** `"drive-sync-events" in path`", así que ninguna ruta futura de la
  bitácora escapa. La factory esperada es por superficie (fuentes → `require_admin_subject`,
  bitácora → `require_admin_subject_many`). `_EXPECTED` cambia la sexta ruta. Se suma un fixture de
  bitácora gateada con `require_admin_subject()` a secas, que tiene que salir reportado.
- **V3**: el barrido anti-disparo pasa a "todo path con `sync`" y el ancla pasa a
  `GET /drive-sync-events`.

### D3 — Tope: 50 ids por request, 422 si se supera, y el frontend no lo supera nunca

- `DriveSyncEventsQuery.collection_id: list[str] = Field(max_length=50)`, **requerido** (V4). Es
  requerido por OpenAPI y por el guard de D2. La lista vacía nunca llega al modelo: la dependencia
  corre antes que la validación de la query y responde 403. Por eso **no** se pone `min_length`,
  que sería una rama inalcanzable que ningún mutante puede matar.
- **Orden de respuestas**: 401 → 403 (`sub` vacío, lista vacía, id en blanco, id ajeno, no Admin)
  → 422 (tope, `limit`, cursor). Ninguna forma del request se filtra antes de autorizar.
- **"Todas" viaja como lista explícita**: el cliente la resuelve contra las vinculadas, que es lo
  que ya hace `resolveSelectedCollectionIds`. **Descartado** un `all=true` resuelto en el servidor:
  sería un segundo modo de autorización, y le exigiría al endpoint recalcular "vinculada", que hoy
  deriva `GET /collections`.
- **Por qué 50**: el costo es N × (`limit`+1) filas, con `limit ≤ 200` (`PAGE_SIZE_MAX`). Con 50
  son 10.050 filas en el peor caso cada 30 s. La URL queda en ~2,6 KB, lejos de los 8 KB del buffer
  de línea de ingress-nginx.
- **Frontend**: si la selección resuelta supera 50, no pide y lo dice ("Elegí hasta 50 colecciones
  a la vez"). La constante se repite en `useDriveSyncEvents.ts`, con el mismo criterio que
  `DEFAULT_DRIVE_SYNC_EVENTS_PAGE_SIZE`. Ver "Preguntas abiertas".

### D4 — SQL: `LATERAL` por colección, construido solo con constantes del módulo

```sql
SELECT e.* FROM unnest(CAST(:collection_ids AS uuid[])) AS scope(scope_id)
CROSS JOIN LATERAL (
  <_SELECT_EVENTS> WHERE collection_id = scope.scope_id
  [ AND file_id = :file_id ] [ AND (occurred_at, seq) < (:before_at, :before_seq) ]
  ORDER BY occurred_at DESC, seq DESC LIMIT :limit
) AS e
ORDER BY e.occurred_at DESC, e.seq DESC LIMIT :limit
```

- **Por qué es un merge correcto**: el prefijo de la secuencia global antes del cursor es la unión
  de los prefijos de cada rama. Cada rama aporta a lo sumo `limit+1` filas y el externo toma las
  primeras `limit+1`. `seq` va en los **dos** `ORDER BY` (V1).
- `scope_id`, y no `collection_id`, para que ninguna referencia quede ambigua dentro del `LATERAL`.
- Los ids se bindean como `list[uuid.UUID]`, con el patrón `_uuid_scope` de
  `retrieval_adapter.py:79-96` (medido: asyncpg rechaza un literal `'{a,b}'`).
- **Bucket sin colección** (`unattributed=true`): sigue siendo el statement actual
  `_WHERE_NO_COLLECTION` con el índice parcial, sin `LATERAL`. Es de organización (C2) y **no**
  depende de la selección, pero la selección igual se autoriza completa. **Descartado** mezclarlo
  con las ramas: son los dos motivos medidos de `repository.py:172-181`.
- **Filtro por archivo**: `_AND_FILE` va dentro de cada rama. Por rama, el plan es el de hoy con
  una sola colección (V2). No hace falta índice nuevo.
- **Adaptador**: `collection_ids` vacío → `ValueError`. Si no, un `unnest` vacío devolvería un 200
  sin filas, que es la mentira de "no hay eventos". La deduplicación vive en **un solo lugar**, el
  servicio.
- **Puerto**: `list_events(*, org_id, collection_ids: Sequence[str], ...)` reemplaza al escalar.
  Hay que actualizar `tests/support/drive_sync_doubles.py:378-388`.
- **Plan medido** sobre el string que devuelve `_compose_listing`, con org y volumen propios como
  `test_drive_sync_event_log_listing.py::test_the_unattributed_bucket_walks_the_index_and_never_sorts`, y con `EXPLAIN (ANALYZE, FORMAT JSON)`:
  - Sin filtro: `Nested Loop` sobre `Function Scan` de `unnest`, un `Limit` interno con
    `Actual Loops = N` y `Actual Rows ≤ limit+1`, y un `Index Scan` con
    `ix_drive_sync_file_events_listing`. No hay `Seq Scan`. El único `Sort` está **encima** del
    `Nested Loop`: ordena N×(`limit`+1) filas, no la tabla. Esto es lo que mata el mutante "sin
    `LIMIT` por rama", que en resultados es equivalente.
  - Con filtro de archivo: no hay `Seq Scan`, y por rama el plan tiene los mismos nodos que la
    consulta de una sola colección de hoy.

### D5 — "Última corrida" según P4

Las condiciones que la ocultan no cambian (página no primera, filtro, bucket). Con **una** colección
resuelta se muestra como hoy. Con **dos o más**, muestra `{momento} · identificador {run_id}`
**sin** "N eventos en esta página": cuando la corrida es por unidad de Drive (C3), ese conteo
mezcla colecciones. El rótulo sigue siendo "Última corrida".

### D6 — Columna Colección: un nombre por fila

`DriveSyncEventsTable` y `DriveSyncEventsTableSection` cambian `collectionName: string` por
`collectionNames: Record<string, string>`. Cada fila pinta `collectionNames[event.collection_id]`.
Si el id no está en el mapa, cae al id, con el mismo criterio que `nameOf` de
`CollectionMultiSelector.tsx:108`. El mapa se arma con **todo** el conjunto resuelto y no solo con
las vinculadas, así que una colección que se desvinculó mientras la página estaba abierta no pierde
su nombre. El caso `null` conserva su texto. **Fuera de alcance**: ese texto ("Fuera de toda
carpeta vinculada") es impreciso para `cursor_held` y `budget_starved`, que no tienen archivo. Es
un defecto previo.

### D7 — Selección genérica sin tocar `/sources`

Se crea `lib/collectionSelection.ts` con `CollectionSelection = "all" | string[]` y las cuatro
reglas puras, **movidas** desde `lib/sourcesSelection.ts`. Ese archivo queda como re-export
(`SourcesCollectionSelection = CollectionSelection`), así que `/sources`, sus tests y las citas de
`sources-management:1820-1845` siguen valiendo. `CollectionMultiSelector` importa del módulo neutro.
**Descartado** mover y renombrar todo: son diez archivos de `/sources` (un no-goal) a cambio de un
nombre.

### D8 — Store propio y descarte con aviso (P2, P3)

- `stores/driveSyncLogSelectionStore.ts`, con la clave `mobeats_kb.drive_sync_log_collection_selection`,
  sessionStorage y default `"all"`. **Nunca** importa `collectionStore`, y la página tampoco (C1).
- **Qué se consulta**: `resolveSelectedCollectionIds(selection, linkedIds)`. Un id guardado que ya
  no está vinculado nunca se pide, así que el 403 del servidor queda para requests armados a mano.
- **Aviso** (`role="status"`, no `alert`: P3 dice aviso, no error). Solo aparece con
  `GET /collections` resuelto y con una lista explícita que tiene ids fuera de las vinculadas:
  - si el id está en el conjunto resuelto: "{nombre} ya no tiene carpeta de Drive vinculada y se
    quitó de la selección";
  - si no está: "Una colección que tenías elegida ya no está entre las tuyas y se quitó de la
    selección". No se afirma nada sobre su carpeta porque no se sabe nada de ella, que es el
    criterio de `page.tsx:190-198`.
- **El aviso no escribe el store al renderizar**, porque un `useEffect` que escribe es un bucle
  posible. El aviso sigue visible hasta que el usuario cambia la selección, y en ese momento
  `toggleCollection` o `toggleAllCollections` re-resuelven y los ids viejos desaparecen.
- **Pila de cursores**: `handleSelectionChange` escribe el store y vacía la pila. Un cambio
  implícito no la vacía, y no hace falta (V8).
- **Selección vacía**: "Elegí al menos una colección", sin request, y "Actualizar" deshabilitado
  (`ningun-control-...`, que pasa a hablar de "selección vacía o por encima del tope").

### D9 — Hook, subtítulo y despliegue

- `useDriveSyncEvents({ collectionIds, ... })`: ordena los ids para la URL y para la clave de caché
  (el mismo conjunto da la misma clave). `enabled` exige `0 < n ≤ 50`. **Sin `placeholderData`**:
  con una clave nueva, `data` vuelve a `undefined` y nunca se pinta la página de otra selección.
- **Subtítulo**: con una colección resuelta, su nombre. Con `"all"`, "todas las colecciones
  vinculadas". Si no, "{N} colecciones".
- **Despliegue**: un solo MR con backend y frontend, en el mismo chart. Un bundle viejo abierto le
  pega a la ruta retirada, recibe 404 y muestra "No se pudo leer la bitácora" en cada polling hasta
  que se recarga. Falla visible, no silenciosa, y solo en una pantalla de Admin. **Rollback**:
  revertir los commits. No hay datos; la clave nueva de sessionStorage queda huérfana y es
  inofensiva.

---

## Diagrama de secuencia

```mermaid
sequenceDiagram
    participant P as drive-sync-log/page
    participant H as useDriveSyncEvents
    participant R as GET /drive-sync-events
    participant F as require_admin_subject_many
    participant S as RbacService
    participant PG as Postgres (mobeats_app, RLS)
    P->>P: selection (store propio) ∩ vinculadas → ids; aviso si hay descartados
    P->>H: ids (0 < n ≤ 50), cursor, file_id, limit, unattributed
    H->>R: ?collection_id=a&collection_id=b&limit=50
    R->>F: sub-dependencia (antes de validar la query)
    F->>S: authorize_admin_subject_many(profile, [a, b])
    alt vacía, id ajeno o en blanco, o no Admin
        S-->>R: ForbiddenError → 403
    else ok
        S-->>F: (a, b) únicos
        R->>R: valida la query (tope 50 → 422), decodifica el cursor (422)
        R->>PG: set_config(org); unnest ⋈ LATERAL (ORDER BY/LIMIT por rama) → ORDER BY/LIMIT
        PG-->>R: limit+1 filas → página + next_cursor
    end
```

## Multi-tenancy y RBAC

| Aspecto | Cómo se cumple |
|---|---|
| RLS | El `LATERAL` corre como `mobeats_app` bajo `set_config`, y la política aplica en cada rama. `org_id` es la primera columna del índice, igual que hoy |
| Pertenencia | **Cada** id pasa por `_require_collection_in_set`. Ser Admin no saltea la puerta |
| Sin intersección silenciosa | Un id ajeno da 403 y nunca un recorte (P3). La lista vacía da 403 |
| Sin permiso nuevo | Solo el sujeto Admin (`api-endpoints:2291`, `:2463`) |
| Bucket | Sigue siendo de organización y solo para el Admin. No cambia |

## Cambios de archivos

| Archivo | Acción | Decisión |
|---|---|---|
| `apps/backend/src/mobeats_kb/application/services/rbac.py` | Modificar | `authorize_admin_subject_many`; docstring de las rutas que usa cada una — D2 |
| `apps/backend/src/mobeats_kb/api/dependencies/rbac.py` | Modificar | `require_admin_subject_many`, `AuthorizedCollections`; docstring (cinco factories) — D2 |
| `apps/backend/src/mobeats_kb/api/schemas/drive_sync_events.py` | Modificar | `collection_id: list[str]` con `max_length=50` — D3 |
| `apps/backend/src/mobeats_kb/api/routers/drive_sync_events.py` | Modificar | Ruta bare, se retira la vieja, docstring — D1 |
| `apps/backend/src/mobeats_kb/api/main.py` | Modificar | Comentario `:212-218` — D1 |
| `apps/backend/src/mobeats_kb/ports/drive_sync_event_log_port.py` | Modificar | `collection_ids` — D4 |
| `.../postgres/drive_sync_event_log_repository.py` | Modificar | Constantes `LATERAL`, `_compose_listing`, `ValueError` si está vacío — D4 |
| `apps/backend/tests/support/drive_sync_doubles.py` | Modificar | Firma del doble |
| `apps/backend/tests/unit/test_require_dependency.py` | Modificar | `_is_protected`, piso `>= 7`, guard nuevo con fixture — D2 |
| `apps/backend/tests/unit/test_sources_routes_require_admin_subject.py` | Modificar | Escaneo por substring, factory por superficie, `_EXPECTED`, fixture — D2 |
| `apps/backend/tests/unit/test_list_sources_endpoint.py` | Modificar | Barrido anti-disparo y ancla (V3) |
| `apps/backend/tests/unit/test_require_admin_subject_many.py` | Crear | Factory y servicio (tabla de tests) |
| `apps/backend/tests/unit/test_drive_sync_events_endpoint.py`, `tests/integration/test_drive_sync_events_api.py`, `tests/integration/test_sources_admin_subject_gate.py` | Modificar | Ruta nueva |
| `apps/backend/tests/integration/test_drive_sync_event_log_listing.py` | Modificar | Los tests de N=1 migran a `collection_ids=[c]` **sin tocar sus aserciones**, que son la prueba de "idéntico con una". Se suman los de varias colecciones y los `EXPLAIN` — D4 |
| `apps/frontend/lib/collectionSelection.ts` | Crear | D7 |
| `apps/frontend/lib/sourcesSelection.ts` | Modificar | Re-export — D7 |
| `apps/frontend/components/molecules/CollectionMultiSelector.tsx` | Modificar | Tipo neutro — D7 |
| `apps/frontend/stores/driveSyncLogSelectionStore.ts` | Crear | D8 |
| `apps/frontend/lib/api/useDriveSyncEvents.ts` | Modificar | `collectionIds`, URL, clave, tope — D3, D9 |
| `apps/frontend/app/(app)/drive-sync-log/page.tsx` | Modificar | Selector multi, sin `collectionStore`, aviso, encabezado, subtítulo, docstring — D5, D8, D9 |
| `apps/frontend/components/molecules/DriveSyncEventsTable.tsx`, `DriveSyncEventsTableSection.tsx` | Modificar | `collectionNames` — D6 |
| `apps/frontend/lib/pagination.ts`, `types/api.ts` | Modificar | Comentarios de la ruta |
| `apps/frontend/tests/unit/{app/drive-sync-log-page,lib/api/useDriveSyncEvents,components/DriveSyncEventsTable}.test.*`, `tests/unit/stores/driveSyncLogSelectionStore.test.ts` | Modificar/Crear | — |

## Estrategia de testing: qué mata qué mutante

| Capa | Qué verifica | Mutante que muere |
|---|---|---|
| Unit (servicio y factory) | `[a, b]` en el conjunto con Admin → `(a, b)`. `b` ajeno → 403, y `a` ajeno → 403 (primer **y** último) | `any` en vez de `all`; iterar `[1:]` o `[:-1]` |
| Unit | `[]` → 403 | Quitar la rama explícita (`all([])` es `True`) |
| Unit | `[a, a]` → `(a,)` | Quitar la deduplicación |
| Unit | Todos en el conjunto pero no Admin → 403 | Quitar `is_admin` |
| Unit | `collection_id=` → 403, **no** 500; `sub` vacío → 403 | Construir `CollectionId` (V5) |
| Unit (ruta) | 51 ids autorizados (repetidos) → 422; 50 → 200. `[]` → 403 y no 422 | Quitar `max_length`; poner el tope antes que la autorización |
| Unit (guards) | Guard nuevo más fixture; los dos escaneos ven `/drive-sync-events`; los fixtures mal gateados salen reportados | Sacar la factory de `_is_protected`; volver al `startswith` |
| Integración (API) | `[a, a]` devuelve cada evento **una** vez | El handler lee la query cruda en vez de `authorized.collection_ids` |
| Integración | Un Miembro con los 5 permisos de plataforma → 403. Un Admin con un id fuera de su conjunto → 403, sin eventos | Relajar el gate |
| Integración (SQL) | Una colección no elegida nunca aparece | Ensanchar el predicado de la rama |
| Integración | Un lote que alterna A, B, A, B con el mismo instante, `limit` menor que los empates por rama: se recorre todo y cada fila sale una vez, con `seq` estrictamente descendente | Quitar `seq` del `ORDER BY` interno o del externo |
| Integración | La página 2 sigue a la 1 entre colecciones | Quitar `_AND_BEFORE` de las ramas |
| Integración | El filtro por archivo con historia en A y en B; el bucket con varias colecciones solo trae `IS NULL` | — |
| Integración (`EXPLAIN ANALYZE`) | Los nodos de D4 | Quitar el `LIMIT` por rama (el único que lo ve) |
| Unit (ts) | Elegir en la bitácora no cambia `collectionStore.getState().activeCollectionId`, y `page.tsx` no importa `collectionStore` | Reponer `setActiveCollectionId` |
| Unit (ts) | Un id guardado sin vínculo → aviso con el nombre y un request sin ese id. Un id desconocido → el aviso genérico | Pedir el id viejo; quitar el aviso; afirmar el vínculo de un id desconocido |
| Unit (ts) | Default `"all"` → pide todas las vinculadas; vacía o con más de 50 → sin request y botón inerte; cambiar la selección → request sin cursor | — |
| Unit (ts) | La respuesta de la selección nueva se demora: las filas de la anterior **no** se ven | Agregar `placeholderData` |
| Unit (ts) | Con 2+ colecciones, el encabezado no dice "en esta página"; con 1, sí. La columna muestra el nombre de cada fila | — |
| Guards transversales | `token-ledger`, `text-field`, contraste, `no-light-mode`, `no-viewport-height-in-app-shell-pages`, `native-control-themed-background` | Siempre van en el set dirigido |
| **Mutación obligatoria, al final** | La factory y el servicio (cada fila de arriba), el desempate y el límite por rama, el no-escribir `activeCollectionId` y el descarte con aviso | Backup re-tomado antes de cada ronda y verificado por hash; revertir con `cp`; distinguir exit 1 de exit 2 |

Los tests de integración corren con Docker arriba (`docker version`), `KB_REQUIRE_INTEGRATION=1` y
el rol `mobeats_app`.

## Threat matrix

**N/A**: no hay shell, subprocesos, automatización de VCS ni de PR, ni clasificación de
ejecutables. La frontera de autorización se trata en "Multi-tenancy y RBAC" y en la tabla de tests.

## Las tres preguntas que el repo exige

1. **¿Qué pierde el usuario que hoy tiene?**
   - La preselección desde la colección del chat, que se reemplaza por "Todas".
   - Que elegir en la bitácora mueva la colección del chat.
   - "N eventos en esta página" y el subtítulo con un solo nombre, cuando elige varias.
   - El mensaje "La colección activa no tiene carpeta vinculada", que se reemplaza por el aviso de
     descarte.
   - **Datos, ninguno**: con una colección, las aserciones de los tests de N=1 no cambian.
   - La ruta vieja no tiene otro llamador (grep sobre `apps/`).
2. **¿Qué pasa si una operación async resuelve con el componente desmontado?** No hay mutaciones.
   Una respuesta tardía cae en la entrada de caché de su propia clave y no se pinta (sin
   `placeholderData`). El polling es por clave activa y se desuscribe al desmontar. El store solo se
   escribe desde handlers, nunca desde un efecto de render. La pila de cursores es estado local y
   muere con el componente.
3. **¿Qué controles navegan a la URL que el cambio congela?** La ruta de la página
   (`/drive-sync-log`) no cambia. La URL de **API** cambia, y su único llamador es el hook. Los
   bundles viejos se tratan en D9.

## Lo que `sdd-spec` necesita escribir

| Capability | Requirement | Qué |
|---|---|---|
| `api-endpoints` | MODIFIED `get-bitacora-...-por-keyset` (`:2284-2400`) | La ruta bare, autorización por cada id, 403 con lista vacía o id ajeno, tope 50 → 422, orden 403 antes que 422, orden total global, el bucket con varias colecciones. Reescribe `:2291-2293` con la razón de D1. Escenarios con `/drive-sync-events?collection_id=…` |
| `api-endpoints` | MODIFIED `la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin` (`:2442-2517`) | La fila de la bitácora con la factory nueva (conjuntiva por cada id); el escenario del guard con escaneo por substring; `:2446` → `:469` |
| `api-endpoints` | MODIFIED `require-org-para-endpoints-...` (`:809`) | El invariante nombra cinco factories |
| `api-endpoints` | `:2721`, `:2767` | Solo el texto de la ruta |
| `drive-sync-event-log` | MODIFIED `:744-792` | Selector multi, store propio, default "Todas", sin `collectionStore` (lectura **y** escritura), pila vaciada ante un cambio del usuario |
| `drive-sync-event-log` | MODIFIED `:794-826` | "Selección vacía o por encima del tope" |
| `drive-sync-event-log` | MODIFIED `:828-882` | El borde 1 pasa a ser "descarte con aviso", en sus dos variantes |
| `drive-sync-event-log` | MODIFIED `:884-902` | Ya no es un `<select>` |
| `drive-sync-event-log` | MODIFIED `:433` y `:697-725` | Columna por fila y el encabezado según P4 |
| `frontend-design-system` | — | Sin cambios: el grep no encontró que el contrato nombre a Fuentes |

## Lo que `sdd-tasks` necesita saber

- **Tres clústeres**: (1) autorización (servicio, factory, esquema, ruta y los cuatro guards), que
  empieza en RED con `test_every_route_carries_an_authorization_decision`; (2) listado (puerto,
  adaptador, doble, migración de los tests de N=1, tests de varias colecciones y `EXPLAIN`);
  (3) frontend. El (3) solo depende del contrato de D1 y D3.
- **Presupuesto de 400 líneas: riesgo alto.** Los tests son el grueso. La decisión de encadenar es
  del orquestador.
- La mutación se corre al final, contra el código que se embarca.

## Riesgos

- **Tope 50 contra "Todas"**: una org con más de 50 colecciones vinculadas no puede ver "Todas" y
  recibe el mensaje de acotar. Es un supuesto que hay que validar.
- **Plan del `LATERAL` con N grande**: está medido de forma estructural (loops y filas), no en
  buffers, para que el test no dependa de la carga de la máquina.
- **Ventana de bundles viejos** (D9): falla visible y acotada.
- **Re-export en `sourcesSelection.ts`**: dos nombres para el mismo tipo, a cambio de no tocar
  `/sources`.

## Preguntas abiertas

- [ ] **El tope de 50** (D3): hay que confirmarlo contra el número real de colecciones vinculadas
      por org en dev y prod. Si alguna se acerca, conviene subirlo (el límite físico de la URL
      ronda los 150) o bajar el `limit` máximo cuando hay varias colecciones.
