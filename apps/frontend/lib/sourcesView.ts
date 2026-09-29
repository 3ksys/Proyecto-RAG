/**
 * sourcesView.ts — the sources table's view state: every column filter plus
 * the active sort, as ONE object with ONE transition function.
 *
 * WHY ONE OBJECT: `SourcesTableSection` already carries seven props. Adding a
 * prop and a setter per filter and per sort field would take it past twelve,
 * and props that must stay consistent with each other are exactly the ones
 * that drift. Grouping them means the page has a single `onViewChange`, which
 * is also what makes "reset the page to 1 on EVERY view change" one line
 * instead of six that someone eventually forgets to extend.
 *
 * Pagination props (`page`/`pageSize`/`onPageChange`/`onPageSizeChange`) stay
 * separate and unchanged: they are owned by `TablePagination`'s own contract,
 * not by the filter/sort surface.
 *
 * Spec requirements: orden-de-columna-solo-donde-ordenar-significa-algo,
 * orden-de-operaciones-filtrar-ordenar-paginar
 */

import type { SourceColumnFilters } from "@/lib/sourcesFilter";
import type { SourceSortKey, SortDirection } from "@/lib/sourcesSort";

/**
 * The columns that expose a sort control — exactly the six that carry
 * orderable data. Each exclusion is a decision, not an omission:
 *
 *   Sincronización — it has a backing field now (`sync_status`), but no
 *                    requirement asks to order sources by sync state, so a
 *                    control would be invented behaviour. Scope, not a lack
 *                    of data.
 *   Acciones       — not data.
 *
 * `collection` joined with selector-multiple-de-colecciones: `/sources` now
 * unions several collections, so the "Colección" column stopped holding the
 * same value in every row.
 */
export const SORTABLE_SOURCE_COLUMNS: readonly SourceSortKey[] = [
  "name",
  "format_label",
  "collection",
  "chunk_count",
  "type",
  "status",
];

export interface SourcesViewState extends SourceColumnFilters {
  /** `null` = unsorted; the table renders the fetch order. */
  sortKey: SourceSortKey | null;
  sortDirection: SortDirection;
}

export const DEFAULT_SOURCES_VIEW: SourcesViewState = {
  globalSearch: "",
  name: "",
  format: "all",
  type: "all",
  status: "all",
  sortKey: null,
  sortDirection: "asc",
};

/**
 * The sort control's click transition: a THREE-state cycle
 * (asc -> desc -> unsorted), on the SAME column.
 *
 * The third state is not a neutral extra press: unsorted is the FETCH ORDER,
 * and `GET /collections/{collection_id}/sources` returns `ORDER BY s.created_at DESC`
 * (`api/routers/sources.py`, `_LIST_SOURCES_SQL`) — newest source first, which
 * is the view someone who just uploaded a document wants. `SourceSummary`
 * carries no `created_at` (`types/api.ts`), so the client CANNOT reconstruct
 * that order by sorting; the only way back is to stop sorting. A two-state
 * cycle made the order the page opens on unreachable after the first click,
 * recoverable only by reloading.
 *
 * The readability objection against a third state does not survive contact with
 * what the state means. It assumed "unsorted" was a per-column state, so a
 * column showing `aria-sort="none"` would be ambiguous with "sortable but
 * inactive". It is not per-column: it is table-level, and when it is active NO
 * column is sorted — so every header reading "inactive" is precisely accurate,
 * not ambiguous. `sortDirection` is reset to `asc` along with it, so a later
 * click on any column starts from a known state instead of inheriting a
 * direction from the column the user left.
 *
 * Returns a new object: React state comparison depends on the reference
 * changing, and every filter in the view is preserved untouched.
 */
export function toggleSourcesSort(
  view: SourcesViewState,
  sortKey: SourceSortKey
): SourcesViewState {
  if (view.sortKey === sortKey) {
    if (view.sortDirection === "asc") {
      return { ...view, sortDirection: "desc" };
    }
    // Third press: back to the fetch order (created_at DESC). Direction resets
    // with it so the next column starts from `asc`, never from a stale `desc`.
    return { ...view, sortKey: null, sortDirection: "asc" };
  }
  return { ...view, sortKey, sortDirection: "asc" };
}
