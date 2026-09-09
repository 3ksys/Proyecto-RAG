/**
 * SourceTableRow.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger C.2 ("fuentes - row"), NORMALIZED by
 * `sources-table-column-normalization-and-sorting` to one fact per column.
 * See components/molecules/SourceTableRow.tsx for the current column mapping
 * and why the Switch is still always disabled.
 *
 * The old mapping packed TWO chips (source type + ingestion status) into the
 * "Sincronización" cell and let the "Estado" header label the Switch. This
 * file's positional assertions pin the replacement: "Tipo" and "Estado" are
 * now separate cells carrying one chip each, and "Sincronización" is the
 * Switch — the header name and the data it labels finally agree.
 *
 * Spec requirement: tabla-de-fuentes-una-columna-un-hecho
 */

import { describe, it, expect } from "vitest";
import { render, screen, within } from "@testing-library/react";
import { SourceTableRow } from "@/components/molecules/SourceTableRow";
import type { SourceSummary, SourceStatus, SourceType } from "@/types/api";

function buildSource(overrides: Partial<SourceSummary> = {}): SourceSummary {
  return {
    id: "src-1",
    name: "Propuesta Comercial (PC-DEV-389)",
    type: "manual",
    status: "completed",
    chunk_count: 8,
    ...overrides,
  };
}

/** Every row is real tabular data — wrap it the way its future C.1
 * consumer will, instead of asserting on an orphan <tr>. */
function renderRow(source: SourceSummary, collectionName = "Tienda Nube") {
  return render(
    <table>
      <tbody>
        <SourceTableRow source={source} collectionName={collectionName} />
      </tbody>
    </table>
  );
}

describe("SourceTableRow", () => {
  it("test_source_table_row_renders_documento_proyecto_and_fragmentos", () => {
    renderRow(buildSource({ name: "Doc A", chunk_count: 8 }), "Tienda Nube");

    expect(screen.getByText("Doc A")).toBeInTheDocument();
    expect(screen.getByText("Tienda Nube")).toBeInTheDocument();
    expect(screen.getByTestId("chunk-count")).toHaveTextContent("8");
  });

  it("test_source_table_row_renders_em_dash_for_zero_chunks", () => {
    renderRow(buildSource({ chunk_count: 0 }));

    expect(screen.getByTestId("chunk-count")).toHaveTextContent("—");
  });

  it("test_source_table_row_renders_type_chip_in_tipo_cell", () => {
    renderRow(buildSource({ type: "google_drive" }));

    const badge = screen.getByTestId("type-badge-google_drive");
    expect(badge).toHaveTextContent("Google Drive");
    // The chip lives under its OWN header now, not packed next to the status
    // chip under "Sincronización".
    expect(screen.getByTestId("tipo-cell")).toContainElement(badge);
  });

  // Scenario: cada uno de los 5 tipos de fuente se etiqueta correctamente
  // _Verificación vitest:_ test_source_table_row_renders_every_source_type_label
  it.each<[SourceType, string]>([
    ["google_drive", "Google Drive"],
    ["openproject", "OpenProject"],
    ["transcript", "Transcript"],
    ["video", "Video"],
    ["manual", "Manual"],
  ])(
    "test_source_table_row_renders_every_source_type_label: %s -> %s",
    (type, label) => {
      renderRow(buildSource({ type }));
      expect(screen.getByTestId(`type-badge-${type}`)).toHaveTextContent(label);
    }
  );

  // Scenario: cada uno de los 5 estados de ingesta se etiqueta correctamente
  // _Verificación vitest:_ test_source_table_row_renders_every_status_label
  it.each<[SourceStatus, string]>([
    ["completed", "Completado"],
    ["failed", "Fallido"],
    ["processing", "Procesando"],
    ["queued", "En cola"],
    ["pending_transcription", "Transcripción pendiente"],
  ])(
    "test_source_table_row_renders_every_status_label: %s -> %s",
    (status, label) => {
      renderRow(buildSource({ status }));
      expect(screen.getByTestId(`status-badge-${status}`)).toHaveTextContent(label);
    }
  );

  it("test_source_table_row_renders_type_and_status_chips_in_separate_cells", () => {
    // Pins the NORMALIZED column mapping. The predecessor of this test
    // (`test_source_table_row_renders_both_type_and_status_chips_together`)
    // asserted the opposite — both chips in ONE "Sincronización" cell — and
    // is retired here, not merely renumbered: that shape is exactly what made
    // the toolbar's "Estado" filter appear to filter a column it did not
    // label.
    renderRow(buildSource({ type: "video", status: "failed" }));

    const typeBadge = screen.getByTestId("type-badge-video");
    const statusBadge = screen.getByTestId("status-badge-failed");

    expect(screen.getByTestId("tipo-cell")).toContainElement(typeBadge);
    expect(screen.getByTestId("estado-cell")).toContainElement(statusBadge);
    expect(screen.getByTestId("tipo-cell")).not.toContainElement(statusBadge);
    expect(screen.getByTestId("estado-cell")).not.toContainElement(typeBadge);
  });

  it("test_source_table_row_estado_cell_holds_the_status_chip_and_sincronizacion_cell_holds_the_switch", () => {
    renderRow(buildSource({ status: "processing" }));

    const statusBadge = screen.getByTestId("status-badge-processing");
    const toggle = screen.getByTestId("sync-toggle");

    // "Estado" names the ingestion status — the field the status filter has
    // always filtered.
    expect(screen.getByTestId("estado-cell")).toContainElement(statusBadge);
    // "Sincronización" names the Switch, which IS whether sync is active.
    expect(screen.getByTestId("sincronizacion-cell")).toContainElement(toggle);
    expect(screen.getByTestId("estado-cell")).not.toContainElement(toggle);
  });

  it("test_source_table_row_renders_project_name_with_full_value_in_title", () => {
    renderRow(buildSource(), "Un Nombre De Proyecto Muy Largo Que Podría Truncarse");

    const cell = screen.getByTitle(
      "Un Nombre De Proyecto Muy Largo Que Podría Truncarse"
    );
    expect(cell).toBeInTheDocument();
  });

  // ---------------------------------------------------------------------------
  // Scenario: el Switch de sincronización se renderiza siempre deshabilitado
  // _Verificación vitest:_ test_source_table_row_switch_is_always_disabled_and_off
  // ---------------------------------------------------------------------------

  it("test_source_table_row_switch_is_always_disabled_and_off", () => {
    renderRow(buildSource({ name: "Fuente sin sync" }));

    const toggle = screen.getByRole("switch", {
      name: /sincronización automática/i,
    });
    expect(toggle).toBeDisabled();
    expect(toggle).toHaveAttribute("aria-checked", "false");
  });

  it("test_source_table_row_switch_aria_label_names_the_source", () => {
    renderRow(buildSource({ name: "Reporte Anual" }));

    expect(
      screen.getByRole("switch", { name: /reporte anual/i })
    ).toBeInTheDocument();
  });

  it("test_source_table_row_switch_click_has_no_effect", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderRow(buildSource());

    const toggle = screen.getByTestId("sync-toggle");
    await user.click(toggle);

    // Still off — a disabled control cannot flip, and there is no handler
    // that would flip it even if it could.
    expect(toggle).toHaveAttribute("aria-checked", "false");
    expect(toggle).toBeDisabled();
  });

  // Cell count history, so the number is never just bumped silently: 5 (the
  // Figma-verified frame) -> 6 ("Formato", a product addition) -> 7 (this
  // change split the old two-chip "Sincronización" cell into "Tipo" and
  // "Estado"). 8 with "Acciones". The test NAME carries the number for the
  // same reason: a name saying "six" while asserting seven is the
  // prose-that-lies pattern this repo keeps paying for.
  it("test_source_table_row_renders_as_a_table_row_with_seven_cells", () => {
    const { container } = renderRow(buildSource());
    const row = screen.getByTestId("source-table-row");

    expect(row.tagName).toBe("TR");
    expect(within(row).getAllByRole("cell")).toHaveLength(7);
    // Sanity: it actually landed inside the <table> fixture, not detached.
    expect(container.querySelector("table tbody tr")).toBe(row);
  });

  it("test_source_table_row_renders_eight_cells_when_onRequestDelete_is_supplied", () => {
    render(
      <table>
        <tbody>
          <SourceTableRow
            source={buildSource()}
            collectionName="Tienda Nube"
            onRequestDelete={() => undefined}
          />
        </tbody>
      </table>
    );

    const row = screen.getByTestId("source-table-row");
    expect(within(row).getAllByRole("cell")).toHaveLength(8);
  });

  it("test_source_table_row_places_every_fact_in_its_own_positional_cell", () => {
    // Positional, deliberately: the whole point of this change is that the
    // Nth header labels the Nth fact. Every value below is distinguishable
    // from every other, so a swapped pair cannot pass by coincidence.
    render(
      <table>
        <tbody>
          <SourceTableRow
            source={buildSource({
              name: "Contrato Marco",
              format_label: "PDF Document",
              chunk_count: 42,
              type: "google_drive",
              status: "failed",
            })}
            collectionName="Tienda Nube"
            onRequestDelete={() => undefined}
          />
        </tbody>
      </table>
    );

    const cells = within(screen.getByTestId("source-table-row")).getAllByRole("cell");

    expect(cells).toHaveLength(8);
    expect(cells[0]).toHaveTextContent("Contrato Marco"); // Documento
    expect(cells[1]).toHaveTextContent("PDF Document"); // Formato
    expect(cells[2]).toHaveTextContent("Tienda Nube"); // Proyecto
    expect(cells[3]).toHaveTextContent("42"); // Fragmentos
    expect(cells[4]).toHaveTextContent("Google Drive"); // Tipo
    expect(cells[5]).toHaveTextContent("Fallido"); // Estado
    expect(within(cells[6]).getByTestId("sync-toggle")).toBeInTheDocument(); // Sincronización
    expect(
      within(cells[7]).getByRole("button", { name: /eliminar contrato marco/i })
    ).toBeInTheDocument(); // Acciones
  });

  it("test_source_table_row_tags_the_row_with_the_source_id", () => {
    renderRow(buildSource({ id: "src-xyz" }));

    expect(screen.getByTestId("source-table-row")).toHaveAttribute(
      "data-source-id",
      "src-xyz"
    );
  });
});

// ---------------------------------------------------------------------------
// Formato — product addition (requested by the user during the dev smoke
// test), NOT part of the verified Figma column mapping above. Placed right
// after "Documento" (see module docstring's DEVIATION note).
// ---------------------------------------------------------------------------

describe("SourceTableRow — Formato (product addition, not in the Figma frame)", () => {
  it("test_source_table_row_renders_the_backend_supplied_format_label", () => {
    renderRow(buildSource({ format_label: "PDF Document" }));

    expect(screen.getByTestId("format-cell")).toHaveTextContent("PDF Document");
  });

  it("test_source_table_row_renders_an_explained_empty_state_when_format_label_is_null: connector sources have no content_type at all", () => {
    renderRow(buildSource({ format_label: null }));

    const cell = screen.getByTestId("format-cell");
    // An explained empty state, never a blank cell or the literal "undefined".
    expect(cell).not.toHaveTextContent("undefined");
    expect(cell.textContent?.trim()).not.toBe("");
    expect(cell).toHaveAttribute("title");
    expect(cell.getAttribute("title")).not.toBe("");
  });

  it("test_source_table_row_renders_the_same_explained_empty_state_when_format_label_is_omitted: backend always sends the key, but the cell must degrade safely if a caller omits it too", () => {
    renderRow(buildSource());

    const cell = screen.getByTestId("format-cell");
    expect(cell).not.toHaveTextContent("undefined");
    expect(cell.textContent?.trim()).not.toBe("");
  });

  it("test_source_table_row_renders_format_as_the_second_cell_right_after_documento", () => {
    renderRow(buildSource({ format_label: "CSV Document" }));

    const row = screen.getByTestId("source-table-row");
    const cells = within(row).getAllByRole("cell");
    expect(cells[0]).toHaveTextContent("Propuesta Comercial (PC-DEV-389)");
    expect(cells[1]).toHaveTextContent("CSV Document");
  });
});
