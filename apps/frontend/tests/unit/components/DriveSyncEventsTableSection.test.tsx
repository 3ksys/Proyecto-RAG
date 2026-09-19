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
}

function renderSection(overrides: Overrides = {}) {
  return render(
    <DriveSyncEventsTableSection
      events={overrides.events ?? [buildEvent()]}
      collectionName="Tienda Nube"
      fileFilter=""
      onFileFilterChange={() => {}}
      pageSize={50}
      onPageSizeChange={overrides.onPageSizeChange ?? (() => {})}
      hasOlderPage={overrides.hasOlderPage ?? false}
      hasNewerPage={overrides.hasNewerPage ?? false}
      onOlderPage={overrides.onOlderPage ?? (() => {})}
      onNewerPage={overrides.onNewerPage ?? (() => {})}
    />
  );
}

describe("DriveSyncEventsTableSection — paginación keyset", () => {
  it("test_drive_sync_log_pager_never_shows_an_invented_total", () => {
    renderSection({ hasOlderPage: true });
    // La forma de `paginationRangeLabel`: "1 - 50 de 120".
    expect(screen.queryByText(/\bde\s+\d+/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Rows por página/i)).not.toBeInTheDocument();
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
        collectionName="Tienda Nube"
        fileFilter=""
        onFileFilterChange={() => {}}
        pageSize={50}
        onPageSizeChange={() => {}}
        hasOlderPage={false}
        hasNewerPage
        onOlderPage={() => {}}
        onNewerPage={onNewerPage}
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
