/**
 * SourcesTable.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger C.1 ("Gestion de fuentes - page"), NORMALIZED by
 * `sources-table-column-normalization-and-sorting` to one fact per column and
 * then given per-column sort and filter controls. Pure molecule: wraps the
 * table header (Documento/Formato/Colección/Fragmentos/Tipo/Estado/
 * Sincronizacion — see SourceTableRow.tsx) around one `SourceTableRow` per
 * source, using the `components/ui/table` primitive.
 *
 * This component owns the CONTROLS, not the ordering: it renders what it is
 * given and reports a new view state upward. The filter -> sort -> paginate
 * pipeline those controls drive lives in `SourcesTableSection`, and is proven
 * there against real data rather than mocked here.
 *
 * Also proves the anti-regression fix: the pre-Figma `/sources` page supported
 * deleting a source (RBAC-gated); the Figma frame's row has no delete
 * affordance at all. `onRequestDelete` is an ADDITIVE, optional prop on
 * `SourceTableRow` so that capability survives the migration.
 *
 * Spec requirements: tabla-de-fuentes-una-columna-un-hecho,
 * orden-de-columna-solo-donde-ordenar-significa-algo,
 * filtro-por-columna-conjuntos-cerrados-con-dropdown
 */

import { describe, it, expect, vi } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SourcesTable, type SourcesTableProps } from "@/components/molecules/SourcesTable";
import { DEFAULT_SOURCES_VIEW } from "@/lib/sourcesView";
import type { SourceFilterOptions } from "@/lib/sourcesFilter";
import type { CollectionSourceSummary } from "@/lib/collectionSources";

function buildSource(overrides: Partial<CollectionSourceSummary> = {}): CollectionSourceSummary {
  return {
    id: "src-1",
    name: "Propuesta Comercial",
    type: "manual",
    status: "completed",
    chunk_count: 8,
    collection_id: "c1",
    collection_name: "Tienda Nube",
    ...overrides,
  };
}

const NO_OPTIONS: SourceFilterOptions = { formats: [], types: [], statuses: [] };

function tableProps(overrides: Partial<SourcesTableProps> = {}): SourcesTableProps {
  return {
    sources: [],
    view: DEFAULT_SOURCES_VIEW,
    onViewChange: vi.fn(),
    filterOptions: NO_OPTIONS,
    ...overrides,
  };
}

function renderTable(overrides: Partial<SourcesTableProps> = {}) {
  const props = tableProps(overrides);
  const utils = render(<SourcesTable {...props} />);
  return {
    ...utils,
    props,
    rerenderWith: (next: Partial<SourcesTableProps>) =>
      utils.rerender(<SourcesTable {...tableProps({ ...overrides, ...next })} />),
  };
}

/** The label row is the FIRST header row; the filter controls sit in a second one. */
function headerLabels(): (string | null)[] {
  return within(screen.getAllByRole("row")[0])
    .getAllByRole("columnheader")
    .map((cell) => cell.textContent);
}

function headerCell(name: string): HTMLElement {
  const cell = within(screen.getAllByRole("row")[0])
    .getAllByRole("columnheader")
    .find((candidate) => candidate.textContent === name);
  if (!cell) throw new Error(`No column header labelled "${name}"`);
  return cell;
}

describe("SourcesTable — header (normalized: one fact per column)", () => {
  // Two deliberate deviations from the Figma frame (932:22366), which has
  // exactly 5 columns: "Formato" (a product addition from the dev smoke test)
  // and the "Tipo"/"Estado" split this change introduced. See
  // SourceTableRow.tsx's DEVIATION note — the gap is now LARGER and
  // deliberate, not a fidelity debt.
  it("test_sources_table_renders_the_seven_headers_in_document_order_with_tipo_and_estado_split", () => {
    renderTable();

    expect(headerLabels()).toEqual([
      "Documento",
      "Formato",
      "Colección",
      "Fragmentos",
      "Tipo",
      "Estado",
      "Sincronización",
    ]);
  });

  it("test_sources_table_renders_the_eight_headers_in_document_order_when_onRequestDelete_is_supplied", () => {
    renderTable({ onRequestDelete: vi.fn() });

    expect(headerLabels()).toEqual([
      "Documento",
      "Formato",
      "Colección",
      "Fragmentos",
      "Tipo",
      "Estado",
      "Sincronización",
      "Acciones",
    ]);
  });

  it("test_sources_table_renders_no_acciones_header_when_onRequestDelete_is_omitted: absent, not disabled — mirrors SourceList's own RBAC contract", () => {
    renderTable();

    expect(screen.queryByRole("columnheader", { name: "Acciones" })).not.toBeInTheDocument();
  });

  it("test_sources_table_renders_an_acciones_header_when_onRequestDelete_is_supplied", () => {
    renderTable({ onRequestDelete: vi.fn() });

    expect(screen.getByRole("columnheader", { name: "Acciones" })).toBeInTheDocument();
  });
});

describe("SourcesTable — sort controls only where a sort means something", () => {
  it.each([
    ["Documento", "name"],
    ["Formato", "format_label"],
    ["Fragmentos", "chunk_count"],
    ["Tipo", "type"],
    ["Estado", "status"],
  ])(
    "test_sources_table_sort_control_reports_ascending_for_an_inactive_column: %s -> %s",
    async (label, sortKey) => {
      const user = userEvent.setup();
      const onViewChange = vi.fn();
      renderTable({ sources: [buildSource()], onViewChange });

      await user.click(within(headerCell(label)).getByRole("button"));

      expect(onViewChange).toHaveBeenCalledWith(
        expect.objectContaining({ sortKey, sortDirection: "asc" })
      );
    }
  );

  it("test_sources_table_sort_control_reports_descending_when_the_column_is_already_ascending", async () => {
    const user = userEvent.setup();
    const onViewChange = vi.fn();
    renderTable({
      sources: [buildSource()],
      view: { ...DEFAULT_SOURCES_VIEW, sortKey: "name", sortDirection: "asc" },
      onViewChange,
    });

    await user.click(within(headerCell("Documento")).getByRole("button"));

    expect(onViewChange).toHaveBeenCalledWith(
      expect.objectContaining({ sortKey: "name", sortDirection: "desc" })
    );
  });

  it("test_sources_table_exposes_no_sort_control_on_sync_or_actions", () => {
    // Each exclusion has its own reason, documented at the column in
    // SourcesTable.tsx: sorting by sync state is a need no requirement states,
    // and Acciones is not data. (Colección used to be here too, while every row
    // held the same collection; see the next test.)
    renderTable({ sources: [buildSource()], onRequestDelete: vi.fn() });

    for (const label of ["Sincronización", "Acciones"]) {
      expect(within(headerCell(label)).queryByRole("button")).not.toBeInTheDocument();
    }
  });

  it("test_sources_table_collection_column_is_sortable", async () => {
    // With several collections selected the column holds different values, so a
    // sort control stops being a no-op (sources-management
    // §orden-de-columna-solo-donde-ordenar-significa-algo).
    const user = userEvent.setup();
    const onViewChange = vi.fn();
    renderTable({ sources: [buildSource()], onViewChange });

    expect(headerCell("Colección")).toHaveAttribute("aria-sort", "none");
    await user.click(within(headerCell("Colección")).getByRole("button"));

    expect(onViewChange).toHaveBeenCalledWith(
      expect.objectContaining({ sortKey: "collection", sortDirection: "asc" })
    );
  });

  it("test_sources_table_sort_control_is_a_real_button_inside_the_th_not_a_click_handler_on_it", () => {
    // A `<th>` is neither focusable nor keyboard-activatable, so an onClick on
    // the header makes the column unreachable without a mouse.
    renderTable({ sources: [buildSource()] });

    const control = within(headerCell("Documento")).getByRole("button");
    expect(control.tagName).toBe("BUTTON");
    expect(control.closest("th")).toBe(headerCell("Documento"));
  });

  it("test_sources_table_aria_sort_reflects_the_active_column_and_direction", () => {
    const { rerenderWith } = renderTable({
      sources: [buildSource()],
      view: { ...DEFAULT_SOURCES_VIEW, sortKey: "format_label", sortDirection: "desc" },
    });

    expect(headerCell("Formato")).toHaveAttribute("aria-sort", "descending");
    for (const label of ["Documento", "Colección", "Fragmentos", "Tipo", "Estado"]) {
      expect(headerCell(label)).toHaveAttribute("aria-sort", "none");
    }

    rerenderWith({
      view: { ...DEFAULT_SOURCES_VIEW, sortKey: "format_label", sortDirection: "asc" },
    });
    expect(headerCell("Formato")).toHaveAttribute("aria-sort", "ascending");
  });

  it("test_sources_table_aria_sort_is_absent_on_a_column_that_cannot_be_sorted", () => {
    // `aria-sort="none"` on an unsortable column announces a sortable column
    // that merely is not active — the opposite of the truth.
    renderTable({ sources: [buildSource()], onRequestDelete: vi.fn() });

    for (const label of ["Sincronización", "Acciones"]) {
      expect(headerCell(label)).not.toHaveAttribute("aria-sort");
    }
  });
});

describe("SourcesTable — per-column filters: closed sets get dropdowns", () => {
  it("test_sources_table_renders_a_free_text_filter_for_documento_the_only_open_ended_column", () => {
    renderTable({ sources: [buildSource()] });

    const control = screen.getByLabelText("Filtrar por Documento");
    expect(control.tagName).toBe("INPUT");
  });

  it.each(["Formato", "Tipo", "Estado"])(
    "test_sources_table_renders_a_dropdown_not_a_text_box_for_the_closed_set_column: %s",
    (label) => {
      // A text box invites typing "PDF" and matching nothing, because the value
      // is the label "PDF Document".
      renderTable({ sources: [buildSource()] });

      expect(screen.getByLabelText(`Filtrar por ${label}`).tagName).toBe("SELECT");
    }
  );

  it("test_sources_table_exposes_no_filter_control_on_fragmentos_or_proyecto", () => {
    // Fragmentos: sort only — a numeric range is two more inputs for a need
    // nobody stated, and sorting already answers "which are the biggest".
    // Colección: the toolbar's collection selector already filters that field —
    // one control per field (un-solo-control-por-campo-filtrado).
    renderTable({ sources: [buildSource()] });

    expect(screen.queryByLabelText("Filtrar por Fragmentos")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Filtrar por Colección")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Filtrar por Sincronización")).not.toBeInTheDocument();
  });

  it("test_sources_table_renders_the_supplied_filter_options_plus_todos", () => {
    renderTable({
      sources: [buildSource()],
      filterOptions: {
        formats: [
          { value: "CSV Document", label: "CSV Document" },
          { value: "__none__", label: "Sin formato" },
        ],
        types: [{ value: "manual", label: "Manual" }],
        statuses: [{ value: "failed", label: "Fallido" }],
      },
    });

    const optionText = (label: string) =>
      Array.from(
        screen.getByLabelText(`Filtrar por ${label}`).querySelectorAll("option")
      ).map((option) => option.textContent);

    expect(optionText("Formato")).toEqual(["Todos", "CSV Document", "Sin formato"]);
    expect(optionText("Tipo")).toEqual(["Todos", "Manual"]);
    expect(optionText("Estado")).toEqual(["Todos", "Fallido"]);
  });

  it("test_sources_table_column_filter_reports_the_selected_value_upward", async () => {
    const user = userEvent.setup();
    const onViewChange = vi.fn();
    renderTable({
      sources: [buildSource()],
      filterOptions: { ...NO_OPTIONS, statuses: [{ value: "failed", label: "Fallido" }] },
      onViewChange,
    });

    await user.selectOptions(screen.getByLabelText("Filtrar por Estado"), "failed");

    expect(onViewChange).toHaveBeenCalledWith(expect.objectContaining({ status: "failed" }));
  });

  it("test_sources_table_column_filter_reports_all_when_todos_is_selected", async () => {
    const user = userEvent.setup();
    const onViewChange = vi.fn();
    renderTable({
      sources: [buildSource()],
      view: { ...DEFAULT_SOURCES_VIEW, status: "failed" },
      filterOptions: { ...NO_OPTIONS, statuses: [{ value: "failed", label: "Fallido" }] },
      onViewChange,
    });

    await user.selectOptions(screen.getByLabelText("Filtrar por Estado"), "all");

    expect(onViewChange).toHaveBeenCalledWith(expect.objectContaining({ status: "all" }));
  });

  it("test_sources_table_format_filter_reports_the_selected_label_and_the_no_format_sentinel_upward", () => {
    // The "Formato" filter carries the LABEL as its value (there is no enum
    // behind it), plus the sentinel for rows with no format at all.
    const onViewChange = vi.fn();
    renderTable({
      sources: [buildSource()],
      filterOptions: {
        ...NO_OPTIONS,
        formats: [
          { value: "PDF Document", label: "PDF Document" },
          { value: "__none__", label: "Sin formato" },
        ],
      },
      onViewChange,
    });

    const select = screen.getByLabelText("Filtrar por Formato") as HTMLSelectElement;

    fireEvent.change(select, { target: { value: "PDF Document" } });
    expect(onViewChange).toHaveBeenCalledWith(
      expect.objectContaining({ format: "PDF Document" })
    );

    fireEvent.change(select, { target: { value: "__none__" } });
    expect(onViewChange).toHaveBeenCalledWith(expect.objectContaining({ format: "__none__" }));

    fireEvent.change(select, { target: { value: "all" } });
    expect(onViewChange).toHaveBeenCalledWith(expect.objectContaining({ format: "all" }));
  });

  it("test_sources_table_type_filter_reports_the_selected_value_and_all_upward", async () => {
    const user = userEvent.setup();
    const onViewChange = vi.fn();
    renderTable({
      sources: [buildSource()],
      view: { ...DEFAULT_SOURCES_VIEW, type: "manual" },
      filterOptions: {
        ...NO_OPTIONS,
        types: [{ value: "manual", label: "Manual" }],
      },
      onViewChange,
    });

    await user.selectOptions(screen.getByLabelText("Filtrar por Tipo"), "all");
    expect(onViewChange).toHaveBeenCalledWith(expect.objectContaining({ type: "all" }));

    onViewChange.mockClear();
    await user.selectOptions(screen.getByLabelText("Filtrar por Tipo"), "manual");
    expect(onViewChange).toHaveBeenCalledWith(expect.objectContaining({ type: "manual" }));
  });

  it("test_sources_table_column_filters_reflect_the_controlled_view_state", () => {
    renderTable({
      sources: [buildSource()],
      view: {
        ...DEFAULT_SOURCES_VIEW,
        name: "propuesta",
        format: "CSV Document",
        type: "manual",
        status: "failed",
      },
      filterOptions: {
        formats: [{ value: "CSV Document", label: "CSV Document" }],
        types: [{ value: "manual", label: "Manual" }],
        statuses: [{ value: "failed", label: "Fallido" }],
      },
    });

    expect(screen.getByLabelText("Filtrar por Documento")).toHaveValue("propuesta");
    expect(screen.getByLabelText("Filtrar por Formato")).toHaveValue("CSV Document");
    expect(screen.getByLabelText("Filtrar por Tipo")).toHaveValue("manual");
    expect(screen.getByLabelText("Filtrar por Estado")).toHaveValue("failed");
  });

  it("test_sources_table_documento_filter_reports_each_typed_value_upward", async () => {
    const user = userEvent.setup();
    const onViewChange = vi.fn();
    renderTable({ sources: [buildSource()], onViewChange });

    await user.type(screen.getByLabelText("Filtrar por Documento"), "a");

    expect(onViewChange).toHaveBeenCalledWith(expect.objectContaining({ name: "a" }));
  });
});

describe("SourcesTable — rows", () => {
  it("test_sources_table_renders_one_row_per_source", () => {
    renderTable({
      sources: [
        buildSource({ id: "1", name: "Doc A" }),
        buildSource({ id: "2", name: "Doc B" }),
        buildSource({ id: "3", name: "Doc C" }),
      ],
    });

    expect(screen.getAllByTestId("source-table-row")).toHaveLength(3);
    expect(screen.getByText("Doc A")).toBeInTheDocument();
    expect(screen.getByText("Doc B")).toBeInTheDocument();
    expect(screen.getByText("Doc C")).toBeInTheDocument();
  });

  it("test_sources_table_renders_each_rows_own_collection_name", () => {
    // Each row names ITS collection — not one caller-supplied name painted on
    // every row, which is what the table did while it showed a single collection.
    renderTable({
      sources: [
        buildSource({ id: "1", collection_id: "c1", collection_name: "Tienda Nube" }),
        buildSource({ id: "2", collection_id: "c2", collection_name: "Otro Proyecto" }),
        buildSource({ id: "3", collection_id: "c2", collection_name: "Otro Proyecto" }),
      ],
    });

    const rows = screen.getAllByTestId("source-table-row");
    expect(within(rows[0]).getAllByRole("cell")[2]).toHaveTextContent("Tienda Nube");
    expect(within(rows[1]).getAllByRole("cell")[2]).toHaveTextContent("Otro Proyecto");
    expect(within(rows[2]).getAllByRole("cell")[2]).toHaveTextContent("Otro Proyecto");
    expect(screen.getAllByTitle("Tienda Nube")).toHaveLength(1);
  });
});

describe("SourcesTable — empty state (variant required by the apply bar)", () => {
  it("test_sources_table_renders_an_in_table_empty_message_when_sources_is_empty", () => {
    renderTable();

    expect(screen.getByTestId("sources-table-empty-row")).toBeInTheDocument();
    expect(screen.queryAllByTestId("source-table-row")).toHaveLength(0);
  });

  it("test_sources_table_empty_message_spans_every_visible_column: 7 columns without delete, 8 with it (the Tipo/Estado split added one to both) — never overflows or underflows the header width", () => {
    const { rerenderWith } = renderTable();
    expect(screen.getByTestId("sources-table-empty-row").querySelector("td")).toHaveAttribute(
      "colspan",
      "7"
    );

    rerenderWith({ onRequestDelete: vi.fn() });
    expect(screen.getByTestId("sources-table-empty-row").querySelector("td")).toHaveAttribute(
      "colspan",
      "8"
    );
  });
});

describe("SourcesTable — horizontal scroll containment (transversal expectation: tables scroll inside their own container, never the page)", () => {
  // Approval test (documents pre-existing, unmodified behaviour from
  // components/ui/table.tsx): its wrapper div is `overflow-auto`, so a wide
  // <table> (now 8 columns with delete, up from 7 before the Tipo/Estado
  // split) scrolls WITHIN that div at a narrow viewport instead of pushing
  // the page. Not a new behaviour introduced by this change — this test just
  // proves it still holds now that the table is one column wider again.
  it("test_sources_table_table_element_sits_inside_an_overflow_auto_scroll_container", () => {
    renderTable({ sources: [buildSource()], onRequestDelete: vi.fn() });

    const tableEl = screen.getByRole("table");
    const scrollContainer = tableEl.parentElement;
    expect(scrollContainer).not.toBeNull();
    expect(scrollContainer!.className).toContain("overflow-auto");
  });
});

describe("SourcesTable — delete affordance (anti-regression: the old page could delete a source)", () => {
  it("test_sources_table_renders_a_delete_button_per_row_only_when_onRequestDelete_is_supplied", () => {
    const sources = [buildSource({ id: "1", name: "Doc A" })];
    const { rerenderWith } = renderTable({ sources });
    expect(screen.queryByRole("button", { name: /eliminar doc a/i })).not.toBeInTheDocument();

    rerenderWith({ onRequestDelete: vi.fn() });
    expect(screen.getByRole("button", { name: /eliminar doc a/i })).toBeInTheDocument();
  });

  it("test_sources_table_delete_button_calls_onRequestDelete_with_the_rows_source_id", async () => {
    const user = userEvent.setup();
    const onRequestDelete = vi.fn();
    renderTable({
      sources: [buildSource({ id: "src-xyz", name: "Doc A" })],
      onRequestDelete,
    });

    await user.click(screen.getByRole("button", { name: /eliminar doc a/i }));

    expect(onRequestDelete).toHaveBeenCalledWith("src-xyz");
  });

  // Cell count history: 5 (Figma frame) -> 6 ("Formato") -> 7 (the
  // Tipo/Estado split). The onRequestDelete-additive contract itself is
  // unchanged at every step.
  it("test_sources_table_still_renders_exactly_seven_cells_per_row_when_onRequestDelete_is_omitted: SourceTableRow's own onRequestDelete-additive contract is unchanged", () => {
    renderTable({ sources: [buildSource()] });

    const row = screen.getByTestId("source-table-row");
    expect(within(row).getAllByRole("cell")).toHaveLength(7);
  });

  it("test_sources_table_renders_eight_cells_per_row_when_onRequestDelete_is_supplied", () => {
    renderTable({ sources: [buildSource()], onRequestDelete: vi.fn() });

    const row = screen.getByTestId("source-table-row");
    expect(within(row).getAllByRole("cell")).toHaveLength(8);
  });
});
