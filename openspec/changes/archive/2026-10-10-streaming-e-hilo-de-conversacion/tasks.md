# Tasks — `streaming-e-hilo-de-conversacion`

Carril **Grande** (migración de `conversation_messages`, GRANT por columna, frontera D8 sobre historial
y feedback, chokepoint `/query`). Ciclo completo + 4R.

- Fuentes autoritativas: `proposal.md`, `design.md` (D1-D9), `specs/` (12 capacidades: `query-streaming`
  nueva; deltas de `query-answering`, `rag-graph`, `hybrid-search-fusion`, `llm-generation`,
  `custom-spans-llm-rag`, `conversation-persistence`, `conversation-endpoints`, `answer-feedback`,
  `chat-query`, `support-agent-answer-experience`, `frontend-e2e`). Decisiones confirmadas: Engram #3137, #3141.
- Decisiones del orquestador sobre puntos abiertos de spec (aplicadas): atributos `rag.stream.*` **solo**
  en el endpoint de stream; `aggregate-refusal-has-a-distinct-response-shape` sin cambio (solo cambian
  fixtures); supuestos de interfaz aceptados (TextField de comentario solo en `down`; pulgares ocultos en
  turnos ocultos/streaming/fallidos; el spinner cede al texto parcial en el primer `delta`; submit
  deshabilitado hasta el evento terminal).
- **Strict TDD**: cada unidad arranca con el test nombrado por la spec en RED **observado** (fallo por
  aserción, no por colección) y recién después GREEN. Un test de integración salteado NO cuenta:
  `KB_REQUIRE_INTEGRATION=1` siempre.
- Escritor único, lotes secuenciales por clúster de dependencias (techo ~250k tokens, piso ~4 unidades),
  **checkpoint del orquestador + fila `task metrics:row` entre lotes**.
- Brief de cada lote: pedir explícitamente que el agente **reporte contradicciones con este archivo,
  el design o la spec** en vez de resolverlas en silencio.

## Review Workload Forecast

| Campo | Valor |
|---|---|
| Líneas cambiadas estimadas | ~6.500-9.000 (back prod ~1.800, back tests ~3.000, front prod ~1.300, front tests ~1.600, migración/Helm/mocks ~300) |
| Riesgo de presupuesto 400 líneas | High |
| Entrega | **PR único con `size:exception`** (preferencia del usuario; nunca PRs encadenados) |

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: size-exception
400-line budget risk: High

`size:exception` ya aceptada por el usuario (preferencia registrada). Ningún task requiere decisión de
producto antes de apply; ver "Puntos a vigilar" al final.

### Unidades de trabajo (lotes)

| Lote | Meta | Unidades | Tokens est. | Test dirigido | Arnés runtime | Rollback |
|---|---|---|---|---|---|---|
| B1 | Persistencia + feedback + seam | 6 | ~200k | pytest unit+integración de conversaciones/feedback/tuning | `alembic upgrade/downgrade` en testcontainer | `alembic downgrade a6b7c8d9e0f1` |
| B2 | Historial + reescritura en el grafo | 7 | ~180k | pytest `tests/unit` de `rag/*` | N/A: nodos puros con fakes; lo ejerce B3b | revert de `rag/*` |
| B3a | LLM streaming + generador + use case | 6 | ~170k | pytest de adaptadores LLM, generador, use case | N/A: sin endpoint todavía | revert de `ports/llm_port.py`, adaptadores, use case |
| B3b | Chokepoint: orquestador T0/T1/T2 + SSE | 6 (+ spike 4.0) | ~240k (riesgo de techo) | pytest de `/query`, `/query/stream`, spans | uvicorn en proceso + `httpx.stream` | `streaming_enabled=false` |
| B4 | Frontend | 7 | ~240k | vitest dirigido + guards transversales | Playwright con mock SSE | `NEXT_PUBLIC_QUERY_STREAMING=false` |

**Refinamiento sobre el design (5 lotes, no 4):** el lote 3 propuesto (LLM port + writer + use case +
orquestador + SSE + adaptación de `/query`) excede el techo de ~250k; se parte en B3a (pipeline de
streaming, sin HTTP) y B3b (chokepoint). El puerto LLM se mueve del lote 2 del design a B3a porque su
único consumidor es el writer del generador. Ambos superan el piso de 4 unidades.

**Paralelismo:** B1 y B2 tocan archivos disjuntos (`persistence/`, `api/routers/conversations.py` vs
`rag/*`) y B4 solo depende del contrato SSE/feedback (fijado por la spec), no del código de B3. Se
pueden correr en worktrees aislados (palanca `9_parallel_writers`, con `--note`) **solo** si el
orquestador lo decide; por defecto, secuencial `B1 → B2 → B3a → B3b → B4`. B3b depende de B1
(`list_history`, `QueryTuningPort`) y de B2+B3a (estado, `stream()`).

## Fase 1 — B1: persistencia, feedback y seam de tunables

- [x] 1.0 `docker version` antes de empezar (sin daemon no se escriben tests de integración: se declara y se difiere). Verificar que `a6b7c8d9e0f1` sigue siendo el head Alembic en `dev` (`alembic heads`).
- [x] 1.1 RED (integración): `test_feedback_migration_adds_nullable_columns_with_checks`, `test_db_check_rejects_a_comment_without_down`, `test_app_role_cannot_update_answer_or_provenance_only_feedback_columns`, `test_feedback_migration_downgrade_loses_votes_and_restores_the_table_grant`; cuerpo modificado de `test_conversation_select_insert_update_are_granted`. GREEN: `…/versions/20261009_0001_…_conversation_message_feedback.py` (columnas + 3 CHECK + `REVOKE UPDATE` de tabla + `GRANT UPDATE (feedback_value, feedback_comment, feedback_updated_at)`; downgrade reversible). Grepear antes que ningún código runtime haga `UPDATE conversation_messages`.
- [x] 1.2 RED: `test_history_limit_applies_after_the_visibility_filter`, `test_history_skips_failed_and_null_provenance_turns`, `test_history_is_scoped_to_the_conversation_and_owner`, `test_detail_history_and_feedback_share_one_visibility_predicate`. GREEN: `list_history(conversation_id, limit, *, readable)` en `ports/conversation_repository_port.py` + `…/postgres/conversation_repository.py` (filtro `_visible_turn` + `answer IS NOT NULL` **antes** del `LIMIT`, invertido a ASC).
- [x] 1.3 RED: `test_set_feedback_sql_carries_identity_visibility_and_non_null_answer`, `test_feedback_on_a_d8_hidden_turn_is_404_and_writes_nothing`, `test_feedback_on_another_users_message_is_404_via_rls`, `test_feedback_on_a_failed_turn_is_404`, `test_feedback_with_a_message_of_another_conversation_is_404`, `test_unvotable_turn_cases_are_indistinguishable_404s`, `test_voting_does_not_touch_conversation_updated_at`; mantener verdes `test_conversation_repository_never_commits_or_rollbacks`, `test_conversation_repository_does_not_set_tenant_guc`. GREEN: `set_feedback` (0 filas → señal de no encontrado, sin `touch`).
- [x] 1.4 RED: `test_hidden_turn_projection_nulls_feedback_in_sql`, `test_detail_turns_expose_their_feedback`, `test_conversation_list_does_not_expose_feedback`, `test_feedback_is_read_back_in_the_conversation_detail`, `test_shared_copy_insert_does_not_copy_feedback_columns`, `test_shared_copy_starts_without_votes_and_is_independent`. GREEN: proyección `feedback: {value, comment} | null` en repo + `api/schemas/conversations.py`; `share_as_copy` con columnas explícitas.
- [x] 1.5 RED: `test_put_feedback_down_with_comment_returns_the_persisted_state`, `test_a_subject_with_no_content_capability_can_vote_their_own_turn`, `test_switching_to_up_clears_a_previous_down_comment`, `test_null_value_clears_vote_and_comment`, `test_invalid_feedback_bodies_are_422_and_write_nothing`; guards transversales verdes: `test_conversation_handlers_set_guc_before_any_conversation_sql`, `test_require_scope_routes_declare_a_scope_or_are_allowlisted`, `test_conversation_responses_omit_owner_user_id_and_org_id`, `test_conversation_routes_all_authorize_with_require_scope`, `test_empty_sub_claim_returns_403_before_opening_transaction`. GREEN: `PUT /conversations/{id}/messages/{mid}/feedback` en `api/routers/conversations.py`.
- [x] 1.6 RED: `test_query_tuning_rejects_out_of_range_values`. GREEN: `ports/query_tuning_port.py` (`QueryTuning` validado en `__post_init__`, `QueryTuningPort.for_org`), `infrastructure/config/env_query_tuning.py`, `api/settings.py`, dependencia `get_query_tuning` en `api/dependencies/__init__.py`; env en `charts/mobeats-kb/values*.yaml`. (`test_query_tuning_is_resolved_once_per_request_from_claims_org` se cierra en B3b, cuando hay handler que lo resuelva.)
- [x] 1.7 Gates del lote (desde `apps/backend`): `uv run ruff check .` · `uv run ruff format --check .` · `uv run mypy src` · `uv run lint-imports`; pytest dirigido con `KB_REQUIRE_INTEGRATION=1` sobre los archivos tocados **+ grep de `ConversationRepository`/fakes del puerto en `tests/`** (un fake sin `list_history`/`set_feedback` rompe en otro archivo). Contar tests reportados; no pipear el exit code.

**Checkpoint del orquestador** (fila de métricas) antes de B2.

## Fase 2 — B2: historial y reescritura en el grafo

- [x] 2.1 RED: `test_ragstate_has_all_required_fields` (cuerpo modificado: `history`, `retrieval_question`), `test_rewritten_question_survives_the_state_merge_and_feeds_retrieval`. GREEN: `rag/state.py` (claves **declaradas**; `HistoryTurn`).
- [x] 2.2 RED: `test_history_answers_are_truncated_and_stripped_of_citation_markers`. GREEN: `rag/history.py` (truncado por `history_answer_max_chars`, strip de `[source: …]`, alternancia user/assistant).
- [x] 2.3 RED: `test_query_analyzer_rewrites_a_follow_up_in_the_same_call`, `test_query_analyzer_keeps_the_original_question_when_the_rewrite_is_empty`, `test_query_analyzer_puts_history_in_messages_not_in_system`; regresión verde: `test_query_analyzer_classifies_query_intent`, `test_query_analyzer_propagates_llm_unavailable_error`. GREEN: `rag/nodes/query_analyzer.py` (`standalone_question`, `maxLength 1000`, solo con historial; sobrescribe `retrieval_question` solo en seguimientos).
- [x] 2.4 RED: `test_followup_topology_runs_the_analyzer_before_retrieval`, `test_first_question_keeps_the_parallel_topology_and_no_rewrite`; regresión verde: `test_build_graph_runs_query_analyzer_and_embedder_concurrently`, `test_build_graph_retrieval_runs_while_the_analyzer_is_in_flight`, `test_build_graph_cancels_the_sibling_branch_when_one_fails`, los `test_build_graph_aggregate_*`. GREEN: `build_graph(..., followup: bool)` en `rag/graph.py`.
- [x] 2.5 RED: `test_embedder_embeds_the_retrieval_question`, `test_lexical_search_uses_the_retrieval_question_and_same_filters` (hybrid-search-fusion MODIFIED); regresión `test_retriever_passes_the_same_scope_to_both_searches`. GREEN: `rag/nodes/retrieval.py` y `validator.py` leen `retrieval_question`; el filtro de colecciones NO depende de ella.
- [x] 2.6 RED: `test_generator_sends_history_as_alternating_turns_and_the_original_question_last`; regresión `test_generator_system_prompt_contains_grounding_instruction`, `test_system_prompt_states_the_exact_citation_marker_the_frontend_parses`. GREEN: prompt multi-turno en `rag/nodes/generator.py` (historial nunca en `system`; "citas SOLO de los fragmentos del último mensaje").
- [x] 2.7 RED: `test_query_analyzer_span_marks_the_rewrite_without_its_text`; `test_no_pipeline_span_carries_the_question_or_a_collection_id` cubre los atributos nuevos (`rag.rewrite.applied`, `rag.history.turns`, `rag.history.chars`). GREEN en el span del analyzer.
- [x] 2.8 Gates del lote: los cuatro estáticos + pytest dirigido de `rag/*` + `test_lint_imports_rag_does_not_import_infrastructure`. Actualizar **solo fixtures** de los tests de rechazo agregado si el estado nuevo los rompe (requirement sin cambio).

**Checkpoint del orquestador** antes de B3a.

## Fase 3 — B3a: LLM con streaming, generador y use case

- [x] 3.1 RED: `test_default_stream_with_usage_emits_a_single_delta_then_the_result`, `test_llm_port_and_adapters_retire_stream_and_expose_stream_with_usage`. GREEN: `LLMDelta` + `stream_with_usage` concreto en `ports/llm_port.py`; retirar `stream()` del puerto y de los 4 adaptadores. Grepear `stream(` en `src/`, `tests/` y `openspec/specs/` (requirement que lo nombre normativamente → reportar).
- [x] 3.2 RED: `test_claude_stream_with_usage_yields_deltas_then_result_with_usage`, `test_stream_with_usage_maps_a_mid_stream_provider_error`, `test_abandoning_stream_with_usage_closes_the_sdk_stream`. GREEN: nativo en `claude_adapter.py` (`messages.stream` + `get_final_message().usage`).
- [x] 3.3 RED: `test_bedrock_stream_with_usage_yields_deltas_then_result_with_usage` (+ mapeo de error y cierre en Bedrock). GREEN: `bedrock_adapter.py`.
- [x] 3.4 RED: `test_stream_with_usage_emits_llm_span_with_tokens_and_ttft`, `test_stream_with_usage_span_closes_when_the_consumer_abandons_it`, `test_llm_span_opened_with_start_span_nests_under_rag_generator`. GREEN: span con `start_span` (no current) cerrado en `finally`; consumidor con `contextlib.aclosing`.
- [x] 3.5 RED: `test_generator_emits_sources_before_the_first_text_delta`, `test_generator_stream_writer_is_a_no_op_under_ainvoke` (**verifica el riesgo de design**: si NO es no-op, parar y reportar). GREEN: writer custom del generador.
- [x] 3.6 RED: `test_use_case_stream_yields_sources_then_deltas_then_completed`, `test_use_case_stream_aggregate_decline_yields_only_completed`, `test_execute_and_stream_yield_the_same_final_state`, `test_astream_and_ainvoke_reach_the_same_final_state`. GREEN: `QueryKnowledgeUseCase.stream()` con `astream(stream_mode=["custom","values"])`; `execute()` como envoltorio.
- [x] 3.7 Gates del lote: estáticos + pytest dirigido de adaptadores/generador/use case + `test_lint_imports_forbids_anthropic_outside_llm_adapter` + grep de mocks de `generate_with_usage`/`stream` en `tests/`.

**Checkpoint del orquestador** antes de B3b.

## Fase 4 — B3b: chokepoint (orquestador de turno + SSE)

- [x] 4.0 `docker version`. Spike de arnés: verificar si `httpx.ASGITransport` bufferea el cuerpo; reportar el resultado. Desconexión y heartbeat corren SIEMPRE sobre uvicorn en proceso + `httpx.stream`. **Resultado:** bufferea (httpx 0.28.1 espera la app completa y entrega todo junto; medido con un StreamingResponse con compuerta: headers y los dos chunks llegaron juntos al abrirla). Desconexión y `final`-después-del-COMMIT sobre uvicorn en proceso; el heartbeat se prueba sobre el pump `sse_frames` con reloj virtual (unit), no sobre uvicorn.
- [x] 4.1 RED: `test_each_turn_transaction_arms_the_tenant_guc_first`, `test_no_pooled_connection_is_held_during_generation` (`pool.checkedout()==0` con LLM con compuerta), `test_set_tenant_guc_called_before_any_conversation_sql`, `test_query_tuning_is_resolved_once_per_request_from_claims_org`, `test_zero_history_turns_disables_history_and_rewrite`, `test_a_d8_hidden_turn_never_reaches_the_rewrite_or_generator_prompt`. GREEN: `api/query_turn.py` (T0 handler / T1 productor cerrado en `Sources` vía `AsyncExitStack.aclose()` / T2 escritura).
- [x] 4.2 Migrar `/query` JSON al orquestador; adaptar (no borrar) los tests que fijan el orden de la transacción única: `test_updated_at_touch_is_the_last_statement_of_the_query_transaction` (ahora de T2), `test_failed_pipeline_persists_turn_with_null_answer_and_returns_problem_json`, `test_turn_persistence_failure_is_not_reported_as_saved`, `test_foreign_conversation_id_rejected_before_retrieval_and_writes_nothing`, `test_follow_up_with_no_available_part_costs_no_retrieval_or_llm`, `test_post_query_persists_turn_readable_through_detail_endpoint`. Grepear `tests/` por mocks de sesión del router de query antes de cerrar.
- [x] 4.3 RED: `test_sse_encoder_refuses_any_event_after_a_terminal`, `test_sse_encoder_emits_single_line_json_for_multibyte_text`, `test_problem_for_is_shared_by_http_handlers_and_stream_error_events`. GREEN: `api/sse.py`; `problem_for(exc)` extraído de `api/error_handlers.py`.
- [x] 4.4 RED: `test_query_stream_opens_with_200_event_stream_and_no_buffering_headers`, `test_query_stream_route_has_no_buffering_middleware`, `test_query_stream_emits_meta_sources_deltas_and_one_final`, `test_query_stream_aggregate_decline_emits_meta_then_final`, `test_stream_final_event_matches_the_json_query_response_shape`, `test_stream_final_is_sent_after_the_turn_commit`, `test_query_stream_foreign_conversation_is_http_404_before_any_event`, `test_query_stream_turn_conflict_after_200_is_an_in_band_error_event`, `test_query_stream_conversation_deleted_mid_generation_is_in_band_410`, `test_llm_failure_mid_stream_persists_failed_turn_without_partial_text`, `test_streaming_disabled_returns_503_and_json_query_still_serves`, `test_last_event_id_does_not_resume_a_stream`. GREEN: `POST /query/stream` en `api/routers/query.py` + `api/schemas/query.py`.
- [x] 4.5 RED: `test_heartbeat_ping_is_sent_once_per_silent_interval`, `test_meta_announces_the_server_heartbeat_interval`, `test_client_disconnect_mid_stream_still_persists_the_full_turn`, `test_stream_max_duration_persists_a_failed_turn`. GREEN: `api/in_flight.py` (`InFlightTurns`, referencia fuerte, `detached`), drain en el lifespan de `api/main.py`, `asyncio.timeout(stream_max_duration_s)`.
- [x] 4.6 RED: `test_stream_turn_span_reports_history_ttft_and_outcome`, `test_stream_turn_span_reports_a_disconnect`, `test_json_turn_span_sets_no_stream_attributes` (`rag.stream.*` solo en stream), `test_rag_pipeline_span_closes_after_a_client_disconnect`; regresión `test_no_pipeline_span_carries_the_question_or_a_collection_id`, `test_query_router_emits_rag_pipeline_span_with_scope_and_org`.
- [x] 4.7 Gates del lote: estáticos + pytest dirigido de `/query`, `/query/stream`, conversaciones, spans y guards transversales (`test_require_scope_routes_declare_a_scope_or_are_allowlisted`, `test_no_protected_endpoint_allows_optional_project_id`, `test_conversation_handlers_set_guc_before_any_conversation_sql`) con `KB_REQUIRE_INTEGRATION=1`.

**Checkpoint del orquestador** antes de B4.

## Fase 5 — B4: frontend

- [x] 5.1 RED: `test_stream_reader_reassembles_utf8_split_across_chunks`, `test_stream_reader_idle_timeout_resets_on_any_byte_including_pings`, `test_aborted_stream_delivers_no_late_events`. GREEN: `lib/api/authorizedFetch.ts` (extraído de `client.ts`), `lib/api/sse.ts`, `lib/api/queryStream.ts`.
- [x] 5.2 RED: `test_use_query_knowledge_posts_to_query_with_correct_body` (cuerpo modificado), `test_use_query_knowledge_posts_to_json_query_when_streaming_is_off`, `test_streaming_disabled_falls_back_to_json_and_is_remembered_for_the_session`, `test_use_query_knowledge_is_pending_during_request`, `test_no_component_imports_api_client_directly`, `test_no_query_request_reaches_either_endpoint_when_submit_is_blocked`. GREEN: `useQueryKnowledge.ts` sigue `useMutation`; token de emisión, `mounted` ref, `abort()`; flag `NEXT_PUBLIC_QUERY_STREAMING`.
- [x] 5.3 RED: `test_a_partial_citation_marker_is_held_back_until_complete`, `test_an_unclosed_bracket_longer_than_the_limit_is_released`, `test_final_event_replaces_the_streamed_text`, `test_error_event_discards_the_partial_text`, `test_partial_text_replaces_the_spinner_and_submit_stays_disabled`, `test_spinner_visible_when_is_pending_true`, `test_at_most_one_role_status_element_while_pending` (modificados). GREEN: hold-back en `lib/citations.ts`, render incremental en `ChatPanel.tsx`.
- [x] 5.4 RED: `test_canonicalization_happens_only_on_the_final_event`, `test_new_query_mid_stream_aborts_and_renders_no_old_tokens`, `test_unmount_aborts_the_stream_and_drops_late_events`, `test_stream_cut_invalidates_and_warns_without_navigating_or_retrying`, `test_in_band_409_error_event_shows_toast_and_refetches_turns`. GREEN: `router.replace` solo en `onSuccess`; "Nueva consulta" y sidebar → `abort()` + `reset()`.
- [x] 5.5 RED: `test_reload_restores_the_persisted_vote_from_the_turn`, `test_failed_feedback_put_reverts_the_optimistic_vote`, `test_feedback_resolution_after_unmount_sets_no_state_and_shows_no_toast`, `test_vote_controls_are_disabled_while_that_turns_put_is_in_flight`. GREEN: `lib/api/useAnswerFeedback.ts` (`onSuccess` de hook, sin callbacks por llamada) + tipos en `types/api`.
- [x] 5.6 RED: `test_thumb_click_sends_exactly_one_feedback_put` (reemplaza a `test_thumb_click_makes_no_network_request`: borrarlo en el mismo commit), `test_feedback_confirmation_is_withdrawn_when_the_put_fails`, `test_feedback_confirmation_and_processing_spinner_together_never_exceed_one_role_status`, `test_clicking_the_active_thumb_clears_the_vote`, `test_down_offers_an_optional_comment_and_up_removes_it`, `test_feedback_comment_over_1000_chars_cannot_be_sent`, `test_vote_buttons_are_hidden_on_failed_hidden_and_streaming_turns`. Borrar `test_reload_preserves_answer_but_loses_feedback_vote_declared_deviation` (requirement REMOVED). GREEN: controles de voto (TextField solo en `down`).
- [x] 5.7 E2E: `mock-backend.ts` sirve `**/query` (JSON) y `**/query/stream` (SSE entero, `final` = mismo `QueryResponse`) + ruta PUT de feedback; cuerpos modificados de `post_query_envia_authorization_bearer` y `analyst_login_oidc_pregunta_ve_respuesta_con_fuentes_y_confidence`; nuevo `feedback_vote_survives_a_reload`. Límite declarado: no prueba render incremental.
- [x] 5.8 Gates del lote (cwd con `C:/` en MAYÚSCULA): `lint`, `typecheck`, vitest dirigido **+ guards transversales** (`token-ledger`, `text-field`, contraste, `no-light-mode`, `no-viewport-height-in-app-shell-pages`); contar archivos que reportaron aserciones.

**Checkpoint del orquestador** antes de gates.

## Fase 6 — Gates (una vez, en orden, nunca concurrentes)

- [x] 6.1 Estáticos backend verbatim de `.gitlab/ci/lint.yml`; lint + typecheck frontend.
- [x] 6.2 Suite backend completa UNA vez: `docker version`, `--no-cov`, `KB_REQUIRE_INTEGRATION=1`, partida por lista ordenada de archivos; `test_xlsx_memory_ceiling.py`, `test_json_memory_ceiling.py`, `test_json_time_ceiling.py` en su propio chunk **sin** `-m "not memory"`. Leer `${PIPESTATUS[0]}`; contar archivos y tests.
- [x] 6.3 Suite frontend completa UNA vez, después de la de backend, desde cwd `C:/` en mayúscula, en background (~15 min con coverage); contar archivos que reportaron vs total.
- [x] 6.4 Playwright E2E; `python scripts/check-spec-citations.py`; `task ci:validate`.

**Evidencia de gates (2026-10-09):**

- Sync de specs canónicos antes de gates: `6077f5be` (REMOVED de `answer-feedback-persists-in-memory-only-declared-deviation` en `chat-query`; MODIFIED de `feedback-confirmation-is-an-announced-live-region-not-a-tooltip` en `support-agent-answer-experience`). `check-spec-citations` OK.
- La primera corrida del backend encontró `test_lifespan_opens_an_identity_connection_at_startup` en rojo (`app.state.in_flight_turns` faltaba en un app que corre el lifespan). Corregido en `f5026934`: el registro se crea en el lifespan, la dependencia falla fuerte sin él, y `tests/integration/conftest.py` lo instala para los clientes sin lifespan.
- 6.1: `ruff check`, `ruff format --check` (501), `mypy src` (222), `lint-imports` (3 kept) rc=0; frontend `lint`, `typecheck`, `typecheck:e2e` rc=0 (después de `846903d3`).
- 6.2 (después de `f5026934`, `KB_REQUIRE_INTEGRATION=1`, `--no-cov`): A unit sin techos (164 archivos) 2525 passed; B integración 1-35: 506 passed, 1 skipped (skip declarado de `test_e2e_auto_instrumentation`); C integración 36-70: 543 passed; D techos (`xlsx/json_memory`, `json_time`) 16 passed, sin filtro de marker, 25,3 min (camino no tocado por el fix). Todos rc=0.
- 6.3: 207/207 archivos reportados (cwd `C:\`, `--maxWorkers=3`, con coverage); 2230 passed, 2 skipped, 1 fallido: `test_session_handoff_import_boundaries`, rancio porque B4 movió el import de `authStore` a `authorizedFetch.ts`. Corregido en `846903d3` (mutante `authorizedFetch` importando `sessionHandoff` muere) y re-corrido `tests/unit/lib/auth/` 10/10 archivos, 104 passed. **Coverage no impreso por ese fallo: se mide en verify** con la suite completa.
- 6.4: `check-spec-citations` y `task ci:validate` rc=0. **Playwright E2E completo NO corrido en gates** (solo el dirigido de B4, 15 passed): queda para verify. Cerrada en archive con la corrida de verify (`f94cfa57`): Playwright completo, 34 passed.

## Fase 7 — Review, corrección, mutación, verify, archive

- [ ] 7.1 Preparar `review-start`: árbol sin modificaciones ajenas al cambio, política escrita antes, `--intended-untracked-manifest` con todos los archivos nuevos.
- [x] 7.2 **4R completo**, los cuatro lentes en paralelo en un mismo mensaje (`review-risk`, `review-resilience`, `review-reliability`, `review-readability`); un único lote de refuter para hallazgos inferenciales.
- [x] 7.3 Una sola transacción de corrección (unidades atómicas, RED observado por unidad) → **validador acotado siempre**.
- [x] 7.4 Mutación AL FINAL sobre el código que se embarca (backup re-tomado antes de cada ronda, verificado por hash; revertir con `cp`; cada mutante MUST morir con rc=1, no rc=2): `_visible_turn` y `answer IS NOT NULL` en `list_history`; filtro antes del `LIMIT`; `id`/`conversation_id`/`_visible_turn`/`answer IS NOT NULL` en el UPDATE de feedback; CHECK comentario-solo-en-down; GRANT por columna → GRANT de tabla; cierre de T1 en `Sources`; productor hijo de la respuesta; encoder que admite un segundo terminal; heartbeat (intervalo o reset del timer); reescritura en la primera pregunta / `retrieval_question` sobrescrito siempre; hold-back de cita; canonicalización antes de `final`; sin abort en "Nueva consulta"; sin abort en desmontaje.
- [x] 7.5 Verify contra cada escenario de las 12 capacidades; 7.6 archive (sincronizar deltas, notas rancias de `custom-spans-llm-rag` y `auto-instrumentation`). Verify: `f94cfa57` (pass-with-pending). Archive: deltas sincronizados en `openspec/specs/` (2 capacidades nuevas, 10 modificadas) y notas rancias marcadas resueltas en `custom-spans-llm-rag` y `auto-instrumentation`, en el commit de archivado.

### 2b corrección — parte 1 (backend)

Una sola transacción de corrección tras el 4R de `dev..ce810a1e`, partida por stack; la parte 2
(frontend) corre después. Ledger espejo: `reviews/ledger.md`. RED observado por aserción en cada
unidad (strict TDD), salvo la de comentarios.

- [x] 2b.1 RISK-001 (CRITICAL) + RELIABILITY-004 — `d9a82f5f`, `88b4e394`: la procedencia de una repregunta es la unión de sus citas y la de cada turno del historial que llegó al prompt; `list_history` la proyecta (`ConversationHistoryTurn`, `HistoryTurn`); sin citas y con historial se guarda la del historial, nunca `'{}'`; el historial omite respuestas vacías tras quitar las citas. Tests: `test_a_follow_up_stores_its_citations_and_the_provenance_of_its_history`, `test_a_follow_up_without_citations_stores_the_provenance_of_its_history`, `test_a_first_question_stores_only_the_provenance_of_its_citations`, `test_history_carries_the_provenance_of_each_turn`, `test_history_skips_a_turn_whose_answer_is_empty_after_stripping_citations`, `test_no_prompt_builder_carries_the_history_provenance`, e2e `test_a_follow_up_inherits_the_provenance_of_its_history_end_to_end`.
- [x] 2b.2 RELIABILITY-003 — `30eb7c1d`: `stream_max_duration_s` → `turn_max_duration_s` (`QueryTuning`, `Settings`, `TURN_MAX_DURATION_S`, `turnMaxDurationS`); el techo se conserva en los dos transportes. Tests: `test_the_turn_ceiling_has_a_transport_neutral_name`, `test_json_query_past_the_turn_ceiling_is_503_and_persists_a_failed_turn`.
- [x] 2b.3 RESILIENCE-002 — `7f6cf1ba`, `b4107b1b`: `--timeout-graceful-shutdown 315` (Dockerfile), `terminationGracePeriodSeconds: 640` (api), drain = techo + 10 s — **recalculado** por decisión del usuario (techo máximo 300 → 120 s): G = 135, K = 280, D ≤ 130 (`test_settings_cap_the_turn_ceiling_at_120_seconds`); turno abandonado → WARNING + `rag.stream.outcome = shutdown`. Tests: `test_the_api_shutdown_budget_is_ordered_and_covers_the_longest_turn`, `test_lifespan_drain_grace_covers_the_configured_turn_ceiling`, `test_a_stream_turn_cancelled_by_the_drain_ends_its_span_with_outcome_shutdown`, `test_a_json_turn_cancelled_by_the_drain_is_logged_and_ends_its_span`.
- [x] 2b.4 Remanente de B2 — `0b5f8d90`: el nodo ignora una reescritura de más de 1000 caracteres y marca `rag.rewrite.too_long`. Test: `test_query_analyzer_ignores_a_rewrite_over_the_limit_and_marks_it`.
- [x] 2b.5 READABILITY-001 — `eda31c7a`: `test_query_router_does_not_catch_conversation_vanished_inline` escanea `query_turn.py` (mutante inline: viejo rc=0, nuevo rc=1).
- [x] 2b.6 READABILITY-002 — `7e3ab2ea`: comentarios apuntan a `query_turn.py` y T0/T1/T2.
- [x] 2b.7 Deltas (`conversation-persistence` MODIFIED ×2, `query-answering`, `query-streaming`, `rag-graph`, `custom-spans-llm-rag`), esta sección y `reviews/ledger.md`.
- [x] 2b.8 Parte 2 (frontend): RESILIENCE-001, RELIABILITY-001/002, READABILITY-003/004.
  - [x] 2b.8a RESILIENCE-001 (CRITICAL) + READABILITY-004 (timeout JSON) + RELIABILITY-002 — `49a0761a`: un rechazo de `reader.read()` que no es abort → `StreamInterruptedError("network")` con `cause`; todo corte lleva el `conversationId` de `meta`; `ApiTimeoutError` de `POST /query` se trata como corte (toast "se sigue generando", invalidaciones, sin reintento); una primera pregunta cortada después de `meta` adopta la conversación y la página canonicaliza a `/chat/{id}`; antes de `meta` no navega. Tests: `test_a_network_drop_mid_body_is_an_interruption_that_keeps_its_cause`, `test_a_cut_before_meta_names_no_conversation`, `test_a_close_without_a_terminal_after_meta_names_the_announced_conversation`, `test_a_body_failure_caused_by_the_abort_is_still_a_silent_abort`, `test_a_network_drop_mid_body_warns_refreshes_and_never_retries`, `test_a_json_query_that_times_out_warns_and_refreshes_like_a_cut`, `test_a_cut_after_meta_on_a_new_query_adopts_the_announced_conversation`, `test_a_cut_before_meta_on_a_new_query_adopts_nothing`, `test_a_stream_cut_after_meta_canonicalizes_the_new_query_url`, `test_a_stream_cut_before_meta_does_not_navigate`.
  - [x] 2b.8b RELIABILITY-001 — `9ea8b0a6`: al reconstruir la transcripción desde el servidor, un turno ya presente conserva su `scopeNotice` (por id). Test: `test_a_scope_notice_survives_the_refetch_that_follows_a_vote`.
  - [x] 2b.8c READABILITY-003/004 — `8c6152db`: comentarios de `ChatPanel` (voto persistido) y de `QUERY_TIMEOUT_MS` (`turn_max_duration_s`, el abort del cliente no detiene el turno).
  - [x] 2b.8d Delta `chat-query`: `un-corte-del-stream-avisa-y-recarga-sin-navegar` con la excepción de adopción y cuatro escenarios nuevos; `la-canonicalizacion-ocurre-solo-con-el-evento-final` acota la prohibición al stream vivo.
- [x] 2b.9 Validador acotado del fix-delta (una pasada, después de la parte 2): `approve` sobre `ce810a1e..b5fc345d` (Opus, effort `high`; reanudado una vez tras un corte del watchdog, mismo validador). Agregó SCOPED-001 (WARNING, `info`, limitación conocida; seguimiento en carril Chico): ver `reviews/ledger.md`.

**Evidencia (2026-10-09, `docker version` 28.1.1, `KB_REQUIRE_INTEGRATION=1`, `--no-cov`):**

- Estáticos verbatim de `.gitlab/ci/lint.yml`: `ruff check .`, `ruff format --check .` (503), `mypy src` (222), `lint-imports` (3 kept), todos rc=0. `task ci:validate` rc=0.
- Unit sin los tres archivos de techos: 2533 passed, rc=0.
- Integración de query y conversación (12 archivos): 302 passed, 0 skipped, rc=0.
- Mutación dirigida (revertida con `cp`, hash verificado antes y después): 6 mutantes de RESILIENCE-002, 3 del límite de reescritura y el inline-except de READABILITY-001; todos muertos con rc=1.
- **No corrida**: la suite completa (verify) y los techos de memoria (camino no tocado).

### 7.4 Mutación — evidencia (2026-10-10, sobre el código final, HEAD `4f3a6294` ⊇ `b5fc345d`)

Un mutante por vez: backup con `cp` inmediatamente antes, sha256, aplicación con exactamente un
match verificado, sólo los archivos de test relevantes, reversión con `cp` y sha256 igual antes y
después en los 32. Backend con `KB_REQUIRE_INTEGRATION=1` (Docker 28.1.1) y `-o addopts=`; frontend
con vitest desde `C:/` en mayúscula, `--maxWorkers=3`, 6/6 archivos reportados en cada corrida.
Líneas base verdes antes de mutar: unit 153 passed, integración 22 passed, `test_query_turn.py -k`
5 passed, frontend 6 archivos 181 passed 2 skipped. Muerto = fallo de aserción con rc=1 (nunca
error de colección).

| mutante | test que lo mata | rc |
|---|---|---|
| `list_history` sin D8 | `test_history_limit_applies_after_the_visibility_filter` | 1 |
| `list_history` sin `answer IS NOT NULL` | `test_history_skips_failed_and_null_provenance_turns` | 1 |
| filtro después del `LIMIT` (subconsulta) | `test_history_limit_applies_after_the_visibility_filter` | 1 |
| UPDATE de feedback sin D8 | `test_feedback_on_a_d8_hidden_turn_is_404_and_writes_nothing` | 1 |
| UPDATE de feedback sin `answer IS NOT NULL` | `test_feedback_on_a_failed_turn_is_404` | 1 |
| UPDATE de feedback sin `conversation_id` | `test_feedback_with_a_message_of_another_conversation_is_404` | 1 |
| migración sin `REVOKE` | `test_app_role_cannot_update_answer_or_provenance_only_feedback_columns` | 1 |
| GRANT por columna → GRANT de tabla | `test_app_role_cannot_update_answer_or_provenance_only_feedback_columns` | 1 |
| CHECK comentario-sólo-en-down neutralizado | `test_feedback_migration_adds_nullable_columns_with_checks` | 1 |
| procedencia sin la unión del historial (RISK-001) | `test_a_follow_up_stores_its_citations_and_the_provenance_of_its_history` | 1 |
| sin citas → `()` en vez de la del historial | `test_a_follow_up_without_citations_stores_the_provenance_of_its_history` | 1 |
| historial sin omitir respuestas vacías | `test_history_skips_a_turn_whose_answer_is_empty_after_stripping_citations` | 1 |
| T1 sin cerrar en `Sources` | `test_no_pooled_connection_is_held_during_generation` | 1 |
| productor cancelado al terminar la respuesta | `test_client_disconnect_mid_stream_still_persists_the_full_turn` | 1 |
| reescritura en la primera pregunta | `test_query_analyzer_never_rewrites_a_first_question` | 1 |
| retrieval por `question` en vez de `retrieval_question` | `test_embedder_embeds_the_retrieval_question` | 1 |
| encoder que admite un segundo terminal | `test_sse_encoder_refuses_any_event_after_a_terminal` | 1 |
| heartbeat del servidor al doble de intervalo | `test_heartbeat_ping_is_sent_once_per_silent_interval` | 1 |
| techo máximo 300 s | `test_the_api_shutdown_budget_is_ordered_and_covers_the_longest_turn` | 1 |
| techo máximo 121 s (sólo `test_query_tuning.py`) | `test_query_tuning_rejects_out_of_range_values[turn_max_duration_s-121.0]` | 1 |
| uvicorn 135 → 125 / k8s 280 → 250 / margen T2 10 → 0 | `test_the_api_shutdown_budget_is_ordered_and_covers_the_longest_turn` (los tres) | 1 |
| rechazo de red sin `StreamInterruptedError` (RESILIENCE-001) | `test_a_network_drop_mid_body_warns_refreshes_and_never_retries` | 1 |
| heartbeat sin reiniciar el timer de inactividad | `test_stream_reader_idle_timeout_resets_on_any_byte_including_pings` | 1 |
| adopción y canonicalización en `meta` (stream vivo) | `test_canonicalization_happens_only_on_the_final_event` | 1 |
| sin abort al desmontar ("Nueva consulta" remonta el panel) | `test_new_query_mid_stream_aborts_and_renders_no_old_tokens`, `test_unmount_aborts_the_stream_and_drops_late_events` | 1 |
| sin abort al cambiar de conversación | `test_switching_conversation_mid_stream_aborts_it` | 1 |
| `scopeNotice` no se conserva | `test_a_scope_notice_survives_the_refetch_that_follows_a_vote` | 1 |
| sin retener la cita parcial | `test_a_partial_citation_marker_is_held_back_until_complete` | 1 |
| el hook ignora el timeout JSON | `test_a_json_query_that_times_out_warns_and_refreshes_like_a_cut` | 1 |
| adopción también en repreguntas | **sobrevive — equivalente** | 0 |

**Equivalente, con razonamiento sobre el código.** Quitar `variables.conversation_id !== null` de
`onInterrupted` hace que una repregunta cortada llame a `adoptConversation(X)`. `belongsToThisScreen`
exige `variables.conversation_id === activeConversationId`, y `meta` repite el `conversation_id` de la
repregunta (`stream_meta` → `plan.conversation_id`), así que `isNewAttachment` es falso: no se anuncia
adopción, no se navega y `setActiveConversationId` no cambia nada. La única escritura que queda,
`conversationCreatedHereRef = X`, es la misma que hace `onSuccess` en toda repregunta exitosa, y sólo
se lee cuando `resolvedPersistedScope === undefined`, un estado en el que `handleSubmit` no deja enviar
(`if (isConversationScopeUnresolved) return;`). No hay estado alcanzable que lo distinga.

**No distinguible:** "unión sobre TODOS los turnos cargados en vez de los del prompt". El generador
sólo ve `state["history"]`, que ya es la salida de `build_history`; los únicos turnos cargados que no
llegan al prompt son los de respuesta vacía, y ese caso es el mutante "historial sin omitir respuestas
vacías", que muere.

## Fase 8 — Pasos manuales post-deploy (usuario)

- [ ] 8.1 SigNoz: TTFT P50/P95 por endpoint, duración total, `rag.history.turns`/`chars` contra `llm.input_tokens`, duración de `rag.query_analyzer` en seguimientos vs primera pregunta, distribución de desenlaces (`completed`/`error`/`disconnect`).
- [ ] 8.2 UI en dev a través del ALB: el texto aparece incremental (sin buffering), "Nueva consulta" a mitad de stream, el voto sobrevive la recarga, turno fallido sin pulgares.

## Puntos a vigilar (ninguno bloquea apply)

- B3b es el lote más cercano al techo: si 4.2 rompe tests en masa, el agente MUST parar y reportar en vez de seguir.
- `terminationGracePeriodSeconds` actual de Helm acota el drain; un turno que no termina en la ventana se pierde (declarado en design). **Superado en 2b.3**: el chart fija 280 s (techo máximo 120 s) y el drain se deriva del techo.
- `get_stream_writer()` fuera de `astream` y el buffering de `ASGITransport` se verifican en 3.5 y 4.0.
