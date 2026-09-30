/**
 * DriveSyncEventsTable.test.tsx — Strict TDD (RED first).
 * drive-sync-event-log, unidades 6.3, 6.5, 6.11.
 *
 * POR QUÉ CADA ASERCIÓN ESTÁ ESCRITA SOBRE **FILAS** Y NO SOBRE EL DOCUMENTO.
 * Un test de "muestra las dos filas" que assertara por substring sobre todo el
 * documento pasa con UNA sola fila renderizada —el texto de la otra puede venir
 * del encabezado, del filtro o de un `title`—. Este ciclo lleva cinco hallazgos
 * de la misma familia (tests que no podían fallar), así que acá se cuenta la
 * cantidad de filas y se assertea el contenido DE CADA UNA en su posición.
 *
 * SEVERIDAD SIN COLOR. La aserción mira el **texto visible** de la celda de
 * severidad, no un `aria-label`: una etiqueta accesible invisible dejaría al
 * color como único canal para quien ve la pantalla, que es exactamente lo que
 * el requirement prohíbe. Un test que aceptara el `aria-label` pasaría con la
 * implementación incorrecta.
 *
 * LA FILA DE FILTROS USA `<td>`. Si usara `<th>`, cada columna aportaría DOS
 * `columnheader` al árbol de accesibilidad. La aserción compara la cantidad de
 * `columnheader` contra la cantidad de columnas, así que el mutante que cambia
 * `td` por `th` la duplica y el test se pone rojo.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { DriveSyncEventsTable } from "@/components/molecules/DriveSyncEventsTable";
import type { DriveSyncEventsStatus } from "@/components/molecules/DriveSyncEventsTable";
import { EVENT_COPY } from "@/lib/driveSyncEventCopy";
import type { DriveSyncEvent } from "@/types/api";

function buildEvent(overrides: Partial<DriveSyncEvent> = {}): DriveSyncEvent {
  return {
    id: "ev-1",
    seq: 1,
    run_id: "run-1",
    collection_id: "col-1",
    file_id: "drive-file-1",
    source_id: null,
    code: "dispatched",
    severity: "info",
    occurred_at: "2026-09-18T10:00:00Z",
    message: null,
    payload: {},
    file_name: null,
    ...overrides,
  };
}

const NOOP = () => {};

function renderTable(
  events: DriveSyncEvent[],
  onFileFilterChange = NOOP,
  collectionNames: Record<string, string> = { "col-1": "Tienda Nube" },
  status: DriveSyncEventsStatus = "ready"
) {
  return render(
    <DriveSyncEventsTable
      events={events}
      collectionNames={collectionNames}
      fileFilter=""
      onFileFilterChange={onFileFilterChange}
      status={status}
    />
  );
}

// ---------------------------------------------------------------------------
// lote-chico-rutas-y-errores U4 — "no hay eventos" es una afirmacion sobre los
// datos, y solo se puede hacer cuando los datos LLEGARON
// ---------------------------------------------------------------------------

const EMPTY_CLAIM = /No hay eventos de sincronización para mostrar/i;

describe("DriveSyncEventsTable — the empty claim needs data", () => {
  it("test_drive_sync_events_table_renders_a_loading_row_instead_of_the_empty_state_while_loading", () => {
    renderTable([], NOOP, undefined, "loading");

    const row = screen.getByTestId("drive-sync-events-loading-row");
    expect(row).toHaveTextContent("Cargando…");
    expect(within(row).getByRole("status")).toBeInTheDocument();
    expect(screen.queryByText(EMPTY_CLAIM)).not.toBeInTheDocument();
    expect(screen.queryByTestId("drive-sync-events-empty-row")).not.toBeInTheDocument();
  });

  it("test_drive_sync_events_table_makes_no_empty_claim_when_the_page_failed", () => {
    renderTable([], NOOP, undefined, "error");

    expect(screen.getByTestId("drive-sync-events-error-row")).toBeInTheDocument();
    expect(screen.queryByText(EMPTY_CLAIM)).not.toBeInTheDocument();
    expect(screen.queryByTestId("drive-sync-events-loading-row")).not.toBeInTheDocument();
  });

  it("test_drive_sync_events_table_claims_empty_only_when_ready", () => {
    renderTable([], NOOP, undefined, "ready");

    expect(screen.getByTestId("drive-sync-events-empty-row")).toHaveTextContent(EMPTY_CLAIM);
    expect(screen.queryByTestId("drive-sync-events-loading-row")).not.toBeInTheDocument();
  });

  it("test_drive_sync_events_table_keeps_rows_it_already_has_whatever_the_status", () => {
    // A failed background refetch keeps its data (TanStack): hiding rows the
    // user is reading would be a second kind of lie.
    renderTable([buildEvent()], NOOP, undefined, "error");
    expect(screen.getAllByTestId("drive-sync-event-row")).toHaveLength(1);
  });
});

// ---------------------------------------------------------------------------
// 6.5 — las dos filas, en orden cronológico descendente
// ---------------------------------------------------------------------------

describe("DriveSyncEventsTable — el log muestra la historia entera", () => {
  it("test_drive_sync_log_shows_both_the_failure_and_the_recovery_rows", () => {
    const failure = buildEvent({
      id: "ev-fail",
      seq: 7,
      code: "fetch_failed",
      severity: "error",
      occurred_at: "2026-09-18T09:00:00Z",
      message: "Drive respondió 500",
    });
    const recovery = buildEvent({
      id: "ev-ok",
      seq: 9,
      code: "dispatched",
      severity: "info",
      occurred_at: "2026-09-18T11:30:00Z",
    });

    // El servidor entrega más recientes primero; la tabla renderiza lo que recibe.
    renderTable([recovery, failure]);

    const rows = screen.getAllByTestId("drive-sync-event-row");
    // Las DOS: es un log, no una lista de problemas abiertos.
    expect(rows).toHaveLength(2);
    // Y en ese orden: la recuperación arriba, el fallo abajo.
    expect(within(rows[0]).getByText(EVENT_COPY.dispatched)).toBeInTheDocument();
    expect(within(rows[1]).getByText(EVENT_COPY.fetch_failed)).toBeInTheDocument();
    expect(within(rows[1]).getByText("Drive respondió 500")).toBeInTheDocument();
  });

  it("test_drive_sync_log_renders_the_moment_in_utc_and_the_file_of_each_row", () => {
    renderTable([
      buildEvent({ occurred_at: "2026-09-18T09:05:00Z", file_id: "drive-file-42" }),
    ]);

    const [row] = screen.getAllByTestId("drive-sync-event-row");
    expect(within(row).getByText("18/09/2026 09:05")).toBeInTheDocument();
    expect(within(row).getByText("drive-file-42")).toBeInTheDocument();
    expect(within(row).getByText("Tienda Nube")).toBeInTheDocument();
  });

  it("test_drive_sync_log_file_column_shows_the_name_with_the_drive_id_as_secondary", () => {
    renderTable([
      buildEvent({
        id: "ev-2",
        file_id: "drive-file-42",
        file_name: "acuerdo.docx",
        payload: { file_name: "acuerdo.docx", content_hash: "abc123" },
      }),
      buildEvent({ id: "ev-1", file_id: "drive-file-7", file_name: null }),
    ]);

    const rows = screen.getAllByTestId("drive-sync-event-row");
    expect(rows).toHaveLength(2);

    // Column order is fixed by `COLUMNS`: 1 = Archivo, 5 = Mensaje.
    const named = within(rows[0]).getAllByRole("cell");
    const name = within(named[1]).getByText("acuerdo.docx");
    const id = within(named[1]).getByText("drive-file-42");
    // Two elements, not one string: the ID is a secondary line of its own.
    expect(name).not.toBe(id);
    expect(name.contains(id)).toBe(false);

    // The payload line still renders, but without repeating the name.
    expect(named[5].textContent).toContain("content_hash: abc123");
    expect(named[5].textContent).not.toContain("file_name:");

    // Without a name the ID is the only text, exactly as before.
    const unnamed = within(rows[1]).getAllByRole("cell");
    expect(unnamed[1].textContent).toBe("drive-file-7");
  });

  it("test_drive_sync_log_collection_column_names_each_rows_own_collection", () => {
    // Con varias colecciones elegidas la columna deja de ser una constante: cada
    // fila nombra LA SUYA (D6). Y un id sin nombre conocido cae al id, nunca a
    // un vacío ni al nombre de otra fila.
    renderTable(
      [
        buildEvent({ id: "ev-a", seq: 3, collection_id: "col-a" }),
        buildEvent({ id: "ev-b", seq: 2, collection_id: "col-b" }),
        buildEvent({ id: "ev-c", seq: 1, collection_id: "col-c" }),
      ],
      NOOP,
      { "col-a": "Tienda Nube", "col-b": "Manuales" }
    );

    const rows = screen.getAllByTestId("drive-sync-event-row");
    expect(rows).toHaveLength(3);
    // Column order is fixed by `COLUMNS`: 2 = Colección.
    const collectionCell = (row: HTMLElement) => within(row).getAllByRole("cell")[2];
    expect(collectionCell(rows[0]).textContent).toBe("Tienda Nube");
    expect(collectionCell(rows[1]).textContent).toBe("Manuales");
    expect(collectionCell(rows[2]).textContent).toBe("col-c");
  });

  it("test_drive_sync_log_marks_an_unattributed_event_as_outside_every_linked_folder", () => {
    // `collection_id: null` significa UNA cosa y sólo una: el archivo no cae bajo
    // ninguna carpeta vinculada. Pintar ahí el nombre de la colección activa
    // sería afirmar lo contrario de lo que el evento dice.
    renderTable([
      buildEvent({ code: "unattributed", severity: "warning", collection_id: null }),
    ]);
    const [row] = screen.getAllByTestId("drive-sync-event-row");
    expect(within(row).queryByText("Tienda Nube")).not.toBeInTheDocument();
    expect(within(row).getByText("Fuera de toda carpeta vinculada")).toBeInTheDocument();
  });

  it("test_change_isolated_copy_never_claims_the_file_is_outside_every_linked_folder", () => {
    // `change_isolated` tambien viaja sin coleccion, pero por otra razon: la
    // atribucion FALLO, asi que no se sabe si el archivo cae bajo una carpeta
    // vinculada. Ni el rotulo del codigo ni la celda de Coleccion pueden
    // afirmar "fuera de toda carpeta vinculada" (drive-sync-event-log
    // §el-evento-change-isolated-publica-un-diagnostico-cerrado).
    renderTable([
      buildEvent({
        code: "change_isolated",
        severity: "error",
        collection_id: null,
        file_name: "acta.docx",
        message:
          "No se pudo resolver la carpeta del archivo; el cambio se omite hasta que vuelva a cambiar.",
        payload: { stage: "attribution", error_class: "DriveNotFound" },
      }),
    ]);
    const [row] = screen.getAllByTestId("drive-sync-event-row");

    expect(EVENT_COPY.change_isolated).toBe(
      "Cambio omitido: no se pudo atribuir a una colección; se reintenta con su próximo cambio en Drive"
    );
    expect(within(row).getByText(EVENT_COPY.change_isolated)).toBeInTheDocument();
    expect(row.textContent).not.toMatch(/fuera de toda carpeta/i);
    expect(row.textContent).not.toMatch(/no se sincroniza/i);
    // Y tampoco nombra una coleccion: la celda no inventa la que fallo resolver.
    expect(within(row).queryByText("Tienda Nube")).not.toBeInTheDocument();
  });

  it("test_drive_sync_log_renders_an_empty_state_row_without_losing_the_filters", () => {
    renderTable([]);
    expect(screen.queryAllByTestId("drive-sync-event-row")).toHaveLength(0);
    expect(screen.getByTestId("drive-sync-events-empty-row")).toBeInTheDocument();
    // El control de filtro sigue montado: es la única salida de un filtro que no matcheó.
    expect(screen.getByLabelText(/Filtrar por Archivo/i)).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// 6.5 — la severidad se lee sin color
// ---------------------------------------------------------------------------

describe("DriveSyncEventsTable — severidad", () => {
  it("test_drive_sync_log_severity_is_readable_without_colour", () => {
    renderTable([
      buildEvent({ id: "a", code: "dispatched", severity: "info" }),
      buildEvent({ id: "b", code: "name_collision", severity: "warning" }),
      buildEvent({ id: "c", code: "access_lost", severity: "error" }),
    ]);

    const rows = screen.getAllByTestId("drive-sync-event-row");
    const labels = rows.map((row) =>
      within(row).getByTestId("drive-sync-event-severity").textContent?.trim()
    );

    // TEXTO VISIBLE, no `aria-label`: `textContent` sólo ve lo que se renderiza
    // como contenido, así que un mutante que moviera la etiqueta a un atributo
    // accesible dejaría estas tres cadenas vacías.
    expect(labels).toEqual(["Información", "Advertencia", "Error"]);
    expect(new Set(labels).size).toBe(3);
  });
});

// ---------------------------------------------------------------------------
// 6.3 — la forma copiada de `Sources*`
// ---------------------------------------------------------------------------

describe("DriveSyncEventsTable — la forma de la tabla", () => {
  it("test_drive_sync_log_filter_row_does_not_duplicate_the_column_headers", () => {
    renderTable([buildEvent()]);

    const table = screen.getByRole("table");
    const headers = within(table).getAllByRole("columnheader");
    // Una sola fila de `columnheader`: la de filtros va con `<td>`.
    expect(headers.map((h) => h.textContent?.trim())).toEqual([
      "Momento",
      "Archivo",
      "Colección",
      "Evento",
      "Severidad",
      "Mensaje",
    ]);
  });

  it("test_drive_sync_log_declares_the_fixed_chronological_order_on_the_moment_column", () => {
    renderTable([buildEvent()]);
    const table = screen.getByRole("table");
    const headers = within(table).getAllByRole("columnheader");

    // El orden lo fija el índice keyset del servidor `(occurred_at DESC, seq
    // DESC)` y el endpoint NO acepta parámetro de orden: `aria-sort` declara el
    // hecho, y no hay botón porque no hay nada que alternar.
    expect(headers[0]).toHaveAttribute("aria-sort", "descending");
    for (const header of headers.slice(1)) {
      expect(header).not.toHaveAttribute("aria-sort");
    }
  });

  it("test_drive_sync_log_file_filter_reports_upward", async () => {
    const onFileFilterChange = vi.fn();
    renderTable([buildEvent()], onFileFilterChange);

    await userEvent.type(screen.getByLabelText(/Filtrar por Archivo/i), "x");
    expect(onFileFilterChange).toHaveBeenCalledWith("x");
  });
});

// ---------------------------------------------------------------------------
// 6.11 — `message` y `payload` son entrada de un tercero
// ---------------------------------------------------------------------------

describe("DriveSyncEventsTable — seguridad de render", () => {
  it("test_drive_sync_log_renders_third_party_text_as_text_not_as_markup", () => {
    // Un nombre de archivo de Drive puede ser cualquier cosa; acá es markup.
    //
    // El nombre viaja en `file_name` del evento (celda Archivo) y otra clave de
    // payload lleva markup propio: la línea de payload ya no muestra
    // `file_name`, así que el markup del payload tiene que venir de otra clave
    // para que este test siga mirando las dos superficies.
    const hostile = '<img src=x onerror="alert(1)">';
    const hostileName = '<script>alert(2)</script>';
    renderTable([
      buildEvent({
        message: hostile,
        file_name: hostileName,
        payload: { file_name: hostileName, final_name: '<b>alert(3)</b>' },
      }),
    ]);

    const [row] = screen.getAllByTestId("drive-sync-event-row");
    expect(within(row).getByText(hostile)).toBeInTheDocument();
    expect(within(row).getByText(hostileName)).toBeInTheDocument();
    expect(within(row).getByText('final_name: <b>alert(3)</b>')).toBeInTheDocument();
    expect(row.querySelector("img")).toBeNull();
    expect(row.querySelector("script")).toBeNull();
    expect(row.querySelector("b")).toBeNull();
  });
});
