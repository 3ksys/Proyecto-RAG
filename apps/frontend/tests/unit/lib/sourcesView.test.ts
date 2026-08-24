/**
 * sourcesView.test.ts — Strict TDD (RED first).
 *
 * The sources table's view state (column filters + sort) as ONE object with
 * ONE transition function, instead of a prop per field. `SourcesTableSection`
 * already carries seven props; growing it to twelve is how two of them end up
 * disagreeing.
 *
 * `toggleSourcesSort` is a THREE-state cycle (asc -> desc -> unsorted) on the
 * same column. Unsorted is not a neutral extra press: it is the FETCH ORDER,
 * and the endpoint returns `ORDER BY s.created_at DESC` while `SourceSummary`
 * carries no `created_at`. So the client cannot reconstruct newest-first by
 * sorting — the only way back is to stop sorting, and a two-state cycle made
 * the order the page OPENS on unreachable after the first click.
 *
 * Spec requirements: orden-de-columna-solo-donde-ordenar-significa-algo,
 * orden-de-operaciones-filtrar-ordenar-paginar
 */

import { describe, it, expect } from "vitest";
import {
  DEFAULT_SOURCES_VIEW,
  toggleSourcesSort,
  SORTABLE_SOURCE_COLUMNS,
} from "@/lib/sourcesView";

describe("DEFAULT_SOURCES_VIEW", () => {
  it("test_default_view_starts_unfiltered_and_unsorted", () => {
    expect(DEFAULT_SOURCES_VIEW).toEqual({
      globalSearch: "",
      name: "",
      format: "all",
      type: "all",
      status: "all",
      sortKey: null,
      sortDirection: "asc",
    });
  });
});

describe("toggleSourcesSort — three-state cycle", () => {
  it("test_toggling_an_inactive_column_sorts_it_ascending", () => {
    const next = toggleSourcesSort(DEFAULT_SOURCES_VIEW, "name");

    expect(next.sortKey).toBe("name");
    expect(next.sortDirection).toBe("asc");
  });

  it("test_toggling_the_active_ascending_column_flips_it_to_descending", () => {
    const asc = toggleSourcesSort(DEFAULT_SOURCES_VIEW, "name");
    const desc = toggleSourcesSort(asc, "name");

    expect(desc.sortKey).toBe("name");
    expect(desc.sortDirection).toBe("desc");
  });

  it("test_toggling_the_active_descending_column_returns_to_the_unsorted_fetch_order", () => {
    // The third press is the ONLY way back to `created_at DESC`, which the
    // client cannot reproduce: `SourceSummary` has no `created_at`.
    const desc = toggleSourcesSort(toggleSourcesSort(DEFAULT_SOURCES_VIEW, "name"), "name");
    const unsorted = toggleSourcesSort(desc, "name");

    expect(unsorted.sortKey).toBeNull();
    // Reset with it, so no stale `desc` is carried while nothing is sorted.
    expect(unsorted.sortDirection).toBe("asc");
  });

  it("test_the_cycle_closes_so_a_fourth_press_sorts_ascending_again", () => {
    let view = toggleSourcesSort(DEFAULT_SOURCES_VIEW, "name");
    view = toggleSourcesSort(view, "name");
    view = toggleSourcesSort(view, "name");
    const fourth = toggleSourcesSort(view, "name");

    expect(fourth.sortKey).toBe("name");
    expect(fourth.sortDirection).toBe("asc");
  });

  it("test_toggling_a_different_column_restarts_at_ascending", () => {
    const desc = toggleSourcesSort(toggleSourcesSort(DEFAULT_SOURCES_VIEW, "name"), "name");
    const other = toggleSourcesSort(desc, "chunk_count");

    expect(other.sortKey).toBe("chunk_count");
    expect(other.sortDirection).toBe("asc");
  });

  it("test_toggling_sort_preserves_every_filter_and_returns_a_new_object", () => {
    const filtered = { ...DEFAULT_SOURCES_VIEW, globalSearch: "pdf", status: "failed" as const };
    const next = toggleSourcesSort(filtered, "format_label");

    expect(next.globalSearch).toBe("pdf");
    expect(next.status).toBe("failed");
    // Immutable: React state comparison relies on a new reference.
    expect(next).not.toBe(filtered);
    expect(filtered.sortKey).toBeNull();
  });
});

describe("SORTABLE_SOURCE_COLUMNS — sort only where a sort means something", () => {
  it("test_sortable_columns_are_exactly_the_five_that_carry_orderable_data", () => {
    // Excluded on purpose, each for its own reason:
    //   Proyecto       — identical in every row (per-project endpoint), so a
    //                    sort control advertises capability it does not have.
    //   Sincronización — a Switch with no backing field; sorting by a control
    //                    with no state is sorting by nothing.
    //   Acciones       — not data.
    expect(SORTABLE_SOURCE_COLUMNS).toEqual([
      "name",
      "format_label",
      "chunk_count",
      "type",
      "status",
    ]);
  });
});
