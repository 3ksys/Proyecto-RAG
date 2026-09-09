/**
 * sourcesFilter.test.ts — Strict TDD (RED first).
 *
 * Pure client-side filtering for the "Gestión de fuentes" table. `GET
 * /collections/{collection_id}/sources` accepts no query params beyond the path's
 * `collection_id` (verified against `sources.py:394`), so every filter here runs
 * over the already-fetched list in memory.
 *
 * REPLACES `filterSourcesBySearchAndStatus` (a name search plus one status
 * filter). Two things changed and both are behavioural, not cosmetic:
 *
 *   1. The toolbar search became GLOBAL — name plus the format, type and status
 *      LABELS. It used to search `name` only, which would have made it an exact
 *      duplicate of the new "Documento" column filter.
 *   2. Per-column filters arrived, and the "Estado" filter MOVED out of the
 *      toolbar into its own column. Two controls filtering one field is two
 *      sources of truth for one piece of state.
 *
 * Verified before replacing the old export: no live spec names
 * `filterSourcesBySearchAndStatus` normatively (`grep -rn sourcesFilter
 * openspec/` finds nothing), so retiring it leaves no dangling MUST.
 *
 * Spec requirements: filtro-por-columna-conjuntos-cerrados-con-dropdown,
 * un-solo-control-por-campo-filtrado
 */

import { describe, it, expect } from "vitest";
import {
  filterSources,
  deriveSourceFilterOptions,
  FORMAT_FILTER_NONE,
  type SourceColumnFilters,
} from "@/lib/sourcesFilter";
import { SOURCE_TYPE_LABELS } from "@/components/atoms/SourceTypeSelector";
import { getStatusConfig } from "@/components/molecules/SourceList";
import type { SourceSummary } from "@/types/api";

const LABELS = {
  typeLabel: (type: SourceSummary["type"]) => SOURCE_TYPE_LABELS[type],
  statusLabel: (status: SourceSummary["status"]) => getStatusConfig(status).label,
};

const NO_FILTERS: SourceColumnFilters = {
  globalSearch: "",
  name: "",
  format: "all",
  type: "all",
  status: "all",
};

function buildSource(overrides: Partial<SourceSummary> = {}): SourceSummary {
  return {
    id: "src-1",
    name: "Propuesta Comercial",
    type: "manual",
    status: "completed",
    chunk_count: 8,
    ...overrides,
  };
}

function filters(overrides: Partial<SourceColumnFilters> = {}): SourceColumnFilters {
  return { ...NO_FILTERS, ...overrides };
}

function names(sources: SourceSummary[]): string[] {
  return sources.map((source) => source.name);
}

describe("filterSources — no filters", () => {
  it("test_filter_returns_every_source_when_no_filter_is_active", () => {
    const sources = [buildSource({ id: "1" }), buildSource({ id: "2", name: "Otro doc" })];
    expect(filterSources(sources, NO_FILTERS, LABELS)).toEqual(sources);
  });

  it("test_filter_returns_an_empty_array_for_an_empty_input_list", () => {
    expect(filterSources([], filters({ globalSearch: "algo" }), LABELS)).toEqual([]);
  });

  it("test_filter_sources_is_total_on_an_empty_list_and_a_null_format_label", () => {
    // Neither shape throws nor yields `undefined`, and the caller's array is
    // never mutated.
    const sources = [buildSource({ format_label: null })];
    const snapshot = names(sources);

    expect(filterSources([], NO_FILTERS, LABELS)).toEqual([]);
    expect(filterSources(sources, filters({ globalSearch: "sin" }), LABELS)).toEqual([]);
    expect(names(sources)).toEqual(snapshot);
  });
});

describe("filterSources — global search across every text column", () => {
  it("test_global_search_matches_a_case_insensitive_substring_of_the_name", () => {
    const sources = [
      buildSource({ id: "1", name: "Propuesta Comercial" }),
      buildSource({ id: "2", name: "Reporte Anual" }),
    ];
    expect(filterSources(sources, filters({ globalSearch: "comercial" }), LABELS)).toEqual([
      sources[0],
    ]);
    expect(filterSources(sources, filters({ globalSearch: "COMERCIAL" }), LABELS)).toEqual([
      sources[0],
    ]);
  });

  it("test_global_search_trims_leading_and_trailing_whitespace", () => {
    const sources = [buildSource({ id: "1", name: "Propuesta Comercial" })];
    expect(
      filterSources(sources, filters({ globalSearch: "  comercial  " }), LABELS)
    ).toEqual(sources);
  });

  it("test_global_search_matches_the_format_label_which_is_not_the_name", () => {
    // THE behaviour change. The old search read `name` only, so this row was
    // invisible to a "pdf" query.
    const sources = [
      buildSource({ id: "1", name: "Reporte Anual", format_label: "PDF Document" }),
      buildSource({ id: "2", name: "Propuesta Comercial", format_label: "CSV Document" }),
    ];
    expect(filterSources(sources, filters({ globalSearch: "pdf" }), LABELS)).toEqual([
      sources[0],
    ]);
  });

  it("test_global_search_matches_the_type_label", () => {
    const sources = [
      buildSource({ id: "1", name: "Doc A", type: "google_drive" }),
      buildSource({ id: "2", name: "Doc B", type: "manual" }),
    ];
    expect(filterSources(sources, filters({ globalSearch: "google" }), LABELS)).toEqual([
      sources[0],
    ]);
  });

  it("test_global_search_matches_the_status_label", () => {
    const sources = [
      buildSource({ id: "1", name: "Doc A", status: "failed" }),
      buildSource({ id: "2", name: "Doc B", status: "completed" }),
    ];
    expect(filterSources(sources, filters({ globalSearch: "fallido" }), LABELS)).toEqual([
      sources[0],
    ]);
  });

  it("test_global_search_never_matches_the_raw_enum_value_behind_a_label", () => {
    // The search reads what the user SEES. Matching `google_drive` would let a
    // query succeed on a string that appears nowhere on screen.
    const sources = [buildSource({ id: "1", type: "google_drive", status: "completed" })];
    expect(filterSources(sources, filters({ globalSearch: "google_drive" }), LABELS)).toEqual(
      []
    );
    expect(filterSources(sources, filters({ globalSearch: "completed" }), LABELS)).toEqual([]);
  });

  it("test_global_search_matches_within_one_column_and_never_straddles_two", () => {
    // The search is per-field, not one concatenated haystack. "anual pdf"
    // appears in NO single cell of this row — matching it would report a hit
    // the user cannot see anywhere on screen and cannot reproduce by reading
    // the row. Each half on its own still matches.
    const sources = [
      buildSource({ id: "1", name: "Reporte Anual", format_label: "PDF Document" }),
    ];

    expect(filterSources(sources, filters({ globalSearch: "anual pdf" }), LABELS)).toEqual([]);
    expect(filterSources(sources, filters({ globalSearch: "anual" }), LABELS)).toEqual(sources);
    expect(filterSources(sources, filters({ globalSearch: "pdf" }), LABELS)).toEqual(sources);
  });

  it("test_global_search_returns_an_empty_array_when_nothing_matches", () => {
    const sources = [buildSource()];
    expect(filterSources(sources, filters({ globalSearch: "no existe" }), LABELS)).toEqual([]);
  });
});

describe("filterSources — Documento column filter (free text, the only open-ended column)", () => {
  it("test_name_column_filter_matches_only_the_name", () => {
    const sources = [
      buildSource({ id: "1", name: "Reporte Anual", format_label: "PDF Document" }),
      buildSource({ id: "2", name: "Propuesta Comercial", format_label: "CSV Document" }),
    ];
    // "pdf" is a FORMAT, not part of any name — the column filter must not
    // reach into other columns the way the global search does.
    expect(filterSources(sources, filters({ name: "pdf" }), LABELS)).toEqual([]);
    expect(filterSources(sources, filters({ name: "reporte" }), LABELS)).toEqual([sources[0]]);
  });
});

describe("filterSources — closed-set column filters", () => {
  it("test_format_column_filter_matches_the_exact_label", () => {
    const sources = [
      buildSource({ id: "1", name: "Doc PDF", format_label: "PDF Document" }),
      buildSource({ id: "2", name: "Doc CSV", format_label: "CSV Document" }),
    ];
    expect(filterSources(sources, filters({ format: "PDF Document" }), LABELS)).toEqual([
      sources[0],
    ]);
  });

  it("test_format_column_filter_selects_the_rows_with_no_format_label_via_its_own_sentinel", () => {
    // "Sin formato" is a real, filterable value (every connector source has
    // no content_type), not an absence of one.
    const sources = [
      buildSource({ id: "1", name: "Doc PDF", format_label: "PDF Document" }),
      buildSource({ id: "2", name: "Doc sin formato", format_label: null }),
      buildSource({ id: "3", name: "Doc con clave omitida" }),
    ];
    expect(filterSources(sources, filters({ format: FORMAT_FILTER_NONE }), LABELS)).toEqual([
      sources[1],
      sources[2],
    ]);
  });

  it("test_type_column_filter_matches_the_enum_value", () => {
    const sources = [
      buildSource({ id: "1", type: "google_drive" }),
      buildSource({ id: "2", type: "manual" }),
    ];
    expect(filterSources(sources, filters({ type: "google_drive" }), LABELS)).toEqual([
      sources[0],
    ]);
  });

  it("test_status_column_filter_matches_the_enum_value", () => {
    const sources = [
      buildSource({ id: "1", status: "completed" }),
      buildSource({ id: "2", status: "failed" }),
    ];
    expect(filterSources(sources, filters({ status: "failed" }), LABELS)).toEqual([sources[1]]);
  });
});

describe("filterSources — filters combine with AND, never OR", () => {
  it("test_every_active_filter_combines_with_and_not_or", () => {
    const sources = [
      buildSource({
        id: "1",
        name: "Propuesta Comercial",
        status: "completed",
        type: "manual",
        format_label: "PDF Document",
      }),
      buildSource({
        id: "2",
        name: "Propuesta Comercial",
        status: "failed",
        type: "manual",
        format_label: "PDF Document",
      }),
      buildSource({
        id: "3",
        name: "Otro doc",
        status: "completed",
        type: "manual",
        format_label: "PDF Document",
      }),
      buildSource({
        id: "4",
        name: "Propuesta Comercial",
        status: "completed",
        type: "video",
        format_label: "PDF Document",
      }),
    ];

    expect(
      filterSources(
        sources,
        filters({ name: "propuesta", status: "completed", type: "manual" }),
        LABELS
      )
    ).toEqual([sources[0]]);
  });

  it("test_the_global_search_and_a_column_filter_combine_with_and", () => {
    const sources = [
      buildSource({ id: "1", name: "Doc A", format_label: "PDF Document", status: "completed" }),
      buildSource({ id: "2", name: "Doc B", format_label: "PDF Document", status: "failed" }),
    ];
    expect(
      filterSources(sources, filters({ globalSearch: "pdf", status: "failed" }), LABELS)
    ).toEqual([sources[1]]);
  });
});

describe("deriveSourceFilterOptions — derived from the rows, never from an endpoint", () => {
  it("test_derive_options_returns_only_the_values_present_in_the_rows", () => {
    // Deriving from the loaded rows CANNOT offer an option that matches zero
    // rows. `GET /sources/formats` can, which is why it is not used here.
    const sources = [
      buildSource({ id: "1", format_label: "PDF Document", type: "manual", status: "completed" }),
      buildSource({ id: "2", format_label: "CSV Document", type: "manual", status: "completed" }),
    ];

    const options = deriveSourceFilterOptions(sources, LABELS);

    expect(options.formats.map((o) => o.value)).toEqual(["CSV Document", "PDF Document"]);
    expect(options.types.map((o) => o.value)).toEqual(["manual"]);
    expect(options.statuses.map((o) => o.value)).toEqual(["completed"]);
  });

  it("test_derive_options_deduplicates_and_orders_by_locale", () => {
    const sources = [
      buildSource({ id: "1", format_label: "Zip Archive" }),
      buildSource({ id: "2", format_label: "Álbum" }),
      buildSource({ id: "3", format_label: "Zip Archive" }),
    ];

    const options = deriveSourceFilterOptions(sources, LABELS);

    expect(options.formats.map((o) => o.value)).toEqual(["Álbum", "Zip Archive"]);
  });

  it("test_derive_options_appends_the_no_format_sentinel_only_when_a_row_actually_has_none", () => {
    const withNull = deriveSourceFilterOptions(
      [
        buildSource({ id: "1", format_label: "PDF Document" }),
        buildSource({ id: "2", format_label: null }),
      ],
      LABELS
    );
    // Last, mirroring the nulls-last sort convention.
    expect(withNull.formats.map((o) => o.value)).toEqual([
      "PDF Document",
      FORMAT_FILTER_NONE,
    ]);
    expect(withNull.formats.at(-1)?.label).toBe("Sin formato");

    const withoutNull = deriveSourceFilterOptions(
      [buildSource({ id: "1", format_label: "PDF Document" })],
      LABELS
    );
    expect(withoutNull.formats.map((o) => o.value)).toEqual(["PDF Document"]);
  });

  it("test_derive_options_labels_type_and_status_with_their_visible_labels", () => {
    const options = deriveSourceFilterOptions(
      [buildSource({ id: "1", type: "google_drive", status: "pending_transcription" })],
      LABELS
    );

    expect(options.types).toEqual([{ value: "google_drive", label: "Google Drive" }]);
    expect(options.statuses).toEqual([
      { value: "pending_transcription", label: "Transcripción pendiente" },
    ]);
  });

  it("test_derive_options_returns_empty_lists_for_an_empty_row_set", () => {
    const options = deriveSourceFilterOptions([], LABELS);

    expect(options.formats).toEqual([]);
    expect(options.types).toEqual([]);
    expect(options.statuses).toEqual([]);
  });
});
