/**
 * SourcesTableSection.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger C.1. Pure molecule: applies the search/status
 * filters (`lib/sourcesFilter.ts`) and client-side pagination
 * (`lib/pagination.ts`) to the RAW sources list `SourcesPanel` fetches, then
 * renders `SourcesTable` + `TablePagination` for the result. This is the
 * glue a real `<table>` needs between "the whole project's sources" and
 * "the current page of filtered rows" — kept in ONE directly-testable
 * component instead of inlined in the page, so the filter+paginate wiring
 * has its own test surface independent of the full page/SourcesPanel chain.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SourcesTableSection } from "@/components/molecules/SourcesTableSection";
import type { SourceSummary } from "@/types/api";

function buildSources(count: number, overrides: (i: number) => Partial<SourceSummary> = () => ({})): SourceSummary[] {
  return Array.from({ length: count }, (_, i) => ({
    id: `src-${i + 1}`,
    name: `Documento ${i + 1}`,
    type: "manual",
    status: "completed",
    chunk_count: i,
    ...overrides(i),
  }));
}

function renderSection(overrides: Partial<Parameters<typeof SourcesTableSection>[0]> = {}) {
  const props = {
    sources: buildSources(10),
    projectName: "Tienda Nube",
    searchTerm: "",
    statusFilter: "all" as const,
    page: 1,
    pageSize: 4,
    onPageChange: vi.fn(),
    onPageSizeChange: vi.fn(),
    ...overrides,
  };
  return { ...render(<SourcesTableSection {...props} />), props };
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

describe("SourcesTableSection — filtering (search + Estado) applied before pagination", () => {
  it("test_sources_table_section_filters_by_search_term_then_paginates_the_filtered_set", () => {
    const sources = buildSources(10, (i) => (i === 6 ? { name: "Propuesta Comercial Especial" } : {}));
    renderSection({ sources, searchTerm: "especial", page: 1, pageSize: 4 });

    expect(screen.getAllByTestId("source-table-row")).toHaveLength(1);
    expect(screen.getByText("Propuesta Comercial Especial")).toBeInTheDocument();
    expect(screen.getByText("1 - 1 de 1")).toBeInTheDocument();
  });

  it("test_sources_table_section_filters_by_status", () => {
    // i = 0,2,4,6,8 -> 5 of the 10 sources are "failed"; page 1 of pageSize 4
    // shows the first 4 of those 5 filtered rows, not all 10.
    const sources = buildSources(10, (i) => (i % 2 === 0 ? { status: "failed" } : { status: "completed" }));
    renderSection({ sources, statusFilter: "failed", page: 1, pageSize: 4 });

    expect(screen.getAllByTestId("source-table-row")).toHaveLength(4);
    expect(screen.getByText("1 - 4 de 5")).toBeInTheDocument();
  });

  it("test_sources_table_section_empty_variant_when_the_filter_matches_nothing", () => {
    renderSection({ searchTerm: "no existe ningun documento con este nombre" });

    expect(screen.getByTestId("sources-table-empty-row")).toBeInTheDocument();
    expect(screen.getByText("0 - 0 de 0")).toBeInTheDocument();
  });

  it("test_sources_table_section_clamps_the_page_when_a_filter_shrinks_the_total_below_the_current_page: page 3 of an unfiltered 10 becomes page 1 once only 2 rows match", () => {
    const sources = buildSources(10, (i) => (i < 2 ? { name: "Coincide" } : {}));
    renderSection({ sources, searchTerm: "coincide", page: 3, pageSize: 4 });

    expect(screen.getAllByTestId("source-table-row")).toHaveLength(2);
    expect(screen.getByText("1 - 2 de 2")).toBeInTheDocument();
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
