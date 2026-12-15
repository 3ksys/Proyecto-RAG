# Spec: reingestion

> **Capability:** `reingestion`
> **Origen:** `openspec/changes/bloque-3-api-ingesta/specs/reingestion/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-3-api-ingesta`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing (Strict TDD)` (antes de los requirements)

| Campo | Valor |
|-------|-------|
| Capability | `reingestion` |
| Change | `bloque-3-api-ingesta` |
| Tarea roadmap | B3.10 (AD-007) |
| Trazabilidad proposal | §What Changes §10 "AD-007 — re-ingesta: versioning + soft-delete"; §Decisiones G2 (versioning con soft-delete: opción A confirmada) |
| Decisiones resueltas | G2 (opción A): re-ingestar una fuente NO borra los chunks viejos; los marca con `deleted_at` (timestamp) y crea la nueva tanda activa; queries de lectura SIEMPRE filtran `WHERE deleted_at IS NULL`; auditoría y rollback posibles; sin ventana de inconsistencia (a diferencia de replace); un job de purga futuro puede limpiar versiones viejas |
| ADR relacionados | AD-007 (re-ingesta: versioning + soft-delete), será formalizado como ADR en B3 |
| Archivos afectados | `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/versions/<rev>_add_softdelete_chunks.py` (o incluido en la migración de B3.11), `apps/backend/src/mobeats_kb/application/use_cases/ingest_document.py` (lógica de re-ingesta) |
| Depende de | B3.11 (tablas sources/chunks), B3.7 (ingestion pipeline) |
| Habilita | Auditoría de versiones de ingesta, rollback de fuentes, B4 (embeddings solo sobre chunks activos) |
| Modo testing | **Strict TDD — pytest** — `uv run pytest apps/backend/tests/integration/test_reingestion.py -v --tb=short` con Postgres real |

---

## Nota de testing (Strict TDD)

Los tests verifican el ciclo completo de re-ingesta: primera ingesta → segunda ingesta → assert que los chunks viejos tienen `deleted_at IS NOT NULL` y los nuevos tienen `deleted_at IS NULL`. Los tests DEBEN existir antes de implementar la lógica de re-ingesta.

Secuencia TDD:
1. `test_reingestion_soft_deletes_old_chunks` — FALLA porque la lógica de re-ingesta no existe.
2. Implementar lógica de versioning+soft-delete → pasa (GREEN).
3. `test_queries_filter_deleted_chunks` — FALLA si las queries no filtran `deleted_at IS NULL`.
4. Agregar el filtro a todas las queries de lectura → pasa (GREEN).

Runner: `uv run pytest apps/backend/tests/integration/test_reingestion.py -v --tb=short`

---

## Requirements

### Requirement: columnas-softdelete-en-chunks

MUST existir las columnas `deleted_at TIMESTAMPTZ NULL` (y opcionalmente `version INTEGER NOT NULL DEFAULT 1`) en la tabla `chunks`. Una fila con `deleted_at IS NULL` es activa; con `deleted_at IS NOT NULL` es archivada. La migración MUST ser aditiva (no destructiva).

#### Scenario: columna deleted_at existe en la tabla chunks

- **GIVEN** la migración aplicada (B3.11 + B3.10)
- **WHEN** se inspecciona el schema de `chunks`
- **THEN** tiene columna `deleted_at TIMESTAMPTZ NULL` (nullable, default NULL)
- _Verificación pytest:_ `test_chunks_table_has_deleted_at_column`

#### Scenario: chunks nuevos tienen deleted_at = NULL por defecto

- **GIVEN** chunks insertados por la ingesta inicial
- **WHEN** se consulta `SELECT deleted_at FROM chunks WHERE source_id = :id`
- **THEN** todos tienen `deleted_at IS NULL`
- _Verificación pytest:_ `test_new_chunks_have_null_deleted_at`

---

### Requirement: reingesta-soft-deletes-chunks-viejos

Cuando se re-ingesta una fuente existente (mismo `source_id`), el pipeline MUST:
1. Marcar todos los chunks existentes de esa fuente con `deleted_at = now()` (soft-delete).
2. Insertar la nueva tanda de chunks con `deleted_at = NULL` (activos).
3. Nunca borrar físicamente los chunks viejos (DELETE está prohibido en el flujo de re-ingesta).

#### Scenario: re-ingesta marca chunks viejos con deleted_at

- **GIVEN** una `Source` con `source_id = "src-1"` que ya tiene 5 chunks activos (`deleted_at IS NULL`)
- **WHEN** se re-ingesta la misma fuente (misma `source_id`, contenido diferente)
- **THEN** los 5 chunks viejos tienen `deleted_at IS NOT NULL`
- **AND** existen nuevos chunks para `source_id = "src-1"` con `deleted_at IS NULL`
- _Verificación pytest:_ `test_reingestion_soft_deletes_old_chunks`

#### Scenario: después de re-ingesta, solo se ven chunks nuevos activos

- **GIVEN** el escenario anterior completado
- **WHEN** se ejecuta `SELECT * FROM chunks WHERE source_id = 'src-1' AND deleted_at IS NULL`
- **THEN** solo retorna los chunks de la nueva ingesta
- **AND** no retorna los chunks viejos (soft-deleted)
- _Verificación pytest:_ `test_after_reingestion_only_new_chunks_active`

#### Scenario: conteo total de chunks incluye activos + soft-deleted

- **GIVEN** primera ingesta con 5 chunks, re-ingesta con 7 chunks nuevos
- **WHEN** `SELECT count(*) FROM chunks WHERE source_id = 'src-1'` (sin filtro)
- **THEN** retorna 12 (5 viejos + 7 nuevos)
- **AND** `SELECT count(*) FROM chunks WHERE source_id = 'src-1' AND deleted_at IS NULL` retorna 7
- _Verificación pytest:_ `test_total_chunks_includes_soft_deleted`

---

### Requirement: queries-filtran-deleted-at-is-null

Todas las queries de lectura de chunks en el pipeline (búsqueda, listado, embedding B4) MUST incluir `WHERE deleted_at IS NULL`. MUST NOT retornar chunks archivados en ningún flujo de lectura normal.

#### Scenario: query de chunks por source solo retorna activos

- **GIVEN** source con chunks activos (deleted_at NULL) y chunks archivados (deleted_at NOT NULL)
- **WHEN** el sistema consulta los chunks para embedding (B4) o búsqueda (B5)
- **THEN** solo retorna los chunks con `deleted_at IS NULL`
- _Verificación pytest:_ `test_chunk_queries_filter_deleted_at_is_null`

#### Scenario: RLS y soft-delete se aplican ambos (no se anulan entre sí)

- **GIVEN** chunks de org-A: 3 activos + 2 archivados; chunks de org-B: 4 activos
- **AND** sesión con GUC seteado a org-A
- **WHEN** `SELECT * FROM chunks WHERE deleted_at IS NULL`
- **THEN** retorna exactamente 3 filas (RLS filtra org-B, soft-delete filtra archivados de org-A)
- _Verificación pytest:_ `test_rls_and_soft_delete_both_apply`

---

### Requirement: no-delete-fisico-en-reingesta

El pipeline de re-ingesta MUST NOT ejecutar `DELETE FROM chunks` en ningún escenario. Los chunks solo se marcan con `deleted_at`; la eliminación física es responsabilidad de un job de purga futuro (fuera de B3).

#### Scenario: el pipeline de re-ingesta no ejecuta DELETE

- **GIVEN** una re-ingesta en curso (spy sobre statements SQL)
- **WHEN** el worker ejecuta la re-ingesta
- **THEN** no se ejecuta ningún `DELETE` statement contra la tabla `chunks`
- _Verificación pytest:_ `test_reingestion_does_not_execute_delete` — SQLAlchemy event listener; assert ningún DELETE statement ejecutado

---

### Requirement: overwrite-es-primer-disparador-de-produccion

El flujo de sobrescritura de `api-endpoints` (confirmación de overwrite sobre una fuente
`manual`, capability `source-duplicate-detection`) MUST ser el primer camino de producción que
encola `ingest_source` con un `source_id` ya existente y con chunks activos, disparando el
comportamiento ya definido por `reingesta-soft-deletes-chunks-viejos`. Hasta este cambio, esa
lógica solo se ejercitaba desde `tests/integration/test_reingestion.py`; ningún caller de
producción reutilizaba un `source_id`.

#### Scenario: una sobrescritura confirmada dispara el soft-delete de chunks viejos vía el pipeline real

- GIVEN una fuente `manual` con 5 chunks activos y `source_id = S`
- WHEN se confirma sobrescritura vía `POST .../sources/upload` y el job `ingest_source` corre para `S`
- THEN los 5 chunks viejos quedan con `deleted_at` no nulo, se insertan chunks nuevos activos, y `sources.version` se incrementa
- _Verificación pytest:_ `test_upload_overwrite_end_to_end_triggers_reingestion_soft_delete` (integration, Postgres real)

---

### Requirement: el-sync-de-drive-es-el-segundo-disparador-de-reingesta

Cuando el motor de `drive-sync` detecta un cambio real de contenido (hash distinto, per D7), MUST
reutilizar el `source_id` existente de esa fuente y encolar la reingesta por el mismo camino que ya
define `reingesta-soft-deletes-chunks-viejos`: los chunks viejos MUST quedar soft-deleteados, los
nuevos MUST insertarse activos y la versión de la fuente MUST incrementarse. MUST NOT crearse una
fuente nueva por cada versión de un mismo archivo de Drive.

La correspondencia archivo-de-Drive ↔ fuente MUST resolverse por la **identidad de archivo**
(`file_id`), no por el nombre: renombrar el archivo en Drive MUST actualizar la fuente existente, no
crear otra.

`no-delete-fisico-en-reingesta` MUST seguir valiendo en este camino: la reingesta disparada por el
sync MUST NOT borrar físicamente ningún chunk ni purgar la copia cruda anterior.

#### Scenario: un cambio de contenido en Drive reingesta sobre el mismo source_id

- **GIVEN** una fuente de Drive con 5 chunks activos y `source_id = S`
- **WHEN** el archivo cambia de contenido y corre el sync
- **THEN** los 5 chunks viejos quedan con `deleted_at` no nulo y se insertan chunks nuevos activos
- **AND** la fuente sigue siendo `S` y su versión se incrementó
- _Verificación pytest:_ `test_drive_sync_content_change_reingests_the_same_source_id` — **a crear**

#### Scenario: renombrar el archivo en Drive no crea una fuente nueva

- **GIVEN** una fuente de Drive ya ingerida
- **WHEN** el archivo se renombra en Drive y corre el sync
- **THEN** la cantidad de fuentes de la collection no cambia
- **AND** el nombre de la fuente existente se actualiza
- _Verificación pytest:_ `test_drive_rename_updates_the_existing_source_instead_of_creating_one` — **a crear**

#### Scenario: la reingesta por sync no borra físicamente nada

- **GIVEN** una fuente de Drive reingerida por el sync
- **WHEN** se cuentan las filas de chunks de esa fuente
- **THEN** las viejas siguen presentes con `deleted_at` no nulo
- **AND** la copia cruda anterior sigue en storage
- _Verificación pytest:_ `test_drive_sync_reingestion_performs_no_physical_delete` — **a crear**

### Requirement: la-reingesta-recalcula-la-atribucion-de-clientes

Una reingesta exitosa MUST encolar la extracción de clientes de la fuente por el mismo camino que una
ingesta (`ingestion-pipeline §el-exito-de-la-ingesta-encola-la-extraccion-de-clientes-best-effort`).
Hasta que la extracción de la versión nueva escriba, los vínculos de la versión anterior MUST seguir
vigentes para el inventario si los escribió una extracción `done` del `EXTRACTOR_VERSION` vigente
(`client-document-inventory §el-inventario-solo-ve-fuentes-vivas-del-alcance-autorizado-del-turno`),
y el turno MUST mostrar la aclaración de catálogo incompleto si esa fuente está en su alcance (`client-document-inventory §aclaracion-de-catalogo-incompleto-acotada-al-alcance`).
Una extracción en vuelo de la versión anterior MUST NOT escribir
(`client-catalog-extraction §la-escritura-respeta-la-valla-de-version-y-borrado`).
Si la extracción de la versión nueva queda `retryable` o `failed`, su fila deja de respaldar esos
vínculos y MUST NOT listarse.
`no-delete-fisico-en-reingesta` sigue rigiendo solo sobre `chunks`: el reemplazo de vínculos
fuente↔cliente no es un borrado de chunks.

(Antes: los vínculos de la versión anterior seguían vigentes cualquiera fuera el extractor que los
escribió y aunque la extracción de la versión nueva estuviera reintentando o hubiera fallado.)

Los dos scenarios previos se conservan literales; el vínculo de la versión 1 lo escribe el extractor
vigente.

#### Scenario: tras una sobrescritura los vínculos se reemplazan con la versión nueva

- **GIVEN** una fuente vinculada a C1 en la versión 1, que se sobrescribe con un documento de C2
- **WHEN** corren la reingesta y su extracción
- **THEN** la fuente queda vinculada solo a C2 con `source_version = 2`
- _Verificación pytest (integración):_ `test_reingestion_replaces_client_links_with_the_new_version`

#### Scenario: mientras la extracción nueva no terminó, el inventario conserva los vínculos viejos y avisa

- **GIVEN** una fuente reingerida a la versión 2 cuya extracción todavía no corrió
- **WHEN** un usuario con acceso pide el inventario
- **THEN** la fuente sigue listada con sus vínculos de la versión 1 y la respuesta termina con la aclaración de catálogo incompleto
- _Verificación pytest (integración):_ `test_inventory_keeps_previous_links_and_notes_during_reextraction`
