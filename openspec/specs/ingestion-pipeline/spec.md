# Spec: ingestion-pipeline

> **Producido al archivar.** Esta spec es el resultado del merge de los deltas de dos cambios,
> aplicados en este orden:
>
> ```
> bloque-3-api-ingesta  →  web-source-upload-and-delete
> ```
>
> `bloque-3-api-ingesta` aportó 3 requirements (`ADDED`). `web-source-upload-and-delete` aportó 1
> bloque `MODIFIED` sobre `pipeline-descarga-raw-parsea-chunk-persiste`. No hay bloques `REMOVED`.
>
> **AVISO DE DELTA DESTRUCTIVO** (regla `openspec/config.yaml:66` — "Advertir antes de mergear
> deltas destructivos"): ese bloque `MODIFIED` **no es la copia-completa-y-luego-editar** que la
> convención exige, sino una reescritura condensada. Aplicado literalmente habría borrado 2
> scenarios con sus tests nombrados y la plantilla concreta de la clave de storage. Por decisión
> explícita del usuario al archivar, ese contenido fue **restaurado** — ver la sección
> [RESTAURADO AL ARCHIVAR](#restaurado-al-archivar). Esta spec es, deliberadamente, **más completa
> que la suma literal de los deltas**.
>
> **Convención de encabezados:** una spec principal no es un delta, así que la distinción
> `ADDED` / `MODIFIED` deja de tener sentido una vez mergeado — todo requirement que sobrevive es
> simplemente un requirement. Los encabezados `## ADDED Requirements` / `## MODIFIED Requirements`
> de los deltas se colapsan por lo tanto en un único **`## Requirements`**; qué requirement llegó por
> un bloque `MODIFIED` queda registrado en el mapa de procedencia y en
> [RESTAURADO AL ARCHIVAR](#restaurado-al-archivar), no en el encabezado.
>
> **Modificado por `reintentar-fuentes-fallidas`** (carril Medio, archivado el 2026-11-17). **Agregó 1**: `reintento-de-fuente-fallida-con-lista-cerrada-de-codigos`. **Modificó 1**: `comando-de-reencolado-de-fuentes-fallidas` (solo son elegibles los códigos reintentables; el comando reusa el caso de uso).
> Delta de origen: `openspec/changes/archive/2026-11-17-reintentar-fuentes-fallidas/specs/ingestion-pipeline/spec.md`. Evidencia en `sdd/reintentar-fuentes-fallidas/archive-report` (Engram).
> Ajustes de archivado: las marcas "a crear" se reemplazaron por la ubicación del test, y el "hoy `_failure_code()` en `api/routers/sources.py`" del delta pasó a "hasta `reintentar-fuentes-fallidas`", porque el clasificador ya vive en `application/services/failure_codes.py`.

---

## Procedencia

| Cambio | Rol en la cadena | Trazabilidad | Aporte |
|---|---|---|---|
| `bloque-3-api-ingesta` | base | §What Changes §7; §Entregable central | 3 `ADDED` |
| `web-source-upload-and-delete` | 2.º | `design.md` — I-2, I-3, D8, D9, D10, fence interleaving table | 1 `MODIFIED` |
| | | **Total** | **3 requirements** |

### Mapa requirement → origen

| # | Requirement | Origen final | Resolución |
|---|---|---|---|
| 1 | `pipeline-descarga-raw-parsea-chunk-persiste` | `openspec/changes/bloque-3-api-ingesta/specs/ingestion-pipeline/spec.md:37` → `MODIFIED` por `openspec/changes/web-source-upload-and-delete/specs/ingestion-pipeline/spec.md:13` | delta = autoridad sobre lo que cambió; contenido omitido restaurado desde la base |
| 2 | `transcript-video-encolados-no-parseados` | `.../bloque-3-api-ingesta/specs/ingestion-pipeline/spec.md:82` | intacto (ningún cambio de agosto lo toca) |
| 3 | `source-marcada-como-fallida-sin-crash-worker` | `.../bloque-3-api-ingesta/specs/ingestion-pipeline/spec.md:105` | intacto (ningún cambio de agosto lo toca) |

### Metadatos heredados de `bloque-3-api-ingesta`

| Campo | Valor |
|-------|-------|
| Capability | `ingestion-pipeline` |
| Change | `bloque-3-api-ingesta` |
| Tarea roadmap | B3.7 |
| Trazabilidad proposal | §What Changes §7 "Ingestion worker: descarga → raw en S3/MinIO → parseo"; §Entregable central |
| Decisiones resueltas | `IngestDocumentUseCase.execute()` materializa el pipeline completo; depende SOLO de puertos (`StoragePort`, `QueuePort`); en B3 la rama embedding/search queda diferida (chunks se persisten SIN embedding); `transcript`/`video` se aceptan como fuentes pero NO se parsean (G7: Whisper diferido) |
| ADR relacionados | ADR-001 (hexagonal), AD-008 (cola Arq) |
| Archivos afectados | `apps/backend/src/mobeats_kb/application/use_cases/ingest_document.py` (implementar `pass`), `apps/backend/src/mobeats_kb/infrastructure/workers/ingestion_worker.py` (nuevo) |
| Depende de | B3.0 (gate), B3.4 (QueuePort/Arq), B3.5 (StoragePort/S3), B3.8 (parsers), B3.9 (chunking) |
| Habilita | B3.11/B3.12 (persistencia de chunks con RLS), B4 (embeddings sobre los chunks) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/integration/test_ingestion_pipeline.py -v --tb=short` con testcontainers Postgres+MinIO |

### Metadatos heredados de `web-source-upload-and-delete`

| Field | Value |
|---|---|
| Capability | `ingestion-pipeline` |
| Base spec | `openspec/changes/bloque-3-api-ingesta/specs/ingestion-pipeline/spec.md` |
| Change | `web-source-upload-and-delete` |
| Design ref | `design.md` — I-2, I-3, D8, D9, D10, fence interleaving table |
| Why affected | The worker's pipeline (`IngestDocumentUseCase.execute`) gains delete-awareness (D8 fences) and a storage-key parity guard (D9/D10); this modifies the existing pipeline's behavior rather than adding a separate capability. |

---

## Nota de testing (Strict TDD) — heredada de `bloque-3-api-ingesta`

Esta capability tiene el test de integración más completo de B3. DEBE existir ANTES de implementar `execute()`. La secuencia:

1. `test_pdf_ingestion_produces_chunks_in_db` — FALLA porque `execute()` es `pass`.
2. Implementar el pipeline → el test pasa (GREEN).
3. `test_docx_ingestion_produces_chunks` — mismo ciclo.
4. `test_transcript_source_enqueued_not_parsed` — FALLA si el worker intenta parsear audio; pasa si lo encola sin parsear.

Los fixtures de archivos (PDF, DOCX, TXT de prueba) MUST vivir en `apps/backend/tests/fixtures/` y ser archivos reales (no mocks de texto).

Runner: `uv run pytest apps/backend/tests/integration/test_ingestion_pipeline.py -v --tb=short`

> **Reconciliado con el código (Fase 10):** (1) el worker real vive en `infrastructure/workers/ingest.py` (`run_ingest_source`), no `ingestion_worker.py`; el `_make_job_wrapper` de Fase 6 lo envuelve para el dead-letter. (2) El raw NO viene de `config.text` inline — el worker lo descarga de `StoragePort` por `storage_key` (design §4.3); los tests pre-pueblan MinIO. `ManualConfig` es `{filename, content_type}` (Fase 4). (3) Source completada → estado `completed` (no `ingested`, que no existe en el CHECK de la tabla). (4) `transcript`/`video` → estado `pending_transcription` (no `pending_parser`). (5) **Cierre de la deuda de Fase 6:** un error de storage/persistencia marca la Source `failed` en una txn independiente (sobrevive al rollback de la txn de datos), no la deja `queued`. **DEUDA documentada (no bloqueante):** el `chunks_count` del retorno del worker es 0 aunque persista N (telemetría — decidir exponer el count real o quitarlo); sin idempotencia ante retry post-commit (atenuado por txn única); `update_source_status` sin chequeo de `rowcount`; el raw queda huérfano en MinIO si el parser falla (purga futura, ADR-021).

---

## Requirements

### Requirement: pipeline-descarga-raw-parsea-chunk-persiste

`IngestDocumentUseCase.execute(source)` DEBE implementar el pipeline en este orden:

0. Antes de descargar el objeto raw, verificar si el source fue soft-deleteado; si lo fue, abortar de inmediato — sin escribir status y sin lanzar excepción (no se reintenta).
1. Descargar el contenido raw del source desde storage.
2. Guardar la copia canónica del raw en storage antes del parseo, usando la misma clave ya registrada en el `storage_key` del source.
3. Pasar los bytes raw al parser correspondiente (PDF/DOCX/TXT).
4. Pasar el texto parseado al servicio de chunking.
5. Inmediatamente antes de persistir los chunks, volver a verificar bajo row lock si el source fue soft-deleteado; si lo fue, abortar — sin escribir status y sin lanzar excepción.
6. Persistir los chunks resultantes e indexarlos.
7. Marcar el source como `completed`.

El use case DEBE depender solo de puertos, nunca directamente de `boto3`/`arq`/`aioboto3`/`pypdf`/`python-docx`. El objeto raw que el pipeline escribe en storage DEBE usar la misma clave ya registrada en el `storage_key` del source: un source NO DEBE terminar nunca con dos objetos raw distintos.

Esa clave canónica DEBE seguir la plantilla `mobeats-kb-raw/{org_id}/{source_id}/{filename}` — el `storage_key` del source registra exactamente esa clave, y el pipeline no deriva ninguna otra. **(Cláusula restaurada al archivar desde `openspec/changes/bloque-3-api-ingesta/specs/ingestion-pipeline/spec.md:41`; ver [RESTAURADO AL ARCHIVAR](#restaurado-al-archivar).)**

(Antes: el pipeline no tenía conciencia del borrado — un delete commiteado mientras un job estaba en vuelo dejaba chunks plenamente consultables y podía recrear un objeto raw ya purgado. Ver design.md I-3, D8, D9.)

#### Scenario: un source manual PDF/DOCX/TXT produce chunks con metadata correcta

- GIVEN un source con contenido real ya almacenado
- WHEN el worker ejecuta el pipeline
- THEN los chunks se persisten con `org_id`/`project_id`/`source_id` correctos, texto no vacío y todavía sin embedding

> **↓ RESTAURADO AL ARCHIVAR** — los 2 scenarios siguientes se re-adjuntan verbatim desde
> `openspec/changes/bloque-3-api-ingesta/specs/ingestion-pipeline/spec.md:58-64` y `:66-71`. El
> bloque `MODIFIED` de `web-source-upload-and-delete` los omitió sin reemplazo y sin declarar
> ninguna decisión que los invalide: los fixtures reales de PDF y DOCX siguen siendo criterio de
> aceptación vigente, y sus tests nombrados son el mapeo a caso de prueba que exige
> `openspec/config.yaml:47`.

#### Scenario: un PDF real (fixture) produce chunks no vacíos

- **GIVEN** una `Source` de tipo `manual` con fixture de PDF real (con texto extraíble)
- **WHEN** el worker ejecuta el pipeline
- **THEN** la DB tiene al menos 1 chunk con `text != ""`
- **AND** `chunk_index` de los chunks empieza en 0 y es consecutivo
- _Verificación pytest:_ `test_pdf_fixture_ingestion_produces_nonempty_chunks`

#### Scenario: un DOCX real (fixture) produce chunks no vacíos

- **GIVEN** una `Source` con fixture de DOCX real
- **WHEN** el pipeline corre
- **THEN** la DB tiene al menos 1 chunk con `text != ""`
- _Verificación pytest:_ `test_docx_fixture_ingestion_produces_chunks`

#### Scenario: el raw del documento se guarda antes del parseo, sin crear un segundo objeto

- GIVEN un source cuya clave canónica coincide con su `storage_key`
- WHEN el pipeline corre
- THEN la copia canónica del raw queda guardada antes de que el parser reciba los bytes, y el bucket contiene exactamente un objeto raw para ese source

#### Scenario: el objeto raw se descarga usando la propia storage_key del source

- GIVEN un source con `storage_key`
- WHEN el pipeline corre
- THEN el objeto descargado de storage es exactamente el que referencia esa clave, y no se crea ningún objeto separado para el mismo source

#### Scenario: un delete commiteado antes de la descarga aborta el pipeline sin efectos

- GIVEN un source cuyo delete ya commiteó
- WHEN el worker llega a la verificación previa a la descarga
- THEN el pipeline aborta antes de descargar el objeto raw; sin chunks, sin documentos en OpenSearch, sin escritura de status y sin lanzar excepción

#### Scenario: un delete commiteado entre la descarga y el lock de persistencia aborta sin escrituras

- GIVEN un delete que commitea después de que el worker descargó el objeto raw pero antes de que tome el lock previo a persistir
- WHEN el worker llega a la verificación previa a persistir
- THEN aborta antes de persistir chunks — sin chunks, sin documentos en OpenSearch, sin objeto raw duplicado y sin lanzar excepción

#### Scenario: un delete que llega mientras el worker ya tiene el lock espera y después limpia lo commiteado

- GIVEN un worker que ya pasó la verificación previa a persistir y está completando la transacción de ingesta
- WHEN se emite un delete para el mismo source
- THEN el delete procede solo después de que la transacción de ingesta commitea, y entonces soft-deletea exactamente esos chunks y purga el índice y el objeto raw — el source termina no consultable

---

### Requirement: transcript-video-encolados-no-parseados

Los sources de tipo `transcript` y `video` MUST ser aceptados por el pipeline (su config valida, su job se encola), pero el worker NO DEBE intentar parsearlos (Whisper está fuera de B3, decisión G7). El job DEBE quedar en un estado `pending_parser` o equivalente, sin crashear.

#### Scenario: source transcript se encola sin intentar parsear audio

- **GIVEN** una `Source` con `source_type = "transcript"` y config válido (`meeting_id`)
- **WHEN** el worker recibe el job
- **THEN** el worker NO llama ningún parser de audio/video
- **AND** la Source queda en estado `pending_parser` (o equivalente configurado para B4)
- **AND** no se produce ningún crash ni excepción no manejada
- _Verificación pytest:_ `test_transcript_source_not_parsed_in_b3` — assert que ningún parser de audio es invocado; assert no exception raised

#### Scenario: source video se encola sin intentar parsear video

- **GIVEN** una `Source` con `source_type = "video"` y config válido (`video_url`)
- **WHEN** el worker recibe el job
- **THEN** el worker NO llama ningún parser de video/audio
- **AND** no se produce crash
- _Verificación pytest:_ `test_video_source_not_parsed_in_b3`

---

### Requirement: source-marcada-como-fallida-sin-crash-worker

Si el parser falla (PDF corrupto, DOCX sin texto, etc.), el worker MUST marcar la `Source` como fallida (con el error registrado) y NO crashear el worker process (otros jobs deben seguir procesándose).

#### Scenario: PDF corrupto no crashea el worker

- **GIVEN** una `Source` con fixture de PDF corrupto (bytes inválidos)
- **WHEN** el worker ejecuta el pipeline
- **THEN** el worker NO lanza excepción no manejada
- **AND** la `Source` queda en estado `failed` con un mensaje de error
- **AND** el worker sigue disponible para procesar el siguiente job
- _Verificación pytest:_ `test_corrupt_pdf_marks_source_failed_no_worker_crash`

#### Scenario: texto vacío tras parseo marca la source como fallida

- **GIVEN** una `Source` con un PDF sin texto (imagen escaneada sin OCR)
- **WHEN** el pipeline parsea y obtiene texto vacío (`""`)
- **THEN** la `Source` se marca como `failed` con mensaje `"No text extracted from document"`
- **AND** no se crean chunks vacíos en la DB
- _Verificación pytest:_ `test_empty_text_after_parse_marks_source_failed`

---

---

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

---

### Requirement: saturacion-de-embeddings-reintenta-el-job-con-espera-creciente

Cuando el pipeline de ingesta falla con `EmbeddingThrottledError`, el worker MUST tratarlo en una
rama propia, evaluada ANTES de la rama genérica que produce `persistence_failed`:

- Si quedan intentos (`job_try < max_tries`): MUST escribir la fuente en `queued`, sin diagnóstico de
  fallo, en una transacción nueva e independiente, y MUST re-encolar el job con una espera creciente
  por intento: 120 s tras el 1.º, 300 s tras el 2.º, 600 s tras el 3.º. MUST NOT escribir `failed`
  ni dead-letter en un intento intermedio.
- En el último intento: MUST escribir `failed` con el diagnóstico prefijado `embedding_throttled: `
  y re-lanzar, de modo que el dead-letter existente lo registre.
- Si la fuente fue soft-deleteada, MUST NOT escribir estado ni re-encolar (mismo cerco que el paso 0
  de §pipeline-descarga-raw-parsea-chunk-persiste).

Como cada intento escribe estado, `updated_at` se renueva y el reconciliador de huérfanos (7200 s)
MUST NOT marcar `orphaned` a una fuente que está esperando su reintento.

#### Scenario: un intento intermedio re-encola con la espera de su intento

- **GIVEN** un pipeline que lanza `EmbeddingThrottledError`, con `job_try` en 1, 2 y 3 y `max_tries = 4`
- **WHEN** corre `run_ingest_source`
- **THEN** la fuente queda `queued` sin diagnóstico, y el job pide re-encolado con 120, 300 y 600 s respectivamente
- **AND** no se escribió `failed` ni dead-letter
- _Verificación pytest:_ `test_embedding_throttling_requeues_with_increasing_defer` (`tests/unit/test_run_ingest_source_throttling_retry.py`, parametrizado por intento)

#### Scenario: el último intento falla con su propio prefijo

- **GIVEN** el mismo pipeline con `job_try == max_tries`
- **WHEN** corre `run_ingest_source`
- **THEN** la fuente queda `failed` con diagnóstico que empieza con `embedding_throttled: `, nunca `persistence_failed`, y la excepción se re-lanza
- _Verificación pytest:_ `test_last_try_of_embedding_throttling_marks_failed_with_its_own_prefix`

#### Scenario: la rama genérica conserva su clase

- **GIVEN** un pipeline que falla después del parseo con una excepción que no es `EmbeddingThrottledError` (genérica, o un `EmbeddingAdapterError` de otra clase)
- **WHEN** corre `run_ingest_source`
- **THEN** la fuente se clasifica `persistence_failed`, como hoy, en un solo intento
- _Verificación pytest:_ `test_post_parse_failure_still_classifies_as_persistence_failed` (existente, `tests/unit/test_run_ingest_source_failure_classification.py:241`) y `test_non_throttling_embedding_error_still_classifies_as_persistence_failed` (mismo archivo)

#### Scenario: una fuente borrada no se re-encola

- **GIVEN** una fuente soft-deleteada y un pipeline que lanza `EmbeddingThrottledError` en un intento intermedio
- **WHEN** corre `run_ingest_source`
- **THEN** no se escribe estado y no se pide re-encolado
- _Verificación pytest:_ `test_embedding_throttling_does_not_requeue_a_deleted_source`

#### Scenario: el reintento termina con chunks completos y sin duplicados

- **GIVEN** Postgres real y un embedding que hace throttling en el 1.er intento y responde bien en el 2.º
- **WHEN** el job corre sus dos intentos
- **THEN** la fuente queda `completed` con un juego único de chunks, todos con embedding
- _Verificación pytest:_ `test_throttled_ingest_succeeds_on_retry_without_duplicate_chunks` (`tests/integration/test_ingestion_throttling_retry.py`)

---

### Requirement: comando-de-reencolado-de-fuentes-fallidas

MUST existir `python -m mobeats_kb.infrastructure.ops.reenqueue_failed_sources` que re-encola
fuentes `failed`, con `--org-id` obligatorio y uno de dos selectores: `--source-id` (repetible) o
`--collection-id` más `--failure-code` opcional; y `--dry-run`. Corre con el rol de la app
(NOBYPASSRLS), fijando el contexto de tenant por organización, como
`infrastructure/ops/reingest_letter_spaced_pdfs.py`. Solo una fuente `failed`, no borrada **y con un
código de fallo reintentable** es elegible (§reintento-de-fuente-fallida-con-lista-cerrada-de-codigos),
y la transición a `queued` MUST ser condicional a que siga `failed` al escribir. El job
MUST encolarse con el payload reconstruido desde la fila. Si el encolado falla, la fuente MUST volver
a `failed` con su diagnóstico previo y el comando MUST reportarlo. El comando MUST reutilizar el caso
de uso de reintento y su lista de reintentables, sin SQL ni clasificador propios. Con cualquier
selector, una fuente `failed` cuyo código no es reintentable MUST reportarse como no elegible y MUST
NOT encolarse.
(Previously: era elegible toda fuente `failed` no borrada, cualquiera fuese su código; el comando
tenía su propio SQL de transición y restauración e importaba `_failure_code` desde
`api/routers/sources.py`.)

#### Scenario: dry-run lista y no toca nada

- **GIVEN** fuentes `failed` y `completed` en una colección
- **WHEN** se corre con `--collection-id` y `--dry-run`
- **THEN** lista solo las `failed`, no escribe estado y no encola
- _Verificación pytest:_ `test_reenqueue_dry_run_lists_only_failed_and_writes_nothing` (`tests/integration/test_reenqueue_failed_sources.py`; los escenarios de este requirement viven ahí porque el predicado condicional de SQL solo se ejerce contra Postgres real)

#### Scenario: el filtro por código de fallo restringe la selección

- **GIVEN** fuentes `failed` con códigos `embedding_throttled` y `parse_failed`
- **WHEN** se corre con `--failure-code embedding_throttled`
- **THEN** solo se re-encolan las de ese código, en `queued`, con payload igual al de su alta
- _Verificación pytest:_ `test_reenqueue_filters_by_failure_code_and_rebuilds_payload`

#### Scenario: una fuente no fallida no se re-encola

- **GIVEN** `--source-id` de una fuente `completed`, y otra que pasa a `processing` entre la lectura y la escritura
- **WHEN** se corre el comando
- **THEN** ninguna de las dos se encola y el comando las reporta como no elegibles
- _Verificación pytest:_ `test_reenqueue_skips_sources_that_are_not_failed_at_write_time`

#### Scenario: un encolado fallido no deja la fuente en cola

- **GIVEN** una fuente `failed` y una cola que rechaza el encolado
- **WHEN** se corre el comando
- **THEN** la fuente vuelve a `failed` con su diagnóstico previo y el comando sale con error
- _Verificación pytest:_ `test_reenqueue_restores_failed_when_enqueue_fails`

#### Scenario: un código no reintentable se reporta como no elegible

- **GIVEN** `--source-id` de una fuente `failed` con código `drive_fetch_failed`, y por separado `--collection-id` sobre una colección con una fuente `parse_failed` y otra `orphaned`
- **WHEN** se corre el comando
- **THEN** la `drive_fetch_failed` y la `parse_failed` se reportan como no elegibles y siguen `failed` con su diagnóstico; solo la `orphaned` se re-encola
- _Verificación pytest:_ `test_reenqueue_reports_a_non_retryable_failure_code_as_not_eligible` (`tests/integration/test_reenqueue_failed_sources.py`)

### Requirement: reintento-de-fuente-fallida-con-lista-cerrada-de-codigos

El reintento de una fuente `failed` MUST vivir en la capa de aplicación como **un** caso de uso,
usado tanto por `POST /collections/{collection_id}/sources/{source_id}/retry`
(`api-endpoints §post-retry-reencola-una-fuente-fallida-reintentable`) como por el comando de
operación (§comando-de-reencolado-de-fuentes-fallidas). La capa de aplicación MUST NOT importar
infraestructura ni la capa `api` (contratos de `lint-imports`).

El clasificador de códigos de fallo (hasta `reintentar-fuentes-fallidas`, `_failure_code()` en `api/routers/sources.py`) y la lista de
códigos reintentables MUST vivir en `application/services/`; ni el router ni el comando de operación
MUST definir su propia copia, y el comando MUST NOT importar desde `api/` el router, sus schemas ni
el clasificador. La única excepción es `get_settings` de `api/settings.py`, que es la fuente de
configuración que usa toda la capa `infrastructure/` (17 importadores al 2026-11-17).

**Lista cerrada de reintentables**, propiedad del backend: `embedding_throttled`, `orphaned`,
`persistence_failed`, `enqueue_failed`, `storage_failed`, `timeout_failed`. **Todo otro código del
conjunto cerrado** (`sources-management §failed-source-shows-reason-and-correlation-id`) MUST ser no
reintentable: `parse_failed` y `no_text_extracted` (deterministas), `drive_fetch_failed`,
`drive_too_large` (fallos del motor de Drive: objeto crudo ausente o desactualizado),
`invalid_job_payload` y `unknown`. Un código nuevo del conjunto MUST entrar como no reintentable
hasta que un cambio lo agregue a la lista.

El reintento MUST:

1. Pasar la fuente de `failed` a `queued` **condicionado** a que siga `failed`, no borrada y en la
   colección pedida al momento de escribir, quitando su diagnóstico; y obtener en la misma operación
   el diagnóstico previo y los datos para reconstruir el payload de ingesta.
2. Confirmar esa transición en su propia transacción **antes** de encolar.
3. Encolar el job con el payload reconstruido desde la fila, igual al de su alta.
4. Si el encolado falla, devolver la fuente a `failed` con su diagnóstico **previo** y reportar el
   fallo al llamante.
5. Rechazar sin encolar —y sin dejar la fuente en `queued`— una fuente cuyo código no sea
   reintentable.

#### Scenario: la lista de reintentables es exactamente la cerrada y particiona el conjunto

- **GIVEN** el conjunto cerrado de códigos de fallo
- **WHEN** se lee la lista de reintentables
- **THEN** es exactamente `{embedding_throttled, orphaned, persistence_failed, enqueue_failed, storage_failed, timeout_failed}`, y todo otro código del conjunto, `unknown` incluido, es no reintentable
- _Verificación pytest:_ `test_retryable_failure_codes_are_exactly_the_closed_allowlist` (`tests/unit/test_retry_failed_source_use_case.py`)

#### Scenario: la transición se confirma antes de encolar

- **GIVEN** un repositorio y una cola dobles que registran el orden de las llamadas
- **WHEN** el caso de uso reintenta una fuente reintentable
- **THEN** la transición condicional se confirma antes de la llamada de encolado
- _Verificación pytest:_ `test_retry_use_case_commits_the_flip_before_enqueueing` (`tests/unit/test_retry_failed_source_use_case.py`)

#### Scenario: un código no reintentable se rechaza sin encolar

- **GIVEN** una fuente `failed` con código `drive_fetch_failed`
- **WHEN** el caso de uso la reintenta
- **THEN** la rechaza como no reintentable, no llama a la cola y la fuente sigue `failed` con el mismo diagnóstico
- _Verificación pytest:_ `test_retry_use_case_refuses_a_non_retryable_code_without_enqueueing` (`tests/unit/test_retry_failed_source_use_case.py`)

#### Scenario: un encolado fallido restaura el diagnóstico previo

- **GIVEN** una fuente reintentable y una cola que lanza al encolar
- **WHEN** el caso de uso la reintenta
- **THEN** se restaura `failed` con el diagnóstico previo y el llamante recibe el fallo de encolado
- _Verificación pytest:_ `test_retry_use_case_restores_the_previous_diagnostic_when_enqueue_fails` (`tests/unit/test_retry_failed_source_use_case.py`)

#### Scenario: la transición condicional solo toca una fuente fallida viva de esa colección

- **GIVEN** Postgres real con una fuente `failed`, una `completed`, una `failed` soft-deleteada y una `failed` de otra colección
- **WHEN** se pide la transición para cada una con la colección de la primera
- **THEN** solo la primera pasa a `queued` sin diagnóstico, se devuelve su diagnóstico previo, y las otras tres quedan intactas
- _Verificación pytest:_ `test_conditional_requeue_flips_only_a_live_failed_source_of_that_collection` (`tests/integration/test_source_repository_retry.py`)

#### Scenario: el clasificador vive en la capa de aplicación

- **GIVEN** el árbol después del cambio
- **WHEN** corren los contratos de `lint-imports` y se busca `_failure_code` bajo `infrastructure/ops/`
- **THEN** los contratos pasan y el único import del comando desde `api/` es `get_settings`
- _Verificación pytest:_ `test_failure_code_classifies_the_closed_set` — **EXISTENTE, cambia**: importa el clasificador desde `application/services/` (`tests/unit/test_list_sources_endpoint.py`)
- _Y verificación:_ `lint-imports` en la fase de gates, sin test propio

## RESTAURADO AL ARCHIVAR

El bloque `MODIFIED` de `web-source-upload-and-delete`
(`openspec/changes/web-source-upload-and-delete/specs/ingestion-pipeline/spec.md:12-65`) es una
reescritura condensada, no la copia-completa-y-luego-editar que la convención exige. Se tomó su
texto como **autoridad sobre lo que cambió** y se re-adjuntó lo que simplemente omitió. Nada de lo
restaurado contradice al cambio de agosto.

| # | Restaurado | Origen (`file:line`) | Por qué |
|---|---|---|---|
| 1 | Scenario *"un PDF real (fixture) produce chunks no vacíos"* + su `_Verificación pytest:_ test_pdf_fixture_ingestion_produces_nonempty_chunks` | `openspec/changes/bloque-3-api-ingesta/specs/ingestion-pipeline/spec.md:58-64` | Omitido sin reemplazo. El fixture real de PDF sigue siendo criterio de aceptación; su test nombrado es el mapeo a caso de prueba de `openspec/config.yaml:47`. |
| 2 | Scenario *"un DOCX real (fixture) produce chunks no vacíos"* + su `_Verificación pytest:_ test_docx_fixture_ingestion_produces_chunks` | `.../bloque-3-api-ingesta/specs/ingestion-pipeline/spec.md:66-71` | Igual que el anterior, para DOCX. |
| 3 | Cláusula normativa con la plantilla concreta de la clave: `mobeats-kb-raw/{org_id}/{source_id}/{filename}` | `.../bloque-3-api-ingesta/specs/ingestion-pipeline/spec.md:41` | El delta la reemplazó por *"la misma clave ya registrada en el `storage_key` del source"* (`.../web-source-upload-and-delete/specs/ingestion-pipeline/spec.md:19` y `:26`), pero **`storage_key` no está definido normativamente en ningún bloque `### Requirement:` del repositorio** — su única otra aparición es la nota de reconciliación en prosa de `.../bloque-3-api-ingesta/specs/ingestion-pipeline/spec.md:31`. Se conservan **ambas**: la referencia a `storage_key` del delta **y** la plantilla concreta, para que el requirement no dependa de un campo sin definir. |

### Cambios legítimos del delta — conservados, NO revertidos

- **`ingested` → `completed`.** La base decía *"Marca la `Source` como `ingested` (o estado
  equivalente)"* (`.../bloque-3-api-ingesta/specs/ingestion-pipeline/spec.md:45`); el delta fija
  `completed` (`.../web-source-upload-and-delete/specs/ingestion-pipeline/spec.md:24`). Es
  legítimo y estaba **pre-documentado** en la nota de reconciliación de la propia base
  (`:31`, punto 3: *"Source completada → estado `completed` (no `ingested`, que no existe en el
  CHECK de la tabla)"*). Se conserva `completed`; se registra el renombre.
- **Los pasos 0 y 5 (fences de borrado) y los 3 scenarios de delete concurrente** son el aporte
  real del cambio de agosto y se conservan verbatim.
- **El scenario base *"un PDF manual produce chunks en DB con metadata correcta"***
  (`.../bloque-3-api-ingesta/specs/ingestion-pipeline/spec.md:49-56`) **no se restauró**: su GIVEN
  usa `config = {"type": "manual", "text": "<texto de 1000 tokens>"}`, que la nota de
  reconciliación de la base ya invalidó (`:31`, punto 2: *"El raw NO viene de `config.text`
  inline"*). El scenario del delta *"un source manual PDF/DOCX/TXT produce chunks con metadata
  correcta"* es su reemplazo legítimo.
- **El scenario base *"el raw del documento se guarda en MinIO antes del parseo"***
  (`:73-78`) **no se restauró**: el scenario del delta *"el raw del documento se guarda antes del
  parseo, sin crear un segundo objeto"* lo supersede y además agrega la aserción de objeto único.

---

## Observaciones registradas al archivar

> **1. Dos tests nombrados de la base quedaron sin re-adjuntar (registrado, no corregido).**
>
> Los scenarios base que el delta **reemplazó legítimamente** llevaban tests nombrados que el
> reemplazo no arrastra: `test_manual_source_ingestion_produces_chunks_with_metadata`
> (`.../bloque-3-api-ingesta/specs/ingestion-pipeline/spec.md:56`) y
> `test_raw_saved_to_minio_before_chunks_persisted` (`:78`). No se re-adjuntaron porque los
> scenarios del delta amplían el alcance de ambos (bytes desde storage en el primero; objeto raw
> único en el segundo) y **no se inventan ni se re-mapean nombres de test al archivar**. El
> requirement sigue cumpliendo `openspec/config.yaml:47` mediante los 2 scenarios restaurados que
> sí llevan `_Verificación pytest:_`.

> **2. `storage_key` sigue sin requirement propio en todo el repositorio.**
>
> Ni esta capability ni ninguna otra define normativamente el campo `storage_key` en un bloque
> `### Requirement:`. Quien lo escribe es el endpoint de upload
> (`openspec/specs/api-endpoints/spec.md`, requirement `multipart-upload-manual-source`) y quien
> lo sanitiza es `uploaded-filename-sanitization`, que obliga a que el nombre saneado —nunca el
> nombre crudo del navegador— sea el embebido en la clave del objeto. Esa es la lectura correcta
> del `{filename}` de la plantilla restaurada. Se registra el hueco; **no se inventa el requirement
> faltante**.

> **3. Nombres de test divergentes dentro de la propia base.**
>
> La "Nota de testing" heredada nombra `test_pdf_ingestion_produces_chunks_in_db` y
> `test_docx_ingestion_produces_chunks`, mientras que los scenarios restaurados nombran
> `test_pdf_fixture_ingestion_produces_nonempty_chunks` y `test_docx_fixture_ingestion_produces_chunks`.
> La divergencia ya existía en `bloque-3-api-ingesta`; se preserva verbatim y **no se reconcilia al
> archivar**.

> **4. Estilo de verificación de tests entre cadenas.**
>
> Los requirements de `bloque-3-api-ingesta` mapean cada scenario a un test nombrado con líneas
> `_Verificación pytest:_`. Los 6 scenarios del delta de agosto usan Given/When/Then sin nombrar el
> test. Se preserva tal como fue redactado — **no se inventan nombres de test al archivar**.
>
> Recuento verificado: la base tiene **8** líneas `_Verificación pytest:_`; el delta tiene **0**.
> Este merge contiene **6**: las 4 de los 2 requirements intactos, más **2 re-adjuntadas**. Las 2
> que no se trasladaron son las de los scenarios base que el delta reemplazó legítimamente
> (`test_manual_source_ingestion_produces_chunks_with_metadata`,
> `test_raw_saved_to_minio_before_chunks_persisted`), documentadas en la observación 1 de arriba.
> Ninguna otra se perdió y ninguna se inventó.

### Requirement: el-exito-de-la-ingesta-encola-la-extraccion-de-clientes-best-effort

Cuando `ingest_source` termina con éxito (la fuente quedó `completed` y la transacción de ingesta
commiteó), el worker MUST encolar el job `extract_source_clients` con `org_id` y `source_id`, salvo
que `CLIENT_EXTRACTION_ENABLED` esté apagado. El encolado MUST ocurrir **después** del commit y del
log de éxito, y cualquier excepción al encolar MUST capturarse, registrarse como WARNING y **no**
propagarse: el resultado de la ingesta MUST seguir siendo éxito. Una ingesta que falla, que aborta por
borrado o que queda `pending_parser` MUST NOT encolar la extracción.

#### Scenario: una falla al encolar no hace fallar la ingesta

- **GIVEN** una ingesta exitosa y un `ctx["redis"]` falso cuyo encolado lanza excepción
- **WHEN** termina `ingest_source`
- **THEN** el job reporta éxito, la fuente queda `completed` y hay un WARNING
- _Verificación pytest (unit):_ `test_ingest_success_survives_a_failing_extraction_enqueue`

#### Scenario: una ingesta exitosa encola exactamente una extracción

- **GIVEN** una ingesta exitosa con el switch encendido
- **WHEN** termina `ingest_source`
- **THEN** se encoló exactamente un `extract_source_clients` con ese `org_id` y `source_id`
- _Verificación pytest (unit):_ `test_ingest_success_enqueues_one_client_extraction`

#### Scenario: una ingesta fallida o abortada no encola

- **GIVEN** una ingesta que termina `failed`, y otra que aborta porque la fuente fue borrada
- **WHEN** terminan
- **THEN** ninguna encoló `extract_source_clients`
- _Verificación pytest (unit):_ `test_failed_or_aborted_ingest_does_not_enqueue_extraction`

#### Scenario: con el switch apagado no se encola

- **GIVEN** `CLIENT_EXTRACTION_ENABLED=false` y una ingesta exitosa
- **WHEN** termina `ingest_source`
- **THEN** no se encoló nada
- _Verificación pytest (unit):_ `test_ingest_does_not_enqueue_extraction_when_disabled`
