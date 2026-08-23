/**
 * SourcesTableSection.tsx — Pure presentation molecule.
 *
 * Figma migration ledger C.1 ("Gestion de fuentes - page"). The glue between
 * "the whole project's fetched sources" (what `SourcesPanel` provides) and
 * "the current page of filtered rows" a real `<table>` renders: applies
 * `filterSourcesBySearchAndStatus` (lib/sourcesFilter.ts) then
 * `paginate`/`getPageCount`/`clampPage` (lib/pagination.ts) to the RAW
 * `sources` prop, and renders `SourcesTable` + `TablePagination` for the
 * result.
 *
 * `clampPage` matters here specifically: narrowing a filter can shrink the
 * total below the caller's current `page` (e.g. page 3 of an unfiltered
 * list becomes page 1 once a filter leaves only 2 rows) — this component
 * clamps so the table never renders a page number that no longer exists,
 * without needing the caller to reset `page` itself on every filter change.
 *
 * PURE: no hooks, no store reads, no HTTP calls — all filtering/pagination
 * inputs are plain props.
 */

import { filterSourcesBySearchAndStatus } from "@/lib/sourcesFilter";
import { getPageCount, clampPage, paginate } from "@/lib/pagination";
import { SourcesTable } from "@/components/molecules/SourcesTable";
import { TablePagination } from "@/components/molecules/TablePagination";
import type { SourceSummary, SourceStatus } from "@/types/api";

export interface SourcesTableSectionProps {
  /** RAW, unfiltered/unpaginated — the full per-project list `SourcesPanel` fetched. */
  sources: SourceSummary[];
  projectName: string;
  searchTerm: string;
  statusFilter: SourceStatus | "all";
  page: number;
  pageSize: number;
  onPageChange: (page: number) => void;
  onPageSizeChange: (pageSize: number) => void;
  onRequestDelete?: (sourceId: string) => void;
}

export function SourcesTableSection({
  sources,
  projectName,
  searchTerm,
  statusFilter,
  page,
  pageSize,
  onPageChange,
  onPageSizeChange,
  onRequestDelete,
}: SourcesTableSectionProps) {
  const filtered = filterSourcesBySearchAndStatus(sources, searchTerm, statusFilter);
  const pageCount = getPageCount(filtered.length, pageSize);
  const currentPage = clampPage(page, pageCount);
  const pageItems = paginate(filtered, currentPage, pageSize);

  return (
    <div className="flex flex-col gap-4">
      <SourcesTable
        sources={pageItems}
        projectName={projectName}
        onRequestDelete={onRequestDelete}
      />
      <TablePagination
        page={currentPage}
        pageCount={pageCount}
        pageSize={pageSize}
        totalItems={filtered.length}
        onPageChange={onPageChange}
        onPageSizeChange={onPageSizeChange}
      />
    </div>
  );
}
