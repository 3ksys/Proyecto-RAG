# pdf-letter-spaced-reingest Specification

## Purpose

Re-ingerir, a mano de un operador, las sources PDF ya ingeridas cuyos chunks activos quedaron
letra-espaciados antes del arreglo de `text-parsers` §pdf-parser. No hay endpoint que re-ingiera
una source existente y drive-sync saltea archivos con el mismo hash, así que sin este módulo
esos chunks no se corrigen nunca.

## Requirements

### Requirement: reingesta-solo-por-operador-y-por-org-explicita

MUST existir un módulo ejecutable por operador (`python -m ...`) y NO un endpoint HTTP. MUST exigir una o más orgs explícitas (`--org-id`); sin ninguna MUST terminar con exit ≠ 0 sin tocar nada. MUST reutilizar el mecanismo de `backfill_search_index`: rol de la app (NOBYPASSRLS), una transacción por org con `set_config('app.current_org_id', org, true)` Y filtro `org_id` explícito en cada consulta. MUST NOT usar el rol `mobeats_reconciler`, BYPASSRLS, ni requerir rol, grant o policy RLS nuevos.

#### Scenario: sin org explícita no corre

- **GIVEN** el módulo invocado sin `--org-id`
- **WHEN** arranca
- **THEN** termina con exit ≠ 0 y un mensaje que explica que las orgs no se enumeran desde la DB
- _Verificación pytest:_ `test_reingest_requires_explicit_org_ids`

#### Scenario: otra org nunca aparece

- **GIVEN** sources PDF letra-espaciadas en org A y org B
- **WHEN** se corre con `--org-id A`
- **THEN** solo se listan sources de A (el test MUST fallar si el filtro `org_id` se quita, porque el owner de tests bypassea RLS)
- _Verificación pytest:_ `test_reingest_dry_run_ignores_other_orgs`

### Requirement: dry-run-por-defecto

Sin `--apply` el módulo MUST solo listar y MUST NOT escribir ni encolar. Una source es afectada si: no está borrada, su content type registrado es `application/pdf`, no está en estado no-terminal, y tiene al menos un chunk activo cuyo texto contiene una línea letra-espaciada según **el mismo predicado** de `text-parsers` §pdf-parser (una sola definición, importada, nunca copiada). Por source MUST reportar: id, org, nombre, chunks afectados / chunks activos.

#### Scenario: lista solo PDFs letra-espaciados y no encola

- **GIVEN** un PDF letra-espaciado, un PDF sano y un DOCX con texto letra-espaciado
- **WHEN** se corre sin `--apply`
- **THEN** se lista solo el primero con su conteo, y la cola queda vacía
- _Verificación pytest:_ `test_reingest_dry_run_lists_only_letter_spaced_pdf_sources_and_enqueues_nothing`

#### Scenario: el predicado es el del parser

- **GIVEN** el módulo de reingesta
- **WHEN** se inspecciona el predicado que usa
- **THEN** es el mismo objeto que usa el parser
- _Verificación pytest:_ `test_reingest_predicate_is_the_parser_predicate`

### Requirement: apply-encola-la-ingesta-existente-con-limite

Con `--apply` el módulo MUST encolar el job existente `ingest_source` por source afectada, con el mismo payload que arman upload y drive-sync, tomado de la fila guardada: `org_id`, `project_ids=[collection_id]`, `source_id`, `source_type`, `config`, `storage_key` (el archivo ya está en S3). MUST NOT haber más de `--max-in-flight` (default 2) sources de esta corrida en estado no-terminal a la vez. Una source sin `storage_key` MUST saltearse y reportarse. MUST NOT re-subir el archivo, correr detección de duplicados ni tocar el estado de drive-sync.

#### Scenario: payload y límite de concurrencia

- **GIVEN** 3 sources afectadas y `--max-in-flight 1`
- **WHEN** se corre con `--apply`
- **THEN** cada `ingest_source` lleva el payload de su fila, y nunca hay 2 sources de la corrida no-terminales a la vez
- _Verificación pytest:_ `test_reingest_apply_enqueues_stored_payload_respecting_max_in_flight`

### Requirement: reporte-de-verificacion-post-apply

Tras `--apply`, por source MUST reportar estado final, chunks activos en pgvector y documentos en OpenSearch. Si difieren, o la source terminó `failed`, MUST marcarla, MUST nombrar `infrastructure/workers/backfill_search_index.py` como remedio del índice, y MUST terminar con exit ≠ 0 (la escritura en OpenSearch es best-effort).

#### Scenario: discrepancia con OpenSearch

- **GIVEN** una source re-ingerida con 4 chunks en pgvector y 3 documentos en OpenSearch
- **WHEN** termina el apply
- **THEN** el reporte la marca, nombra el backfill y el exit es ≠ 0
- _Verificación pytest:_ `test_reingest_report_flags_opensearch_count_mismatch`

### Requirement: lo-que-el-usuario-conserva

La reingesta MUST conservar id, nombre y colección de la source. Los ids de chunk cambian; ninguna FK los referencia y los turnos guardan copia propia en `turns.sources` (JSONB). Los turnos previos MUST seguir mostrando sus fuentes. Se re-embeben **todos** los chunks de cada source afectada (la ingesta es por source, no por chunk).

#### Scenario: un turno viejo sobrevive a la reingesta

- **GIVEN** un turno cuyas fuentes citan chunks de una source afectada
- **WHEN** la source se re-ingiere
- **THEN** el turno se lee con las mismas fuentes y texto que antes
- _Verificación pytest:_ `test_conversation_turn_sources_survive_reingest`
