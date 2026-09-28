# Verify report: selector-multiple-de-colecciones

**Carril**: Medio (frontend only, no migration, no backend, no auth/RLS).
**Verdict**: **PASS WITH WARNINGS** — every requirement of the three deltas maps to code and to a
named verifier that exists in the tree; the only CRITICAL (RELIABILITY-001) is a spec-citation
defect in the main spec that the archive merge resolves, and `task ci:validate` is re-run after the
merge to close it.

This phase was read-only: no test or suite was executed here (watchdog constraint). The execution
evidence below was produced by the orchestrator and the apply agents and is cited, not reproduced.

## Execution evidence (cited)

| Gate | Result | When |
|---|---|---|
| Frontend full suite `test:coverage` | **188/188 files, 1841 passed + 2 skipped**; statements 93.22% / branches 87.24% (gate 80) | before the post-review batch |
| Playwright full | **21 passed** (closes RELIABILITY-004: `admin_ve_control_alta_source` edited in U6) | before the post-review batch |
| Post-review batch, focused | **26 files / 270 tests passed**, incl. cross-cutting guards (`token-ledger`, `token-contrast`, `tokens`, `no-light-mode-tokens`, `no-hardcoded-colors`, `no-viewport-height-in-app-shell-pages`, `no-app-shell-page-gutter`, `native-control-themed-background`, `admin-screens-subject-gate`, `text-field`) | `8d1d462`, `c297cec` |
| `npm run lint` / `npm run typecheck` | green | post-review batch |
| Backend | not applicable — the change touches no backend file | — |
| Mutation | U7: 6 mutants (M1a, M1b, M2, M3, M4a, M4b), all killed by assertion. Post-review: refetch-all mutant + M5a/M5b/M5c, all killed by assertion. None died of compile/import. Details in `apply-progress.md` | U7, post-review |
| `task ci:validate` | RED before archive (only `check-spec-citations`, 1 citation = RELIABILITY-001); re-run after the merge — see archive report | archive |

Residual risk worth naming: the full frontend suite and Playwright ran **before** the post-review
batch; that batch was covered by a focused set of 26 files that includes the cross-cutting guards
and every file that imports the changed symbols (`sourcesSelection`, `CollectionMultiSelector`,
`SourcesFilterBar`, `useSources`, `SourcesPanel`).

## Review ledger (`reviews/ledger.md`)

| id | severity | status |
|---|---|---|
| RELIABILITY-001 | CRITICAL, deterministic | resolved by the archive merge: the MODIFIED `orden-de-columna-solo-donde-ordenar-significa-algo` replaces the scenario that said `Colección` is not sortable and cited the renamed test |
| RELIABILITY-002 | info | fixed in `8d1d462` |
| RELIABILITY-003 | info | fixed in `c297cec` |
| RELIABILITY-004 | info | verified by Playwright (21 passed) |

## Requirement → code → verifier

All 57 test names cited by the three deltas were grepped against `apps/frontend/tests` (patterns
covering `it(...)` and `it.each(...)`): **56 resolve**; the only one that does not is the OLD name
`test_sources_table_exposes_no_sort_control_on_project_sync_or_actions`, which the delta cites only
as "renamed from" and which the merge rewords so that it no longer appears in `openspec/specs/`.

### sources-management

| Requirement | Code | Verifiers (all present) |
|---|---|---|
| ADDED `seleccion-multiple-de-colecciones-en-fuentes` | `stores/sourcesSelectionStore.ts` (`sessionStorage`, key `mobeats_kb.sources_collection_selection`, default `"all"`); `lib/sourcesSelection.ts`; `app/(app)/sources/page.tsx` does not import `collectionStore`; collections-error alert at `page.tsx:220` | `sources-page.test.tsx` (defaults, remembers, never changes chat active collection, reports collections error), `sourcesSelectionStore.test.ts` (3), `sourcesSelection.test.ts` (resolve all/list, one-by-one stores the list), `CollectionMultiSelector.test.tsx` (ticking every collection keeps a list) |
| ADDED `union-de-fuentes-por-coleccion-con-fallo-parcial-visible` | `useSourcesOfCollections` with `useQueries` over `sourcesQueryOptions` (`lib/api/useSources.ts:61-63`); `lib/collectionSources.ts`; `SourcesPanel` status/alert states | `collectionSources.test.ts` (3), `useSources.test.ts` (2), `SourcesPanel.test.tsx` (failed/all failed/partial/plural empty), `SourcesPanel.retry-integration.test.tsx` |
| ADDED `borrado-con-la-coleccion-de-la-fila` | `SourcesPanel.tsx:135-174` snapshot `{ id, name, collectionId }` from the row | `test_sources_panel_deletes_with_the_rows_own_collection` (mutant M2 killed) |
| MODIFIED `tabla-de-fuentes-una-columna-un-hecho` | `SourcesTable` paints each row's `collection_name` | `test_sources_table_renders_each_rows_own_collection_name` + inherited row/header tests |
| MODIFIED `orden-de-columna-solo-donde-ordenar-significa-algo` | `sortKey: "collection"` (`SourcesTable.tsx:110`, `lib/sourcesSort.ts:70,121`) | `test_sources_table_collection_column_is_sortable`, `test_sources_table_section_sorts_by_collection_in_both_directions`, `test_sources_table_exposes_no_sort_control_on_sync_or_actions` (`SourcesTable.test.tsx:171`) |
| MODIFIED `orden-y-filtro-son-cliente-sobre-el-dataset-completo` | union as dataset | `sourcesSort`/`sourcesFilter` totality tests, `test_sources_panel_shows_arrived_rows_with_a_partial_loading_status` |
| MODIFIED `la-copy-de-estados-vacios-de-fuentes-dice-coleccion` | empty selection → prompt, no request | `test_sources_page_prompt_says_collection_and_still_skips_the_request`, `test_sources_panel_empty_message_says_collection`, `test_sources_panel_empty_message_for_several_collections` |

### chat-query

| Requirement | Code | Verifiers |
|---|---|---|
| MODIFIED `las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada` | chat routes unchanged; `/sources` prompt now driven by its own selection | 5 cited tests present (`ChatPage.test.tsx`, `ChatConversationPage.test.tsx`, `sources-page.test.tsx:339`) |

### frontend-design-system

| Requirement | Code | Verifiers |
|---|---|---|
| ADDED `selector-multiple-de-colecciones-accesible` | `components/molecules/CollectionMultiSelector.tsx` (`aria-haspopup="listbox"` :208, `aria-multiselectable="true"` :224, tri-state `aria-checked`, decorative `span` checks) | 10 tests in `CollectionMultiSelector.test.tsx`; mutants M4a/M4b/M5a killed |

### User decisions checked

- Todas / una / algunas with a check selector: yes (`CollectionMultiSelector` in `SourcesFilterBar.tsx:134`).
- Default "Todas": yes (`"all"` default in the store).
- Remembered for the session: yes (`sessionStorage`, own key).
- Drive sync log out of scope: yes — `app/(app)/drive-sync-log/page.tsx` still uses `CollectionSelector`.
- `activeCollectionId` never overwritten: yes — neither the page nor the store imports `collectionStore`; mutant M3 killed.

## Warnings (non-blocking)

1. Full suite and Playwright predate the post-review batch (covered by a focused 26-file set).
2. With `GET /collections` failing, the toolbar selector shows "No hay colecciones asignadas" next
   to the alert (pre-existing selector behavior, noted in `apply-progress.md`).
3. `prettier --check` flags `SourcesFilterBar.test.tsx`, pre-existing at HEAD before the batch.

## Tasks

U0–U7 all checked in `tasks.md`; no reconciliation needed.
