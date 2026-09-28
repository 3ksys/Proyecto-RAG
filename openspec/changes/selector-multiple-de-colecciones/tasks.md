# Tasks: selector-multiple-de-colecciones

**Carril**: Medio — capability nueva en el frontend (selección múltiple en `/sources`), varios
módulos, sin migración, sin backend, sin auth/RLS. Sin propose ni design: el diseño resuelto va acá.
**Modo TDD estricto**: cada unidad lleva su RED observado antes del GREEN.

## Decisión del usuario (no se reabre)

- `/sources` permite elegir **Todas, una o algunas** colecciones con un selector con checks.
- Por defecto al entrar: **"Todas"** (todo el conjunto resuelto del admin, vinculadas o no). Lo que
  elija en la sesión se recuerda (`sessionStorage`).
- La bitácora (`/drive-sync-log`) **no entra**: va en un ciclo Grande posterior (endpoint multi +
  factory de autorización). No se toca su página ni `CollectionSelector`.

## Diseño resuelto

- **D1 — Componente** `components/molecules/CollectionMultiSelector.tsx`, propio, sin dependencias:
  disparador `<button aria-haspopup="listbox" aria-expanded aria-controls>`; panel `role="listbox"
  aria-multiselectable="true"`; opciones `role="option" aria-selected`; primera opción "Todas las
  colecciones" con `aria-checked` `true|false|mixed`. Foco itinerante (`tabIndex` 0 en la enfocada,
  -1 en las demás); al abrir, foco en "Todas". Flechas, `Home`/`End`, `Espacio` alterna, `Escape`
  cierra y devuelve el foco al disparador, `Tab` cierra sin retener el foco; `mousedown` afuera
  cierra (patrón de `ConversationListItemClient`). Los checks son `span aria-hidden` con ícono de
  lucide, **no** `<input type="checkbox">`: no hay control nativo que pueda caer en la caja blanca
  del agente de usuario, y una opción con un checkbox adentro sería un control interactivo anidado.
- **D2 — Deseleccionar la última está permitido.** La selección vacía muestra el prompt que
  `SourcesPanel` ya tiene ("Seleccioná una colección para ver sus fuentes.") y no pide nada. Por qué
  no prohibir el cero: (a) haría que activar "Todas" con todas elegidas sea un no-op, y la fila
  tri-estado dejaría de alternar; (b) el prompt existente es exactamente el estado que
  `chat-query §las-rutas-de-chat-no-se-gatean…` y `sources-management §la-copy-de-estados-vacios…`
  exigen que siga existiendo, con sus verificadores citados por nombre. Se reusa esa copy en vez de
  inventar "Elegí al menos una colección", que dejaría esos dos verificadores apuntando a un estado
  inalcanzable.
- **D3 — Estado**: store nuevo `stores/sourcesSelectionStore.ts` (zustand + `persist` sobre
  `sessionStorage`, clave `mobeats_kb.sources_collection_selection`), valor `"all" | string[]`,
  default `"all"`. Lógica pura en `lib/sourcesSelection.ts`: `resolveSelectedCollectionIds`
  (`"all"` → todo el conjunto; lista → intersección en el orden del conjunto), `toggleCollection`,
  `toggleAllCollections`, `allCollectionsState`. Normalización: una lista que cubre todo el conjunto
  se guarda como `"all"`. `activeCollectionId` **no se toca**: la página deja de importar
  `collectionStore`.
- **D4 — Datos**: `useSourcesOfCollections(collections)` en `lib/api/useSources.ts`, con `useQueries`
  y las **mismas** opciones que `useSources` (`sourcesQueryOptions`: clave `['sources', id]`,
  `staleTime` 5 min), una query por colección. La unión es pura
  (`lib/collectionSources.ts`, `unionCollectionSources`): filas de las queries en `success`
  etiquetadas con `collection_id` y `collection_name`, más las listas `pending` y `failed` por
  nombre. Tipo de fila `CollectionSourceSummary = SourceSummary & { collection_id; collection_name }`
  — no se agrega nada a `SourceSummary`, que espeja el contrato del backend.
- **D5 — Estados del panel** (`SourcesPanel`, que pasa a recibir `collections: CollectionRef[] |
  undefined`): `undefined` (conjunto todavía resolviéndose) → esqueleto; `[]` → prompt; ninguna
  respondió → esqueleto; todas fallaron → estado de error nombrando las colecciones + "Reintentar";
  resto → avisos (`role="alert"` con las fallidas + "Reintentar"; `role="status"` con las que faltan)
  y la tabla con lo que llegó, o el vacío (singular con una colección, plural con varias). Carga
  parcial: se muestran las filas que llegaron porque esperar a la más lenta castiga a todas; el
  `role="status"` evita que el total de la paginación y el orden se lean como los del conjunto.
- **D6 — Columna "Colección"**: `SourcesTable` deja de recibir `collectionName`; cada fila pinta su
  `collection_name`. Ordenable (`sortKey: "collection"`, mismo collator y desempate por nombre).
  `sortSources`/`filterSources`/`deriveSourceFilterOptions` pasan a ser genéricos sobre
  `T extends SourceSummary` para conservar el tipo de fila. Sin filtro de columna: el selector de la
  toolbar ya filtra ese campo (`un-solo-control-por-campo-filtrado`).
- **D7 — Borrado** con la colección de la fila: el snapshot `pendingDelete` guarda
  `{ id, name, collectionId }` al abrir el diálogo, leído de la fila de la unión (`sources.id` es
  `uuid PRIMARY KEY` global, así que el id no es ambiguo entre colecciones).
- **D8 — "Nueva fuente" no cambia.** `NewAreaSourceModal` ya elige su colección destino por Área +
  Tipo de carpeta (`selectedFolder.id`) y nunca leyó la colección de la página; `useUploadSource`
  invalida `['sources', collection_id]`, que es la clave de la unión, así que la fuente nueva aparece
  si su colección está elegida. Contradicción con el brief registrada en `apply-progress.md`.
- **D9 — Error de `GET /collections`**: la página muestra "No se pudieron cargar las colecciones.
  Intentá de nuevo más tarde." en vez del panel. Antes el selector quedaba vacío y el panel igual
  pedía la `activeCollectionId`; con "Todas" sin conjunto no hay nada que pedir, y el prompt
  "Seleccioná" mentiría.

### Las tres preguntas

1. **¿Qué pierde el usuario que hoy tiene?**
   - Elegir una colección en `/sources` **ya no cambia la colección del chat** (antes compartían
     `activeCollectionId`). Es deliberado —el chat no debe cambiar por una selección múltiple que no
     puede representar—, y queda declarado en el delta de `chat-query`.
   - El `<select>` con placeholder "Elegí una colección" desaparece de `/sources` (sigue en el chat).
     No se pierde capacidad: elegir una sola sigue siendo posible.
   - Con varias colecciones, el **orden sin ordenar** ya no es "la más nueva de todas primero": es
     cada colección con su `created_at DESC`, concatenadas en el orden del conjunto. El cliente no
     puede reconstruir el orden global porque `SourceSummary` no trae `created_at`. Con una sola
     colección elegida el orden de siempre sigue intacto. Declarado en el MODIFIED de
     `orden-de-columna-solo-donde-ordenar-significa-algo`.
2. **¿Qué pasa si una query resuelve con la página desmontada?** Nada que dependa del componente:
   `useQueries` sólo escribe en la caché (no hay `onSuccess` de nivel hook), y el `QueryClient` de
   `/sources` vive en un `ref` de la página, así que se descarta con ella. El borrado sigue usando el
   `onSuccess` **por llamada** de `mutate`, que TanStack no invoca con el observer desmontado.
3. **¿Qué controles navegan a URLs que el cambio congela?** Ninguna URL se congela: la selección vive
   en `sessionStorage`, no en la URL. Los dos enlaces a `/sources` (`AppSidebarClient`,
   `UserMenuClient`) llevan a la misma página, que lee la selección del store al montar; un `<Link>`
   a la URL actual no necesita producir cambio de estado porque no hay estado en la URL.

## Unidades

- [x] **U0** Artefactos: deltas de `sources-management`, `chat-query`, `frontend-design-system`, y
  este `tasks.md`.
- [x] **U1** Selección: `lib/sourcesSelection.ts` + `stores/sourcesSelectionStore.ts` (RED → GREEN).
- [ ] **U2** `CollectionMultiSelector` (RED → GREEN): aria, tri-estado, teclado, Escape/foco, click
  afuera.
- [ ] **U3** Datos: `lib/collectionSources.ts` (unión pura) + `useSourcesOfCollections` (RED → GREEN).
- [ ] **U4** Columna `Colección` por fila y ordenable: `sourcesSort`, `sourcesView`, `SourcesTable`,
  `SourcesTableSection` (RED → GREEN).
- [ ] **U5** `SourcesPanel` multi: carga parcial, fallo parcial/total nombrado con reintento, vacío
  plural, borrado con la colección de la fila (RED → GREEN).
- [ ] **U6** Página + `SourcesFilterBar`: default "Todas", recuerdo en sesión, `activeCollectionId`
  intacto, error de colecciones; e2e `admin_ve_control_alta_source` sin el `selectOption`.
- [ ] **U7** Mutación acotada (fallo parcial omitido en silencio, borrado con la colección de la
  página, `activeCollectionId` pisado, tri-estado) y gates (`lint`, `typecheck`, `ci:validate`).
