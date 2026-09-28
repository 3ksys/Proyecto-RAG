/**
 * sourcesFilter.ts — pure client-side filtering for the "Gestión de fuentes"
 * table.
 *
 * `GET /collections/{collection_id}/sources` takes no query params beyond the
 * project id in the path (verified against `sources.py:394`) — there is no
 * server-side search or filter to call, and `useSources` fetches the whole
 * per-project list in one request. Every filter here therefore runs in memory
 * over the complete dataset. See `lib/sourcesSort.ts` for the scaling boundary
 * that assumption creates.
 *
 * The "Proyecto" dropdown in `SourcesFilterBar` is NOT handled here: it
 * switches the ACTIVE project (a real `project_id` change that refetches a
 * whole new list), not a filter over the current one.
 *
 * REPLACES `filterSourcesBySearchAndStatus` (a name search plus a status
 * filter). Retired deliberately, not renamed: no live spec named it
 * normatively (`grep -rn sourcesFilter openspec/` finds nothing), so removing
 * it leaves no dangling MUST. Two behaviours changed with it:
 *
 *   1. The toolbar search is GLOBAL — name plus the format, type and status
 *      LABELS. Name-only would have made it an exact duplicate of the new
 *      "Documento" column filter.
 *   2. Per-column filters arrived, and the status filter MOVED out of the
 *      toolbar into the "Estado" column. Two controls over one field is two
 *      sources of truth for one piece of state.
 *
 * Spec requirements: filtro-por-columna-conjuntos-cerrados-con-dropdown,
 * un-solo-control-por-campo-filtrado
 */

import { SOURCES_COLLATOR, type SourceLabelResolvers } from "@/lib/sourcesSort";
import type { SourceSummary, SourceStatus, SourceType } from "@/types/api";

/**
 * The "Formato" dropdown's own option for rows with no `format_label`.
 *
 * "No format" is a real, filterable value — every connector-ingested source
 * has no `content_type` at all — not an absence of one, so it gets an explicit
 * option rather than being reachable only by scrolling. A sentinel string is
 * needed because a `<select>` option value is always a string and `""` already
 * means "the empty selection" to the DOM.
 */
export const FORMAT_FILTER_NONE = "__none__";

/** The copy for a source with no recorded format — shared with the row's own cell. */
export const NO_FORMAT_LABEL = "Sin formato";

/**
 * Every filter the table applies, in one object.
 *
 * `globalSearch` is the toolbar's box (all text columns); `name` is the
 * "Documento" column's own free-text filter. They are deliberately separate:
 * one is a broad sweep, the other narrows a single column, and collapsing them
 * would make the column filter useless.
 */
export interface SourceColumnFilters {
  globalSearch: string;
  /** "Documento" — free text; the only genuinely open-ended column. */
  name: string;
  /** "Formato" — `"all"`, an exact `format_label`, or `FORMAT_FILTER_NONE`. */
  format: string;
  /** "Tipo" — `"all"` or an exact `SourceType`. */
  type: SourceType | "all";
  /** "Estado" — `"all"` or an exact `SourceStatus`. */
  status: SourceStatus | "all";
}

/**
 * True when the search term matches WITHIN one of the row's text columns.
 *
 * Per-field, deliberately NOT a single concatenated haystack: joining the
 * fields would let a term straddle a boundary — "anual pdf" matching a row
 * named "Reporte Anual" whose format is "PDF Document" — which is a match the
 * user cannot see anywhere on screen and cannot reproduce by reading the row.
 * Every match this function reports is visible in exactly one cell.
 *
 * A null `format_label` contributes nothing — deliberately. The cell renders
 * the placeholder "Sin formato", but letting a search match that string would
 * let a query succeed on text the backend never sent, and the "Formato"
 * dropdown's own `FORMAT_FILTER_NONE` option already covers that need exactly.
 *
 * The raw enum values (`google_drive`, `completed`, ...) are never searched
 * either: they appear nowhere on screen, so matching them would make a query
 * succeed against something the user cannot see.
 */
function matchesGlobalSearch(
  source: SourceSummary,
  needle: string,
  labels: SourceLabelResolvers
): boolean {
  const fields = [
    source.name,
    source.format_label ?? "",
    labels.typeLabel(source.type),
    labels.statusLabel(source.status),
  ];
  return fields.some((field) => field.toLowerCase().includes(needle));
}

/**
 * Filters `sources` by every active filter, combined with AND.
 *
 * Total and pure: an empty list, a null `format_label` and an all-empty filter
 * set all return normally, and the input array is never mutated.
 */
export function filterSources<T extends SourceSummary>(
  sources: T[],
  filters: SourceColumnFilters,
  labels: SourceLabelResolvers
): T[] {
  const search = filters.globalSearch.trim().toLowerCase();
  const nameNeedle = filters.name.trim().toLowerCase();

  return sources.filter((source) => {
    if (search !== "" && !matchesGlobalSearch(source, search, labels)) return false;
    if (nameNeedle !== "" && !source.name.toLowerCase().includes(nameNeedle)) return false;

    if (filters.format !== "all") {
      if (filters.format === FORMAT_FILTER_NONE) {
        if (source.format_label != null) return false;
      } else if (source.format_label !== filters.format) {
        return false;
      }
    }

    if (filters.type !== "all" && source.type !== filters.type) return false;
    if (filters.status !== "all" && source.status !== filters.status) return false;

    return true;
  });
}

export interface SourceFilterOption<TValue extends string> {
  value: TValue;
  label: string;
}

export interface SourceFilterOptions {
  formats: SourceFilterOption<string>[];
  types: SourceFilterOption<SourceType>[];
  statuses: SourceFilterOption<SourceStatus>[];
}

/**
 * Derives each closed-set dropdown's options from the rows themselves.
 *
 * The caller MUST pass the UNFILTERED row set. Deriving from the currently
 * filtered set makes options disappear as the user narrows, which reads as
 * data loss rather than as a filter.
 *
 * Deriving from the loaded rows — rather than calling
 * `GET /collections/{id}/sources/formats` — is what makes every option
 * guaranteed non-empty: this function structurally cannot offer a value that
 * matches zero rows, while the endpoint enumerates every format the backend
 * supports, most of which a given project has never ingested.
 *
 * Ordered with the same collator the columns sort by, so a dropdown never
 * disagrees with the column it filters. The `FORMAT_FILTER_NONE` option goes
 * LAST, mirroring the nulls-last sort convention.
 */
export function deriveSourceFilterOptions(
  sources: SourceSummary[],
  labels: SourceLabelResolvers
): SourceFilterOptions {
  const formatLabels = new Set<string>();
  const types = new Set<SourceType>();
  const statuses = new Set<SourceStatus>();
  let hasMissingFormat = false;

  for (const source of sources) {
    if (source.format_label == null) hasMissingFormat = true;
    else formatLabels.add(source.format_label);
    types.add(source.type);
    statuses.add(source.status);
  }

  // `Array.from`, not spread: this tsconfig sets no `target`/`downlevelIteration`,
  // so iterating a Set with `[...set]` is a TS2802 error here (the same
  // constraint `token-contrast.test.ts` documents for its own regex loop).
  const formats: SourceFilterOption<string>[] = Array.from(formatLabels)
    .sort((a, b) => SOURCES_COLLATOR.compare(a, b))
    .map((label) => ({ value: label, label }));
  if (hasMissingFormat) {
    formats.push({ value: FORMAT_FILTER_NONE, label: NO_FORMAT_LABEL });
  }

  return {
    formats,
    types: Array.from(types)
      .map((type) => ({ value: type, label: labels.typeLabel(type) }))
      .sort((a, b) => SOURCES_COLLATOR.compare(a.label, b.label)),
    statuses: Array.from(statuses)
      .map((status) => ({ value: status, label: labels.statusLabel(status) }))
      .sort((a, b) => SOURCES_COLLATOR.compare(a.label, b.label)),
  };
}
