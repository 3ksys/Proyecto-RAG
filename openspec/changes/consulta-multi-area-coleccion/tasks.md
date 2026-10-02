# Tasks: consulta-multi-area-coleccion

Carril **Grande** (migración con tabla hija y drops, autorización sobre N entradas, RLS nueva,
revocación retroactiva en lectura). Insumos: `proposal.md`, `design.md` (D1–D14), `specs/*` (mandan
en el QUÉ; design manda en el CÓMO), `exploration.md`. Strict TDD: cada unidad RED (tests nombrados
por los specs) → GREEN → refactor. Un test que pasa en su primera corrida se considera sospechoso
hasta mutar lo que su aserción lee y verlo en rojo.

> **Nota de tamaño**: el skill fija 530 palabras. Se excede a propósito, igual que los tasks
> archivados de carril Grande: `CLAUDE.md` exige sets dirigidos, dependencias entre clústeres,
> mutación y gates explícitos.

**Comandos** (rutas de test: resolver con Glob antes de correr; NUNCA pipear el runner):
- `BE <files>` = `cd apps/backend && uv run pytest <files> --no-cov`
- `BEI <files>` = `docker version` (daemon, no puertos) y luego `KB_REQUIRE_INTEGRATION=1 uv run pytest <files> --no-cov` — un skip es fallo.
- `BGUARDS` = `test_conversation_scope.py test_require_dependency.py test_endpoint_schemas.py test_conversation_repository_port.py test_conversation_identity_axis.py` (unit). (Corregido en B2a: `test_require_scope_scope_declaration.py` no existe; ese guard es `test_require_dependency.py::test_require_scope_routes_declare_a_scope_or_are_allowlisted`.)
- `FE <files>` = `cd apps/frontend && npx vitest run <files>` (letra de unidad **mayúscula** en el cwd o vitest arranca cero workers; contar archivos que reportan).
- `FGUARDS` = `token-ledger`, `token-contrast`, `no-light-mode-tokens`, `tokens`, `no-hardcoded-colors`, `native-control-themed-background`, `components/text-field`, `no-viewport-height-in-app-shell-pages`, `no-app-shell-page-gutter`, `no-viewport-width-in-app`.
- Cada set dirigido incluye SIEMPRE los guards de su capa, nunca los tests de la unidad solos.

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | ~8.000–9.500 (tests ~60%); backend ~5.600, frontend ~3.000 |
| 400-line budget risk | High |
| Chained PRs recommended | No |
| Suggested split | Un solo PR (regla vigente del usuario: siempre un PR por cambio con `size:exception`) |
| Delivery strategy | exception-ok |
| Chain strategy | size-exception |

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: size-exception
400-line budget risk: High

Decisión registrada: el forecast supera ampliamente 400 líneas; NO se recomiendan PRs encadenados
porque el usuario fijó "un solo PR siempre, con `size:exception`". El costo de revisión se mitiga con
4R post-apply y commits por batch (frontera de rollback por batch).

### Batches de apply (por clúster de dependencias)

| Batch | Unidades | Líneas est. | Tokens est. | Docker | Paralelizable | Depende de |
|---|---|---|---|---|---|---|
| B1 Dominio y autorización | 1.1–1.6 (6) | ~1.100 | ~170k | No | Sí, con B4a/B4b | — |
| B2a Migración | 2.1–2.5 (5) | ~1.000 | ~190k | Sí | Sí, con B4 | B1 (1.1) |
| B2b Lectura de conversación | 2.6–2.10 (5) | ~1.300 | ~230k | Sí | Sí, con B4 | B1 (1.2, 1.4), B2a |
| B3a Escritura y `/query` | 3.1–3.6 (6) | ~1.300 | ~240k | Sí | Sí, con B4 | B1, B2a, B2b (2.6) |
| B3b Share, delete, borrado de área | 3.7–3.11 (5) | ~900 | ~200k | Sí | Sí, con B4 | B2a, B2b, B3a (3.1) |
| B4a Frontend: contrato, modelo, selector | 4.1–4.6 (6) | ~1.400 | ~210k | No | Sí (worktree) | contrato de los specs |
| B4b Frontend: cableado y e2e | 4.7–4.11 (5) | ~1.600 | ~240k | No | Sí (worktree) | B4a |
| BM Mutación | M.1–M.10 | ~0 neto | ~160k | Sí | No | todo apply + G1 |
| G Gates | G1–G4 | 0 | ~80k | Sí | No | todo |

El clúster 2 del design (~7 unidades) y el 3 (~6) se partieron: completos superaban los 250k
(el B-ii del rebrand ya lo excedió a ~2.300 líneas). El 4 se partió por la misma razón.

**Paralelismo de B4 (`9_parallel_writers`, exige `--note`)**: se sostiene. B1–B3 escriben solo en
`apps/backend/`; B4 solo en `apps/frontend/` (incluidos el mock backend y los e2e). Archivos
compartidos: `tasks.md` (el escritor de frontend NO lo edita; el orquestador marca sus casillas al
mergear el worktree) y el ledger de métricas (solo orquestador). Condiciones: (1) `types/api.ts` se
escribe contra los specs congelados; en el checkpoint post-B3b el orquestador compara
`api/schemas/{query,conversations}.py` contra `types/api.ts` antes de mergear; (2) solo sets
dirigidos en paralelo — nunca `test:coverage`, Playwright completo ni la suite backend concurrentes;
(3) el worktree paga su propio `npm install`.

### Suggested Work Units

| Unit | Goal | Likely PR | Focused test command | Runtime harness | Rollback boundary |
|------|------|-----------|----------------------|-----------------|-------------------|
| B1 | Tipo de alcance, perfil por carpeta, autorización inicial y re-autorización | PR único | `BE BGUARDS test_rbac*.py test_access_resolution.py test_rfc7807_handlers.py` | N/A: servicio puro, sin endpoint nuevo hasta B3a | `scope.py`, `access_resolution.py`, `rbac.py` (servicio + dependencia), `schemas/query.py`, `error_handlers.py` |
| B2a | Migración + RLS + backfill + downgrade | PR único | `BEI test_conversations_migration.py test_conversation_persistence_rls.py test_collections_rename_downgrade_guard.py` + `BE test_conversation_scope.py` | `alembic upgrade head` / `downgrade -1` contra el Postgres de testcontainers; conteos del log | archivo de migración `20261002_0001_*` |
| B2b | Visibilidad, `access_state`, alcance en detalle, listado | PR único | `BEI test_conversation_endpoints.py` + `BE BGUARDS` | `GET /conversations[/{id}]` con dos perfiles (dueño con y sin carpeta) | `conversation_repository.py` (lecturas), `conversations.py` router/schemas, entidad |
| B3a | Escritura del alcance, procedencia, orden nuevo de `/query`, span | PR único | `BEI test_query_endpoint.py test_query_persists_turn.py test_api_endpoints.py` + `BE BGUARDS test_pipeline_span.py` + tests unit de rag tocados | `POST /query` selección mixta → repregunta tras revocar una carpeta | `query.py`, rag nodes, `query_knowledge.py`, escritura del repo |
| B3b | Share, delete + auditoría, borrado de área | PR único | `BEI test_conversation_sharing.py test_conversation_endpoints.py test_area_deletion.py` + `BE BGUARDS test_area_deletion.py test_areas_router.py` | share a receptor con menor nivel → turno oculto; `DELETE /areas/{id}` en uso → 409 | `share_as_copy`, `delete_own`, `areas.py`, `area_deletion.py` |
| B4a | Tipos, `querySelection`, store, selector, cuerpo de `/query`, etiquetas | PR único | `FE FGUARDS <tests de la unidad>` | `npm run dev`: abrir selector, combinar área + carpeta | archivos nuevos + `types/api.ts`, `useQueryKnowledge.ts`, `ConversationListItem.tsx` |
| B4b | Cableado de páginas, solo lectura, reset por intención, avisos, e2e | PR único | `FE FGUARDS <tests>` + `npx playwright test <specs de 4.11>` | `npm run dev`: "Nueva consulta" en la misma URL resetea | páginas de chat, `ChatScopeBar`, `ChatPanel`, sidebar, Home |
| BM | Mutación de guards/fronteras | PR único | test que mata cada mutante | N/A: la mutación es el arnés | ninguno (se revierte con `cp` verificado por hash) |
| G | Gates una vez | PR único | comandos verbatim de CI | N/A: los gates son el arnés | ninguno (solo lectura) |

## B1: Dominio y autorización (sin Docker)

- [x] 1.1 RED (unit dominio, `test_conversation_scope.py`): `test_empty_selection_and_empty_folder_entry_are_rejected`, `test_the_same_area_in_two_entries_is_rejected`, `test_a_repeated_sensitivity_is_deduplicated_not_rejected`, `test_selection_entry_cap_accepts_100_and_rejects_101`, General con entradas y sensibilidad desconocida → `ValidationError`, orden conservado. GREEN `domain/value_objects/scope.py`: `ScopeEntry`, `selection`, `LEGAL_KINDS = ("general","selection")`, `MAX_SCOPE_ENTRIES = 100` (D1). La aserción LEGAL_KINDS↔texto de migración queda roja hasta 2.1: declararlo en el checkpoint.
- [x] 1.2 RED (`tests/unit/services/test_access_resolution.py`): `test_an_area_without_any_granted_sensitivity_is_absent_from_the_map`, carpeta concedida sin colección presente con `()`, `area_collection_ids`/`collection_ids` derivados del mapa. GREEN `access_resolution.py`, `ports/identity_port.py`, `identity_adapter.py`: `folder_collection_ids` (D4), fuera de `/me`.
- [x] 1.3 RED (unit servicio): entrada ajena en primera **y** última posición → 403; entera con `()` → conjunto vacío autorizado; carpeta no concedida en área concedida → 403 (variantes unit de `test_one_unauthorized_entry_rejects_the_whole_initial_selection` y `test_an_ungranted_folder_inside_a_granted_area_rejects_the_whole_selection`). GREEN `application/services/rbac.py` `authorize_scope` multi (D3, P3).
- [x] 1.4 RED (unit servicio): parcial → conjunto reducido + `{folders, areas}`; nada → `ScopeRevokedError`; General vacío → OK sin aviso; ausente ≠ `()`; carpeta concedida sin colección = disponible. GREEN `reauthorize_persisted_scope` + helper de disponibilidad por entrada reutilizable por D10.
- [x] 1.5 RED (`test_endpoint_schemas.py`, `test_require_dependency.py`): `test_query_request_requires_question_and_declared_scope` (cuerpo modificado), `test_query_response_scope_notice_is_null_without_degradation`, `test_query_response_omits_org_id_and_collection_identifiers`, `scope_kind: "area"` y forma ilegal → 403 en la dependencia. GREEN `api/dependencies/rbac.py` (parseo de `entries`), `api/schemas/query.py` (`entries` solo OpenAPI, sin `max_length`; `scope_notice`) (D2).
- [x] 1.6 RED (`test_rfc7807_handlers.py`): `ScopeRevokedError` → 403 problem+json con `type` propio, distinto del 403 de forma. GREEN `api/error_handlers.py`.

**Checkpoint orquestador B1**: `BE BGUARDS` verde salvo la aserción declarada de 1.1; fila de métricas.

## B2a: Migración (Docker, `KB_REQUIRE_INTEGRATION=1`)

- [x] 2.1 RED `test_conversation_scope.py` (LEGAL_KINDS contra el texto de la migración nueva), `test_conversations_migration.py`: `test_migration_keeps_the_resolved_collections_of_every_legacy_conversation`, `test_a_legacy_area_conversation_reads_as_one_whole_area_entry` (filas de dos orgs). GREEN `versions/20261002_0001_<rev>_conversation_scope_selection.py`, `down_revision = f5a6b7c8d9e0`, pasos 1–4 (backfill antes del CHECK). — Hecho como `20261002_0001_a6b7c8d9e0f1_conversation_scope_selection.py`. **Desvío**: los tests de datos de 2.1/2.3/2.4 viven en un módulo propio, `tests/integration/test_conversation_scope_selection_migration.py` (bajan el esquema, siembran la forma vieja y aseveran conteos sobre la tabla entera: necesitan una base cuya población controlan, y `test_conversations_migration.py` comparte la suya con un fixture de módulo). Ese archivo conserva el catálogo (`_EXPECTED_COLUMNS`) y suma `_downgrade_through_the_collection_guard`.
- [x] 2.1b **Movido a B2a por re-plan del orquestador** (razón: la migración retira `conversations.area_id`/`collection_id` y el INSERT del repositorio seguía ligando `area_id` hasta 3.1, así que todo test de integración que escribe por el repositorio fallaba entre B2a y B3a). Persistencia del ALCANCE en `conversation_repository.py`: `insert_conversation` escribe la fila + `INSERT ... unnest` de entradas en la misma transacción (con chequeo de rowcount); `find_own` devuelve `ConversationRef(id, scope)` leyendo `scope_kind` + entradas en orden; `find_own_for_share`/`share_as_copy` leen y copian entradas y `source_collection_ids` verbatim; `delete_own` borra las entradas entre turnos y padre; detalle/listado/rename proyectan el área de una selección de UNA entrada (transitorio hasta 2.9/2.10). Una selección persistida sin entradas (o General con entradas) → `ScopeRevokedError`, nunca 500 ni General. Borrado el puente `_legacy_scope_columns`/`_scope_from_legacy_columns`. Eje `CONVERSACIONES` de `DELETE /areas` y `_CONVERSATION_FOREIGN_KEYS` pasados a `conversation_scope_entries` (la sentencia vieja nombraba columnas retiradas).
- [x] 2.2 RED `test_conversation_persistence_rls.py`: `test_query_scope_selection_tables_have_rls_enabled_and_forced`, `test_selection_entries_are_isolated_by_owner_within_an_org`, `test_selection_entry_insert_with_a_foreign_owner_is_rejected`, `test_app_role_grant_on_scope_entries_has_no_update`, `test_the_app_role_cannot_update_a_scope_entry`, `test_query_scope_selection_tables_fail_closed_without_guc`, `test_query_scope_selection_foreign_keys_are_composite_with_org_id`, `test_selection_entries_reject_a_repeated_area_and_an_illegal_sensitivity_array`, `test_conversation_tables_have_no_soft_delete_column`. GREEN tabla + RLS + GRANT `SELECT, INSERT, DELETE` + CHECK (D7). — `test_conversation_tables_have_no_soft_delete_column` vive en `test_conversations_migration.py` (no en el de RLS); conjunto exacto actualizado allí.
- [x] 2.3 RED `test_migration_backfills_legacy_turn_provenance_with_the_q2_rule` (borrada, `source_url` en dos colecciones, `sources=[]`, única), `test_deleting_a_source_after_the_migration_does_not_hide_a_backfilled_turn`, conteos logueados verificados sobre el logger raíz (no `caplog`). GREEN paso 5 (D6). — `test_deleting_a_source_after_the_migration_does_not_hide_a_backfilled_turn` evalúa el predicado D8 en SQL; la mitad "el lector abre el detalle" la hereda 2.7 cuando exista el filtro de visibilidad.
- [x] 2.4 RED `test_downgrade_refuses_a_conversation_with_several_entries`, `test_downgrade_refuses_a_conversation_with_explicit_folders`, `test_downgrade_rebuilds_the_single_area_pair_when_every_scope_is_representable`; `test_collections_rename_downgrade_guard` sigue verde. GREEN downgrade con negativa por conteo. — `test_collections_rename_downgrade_guard` ahora siembra en `f5a6b7c8d9e0` (la columna `collection_id` vuelve VACÍA del downgrade nuevo, pérdida declarada).
- [ ] 2.5 MEDIR (sin código, antes del merge): contra la base dev, la consulta de clasificación del backfill en solo lectura → turnos visibles / sin citas / ocultos por incierto, y máximo de áreas por org contra el tope 100. Registrar en Engram y en la descripción del PR; cerrar las dos preguntas abiertas del design. — PENDIENTE: SQL + script listos (`apps/backend/scripts/measure_scope_selection_backfill.py`, solo lectura, `--print-sql`; probado en testcontainer: superusuario mide, rol sujeto a RLS se niega con exit 2). Falta una conexión a dev con un rol que saltee RLS (el master de RDS no lo hace); no hay base dev local configurada.

**Checkpoint B2a**: `BEI` de los tres archivos + `BE BGUARDS` verdes (la aserción de 1.1 ya verde).

## B2b: Lectura de conversación (Docker)

- [x] 2.6 RED `test_conversation_repository_port.py`, `test_conversation_identity_axis.py`, `test_conversation_projections_never_expose_owner_user_id_or_org_id`, `test_conversation_projections_are_frozen`. GREEN `domain/entities/conversation.py` (sin `area_id`/`collection_id`, con entradas), `ports/conversation_repository_port.py`. — Hecho. `Conversation.collection_id` retirado (y `query.py` deja de pasarlo); el repo ya no lo rechaza en runtime. Puerto: `ConversationScopeEntryView(area_id, area_name, sensitivities)` con `to_scope_entry()`; `ConversationSummary.scope_entries/access_state`; `ConversationTurn.hidden` con contenido nullable; `ConversationDetail.access_state/scope_entries`; `list_own`/`get_own_detail`/`rename` reciben `readable` keyword-only sin default. `source_collection_ids` sumado al conjunto prohibido de las proyecciones.
- [x] 2.7 RED (`test_conversation_endpoints.py`): `test_an_own_turn_citing_a_revoked_folder_is_hidden_on_read`, `test_a_turn_is_hidden_when_any_of_its_cited_folders_is_unreadable`, `test_regaining_access_shows_the_hidden_turn_again`, `test_a_turn_without_citations_is_always_visible`, `test_a_turn_with_null_provenance_is_hidden_for_every_reader`, `test_a_turn_citing_a_deleted_collection_is_hidden`, `test_hidden_turns_keep_their_place_in_the_detail_window`; aserción de nulos sobre la fila SQL (los seis campos). GREEN predicado `visible` + `CASE` con `:readable = authorized.profile.collection_ids`, turno discriminado por `hidden` (D8). — Hecho. `_visible_turn` (`IS NOT NULL AND <@ CAST(:readable AS uuid[])`); `_LIST_TURNS_SQL` con `CROSS JOIN LATERAL` + `CASE WHEN v.visible` sobre los seis campos y `NOT v.visible AS hidden`; `:readable = profile.collection_ids` en los tres reads. La aserción de nulos sobre la fila SQL vive en `test_an_own_turn_citing_a_revoked_folder_is_hidden_on_read`. `test_deleting_a_source_after_the_migration_does_not_hide_a_backfilled_turn` pasó a evaluar el `_LIST_TURNS_SQL` real en vez de una copia del predicado.
- [x] 2.8 RED `test_access_state_is_computed_over_every_turn_not_the_page`, `test_a_conversation_with_no_visible_turn_is_blocked_but_stays_listed_and_deletable`, `test_owner_with_an_empty_authorized_set_can_open_their_own_conversation`; existentes `test_detail_window_is_the_most_recent_turns_not_the_oldest`, `test_detail_includes_failed_turn_with_null_answer`. GREEN agregado de `access_state` en el encabezado. — Hecho. `turn_count`/`visible_count` sobre TODOS los turnos en el encabezado (`LATERAL` sobre tabla derivada: el primer WHERE sigue siendo el de identidad) y `_access_state` puro (`blocked` exige al menos un turno). `_seed_turn` de los tests siembra `'{}'` por defecto, así los tests de ventana/confianza siguen leyendo turnos completos.
- [x] 2.9 RED `test_detail_scope_entries_report_availability_computed_on_each_read`. GREEN `scope.entries[].available` con el helper de 1.4 (D10). — Hecho. `_LIST_SCOPE_ENTRIES_SQL` suma `area_name` (JOIN areas); el detalle valida con `_scope_from_persisted` (falla cerrado) y el router calcula `available` con `RbacService.entry_availability` inyectado. Cable: `scope: {kind, entries[{area_id, area_name, sensitivities, available}]}`, sin `scope_kind`/`area_id` de nivel superior.
- [x] 2.10 RED `test_list_projection_resolves_entry_names_and_access_state_in_one_statement`, `test_list_projection_keeps_general_conversations_with_no_entries`, `test_list_projection_area_name_follows_the_area_rename_without_backfill`, `test_conversation_list_item_exposes_exactly_the_projection_fields`, `test_list_conversations_resolves_entry_area_names_and_keeps_general_rows_with_no_entries`, `test_list_conversations_emits_the_entries_key_as_an_empty_array_not_omitted`, `test_a_blocked_conversation_stays_in_the_list_with_its_title_and_count`, `test_list_conversations_returns_rows_of_every_scope_without_partition`; sin cambios y verdes: `test_list_conversations_plan_scans_activity_index_without_aggregate_node`, `test_project_filtered_list_plan_scans_the_partial_project_activity_index`. GREEN `LATERAL` (D9), aplicado DESPUÉS del `LIMIT`; reescribir docstring de `list_person_conversations` (`conversations.py:472-479`). — Hecho. **Desvío de D9 (forma, no propiedad)**: subconsultas escalares correlacionadas (`_scope_entries_json`, `_visible_turn_count`) en vez de `LATERAL`; son `SubPlan` evaluados sólo para las filas que pasan el `LIMIT` y conservan la cadena externa `Limit → Index Scan` que recorren los dos tests de plan (un `LATERAL` pone un Nested Loop arriba del Limit). Esos dos tests sólo cambiaron el diccionario de binds (nota en el spec delta). Docstring de `list_person_conversations` reescrito (Q1). Guards textuales de `collection_id` pasados a regex con borde de palabra (`source_collection_ids` lo contiene).

**Checkpoint B2b**: `BEI test_conversation_endpoints.py` + `BE BGUARDS`.

## B3a: Escritura y `POST /query` (Docker)

- [x] 3.1 (Alcance reducido por re-plan del orquestador: la escritura/lectura de entradas se hizo en B2a, ver 2.1b; acá queda la procedencia por turno `source_collection_ids` del writer de `/query` y los tests de integración de abajo.) RED `test_a_selection_persists_its_entries_in_order`, `test_a_selection_keeps_its_entries_across_reads`, `test_a_conversation_created_without_declaring_a_scope_defaults_to_general`, `test_general_is_not_a_row_in_areas`, `test_all_areas_selected_by_hand_persist_as_a_selection_not_general`. GREEN repo: `INSERT ... unnest` de entradas, `find_own` trae alcance + entradas, turno con `source_collection_ids`. — Hecho. `ConversationMessage.source_collection_ids: tuple|None = ()` (default = forma del turno fallido, `'{}'` visible) con invariante: `sources` no vacío + `()` → `ValueError` (nunca `'{}'` con citas). `insert_message` liga la columna verbatim (`None`→NULL, `()`→`'{}'`). Tests de integración de entradas en `test_query_persists_turn.py`.
- [x] 3.2 RED (unit rag + integración): `test_a_new_turn_records_the_collections_of_its_citations`, `test_a_turn_without_citations_records_an_empty_provenance`, `test_a_cited_chunk_without_collection_persists_the_whole_authorized_set`, `test_turn_provenance_never_appears_in_an_api_response`. GREEN `RetrievedChunk.collection_id`, `retrieval_adapter.py`, `reranker.py`, `generator.py`, `aggregate_decline.py`, `rag/state.py`, `query_knowledge.py` (D5). — Hecho. Fallback en `generator.turn_provenance`: un chunk citado sin `collection_id` → el conjunto autorizado entero (`state.collection_ids`); el use case lo propaga (`None` si ningún nodo lo produjo) y el router escribe `None` (NULL, oculto) para un resultado citado sin procedencia. `test_a_cited_chunk_without_collection_persists_the_whole_authorized_set` corre el grafo real (unit, `tests/unit/rag/test_turn_provenance.py`).
- [x] 3.3 RED (selección inicial): `test_one_unauthorized_entry_rejects_the_whole_initial_selection`, `test_an_ungranted_folder_inside_a_granted_area_rejects_the_whole_selection`, `test_a_fully_authorized_initial_selection_returns_200_and_writes_the_turn`, `test_phantom_and_foreign_areas_in_a_selection_are_indistinguishable`, `test_mixed_selection_retrieves_only_from_the_named_folders`, `test_general_combined_with_entries_is_rejected_before_retrieval`, `test_the_legacy_area_scope_kind_is_no_longer_legal`, `test_a_collection_id_in_the_query_body_has_no_effect`, `test_whole_area_entry_and_general_follow_the_current_grants`, `test_query_persists_the_scope_that_authorized_the_request`, `test_query_with_an_unresolvable_scope_is_403_not_422_or_500`, `test_query_on_a_granted_area_with_an_empty_set_returns_200_with_zero_chunks`. GREEN `api/routers/query.py` rama nueva + escritura 6b. — Hecho. Integración contra un catálogo de carpetas sembrado (Tecnología P/R/C, Marketing C, Ventas P, un chunk por carpeta). Parametrización de `..._unresolvable_scope_...` reescrita (galaxy, `area`, selección vacía, General con entradas). El test de deduplicación de integración se llama `test_a_repeated_sensitivity_in_a_query_is_persisted_and_retrieved_once` (el nombre del spec lo usa el test de dominio de B1); cita del spec corregida.
- [x] 3.4 RED (repregunta): `test_follow_up_ignores_the_client_scope_and_uses_the_persisted_one` (unit router: retrieval recibe solo A), `test_an_unauthorized_scope_in_a_follow_up_body_does_not_reject_it`, `test_post_query_follow_up_with_a_foreign_area_in_the_body_is_not_403`, `test_follow_up_reauthorization_runs_before_retrieval_and_llm`, `test_follow_up_with_no_available_part_costs_no_retrieval_or_llm`, `test_no_available_part_rejects_the_follow_up_and_writes_nothing`, `test_losing_an_explicit_folder_degrades_and_warns_with_the_count`, `test_losing_a_whole_area_entry_degrades_and_warns_with_the_count`, `test_a_reduction_inside_a_whole_area_entry_does_not_warn`, `test_general_follow_up_never_carries_a_degradation_warning`, `test_a_granted_folder_without_a_collection_is_available_not_revoked`; invariantes existentes `test_updated_at_touch_is_the_last_statement_of_the_query_transaction`, `test_failed_pipeline_persists_turn_with_null_answer_and_returns_problem_json`, `test_foreign_conversation_id_rejected_before_retrieval_and_writes_nothing`. GREEN paso 4c, UNA variable `collection_ids`, docstring del orden (D3). — Hecho. Paso 4c en `query.py`: `rbac` inyectado por `Depends(get_rbac_service)`; `ScopeRevokedError` dentro de la transacción → rollback, 403 `scope-revoked`. El nombre del spec es de integración; la variante unit lleva otro nombre (`test_a_follow_up_retrieves_from_the_reauthorized_persisted_scope_only`).
- [x] 3.5 RED (`tests/unit/observability/test_pipeline_span.py`): `test_query_router_emits_rag_pipeline_span_with_scope_and_org`, `test_query_router_span_never_carries_a_collection_id`, `test_query_router_span_emits_only_the_available_entries_on_a_degraded_follow_up`, `test_query_router_span_marks_a_scope_revocation`, `test_query_router_omits_scope_area_ids_in_general_mode` (reapunta `..._area_id_...`). GREEN span (D11). — Hecho. `_set_scope_attributes` tras el paso 4c (alcance que rige); puente `scope.area_id` de B1 borrado; revocación marca `scope.revoked` + `StatusCode.ERROR`.
- [x] 3.6 Barrido de llamadores: grepear `scope_kind.*area`, `area_id`, `collection_id` en `tests/` SIN `head` y actualizar cuerpos de `test_api_endpoints.py` (`test_post_query_*`), `test_b3_e2e.py`, `test_mvp1_access_model.py`, `test_personal_projects_endpoints.py`, `test_areas_catalog.py`, `test_personal_projects_migration.py`; `BEI` de cada uno. — Hecho. Los demás llamadores ya usaban General (legal). Reapuntados: `_post_query` y la lectura del alcance persistido en `test_query_persists_turn.py`, el body de `test_admin_can_query_an_area_created_by_post_areas`, y los dos tests de `test_conversation_persistence_rls.py` (procedencia). Citas por línea del spec actualizadas.

## B3b: Share, delete y borrado de área (Docker)

- [x] 3.7 RED (`test_conversation_sharing.py`): `test_shared_copy_preserves_scope_entries_and_turn_provenance`, `test_shared_copy_keeps_a_null_provenance_null`, `test_share_copy_preserves_the_provenance_of_each_turn`, `test_the_share_source_read_projects_the_whole_declared_scope_of_the_row`, `test_shared_copy_preserves_the_source_scope_kind_and_area` (cuerpo modificado), `test_recipient_can_continue_shared_copy_without_affecting_original`. GREEN `share_as_copy` (entradas bajo GUC del receptor, después del padre).
- [x] 3.8 RED `test_shared_conversation_hides_turns_after_recipient_level_change` (reemplaza `..._survives_...`), `test_a_shared_conversation_with_no_visible_turn_is_blocked_for_the_recipient_only`, `test_snapshot_does_not_grant_new_retrieval_access`. Si pasan sin código nuevo, mutar el predicado de 2.7 y ver el rojo.
- [x] 3.9 RED `test_deleting_a_conversation_deletes_its_selection_entries`, `test_deleting_the_parent_without_its_scope_entries_fails_with_23503`, `test_child_delete_by_conversation_id_is_not_project_scoped`, `test_delete_gate_and_parent_delete_share_the_same_identity_predicate`, `test_delete_a_general_conversation_returns_204`, `test_owner_with_an_empty_authorized_set_can_delete_their_own_conversation`, `test_delete_conversation_logs_one_audit_line_with_org_scope_and_turn_count` (lista de `area_id`, logger raíz), `test_delete_of_a_general_conversation_audits_general_scope_with_no_area`. GREEN `delete_own` (DELETE hijo explícito, FK `NO ACTION`) + línea de auditoría en `api/routers/conversations.py`.
- [x] 3.10 RED `test_a_selection_entry_blocks_the_deletion_of_its_area_by_foreign_key`, `test_delete_areas_blocked_by_a_selection_naming_one_of_its_folders`, `test_delete_areas_blocked_by_an_area_scoped_conversation`, `test_delete_areas_blocked_by_another_owners_conversation_via_the_foreign_key`, `test_turn_provenance_does_not_block_area_deletion`, `test_delete_areas_maps_an_unknown_foreign_key_violation_to_en_uso`, `test_area_in_use_priority_lists_the_six_axes_in_spec_order`. GREEN eje `EXISTS` en `areas.py`, frozenset en `area_deletion.py`.
- [x] 3.11 Nota de citas (requirements REMOVED): grepear SIN `head` en código y tests `compartir-es-snapshot-y-el-riesgo-esta-aceptado` y `test_shared_conversation_survives_recipient_level_change` (incl. `conversation-endpoints:1260-1263`) y reapuntar en el mismo commit; re-grepear citas por línea de los archivos tocados.

**Checkpoint B3b**: `BEI` de todos los archivos de integración tocados + `BE BGUARDS`; comparar `api/schemas/*.py` contra `types/api.ts` de B4a antes de mergear el worktree.

## B4a: Frontend — contrato, modelo y selector (worktree aislado)

- [x] 4.1 RED tests de tipos de `chat-query §types-api-espeja-contrato-backend-frozen` (`@ts-expect-error` del turno oculto, uniones cerradas de `access_state`), `test_query_response_type_requires_conversation_and_message_ids`, `test_area_access_type_requires_sensitivities`. GREEN `types/api.ts`.
- [x] 4.2 RED (`querySelection.test.ts`): reglas de D12, `test_whole_area_and_its_folders_are_mutually_exclusive`, `test_unchecking_the_last_entry_leaves_an_empty_selection_that_disables_send` (parte modelo), `toWire`, `fromEntryScope`, `scopeLabel` (P7). GREEN `lib/chat/querySelection.ts`.
- [x] 4.3 RED store: `startNewQuery` produce `draftId` nuevo en cada llamada aunque la entrada sea igual; `setSelection`. GREEN `stores/chatQueryDraftStore.ts` (D13).
- [x] 4.4 RED (`AreaFolderScopeSelector.test.tsx`): `test_area_selector_lists_todas_plus_granted_areas_and_enabled_folders_only`, `test_area_selector_todas_is_exclusive_both_ways`, `test_area_selector_combines_a_whole_area_and_a_loose_folder`, `test_area_selector_with_empty_access_offers_only_todas`, `test_area_selector_escape_closes_and_returns_focus`, `test_selector_folders_are_sensitivities_not_collection_names_or_ids`, `test_area_selector_offers_only_the_enabled_folders_of_each_area`, `readOnly`. GREEN componente; borrar `AreaScopeSelector.tsx` y su test.
- [x] 4.5 RED (`useQueryKnowledge.test.ts`): `test_use_query_knowledge_posts_to_query_with_correct_body`, `test_query_body_declares_general_scope_explicitly`, `test_query_body_sends_the_selection_as_area_entries`, `test_query_body_omits_entries_for_general_scope_even_if_the_caller_passed_them`, `test_follow_up_body_carries_no_scope`, `test_query_body_does_not_carry_a_scalar_collection_id`. GREEN `lib/api/useQueryKnowledge.ts` (borrar `..._sends_area_id_when_scope_kind_is_area` y `..._omits_area_id_...`).
- [x] 4.6 RED (`ConversationListItem.test.tsx`, sidebar): `test_conversation_list_item_renders_the_area_name_from_the_row`, `..._labels_explicit_folders_with_area_and_folder_names`, `..._labels_several_entries_as_first_plus_count`, `..._labels_general_scope_as_todas`, `..._marks_a_blocked_conversation_after_its_original_title`, `..._does_not_mark_partial_or_ok_conversations`, `..._marks_a_blocked_shared_conversation`, `test_renaming_a_blocked_conversation_prefills_the_original_title`, `test_sidebar_lists_a_blocked_conversation_with_the_unavailable_marker`, `test_sidebar_history_does_not_fetch_per_row`, `test_history_row_and_area_selector_share_the_same_label`. GREEN `ConversationListItem.tsx` + i18n es/en.

## B4b: Frontend — cableado y e2e (worktree aislado; depende de B4a)

- [x] 4.7 RED (`ChatPage.test.tsx`): `test_area_selector_reflects_the_scope_from_the_home_card_url`, `test_adding_areas_on_a_new_chat_keeps_the_url_and_scopes_the_first_query`, `test_area_selector_is_disabled_while_a_query_is_in_flight`, `test_area_selector_does_not_label_an_unknown_area_as_todas`, `test_home_card_url_stays_on_the_entry_area_after_adding_areas`, `test_first_query_from_a_scoped_card_carries_the_preselected_scope`. GREEN `ChatScopeBar.tsx`, `chat/page.tsx`; retirar `resolveScopeSelection` de `scopeSelection.ts`.
- [x] 4.8 RED `test_area_selector_shows_the_persisted_scope_of_an_existing_conversation`, `test_area_selector_is_read_only_in_an_existing_conversation`, `test_follow_up_in_existing_conversation_sends_no_scope`, `test_read_only_selector_marks_unavailable_entries_from_the_detail`, `test_composer_is_disabled_when_no_scope_entry_is_available` (General `blocked` habilitado). GREEN `chat/[conversationId]/page.tsx`.
- [x] 4.9 RED `test_new_query_on_the_same_url_resets_the_selection_to_todas`, `test_home_card_resets_the_selection_to_its_area_even_on_the_same_url`, `test_reload_restores_only_the_entry_area_from_the_url`, `test_a_late_first_turn_answer_does_not_overwrite_the_new_screen_selection`, `test_a_late_first_turn_answer_does_not_navigate_away_from_another_conversation`, `test_a_late_blocked_detail_does_not_replace_the_current_screen`, `test_activating_the_bar_twice_on_the_same_url_starts_two_distinct_chats`. GREEN `onClick → startNewQuery` en `AppSidebar`, `HomeClient`, `SidebarPinnedProjects`, `PersonalProjectDetailPanel`; `ChatPanel key={draftId}`; guarda `issuing_draft_id` contra `getState()` en el `onSuccess` y en ambos lados del `await` de `handleConversationAdopted` (D14).
- [x] 4.10 RED (`ChatPanel.test.tsx`): `test_a_hidden_turn_renders_the_access_notice_in_place`, `test_a_blocked_conversation_renders_the_notice_not_the_empty_state`, `test_a_degraded_answer_shows_the_unavailable_count`, `test_the_no_available_folder_rejection_has_its_own_message`. GREEN `ChatPanel.tsx` + i18n.
- [x] 4.11 e2e (mock backend con la forma nueva): `mixed_selection_travels_in_the_body_and_becomes_read_only`, `new_query_link_on_the_same_url_resets_the_selection`, `hidden_turn_renders_the_access_notice`, `blocked_conversation_is_listed_with_the_unavailable_marker`. Nota de citas (REMOVED `selector-area-de-consulta-single-select`): actualizar `ChatScopeBar.tsx:15`, `tests/unit/ChatPage.test.tsx:1022`, `tests/unit/messages/rebrand-copy.test.ts:8` y grepear el nombre sin `head`.

**Checkpoint B4**: `FE FGUARDS` + todos los tests de B4; Playwright dirigido NO concurrente con un `BEI`.

## BM: Mutación (obligatoria, contra el código final, después de G1)

Protocolo: backup con `cp` justo antes de cada ronda, hash antes de mutar y después de revertir,
confirmar que el reemplazo matcheó (OK/MISS), distinguir exit 1 (fallo real) de exit 2 (colección).

- [ ] M.1 Constructor de `ConversationScope`: quitar cada rama; merge en vez de rechazo → tests de 1.1.
- [ ] M.2 `authorize_scope`: `any`↔`all`, iterar `[1:]`/`[:-1]`, `in`→`not in` → `test_one_unauthorized_entry_rejects_the_whole_initial_selection` (primera y última) y 1.3.
- [ ] M.3 `reauthorize_persisted_scope`: contar mal, rechazar parcial, aceptar total, colapsar ausente/`()` → 1.4 y `test_a_granted_folder_without_a_collection_is_available_not_revoked`.
- [ ] M.4 Rama existente usa `authorized.collection_ids` → `test_follow_up_ignores_the_client_scope_and_uses_the_persisted_one`.
- [ ] M.5 Re-autorizar después de `uc.execute` → `test_follow_up_reauthorization_runs_before_retrieval_and_llm`, `test_follow_up_with_no_available_part_costs_no_retrieval_or_llm`.
- [ ] M.6 `<@`→`&&`; `NULL` visible; sacar una columna del `CASE` → `test_a_turn_is_hidden_when_any_of_its_cited_folders_is_unreadable`, `test_a_turn_with_null_provenance_is_hidden_for_every_reader`, aserción de nulos de 2.7.
- [ ] M.7 Fallback de procedencia a `()` → `test_a_cited_chunk_without_collection_persists_the_whole_authorized_set`.
- [ ] M.8 Nombre de FK fuera del frozenset → `test_delete_areas_blocked_by_another_owners_conversation_via_the_foreign_key`; quitar el DELETE hijo → `test_deleting_a_conversation_deletes_its_selection_entries`.
- [ ] M.9 Agregar `UPDATE` al GRANT → `test_app_role_grant_on_scope_entries_has_no_update`, `test_the_app_role_cannot_update_a_scope_entry`.
- [ ] M.10 Guarda `issuing_draft_id` contra el closure; quitar `key={draftId}` → `test_a_late_first_turn_answer_does_not_overwrite_the_new_screen_selection`.

## Gates (una vez; verbatim de `.gitlab/ci/lint.yml` y `test.yml`; nunca dos suites pesadas a la vez)

- [ ] G1 `cd apps/backend` → `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src`, `uv run lint-imports`; `cd apps/frontend` → `npm run lint`, `npm run typecheck`, `npm run typecheck:e2e`. (Antes de BM.)
- [ ] G2 Backend: `docker version`; `KB_REQUIRE_INTEGRATION=1`; `uv run pytest -v -m "not memory" --no-cov` partido por lista ordenada de archivos (cada tramo < 10 min, exit leído sin pipe, 0 skips); luego aislado `uv run pytest -v -o addopts="" -m memory`.
- [ ] G3 Frontend: `npm run test:coverage` en background (~15 min), verificar conteo de archivos; después, `npx playwright test` (mock backend).
- [ ] G4 `python scripts/check-spec-citations.py`; `task ci:validate`; `git diff --stat` proporcional (CRLF). Si un gate toca un archivo mutado, repetir su ronda de BM.

## C1/C2 correction (transacción única de corrección del 4R; 2 unidades)

Ledger congelado: solo los dos CRITICAL corroborados. Las filas WARNING/SUGGESTION son `info` y no
se tocan acá.

- [x] C1 — RELIABILITY-001 (+ READABILITY-002): en `/chat` reanudando la última conversación, la
  disponibilidad salía de la fila del LISTADO (sin `available`), así que nunca se marcaba una
  entrada ni se cerraba el composer. Ahora `ChatPanel.tsx` lee `available` SOLO del detalle
  (`turnsQuery.data.scope`) en las dos rutas; la fila del listado queda como placeholder de tipo y
  nombres hasta que llega el detalle. Se quitó el ensanchamiento `available?: boolean` (tipo común
  `PersistedScope`) y se corrigió el doc de `ChatScopeControlState.unavailableAreaIds`. RED
  (`ChatPage.test.tsx`, ruta `/chat` desnuda): `test_resuming_the_latest_conversation_disables_the_composer_when_no_entry_is_available`,
  `test_resuming_the_latest_conversation_marks_only_the_revoked_entry`,
  `test_resuming_the_latest_general_conversation_keeps_the_composer_enabled_when_blocked`.
  Además: `prefer-const` preexistente en HEAD (`test_a_late_blocked_detail_does_not_replace_the_current_screen`)
  rompía `npm run lint` del mismo archivo; se reemplazó el `let` por un holder.
- [x] C2 — RESILIENCE-001, opción B (Q4 en `exploration.md`): `SET LOCAL lock_timeout = '5s'` al
  empezar `upgrade()` y `downgrade()` de `a6b7c8d9e0f1` (sin `statement_timeout`, razonado en el
  docstring); el rechazo del downgrade apunta al runbook
  `docs/setup/consulta-multi-area-coleccion-deploy-runbook.md` (fix forward, nunca volver a la
  imagen anterior tras migrar, límites del downgrade, conteos del Job, medición 2.5 antes del
  deploy), indexado en `docs/setup/README.md`. `proposal.md` (Rollback Plan) y `design.md`
  (Migración / rollout) apuntan al runbook. RED (`test_conversation_scope_selection_migration.py`):
  `test_upgrade_fails_fast_behind_a_lock_on_areas_and_leaves_the_schema_untouched`,
  `test_downgrade_fails_fast_behind_a_lock_on_areas_and_leaves_the_schema_untouched`, y la
  aserción de runbook en `_assert_refused_and_untouched` (los dos tests de rechazo).

## Post-apply (no es tarea de apply)

Review **4R** (risk, resilience, readability, reliability) vía `review/start(target)`: árbol sin
modificaciones ajenas, política escrita antes, `--intended-untracked-manifest` con los archivos nuevos.
