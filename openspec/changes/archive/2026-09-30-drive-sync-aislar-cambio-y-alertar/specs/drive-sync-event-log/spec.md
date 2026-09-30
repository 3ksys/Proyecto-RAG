# Delta for drive-sync-event-log

Base: `openspec/specs/drive-sync-event-log/spec.md`. Diseño autoritativo:
`openspec/changes/drive-sync-aislar-cambio-y-alertar/design.md`.

Conteos reconciliados en todo el spec base (grep de `25`, `19`, `nueve` y "Última corrida"):

| Dónde | Antes | Después |
|---|---|---|
| `vocabulario-cerrado-de-eventos-verificado-en-tres-capas` | 25 códigos | 26 |
| `ninguna-transicion-se-persiste-sin-su-evento` (nota) | nueve de los 25 | diez de los 26 |
| `todo-evento-de-archivo-guarda-el-nombre-que-el-archivo-tenia-al-emitirse` | 19 de 25 | 20 de 26 |
| `la-pantalla-es-una-sola-tabla-de-eventos-de-archivo` | "Última corrida" del evento más nuevo | de `run_health` |
| `la-pantalla-dice-cada-cuanto-corre-el-sincronizador` | encabezado oculto con filtro | encabezado visible, sólo el conteo se oculta |

`retencion-sin-limite-con-ancho-acotado-y-senal-de-deterioro` **no se modifica**: su "tres códigos"
es la familia de baja, y `change_isolated` no es de esa familia; su conjunto cerrado propio va en un
requirement nuevo.

## MODIFIED Requirements

### Requirement: vocabulario-cerrado-de-eventos-verificado-en-tres-capas

El conjunto de códigos de evento MUST ser **cerrado** y vivir en un solo módulo dueño
(`application/services/drive_sync_events.py`). Los identificadores MUST ir en **inglés
snake_case** —regla vigente del repo: el identificador de cable va en inglés y el español es la
etiqueta accesible (`lib/syncStatus.ts`)—, y el copy en español MUST vivir en el frontend.

El conjunto v1 MUST tener **exactamente 26 códigos**, agrupados por familia con su severidad:

| Familia | Códigos (severidad) |
|---|---|
| Descubrimiento | `discovered_initial` (info), `discovered_feed` (info), `unattributed` (**warning**), `tombstoned_skipped` (info) |
| Carpeta | `folder_listing` (info), `folder_active` (info), `folder_listing_failed` (error), `folder_deferred_lock` (info) |
| Despacho | `dispatched` (info), `skipped_same_hash` (info), `repoint_failed` (warning), `name_collision` (warning), `budget_starved` (warning) |
| Gobierno | `suspended` (warning), `lifted` (info), `removed_in_drive` (warning), `access_lost` (**error**), `undetermined` (warning), `cursor_held` (info), `cut_deferred_in_flight` (info) |
| Fallo terminal | `fetch_failed` (error), `export_unsupported` (error), `too_large` (error), `change_isolated` (error) |
| Chunks | `chunks_archived` (info), `chunks_purged` (info) |

(Previously: exactamente 25 códigos; `change_isolated` no existía.)

Una pareja código↔copy **MUST NOT poder degradar en silencio**. Los cuatro mecanismos son
independientes y cada uno MUST existir por separado:

1. **Guard de import-time en Python**: un código sin severidad declarada o sin sus claves de payload
   declaradas MUST hacer que el módulo **no importe** (`RuntimeError`), o sea que el proceso no
   arranca.
2. **`CHECK (code IN (...))` en Postgres**: un `INSERT` con un código fuera del conjunto MUST fallar.
   Agregar un código MUST exigir una migración.
3. **Test de contrato cruzado**: un test de vitest MUST leer el módulo Python, extraer los códigos y
   assertear **igualdad exacta de conjuntos** contra la unión TypeScript. Agregar un código sólo en
   Python MUST poner el test en rojo. El test MUST incluir además una aserción **anti-vacuidad** —
   que su parser reconoce códigos reales y descarta la prosa—, siguiendo
   `usersWireContract.test.ts:test_the_parser_is_not_vacuous`.
4. **`Record<DriveSyncEventCode, string>` en TypeScript**: omitir una clave de copy MUST ser error de
   compilación.

Un `Record<>` solo **MUST NOT** considerarse suficiente: protege únicamente que ningún valor ya
presente en la unión TS quede sin copy, y no la mitad que ya falló en este repo —que un código
agregado en Python llegue a la unión—, porque `types/api.ts` se mantiene a mano.

#### Scenario: el vocabulario son exactamente los 26 códigos por familia

- **GIVEN** el módulo del vocabulario
- **WHEN** se leen los códigos y sus severidades
- **THEN** son exactamente los 26 de la tabla, en sus familias, con `change_isolated` en `error`
- _Verificación pytest:_ `test_event_vocabulary_is_the_twenty_six_codes_of_the_spec_by_family` — **a crear** (renombre del test de los veinticinco, sin backticks a propósito)

#### Scenario: un código sin severidad declarada impide importar el módulo

- **GIVEN** el módulo del vocabulario con un código presente en la lista y ausente del mapa de severidad
- **WHEN** se importa el módulo
- **THEN** levanta `RuntimeError` nombrando el código indeclarado
- _Verificación pytest:_ `test_event_vocabulary_import_guard_rejects_a_code_without_severity` — **EXISTENTE**

#### Scenario: un código fuera del conjunto no se puede insertar

- **GIVEN** la migración aplicada
- **WHEN** se intenta insertar una fila de evento con `code = 'not_a_real_code'`
- **THEN** Postgres rechaza el `INSERT` por violación del `CHECK`
- _Verificación pytest:_ `test_file_event_check_constraint_rejects_an_unknown_code` — **EXISTENTE**

#### Scenario: el CHECK de Postgres lista exactamente el vocabulario de Python

- **GIVEN** la migración `f5a6b7c8d9e0` aplicada
- **WHEN** se compara el `CHECK` de `code` con el módulo
- **THEN** son los mismos 26 códigos
- _Verificación pytest:_ `test_the_event_log_check_lists_exactly_the_python_vocabulary` — **EXISTENTE**, sigue verde sin cambio de aserción

#### Scenario: la unión TypeScript es exactamente igual al conjunto de Python

- **GIVEN** el módulo Python del vocabulario y la unión `DriveSyncEventCode` de `types/api.ts`
- **WHEN** el test de contrato compara los dos conjuntos
- **THEN** son exactamente iguales, sin sobrantes de ningún lado
- **AND** el test falla si se agrega un código sólo en Python
- _Verificación vitest:_ `test_drive_sync_event_codes_match_the_python_vocabulary_exactly` — **EXISTENTE**

#### Scenario: el parser del test de contrato no es vacuo

- **GIVEN** un fragmento con códigos reales y prosa que los menciona
- **WHEN** el parser del test de contrato lo procesa
- **THEN** reconoce los códigos reales y descarta la prosa
- _Verificación vitest:_ `test_drive_sync_event_contract_parser_is_not_vacuous` — **EXISTENTE**
  (espeja `test_the_parser_is_not_vacuous`, vivo en `usersWireContract.test.ts`)

#### Scenario: omitir una clave del copy no compila

- **GIVEN** el `Record<DriveSyncEventCode, string>` con una clave borrada
- **WHEN** corre el typecheck del frontend
- **THEN** falla
- _Verificación:_ **el typecheck es el verificador**, no un test de vitest — un `Record` incompleto es
  un error de compilación y un test de runtime no lo vería porque los tipos se borran al compilar

---

### Requirement: ninguna-transicion-se-persiste-sin-su-evento

El `INSERT` de un evento de archivo MUST ocurrir **antes** de la escritura de la transición de
estado que ese evento describe, con el **mismo rol** y el **mismo GUC de org**. Si el `INSERT` del
evento falla, la transición **MUST NOT** ocurrir.

La propiedad normativa se enuncia en **una sola dirección**: **MUST NOT** existir una transición de
estado persistida sin su evento.

> **Por qué NO se exige "la misma transacción", y por qué la otra dirección NO es normativa.**
> Medido el 2026-09-18 contra el árbol: `PostgresDriveSyncRepository` abre su propia transacción con
> `engine.begin()` en **16 de sus 17 métodos públicos**, y **no existe ninguna unidad de trabajo
> compartida** en el repositorio. Sostener una transacción a través del motor exigiría refactorizar
> los quince métodos, que es alcance que ningún artefacto de este ciclo pide.
>
> Emitir **antes** de la transición da la dirección **cara**, que es la que motiva esta capability:
> una transición que se persiste sin dejar rastro es el mecanismo de olvido. La dirección que queda
> descubierta es la **barata**: un evento cuya transición después falla. Ahí el log **afirma de
> más**, no de menos, y para un registro de intentos eso es defendible — dice "se intentó X", que
> es verdad.
>
> **Y la formulación bidireccional anterior era falsa por construcción** para **diez** de los 26
> códigos que esta misma capability enumera: `unattributed` —cuyo requirement propio exige
> explícitamente NO escribir estado—, `budget_starved` —que ni siquiera tiene archivo—,
> `cursor_held`, los cuatro de la familia Carpeta, `tombstoned_skipped`, `cut_deferred_in_flight` y
> `change_isolated` —que se emite justamente porque no hay estado que escribir—.
> El invariante se fija sobre los doce códigos que **sí** acompañan una escritura de estado.
> (Previously: "nueve de los 25"; `change_isolated` no existía.)

El emisor **MUST NOT** envolverse en `try/except` que trague el fallo: un log que pierde eventos
justo cuando algo anda mal reintroduce el mecanismo de olvido que esta capability existe para quitar,
y lo hace de la forma más cara —silenciosa—. Si el `INSERT` del evento falla, la transición MUST
abortar con él.

El emisor **MUST** usar el **mismo rol** (`mobeats_drive_sync`) y el **mismo GUC de org** que el
motor.

**MUST NOT** exigirse que use la misma *transacción*, y este requirement contenía su propia
refutación: veinte líneas más arriba explica —medido contra el árbol— por qué no puede ser la misma,
y acá abajo lo prohibía. Era un **MUST colgado**: normativo, y violado por el árbol desde el primer
commit.

Lo que la formulación vieja quería proteger —que el log y el estado no discrepen— lo da el **orden**,
que sí es normativo y sí se cumple: emitir **antes** de la transición, con un emisor sin
`try/except`. La dirección cara queda cubierta; la barata —un evento cuya transición después falla—
queda descubierta y está declarada arriba.

La palanca de disponibilidad MUST ser un **flag de configuración** (`DRIVE_SYNC_EVENT_LOG_ENABLED`,
default habilitado) que convierte al emisor en no-op, no un `except`. Con el flag apagado la corrida
MUST terminar normalmente y MUST NOT escribir ninguna fila de bitácora.

La fila de **resumen de corrida** MUST ir en su propia transacción, al final de la corrida: resume,
no forma parte de ninguna transición.

**LOS EVENTOS DE CARPETA SE ORDENAN UNO POR UNO, POR QUÉ ESTADO ES SEGURO QUEDARSE.** No hay una
regla única para los cuatro, y el criterio es cuál es el estado que queda escrito si el emisor falla:

- `folder_listing` MUST emitirse **antes** de escribir `listando`. `listando` es un **callejón sin
  salida**: la única escritura que restituye `pendiente` es el `except` del listado, y la consulta
  de rescate filtra **sólo** `pendiente`. Con el estado escrito primero, un fallo del log deja la
  carpeta ahí **para siempre**, invisible para el backstop — que es SFV-001 mismo, no una defensa
  contra él.
- `folder_active` y `folder_listing_failed` MUST emitirse **después** de su escritura. El estado que
  escriben es seguro, así que un fallo del log cuesta un evento y no una carpeta.

#### Scenario: un fallo del log al emitir folder_listing no deja la carpeta varada

- **GIVEN** un emisor que falla al escribir `folder_listing`
- **WHEN** el motor arranca el sync inicial de una carpeta vinculada
- **THEN** la carpeta **no** queda en `listando`: la escritura de estado nunca llega a ocurrir
- _Verificación pytest:_ `test_a_failing_folder_listing_event_never_leaves_the_folder_in_listando`
  (unidad) y `test_a_failing_folder_listing_event_never_strands_the_folder_in_listando`
  (integración, contra el `CHECK` real)

#### Scenario: un fallo del log al emitir folder_active cuesta un evento, no una carpeta

- **GIVEN** un emisor que falla al escribir `folder_active`
- **WHEN** el listado ya terminó
- **THEN** la carpeta queda en `activa`
- _Verificación pytest:_ `test_a_failing_folder_active_event_still_leaves_the_folder_activa`
  (mata al refactor "por consistencia" que uniformaría las tres sedes a emitir-primero y volvería a
  esconder la carpeta en `listando`)

#### Scenario: si el evento no se puede escribir, la transición tampoco persiste

- **GIVEN** un emisor al que se le inyecta un código fuera del `CHECK`
- **WHEN** el motor procesa un archivo que cambiaría de estado
- **THEN** la transacción aborta y la fila de estado queda **exactamente como estaba**
- **AND** no queda ninguna fila de evento para ese archivo
- _Verificación pytest:_ `test_file_event_failure_rolls_back_the_state_transition` — **EXISTENTE**

#### Scenario: ninguna transición queda sin su evento

- **GIVEN** una corrida que produce N transiciones de estado
- **WHEN** termina la corrida
- **THEN** existen exactamente N eventos de archivo correlacionados con esas transiciones
- _Verificación pytest:_ `test_every_state_transition_has_its_file_event` — **EXISTENTE**

#### Scenario: con el flag apagado la corrida termina bien y no escribe nada

- **GIVEN** `DRIVE_SYNC_EVENT_LOG_ENABLED=false`
- **WHEN** corre una sincronización que normalmente emitiría eventos
- **THEN** la corrida termina con resultado `ok` y las tablas de bitácora quedan en cero filas
- _Verificación pytest:_ `test_disabled_event_log_writes_no_rows_and_the_run_still_succeeds` — **EXISTENTE**

---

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
conocido, MUST mostrar el id. Un evento sin colección MUST mostrar "Fuera de toda carpeta vinculada",
**salvo** `change_isolated`, que MUST mostrar "Sin colección atribuida": su atribución falló, así que
no se sabe si el archivo cae bajo una carpeta vinculada, y afirmar lo contrario sería la misma mentira
al revés (§el-evento-change-isolated-publica-un-diagnostico-cerrado). (Previously: "un evento sin
colección conserva su texto actual", sin la excepción, que el código ya aplicaba — RELIABILITY-003.)

> **Deriva declarada (RELIABILITY-003).** El texto de la rama general lo afirma
> `test_drive_sync_log_marks_an_unattributed_event_as_outside_every_linked_folder`. El texto positivo
> "Sin colección atribuida" **no lo afirma ningún test**:
> `test_change_isolated_copy_never_claims_the_file_is_outside_every_linked_folder` sólo afirma lo que
> la fila NO dice ("fuera de toda carpeta", el nombre de una colección), y pasaría también con la celda
> vacía. No se cita como verificación de este texto.

**"Última corrida" sale de `run_health`, no del evento más nuevo.** El encabezado MUST derivarse de
`run_health` de la respuesta (`api-endpoints §la-bitacora-publica-la-salud-de-las-corridas-de-corpus`):
la entrada de `last_run_at` más reciente, mostrada como "{momento} · correcta|fallida · identificador
{last_run_id}". Si esa entrada tiene `held_alerting` verdadero y la corrida fue `ok`, MUST decir
"correcta, con el cursor retenido" y MUST NOT decir "correcta" a secas (corrección RESILIENCE-001): la
corrida terminó bien, pero los cambios nuevos pueden no estar llegando. MUST verse siempre que `run_health` no esté vacío, **también** en una página que no es
la primera, con filtro por archivo o en el bucket sin colección; con `run_health` vacío MUST NOT
renderizarse. Derivarlo del evento más nuevo **MUST NOT** volver: durante el incidente del
2026-09-29 el evento más nuevo era de una corrida vieja y la tarjeta se veía sana con la unidad caída.

**El conteo de eventos es lo único condicional.** Con **una** colección resuelta, en la primera
página, sin filtro por archivo ni bucket, el encabezado MUST agregar la cantidad de eventos de la
página cuyo `run_id` es el `last_run_id` de la entrada mostrada. Con **dos o más** colecciones MUST
NOT mostrarla: la corrida de corpus es por unidad de Drive, no por colección, y ese conteo mezclaría
colecciones. El rótulo sigue siendo "Última corrida".
(Previously: el encabezado salía del evento más nuevo de la página, se ocultaba entero en página no
primera, con filtro por archivo o en el bucket, y su conteo tomaba el `run_id` de ese evento.)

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
- _Verificación vitest:_ `test_drive_sync_log_renders_a_single_events_table_with_a_run_header` — **EXISTENTE**, su fixture gana `run_health`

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
- _Verificación vitest:_ `test_drive_sync_log_collection_column_names_each_rows_own_collection` — **EXISTENTE** (`DriveSyncEventsTable.test.tsx`)

#### Scenario: con varias colecciones, el encabezado no cuenta eventos de la página

- **GIVEN** la primera página, sin filtro ni bucket, con dos colecciones resueltas, y después con una
- **WHEN** se renderiza la pantalla
- **THEN** con dos, "Última corrida" muestra el momento y el identificador de la corrida, sin "en esta página"
- **AND** con una, muestra la cantidad de eventos en esta página, como hasta ahora
- _Verificación vitest:_ `test_drive_sync_log_run_header_counts_page_events_only_for_a_single_collection` — **EXISTENTE** (`drive-sync-log-page.test.tsx`), su fixture gana `run_health`

#### Scenario: la última corrida sale de run_health y no del evento más nuevo

- **GIVEN** una página cuyo evento más nuevo es de la corrida A y un `run_health` cuya última corrida es B, fallida
- **WHEN** se renderiza la pantalla
- **THEN** el encabezado muestra el momento y el identificador de B, y dice "fallida"
- _Verificación vitest:_ `test_drive_sync_log_run_header_comes_from_run_health_not_the_newest_event` — **a crear**

#### Scenario: con varias unidades, la última corrida es la más reciente entre ellas

- **GIVEN** un `run_health` con dos entradas de unidades distintas
- **WHEN** se renderiza la pantalla
- **THEN** el encabezado muestra la de `last_run_at` más reciente
- _Verificación vitest:_ `test_drive_sync_log_run_header_picks_the_most_recent_run_across_drives` — **a crear**

#### Scenario: sin run_health no hay encabezado de última corrida

- **GIVEN** una respuesta con eventos y `run_health: []`
- **WHEN** se renderiza la pantalla
- **THEN** no aparece "Última corrida"
- _Verificación vitest:_ `test_drive_sync_log_hides_the_run_header_without_run_health` — **a crear**

#### Scenario: una corrida correcta con el cursor retenido no se declara correcta a secas

- **GIVEN** un `run_health` cuya última corrida es `ok` y su entrada tiene `held_alerting: true`
- **WHEN** se renderiza la pantalla
- **THEN** el encabezado dice "correcta, con el cursor retenido"
- _Verificación vitest:_ `test_drive_sync_log_run_header_does_not_call_a_held_run_plainly_correct` — **creado** (corrección RESILIENCE-001, mutación exigida)

#### Scenario: debajo del umbral la corrida sigue siendo correcta a secas

- **GIVEN** una entrada `ok` con `held_runs: 3` y `held_alerting: false`
- **WHEN** se renderiza la pantalla
- **THEN** el encabezado dice "correcta" y no menciona el cursor
- _Verificación vitest:_ `test_drive_sync_log_run_header_stays_plainly_correct_below_the_held_threshold` — **creado** (mutación exigida)

#### Scenario: con filtro por archivo el encabezado sigue, sin el conteo

- **GIVEN** la pantalla con un filtro por archivo puesto, `run_health` no vacío y `sync_schedule` encendido
- **WHEN** se renderiza
- **THEN** se ven "Última corrida" y el texto de la frecuencia, y no "en esta página"
- _Verificación vitest:_ `test_drive_sync_log_keeps_run_header_and_schedule_under_a_filter_without_the_count` — **a crear** (reescribe el test del horario sin encabezado, sin backticks a propósito: nombre RETIRADO)

#### Scenario: el nombre de un tercero se renderiza como texto

- **GIVEN** un evento con `file_name` y `message` con markup
- **WHEN** se renderiza la tabla
- **THEN** los dos se ven como texto y la fila no contiene `img` ni `script`
- _Verificación vitest:_ `test_drive_sync_log_renders_third_party_text_as_text_not_as_markup` — **EXISTENTE**: el markup viaja en `file_name` del evento (celda Archivo) y en otra clave de payload, porque la línea de payload ya no muestra `file_name`

---

### Requirement: todo-evento-de-archivo-guarda-el-nombre-que-el-archivo-tenia-al-emitirse

Todo evento de archivo —los que se emiten con `file_id`— MUST guardar en su `payload` la clave
`file_name` con el nombre que el archivo tenía **en el momento de emitirse**. Son **20** de los 26
códigos:

| Familia | Códigos con `file_name` |
|---|---|
| Descubrimiento | `discovered_initial`, `discovered_feed`, `unattributed`, `tombstoned_skipped` |
| Despacho | `dispatched`, `skipped_same_hash`, `repoint_failed`, `name_collision` |
| Gobierno | `suspended`, `lifted`, `removed_in_drive`, `access_lost`, `undetermined`, `cut_deferred_in_flight` |
| Fallo terminal | `fetch_failed`, `export_unsupported`, `too_large`, `change_isolated` |
| Chunks | `chunks_archived`, `chunks_purged` |

Los seis restantes (`folder_listing`, `folder_active`, `folder_listing_failed`,
`folder_deferred_lock`, `budget_starved`, `cursor_held`) no tienen archivo y MUST NOT llevar la
clave. La declaración de claves por código MUST incluir `file_name` en los 20.

**De dónde sale el nombre**, en este orden:

1. el nombre de Drive del archivo, cuando el punto de emisión tiene el archivo de Drive de ese cambio;
2. si no lo tiene, el último segmento de la ruta relativa guardada en el estado del archivo (el
   nombre con que el motor lo vio por última vez);
3. si los dos son vacíos, la clave MUST omitirse. MUST NOT escribirse el `file_id` como nombre.

`change_isolated` cae en el punto 3 en la etapa `fetch`: el archivo no está rastreado y Drive no lo
entregó, así que la clave se omite. En la etapa `attribution` lleva el nombre de Drive.

`dispatched` MUST guardar el nombre de Drive, no el nombre de visualización de la fuente (que puede
llevar la extensión de exportación o el sufijo de colisión); el nombre final de la fuente sigue en
`final_name` de `name_collision`.
(Previously: `dispatched` guardaba el nombre de visualización. Y eran 19 de 25 códigos, sin
`change_isolated`.)

**Sin migración.** El payload es JSON; las filas existentes no se reescriben (la tabla es
append-only por privilegio). El costo de ancho —un nombre por evento de archivo— es decisión del
usuario y queda aceptado.

#### Scenario: cada evento de archivo lleva el nombre del archivo

- **GIVEN** el motor llevado hasta el punto de emisión de cada uno de los 20 códigos, con un archivo llamado `acuerdo.docx` (`change_isolated` en la etapa `attribution`)
- **WHEN** se emite el evento
- **THEN** su `payload.file_name` es `acuerdo.docx`
- _Verificación pytest:_ `test_every_file_event_carries_the_file_name_it_had_when_emitted` (parametrizado por código, `test_drive_sync_event_emission.py`; gana el escenario de `change_isolated`)

#### Scenario: sin archivo de Drive a mano, el nombre sale del estado

- **GIVEN** un archivo cuyo estado tiene ruta `Confidencial/plan.pdf` y un fallo de Drive al pedirlo
- **WHEN** se emite `fetch_failed`
- **THEN** `payload.file_name` es `plan.pdf`
- **AND** con ruta vacía, el payload no tiene `file_name`
- _Verificación pytest:_ `test_a_file_event_without_the_drive_file_takes_the_name_from_the_state`

#### Scenario: la declaración de claves exige el nombre en los 20 códigos y en ningún otro

- **GIVEN** el módulo del vocabulario
- **WHEN** se leen las claves declaradas
- **THEN** los 20 códigos de archivo declaran `file_name` y los seis sin archivo no
- _Verificación pytest:_ `test_exactly_the_file_event_codes_declare_file_name` — **EXISTENTE**, su conjunto gana `change_isolated`

#### Scenario: dispatched guarda el nombre de Drive y no el de la fuente

- **GIVEN** un Google Doc llamado `Informe` que se despacha como `Informe.docx`
- **WHEN** se emite `dispatched`
- **THEN** `payload.file_name` es `Informe`
- _Verificación pytest:_ `test_dispatched_records_the_drive_name_not_the_source_display_name`

---

### Requirement: la-pantalla-dice-cada-cuanto-corre-el-sincronizador

La pantalla MUST decir cada cuánto corre la sincronización automática, derivado de `sync_schedule`
de la respuesta y **nunca** de un número escrito en el frontend:

| `sync_schedule` | Texto |
|---|---|
| `enabled`, minutos equiespaciados (n ≥ 2) | "Corre cada {60/n} min (a los :05, :20, :35 y :50)" |
| `enabled`, un solo minuto | "Corre una vez por hora (a los :05)" |
| `enabled`, minutos no equiespaciados | "Corre a los :05, :20 y :50 de cada hora" |
| `enabled: false` | "La sincronización automática está apagada" |

Con lista vacía MUST NOT inventarse una frecuencia. El texto MUST verse **en cualquier página, con
filtro por archivo y en el bucket sin colección**, y **no depende** de que haya encabezado de "Última
corrida" (que sale de `run_health` y puede estar vacío). Sólo se ve cuando hay una respuesta del
endpoint: con la selección vacía o por encima del tope no hay petición
(`ningun-control-de-la-bitacora-dispara-una-peticion-sin-coleccion`), y no se afirma nada.
(Previously: *"MUST verse aunque el encabezado de 'Última corrida' esté oculto (página no primera,
filtro por archivo o bucket sin colección)"*; esas tres condiciones ya no ocultan el encabezado.)

#### Scenario: la frecuencia se deriva de los minutos

- **GIVEN** la función pura que arma el texto
- **WHEN** recibe `{5,20,35,50}`, `{5}`, `{5,20,50}`, apagado y lista vacía
- **THEN** devuelve los cuatro textos de la tabla y nada para la lista vacía
- _Verificación vitest:_ `test_sync_schedule_text_derives_the_interval_from_the_minutes` (`tests/unit/lib/driveSyncSchedule.test.ts`; con `{0,30}` dice "cada 30 min": el 15 no está escrito)

#### Scenario: el texto se ve con filtro por archivo

- **GIVEN** la pantalla con un filtro por archivo puesto y `sync_schedule` encendido
- **WHEN** se renderiza
- **THEN** se ve el texto de la frecuencia
- _Verificación vitest:_ `test_drive_sync_log_keeps_run_header_and_schedule_under_a_filter_without_the_count` — **a crear** (`drive-sync-log-page.test.tsx`; reemplaza al test del horario sin encabezado, nombre RETIRADO)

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

## ADDED Requirements

### Requirement: el-evento-change-isolated-publica-un-diagnostico-cerrado

`change_isolated` (severidad `error`) MUST emitirse sin `collection_id` —el archivo no está atribuido—
y por lo tanto MUST leerse en el bucket sin colección, junto a `unattributed`, `cursor_held` y
`budget_starved`. El rótulo del bucket no cambia.

- Sus claves de payload MUST ser exactamente `file_name`, `stage` y `error_class`. `stage` es `fetch`
  o `attribution`; `error_class` es el nombre de la clase del error de Drive.
- Su `message` MUST salir de un **conjunto cerrado, uno por etapa**, y **MUST NOT** ser `str(error)`:
  el error de Drive trae hasta 300 bytes del cuerpo de Google, con el mismo riesgo que ya norma
  `retencion-sin-limite-con-ancho-acotado-y-senal-de-deterioro` para la familia de baja. El error
  completo va sólo al log del servidor.
- El copy en español **MUST NOT** afirmar que el archivo está fuera de toda carpeta vinculada: no se
  sabe, porque la atribución es justamente lo que falló.

#### Scenario: change_isolated publica el diagnóstico cerrado y nunca el cuerpo de Drive

- **GIVEN** un aislamiento cuyo error de Drive lleva el cuerpo de Google
- **WHEN** se emite `change_isolated`
- **THEN** su `message` es el de su etapa, sin ningún fragmento del cuerpo, y no lleva `collection_id`
- _Verificación pytest:_ `test_change_isolated_publishes_the_closed_diagnostic_never_the_drive_body` — **a crear** (`test_drive_sync_change_isolation.py`)

#### Scenario: los diagnósticos de aislamiento cubren exactamente sus dos etapas

- **GIVEN** el módulo del vocabulario
- **WHEN** se leen los diagnósticos de aislamiento
- **THEN** hay exactamente uno para `fetch` y uno para `attribution`
- _Verificación pytest:_ `test_the_isolation_diagnostics_cover_exactly_their_two_stages` — **a crear** (`tests/unit/services/test_drive_sync_events.py`)

### Requirement: la-pantalla-alerta-las-corridas-fallidas-seguidas

La pantalla MUST mostrar un aviso `role="alert"` con **una línea por cada entrada** de `run_health` con
`failures_alerting` verdadero: "{n} corridas fallidas seguidas desde {momento} en {colecciones}." y, si hay
código, " Último error: {last_error_code}.". Las colecciones se nombran con el mapa de nombres de la
pantalla, con el id como respaldo.

**Cursor retenido (corrección RESILIENCE-001).** Por cada entrada con `held_alerting` verdadero, el mismo
aviso MUST llevar la línea "Cursor retenido desde {cursor_held_since}: los cambios nuevos de Drive pueden
no estar llegando a la ingesta ({colecciones})."; con las dos causas, MUST llevar **las dos** líneas. La
causa MUST leerse de `failures_alerting` / `held_alerting`, **nunca** de `alerting` a secas (pintaría "0
corridas fallidas" para un cursor retenido) ni comparando `held_runs` contra un número propio: el umbral
es del servidor. El aviso se monta cuando `alerting` es verdadero.

- El aviso MUST verse **en cualquier página, con filtro por archivo y en el bucket**: describe la
  salud de la unidad, no la página.
- MUST derivarse en el render de la misma consulta (misma clave, mismo polling). **MUST NOT** usar un
  efecto ni un `onSuccess`.
- MUST NOT llevar enlaces ni botones.
- Sin entradas en alerta, MUST NOT renderizarse ningún `alert`: el aviso de colecciones descartadas
  sigue siendo `status`.

#### Scenario: dos corridas fallidas muestran el aviso como alert

- **GIVEN** una entrada de `run_health` con `alerting: true`, `consecutive_failures: 2` y un código de error
- **WHEN** se renderiza la pantalla
- **THEN** hay un `alert` que dice "2 corridas fallidas seguidas desde" y el último error
- _Verificación vitest:_ `test_drive_sync_log_alerts_consecutive_failures_with_role_alert` — **a crear**

#### Scenario: una línea por unidad que falla

- **GIVEN** tres entradas, dos en alerta y una sana
- **WHEN** se renderiza la pantalla
- **THEN** el aviso tiene exactamente dos líneas, cada una con las colecciones de su unidad
- _Verificación vitest:_ `test_drive_sync_log_alert_renders_one_line_per_failing_drive` — **a crear**

#### Scenario: el aviso sigue en páginas viejas, con filtro y en el bucket

- **GIVEN** una entrada en alerta
- **WHEN** se renderiza en la página 2, con filtro por archivo y en el bucket sin colección
- **THEN** el aviso se ve en los tres casos
- _Verificación vitest:_ `test_drive_sync_log_alert_stays_on_older_pages_filters_and_the_bucket` — **a crear**

#### Scenario: un cursor retenido tiene su propia línea

- **GIVEN** una entrada con `held_alerting: true`, sin racha de fallas
- **WHEN** se renderiza la pantalla
- **THEN** el aviso tiene la línea de cursor retenido con su fecha y colecciones, y ninguna línea de fallas
- _Verificación vitest:_ `test_drive_sync_log_alerts_a_held_cursor_with_its_own_line` — **creado** (corrección RESILIENCE-001, mutación exigida)

#### Scenario: con las dos causas van las dos líneas

- **GIVEN** una entrada con `failures_alerting` y `held_alerting` verdaderos
- **WHEN** se renderiza la pantalla
- **THEN** el aviso tiene una línea de fallas y una de cursor retenido
- _Verificación vitest:_ `test_drive_sync_log_shows_both_lines_when_both_causes_alert` — **creado**

#### Scenario: debajo del umbral del servidor no hay línea de cursor retenido

- **GIVEN** una entrada sana con `held_runs: 3` y otra con racha de fallas y `held_runs: 3`
- **WHEN** se renderiza la pantalla
- **THEN** el aviso tiene sólo la línea de fallas y ninguna de cursor retenido
- _Verificación vitest:_ `test_drive_sync_log_shows_no_held_line_below_the_server_threshold` — **creado** (mutación exigida)

### Requirement: la-migracion-de-change-isolated-es-reversible-como-el-dueno-no-superusuario

La migración `f5a6b7c8d9e0` MUST agregar `change_isolated` al `CHECK` de `code` conservando su nombre
generado, y MUST dejar los índices así:

- el índice de historia por archivo MUST ser `(org_id, file_id, occurred_at DESC, seq DESC)`, con el
  mismo nombre, reemplazando al que no tenía el desempate;
- `drive_sync_runs` MUST ganar un índice **parcial** `(org_id, drive_id, started_at DESC) WHERE kind = 'corpus'`.

El downgrade MUST ser destructivo y declarado: MUST borrar las filas `change_isolated` **también
corriendo como el dueño no superusuario bajo FORCE RLS** (un `DELETE` sin eximir RLS borra cero filas
y el `CHECK` restituido falla), MUST restituir FORCE RLS, los índices previos y el `CHECK` de 25
códigos.

#### Scenario: la bitácora acepta change_isolated tras el upgrade

- **GIVEN** la migración aplicada
- **WHEN** se inserta un evento `change_isolated`
- **THEN** persiste
- _Verificación pytest:_ `test_the_event_log_accepts_change_isolated_after_the_upgrade` — **a crear** (`test_drive_sync_change_isolated_migration.py`)

#### Scenario: el downgrade borra change_isolated como el dueño no superusuario

- **GIVEN** filas `change_isolated` y la conexión del dueño no superusuario
- **WHEN** corre el downgrade
- **THEN** no queda ninguna y el `CHECK` de 25 códigos se restituye
- _Verificación pytest:_ `test_the_downgrade_deletes_change_isolated_rows_as_the_non_superuser_owner` — **a crear** (mutación exigida: quitar el `DELETE` y quitar el `NO FORCE`)

#### Scenario: el downgrade restituye FORCE RLS

- **GIVEN** el downgrade corrido
- **WHEN** se inspecciona la tabla de eventos
- **THEN** tiene RLS forzado
- _Verificación pytest:_ `test_the_downgrade_restores_force_rls_on_the_event_log` — **a crear**

#### Scenario: el downgrade restituye los índices previos

- **GIVEN** el downgrade corrido
- **WHEN** se listan los índices
- **THEN** el de archivo vuelve a su forma previa y el de corridas no existe
- _Verificación pytest:_ `test_the_downgrade_restores_the_file_index_and_drops_the_runs_index` — **a crear**

#### Scenario: el CHECK conserva su nombre generado

- **GIVEN** la migración aplicada
- **WHEN** se lee `pg_constraint`
- **THEN** el `CHECK` sigue llamándose `drive_sync_file_events_code_check`
- _Verificación pytest:_ `test_the_code_check_keeps_its_generated_name` — **a crear**

#### Scenario: la bitácora lleva exactamente los índices declarados

- **GIVEN** las migraciones aplicadas
- **WHEN** se listan los índices de las dos tablas de bitácora
- **THEN** son exactamente los declarados, incluido el parcial de corridas de corpus
- _Verificación pytest:_ `test_the_event_log_carries_exactly_the_declared_indexes` — **EXISTENTE**, cambia (`test_drive_sync_event_log_rls.py`)
