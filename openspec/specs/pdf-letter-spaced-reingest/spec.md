# pdf-letter-spaced-reingest Specification

> **Capability:** `pdf-letter-spaced-reingest`
> **Origen:** capability NUEVA, creada al archivar `extraccion-pdf-letras-separadas` (carril Medio, archivado el 2026-10-08). Delta de origen: `openspec/changes/archive/2026-10-08-extraccion-pdf-letras-separadas/specs/pdf-letter-spaced-reingest/spec.md` — única fuente de esta capability; el delta ya estaba escrito como spec completa (`## Requirements`), se copia literal.
> **Evidencia:** espejo del ledger de review (`openspec/changes/archive/2026-10-08-extraccion-pdf-letras-separadas/reviews/ledger.md`, no es un receipt), runbook `docs/setup/reingest-letter-spaced-pdfs-runbook.md`, y trabajo abierto en `sdd/extraccion-pdf-letras-separadas/archive-report` (Engram).
> **Ajustes de archivado (verify S1):** se agregan dos escenarios que nombran a los verificadores que matan los mutantes M09 y M12 — "un job que el worker todavía no tomó no cuenta como terminado" (§cada-source-se-resuelve-sola) y "una source borrada cuyos chunks siguen activos no se lista" (§deteccion-por-re-extraccion-del-archivo). No cambia ningún MUST. Sin marcas "a crear": todos los verificadores citados existen.

## Purpose

Re-ingerir, a mano de un operador, las sources PDF ya ingeridas cuyos chunks activos quedaron
letra-espaciados antes del arreglo de `text-parsers` §pdf-parser. No hay endpoint que re-ingiera
una source existente y drive-sync saltea archivos con el mismo hash, así que sin este módulo
esos chunks no se corrigen nunca.

## Requirements

### Requirement: reingesta-solo-por-operador-y-por-org-explicita

MUST existir un módulo ejecutable por operador (`python -m ...`) y NO un endpoint HTTP. MUST exigir una o más orgs explícitas (`--org-id`); sin ninguna MUST terminar con exit ≠ 0 sin tocar nada. MUST reutilizar el mecanismo de `backfill_search_index`: rol de la app (NOBYPASSRLS), una transacción por org con `set_config('app.current_org_id', org, true)` Y filtro `org_id` explícito en cada consulta. MUST NOT usar el rol `mobeats_reconciler`, BYPASSRLS, ni requerir rol, grant o policy RLS nuevos. El archivo guardado MUST bajarse con el mismo adaptador de storage y el mismo bucket raw que usa el worker de ingesta, desde la configuración existente de la app: MUST NOT requerir credenciales ni configuración nuevas.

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

#### Scenario: los flags llegan a la corrida

- **GIVEN** el módulo invocado con `--limit 3 --exclude-source-id x`
- **WHEN** arranca
- **THEN** la corrida recibe el límite, la exclusión y el storage del worker; `--limit` menor a 1 termina con exit ≠ 0
- _Verificación pytest:_ `test_reingest_main_forwards_limit_exclusions_and_storage_to_run`, `test_reingest_rejects_a_limit_below_one`, `test_reingest_cli_accepts_repeated_exclude_source_id`

### Requirement: deteccion-por-re-extraccion-del-archivo

Una source MUST re-ingerirse solo si **su archivo guardado** cambia con el arreglo: se baja, se extrae con **la misma extracción** del parser (`extract_page_texts`, pypdf crudo) y se marca si **el mismo arreglo** (`rejoin_letter_spaced_lines`) cambia alguna página. Ambas funciones MUST importarse de `text-parsers` §pdf-parser, nunca copiarse. La decisión MUST NOT tomarse aplicando el predicado por línea a los chunks guardados: un chunk guardado no tiene saltos de línea y tiene espacios simples (`ChunkingService`), así que ese predicado juzga el chunk entero y pierde el texto letra-espaciado que es minoría de su chunk.

Candidatas: sources no borradas, con content type registrado `application/pdf`, en estado terminal, y con al menos un chunk activo que contiene **una corrida de más de 5 tokens de una letra alfabéticos seguidos**. Solo de las candidatas MUST bajarse el archivo. Este filtro es lo que hace converger una nueva corrida: el archivo no cambia al re-ingerir, así que sin él una source ya corregida se marcaría para siempre.

Por source examinada MUST reportar `FLAGGED` (se re-ingiere), `UNCHANGED` (el arreglo no cambia su archivo) o `UNREADABLE` (sin `storage_key`, o el archivo no se pudo bajar o leer, con el motivo). Un `UNREADABLE` MUST NOT abortar la corrida y MUST NOT re-ingerirse. `--exclude-source-id` (repetible) MUST dejar la source afuera de toda la corrida. `--limit N` MUST cortar tras N sources `FLAGGED` y MUST reportar cuántas candidatas quedaron sin examinar.

#### Scenario: un archivo letra-espaciado cuyos chunks son mayormente normales se detecta

- **GIVEN** una source cuyo único chunk tiene 80 palabras normales y una corrida letra-espaciada, y cuyo archivo guardado es letra-espaciado
- **WHEN** se corre sin `--apply`
- **THEN** la source se lista, y se bajó exactamente su archivo
- _Verificación pytest:_ `test_reingest_detects_letter_spaced_file_whose_chunks_are_mostly_ordinary`

#### Scenario: un archivo que el arreglo no cambia no se re-ingiere

- **GIVEN** dos candidatas, una con archivo normal y otra con archivo letra-espaciado
- **WHEN** se corre con `--apply`
- **THEN** la primera sale `UNCHANGED` y solo se encola la segunda
- _Verificación pytest:_ `test_reingest_does_not_flag_source_whose_file_the_fix_does_not_change`

#### Scenario: un archivo ilegible se reporta y la corrida sigue

- **GIVEN** dos candidatas, una cuyo archivo no existe en el storage
- **WHEN** se corre con `--apply`
- **THEN** esa sale `UNREADABLE` con el motivo, no se encola, la otra se re-ingiere, y el exit es ≠ 0
- _Verificación pytest:_ `test_reingest_reports_unreadable_file_and_goes_on`

#### Scenario: una source sin storage_key se reporta y no se encola

- **GIVEN** una candidata sin `storage_key`
- **WHEN** se corre con `--apply`
- **THEN** sale `UNREADABLE` nombrando `storage_key`, no se encola nada y el exit es ≠ 0
- _Verificación pytest:_ `test_reingest_apply_skips_and_reports_source_without_storage_key`

#### Scenario: la detección es la del parser

- **GIVEN** el módulo de reingesta
- **WHEN** se inspeccionan la extracción y el arreglo que usa
- **THEN** son los mismos objetos que usa el parser, y un archivo normal no se marca
- _Verificación pytest:_ `test_reingest_detection_uses_the_parser_extraction_and_rejoin`, `test_file_is_letter_spaced_only_when_the_parser_fix_changes_it`

#### Scenario: la corrida de letras se encuentra aunque sea minoría

- **GIVEN** un texto guardado (sin saltos de línea)
- **WHEN** se busca la corrida
- **THEN** más de 5 letras sueltas seguidas la forman (5 no), aunque sean minoría; un dígito la corta; una letra acentuada cuenta
- _Verificación pytest:_ `test_letter_spaced_run_threshold_is_strict`, `test_letter_spaced_run_is_found_in_a_minority_of_a_long_chunk`, `test_letter_spaced_run_breaks_on_digits_and_counts_accented_letters`

#### Scenario: una nueva corrida tras un apply exitoso no marca nada

- **GIVEN** una source re-ingerida con el arreglo
- **WHEN** se vuelve a correr sin `--apply`
- **THEN** no se lista y no se baja ningún archivo
- _Verificación pytest:_ `test_reingest_rerun_after_a_fixed_apply_flags_nothing`

#### Scenario: límite y exclusión

- **GIVEN** tres candidatas letra-espaciadas
- **WHEN** se corre con `--limit 2`, o con `--exclude-source-id` de una de ellas
- **THEN** con el límite se examinan dos y se avisa que una quedó sin examinar; con la exclusión la source excluida no aparece ni se encola
- _Verificación pytest:_ `test_reingest_limit_caps_flagged_sources_per_run`, `test_reingest_skips_excluded_source_ids`

#### Scenario: una source borrada cuyos chunks siguen activos no se lista

- **GIVEN** dos sources letra-espaciadas de la misma org, una con `deleted_at` y sus chunks todavía activos (borrar la source no borra sus chunks)
- **WHEN** se corre sin `--apply`
- **THEN** solo se lista la source viva y no se baja el archivo de la borrada
- _Verificación pytest:_ `test_reingest_dry_run_does_not_list_soft_deleted_source_whose_chunks_remain`

### Requirement: dry-run-por-defecto

Sin `--apply` el módulo MUST solo detectar y listar, y MUST NOT escribir ni encolar. Por source examinada MUST reportar id, org, nombre, el veredicto y chunks con corrida / chunks activos.

#### Scenario: lista solo PDFs letra-espaciados y no encola

- **GIVEN** un PDF letra-espaciado, un PDF sano, un DOCX con texto letra-espaciado y un PDF en proceso
- **WHEN** se corre sin `--apply`
- **THEN** se lista solo el primero con su conteo, la cola queda vacía y `sources` no cambia
- _Verificación pytest:_ `test_reingest_dry_run_lists_only_letter_spaced_pdf_sources_and_enqueues_nothing`

### Requirement: apply-encola-la-ingesta-existente-con-limite

Con `--apply` el módulo MUST encolar el job existente `ingest_source` por source `FLAGGED`, con el mismo payload que arman upload y drive-sync, tomado de la fila guardada: `org_id`, `project_ids=[collection_id]`, `source_id`, `source_type`, `config`, `storage_key` (el archivo ya está en S3). MUST NOT haber más de `--max-in-flight` (default 2) sources de esta corrida en vuelo a la vez. MUST NOT re-subir el archivo, correr detección de duplicados ni tocar el estado de drive-sync.

#### Scenario: payload y límite de concurrencia

- **GIVEN** 3 sources afectadas y `--max-in-flight 1`
- **WHEN** se corre con `--apply`
- **THEN** cada `ingest_source` lleva el payload de su fila, y nunca hay 2 sources de la corrida en vuelo a la vez
- _Verificación pytest:_ `test_reingest_apply_enqueues_stored_payload_respecting_max_in_flight`

### Requirement: cada-source-se-resuelve-sola

Una source encolada MUST considerarse terminada cuando su estado es terminal (`completed` o `failed`) Y su `updated_at` es posterior al instante, medido con el reloj de la DB, en que esta corrida la encoló. MUST NOT usarse la `version` como señal: el worker solo la incrementa dentro de la transacción de datos, que en una falla se revierte, y escribe `failed` con la versión vieja. Las lecturas de estado MUST excluir sources borradas (`deleted_at IS NULL`).

Cada source MUST resolverse por separado y la corrida MUST seguir encolando el resto: `failed` MUST reportarse `FAILED`; una source que no termina en `--timeout-seconds` MUST reportarse `TIMEOUT` y liberar su lugar; una source borrada mientras estaba en vuelo MUST reportarse `BORRADA` sin trabar la corrida. El exit MUST ser ≠ 0 si alguna terminó `FAILED` o `TIMEOUT`; `BORRADA` sola no lo vuelve ≠ 0. Los tests MUST usar una cola falsa que reproduzca las transacciones del worker real, incluido su camino de falla.

#### Scenario: una falla se reporta FAILED y el resto se procesa

- **GIVEN** 3 sources afectadas, `--max-in-flight 1`, y un worker que falla la primera
- **WHEN** se corre con `--apply`
- **THEN** la primera sale `FAILED` (no `TIMEOUT`), las otras dos `OK`, las tres se encolaron y el exit es ≠ 0
- _Verificación pytest:_ `test_reingest_apply_reports_failed_source_and_processes_the_rest`

#### Scenario: el timeout es por source

- **GIVEN** 3 sources afectadas, `--max-in-flight 1`, y un worker que nunca termina la primera
- **WHEN** se corre con `--apply`
- **THEN** la primera sale `TIMEOUT`, las otras dos se encolan y salen `OK`, y el exit es ≠ 0
- _Verificación pytest:_ `test_reingest_apply_times_out_per_source_and_keeps_enqueuing`

#### Scenario: una source borrada en vuelo no traba la corrida

- **GIVEN** 2 sources afectadas, y la primera se borra antes de que el worker la persista
- **WHEN** se corre con `--apply`
- **THEN** la primera sale `BORRADA`, la segunda `OK`, y el exit es 0
- _Verificación pytest:_ `test_reingest_apply_reports_source_deleted_mid_flight_without_stalling`

#### Scenario: un job que el worker todavía no tomó no cuenta como terminado

- **GIVEN** 2 sources afectadas, una todavía `completed` y otra `failed` de una corrida anterior, `--max-in-flight 1`, y un worker que demora en tomar cada job
- **WHEN** se corre con `--apply`
- **THEN** ninguna cuenta como terminada por su estado viejo antes de que el worker la tome, el límite de 1 en vuelo se respeta en ese intervalo, las dos salen `OK` y el exit es 0
- _Verificación pytest:_ `test_reingest_apply_does_not_count_a_queued_source_finished_before_pickup`

### Requirement: reporte-de-verificacion-post-apply

Tras `--apply`, por source completada MUST reportar chunks activos en pgvector y documentos en OpenSearch, y MUST leer sus chunks activos nuevos: si alguno todavía contiene la corrida letra-espaciada MUST marcarla `STILL_SPACED` (un worker sin el arreglo del parser re-guarda el mismo texto y termina `completed`). Si los conteos difieren MUST marcarla `DISCREPANCIA` y MUST nombrar `infrastructure/workers/backfill_search_index.py` como remedio del índice (la escritura en OpenSearch es best-effort). Cualquiera de las dos MUST terminar con exit ≠ 0.

#### Scenario: discrepancia con OpenSearch

- **GIVEN** una source re-ingerida con 2 chunks en pgvector y 1 documento en OpenSearch
- **WHEN** termina el apply
- **THEN** el reporte la marca, nombra el backfill y el exit es ≠ 0
- _Verificación pytest:_ `test_reingest_report_flags_opensearch_count_mismatch`

#### Scenario: un worker sin el arreglo deja la source STILL_SPACED

- **GIVEN** dos sources afectadas y un worker que re-guarda el texto sin arreglar para la primera
- **WHEN** termina el apply
- **THEN** la primera sale `STILL_SPACED`, la segunda `OK`, y el exit es ≠ 0
- _Verificación pytest:_ `test_reingest_apply_flags_source_still_letter_spaced_after_completing`

### Requirement: lo-que-el-usuario-conserva

La reingesta MUST conservar id, nombre y colección de la source. Los ids de chunk cambian; ninguna FK los referencia y los turnos guardan copia propia en `turns.sources` (JSONB). Los turnos previos MUST seguir mostrando sus fuentes. Se re-embeben **todos** los chunks de cada source afectada (la ingesta es por source, no por chunk).

#### Scenario: un turno viejo sobrevive a la reingesta

- **GIVEN** un turno cuyas fuentes citan chunks de una source afectada
- **WHEN** la source se re-ingiere
- **THEN** el turno se lee con las mismas fuentes y texto que antes
- _Verificación pytest:_ `test_conversation_turn_sources_survive_reingest`
