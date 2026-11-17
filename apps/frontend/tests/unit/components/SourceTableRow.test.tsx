/**
 * SourceTableRow.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger C.2 ("fuentes - row"), NORMALIZED by
 * `sources-table-column-normalization-and-sorting` to one fact per column.
 * See components/molecules/SourceTableRow.tsx for the current column mapping
 * and, in `SyncIndicator`, why the sync cell shows state without offering any
 * control over it.
 *
 * The old mapping packed TWO chips (source type + ingestion status) into the
 * "Sincronización" cell and let the "Estado" header label the Switch. This
 * file's positional assertions pin the replacement: "Tipo" and "Estado" are
 * now separate cells carrying one chip each, and "Sincronización" carries the
 * sync state — the header name and the data it labels finally agree.
 *
 * drive-shared-drive-sync (tasks 3.8-3.10): that cell used to hold a Switch
 * that was ALWAYS disabled because no backend field existed. One exists now,
 * so the cell became a READ-ONLY indicator rather than a live control: the
 * unit of synchronisation is the linked FOLDER, not the document, so a
 * per-row control would offer a per-document opt-out no requirement asks for.
 *
 * Spec requirement: tabla-de-fuentes-una-columna-un-hecho
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SourceTableRow } from "@/components/molecules/SourceTableRow";
import { failureReasonFor } from "@/components/molecules/SourceList";
import type { SourceSummary, SourceStatus, SourceType, SyncStatus } from "@/types/api";

/** The seven published values, in the order `types/api.ts` declares them. */
const SYNC_STATUS_ORDER: SyncStatus[] = [
  "not_synced",
  "pending",
  "synced",
  "suspended_by_move",
  "removed_in_drive",
  "access_lost",
  "ingestion_error",
];

function buildSource(overrides: Partial<SourceSummary> = {}): SourceSummary {
  return {
    id: "src-1",
    name: "Propuesta Comercial (PC-DEV-389)",
    type: "manual",
    status: "completed",
    chunk_count: 8,
    sync_status: "not_synced",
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

  // RENAMED from `..._sincronizacion_cell_holds_the_switch`
  // (drive-shared-drive-sync task 3.10). There is no Switch any more, so that
  // name was the first thing to become false — and a test name that lies is
  // worse than a missing test, because it reads as coverage.
  it("test_source_table_row_estado_cell_holds_the_status_chip_and_sincronizacion_cell_holds_the_sync_indicator", () => {
    renderRow(buildSource({ status: "processing", sync_status: "synced" }));

    const statusBadge = screen.getByTestId("status-badge-processing");
    const indicator = screen.getByTestId("sync-indicator");

    // "Estado" names the ingestion status — the field the status filter has
    // always filtered.
    expect(screen.getByTestId("estado-cell")).toContainElement(statusBadge);
    // "Sincronización" names the sync state, which now HAS a backing field.
    expect(screen.getByTestId("sincronizacion-cell")).toContainElement(indicator);
    expect(screen.getByTestId("estado-cell")).not.toContainElement(indicator);
  });

  it("test_source_table_row_renders_project_name_with_full_value_in_title", () => {
    renderRow(buildSource(), "Un Nombre De Proyecto Muy Largo Que Podría Truncarse");

    const cell = screen.getByTitle(
      "Un Nombre De Proyecto Muy Largo Que Podría Truncarse"
    );
    expect(cell).toBeInTheDocument();
  });

  // ---------------------------------------------------------------------------
  // Sincronización — a READ-ONLY indicator (drive-shared-drive-sync 3.8/3.9).
  //
  // RETIRED here, not renumbered: `..._switch_is_always_disabled_and_off`,
  // `..._switch_aria_label_names_the_source` and `..._switch_click_has_no_effect`
  // all asserted a `role="switch"` that no longer exists. Keeping a disabled
  // Switch would still advertise a per-document opt-out no requirement asks for:
  // THE UNIT OF SYNCHRONISATION IS THE FOLDER, not the document. The three are
  // replaced by the two below, which assert the same underlying property — the
  // cell cannot change anything — without pinning the control that used to
  // carry it.
  // ---------------------------------------------------------------------------

  it("test_sincronizacion_cell_shows_the_state_and_exposes_no_interactive_control", () => {
    renderRow(buildSource({ sync_status: "suspended_by_move" }));

    const cell = screen.getByTestId("sincronizacion-cell");

    // It COMMUNICATES the state...
    expect(cell).toHaveTextContent("Suspendida por movimiento");
    // ...and offers nothing that could change it. All three roles, because a
    // replacement built from a `<button>` or a `<input type=checkbox>` would
    // pass a check that only looked for "switch".
    expect(within(cell).queryByRole("switch")).toBeNull();
    expect(within(cell).queryByRole("button")).toBeNull();
    expect(within(cell).queryByRole("checkbox")).toBeNull();
    expect(cell.querySelector("input, button, select, textarea")).toBeNull();
  });

  // Scenario: los estados de sync son visualmente distinguibles.
  // ONE ROW PER VALUE, so the test scales to an eighth state without being
  // renamed — the predecessor said "the five states" and this set has seven.
  it.each<[SyncStatus, string]>([
    ["not_synced", "No sincronizada"],
    ["pending", "Pendiente"],
    ["synced", "Sincronizada"],
    ["suspended_by_move", "Suspendida por movimiento"],
    ["removed_in_drive", "Eliminada en Drive"],
    ["access_lost", "Acceso perdido"],
    ["ingestion_error", "Error de ingesta"],
  ])(
    "test_sincronizacion_cell_renders_a_distinct_accessible_label_per_state: %s -> %s",
    (syncStatus, label) => {
      renderRow(buildSource({ sync_status: syncStatus }));

      expect(screen.getByTestId("sincronizacion-cell")).toHaveTextContent(label);
    }
  );

  it("test_sincronizacion_cell_labels_are_all_different_from_each_other", () => {
    // The per-state rows above would ALL pass with seven identical labels if
    // each expectation were written against the same string. This one proves
    // the seven rendered texts are seven distinct texts.
    const rendered = SYNC_STATUS_ORDER.map((syncStatus) => {
      const { unmount } = renderRow(buildSource({ sync_status: syncStatus }));
      const text = screen.getByTestId("sincronizacion-cell").textContent ?? "";
      unmount();
      return text.trim();
    });

    expect(rendered).toHaveLength(7);
    expect(new Set(rendered).size).toBe(7);
  });

  it("test_sincronizacion_cell_never_shows_not_synced_for_a_missing_value", () => {
    // A response that predates the field must not be rendered as "No
    // sincronizada": that is a claim about the source we do not have.
    renderRow(buildSource({ sync_status: undefined }));

    const cell = screen.getByTestId("sincronizacion-cell");
    expect(cell).toHaveTextContent("Sin estado de sincronización");
    expect(cell).not.toHaveTextContent("No sincronizada");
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
    expect(within(cells[6]).getByTestId("sync-indicator")).toBeInTheDocument(); // Sincronización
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

// ---------------------------------------------------------------------------
// Failed row: the Estado chip opens a popover with the reason and the
// correlation id (resiliencia-throttling-embeddings, sources-management
// §fila-fallida-de-la-tabla-expone-motivo-y-codigo). The /sources page renders
// THIS row, and before this change it never showed why a source failed: only
// the legacy `SourceRow` in `SourceList.tsx` did.
//
// The panel is a Radix popover rendered through a PORTAL under `document.body`,
// so it escapes the table's `overflow-hidden`/`overflow-auto` boxes and does not
// stretch the 150 px Estado cell. That is why every query below goes through
// `screen`, never through the row container.
// ---------------------------------------------------------------------------

describe("SourceTableRow — failed row reason popover", () => {
  const FAILED_ID = "a1b2c3d4-e5f6-47a8-89ab-cdef01234567";

  /** Every code `_failure_code` can produce, plus its fallback. */
  const CLOSED_SET = [
    "parse_failed",
    "persistence_failed",
    "storage_failed",
    "timeout_failed",
    "orphaned",
    "drive_fetch_failed",
    "drive_too_large",
    "no_text_extracted",
    "enqueue_failed",
    "invalid_job_payload",
    "embedding_throttled",
    "unknown",
  ];

  function failedSource(failure_code: string | null): SourceSummary {
    return buildSource({
      id: FAILED_ID,
      name: "Contrato Marco",
      type: "google_drive",
      status: "failed",
      chunk_count: 0,
      failure_code,
    });
  }

  function chip() {
    return within(screen.getByTestId("estado-cell")).getByRole("button");
  }

  it("test_failed_row_status_chip_opens_reason_and_correlation_id_from_keyboard", async () => {
    const user = userEvent.setup();
    renderRow(failedSource("embedding_throttled"));

    // Tab reaches the chip: it is a real focusable control, not a hover target.
    await user.tab();
    expect(chip()).toHaveFocus();
    expect(screen.queryByTestId("failure-reason-panel")).toBeNull();

    await user.keyboard("{Enter}");
    const panel = screen.getByTestId("failure-reason-panel");
    expect(panel).toHaveTextContent(failureReasonFor("embedding_throttled"));
    expect(panel).toHaveTextContent(`Código: ${FAILED_ID.slice(0, 8)}`);
    // The full id stays available, as in the legacy row.
    expect(within(panel).getByTitle(FAILED_ID)).toBeInTheDocument();
    expect(chip()).toHaveAttribute("aria-expanded", "true");
    // Floating, not in flow: the panel lives OUTSIDE the table row, so the
    // table's overflow boxes cannot clip it and the row does not grow.
    expect(screen.getByTestId("source-table-row").contains(panel)).toBe(false);
    expect(document.body.contains(panel)).toBe(true);

    // Space opens it too, from the chip. Escape first closes it and hands
    // focus back to the chip.
    await user.keyboard("{Escape}");
    expect(screen.queryByTestId("failure-reason-panel")).toBeNull();
    expect(chip()).toHaveFocus();
    await user.keyboard(" ");
    expect(screen.getByTestId("failure-reason-panel")).toBeInTheDocument();
  });

  it("test_failed_row_reason_panel_opens_on_click_and_closes_on_escape_returning_focus", async () => {
    const user = userEvent.setup();
    renderRow(failedSource("embedding_throttled"));

    await user.click(chip());
    const panel = screen.getByTestId("failure-reason-panel");
    expect(chip()).toHaveAttribute("aria-expanded", "true");
    expect(chip()).toHaveAttribute("aria-controls", panel.id);
    expect(panel.id).not.toBe("");

    // Move focus off the chip first, so "returns focus" is something Escape
    // has to DO rather than a leftover of the click.
    panel.focus();
    expect(chip()).not.toHaveFocus();
    await user.keyboard("{Escape}");

    expect(screen.queryByTestId("failure-reason-panel")).toBeNull();
    expect(chip()).toHaveAttribute("aria-expanded", "false");
    expect(chip()).toHaveFocus();
  });

  it("test_failed_row_reason_panel_closes_on_a_second_click_and_on_an_outside_click", async () => {
    const user = userEvent.setup();
    renderRow(failedSource("parse_failed"));

    await user.click(chip());
    expect(screen.getByTestId("failure-reason-panel")).toBeInTheDocument();
    await user.click(chip());
    expect(screen.queryByTestId("failure-reason-panel")).toBeNull();

    await user.click(chip());
    // A click INSIDE the panel (e.g. to select the code) keeps it open...
    await user.click(screen.getByTestId("failure-reason-panel"));
    expect(screen.getByTestId("failure-reason-panel")).toBeInTheDocument();
    // ...and a pointer-down anywhere else closes it.
    await user.click(screen.getByTestId("tipo-cell"));
    expect(screen.queryByTestId("failure-reason-panel")).toBeNull();
  });

  it("test_failed_row_reason_popover_disappears_when_the_row_unmounts_while_open", async () => {
    // Filtering, sorting or paginating can unmount a row while its popover is
    // open. The portaled content lives under `document.body`, OUTSIDE the
    // row: it must go with the row, and nothing it attached may keep acting.
    const user = userEvent.setup();
    const { unmount } = renderRow(failedSource("parse_failed"));
    await user.click(chip());
    expect(screen.getByTestId("failure-reason-panel")).toBeInTheDocument();
    expect(document.querySelector("[data-radix-popper-content-wrapper]")).not.toBeNull();

    unmount();

    expect(screen.queryByTestId("failure-reason-panel")).toBeNull();
    expect(document.querySelector("[data-radix-popper-content-wrapper]")).toBeNull();
    // Nothing left behind reacts to the document: an outside pointer-down and
    // an Escape after unmount neither throw nor bring anything back.
    await user.pointer({ keys: "[MouseLeft]", target: document.body });
    await user.keyboard("{Escape}");
    expect(screen.queryByTestId("failure-reason-panel")).toBeNull();
    expect(document.body.style.pointerEvents).not.toBe("none");
  });

  it("test_failed_row_reason_trigger_has_accessible_name_and_never_shows_raw_text", async () => {
    const user = userEvent.setup();
    const RAW = "psycopg.errors.InternalError: Traceback at /app/src/ingest.py:411";
    // A field the contract does not have, carrying raw internals: the row must
    // render only what it maps, never whatever happens to be on the object.
    const source = {
      ...failedSource("some_future_code_the_frontend_never_learned"),
      error_message: RAW,
    } as SourceSummary;
    renderRow(source);

    const trigger = screen.getByRole("button", { name: /fallido/i });
    expect(trigger).toHaveAccessibleName(/motivo del fallo/i);
    expect(trigger).toHaveAccessibleName(/contrato marco/i);

    await user.click(trigger);
    expect(screen.getByTestId("failure-reason-panel")).toHaveTextContent(
      failureReasonFor(null)
    );
    // The popover is portaled, so the WHOLE document is checked, not the row.
    expect(document.body).not.toHaveTextContent(/psycopg|traceback|\/app\/src/i);
    expect(document.body).not.toHaveTextContent("some_future_code_the_frontend_never_learned");
  });

  it("test_non_failed_row_status_chip_is_not_interactive", () => {
    for (const status of ["completed", "processing", "queued", "pending_transcription"] as const) {
      const { unmount } = renderRow(buildSource({ status }));
      const cell = screen.getByTestId("estado-cell");

      expect(within(cell).queryByRole("button")).toBeNull();
      expect(cell.querySelector("[aria-expanded]")).toBeNull();
      expect(screen.queryByTestId("failure-reason-panel")).toBeNull();
      expect(within(screen.getByTestId("source-table-row")).getAllByRole("cell")).toHaveLength(7);
      unmount();
    }
  });

  it.each(CLOSED_SET)(
    "test_table_reason_panel_uses_the_shared_failure_reason_copy: %s",
    async (code) => {
      const user = userEvent.setup();
      renderRow(failedSource(code));

      await user.click(chip());

      expect(screen.getByTestId("failure-reason-panel-copy").textContent).toBe(
        failureReasonFor(code)
      );
    }
  );
});

// ---------------------------------------------------------------------------
// reintentar-fuentes-fallidas (task 2.2): the row's «Reintentar» icon button.
// Spec: sources-management §fila-fallida-reintentable-ofrece-reintentar,
//       §tabla-de-fuentes-una-columna-un-hecho ("con solo el reintento...").
// ---------------------------------------------------------------------------

describe("SourceTableRow — retry button (reintentar-fuentes-fallidas)", () => {
  const RETRYABLE_ID = "0f0e0d0c-0b0a-4908-8706-050403020100";

  function retryableSource(overrides: Partial<SourceSummary> = {}): SourceSummary {
    return buildSource({
      id: RETRYABLE_ID,
      name: "Manual de ventas",
      status: "failed",
      chunk_count: 0,
      failure_code: "orphaned",
      ...overrides,
    });
  }

  function renderWithActions(
    source: SourceSummary,
    props: {
      onRequestRetry?: (sourceId: string) => void;
      onRequestDelete?: (sourceId: string) => void;
      isRetrying?: boolean;
    }
  ) {
    return render(
      <table>
        <tbody>
          <SourceTableRow source={source} collectionName="Tienda Nube" {...props} />
        </tbody>
      </table>
    );
  }

  /** Any button whose accessible name STARTS with "Reintentar". */
  function retryButtons() {
    return screen.queryAllByRole("button", { name: /^Reintentar/ });
  }

  it("test_retryable_failed_row_shows_a_retry_button_named_after_the_document_and_passes_its_id", async () => {
    const user = userEvent.setup();
    const onRequestRetry = vi.fn();
    renderWithActions(retryableSource(), { onRequestRetry });

    // Named after the document, never a bare "Reintentar" (that name belongs to
    // the panel's collection-reload button).
    const button = screen.getByRole("button", { name: "Reintentar Manual de ventas" });
    expect(screen.queryByRole("button", { name: "Reintentar" })).toBeNull();
    // It lives in the Acciones cell (the 8th), not in Estado or Sincronización.
    const cells = within(screen.getByTestId("source-table-row")).getAllByRole("cell");
    expect(cells[7]).toContainElement(button);

    await user.click(button);
    expect(onRequestRetry).toHaveBeenCalledTimes(1);
    expect(onRequestRetry).toHaveBeenCalledWith(RETRYABLE_ID);
  });

  const NO_BUTTON_CASES: Array<[string, SourceSummary, boolean]> = [
    ["completed", retryableSource({ status: "completed", failure_code: null }), true],
    ["queued", retryableSource({ status: "queued", failure_code: null }), true],
    ["processing", retryableSource({ status: "processing", failure_code: null }), true],
    // A non-failed row carrying a retryable code (stale field) must not offer it either.
    ["queued with a retryable code", retryableSource({ status: "queued" }), true],
    ["failed parse_failed", retryableSource({ failure_code: "parse_failed" }), true],
    ["failed no_text_extracted", retryableSource({ failure_code: "no_text_extracted" }), true],
    ["failed invalid_job_payload", retryableSource({ failure_code: "invalid_job_payload" }), true],
    ["failed drive_fetch_failed", retryableSource({ failure_code: "drive_fetch_failed" }), true],
    ["failed drive_too_large", retryableSource({ failure_code: "drive_too_large" }), true],
    ["failed unknown", retryableSource({ failure_code: "unknown" }), true],
    ["failed with a null code", retryableSource({ failure_code: null }), true],
    ["failed retryable without onRequestRetry", retryableSource(), false],
  ];

  it.each(NO_BUTTON_CASES)(
    "test_no_retry_button_for_non_failed_rows_non_retryable_codes_or_without_onRequestRetry (%s)",
    (_label, source, withCallback) => {
      renderWithActions(source, {
        onRequestRetry: withCallback ? vi.fn() : undefined,
        // Delete is supplied so the Acciones cell EXISTS in every case: the
        // assertion is about the retry button, not about a missing column.
        onRequestDelete: vi.fn(),
      });
      expect(retryButtons()).toHaveLength(0);
      // Positive control: the cell the button would live in is rendered.
      expect(screen.getByRole("button", { name: `Eliminar ${source.name}` })).toBeInTheDocument();
    }
  );

  it("test_retry_button_is_disabled_with_a_spinner_while_the_row_is_retrying", async () => {
    const user = userEvent.setup();
    const onRequestRetry = vi.fn();
    renderWithActions(retryableSource(), { onRequestRetry, isRetrying: true });

    const button = screen.getByRole("button", { name: "Reintentar Manual de ventas" });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("aria-busy", "true");
    expect(within(button).getByTestId("retry-spinner")).toBeInTheDocument();

    await user.click(button);
    expect(onRequestRetry).not.toHaveBeenCalled();
  });

  it("test_retry_button_is_enabled_without_a_spinner_when_not_retrying", () => {
    renderWithActions(retryableSource(), { onRequestRetry: vi.fn(), isRetrying: false });

    const button = screen.getByRole("button", { name: "Reintentar Manual de ventas" });
    expect(button).toBeEnabled();
    expect(within(button).queryByTestId("retry-spinner")).toBeNull();
  });

  it("test_source_table_row_renders_eight_cells_when_only_onRequestRetry_is_supplied", () => {
    renderWithActions(retryableSource(), { onRequestRetry: vi.fn() });

    const cells = within(screen.getByTestId("source-table-row")).getAllByRole("cell");
    expect(cells).toHaveLength(8);
    expect(within(cells[7]).getByRole("button", { name: "Reintentar Manual de ventas" })).toBeInTheDocument();
    expect(within(cells[7]).queryByRole("button", { name: /eliminar/i })).toBeNull();
  });

  it("test_source_table_row_keeps_eight_cells_for_a_non_retryable_row_when_only_onRequestRetry_is_supplied", () => {
    // The header grows "Acciones" for the whole table, so a row without a retry
    // button must still render the (empty) 8th cell or the columns shift.
    renderWithActions(retryableSource({ status: "completed", failure_code: null }), {
      onRequestRetry: vi.fn(),
    });

    const cells = within(screen.getByTestId("source-table-row")).getAllByRole("cell");
    expect(cells).toHaveLength(8);
    expect(within(cells[7]).queryAllByRole("button")).toHaveLength(0);
  });

  it("test_retry_and_delete_share_the_acciones_cell_on_one_line", () => {
    renderWithActions(retryableSource(), { onRequestRetry: vi.fn(), onRequestDelete: vi.fn() });

    const cells = within(screen.getByTestId("source-table-row")).getAllByRole("cell");
    expect(cells).toHaveLength(8);
    const buttons = within(cells[7]).getAllByRole("button");
    expect(buttons.map((b) => b.getAttribute("aria-label"))).toEqual([
      "Reintentar Manual de ventas",
      "Eliminar Manual de ventas",
    ]);
    // One line: the two controls share a single non-wrapping flex row.
    expect(buttons[0].parentElement).toBe(buttons[1].parentElement);
    expect(buttons[0].parentElement).toHaveClass("flex-nowrap");
  });
});
