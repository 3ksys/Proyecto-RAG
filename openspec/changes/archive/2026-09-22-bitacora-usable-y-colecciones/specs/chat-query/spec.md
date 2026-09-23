# Delta for chat-query

Base: `openspec/specs/chat-query/spec.md`. Este delta **modifica un solo requirement**,
`selector-de-coleccion-se-puebla-del-conjunto-resuelto-y-no-gatea-el-chat`, que es el dueño
normativo de `CollectionSelector`. El bloque va copiado **entero** —sus cuatro scenarios incluidos—
porque el archivado reemplaza el requirement completo.

Lo que cambia es **copy visible**, no conducta: el renombre de proyectos a colecciones (ADR-040)
quedó a medias en la superficie, y el selector todavía dice "Proyecto".

## MODIFIED Requirements

### Requirement: selector-de-coleccion-se-puebla-del-conjunto-resuelto-y-no-gatea-el-chat

El componente `CollectionSelector` MUST ser puro: recibe `collectionIds: string[]`,
`activeCollectionId: string | null` y `onSelect: (id: string) => void` por props. MUST NOT leer el store
ni hacer fetch internamente.

**La lista MUST salir del conjunto RESUELTO en el servidor** —`GET /collections`, vía
`lib/api/useCollections`— y MUST NOT salir de `claims.project_ids`, que ya no existe. Es la misma fuente
de la que ya salían los NOMBRES en esa misma página, así que desaparece la posibilidad de que la
lista de ids y la de nombres discrepen.

El `collectionStore` MUST persistir el `activeCollectionId` entre renders (Zustand).

**LA COPY VISIBLE DEL SELECTOR MUST DECIR "COLECCIÓN", NO "PROYECTO".** Alcanza a su rótulo, a su
`aria-label` y a su mensaje de lista vacía. Hoy el `aria-label` dice "Seleccionar proyecto" y el
vacío dice "No hay proyectos asignados", mientras el componente, el hook, el store, el endpoint y el
modelo de respuesta ya dicen colección: es deriva de nomenclatura del renombre ADR-040, no una
decisión.
(Previously: el mensaje de lista vacía se normaba como *"No hay proyectos asignados" o equivalente
i18n*, y el `aria-label` no estaba normado, con lo que la copy de "proyecto" quedaba amparada por el
propio requirement.)

**Y "proyecto" NO se borra del producto.** `personal-projects` es una capability distinta y viva —el
agrupador **estrictamente personal** de conversaciones—, con su propia pantalla, su propio endpoint y
su propio rótulo "Proyectos". Este requirement alcanza **sólo** al selector de colección y a la copy
que lo acompaña; tocar los textos de proyectos personales sería un renombre semánticamente falso.
Lo mismo vale para el nombre del módulo `projects.py` y para las rutas de API: **MUST NOT**
renombrarse en este cambio.

Cuando se lo renderiza con una lista vacía, `CollectionSelector` MUST mostrar un mensaje informativo
que nombre **colecciones** (o su equivalente i18n).

**Y con la lista vacía, ni el selector ni la página que lo monta MUST deshabilitar el submit de la
pregunta ni ocultar la conversación (A5).** El conjunto vacío es una configuración **legal**
(`general-query-scope §general-con-conjunto-vacio-degrada-a-cero-chunks-sin-error`,
`conversation-endpoints §el-titular-de-conjunto-vacio-alcanza-su-propio-historial`), no un estado de
error, y la consulta en modo General no necesita ninguna colección. La regla de pantalla completa
está en `§las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada`.

**El rediseño del selector de scope hacia "Área de consulta" sigue siendo PR6a y NO entra acá.**

El selector **es un `<select>` nativo**, así que MUST conservar su clase `bg-*` **incondicional en su
propio tag**: el escaneo de `native-control-themed-background` es textual y un `bg-*` movido a una
constante o a una condición es invisible para el guard. Tocar la copy no es excusa para tocar la
clase.

#### Scenario: CollectionSelector renderiza las colecciones del conjunto resuelto

- **GIVEN** `<CollectionSelector collectionIds={['proj-1', 'proj-2']} activeCollectionId="proj-1" onSelect={vi.fn()} />`
- **WHEN** se renderiza el componente
- **THEN** aparecen exactamente dos opciones: "proj-1" y "proj-2"
- **AND** "proj-1" está marcado como seleccionado (aria-selected o valor del select)
- _Verificación vitest:_ `test_collection_selector_renders_the_resolved_collection_ids` — **EXISTENTE**

#### Scenario: CollectionSelector llama onSelect al cambiar la selección

- **GIVEN** `<CollectionSelector collectionIds={['p1', 'p2']} activeCollectionId="p1" onSelect={spy} />`
- **WHEN** el usuario selecciona "p2"
- **THEN** `spy` es llamado con `"p2"`
- _Verificación vitest:_ `test_collection_selector_calls_on_select_with_new_id` — **EXISTENTE**
  (este test busca el control por su `aria-label`, así que el cambio de copy lo toca)

#### Scenario: CollectionSelector con lista vacía informa, y NO deshabilita nada (A5)

- **GIVEN** `<CollectionSelector collectionIds={[]} activeCollectionId={null} onSelect={vi.fn()} />`
- **WHEN** se renderiza
- **THEN** el componente muestra el mensaje de "sin colecciones"
- **AND** no deshabilita ni oculta ningún control ajeno a él mismo
- _Verificación vitest:_ `test_collection_selector_empty_informs_without_disabling_submit` — **EXISTENTE**

#### Scenario: la copy visible del selector no dice "proyecto"

- **GIVEN** el selector renderizado con lista poblada y con lista vacía
- **WHEN** se inspeccionan su `aria-label`, su rótulo y su mensaje de vacío
- **THEN** ninguno contiene "proyecto" ni "proyectos"
- **AND** el control sigue siendo alcanzable por un `aria-label` que nombra colección
- _Verificación vitest:_ `test_collection_selector_copy_says_collection_not_project` — **a crear**
  (las dos mitades juntas: sin la segunda, borrar el `aria-label` haría pasar el test — un test que
  sólo afirma una ausencia pasa con el control roto)

#### Scenario: la página no lee ningún claim de proyectos (A5)

Control negativo de la fuente. Sin él, leer `claims.project_ids` —que hoy es `undefined`— y caer a
`[]` produce una pantalla que se ve idéntica a la correcta cuando el catálogo real también está
vacío.

- **GIVEN** las dos rutas de chat con un `authStore` cuyos claims no tienen `project_ids` y un
  `GET /collections` que devuelve dos colecciones
- **WHEN** la página renderiza
- **THEN** el selector ofrece las **dos** colecciones del servidor
- _Verificación vitest:_ `test_chat_pages_populate_the_selector_from_the_projects_endpoint` — **EXISTENTE**
  (vive en `ChatPage.test.tsx`. El spec base lo marcaba **"a crear"** y era falso: es la quinta marca
  rancia de esta familia que este repo documenta, y se corrige acá porque este bloque reemplaza el
  requirement entero)

## ADDED Requirements

### Requirement: los-controles-negativos-de-copy-cubren-tambien-el-texto-renombrado

Un control negativo escrito contra una cadena **literal** queda ciego cuando esa cadena se renombra,
y eso **MUST** tratarse en el mismo commit que la renombra.

El caso concreto: `las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada` incluye el scenario
*"el mensaje de 'seleccioná un proyecto' no queda en ninguna de las dos rutas"*, y su verificador
`test_neither_chat_route_asks_the_user_to_select_a_project` busca el texto **"Seleccioná un
proyecto"**. Con la copy renombrada, ese test seguiría **verde** aunque una ruta de chat volviera a
renderizar *"Seleccioná una colección"*: pasaría a proteger una cadena muerta.

El control **MUST** cubrir las dos formas —la vieja y la renombrada—, y el requirement que lo contiene
**MUST NOT** debilitarse: las dos rutas de chat siguen montando `ChatPanel` exista o no colección
activa, y ninguna precondición de colección o de área MUST ocupar el lugar de la compuerta retirada.

Este requirement es **general para este ciclo**, no una excepción: cualquier otro control negativo
que dependa de una cadena renombrada por este cambio MUST actualizarse igual.

#### Scenario: el control negativo de las rutas de chat cubre las dos formas de la copy

- **GIVEN** las dos rutas de chat con `GET /collections` devolviendo `[]`
- **WHEN** cada una renderiza
- **THEN** no aparece ni "Seleccioná un proyecto" ni "Seleccioná una colección" ni equivalente
- _Verificación vitest:_ `test_neither_chat_route_asks_the_user_to_select_a_project` — **EXISTENTE, se amplía**
  (mata al mutante que restituye el cartel con la copy nueva, que hoy sobrevive)
