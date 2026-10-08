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

## Clúster 3 — Review, mutación, verify, archive  *(orquestador; contra el código que se embarca)*

- [ ] 3.1 Review: 1 lente `review-reliability`. Si hay corrección, un validador acotado del fix-delta.
- [ ] 3.2 Mutación. Backup re-tomado antes de cada ronda, sha256 antes y después, revertir con `cp`:
      - M1: `SOURCES_FETCH_CONCURRENCY` 4 → 5 → MUST morir `…_never_exceed_four_in_flight_and_all_resolve`.
      - M2: liberar el lugar solo en éxito (sin `finally`) → MUST morir `…_a_failed_sources_fetch_releases_its_slot`.
      - M3: reintroducir el aviso "Cargando las fuentes de …" → MUST morir `…_shows_arrived_rows_without_any_loading_notice`.
      - M4: mostrar el estado vacío aunque haya pendientes (quitar `union.pending.length === 0`) → MUST morir
        `…_never_shows_the_empty_state_while_a_collection_is_pending`.
- [ ] 3.3 Verify, `task ci:validate`, archive. Commits convencionales en español, sin atribución de IA.
      Push/PR/merge son del usuario.

## Clúster 4 — Verificación manual post-deploy (dev)

- [ ] 4.1 SigNoz: `GET /collections/{collection_id}/sources`, P50/P95 y duración de los spans `connect`, antes y
      después del deploy, entrando a `/sources` con "Todas las colecciones". Esperado: `connect` ≈ 1 ms en la
      mayoría de las requests (sin conexiones de overflow).
- [ ] 4.2 La pantalla ya no muestra el párrafo "Cargando las fuentes de …" mientras cargan las colecciones.
