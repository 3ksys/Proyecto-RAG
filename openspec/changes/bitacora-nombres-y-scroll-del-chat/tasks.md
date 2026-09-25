# Tasks: bitacora-nombres-y-scroll-del-chat

**Carril**: Medio (capability agregada en tres módulos —motor de sync, API de bitácora, shell del
chat—; sin migración, sin auth, sin RLS nueva: la lectura de `drive_file_state` usa el `SELECT` +
RLS por org que `mobeats_app` ya tiene). Sin `propose` ni `design`: el diseño resuelto va abajo.
**Modo TDD estricto**: cada unidad lleva su RED **observado** antes del GREEN. Backend:
`uv run pytest ... -m "not memory" --no-cov` desde `apps/backend`, con `KB_REQUIRE_INTEGRATION=1`.
Frontend: `npm run test -- ...` y `npm run typecheck` desde `apps/frontend`; e2e con
`npm run test:e2e -- ...`.

> **Nota de tamaño — desviación declarada.** Se excede el presupuesto de palabras del skill por la
> misma razón que `asignar-rol-administrador`: `openspec/config.yaml` §rules.tasks exige fases,
> numeración y dependencias, y acá además va el diseño (no hay `design.md`).

**Set dirigido transversal — va SIEMPRE en toda corrida de frontend** (`$GUARDS`):
`token-ledger token-contrast text-field no-light-mode-tokens no-viewport-height-in-app-shell-pages
no-app-shell-page-gutter native-control-themed-background`.

---

## Diseño resuelto

### D1 — Escritura de `file_name` (motor de sync)

19 códigos con `file_id` guardan `file_name`; los 6 sin archivo no (tabla en el delta de
`drive-sync-event-log`). **Verificado en `sync_drive_corpus.py`** que el nombre está disponible en
cada sede; de dónde sale:

| Sede | Códigos | Nombre |
|---|---|---|
| Listado inicial `:804` | `discovered_initial` | `file.name` (ya lo hace) |
| `_record_intention` `:918,:929` | `unattributed`, `discovered_feed` | `file.name` (ya) |
| `_route_tracked_file(existing, attribution, file)` `:949` | `tombstoned_skipped`, `discovered_feed` `:1014` (ya) | `file.name` |
| `_suspend` `:1036`, `_lift_suspension` `:1104` | `suspended`, `lifted` | `file.name`: las llama `_route_tracked_file`, que tiene el archivo; **agregar el parámetro** (el estado de `_suspend` conserva la ruta vieja a propósito, `:1062`, así que no sirve) |
| `_dispatch_one` `:1208` y siguientes | `skipped_same_hash`, `repoint_failed`, `dispatched`, `export_unsupported`, `too_large` | `file.name` (`file` de `get_file`, `:1217`) |
| `_free_name(state, name)` `:1360` | `name_collision` | `file.name`: pasar el nombre de Drive además del de visualización |
| Rama papelera `:1909` | `removed_in_drive` | `file.name` |
| `_fail_drive_fetch` `:1452` (falló `get_file`, no hay archivo) | `fetch_failed` | estado: `relative_path.rsplit("/", 1)[-1]`, como `:1480` |
| `_apply_removed_verdict(existing, error)` `:1938` (feed 404 o despacho, sin archivo) | `removed_in_drive`, `access_lost`, `undetermined` | estado |
| `_defer_for_in_flight_job` `:2017`, `_cut_chunks` `:2046` | `cut_deferred_in_flight`, `chunks_archived`, `chunks_purged` | estado |

Un solo helper privado resuelve "archivo si hay, si no último segmento de la ruta del estado; vacío
→ se omite la clave" — nunca `file_id` como nombre (a diferencia de `:1480`, que es el nombre de una
**fuente** y sí necesita algo). **Fallback decidido**: el estado, porque es el último nombre que el
motor vio; en `fetch_failed`/veredicto/corte puede estar rancio si el renombre y la baja llegan en
el mismo cambio, y se acepta: no hay otra fuente sin una llamada extra a Drive que justo falló.

`dispatched` pasa de `display_name` (`:1345`) a `file.name`: la columna dice el nombre del
**archivo**; el nombre final de la fuente sigue en `name_collision.final_name`.
`EVENT_PAYLOAD_KEYS` (`drive_sync_events.py:178`) suma `file_name` a los 15 códigos que no lo tenían,
y el módulo declara `FILE_EVENT_CODES` (los 19) como fuente del test de declaración.

### D2 — Lectura de `file_name` (API)

- **Función pura** `resolve_event_file_name(payload, state_relative_path) -> str | None` en
  `application/services/drive_sync_events.py`: `payload["file_name"]` si es str no vacío → último
  segmento de la ruta si no vacío → `None`.
- **Repositorio** (`drive_sync_event_log_repository.py:list_events`, `:372`): dentro del mismo
  `engine.begin()` y después de `_tenant_connection`, **si** hay `file_id` de eventos sin nombre,
  una consulta: `SELECT DISTINCT ON (file_id) file_id, relative_path FROM drive_file_state WHERE
  file_id = ANY(:ids) ORDER BY file_id, last_seen_at DESC`. `DISTINCT ON` porque el `UNIQUE` es
  `(org, drive, file)` y los eventos no traen `drive_id`. Sin índice nuevo: la lista está acotada al
  tamaño de página (techo duro) y la tabla ya tiene índice que empieza por org (a verificar con
  `EXPLAIN` en la tarea; si hace `Seq Scan` sobre un volumen real, **se reporta** y no se agrega
  índice —eso sería migración y el carril pasa a Grande—).
- `DriveSyncEventRecord` (puerto) suma `file_name: str | None`; `DriveSyncEventOut` lo proyecta
  (`schemas/drive_sync_events.py:108`, set cerrado: actualizar el docstring del módulo).

### D3 — Frecuencia del sincronizador

- Módulo puro nuevo `application/services/drive_sync_schedule.py`:
  `DRIVE_SYNC_CRON_MINUTES: frozenset[int] = frozenset({5, 20, 35, 50})` y
  `drive_sync_is_scheduled(*, enabled: bool, sweep_dsn: str) -> bool` (`enabled and bool(sweep_dsn)`).
- `worker_settings.py:693`: `minute=set(DRIVE_SYNC_CRON_MINUTES)`.
- `DriveSyncEventPageResponse` suma `sync_schedule: DriveSyncScheduleOut` (`enabled`,
  `minutes_past_hour: list[int]` ordenada). El router lo arma con `get_settings()`.
- **Verificado**: API y worker leen el mismo `mobeats-kb-app-config` y `mobeats-kb-app-secret`
  (`charts/mobeats-kb/templates/api-deployment.yaml:62-65`, `worker-deployment.yaml:49-52`), así que
  las dos condiciones evaluadas en la API son las del worker. En docker-compose local puede diferir:
  no es normativo.
- Frontend: función pura `describeSyncSchedule(schedule)` en `lib/driveSyncSchedule.ts` (tabla del
  delta); intervalo = 60/n **sólo** si los huecos circulares son iguales.

### D4 — Frontend de la bitácora

- `types/api.ts`: `DriveSyncEvent.file_name: string | null`; `DriveSyncEventPage.sync_schedule`.
- `DriveSyncEventsTable.tsx:227` (está en **`components/molecules/`**): nombre + ID en
  `<span className="block text-xs text-muted-foreground">`; `null` → ID como hoy. `formatPayload`
  omite `file_name`. El `input` del filtro no cambia.
- `drive-sync-log/page.tsx`: el texto de frecuencia va **fuera** de la condición `newestEvent`
  (`:327`), bajo el encabezado, cuando `query.data` existe.

### D5 — Un solo scroller en el chat

- `ChatPanel.tsx:653`: raíz `flex h-full min-h-0 flex-col gap-4`; transcripción
  `<div ref={transcriptRef} data-testid="chat-transcript" className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto">`
  con fases, historia, toast de error y `bottomRef`; `ChatComposer` en un envoltorio `shrink-0` fuera;
  `SourcesDrawer` sin cambio (es portal).
- `:598`: `transcriptRef.current?.scrollTo({ top: transcriptRef.current.scrollHeight, behavior: "smooth" })`.
  **Contradicción con el brief, a favor del usuario**: el brief pedía `scrollTop = scrollHeight`, que
  pierde el desplazamiento suave de hoy; `Element.scrollTo` también mueve **sólo** ese elemento. Si
  `bottomRef` queda sin uso, se borra.
- `vitest.setup.ts:3-7`: el polyfill de `scrollIntoView` se conserva si algún consumidor sigue
  (no verificado: una dependencia como Radix puede llamarlo; en el árbol propio sólo lo llama
  `ChatPanel.tsx:598`); se agrega `Element.prototype.scrollTo` no-op si falta, y se corrige el comentario que
  nombra a los componentes.
- Páginas `chat/page.tsx:355,390` y `chat/[conversationId]/page.tsx:85,122`: raíz suma
  `overflow-hidden`; envoltorio `flex-1 min-h-0` **sin** `overflow-y-auto`. Actualizar los
  comentarios `:348-353` y `:79-83`.
- `ProjectAssistantPanel.tsx:80-81`: raíz `flex h-full min-h-0 flex-col gap-4`; región
  `flex min-h-0 flex-1 flex-col overflow-y-auto`; hijos envueltos en `<div className="my-auto">`.
- e2e `tests/e2e/chat-single-scroller.spec.ts` con `mockQueryEndpoint`
  (`tests/e2e/fixtures/mock-backend.ts:51`) y respuestas largas; mide el `<main>` del shell (el
  primero; `/chat` no anida otro).

### Las tres preguntas

1. **¿Qué pierde el usuario?** Bitácora: nada del ID —queda visible como secundario y el filtro sigue
   por ID—; la línea de payload deja de repetir `file_name` porque está en su columna; en
   `dispatched` deja de ver el nombre de visualización de la fuente (queda en `name_collision` y en
   Fuentes). Frecuencia: nada, es aditivo. Chat: el desplazamiento suave se **conserva** (D5); el
   encabezado de la página deja de irse con el scroll, que es la ganancia pedida.
2. **¿Y si la respuesta llega con el componente desmontado?** El desplazamiento vive en un
   `useEffect` del panel: desmontado, el efecto no corre y `transcriptRef.current` es `null`
   (encadenamiento opcional). Ya no se llama `scrollIntoView`, que era lo único capaz de mover el
   `<main>` de **otra** pantalla. Al adoptar la conversación (`/chat` → `/chat/{id}`), el panel nuevo
   monta y baja su propia transcripción. Test: `test_chat_panel_does_not_announce_the_adoption_after_unmount`.
3. **¿Qué controles navegan a una URL que el cambio congela?** Ninguno: el cambio no agrega ni fija
   estado de URL. El filtro de la bitácora es estado del componente; las rutas de chat no cambian, y
   "Nueva consulta" sigue remontando sólo el compositor por `key` (`ChatPanel.tsx:804`), sin tocar.

---

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | **1.100 – 1.500** (adiciones + borrados) |
| 400-line budget risk | **High** |
| Chained PRs recommended | Yes |
| Suggested split | PR 1 (clúster 1, backend) → PR 2 (clústeres 2 y 3, frontend) |
| Delivery strategy | exception-ok |
| Chain strategy | **size-exception**, un solo MR a `dev` |

Decision needed before apply: No
Chained PRs recommended: Yes
Chain strategy: size-exception
400-line budget risk: High

**De dónde sale**: sedes de emisión + helper + claves (~110), resolución + consulta + schema +
constante (~110), tests backend (~400); tipos, texto puro, celda, página (~90), tests (~200); chat,
páginas, asistente, setup, docblock (~80), e2e y unit (~180); specs y tasks (~300).

### Suggested Work Units

| Unit | Goal | Likely PR | Focused test command | Runtime harness | Rollback boundary |
|---|---|---|---|---|---|
| B1 | Constante de minutos y `enabled` de dos condiciones | PR 1 | `uv run pytest tests/unit/test_drive_sync_worker.py tests/unit/services/test_drive_sync_schedule.py --no-cov` | N/A: puro + lectura de `WorkerSettings` | Borrar el módulo y volver al literal en `worker_settings.py` |
| B2 | `file_name` en los 19 códigos | PR 1 | `uv run pytest tests/unit/test_drive_sync_event_emission.py tests/unit/services/test_drive_sync_events.py --no-cov` | N/A: motor con dobles (`FakeEventLog`) | Revertir las sedes y `EVENT_PAYLOAD_KEYS` |
| B3 | Precedencia pura + consulta por página + campo del schema | PR 1 | `uv run pytest tests/unit/services/test_drive_sync_events.py tests/integration/test_drive_sync_event_log_listing.py tests/integration/test_drive_sync_events_api.py -m "not memory" --no-cov` | `docker version`; Postgres de testcontainers con `mobeats_app` y dos orgs | Quitar la segunda consulta y el campo |
| B4 | `sync_schedule` en la respuesta | PR 1 | `uv run pytest tests/unit/test_drive_sync_events_endpoint.py tests/integration/test_drive_sync_events_api.py -m "not memory" --no-cov` | Igual que B3 | Quitar el campo de la respuesta |
| F1 | Tipos y texto puro de frecuencia | PR 2 | `npm run test -- driveSyncSchedule useDriveSyncEvents $GUARDS` + `npm run typecheck` | N/A: puro | Borrar `lib/driveSyncSchedule.ts` y los campos |
| F2 | Celda Archivo y payload sin `file_name` | PR 2 | `npm run test -- DriveSyncEventsTable $GUARDS` | N/A: `jsdom` | Revertir la celda y `formatPayload` |
| F3 | Frecuencia en la pantalla | PR 2 | `npm run test -- drive-sync-log-page $GUARDS` | N/A: `jsdom` | Revertir el bloque de la página |
| C1 | e2e geométrico (RED contra el árbol actual) | PR 2 | `npm run test:e2e -- chat-single-scroller` | Playwright con `mock-backend.ts` | Borrar el spec e2e |
| C2 | `ChatPanel`: transcripción y `scrollTo` | PR 2 | `npm run test -- ChatPanel chat-page $GUARDS` | `jsdom`; desmontaje con `unmount()` antes de resolver | Revertir `ChatPanel.tsx` y `vitest.setup.ts` |
| C3 | Páginas de chat y `ProjectAssistantPanel` | PR 2 | `npm run test -- chat ProjectAssistantPanel $GUARDS` + e2e C1 | Playwright C1 | Revertir tres archivos |

---

## Clúster 1 — Backend de la bitácora  *(sin dependencias; un batch, 4 unidades)*

`docker version` **antes** de empezar (nunca los puertos). **Checkpoint del orquestador al cerrar.**
Spec: `api-endpoints` (dos ADDED), `drive-sync-event-log §todo-evento-de-archivo-...` (ADDED).

**Unidad B1 — frecuencia**
- [x] 1.1 RED `tests/unit/services/test_drive_sync_schedule.py`:
      `test_sync_schedule_enabled_requires_the_flag_and_the_sweep_dsn` (las cuatro combinaciones);
      en `test_drive_sync_worker.py`: `test_the_drive_sync_cron_runs_on_the_published_schedule`
      (el `minute` del cron de `run_drive_sync` == `DRIVE_SYNC_CRON_MINUTES`).
      `test_worker_settings_registers_the_drive_sync_cron` (`:182`) y
      `test_the_corpus_lock_cannot_outlive_the_cron_that_holds_it` (`:314`) **sin tocar**, en el set.
- [x] 1.2 GREEN: `application/services/drive_sync_schedule.py` (D3); `worker_settings.py:693`
      importa la constante; comentario que explique por qué la API no importa `worker_settings`
      (arrastra `arq`). *Commit*: `feat(sync): frecuencia del cron de Drive en una constante única`

**Unidad B2 — escritura de `file_name`**
- [x] 1.3 RED `tests/unit/services/test_drive_sync_events.py`:
      `test_exactly_the_file_event_codes_declare_file_name`. En `test_drive_sync_event_emission.py`:
      `test_every_file_event_carries_the_file_name_it_had_when_emitted` (parametrizado por los 19,
      reutilizando los armadores de escenario del archivo; anti-vacuidad: el conjunto parametrizado
      == `FILE_EVENT_CODES`), `test_a_file_event_without_the_drive_file_takes_the_name_from_the_state`,
      `test_dispatched_records_the_drive_name_not_the_source_display_name`.
      `test_a_dispatched_file_emits_dispatched_with_its_content_hash` (`:591`) sigue verde (su
      archivo ya se llama `acuerdo.docx`).
- [x] 1.4 GREEN: `FILE_EVENT_CODES` y `EVENT_PAYLOAD_KEYS` (`drive_sync_events.py:178`); helper del
      nombre; parámetros nuevos en `_suspend`, `_lift_suspension`, `_free_name`; las 15 sedes de D1.
      *Commit*: `feat(sync): todo evento de archivo guarda el nombre que tenía al emitirse`

**Unidad B3 — lectura de `file_name`**
- [x] 1.5 RED unidad: `test_event_file_name_precedence_is_payload_then_state_then_null`.
      Integración (`mobeats_app`, dos orgs): `test_the_event_name_wins_over_the_current_state_name`,
      `test_an_old_event_without_a_name_falls_back_to_the_state_name_or_null`,
      `test_state_names_are_read_in_one_query_per_page_within_the_org` (contar sentencias con un
      listener `before_cursor_execute` del engine; afirmar 0 cuando todos traen nombre).
- [x] 1.6 GREEN: `resolve_event_file_name`; `DriveSyncEventRecord.file_name`; la consulta de D2 en
      `list_events`; `DriveSyncEventOut.file_name` y el docstring del set cerrado. Correr
      `EXPLAIN` de la consulta y anotar el plan en `apply-progress.md`.

**Unidad B4 — `sync_schedule` en la respuesta**
- [x] 1.7 RED: `test_drive_sync_events_response_carries_the_sync_schedule`; ampliar el caso de
      `enabled` a nivel de ruta (flag apagado → `false`).
      `test_drive_sync_events_response_carries_no_total_count` **sin tocar**, en el set.
- [x] 1.8 GREEN: `DriveSyncScheduleOut`, campo en `DriveSyncEventPageResponse`, armado en
      `routers/drive_sync_events.py:157`. *Commit*: `feat(api): la bitácora publica el nombre de cada archivo y la frecuencia del sync`

## Clúster 2 — Frontend de la bitácora  *(depende del contrato de B3/B4; 3 unidades)*

**Mismo batch que el clúster 3** (3 unidades quedan bajo el piso de ~4; no comparten archivos, así
que el batch es secuencial sin riesgo). Spec: `drive-sync-event-log` (MODIFIED + ADDED).

- [x] 2.1 RED→GREEN F1: tipos en `types/api.ts`; `lib/driveSyncSchedule.ts` con
      `test_sync_schedule_text_derives_the_interval_from_the_minutes`
      (`tests/unit/lib/driveSyncSchedule.test.ts`; incluye `{0,30}` y lista vacía). Ajustar
      fixtures de `useDriveSyncEvents.test.ts` y `drive-sync-log-page.test.tsx` a la forma nueva.
- [x] 2.2 RED→GREEN F2 `DriveSyncEventsTable.tsx`:
      `test_drive_sync_log_file_column_shows_the_name_with_the_drive_id_as_secondary`; **cambiar**
      `test_drive_sync_log_renders_third_party_text_as_text_not_as_markup` (`:202`): markup en
      `file_name` del evento y en otra clave de payload. `..._renders_the_moment_in_utc_and_the_file_of_each_row`
      (`:96`) sin tocar. Docstring del módulo (`:21-24`, `:33-36`).
- [x] 2.3 RED→GREEN F3 página: `test_drive_sync_log_shows_the_schedule_even_without_the_run_header`,
      `test_drive_sync_log_says_when_the_automatic_sync_is_off`. *Commit*: `feat(bitacora): nombre del archivo y frecuencia del sincronizador en la pantalla`

## Clúster 3 — Un solo scroller en el chat  *(sin dependencias; 3 unidades + docs)*

Spec: `frontend-app-shell` (ADDED `el-chat-tiene-un-solo-scroller`, MODIFIED de la barra de scroll).

- [x] 3.1 RED C1 `tests/e2e/chat-single-scroller.spec.ts`:
      `test_chat_has_a_single_scroller_and_the_main_never_moves` — viewport fijo (1280×720), cinco
      respuestas largas por `mockQueryEndpoint`; afirmar `main.scrollHeight <= main.clientHeight`,
      `main.scrollTop === 0`, transcripción `scrollHeight > clientHeight` y en su final, compositor
      en viewport. **Correrlo contra el árbol actual y registrar el rojo** (qué aserción cae) en
      `apply-progress.md`; si no cae, **parar y reportar**: la causa del desborde no está probada.
- [x] 3.2 RED→GREEN C2 `ChatPanel.tsx` + `vitest.setup.ts`:
      `test_chat_panel_scrolls_its_transcript_without_scroll_into_view` (espía de `scrollTo` en el
      elemento `chat-transcript` y de `Element.prototype.scrollIntoView`; el compositor no es
      descendiente de la transcripción), `test_chat_panel_does_not_announce_the_adoption_after_unmount`
      (`unmount()` antes de resolver la mutación).
- [x] 3.3 GREEN C3: páginas de chat y `ProjectAssistantPanel` (D5), con
      `test_project_assistant_panel_content_starts_at_the_top_when_it_overflows`; e2e 3.1 en verde.
      *Commit*: `fix(chat): la transcripción es el único scroller y el main no se mueve`
- [x] 3.4 Docs: docblock de `no-viewport-height-in-app-shell-pages.test.ts:7-10` (el `px-6` vive en
      el `main`, no en el contenedor; la línea `:12` del cálculo de alto sigue valiendo); comentarios
      de las dos páginas. *Commit*: `docs(shell): el diagrama del guard refleja el gutter en el main`

## Clúster 4 — Gates, suite completa y mutación  *(último, contra el código que se embarca)*

- [ ] 4.1 `docker version` y `KB_REQUIRE_INTEGRATION=1`. Gates estáticos verbatim del CI: `ruff check`,
      `ruff format --check`, `mypy`, import-linter (el módulo de frecuencia no importa `arq` ni
      `infrastructure`), `npm run lint`, `npm run typecheck`.
- [ ] 4.2 **Suite completa UNA vez** (el orquestador, en background): backend partido por lista
      ordenada de archivos, `--no-cov`, con los tres archivos de techo aparte; frontend después, nunca
      en paralelo; e2e completo. Contar archivos que reportaron aserciones, no sólo el exit code.
- [ ] 4.3 Mutación backend (obligatoria sólo acá): en `resolve_event_file_name`, invertir el orden,
      quitar el caso de nombre vacío, devolver el `file_id`; en `drive_sync_is_scheduled`, `and`→`or`,
      quitar cada condición. Muerte por **aserción** (`rc == 1`).
- [ ] 4.4 Higiene: backup re-tomado antes de cada ronda y verificado por hash; revertir con `cp`,
      jamás `git checkout --`.
- [ ] 4.5 `task ci:validate`. Commits convencionales en español, sin atribución de IA. Push, PR y
      merge son del usuario.

---

## Para el archive

- Re-grepear las citas por número de línea de los tres specs **después** de fusionar.
- **Tests que cambian de conducta sin renombrarse**: `test_drive_sync_log_renders_third_party_text_as_text_not_as_markup`.
- `drive-sync-event-log`: el texto de `retencion-sin-limite-...` (claves declaradas por código)
  sigue siendo cierto; no hace falta tocarlo.

## Advertencias de escritura que aplican a todo apply

- Finales de línea mezclados **por archivo**: `io.open(..., newline="")`, y `git diff --stat`
  proporcional al cambio.
- Un reemplazo que no matchea se ve igual que uno exitoso: `assert` sobre el match.
- Un grep truncado con `head` se ve igual que uno completo: barrido de verificación después y sin `head`.
