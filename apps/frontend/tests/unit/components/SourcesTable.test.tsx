/**
 * SourcesTable.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger C.1 ("Gestion de fuentes - page"). Pure molecule:
 * wraps the Figma table header (Documento/Proyecto/Fragmentos/
 * Sincronizacion/Estado — verified column mapping, see SourceTableRow.tsx)
 * around one `SourceTableRow` per source, using the new `components/ui/table`
 * primitive.
 *
 * Also proves the anti-regression fix: the current working `/sources` page
 * supports deleting a source (RBAC-gated); the Figma frame's row has no
 * delete affordance at all. `onRequestDelete` is an ADDITIVE, optional prop
 * on `SourceTableRow` (mirrors `SourceList`'s own established
 * `onRequestDelete` contract) so that capability survives the migration
 * without touching any of the 5 already-verified Figma columns.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SourcesTable } from "@/components/molecules/SourcesTable";
import type { SourceSummary } from "@/types/api";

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

describe("SourcesTable — header (verified Figma column mapping + Formato addition)", () => {
  // "Formato" is a product addition (dev smoke test), NOT in the Figma
  // frame (932:22366) — see SourceTableRow.tsx's DEVIATION note. Placed
  // right after "Documento", so 5 Figma-verified headers become 6.
  it("test_sources_table_renders_the_six_headers_in_document_order_with_formato_after_documento", () => {
    render(<SourcesTable sources={[]} projectName="Tienda Nube" />);

    const headerRow = screen.getAllByRole("row")[0];
    const headers = within(headerRow)
      .getAllByRole("columnheader")
      .map((cell) => cell.textContent);

    expect(headers).toEqual([
      "Documento",
      "Formato",
      "Proyecto",
      "Fragmentos",
      "Sincronización",
      "Estado",
    ]);
  });

  it("test_sources_table_renders_no_acciones_header_when_onRequestDelete_is_omitted: absent, not disabled — mirrors SourceList's own RBAC contract", () => {
    render(<SourcesTable sources={[]} projectName="Tienda Nube" />);

    expect(screen.queryByRole("columnheader", { name: "Acciones" })).not.toBeInTheDocument();
  });

  it("test_sources_table_renders_an_acciones_header_when_onRequestDelete_is_supplied", () => {
    render(
      <SourcesTable sources={[]} projectName="Tienda Nube" onRequestDelete={vi.fn()} />
    );

    expect(screen.getByRole("columnheader", { name: "Acciones" })).toBeInTheDocument();
  });
});

describe("SourcesTable — rows", () => {
  it("test_sources_table_renders_one_row_per_source", () => {
    const sources = [
      buildSource({ id: "1", name: "Doc A" }),
      buildSource({ id: "2", name: "Doc B" }),
      buildSource({ id: "3", name: "Doc C" }),
    ];
    render(<SourcesTable sources={sources} projectName="Tienda Nube" />);

    expect(screen.getAllByTestId("source-table-row")).toHaveLength(3);
    expect(screen.getByText("Doc A")).toBeInTheDocument();
    expect(screen.getByText("Doc B")).toBeInTheDocument();
    expect(screen.getByText("Doc C")).toBeInTheDocument();
  });

  it("test_sources_table_passes_the_project_name_through_to_every_row", () => {
    const sources = [buildSource({ id: "1" }), buildSource({ id: "2" })];
    render(<SourcesTable sources={sources} projectName="Mi Proyecto" />);

    expect(screen.getAllByTitle("Mi Proyecto")).toHaveLength(2);
  });
});

describe("SourcesTable — empty state (variant required by the apply bar)", () => {
  it("test_sources_table_renders_an_in_table_empty_message_when_sources_is_empty", () => {
    render(<SourcesTable sources={[]} projectName="Tienda Nube" />);

    expect(screen.getByTestId("sources-table-empty-row")).toBeInTheDocument();
    expect(screen.queryAllByTestId("source-table-row")).toHaveLength(0);
  });

  it("test_sources_table_empty_message_spans_every_visible_column: 6 columns without delete, 7 with it (Formato added one column to both) — never overflows or underflows the header width", () => {
    const { rerender } = render(<SourcesTable sources={[]} projectName="Tienda Nube" />);
    expect(screen.getByTestId("sources-table-empty-row").querySelector("td")).toHaveAttribute(
      "colspan",
      "6"
    );

    rerender(<SourcesTable sources={[]} projectName="Tienda Nube" onRequestDelete={vi.fn()} />);
    expect(screen.getByTestId("sources-table-empty-row").querySelector("td")).toHaveAttribute(
      "colspan",
      "7"
    );
  });
});

describe("SourcesTable — horizontal scroll containment (transversal expectation: tables scroll inside their own container, never the page)", () => {
  // Approval test (documents pre-existing, unmodified behaviour from
  // components/ui/table.tsx): its wrapper div is `overflow-auto`, so a wide
  // <table> (now 7 columns with delete, up from 6 before Formato) scrolls
  // WITHIN that div at a narrow viewport instead of pushing the page. Not a
  // new behaviour introduced by this change — this test just proves it
  // still holds now that the table is one column wider.
  it("test_sources_table_table_element_sits_inside_an_overflow_auto_scroll_container", () => {
    const sources = [buildSource()];
    render(
      <SourcesTable sources={sources} projectName="Tienda Nube" onRequestDelete={vi.fn()} />
    );

    const tableEl = screen.getByRole("table");
    const scrollContainer = tableEl.parentElement;
    expect(scrollContainer).not.toBeNull();
    expect(scrollContainer!.className).toContain("overflow-auto");
  });
});

describe("SourcesTable — delete affordance (anti-regression: the old page could delete a source)", () => {
  it("test_sources_table_renders_a_delete_button_per_row_only_when_onRequestDelete_is_supplied", () => {
    const sources = [buildSource({ id: "1", name: "Doc A" })];
    const { rerender } = render(<SourcesTable sources={sources} projectName="Tienda Nube" />);
    expect(screen.queryByRole("button", { name: /eliminar doc a/i })).not.toBeInTheDocument();

    rerender(
      <SourcesTable sources={sources} projectName="Tienda Nube" onRequestDelete={vi.fn()} />
    );
    expect(screen.getByRole("button", { name: /eliminar doc a/i })).toBeInTheDocument();
  });

  it("test_sources_table_delete_button_calls_onRequestDelete_with_the_rows_source_id", async () => {
    const user = userEvent.setup();
    const onRequestDelete = vi.fn();
    const sources = [buildSource({ id: "src-xyz", name: "Doc A" })];
    render(
      <SourcesTable sources={sources} projectName="Tienda Nube" onRequestDelete={onRequestDelete} />
    );

    await user.click(screen.getByRole("button", { name: /eliminar doc a/i }));

    expect(onRequestDelete).toHaveBeenCalledWith("src-xyz");
  });

  // Cell count was 5 before the "Formato" column (product addition, not in
  // the Figma frame — see SourceTableRow.tsx's DEVIATION note). Updated to
  // 6: the onRequestDelete-additive contract itself is unchanged.
  it("test_sources_table_still_renders_exactly_six_cells_per_row_when_onRequestDelete_is_omitted: SourceTableRow's own onRequestDelete-additive contract is unchanged", () => {
    const sources = [buildSource()];
    render(<SourcesTable sources={sources} projectName="Tienda Nube" />);

    const row = screen.getByTestId("source-table-row");
    expect(within(row).getAllByRole("cell")).toHaveLength(6);
  });

  it("test_sources_table_renders_seven_cells_per_row_when_onRequestDelete_is_supplied", () => {
    const sources = [buildSource()];
    render(
      <SourcesTable sources={sources} projectName="Tienda Nube" onRequestDelete={vi.fn()} />
    );

    const row = screen.getByTestId("source-table-row");
    expect(within(row).getAllByRole("cell")).toHaveLength(7);
  });
});
