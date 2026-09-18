# Delta for ingestion-pipeline

Base: `openspec/specs/ingestion-pipeline/spec.md`. El comportamiento de abajo es **nuevo** y no
altera ninguna cláusula existente de `pipeline-descarga-raw-parsea-chunk-persiste`, así que va como
`ADDED` y no como `MODIFIED`: el pipeline sigue descargando el raw desde storage, y lo que se agrega
es **cómo llega ese raw a storage** cuando el origen es Drive.

Comprobado antes de escribir: `openspec/specs/ingestion-pipeline/spec.md` no contiene ninguna
mención normativa a `google_drive`, así que no hay MUST vivo que este delta invierta.

## ADDED Requirements

### Requirement: rama-real-de-descarga-para-google-drive

Una fuente cuyo origen es Drive MUST obtener su contenido a través del puerto de Drive
(`drive-connector`) y persistirlo en storage bajo la **misma clave canónica** que el resto del
pipeline usa (`storage_key` del source), antes de parsear. MUST NOT quedar el caso `google_drive`
como no-op silencioso: encolar una fuente de Drive sin descargarla MUST ser imposible.

Cualquiera sea el fallo, MUST NOT persistirse un objeto raw vacío, MUST NOT persistirse chunks
vacíos y MUST NOT encolarse un job de ingesta para un objeto que nunca se escribió (una fila
`queued` para siempre es indistinguible de una cola lenta).

**Qué estado deja cada fallo NO es uniforme, y la partición es por naturaleza del hecho, no por
conveniencia:**

- **Fallo terminal de ingesta** (un export rechazado, un MIME nativo sin mapeo): la fuente MUST
  quedar `failed` con un código del conjunto cerrado de fallos. Es genuinamente un problema de
  ingesta y no se resuelve solo.
- **404** (el archivo se fue de Drive): es un hecho de **sincronización**, no de ingesta. MUST
  escribirse en `drive_file_state.state` (`removed`, publicado `removed_in_drive`) y MUST NOT
  tocar `sources.status`.
- **403** (acceso perdido): igual que el 404 — `access_lost` en la máquina de estados, `sources.status`
  intacto.
- **Fallo de credencial o error transitorio**: la respuesta no es negativa, es **desconocida**. MUST
  NOT escribirse ningún estado: una rotación de clave que se registrara como fallo convertiría un
  problema nuestro en un veredicto sobre el documento del usuario. La fuente sigue `pending` y la
  corrida siguiente la retoma.

Un fallo de credencial MUST seguir siendo distinguible de "archivo no encontrado", y lo es **por el
estado resultante**, no sólo por un código.

> **Corregido en la tarea 5.5 (deviación D-G2 del clúster G, ratificada por el orquestador).** La
> versión previa exigía `failed` para **toda** falla de obtención. Para el 404 y el 403 eso
> contradice C2 —la decisión de NO meter hechos de sync en `sources.status`, que es lo que evitó una
> segunda migración— y es lo que el clúster G desvió a propósito y declaró en vez de absorber en
> silencio. El texto quedaba pidiendo lo contrario de lo que se embarcó: un MUST colgado, que es
> justamente lo que la fase 5 existe para cerrar.

El pipeline MUST seguir dependiendo sólo de puertos: la rama de Drive MUST NOT importar el cliente
de Google directamente.

#### Scenario: una fuente de Drive se descarga y se ingiere de punta a punta

- **GIVEN** una fuente de Drive con un archivo legible por la service account
- **WHEN** el worker ejecuta el pipeline
- **THEN** existe el objeto raw en storage bajo el `storage_key` del source
- **AND** se persisten chunks con texto no vacío y la fuente queda `completed`
- _Verificación pytest:_ `test_ingest_pipeline_downloads_and_ingests_a_google_drive_source` — **a crear**

#### Scenario: la rama de Drive no es un no-op

- **GIVEN** una fuente `google_drive` encolada
- **WHEN** el worker ejecuta el pipeline con un puerto de Drive que registra sus llamadas
- **THEN** el puerto fue invocado al menos una vez para obtener contenido
- _Verificación pytest:_ `test_ingest_pipeline_never_completes_a_google_drive_source_without_calling_drive` — **a crear**

#### Scenario: un fallo TERMINAL de obtención no deja raw ni chunks vacíos

- **GIVEN** una fuente de Drive cuyo export es rechazado por superar el techo
- **WHEN** el worker ejecuta el pipeline
- **THEN** la fuente queda `failed` con una clase de fallo del conjunto cerrado
- **AND** no se escribió ningún objeto raw vacío, no se persistió ningún chunk y no se encoló nada
- _Verificación pytest:_ `test_ingest_pipeline_drive_fetch_failure_writes_no_empty_raw_or_chunks`

#### Scenario: un fallo de credencial se distingue de un archivo faltante POR EL ESTADO

- **GIVEN** dos fuentes de Drive: una cuyo archivo devuelve 404 y otra cuya credencial falla
- **WHEN** el worker ejecuta el pipeline para ambas
- **THEN** la del 404 queda `removed` en `drive_file_state` y la de la credencial sigue `pending`
- **AND** ninguna de las dos escribe un raw vacío ni encola un job
- **AND** ninguna de las dos escribe `failed` en `sources.status` (C2)
- _Verificación pytest:_ `test_ingest_pipeline_distinguishes_drive_credential_failure_from_missing_file`

#### Scenario: un archivo ilegible no aborta el despacho de los demás

- **GIVEN** una unidad con un archivo que falla y otro que no
- **WHEN** corre el despacho
- **THEN** el sano se despacha igual
- _Verificación pytest:_ `test_a_drive_fetch_failure_does_not_abort_the_dispatch_of_the_other_files`
