/**
 * pagination.ts — pure client-side pagination helpers.
 *
 * Figma migration ledger C.1 ("Gestion de fuentes - page",
 * openspec/metrics/figma-migration-ledger.json batch C). `GET
 * /collections/{collection_id}/sources` has no `limit`/`offset` — verified against
 * `apps/backend/.../api/routers/sources.py` (exactly 5 routes: create,
 * upload, list, formats, delete; none paginated) — so the Figma table's
 * pagination happens entirely CLIENT-SIDE over the real, already-fetched
 * list. Every function here is pure and total: no input (including an empty
 * array, a zero/negative page size, or a page far past the end) throws or
 * returns `undefined`.
 */

/** Default page size — matches the Figma mock's own "Rows por pagina" value. */
export const DEFAULT_PAGE_SIZE = 4;

/** Ascending page-size choices offered by the "Rows por pagina" control. */
export const PAGE_SIZE_OPTIONS = [4, 10, 25, 50] as const;

/**
 * Total number of pages for `totalItems` at `pageSize` per page.
 *
 * A non-positive `pageSize` yields 0 pages (nothing can ever be shown at that
 * size). Otherwise always >= 1, even for zero items — an empty table is
 * "page 1 of 1", never "page 1 of 0" (there is still one, empty, page to
 * render).
 */
export function getPageCount(totalItems: number, pageSize: number): number {
  if (pageSize <= 0) return 0;
  return Math.max(1, Math.ceil(totalItems / pageSize));
}

/** Clamps `page` into `[1, pageCount]`. Falls back to 1 when `pageCount` is 0. */
export function clampPage(page: number, pageCount: number): number {
  if (pageCount <= 0) return 1;
  return Math.min(Math.max(page, 1), pageCount);
}

/**
 * Returns the slice of `items` for `page` (1-indexed) at `pageSize`.
 *
 * The last, partial page returns exactly its remaining items — neither
 * dropping nor duplicating the boundary item is the exact failure mode the
 * required mutation test (see `pagination.test.ts`) targets.
 */
export function paginate<T>(items: T[], page: number, pageSize: number): T[] {
  if (pageSize <= 0) return [];
  const start = (page - 1) * pageSize;
  return items.slice(start, start + pageSize);
}

/**
 * The "N - M de TOTAL" readout (Figma: "1 - 4 de 100"). `end` is the REAL
 * last index shown, never a rounded-up `page * pageSize` — a partial last
 * page must read e.g. "9 - 10 de 10", not "9 - 12 de 10".
 */
export function paginationRangeLabel(
  totalItems: number,
  page: number,
  pageSize: number
): string {
  if (totalItems === 0) return "0 - 0 de 0";
  const start = (page - 1) * pageSize + 1;
  const end = Math.min(page * pageSize, totalItems);
  return `${start} - ${end} de ${totalItems}`;
}
