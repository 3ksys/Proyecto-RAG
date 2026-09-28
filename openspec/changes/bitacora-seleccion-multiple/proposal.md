# Proposal: bitacora-seleccion-multiple

> Carril **Grande**: agrega una decisión de autorización nueva, que autoriza sobre **varias**
> colecciones en una sola request. No trae migración. Está apilado sobre
> `feat/selector-multiple-de-colecciones`, que todavía no está en `dev`: `CollectionMultiSelector` y
> la selección simbólica `"all"` salen de esa rama. Artefactos en español neutro.
>
> **Trazabilidad al PRD**: **no hay.** `docs/requirements/` no menciona la bitácora ni la pantalla
> de sincronización. El PRD solo cubre la vinculación de carpetas (UC-A2, `casos-de-uso-...:63`).
> Este cambio es un pedido del usuario que continúa el ciclo archivado
> `2026-09-28-selector-multiple-de-colecciones`, que dejó la bitácora afuera a propósito
> (`tasks.md:12`).

## Intent

En **Sincronización de documentos** (`/drive-sync-log`), hoy se ve **una** colección por vez
(`CollectionSelector`, `page.tsx:320-325`). Gestión de fuentes ya permite ver **Todas, una o
algunas**. El Admin que quiere saber "qué falló hoy" tiene que recorrer las colecciones de a una.

El pedido es usar el mismo selector con checks. En la bitácora esto no se resuelve en el cliente
como en Fuentes: el keyset tiene un cursor opaco por secuencia, y no se puede armar uniendo varias.

## Scope

### In Scope

1. **Listado multi-colección en el servidor**: una sola secuencia keyset `(occurred_at, seq)`
   sobre las colecciones elegidas, con el mismo cursor opaco, el mismo `limit` y el mismo 422 ante
   un cursor ilegible. La forma es `unnest(:ids)` más `CROSS JOIN LATERAL`, con un `ORDER BY ...
   LIMIT` por rama, y un `ORDER BY`/`LIMIT` externo. Cada rama usa `ix_drive_sync_file_events_listing`.
2. **Autorización multi-colección**: cada id tiene que estar en el conjunto resuelto **y** el
   sujeto tiene que ser Admin. Si un id queda afuera, responde 403, **nunca** una intersección
   silenciosa. Una lista vacía también responde 403. Esto se prueba con mutación.
3. **Los guards de rutas se actualizan en el mismo commit que la ruta**. Ninguno puede quedar
   ciego a ella (ver C5).
4. **La pantalla usa `CollectionMultiSelector`**. Ofrece solo colecciones vinculadas (criterio
   `has_linked_drive_folder`, sin cambios). "Todas" es la **intersección entre el conjunto resuelto
   y las vinculadas**. Cambiar la selección vacía la pila de cursores.
5. **La selección de la bitácora deja de escribir la colección activa del chat** (C1).
6. **Semántica con varias colecciones** para la columna Colección, el encabezado "Última corrida",
   el subtítulo, el filtro por ID de Drive, el bucket sin colección y el botón Actualizar, que no
   dispara nada con la selección vacía.

### Out of Scope (no-goals)

| No-goal | Razón |
|---|---|
| Tocar `/sources` o su endpoint | Ya se resolvió con fan-out en el cliente en el ciclo anterior |
| Migración o índice nuevo | El índice existente sirve por rama del `LATERAL` |
| El chat y `CollectionSelector` | El selector simple sigue siendo el del chat |
| Endpoint de corridas o total de eventos | D4 de `drive-sync-event-log` (sin `COUNT(*)`) sigue vigente |
| Clave de permiso nueva | `api-endpoints:2291` lo prohíbe |
| Arreglar los duplicados " (2)" de `sync_drive_corpus.py` | Hallazgo aparte de la exploración, es otro cambio |

## Aclaraciones contra el árbol (contradicciones con el brief)

- **C1. "Hoy la bitácora pide elegir" es cierto solo a medias.** La pantalla lee `collectionStore`,
  que es el `activeCollectionId` **del chat** (`page.tsx:6,139`). Si esa colección está vinculada,
  entra preseleccionada. Además, elegir en la bitácora **escribe** la colección activa del chat
  (`page.tsx:260-263`). `/sources` ya se desacopló con `sourcesSelectionStore`; la bitácora es la
  última pantalla de Admin que pisa el store del chat.
- **C2. El bucket "sin colección" no es solo `unattributed`.** Es `collection_id IS NULL`
  (`drive_sync_event_log_repository.py:150`) y contiene tres códigos: `unattributed`,
  `cursor_held` y `budget_starved`. Esos dos últimos son por unidad de Drive. Es cierto que es de
  alcance organización y que no depende de la selección.
- **C3. Una corrida no es de una colección.** La corrida de corpus es **por unidad de Drive**
  (`sync_drive.py:591-595`); la inicial es por colección (`:481-484`). Con varias colecciones,
  "Última corrida · N eventos en esta página" (`page.tsx:282-286`) mezcla las dos formas.
- **C4. El selector está tipado para Fuentes.** `CollectionMultiSelectorProps.selection` usa
  `SourcesCollectionSelection` (`CollectionMultiSelector.tsx:54`), y el store es
  `sourcesSelectionStore`. Reusarlo en la bitácora obliga a generalizar el tipo.
- **C5. Hay más guards que los tres del brief.** Confirmados: `_is_protected`
  (`test_require_dependency.py:889-894`), `test_no_protected_endpoint_allows_optional_project_id`
  (`:982`) y los prefijos (`test_sources_routes_require_admin_subject.py:31-34`). Faltaban estos:
  - el piso anti-vacuidad `>= 8` (`:1036`);
  - `test_every_route_carries_an_authorization_decision` (`:1054`), que falla ante una factory que
    no esté en `_is_protected`;
  - el set `_EXPECTED` de seis rutas (`test_sources_routes_...:37-44`);
  - el requirement `la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin`
    (`api-endpoints:2442`), que enumera las rutas.
- El resto de las afirmaciones del brief está verificado: el repositorio (`:130,157,163`), el
  índice (migración `20260918_0001:239-241`), `_resolve_collection_id` (lee solo el path y el body,
  `rbac.py:116-133`), `api-endpoints:2291-2293` y `DriveSyncEventsTable.tsx:260-262`.

## Las tres preguntas que el repo exige

1. **¿Qué pierde el usuario que hoy tiene?**
   - La preselección desde la colección activa del chat (C1). Hoy, además, elegir en la bitácora
     cambia la colección del chat, y ese acople desaparece.
   - El subtítulo "en {colección}" y un "Última corrida" que era de una sola colección (C3).
   - Nada de datos: con una sola colección tildada, la secuencia MUST ser idéntica a la de hoy.
2. **¿Qué pasa si una operación async resuelve con el componente desmontado?** La pantalla es de
   lectura pura, sin mutaciones. El riesgo es otro: una respuesta de la selección **anterior** que
   llega tarde. La query key MUST incluir la selección normalizada, y no se puede pintar la página
   previa (sin `placeholderData`) con otra selección. El polling de 30 s se mantiene.
3. **¿Qué controles navegan a la URL que este cambio congela?** La selección no está en la URL. El
   único enlace es `href="/drive-sync-log"` (`UserMenuClient.tsx:321`), y no cambia. Si D1 crea
   una ruta de API nueva, la actual sigue existiendo o se retira con un grep de referencias.

## Decisiones abiertas (se resuelven en `design`)

> **Cerradas en `design.md`**, que las numera D1–D9 según el brief. Equivalencias con esta tabla:
> D1 → D1; D2 → D2; D3 → D3; D4 → D8; D5 → D6; D6 → D4; D7 → D4; D8 → D5; D9 → D7 y D8.

| # | Decisión | Nota |
|---|---|---|
| **D1** | Forma de la ruta | Una ruta bare con `collection_id` repetido en la query, contra mantener la ruta scopeada y sumar una multi. La bare contradice `api-endpoints:2291-2293` y escapa a los guards (C5) |
| **D2** | Forma de la factory | Una factory nueva (`require_admin_subject_many`?) incluida en `_is_protected` y con su propio guardrail de "exige ids", o una extensión de `require_admin_subject` |
| **D3** | Tope de ids y cómo viaja "Todas" | Si el cliente manda la lista explícita, hace falta un tope (422 si se supera). Si el servidor resuelve `"all"` como conjunto ∩ vinculadas, el tope solo aplica a listas explícitas |
| **D4** | Colección elegida que dejó de estar vinculada o de ser visible | 403 contra descartarla con aviso. El 403 es coherente con el ítem 2; el descarte es más amable pero tiene que ser **visible** |
| **D5** | Columna Colección | Hoy es un único `collectionName` (`DriveSyncEventsTable.tsx:260-262`); pasaría a ser un nombre por fila, a partir de `event.collection_id` |
| **D6** | Filtro por ID de Drive con varias colecciones | El `_AND_FILE` dentro de cada rama, ¿alcanza sin índice nuevo? Hay que medirlo con `EXPLAIN` |
| **D7** | Bucket sin colección con varias colecciones | Es de organización (C2): ¿sigue siendo un toggle que reemplaza la selección? |
| **D8** | "Última corrida" con varias colecciones | Mantenerla, redefinirla u ocultarla (C3) |
| **D9** | Store de la selección | Uno propio de la bitácora, o compartido con Fuentes (P2); en los dos casos, generalizar el tipo (C4) |

## Capabilities

### New Capabilities
- Ninguna.

### Modified Capabilities
- `drive-sync-event-log`: `la-bitacora-elige-su-propia-coleccion...` (`:744-792`) y
  `ningun-control-...-sin-coleccion` (`:794-826`, que pasa a hablar de "selección vacía").
  También `...-solo-colecciones-con-carpeta-vinculada` (`:828-882`) y
  `...-guards-transversales-con-los-controles-nuevos` (`:884-902`, porque ya no es un `<select>`).
  Posiblemente `la-pantalla-es-una-sola-tabla...` (`:433`), por D5 y D8.
- `api-endpoints`: `get-bitacora-...-por-keyset` (`:2284-2308`), por la ruta, la autorización multi
  y la nota del bucket. También `la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin`
  (`:2442`), que enumera las rutas.
- `frontend-design-system`: solo si el contrato de `CollectionMultiSelector` nombra a Fuentes como
  su único usuario.
- `sources-management`: solo si D9 comparte la selección con Fuentes.

## Approach

**Backend**: la factory de autorización multi (D2); después, `_compose_listing` gana una variante
`LATERAL` construida solo con constantes del módulo, y el `EXPLAIN` se hace sobre el string que se
ejecuta (el precedente es `:196-199`). El cursor y el 422 no cambian. **Frontend**: la pantalla
monta `CollectionMultiSelector` con las vinculadas y un store propio (D9), y le pasa la selección al
hook. La tabla recibe un mapa de nombres.

## Affected Areas

| Área | Impacto | Descripción |
|---|---|---|
| `apps/backend/src/mobeats_kb/api/routers/drive_sync_events.py` | Modified | Ruta (D1) |
| `apps/backend/src/mobeats_kb/api/dependencies/rbac.py` | Modified | Factory multi (D2) |
| `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/drive_sync_event_log_repository.py`, `ports/drive_sync_event_log_port.py` | Modified | Listado `LATERAL` |
| `apps/backend/tests/unit/test_require_dependency.py`, `test_sources_routes_require_admin_subject.py` | Modified | Guards (C5) |
| `apps/frontend/app/(app)/drive-sync-log/page.tsx`, `lib/api/useDriveSyncEvents.ts`, `components/molecules/DriveSyncEventsTable*.tsx`, `CollectionMultiSelector.tsx`, un store nuevo | Modified/New | Pantalla |
| `openspec/specs/{drive-sync-event-log,api-endpoints}` | Modified | Deltas |

## Risks

| Riesgo | Prob. | Mitigación |
|---|---|---|
| **Fuga entre colecciones**: la factory interseca en silencio o acepta la lista vacía | Media | 403 explícito, tests por id ajeno o vacío, y mutación sobre la guarda |
| **Una ruta bare escapa a los guards** sin ningún ruido | Alta si D1 elige bare | Actualizar los guards y `_EXPECTED` en el mismo commit, más un fixture con una ruta mal gateada |
| **El costo del `LATERAL` crece con N** (N ramas × `limit`) | Media | Tope (D3) y `EXPLAIN` medido con muchas colecciones y retención grande |
| **Secuencia incorrecta en los empates** (`occurred_at` igual entre colecciones) | Media | `seq` en el orden interno y en el externo, con un test de empates entre colecciones |
| **Romper el chat** al desacoplar el store | Baja | La bitácora deja de importar `collectionStore`, con un test que lo verifique |

## Rollback Plan

Revertir los commits. No hay migración ni datos nuevos. Si D1 mantiene la ruta scopeada, el
frontend anterior sigue funcionando contra el backend nuevo. La selección vive en sessionStorage y
se descarta sola.

## Dependencies

- `feat/selector-multiple-de-colecciones` mergeada en `dev` antes que esta rama.
- Docker arriba (`docker version`) y `KB_REQUIRE_INTEGRATION=1`: el `LATERAL`, el `EXPLAIN` y la
  autorización se prueban contra Postgres real.

## Success Criteria

- [ ] Con "Todas", la bitácora muestra en una sola secuencia los eventos de todas las colecciones
      vinculadas, y el cursor pagina sin perder ni duplicar filas, empates incluidos.
- [ ] Con una colección tildada, las páginas son idénticas a las del endpoint actual.
- [ ] Un id fuera del conjunto resuelto, o la lista vacía, responden 403. Un no-Admin responde 403.
- [ ] Los guards de rutas encuentran la ruta nueva, y un fixture mal gateado los pone en rojo.
- [ ] El `EXPLAIN` del string ejecutado muestra un Index Scan por rama y ningún `Sort` sobre la tabla.
- [ ] Elegir en la bitácora no cambia la colección activa del chat.
- [ ] D1 a D9 quedan resueltas en `design.md`.

## Proposal question round

**Resueltas por el usuario (2026-09-28).** No se reabren. `design.md` las aplica.

| # | Pregunta | Respuesta |
|---|---|---|
| **P1** | Al entrar a la bitácora sin nada recordado, ¿la selección es **"Todas"**? | **Resuelta: "Todas"**. Es simbólica: conjunto resuelto ∩ colecciones vinculadas, incluidas las futuras |
| **P2** | ¿La selección es independiente de la de Gestión de fuentes y de la del chat? | **Resuelta: selección propia** (store y clave de sessionStorage nuevos), independiente de Fuentes y del chat. La bitácora **deja de escribir** `collectionStore.activeCollectionId` (C1) |
| **P3** | Una colección elegida que dejó de estar vinculada o de estar a tu alcance: ¿error, o desaparece con un aviso? | **Resuelta: se descarta con un aviso**, no con un error. Pedir una colección **fuera del conjunto resuelto** es **403** en el servidor, y nunca se recorta en silencio |
| **P4** | Con varias colecciones, ¿"Última corrida" sirve? | **Resuelta**: con **varias**, muestra la **fecha y el identificador** de la corrida más reciente dentro de la selección, **sin** "N eventos en esta página". Con **una**, se ve como hoy |
