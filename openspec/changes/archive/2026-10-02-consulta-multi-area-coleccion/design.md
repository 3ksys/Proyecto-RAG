# Design: consulta-multi-area-coleccion

**Carril**: Grande (migración con tabla hija y drops, autorización sobre N entradas, RLS nueva,
revocación retroactiva en lectura). **Insumos**: `proposal.md` (C1–C5, T1–T8) y `exploration.md`
(P1–P9, Q1, Q2, alcance agrupado). Las decisiones de producto son finales; donde este design
interpreta un hueco, lo dice en "Contradicciones y huecos".

> **Nota de tamaño**: el skill fija 800 palabras. Se excede a propósito, igual que los designs
> archivados: `openspec/config.yaml` §rules.design exige ADRs, impacto en RBAC y plan de tests.

## Enfoque técnico en una frase

`ConversationScope` pasa a ser `general | selection(entries)`; la selección inicial se autoriza
entera en `require_scope()` (403 ante cualquier entrada ilegal o ajena); la repregunta lee el
alcance de la fila en el paso 4c y lo **re-autoriza** contra el `AccessProfile` del mismo request
antes de generar; cada turno nuevo persiste `source_collection_ids uuid[]` (server-side), los
turnos legacy se resuelven **en la migración**; y toda lectura de conversación calcula en SQL la
visibilidad de cada turno contra el conjunto legible actual del lector.

---

## Decisiones (ADR)

### D1 — Tipo de dominio: `ConversationScope` = `general` | `selection`

| Opción | A favor | En contra |
|---|---|---|
| **(a) Reemplazar `area` por `selection(entries)`; `LEGAL_KINDS = ("general", "selection")`** | Una sola representación; un área legacy es `selection([A, todas])` sin pérdida (P2) | Reescribe `scope.py` y sus 6 guards unit |
| (b) Conservar `area` y sumar `selection` | Filas legacy sin migrar | Dos formas de decir lo mismo (el enfoque 3 que la exploración descartó) |

**Elegida (a).** `ScopeEntry(area_id: str, sensitivities: frozenset[Sensitivity] | None)`; `None` =
"toda el área, dinámica" (P2); un conjunto = subconjunto explícito y estático (P8). Invariantes del
constructor (todas `ValidationError` → 403 en el borde): `general` sin entradas; `selection` con
1..`MAX_SCOPE_ENTRIES` (100) entradas; un `area_id` aparece **una sola vez** (repetido = forma
ilegal, no merge: `A entera` + `A {C}` es ambiguo); `sensitivities` no vacío y solo valores del
enum; dentro de una entrada, repetidos se deduplican (orden del enum). El orden de las entradas se
conserva (es la `position` persistida y la "primera" de P7). Marcar a mano todas las carpetas de un
área **no** se normaliza a "toda el área" (mismo principio que P6 con General).

### D2 — Contrato del cable de `POST /query` (T4)

```json
{ "question": "...", "top_k": 10, "conversation_id": null,
  "scope_kind": "selection",
  "entries": [ { "area_id": "A", "sensitivities": null },
               { "area_id": "B", "sensitivities": ["confidencial"] } ] }
```

- `scope_kind` sigue siendo el discriminador (el guard `test_require_scope_scope_declaration` lo
  busca por nombre); valores `general` | `selection`. Ausente → General (sin cambio).
- **403 para toda forma ilegal**, también el tope: la convención vigente (`rbac.py:341-411`,
  "un scope irresoluble es una decisión de autorización negativa") se conserva. El parseo vive en
  la dependencia, que corre **antes** que la validación del body, así que un `max_length` en el
  modelo Pydantic sería una rama 422 inalcanzable (el mutante no muere) — el tope vive solo en el
  dominio. El modelo declara `entries` solo para OpenAPI.
- `scope_kind: "area"` deja de ser legal → 403. **Descartado** aceptarlo como alias: dos formas en
  el cable para una sola semántica. Costo: un bundle viejo abierto falla visible en el **primer**
  turno hasta recargar (las repreguntas ignoran el alcance del cliente). Despliegue único (mismo
  chart).
- `sensitivities` en el cable es `string[] | null` con los literales del DDL
  (`publico_interno` | `restringido` | `confidencial`, `b5c6d7e8f9a0:99`); el tipo `Sensitivity`
  de D12 es solo un alias del cliente sobre esos mismos literales.
- Nunca viaja `collection_id` (P1, D7). Tope 100 ≈ las ~100 áreas que `identity_port.py:40-43`
  asume por org; ver Preguntas abiertas.

### D3 — Autorización en dos momentos y nuevo orden de `POST /query` (T1)

| Opción | A favor | En contra |
|---|---|---|
| **(a) `require_scope()` sigue en el paso 0; servicio `reauthorize_persisted_scope` llamado tras 4c** | No cambia el inventario de guards de `require_scope`; un solo `AccessProfile` por request; la re-autorización corre dentro de la transacción ya armada con RLS | El paso 0 autoriza un General inocuo en la repregunta, y el handler tiene que no usar ese conjunto |
| (b) Dependencia que lee la fila | Todo en el borde | Convierte una dependencia en consumidor de base, sin transacción ni GUC (lo que `rbac.py:358-363` rechaza) |
| (c) Dependencia nueva para `/query` | Tipos más estrictos | Saca `/query` de `require_scope()` y reescribe dos guards transversales sin ganancia de seguridad |

**Elegida (a).** Orden nuevo (reemplaza `query.py:10-36`; los invariantes de escritura al final,
transacción virtual, fallo aparcado y 409/410 **no cambian**):

```
0.  require_scope(): sub vacío → 403; parsea el body (forma ilegal → 403);
    conversación NUEVA: authorize_scope(selection) → 403 si CUALQUIER entrada no está
    autorizada (P3); repregunta: el body no se compara (P5) y lo autorizado acá no se usa.
1-4. sesión, transacción, set_tenant_guc, adaptadores (igual).
4c. NUEVA: scope = authorized.scope, collection_ids = authorized.collection_ids.
    EXISTENTE: find_own → None = 404; la fila trae scope + entradas (D7);
    reauth = rbac.reauthorize_persisted_scope(profile=authorized.profile, scope=fila)
      → ScopeRevokedError si una selección no conserva NINGUNA parte → 403 tipado
        (problem `type` propio, el frontend muestra el mensaje claro de P4). Nada se escribe.
      → si no, collection_ids = reauth.collection_ids, notice = reauth.unavailable.
5-6. generación con `collection_ids` (UNA variable local asignada en las dos ramas).
6b. escrituras: conversación (si nueva) → entradas del scope (si nueva, un INSERT ... unnest)
    → turno (con source_collection_ids) → touch (si existente).
```

- **Guarda de costo**: las dos ramas autorizan antes del paso 5. Ninguna llega a `uc.execute` sin
  haber pasado por `authorize_scope` o `reauthorize_persisted_scope`.
- **Reglas de la re-autorización** (servicio puro en `application/services/rbac.py`):
  General → `profile.collection_ids` (vacío sigue siendo 200 con 0 chunks, §5.3, sin cambio).
  Entrada entera → disponible si `area in profile.area_collection_ids` (clave ausente = no
  disponible, `()` = disponible con 0 chunks: **ausente y vacío no se colapsan**). Entrada explícita
  → cada carpeta disponible si está en `profile.folder_collection_ids` (D4). Devuelve la unión
  ordenada y `unavailable = {folders: n, areas: m}`.
- **Concurrencia**: dos repreguntas en carrera leen la misma fila sin lock, re-autorizan por
  separado y la segunda choca en `UNIQUE(conversation_id, turn_index)` → 409 (sin cambio). Las
  entradas del scope son **inmutables** (sin `UPDATE` en el GRANT, P5), así que no hay carrera sobre
  el alcance. **Ventana aceptada**: el perfil se resuelve al inicio del request; un grant revocado
  durante la generación rige desde el request siguiente — la misma ventana que hoy tiene la
  selección inicial. Un `DELETE` concurrente sigue siendo 410.

### D4 — Resolución por carpeta en el mismo recorrido

`resolve_access` (`access_resolution.py:121-178`) suma `folder_collection_ids:
Mapping[tuple[area_id, Sensitivity], tuple[str, ...]]`, con clave **solo** para carpetas
concedidas (presente con `()` si no hay colección clasificada). `area_collection_ids` pasa a
**derivarse** de ese mapa, y `collection_ids` del anterior, así los tres no pueden discrepar
(mismo argumento del docstring de `ResolvedAccess`). `AccessProfile` lo expone y **no** viaja en
`/me` (D7). **Descartado** derivar la carpeta en el servicio desde `area_access` + otra lectura de
`collections`: segunda fuente de la misma verdad.

### D5 — Procedencia por turno: columna `uuid[]` (T2)

| Opción | A favor | En contra |
|---|---|---|
| **(a) `conversation_messages.source_collection_ids uuid[] NULL`** | Una comparación `<@` por fila; no toca `sources` (que viaja al cliente); se copia en el share como una columna más | Sin FK (un array no la admite) |
| (b) `collection_id` dentro de cada entrada de `sources` | Junto a la cita | `sources` se serializa verbatim al cliente: un `collection_id` en el cable rompe D7 con un olvido |
| (c) Tabla `message_sources` | FK | Join por turno en detalle, listado y share; otra tabla con RLS |

**Elegida (a).** Semántica: `NULL` = procedencia **incierta** → oculto para todos (Q2);
`'{}'` = turno sin citas → siempre visible (T8, también los turnos fallidos); no vacío = visible
sii `⊆` del conjunto legible actual del lector. Sin FK: una colección borrada deja un id que ningún
perfil contiene → oculto, coherente con "fuente borrada → oculto".

- **Productor**: `RetrievedChunk` gana `collection_id: str = ""`; el SELECT semántico lo proyecta
  (`retrieval_adapter.py:67-76`) y el reranker lo copia de `_source` en los hits léxicos
  (`reranker.py:146-157`; el campo está indexado, `opensearch_adapter.py:12`). El generador emite
  `source_collection_ids` (ordenado, único) **aparte** de `sources`; `aggregate_decline` emite `()`;
  el use case lo propaga y el router lo escribe. Si algún chunk citado llega con `collection_id`
  vacío, el turno persiste **el conjunto autorizado entero** (superconjunto seguro: el chunk salió
  necesariamente de ahí). Nunca entra en `QueryResponse` ni en `ConversationTurnOut`.
- **¿Qué carpeta gobierna si la fuente se mueve?** La colección de la que se recuperó el contenido
  al responder, evaluada con su clasificación **actual** (el perfil se resuelve por request, así que
  reclasificar una colección se refleja en la lectura siguiente). Hoy ningún código cambia el
  `collection_id` de una fuente (`UPDATE sources` solo toca estado, nombre y storage); un archivo de
  Drive que cambia de carpeta produce otra fuente, y el contenido ya divulgado sigue atado a la
  carpeta de origen, que es lo honesto.

### D6 — Turnos legacy: backfill en la migración, no derivación en lectura (T2, Q2)

| Opción | A favor | En contra |
|---|---|---|
| **(a) Backfill en la migración** | Después de migrar hay **un solo** camino de lectura; sin costo por lectura; el resultado de Q2 queda fijado y testeable una vez | Congela la membresía fuente→colección del día de la migración |
| (b) Derivar en cada lectura | "Carpeta actual" literal | Join por `source_url` en cada detalle y listado, un segundo camino de visibilidad que hay que mantener igual al primero, y no hay índice por `source_url` |

**Elegida (a).** Lo que (a) "congela" no se mueve en la práctica (D5: las fuentes no cambian de
colección), y la clasificación de la colección **sí** se sigue evaluando en vivo. Regla, por turno:
`sources = []` → `'{}'`; si no, para cada cita, las colecciones distintas de `sources` **vivas**
(`deleted_at IS NULL`) de la misma org con ese `source_url`; si **todas** las citas resuelven a
exactamente una → la unión; si alguna resuelve a 0 (borrada, `source_url` vacío) o a más de 1 →
`NULL` (oculto). La migración registra cuántos turnos quedaron en cada caso.

### D7 — Persistencia del alcance: tabla hija (T5)

```sql
CREATE TABLE conversation_scope_entries (
  conversation_id uuid NOT NULL, org_id uuid NOT NULL, owner_user_id text NOT NULL,
  position smallint NOT NULL CHECK (position >= 0),
  area_id uuid NOT NULL,
  sensitivities text[] NULL,          -- NULL = toda el área (dinámica)
  PRIMARY KEY (conversation_id, area_id),
  UNIQUE (conversation_id, position),
  CONSTRAINT conversation_scope_entries_conversation_fkey
    FOREIGN KEY (conversation_id, org_id, owner_user_id)
    REFERENCES conversations (id, org_id, owner_user_id),
  CONSTRAINT conversation_scope_entries_area_id_org_id_fkey
    FOREIGN KEY (area_id, org_id) REFERENCES areas (id, org_id),
  CONSTRAINT conversation_scope_entries_sensitivities_shape CHECK (
    sensitivities IS NULL OR (cardinality(sensitivities) BETWEEN 1 AND 3
      AND sensitivities <@ ARRAY['publico_interno','restringido','confidencial']::text[])))
```

- **Una fila por área** con array, y no una por carpeta: la PK queda sin columnas NULL y "entera
  excluye carpetas sueltas de la misma área" es un invariante de una sola fila. Los duplicados
  dentro del array no los puede impedir un CHECK; los impide el dominio (D1), que es el único
  escritor.
- **RLS**: `ENABLE` + `FORCE`, política `tenant_owner_isolation_conversation_scope_entries FOR ALL`
  con el mismo predicado de dos ejes que `conversation_messages`
  (`b9c0d1e2f3a4:80-83`, `org_id` + `owner_user_id` contra `app.current_user_id`). GRANT `SELECT,
  INSERT, DELETE` a `mobeats_app`: **sin `UPDATE`** — el alcance es inmutable (P5) y el GRANT lo
  impone.
- **Borrado**: FK `NO ACTION`, **nunca** `ON DELETE CASCADE`, y un `DELETE` explícito entre el de
  turnos y el del padre en `delete_own` (mismo principio que conversation-hard-delete D1: un padre
  borrado sin borrar al hijo falla con 23503 en vez de huérfanos silenciosos).
- **Share**: `share_as_copy` lee las entradas bajo el GUC del emisor y las inserta con el GUC del
  receptor (`owner_user_id` = receptor), después del padre; también copia `source_collection_ids`.
- **Borrado de área**: el eje `CONVERSACIONES` (`areas.py:394-397`) pasa a `EXISTS (... FROM
  conversation_scope_entries e WHERE e.area_id = :area_id)`, y `_CONVERSATION_FOREIGN_KEYS`
  (`area_deletion.py:55-60`) pasa a `{"conversation_scope_entries_area_id_org_id_fkey"}`. Una
  conversación cuyo alcance nombra un área **impide** borrarla (409 `conversaciones`), igual que
  hoy; nunca queda una conversación con un área borrada.
- `conversations`: `scope_kind CHECK IN ('general','selection')`; caen `conversations_scope_shape`,
  `area_id` (y su FK) y `collection_id` (y su FK).
- **Descartado** un constraint trigger diferido "selection ⇒ ≥1 entrada": dos escritores, ambos del
  dominio, y el lector falla cerrado (una selección sin entradas no re-autoriza nada → rechazo,
  nunca ensanchamiento).

### D8 — Visibilidad en lectura: filtro de repositorio, no RLS (T3)

| Opción | A favor | En contra |
|---|---|---|
| **(a) Predicado SQL con el conjunto legible del lector como `uuid[]`** | Una sentencia; la paginación por `turn_index` no se rompe; el contenido oculto no sale de la base | Es de aplicación: hay que pasarlo en cada lectura |
| (b) Política RLS | Imposición en el motor | RLS no ve el perfil sin un GUC nuevo con un array o una función que recalcule grants por fila; y **ocultar filas por RLS rompe el borrado** (el `DELETE` de turnos no ve los ocultos y el del padre falla con 23503) y el share (la copia perdería turnos) |

**Elegida (a).** `visible := source_collection_ids IS NOT NULL AND source_collection_ids <@
CAST(:readable AS uuid[])`, con `:readable = authorized.profile.collection_ids` (los routers de
conversación ya reciben `AuthorizedScope` con el perfil). El detalle proyecta
`CASE WHEN visible THEN ... END` sobre `question`, `answer`, `sources`, `usage`, `confidence` y
`retrieval_agreement` (los seis se nulifican: la confianza y el consumo también describen lo
recuperado) y `hidden`: el turno oculto llega como marcador (`id`, `turn_index`, `created_at`,
`hidden: true`) para que la UI muestre "contenido no
disponible con tu acceso actual" en su lugar y el cursor `before` siga siendo válido. El encabezado
agrega `access_state: "ok" | "partial" | "blocked"` calculado sobre **todos** los turnos (no la
página) con un agregado sobre el índice único `(conversation_id, turn_index)`. Sin índice nuevo.

### D9 — Listado y etiquetas P7 sin N+1 (T6)

Una sola sentencia: por fila, un `LATERAL` con `jsonb_agg(... ORDER BY position)` de las entradas
unidas a `areas` (nombre resuelto en cada lectura, como hoy) y otro con
`count(*), count(*) FILTER (WHERE visible)` sobre los turnos. La proyección cambia `area_id`/
`area_name` por `scope_entries: [{area_id, area_name, sensitivities|null}]` y suma `access_state`
(`message_count` se conserva). La etiqueta la arma una función pura del frontend (P7). Una
conversación bloqueada **sigue en el listado** (propia o recibida) con su etiqueta: ocultarla
impediría abrir el aviso y borrarla. **Título (Q3, decisión del usuario 2026-10-02)**: la API
devuelve el título **original sin modificar** más `access_state: "blocked"`, y el cliente agrega
"(Conversación no disponible)" al renderizarlo. El sufijo es de presentación: no se persiste ni
viaja en el cable. Reemplaza la marca "Sin acceso" de la versión anterior.

### D10 — Aviso de degradación (T7) y detalle del alcance

`QueryResponse.scope_notice: {unavailable_folder_count, unavailable_area_count} | null` (`null`
cuando no falta nada). **No se persiste** en el turno: describe el acceso al momento de preguntar y
quedaría rancio; el estado vigente lo da el detalle, cuyo `scope` lleva
`entries: [{area_id, area_name, sensitivities|null, available}]` calculado en Python con el perfil
del lector (las mismas reglas de D3). Eso alimenta el selector de solo lectura y habilita o no el
composer: habilitado si alguna entrada está disponible, y **siempre en General**, aunque la
conversación esté `blocked` (General re-autoriza siempre; un conjunto vacío responde 200 con 0
chunks, §5.3). La visibilidad de los turnos y la habilitación del composer son ejes distintos: el
pipeline no usa historial (C4), así que preguntar no filtra un turno oculto.

### D11 — Observabilidad

En `rag.pipeline`: `scope.kind` (`general`|`selection`); `scope.area_id` se reemplaza por
`scope.area_ids` (array de strings, ordenado y único, **ausente** en General) con las áreas de las
entradas **disponibles** —las que efectivamente aportaron colecciones a este request; en una
conversación nueva son todas—, más
`scope.entry_count`, `scope.reauthorized` (bool, repregunta) y `scope.unavailable_count` (solo
cuando es mayor que 0). Un rechazo por revocación deja `scope.revoked = true` y el span en error. **Nunca** collection
ids ni `owner_user_id` (Decision 8 del router).

### D12 — Frontend: modelo de selección y componente

- **`lib/chat/querySelection.ts`** (nuevo, puro): `QuerySelection = {kind:"general"} |
  {kind:"selection"; entries: SelectionEntry[]}`, `SelectionEntry = {areaId; sensitivities: "all"
  | Sensitivity[]}`. Reglas: elegir **Todas** deja `general` y vacía el resto; marcar un área o una
  carpeta sale de `general` (P6); "toda el área" y las carpetas sueltas de esa área se excluyen
  entre sí; solo se ofrecen las sensibilidades de `/me.area_access` (UC-A4); desmarcar lo último
  deja una selección **vacía** que deshabilita el envío ("Elegí al menos un área") — nunca vuelve
  sola a General. Más `toWire()`, `fromEntryScope(ChatScope)` y `scopeLabel()` (P7: un área entera
  → su nombre; carpetas sueltas → "Área · Carpeta[, Carpeta]"; varias → primera + "+ N"; General →
  `chat.scope.all`).
- **Componente nuevo** `components/molecules/AreaFolderScopeSelector.tsx`, con modo `readOnly`.
  **Descartado** generalizar `CollectionMultiSelector`: su modelo es plano (`"all" | string[]` de
  collection ids, `lib/collectionSelection.ts`) y este es de dos niveles con ids que el cliente no
  tiene (D7). Se **reusa su contrato de accesibilidad** (listbox `aria-multiselectable`, roving
  focus, spans decorativos y no `<input type=checkbox>`, guard `native-control-themed-background`).
  `AreaScopeSelector` (single) se retira; su único llamador es `ChatScopeBar`.
- **Solo lectura en conversación existente** (P5): el selector muestra `detail.scope.entries`, con
  las no disponibles marcadas. `resolveScopeSelection` y su navegación "push a chat nuevo"
  (`scopeSelection.ts:67-80`) se retiran; `newChatHref` queda para las cards (P9).
- **Repregunta**: `useQueryKnowledge` deja de mandar alcance cuando hay `conversation_id` (el
  servidor lo lee de la fila). `isConversationScopeUnresolved` se conserva sin cambios: sigue
  bloqueando el envío hasta tener la fila, que ahora además pinta el selector.

### D13 — Borrador de la consulta nueva y reset por intención (pregunta 3)

- `stores/chatQueryDraftStore.ts` (zustand, **en memoria**; P9 acepta perderlo al recargar):
  `{draftId, origin, selection, startNewQuery(entry, origin), setSelection}`.
- **El reset cuelga de la intención, no de la URL**: el `onClick` de "Nueva consulta"
  (`AppSidebar.tsx:127`), de las cards de `HomeClient` y de las barras de nueva consulta en
  proyecto (`SidebarPinnedProjects`, `PersonalProjectDetailPanel`) llama `startNewQuery` **antes**
  de navegar, así que un `<Link>` a la misma URL igual produce un `draftId` nuevo. La página
  `/chat?new=1` además llama `startNewQuery(urlEntry)` cuando `origin` no coincide con la entrada
  de la URL (recarga, marcador, atrás/adelante).
- **`ChatPanel` va con `key={draftId}`** en la ruta desacoplada: una intención nueva lo
  **remonta**, y el `isMountedRef` de la instancia vieja (`ChatPanel.tsx:521-530`) descarta la
  respuesta tardía.

### D14 — Guarda del primer turno por intención (pregunta 2)

`QueryInput` suma `issuing_draft_id` (solo cliente, como `collection_id`). La guarda vive en el
`onSuccess` de nivel hook —porque los callbacks por llamada se descartan en el `mutate()`
siguiente— pero compara contra el estado **vigente** y no contra el closure:
`variables.issuing_draft_id === chatQueryDraftStore.getState().draftId`. Si no coincide: no agrega
el turno, no adopta el id y no navega. La invalidación de `["conversations"]` sigue corriendo, así
que la conversación igual aparece en el sidebar. `handleConversationAdopted`
(`chat/page.tsx:294-373`) agrega la misma comparación **en los dos lados del `await`**. La guarda
`activeCollectionId` (`:357`, inerte desde hide-chat-collection-selector) se conserva tal cual: no
es de este cambio.

---

## Flujo

```
POST /query ─► require_scope() ─► parse scope (403 forma) ─► nueva: authorize_scope (403 entrada)
   │
   └► txn + GUC ─► 4c find_own(scope+entries) ─► reauthorize_persisted_scope (403 tipado si nada)
          └► generación(collection_ids) ─► INSERT conv → entries → turno(source_collection_ids) → touch
GET /conversations[/{id}] ─► require_scope() ─► SQL con :readable = profile.collection_ids
          └► visible por turno, access_state, scope_entries + area_name (LATERAL, sin N+1)
```

## Cambios de archivos

| Archivo | Acción | Decisión |
|---|---|---|
| `backend/.../domain/value_objects/scope.py` | Modificar | `selection`, `ScopeEntry`, `MAX_SCOPE_ENTRIES` — D1 |
| `backend/.../application/services/access_resolution.py`, `ports/identity_port.py`, `identity_adapter.py` | Modificar | `folder_collection_ids` — D4 |
| `backend/.../application/services/rbac.py` | Modificar | `authorize_scope` multi, `reauthorize_persisted_scope`, `ScopeRevokedError` — D3 |
| `backend/.../api/dependencies/rbac.py`, `api/schemas/query.py`, `api/error_handlers.py` | Modificar | parseo, `entries`, `scope_notice`, 403 tipado — D2, D3, D10 |
| `backend/.../api/routers/query.py` | Modificar | orden nuevo y docstring, span — D3, D11 |
| `backend/.../ports/retrieval_port.py`, `retrieval_adapter.py`, `rag/state.py`, `rag/nodes/{reranker,generator,aggregate_decline}.py` (el generador es el único productor de `sources`), `application/use_cases/query_knowledge.py` | Modificar | procedencia — D5 |
| `backend/.../ports/conversation_repository_port.py`, `conversation_repository.py`, `domain/entities/conversation.py` | Modificar | entradas, visibilidad, share, delete, sin `collection_id` — D7, D8, D9 |
| `backend/.../api/routers/conversations.py`, `api/schemas/conversations.py` | Modificar | `:readable`, `scope`, `access_state`, turnos ocultos — D8-D10 |
| `backend/.../api/routers/areas.py`, `application/services/area_deletion.py` | Modificar | eje y FK — D7 |
| `backend/.../versions/20261002_0001_<rev>_conversation_scope_selection.py` | Crear | D6, D7, Rollout |
| `frontend/lib/chat/querySelection.ts`, `stores/chatQueryDraftStore.ts`, `components/molecules/AreaFolderScopeSelector.tsx` | Crear | D12, D13 |
| `frontend/components/molecules/AreaScopeSelector.tsx` | Borrar | D12 |
| `frontend/lib/chat/scopeSelection.ts`, `components/organisms/{ChatScopeBar,ChatPanel,AppSidebar,HomeClient,PersonalProjectDetailPanel}.tsx`, `components/molecules/{ConversationListItem,SidebarPinnedProjects}.tsx`, `app/(app)/chat/{page,[conversationId]/page}.tsx`, `lib/api/useQueryKnowledge.ts`, `types/api.ts` | Modificar | D12-D14, D9 |

## Migración / rollout

Una revisión `20261002_0001`, con `down_revision = f5a6b7c8d9e0`, en una sola transacción (DDL
transaccional de PG: un fallo no deja nada a medias). **Upgrade, en este orden**:
1. `CREATE TABLE conversation_scope_entries` + RLS + GRANT.
2. `INSERT ... SELECT id, org_id, owner_user_id, 0, area_id, NULL FROM conversations WHERE
   scope_kind = 'area'` (una fila `area` = "toda el área, dinámica": mismo conjunto resuelto).
3. `DROP CONSTRAINT conversations_scope_shape` y el CHECK de `scope_kind`; `UPDATE ... SET
   scope_kind = 'selection' WHERE scope_kind = 'area'`; nuevo `CHECK (scope_kind IN
   ('general','selection'))`. El backfill va **antes** del CHECK (`b5c6d7e8f9a0:308-312`).
4. `DROP COLUMN area_id`, `DROP COLUMN collection_id` (sus FKs caen con ellas).
5. `ADD COLUMN conversation_messages.source_collection_ids uuid[] NULL` + backfill D6 + log de
   conteos (visibles / sin citas / ocultos por incierto).

Postura de datos igual a `b5c6d7e8f9a0:312` (el rol de migración no queda limitado por RLS);
`test_conversations_migration` lo verifica con filas de dos orgs. **Downgrade**: se niega con el
conteo si hay alguna selección con más de una entrada o con `sensitivities` no nulo (patrón
`test_collections_rename_downgrade_guard`); si no, reconstruye `(area, area_id)` desde la única
entrada, recrea `area_id`/`collection_id` (esta vacía: los valores legacy se pierden, declarado) y
el CHECK viejo, y descarta la tabla y `source_collection_ids` (vuelve el snapshot). Un solo PR con
`size:exception`.

**Rollout (RESILIENCE-001, opción B — decisión Q4 en `exploration.md`).** El borrado de
`area_id`/`collection_id` va en el mismo paso (convención del repo, solo `dev`), así que el código
anterior no funciona contra el schema nuevo: **fix forward**, nunca volver a la imagen anterior
tras migrar, y el downgrade no es la vía de recuperación (su mensaje de rechazo apunta al
runbook). Los dos sentidos fijan `SET LOCAL lock_timeout = '5s'` al empezar: un lock `ACCESS EXCLUSIVE` bloqueado por un `/query` largo falla en segundos y revierte
la transacción entera, en vez de encolar el tráfico detrás. Sin `statement_timeout`: el backfill se
mide antes (tarea 2.5). Procedimiento completo: `docs/setup/consulta-multi-area-coleccion-deploy-runbook.md`. Lo verifican
`test_upgrade_fails_fast_behind_a_lock_on_areas_and_leaves_the_schema_untouched` y
`test_downgrade_fails_fast_behind_a_lock_on_areas_and_leaves_the_schema_untouched`.

## Las tres preguntas del repo

1. **¿Qué pierde el usuario?** Las del proposal, más dos que este design fija: el título original de una
   conversación bloqueada sigue visible con el sufijo "(Conversación no disponible)" (Q3), y un
   bundle viejo falla en el primer turno hasta recargar (D2).
2. **¿Qué async resuelve con el componente desmontado o con la intención cambiada?** El `POST
   /query` del primer turno (D14: `issuing_draft_id` contra `getState()`, remontaje por `key`, y la
   doble comprobación alrededor del `await` del prefetch). La lectura del detalle que vuelve
   `blocked`: es una query de TanStack por clave `['conversation', id]`, sin `placeholderData`, así
   que no pinta otra conversación. El share no cambia de forma.
3. **¿Qué controles navegan a la URL congelada?** "Nueva consulta", las cards de Home, las barras
   de nueva consulta en proyecto y los ítems del sidebar. Los cuatro primeros resetean por
   `onClick` (D13); los ítems del sidebar llevan a `/chat/{id}`, cuyo alcance es de la fila.

## Estrategia de testing y mutación

| Capa | Qué verifica | Mutante que muere |
|---|---|---|
| Unit dominio | Formas: General con entradas, selección vacía, área repetida, `[]`, sensibilidad desconocida, 101 entradas → `ValidationError`; repetidos dentro de una entrada se deduplican; orden conservado | Quitar cualquier rama del constructor; merge en vez de rechazo |
| Unit guard | `LEGAL_KINDS` contra el texto de la migración nueva | Agregar o quitar un kind en un solo lado |
| Unit servicio | Selección inicial con una entrada ajena (primera **y** última) → 403; entera con `()` → 200 vacío; explícita con carpeta no concedida → 403 | `any` por `all`; iterar `[1:]`/`[:-1]`; `if not` en vez de `in` |
| Unit servicio | Re-autorización: parcial → conjunto reducido + conteos; nada → `ScopeRevokedError`; General vacío → 200 | Contar mal; rechazar parcial; aceptar total |
| Unit router | Repregunta en una conversación de A con perfil que cubre A y B: el retrieval recibe **solo** A | Pasar `authorized.collection_ids` en la rama existente |
| Unit router | Revocación total: ni generación ni escritura (el doble del LLM no se llama) | Re-autorizar después del paso 6 |
| Integración API | Selección mixta solo trae chunks de esas colecciones; `scope_notice`; 403 tipado | Ensanchar el conjunto |
| Integración repo | Turno oculto: `question/answer/sources/usage/confidence/retrieval_agreement` nulos **desde SQL**; bloqueada devuelve el título original sin sufijo; `NULL` oculto; `'{}'` visible; `blocked` sobre toda la conversación y no la página; dueño y receptor | `<@` por `&&`; tratar `NULL` como visible |
| Integración | Delete con entradas → 204; padre sin borrar hijo → 23503; share copia entradas y procedencia; borrar un área en uso → 409 `conversaciones` (también ajena, por la FK) | Quitar el `DELETE` hijo; nombre de FK fuera del frozenset |
| Integración migración | Legacy `area` resuelve el mismo conjunto antes y después; backfill de Q2 (borrada, repetida, vacía, única); downgrade se niega y reconstruye | — |
| Unit ts | Reglas de `querySelection`, etiquetas P7, envío deshabilitado con selección vacía, repregunta sin alcance en el body | — |
| Unit ts | Respuesta tardía tras "Nueva consulta" en la misma URL: no agrega, no adopta, no navega | Comparar contra el closure; quitar el `key` |
| e2e | `<Link>` a la misma URL con áreas sumadas resetea la selección | — |
| Guards transversales | `token-ledger`, `text-field`, contraste, `no-light-mode`, `no-viewport-height-in-app-shell-pages`, `native-control-themed-background` | Siempre en el set dirigido |

**Mutación obligatoria, al final y contra lo que se embarca**: constructor de `ConversationScope`,
`authorize_scope` (selección), `reauthorize_persisted_scope`, la asignación de `collection_ids` en
las dos ramas del router, el orden "re-autorizar antes de generar", el predicado `visible` y el
`CASE` que nulifica, el fallback de procedencia al conjunto autorizado, el frozenset de FKs del
borrado de área, el GRANT sin `UPDATE`, y la guarda `issuing_draft_id`. Backup re-tomado antes de
cada ronda y verificado por hash; distinguir exit 1 de exit 2.

## Plan de apply (clústeres)

| # | Clúster | Unidades | Depende de |
|---|---|---|---|
| 1 | Dominio y autorización: D1, D4, D3 (servicio, dependencia, error handler, esquema) | ~6 | — |
| 2 | Persistencia: migración, repositorio, share, delete, borrado de área, backfill, downgrade (Docker, `KB_REQUIRE_INTEGRATION=1`) | ~7 | 1 |
| 3 | Pipeline y routers: procedencia, orden de `/query`, span, listado y detalle | ~6 | 1, 2 |
| 4 | Frontend: D12-D14, sidebar, blocked, e2e | ~7 | contrato de D2, D8-D10 |

El 4 puede ir en paralelo con 2-3 en worktree aislado (`9_parallel_writers`) porque solo depende
del contrato. La suite completa se corre **una** vez, en gates.

## Threat matrix

**N/A**: no hay shell, subprocesos, automatización de VCS/PR ni clasificación de ejecutables. La
frontera de autorización se cubre en D3, D7, D8 y la tabla de tests.

## Contradicciones y huecos

- **Proposal "cascada en delete"**: se implementa como `DELETE` explícito con FK `NO ACTION`, no
  `ON DELETE CASCADE` (conversation-hard-delete D1). Mismo resultado observable.
- **Proposal Rollback, "si todas son representables"**: una entrada con subconjunto explícito
  tampoco es representable; el guard las cuenta.
- **El docstring de `list_person_conversations`** (`conversations.py:472-479`) dice que ocultar por
  grants revocados "sería una decisión de producto distinta y no declarada": Q1 la declara. Se
  reescribe.
- **Título de una conversación bloqueada — resuelto por el usuario (Q3)**: se muestra el título
  original, derivado de la primera pregunta aunque esa pregunta esté oculta, con el sufijo
  "(Conversación no disponible)" agregado por el cliente (D9). Trade-off aceptado frente a un
  título neutro.
- **Hueco — carpeta concedida sin colección**: una entrada explícita a una carpeta concedida que no
  clasifica ninguna colección cuenta como **disponible** (0 chunks), no como revocada: mismo "ausente
  ≠ vacío" de `general-query-scope`.

## Riesgos

- Backfill de Q2 puede ocultar muchos turnos legacy si `sources.source_url` difiere del
  `source_url` del chunk citado (el primero es nullable). La migración loguea los conteos; medir en
  dev antes de mergear.
- Tope de 100 entradas sin medición real de áreas por org.
- La ventana de autorización por request (D3) es la de hoy; no hay revocación a mitad de generación.

## Preguntas abiertas

- [ ] Confirmar el tope de 100 contra el máximo de áreas por org en dev/prod.
- [ ] Medir en dev cuántos turnos legacy quedarían ocultos por el backfill antes de mergear.
