# Delta for chunks-persistence-rls

## MODIFIED Requirements

### Requirement: test-e2e-pdf-chunks-rls-via-http

El test de integración E2E que cierra B3.12: `POST /collections/{id}/sources` con JWT real, fixture
PDF, testcontainers Postgres+MinIO → chunks en DB con metadata + RLS verificado.
(Previously: `POST /projects/{id}/sources`; la columna `chunks.project_id` ya se renombró a
`collection_id` en la mitad de base de datos de ADR-040 — este delta solo actualiza la ruta HTTP y
la ilustración del GIVEN, no repite ese trabajo de schema.)

#### Scenario: POST /sources con PDF produce chunks en DB con metadata correcta

- **GIVEN** JWT válido de `org-A` con el permiso nombrado de alta de fuentes en `col-1`
- **AND** body `POST /collections/col-1/sources` con `source_type="manual"` y
  `config={"text": "<texto de 1500 tokens>"}` (o archivo PDF via multipart)
- **WHEN** el endpoint acepta, el job corre sincrónicamente en el test
- **THEN** la tabla `chunks` contiene chunks con `org_id = <uuid-org-A>`,
  `collection_id = <uuid-col-1>`, `chunk_index` consecutivo desde 0
- _Verificación pytest:_ `test_e2e_post_sources_pdf_produces_chunks_in_db`

#### Scenario: chunks de org-A no son visibles para org-B tras la ingesta

(Sin cambio — no cita ruta ni columna de colección.)

- **GIVEN** el escenario anterior completado
- **WHEN** se abre una sesión con GUC seteado a `org-B` y se ejecuta `SELECT * FROM chunks`
- **THEN** 0 filas retornadas
- _Verificación pytest:_ `test_e2e_ingested_chunks_isolated_by_rls`
