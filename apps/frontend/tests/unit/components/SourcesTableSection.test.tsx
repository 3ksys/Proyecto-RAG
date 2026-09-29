/**
 * SourcesTableSection.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger C.1. Pure molecule: applies the view state (global
 * search + four column filters + sort) and client-side pagination
 * (`lib/pagination.ts`) to the RAW sources list `SourcesPanel` fetches, then
 * renders `SourcesTable` + `TablePagination` for the result. This is the glue
 * a real `<table>` needs between "the whole project's sources" and "the
 * current page of filtered, sorted rows" — kept in ONE directly-testable
 * component instead of inlined in the page.
 *
 * The load-bearing test in this file is the ORDER OF OPERATIONS one:
 * filter -> sort -> paginate. Paginating first sorts only the visible page
 * while the header claims the whole set is ordered — a UI that lies without
 * failing. It is proven with a case whose second page differs depending on the
 * order, not by inspecting the implementation.
 *
 * Spec requirements: orden-de-operaciones-filtrar-ordenar-paginar,
 * comparador-de-orden-locale-estable-y-nulls-last,
 * filtro-por-columna-conjuntos-cerrados-con-dropdown
 */

import { useState } from "react";
import { describe, it, expect, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {
  SourcesTableSection,
  type SourcesTableSectionProps,
} from "@/components/molecules/SourcesTableSection";
import { DEFAULT_SOURCES_VIEW, type SourcesViewState } from "@/lib/sourcesView";
import { FORMAT_FILTER_NONE } from "@/lib/sourcesFilter";
import type { CollectionSourceSummary } from "@/lib/collectionSources";

function buildSources(
  count: number,
  overrides: (i: number) => Partial<CollectionSourceSummary> = () => ({})
): CollectionSourceSummary[] {
  return Array.from({ length: count }, (_, i) => ({
    id: `src-${i + 1}`,
    name: `Documento ${i + 1}`,
    type: "manual" as const,
    status: "completed" as const,
    chunk_count: i,
    collection_id: "c1",
    collection_name: "Tienda Nube",
    ...overrides(i),
  }));
}

function renderSection(overrides: Partial<SourcesTableSectionProps> = {}) {
  const props: SourcesTableSectionProps = {
    sources: buildSources(10),
    view: DEFAULT_SOURCES_VIEW,
    onViewChange: vi.fn(),
    page: 1,
    pageSize: 4,
    onPageChange: vi.fn(),
    onPageSizeChange: vi.fn(),
    ...overrides,
  };
  return { ...render(<SourcesTableSection {...props} />), props };
}

/**
 * A stateful wrapper, required to prove that clicking a header actually
 * reorders rows: the component is pure, so without feeding `onViewChange`
 * back in, a click would report a new view state that nothing ever applies.
 * Mirrors `SourcesFilterBar.test.tsx`'s own ControlledWrapper.
 */
function renderStatefulSection(
  overrides: Partial<SourcesTableSectionProps> & { initialView?: SourcesViewState } = {}
) {
  const { initialView, ...rest } = overrides;

  function Wrapper() {
    const [view, setView] = useState<SourcesViewState>(initialView ?? DEFAULT_SOURCES_VIEW);
    const [page, setPage] = useState(rest.page ?? 1);
    return (
      <SourcesTableSection
        sources={rest.sources ?? buildSources(10)}
        view={view}
        onViewChange={(next) => {
          setView(next);
          setPage(1);
        }}
        page={page}
        pageSize={rest.pageSize ?? 4}
        onPageChange={setPage}
        onPageSizeChange={vi.fn()}
      />
    );
  }

  return render(<Wrapper />);
}

function renderedNames(): string[] {
  return screen
    .getAllByTestId("source-table-row")
    .map((row) => within(row).getAllByRole("cell")[0].textContent ?? "");
}

async function clickSort(label: string) {
  const user = userEvent.setup();
  const header = within(screen.getAllByRole("row")[0])
    .getAllByRole("columnheader")
    .find((cell) => cell.textContent === label);
  if (!header) throw new Error(`No column header labelled "${label}"`);
  await user.click(within(header).getByRole("button"));
}

describe("SourcesTableSection — pagination over the raw list", () => {
  it("test_sources_table_section_renders_only_pageSize_rows_on_the_first_page", () => {
    renderSection();
    expect(screen.getAllByTestId("source-table-row")).toHaveLength(4);
    expect(screen.getByText("Documento 1")).toBeInTheDocument();
    expect(screen.getByText("Documento 4")).toBeInTheDocument();
    expect(screen.queryByText("Documento 5")).not.toBeInTheDocument();
  });

  it("test_sources_table_section_renders_the_correct_slice_on_a_middle_page", () => {
    renderSection({ page: 2 });
    expect(screen.getByText("Documento 5")).toBeInTheDocument();
    expect(screen.getByText("Documento 8")).toBeInTheDocument();
    expect(screen.queryByText("Documento 4")).not.toBeInTheDocument();
    expect(screen.queryByText("Documento 9")).not.toBeInTheDocument();
  });

  it("test_sources_table_section_renders_a_partial_last_page_without_dropping_the_boundary_item", () => {
    renderSection({ page: 3 });
    expect(screen.getByText("Documento 9")).toBeInTheDocument();
    expect(screen.getByText("Documento 10")).toBeInTheDocument();
    expect(screen.getAllByTestId("source-table-row")).toHaveLength(2);
  });

  it("test_sources_table_section_renders_the_range_label_and_page_count", () => {
    renderSection({ page: 1 });
    expect(screen.getByText("1 - 4 de 10")).toBeInTheDocument();
  });

  it("test_sources_table_section_single_page_variant_when_pageSize_covers_everything", () => {
    renderSection({ sources: buildSources(3), pageSize: 4, page: 1 });
    expect(screen.getAllByTestId("source-table-row")).toHaveLength(3);
    expect(screen.getByText("1 - 3 de 3")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /página siguiente/i })).toBeDisabled();
  });

  it("test_sources_table_section_calls_onPageChange_when_the_pagination_control_is_used", async () => {
    const user = userEvent.setup();
    const onPageChange = vi.fn();
    renderSection({ onPageChange });

    await user.click(screen.getByRole("button", { name: /página siguiente/i }));

    expect(onPageChange).toHaveBeenCalledWith(2);
  });
});

describe("SourcesTableSection — order of operations: filter -> sort -> paginate", () => {
  it("test_sources_table_section_sorts_the_whole_set_before_paginating_not_the_visible_page", () => {
    // Four rows, pageSize 2, page 2. Ascending, page 2 is {C, D}; descending,
    // page 2 is {B, A}. If pagination ran FIRST, page 2 would be the same two
    // rows ({C, D}) in both cases, only internally reordered — so this pair of
    // assertions cannot both pass unless the whole set was sorted first.
    const sources = [
      { ...buildSources(1)[0], id: "a", name: "A" },
      { ...buildSources(1)[0], id: "b", name: "B" },
      { ...buildSources(1)[0], id: "c", name: "C" },
      { ...buildSources(1)[0], id: "d", name: "D" },
    ];

    const asc = render(
      <SourcesTableSection
        sources={sources}
        view={{ ...DEFAULT_SOURCES_VIEW, sortKey: "name", sortDirection: "asc" }}
        onViewChange={vi.fn()}
        page={2}
        pageSize={2}
        onPageChange={vi.fn()}
        onPageSizeChange={vi.fn()}
      />
    );
    expect(renderedNames()).toEqual(["C", "D"]);
    asc.unmount();

    render(
      <SourcesTableSection
        sources={sources}
        view={{ ...DEFAULT_SOURCES_VIEW, sortKey: "name", sortDirection: "desc" }}
        onViewChange={vi.fn()}
        page={2}
        pageSize={2}
        onPageChange={vi.fn()}
        onPageSizeChange={vi.fn()}
      />
    );
    expect(renderedNames()).toEqual(["B", "A"]);
  });

  it("test_sources_table_section_filters_before_sorting_so_the_page_count_reflects_the_filtered_set", () => {
    const sources = [
      { ...buildSources(1)[0], id: "1", name: "Zeta", status: "failed" as const },
      { ...buildSources(1)[0], id: "2", name: "Alfa", status: "completed" as const },
      { ...buildSources(1)[0], id: "3", name: "Beta", status: "failed" as const },
    ];

    renderSection({
      sources,
      view: { ...DEFAULT_SOURCES_VIEW, status: "failed", sortKey: "name", sortDirection: "asc" },
      pageSize: 4,
    });

    expect(renderedNames()).toEqual(["Beta", "Zeta"]);
    expect(screen.getByText("1 - 2 de 2")).toBeInTheDocument();
  });
});

describe("SourcesTableSection — sorting wired through the header controls", () => {
  it("test_sources_table_section_sorts_each_sortable_column_in_both_directions", async () => {
    const sources = [
      {
        ...buildSources(1)[0],
        id: "1",
        name: "Beta",
        format_label: "CSV Document",
        chunk_count: 3,
        type: "video" as const,
        status: "failed" as const,
      },
      {
        ...buildSources(1)[0],
        id: "2",
        name: "Alfa",
        format_label: "PDF Document",
        chunk_count: 7,
        type: "manual" as const,
        status: "completed" as const,
      },
    ];

    const expectations: Array<[string, string[], string[]]> = [
      // header       ascending          descending
      ["Documento", ["Alfa", "Beta"], ["Beta", "Alfa"]],
      ["Formato", ["Beta", "Alfa"], ["Alfa", "Beta"]], // CSV < PDF
      ["Fragmentos", ["Beta", "Alfa"], ["Alfa", "Beta"]], // 3 < 7
      ["Tipo", ["Alfa", "Beta"], ["Beta", "Alfa"]], // Manual < Video
      ["Estado", ["Alfa", "Beta"], ["Beta", "Alfa"]], // Completado < Fallido
    ];

    for (const [header, ascending, descending] of expectations) {
      // One fresh mount per column: `screen` is document-wide, so a leftover
      // mount would make `renderedNames()` read rows from two tables at once.
      const mounted = renderStatefulSection({ sources, pageSize: 4 });
      await clickSort(header);
      expect(renderedNames()).toEqual(ascending);
      await clickSort(header);
      expect(renderedNames()).toEqual(descending);
      mounted.unmount();
    }
  });

  it("test_sources_table_section_sorts_by_collection_in_both_directions", async () => {
    // Fetch order is the order of the resolved set: "Tienda Nube" first, then
    // "Legales", then "Archivo". Sorting by Colección MUST reorder by the visible
    // collection NAME, and keep `name` ascending inside each collection in BOTH
    // directions (the tie-break is never inverted).
    const sources = [
      { ...buildSources(1)[0], id: "1", name: "Zeta", collection_id: "c1", collection_name: "Tienda Nube" },
      { ...buildSources(1)[0], id: "2", name: "Alfa", collection_id: "c1", collection_name: "Tienda Nube" },
      { ...buildSources(1)[0], id: "3", name: "Mu", collection_id: "c2", collection_name: "Legales" },
      { ...buildSources(1)[0], id: "4", name: "Beta", collection_id: "c3", collection_name: "Archivo" },
    ];

    renderStatefulSection({ sources, pageSize: 10 });
    expect(renderedNames()).toEqual(["Zeta", "Alfa", "Mu", "Beta"]);

    await clickSort("Colección");
    expect(renderedNames()).toEqual(["Beta", "Mu", "Alfa", "Zeta"]);

    await clickSort("Colección");
    expect(renderedNames()).toEqual(["Alfa", "Zeta", "Mu", "Beta"]);
  });

  it("test_sources_table_section_keeps_null_formats_last_when_sorting_through_the_header", async () => {
    const sources = [
      { ...buildSources(1)[0], id: "1", name: "Sin formato", format_label: null },
      { ...buildSources(1)[0], id: "2", name: "Con PDF", format_label: "PDF Document" },
      { ...buildSources(1)[0], id: "3", name: "Con CSV", format_label: "CSV Document" },
    ];

    renderStatefulSection({ sources, pageSize: 4 });

    await clickSort("Formato");
    expect(renderedNames()).toEqual(["Con CSV", "Con PDF", "Sin formato"]);

    await clickSort("Formato");
    expect(renderedNames()).toEqual(["Con PDF", "Con CSV", "Sin formato"]);
  });
});

describe("SourcesTableSection — filtering", () => {
  it("test_sources_table_section_filters_by_the_global_search_then_paginates_the_filtered_set", () => {
    const sources = buildSources(10, (i) =>
      i === 6 ? { name: "Propuesta Comercial Especial" } : {}
    );
    renderSection({
      sources,
      view: { ...DEFAULT_SOURCES_VIEW, globalSearch: "especial" },
      page: 1,
      pageSize: 4,
    });

    expect(screen.getAllByTestId("source-table-row")).toHaveLength(1);
    expect(screen.getByText("Propuesta Comercial Especial")).toBeInTheDocument();
    expect(screen.getByText("1 - 1 de 1")).toBeInTheDocument();
  });

  it("test_sources_table_section_filters_by_status", () => {
    // i = 0,2,4,6,8 -> 5 of the 10 sources are "failed"; page 1 of pageSize 4
    // shows the first 4 of those 5 filtered rows, not all 10.
    const sources = buildSources(10, (i) =>
      i % 2 === 0 ? { status: "failed" } : { status: "completed" }
    );
    renderSection({
      sources,
      view: { ...DEFAULT_SOURCES_VIEW, status: "failed" },
      page: 1,
      pageSize: 4,
    });

    expect(screen.getAllByTestId("source-table-row")).toHaveLength(4);
    expect(screen.getByText("1 - 4 de 5")).toBeInTheDocument();
  });

  it("test_sources_table_section_filters_to_the_rows_with_no_format_label", () => {
    const sources = [
      { ...buildSources(1)[0], id: "1", name: "Con PDF", format_label: "PDF Document" },
      { ...buildSources(1)[0], id: "2", name: "Sin formato" },
    ];
    renderSection({
      sources,
      view: { ...DEFAULT_SOURCES_VIEW, format: FORMAT_FILTER_NONE },
      pageSize: 4,
    });

    expect(renderedNames()).toEqual(["Sin formato"]);
  });

  it("test_sources_table_section_empty_variant_when_the_filter_matches_nothing", () => {
    renderSection({
      view: {
        ...DEFAULT_SOURCES_VIEW,
        globalSearch: "no existe ningun documento con este nombre",
      },
    });

    expect(screen.getByTestId("sources-table-empty-row")).toBeInTheDocument();
    expect(screen.getByText("0 - 0 de 0")).toBeInTheDocument();
  });

  it("test_sources_table_section_clamps_the_page_when_a_filter_shrinks_the_total_below_the_current_page: page 3 of an unfiltered 10 becomes page 1 once only 2 rows match", () => {
    const sources = buildSources(10, (i) => (i < 2 ? { name: "Coincide" } : {}));
    renderSection({
      sources,
      view: { ...DEFAULT_SOURCES_VIEW, globalSearch: "coincide" },
      page: 3,
      pageSize: 4,
    });

    expect(screen.getAllByTestId("source-table-row")).toHaveLength(2);
    expect(screen.getByText("1 - 2 de 2")).toBeInTheDocument();
  });
});

describe("SourcesTableSection — filter options derived from the UNFILTERED rows", () => {
  it("test_sources_table_section_derives_filter_options_from_the_unfiltered_rows", () => {
    // Deriving from the FILTERED set makes options vanish as the user narrows,
    // which reads as data loss: with the format filter already on "PDF
    // Document", "CSV Document" must still be offered.
    const sources = [
      { ...buildSources(1)[0], id: "1", name: "Con PDF", format_label: "PDF Document" },
      { ...buildSources(1)[0], id: "2", name: "Con CSV", format_label: "CSV Document" },
    ];

    renderSection({
      sources,
      view: { ...DEFAULT_SOURCES_VIEW, format: "PDF Document" },
      pageSize: 4,
    });

    const options = Array.from(
      screen.getByLabelText("Filtrar por Formato").querySelectorAll("option")
    ).map((option) => option.textContent);

    expect(renderedNames()).toEqual(["Con PDF"]);
    expect(options).toEqual(["Todos", "CSV Document", "PDF Document"]);
  });

  it("test_sources_table_section_derives_type_and_status_options_from_the_unfiltered_rows", () => {
    const sources = [
      { ...buildSources(1)[0], id: "1", type: "video" as const, status: "failed" as const },
      { ...buildSources(1)[0], id: "2", type: "manual" as const, status: "completed" as const },
    ];

    renderSection({
      sources,
      view: { ...DEFAULT_SOURCES_VIEW, status: "failed" },
      pageSize: 4,
    });

    const optionText = (label: string) =>
      Array.from(
        screen.getByLabelText(`Filtrar por ${label}`).querySelectorAll("option")
      ).map((option) => option.textContent);

    expect(optionText("Tipo")).toEqual(["Todos", "Manual", "Video"]);
    expect(optionText("Estado")).toEqual(["Todos", "Completado", "Fallido"]);
  });
});

describe("SourcesTableSection — delete wiring passthrough", () => {
  it("test_sources_table_section_forwards_onRequestDelete_to_the_table", async () => {
    const user = userEvent.setup();
    const onRequestDelete = vi.fn();
    renderSection({ sources: buildSources(1), onRequestDelete });

    const row = screen.getByTestId("source-table-row");
    await user.click(within(row).getByRole("button", { name: /eliminar/i }));

    expect(onRequestDelete).toHaveBeenCalledWith("src-1");
  });

  it("test_sources_table_section_renders_no_delete_button_when_onRequestDelete_is_omitted", () => {
    renderSection({ sources: buildSources(1) });
    expect(screen.queryByRole("button", { name: /eliminar/i })).not.toBeInTheDocument();
  });
});
