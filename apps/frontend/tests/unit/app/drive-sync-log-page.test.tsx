/**
 * drive-sync-log-page.test.tsx — Strict TDD (RED first).
 * drive-sync-event-log, unidades 6.2 / 6.4 / 6.6 / 6.8 / 6.11.
 *
 * Test de INTEGRACIÓN sobre la composición: la página monta su propio
 * `QueryClient` y el hook real, y lo único mockeado es `lib/api/client` — o sea
 * la frontera HTTP. Mockear el hook haría que el test de polling no pudiera
 * fallar, que es justo lo que se está cuidando acá.
 *
 * LOS TIMERS FALSOS NO SON UN DETALLE DE IMPLEMENTACIÓN DEL TEST: son lo único
 * que hace que `test_drive_sync_log_refetches_on_the_polling_interval` pueda
 * fallar. Con timers reales, el intervalo de 30 s nunca vence dentro de la
 * corrida, así que el test pasaría con `refetchInterval` y sin él. Este ciclo
 * lleva cinco hallazgos de esa familia.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, within, waitFor, act } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

vi.mock("@/lib/api/client", () => ({ apiClient: vi.fn() }));
vi.mock("@/lib/api/useCollections", () => ({ useCollections: vi.fn() }));
vi.mock("@/stores/collectionStore", () => ({ useActiveCollectionId: vi.fn() }));

import DriveSyncLogPage from "@/app/(app)/drive-sync-log/page";
import { apiClient } from "@/lib/api/client";
import { useCollections } from "@/lib/api/useCollections";
import { useActiveCollectionId } from "@/stores/collectionStore";
import { EVENT_COPY } from "@/lib/driveSyncEventCopy";
import { DRIVE_SYNC_EVENTS_POLL_INTERVAL_MS } from "@/lib/api/useDriveSyncEvents";
import type { DriveSyncEvent, DriveSyncEventPage } from "@/types/api";

const mockApiClient = vi.mocked(apiClient);
const mockUseCollections = vi.mocked(useCollections);
const mockUseActiveCollectionId = vi.mocked(useActiveCollectionId);

function buildEvent(overrides: Partial<DriveSyncEvent> = {}): DriveSyncEvent {
  return {
    id: "ev-1",
    seq: 1,
    run_id: "run-2026-09-18",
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

const PAGE: DriveSyncEventPage = {
  events: [
    buildEvent({ id: "ev-2", seq: 2, occurred_at: "2026-09-18T12:15:00Z" }),
    buildEvent({
      id: "ev-1",
      seq: 1,
      code: "fetch_failed",
      severity: "error",
      occurred_at: "2026-09-18T12:10:00Z",
      message: "Drive respondió 500",
    }),
  ],
  next_cursor: "Y3Vyc29yLTE=",
};

beforeEach(() => {
  vi.clearAllMocks();
  mockUseActiveCollectionId.mockReturnValue("col-1");
  mockUseCollections.mockReturnValue({
    data: [{ id: "col-1", name: "Tienda Nube" }],
  } as unknown as ReturnType<typeof useCollections>);
  mockApiClient.mockResolvedValue(PAGE);
});

// ---------------------------------------------------------------------------
// 6.4 — una sola tabla, y el resumen de corrida FUERA de ella
// ---------------------------------------------------------------------------

describe("drive-sync-log — la forma de la pantalla", () => {
  it("test_drive_sync_log_renders_a_single_events_table_with_a_run_header", async () => {
    render(<DriveSyncLogPage />);

    await waitFor(() =>
      expect(screen.getAllByTestId("drive-sync-event-row")).toHaveLength(2)
    );

    // UNA tabla: el resumen de corrida es contexto, no una segunda tabla de
    // igual jerarquía.
    const tables = screen.getAllByRole("table");
    expect(tables).toHaveLength(1);

    const runHeader = screen.getByTestId("drive-sync-run-header");
    expect(runHeader).toBeInTheDocument();
    expect(runHeader.textContent).toContain("run-2026-09-18");
    // Y fuera de la tabla: si estuviera adentro, sería una fila más del log.
    expect(tables[0].contains(runHeader)).toBe(false);
  });

  it("test_drive_sync_log_shows_the_two_rows_of_the_page_in_the_order_the_server_sent", async () => {
    render(<DriveSyncLogPage />);
    await waitFor(() =>
      expect(screen.getAllByTestId("drive-sync-event-row")).toHaveLength(2)
    );
    const rows = screen.getAllByTestId("drive-sync-event-row");
    expect(within(rows[0]).getByText(EVENT_COPY.dispatched)).toBeInTheDocument();
    expect(within(rows[1]).getByText(EVENT_COPY.fetch_failed)).toBeInTheDocument();
  });

  it("test_drive_sync_log_asks_for_the_older_page_with_the_returned_cursor", async () => {
    render(<DriveSyncLogPage />);
    await waitFor(() => expect(mockApiClient).toHaveBeenCalledTimes(1));

    await userEvent.click(screen.getByRole("button", { name: /más antiguos/i }));

    await waitFor(() => expect(mockApiClient).toHaveBeenCalledTimes(2));
    const secondUrl = mockApiClient.mock.calls[1][0] as string;
    expect(secondUrl).toContain(`before=${encodeURIComponent(PAGE.next_cursor as string)}`);
  });

  it("test_drive_sync_log_file_filter_travels_to_the_server", async () => {
    render(<DriveSyncLogPage />);
    await waitFor(() => expect(mockApiClient).toHaveBeenCalledTimes(1));
    expect(mockApiClient.mock.calls[0][0]).not.toContain("file_id");

    await userEvent.type(screen.getByLabelText(/Filtrar por Archivo/i), "abc");

    await waitFor(() => {
      const urls = mockApiClient.mock.calls.map((call) => call[0] as string);
      expect(urls.some((url) => url.includes("file_id=abc"))).toBe(true);
    });
  });
});

// ---------------------------------------------------------------------------
// 6.6 — frescura (D15)
// ---------------------------------------------------------------------------

describe("drive-sync-log — frescura", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("test_drive_sync_log_refetches_on_the_polling_interval", async () => {
    vi.useFakeTimers();
    render(<DriveSyncLogPage />);

    await vi.waitFor(() => expect(mockApiClient).toHaveBeenCalledTimes(1));

    await act(async () => {
      await vi.advanceTimersByTimeAsync(DRIVE_SYNC_EVENTS_POLL_INTERVAL_MS + 1);
    });

    // Mata al mutante que borra `refetchInterval` del hook: sin él queda en 1.
    await vi.waitFor(() => expect(mockApiClient).toHaveBeenCalledTimes(2));
  });

  it("test_drive_sync_log_refresh_button_refetches", async () => {
    render(<DriveSyncLogPage />);
    await waitFor(() => expect(mockApiClient).toHaveBeenCalledTimes(1));

    await userEvent.click(screen.getByRole("button", { name: /^Actualizar$/i }));

    await waitFor(() => expect(mockApiClient).toHaveBeenCalledTimes(2));
  });
});

// ---------------------------------------------------------------------------
// 6.8 / 6.11 — fronteras que un render no puede ver
// ---------------------------------------------------------------------------

const SCREEN_FILES = [
  "app/(app)/drive-sync-log/page.tsx",
  "components/molecules/DriveSyncEventsTableSection.tsx",
  "components/molecules/DriveSyncEventsTable.tsx",
];

async function readScreenFiles(): Promise<Array<[string, string]>> {
  const { readFileSync } = await import("fs");
  const { resolve } = await import("path");
  return SCREEN_FILES.map((rel) => [
    rel,
    readFileSync(resolve(process.cwd(), rel), "utf-8"),
  ]);
}

describe("drive-sync-log — fronteras arquitecturales", () => {
  it("test_drive_sync_log_screen_does_not_import_the_http_client", async () => {
    const files = await readScreenFiles();
    // Anclaje: si el barrido dejara de leer archivos, la aserción de abajo
    // sería un `for` sobre una lista vacía, o sea verde por no haber mirado.
    expect(files).toHaveLength(3);

    for (const [rel, source] of files) {
      // Matchea CUALQUIER línea de import de ese path, incluido `import type`.
      expect(source, rel).not.toMatch(/from\s+['"][^'"]*lib\/api\/client/);
      expect(source, rel).not.toMatch(/import\s+type[^;]*lib\/api\/client/);
      const code = source
        .split("\n")
        .filter((line) => !/^\s*(\*|\/\/)/.test(line))
        .join("\n");
      expect(code, rel).not.toMatch(/\bfetch\s*\(/);
    }
  });

  it("test_drive_sync_log_screen_uses_no_dangerously_set_inner_html", async () => {
    const files = await readScreenFiles();
    expect(files).toHaveLength(3);
    for (const [rel, source] of files) {
      const code = source
        .split("\n")
        .filter((line) => !/^\s*(\*|\/\/)/.test(line))
        .join("\n");
      expect(code, rel).not.toMatch(/dangerouslySetInnerHTML/);
    }
  });
});

// ---------------------------------------------------------------------------
// 6.1 / 6.2 / 6.3 - ningun control de la bitacora pide sin coleccion
// ---------------------------------------------------------------------------

describe("drive-sync-log - la guarda del refresco", () => {
  it("test_drive_sync_log_refresh_never_requests_without_a_collection", async () => {
    // `enabled: !!collectionId` NO es la guarda: un `refetch()` manual de
    // TanStack Query corre igual con `enabled` en falso, y eso es exactamente
    // lo que producia `GET /collections/null/drive-sync-events` -> 403 en dev.
    mockUseActiveCollectionId.mockReturnValue(null);

    render(<DriveSyncLogPage />);

    // Anclaje: sin coleccion la query esta deshabilitada, asi que la unica
    // peticion posible es la que dispare el control.
    expect(mockApiClient).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole("button", { name: /^Actualizar$/i }));
    await act(async () => {
      await Promise.resolve();
    });

    expect(mockApiClient).not.toHaveBeenCalled();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
