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

Si la obtención falla, la fuente MUST marcarse como `failed` con la clasificación cerrada
correspondiente, y MUST NOT persistirse un objeto raw vacío ni chunks vacíos. Un fallo de credencial
MUST reportarse con una clase distinta a la de "archivo no encontrado".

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

#### Scenario: un fallo de obtención no deja raw ni chunks vacíos

- **GIVEN** una fuente de Drive cuyo contenido no puede obtenerse
- **WHEN** el worker ejecuta el pipeline
- **THEN** la fuente queda `failed` con una clase de fallo del conjunto cerrado
- **AND** no se escribió ningún objeto raw vacío ni se persistió ningún chunk
- _Verificación pytest:_ `test_ingest_pipeline_drive_fetch_failure_writes_no_empty_raw_or_chunks` — **a crear**

#### Scenario: un fallo de credencial se distingue de un archivo faltante

- **GIVEN** dos fuentes de Drive: una cuyo archivo no existe y otra cuya credencial falla
- **WHEN** el worker ejecuta el pipeline para ambas
- **THEN** sus clases de fallo son distintas
- _Verificación pytest:_ `test_ingest_pipeline_distinguishes_drive_credential_failure_from_missing_file` — **a crear**
