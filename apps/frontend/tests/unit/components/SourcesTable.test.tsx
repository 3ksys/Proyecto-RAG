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

describe("SourcesTable — header (verified Figma column mapping)", () => {
  it("test_sources_table_renders_the_five_headers_in_document_order", () => {
    render(<SourcesTable sources={[]} projectName="Tienda Nube" />);

    const headerRow = screen.getAllByRole("row")[0];
    const headers = within(headerRow)
      .getAllByRole("columnheader")
      .map((cell) => cell.textContent);

    expect(headers).toEqual(["Documento", "Proyecto", "Fragmentos", "Sincronización", "Estado"]);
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

  it("test_sources_table_empty_message_spans_every_visible_column: 5 columns without delete, 6 with it — never overflows or underflows the header width", () => {
    const { rerender } = render(<SourcesTable sources={[]} projectName="Tienda Nube" />);
    expect(screen.getByTestId("sources-table-empty-row").querySelector("td")).toHaveAttribute(
      "colspan",
      "5"
    );

    rerender(<SourcesTable sources={[]} projectName="Tienda Nube" onRequestDelete={vi.fn()} />);
    expect(screen.getByTestId("sources-table-empty-row").querySelector("td")).toHaveAttribute(
      "colspan",
      "6"
    );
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

  it("test_sources_table_still_renders_exactly_five_cells_per_row_when_onRequestDelete_is_omitted: SourceTableRow's own pinned contract is unchanged", () => {
    const sources = [buildSource()];
    render(<SourcesTable sources={sources} projectName="Tienda Nube" />);

    const row = screen.getByTestId("source-table-row");
    expect(within(row).getAllByRole("cell")).toHaveLength(5);
  });

  it("test_sources_table_renders_six_cells_per_row_when_onRequestDelete_is_supplied", () => {
    const sources = [buildSource()];
    render(
      <SourcesTable sources={sources} projectName="Tienda Nube" onRequestDelete={vi.fn()} />
    );

    const row = screen.getByTestId("source-table-row");
    expect(within(row).getAllByRole("cell")).toHaveLength(6);
  });
});
