/**
 * sourcesSort.ts — pure client-side sorting for the "Gestión de fuentes"
 * table.
 *
 * WHY THIS IS ALLOWED TO BE CLIENT-SIDE, and why that is the only reason it is
 * correct: `useSources(collectionId)` (`lib/api/useSources.ts`) fetches EVERY
 * source of the project in ONE request, and `list_sources`
 * (`apps/backend/src/mobeats_kb/api/routers/sources.py:394`) accepts only
 * `collection_id` — no pagination, no ordering, no filtering. The comparator here
 * therefore sees the complete dataset, so a sort header can never claim an
 * order over rows it never received.
 *
 * SCALING BOUNDARY, recorded deliberately and NOT built for: if a project ever
 * reaches thousands of sources, pagination has to move server-side, and
 * sorting and filtering MUST move with it in the same change. Sorting in the
 * browser while paginating on the server would order only the visible page
 * under a header that promises the whole set. Nothing in this file anticipates
 * that world — building for a volume no project has would be speculation.
 *
 * Labels are INJECTED (`SourceLabelResolvers`) rather than imported: no file
 * under `lib/` imports from `components/` anywhere in this repo, and the two
 * label maps this table needs are already single sources of truth inside
 * components (`SOURCE_TYPE_LABELS` in `SourceTypeSelector.tsx`,
 * `getStatusConfig` in `SourceList.tsx`). A third copy is exactly what this
 * repo has repeatedly refused to add.
 *
 * Spec requirements: comparador-de-orden-locale-estable-y-nulls-last,
 * orden-y-filtro-son-cliente-sobre-el-dataset-completo
 */

import type { SourceSummary, SourceStatus, SourceType } from "@/types/api";

/**
 * The ONE collator every comparison in this table goes through — sorting and
 * the derived filter-option lists alike, so a dropdown never disagrees with
 * the column it filters.
 *
 * `es`, never `<`: this dataset contains "Especificação", "Requisição" and
 * accented Spanish. By code point `"Á"` is U+00C1 and `"Z"` is U+005A, so a
 * naive comparison sorts every accented name AFTER "z" — visibly wrong in the
 * one column a reader scans first.
 *
 * `numeric: true` so "Documento 2" precedes "Documento 10" instead of
 * following it; these are file names, and digit-string ordering reads as a
 * bug to anyone looking at the list.
 */
export const SOURCES_COLLATOR = new Intl.Collator("es", { numeric: true });

/**
 * The visible labels for the two enum-backed columns, supplied by the caller.
 * `Tipo` and `Estado` sort by what the user SEES, not by the raw enum: the two
 * orders genuinely differ (`completed, failed, pending_transcription,
 * processing, queued` vs `Completado, En cola, Fallido, Procesando,
 * Transcripción pendiente`), so sorting by the enum would produce an order the
 * screen contradicts.
 */
export interface SourceLabelResolvers {
  typeLabel: (type: SourceType) => string;
  statusLabel: (status: SourceStatus) => string;
}

/**
 * The columns a sort can be keyed on. `Sincronización` and `Acciones` are
 * absent by design — see `SORTABLE_SOURCE_COLUMNS` in `lib/sourcesView.ts` for
 * the per-column reason.
 */
export type SourceSortKey =
  | "name"
  | "format_label"
  | "collection"
  | "chunk_count"
  | "type"
  | "status";

/**
 * What these functions can sort: a `SourceSummary`, optionally carrying the
 * client-side collection label of `lib/collectionSources.ts`. Generic over it
 * (`T extends SortableSource`) so the caller gets its OWN row type back — the
 * table needs the label again to render and to delete.
 */
export type SortableSource = SourceSummary & { collection_name?: string };

export type SortDirection = "asc" | "desc";

/**
 * Nulls-last, in BOTH directions.
 *
 * `format_label` is the only nullable sort key: a connector-ingested source
 * (google_drive/openproject/transcript/video) has no `content_type` at all and
 * renders "Sin formato". Returning the nullness verdict from here — BEFORE the
 * direction sign is applied by the caller — is what keeps those rows at the
 * bottom when the column is reversed, instead of letting `desc` drag them to
 * the top. Nulls-last is a chosen convention, not an accident of the
 * comparator, and it is asserted in both directions.
 */
function compareNullness(a: SortableSource, b: SortableSource, sortKey: SourceSortKey): number {
  if (sortKey !== "format_label") return 0;

  // `== null` covers an explicit `null` and an omitted key identically — both
  // render the same "Sin formato" cell.
  const aMissing = a.format_label == null;
  const bMissing = b.format_label == null;
  if (aMissing === bMissing) return 0;
  return aMissing ? 1 : -1;
}

/** Compares two rows on the sort key alone, ascending. Never sees a null. */
function comparePrimary(
  a: SortableSource,
  b: SortableSource,
  sortKey: SourceSortKey,
  labels: SourceLabelResolvers
): number {
  switch (sortKey) {
    case "name":
      return SOURCES_COLLATOR.compare(a.name, b.name);
    case "format_label":
      // Both non-null here: `compareNullness` already resolved every pair
      // where either side is missing.
      return SOURCES_COLLATOR.compare(a.format_label ?? "", b.format_label ?? "");
    case "collection":
      // The VISIBLE collection name, through the same collator as every other
      // text column. Never null in the table: every row of the union carries
      // the collection whose response brought it (`lib/collectionSources.ts`).
      return SOURCES_COLLATOR.compare(a.collection_name ?? "", b.collection_name ?? "");
    case "chunk_count":
      // Numeric subtraction, not a string compare: lexicographically, 10 < 2.
      return a.chunk_count - b.chunk_count;
    case "type":
      return SOURCES_COLLATOR.compare(labels.typeLabel(a.type), labels.typeLabel(b.type));
    case "status":
      return SOURCES_COLLATOR.compare(
        labels.statusLabel(a.status),
        labels.statusLabel(b.status)
      );
  }
}

/**
 * Returns a NEW array of `sources` ordered by `sortKey`.
 *
 * Total: an empty list, a `null` sort key, and a null `format_label` all
 * return normally. Pure: the caller's array is never sorted in place — React
 * state elsewhere holds that exact reference.
 *
 * STABLE: the secondary key is `name`, ALWAYS ascending, for every column and
 * both directions. With many sources sharing a format or a status, ties are
 * the norm rather than an edge case, and without a deterministic tie-break the
 * rows jitter between renders. The tie-break is deliberately NOT inverted
 * along with the primary key — "descending by format" must not silently also
 * reverse the names inside each format group.
 */
export function sortSources<T extends SortableSource>(
  sources: T[],
  sortKey: SourceSortKey | null,
  direction: SortDirection,
  labels: SourceLabelResolvers
): T[] {
  const rows = [...sources];
  if (sortKey === null) return rows;

  const sign = direction === "desc" ? -1 : 1;

  return rows.sort((a, b) => {
    const nullness = compareNullness(a, b, sortKey);
    if (nullness !== 0) return nullness;

    const primary = comparePrimary(a, b, sortKey, labels) * sign;
    if (primary !== 0) return primary;

    return SOURCES_COLLATOR.compare(a.name, b.name);
  });
}
