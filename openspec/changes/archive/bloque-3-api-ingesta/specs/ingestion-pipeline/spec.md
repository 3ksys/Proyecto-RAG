# Spec: ingestion-pipeline (delta — bloque-3-api-ingesta)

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

---

## Nota de testing (Strict TDD)

Esta capability tiene el test de integración más completo de B3. DEBE existir ANTES de implementar `execute()`. La secuencia:

1. `test_pdf_ingestion_produces_chunks_in_db` — FALLA porque `execute()` es `pass`.
2. Implementar el pipeline → el test pasa (GREEN).
3. `test_docx_ingestion_produces_chunks` — mismo ciclo.
4. `test_transcript_source_enqueued_not_parsed` — FALLA si el worker intenta parsear audio; pasa si lo encola sin parsear.

Los fixtures de archivos (PDF, DOCX, TXT de prueba) MUST vivir en `apps/backend/tests/fixtures/` y ser archivos reales (no mocks de texto).

Runner: `uv run pytest apps/backend/tests/integration/test_ingestion_pipeline.py -v --tb=short`

> **Reconciliado con el código (Fase 10):** (1) el worker real vive en `infrastructure/workers/ingest.py` (`run_ingest_source`), no `ingestion_worker.py`; el `_make_job_wrapper` de Fase 6 lo envuelve para el dead-letter. (2) El raw NO viene de `config.text` inline — el worker lo descarga de `StoragePort` por `storage_key` (design §4.3); los tests pre-pueblan MinIO. `ManualConfig` es `{filename, content_type}` (Fase 4). (3) Source completada → estado `completed` (no `ingested`, que no existe en el CHECK de la tabla). (4) `transcript`/`video` → estado `pending_transcription` (no `pending_parser`). (5) **Cierre de la deuda de Fase 6:** un error de storage/persistencia marca la Source `failed` en una txn independiente (sobrevive al rollback de la txn de datos), no la deja `queued`. **DEUDA documentada (no bloqueante):** el `chunks_count` del retorno del worker es 0 aunque persista N (telemetría — decidir exponer el count real o quitarlo); sin idempotencia ante retry post-commit (atenuado por txn única); `update_source_status` sin chequeo de `rowcount`; el raw queda huérfano en MinIO si el parser falla (purga futura, ADR-021).

---

## ADDED Requirements

### Requirement: pipeline-descarga-raw-parsea-chunk-persiste

El `IngestDocumentUseCase.execute(source)` MUST implementar el pipeline completo en este orden:
1. Obtiene el contenido raw de la fuente (según `source.source_type`).
2. Persiste el raw en `StoragePort` bajo `mobeats-kb-raw/{org_id}/{source_id}/{filename}`.
3. Pasa el raw al parser correspondiente (PDF/DOCX/TXT).
4. Pasa el texto limpio al `ChunkingService`.
5. Persiste los chunks resultantes en la DB (con metadata completa, sin embedding).
6. Marca la `Source` como `ingested` (o estado equivalente).

El use case MUST depender SOLO de puertos — NUNCA de `boto3`, `arq`, `aioboto3`, `pypdf`, `python-docx` directamente.

#### Scenario: un PDF manual produce chunks en DB con metadata correcta

- **GIVEN** una `Source` con `source_type = "manual"`, `config = {"type": "manual", "text": "<texto de 1000 tokens>"}`, `org_id = <uuid-org-1>`, `project_id = <uuid-proj-1>`
- **WHEN** el worker ejecuta `IngestDocumentUseCase.execute(source)`
- **THEN** los chunks quedan en la tabla `chunks` de Postgres
- **AND** cada chunk tiene: `org_id = <uuid-org-1>`, `project_id = <uuid-proj-1>`, `source_id = source.id`, `chunk_index >= 0`, `language != ""`, `embedding IS NULL`
- **AND** el raw fue guardado en MinIO bajo `mobeats-kb-raw/{org_id}/{source_id}/`
- _Verificación pytest:_ `test_manual_source_ingestion_produces_chunks_with_metadata`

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

#### Scenario: el raw del documento se guarda en MinIO antes del parseo

- **GIVEN** un source válido con contenido
- **WHEN** el pipeline corre
- **THEN** el objeto existe en MinIO ANTES de que los chunks queden en DB (verificable por orden de operaciones en el pipeline)
- _Verificación pytest:_ `test_raw_saved_to_minio_before_chunks_persisted` — spy sobre el orden de llamadas a `StoragePort.put_object` y la inserción en DB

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
