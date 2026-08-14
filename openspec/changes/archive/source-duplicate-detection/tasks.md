# Tasks: Detección de fuentes duplicadas por nombre

## Review Workload Forecast

| Field | Value |
|---|---|
| Estimated changed lines | ~1.900 (src + tests, ±30%) |
| 400-line budget risk | High |
| Chained PRs recommended | No — `size:exception` ya registrada y en vigor por decisión del usuario |
| Suggested split | Single PR, 6 commits como work units (A, B, C, D1a, D1b, D2) |
| Delivery strategy | single-pr |
| Chain strategy | size-exception |

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: size-exception
400-line budget risk: High

`D1` (~440 líneas) se parte en `D1a` (primitivo `repoint_manual_payload` + validación de id D7) y `D1b`
(rama del router) por reviewabilidad — quedan 6 commits en total dentro de la única PR aprobada.

### Suggested Work Units

| Unit | Goal | Likely PR | Focused test command | Runtime harness | Rollback boundary |
|---|---|---|---|---|---|
| 1 (A) | Primitivo de lookup, sin cambio de comportamiento HTTP | PR única (`size:exception`) | `cd apps/backend && uv run pytest tests/unit/test_source_naming.py tests/integration/test_source_repository.py -v` | N/A — sin harness manual en el repo; corrección probada vía testcontainers en `task backend:test` | Revertir quita el método del port/repo y `source_naming.py`; nada más los invoca aún |
| 2 (B) | 409 de conflicto en ambos caminos backend + branch interina en FE | PR única | `cd apps/backend && uv run pytest tests/integration/test_api_endpoints.py tests/integration/test_upload_source_endpoint.py tests/integration/test_duplicate_name_race.py -v` && `cd apps/frontend && npx vitest run tests/unit/components/CreateSourceForm.test.tsx` | N/A — igual que arriba (backend); FE sin e2e cubriendo este flujo | Revertir vuelve a "duplicado se crea en silencio" (comportamiento pre-cambio), sin estado intermedio |
| 3 (C) | Punto de decisión FE; entrega el sufijo end-to-end | PR única | `cd apps/frontend && npx vitest run tests/unit/lib/api/client.test.ts tests/unit/components/DuplicateNameDialog.test.tsx tests/unit/components/CreateSourceForm.test.tsx` | N/A — Playwright (`tests/e2e/*`) no cubre creación/conflicto de fuentes y el diseño no lo agrega; verificación manual: `task backend:dev` + `npm run dev`, crear nombre repetido | Revertir quita `DuplicateNameDialog.tsx`, `ApiError.problem` y el wiring; FE cae al branch interino de B (sigue funcional) |
| 4 (D1a) | Primitivo de repunte (D8) + validación fail-closed del id (D7) | PR única | `cd apps/backend && uv run pytest tests/integration/test_source_repository.py tests/integration/test_upload_source_endpoint.py -v` | N/A — igual que Unit 1 | Revertir quita `repoint_manual_payload` y `resolve_overwrite_target`; nada los invoca aún (D1b es quien los cablea) |
| 5 (D1b) | Rama de overwrite en el router; `overwrite_available` real | PR única | `cd apps/backend && uv run pytest tests/integration/test_upload_source_endpoint.py tests/integration/test_api_endpoints.py tests/integration/test_ingest_delete_race.py tests/integration/test_reingestion.py -v` | N/A — igual que Unit 1 | Revertir vuelve a "sólo sufijo siempre" (D1a queda dormido); lo no reversible (chunks soft-deleteados, OpenSearch reindexado) ya está documentado en `proposal.md` §Rollback |
| 6 (D2) | Botón de overwrite en FE, wiring final | PR única | `cd apps/frontend && npx vitest run tests/unit/lib/api/useUploadSource.test.ts tests/unit/components/CreateSourceForm.test.tsx tests/unit/components/DuplicateNameDialog.test.tsx` | N/A — igual que Unit 3 | Revertir quita el disparo de overwrite en FE; el usuario sólo ve sufijo, la capacidad backend queda dormida desde la UI |

---

## Phase 1 — Commit A: primitivo de lookup (sin cambio de comportamiento HTTP)

- [x] 1.1 Modificar `apps/backend/src/mobeats_kb/ports/source_repository_port.py`: agregar `ActiveSourceRef` (frozen dataclass: `id, name, source_type, status`) y método abstracto `find_active_by_name(project_id, name) -> ActiveSourceRef | None`.
- [x] 1.2 RED: extender `apps/backend/tests/integration/test_source_repository.py` con `test_duplicate_lookup_trims_and_lowercases_before_matching`, `test_soft_deleted_source_does_not_count_as_duplicate`, `test_duplicate_lookup_query_never_selects_config_column`, `test_duplicate_lookup_orders_by_created_at_then_id_when_multiple_matches` (D2, sin duplicados preexistentes hoy no hay orden garantizado).
- [x] 1.3 GREEN: implementar `find_active_by_name` en `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/source_repository.py` — `WHERE lower(btrim(name)) = lower(btrim(:name)) AND project_id = :pid AND deleted_at IS NULL ORDER BY created_at ASC, id ASC LIMIT 1`, seleccionando únicamente `id, name, source_type, status` (I-DUP-3).
- [x] 1.4 Documentar en el docstring de `find_active_by_name` que el chequeo es sólo a nivel aplicación (regla 7): no hay constraint única en DB y esto es una limitación aceptada, no un TODO.
- [x] 1.5 Crear `apps/backend/src/mobeats_kb/application/services/source_naming.py` con `suggest_available_name(repo, project_id, base)` — loop acotado `2..100` reusando `find_active_by_name` (D5, I-DUP-5: única normalización).
- [x] 1.6 RED→GREEN: crear `apps/backend/tests/unit/test_source_naming.py` con `test_suffix_picks_first_free_candidate`, `test_suffix_recollision_advances_to_next_candidate`, `test_suggest_available_name_returns_none_when_all_candidates_taken` (fake port, sin I/O).
- [x] 1.7 Gate (verbatim de `.gitlab/ci/lint.yml`, job `lint:backend`): `cd apps/backend && uv sync && uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run lint-imports`; luego `task backend:test`.

## Phase 2 — Commit B: conflicto 409 backend (ambos call sites)

- [x] 2.1 Modificar `apps/backend/src/mobeats_kb/application/services/source_naming.py`: agregar `DuplicateSourceNameError` (excepción de aplicación) con `existing_source_id, existing_source_type, overwrite_available, suggested_name`.
- [x] 2.2 Modificar `apps/backend/src/mobeats_kb/api/schemas/sources.py`: agregar `DuplicateSourceNameProblem(ProblemDetail)` con los 4 miembros de extensión y `type = "https://mobeats.io/problems/duplicate-source-name"`.
- [x] 2.3 RED→GREEN: registrar handler dedicado en `apps/backend/src/mobeats_kb/api/error_handlers.py` para `DuplicateSourceNameError` → 409 `application/problem+json` sin pasar por `_GENERIC_HTTP_DETAIL`/`_http_exception_handler` (D3, `error_handlers.py:73-79,119`). Test en `apps/backend/tests/integration/test_api_endpoints.py`: `test_post_sources_duplicate_name_returns_409_conflict_contract`.
- [x] 2.4 GREEN: cablear el chequeo en `create_source` (`apps/backend/src/mobeats_kb/api/routers/sources.py`) antes del INSERT; `overwrite_available` **hardcodeado en `False`** (se vuelve real en D1b); agregar `responses={409: ...}`. Test: `test_post_sources_suffix_confirmation_creates_with_transformed_name`.
- [x] 2.4b RED→GREEN: en `apps/backend/src/mobeats_kb/api/routers/sources.py`, `create_source` MUST **rechazar** una confirmación de sobrescritura recibida por el camino JSON — nunca reutilizar un `source_id` existente ni encolar `ingest_source` contra él. Test en `apps/backend/tests/integration/test_api_endpoints.py`: `test_post_sources_conflict_never_offers_overwrite`, que afirma `overwrite_available: false` en el 409 **y** que una confirmación de sobrescritura enviada a este endpoint se rechaza. Esto convierte la ausencia de sobrescritura en el camino JSON en una **garantía verificada** en lugar de un hueco: sin este test, `overwrite_available = False` es un hardcode que un cambio futuro puede volver condicional sin que nada falle. Ver la nota de contradicción de spec más abajo.
- [x] 2.5 GREEN: cablear el mismo chequeo en `upload_source` (mismo archivo) entre `name = str(name_value)` (`:570`) y `raw_bytes = await file_value.read()` (`:579`), I-DUP-2. Test en `apps/backend/tests/integration/test_upload_source_endpoint.py`: `test_upload_source_duplicate_conflict_detected_before_reading_bytes` (spy de `put_object` con 0 llamadas).
- [x] 2.6 GREEN: mismo archivo, confirmación de sufijo en multipart. Test: `test_upload_source_suffix_confirmation_creates_with_transformed_name`.
- [x] 2.7 Regresión: correr sin modificar los tests existentes de creación de los 5 tipos (`test_post_sources_valid_returns_201`, `test_post_sources_no_auth_returns_401`, `test_post_sources_viewer_returns_403`, `test_post_sources_invalid_config_returns_422` en `test_api_endpoints.py`; escenarios de tamaño/content-type/auth/storage/enqueue en `test_upload_source_endpoint.py`) — deben quedar verdes sin editarse. Nota de ejecución: los *cuerpos* de esos tests no se tocaron; se corrigieron dos *fixtures compartidas* (`_make_mock_sessionmaker` en `test_api_endpoints.py` para stubear `fetchone()->None`, y el default de `name` en `_upload()` de `test_upload_source_endpoint.py` para no colisionar entre tests que comparten el mismo proyecto Postgres module-scoped) — ver "Desviaciones" en el reporte de apply.
- [x] 2.8 RED→GREEN: crear `apps/backend/tests/integration/test_duplicate_name_race.py` con `test_concurrent_same_name_creates_can_both_succeed` (documenta la limitación aceptada regla 7, no un defecto).
- [x] 2.9 Documentar en `CHANGELOG.md`, sección `## [Unreleased]` → `### Deuda técnica / pendientes`: bullet nuevo sobre la carrera TOCTOU (más ancha en multipart que en JSON, ver D-flujo).
- [x] 2.10 GREEN (interino, ver Phase 3): agregar rama en `submitErrorMessageFor` de `apps/frontend/components/organisms/CreateSourceForm.tsx` para `error.type === "https://mobeats.io/problems/duplicate-source-name"` con copy específica (reemplazada por el diálogo en el Commit C). Test en `apps/frontend/tests/unit/components/CreateSourceForm.test.tsx`.
- [x] 2.11 Gate backend: igual que 1.7. Gate frontend (verbatim `lint:frontend`): `cd apps/frontend && npm install --no-audit --no-fund && npm run lint && npm run typecheck`; luego `npm test`.

## Phase 3 — Commit C: punto de decisión frontend (sufijo end-to-end)

- [x] 3.1 Modificar `apps/frontend/lib/api/client.ts`: agregar 5º parámetro opcional `problem?: Record<string, unknown>` a `ApiError`, poblado en la rama `problem+json` existente (D4, `:249-256`). Test en `apps/frontend/tests/unit/lib/api/client.test.ts`.
- [x] 3.2 Modificar `apps/frontend/types/api.ts`: tipos del contrato de conflicto (`existing_source_id`, `existing_source_type`, `overwrite_available`, `suggested_name`).
- [x] 3.3 Eliminar la rama interina 2.10 de `submitErrorMessageFor` en `CreateSourceForm.tsx` (queda reemplazada por el diálogo).
- [x] 3.4 RED→GREEN: crear `apps/frontend/components/molecules/DuplicateNameDialog.tsx` (molécula pura controlada, patrón `DeleteConfirmDialog.tsx`; props: `open, attemptedName, existingSourceType, suggestedName, canOverwrite, onOverwrite, onSaveAsNewVersion, onOpenChange, isPending, hasError, errorStatus, isTimeout`); oculta "Sobrescribir" si `canOverwrite=false` y oculta "Guardar como nueva versión" si `suggestedName` es `null`. Crear `apps/frontend/tests/unit/components/DuplicateNameDialog.test.tsx` con `test_duplicate_dialog_hides_overwrite_when_unavailable`, `test_duplicate_dialog_does_not_import_api_client_directly`.
- [x] 3.5 Modificar `apps/frontend/components/organisms/CreateSourceForm.tsx`: dueño exclusivo del estado de conflicto; en 409 con `problem.type` de duplicado, setear estado y renderizar `DuplicateNameDialog` en vez de `submitErrorMessageFor`.
- [x] 3.6 RED→GREEN: test en `CreateSourceForm.test.tsx`: `test_create_source_form_opens_duplicate_dialog_on_409`.
- [x] 3.7 GREEN: confirmar "nueva versión" reenvía la mutación con `name = suggested_name`. Test: `test_create_source_form_confirm_suffix_resubmits_with_suggested_name`.
- [x] 3.8 RED→GREEN: pre-chequeo no autoritativo contra el caché de `useSources` (`["sources", projectId]`) en `CreateSourceForm.tsx`, misma comparación trim/case-insensitive que el backend. Tests: `test_create_source_form_server_409_overrides_stale_client_cache`, `test_create_source_form_client_precheck_opens_dialog_without_network_call`.
- [x] 3.9 Regresión: los 7 escenarios pre-existentes de `create-source-form-validacion-cliente-espeja-discriminador` (los 4 no-manual sin cambios, `name` requerido, campo de config requerido, submit válido, estado de carga, manual sin archivo, manual con archivo) quedan verdes sin editarse.
- [x] 3.10 Gate frontend: igual que 2.11 (sin cambios backend en este commit).

## Phase 4 — Commit D1a: overwrite backend — primitivo de repunte + validación fail-closed del id

- [x] 4.1 Modificar `apps/backend/src/mobeats_kb/ports/source_repository_port.py`: agregar abstracto `repoint_manual_payload(source_id, project_id, storage_key, config) -> str | None`.
- [x] 4.2 RED→GREEN: implementar en `apps/backend/src/mobeats_kb/infrastructure/persistence/postgres/source_repository.py` (D8): `UPDATE sources SET storage_key=:key, config=CAST(:config AS jsonb), status='queued' WHERE id=:id AND project_id=:pid AND deleted_at IS NULL AND source_type='manual' RETURNING id::text`. Tests en `apps/backend/tests/integration/test_source_repository.py`: repunte exitoso y 0 filas cuando el target está soft-deleteado / es de otro proyecto / no es `manual`.
- [x] 4.3 Modificar `apps/backend/src/mobeats_kb/application/services/source_naming.py`: agregar `StaleOverwriteConflictError` y `resolve_overwrite_target(...)` (D7): parsear/canonicalizar `overwrite_source_id` (`uuid.UUID(value)`, patrón de `sources.py:759-762`); aceptar sólo si coincide con la fila autoritativa de `find_active_by_name` (`source_type='manual'`, `deleted_at IS NULL`); cualquier discrepancia → `StaleOverwriteConflictError` (fail-closed, I-DUP-4: nunca confiar en el id crudo del cliente).
- [x] 4.4 Modificar `apps/backend/src/mobeats_kb/api/error_handlers.py`: rama para `StaleOverwriteConflictError` → 409 con `type=".../duplicate-source-conflict-stale"`, `overwrite_available=false`, sin `suggested_name`.
- [x] 4.5 RED→GREEN: tests en `apps/backend/tests/integration/test_upload_source_endpoint.py`: `test_overwrite_stale_conflict_when_id_not_canonical_uuid`, `test_overwrite_stale_conflict_when_source_id_from_other_project`, `test_overwrite_stale_conflict_when_target_not_manual_type`, `test_overwrite_stale_conflict_when_target_row_missing`. Nota de ejecución: estos son tests de la función PURA `resolve_overwrite_target` (sin I/O, sin cliente HTTP) — nada la invoca todavía (D1b es quien la cablea al router), consistente con el rollback boundary de esta unit.
- [x] 4.6 Documentar junto a `repoint_manual_payload` (docstring) que dos overwrites simultáneos del mismo `source_id` **bloquean** en la UPDATE guardada (sin lock timeout del lado overwrite, a diferencia de DELETE en `source_repository.py`) — riesgo de latencia aceptado, no de corrección.
- [x] 4.7 Documentar en `CHANGELOG.md` → `### Deuda técnica / pendientes`: bullet sobre el bloqueo (no fallo) de overwrites concurrentes del mismo source.
- [x] 4.8 Gate backend: igual que 1.7. Verde: `ruff check`/`ruff format --check` (246 archivos), `mypy src` (122 archivos), `lint-imports` (3 kept/0 broken), suite completa `KB_REQUIRE_INTEGRATION=1 uv run pytest -o addopts=""` → **1159 passed, 1 skipped** (1150 baseline + 9 nuevos: 4 en `test_source_repository.py`, 5 en `test_upload_source_endpoint.py`).

## Phase 5 — Commit D1b: overwrite backend — rama del router

- [x] 5.1 Modificar `apps/backend/src/mobeats_kb/api/routers/sources.py`: en `upload_source`, calcular `overwrite_available = (conflicting.source_type == "manual")` (el endpoint sólo crea `manual`, D6/I-DUP-1); leer `overwrite_source_id` opcional con `form.get(...)` (nunca `Form(...)`, SEV-001, `:460-464`).
- [x] 5.2 Modificar el mismo router: rama de confirmación — subir bytes nuevos, validar con `resolve_overwrite_target` (4.3), llamar `repoint_manual_payload` (txn2, D8); 0 filas → 409 stale **sin encolar**; éxito → `enqueue("ingest_source", source_id=<id de la fila>)`. Ninguna escritura directa a `chunks` ni a `sources.version` en el router (I-DUP-1).
- [x] 5.3 RED→GREEN: test en `test_upload_source_endpoint.py`: `test_manual_multipart_conflict_offers_overwrite_and_suffix`.
- [x] 5.4 RED→GREEN: test en `test_upload_source_endpoint.py`: `test_cross_source_type_conflict_offers_suffix_only` (cubre también el rechazo por tipo distinto de `overwrite-mismo-tipo-y-tier-write`).
- [x] 5.5 RED→GREEN: test en `test_upload_source_endpoint.py`: `test_analyst_write_tier_can_confirm_overwrite` (confirma `Action.WRITE`, no `Action.DELETE`, D10).
- [x] 5.6 RED→GREEN: tests en `test_upload_source_endpoint.py`: `test_overwrite_does_not_insert_new_source_row`, `test_overwrite_enqueues_with_existing_source_id`, `test_upload_source_overwrite_confirmation_reuses_existing_source_id` (contrato del endpoint, `api-endpoints` spec), `test_overwrite_same_filename_issues_no_delete_call`, `test_overwrite_filename_change_retains_previous_raw_object` (retención D9, sin código de limpieza nuevo).
- [x] 5.7 GREEN: en `create_source` (JSON), `overwrite_available` permanece **hardcodeado en `False`** — agregar test defensivo explícito de que una confirmación de overwrite por JSON no reutiliza `source_id` (ver nota de contradicción de spec, sección final). Test en `apps/backend/tests/integration/test_api_endpoints.py`: `test_json_manual_conflict_offers_suffix_only`.
- [x] 5.8 RED→GREEN: test en `test_api_endpoints.py`: `test_non_manual_conflict_offers_suffix_only`.
- [x] 5.9 RED→GREEN: extender `apps/backend/tests/integration/test_ingest_delete_race.py` con `test_overwrite_racing_committed_delete_aborts_via_fences` (Fence A/B abortan sin tocar chunks; DELETE ya commiteado → repunte devuelve 0 filas → 409 sin encolar).
- [x] 5.10 RED→GREEN: extender `apps/backend/tests/integration/test_reingestion.py` con `test_upload_overwrite_end_to_end_triggers_reingestion_soft_delete` (Postgres real: 5 chunks activos → `deleted_at` no nulo, chunks nuevos, `version` incrementado).
- [x] 5.11 Gate backend: `ruff check`/`ruff format --check` (246 archivos), `mypy src` (122 archivos), `lint-imports` (3 kept/0 broken) — todos verdes. Nota de ejecución: por directiva del orquestrador (cortar wall-clock), esta unit corrió los 4 archivos focalizados en vez de la suite completa: `test_upload_source_endpoint.py` (25/25), `test_api_endpoints.py` (26/26), `test_ingest_delete_race.py` (6/6, incluyendo el nuevo), `test_reingestion.py` (9/9, incluyendo el nuevo) — los 4 sin líneas removidas (`git diff | grep "^-"` = 0 en los 2 últimos). La suite completa la corre el orquestador una sola vez después de este batch.

## Phase 6 — Commit D2: overwrite frontend

- [x] 6.1 Modificar `apps/frontend/lib/api/useUploadSource.ts`: `overwrite_source_id` opcional en `UploadSourceVariables`, agregado al `FormData` cuando está presente. Test en `apps/frontend/tests/unit/lib/api/useUploadSource.test.ts`.
- [x] 6.2 Modificar `apps/frontend/components/molecules/DuplicateNameDialog.tsx`: ejercitar el botón "Sobrescribir" visible cuando `canOverwrite=true` (estructura ya creada en 3.4). Extender `DuplicateNameDialog.test.tsx` con el caso `canOverwrite=true`. Nota de ejecución: el componente y su test `test_duplicate_dialog_shows_overwrite_when_available` YA existían completos desde el Commit C — cero cambios de código en este archivo en D2; se verificó por inspección + `git status` que la tarea ya estaba satisfecha.
- [x] 6.3 RED→GREEN: modificar `apps/frontend/components/organisms/CreateSourceForm.tsx`: confirmar "Sobrescribir" reenvía `useUploadSource` con `overwrite_source_id` = id de la fuente en conflicto. Test en `CreateSourceForm.test.tsx`: `test_create_source_form_confirm_overwrite_resubmits_targeting_existing_source`. También cubierto (no estaba en la tabla de tareas original, agregado por necesidad de diseño): manejo del conflicto *stale* (409 `type=".../duplicate-source-conflict-stale"`, D7 corregido) — nunca abre `DuplicateNameDialog`, copy propia vía `submitErrorMessageFor`, nunca reintenta ni cae a un create normal; y el caso `suggested_name: null` + `overwrite_available: false` (ambas acciones ocultas, cubierto contra un 409 real, no sólo contra el diálogo aislado).
- [x] 6.4 Gate frontend: igual que 2.11 (sin cambios backend en este commit). Ejecutado de forma focalizada por directiva de rendimiento del orquestrador: `useUploadSource.test.ts` (11/11), `CreateSourceForm.test.tsx` (66/66), `DuplicateNameDialog.test.tsx` (15/15) = 92/92; `npm run typecheck` limpio; `npm run lint` limpio (1 warning preexistente no relacionado en `chat/page.tsx`). `npm run test:coverage` corrido una vez de más (no requerido): 475 passed, 2 skipped, cobertura 86.95/82.54/87.16/88.70 (mejora sobre 86.84/82.68/86.54/88.42 de D1b en Stmts/Funcs/Lines; Branches -0.14pp, dentro de ruido). Suite completa backend NO corrida en este commit (D2 no toca backend) — pendiente de la corrida única y autoritativa del orquestador post-batch.

---

## Cobertura requisito → tarea → archivo

| Requirement (spec) | Scenario / pytest·vitest | Tarea | Archivo |
|---|---|---|---|
| coincidencia-de-duplicado-por-nombre-normalizado | `test_duplicate_lookup_trims_and_lowercases_before_matching` | 1.2/1.3 | `infrastructure/persistence/postgres/source_repository.py` |
| coincidencia-de-duplicado-por-nombre-normalizado | `test_soft_deleted_source_does_not_count_as_duplicate` | 1.2/1.3 | `infrastructure/persistence/postgres/source_repository.py` |
| coincidencia-de-duplicado-por-nombre-normalizado | `test_duplicate_lookup_query_never_selects_config_column` | 1.2/1.3 | `infrastructure/persistence/postgres/source_repository.py` |
| politica-de-resolucion-por-tipo | `test_manual_multipart_conflict_offers_overwrite_and_suffix` | 5.3 | `api/routers/sources.py` |
| politica-de-resolucion-por-tipo | `test_json_manual_conflict_offers_suffix_only` | 5.7 | `api/routers/sources.py` |
| politica-de-resolucion-por-tipo | `test_non_manual_conflict_offers_suffix_only` | 5.8 | `api/routers/sources.py` |
| politica-de-resolucion-por-tipo | `test_cross_source_type_conflict_offers_suffix_only` | 5.4 | `api/routers/sources.py` |
| sobrescritura-reutiliza-source-id-sin-mutacion-directa | `test_overwrite_does_not_insert_new_source_row` | 5.6 | `api/routers/sources.py` |
| sobrescritura-reutiliza-source-id-sin-mutacion-directa | `test_overwrite_enqueues_with_existing_source_id` | 5.6 | `api/routers/sources.py` |
| sobrescritura-reutiliza-source-id-sin-mutacion-directa | `test_overwrite_racing_committed_delete_aborts_via_fences` | 5.9 | `tests/integration/test_ingest_delete_race.py` |
| overwrite-mismo-tipo-y-tier-write | `test_analyst_write_tier_can_confirm_overwrite` | 5.5 | `api/routers/sources.py` |
| overwrite-mismo-tipo-y-tier-write | (rechazo cross-type) `test_cross_source_type_conflict_offers_suffix_only` | 5.4 | `api/routers/sources.py` |
| sufijo-incremental-recolisionado | `test_suffix_picks_first_free_candidate` | 1.5/1.6 | `application/services/source_naming.py` |
| sufijo-incremental-recolisionado | `test_suffix_recollision_advances_to_next_candidate` | 1.5/1.6 | `application/services/source_naming.py` |
| raw-s3-anterior-se-conserva-siempre | `test_overwrite_same_filename_issues_no_delete_call` | 5.6 | `api/routers/sources.py` |
| raw-s3-anterior-se-conserva-siempre | `test_overwrite_filename_change_retains_previous_raw_object` | 5.6 | `api/routers/sources.py` |
| limitacion-aceptada-carrera-toctou | `test_concurrent_same_name_creates_can_both_succeed` | 2.8 | `tests/integration/test_duplicate_name_race.py` |
| limitacion-aceptada-carrera-toctou (documentación) | — | 2.9 | `CHANGELOG.md` |
| post-projects-sources | `test_post_sources_duplicate_name_returns_409_conflict_contract` | 2.3 | `api/routers/sources.py`, `api/error_handlers.py` |
| post-projects-sources | `test_post_sources_suffix_confirmation_creates_with_transformed_name` | 2.4 | `api/routers/sources.py` |
| post-projects-sources | `test_post_sources_conflict_never_offers_overwrite` (JSON) | 2.4b | `apps/backend/src/mobeats_kb/api/routers/sources.py` · `apps/backend/tests/integration/test_api_endpoints.py` |
| post-projects-sources | `test_post_sources_valid_returns_201`/`_401`/`_403`/`_422` (regresión) | 2.7 | `tests/integration/test_api_endpoints.py` |
| multipart-upload-manual-source | `test_upload_source_duplicate_conflict_detected_before_reading_bytes` | 2.5 | `api/routers/sources.py` |
| multipart-upload-manual-source | `test_upload_source_overwrite_confirmation_reuses_existing_source_id` | 5.6 | `api/routers/sources.py` |
| multipart-upload-manual-source | `test_upload_source_suffix_confirmation_creates_with_transformed_name` | 2.6 | `api/routers/sources.py` |
| multipart-upload-manual-source | resto de escenarios pre-existentes (regresión) | 2.7 | `tests/integration/test_upload_source_endpoint.py` |
| overwrite-es-primer-disparador-de-produccion | `test_upload_overwrite_end_to_end_triggers_reingestion_soft_delete` | 5.10 | `tests/integration/test_reingestion.py` |
| create-source-form-validacion-cliente-espeja-discriminador | `test_create_source_form_opens_duplicate_dialog_on_409` | 3.6 | `components/organisms/CreateSourceForm.tsx` |
| create-source-form-validacion-cliente-espeja-discriminador | `test_create_source_form_confirm_overwrite_resubmits_targeting_existing_source` | 6.3 | `components/organisms/CreateSourceForm.tsx` |
| create-source-form-validacion-cliente-espeja-discriminador | `test_create_source_form_confirm_suffix_resubmits_with_suggested_name` | 3.7 | `components/organisms/CreateSourceForm.tsx` |
| create-source-form-validacion-cliente-espeja-discriminador | 7 escenarios pre-existentes (regresión) | 3.9 | `tests/unit/components/CreateSourceForm.test.tsx` |
| duplicate-name-dialog-molecule-pura-controlada | `test_duplicate_dialog_hides_overwrite_when_unavailable` | 3.4 | `components/molecules/DuplicateNameDialog.tsx` |
| duplicate-name-dialog-molecule-pura-controlada | `test_duplicate_dialog_does_not_import_api_client_directly` | 3.4 | `components/molecules/DuplicateNameDialog.tsx` |
| precheck-cliente-no-autoritativo-via-cache-de-usesources | `test_create_source_form_server_409_overrides_stale_client_cache` | 3.8 | `components/organisms/CreateSourceForm.tsx` |
| precheck-cliente-no-autoritativo-via-cache-de-usesources | `test_create_source_form_client_precheck_opens_dialog_without_network_call` | 3.8 | `components/organisms/CreateSourceForm.tsx` |

**Resultado de la verificación de cobertura**: 33 de 34 filas de la tabla mapean a una tarea con archivo concreto. La única excepción es intencional y está documentada abajo, no es un olvido.

### Contradicción de spec — RESUELTA 2026-08-12, spec corregido

> **Resolución aplicada.** Se corrigió `specs/api-endpoints/spec.md` en el requirement
> `post-projects-sources`, en los **dos** lugares donde vivía la contradicción: la prosa normativa
> y el escenario. En lugar de simplemente retirarlos, se reemplazaron por la **afirmación inversa y
> testeada** — `overwrite_available` MUST ser `false` en el camino JSON para todos los tipos, y una
> confirmación de sobrescritura recibida ahí MUST ser rechazada — cubierta por la tarea **2.4b**
> (`test_post_sources_conflict_never_offers_overwrite`).
>
> Se eligió invertir en lugar de borrar porque borrar deja un hueco: la tarea 2.4 hardcodea
> `overwrite_available = False`, y sin un test que lo afirme, un cambio futuro puede volverlo
> condicional sin que nada falle. La ausencia de sobrescritura en este camino pasa a ser una
> garantía verificada.
>
> La fila correspondiente de la tabla de cobertura pasó de **BLOQUEADO** a mapear la tarea 2.4b, así
> que la cobertura es **34/34**.
>
> **Lección de proceso registrada**: la nota original nombraba la prosa Y el escenario en la misma
> oración. La primera pasada de corrección arregló sólo el escenario y dejó la prosa afirmando lo
> contrario — un spec auto-contradictorio nuevo. Cuando un hallazgo enumera varios sitios, hay que
> verificar cada uno por separado antes de declararlo resuelto.

El diagnóstico original, conservado como registro:

`specs/api-endpoints/spec.md`, requirement `post-projects-sources`, contiene el párrafo *"Si la
solicitud confirma sobrescritura de una fuente `manual` existente (mismo `source_type`), MUST
reutilizar el `source_id`..."* y su escenario *"POST /projects/{id}/sources confirmando
sobrescritura reutiliza el source_id existente"* (`test_post_sources_overwrite_confirmation_reuses_existing_source_id`)
aplicados al **endpoint JSON**. Esto contradice:

- La propia tabla de `source-duplicate-detection` (`politica-de-resolucion-por-tipo`): `manual | manual | JSON → No (solo sufijo)`.
- `design.md` D6: *"overwrite_available es false para TODO el camino JSON, incluido manual"* — un
  overwrite por JSON no trae bytes nuevos y haría fallar al worker en `get_object`.
- La decisión bloqueada #4 de este cambio: *"overwrite ONLY for manual via the multipart path"*.

El escenario multipart equivalente (`test_upload_source_overwrite_confirmation_reuses_existing_source_id`,
requirement `multipart-upload-manual-source`) ya cubre esta capacidad correctamente — todo indica
que el párrafo/escenario de `post-projects-sources` es un error de copia entre ambos requirements
al redactar el delta. **No se crea tarea para implementarlo**: hacerlo violaría la decisión
bloqueada #4 y reintroduciría el modo de falla que D6 identificó. Se recomienda corregir
`specs/api-endpoints/spec.md` (retirar el párrafo y el escenario de `post-projects-sources`) en
una pasada de `sdd-spec` antes de archivar este cambio.

### Limitaciones aceptadas documentadas (no silenciadas)

| Limitación | Tarea de código | Tarea de documentación |
|---|---|---|
| Carrera TOCTOU (más ancha en multipart que en JSON) | 1.4 (docstring), 2.8 (test que prueba el comportamiento aceptado) | 2.9 (`CHANGELOG.md`) |
| `FOR UPDATE` bloqueante en dos overwrites simultáneos del mismo source | 4.6 (docstring) | 4.7 (`CHANGELOG.md`) |
| Objeto raw anterior retenido sin purga (D9) | 5.6 (test) | Ya documentado en `proposal.md`/`design.md`, sin código de limpieza por decisión del usuario |
