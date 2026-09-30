/**
 * DriveSyncEventsTableSection.test.tsx — Strict TDD (RED first).
 * drive-sync-event-log, unidades 6.3 / 6.4 / 6.7.
 *
 * EL PAGINADOR NO PUEDE SER `TablePagination` Y ESTE ES EL TEST QUE LO FIJA.
 * `TablePagination` renderiza "N - M de TOTAL" con `paginationRangeLabel()` y
 * pide `pageCount` + `totalItems`; el endpoint de la bitácora **no devuelve
 * total** —un `COUNT(*)` sobre la tabla más grande del sistema es justo la
 * consulta que se degrada— así que cualquier total que apareciera acá sería un
 * número inventado. La aserción busca la forma "de <número>" y falla si alguien
 * cablea el componente de `Sources` de vuelta. Desviación declarada del brief
 * en `apply-progress.md`.
 *
 * El corte es por KEYSET: "más antiguos" avanza con el cursor opaco y "más
 * recientes" vuelve. No hay número de página porque no hay forma honesta de
 * saber cuántas hay.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { DriveSyncEventsTableSection } from "@/components/molecules/DriveSyncEventsTableSection";
import type { DriveSyncEventsStatus } from "@/components/molecules/DriveSyncEventsTable";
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

interface Overrides {
  events?: DriveSyncEvent[];
  hasOlderPage?: boolean;
  hasNewerPage?: boolean;
  onOlderPage?: () => void;
  onNewerPage?: () => void;
  onPageSizeChange?: (size: number) => void;
  unattributed?: boolean;
  onUnattributedChange?: (value: boolean) => void;
  status?: DriveSyncEventsStatus;
}

function renderSection(overrides: Overrides = {}) {
  return render(
    <DriveSyncEventsTableSection
      events={overrides.events ?? [buildEvent()]}
      collectionNames={{ "col-1": "Tienda Nube" }}
      fileFilter=""
      onFileFilterChange={() => {}}
      pageSize={50}
      onPageSizeChange={overrides.onPageSizeChange ?? (() => {})}
      hasOlderPage={overrides.hasOlderPage ?? false}
      hasNewerPage={overrides.hasNewerPage ?? false}
      onOlderPage={overrides.onOlderPage ?? (() => {})}
      onNewerPage={overrides.onNewerPage ?? (() => {})}
      unattributed={overrides.unattributed ?? false}
      onUnattributedChange={overrides.onUnattributedChange ?? (() => {})}
      status={overrides.status ?? "ready"}
    />
  );
}

describe("DriveSyncEventsTableSection — status reaches the table", () => {
  it("test_drive_sync_events_section_passes_the_loading_status_to_the_table", () => {
    renderSection({ events: [], status: "loading" });
    expect(screen.getByTestId("drive-sync-events-loading-row")).toBeInTheDocument();
    expect(
      screen.queryByText(/No hay eventos de sincronización para mostrar/i)
    ).not.toBeInTheDocument();
  });
});

describe("DriveSyncEventsTableSection — paginación keyset", () => {
  it("test_drive_sync_log_pager_never_shows_an_invented_total", () => {
    renderSection({ hasOlderPage: true });
    // La forma de `paginationRangeLabel`: "1 - 50 de 120".
    expect(screen.queryByText(/\bde\s+\d+/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Filas por página/i)).not.toBeInTheDocument();
  });

  it("test_drive_sync_log_older_page_button_is_disabled_without_a_continuation_cursor", () => {
    renderSection({ hasOlderPage: false });
    expect(screen.getByRole("button", { name: /más antiguos/i })).toBeDisabled();
  });

  it("test_drive_sync_log_older_page_button_advances_with_the_cursor", async () => {
    const onOlderPage = vi.fn();
    renderSection({ hasOlderPage: true, onOlderPage });
    await userEvent.click(screen.getByRole("button", { name: /más antiguos/i }));
    expect(onOlderPage).toHaveBeenCalledTimes(1);
  });

  it("test_drive_sync_log_newer_page_button_is_disabled_on_the_first_page", async () => {
    const onNewerPage = vi.fn();
    const { rerender } = renderSection({ hasNewerPage: false, onNewerPage });
    expect(screen.getByRole("button", { name: /más recientes/i })).toBeDisabled();

    rerender(
      <DriveSyncEventsTableSection
        events={[buildEvent()]}
        collectionNames={{ "col-1": "Tienda Nube" }}
        fileFilter=""
        onFileFilterChange={() => {}}
        pageSize={50}
        onPageSizeChange={() => {}}
        hasOlderPage={false}
        hasNewerPage
        onOlderPage={() => {}}
        onNewerPage={onNewerPage}
        unattributed={false}
        onUnattributedChange={() => {}}
        status="ready"
      />
    );
    await userEvent.click(screen.getByRole("button", { name: /más recientes/i }));
    expect(onNewerPage).toHaveBeenCalledTimes(1);
  });

  it("test_drive_sync_log_page_size_select_reports_a_number", async () => {
    const onPageSizeChange = vi.fn();
    renderSection({ onPageSizeChange });
    await userEvent.selectOptions(
      screen.getByLabelText(/Eventos por página/i),
      "25"
    );
    // Número, no cadena: viaja como `limit` a la URL y el esquema del endpoint
    // rechaza cualquier otra cosa con 422.
    expect(onPageSizeChange).toHaveBeenCalledWith(25);
  });

  it("test_drive_sync_log_section_renders_exactly_one_table", () => {
    renderSection({ events: [buildEvent(), buildEvent({ id: "ev-2" })] });
    expect(screen.getAllByRole("table")).toHaveLength(1);
  });
});

// ---------------------------------------------------------------------------
// Corrección del review, U1 — el bucket sin colección tiene que ser alcanzable
// ---------------------------------------------------------------------------

describe("DriveSyncEventsTableSection — el bucket fuera de toda carpeta vinculada", () => {
  it("test_drive_sync_log_offers_the_bucket_outside_every_linked_folder", async () => {
    // `unattributed`, `cursor_held` y `budget_starved` se emiten SIN colección,
    // así que el listado de la colección no puede devolverlos nunca. Sin este
    // control, la rama de la tabla que pinta "Fuera de toda carpeta vinculada"
    // es código muerto: su test fabrica el evento y por eso pasa igual.
    const onUnattributedChange = vi.fn();
    renderSection({ onUnattributedChange });

    const toggle = screen.getByLabelText(/Fuera de toda carpeta vinculada/i);
    expect(toggle).not.toBeChecked();

    await userEvent.click(toggle);
    expect(onUnattributedChange).toHaveBeenCalledWith(true);
  });

  it("test_drive_sync_log_bucket_toggle_reflects_the_requested_bucket", () => {
    // El control refleja lo que se PIDIÓ, no lo que el usuario tocó: la
    // pantalla es la dueña del estado y reinicia la pila de cursores al
    // cambiarlo, porque un cursor tomado en un bucket apunta a una posición de
    // otra secuencia.
    renderSection({ unattributed: true });
    expect(screen.getByLabelText(/Fuera de toda carpeta vinculada/i)).toBeChecked();
  });
});
