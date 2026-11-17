"use client";

import { useRef, useState } from "react";
import {
  QueryClient,
  QueryClientProvider,
  useIsFetching,
  useQueryClient,
} from "@tanstack/react-query";
import {
  sourcesSelectionStore,
  useSourcesCollectionSelection,
} from "@/stores/sourcesSelectionStore";
import { resolveSelectedCollectionIds, type SourcesCollectionSelection } from "@/lib/sourcesSelection";
import type { CollectionRef } from "@/lib/collectionSources";
import { useCollections } from "@/lib/api/useCollections";
import { useIsAdminSubject } from "@/lib/auth/useCan";
import { SourcesFilterBar } from "@/components/molecules/SourcesFilterBar";
import { SourcesTableSection } from "@/components/molecules/SourcesTableSection";
import { SourcesPanel } from "@/components/organisms/SourcesPanel";
import { NewAreaSourceModal } from "@/components/organisms/NewAreaSourceModal";
import { AdminSubjectGate } from "@/components/organisms/AdminSubjectGate";
import { DEFAULT_PAGE_SIZE } from "@/lib/pagination";
import { DEFAULT_SOURCES_VIEW, type SourcesViewState } from "@/lib/sourcesView";

/**
 * Sources management page — Figma migration ledger C.1 ("Gestion de
 * fuentes - page", frame 932:22366, openspec/metrics/figma-migration-ledger.json
 * batch C). REPLACES the pre-Figma page (F3/AD-B6-4/AD-B6-5) with the Figma
 * table, while keeping every piece of its REAL wiring: `useAuth`,
 * `CreateSourceForm` (now via `CreateSourceModal`),
 * and `SourcesPanel`'s fetch/RBAC/delete state machine (now driving the
 * table via its `renderList` prop instead of `<SourceList>`).
 *
 * Elements this page owns beyond the table: the title + subtitle (rendered
 * here, NOT pushed into `AppTopBarClient`'s `leftSlot` — that mechanism
 * exists for genuinely DYNAMIC per-route titles, `/chat`'s conversation
 * title and `/project-assistant`'s project name; "Gestion de fuentes" is a
 * static page heading, exactly like the page it replaces already rendered
 * locally, so extending shared, already-tested chrome for one more static
 * string was judged out of scope/unnecessary risk for this batch). The
 * Figma frame's own "navbar" node (title + subtitle + a "User Info
 * Container" showing a mock "[user]"/"Rol: Soporte tecnico") is Figma's
 * flat per-mockup chrome duplicate of `AppTopBarClient` — as with every
 * other migrated page, only the page-specific title/subtitle is taken from
 * it; the identity chrome is already live globally and is not
 * re-implemented here.
 *
 * Backend-blocked capabilities (openspec/metrics/figma-migration-ledger.json
 * batch C's own backend note), handled so the UI never presents invented
 * data as real:
 *   - Pagination: `GET /collections/{collection_id}/sources` has no
 *     `limit`/`offset` -> paginated CLIENT-SIDE over the real fetched list
 *     (lib/pagination.ts), so the "N - M de TOTAL" readout is always real.
 *   - "Colecciones": the endpoint is per-collection by path (no cross-collection
 *     list exists to filter) -> the page keeps its OWN selection ("Todas", one or
 *     some; `sourcesSelectionStore`, default "all", remembered in sessionStorage)
 *     and `SourcesPanel` fans out one request per selected collection
 *     (selector-multiple-de-colecciones). The chat's `activeCollectionId` is
 *     neither read nor written here: this file does not import `collectionStore`.
 *   - "Estado": CAN work -> a real client-side filter on `.status`
 *     (lib/sourcesFilter.ts), owned by the "Estado" COLUMN since
 *     `sources-table-column-normalization-and-sorting` moved it out of the
 *     toolbar (one control per field).
 *   - Sorting and per-column filtering: no ordering or filtering params
 *     exist either -> both are pure client-side over the fully-loaded set
 *     (lib/sourcesSort.ts, lib/sourcesFilter.ts). That is the ONLY reason a
 *     sort header here cannot lie; see `lib/sourcesSort.ts`'s scaling
 *     boundary note for what has to change if a project ever holds thousands
 *     of sources.
 *
 * Anti-regression: the page it replaces supports deleting a source
 * (RBAC-gated). The Figma table row has no delete affordance at all —
 * preserved via `SourceTableRow`'s additive `onRequestDelete` prop, wired
 * through `SourcesPanel.renderList` exactly like the RBAC gate already
 * worked before this batch.
 *
 * A5 scope boundary: this page KEEPS its own project prompt. Sources are CONTENT under
 * `/collections/{collection_id}/sources` — a route that is still nested and still gated by
 * membership — so here a selected project really does decide what is requested. The
 * chat routes lost their gate; this one MUST NOT.
 *
 * Spec requirement: sources-management (B6.4),
 *   selector-de-coleccion-se-puebla-del-conjunto-resuelto-y-no-gatea-el-chat
 *   (RENAMED by adr-040-rename-restante from
 *   `selector-de-proyecto-se-pobla-del-conjunto-resuelto-y-no-gatea-el-chat`, itself
 *   RENAMED by Addendum 5 from `project-selector-populado-desde-claims`)
 *
 * PR6 opcion A (decision de producto, 2026-09-07): "+ Nueva fuente" abre
 * `NewAreaSourceModal` (V2, alta por Area + Tipo de carpeta), NO
 * `CreateSourceModal` (el flujo por conector). La integracion con Google
 * Drive y la vinculacion de carpetas para automatizar la ingesta se
 * resuelven en otro modulo futuro aparte. `CreateSourceModal` /
 * `CreateSourceForm` / `SourceConfigFields` / `SourceTypeSelector` /
 * `SourceType` quedan RETENIDOS en el codigo (los nombran ocho
 * capabilities vivas) pero SIN PUNTO DE ENTRADA en ninguna pantalla
 * durante este ciclo — ver el delta de `sources-management`.
 *
 * «Actualizar fuentes» (reintentar-fuentes-fallidas, spec
 * `boton-actualizar-fuentes-en-la-barra`): invalidates ONLY the `["sources"]`
 * prefix — never `["collections"]` nor `["supported-formats", …]` — so the
 * selected collections re-read their sources and nothing else moves. View state
 * (filters, sort, page) is component state and the selection lives in
 * `sourcesSelectionStore`, so a refetch preserves all of it, and nothing
 * navigates. `isRefreshing` is derived from the sources queries in flight
 * (`useIsFetching`), not from the click.
 *
 * Retry (same change): `SourcesPanel` owns it; this page only forwards
 * `onRequestRetry` and the per-row pending set from `renderList` to the table.
 * With the Estado filter on «Fallido», a retried row leaves the view after the
 * refetch (it comes back `queued`); the filter is deliberately NOT changed to
 * keep it.
 *
 * SOLO EL SUJETO ADMIN (admin-acceso-completo-y-shell, D10): la página envuelve
 * TODO su contenido en `AdminSubjectGate`, incluido el `QueryClientProvider`.
 * Para un sujeto que no es Admin no existe ningún observer —ni `useCollections`,
 * ni `SourcesPanel`, ni `/formats`—, así que no sale ninguna petición, tampoco
 * mientras la identidad no resolvió
 * (`sources-management §la-pantalla-de-gestion-de-fuentes-es-solo-del-admin`).
 */
export default function SourcesPage() {
  return (
    <AdminSubjectGate>
      <SourcesPageProviders />
    </AdminSubjectGate>
  );
}

function SourcesPageProviders() {
  const queryClientRef = useRef<QueryClient | null>(null);
  if (!queryClientRef.current) {
    queryClientRef.current = new QueryClient({
      defaultOptions: { mutations: { retry: false } },
    });
  }

  return (
    <QueryClientProvider client={queryClientRef.current}>
      <SourcesPageContent />
    </QueryClientProvider>
  );
}

function SourcesPageContent() {
  const selection = useSourcesCollectionSelection();
  const { data: projects, isError: collectionsFailed } = useCollections();
  // Gates "Nueva fuente": SourcesFilterBar is a PURE presentational molecule and
  // reads no hooks itself, so this container resolves the decision and passes it
  // down. Since admin-acceso-completo-y-shell (D3) the Admin is the ONLY subject
  // who uploads by hand: the gate is the SUBJECT SHAPE, the same one the backend
  // applies to `POST .../sources` and `.../sources/upload`
  // (`require_admin_subject()`). It used to be `useCan("gestionar_fuentes_propias")`,
  // which the Admin never holds — so the button was out of the DOM for everyone who
  // could actually upload. UI half of that gate, not a new authorization boundary.
  const canCreateSource = useIsAdminSubject();

  // «Actualizar fuentes»: the `["sources"]` prefix and nothing else (see the
  // module docstring). In flight = any sources query fetching, the initial
  // load and a retry's invalidation refetch included.
  const queryClient = useQueryClient();
  const isRefreshing = useIsFetching({ queryKey: ["sources"] }) > 0;
  function handleRefresh() {
    void queryClient.invalidateQueries({ queryKey: ["sources"] });
  }

  // PR2b: los ids salen de `GET /collections` —el conjunto RESUELTO en
  // Postgres— y no de `claims.project_ids`, que se retiro con
  // `role_grants`. Es la misma fuente de la que ya salian los NOMBRES en
  // este mismo componente, asi que desaparece la posibilidad de que la
  // lista de ids y la de nombres discrepen.
  const collectionIds = (projects ?? []).map((project) => project.id);
  const collectionNames: Record<string, string> = {};
  for (const project of projects ?? []) {
    collectionNames[project.id] = project.name;
  }
  // `undefined` while the resolved set is still loading (the panel renders
  // nothing); otherwise the selection resolved against it, in its order. "all"
  // is symbolic, so a collection added to the set is included without re-choosing.
  const selectedCollections: CollectionRef[] | undefined = projects
    ? resolveSelectedCollectionIds(selection, collectionIds).map((id) => ({
        id,
        name: collectionNames[id] ?? id,
      }))
    : undefined;

  // Filters + sort in ONE piece of state with ONE setter (`lib/sourcesView.ts`
  // explains why). That is what makes the page-reset rule below a single line
  // that cannot be forgotten for a newly added control.
  const [view, setView] = useState<SourcesViewState>(DEFAULT_SOURCES_VIEW);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(DEFAULT_PAGE_SIZE);
  const [createModalOpen, setCreateModalOpen] = useState(false);

  function handleSelectionChange(next: SourcesCollectionSelection) {
    sourcesSelectionStore.getState().setSelection(next);
    setPage(1);
  }

  /**
   * EVERY view change — any column filter, the global search, and any sort —
   * resets the page to 1. A narrowed filter or a new order can leave the
   * current page past the end of the result, and the user lands on an empty
   * table. `SourcesTableSection`'s `clampPage` is the safety net that keeps the
   * render in range; this is the rule that keeps it CORRECT.
   */
  function handleViewChange(next: SourcesViewState) {
    setView(next);
    setPage(1);
  }

  function handlePageSizeChange(size: number) {
    setPageSize(size);
    setPage(1);
  }

  // `min-h-full`, not `min-h-screen`: this page has NO inner scroll container, so it
  // must be free to grow past the shell's `<main>` and let that single
  // `overflow-y-auto` be the only scroller — short content fits with no scrollbar, a
  // long table scrolls `main`. `min-h-screen` (`100vh`) exceeded `main`'s
  // `100vh - 70px` unconditionally, so `main` painted a scrollbar even when empty.
  // Guarded by `tests/unit/no-viewport-height-in-app-shell-pages.test.ts`.
  return (
    <main className="flex min-h-full flex-col gap-6 py-8">
      <div>
        <h1 className="text-2xl font-medium text-foreground">Gestión de fuentes</h1>
        <p className="text-base text-foreground">
          Consultá qué documentos están disponibles y agregá nuevos.
        </p>
      </div>

      <SourcesFilterBar
        searchValue={view.globalSearch}
        onSearchChange={(value) => handleViewChange({ ...view, globalSearch: value })}
        collectionIds={collectionIds}
        selection={selection}
        collectionNames={collectionNames}
        onSelectionChange={handleSelectionChange}
        onNewSourceClick={() => setCreateModalOpen(true)}
        canCreateSource={canCreateSource}
        onRefresh={handleRefresh}
        isRefreshing={isRefreshing}
      />

      {/* Without the resolved set there is nothing to request, and the panel's
          "Seleccioná una colección" prompt would lie: say what actually happened. */}
      {collectionsFailed ? (
        <p
          role="alert"
          className="rounded-lg border border-danger/30 bg-danger/5 px-4 py-8 text-center text-sm text-danger"
        >
          No se pudieron cargar las colecciones. Intentá de nuevo más tarde.
        </p>
      ) : (
        <SourcesPanel
          collections={selectedCollections}
          renderList={({ sources, onRequestDelete, onRequestRetry, retryingSourceIds }) => (
            <SourcesTableSection
              sources={sources}
              view={view}
              onViewChange={handleViewChange}
              page={page}
              pageSize={pageSize}
              onPageChange={setPage}
              onPageSizeChange={handlePageSizeChange}
              onRequestDelete={onRequestDelete}
              onRequestRetry={onRequestRetry}
              retryingSourceIds={retryingSourceIds}
            />
          )}
        />
      )}

      <NewAreaSourceModal open={createModalOpen} onOpenChange={setCreateModalOpen} />
    </main>
  );
}
