# Delta for chat-query

Base: `openspec/specs/chat-query/spec.md`.

- **MODIFIED** `selector-de-coleccion-se-puebla-del-conjunto-resuelto-y-no-gatea-el-chat`: agrega
  el estado "ninguna colección elegida". Se copia entero —sus cuatro scenarios—.

El defecto vive en el componente, así que el arreglo alcanza a sus **cuatro** consumidores:
`/sources`, `/drive-sync-log` y las dos rutas de chat.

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

**SIN COLECCIÓN ELEGIDA, EL SELECTOR MUST MOSTRAR UNA OPCIÓN VACÍA DE PLACEHOLDER** con el texto
**"Elegí una colección"**, y **MUST NOT** mostrar como elegida a ninguna colección. "Sin colección
elegida" incluye dos casos: `activeCollectionId` nulo, y un `activeCollectionId` que **no está** en
la lista recibida (por ejemplo, una colección persistida en el store que la pantalla filtra).
(Previously: el requirement no normaba ese estado, y el componente pasaba `value=""` a un `<select>`
nativo sin ninguna opción vacía, `CollectionSelector.tsx:58`. Un `<select>` cuyo valor no coincide con
ninguna opción **muestra la primera**, y elegir esa primera **no dispara `onChange`**: el usuario veía
una colección que no estaba elegida y no podía elegirla.)

El placeholder **MUST NOT** poder elegirse como colección: elegirlo **MUST NOT** invocar `onSelect`,
y en particular **MUST NOT** invocarlo con la cadena vacía. **Con una colección elegida** que está en
la lista, el placeholder **MUST NOT** ofrecerse y las opciones son exactamente las colecciones.

**Elegir la primera colección de la lista MUST invocar `onSelect` con su id**, igual que cualquier
otra.

**LA COPY VISIBLE DEL SELECTOR MUST DECIR "COLECCIÓN", NO "PROYECTO".** Alcanza a su rótulo, a su
`aria-label`, a su mensaje de lista vacía y a su placeholder. Es deriva de nomenclatura del renombre
ADR-040, no una decisión.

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
constante o a una condición es invisible para el guard. Agregar el placeholder no es excusa para
tocar la clase.

#### Scenario: CollectionSelector renderiza las colecciones del conjunto resuelto

- **GIVEN** `<CollectionSelector collectionIds={['proj-1', 'proj-2']} activeCollectionId="proj-1" onSelect={vi.fn()} />`
- **WHEN** se renderiza el componente
- **THEN** aparecen exactamente dos opciones: "proj-1" y "proj-2", sin placeholder
- **AND** "proj-1" está marcado como seleccionado (aria-selected o valor del select)
- _Verificación vitest:_ `test_collection_selector_renders_the_resolved_collection_ids` — **EXISTENTE**

#### Scenario: CollectionSelector llama onSelect al cambiar la selección

- **GIVEN** `<CollectionSelector collectionIds={['p1', 'p2']} activeCollectionId="p1" onSelect={spy} />`
- **WHEN** el usuario selecciona "p2"
- **THEN** `spy` es llamado con `"p2"`
- _Verificación vitest:_ `test_collection_selector_calls_on_select_with_new_id` — **EXISTENTE**

#### Scenario: sin colección elegida, el selector muestra el placeholder y ninguna colección

- **GIVEN** `<CollectionSelector collectionIds={['p1', 'p2']} activeCollectionId={null} onSelect={spy} />`,
  y por separado el mismo con `activeCollectionId="p9"` (ausente de la lista)
- **WHEN** se renderiza
- **THEN** la opción mostrada es "Elegí una colección", y ni "p1" ni "p2" figura como seleccionada
- _Verificación vitest:_ `test_collection_selector_without_a_selection_shows_the_placeholder` — **a crear**
  (los dos GIVEN en un solo test: el caso del id ausente es el que alcanza la bitácora, que filtra la lista)

#### Scenario: sin colección elegida, elegir la primera colección dispara onSelect

- **GIVEN** `<CollectionSelector collectionIds={['p1', 'p2']} activeCollectionId={null} onSelect={spy} />`
- **WHEN** el usuario selecciona "p1"
- **THEN** `spy` es llamado exactamente una vez con `"p1"`
- _Verificación vitest:_ `test_collection_selector_selecting_the_first_collection_calls_on_select` — **a crear**
  (es el defecto medido: con el `<select>` mostrando la primera, este cambio no disparaba `onChange`)

#### Scenario: el placeholder no se puede elegir como colección

- **GIVEN** el selector sin colección elegida
- **WHEN** se intenta elegir el placeholder
- **THEN** `onSelect` no es llamado, ni con `""` ni con ningún otro valor
- _Verificación vitest:_ `test_collection_selector_placeholder_never_calls_on_select` — **a crear**

#### Scenario: CollectionSelector con lista vacía informa, y NO deshabilita nada (A5)

- **GIVEN** `<CollectionSelector collectionIds={[]} activeCollectionId={null} onSelect={vi.fn()} />`
- **WHEN** se renderiza
- **THEN** el componente muestra el mensaje de "sin colecciones"
- **AND** no deshabilita ni oculta ningún control ajeno a él mismo
- _Verificación vitest:_ `test_collection_selector_empty_informs_without_disabling_submit` — **EXISTENTE**

#### Scenario: la copy visible del selector no dice "proyecto"

- **GIVEN** el selector renderizado con lista poblada, con lista vacía y sin colección elegida
- **WHEN** se inspeccionan su `aria-label`, su rótulo, su mensaje de vacío y su placeholder
- **THEN** ninguno contiene "proyecto" ni "proyectos"
- **AND** el control sigue siendo alcanzable por un `aria-label` que nombra colección
- _Verificación vitest:_ `test_collection_selector_copy_says_collection_not_project` — **EXISTENTE, se amplía**
  al placeholder
