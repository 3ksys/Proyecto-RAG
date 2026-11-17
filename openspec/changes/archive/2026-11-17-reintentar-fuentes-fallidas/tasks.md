# Tasks — `reintentar-fuentes-fallidas`

Carril **Medio** (capability nueva que cruza backend, aplicación, comando de operación y frontend; sin
migración, sin auth/RLS nueva, sin clave de permiso nueva): spec + tasks, sin `design.md`; el diseño
está resuelto en `proposal.md` y en los 3 deltas de `specs/`. **Dos lotes por clúster de
dependencias**, con checkpoint del orquestador entre ambos. Rama `feat/reintentar-fuentes-fallidas`.

- **Strict TDD**: cada unidad arranca con su test en RED observado (fallo por aserción o por símbolo
  ausente, nunca por error de colección no buscado) y recién después GREEN. Los tests se nombran
  **exactamente** como los citan los escenarios de los deltas.
- **Prohibido** `git stash` y `git checkout --` sobre el árbol. No se commitea dentro de apply.
- EOL por archivo: los nuevos son LF; antes de editar uno existente, mirar su EOL y preservarlo.
  Verificar con `git diff --stat` que el conteo sea proporcional al cambio.
- **Check normativo**: borrar o reemplazar comportamiento exige grepear `openspec/specs/**` por el
  símbolo o el texto reemplazado antes de editar.
- Integración (marcada **[Docker]**): `docker version` antes, y correr con `KB_REQUIRE_INTEGRATION=1`
  para que un salteo sea fallo.
- Copia de UI en **voseo**; prosa de openspec en español neutro.

## Review Workload Forecast

| Campo | Valor |
|---|---|
| Líneas cambiadas (estimadas) | ~1700-2300 (lote 1 ~900-1200, lote 2 ~800-1100); ~65% tests |
| Riesgo de presupuesto 400 líneas | High — aceptado: PR único (`size:exception`, preferencia del usuario) |
| PRs encadenados | No |
| División sugerida | PR único sobre `dev` |
| Estrategia de entrega | single-pr |
| Estrategia de cadena | size-exception |

Decision needed before apply: Yes
Chained PRs recommended: No
Chain strategy: size-exception
400-line budget risk: High

`Decision needed before apply: Yes` porque `single-pr` exige confirmar `size:exception`; es la
preferencia vigente del usuario, así que el orquestador solo la registra.

### Unidades de trabajo sugeridas

| Unidad | Objetivo | PR | Test dirigido | Arnés de runtime | Frontera de rollback |
|---|---|---|---|---|---|
| Lote 1 | Backend: clasificador + allowlist en aplicación, puerto + adapter, caso de uso, endpoint, comando | único | Fase 1.11 | `test_retry_source_endpoint.py` y `test_source_repository_retry.py` contra Postgres real; `--dry-run` del comando contra el stack local | `application/services/failure_codes.py`, `application/use_cases/retry_failed_source.py`, `ports/source_repository_port.py`, `postgres/source_repository.py`, `api/routers/sources.py`, `infrastructure/ops/reenqueue_failed_sources.py` |
| Lote 2 | Frontend: copia, botón por fila, `useRetrySource`, alerta del panel, «Actualizar fuentes» | único | Fase 2.9 | render de `/sources` en el stack local: reintentar una fila `failed` y ver «En cola» tras la invalidación | `SourceList.tsx`, `SourceTableRow.tsx`, `lib/api/useRetrySource.ts`, `SourcesPanel.tsx`, `SourcesFilterBar.tsx`, `app/(app)/sources/page.tsx` |

| Lote | Unidades | Tamaño estimado | Por qué este corte |
|---|---|---|---|
| 1 | 11 (1.1-1.11; 8 de código, 3 de verificación) | ~200-240k tokens: cerca del techo | Todo depende del módulo de códigos (1.1) y de los métodos del puerto (1.3). Si se acerca al techo, **1.8 (comando)** pasa al inicio del lote 2: solo comparte con el resto el caso de uso |
| 2 | 9 (2.1-2.9; 7 de código, 2 de verificación) | ~170-220k tokens | Depende del backend solo por el contrato HTTP, que ya está fijado en el delta de `api-endpoints` |

**Paralelización (`9_parallel_writers`) — candidata, NO decidida.** Los dos lotes tocan árboles
disjuntos (`apps/backend` / `apps/frontend`) y cada uno supera el piso de ~4 unidades, así que el
costo de merge es ~0 (lo único compartido —`CHANGELOG.md`, `pendientes.md`— está en la fase 4, después
del merge). A favor: ~40-50% menos wall clock de apply. En contra: se pierde el checkpoint del
orquestador entre lotes (el que atrapó errores de planificación en ciclos anteriores), hay que montar
worktrees, y los sets dirigidos de los dos lotes NO deben correr a la vez con suites pesadas (vitest
pierde workers por contención). Si se paraleliza, la fila de métricas MUST llevar `--note` con
detalle.

## Fase 1 — Lote 1: backend

- [x] 1.1 **Clasificador + allowlist a aplicación** (`ingestion-pipeline` §reintento-de-fuente-fallida).
  RED en `tests/unit/test_retry_failed_source_use_case.py` (nuevo):
  `test_retryable_failure_codes_are_exactly_the_closed_allowlist`. **Cambia**:
  `test_failure_code_classifies_the_closed_set` (`tests/unit/test_list_sources_endpoint.py`) importa
  desde `application/services/`. GREEN: `application/services/failure_codes.py` con `failure_code()` y
  `RETRYABLE_FAILURE_CODES` (frozenset de seis); `_failure_code` sale del router (sin alias de
  compatibilidad). Reapuntar los demás importadores: `test_ingest_drive_source.py`,
  `test_run_ingest_source_failure_classification.py`, `test_run_ingest_source_throttling_retry.py`,
  `tests/integration/test_reconcile_orphaned_sources.py`. Check normativo: grepear `_failure_code` en
  `openspec/specs/**`.
- [x] 1.2 **Referencias rancias al clasificador**: docstrings/comentarios en `api/schemas/sources.py:242`,
  `application/use_cases/ingest_document.py`, `application/use_cases/sync_drive_corpus.py`,
  `api/routers/sources.py`.
- [x] 1.3 **Puerto** (`ports/source_repository_port.py`): `find_retry_candidate(source_id, collection_id)`
  (status + diagnóstico, o `None`), `requeue_failed(source_id, collection_id)` (devuelve diagnóstico
  previo + campos del payload, o `None`), `restore_failed(source_id, previous_diagnostic)`. Implementar
  los abstractos en el doble de `tests/unit/test_source_naming.py`.
- [x] 1.4 **[Docker] Adapter Postgres**. RED en `tests/integration/test_source_repository_retry.py`
  (nuevo): `test_conditional_requeue_flips_only_a_live_failed_source_of_that_collection`. GREEN en
  `infrastructure/persistence/postgres/source_repository.py`: CTE `UPDATE … WHERE status='failed' AND
  deleted_at IS NULL AND collection_id=:c` que quita `config.error` y devuelve el diagnóstico **previo**
  (leído en la CTE, no del `RETURNING` post-update); restore condicional a `status='queued'`.
- [x] 1.5 **Caso de uso** (`application/use_cases/retry_failed_source.py`). RED en
  `test_retry_failed_source_use_case.py`: `test_retry_use_case_commits_the_flip_before_enqueueing`,
  `test_retry_use_case_refuses_a_non_retryable_code_without_enqueueing`,
  `test_retry_use_case_restores_the_previous_diagnostic_when_enqueue_fails`,
  `test_an_accepted_retry_logs_ids_and_previous_code_without_customer_content` (logger raíz real, **no**
  `caplog`). GREEN: lee candidato → `None` = no encontrado, no `failed` = no reintentable-por-estado,
  código fuera de la allowlist = rechazo **sin escribir**; flip; re-clasifica el diagnóstico previo
  devuelto (guarda de carrera: si no es reintentable, restaura y rechaza); commit; encola con payload
  igual al del alta; si falla, restaura y propaga. Errores tipados propios, sin importar `api`/infra.
- [x] 1.6 **[Docker] Endpoint** `POST /collections/{collection_id}/sources/{source_id}/retry`
  (`api-endpoints` §post-retry). RED en `tests/integration/test_retry_source_endpoint.py` (nuevo):
  `test_retry_flips_a_retryable_failed_source_to_queued_and_enqueues_its_ingest_job`,
  `test_retry_of_a_source_that_is_not_failed_returns_409_and_enqueues_nothing`,
  `test_retry_of_a_non_retryable_failure_code_returns_409_and_leaves_the_source_failed` (seis códigos),
  `test_retry_returns_404_for_an_unparseable_unknown_deleted_or_foreign_collection_source`,
  `test_retry_returns_404_for_a_source_of_another_org`,
  `test_retry_restores_failed_with_the_previous_diagnostic_when_enqueue_fails`. GREEN en
  `api/routers/sources.py`: `require_admin_subject()`, UUID inválido → 404 sin tocar la base (como el
  `DELETE`), 202 `CreateSourceResponse` con id canónico de la fila, 409/503.
- [x] 1.7 **[Docker] Guards de ruta**. **Cambian**: `_EXPECTED` de
  `tests/unit/test_sources_routes_require_admin_subject.py` suma la ruta (anti-vacuidad: ≥7) y
  `test_a_member_is_refused_on_every_sources_and_drive_sync_route`
  (`tests/integration/test_sources_admin_subject_gate.py:289`) suma su parámetro.
- [x] 1.8 **[Docker] Comando de operación** (§comando-de-reencolado). RED en
  `tests/integration/test_reenqueue_failed_sources.py`:
  `test_reenqueue_reports_a_non_retryable_failure_code_as_not_eligible`; los cuatro existentes siguen
  verdes. GREEN: `infrastructure/ops/reenqueue_failed_sources.py` reusa el caso de uso y la allowlist;
  borra su SQL de flip/restore y el import del router de `api/` (queda `get_settings`, ver RISK-001). Revisar `tests/unit/test_reenqueue_failed_sources.py`
  (contrato CLI) por referencias a los símbolos borrados.
- [x] 1.9 **Estáticos backend** (desde `apps/backend`, verbatim de `.gitlab/ci/lint.yml`):
  `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`, `uv run lint-imports`.
- [x] 1.10 **Barrido**: `grep -rn "_failure_code\|routers.sources import" apps/backend` sin `head`,
  cero importadores del nombre viejo.
- [x] 1.11 **Set dirigido**: `uv run pytest --no-cov` sobre los archivos de 1.1-1.8 más todo test que
  grepee `failure_code`, `SourceRepositoryPort`, `reenqueue_failed_sources` o `require_admin_subject`.
  No pipear: leer el exit code real.

**Checkpoint del orquestador** antes del lote 2.

## Fase 2 — Lote 2: frontend

- [x] 2.1 **Allowlist + copia** (`sources-management` §failed-source-shows-reason). RED en
  `apps/frontend/tests/unit/SourceList.test.tsx`: `test_frontend_retryable_failure_codes_mirror_the_backend_allowlist`,
  `test_failure_reason_mentions_retry_exactly_for_the_retryable_codes` (`it.each`),
  `test_failure_reason_timeout_failed_offers_retry_but_still_names_size_and_splitting` (**reemplaza**
  a `test_failure_reason_timeout_failed_blames_size_and_never_promises_a_plain_retry`). **Cambian**:
  `test_failure_reason_persistence_failed_is_actionable_not_generic` (`/reintentar/`, sin
  `/sobrescribir/`), `test_failure_reason_embedding_throttled_never_sends_to_overwrite_or_claims_the_file_was_read`
  (`/reintentar/`, deja de exigir `/equipo/`). GREEN en `SourceList.tsx`: exportar
  `RETRYABLE_FAILURE_CODES` (único lugar); copias de los seis apuntan a «Reintentar»; `storage_failed`
  conserva "si vuelve a pasar, avisale al equipo"; reescribir los comentarios rancios de
  `storage_failed` (`:152-154`) y `timeout_failed` (`:157-168`: el timeout puede venir de esperas por
  saturación, I-11). Check normativo: grepear el nombre del test reemplazado en `openspec/specs/**`.
- [x] 2.2 **Botón por fila** (§fila-fallida-reintentable-ofrece-reintentar). RED en
  `tests/unit/components/SourceTableRow.test.tsx`:
  `test_retryable_failed_row_shows_a_retry_button_named_after_the_document_and_passes_its_id`,
  `test_no_retry_button_for_non_failed_rows_non_retryable_codes_or_without_onRequestRetry`,
  `test_retry_button_is_disabled_with_a_spinner_while_the_row_is_retrying`,
  `test_source_table_row_renders_eight_cells_when_only_onRequestRetry_is_supplied`. GREEN en
  `components/molecules/SourceTableRow.tsx`: props `onRequestRetry`/`isRetrying`, `Acciones` si hay
  cualquiera de los dos callbacks, una línea; docstrings de `SourceTableRow.tsx`/`SourcesTable.tsx`.
- [x] 2.3 **Hook** (§reintento-desde-el-panel). RED en `tests/unit/lib/api/useRetrySource.test.ts`
  (nuevo): `test_use_retry_source_posts_to_the_retry_route_and_invalidates_that_collections_sources`,
  `test_use_retry_source_invalidates_on_409_and_for_every_overlapping_mutate` (`QueryClient` real).
  GREEN: `lib/api/useRetrySource.ts`, `mutationKey ["retry-source"]`, `onSettled` a nivel hook.
- [x] 2.4 **Cableado del panel + alerta**. RED en `tests/unit/SourcesPanel.test.tsx`:
  `test_retry_pending_state_is_per_row_and_derived_from_mutation_state`,
  `test_retry_error_shows_a_panel_alert_with_distinct_409_503_and_generic_copy`,
  `test_row_retry_button_name_does_not_collide_with_the_collection_reload_retry`,
  `test_a_retried_row_shows_the_server_status_after_invalidation_without_polling`. GREEN en
  `SourcesPanel.tsx`: gate `useIsAdminSubject()`, pendiente vía `useMutationState` filtrado por
  `source_id`, panel `role="alert"` nuevo (no `DeleteConfirmDialog`), último reintento, sin botón
  `Reintentar`; pasar props también por `renderList`.
- [x] 2.5 **Barra** (§boton-actualizar-fuentes). RED en `tests/unit/components/SourcesFilterBar.test.tsx`:
  `test_refresh_button_sits_right_after_the_collections_select_and_calls_onRefresh`,
  `test_refresh_button_is_disabled_with_a_spinner_while_refreshing`. GREEN en `SourcesFilterBar.tsx`.
- [x] 2.6 **Página** `app/(app)/sources/page.tsx`. RED en `tests/unit/app/sources-page.test.tsx`:
  `test_refresh_invalidates_only_the_sources_queries`, `test_refresh_preserves_filters_page_and_selection`,
  `test_with_the_failed_filter_a_retried_row_leaves_the_view_after_refetch`. GREEN: invalidar prefijo
  `["sources"]`, `isRefreshing` desde `useIsFetching({queryKey:["sources"]})`.
- [x] 2.7 **Comentario de tipos**: `SourceSummary` en `apps/frontend/types/api.ts` nombra los reintentables.
- [x] 2.8 **Estáticos frontend** (desde `apps/frontend`, verbatim de `lint:frontend`): `npm run lint`,
  `npm run typecheck`, `npm run typecheck:e2e`.
- [x] 2.9 **Set dirigido**: `npm run test --` con los archivos de 2.1-2.6, `SourcesPanel.retry-integration.test.tsx`,
  `SourcesTable.test.tsx`, `useDeleteSource.test.ts`, y los guards transversales `token-ledger.test.ts`,
  `components/text-field.test.tsx`, `token-contrast.test.ts`, `no-light-mode-tokens.test.ts`,
  `no-viewport-height-in-app-shell-pages.test.ts`. Contar archivos con aserciones (vitest sale 0 sin
  workers si la letra de unidad del cwd está en minúscula).

## Fase 3 — Mutación (al final, contra el código que se embarca)

Backup con `cp` re-tomado justo antes de cada mutante, hash antes de mutar y después de revertir. Muerto
= **exit 1 por aserción**; exit 2 no prueba nada. Si una corrección toca el archivo, se re-corre.

- [x] 3.1 M1 allowlist: agregar `parse_failed` / quitar el chequeo en el caso de uso (debe morir en
  1.5 y en 1.6 **[Docker]**).
- [x] 3.2 M2-M4 predicado del flip, uno por vez: sin `status='failed'`, sin `deleted_at IS NULL`, sin
  `collection_id`. Solo mueren contra Postgres real (1.4, **[Docker]**).
- [x] 3.3 M5 restore: quitar la restauración ante fallo de encolado / restaurar sin diagnóstico.
- [x] 3.4 M6 dependencia de la ruta: `require_admin_subject()` → `require()` (debe morir en 1.7).
- [x] 3.5 M7 log `.info` → `.debug`; M8 frontend: `onSettled` → `onSuccess` en el hook; M9 refresco
  invalida `[]` en vez de `["sources"]`.

## Fase 4 — Gates y cierre

- [x] 4.1 `docs/planning/pendientes.md`: cerrar I-09 (reclasificado a Medio, ver `proposal.md`) y anotar
  en I-11 que `timeout_failed` ya es reintentable.
- [x] 4.2 `CHANGELOG.md` `[Unreleased]`: `Added` (reintento por fila, «Actualizar fuentes»), `Changed`
  (comando de operación: solo códigos reintentables; copia de los seis códigos).
- [x] 4.3 `python scripts/check-spec-citations.py` y `task ci:validate`.
- [x] 4.4 Estáticos backend y frontend otra vez (1.9, 2.8).
- [x] 4.5 **Suite completa, una vez** **[Docker]**: backend `uv run pytest --no-cov -m "not memory"`
  partido por lista ordenada de archivos, y `uv run pytest -v -o addopts="" -m memory` aparte (verbatim
  de `.gitlab/ci/test.yml`); frontend `npm run test`, **sin** correr en paralelo con el backend.
  **Corrida en CI, no local** (reconciliado al archivar, 2026-11-17, con autorización del
  orquestador): la corrida local se cortó tras el chunk c00 por timeouts del health-check de
  OpenSearch, ajenos al cambio. Evidencia: pipeline 12804 (push de la rama, `9f584d5d`) —
  `test:backend` (job 62090) «4283 passed, 2 skipped, 26 deselected in 1090.55s»,
  `test:backend:memory` (62091, 1593 s), `test:frontend` (62092, 576 s), `test:e2e` (62093),
  `lint:backend`, `lint:frontend` y `lint:spec-citations` en verde—; y pipeline 12806 (merge a
  `dev`, `e70f26f3`) — los mismos jobs de test en verde otra vez (62105-62108), luego build y
  `deploy:dev` (62117) en verde. Ver `apply-progress.md` §Fase 4.
