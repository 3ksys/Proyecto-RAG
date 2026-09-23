/**
 * TablePagination.tsx — Pure presentation molecule.
 *
 * Figma migration ledger C.1 ("Gestion de fuentes - page"). Mirrors the
 * Figma "Paginador" component (node 1115:19159): a "Rows por pagina" (rendered as "Filas por página") size
 * select, the "N - M de TOTAL" readout, and 4 icon buttons — first/prev/
 * next/last — verified against the design context (at page 1, the first two
 * icons carry `opacity-38`/no handler; the last two do not).
 *
 * All pagination happens CLIENT-SIDE (see lib/pagination.ts's module
 * docstring for why: `GET /collections/{collection_id}/sources` has no
 * `limit`/`offset`) — this component is a pure controlled input over
 * `page`/`pageSize`, owning no state itself.
 *
 * PURE: no hooks, no store reads, no HTTP calls.
 *
 * `opacity-38` (the Figma-generated class's literal disabled-state opacity)
 * is NOT a valid Tailwind class in this repo — `tailwind.config.ts` does not
 * extend the opacity scale, and the default scale has no `38` step, so it
 * would silently compile to a no-op (no CSS emitted at all). Uses
 * `opacity-40` instead: the nearest real scale step, and consistent with
 * this exact codebase's OWN established disabled-state convention
 * (`disabled:opacity-60` in `CreateSourceForm.tsx`/`CreateSourceModal.tsx`).
 */

import { ChevronsLeft, ChevronLeft, ChevronRight, ChevronsRight } from "lucide-react";
import { PAGE_SIZE_OPTIONS, paginationRangeLabel } from "@/lib/pagination";

export interface TablePaginationProps {
  /** Current page, 1-indexed, already clamped into `[1, pageCount]` by the caller. */
  page: number;
  pageCount: number;
  pageSize: number;
  /** Total items AFTER any filtering — the readout's "de TOTAL" is the filtered total. */
  totalItems: number;
  onPageChange: (page: number) => void;
  onPageSizeChange: (pageSize: number) => void;
}

export function TablePagination({
  page,
  pageCount,
  pageSize,
  totalItems,
  onPageChange,
  onPageSizeChange,
}: TablePaginationProps) {
  const isFirstPage = page <= 1;
  const isLastPage = page >= pageCount;

  return (
    <div className="flex items-center justify-end gap-9 py-2">
      <div className="flex items-center gap-[15px]">
        <label htmlFor="table-pagination-page-size" className="text-sm text-foreground">
          Filas por página
        </label>
        <select
          id="table-pagination-page-size"
          value={pageSize}
          onChange={(e) => onPageSizeChange(Number(e.target.value))}
          className="rounded-md border border-input bg-background px-2 py-1 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
        >
          {PAGE_SIZE_OPTIONS.map((size) => (
            <option key={size} value={size}>
              {size}
            </option>
          ))}
        </select>
      </div>

      <p className="whitespace-nowrap text-sm text-foreground">
        {paginationRangeLabel(totalItems, page, pageSize)}
      </p>

      <div className="flex items-center">
        <button
          type="button"
          aria-label="Primera página"
          disabled={isFirstPage}
          onClick={() => onPageChange(1)}
          className="flex size-12 items-center justify-center text-foreground disabled:cursor-not-allowed disabled:opacity-40 hover:enabled:bg-muted/50 focus:outline-none focus:ring-2 focus:ring-ring"
        >
          <ChevronsLeft className="size-6" aria-hidden="true" />
        </button>
        <button
          type="button"
          aria-label="Página anterior"
          disabled={isFirstPage}
          onClick={() => onPageChange(page - 1)}
          className="flex size-12 items-center justify-center text-foreground disabled:cursor-not-allowed disabled:opacity-40 hover:enabled:bg-muted/50 focus:outline-none focus:ring-2 focus:ring-ring"
        >
          <ChevronLeft className="size-6" aria-hidden="true" />
        </button>
        <button
          type="button"
          aria-label="Página siguiente"
          disabled={isLastPage}
          onClick={() => onPageChange(page + 1)}
          className="flex size-12 items-center justify-center text-foreground disabled:cursor-not-allowed disabled:opacity-40 hover:enabled:bg-muted/50 focus:outline-none focus:ring-2 focus:ring-ring"
        >
          <ChevronRight className="size-6" aria-hidden="true" />
        </button>
        <button
          type="button"
          aria-label="Última página"
          disabled={isLastPage}
          onClick={() => onPageChange(pageCount)}
          className="flex size-12 items-center justify-center text-foreground disabled:cursor-not-allowed disabled:opacity-40 hover:enabled:bg-muted/50 focus:outline-none focus:ring-2 focus:ring-ring"
        >
          <ChevronsRight className="size-6" aria-hidden="true" />
        </button>
      </div>
    </div>
  );
}
