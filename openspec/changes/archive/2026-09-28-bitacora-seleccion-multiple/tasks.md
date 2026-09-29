# Tasks: bitacora-seleccion-multiple

**Carril**: Grande (una decisión de autorización nueva sobre **varias** colecciones por request; sin
migración). **Modo TDD estricto**: cada unidad lleva su RED **observado** antes del GREEN. Backend:
`uv run pytest ... -m "not memory" --no-cov` desde `apps/backend`, con `KB_REQUIRE_INTEGRATION=1`;
integración contra Postgres real (testcontainers) como `mobeats_app` bajo RLS. Frontend:
`npm run test -- ...` y `npm run typecheck` desde `apps/frontend`.

> **Nota de tamaño — desviación declarada.** Se excede el presupuesto del skill igual que el
> `tasks.md` de `asignar-rol-administrador`: `openspec/config.yaml` §rules.tasks exige fases,
> numeración jerárquica y dependencias explícitas, y el ciclo tiene dos deltas y ~45 verificadores.

**Set dirigido transversal — va SIEMPRE en toda corrida de frontend** (abreviado `$GUARDS`):
`token-ledger token-contrast text-field no-light-mode-tokens no-viewport-height-in-app-shell-pages
no-app-shell-page-gutter native-control-themed-background`.

**Regla de tiempo para todo agente — vale en cada clúster.** Ningún comando en foreground más de
**~5 min**: el watchdog mata al agente a los 600 s, y ya murieron varios así. Toda corrida que pueda
pasar de eso (integración con varios archivos, `EXPLAIN` con volumen, frontend con coverage) va en
**background** con salida a archivo, sin pipear el runner (`${PIPESTATUS[0]}` o redirección), y se
consulta por polling. La suite completa **no la corre ningún agente**: la corre el orquestador (3.2).

---

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | **1.800 – 2.500** autoradas (adiciones + borrados) |
| 400-line budget risk | **High** |
| Chained PRs recommended | Yes |
| Suggested split | Clúster 1 + 2 (backend) → Clúster 3 (frontend) |
| Delivery strategy | exception-ok |
| Chain strategy | **size-exception, un solo MR a `dev`** (decisión vigente del usuario para ciclos Grande; D9 además exige un solo despliegue: el bundle viejo le pega a la ruta retirada) |

Decision needed before apply: No
Chained PRs recommended: Yes
Chain strategy: size-exception
400-line budget risk: High

**Dependencia de rama**: `feat/selector-multiple-de-colecciones` MUST estar mergeada en `dev` antes de
abrir el MR de esta rama (`CollectionMultiSelector`, `lib/sourcesSelection.ts` y
`sourcesSelectionStore` salen de ahí; ya están en el árbol de esta rama, V6). Si no lo está, el MR
arrastra el diff de la otra rama.

**De dónde sale el número** (señales, no diff): servicio + factory + `AuthorizedCollections` (~120);
esquema, ruta, `main.py` (~60); puerto, adaptador `LATERAL`, doble (~120); guards (~160); unit de
factory (~250); unit e integración de ruta (~250); integración de listado multi y `EXPLAIN` (~450);
`collectionSelection`, store, hook (~180); tabla y página (~220); tests de frontend (~500). Los tests
son el 60-70%, como en el resto del repo.

### Suggested Work Units

| Unit | Goal | Likely PR | Focused test command | Runtime harness | Rollback boundary |
|---|---|---|---|---|---|
| L1 | Puerto, doble y adaptador con `collection_ids`; tests N=1 migrados | MR único | `uv run pytest tests/integration/test_drive_sync_event_log_listing.py tests/unit/test_drive_sync_events_endpoint.py -m "not memory" --no-cov` | `docker version`; Postgres de testcontainers como `mobeats_app` | Revertir firma del puerto, doble y `_compose_listing` |
| L2 | Semántica multi-colección del `LATERAL` | MR único | ídem L1 | ídem | Quitar las constantes `LATERAL` |
| L3 | `EXPLAIN ANALYZE` en dos variantes | MR único | `uv run pytest tests/integration/test_drive_sync_event_log_listing.py -k explain_or_plan -m "not memory" --no-cov` (background) | ídem, org y volumen propios | Borrar los dos tests |
| L4 | Conjunto vacío en el adaptador | MR único | ídem L1 | ídem | Quitar la rama `ValueError` |
| A1 | Servicio y factory de conjunto | MR único | `uv run pytest tests/unit/test_require_admin_subject_many.py --no-cov` | N/A: dependencias sobrescritas; el runtime real lo cubre A4 | Borrar `authorize_admin_subject_many`, `require_admin_subject_many`, `AuthorizedCollections` |
| A2 | Esquema, ruta bare, retiro de la vieja | MR único | `uv run pytest tests/unit/test_drive_sync_events_endpoint.py tests/unit/test_require_dependency.py tests/unit/test_sources_routes_require_admin_subject.py tests/unit/test_list_sources_endpoint.py --no-cov` | N/A: unit | Restaurar la ruta scopeada |
| A3 | Los guards | MR único | ídem A2 | N/A: unit | Revertir los tres archivos de guard |
| A4 | Tests de ruta en integración y grep de referencias | MR único | `uv run pytest tests/integration/test_drive_sync_events_api.py tests/integration/test_sources_admin_subject_gate.py -m "not memory" --no-cov` | `docker version`; `mobeats_app` | Revertir los tests |
| F1 | Selección neutra y store propio | MR único | `npm run test -- collectionSelection sourcesSelection driveSyncLogSelectionStore CollectionMultiSelector sources-page $GUARDS` + `npm run typecheck` | N/A: jsdom | Borrar `collectionSelection.ts` y el store; restaurar `sourcesSelection.ts` |
| F2 | Hook multi | MR único | `npm run test -- useDriveSyncEvents pagination $GUARDS` + `npm run typecheck` | N/A: `QueryClient` de test | Revertir el hook |
| F3 | Tabla por fila y encabezado | MR único | `npm run test -- DriveSyncEventsTable DriveSyncEventsTableSection $GUARDS` | N/A | Revertir `collectionNames` |
| F4 | Página | MR único | `npm run test -- drive-sync-log-page $GUARDS` + `npm run typecheck` | N/A: sin e2e; el backend real lo fijan L y A | Revertir `page.tsx` |

---

## Orden de clústeres — corregido contra el design

`design.md` ("Lo que `sdd-tasks` necesita saber") numera **(1) autorización, (2) listado, (3)
frontend**. **Se invierten (1) y (2)**: el handler de la ruta nueva le pasa al puerto el **conjunto**
autorizado, y ese puerto recién existe al cerrar el listado. Con el orden del design, el clúster de
autorización terminaría con la ruta nueva llamando a un puerto escalar (o con un atajo `ids[0]`,
que es la intersección silenciosa que P3 prohíbe). Con el listado primero, la ruta vieja le pasa
`[collection_id]` al puerto nuevo y **cada clúster cierra verde**. La primera señal RED de la
autorización sigue siendo `test_every_route_carries_an_authorization_decision`, como pide el design.

## Clúster 1 — Listado multi-colección  *(sin dependencias; un batch, 4 unidades)*

`docker version` **antes** de empezar (nunca los puertos). Regla de ~5 min en foreground (arriba).
**Checkpoint del orquestador al cerrar.** Spec: `api-endpoints §get-bitacora-...-por-keyset`
(escenarios de secuencia, empates, página 2, plan, filtro, bucket, N=1).

**Unidad L1 — firma del puerto y migración de N=1**
- [x] 1.1 RED: en `tests/integration/test_drive_sync_event_log_listing.py`, los tests que listan una
      colección pasan a llamar con `collection_ids=[c]` **sin tocar ninguna aserción** (son la prueba de
      "idéntico con una"). Lista cerrada en el escenario *"con una sola colección, las páginas son las
      de antes"*. Observar el `TypeError`.
- [x] 1.2 GREEN: `ports/drive_sync_event_log_port.py`: `list_events(*, org_id, collection_ids: Sequence[str], ...)`
      reemplaza al escalar; `tests/support/drive_sync_doubles.py:378-388`; el handler de la ruta
      **vieja** pasa `(collection_id,)`. `test_drive_sync_events_endpoint.py` sigue verde.
      *Commit*: `refactor(bitacora): el puerto de listado recibe un conjunto de colecciones`

**Unidad L2 — semántica del `LATERAL`**
- [x] 1.3 RED (integración): `test_the_listing_merges_several_collections_into_one_keyset_sequence`,
      `test_the_listing_never_returns_a_collection_that_was_not_asked_for`,
      `test_ties_across_collections_are_broken_by_seq_and_each_row_appears_once` (lote A,B,A,B con el
      mismo instante, `limit` menor que los empates por rama),
      `test_the_second_page_continues_the_first_across_collections`,
      `test_the_file_filter_spans_every_selected_collection`,
      `test_the_unattributed_bucket_ignores_the_selection_it_authorizes`.
- [x] 1.4 GREEN en `drive_sync_event_log_repository.py`: constantes del módulo para
      `unnest(CAST(:collection_ids AS uuid[])) AS scope(scope_id) CROSS JOIN LATERAL (...)`, con
      `ORDER BY occurred_at DESC, seq DESC LIMIT :limit` por rama y externo; `_AND_FILE` y
      `_AND_BEFORE` dentro de cada rama; bind `list[uuid.UUID]` (patrón `_uuid_scope` de
      `retrieval_adapter.py:79-96`). El bucket sigue con `_WHERE_NO_COLLECTION` sin `LATERAL`.
      *Commit*: `feat(bitacora): listado keyset sobre varias colecciones en una sola secuencia`

**Unidad L3 — plan medido** (sobre el string que devuelve `_compose_listing`; org y volumen propios,
patrón `test_drive_sync_event_log_listing.py::test_the_unattributed_bucket_walks_the_index_and_never_sorts`; **en background**)
- [x] 1.5 RED→GREEN `test_the_multi_collection_listing_walks_the_index_once_per_branch`: `Nested Loop`
      sobre `Function Scan`, `Limit` interno con `Actual Loops = N` y `Actual Rows ≤ limit+1`,
      `Index Scan` sobre `ix_drive_sync_file_events_listing`, sin `Seq Scan`, un solo `Sort` encima del
      `Nested Loop`. Aserción estructural (loops y filas), nunca por buffers ni tiempos.
- [x] 1.6 RED→GREEN `test_the_multi_collection_file_filter_never_seq_scans`: sin `Seq Scan`; por rama,
      los mismos nodos que la consulta de una colección (V2: el filtro usa `ix_drive_sync_file_events_file`).
      *Commit*: `test(bitacora): el plan del listado multi recorre el índice por colección`

**Unidad L4 — conjunto vacío**
- [x] 1.7 RED→GREEN: el adaptador con `collection_ids` vacío levanta `ValueError` (un `unnest` vacío
      sería un 200 sin filas: la mentira de "no hay eventos"). La deduplicación vive **sólo** en el
      servicio (A1), no acá.

## Clúster 2 — Autorización, ruta y guards  *(depende del Clúster 1; un batch, 4 unidades)*

Regla de ~5 min en foreground. **Checkpoint del orquestador al cerrar.** Spec: `api-endpoints
§get-bitacora-...`, `§la-superficie-de-fuentes-y-de-bitacora-exige-el-sujeto-admin`,
`§require-org-para-endpoints-de-alcance-organizacion`, `§el-listado-de-fuentes-expone-estado-de-sync-...`.

**Unidad A1 — servicio y factory** (`tests/unit/test_require_admin_subject_many.py`, a crear)
- [x] 2.1 RED: `test_admin_subject_many_returns_the_authorized_ids_once_in_order`,
      `..._refuses_when_the_first_or_the_last_id_is_foreign`, `..._refuses_an_empty_list`,
      `..._refuses_a_member_even_with_every_id_in_its_set`, `..._refuses_a_blank_id_with_403_not_500`,
      `..._rejects_an_empty_sub_before_authorizing`, `..._reads_only_the_query` (un `collection_id` en
      path o cuerpo no entra).
- [x] 2.2 GREEN: `application/services/rbac.py::authorize_admin_subject_many(*, profile, collection_ids)`
      —lista vacía → `ForbiddenError` **explícito**; `dict.fromkeys`; `_require_collection_in_set` por
      cada id; después `profile.is_admin`; mismo mensaje genérico—. `api/dependencies/rbac.py::require_admin_subject_many()`
      —`sub` no vacío; sólo `request.query_params.getlist("collection_id")`; **no** construye
      `CollectionId` (V5); devuelve `AuthorizedCollections(claims, collection_ids)`—; docstrings (cinco
      factories). *Commit*: `feat(rbac): factory de sujeto Admin sobre un conjunto de colecciones`

**Unidad A2 — esquema y ruta bare** (primera señal RED del design)
- [x] 2.3 RED: `test_more_than_fifty_collection_ids_return_422_and_fifty_are_accepted`,
      `test_the_authorization_is_decided_before_the_query_is_validated`,
      `test_the_listing_route_is_bare_get_only_and_the_scoped_route_is_gone` (reemplaza a
      `test_the_listing_route_is_collection_scoped_and_not_bare`, `test_drive_sync_events_endpoint.py:443`,
      que afirma literalmente la ruta vieja); los tests de ruta del archivo se reapuntan.
- [x] 2.4 GREEN: `DriveSyncEventsQuery.collection_id: list[str] = Field(max_length=50)`, **requerido**, sin
      `min_length` (inalcanzable: la dependencia responde 403 antes); ruta `GET /drive-sync-events` con
      `require_admin_subject_many()` que pasa `authorized.collection_ids` al puerto; se retira la
      scopeada; comentario `main.py:212-218`. **Observar RED** de `test_every_route_carries_an_authorization_decision`
      (`test_require_dependency.py:1054`), del piso `>= 8` (`:1036`), de `_EXPECTED` y del ancla de
      `test_openapi_exposes_no_manual_sync_trigger_endpoint` (`test_list_sources_endpoint.py:907`).
      *Commit* junto con A3 (los guards van en el mismo commit que la ruta).

**Unidad A3 — guards** (mismo commit que 2.4)
- [x] 2.5 `test_require_dependency.py`: `_uses_require_admin_subject_many` con prefijo
      `"require_admin_subject_many."`; entra en `_is_protected` (`:889-894`) y su docstring (cinco);
      piso `>= 7` con el comentario de `:1030-1035` recontado; guard nuevo
      `test_every_multi_collection_route_requires_a_collection_id_list` con piso `>= 1` y un fixture de la
      factory sin el campo, que el detector reporta.
- [x] 2.6 `test_sources_routes_require_admin_subject.py`: escaneo "prefijo de fuentes **o**
      `"drive-sync-events" in path`"; factory esperada por superficie; `_EXPECTED` con
      `("GET", "/drive-sync-events")`; docstring; fixture nuevo
      `test_the_guard_reports_a_drive_sync_route_gated_by_the_single_collection_factory`. El fixture de
      `:127` (`/collections/{collection_id}/drive-sync-events/both`) sigue siendo infractor; verificar
      que lo sea por la cláusula `require`, que es lo que su nombre afirma.
- [x] 2.7 `test_list_sources_endpoint.py:888-909`: barrido de disparo sobre **todo** path con palabra de
      sync (sin el filtro `sources`/`collections`); ancla `GET /drive-sync-events`.
      *Commit*: `feat(bitacora): ruta GET /drive-sync-events multi-colección y sus guards`

**Unidad A4 — integración y referencias**
- [x] 2.8 RED→GREEN integración: `test_a_foreign_collection_id_in_the_list_returns_403_without_events`,
      `test_a_repeated_collection_id_returns_each_event_once`; reapuntar
      `test_drive_sync_events_api.py` y `test_sources_admin_subject_gate.py` (seis rutas) a la ruta nueva.
- [x] 2.9 Grep de la ruta vieja **sin `head`**, después de la acción: `apps/` y `openspec/specs/`
      (`useDriveSyncEvents.ts`, `lib/pagination.ts:16`, `types/api.ts`, `main.py:212`). Lo del frontend
      lo toca el Clúster 3; acá se deja la lista. *Commit*: `test(bitacora): la ruta multi en integración`

## Clúster 3 — Frontend  *(depende sólo del contrato D1/D3; un batch, 4 unidades)*

Regla de ~5 min en foreground. **Checkpoint del orquestador al cerrar.** Spec: `drive-sync-event-log`
(los seis MODIFIED).

- [x] 3.1 **F1** RED→GREEN: `lib/collectionSelection.ts` (`CollectionSelection = "all" | string[]` y las
      cuatro reglas puras, **movidas**); `lib/sourcesSelection.ts` queda como re-export
      (`SourcesCollectionSelection = CollectionSelection`), así `sourcesSelection.test.ts` y las citas de
      `sources-management` siguen valiendo sin tocarse; `CollectionMultiSelector.tsx:54` con el tipo
      neutro; `stores/driveSyncLogSelectionStore.ts` (clave `mobeats_kb.drive_sync_log_collection_selection`,
      `sessionStorage`, default `"all"`, **sin** importar `collectionStore`):
      `test_drive_sync_log_selection_defaults_to_all`, `test_drive_sync_log_selection_persists_in_session_storage_under_its_own_key`.
- [x] 3.2 **F2** RED→GREEN `useDriveSyncEvents({ collectionIds, ... })`: ids ordenados para URL y clave;
      `enabled` con `0 < n ≤ 50` (constante repetida junto a `DEFAULT_DRIVE_SYNC_EVENTS_PAGE_SIZE`);
      **sin `placeholderData`**: `test_use_drive_sync_events_requests_the_multi_collection_keyset_page`
      (reemplaza a `..._requests_the_collection_scoped_keyset_page`),
      `test_use_drive_sync_events_keys_the_same_set_the_same_way_in_any_order`,
      `test_use_drive_sync_events_is_disabled_without_a_collection` (vacía y 51). Comentarios de
      `lib/pagination.ts` y `types/api.ts`. *Commit*: `feat(bitacora): selección neutra, store propio y hook multi`
- [x] 3.3 **F3** RED→GREEN `DriveSyncEventsTable`/`...Section`: `collectionName` → `collectionNames:
      Record<string, string>`, caída al id: `test_drive_sync_log_collection_column_names_each_rows_own_collection`.
- [x] 3.4 **F4** RED→GREEN `app/(app)/drive-sync-log/page.tsx`: `CollectionMultiSelector` sobre las
      vinculadas; sin `collectionStore` (lectura ni escritura, hoy `:6` y `:261`); mapa de nombres con
      **todo** el conjunto resuelto; aviso `role="status"` en sus dos variantes, que no escribe el store al
      renderizar; `handleSelectionChange` escribe el store y vacía la pila; mensajes de selección vacía y
      de tope; encabezado P4; subtítulo; docstring. Tests: los **a crear** de los escenarios de
      `drive-sync-event-log` (default, no-toca-chat, no-importa-store, respuesta tardía, subtítulo, tope,
      dos descartes, aviso, encabezado) y los **EXISTENTES que cambian** su GIVEN. Los que suponen el
      store del chat y ningún spec cita se **reescriben o se retiran** decidiendo uno por uno:
      `..._says_nothing_about_the_link_of_a_collection_it_does_not_know`, `..._still_explains_a_known_active_collection_without_a_folder`,
      `..._refresh_is_disabled_when_the_active_collection_is_not_linked`, `..._refresh_stays_enabled_when_the_active_collection_is_linked`,
      `..._does_not_claim_anything_about_the_link_while_collections_load`,
      `..._keeps_loading_failed_and_unlinked_as_three_distinct_states`. Antes de retirar uno, grep de su
      nombre en `openspec/specs/`. *Commit*: `feat(bitacora): selección múltiple de colecciones en Sincronización de documentos`

## Clúster 4 — Gates, suite completa y mutación  *(último, contra el código que se embarca)*

- [x] 4.1 `docker version` y `KB_REQUIRE_INTEGRATION=1`. Gates estáticos verbatim del CI: `ruff check`,
      `ruff format --check`, `mypy`, import-linter, `npm run lint`, `npm run typecheck`.
- [x] 4.2 **Cerrada 2026-09-29 por el pipeline #10508 (`988b79a`), verde en lint, test:backend, test:backend:memory, test:frontend, test:e2e y build. Nota original:** PENDIENTE AL ARCHIVAR (2026-09-28): el pipeline de `075e33f` se cortó en
      `lint:spec-citations` antes de los tests; la cubre el pipeline de la rama del archive y el
      veredicto de `verify-report.md` queda condicionado a que salga verde.
      **Suite completa UNA vez, la corre el orquestador en background**: backend partido por lista
      ordenada de archivos, `--no-cov`, con `test_xlsx_memory_ceiling.py`, `test_json_memory_ceiling.py`
      y `test_json_time_ceiling.py` aparte; frontend después, nunca en paralelo con el backend; contar
      archivos que reportaron aserciones, no sólo el exit code. **Si la máquina está cargada**, la
      evidencia limpia es el pipeline de GitLab, que corre con el push de la rama (el push es del usuario).
- [x] 4.3 Mutación backend, **obligatoria** (guard y frontera de seguridad): en el servicio/factory,
      `any` por `all`; iterar `[1:]` y `[:-1]`; quitar la rama de lista vacía; quitar la deduplicación;
      quitar `is_admin`; construir `CollectionId` con el id en blanco; leer también el path; aceptar
      intersección (filtrar en vez de rechazar); quitar `max_length=50`; handler con la query cruda. En
      el SQL: quitar `seq` del `ORDER BY` interno y del externo; quitar `_AND_BEFORE` de las ramas;
      ensanchar el predicado de la rama; **quitar el `LIMIT` por rama** (sólo lo mata el `EXPLAIN ANALYZE`
      de 1.5). En los guards: sacar la factory de `_is_protected`; volver al `startswith` en el guard de
      superficie; filtro del guard nuevo que no matchea nada.
- [x] 4.4 Mutación frontend, **obligatoria**: reponer `setActiveCollectionId`; leer la colección del chat
      como default; pedir el id descartado; quitar el aviso; afirmar el vínculo de un id desconocido;
      no vaciar la pila ante un cambio del usuario; agregar `placeholderData`; mostrar "en esta página"
      con varias colecciones.
- [x] 4.5 Higiene: backup re-tomado **inmediatamente antes** de cada ronda, verificado por hash antes de
      mutar y después de revertir; revertir con `cp`, jamás `git checkout --`; muerte por **aserción**
      (pytest `rc == 1`, no `rc == 2`; vitest: el test nombrado en rojo, no un error de colección).
- [x] 4.6 `task ci:validate`. Commits convencionales en español, sin atribución de IA. Push, PR y
      merge son del usuario.

---

## Para el archive — texto normativo fuera de los bloques (ajuste a mano)

La quinta factory deja **incompletas** enumeraciones normativas de specs que este cambio no toca con
deltas. Sumar `require_admin_subject_many()` en el mismo commit del merge:

- `conversation-endpoints:60-62` ("las cuatro factories") y `:95` ("exactamente una de `require()` /
  `require_org()` / `require_admin_subject()` / `require_scope()`").
- `query-answering:235` ("de las cuatro factories vigentes") y `:305` (misma enumeración).
- `conversation-endpoints` §"Qué MUST aseverar el guard" (punto 1, "las CUATRO factories") y el
  Scenario "el clasificador reconoce las cuatro factories, incluida require_scope": **dejaron de ser
  ciertos en el lote post-4R** (READABILITY-003). El clasificador de rutas destructivas
  (`test_destructive_route_authorization.py::_authorization_demand`) reconoce ahora la quinta con su
  prefijo propio, y el test verificador se **renombró**: `test_the_guard_recognizes_all_four_authorization_factories`
  → `test_the_guard_recognizes_all_five_authorization_factories`. Hasta el merge, la línea
  `_Verificación pytest:_` de ese Scenario es una **cita colgada**: reapuntarla, y sumar al GIVEN la
  quinta ruta fixture (`require_admin_subject_many()`, demanda = sentinel de sujeto Admin).
- `conversation-endpoints` §"La guarda MUST vivir en las factories" ("Las cuatro factories la tienen
  —`require_scope()` incluida (`rbac.py:436-437`)—"): son cinco, y la cita por número de línea está
  corrida; citar el símbolo (`rbac.py::require_scope`, el `if not claims.sub` de su `_dep`).
- `api-endpoints:141` (nota): "la superficie de fuentes y de bitácora pasó a `require_admin_subject()`"
  → la bitácora usa la variante de conjunto.
- `drive-sync-event-log:602`: "allí la guarda es 'hay colección'" → "hay una selección válida".
- Re-grepear las citas por número de línea de los dos specs **después** de fusionar.

## Advertencias de escritura que aplican a todo apply

- Finales de línea mezclados **por archivo**: `io.open(..., newline="")`, y `git diff --stat`
  proporcional al cambio.
- Un reemplazo que no matchea se ve igual que uno exitoso: `assert` sobre el match.
- Un grep truncado con `head` se ve igual que uno completo: barrido de verificación después y sin `head`.
