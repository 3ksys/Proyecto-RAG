# Delta for drive-sync-event-log

Base: `openspec/specs/drive-sync-event-log/spec.md`. Decisiones: `design.md` D5, D6, D7, D8, D9;
respuestas P1–P4 de `proposal.md`.

> **Nota de tamaño — desviación declarada.** Se excede el presupuesto del skill por la misma razón
> que el delta de `api-endpoints`: seis bloques `MODIFIED` copiados enteros.

- **MODIFIED** `la-pantalla-es-una-sola-tabla-de-eventos-de-archivo` (`:433`): columna Colección por
  fila (D6) y el encabezado "Última corrida" según P4 (D5).
- **MODIFIED** `la-pantalla-dice-cada-cuanto-corre-el-sincronizador` (`:697`): "sin colección elegida"
  pasa a "selección vacía o por encima del tope".
- **MODIFIED** `la-bitacora-elige-su-propia-coleccion-y-nunca-miente-cuando-no-hay-ninguna` (`:744`):
  selector multi, store propio, default "Todas", sin `collectionStore` (ni lectura ni escritura). La
  razón "vaciar la pila **por corrección**" (`:762-765`) deja de valer con el orden total global
  (V8 de `design.md`): la pila se vacía ante un cambio **del usuario** y por usabilidad.
- **MODIFIED** `ningun-control-de-la-bitacora-dispara-una-peticion-sin-coleccion` (`:794`).
- **MODIFIED** `en-la-bitacora-el-selector-ofrece-solo-colecciones-con-carpeta-vinculada` (`:828`): el
  borde 1 pasa a ser descarte con aviso, en dos variantes (P3).
- **MODIFIED** `la-pantalla-sigue-cumpliendo-los-guards-transversales-con-los-controles-nuevos`
  (`:884`): el selector ya no es un `<select>`.

Los nombres de requirement se conservan aunque digan "colección" en singular: los cita
`la-pantalla-de-sincronizacion-es-solo-del-admin` (`:602`) y los docstrings de los tests.

## MODIFIED Requirements

### Requirement: la-pantalla-es-una-sola-tabla-de-eventos-de-archivo

La pantalla de bitácora MUST ser **una sola tabla de eventos de archivo**, con un **encabezado de
"última corrida"** como contexto. El usuario pidió ver qué archivos se sincronizaron OK y cuáles
fallaron: pidió **archivos**, no corridas. El resumen de corrida es contexto, **MUST NOT** ser el
contenido de la tabla ni una segunda tabla de igual jerarquía.

La tabla MUST mostrar, por evento: momento, archivo, colección, código traducido a español,
severidad y mensaje cuando exista. La severidad MUST distinguirse por algo más que el color.

**"Archivo" es el nombre.** La celda MUST mostrar `file_name` del evento y el ID de Drive como
texto secundario visible; si `file_name` es `null`, MUST mostrar el ID como único texto; un evento
sin archivo muestra "—". El filtro de la columna MUST seguir siendo por ID de Drive. La línea de
payload de la columna Mensaje MUST NOT repetir `file_name`, que ya está en su columna.
(Previously: la celda mostraba sólo el `file_id`, y el nombre aparecía únicamente en la línea de
payload de los cuatro códigos que lo guardaban.)

**"Colección" es la de cada fila.** La celda MUST mostrar el nombre de la colección **del propio
evento**, resuelto contra **todo** el conjunto resuelto del llamante y no sólo contra las vinculadas:
una colección que se desvincula con la página abierta conserva su nombre. Si el id no tiene nombre
conocido, MUST mostrar el id. Un evento sin colección conserva su texto actual.

**"Última corrida" según la selección.** Las condiciones que ocultan el encabezado no cambian
(página no primera, filtro por archivo, bucket sin colección). Con **una** colección resuelta, MUST
verse como hasta ahora, con la cantidad de eventos de esa corrida en la página. Con **dos o más**,
MUST mostrar el momento y el identificador de la corrida más reciente dentro de la selección, y
**MUST NOT** mostrar la cantidad de eventos en esta página: la corrida de corpus es por unidad de
Drive, no por colección, y ese conteo mezclaría colecciones. El rótulo sigue siendo "Última corrida".
(Previously: la columna Colección repetía en todas las filas el nombre de la única colección elegida,
y el encabezado siempre decía "N eventos en esta página".)

Cuando un archivo falla y después se recupera, la tabla MUST mostrar **las dos filas**: es un log, no
una lista de problemas abiertos.

La pantalla MUST ser de **lectura pura**: **MUST NOT** tener mutaciones.

El contenido de mensaje, payload y nombre de archivo MUST renderizarse como texto por React;
**MUST NOT** usarse `dangerouslySetInnerHTML` en esta pantalla, porque incluye nombres de archivo de
Drive, que son entrada de un tercero.

#### Scenario: un archivo que falló y se recuperó muestra sus dos filas

- **GIVEN** un archivo con un evento de fallo y otro posterior de éxito
- **WHEN** se renderiza la tabla
- **THEN** existen las dos filas, la de fallo y la de éxito, en orden cronológico descendente
- _Verificación vitest:_ `test_drive_sync_log_shows_both_the_failure_and_the_recovery_rows` — **EXISTENTE**

#### Scenario: el encabezado de última corrida es contexto, no la tabla

- **GIVEN** una respuesta con eventos y con el resumen de la última corrida
- **WHEN** se renderiza la pantalla
- **THEN** existe exactamente **una** `table` y el resumen de corrida se renderiza fuera de ella
- _Verificación vitest:_ `test_drive_sync_log_renders_a_single_events_table_with_a_run_header` — **EXISTENTE**

#### Scenario: la severidad no se comunica sólo por color

- **GIVEN** eventos de severidad `info`, `warning` y `error`
- **WHEN** se renderiza la tabla
- **THEN** cada fila expone su severidad como texto accesible, no sólo como clase de color
- _Verificación vitest:_ `test_drive_sync_log_severity_is_readable_without_colour` — **EXISTENTE**

#### Scenario: la columna Archivo muestra el nombre y el ID como secundario

- **GIVEN** un evento con `file_name: "acuerdo.docx"` y `file_id: "drive-file-42"`, y otro con `file_name: null`
- **WHEN** se renderiza la tabla
- **THEN** la primera fila muestra `acuerdo.docx` y `drive-file-42` como secundario; la segunda, sólo su ID
- **AND** la línea de payload de la primera no contiene `file_name:`
- _Verificación vitest:_ `test_drive_sync_log_file_column_shows_the_name_with_the_drive_id_as_secondary`
- _Y verificación vitest:_ `test_drive_sync_log_renders_the_moment_in_utc_and_the_file_of_each_row` — **EXISTENTE**, sigue verde (su evento no trae nombre: cae al ID)

#### Scenario: la columna Colección nombra la colección de cada fila

- **GIVEN** eventos de las colecciones A y B, un mapa de nombres con A y B, y un evento de una colección C sin nombre en el mapa
- **WHEN** se renderiza la tabla
- **THEN** cada fila muestra el nombre de su propia colección, y la de C muestra su id
- _Verificación vitest:_ `test_drive_sync_log_collection_column_names_each_rows_own_collection` — **a crear** (`DriveSyncEventsTable.test.tsx`)

#### Scenario: con varias colecciones, el encabezado no cuenta eventos de la página

- **GIVEN** la primera página, sin filtro ni bucket, con dos colecciones resueltas, y después con una
- **WHEN** se renderiza la pantalla
- **THEN** con dos, "Última corrida" muestra el momento y el identificador de la corrida, sin "en esta página"
- **AND** con una, muestra la cantidad de eventos en esta página, como hasta ahora
- _Verificación vitest:_ `test_drive_sync_log_run_header_counts_page_events_only_for_a_single_collection` — **a crear** (`drive-sync-log-page.test.tsx`)

#### Scenario: el nombre de un tercero se renderiza como texto

- **GIVEN** un evento con `file_name` y `message` con markup
- **WHEN** se renderiza la tabla
- **THEN** los dos se ven como texto y la fila no contiene `img` ni `script`
- _Verificación vitest:_ `test_drive_sync_log_renders_third_party_text_as_text_not_as_markup` — **EXISTENTE**: el markup viaja en `file_name` del evento (celda Archivo) y en otra clave de payload, porque la línea de payload ya no muestra `file_name`

### Requirement: la-pantalla-dice-cada-cuanto-corre-el-sincronizador

La pantalla MUST decir cada cuánto corre la sincronización automática, derivado de `sync_schedule`
de la respuesta y **nunca** de un número escrito en el frontend:

| `sync_schedule` | Texto |
|---|---|
| `enabled`, minutos equiespaciados (n ≥ 2) | "Corre cada {60/n} min (a los :05, :20, :35 y :50)" |
| `enabled`, un solo minuto | "Corre una vez por hora (a los :05)" |
| `enabled`, minutos no equiespaciados | "Corre a los :05, :20 y :50 de cada hora" |
| `enabled: false` | "La sincronización automática está apagada" |

Con lista vacía MUST NOT inventarse una frecuencia. El texto MUST verse **aunque el encabezado de
"Última corrida" esté oculto** (página no primera, filtro por archivo o bucket sin colección), y
sólo cuando hay una respuesta del endpoint: con la selección vacía o por encima del tope no hay
petición (`ningun-control-de-la-bitacora-dispara-una-peticion-sin-coleccion`), y no se afirma nada.
(Previously: *"sin colección elegida no hay petición"*.)

#### Scenario: la frecuencia se deriva de los minutos

- **GIVEN** la función pura que arma el texto
- **WHEN** recibe `{5,20,35,50}`, `{5}`, `{5,20,50}`, apagado y lista vacía
- **THEN** devuelve los cuatro textos de la tabla y nada para la lista vacía
- _Verificación vitest:_ `test_sync_schedule_text_derives_the_interval_from_the_minutes` (`tests/unit/lib/driveSyncSchedule.test.ts`; con `{0,30}` dice "cada 30 min": el 15 no está escrito)

#### Scenario: el texto se ve aunque el encabezado de última corrida esté oculto

- **GIVEN** la pantalla con un filtro por archivo puesto y `sync_schedule` encendido
- **WHEN** se renderiza
- **THEN** no está el encabezado "Última corrida" y sí el texto de la frecuencia
- _Verificación vitest:_ `test_drive_sync_log_shows_the_schedule_even_without_the_run_header` (`drive-sync-log-page.test.tsx`)

#### Scenario: con el sincronizador apagado lo dice

- **GIVEN** una respuesta con `sync_schedule.enabled: false`
- **WHEN** se renderiza la pantalla
- **THEN** se ve "La sincronización automática está apagada" y ningún "Corre cada"
- _Verificación vitest:_ `test_drive_sync_log_says_when_the_automatic_sync_is_off`

#### Scenario: sin respuesta no afirma ninguna frecuencia

- **GIVEN** la pantalla con la selección vacía
- **WHEN** se renderiza
- **THEN** no aparece ningún texto de frecuencia
- _Verificación vitest:_ `test_drive_sync_log_says_nothing_about_the_schedule_without_a_response` — **EXISTENTE**, cambia su GIVEN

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
- _Verificación vitest:_ `test_drive_sync_log_defaults_to_all_linked_collections` (`drive-sync-log-page.test.tsx`) y `test_drive_sync_log_selection_defaults_to_all` (`driveSyncLogSelectionStore.test.ts`) — **a crear**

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
- _Verificación vitest:_ `test_drive_sync_log_selection_never_touches_the_chat_active_collection` y `test_drive_sync_log_page_does_not_import_the_chat_collection_store` — **a crear** (mata reponer `setActiveCollectionId`)

#### Scenario: la selección se recuerda bajo su propia clave

- **GIVEN** el usuario eligió una sola colección
- **WHEN** la página se vuelve a montar en la misma sesión
- **THEN** sigue elegida sólo esa, guardada bajo `mobeats_kb.drive_sync_log_collection_selection`
- **AND** la clave de Fuentes no cambió
- _Verificación vitest:_ `test_drive_sync_log_selection_persists_in_session_storage_under_its_own_key` — **a crear** (`driveSyncLogSelectionStore.test.ts`)

#### Scenario: la respuesta tardía de la selección anterior no se pinta

- **GIVEN** la pantalla mostrando las filas de la selección A
- **WHEN** el usuario cambia a la selección B y la respuesta de B se demora
- **THEN** mientras tanto no se ve ninguna fila de A
- _Verificación vitest:_ `test_drive_sync_log_never_paints_the_page_of_a_previous_selection` — **a crear** (mata agregar `placeholderData`)

#### Scenario: el subtítulo nombra una, dice todas, o cuenta

- **GIVEN** la selección como una colección, como `"all"`, y como una lista de tres
- **WHEN** se renderiza la pantalla
- **THEN** el subtítulo dice su nombre, "todas las colecciones vinculadas" y "3 colecciones"
- _Verificación vitest:_ `test_drive_sync_log_subtitle_names_one_says_all_or_counts` — **a crear**

#### Scenario: el mismo conjunto en otro orden es la misma petición

- **GIVEN** el hook con `[b, a]` y después con `[a, b]`
- **WHEN** se piden las dos
- **THEN** la URL y la clave de caché son iguales, y la URL repite `collection_id` por cada id
- _Verificación vitest:_ `test_use_drive_sync_events_keys_the_same_set_the_same_way_in_any_order` y `test_use_drive_sync_events_requests_the_multi_collection_keyset_page` — **a crear** (el segundo reemplaza a test_use_drive_sync_events_requests_the_collection_scoped_keyset_page, sin backticks a propósito: nombre RETIRADO que ningún spec cita)

### Requirement: ningun-control-de-la-bitacora-dispara-una-peticion-sin-coleccion

El control de refresco **MUST NOT** disparar una petición cuando la selección resuelta está **vacía**
o supera el **tope de 50** colecciones, y el `enabled` del hook **MUST NOT** considerarse la guarda.
Por encima del tope, la pantalla MUST decir que hay que acotar la selección ("Elegí hasta 50
colecciones a la vez") y MUST NOT pedir nada: el servidor la rechazaría con 422.

> **Medido en el árbol, no razonado.** Un `refetch()` manual de TanStack Query **corre igual con
> `enabled` en falso**. El resultado observado en dev fue `GET /collections/null/drive-sync-events`
> → 403 → "No se pudo leer la bitácora", o sea la pantalla mandando a buscar un problema de permisos
> que no existe.

La guarda MUST vivir **en el control**: el control MUST estar deshabilitado, o su handler MUST
retornar sin llamar al servidor, en esos dos casos. Esto **MUST NOT** debilitar
`la-frescura-es-por-polling-o-boton-nunca-por-navegacion-ni-onSuccess`: con una selección válida, el
botón sigue siendo obligatorio y sigue refetcheando.
(Previously: la guarda era "no hay colección activa" en el `collectionStore`; no existía el tope.)

#### Scenario: con la selección vacía, el botón Actualizar no llega al servidor

- **GIVEN** la pantalla montada con la selección vacía y el cliente HTTP observado
- **WHEN** se intenta actualizar con el control de refresco
- **THEN** no se emite ninguna petición
- **AND** no aparece el mensaje de error de lectura de la bitácora
- _Verificación vitest:_ `test_drive_sync_log_refresh_never_requests_without_a_collection` — **EXISTENTE**, cambia su GIVEN
  (mata al mutante que restituye `onClick={() => void query.refetch()}` sin guarda)

#### Scenario: por encima del tope no se pide nada y se dice por qué

- **GIVEN** 51 colecciones vinculadas y la selección `"all"`
- **WHEN** se renderiza la pantalla y se intenta actualizar
- **THEN** se ve el mensaje de acotar la selección, no se emite ninguna petición y el botón no llega al servidor
- _Verificación vitest:_ `test_drive_sync_log_asks_to_narrow_a_selection_over_fifty_without_requesting` — **a crear**
- _Y verificación vitest:_ `test_use_drive_sync_events_is_disabled_without_a_collection` — **EXISTENTE**, cambia (vacía y 51 ids)

#### Scenario: con una selección válida, el botón sigue refrescando

- **GIVEN** la pantalla con una selección de una o más colecciones
- **WHEN** se hace click en "Actualizar"
- **THEN** se dispara una request nueva
- _Verificación vitest:_ `test_drive_sync_log_refresh_button_refetches` — **EXISTENTE**
  (control anti-regresión: la guarda **MUST NOT** apagar el botón en el caso normal)

### Requirement: en-la-bitacora-el-selector-ofrece-solo-colecciones-con-carpeta-vinculada

En la pantalla de bitácora, el selector **MUST** ofrecer **sólo** las colecciones que tienen carpeta
de Drive vinculada. Una colección sin carpeta **nunca** va a tener eventos, así que ofrecerla es
ofrecer un callejón sin salida indistinguible de una carpeta rota.

El criterio de "vinculada" **MUST** ser el mismo que usa el motor para decidir si una colección es
sincronizable —identidad de unidad **y** carpeta resueltas—, y **MUST NOT** inventarse uno propio en
el frontend: el "vinculado legacy" (texto de link sin identidad resuelta) que el motor excluye a
propósito tampoco MUST aparecer acá, porque produce la misma pantalla vacía que este requirement
existe para quitar. La señal MUST viajar desde el servidor; ver el delta de `api-endpoints`.

**Este filtro es exclusivo de la bitácora.** `/sources` y las rutas de chat **MUST** seguir
ofreciendo el conjunto resuelto completo: ahí una colección sin carpeta es una colección legítima a
la que se le van a cargar fuentes, y filtrarla sería una regresión de
`selector-de-coleccion-se-puebla-del-conjunto-resuelto-y-no-gatea-el-chat`.

Dos bordes MUST estar cubiertos, porque los dos son alcanzables el primer día:

1. **Descarte con aviso.** Si la selección recordada es una lista con ids que ya no están entre las
   vinculadas, la pantalla MUST quitarlos de la petición —nunca los pide— y MUST mostrar un **aviso**
   (`role="status"`, no un error), sólo con `GET /collections` ya resuelto:
   - si el id sigue en el conjunto resuelto, el aviso MUST nombrarla: "{nombre} ya no tiene carpeta
     de Drive vinculada y se quitó de la selección";
   - si el id ya no está en el conjunto resuelto, el aviso MUST ser genérico ("Una colección que
     tenías elegida ya no está entre las tuyas y se quitó de la selección") y **MUST NOT** afirmar
     nada sobre su carpeta, porque no se sabe nada de ella.
   El aviso MUST seguir visible hasta que el usuario cambia la selección; al cambiarla, los ids
   descartados dejan de estar recordados. Si al descartar la selección queda vacía, rige el mensaje
   de selección vacía, nunca la tabla vacía ni "no hay eventos".
2. si **ninguna** colección del conjunto resuelto tiene carpeta vinculada, la pantalla MUST decirlo,
   y el selector MUST NOT quedar como un desplegable vacío sin explicación.
(Previously: el borde 1 era *"la colección activa del store **no** tiene carpeta vinculada —la eligió
en `/sources`—"*, y la pantalla lo explicaba con "esa colección no tiene carpeta vinculada" en lugar
de descartarla.)

#### Scenario: el selector de la bitácora esconde las colecciones sin carpeta

- **GIVEN** un conjunto resuelto con dos colecciones, una con carpeta vinculada y otra sin
- **WHEN** se abre el selector de la bitácora
- **THEN** ofrece exactamente la colección vinculada
- **AND** el mismo conjunto en `/sources` sigue ofreciendo las dos
- _Verificación vitest:_ `test_drive_sync_log_selector_offers_only_collections_with_a_linked_folder` — **EXISTENTE**, cambia al selector multi
  (la mitad de la bitácora, más el barrido que exige que el filtro no viva en el componente
  compartido)
- _Verificación vitest:_ `test_sources_selector_offers_collections_without_a_linked_drive_folder` y
  `test_sources_can_switch_to_a_collection_without_a_linked_drive_folder` — **EXISTENTES**, sin cambios
  (la mitad de `/sources`, por CONDUCTA: el barrido textual sólo exige que cuatro archivos no
  contengan cierta cadena, así que un filtrado equivalente escrito sin esa cadena literal lo pasa
  entero mientras `/sources` pierde colecciones legítimas)

#### Scenario: una colección recordada que perdió su carpeta se descarta con aviso

- **GIVEN** una selección recordada `[a, b]`, con `a` vinculada y `b` en el conjunto resuelto pero sin carpeta
- **WHEN** se renderiza la bitácora con `GET /collections` resuelto
- **THEN** la petición lleva sólo `a`, y un `status` dice que `{nombre de b}` ya no tiene carpeta vinculada y se quitó
- **AND** no hay ningún `alert`
- _Verificación vitest:_ `test_drive_sync_log_drops_a_remembered_collection_that_lost_its_folder_with_a_notice` — **a crear** (reemplaza a test_drive_sync_log_explains_an_active_collection_without_a_linked_folder, sin backticks a propósito: nombre RETIRADO con este bloque)

#### Scenario: una colección recordada que ya no es visible se descarta sin afirmar nada de ella

- **GIVEN** una selección recordada `[a, x]`, con `x` fuera del conjunto resuelto
- **WHEN** se renderiza la bitácora con `GET /collections` resuelto
- **THEN** la petición lleva sólo `a`, y el aviso es el genérico, sin mencionar carpeta ni vínculo
- _Verificación vitest:_ `test_drive_sync_log_drops_an_unknown_remembered_collection_with_a_generic_notice` — **a crear**

#### Scenario: el aviso no aparece mientras cargan las colecciones y dura hasta que el usuario elige

- **GIVEN** una selección recordada con un id descartable y `GET /collections` todavía pendiente
- **WHEN** la lista resuelve y, después, el usuario cambia la selección
- **THEN** antes de resolver no hay aviso; al resolver aparece; al cambiar la selección desaparece y el id descartado ya no está recordado
- _Verificación vitest:_ `test_drive_sync_log_drop_notice_waits_for_the_collections_and_stays_until_the_selection_changes` — **a crear**

#### Scenario: sin ninguna colección vinculada la pantalla lo dice

- **GIVEN** un conjunto resuelto donde ninguna colección tiene carpeta vinculada
- **WHEN** se renderiza la bitácora
- **THEN** muestra un mensaje que lo explica, y no un selector vacío
- _Verificación vitest:_ `test_drive_sync_log_states_that_no_collection_has_a_linked_folder` — **EXISTENTE**

### Requirement: la-pantalla-sigue-cumpliendo-los-guards-transversales-con-los-controles-nuevos

Los controles de la pantalla MUST cumplir los mismos guards que ya norma
`la-pantalla-cumple-los-guards-transversales-del-frontend`. El selector de colecciones es
`CollectionMultiSelector`, cuyos checks son `span` decorativos y no controles nativos
(`frontend-design-system §selector-multiple-de-colecciones-accesible`): no agrega ningún `<select>` ni
`<input>`. El guard `native-control-themed-background` sigue cubriendo los controles nativos que la
pantalla conserva, cada uno con su clase `bg-*` **incondicional en su propio tag**: un `bg-*` movido a
una constante compartida o a una expresión condicional es invisible para el guard, que es textual.

Siguen vigentes sin cambio: cero literales de color, cero tokens de modo claro, todo token nuevo
declarado, y la frontera dura de imports —`components/` y `app/` **MUST NOT** importar
`lib/api/client.ts`, **ni type-only**—.
(Previously: el selector de la bitácora era `CollectionSelector`, un `<select>` nativo, y su `bg-*`
tenía que quedar incondicional en su propio tag.)

#### Scenario: los controles de la pantalla no rompen ningún guard transversal

- **GIVEN** la pantalla con su selector de colecciones con checks
- **WHEN** corren los guards de fondo de control nativo, colores hardcodeados, modo claro y ledger de tokens
- **THEN** los cuatro pasan
- _Verificación vitest:_ `test_every_native_form_control_resolves_to_an_explicit_themed_background`
  (`native-control-themed-background.test.ts`) — **EXISTENTE**, sin cambios

#### Scenario: la pantalla sigue sin importar el cliente HTTP

- **GIVEN** los archivos de la pantalla y sus componentes después del cambio
- **WHEN** se enumeran sus imports, incluidos los `import type`
- **THEN** ninguno referencia `lib/api/client`
- _Verificación vitest:_ `test_drive_sync_log_screen_does_not_import_the_http_client` — **EXISTENTE**
