# Tasks: drive-sync-event-log

**Carril**: Grande (tabla nueva + RLS + multitenancy). **Modo TDD estricto**: cada unidad lleva su
RED **observado** antes del GREEN. Runner backend: `uv run pytest` desde `apps/backend`. Frontend:
`npm run test` / `npm run typecheck` desde `apps/frontend`.

> **Nota de tamaño — desviación declarada.** El skill `sdd-tasks` fija un techo de 530 palabras. Se
> excede a propósito: `openspec/config.yaml` §rules.tasks exige agrupación por fase, numeración
> jerárquica y dependencias explícitas; el ciclo cubre 5 archivos de spec, 17 requirements, 44
> scenarios con verificador nombrado y 25 puntos de emisión. Mismo criterio que declararon
> `design.md` y `spec.md` para sus propios techos.

---

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | **3.000 – 4.500** autoradas (adiciones + borrados, sin goldens) |
| 400-line budget risk | **High** |
| Chained PRs recommended | Yes |
| Suggested split | PR 1 → PR 2 → PR 3 → PR 4 (ver *Suggested Work Units*) |
| Delivery strategy | ask-on-risk |
| Chain strategy | pending (**decide el usuario antes de apply**) |

Decision needed before apply: Yes
Chained PRs recommended: Yes
Chain strategy: pending
400-line budget risk: High

**De dónde sale el número** (señales, no diff): 2 tablas + RLS + grants + drop de 2 columnas (~250);
vocabulario de 25 códigos con 3 mapas (~140); puerto + repositorio keyset (~260); endpoint +
schemas (~200); ~27 sedes de emisión en `sync_drive_corpus.py` (~220); `sync_drive.py` con
`record_run` + SFV-002 (~90); frontend pantalla + tabla + hook + copy + tipos (~550); **tests: ~34
verificadores nombrados a crear**, y en este repo los tests son el 60-70% de las líneas escritas
(~1.800). El ciclo anterior fueron 106 archivos y 23.702 inserciones en un solo PR con
`size:exception`; este es menor, pero sigue **un orden de magnitud por encima de 400**.

**Criterio de corte de los slices** (por qué corta ahí y no en otro lado): cada PR termina en una
**frontera de verificación ejecutable** y es revertible sin arrastrar al siguiente. PR 1 deja la
base de datos y el vocabulario verificados sin un solo emisor; PR 2 deja el motor escribiendo sin
lector; PR 3 deja el lector sin pantalla; PR 4 deja la pantalla. Ninguna frontera parte una
transacción, una migración ni un contrato cruzado por la mitad.

### Suggested Work Units

| Unit | Goal | Likely PR | Focused test command | Runtime harness | Rollback boundary |
|---|---|---|---|---|---|
| A | Vocabulario cerrado (py+ts+contrato) y migración con RLS/grants/drop | PR 1 | `uv run pytest tests/unit/services/test_drive_sync_events.py tests/integration/test_drive_sync_rls.py tests/integration/test_drive_sync_event_log_rls.py -m "not memory"` + `npm run test -- driveSyncEventsWireContract` + `npm run typecheck` | `docker version` ⇒ testcontainers con `KB_REQUIRE_INTEGRATION=1`; `alembic upgrade head` y `downgrade` sobre base real | `alembic downgrade` + borrar 3 archivos nuevos; nada los referencia todavía |
| B | Puerto, repositorio y **todas** las emisiones del motor + SFV-002 | PR 2 | `uv run pytest tests/unit/test_sync_drive_corpus.py tests/unit/test_drive_sync_worker.py tests/unit/adapters/test_drive_sync_event_log_repository.py tests/integration/test_drive_sync_event_log_listing.py -m "not memory"` | Corrida real del worker contra testcontainers, con `DRIVE_SYNC_EVENT_LOG_ENABLED` en `true` y en `false` | `DRIVE_SYNC_EVENT_LOG_ENABLED=false` apaga en caliente; revertir el adaptador no toca el schema |
| C | Endpoint keyset + tipos y hook del frontend | PR 3 | `uv run pytest tests/integration/test_drive_sync_events_api.py -m "not memory"` + `npm run test -- useDriveSyncEvents` | `httpx` contra la app con dos orgs sembradas | Quitar el router de `api/main.py`; el hook queda sin consumidor |
| D | Pantalla + entrada de menú + deuda de `useLinkFolder` + docstrings rancios | PR 4 | `npm run test -- DriveSyncEvents UserMenuClient useLinkFolder pagination native-control-themed-background no-viewport-height-in-app-shell-pages no-hardcoded-colors no-light-mode token-ledger` | Render de la pantalla con timers falsos (polling) y click real en el botón | Quitar el `<Link>` de `UserMenuClient.tsx` oculta la pantalla sin tocar backend |

Si el usuario elige **feature-branch-chain**: PR 1 base = rama tracker; PR 2 base = rama de PR 1;
PR 3 base = rama de PR 2; PR 4 base = rama de PR 3. Si un PR hijo muestra el diff del padre, la base
está mal y hay que retargetear antes de revisar.

---

## 0. Reconciliación de vocabulario y sedes de emisión — LEER ANTES DE ESCRIBIR CÓDIGO

Cierra **Q1** del design y **R1/R2** del spec. **Renombres: cero** — los 25 identificadores se
adoptan tal cual. Resuelto contra el árbol **por nombre de símbolo**, no por línea, porque
`sync_drive_corpus.py` (1582 líneas) crece con estas emisiones y un corrimiento de líneas no deja
nada que grepear.

### 0.1 — `EVENT_CODES` tiene **25** miembros (R1 resuelto)

4 (Descubrimiento) + 4 (Carpeta) + 5 (Despacho) + 7 (Gobierno) + 3 (Fallo terminal) + 2 (Chunks) = **25**.
El guard de import-time **MUST NOT** assertear contra un número mágico (`len(...) == 25` reproduce
el mismo defecto un dígito más allá): assertea que **todo código de la lista** tenga severidad y
claves de payload declaradas, y que los mapas no tengan claves sobrantes.

### 0.2 — Sedes de emisión, por símbolo (R2 resuelto)

| Código | Símbolo | Rama |
|---|---|---|
| `discovered_initial` | `_write_initial_intentions` | escritura de intención del listado inicial, **por lote** |
| `discovered_feed` | `_record_intention` **y** `_route_tracked_file` | archivo nuevo del feed / camino ordinario de un archivo ya trackeado (**dos sedes**, ver 0.3) |
| `unattributed` | `_record_intention` | `attribution is None` con `existing is None` |
| `tombstoned_skipped` | `_route_tracked_file` | `existing.state not in LIVE_STATES` |
| `folder_listing` | `run_initial_sync` | tras `set_folder_sync_state(..., "listando")` |
| `folder_active` | `run_initial_sync` | tras `set_folder_sync_state(..., "activa")` |
| `folder_listing_failed` | `run_initial_sync` | `except` que revierte a `pendiente`, **antes** del `raise` |
| `folder_deferred_lock` | `_take_start_token` | presupuesto de reintentos del lock agotado |
| `dispatched` | `_dispatch_one` | entrega al job de ingesta |
| `skipped_same_hash` | `_dispatch_one` | dedupe por hash |
| `repoint_failed` | `_dispatch_one` | repunte fallido |
| `name_collision` | `_free_name` | nombre liberado por colisión |
| `budget_starved` | `_dispatch` | `budget == 0` |
| `suspended` | `_suspend` | — |
| `lifted` | `_lift_suspension` | — |
| `removed_in_drive` | `_apply_removed_verdict` **y** `_on_removed_signal` | `verdict.cuts_content` / rama `file.trashed` (**dos sedes**, ver 0.3) |
| `access_lost` | `_apply_removed_verdict` | `verdict.next_state` sin corte de contenido |
| `undetermined` | `_apply_removed_verdict` | `verdict.defers_the_run` — **donde ya vive el `logger.warning`** |
| `cursor_held` | `_drain` | `self._cursor_deferred` antes de retornar sin avanzar |
| `cut_deferred_in_flight` | `_defer_for_in_flight_job` | — |
| `fetch_failed` | `_fail_drive_fetch` | — |
| `export_unsupported` | `_fail_unsupported` | — |
| `too_large` | `_fail_too_large` | — |
| `chunks_archived` / `chunks_purged` | `_cut_chunks` | dos eventos del mismo retorno (`archived`, `purged`) |

`_on_removed_signal` es el punto de **entrada** de la señal de papelera; no emite por sí mismo salvo
en su rama `file.trashed`. Su early-return por `existing.state not in LIVE_STATES` **no emite**: una
señal sobre una fila ya tombstoned no es una decisión nueva, y su gemelo que sí decide
(`_route_tracked_file`) ya cubre `tombstoned_skipped`.

### 0.3 — Dos códigos con **dos sedes**, declarado y no acomodado

El design asignaba una sede por código. El árbol tiene dos ramas distintas que producen el mismo
hecho, y el spec exige que **ninguna transición de estado quede sin su evento**
(`test_every_state_transition_has_its_file_event`):

- `discovered_feed`: `_route_tracked_file` termina con un `upsert_file_state(..., state="pending")`
  que **es** una transición. Sin emisión ahí, ese test falla.
- `removed_in_drive`: `_on_removed_signal` escribe `REMOVED_STATE` en su rama `file.trashed`, con su
  propio `logger.info`. Es la misma transición que produce el veredicto 404.

Duplicar la **sede** no rompe el conjunto cerrado: rompe la suposición de "un código, un `def`", que
no es normativa en ningún artefacto.

---

## Clúster 1 — Vocabulario cerrado y sus cuatro verificadores  *(sin dependencias)*

**Checkpoint del orquestador al cerrar el clúster.** Bloquea a los clústeres 2, 3 y 4.

- [x] 1.1 RED: `test_event_vocabulary_import_guard_rejects_a_code_without_severity` — `monkeypatch`
      sobre `EVENT_SEVERITY` + `importlib.reload`, espera `RuntimeError` nombrando el código.
      *Hecho*: el test falla porque el módulo no existe.
- [x] 1.2 GREEN: crear `application/services/drive_sync_events.py` con `EVENT_CODES` (25),
      `EVENT_SEVERITY`, `EVENT_PAYLOAD_KEYS` y el guard de import-time calcado de
      `api/schemas/sources.py:97-102`. *Hecho*: 1.1 verde; el guard compara **contra la lista**, no
      contra un entero literal.
- [x] 1.3 RED→GREEN: test que el guard también rechaza un código sin claves de payload declaradas y
      una clave sobrante en cualquiera de los dos mapas. *Hecho*: dos aserciones, dos rojos vistos.
- [x] 1.4 Agregar `DriveSyncEventCode`, `DriveSyncEvent` y `DriveSyncEventPage` a
      `apps/frontend/types/api.ts` (espejo manual declarado). *Hecho*: `npm run typecheck` verde.
- [x] 1.5 Crear `apps/frontend/lib/driveSyncEventCopy.ts` con
      `export const EVENT_COPY: Record<DriveSyncEventCode, string>` (copy en **español**). *Hecho*:
      borrar una clave rompe `npm run typecheck` — verificado a mano una vez.
- [x] 1.6 RED: `tests/unit/lib/driveSyncEventsWireContract.test.ts` —
      `test_drive_sync_event_codes_match_the_python_vocabulary_exactly`, patrón
      `usersWireContract.test.ts` (`readFileSync` del módulo Python, igualdad **exacta de
      conjuntos**). *Hecho*: rojo con un código sólo en Python.
- [x] 1.7 RED→GREEN: `test_drive_sync_event_contract_parser_is_not_vacuous` — el parser reconoce
      códigos reales y descarta prosa que los menciona. *Hecho*: espeja
      `test_the_parser_is_not_vacuous`, vivo en `usersWireContract.test.ts`.

## Clúster 2 — Migración, RLS, grants y retiro de columnas muertas  *(depende de 1)*

**Checkpoint del orquestador al cerrar el clúster.** Bloquea a 3 y 4.

- [x] 2.1 RED: `test_new_drive_sync_tables_have_rls_enabled_and_forced` **extendido** a
      `drive_sync_file_events` y `drive_sync_runs` (test EXISTENTE en
      `tests/integration/test_drive_sync_rls.py`). *Hecho*: rojo porque las tablas no existen.
- [x] 2.2 GREEN: migración `<rev>_drive_sync_event_log.py` — dos tablas del modelo de datos de
      `design.md`, `org_id NOT NULL REFERENCES orgs(id)`, FKs **compuestas** `MATCH SIMPLE`,
      `ENABLE` **y** `FORCE`, policy `tenant_isolation_*` `FOR ALL` **sin cláusula `TO`** con
      `USING` **y** `WITH CHECK` sobre `NULLIF(current_setting('app.current_org_id', true), '')::uuid`.
      **Sin `UNIQUE (id, org_id)`** (desviación declarada, D3). *Hecho*: 2.1 verde.
- [x] 2.3 Los 3 índices de D3 y sólo esos: `(org_id, collection_id, occurred_at DESC, seq DESC)`,
      `(org_id, file_id, occurred_at DESC)`, `(run_id)`. *Hecho*: ninguno más en el `upgrade`.
- [x] 2.4 Grants asimétricos: `INSERT` (+`SELECT`) a `mobeats_drive_sync`, **sólo `SELECT`** a
      `mobeats_app`, **`UPDATE`/`DELETE` a nadie**. *Hecho*:
      `test_event_log_tables_grant_no_update_or_delete_to_any_role` y
      `test_app_role_cannot_insert_into_the_event_log` verdes, rojos vistos antes.
- [x] 2.5 RED→GREEN: `test_sweep_role_inserts_events_only_when_the_org_guc_is_set` —
      **mata dos mutantes**: agregar `TO mobeats_app` a la policy, y olvidar el `GRANT INSERT`.
      *Hecho*: los dos mutantes verificados rojos por **aserción** (no por error de colección).
- [x] 2.6 RED→GREEN: `test_sweep_role_cannot_write_events_cross_tenant` y
      `test_event_log_insert_with_a_foreign_org_is_rejected` (mutante: quitar el `WITH CHECK`).
- [x] 2.7 RED→GREEN: `test_rls_drive_sync_event_log_filtered_by_org` y extensión de
      `test_new_drive_sync_tables_fail_closed_without_guc` (mutante: quitar el `NULLIF` ⇒ 500).
- [x] 2.8 Extender `test_new_drive_sync_foreign_keys_are_composite_with_org_id` a las dos tablas, y
      `test_unattributed_event_persists_without_a_collection` (FK compuesta con columna `NULL`).
- [x] 2.9 RED→GREEN: `test_file_event_check_constraint_rejects_an_unknown_code` — `CHECK (code IN
      (...))` con la lista del clúster 1.
- [x] 2.10 Drop de `drive_sync_cursor.consecutive_failures` y `.last_dispatched_at` en la misma
      migración; `downgrade` las recrea y dropea las dos tablas.
      *Hecho*: `test_drive_sync_cursor_no_longer_carries_the_dead_health_columns` y
      `test_event_log_migration_downgrade_restores_the_cursor_columns` verdes.
- [x] 2.11 Arrastre del retiro: `ports/drive_sync_repository_port.py`, el `SELECT`, el reset y el
      mapeo de `drive_sync_repository.py`, y **borrar** el assert vacuo de
      `tests/integration/test_drive_sync_repository.py:179`. *Hecho*: grep de referencias normativas
      **sin `head`** ejecutado DESPUÉS del borrado, en el mismo commit; el barrido del delta
      `drive-sync` ya dio cero, se re-verifica.

## Clúster 3 — Puerto, repositorio y lectura keyset  *(depende de 1 y 2)*

**Checkpoint del orquestador al cerrar el clúster.**

- [x] 3.1 RED→GREEN: `ports/drive_sync_event_log_port.py` con `emit(Sequence[...])`, `record_run` y
      `list_events(collection_id, limit, before)`. *Hecho*: firma tal cual el contrato de `design.md`.
- [x] 3.2 RED→GREEN: `test_initial_discovery_emits_events_in_batches` — `emit` escribe **un `INSERT`
      multi-fila por lote**, nunca un round-trip por archivo.
- [x] 3.3 RED→GREEN: `test_event_message_is_truncated_to_the_declared_maximum` — truncado a 2000 en
      el emisor, con `CHECK` en la base como segunda línea.
- [x] 3.4 RED→GREEN: codificación/decodificación del cursor opaco `(occurred_at, seq)`; cursor
      malformado **levanta**, nunca degrada a "desde el principio".
- [x] 3.5 RED→GREEN: `test_keyset_page_boundary_neither_duplicates_nor_drops_rows_sharing_a_timestamp`
      — 3 filas del mismo lote (mismo `occurred_at`), `limit=2`. *Hecho*: mutante que saca `seq` del
      `ORDER BY` **y** el que lo saca del predicado, los dos rojos por aserción.
- [x] 3.6 RED→GREEN: `test_event_log_order_does_not_follow_last_seen_at` — `touch_file_state` sobre
      la fila más vieja **no** reordena el listado (integración; con un doble no se vería).
- [x] 3.7 RED→GREEN: filtro opcional por `file_id` en `list_events`
      (`test_drive_sync_events_can_be_filtered_by_file_id`). **Nota**: el spec lo exige; `design.md`
      lo dejaba fuera de alcance mínimo (Q3). Gana el spec.

## Clúster 4 — Emisión desde el motor, resumen de corrida y SFV-002  *(depende de 1, 2 y 3)*

**Checkpoint del orquestador al cerrar el clúster.**

- [x] 4.1 RED: doble de `DriveSyncEventLogPort` que acumula `(code, payload keys)`, reusable por los
      tests del motor. *Hecho*: vive en `tests/unit/.../doubles`, no duplicado por archivo.
- [x] 4.2 RED→GREEN: `test_each_terminal_failure_branch_emits_its_own_event_code` — `_fail_drive_fetch`,
      `_fail_unsupported`, `_fail_too_large` con tres códigos distintos. *Hecho*: mutante que devuelve
      el mismo código en dos ramas, rojo por aserción.
- [x] 4.3 RED→GREEN: `test_unattributed_file_emits_its_own_event` — `_record_intention`, rama
      `attribution is None`, severidad `warning`, **sin escribir fila de estado**. Es la ganancia neta
      más barata del ciclo: hoy ese caso no deja traza.
- [x] 4.4 GREEN: las 25 sedes de la tabla 0.2, **una unidad de edición por familia** (Descubrimiento,
      Carpeta, Despacho, Gobierno, Fallo terminal, Chunks). *Hecho*: cada familia con su assert de
      código y de claves de payload; las dos sedes dobles de 0.3 cubiertas por test propio.
- [x] 4.5 RED→GREEN: `test_pure_transition_functions_emit_no_events` — `drive_file_transitions.py`
      sigue **sin cambios** y sin efectos; la emisión ocurre en el llamador.
- [x] 4.6 RED→GREEN: `test_every_state_transition_has_its_file_event` (N transiciones ⇒ N eventos) y
      `test_all_events_of_a_tick_share_the_same_run_correlation` (`run_id` único por tick).
- [x] 4.7 RED→GREEN (integración): `test_file_event_failure_rolls_back_the_state_transition` —
      código fuera del `CHECK` inyectado; la fila de estado queda **exactamente como estaba**.
      *Hecho*: mutante que mueve el `INSERT` a otra transacción **o** lo envuelve en `try/except`,
      rojo por aserción.
- [x] 4.8 RED→GREEN: `DRIVE_SYNC_EVENT_LOG_ENABLED` (default `true`) y
      `drive_sync_event_page_size`/`_max` en `api/settings.py`;
      `test_disabled_event_log_writes_no_rows_and_the_run_still_succeeds`.
- [x] 4.9 RED→GREEN: `record_run` por corpus y por rescate inicial desde `sync_drive.py`, en su
      **propia** transacción al final; `test_run_row_reports_the_number_of_events_emitted`
      (columna `events_emitted`, la primera medición de volumen del repo).
- [x] 4.10 RED→GREEN (SFV-002): ligar `corpora: list[tuple[str, str]] = []` **antes** del `try` y un
      `except` **por consulta**; `test_sweep_continues_when_listing_pending_initial_syncs_raises` y
      `test_sweep_returns_failed_without_propagating_when_listing_corpora_raises`. *Hecho*: el
      segundo mata **dos** mutantes (quitar el `except`, quitar la inicialización ⇒ `UnboundLocalError`).
      Un `except` único alrededor de las dos **no** cumple el requirement.

## Clúster 5 — Endpoint de lectura  *(depende de 3 y 4)*

**Checkpoint del orquestador al cerrar el clúster.**

- [x] 5.1 RED→GREEN: `api/schemas/drive_sync_events.py` — response models, `limit` con default 50 y
      techo 200 validados por Pydantic, `Literal` re-exportado del servicio.
      *Hecho*: `test_drive_sync_events_page_size_is_capped` (422).
- [x] 5.2 RED→GREEN: `api/routers/drive_sync_events.py` +
      registro en `api/main.py` — `GET /collections/{collection_id}/drive-sync-events`, `require()`
      **sin permiso nombrado**, colección-scopeado, **no bare**.
      *Hecho*: `test_list_drive_sync_events_returns_the_first_keyset_page`.
- [x] 5.3 RED→GREEN: `test_drive_sync_events_are_scoped_to_the_callers_collection` — mata al mutante
      que quita el filtro por colección **y** al que quita la dependencia de autorización.
- [x] 5.4 RED→GREEN: `test_malformed_cursor_returns_422_instead_of_restarting_the_listing`; el cursor
      viaja a SQL como **parámetro decodificado**, nunca interpolado.
- [x] 5.5 RED→GREEN: `test_drive_sync_events_response_carries_no_total_count` (sin total ni estimado)
      y `test_drive_sync_events_never_leak_credential_config`.
- [x] 5.6 Verificar que `test_no_protected_endpoint_allows_optional_project_id` cubre la ruta nueva
      sin cambios. *Hecho*: corrido, no asumido.

## Clúster 6 — Pantalla, hook y entrada de menú  *(depende de 1 y 5)*

**Checkpoint del orquestador al cerrar el clúster.**

- [x] 6.1 RED→GREEN: `lib/api/useDriveSyncEvents.ts` — query keyset, `refetchInterval: 30_000`,
      `refetchOnWindowFocus`. **Sin mutaciones.** La llamada HTTP vive acá, no en `components/`.
- [x] 6.2 RED→GREEN: `app/(app)/drive-sync-log/page.tsx` — colección activa de `collectionStore`
      (`useActiveCollectionId`), **`min-h-full`**, nunca `min-h-screen`.
      *Hecho*: `test_no_app_shell_page_declares_its_own_viewport_height` (EXISTENTE) verde.
- [x] 6.3 RED→GREEN: `components/molecules/DriveSyncEvents{TableSection,Table}.tsx` — copian la
      **forma** de `Sources*` (botón real dentro del `<th>`, `aria-sort` en el `<th>`, fila de
      filtros con `<td>`). Se reusan `TablePagination`, `components/ui/table.tsx` y `Badge`;
      **no** se reusa `lib/pagination.ts` (el corte lo hace el servidor).
      > **DESVIACION verificada por el orquestador (2026-09-18).** Esta tarea pedia dos cosas
      > incompatibles entre si, y el error es del brief, no de la implementacion.
      > (a) **`TablePagination` NO se reusa**: importa `paginationRangeLabel` de `lib/pagination`
      > y exige `pageCount` y `totalItems`, o sea el total que D4 declara normativo NO devolver.
      > Reusarlo obligaba a inventar el numero que la misma tarea prohibe. Se hizo un paginador
      > keyset, con un test que busca la forma `de <numero>` para que nadie lo reintroduzca.
      > (b) **No hay boton de orden dentro del `<th>`**: el endpoint acepta solo `limit`, `before`
      > y `file_id`, y el orden lo fija el keyset. Un control de orden anunciaria una capacidad
      > que no existe. Se conservo el resto de la forma y un `aria-sort` que declara un hecho
      > verdadero.
- [x] 6.4 RED→GREEN: `test_drive_sync_log_renders_a_single_events_table_with_a_run_header` — **una**
      `table`; el resumen de corrida se renderiza **fuera** de ella.
- [x] 6.5 RED→GREEN: `test_drive_sync_log_shows_both_the_failure_and_the_recovery_rows` (las dos
      filas, orden cronológico descendente) y
      `test_drive_sync_log_severity_is_readable_without_colour`.
- [x] 6.6 RED→GREEN: `test_drive_sync_log_refetches_on_the_polling_interval` (**timers falsos**;
      sin ellos el test pasa con y sin `refetchInterval`) y `test_drive_sync_log_refresh_button_refetches`.
- [x] 6.7 Cada `<select>`/`<input>` de los filtros con clase `bg-*` **incondicional en su propio
      tag** — el escaneo de `native-control-themed-background` es **textual** y un `bg-*` en una
      constante compartida es invisible. *Hecho*: el guard EXISTENTE pasa, y pasaría también si se
      borrara la constante compartida.
- [x] 6.8 RED→GREEN: `test_drive_sync_log_screen_does_not_import_the_http_client` — ni siquiera
      `import type` de `lib/api/client`.
- [x] 6.9 RED→GREEN: entrada "Bitácora de sincronización" en `components/organisms/UserMenuClient.tsx`,
      junto a "Gestión de fuentes", **sin `canDo`** y con `onClick={() => setOpen(false)}`.
      *Hecho*: `test_user_menu_renders_the_drive_sync_log_link_for_any_authenticated_user` y
      `test_user_menu_closes_when_navigating_to_the_drive_sync_log` (mata al mutante que borra el `onClick`).
- [x] 6.10 Cero literales de color, cero tokens de modo claro, todo token nuevo declarado.
      *Hecho*: `no-hardcoded-colors`, `no-light-mode`, `token-ledger` verdes en el set dirigido.
- [x] 6.11 Sin `dangerouslySetInnerHTML` en la pantalla: `message` y `payload` son entrada de un
      tercero (nombres de archivo de Drive) y se renderizan como texto por React.

## Clúster 7 — Deuda de cobertura y comentarios rancios  *(independiente; puede adelantarse)*

Este clúster **no depende de ninguno de los anteriores**. Si algún clúster quedara por debajo del
piso de ~4 unidades, estas son las que lo completan.

- [x] 7.1 RED: `tests/unit/lib/api/useLinkFolder.test.ts` —
      `test_use_link_folder_calls_the_link_route_with_put_and_the_drive_link`: mockea
      `@/lib/api/client`, **no el hook**; assertea URL `/areas/{id}/folders/{s}/link`, `PUT` y cuerpo
      `{drive_link}`.
- [x] 7.2 RED→GREEN: `test_use_link_folder_invalidates_both_areas_and_area_detail_with_exact_keys`
      con `QueryClient` real e `invalidateQueries` espiado. *Hecho*: mutante que **invierte**
      `["areas"]` ↔ `["areaDetail", areaId]` y mutante que borra la segunda invalidación, los dos
      rojos por aserción. Mockear el hook hace que el test pase con las dos implementaciones.
- [x] 7.3 Corregir el docstring de `apps/frontend/lib/pagination.ts:5-13`: deja de ser cierto que
      ningún endpoint del repo está paginado.
- [x] 7.4 Corregir la **misma afirmación** en el docstring de
      `apps/frontend/tests/unit/lib/pagination.test.ts`. **Corrección al design (V3)**: ese archivo
      **existe** (12 tests vivos), contra lo que V3 afirma; arreglar sólo `lib/pagination.ts` dejaría
      la otra mitad mintiendo.
- [x] 7.5 Grep de verificación **después** de 7.3 y 7.4, sin `head` y con `| wc -l` previo: ninguna
      ocurrencia bajo `apps/frontend/` afirma la propiedad global "none paginated".

## Clúster 8 — Gates, suite completa y mutación  *(último, contra el código que se embarca)*

- [x] 8.1 `docker version` **antes** de cualquier corrida de integración (nunca los puertos), con
      `KB_REQUIRE_INTEGRATION=1` para que un salteo cuente como fallo.
- [x] 8.2 Gates estáticos verbatim del CI: `ruff check`, `ruff format --check`, `mypy`,
      import-linter, `npm run lint`, `npm run typecheck`. *Hecho*: ninguno salteado — `ruff format
      --check` ya puso el pipeline en rojo una vez.
- [x] 8.3 **Suite completa UNA vez**, partida por lista ordenada de archivos, con los dos archivos de
      techos de memoria aislados (`-m "not memory"` para el resto). Sin pipear el runner: leer
      `${PIPESTATUS[0]}` o redirigir a archivo. Frontend y backend **no en paralelo**.
      *Hecho*: se cuenta el **número de archivos que reportaron aserciones**, no sólo el exit code.
- [x] 8.4 Mutación ronda A — **policy RLS y grants** (frontera de seguridad). Set dirigido anotado:
      `tests/integration/test_drive_sync_rls.py` + `test_drive_sync_event_log_rls.py`.
      Mutantes: quitar `FORCE`; agregar `TO mobeats_app`; quitar el `WITH CHECK`; quitar el `NULLIF`;
      agregar `DELETE` al loop de grants. *Hecho*: cada mutante muere **por aserción** (`rc == 1`, no
      `rc == 2`), con la aserción citada.
- [x] 8.5 Mutación ronda B — **atomicidad log↔estado y guard del vocabulario**. Set dirigido
      anotado: `tests/unit/services/test_drive_sync_events.py` +
      `tests/integration/test_drive_sync_event_rollback.py` + `tests/unit/test_drive_sync_event_emission.py`. Mutantes: borrar el
      `raise RuntimeError`; envolver el emisor en `try/except`; mover el `INSERT` a otra transacción.
- [x] 8.6 Mutación ronda C — **borde del keyset y selección de código por rama**. Set dirigido
      anotado: `tests/unit/adapters/test_drive_sync_event_log_repository.py` +
      `tests/integration/test_drive_sync_event_log_listing.py` (donde vive el borde del
      keyset) + `tests/unit/test_drive_sync_event_emission.py` + `tests/unit/test_sync_drive_corpus.py`.
- [x] 8.7 Higiene de mutación, las tres reglas: backup **re-tomado inmediatamente antes de cada
      ronda** y verificado por hash antes de mutar y después de revertir; revertir con `cp`, **jamás**
      `git checkout --`; ninguna ronda antes de 8.2/8.3, porque la evidencia de mutación caduca si un
      gate obliga a tocar el código después.
- [x] 8.8 `task ci:validate` antes de push. Commits convencionales en español, **sin** atribución de
      IA. Push, PR y merge son del usuario.

---

## Advertencias de escritura que aplican a todo apply

- **Finales de línea mezclados POR ARCHIVO.** `sed -i` desde Git Bash sobre un CRLF lo convierte
  entero a LF y deja el diff irrevisable. Usar `io.open(..., newline="")` y **verificar con
  `git diff --stat` que el conteo sea proporcional al cambio**.
- **Un reemplazo que no matchea se ve igual que uno exitoso**: `assert` sobre el match, o contar
  OK/MISS. Para bloques largos, reemplazar por **índice de línea**.
- **Un grep truncado con `head` se ve igual que uno completo.** El barrido de verificación va
  **después** de la acción y **sin `head`**.
- **Insertar un bloque corre todas las citas por línea de abajo.** Después de agregar emisiones en
  `sync_drive_corpus.py`, re-grepear las citas por línea de los artefactos que lo referencian, y
  preferir **nombre de símbolo** sobre número.
