# Tareas: Inventario de documentos por cliente

Carril **Grande** (migración + RLS + superficie de descarga). Strict TDD: en cada unidad, primero
los tests citados en ROJO (ejecutados y fallando por la razón correcta), luego la implementación.
Rutas backend relativas a `apps/backend/src/mobeats_kb/` y `apps/backend/tests/`; frontend a
`apps/frontend/`. Marcas: **[D]** requiere Docker (`docker version` antes del batch;
`KB_REQUIRE_INTEGRATION=1`), **[M]** mutación OBLIGATORIA (se corre al final, en 7.1, después de los gates).

## Review Workload Forecast

| Campo | Valor |
|---|---|
| Líneas cambiadas estimadas | ~8.000–12.000 (≈3.800 de producción; tests 60-70%) |
| Archivos | ~30 de producción (≈19 nuevos) + ~35 de tests + chart + docs |
| Riesgo del presupuesto de 400 líneas | High |
| PRs encadenados recomendados | No (el usuario exige PR único) |
| División sugerida | PR único con `size:exception` |
| Estrategia de entrega | exception-ok |
| Estrategia de cadena | size-exception |

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: size-exception
400-line budget risk: High

### Batches de apply (checkpoint del orquestador entre batches)

| Batch | Unidades | Depende de | Docker | Comando dirigido (desde `apps/backend`, `uv run pytest --no-cov …`) | Arnés de runtime | Frontera de rollback |
|---|---|---|---|---|---|---|
| B1 Persistencia y dominio | 5 | — | Sí | `tests/unit/domain tests/unit/services/test_client_attribution.py tests/integration/test_client_catalog_migration.py tests/integration/test_client_catalog_repository.py tests/integration/test_client_inventory_reader.py` (rutas explícitas, sin `-k`: el filtro por nombre dejaba fuera los tests de la guarda y de la normalización) | `alembic upgrade head` + `downgrade c8d9e0f1a2b3` en testcontainer | migración + `domain/…/client_name.py` + 2 repos/reader |
| B2 Extracción | 5 | B1 | Sí | `tests/unit/use_cases/test_extract_source_clients.py tests/unit/test_extract_source_clients_job.py tests/unit/test_run_ingest_source_client_extraction_enqueue.py tests/unit/test_backfill_client_catalog.py tests/unit/test_client_attribution_sample.py tests/integration/test_client_extraction.py` + regresión: los de B1, `tests/unit/test_alembic_single_head.py` y los archivos que tocan `ingest.py` / `worker_settings.py` (rutas explícitas, sin `-k`: con `-k` solo, `ingest_` arrastraba decenas de tests ajenos y el nombre no garantiza cubrir los propios) | `python -m mobeats_kb.infrastructure.ops.backfill_client_catalog --dry-run` contra stack local | job, hook de ingesta, 2 CLIs |
| B3 Intent `inventory` | 6 | B1 | Sí | `tests/unit/rag/test_query_analyzer_inventory.py tests/unit/rag/test_query_analyzer_node.py tests/unit/rag/test_rag_state.py tests/unit/rag/test_client_inventory_node.py tests/unit/rag/test_build_graph.py tests/unit/rag/test_build_graph_inventory.py tests/unit/rag/test_aggregate_decline_node.py tests/unit/rag/test_aggregate_guard_node.py tests/unit/rag/test_aggregate_guard_near_miss.py tests/unit/rag/test_aggregate_guard_telemetry.py tests/unit/rag/test_turn_provenance.py tests/unit/observability/test_conditional_routing_spans.py tests/unit/observability/test_pipeline_span.py tests/unit/observability/test_rag_node_spans.py tests/unit/observability/test_span_nesting.py tests/unit/test_query_tuning.py tests/unit/test_query_turn_inventory_wiring.py tests/unit/test_query_router_conversation.py tests/unit/test_turn_abandoned_at_shutdown.py tests/unit/test_evaluate_intents.py tests/unit/test_evaluate_answers_runner.py tests/unit/test_evaluate_answers_cli.py tests/unit/test_rag_evaluation_cleanup.py tests/unit/use_cases/test_query_knowledge_use_case.py tests/unit/use_cases/test_validate_test_case_use_case.py tests/integration/test_inventory_query.py tests/integration/test_query_turn.py tests/integration/test_query_endpoint.py tests/integration/test_validate_endpoint.py` + regresión: los de B1/B2 (rutas explícitas, sin `-k`: el filtro por nombre dejaba fuera los tests que mockean lo cambiado) | `/query` y `/query/stream` locales con la pregunta de Ripio | `rag/`, `query_turn.py`, tuning (kill switch `INVENTORY_INTENT_ENABLED=false`) |
| B4 Descarga | 6 | — (independiente) | Sí (MinIO) | `-k "download or open_object or require_content_reader or source_content_read or require_dependency"` | `curl` autenticado a `GET /sources/{id}/download` local | router nuevo + `open_object` + rate limiter |
| B5 Frontend + config | 4 | contrato de B4 | No | `pnpm vitest run tests/unit/MessageBubble* tests/unit/*sourceDownload* tests/unit/*ChatPanel*` + guards transversales | clic en un ítem del inventario en el chat local | `MessageBubble.tsx`, `ChatPanel.tsx`, `lib/api/sourceDownload.ts`, chart |

B4 y B5 no dependen de B1–B3: pueden adelantarse. Paralelizar escritores solo con worktrees aislados.

## Fase 1 (B1): Migración, RLS, dominio y repositorios [D]

- [x] 1.1 [D][M] RED `tests/integration/test_client_catalog_migration.py`: `test_client_catalog_migration_is_additive_and_reversible`, `test_client_alias_normalized_is_unique_per_org`, `test_client_catalog_tables_have_rls_enabled_and_forced`, `test_client_catalog_tables_fail_closed_without_guc`, `test_client_catalog_rls_filters_by_org_and_rejects_foreign_inserts` [M: `WITH CHECK (true)`], `test_client_catalog_foreign_keys_are_composite_with_org_id`. GREEN: `versions/20261211_0001_<rev>_client_catalog.py` (4 tablas, `down_revision="c8d9e0f1a2b3"`, `lock_timeout 5s`, GRANT a `mobeats_app`). Req: client-catalog-extraction/el-catalogo-vive-en-cuatro-tablas…; rls-multitenancy/rls-en-las-tablas-del-catalogo-de-clientes.
- [x] 1.2 [M] RED `test_normalize_client_name_collapses_variants`, `test_client_match_is_token_contiguous_and_bidirectional` [M: subcadena de caracteres]. GREEN: `domain/…/client_name.py` (D4). Req: client-document-inventory/normalizacion-determinista-de-nombres-de-cliente.
- [x] 1.3 [M] RED `test_attribution_guard_rejects_evidence_absent_from_input` [M: chequeo 1], `…_rejects_mention_absent_from_evidence` [M: chequeo 2], `…_rejects_denylisted_and_placeholder_mentions`, `…_ignores_a_catalog_id_outside_the_candidates`, `test_existing_alias_wins_over_the_llm_catalog_choice`. GREEN: guarda D9 + consolidación D10 (puras). Req: la-guarda-de-atribucion-solo-puede-quitar; consolidacion-de-alias-determinista-primero.
- [x] 1.4 [D] RED `test_concurrent_new_mentions_converge_on_one_client`. GREEN: `ports/client_catalog_port.py` + `infrastructure/persistence/postgres/client_catalog_repository.py` (Tx R, candidatos ≤50, upsert de alias `ON CONFLICT DO NOTHING` + relectura). Req: consolidacion-de-alias…
- [x] 1.5 [D] RED `test_inventory_is_isolated_by_org_rls`, `test_inventory_excludes_soft_deleted_sources`, `test_inventory_adds_the_partial_note_for_a_pending_source_in_scope`, `test_partial_note_ignores_pending_sources_outside_the_scope`, `test_failed_extraction_does_not_mark_the_catalog_incomplete`. GREEN: `ports/client_inventory_port.py` + `client_inventory_reader.py`. Req: el-inventario-solo-ve-fuentes-vivas…; aclaracion-de-catalogo-incompleto-acotada-al-alcance.

## Fase 2 (B2): Extracción, hook, backfill y precisión [D]

- [x] 2.1 RED `test_extractor_input_takes_the_first_four_live_chunks_capped`, `test_extractor_candidates_are_bounded_to_present_aliases`, `test_extraction_span_never_carries_evidence_or_path`, `test_extract_source_clients_is_a_noop_when_disabled`. GREEN: `application/use_cases/extract_source_clients.py` (D8, span `client_extraction.run`). Req: la-entrada-del-extractor-es-acotada; la-evidencia-no-sale-del-servidor.
- [x] 2.2 [D][M] RED `test_extraction_writes_nothing_when_the_source_is_deleted_mid_flight` [M: valla], `…_when_the_version_moved`, `test_reextraction_replaces_the_source_links`, `test_extractor_releases_the_connection_before_the_llm_call`, `test_reingestion_replaces_client_links_with_the_new_version`, `test_inventory_keeps_previous_links_and_notes_during_reextraction`. GREEN: Tx W con `FOR SHARE` (D7). Req: la-escritura-respeta-la-valla…; reingestion/la-reingesta-recalcula….
- [x] 2.3 RED `test_extraction_retries_llm_unavailable_then_fails`, `test_extraction_fails_once_on_llm_response_error`, `test_client_extraction_retries_only_on_llm_unavailable`, `test_worker_settings_register_extract_source_clients`. GREEN: `infrastructure/workers/extract_clients.py` + `adapters/queue/worker_settings.py` (registro, `fast_llm` en ctx, `CLIENT_EXTRACTION_ENABLED`). Req: fallas-de-extraccion…; queue-arq/worker-base-con-retry.
- [x] 2.4 RED `test_ingest_success_survives_a_failing_extraction_enqueue`, `test_ingest_success_enqueues_one_client_extraction`, `test_failed_or_aborted_ingest_does_not_enqueue_extraction`, `test_ingest_does_not_enqueue_extraction_when_disabled`. GREEN: hook en `infrastructure/workers/ingest.py`. Req: ingestion-pipeline/el-exito-de-la-ingesta-encola….
- [x] 2.5 [D] RED `test_backfill_is_idempotent_and_resumable`, `test_backfill_never_reembeds_or_reindexes`, `test_backfill_dry_run_writes_nothing`, `test_attribution_sample_is_reproducible_by_seed`, `test_attribution_precision_reports_wilson_interval`. GREEN: `ops/backfill_client_catalog.py`, `ops/client_attribution_sample.py`. Req: backfill-reanudable…; medicion-de-precision….

## Fase 3 (B3): Intent `inventory` en el grafo y en T1 [D]

- [x] 3.1 [M] RED `test_query_analyzer_classifies_inventory_intent`, `test_both_analyze_query_tools_declare_inventory_and_client_mention`, `test_client_mention_drops_words_absent_from_the_question` [M: pertenencia], `test_follow_up_client_mention_is_checked_against_the_rewrite`, `test_client_mention_is_ignored_unless_intent_is_inventory`, `test_invalid_client_mention_is_not_written` [M: `>`→`>=`], `test_query_analyzer_span_never_carries_the_client_mention`. GREEN: `rag/nodes/query_analyzer.py`, `rag/state.py` (25→26). Req: rag-graph/query-analyzer-*.
- [x] 3.2 RED `test_render_inventory_caps_ten_per_client_and_counts_the_rest`, `…_is_order_independent_and_stable`, `…_escapes_markdown_in_names`, `…_empty_without_filter`, `…_empty_with_filter_never_echoes_the_mention`, `test_partial_mention_lists_every_matching_client`, `test_client_inventory_result_shape_and_provenance_include_the_overflow`, `test_client_inventory_span_carries_counts_never_names`. GREEN: `rag/nodes/client_inventory.py`. Req: formato-deterministico…; respuestas-vacias…; forma-de-la-respuesta….
- [x] 3.3 RED `test_route_after_rerank_inventory_goes_to_client_inventory`, `test_build_graph_inventory_path_resolves_in_client_inventory`, `…_inventory_disabled_routes_to_the_generator`, `…_rejects_inventory_enabled_without_a_reader`, `test_client_mention_survives_the_state_merge_and_reaches_the_inventory_reader`, `test_client_inventory_node_reads_exactly_the_turn_collections`, `test_inventory_kill_switch_routes_to_the_generator`, `test_inventory_intent_never_reaches_the_aggregate_guard`, `test_inventory_intent_produces_client_inventory_span_only`. GREEN: `rag/graph.py`. Req: rag-graph/build-graph…, route-functions…; aggregate-query-guard; kill-switch….
- [x] 3.4 RED `test_query_tuning_inventory_enabled_defaults_true_and_reads_env`, `test_validate_test_case_builds_the_graph_without_inventory`, `test_inventory_reader_runs_on_the_t1_connection_after_the_guc`, `test_execute_returns_the_inventory_shape`, `test_use_case_stream_client_inventory_yields_only_completed`. GREEN: `query_tuning_port.py`, `env_query_tuning.py`, `api/settings.py`, `query_knowledge.py`, `validate_test_case.py`, `api/query_turn.py`. Req: query-answering/*.
- [x] 3.5 RED cuerpo modificado de `test_evaluate_answers_builds_the_use_case_like_the_query_turn` (+`inventory_enabled`), `test_inventory_question_set_has_the_required_shape`. GREEN: `ops/evaluate_answers/runner.py`; `ops/evaluate_intents/` + `inventory_questions.json` (≥15+15). Req: rag-evaluation/el-runner-compone…; el-ruteo-al-inventario-se-acepta-con-un-set-etiquetado.
- [x] 3.6 [D][M] RED (vía `/query` y `/query/stream`) `test_inventory_never_names_a_client_outside_the_authorized_scope` [M: filtro de alcance], `test_unauthorized_client_mention_is_byte_identical_to_unknown_client` [M: join de autorización por nombre], `test_inventory_respects_the_selected_scope`, `test_inventory_followup_after_revocation_drops_the_client`, `test_query_stream_inventory_emits_meta_then_final`. GREEN: ajustes de cableado si fallan. Req: el-inventario-solo-ve…; el-filtro-por-cliente-no-es-un-oraculo; query-streaming.

## Fase 4 (B4): Descarga autenticada [D]

- [ ] 4.1 [M] RED `test_source_content_read_requires_live_row_and_collection_in_set` [M: cada conjunción y el `not` de `deleted_at`], `test_source_content_read_decision_is_pure`, `test_source_download_route_is_gated_by_require_content_reader`; actualizar `tests/unit/test_require_dependency.py`. GREEN: `application/services/rbac.py`, `api/dependencies/rbac.py` (`require_content_reader`). Req: rbac-authorization/lectura-de-contenido…; api-endpoints.
- [ ] 4.2 [D] RED `test_open_object_streams_bounded_chunks_that_rebuild_the_object`, `test_open_object_missing_key_raises_before_any_chunk`, `test_open_object_closes_the_body_when_iteration_stops`. GREEN: `ports/storage_port.py` (`open_object`, `StoredObject`), `s3_adapter.py`. Req: storage-s3/open-object-entrega-el-objeto-por-bloques.
- [ ] 4.3 RED `test_download_and_delete_share_the_raw_key_derivation`. GREEN: extraer la derivación inline de `api/routers/sources.py:1189-1196` a helper compartido (sin cambio de comportamiento de `delete_source`). Req: la-clave-de-storage-sale-de-la-fila-autorizada.
- [ ] 4.4 [M] RED `test_download_rate_limit_returns_429_with_retry_after`, `…_is_keyed_by_org_and_user`, `…_fails_open_when_valkey_is_down`. GREEN: `ports/rate_limit_port.py`, `infrastructure/adapters/cache/valkey_rate_limiter.py` (directorio nuevo), settings `SOURCE_DOWNLOAD_LIMIT_PER_*`. Req: limite-de-tasa-por-usuario-en-valkey.
- [ ] 4.5 [M] RED `test_download_content_disposition_is_encoded_and_sanitized` [M: saneo], `test_download_content_type_outside_the_closed_set_is_octet_stream`, `test_download_denial_never_calls_storage`, `test_download_denial_is_counted_not_audited`, `test_source_download_span_has_only_allowed_attributes`, `test_openapi_documents_the_source_download_route`. GREEN: `api/routers/source_download.py` + registro en `api/main.py`. Req: cabeceras…; auditoria…; la-descarga-figura-en-openapi.
- [ ] 4.6 [D][M] RED `test_every_download_denial_is_the_same_404` [M: 404 idéntico], `test_download_returns_the_raw_object_for_every_granted_sensitivity`, `test_download_uses_full_grants_not_the_selected_scope`, `test_shared_conversation_reader_downloads_with_own_grants`, `test_download_releases_the_pool_connection_before_streaming`, `test_download_streams_and_never_redirects`, `test_download_audit_line_is_emitted_at_stream_end_without_name_or_path`, `test_cors_exposes_content_disposition`, `test_a_member_with_the_grant_downloads_outside_the_admin_sources_surface`. GREEN: `expose_headers` en `CORSMiddleware` (`api/main.py:139`). Req: source-download/*.

## Fase 5 (B5): Frontend y configuración

- [ ] 5.1 [M] RED en `tests/unit/MessageBubble-markdown.test.tsx`: `test_kb_source_link_renders_a_download_button_with_the_prop`, `…_is_inert_text_without_the_prop`, `test_only_the_exact_kb_source_pattern_is_intercepted` [M: anclaje `^…$`], `test_default_url_transform_keeps_the_kb_source_fragment`. GREEN: `components/molecules/MessageBubble.tsx`. Req: chat-query/render-answer-y-sources….
- [ ] 5.2 [M] RED `test_download_source_uses_the_server_filename_and_revokes_the_object_url`, `test_unmount_during_download_never_creates_the_object_url` [M: `signal.aborted`]. GREEN: `lib/api/sourceDownload.ts` (sin `useMutation`). Req: la-descarga-desde-el-chat-se-cancela-al-desmontar.
- [ ] 5.3 RED `test_download_errors_show_voseo_toasts_for_404_and_429`, `test_final_only_inventory_answer_renders_with_download_buttons`. GREEN: `components/organisms/ChatPanel.tsx` (copy en voseo).
- [ ] 5.4 ConfigMap de `charts/mobeats-kb` (`INVENTORY_INTENT_ENABLED`, `CLIENT_EXTRACTION_ENABLED`, `SOURCE_DOWNLOAD_LIMIT_PER_MINUTE`, `SOURCE_DOWNLOAD_LIMIT_PER_HOUR`); `docs/planning/pendientes.md`: umbrales de rate limit sin medir, UI de curaduría de alias, tope de clientes en la respuesta, confirmación del copy de vacío con filtro.

## Fase 6: Gates (una vez, tras B5) [D]

- [ ] 6.1 `uv run ruff check`, `uv run ruff format --check`, `uv run mypy`, `uv run lint-imports`; lint del frontend y typecheck.
- [ ] 6.2 Suite backend completa UNA vez, `--no-cov`, partida por lista ordenada de archivos; los cuatro `tests/unit/test_*_memory_ceiling.py` en una llamada aislada; no pipear (leer exit code real).
- [ ] 6.3 Suite frontend completa UNA vez (en background, no concurrente con la del backend), incluidos `token-ledger`, `text-field`, `token-contrast`, `no-light-mode-tokens`, `no-viewport-height-in-app-shell-pages`; contar archivos reportados.
- [ ] 6.4 `task ci:validate`; verificar `git diff --stat` proporcional (EOL CRLF/LF).

## Fase 7: Mutación y post-merge

- [ ] 7.1 Mutación [M] contra el código final, backup re-tomado por hash antes de cada ronda; registrar rojo por mutante (exit 1, no 2).
- [ ] 7.2 Fuera de apply (ops tras merge): backfill en dev por org; aceptación de ruteo con `ops/evaluate_intents` (3 corridas, 0 negativos); medición de precisión ≥0,90 con intervalo de Wilson y revisión de 30 fuentes sin vínculo.
