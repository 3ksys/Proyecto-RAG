# Tasks: fuentes-carga-acotada

**Carril**: Chico (sin migración, sin capability nueva, sin auth/RLS; solo frontend). Sin `proposal`
ni `design`: el diseño viene resuelto en el brief del orquestador del 2026-10-08 y está fijado en
`specs/sources-management/spec.md` (2 MODIFIED, 1 ADDED).
**Modo TDD estricto**: cada unidad lleva su RED **observado** (fallo por aserción, nunca por
colección/sintaxis) antes del GREEN. Frontend: `npx vitest run <archivos>` desde `apps/frontend`
(cwd con `C:/` en MAYÚSCULA).

**Fuera de alcance**: el pool de SQLAlchemy del backend (`git diff --stat dev..HEAD -- apps/backend`
MUST quedar vacío). El aviso de fallo parcial (`sources-partial-error`) no cambia.

**Set transversal frontend** (`$FE_GUARDS`): `tests/unit/token-ledger.test.ts`,
`tests/unit/components/text-field.test.tsx`, `tests/unit/token-contrast.test.ts`,
`tests/unit/no-light-mode-tokens.test.ts`, `tests/unit/no-viewport-height-in-app-shell-pages.test.ts`.

---

## Review Workload Forecast

| Field | Value |
|-------|-------|
| Estimated changed lines | **150 – 250** (tests ~60%) |
| 400-line budget risk | **Low** |
| Chained PRs recommended | No |
| Delivery strategy | single-pr |
| Chain strategy | none |

Decision needed before apply: No
Chained PRs recommended: No
Chain strategy: none
400-line budget risk: Low

### Suggested Work Units

| Unit | Goal | Focused test command | Runtime harness | Rollback boundary |
|---|---|---|---|---|
| A | Quitar el aviso de carga parcial | `npx vitest run tests/unit/SourcesPanel.test.tsx tests/unit/SourcesPanel.retry-integration.test.tsx tests/unit/lib/collectionSources.test.ts tests/unit/app/sources-page.test.tsx $FE_GUARDS` | N/A: render RTL con el hook mockeado | Revertir `SourcesPanel.tsx` |
| B | Tope de 4 pedidos en vuelo | `npx vitest run tests/unit/lib/api/useSources.test.ts tests/unit/SourcesPanel.retry-integration.test.tsx $FE_GUARDS` | N/A: hook real con `apiClient` mockeado y respuestas diferidas | Revertir `lib/api/useSources.ts` |

**Paralelismo**: un escritor, secuencial (A, B). Archivos disjuntos.

---

## Clúster 1 — Apply  *(un batch, 2 unidades)*

**Unidad A — sin aviso de carga** (`§union-de-fuentes-por-coleccion-con-fallo-parcial-visible`)
- [x] 1.1 RED `SourcesPanel.test.tsx`: reemplazar `test_sources_panel_shows_arrived_rows_with_a_partial_loading_status`
      por `test_sources_panel_shows_arrived_rows_without_any_loading_notice` (filas visibles; sin `role="status"`,
      sin "Cargando", sin `sources-partial-loading`); agregar
      `test_sources_panel_never_shows_the_empty_state_while_a_collection_is_pending` y
      `test_sources_panel_names_the_failed_collection_while_another_is_still_pending`. Actualizar el mapa de tests
      de la cabecera.
- [x] 1.2 GREEN `SourcesPanel.tsx`: borrar el bloque `sources-partial-loading`; el estado vacío sigue gateado por
      `union.pending.length === 0`. Actualizar el docstring de cabecera.
      *Commit*: `fix(sources): quitar el aviso de carga parcial de gestión de fuentes`

**Unidad B — concurrencia acotada** (`§pedidos-de-fuentes-por-coleccion-con-concurrencia-acotada`)
- [x] 1.3 RED `useSources.test.ts`: `test_sources_fetches_never_exceed_four_in_flight_and_all_resolve` (10 colecciones,
      respuestas diferidas, máximo en vuelo con literal 4, las 10 en `success`, unión completa) y
      `test_a_failed_sources_fetch_releases_its_slot` (6 colecciones, 4 rechazadas, las 2 encoladas se piden y
      resuelven). El test usa el literal `4`, no la constante, para que mutar la constante lo mate.
- [x] 1.4 GREEN `lib/api/useSources.ts`: `SOURCES_FETCH_CONCURRENCY = 4` y un semáforo de módulo con `finally`
      alrededor del `apiClient` dentro de `sourcesQueryOptions`. Grep de consumidores del fetch: solo
      `useSources` y `useSourcesOfCollections`; el semáforo envuelve la request hoja, sin anidamiento.
      *Commit*: `fix(sources): acotar a 4 los pedidos de fuentes en vuelo`
- [x] 1.5 Re-grepear, **sin `head`**, en `openspec/specs/` y en el código: `Cargando las fuentes`,
      `sources-partial-loading`, `partial_loading_status`. Grepear cada test nombrado en el delta contra el código
      (patrón con `it`, `it.each`, `test`, `test.each`).

## Clúster 2 — Gates y suite

- [x] 2.1 Frontend, verbatim de `.gitlab/ci/lint.yml`: `npm run lint`, `npm run typecheck`, `npm run typecheck:e2e`;
      `$FE_GUARDS` dirigidos.
- [x] 2.2 **Suite frontend UNA vez**, `npm run test:coverage` en background desde cwd `C:/…`. Contar archivos que
      reportaron contra los archivos en disco, no solo el exit code.
      **Resultado**: 203/203 archivos (en disco: 203), 2183 passed | 2 skipped, exit 0, 831 s. Coverage global
      94,05% statements / 88,85% branches / 93,78% functions / 95,5% lines.
- [x] 2.3 `git diff --stat dev..HEAD -- apps/backend` vacío; `task ci:validate`.
      **Desvío**: `check-spec-citations.py` (dentro de `ci:validate`) falló por las 2 citas vigentes al test
      renombrado, así que los dos MODIFIED se aplicaron **ya** al spec canónico (`a1f3106c`). En el archive
      reaplicarlos es idempotente; lo único que falta mergear es el ADDED
      `pedidos-de-fuentes-por-coleccion-con-concurrencia-acotada`.

## Clúster 2b — Corrección del review  *(una transacción, ledger en `reviews/ledger.md`)*

Lente `review-reliability` sobre `dev..ead32eeb`: tres WARNING, las tres corregidas por decisión del
orquestador (RELIABILITY-002 es una regresión visible).

- [x] 2b.1 RELIABILITY-001 — `test_queued_sources_fetches_start_in_arrival_order` (orden de llamadas = orden de
      encolado). Pasa al escribirse: su RED es el mutante M5. *Commit* `e95a0fe4`.
- [x] 2b.2 RELIABILITY-002 — RED: `test_a_sources_fetch_cancelled_while_queued_never_sends_its_request` (14
      colecciones, se cancelan 6 de las 10 encoladas) y `test_a_fresh_sources_fetch_does_not_wait_behind_abandoned_ones`
      (10 → 1 colección nueva). GREEN: el `queryFn` pasa el `signal` al semáforo; un encolado abortado sale de la
      cola sin lugar ni request. `apiClient` no acepta `signal`: las requests en vuelo siguen como antes.
      *Commit* `2b97eeda`.
- [x] 2b.3 RELIABILITY-003 — comentario de `SOURCES_FETCH_CONCURRENCY` y spec delta: el tope **reduce** la ráfaga,
      no garantiza cero overflow. El delta suma los MUSTs y escenarios de FIFO y cancelación. *Commit* `b418e7f5`.
- [x] 2b.4 Gates: `npm run lint`, `npm run typecheck`, `npm run typecheck:e2e`; vitest dirigido (17/17 archivos,
      278 tests, incl. `$FE_GUARDS`); `task ci:validate`. Validador acotado del fix-delta: lo corre el orquestador.

## Clúster 3 — Review, mutación, verify, archive  *(orquestador; contra el código que se embarca)*

- [x] 3.1 Review: 1 lente `review-reliability`. Si hay corrección, un validador acotado del fix-delta.
      **Resultado**: validador acotado `approve`, 0 filas SCOPED (ver `reviews/ledger.md`).
- [x] 3.2 Mutación. Backup re-tomado antes de cada ronda, sha256 antes y después, revertir con `cp`:
      - M1: `SOURCES_FETCH_CONCURRENCY` 4 → 5 → MUST morir `…_never_exceed_four_in_flight_and_all_resolve`.
      - M2: liberar el lugar solo en éxito (sin `finally`) → MUST morir `…_a_failed_sources_fetch_releases_its_slot`.
      - M3: reintroducir el aviso "Cargando las fuentes de …" → MUST morir `…_shows_arrived_rows_without_any_loading_notice`.
      - M4: mostrar el estado vacío aunque haya pendientes (quitar `union.pending.length === 0`) → MUST morir
        `…_never_shows_the_empty_state_while_a_collection_is_pending`.
      - M5: FIFO → LIFO (`sourcesFetchQueue.pop()` en lugar de `shift()`) → MUST morir
        `…_queued_sources_fetches_start_in_arrival_order`.
      - M6: un encolado abortado sale igual (no sacarlo de la cola ni rechazar en `onAbort`) → MUST morir
        `…_a_sources_fetch_cancelled_while_queued_never_sends_its_request` y
        `…_a_fresh_sources_fetch_does_not_wait_behind_abandoned_ones`.
      - M7: quitar el re-chequeo del `signal` tras el traspaso del lugar → MUST morir
        `…_aborted_during_the_slot_hand_over_never_sends_its_request` (test agregado por el hueco).
      **Resultado** (contra el código final, revert verificado por sha256):

      | id | resultado | test |
      |---|---|---|
      | M1 | killed | `…_never_exceed_four_in_flight_and_all_resolve` |
      | M2 | killed | `…_a_failed_sources_fetch_releases_its_slot` (aislado con `-t`) |
      | M3 | killed | `…_without_any_loading_notice` |
      | M4 | killed | `…_never_shows_the_empty_state_while_a_collection_is_pending` |
      | M5 | killed | `…_queued_sources_fetches_start_in_arrival_order` |
      | M6 | equivalente | sin `onAbort`, el abortado recibe el lugar, el re-chequeo tira antes de enviar y el `finally` pasa el lugar en el mismo tick: no sale ninguna request y nadie espera de forma observable |
      | M6b (M6 + sin re-chequeo) | killed | `…_cancelled_while_queued_never_sends_its_request`, `…_fresh_…_does_not_wait_behind_abandoned_ones`, `…_aborted_during_the_slot_hand_over_…` |
      | M7 | killed | `…_aborted_during_the_slot_hand_over_never_sends_its_request` (aislado con `-t`) |
- [x] 3.3 Verify, `task ci:validate`, archive. Commits convencionales en español, sin atribución de IA.
      Push/PR/merge son del usuario.
      **Resultado**: verify `pass-with-pending` (`e0055a88`); archivado el 2026-10-08 (ADDED mergeado al
      canónico, MODIFIED ya aplicados en `a1f3106c`). 4.1-4.2 quedan abiertas: requieren deploy.

## Clúster 4 — Verificación manual post-deploy (dev)

- [ ] 4.1 SigNoz: `GET /collections/{collection_id}/sources`, P50/P95 y duración de los spans `connect`, antes y
      después del deploy, entrando a `/sources` con "Todas las colecciones". Esperado: `connect` ≈ 1 ms en la
      mayoría de las requests (menos conexiones de overflow: el tope reduce la ráfaga, no la elimina).
- [ ] 4.2 La pantalla ya no muestra el párrafo "Cargando las fuentes de …" mientras cargan las colecciones.
