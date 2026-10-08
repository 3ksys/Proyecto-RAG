# Delta for sources-management

Base: `openspec/specs/sources-management/spec.md`. Fuente: brief del orquestador del 2026-10-08
(carril Chico, solo frontend). Medido en signoz-dev el 2026-10-08: con "Todas las colecciones",
`/sources` dispara un `GET /collections/{collection_id}/sources` por colección (~40-45 a la vez).
Una de esas requests tardó 1,30 s, de los cuales tres spans `connect` sumaron 627 + 214 + 74 ms y
los `SELECT` ~110 ms; una request que llega sola tiene `connect` ≈ 1 ms. Causa probable: los
engines de SQLAlchemy del backend (son 2) usan el `QueuePool` por defecto (`pool_size` 5,
`max_overflow` 10, y las conexiones de overflow se cierran al devolverse), así que una ráfaga de
~40 requests abre conexiones TLS nuevas a RDS. Acotar el frontend **reduce** esa ráfaga; no
garantiza que no se abra ninguna conexión de overflow (cada request puede pedir ~3 conexiones, y el
tope es por pestaña del navegador, compartido con el resto de los usuarios del backend). El efecto
real se mide después del deploy (tarea 4.1). Además, mientras alguna colección está pendiente la pantalla muestra
"Cargando las fuentes de <nombre de cada colección pendiente>…", un párrafo largo que el usuario
pidió **quitar** explícitamente.

**Qué pierde el usuario (aceptado por él):** la señal explícita de "todavía falta cargar X". Mientras
haya colecciones pendientes, el total de la paginación y el orden de la tabla son los de lo que ya
llegó, sin aviso. Precedente: `fuentes-sin-skeleton` ya decidió que la carga no se anuncia.

**Fuera de alcance:** el pool del backend (no cambia: `git diff --stat dev..HEAD -- apps/backend`
vacío). El aviso de fallo parcial (`role="alert"`, con "Reintentar") queda **idéntico**.

## MODIFIED Requirements

### Requirement: union-de-fuentes-por-coleccion-con-fallo-parcial-visible

Cada colección elegida MUST pedirse con **una query propia** sobre la **misma clave** que
`useSources`, `['sources', collection_id]`, para que las invalidaciones existentes (borrado, alta,
timeout) sigan refrescando la colección que tocan. Cada fila MUST etiquetarse en el cliente con el
`collection_id` y el nombre de la colección cuya respuesta la trajo; el orden de la unión MUST ser el
de las colecciones en el conjunto resuelto, y dentro de cada una el de su respuesta. Filtrar →
ordenar → paginar sigue siendo de cliente sobre la unión (`§orden-de-operaciones-filtrar-ordenar-paginar`).

- **Carga**: mientras **ninguna** colección respondió, el panel MUST NOT renderizar nada: ni esqueleto,
  ni spinner, ni el texto de estado vacío (decir "no hay fuentes" antes de que llegue una respuesta
  sería falso).
  Si **algunas** respondieron, MUST mostrar sus filas y **nada más** sobre las pendientes: ni un
  indicador de estado (`role="status"`), ni un texto "Cargando las fuentes de …", ni el texto de
  estado vacío. Se muestran porque esperar a la más lenta castiga todas las demás; no se anuncia la
  carga por decisión del usuario (2026-10-08), que acepta que mientras haya pendientes el total de
  la paginación y el orden sean los de lo que ya llegó.
  El texto de estado vacío MUST aparecer solo cuando **ninguna** colección sigue pendiente.
- **Fallo parcial**: si falla la petición de una colección, la tabla MUST mostrar lo que llegó y un
  aviso (`role="alert"`) que **nombra** cada colección que falló, con un control "Reintentar" que la
  vuelve a pedir. Una colección fallida **MUST NOT** omitirse en silencio: una tabla con una colección
  de menos es indistinguible de una colección sin fuentes.
- **Fallo total**: si fallan todas, el panel MUST mostrar el estado de error, nombrando las colecciones
  y con "Reintentar".

(Previously: *"Si **algunas** respondieron, MUST mostrar sus filas **y** un indicador de estado
(`role="status"`) que nombra las colecciones que faltan."*)

#### Scenario: la unión etiqueta cada fila con su colección

- **GIVEN** dos colecciones con una fuente cada una
- **WHEN** se unen sus respuestas
- **THEN** cada fila lleva el `collection_id` y el nombre de su colección, en el orden del conjunto
- _Verificación vitest:_ `test_union_labels_every_row_with_its_collection_id_and_name`
  (`collectionSources.test.ts`)

#### Scenario: una query por colección, sobre la clave compartida

- **GIVEN** dos colecciones elegidas
- **WHEN** se monta el hook de la unión
- **THEN** hay exactamente una query `['sources', id]` por colección, y invalidar una la vuelve a pedir
- _Verificación vitest:_ `test_use_sources_of_collections_uses_one_sources_query_per_collection_on_the_shared_key`
  (`useSources.test.ts`)

#### Scenario: mientras ninguna colección respondió, el panel no renderiza nada

- **GIVEN** el conjunto resuelto todavía cargando, o colecciones elegidas sin ninguna respuesta aún
- **WHEN** se renderiza el panel
- **THEN** el panel está vacío: sin esqueleto, sin spinner, sin "no hay fuentes" y sin "Seleccioná"
- _Verificación vitest:_ `test_renders_nothing_while_the_collections_set_is_loading`,
  `test_renders_nothing_while_no_collection_has_answered`,
  `test_sources_panel_renders_nothing_while_no_collection_has_answered` (`SourcesPanel.test.tsx`)

#### Scenario: una colección que falla se nombra y se reintenta

- **GIVEN** dos colecciones elegidas, una responde y la otra falla
- **WHEN** se renderiza el panel
- **THEN** la tabla muestra las filas de la que respondió
- **AND** un aviso nombra la que falló, y "Reintentar" la vuelve a pedir **solo a ella**: las
  colecciones que respondieron MUST NOT volver a pedirse
- _Verificación vitest:_ `test_sources_panel_names_the_failed_collection_and_retries_it`
  (`SourcesPanel.test.tsx`), `test_union_keeps_arrived_rows_and_names_the_failed_collection`,
  `test_use_sources_of_collections_reports_a_failed_collection_without_dropping_the_others`,
  `test_sources_panel_retry_re_requests_only_the_failed_collection_through_the_real_hook`
  (`SourcesPanel.retry-integration.test.tsx`: panel + hook reales, solo `apiClient` mockeado)

#### Scenario: si fallan todas, el error las nombra

- **GIVEN** dos colecciones elegidas y las dos fallan
- **WHEN** se renderiza el panel
- **THEN** aparece el estado de error con los dos nombres y "Reintentar"
- _Verificación vitest:_ `test_sources_panel_all_failed_names_every_collection`

#### Scenario: con respuestas en vuelo, las que llegaron se muestran sin anunciar la carga

- **GIVEN** dos colecciones elegidas, una respondida y otra cargando
- **WHEN** se renderiza el panel
- **THEN** se ven las filas que llegaron
- **AND** no hay ningún `role="status"`, ningún texto "Cargando" y ningún `sources-partial-loading`
- _Verificación vitest:_ `test_sources_panel_shows_arrived_rows_without_any_loading_notice`
  (`SourcesPanel.test.tsx`), `test_union_reports_pending_collections_apart_from_failed_ones`

#### Scenario: con una colección pendiente, nunca se dice "no hay fuentes"

- **GIVEN** dos colecciones elegidas, una respondida **sin** fuentes y otra cargando
- **WHEN** se renderiza el panel
- **THEN** no aparece el estado vacío (`sources-empty`, "No hay fuentes…") ni ningún texto "Cargando"
- _Verificación vitest:_ `test_sources_panel_never_shows_the_empty_state_while_a_collection_is_pending`
  (`SourcesPanel.test.tsx`)

#### Scenario: el fallo parcial se sigue nombrando aunque otra colección esté pendiente

- **GIVEN** tres colecciones elegidas: una respondida, una fallida y una cargando
- **WHEN** se renderiza el panel
- **THEN** el `role="alert"` nombra solo la fallida, con "Reintentar"
- **AND** no hay ningún texto "Cargando" que nombre la pendiente
- _Verificación vitest:_ `test_sources_panel_names_the_failed_collection_while_another_is_still_pending`
  (`SourcesPanel.test.tsx`)

#### Scenario: varias colecciones sin fuentes lo dicen en plural

- **GIVEN** dos colecciones elegidas que responden sin fuentes
- **WHEN** se renderiza el panel
- **THEN** el mensaje dice "No hay fuentes ingresadas aún en las colecciones elegidas."
- _Verificación vitest:_ `test_sources_panel_empty_message_for_several_collections`

### Requirement: orden-y-filtro-son-cliente-sobre-el-dataset-completo (agregado por `sources-table-column-normalization-and-sorting`)

El ordenamiento y el filtrado de esta tabla MUST ser puros y del lado del cliente sobre el dataset
**completo en memoria**, y el backend MUST NOT cambiar por este requirement. Cada colección
elegida se pide con una request propia (`GET /collections/{collection_id}/sources`, clave
`['sources', collection_id]`) que trae **todas** sus fuentes, y `list_sources` no acepta paginación,
ordering ni filtros. El dataset completo es la **unión** de esas respuestas.

(Previously: *"`useSources(projectId)` trae todas las fuentes del proyecto en una request"* — una sola
colección, una sola request.)

Esa es la precondición que hace correcto el diseño: un header de orden no puede mentir sobre filas
que no ve porque las ve todas. Si la cantidad de fuentes por proyecto creciera a miles, la paginación
MUST mudarse al servidor y el ordenamiento y el filtrado MUST mudarse con ella en el mismo cambio.
Esa frontera queda **registrada, no construida**.

**Excepción transitoria declarada (2026-10-08, `fuentes-carga-acotada`):** mientras alguna
colección sigue pendiente, la tabla muestra la unión de lo que ya llegó **sin anunciarlo**
(`§union-de-fuentes-por-coleccion-con-fallo-parcial-visible`); durante ese lapso el total de la
paginación y el orden son los del subconjunto que llegó. Es decisión del usuario, que prefirió
quitar el aviso de carga.

#### Scenario: las funciones de orden y filtro son puras y totales

- **GIVEN** una lista vacía, una lista con un `format_label` nulo, y una clave de orden nula
- **WHEN** se llama a las funciones de orden y filtro
- **THEN** ninguna tira, ninguna devuelve `undefined`, y ninguna muta el array de entrada
- _Verificación vitest:_ `test_sort_sources_is_total_and_does_not_mutate_its_input`,
  `test_filter_sources_is_total_on_an_empty_list_and_a_null_format_label`

#### Scenario: con una respuesta todavía en vuelo, la tabla muestra lo que llegó sin anunciarlo

- **GIVEN** dos colecciones elegidas, una ya respondida y otra todavía cargando
- **WHEN** se renderiza la tabla
- **THEN** las filas que llegaron se muestran y no hay ningún indicador de carga
- _Verificación vitest:_ `test_sources_panel_shows_arrived_rows_without_any_loading_notice`
  (`SourcesPanel.test.tsx`)

## ADDED Requirements

### Requirement: pedidos-de-fuentes-por-coleccion-con-concurrencia-acotada

Los `GET /collections/{collection_id}/sources` que emite el frontend MUST tener **como máximo 4
en vuelo a la vez** por pestaña del navegador, en total y no por pantalla: el tope lo impone un
semáforo de módulo que envuelve el fetch dentro del `queryFn` compartido (`sourcesQueryOptions` en
`lib/api/useSources.ts`), así que lo respetan `useSources`, `useSourcesOfCollections`, un remontaje
y cualquier otro consumidor de esa clave. El tope se nombra con una constante
(`SOURCES_FETCH_CONCURRENCY = 4`), elegida por debajo del `pool_size` 5 del backend para **reducir**
la ráfaga contra el pool. No garantiza que no se abran conexiones de overflow: el backend tiene 2
engines, una request mostró ~3 spans `connect`, y el tope es por pestaña y se comparte el pool con
los demás usuarios. El efecto real se mide después del deploy (tarea 4.1).

- Las claves `['sources', collection_id]`, el `retry` y la semántica de la unión MUST NOT cambiar.
- Un fetch que falla MUST liberar su lugar (`finally`): un error no puede achicar el tope.
- Un fetch encolado MUST arrancar en cuanto se libera un lugar, en orden de llegada (FIFO).
- El `queryFn` MUST pasarle al semáforo el `signal` de TanStack. Un fetch cuyo `signal` se aborta
  mientras está **encolado** (`cancelQueries`, el refetch de una invalidación, o la query que pierde
  su último observador) MUST salir de la cola y rechazar con el motivo del aborto, **sin** ocupar un
  lugar ni emitir la request: una query nueva no espera detrás de las abandonadas. Una request ya en
  vuelo no se aborta (`apiClient` no acepta `signal`: maneja su propio `AbortController`) y conserva
  su lugar hasta resolverse.
- El semáforo envuelve solo la request hoja (`apiClient`): ningún fetch encolado espera a otro
  fetch de la misma familia para completarse, así que no hay interbloqueo por anidamiento.

#### Scenario: con diez colecciones, nunca hay más de cuatro pedidos en vuelo

- **GIVEN** diez colecciones elegidas y un `apiClient` cuyas respuestas se resuelven a mano
- **WHEN** se monta `useSourcesOfCollections` y se van resolviendo las respuestas de a una
- **THEN** en ningún momento hay más de 4 llamadas sin resolver
- **AND** las diez terminan en `success` y la unión trae las filas de las diez
- _Verificación vitest:_ `test_sources_fetches_never_exceed_four_in_flight_and_all_resolve`
  (`useSources.test.ts`)

#### Scenario: un pedido que falla libera su lugar

- **GIVEN** seis colecciones elegidas y las primeras cuatro respuestas **rechazadas**
- **WHEN** se rechazan esas cuatro
- **THEN** las dos colecciones encoladas se piden, y terminan en `success`
- **AND** las cuatro rechazadas quedan en `error`
- _Verificación vitest:_ `test_a_failed_sources_fetch_releases_its_slot` (`useSources.test.ts`)

#### Scenario: los pedidos encolados salen en orden de llegada

- **GIVEN** diez colecciones elegidas, cuatro en vuelo y seis encoladas
- **WHEN** se van liberando los lugares de a uno
- **THEN** el orden de las llamadas a `apiClient` es el orden en que se encolaron
- _Verificación vitest:_ `test_queued_sources_fetches_start_in_arrival_order` (`useSources.test.ts`)

#### Scenario: un pedido cancelado mientras espera no sale nunca

- **GIVEN** catorce colecciones elegidas, cuatro en vuelo y diez encoladas
- **WHEN** se cancelan seis de las encoladas y después se van resolviendo las que salen
- **THEN** ninguna de las seis canceladas llama a `apiClient`
- **AND** las cuatro encoladas no canceladas salen igual, en orden de llegada, y nunca hay más de 4
  en vuelo
- _Verificación vitest:_ `test_a_sources_fetch_cancelled_while_queued_never_sends_its_request`
  (`useSources.test.ts`)

#### Scenario: una query nueva no espera detrás de las abandonadas

- **GIVEN** diez colecciones elegidas, cuatro en vuelo y seis encoladas
- **WHEN** el usuario pasa a una sola colección distinta (las diez pierden sus observadores) y se
  libera un lugar
- **THEN** el siguiente pedido que sale es el de la colección nueva, no uno de los abandonados
- _Verificación vitest:_ `test_a_fresh_sources_fetch_does_not_wait_behind_abandoned_ones`
  (`useSources.test.ts`)
