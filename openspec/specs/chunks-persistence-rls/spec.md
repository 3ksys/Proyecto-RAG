# Spec: chunks-persistence-rls

> **Capability:** `chunks-persistence-rls`
> **Origen:** `openspec/changes/bloque-3-api-ingesta/specs/chunks-persistence-rls/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-3-api-ingesta`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)

| Campo | Valor |
|-------|-------|
| Capability | `chunks-persistence-rls` |
| Change | `bloque-3-api-ingesta` |
| Tarea roadmap | B3.11 + B3.12 |
| Trazabilidad proposal | §What Changes §11 "Persistencia de chunks en Postgres + RLS por org/project" + §12 "Tests de integración: PDF → chunks en DB con metadata + RLS"; §Riesgos R3 (RLS de chunks/sources mal configurada) |
| Decisiones resueltas | Tablas `sources` y `chunks` con `org_id`/`project_id` como `uuid NOT NULL FK`; `ENABLE ROW LEVEL SECURITY` + `FORCE ROW LEVEL SECURITY`; políticas `tenant_isolation_sources` y `tenant_isolation_chunks` por `org_id` (patrón B2: `NULLIF(current_setting('app.current_org_id', true), '')::uuid`); grants DML al rol `mobeats_app` (sin `BYPASSRLS`); tabla `chunks` SIN columna de embedding poblada (B4); depende del gate B3.0 |
| ADR relacionados | ADR-002 (defensa en profundidad), ADR-011 (CNPG), B2 (patrón RLS endurecido) |
| Archivos afectados | `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/versions/<rev>_create_sources_chunks.py` (nuevo) |
| Depende de | B3.0 (GATE — GUC cableado en runtime), B2 (patrón RLS ya validado) |
| Habilita | B3.7 (ingestion pipeline persiste chunks), B3.12 (test E2E PDF → chunks + RLS), B4 (embeddings sobre los chunks) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/integration/test_chunks_persistence_rls.py -v --tb=short` con Postgres real (testcontainers) |

---

## Nota de testing (Strict TDD)

Esta capability REPLICA el patrón de test de `rls-multitenancy` de B2, ahora sobre las tablas nuevas `sources` y `chunks`. Los tests de integración DEBEN:
- Usar Postgres real con RLS activo (testcontainer o CNPG local).
- Conectar con el rol `mobeats_app` (sin BYPASSRLS).
- Verificar aislamiento cross-tenant sobre `sources` y `chunks`.

Los tests DEBEN existir y fallar (RED) antes de la migración Alembic; la migración los hace pasar (GREEN). El test `test_sources_rls_isolates_orgs` FALLA si la migración no existe aún.

Runner: `uv run pytest apps/backend/tests/integration/test_chunks_persistence_rls.py -v --tb=short`

---

## Requirements

### Requirement: migracion-tablas-sources-chunks

MUST existir una migración Alembic que crea las tablas `sources` y `chunks` con el schema que mapea las entidades del dominio `Source` y `Chunk`. Las columnas `org_id` y `project_id` MUST ser `uuid NOT NULL` con FK **compuesta** `(project_id, org_id) REFERENCES projects(id, org_id)` (cierre de integridad cross-tenant R3, patrón B2). La tabla `chunks` NO tiene columna `embedding` en B3 (decisión design §8): B4 la agrega como `vector(1024)` + índice (ivfflat/hnsw) sin re-crear la tabla. Las columnas `version`/`deleted_at` ya existen desde esta migración (re-ingesta, ADR-021).

> **Reconciliado con design §8 (Fase 9):** el código sigue el design (sin columna `embedding`, dimensión `vector(1024)` cuando B4 la agregue — NO `1536`; FKs compuestas; columnas `source_url`/`status`/`version`/`deleted_at`). El planning original de esta spec pedía `embedding vector(1536) NULL` y un subset de columnas — alineado al design, que es la fuente de verdad.

#### Scenario: tablas sources y chunks existen tras la migración

- **GIVEN** `alembic upgrade head` aplicado
- **WHEN** se consulta el catálogo
- **THEN** `SELECT tablename FROM pg_tables WHERE tablename IN ('sources', 'chunks')` retorna 2 filas
- _Verificación pytest:_ `test_sources_and_chunks_tables_exist_after_migration`

#### Scenario: schema de sources mapea la entidad Source del dominio

- **GIVEN** la tabla `sources` creada
- **WHEN** se inspecciona su DDL
- **THEN** tiene columnas: `id UUID PRIMARY KEY`, `org_id UUID NOT NULL REFERENCES orgs(id)`, `project_id UUID NOT NULL`, `name TEXT NOT NULL`, `source_type TEXT NOT NULL CHECK (5 tipos)`, `config JSONB NOT NULL DEFAULT '{}'`, `source_url TEXT`, `status TEXT NOT NULL DEFAULT 'queued' CHECK (5 estados)`, `version INTEGER NOT NULL DEFAULT 1`, `created_at TIMESTAMPTZ NOT NULL DEFAULT now()`, `deleted_at TIMESTAMPTZ`, `UNIQUE (id, org_id)`, `FOREIGN KEY (project_id, org_id) REFERENCES projects(id, org_id)`
- _Verificación pytest:_ `test_sources_table_schema_matches_domain_entity`

#### Scenario: schema de chunks mapea la entidad Chunk del dominio

- **GIVEN** la tabla `chunks` creada
- **WHEN** se inspecciona su DDL
- **THEN** tiene columnas: `id UUID PRIMARY KEY`, `org_id UUID NOT NULL REFERENCES orgs(id)`, `project_id UUID NOT NULL`, `source_id UUID NOT NULL`, `text TEXT NOT NULL`, `source_type TEXT NOT NULL`, `source_url TEXT NOT NULL DEFAULT ''`, `chunk_index INTEGER NOT NULL`, `language TEXT NOT NULL DEFAULT 'en'`, `version INTEGER NOT NULL DEFAULT 1`, `created_at TIMESTAMPTZ NOT NULL DEFAULT now()`, `deleted_at TIMESTAMPTZ` — **SIN columna `embedding` en B3** (B4 la agrega como `vector(1024)`); FKs compuestas `(project_id, org_id)` y `(source_id, org_id)`; índice parcial `ix_chunks_source_active ON chunks(source_id) WHERE deleted_at IS NULL`
- _Verificación pytest:_ `test_chunks_table_schema_matches_domain_entity`

---

### Requirement: rls-habilitado-en-sources-y-chunks

MUST habilitarse `ENABLE ROW LEVEL SECURITY` y `FORCE ROW LEVEL SECURITY` en las tablas `sources` y `chunks`. MUST existir políticas que filtren por `org_id` usando el GUC `app.current_org_id` con el patrón endurecido de B2. El rol `mobeats_app` MUST tener grants DML (SELECT, INSERT, UPDATE, DELETE) sin `BYPASSRLS`.

#### Scenario: RLS está habilitado y forzado en sources y chunks

- **GIVEN** la migración aplicada
- **WHEN** se consulta `pg_tables`
- **THEN** `SELECT tablename, rowsecurity FROM pg_tables WHERE tablename IN ('sources', 'chunks')` muestra `rowsecurity = t` para ambas
- _Verificación pytest:_ `test_rls_enabled_on_sources_and_chunks`

#### Scenario: política RLS de sources usa NULLIF(...)::uuid (patrón B2)

- **GIVEN** la tabla `sources` con RLS activo
- **WHEN** se consulta `pg_policies`
- **THEN** existe una política `tenant_isolation_sources` cuya expresión `using` contiene `NULLIF(current_setting('app.current_org_id', true), '')::uuid`
- _Verificación pytest:_ `test_sources_rls_policy_uses_b2_pattern`

#### Scenario: política RLS de chunks usa el mismo patrón endurecido

- **GIVEN** la tabla `chunks` con RLS activo
- **WHEN** se consulta `pg_policies`
- **THEN** existe una política `tenant_isolation_chunks` con la expresión `NULLIF(current_setting('app.current_org_id', true), '')::uuid`
- _Verificación pytest:_ `test_chunks_rls_policy_uses_b2_pattern`

---

### Requirement: aislamiento-cross-tenant-sources-chunks

El comportamiento crítico de RLS sobre las tablas nuevas: un usuario de `org-A` MUST NOT ver fuentes ni chunks de `org-B`.

#### Scenario: query de sources con org-A no retorna sources de org-B

- **GIVEN** 2 sources en `org-A` y 2 sources en `org-B` en la tabla `sources`
- **AND** conexión con rol `mobeats_app` y GUC `app.current_org_id = <uuid-org-A>`
- **WHEN** `SELECT count(*) FROM sources`
- **THEN** retorna `2` (solo las de org-A)
- _Verificación pytest:_ `test_sources_rls_isolates_orgs`

#### Scenario: query de chunks con org-A no retorna chunks de org-B

- **GIVEN** chunks de `org-A` y chunks de `org-B` en la tabla `chunks`
- **AND** GUC seteado a `org-A`
- **WHEN** `SELECT count(*) FROM chunks`
- **THEN** retorna solo el conteo de chunks de org-A
- _Verificación pytest:_ `test_chunks_rls_isolates_orgs`

#### Scenario: sin GUC seteado, SELECT sources retorna 0 filas

- **GIVEN** sources de dos orgs en la tabla
- **AND** conexión con `mobeats_app` SIN SET `app.current_org_id`
- **WHEN** `SELECT * FROM sources`
- **THEN** retorna 0 filas
- _Verificación pytest:_ `test_sources_without_guc_returns_zero_rows`

#### Scenario: sin GUC seteado, SELECT chunks retorna 0 filas

- **GIVEN** chunks de dos orgs en la tabla
- **AND** conexión sin GUC
- **WHEN** `SELECT * FROM chunks`
- **THEN** retorna 0 filas
- _Verificación pytest:_ `test_chunks_without_guc_returns_zero_rows`

---

### Requirement: test-e2e-pdf-chunks-rls-via-http

El test de integración E2E que cierra B3.12: `POST /collections/{id}/sources` con JWT real, fixture PDF, testcontainers Postgres+MinIO → chunks en DB con metadata + RLS verificado.
(Previously: `POST /projects/{id}/sources`; la columna `chunks.project_id` ya se renombró a
`collection_id` en la mitad de base de datos de ADR-040 — esta actualización solo corrige la ruta
HTTP y la ilustración del GIVEN, no repite ese trabajo de schema.)

#### Scenario: POST /sources con PDF produce chunks en DB con metadata correcta

- **GIVEN** JWT válido de `org-A` con rol `analyst` en `proj-1`
- **AND** body `POST /collections/proj-1/sources` con `source_type="manual"` y `config={"text": "<texto de 1500 tokens>"}` (o archivo PDF via multipart)
- **WHEN** el endpoint acepta, el job corre sincrónicamente en el test (o vía await del worker)
- **THEN** la tabla `chunks` contiene chunks con `org_id = <uuid-org-A>`, `collection_id = <uuid-proj-1>`, `chunk_index` consecutivo desde 0 (sin columna `embedding` en B3 — B4 la agrega)
- _Verificación pytest:_ `test_e2e_post_sources_pdf_produces_chunks_in_db`

#### Scenario: chunks de org-A no son visibles para org-B tras la ingesta

- **GIVEN** el escenario anterior completado (chunks de org-A en DB)
- **WHEN** se abre una sesión con GUC seteado a `org-B` y se ejecuta `SELECT * FROM chunks`
- **THEN** 0 filas retornadas (los chunks de org-A no son visibles para org-B)
- _Verificación pytest:_ `test_e2e_ingested_chunks_isolated_by_rls`
