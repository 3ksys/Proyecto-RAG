# Spec: drive-sync-event-log

## Purpose

Define la **bitácora de sincronización de Drive**: un log **append-only dentro de la aplicación**
—historia y diagnóstico a la vez, no una vista derivada del estado actual— con vocabulario cerrado,
emisión desde el motor de sync, lectura paginada por keyset y pantalla de administración.

Encuadre cerrado por el usuario y **no reabrible**: retención **sin límite**, las dos filas de un
archivo que falla y después se recupera, y **cero claves de permiso nuevas**.

## Requirements

### Requirement: vocabulario-cerrado-de-eventos-verificado-en-tres-capas

El conjunto de códigos de evento MUST ser **cerrado** y vivir en un solo módulo dueño
(`application/services/drive_sync_events.py`). Los identificadores MUST ir en **inglés
snake_case** —regla vigente del repo: el identificador de cable va en inglés y el español es la
etiqueta accesible (`lib/syncStatus.ts`)—, y el copy en español MUST vivir en el frontend.

El conjunto v1 MUST tener **exactamente 25 códigos**, agrupados por familia con su severidad:

| Familia | Códigos (severidad) |
|---|---|
| Descubrimiento | `discovered_initial` (info), `discovered_feed` (info), `unattributed` (**warning**), `tombstoned_skipped` (info) |
| Carpeta | `folder_listing` (info), `folder_active` (info), `folder_listing_failed` (error), `folder_deferred_lock` (info) |
| Despacho | `dispatched` (info), `skipped_same_hash` (info), `repoint_failed` (warning), `name_collision` (warning), `budget_starved` (warning) |
| Gobierno | `suspended` (warning), `lifted` (info), `removed_in_drive` (warning), `access_lost` (**error**), `undetermined` (warning), `cursor_held` (info), `cut_deferred_in_flight` (info) |
| Fallo terminal | `fetch_failed` (error), `export_unsupported` (error), `too_large` (error) |
| Chunks | `chunks_archived` (info), `chunks_purged` (info) |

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
> **Y la formulación bidireccional anterior era falsa por construcción** para **nueve** de los 25
> códigos que esta misma capability enumera: `unattributed` —cuyo requirement propio exige
> explícitamente NO escribir estado—, `budget_starved` —que ni siquiera tiene archivo—,
> `cursor_held`, los cuatro de la familia Carpeta, `tombstoned_skipped` y `cut_deferred_in_flight`.
> El invariante se fija sobre los doce códigos que **sí** acompañan una escritura de estado.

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

### Requirement: la-bitacora-es-append-only-por-privilegio-no-por-convencion

Que la bitácora sea append-only MUST estar garantizado por **privilegios de base de datos**, no por
convención de código: **a ningún rol** se le MUST otorgar `UPDATE` ni `DELETE` sobre las tablas de
bitácora.

Los grants MUST ser **asimétricos**: el rol de barrido recibe `INSERT` (y el `SELECT` que necesitan
sus propios contadores), y el rol de aplicación recibe **sólo** `SELECT`. La API **MUST NOT** escribir
nunca en la bitácora: la bitácora es la voz del motor.

Aflojar esto MUST exigir una migración explícita y auditable.

#### Scenario: nadie puede editar ni borrar una fila de bitácora

- **GIVEN** las migraciones aplicadas y una fila de evento sembrada
- **WHEN** se intenta `UPDATE` y `DELETE` sobre ella con el rol de aplicación y con el rol de barrido
- **THEN** las cuatro operaciones fallan por privilegios insuficientes
- _Verificación pytest:_ `test_event_log_tables_grant_no_update_or_delete_to_any_role` — **EXISTENTE**

#### Scenario: el rol de aplicación no puede insertar

- **GIVEN** una conexión con el rol de aplicación y el GUC de org puesto
- **WHEN** intenta `INSERT` en la tabla de eventos de archivo
- **THEN** falla por privilegios insuficientes
- _Verificación pytest:_ `test_app_role_cannot_insert_into_the_event_log` — **EXISTENTE**

---

### Requirement: el-eje-cronologico-es-el-timestamp-propio-del-evento

El orden de la bitácora MUST ser el **timestamp propio del evento**, escrito por la base al
insertar, con un desempate monótono por fila.

`last_seen_at` de la tabla de estado por archivo **MUST NOT** usarse como eje cronológico ni como
criterio de orden del listado: además de "cuándo lo vimos" es la **clave de justicia del despacho**
(`ORDER BY last_seen_at`) y el motor la mueve *sin que pase nada*, así que ordenar por ella
produciría una cronología que miente.

#### Scenario: tocar last_seen_at no reordena la bitácora

- **GIVEN** tres eventos de archivo escritos en un orden conocido
- **WHEN** el motor mueve `last_seen_at` de la fila de estado del evento más viejo
- **THEN** el listado devuelve exactamente el mismo orden que antes
- _Verificación pytest:_ `test_event_log_order_does_not_follow_last_seen_at` — **EXISTENTE**
  (mata al mutante que cambia el `ORDER BY`; con un doble no se vería)

---

### Requirement: un-archivo-sin-atribucion-deja-traza

Un archivo que vive en la unidad de Drive pero **fuera de toda carpeta vinculada** MUST emitir un
evento `unattributed`, con severidad **warning**.

Hoy ese caso **no deja ninguna traza**: `sync_drive_corpus.py:_record_intention` retorna sin escribir
estado, sin loggear y sin fallar, así que el archivo desaparece sin que nadie pueda saberlo. Que el
caso "no es un error" **MUST NOT** seguir significando "no es observable".

El evento `unattributed` MUST poder existir **sin `collection_id`** —justamente porque no hay
colección a la que atribuirlo— y eso MUST NOT romper ninguna FK ni ninguna política de aislamiento.

**Y MUST ser LEGIBLE.** Los tres códigos que se emiten sin colección —`unattributed`, `cursor_held`
y `budget_starved`— MUST ser alcanzables por el listado, porque en SQL una igualdad contra `NULL`
nunca es verdadera y un listado con sólo `WHERE collection_id = :collection_id` **no puede
devolverlos jamás**: se escriben, se cobran la retención infinita y ninguna consulta del producto
los ve.

El listado MUST exponerlos como un **bucket aparte** (parámetro `unattributed`), y **MUST NOT**
mezclarlos con los de la colección mediante un `OR collection_id IS NULL`. Las dos razones están
**medidas**, no razonadas:

1. el `OR` resigna `ix_drive_sync_file_events_listing` en la única consulta que no puede degradarse
   —1116 buffers y `Parallel Seq Scan` contra 5 buffers y un `Index Scan`—;
2. pondría eventos de archivos que no son de **ninguna** colección en la primera página de
   **todas**, y `unattributed` se emite una vez por archivo por cambio de feed.

La consulta del bucket MUST caminar un índice **ordenado**, sin `Sort`. `collection_id IS NULL` no
es una igualdad, así que el planificador no puede tratar esa columna como constante y las pathkeys
de `ix_drive_sync_file_events_listing` no matchean el `ORDER BY`: medido, el plan agrega un `Sort`
sobre todo el bucket incluso forzando el índice. Por eso existe `ix_drive_sync_file_events_unattributed`,
**parcial** sobre `collection_id IS NULL`, que es lo que lo deja compatible con el techo de costo de
escritura de D3.

#### Scenario: un archivo fuera de toda carpeta vinculada emite unattributed

- **GIVEN** un feed con un archivo que no cae bajo ninguna carpeta vinculada
- **WHEN** el motor lo procesa
- **THEN** emite exactamente un evento `unattributed` con severidad `warning`
- **AND** sigue sin escribir fila de estado para ese archivo
- _Verificación pytest:_ `test_unattributed_file_emits_its_own_event` — **EXISTENTE**
  (mata al mutante que quita la emisión en `_record_intention`)

#### Scenario: el evento sin colección persiste igual

- **GIVEN** un evento `unattributed` sin `collection_id`
- **WHEN** se inserta bajo el GUC de su org
- **THEN** persiste, sin romper la FK compuesta ni la política de aislamiento
- _Verificación pytest:_ `test_unattributed_event_persists_without_a_collection`

#### Scenario: el evento sin colección es legible por el listado de esa org

- **GIVEN** un evento `unattributed` sin `collection_id` y un evento de la colección
- **WHEN** el listado se pide con `unattributed`
- **THEN** devuelve el evento sin colección, y sin `unattributed` devuelve **sólo** el de la colección
- _Verificación pytest:_ `test_the_listing_can_read_the_events_that_have_no_collection`
  (el test de persistencia NO verifica esto: lee la fila por `id` con SQL crudo, así que pasa con y
  sin el defecto — el defecto vive en el camino del **listado**)

#### Scenario: el bucket sin colección no resigna el índice

- **GIVEN** el mismo string SQL que ejecuta `list_events`
- **WHEN** se lo mide con `EXPLAIN` sobre un volumen que justifique un índice
- **THEN** el plan es un `Index Scan` sobre `ix_drive_sync_file_events_unattributed`, sin `Sort` y
  sin `Seq Scan`
- _Verificación pytest:_ `test_the_unattributed_bucket_walks_the_index_and_never_sorts`
  (el plan se **mide**, no se deduce: en este ciclo un test de borde de página pasó porque medía el
  índice y no la consulta)

---

### Requirement: retencion-sin-limite-con-ancho-acotado-y-senal-de-deterioro

La retención MUST ser **sin límite**: la bitácora conserva todo el historial y **MUST NOT** existir
purga automática, TTL ni borrado programado. Es decisión del usuario y no se reabre acá.

Lo que la hace sostenible es normativo:

1. El **ancho de fila** MUST estar acotado: el mensaje MUST truncarse a un máximo declarado y el
   payload MUST limitarse a claves declaradas por código. **MUST NOT** guardarse contenido de
   archivo ni trazas de excepción completas. Con retención infinita lo que importa no es la cantidad
   de filas sino **bytes × filas**.
2. La escritura del descubrimiento inicial MUST ser **por lote** —un `INSERT` multi-fila— y
   **MUST NOT** hacer un round-trip por archivo: el listado inicial emite N eventos con N = tamaño de
   la carpeta.
3. La corrida MUST registrar **cuántos eventos emitió**, porque hoy nadie midió una carpeta real y esa
   es la primera medición de volumen que este repo va a tener.
4. La tabla MUST quedar **particionable después** (todo índice de listado incluye el eje cronológico),
   y **MUST NOT** particionarse en este ciclo.

**EL `message` DE LA FAMILIA DE BAJA MUST SALIR DE UN CONJUNTO CERRADO**, nunca de `str(error)`.

`HttpDriveAdapter._translate` arma cada error tipado de Drive con `body = response.text[:300]`, o
sea hasta **300 bytes verbatim del cuerpo que contestó Google**, y el endpoint publica `message`
**sin transformación ninguna** —verificado: `DriveSyncEventOut.from_record` hace
`message=record.message`— a quien tenga la colección en su set resuelto. Cuando se escribió esta
regla ese llamante no necesitaba permiso nombrado ni rol de administrador; desde
`admin-acceso-completo-y-shell` es **sólo el sujeto Admin**
(`api-endpoints §la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin`). La regla del
conjunto cerrado **no depende de quién llama**: estrechar el gate no la vuelve opcional, porque el
cuerpo de Google no es algo que haya que mostrarle a nadie. El único recorte del camino es a 2000 caracteres,
siete veces mayor que los 300 que ya vienen, así que no recorta nada.

Alcanza a los tres códigos cuyo mensaje venía de un error de Drive: `removed_in_drive` (sólo por la
vía del veredicto; la rama de papelera siempre publicó copy fija), `access_lost` y `undetermined`.

El molde es el listado de fuentes hermano, que mapea el diagnóstico crudo a un conjunto cerrado y
**nunca** publica el texto. **No hace falta saber qué trae el cuerpo de Google para exigir esto**:
clasificar en vez de publicar es correcto en los dos casos, y nada impide que mañana traiga una
casilla, un grupo interno o un detalle de cuota.

El error completo **MUST** seguir yendo al log del servidor, que es donde mira un operador que
depura un archivo.

#### Scenario: la familia de baja publica un conjunto cerrado y nunca el cuerpo de Google

- **GIVEN** un error de Drive cuyo mensaje lleva el cuerpo de respuesta de Google
- **WHEN** el motor resuelve el veredicto de baja
- **THEN** el `message` del evento es uno del conjunto cerrado, y no contiene ningún fragmento del
  cuerpo
- _Verificación pytest:_ `test_the_removal_family_publishes_a_closed_set_and_never_googles_body`
  (los tres veredictos en un solo test, porque separados dejarían vivo al mutante que publica el
  cuerpo en una sola de las tres ramas) y
  `test_the_removal_diagnostics_cover_exactly_their_three_codes`

#### Scenario: un mensaje largo se guarda truncado, no completo

- **GIVEN** un fallo cuyo mensaje excede el máximo declarado
- **WHEN** se emite su evento
- **THEN** el mensaje persistido tiene exactamente la longitud máxima
- _Verificación pytest:_ `test_event_message_is_truncated_to_the_declared_maximum` — **EXISTENTE**

#### Scenario: el descubrimiento inicial escribe en un solo round-trip por lote

- **GIVEN** un listado inicial con 200 archivos
- **WHEN** el motor emite sus eventos
- **THEN** el puerto de emisión se invoca por lotes, no una vez por archivo
- _Verificación pytest:_ `test_initial_discovery_emits_events_in_batches` — **EXISTENTE**

`events_emitted` MUST ser una **medición también cuando la corrida falla**, y MUST tener al menos un
**consumidor**.

Las dos mitades son correcciones de review y van juntas porque solas no sirven:

- una corrida fallida persistía `events_emitted = 0` por el default del dataclass aunque hubiera
  emitido N eventos antes de levantar. El caso alcanzable y **más caro** es justo ése: un listado
  inicial grande que revienta a mitad después de emitir un evento por archivo — que es **la ráfaga
  que la señal existe para detectar**. La tabla es append-only y sin purga, así que esa fila falsa
  no la puede corregir nadie después;
- un barrido de `drive_sync_runs` devolvía sólo la migración, el adaptador que escribe, el docstring
  del puerto, tests y documentos: **ni un endpoint, ni una consulta, ni un lector**. Una columna que
  nadie lee no sostiene la decisión de retención que se apoya en ella.

`drained` y `dispatched` **sí** siguen siendo cero en una corrida fallida, y eso es semántica
declarada y no un descuido: el motor levantó antes de devolverlos y la capa que escribe la fila no
los tiene. `events_emitted` es distinto porque el contador vive **en el motor** y sobrevive a que el
motor levante.

#### Scenario: la corrida reporta cuántos eventos emitió

- **GIVEN** una corrida que emitió N eventos
- **WHEN** termina y escribe su fila de resumen
- **THEN** esa fila reporta N
- _Verificación pytest:_ `test_run_row_reports_the_number_of_events_emitted`

#### Scenario: una corrida fallida reporta los eventos que SÍ emitió

- **GIVEN** una corrida que emitió N eventos y después levantó
- **WHEN** su llamante escribe la fila `failed`
- **THEN** esa fila reporta N, no cero
- **AND** `drained` y `dispatched` sí quedan en cero, por semántica declarada
- _Verificación pytest:_ `test_a_failed_corpus_records_the_events_it_did_emit`,
  `test_a_failed_initial_rescue_records_the_events_it_did_emit`, y
  `test_the_counter_of_a_failed_run_matches_the_rows_it_actually_wrote` (integración: compara el
  contador del motor contra las **filas** que quedaron escritas, que es lo que lo hace una medición
  y no una declaración)

#### Scenario: la señal llega al resumen del tick

- **GIVEN** un tick que rescató una carpeta y barrió un corpus
- **WHEN** devuelve su resumen
- **THEN** el resumen reporta los eventos del barrido, los del rescate **por separado** (mismo
  motivo que `initial_listed`: el listado inicial emite uno por archivo, así que sumarlos escondería
  la ráfaga) y los de **cada corpus**
- _Verificación pytest:_ `test_the_tick_summary_reports_the_events_it_emitted`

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

#### Scenario: el nombre de un tercero se renderiza como texto

- **GIVEN** un evento con `file_name` y `message` con markup
- **WHEN** se renderiza la tabla
- **THEN** los dos se ven como texto y la fila no contiene `img` ni `script`
- _Verificación vitest:_ `test_drive_sync_log_renders_third_party_text_as_text_not_as_markup` — **EXISTENTE, cambia**: el markup viaja en `file_name` del evento (celda Archivo) y en otra clave de payload, porque la línea de payload ya no muestra `file_name`

---

### Requirement: la-frescura-es-por-polling-o-boton-nunca-por-navegacion-ni-onSuccess

La actualización de la pantalla MUST provenir de **polling en intervalo** y de un **botón explícito**
de actualizar. **MUST NOT** depender de navegar a la ruta ni de un `onSuccess` de nivel hook.

Los dos modos de falla están medidos en este repo y por eso la prohibición es normativa: un `<Link>`
a la URL en la que ya se está **no produce cambio de estado** (bug de "Nueva consulta", reportado dos
veces), y el `onSuccess` de nivel hook de TanStack **sobrevive al desmontaje** (costó un CRITICAL).

#### Scenario: estando en la pantalla, el paso del tiempo la refresca

- **GIVEN** la pantalla montada con timers falsos
- **WHEN** transcurre el intervalo de polling
- **THEN** se dispara una request nueva de eventos
- _Verificación vitest:_ `test_drive_sync_log_refetches_on_the_polling_interval` — **EXISTENTE**
  (mata al mutante que quita el intervalo; un test sin timers falsos pasaría con y sin él)

#### Scenario: el botón actualizar vuelve a pedir la primera página

- **GIVEN** la pantalla mostrando una página
- **WHEN** se hace click en "Actualizar"
- **THEN** se dispara una request nueva
- _Verificación vitest:_ `test_drive_sync_log_refresh_button_refetches` — **EXISTENTE**

---

### Requirement: la-pantalla-cumple-los-guards-transversales-del-frontend

La pantalla nueva MUST cumplir los guards vigentes, y dos de ellos MUST tratarse explícitamente
porque su modo de falla no es obvio:

- **`native-control-themed-background`**: su escaneo es **textual**, así que cada `<input>`,
  `<select>` o `<textarea>` MUST llevar una clase `bg-*` **incondicional en su propio tag**. Un `bg-*`
  que venga de una constante compartida **es invisible para el guard**, y la pantalla lleva filtros.
- **`no-viewport-height-in-app-shell-pages`**: la página MUST usar altura relativa al padre
  (`min-h-full`) y **MUST NOT** declarar `min-h-screen`, `h-screen` ni altura derivada de `100vh`.

Además: cero literales de color (`no-hardcoded-colors`, allowlist vacía), cero tokens de modo claro
(`no-light-mode-tokens`), y todo token nuevo declarado (`token-ledger`).

**Frontera de imports, dura**: `components/` y `app/` **MUST NOT** importar `lib/api/client.ts`,
**ni siquiera type-only**. La llamada HTTP vive en el hook de `lib/api/`.

#### Scenario: cada control nativo de la pantalla resuelve a un fondo temático explícito

- **GIVEN** la pantalla con sus filtros
- **WHEN** corre el guard de fondos de controles nativos
- **THEN** pasa, y pasaría también si se borrara la constante compartida de estilos
- _Verificación vitest:_ `test_every_native_form_control_resolves_to_an_explicit_themed_background`
  (`native-control-themed-background.test.ts`) — test **EXISTENTE**, cubre la pantalla nueva sin
  cambios

#### Scenario: la página no declara su propia altura de viewport

- **GIVEN** la página nueva bajo `app/(app)/`
- **WHEN** corre el guard de altura de viewport
- **THEN** pasa
- _Verificación vitest:_ `test_no_app_shell_page_declares_its_own_viewport_height`
  (`no-viewport-height-in-app-shell-pages.test.ts`) — test **EXISTENTE**

#### Scenario: la pantalla no importa el cliente HTTP

- **GIVEN** los archivos de la pantalla y sus componentes
- **WHEN** se enumeran sus imports, incluidos los `import type`
- **THEN** ninguno referencia `lib/api/client`
- _Verificación vitest:_ `test_drive_sync_log_screen_does_not_import_the_http_client` — **EXISTENTE**

---

### Requirement: la-deuda-de-cobertura-de-useLinkFolder-se-paga-sin-mockear-el-hook

`useLinkFolder` MUST tener test propio que **no mockee el hook**: MUST mockear el cliente HTTP y usar
un `QueryClient` real con `invalidateQueries` observado.

El test MUST assertear la URL, el método, el cuerpo y **las dos** invalidaciones con sus claves
exactas. Mockear el hook hace que el test pase con la implementación correcta **y** con una que
invierta las claves — que es exactamente la forma "el nombre del test es lo que miente" que este repo
ya cazó tres veces.

#### Scenario: el test falla si se invierten las dos claves de invalidación

- **GIVEN** el hook con sus dos invalidaciones intercambiadas
- **WHEN** corre el test
- **THEN** falla
- _Verificación vitest:_ `test_use_link_folder_invalidates_both_areas_and_area_detail_with_exact_keys` — **EXISTENTE**

#### Scenario: el test assertea URL, método y cuerpo contra el cliente HTTP

- **GIVEN** un cliente HTTP observado
- **WHEN** se ejecuta la mutación
- **THEN** se llamó a la ruta de vínculo de carpeta con método `PUT` y el cuerpo del link
- _Verificación vitest:_ `test_use_link_folder_calls_the_link_route_with_put_and_the_drive_link` — **EXISTENTE**

---

### Requirement: la-pantalla-de-sincronizacion-es-solo-del-admin

La ruta `/drive-sync-log` MUST mostrar su contenido **únicamente al sujeto Admin**, con el mismo
tratamiento que `/sources` (`sources-management §la-pantalla-de-gestion-de-fuentes-es-solo-del-admin`):
un sujeto que no es Admin MUST ver, dentro del shell, el mensaje de acceso denegado, y **MUST NOT**
ver la tabla, el selector ni el control de refresco. La ruta **MUST NOT** redirigir fuera del shell.

La página **MUST NOT** pedir la bitácora —ni por la consulta inicial, ni por polling, ni por el botón
"Actualizar"— **mientras el sujeto no esté resuelto como Admin**. Esto suma a
`ningun-control-de-la-bitacora-dispara-una-peticion-sin-coleccion`, no la reemplaza: allí la guarda
es "hay colección"; acá es "es Admin", y las dos MUST cumplirse.

El criterio de "es Admin" MUST ser la forma del sujeto ya resuelta por el backend
(`useIsAdminSubject`), y **MUST NOT** derivarse de un permiso nombrado.

**Precedencia sobre los scenarios existentes:** todo scenario vigente de esta capability que
renderiza la pantalla se entiende ejecutado por el **sujeto Admin**, y sus verificadores
(`drive-sync-log-page.test.tsx`) MUST renderizar con claims de sujeto Admin.

#### Scenario: un Miembro que entra por URL ve acceso denegado y no se pide la bitácora

- **GIVEN** un sujeto Área+Nivel con colecciones vinculadas en su alcance
- **WHEN** navega directo a `/drive-sync-log` y pasa un intervalo de polling
- **THEN** ve el mensaje de acceso denegado, sin tabla ni selector
- **AND** no se emite ninguna petición a `drive-sync-events`
- _Verificación vitest:_ `test_drive_sync_log_denies_a_member_without_requesting_events` — **a crear**
  (con el intervalo de polling avanzado: sin él, un `refetchInterval` activo detrás del mensaje
  pasaría el test)

#### Scenario: el Admin ve su carpeta vinculada en el selector

- **GIVEN** el sujeto Admin con una colección con carpeta de Drive vinculada en su conjunto resuelto
- **WHEN** abre `/drive-sync-log`
- **THEN** el selector la ofrece, y la pantalla no afirma que ninguna colección tiene carpeta vinculada
- _Verificación vitest:_ `test_drive_sync_log_selector_offers_only_collections_with_a_linked_folder` —
  **EXISTENTE**; MUST renderizar como sujeto Admin

---

### Requirement: todo-evento-de-archivo-guarda-el-nombre-que-el-archivo-tenia-al-emitirse

Todo evento de archivo —los que se emiten con `file_id`— MUST guardar en su `payload` la clave
`file_name` con el nombre que el archivo tenía **en el momento de emitirse**. Son **19** de los 25
códigos:

| Familia | Códigos con `file_name` |
|---|---|
| Descubrimiento | `discovered_initial`, `discovered_feed`, `unattributed`, `tombstoned_skipped` |
| Despacho | `dispatched`, `skipped_same_hash`, `repoint_failed`, `name_collision` |
| Gobierno | `suspended`, `lifted`, `removed_in_drive`, `access_lost`, `undetermined`, `cut_deferred_in_flight` |
| Fallo terminal | `fetch_failed`, `export_unsupported`, `too_large` |
| Chunks | `chunks_archived`, `chunks_purged` |

Los seis restantes (`folder_listing`, `folder_active`, `folder_listing_failed`,
`folder_deferred_lock`, `budget_starved`, `cursor_held`) no tienen archivo y MUST NOT llevar la
clave. La declaración de claves por código MUST incluir `file_name` en los 19.

**De dónde sale el nombre**, en este orden:

1. el nombre de Drive del archivo, cuando el punto de emisión tiene el archivo de Drive de ese cambio;
2. si no lo tiene, el último segmento de la ruta relativa guardada en el estado del archivo (el
   nombre con que el motor lo vio por última vez);
3. si los dos son vacíos, la clave MUST omitirse. MUST NOT escribirse el `file_id` como nombre.

`dispatched` MUST guardar el nombre de Drive, no el nombre de visualización de la fuente (que puede
llevar la extensión de exportación o el sufijo de colisión); el nombre final de la fuente sigue en
`final_name` de `name_collision`.
(Previously: `dispatched` guardaba el nombre de visualización.)

**Sin migración.** El payload es JSON; las filas existentes no se reescriben (la tabla es
append-only por privilegio). El costo de ancho —un nombre por evento de archivo— es decisión del
usuario y queda aceptado.

#### Scenario: cada evento de archivo lleva el nombre del archivo

- **GIVEN** el motor llevado hasta el punto de emisión de cada uno de los 19 códigos, con un archivo llamado `acuerdo.docx`
- **WHEN** se emite el evento
- **THEN** su `payload.file_name` es `acuerdo.docx`
- _Verificación pytest:_ `test_every_file_event_carries_the_file_name_it_had_when_emitted` (parametrizado por código, `test_drive_sync_event_emission.py`)

#### Scenario: sin archivo de Drive a mano, el nombre sale del estado

- **GIVEN** un archivo cuyo estado tiene ruta `Confidencial/plan.pdf` y un fallo de Drive al pedirlo
- **WHEN** se emite `fetch_failed`
- **THEN** `payload.file_name` es `plan.pdf`
- **AND** con ruta vacía, el payload no tiene `file_name`
- _Verificación pytest:_ `test_a_file_event_without_the_drive_file_takes_the_name_from_the_state`

#### Scenario: la declaración de claves exige el nombre en los 19 códigos y en ningún otro

- **GIVEN** el módulo del vocabulario
- **WHEN** se leen las claves declaradas
- **THEN** los 19 códigos de archivo declaran `file_name` y los seis sin archivo no
- _Verificación pytest:_ `test_exactly_the_file_event_codes_declare_file_name`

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

Con lista vacía MUST NOT inventarse una frecuencia. El texto MUST verse **aunque el encabezado de
"Última corrida" esté oculto** (página no primera, filtro por archivo o bucket sin colección), y
sólo cuando hay una respuesta del endpoint: sin colección elegida no hay petición
(`ningun-control-de-la-bitacora-dispara-una-peticion-sin-coleccion`), y no se afirma nada.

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


## Deriva declarada (Q4) — no se arregla en este ciclo

`collections.drive_sync_state` usa valores en **español** (`pendiente`/`listando`/`activa`) mientras
el resto del cable usa inglés snake_case. Es **deriva declarada**, no precedente: el vocabulario
nuevo de esta capability va en inglés, y esa inconsistencia **MUST NOT** citarse como justificación
para nombrar códigos en español. Arreglarla sería un cambio de datos sin beneficio para este ciclo y
queda **fuera de alcance**.

### Requirement: la-bitacora-elige-su-propia-coleccion-y-nunca-miente-cuando-no-hay-ninguna

La pantalla de bitácora MUST renderizar **su propio selector de colección**, reusando el componente
`CollectionSelector`. Compartir el `collectionStore` **MUST NOT** considerarse suficiente.

> **Esto corrige una lectura de D7 del ciclo anterior**, que decía *"ruta hermana con el selector de
> colección compartido"*. Se implementó compartiendo **el store** y no **el selector**, y son cosas
> distintas: `drive-sync-log/page.tsx` lee `useActiveCollectionId()` pero el único control que la
> escribe vive en `SourcesFilterBar`, dentro de `/sources`. Un usuario que entra directo a la
> bitácora —el estado inicial de **cualquier usuario nuevo**— no tiene forma de elegir nada y ve una
> pantalla permanentemente vacía.

**Sin colección elegida, la pantalla MUST decir que hay que elegir una, y MUST NOT afirmar que no
hay eventos.** "No hay eventos de sincronización para mostrar" es una afirmación sobre los datos, y
es **falsa** cuando lo que pasa es que no se pidió nada: medido en dev con 22 eventos escritos. Por
la misma razón, el encabezado **MUST NOT** renderizar un nombre de colección de relleno (hoy `—`)
cuando no hay colección: un guión donde va un nombre se lee como "esta colección no tiene nombre".

**Cambiar de colección MUST vaciar la pila de cursores**, por la misma razón de corrección —no sólo
de usabilidad— por la que ya la vacían el filtro de archivo, el tamaño de página y el bucket sin
colección: un cursor de keyset tomado sobre una secuencia apunta a una posición que en otra
secuencia no existe.

#### Scenario: sin colección activa la pantalla pide elegir una y no afirma que no hay eventos

- **GIVEN** la pantalla montada con el `collectionStore` sin colección activa
- **WHEN** se renderiza
- **THEN** muestra un mensaje que pide elegir una colección
- **AND** el texto "No hay eventos de sincronización para mostrar" **no** aparece
- **AND** no se renderiza ningún `—` en el lugar del nombre de la colección
- _Verificación vitest:_ `test_drive_sync_log_without_a_collection_asks_for_one_instead_of_claiming_there_are_no_events` — **EXISTENTE**
  (mata al mutante que devuelve el estado vacío genérico; el test **MUST** afirmar la ausencia del
  texto falso, no sólo la presencia del correcto, porque renderizar los dos también es el defecto)

#### Scenario: la pantalla ofrece un selector propio y elegir una colección trae sus eventos

- **GIVEN** la pantalla montada sin colección activa y un `GET /collections` con dos colecciones
- **WHEN** el usuario elige una en el selector de la propia pantalla
- **THEN** se pide la bitácora de **esa** colección
- _Verificación vitest:_ `test_drive_sync_log_renders_its_own_collection_selector_and_fetches_on_select` — **EXISTENTE**
  (mata al mutante que borra el selector y deja sólo la lectura del store: sin él no hay nada que
  clickear y el test no puede pasar)

#### Scenario: cambiar de colección vuelve a la primera página

- **GIVEN** la pantalla mostrando una página que no es la primera
- **WHEN** el usuario cambia de colección
- **THEN** la petición siguiente va **sin cursor**
- _Verificación vitest:_ `test_drive_sync_log_resets_the_cursor_stack_when_the_collection_changes` — **EXISTENTE**

### Requirement: ningun-control-de-la-bitacora-dispara-una-peticion-sin-coleccion

El control de refresco **MUST NOT** disparar una petición cuando no hay colección activa, y el
`enabled` del hook **MUST NOT** considerarse la guarda.

> **Medido en el árbol, no razonado.** `useDriveSyncEvents` declara `enabled: !!args.collectionId`,
> así que la guarda existe; pero el botón hace `onClick={() => void query.refetch()}`, y un
> `refetch()` manual de TanStack Query **corre igual con `enabled` en falso**. El resultado
> observado en dev es `GET /collections/null/drive-sync-events` → 403 → "No se pudo leer la
> bitácora", o sea la pantalla mandando a buscar un problema de permisos que no existe.

La guarda MUST vivir **en el control**: el control MUST estar deshabilitado, o su handler MUST
retornar sin llamar al servidor, cuando no hay colección. Esto **MUST NOT** debilitar
`la-frescura-es-por-polling-o-boton-nunca-por-navegacion-ni-onSuccess`: con colección elegida, el
botón sigue siendo obligatorio y sigue refetcheando.

#### Scenario: sin colección, el botón Actualizar no llega al servidor

- **GIVEN** la pantalla montada sin colección activa y el cliente HTTP observado
- **WHEN** se intenta actualizar con el control de refresco
- **THEN** no se emite ninguna petición
- **AND** no aparece el mensaje de error de lectura de la bitácora
- _Verificación vitest:_ `test_drive_sync_log_refresh_never_requests_without_a_collection` — **EXISTENTE**
  (mata al mutante que restituye `onClick={() => void query.refetch()}` sin guarda; con la guarda
  puesta sólo en `enabled` el test queda **rojo**, que es exactamente la mutación que hay que matar)

#### Scenario: con colección, el botón sigue refrescando

- **GIVEN** la pantalla con una colección activa
- **WHEN** se hace click en "Actualizar"
- **THEN** se dispara una request nueva
- _Verificación vitest:_ `test_drive_sync_log_refresh_button_refetches` — **EXISTENTE**
  (control anti-regresión: la guarda nueva **MUST NOT** apagar el botón en el caso normal)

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

1. si la colección activa del store **no** tiene carpeta vinculada —la eligió en `/sources`—, la
   pantalla MUST decir que esa colección no tiene carpeta vinculada, y **MUST NOT** mostrar la tabla
   vacía ni el mensaje de "no hay eventos";
2. si **ninguna** colección del conjunto resuelto tiene carpeta vinculada, la pantalla MUST decirlo,
   y el selector MUST NOT quedar como un desplegable vacío sin explicación.

#### Scenario: el selector de la bitácora esconde las colecciones sin carpeta

- **GIVEN** un conjunto resuelto con dos colecciones, una con carpeta vinculada y otra sin
- **WHEN** se abre el selector de la bitácora
- **THEN** ofrece exactamente la colección vinculada
- **AND** el mismo conjunto en `/sources` sigue ofreciendo las dos
- _Verificación vitest:_ `test_drive_sync_log_selector_offers_only_collections_with_a_linked_folder`
  (la mitad de la bitácora, más el barrido que exige que el filtro no viva en el componente
  compartido)
- _Verificación vitest:_ `test_sources_selector_offers_collections_without_a_linked_drive_folder` y
  `test_sources_can_switch_to_a_collection_without_a_linked_drive_folder` (la mitad de `/sources`,
  por CONDUCTA: el barrido textual sólo exige que cuatro archivos no contengan cierta cadena, así
  que un filtrado equivalente escrito sin esa cadena literal lo pasa entero mientras `/sources`
  pierde colecciones legítimas. Verificado mutando `/sources` con un filtro que arma el nombre del
  campo en tiempo de ejecución: el barrido queda verde y estos dos se ponen rojos)

#### Scenario: una colección activa sin carpeta vinculada se explica, no se muestra vacía

- **GIVEN** el store con una colección activa que no tiene carpeta vinculada
- **WHEN** se renderiza la bitácora
- **THEN** dice que esa colección no tiene carpeta de Drive vinculada
- **AND** no afirma que no hay eventos
- _Verificación vitest:_ `test_drive_sync_log_explains_an_active_collection_without_a_linked_folder` — **EXISTENTE**

#### Scenario: sin ninguna colección vinculada la pantalla lo dice

- **GIVEN** un conjunto resuelto donde ninguna colección tiene carpeta vinculada
- **WHEN** se renderiza la bitácora
- **THEN** muestra un mensaje que lo explica, y no un desplegable vacío
- _Verificación vitest:_ `test_drive_sync_log_states_that_no_collection_has_a_linked_folder` — **EXISTENTE**

### Requirement: la-pantalla-sigue-cumpliendo-los-guards-transversales-con-los-controles-nuevos

Los controles que agrega este cambio MUST cumplir los mismos guards que ya norma
`la-pantalla-cumple-los-guards-transversales-del-frontend`, y uno MUST tratarse explícitamente:
`CollectionSelector` **es un `<select>`**, y el escaneo de `native-control-themed-background` es
**textual**, así que su clase `bg-*` MUST seguir siendo incondicional **en su propio tag**. Un
`bg-*` movido a una constante compartida o a una expresión condicional es invisible para el guard.

Siguen vigentes sin cambio: cero literales de color, cero tokens de modo claro, todo token nuevo
declarado, y la frontera dura de imports —`components/` y `app/` **MUST NOT** importar
`lib/api/client.ts`, **ni type-only**—.

#### Scenario: los controles nuevos no rompen ningún guard transversal

- **GIVEN** la pantalla con su selector de colección
- **WHEN** corren los guards de fondo de control nativo, colores hardcodeados, modo claro y ledger de tokens
- **THEN** los cuatro pasan
- _Verificación vitest:_ `test_every_native_form_control_resolves_to_an_explicit_themed_background`
  (`native-control-themed-background.test.ts`) — **EXISTENTE**, cubre el `<select>` nuevo sin cambios

#### Scenario: la pantalla sigue sin importar el cliente HTTP

- **GIVEN** los archivos de la pantalla y sus componentes después del cambio
- **WHEN** se enumeran sus imports, incluidos los `import type`
- **THEN** ninguno referencia `lib/api/client`
- _Verificación vitest:_ `test_drive_sync_log_screen_does_not_import_the_http_client` — **EXISTENTE**
