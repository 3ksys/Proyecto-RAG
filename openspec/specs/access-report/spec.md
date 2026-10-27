# access-report Specification

> **Capability:** `access-report`
> **Origen:** capability NUEVA, creada al archivar `reporte-accesos` (carril Medio, archivado el 2026-10-27). Delta de origen: `openspec/changes/archive/2026-10-27-reporte-accesos/specs/access-report/spec.md` — única fuente de esta capability; el delta ya estaba escrito como spec completa (`## Requirements`), se copia literal.
> **Relación con `level-access-grants`:** esa capability fija cómo producción **aplica** la matriz; ésta **describe** la configuración para que el cliente la valide, y toma la semántica de resolución por reutilización (`resolve_access`), no por copia.
> **Evidencia:** espejo del ledger de review (`openspec/changes/archive/2026-10-27-reporte-accesos/reviews/ledger.md`, no es un receipt), runbook `docs/setup/admin-content-grants-runbook.md` §Reporte de accesos, y `sdd/reporte-accesos/archive-report` (Engram). Sin marcas "a crear": todos los verificadores citados existen.

## Purpose

Responder, para una organización, "quién puede ver qué" con la misma resolución que usa producción, de
forma que el cliente pueda validar su configuración de Área + Nivel. Corre dentro del pod de la API:
`python -m mobeats_kb.infrastructure.ops.access_report --org-id <uuid> [--format text|json]`.

## Requirements

### Requirement: reporte-de-solo-lectura-por-org-explicita

MUST existir un módulo ejecutable por operador (`python -m mobeats_kb.infrastructure.ops.access_report`)
y NO un endpoint HTTP. MUST exigir `--org-id` con un UUID válido; sin él, o con un valor que no es UUID,
MUST terminar con exit 2. MUST correr con el rol de la app (`APP_DATABASE_URL`, `mobeats_app`,
NOBYPASSRLS), setear `app.current_org_id` con `set_config(..., true)` Y filtrar `org_id` explícito en
cada consulta. MUST NOT setear `app.current_user_id`: las tablas que lee (`areas`, `collections`,
`sources`, `area_levels`, `level_area_access`, `users`) se aíslan solo por organización. MUST abrir una
transacción `READ ONLY` que termina en `rollback` en todo camino y MUST NOT hacer commit. Si la
organización no tiene áreas (o no existe, que bajo RLS se ve igual) MUST terminar con exit 1 y un
mensaje claro, sin imprimir un reporte vacío.

#### Scenario: argumentos inválidos

- **GIVEN** el módulo invocado sin `--org-id` o con un `--org-id` que no es UUID
- **WHEN** arranca
- **THEN** termina con exit 2 sin abrir conexión, y el mensaje nombra el UUID
- _Verificación pytest:_ `test_cli_rejects_invalid_org_id`
- _Verificación pytest:_ `test_cli_requires_org_id`
- _Verificación pytest:_ `test_cli_format_defaults_to_text_and_accepts_json`

#### Scenario: la transacción del loader rechaza escrituras

- **GIVEN** la conexión del loader, con el GUC de org armado (RLS permitiría el `INSERT`)
- **WHEN** se intenta un `INSERT INTO areas`
- **THEN** Postgres lo rechaza por transacción de solo lectura y la fila no existe después
- _Verificación pytest:_ `test_loader_transaction_rejects_writes`

#### Scenario: las tablas del reporte no tienen políticas sobre el eje de usuario

- **GIVEN** las políticas RLS de las seis tablas que lee el reporte
- **WHEN** se inspecciona `pg_policies`
- **THEN** todas tienen al menos una política sobre `app.current_org_id` y ninguna lee `current_user_id`
- _Verificación pytest:_ `test_report_tables_have_no_user_axis_policy`

#### Scenario: organización sin áreas

- **GIVEN** un `--org-id` sin áreas visibles
- **WHEN** corre el reporte
- **THEN** sale con exit 1, stdout vacío y un mensaje "no tiene áreas" en stderr
- _Verificación pytest:_ `test_org_without_areas_exits_non_zero`

#### Scenario: el comando del runbook corre con el DSN del pod

- **GIVEN** solo `APP_DATABASE_URL` apuntando al rol de la app
- **WHEN** se ejecuta `python -m mobeats_kb.infrastructure.ops.access_report --org-id <uuid>`
- **THEN** sale con exit 0 e imprime la matriz
- _Verificación pytest:_ `test_module_entrypoint_runs_with_app_database_url`

### Requirement: la-resolucion-es-la-de-produccion

Lo que alcanza cada sujeto MUST resolverse con `resolve_access`, la misma función que usa
`PostgresIdentityAdapter._access_profile`, alimentada con los mismos predicados: las filas de un Nivel
son las de `subject_level_id`; las de un Admin, las `subject_kind = 'admin'`; un Admin con Nivel recibe
la unión de ambas, como el `OR` de `_ACCESS_GRANTS_SQL`. Solo las colecciones con sensibilidad Y área
(`_CLASSIFIED_COLLECTIONS_SQL`) MUST ser alcanzables. `docs` MUST contar solo fuentes no borradas con
`status = 'completed'`, que es lo que el retrieval puede devolver.

#### Scenario: filas de Nivel contra filas Admin

- **GIVEN** grants de dos Niveles y filas Admin en distintas carpetas
- **WHEN** se arma el reporte
- **THEN** cada Nivel alcanza solo sus filas, la fila `ADMIN` y todo usuario Admin alcanzan las filas
  Admin, y un Admin con Nivel alcanza la unión
- _Verificación pytest:_ `test_level_subject_reaches_only_its_level_rows`
- _Verificación pytest:_ `test_admin_row_reaches_admin_grants_for_every_admin_user`
- _Verificación pytest:_ `test_admin_with_level_reaches_union_of_admin_and_level_rows`
- _Verificación pytest:_ `test_user_without_level_reaches_nothing`

#### Scenario: colecciones sin clasificar y fuentes sin indexar no suman

- **GIVEN** una colección sin sensibilidad, otra sin área, y carpetas con fuentes indexadas y no
  indexadas
- **WHEN** se cuentan los `docs` alcanzables
- **THEN** las no clasificadas no suman nada y solo cuentan las fuentes indexadas
- _Verificación pytest:_ `test_unclassified_collection_is_excluded_from_reach`
- _Verificación pytest:_ `test_reach_counts_only_indexed_sources`

#### Scenario: escena real contra Postgres con RLS

- **GIVEN** dos áreas con sus Niveles y carpetas, una colección sin clasificar, fuentes completadas,
  encoladas y borradas, grants de Nivel y filas Admin, y tres usuarios (Admin, con Nivel, sin Nivel)
- **WHEN** corre el reporte bajo `mobeats_app` con solo el GUC de org
- **THEN** colecciones, matriz, usuarios y observaciones son exactamente los del oráculo literal
- _Verificación pytest:_ `test_report_against_real_postgres_matches_seeded_scene`

### Requirement: secciones-salida-y-observaciones-objetivas

El reporte MUST tener tres secciones —colecciones (área, sensibilidad, fuentes activas, indexadas),
matriz configurada (cada Área + Nivel con su alias, más una fila `ADMIN`) y usuarios (nombre, estado,
sujeto `ADMIN` / `ADMIN + Área N#` / `Área N#` / `sin área/nivel`)— y una sección de observaciones. El
orden MUST ser determinístico para cualquier orden de filas de entrada. `--format text` (default) MUST
estar en español neutro; cuando un sujeto tiene `P` en TODAS las áreas MUST mostrarse una vez como
"P en todas las áreas" seguido solo de las áreas donde tiene más que `P`. `--format json` MUST traer
las mismas secciones sin compactar. Las observaciones MUST ser solo hechos objetivos: colección sin
sensibilidad o sin área ("sin clasificar: nadie la ve"), `R` o `C` sin `P` en un área ("salto de
sensibilidad"), usuario no Admin sin Nivel ("sin área/nivel") y colección con fuentes activas sin
indexar. MUST NOT emitir juicios sobre lo que el cliente debería configurar.

#### Scenario: compactación de Público interno

- **GIVEN** un sujeto con `P` en todas las áreas y `R` en una, y otro sin `P` en alguna
- **WHEN** se renderiza en texto
- **THEN** el primero sale como "P en todas las áreas + Área:PR" y el segundo lista todas sus áreas
- _Verificación pytest:_ `test_text_compacts_public_in_every_area`
- _Verificación pytest:_ `test_text_compacts_to_public_only_when_nothing_else`
- _Verificación pytest:_ `test_text_lists_every_area_when_public_is_missing_somewhere`
- _Verificación pytest:_ `test_report_text_output_compacts_and_lists_observations`

#### Scenario: secciones en los dos formatos

- **GIVEN** un reporte con sujetos y usuarios
- **WHEN** se renderiza en texto y en JSON
- **THEN** las dos salidas traen colecciones, matriz, usuarios y observaciones
- _Verificación pytest:_ `test_text_output_has_all_sections_in_spanish`
- _Verificación pytest:_ `test_json_output_carries_all_sections`

#### Scenario: las cuatro observaciones, y ninguna en una escena limpia

- **GIVEN** escenas que disparan cada observación por separado, y una escena sin ninguna
- **WHEN** se arma el reporte
- **THEN** cada observación aparece solo cuando su hecho se da
- _Verificación pytest:_ `test_flag_unclassified_collection`
- _Verificación pytest:_ `test_flag_sensitivity_jump_without_public`
- _Verificación pytest:_ `test_flag_user_without_area_level`
- _Verificación pytest:_ `test_flag_sources_not_yet_indexed`
- _Verificación pytest:_ `test_no_flags_on_a_clean_scene`

#### Scenario: orden determinístico

- **GIVEN** las mismas filas en orden inverso
- **WHEN** se arma el reporte
- **THEN** el reporte es idéntico: áreas por nombre, Niveles por número, `ADMIN` al final, Admins
  primero en usuarios, sensibilidades en orden P, R, C
- _Verificación pytest:_ `test_report_ordering_is_deterministic`

### Requirement: sin-emails-en-el-reporte

El reporte MUST NOT incluir emails: el loader MUST NOT seleccionar la columna `users.email`, ningún
modelo del reporte MUST tener un campo de email, y ni la salida de texto ni la JSON MUST contener el
email de ningún usuario. El único dato personal que imprime es `display_name`.

#### Scenario: el modelo y la consulta no tienen email

- **GIVEN** el modelo del reporte y la consulta de usuarios
- **WHEN** se recorren sus campos y su SQL
- **THEN** ningún campo ni columna menciona el email
- _Verificación pytest:_ `test_report_model_has_no_email_field`
- _Verificación pytest:_ `test_users_query_does_not_select_email`

#### Scenario: la salida real no contiene emails

- **GIVEN** usuarios sembrados con emails reconocibles
- **WHEN** corre el reporte en texto y en JSON
- **THEN** los nombres aparecen y ningún email (ni ningún `@`) aparece
- _Verificación pytest:_ `test_report_output_never_contains_email`
