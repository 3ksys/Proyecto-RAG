# Delta for drive-sync-event-log

Base: `openspec/specs/drive-sync-event-log/spec.md`. Carril **Chico**.

- **MODIFIED** `la-bitacora-elige-su-propia-coleccion-y-nunca-miente-cuando-no-hay-ninguna`: el mismo
  principio ("no hay eventos" es una afirmación sobre los datos) extendido a la carga y al fallo. La
  regla que prohíbe `placeholderData` no cambia; es la causa de que la carga se viera vacía.

## MODIFIED Requirements

### Requirement: la-bitacora-elige-su-propia-coleccion-y-nunca-miente-cuando-no-hay-ninguna

La pantalla de bitácora MUST renderizar **su propio selector de colecciones con checks**, reusando
`CollectionMultiSelector` (`frontend-design-system §selector-multiple-de-colecciones-accesible`), que
permite elegir **todas**, **una** o **algunas** de las colecciones **vinculadas**
(`en-la-bitacora-el-selector-ofrece-solo-colecciones-con-carpeta-vinculada`).

- **Por defecto, sin nada recordado, la selección MUST ser "Todas"**, guardada como el valor
  simbólico `"all"`: significa el conjunto resuelto ∩ las vinculadas, incluidas las que se vinculen
  después. Rigen las mismas reglas de "Todas" que en Fuentes
  (`sources-management §seleccion-multiple-de-colecciones-en-fuentes`): **sólo** activar la fila
  "Todas" produce `"all"`, y una lista que hoy cubre todo sigue siendo lista.
- La selección MUST recordarse en `sessionStorage` (nunca `localStorage`) bajo una clave **propia**,
  `mobeats_kb.drive_sync_log_collection_selection`, independiente de la de Fuentes y de la del chat.
- La pantalla **MUST NOT** leer ni escribir `activeCollectionId` del `collectionStore`: elegir en la
  bitácora MUST NOT cambiar la colección del chat, y la colección del chat MUST NOT preseleccionar
  nada en la bitácora.
- La petición MUST llevar la **lista explícita** de ids resueltos; "Todas" viaja como las vinculadas
  resueltas, nunca como un marcador que el servidor interprete.
- Una respuesta de una selección anterior **MUST NOT** pintarse bajo la selección actual, tampoco
  mientras la nueva carga.
- **Subtítulo**: con una colección resuelta, su nombre; con `"all"`, "todas las colecciones
  vinculadas"; si no, "{N} colecciones".

> **Esto corrige una lectura de D7 del ciclo anterior**, que decía *"ruta hermana con el selector de
> colección compartido"*. Se implementó compartiendo **el store** y no **el selector**, y son cosas
> distintas: un usuario que entra directo a la bitácora —el estado inicial de **cualquier usuario
> nuevo**— no tenía forma de elegir nada y veía una pantalla permanentemente vacía. Este cambio
> termina de separar las dos pantallas: la bitácora deja también el store del chat.

**Con la selección vacía, la pantalla MUST decir que hay que elegir al menos una colección, y MUST
NOT afirmar que no hay eventos.** "No hay eventos de sincronización para mostrar" es una afirmación
sobre los datos, y es **falsa** cuando lo que pasa es que no se pidió nada: medido en dev con 22
eventos escritos. Por la misma razón, el encabezado **MUST NOT** renderizar un nombre de colección de
relleno (`—`) cuando no hay colección: un guión donde va un nombre se lee como "esta colección no
tiene nombre".

**Mientras la página carga, o si falla, la tabla MUST NOT afirmar que no hay eventos.** Sin
`placeholderData` —la regla de arriba lo prohíbe— toda clave nueva (una selección, una tecla del
filtro por archivo, una página) arranca sin datos. La tabla MUST recibir el estado de la consulta
(`loading`, `error` o `ready`) y, sin filas, MUST mostrar una fila de carga (`Cargando…`, con el
`Spinner`) en `loading` y una fila que no afirma nada sobre los datos en `error` —el fallo ya lo
anuncia la pantalla—. "No hay eventos de sincronización para mostrar" MUST aparecer sólo en `ready`.
Las filas que ya se tienen MUST seguir visibles en cualquier estado (un refetch fallido conserva sus
datos). (Previously: con `events = data?.events ?? []`, la tabla decía "No hay eventos" durante toda
carga y también debajo del aviso de fallo.)

**Un cambio de selección hecho por el usuario MUST vaciar la pila de cursores**, igual que el filtro
de archivo, el tamaño de página y el bucket sin colección: la página "más recientes" de otra
selección no es la anterior de ésta. **La razón ya no es de corrección**: con el orden total global
`(occurred_at, seq)`, un cursor es válido sobre cualquier subconjunto de colecciones. Por eso un
cambio **implícito** —el conjunto de vinculadas se achica al volver a pedirlo— MAY conservar la pila.
(Previously: un selector de **una** colección (`CollectionSelector`) sobre el `collectionStore` del
chat, que la pantalla leía y escribía; cambiar de colección vaciaba la pila *"por corrección"*,
porque un cursor tomado sobre una secuencia apuntaba a una posición que en otra no existía.)

#### Scenario: con la selección vacía la pantalla pide elegir y no afirma que no hay eventos

- **GIVEN** la pantalla montada con la selección recordada vacía
- **WHEN** se renderiza
- **THEN** muestra un mensaje que pide elegir al menos una colección
- **AND** el texto "No hay eventos de sincronización para mostrar" **no** aparece
- **AND** no se renderiza ningún `—` en el lugar del nombre de la colección
- _Verificación vitest:_ `test_drive_sync_log_without_a_collection_asks_for_one_instead_of_claiming_there_are_no_events` — **EXISTENTE**, cambia su GIVEN
  (el test **MUST** afirmar la ausencia del texto falso, no sólo la presencia del correcto)

#### Scenario: al entrar sin nada recordado, se piden todas las vinculadas

- **GIVEN** el sujeto Admin, nada recordado en la sesión, y un `GET /collections` con dos vinculadas y una sin carpeta
- **WHEN** abre `/drive-sync-log`
- **THEN** el selector dice "Todas las colecciones" y la petición lleva exactamente las dos vinculadas
- _Verificación vitest:_ `test_drive_sync_log_defaults_to_all_linked_collections` (`drive-sync-log-page.test.tsx`) y `test_drive_sync_log_selection_defaults_to_all` (`driveSyncLogSelectionStore.test.ts`) — **EXISTENTE**

#### Scenario: la pantalla ofrece un selector propio y tildar trae los eventos

- **GIVEN** la pantalla con una sola colección tildada y un `GET /collections` con dos vinculadas
- **WHEN** el usuario tilda la segunda en el selector de la propia pantalla
- **THEN** se pide la bitácora de **las dos**
- _Verificación vitest:_ `test_drive_sync_log_renders_its_own_collection_selector_and_fetches_on_select` — **EXISTENTE**, cambia
  (mata al mutante que borra el selector: sin él no hay nada que tildar y el test no puede pasar)

#### Scenario: cambiar la selección vuelve a la primera página

- **GIVEN** la pantalla mostrando una página que no es la primera
- **WHEN** el usuario cambia la selección
- **THEN** la petición siguiente va **sin cursor**
- _Verificación vitest:_ `test_drive_sync_log_resets_the_cursor_stack_when_the_collection_changes` — **EXISTENTE**

#### Scenario: la bitácora no toca la colección del chat

- **GIVEN** el `collectionStore` con una colección activa del chat
- **WHEN** el usuario cambia la selección de la bitácora
- **THEN** `activeCollectionId` no cambia, y la selección inicial de la bitácora no depende de él
- **AND** `drive-sync-log/page.tsx` no importa `stores/collectionStore`
- _Verificación vitest:_ `test_drive_sync_log_selection_never_touches_the_chat_active_collection` y `test_drive_sync_log_page_does_not_import_the_chat_collection_store` — **EXISTENTE** (mata reponer `setActiveCollectionId`)

#### Scenario: la selección se recuerda bajo su propia clave

- **GIVEN** el usuario eligió una sola colección
- **WHEN** la página se vuelve a montar en la misma sesión
- **THEN** sigue elegida sólo esa, guardada bajo `mobeats_kb.drive_sync_log_collection_selection`
- **AND** la clave de Fuentes no cambió
- _Verificación vitest:_ `test_drive_sync_log_selection_persists_in_session_storage_under_its_own_key` — **EXISTENTE** (`driveSyncLogSelectionStore.test.ts`)

#### Scenario: la respuesta tardía de la selección anterior no se pinta

- **GIVEN** la pantalla mostrando las filas de la selección A
- **WHEN** el usuario cambia a la selección B y la respuesta de B se demora
- **THEN** mientras tanto no se ve ninguna fila de A
- _Verificación vitest:_ `test_drive_sync_log_never_paints_the_page_of_a_previous_selection` — **EXISTENTE** (mata agregar `placeholderData`)

#### Scenario: el subtítulo nombra una, dice todas, o cuenta

- **GIVEN** la selección como una colección, como `"all"`, y como una lista de tres
- **WHEN** se renderiza la pantalla
- **THEN** el subtítulo dice su nombre, "todas las colecciones vinculadas" y "3 colecciones"
- _Verificación vitest:_ `test_drive_sync_log_subtitle_names_one_says_all_or_counts` — **EXISTENTE**

#### Scenario: el mismo conjunto en otro orden es la misma petición

- **GIVEN** el hook con `[b, a]` y después con `[a, b]`
- **WHEN** se piden las dos
- **THEN** la URL y la clave de caché son iguales, y la URL repite `collection_id` por cada id
- _Verificación vitest:_ `test_use_drive_sync_events_keys_the_same_set_the_same_way_in_any_order` y `test_use_drive_sync_events_requests_the_multi_collection_keyset_page` — **EXISTENTE** (el segundo reemplaza a test_use_drive_sync_events_requests_the_collection_scoped_keyset_page, sin backticks a propósito: nombre RETIRADO que ningún spec cita)

#### Scenario: mientras la página carga no se afirma que no hay eventos

- **GIVEN** una selección pedible y una respuesta de `GET /drive-sync-events` que todavía no llegó
- **WHEN** se renderiza la pantalla
- **THEN** la tabla muestra la fila `drive-sync-events-loading-row` con "Cargando…"
- **AND** el texto "No hay eventos de sincronización para mostrar" **no** aparece
- _Verificación vitest:_ `test_drive_sync_log_does_not_claim_there_are_no_events_while_the_page_loads`
  (`drive-sync-log-page.test.tsx`) y
  `test_drive_sync_events_table_renders_a_loading_row_instead_of_the_empty_state_while_loading`
  (`DriveSyncEventsTable.test.tsx`)

#### Scenario: si la página falla no se afirma que no hay eventos

- **GIVEN** una selección pedible y un `GET /drive-sync-events` que falla después de los reintentos
- **WHEN** se renderiza la pantalla
- **THEN** se anuncia "No se pudo leer la bitácora de sincronización" y la tabla muestra la fila
  `drive-sync-events-error-row`
- **AND** el texto "No hay eventos de sincronización para mostrar" **no** aparece
- _Verificación vitest:_ `test_drive_sync_log_does_not_claim_there_are_no_events_when_the_page_fails`
  (`drive-sync-log-page.test.tsx`), `test_drive_sync_events_table_makes_no_empty_claim_when_the_page_failed`
  y `test_drive_sync_events_table_keeps_rows_it_already_has_whatever_the_status` (`DriveSyncEventsTable.test.tsx`)
