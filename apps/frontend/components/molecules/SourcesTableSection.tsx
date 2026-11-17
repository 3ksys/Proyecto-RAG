/**
 * SourcesTableSection.tsx — Pure presentation molecule.
 *
 * Figma migration ledger C.1 ("Gestion de fuentes - page"). The glue between
 * "the whole project's fetched sources" (what `SourcesPanel` provides) and
 * "the current page of filtered, sorted rows" a real `<table>` renders.
 *
 * ORDER OF OPERATIONS — filter, then sort, then paginate. Exactly that order,
 * and it is the single most important line in this file. Paginating first
 * would sort only the visible page while the header claims the whole set is
 * ordered: a UI that lies without ever failing. Sorting before filtering would
 * merely waste work on rows about to be dropped; sorting after paginating
 * would be wrong. `tests/unit/components/SourcesTableSection.test.tsx` pins it
 * with a case whose second page differs depending on the direction — the only
 * shape of test that can tell the two implementations apart.
 *
 * Filter OPTIONS are derived from the RAW `sources` prop, never from
 * `filtered`. Deriving from the filtered set makes options vanish as the user
 * narrows, which reads as data loss instead of as a filter.
 *
 * ONE exception, the ACTIVE status value (reintentar-fuentes-fallidas): with the
 * Estado filter on «Fallido», retrying the last failed row brings it back
 * `queued`, so "failed" leaves the raw rows and would leave the options too. The
 * `<select>` would then show «Todos» while the table still filters by «Fallido»
 * and shows no rows — a control that lies about the filter in force. The spec
 * says the filter stays on «Fallido» (`reintento-desde-el-panel-refresca-por-invalidacion`),
 * so the active value is kept as an option (`withActiveStatusOption`).
 *
 * `clampPage` matters here specifically: narrowing a filter can shrink the
 * total below the caller's current `page` (e.g. page 3 of an unfiltered list
 * becomes page 1 once a filter leaves only 2 rows) — this component clamps so
 * the table never renders a page number that no longer exists. That is a
 * SAFETY NET, not the mechanism: the page also resets to 1 on every view
 * change, which is what keeps the pagination readout honest rather than merely
 * in-range.
 *
 * PURE: no hooks, no store reads, no HTTP calls — all filtering, sorting and
 * pagination inputs are plain props.
 *
 * Spec requirement: orden-de-operaciones-filtrar-ordenar-paginar
 */

import { SOURCE_TYPE_LABELS } from "@/components/atoms/SourceTypeSelector";
import { getStatusConfig } from "@/components/molecules/SourceList";
import { SourcesTable } from "@/components/molecules/SourcesTable";
import { TablePagination } from "@/components/molecules/TablePagination";
import {
  filterSources,
  deriveSourceFilterOptions,
  type SourceFilterOptions,
} from "@/lib/sourcesFilter";
import { sortSources, type SourceLabelResolvers } from "@/lib/sourcesSort";
import { getPageCount, clampPage, paginate } from "@/lib/pagination";
import type { SourcesViewState } from "@/lib/sourcesView";
import type { CollectionSourceSummary } from "@/lib/collectionSources";

/**
 * The visible labels the pure `lib/` functions need, wired here from the two
 * existing single sources of truth. Assembled in the COMPONENT layer on
 * purpose: no file under `lib/` imports from `components/` anywhere in this
 * repo, and duplicating either map into `lib/` would be the third copy of a
 * table this project has repeatedly refused to duplicate.
 */
const SOURCE_LABELS: SourceLabelResolvers = {
  typeLabel: (type) => SOURCE_TYPE_LABELS[type],
  statusLabel: (status) => getStatusConfig(status).label,
};

export interface SourcesTableSectionProps {
  /**
   * RAW, unfiltered/unsorted/unpaginated — the full union of the selected
   * collections that `SourcesPanel` fetched, each row labelled with its collection.
   */
  sources: CollectionSourceSummary[];
  /** Filters + sort in one object; see `lib/sourcesView.ts` for why it is not one prop each. */
  view: SourcesViewState;
  onViewChange: (next: SourcesViewState) => void;
  page: number;
  pageSize: number;
  onPageChange: (page: number) => void;
  onPageSizeChange: (pageSize: number) => void;
  onRequestDelete?: (sourceId: string) => void;
  /** reintentar-fuentes-fallidas — passed through to `SourcesTable` untouched. */
  onRequestRetry?: (sourceId: string) => void;
  retryingSourceIds?: ReadonlySet<string>;
}

/** Keeps the status filter in force selectable even when no raw row has it any more. */
function withActiveStatusOption(
  options: SourceFilterOptions,
  status: SourcesViewState["status"]
): SourceFilterOptions {
  if (status === "all" || options.statuses.some((option) => option.value === status)) {
    return options;
  }
  return {
    ...options,
    statuses: [...options.statuses, { value: status, label: SOURCE_LABELS.statusLabel(status) }],
  };
}

export function SourcesTableSection({
  sources,
  view,
  onViewChange,
  page,
  pageSize,
  onPageChange,
  onPageSizeChange,
  onRequestDelete,
  onRequestRetry,
  retryingSourceIds,
}: SourcesTableSectionProps) {
  // 1. filter -> 2. sort -> 3. paginate. Do not reorder; see module docstring.
  const filtered = filterSources(sources, view, SOURCE_LABELS);
  const sorted = sortSources(filtered, view.sortKey, view.sortDirection, SOURCE_LABELS);
  const pageCount = getPageCount(sorted.length, pageSize);
  const currentPage = clampPage(page, pageCount);
  const pageItems = paginate(sorted, currentPage, pageSize);

  // Derived from `sources`, NOT from `filtered` — see module docstring.
  const filterOptions = withActiveStatusOption(
    deriveSourceFilterOptions(sources, SOURCE_LABELS),
    view.status
  );

  return (
    <div className="flex flex-col gap-4">
      <SourcesTable
        sources={pageItems}
        view={view}
        onViewChange={onViewChange}
        filterOptions={filterOptions}
        onRequestDelete={onRequestDelete}
        onRequestRetry={onRequestRetry}
        retryingSourceIds={retryingSourceIds}
      />
      <TablePagination
        page={currentPage}
        pageCount={pageCount}
        pageSize={pageSize}
        totalItems={sorted.length}
        onPageChange={onPageChange}
        onPageSizeChange={onPageSizeChange}
      />
    </div>
  );
}
