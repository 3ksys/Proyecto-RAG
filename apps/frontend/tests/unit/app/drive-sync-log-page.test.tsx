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

// LOS STORES VAN REALES, NO MOCKEADOS. La pantalla monta su PROPIO selector, y el
// selector ESCRIBE su store: con un doble sin reactividad, elegir una coleccion
// no cambia nada y `test_..._fetches_on_select` no podria fallar. El del chat
// (`collectionStore`) se importa SOLO para afirmar que la pantalla no lo toca.
import DriveSyncLogPage from "@/app/(app)/drive-sync-log/page";
import { apiClient } from "@/lib/api/client";
import { useCollections } from "@/lib/api/useCollections";
import { collectionStore, COLLECTION_SESSION_STORAGE_KEY } from "@/stores/collectionStore";
import { driveSyncLogSelectionStore } from "@/stores/driveSyncLogSelectionStore";
import type { CollectionSelection } from "@/lib/collectionSelection";
import { authStore } from "@/stores/authStore";
import { EVENT_COPY } from "@/lib/driveSyncEventCopy";
import { DRIVE_SYNC_EVENTS_POLL_INTERVAL_MS } from "@/lib/api/useDriveSyncEvents";
import type { DriveSyncEvent, DriveSyncEventPage, DriveSyncRunHealth } from "@/types/api";
import { formatEventMoment } from "@/components/molecules/DriveSyncEventsTable";

const mockApiClient = vi.mocked(apiClient);
const mockUseCollections = vi.mocked(useCollections);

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
    file_name: null,
    ...overrides,
  };
}

/**
 * Una entrada de `run_health` SANA por default: `alerting` falso, así que la
 * pantalla no monta ningún `alert` salvo que el test lo pida.
 */
function buildHealth(overrides: Partial<DriveSyncRunHealth> = {}): DriveSyncRunHealth {
  return {
    drive_id: "drive-a",
    collection_ids: ["col-1", "col-2"],
    consecutive_failures: 0,
    failing_since: null,
    last_error_code: null,
    last_run_id: "run-2026-09-18",
    last_run_at: "2026-09-18T12:05:00Z",
    last_outcome: "ok",
    held_runs: 0,
    cursor_held_since: null,
    failures_alerting: false,
    held_alerting: false,
    alerting: false,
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
  sync_schedule: { enabled: true, minutes_past_hour: [5, 20, 35, 50] },
  // `last_run_id` es el de sus eventos: el conteo de "en esta página" lo lee.
  run_health: [buildHealth()],
};

const COLLECTIONS = [
  { id: "col-1", name: "Tienda Nube", has_linked_drive_folder: true },
  { id: "col-2", name: "Manuales", has_linked_drive_folder: true },
];

function mockCollections(
  collections: unknown = COLLECTIONS
): void {
  const result =
    collections !== null &&
    typeof collections === "object" &&
    !Array.isArray(collections) &&
    "data" in (collections as object)
      ? collections
      : { data: collections };
  mockUseCollections.mockReturnValue(result as ReturnType<typeof useCollections>);
}

/** La seleccion recordada de la bitacora, escrita en SU store real. */
function rememberSelection(selection: CollectionSelection): void {
  driveSyncLogSelectionStore.getState().setSelection(selection);
}

/** Los `collection_id` de la peticion `n`, en el orden de la URL. */
function requestedIds(n = 0): string[] {
  const url = mockApiClient.mock.calls[n][0] as string;
  return new URLSearchParams(url.split("?")[1]).getAll("collection_id");
}

/** El selector cerrado: su boton disparador. */
function selectorTrigger(): HTMLElement {
  return screen.getByRole("button", { name: /seleccionar colecciones/i });
}

/** Abre el selector y tilda/destilda la opcion de ese nombre. */
async function toggleOption(name: string | RegExp): Promise<void> {
  await userEvent.click(selectorTrigger());
  await userEvent.click(screen.getByRole("option", { name }));
}

const BASE_CLAIMS = { sub: "u-1", org_id: "org-1", jti: "jti-1", exp: 9999999999 };

beforeEach(() => {
  vi.clearAllMocks();
  sessionStorage.clear();
  // `clearAllMocks` no toca un store real: se restituyen a mano. La bitacora
  // arranca en su default ("Todas"); el chat, con una coleccion activa que la
  // bitacora NO debe mirar.
  rememberSelection("all");
  collectionStore.getState().setActiveCollectionId("col-1");
  // admin-acceso-completo-y-shell: todo scenario que renderiza la pantalla corre
  // como SUJETO ADMIN (`drive-sync-event-log §la-pantalla-de-sincronizacion-es-solo-del-admin`,
  // "precedencia"). Con claims de Miembro estos tests medirian el aviso de acceso
  // denegado en vez de su propio contrato. Store REAL, el mismo que escribe `AuthGuard`.
  authStore.setState({
    accessToken: "tok",
    status: "authed",
    claims: { ...BASE_CLAIMS, is_admin: true, admin_permissions: [] },
  });
  mockCollections();
  mockApiClient.mockResolvedValue(PAGE);
});

// ---------------------------------------------------------------------------
// admin-acceso-completo-y-shell — la pantalla es solo del Admin
// ---------------------------------------------------------------------------

describe("drive-sync-log — solo el sujeto Admin", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("test_drive_sync_log_denies_a_member_without_requesting_events", async () => {
    authStore.setState({
      accessToken: "tok",
      status: "authed",
      claims: {
        ...BASE_CLAIMS,
        is_admin: false,
        platform_permissions: [
          "crear_proyectos",
          "compartir_conversaciones",
          "gestionar_fuentes_propias",
          "marcar_no_relevante",
          "ver_consumo",
        ],
      },
    });
    vi.useFakeTimers();
    render(<DriveSyncLogPage />);

    // CON el intervalo de polling avanzado: sin esto, un `refetchInterval` activo
    // detras del aviso pasaria el test.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(DRIVE_SYNC_EVENTS_POLL_INTERVAL_MS * 2 + 1);
    });

    expect(screen.getByRole("alert")).toHaveTextContent(/No tenés permisos para ver esta sección/);
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/seleccionar colecciones/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /actualizar/i })).not.toBeInTheDocument();
    expect(mockApiClient).not.toHaveBeenCalled();
    expect(mockUseCollections).not.toHaveBeenCalled();
  });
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
// ningun-control-de-la-bitacora-dispara-una-peticion-sin-coleccion
// ---------------------------------------------------------------------------

describe("drive-sync-log - la guarda del refresco", () => {
  it("test_drive_sync_log_refresh_never_requests_without_a_collection", async () => {
    // `enabled` del hook NO es la guarda: un `refetch()` manual de TanStack
    // Query corre igual con `enabled` en falso, y eso es exactamente lo que
    // producia en dev una peticion sin coleccion -> 403.
    rememberSelection([]);

    render(<DriveSyncLogPage />);

    // Anclaje: con la seleccion vacia la query esta deshabilitada, asi que la
    // unica peticion posible es la que dispare el control.
    expect(mockApiClient).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole("button", { name: /^Actualizar$/i }));
    await act(async () => {
      await Promise.resolve();
    });

    expect(mockApiClient).not.toHaveBeenCalled();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("test_drive_sync_log_refresh_is_disabled_when_the_remembered_selection_resolves_to_nothing", async () => {
    // Reescrito de `..._when_the_active_collection_is_not_linked`: la seleccion
    // RECORDADA no es la CONSULTABLE. Recordada `[col-2]` con `col-2` sin
    // carpeta resuelve a vacio; un boton que mirara lo recordado quedaria
    // habilitado y `refetch()` correria sin coleccion.
    mockCollections([LINKED, UNLINKED]);
    rememberSelection([UNLINKED.id]);

    render(<DriveSyncLogPage />);

    const refresh = screen.getByRole("button", { name: /^Actualizar$/i });
    expect(refresh).toBeDisabled();
    await userEvent.click(refresh);
    await act(async () => {
      await Promise.resolve();
    });
    expect(mockApiClient).not.toHaveBeenCalled();
    // Y rige el mensaje de seleccion vacia, nunca "no hay eventos".
    expect(screen.getByText(/elegí al menos una colección/i)).toBeInTheDocument();
  });

  it("test_drive_sync_log_asks_to_narrow_a_selection_over_fifty_without_requesting", async () => {
    // D3: el servidor rechaza mas de 50 ids con 422. "Todas" sobre 51
    // vinculadas no se pide, y la pantalla dice por que.
    mockCollections(
      Array.from({ length: 51 }, (_, i) => ({
        id: `col-${i}`,
        name: `Coleccion ${i}`,
        has_linked_drive_folder: true,
      }))
    );

    render(<DriveSyncLogPage />);

    expect(screen.getByText(/elegí hasta 50 colecciones a la vez/i)).toBeInTheDocument();
    const refresh = screen.getByRole("button", { name: /^Actualizar$/i });
    expect(refresh).toBeDisabled();
    await userEvent.click(refresh);
    await act(async () => {
      await Promise.resolve();
    });
    expect(mockApiClient).not.toHaveBeenCalled();
    expect(
      screen.queryByText(/No hay eventos de sincronización para mostrar/i)
    ).not.toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// la-bitacora-elige-su-propia-coleccion-y-nunca-miente-cuando-no-hay-ninguna
// ---------------------------------------------------------------------------

/** El encabezado: el `<h1>` y su bajada. Es donde iba el `—` de relleno. */
function headerBlock(): HTMLElement {
  const heading = screen.getByRole("heading", { level: 1 });
  return heading.parentElement as HTMLElement;
}

describe("drive-sync-log - el selector propio y los estados honestos", () => {
  // lote-chico-rutas-y-errores U4. Sin `placeholderData` (el spec lo prohibe:
  // pintaria los eventos de la seleccion anterior), cada clave nueva —una
  // seleccion, una tecla del filtro, una pagina— arranca sin datos, y la tabla
  // decia "No hay eventos" mientras la respuesta estaba en camino.
  it("test_drive_sync_log_does_not_claim_there_are_no_events_while_the_page_loads", async () => {
    mockApiClient.mockReturnValue(new Promise(() => {}));

    render(<DriveSyncLogPage />);

    expect(await screen.findByTestId("drive-sync-events-loading-row")).toBeInTheDocument();
    expect(mockApiClient).toHaveBeenCalled();
    expect(
      screen.queryByText(/No hay eventos de sincronización para mostrar/i)
    ).not.toBeInTheDocument();
  });

  it("test_drive_sync_log_does_not_claim_there_are_no_events_when_the_page_fails", async () => {
    vi.useFakeTimers();
    try {
      mockApiClient.mockRejectedValue(new Error("HTTP 500: boom"));

      render(<DriveSyncLogPage />);
      // Past TanStack's default retries (1 s + 2 s + 4 s), so the query IS in error.
      await act(async () => {
        await vi.advanceTimersByTimeAsync(10_000);
      });

      expect(screen.getByText(/No se pudo leer la bitácora de sincronización/i)).toBeInTheDocument();
      expect(screen.getByTestId("drive-sync-events-error-row")).toBeInTheDocument();
      expect(
        screen.queryByText(/No hay eventos de sincronización para mostrar/i)
      ).not.toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it("test_drive_sync_log_without_a_collection_asks_for_one_instead_of_claiming_there_are_no_events", async () => {
    rememberSelection([]);

    render(<DriveSyncLogPage />);

    // La mitad POSITIVA: dice que hay que elegir.
    expect(screen.getByText(/elegí al menos una colección/i)).toBeInTheDocument();

    // La mitad que importa: NO afirma que no hay eventos. Es una afirmacion
    // sobre los datos, y es FALSA cuando lo que pasa es que no se pidio nada
    // -medido en dev con 22 eventos escritos-. Renderizar los dos mensajes
    // tambien es el defecto, asi que la ausencia se assertea aparte.
    expect(
      screen.queryByText(/No hay eventos de sincronización para mostrar/i)
    ).not.toBeInTheDocument();

    // Y ningun guion de relleno donde va el nombre: un `—` donde va un nombre
    // se lee como "esta coleccion no tiene nombre".
    expect(headerBlock().textContent).not.toContain("—");
    expect(mockApiClient).not.toHaveBeenCalled();
  });

  it("test_drive_sync_log_defaults_to_all_linked_collections", async () => {
    // Nada recordado en la sesion: "Todas" = las vinculadas del conjunto
    // resuelto, como lista explicita. La sin carpeta no viaja.
    mockCollections([
      ...COLLECTIONS,
      { id: "col-3", name: "Sin carpeta", has_linked_drive_folder: false },
    ]);

    render(<DriveSyncLogPage />);

    expect(selectorTrigger()).toHaveTextContent("Todas las colecciones");
    await waitFor(() => expect(mockApiClient).toHaveBeenCalledTimes(1));
    expect(requestedIds(0)).toEqual(["col-1", "col-2"]);
  });

  it("test_drive_sync_log_renders_its_own_collection_selector_and_fetches_on_select", async () => {
    // Un selector PROPIO: sin el, un usuario que entra directo a la bitacora
    // no tiene nada que tildar y el test no puede pasar.
    rememberSelection(["col-1"]);

    render(<DriveSyncLogPage />);

    await waitFor(() => expect(mockApiClient).toHaveBeenCalledTimes(1));
    expect(requestedIds(0)).toEqual(["col-1"]);

    await toggleOption("Manuales");

    await waitFor(() => expect(mockApiClient).toHaveBeenCalledTimes(2));
    expect(requestedIds(1)).toEqual(["col-1", "col-2"]);
  });

  it("test_drive_sync_log_resets_the_cursor_stack_when_the_collection_changes", async () => {
    // Un cambio DEL USUARIO vuelve a la primera pagina: la pagina "mas
    // recientes" de otra seleccion no es la anterior de esta.
    render(<DriveSyncLogPage />);
    await waitFor(() => expect(mockApiClient).toHaveBeenCalledTimes(1));

    await userEvent.click(screen.getByRole("button", { name: /más antiguos/i }));
    await waitFor(() => expect(mockApiClient).toHaveBeenCalledTimes(2));
    expect(mockApiClient.mock.calls[1][0] as string).toContain("before=");

    await toggleOption("Manuales");

    await waitFor(() => expect(mockApiClient).toHaveBeenCalledTimes(3));
    expect(requestedIds(2)).toEqual(["col-1"]);
    expect(mockApiClient.mock.calls[2][0] as string).not.toContain("before=");
  });

  it("test_drive_sync_log_selection_never_touches_the_chat_active_collection", async () => {
    // El chat tiene `col-2` activa. La bitacora NO la lee (su default sigue
    // siendo "Todas") y NO la escribe (elegir aca no mueve el chat).
    collectionStore.getState().setActiveCollectionId("col-2");
    const chatRawBefore = sessionStorage.getItem(COLLECTION_SESSION_STORAGE_KEY);

    render(<DriveSyncLogPage />);

    await waitFor(() => expect(mockApiClient).toHaveBeenCalledTimes(1));
    expect(requestedIds(0)).toEqual(["col-1", "col-2"]);

    await toggleOption("Manuales");
    await waitFor(() => expect(mockApiClient).toHaveBeenCalledTimes(2));
    expect(requestedIds(1)).toEqual(["col-1"]);

    expect(collectionStore.getState().activeCollectionId).toBe("col-2");
    expect(sessionStorage.getItem(COLLECTION_SESSION_STORAGE_KEY)).toBe(chatRawBefore);
    expect(driveSyncLogSelectionStore.getState().selection).toEqual(["col-1"]);
  });

  it("test_drive_sync_log_page_does_not_import_the_chat_collection_store", async () => {
    const { readFileSync } = await import("fs");
    const { resolve } = await import("path");
    const source = readFileSync(
      resolve(process.cwd(), "app/(app)/drive-sync-log/page.tsx"),
      "utf-8"
    );
    // Anclaje anti-vacuidad: un archivo que no se leyo no contiene nada.
    expect(source).toContain("DriveSyncLogPage");
    expect(source).not.toMatch(/from\s+["'][^"']*stores\/collectionStore["']/);
    expect(source).not.toMatch(/useActiveCollectionId|setActiveCollectionId/);
  });

  it("test_drive_sync_log_never_paints_the_page_of_a_previous_selection", async () => {
    // Sin `placeholderData`: con la clave nueva `data` vuelve a `undefined`, y
    // las filas de la seleccion anterior no se pintan bajo la actual.
    rememberSelection(["col-1"]);
    render(<DriveSyncLogPage />);
    await waitFor(() =>
      expect(screen.getAllByTestId("drive-sync-event-row")).toHaveLength(2)
    );

    // La respuesta de la seleccion nueva no llega nunca dentro del test.
    mockApiClient.mockImplementation(() => new Promise<DriveSyncEventPage>(() => {}));
    await toggleOption("Manuales");
    await waitFor(() => expect(mockApiClient).toHaveBeenCalledTimes(2));

    expect(screen.queryAllByTestId("drive-sync-event-row")).toHaveLength(0);
    expect(screen.queryByText("Drive respondió 500")).not.toBeInTheDocument();
  });

  it("test_drive_sync_log_subtitle_names_one_says_all_or_counts", () => {
    const three = [
      ...COLLECTIONS,
      { id: "col-3", name: "Legales", has_linked_drive_folder: true },
    ];
    mockCollections(three);

    rememberSelection(["col-2"]);
    const one = render(<DriveSyncLogPage />);
    expect(headerBlock().textContent).toContain("en Manuales,");
    one.unmount();

    rememberSelection("all");
    const all = render(<DriveSyncLogPage />);
    expect(headerBlock().textContent).toContain("en todas las colecciones vinculadas,");
    all.unmount();

    rememberSelection(["col-1", "col-2", "col-3"]);
    const counted = render(<DriveSyncLogPage />);
    expect(headerBlock().textContent).toContain("en 3 colecciones,");
    counted.unmount();
  });

  it("test_drive_sync_log_subtitle_follows_the_resolved_ids_not_the_remembered_list", () => {
    // La regla es sobre lo RESUELTO, no sobre lo recordado. Una lista explicita
    // de dos que resuelve a una (la otra ya no esta en el conjunto) nombra a la
    // que queda; leer el largo de la lista recordada diria "2 colecciones".
    rememberSelection(["col-1", "col-desconocida"]);
    const explicitToOne = render(<DriveSyncLogPage />);
    expect(headerBlock().textContent).toContain("en Tienda Nube,");
    expect(headerBlock().textContent).not.toMatch(/2 colecciones/);
    explicitToOne.unmount();

    // `"all"` que resuelve a exactamente una tambien la nombra: "una resuelta"
    // se decide antes que "todas".
    mockCollections([COLLECTIONS[0], { ...COLLECTIONS[1], has_linked_drive_folder: false }]);
    rememberSelection("all");
    render(<DriveSyncLogPage />);
    expect(headerBlock().textContent).toContain("en Tienda Nube,");
    expect(headerBlock().textContent).not.toMatch(/todas las colecciones vinculadas/);
  });
});

// ---------------------------------------------------------------------------
// la-pantalla-es-una-sola-tabla-de-eventos-de-archivo - encabezado segun P4
// ---------------------------------------------------------------------------

describe("drive-sync-log - el encabezado de corrida segun la seleccion", () => {
  it("test_drive_sync_log_run_header_counts_page_events_only_for_a_single_collection", async () => {
    // Con dos, el conteo mezclaria colecciones: la corrida es por unidad de
    // Drive, no por coleccion.
    const two = render(<DriveSyncLogPage />);
    const multi = await screen.findByTestId("drive-sync-run-header");
    expect(multi.textContent).toContain("run-2026-09-18");
    expect(multi.textContent).not.toMatch(/en esta página/);
    two.unmount();

    rememberSelection(["col-1"]);
    render(<DriveSyncLogPage />);
    const single = await screen.findByTestId("drive-sync-run-header");
    expect(single.textContent).toContain("run-2026-09-18");
    expect(single.textContent).toMatch(/2 eventos en esta página/);
  });

  // La regla es "UNA resuelta vs varias", no "`"all"` vs lista": los tres casos
  // de abajo son los que separan una de la otra. Con sólo `"all"`->2 y
  // `["col-1"]`, un `selection !== "all"` pasaba todo.
  it("test_drive_sync_log_run_header_hides_the_count_for_an_explicit_list_of_two", async () => {
    rememberSelection(["col-1", "col-2"]);
    render(<DriveSyncLogPage />);
    const header = await screen.findByTestId("drive-sync-run-header");
    expect(header.textContent).toContain("run-2026-09-18");
    expect(header.textContent).not.toMatch(/en esta página/);
  });

  it("test_drive_sync_log_run_header_counts_when_all_resolves_to_exactly_one", async () => {
    mockCollections([COLLECTIONS[0], { ...COLLECTIONS[1], has_linked_drive_folder: false }]);
    rememberSelection("all");
    render(<DriveSyncLogPage />);
    const header = await screen.findByTestId("drive-sync-run-header");
    expect(requestedIds()).toEqual(["col-1"]);
    expect(header.textContent).toMatch(/2 eventos en esta página/);
  });

  it("test_drive_sync_log_run_header_counts_when_an_explicit_list_resolves_to_one", async () => {
    // La lista RECORDADA tiene dos ids; la resuelta, uno. Cuenta la resuelta.
    rememberSelection(["col-1", "col-desconocida"]);
    render(<DriveSyncLogPage />);
    const header = await screen.findByTestId("drive-sync-run-header");
    expect(requestedIds()).toEqual(["col-1"]);
    expect(header.textContent).toMatch(/2 eventos en esta página/);
  });
});

// ---------------------------------------------------------------------------
// en-la-bitacora-el-selector-ofrece-solo-colecciones-con-carpeta-vinculada
// ---------------------------------------------------------------------------

const LINKED = { id: "col-1", name: "Tienda Nube", has_linked_drive_folder: true };
const UNLINKED = { id: "col-2", name: "Manuales", has_linked_drive_folder: false };

/**
 * Los contenedores que montan los selectores COMPARTIDOS. Si alguno filtrara
 * por el booleano de vinculo, el filtro habria dejado de ser exclusivo de la
 * bitacora y `/sources` perderia colecciones legitimas.
 *
 * hide-chat-collection-selector: las dos rutas de chat y `CollectionSelector` salieron
 * de la lista: el chat ya no monta ningun selector de coleccion y el componente se
 * borro, asi que no queda selector compartido que filtrar ahi.
 */
const SHARED_SELECTOR_PAGES = [
  "app/(app)/sources/page.tsx",
  "components/molecules/CollectionMultiSelector.tsx",
];

/** El aviso de descarte: `role="status"`, nunca `alert`. */
function dropNotice(): HTMLElement | null {
  // The events table's loading spinner is ALSO a `status` while the page loads
  // (lote-chico-rutas-y-errores U4); the notice is the one outside it.
  return (
    screen
      .queryAllByRole("status")
      .find((el) => el.closest('[data-testid="drive-sync-events-loading-row"]') === null) ?? null
  );
}

describe("drive-sync-log - solo colecciones con carpeta vinculada", () => {
  it("test_drive_sync_log_selector_offers_only_collections_with_a_linked_folder", async () => {
    mockCollections([LINKED, UNLINKED]);

    render(<DriveSyncLogPage />);

    // MITAD 1 - la bitacora ofrece exactamente la vinculada, detras de "Todas".
    // Una coleccion sin carpeta nunca va a tener eventos: ofrecerla es ofrecer
    // un callejon sin salida indistinguible de una carpeta rota.
    await userEvent.click(selectorTrigger());
    const options = within(screen.getByRole("listbox")).getAllByRole("option");
    expect(options.map((option) => option.textContent)).toEqual([
      "Todas las colecciones",
      LINKED.name,
    ]);

    // MITAD 2 - y el filtro es EXCLUSIVO de esta pantalla. Sin esta mitad, el
    // mutante que filtra dentro de un componente compartido -y rompe `/sources`,
    // donde una coleccion sin carpeta es una coleccion legitima a la que se le
    // van a cargar fuentes- sobrevive. Va en el MISMO test a proposito.
    const { readFileSync } = await import("fs");
    const { resolve } = await import("path");
    const shared = SHARED_SELECTOR_PAGES.map(
      (rel) => [rel, readFileSync(resolve(process.cwd(), rel), "utf-8")] as const
    );
    // Anclaje anti-vacuidad: un barrido que no leyo nada pasa siempre.
    expect(shared).toHaveLength(2);
    for (const [rel, source] of shared) {
      expect(source.length, rel).toBeGreaterThan(500);
      expect(source, rel).not.toContain("has_linked_drive_folder");
    }
  });

  it("test_drive_sync_log_drops_a_remembered_collection_that_lost_its_folder_with_a_notice", async () => {
    // Reemplaza a `..._explains_an_active_collection_without_a_linked_folder`
    // y a `..._still_explains_a_known_active_collection_without_a_folder`.
    mockCollections([LINKED, UNLINKED]);
    rememberSelection([LINKED.id, UNLINKED.id]);

    render(<DriveSyncLogPage />);

    await waitFor(() => expect(mockApiClient).toHaveBeenCalledTimes(1));
    expect(requestedIds(0)).toEqual([LINKED.id]);
    expect(dropNotice()).toHaveTextContent(
      "Manuales ya no tiene carpeta de Drive vinculada y se quitó de la selección"
    );
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("test_drive_sync_log_drops_an_unknown_remembered_collection_with_a_generic_notice", async () => {
    // Reemplaza a `..._says_nothing_about_the_link_of_a_collection_it_does_not_know`:
    // de un id fuera del conjunto resuelto no se sabe NADA, tampoco de su carpeta.
    mockCollections([LINKED, UNLINKED]);
    rememberSelection([LINKED.id, "col-que-ya-no-existe"]);

    render(<DriveSyncLogPage />);

    await waitFor(() => expect(mockApiClient).toHaveBeenCalledTimes(1));
    expect(requestedIds(0)).toEqual([LINKED.id]);
    const notice = dropNotice();
    expect(notice).toHaveTextContent(
      "Una colección que tenías elegida ya no está entre las tuyas y se quitó de la selección"
    );
    expect(notice?.textContent).not.toMatch(/carpeta|vincul/i);
    expect(notice?.textContent).not.toContain("col-que-ya-no-existe");
  });

  it("test_drive_sync_log_drop_notice_waits_for_the_collections_and_stays_until_the_selection_changes", async () => {
    rememberSelection([LINKED.id, UNLINKED.id]);
    mockCollections({ data: undefined });

    const view = render(<DriveSyncLogPage />);
    // Antes de resolver no se sabe nada del vinculo: ningun aviso.
    expect(dropNotice()).not.toBeInTheDocument();

    mockCollections([LINKED, UNLINKED]);
    view.rerender(<DriveSyncLogPage />);
    expect(dropNotice()).toHaveTextContent(/Manuales ya no tiene carpeta/);
    // El aviso NO escribe el store al renderizar: el id sigue recordado.
    expect(driveSyncLogSelectionStore.getState().selection).toEqual([
      LINKED.id,
      UNLINKED.id,
    ]);

    // Un cambio del usuario re-resuelve contra las vinculadas: el descartado
    // deja de estar recordado y el aviso se va.
    await toggleOption("Todas las colecciones");
    expect(driveSyncLogSelectionStore.getState().selection).toBe("all");
    expect(dropNotice()).not.toBeInTheDocument();
  });

  it("test_drive_sync_log_states_that_no_collection_has_a_linked_folder", async () => {
    mockCollections([UNLINKED]);
    rememberSelection([UNLINKED.id]);

    render(<DriveSyncLogPage />);

    expect(
      screen.getByText(/ninguna de tus colecciones tiene una carpeta de Drive vinculada/i)
    ).toBeInTheDocument();
    // Ni un desplegable vacio sin explicacion...
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /seleccionar colecciones/i })
    ).not.toBeInTheDocument();
    // ...ni el vacio del componente compartido, que dice "No hay colecciones
    // asignadas" y seria OTRA afirmacion falsa: colecciones hay, vinculadas no.
    expect(
      screen.queryByText(/No hay colecciones asignadas/i)
    ).not.toBeInTheDocument();
  });
});

describe("drive-sync-log - mientras `GET /collections` no resolvio", () => {
  it("test_drive_sync_log_does_not_claim_anything_about_the_link_while_collections_load", async () => {
    // Con `data` todavia en `undefined` no se sabe NADA del vinculo, asi que
    // cualquier explicacion sobre carpetas es una afirmacion sin respaldo -la
    // misma familia de defecto que el cambio entero viene a cerrar, solo que
    // dura un frame-. GIVEN reescrito: la seleccion recordada de la bitacora,
    // con un id que al resolver se descartaria.
    mockCollections({ data: undefined });
    rememberSelection([LINKED.id, UNLINKED.id]);

    render(<DriveSyncLogPage />);

    expect(screen.queryByText(/carpeta de Drive vinculada/i)).not.toBeInTheDocument();
    expect(
      screen.queryByText(/ninguna de tus colecciones tiene una carpeta/i)
    ).not.toBeInTheDocument();
    expect(dropNotice()).not.toBeInTheDocument();
    expect(mockApiClient).not.toHaveBeenCalled();
  });
});
// ---------------------------------------------------------------------------
// U1 - el fallo de `GET /collections` se anuncia como tal
// ---------------------------------------------------------------------------

/**
 * El mensaje de estado de la pantalla: el parrafo que explica POR QUE no hay
 * tabla. Se lo toma por su `data-testid` y se exige que haya exactamente uno,
 * para que un cambio de forma rompa el test en vez de hacerlo leer otra cosa.
 */
function statusText(): string {
  const states = screen.getAllByTestId("drive-sync-log-state");
  expect(states).toHaveLength(1);
  return states[0].textContent ?? "";
}

/** `useCollections` fallando: `data` queda en `undefined` PARA SIEMPRE. */
function mockCollectionsFailure(): void {
  mockUseCollections.mockReturnValue({
    data: undefined,
    isError: true,
  } as unknown as ReturnType<typeof useCollections>);
}

describe("drive-sync-log - cuando `GET /collections` falla", () => {
  it("test_drive_sync_log_announces_the_failure_to_read_the_collection_list", async () => {
    // Con `isError` sin leer, `data` queda `undefined` para siempre: la lista
    // de vinculadas queda vacia, el selector NO se monta, y la pantalla pedia
    // "elegi" nombrando un control que no existe, sin decir en ningun lado que
    // la peticion fallo. El `query.isError` que si se muestra es el de EVENTOS,
    // y esa query esta deshabilitada.
    mockCollectionsFailure();

    render(<DriveSyncLogPage />);

    expect(screen.getByRole("alert").textContent).toMatch(
      /no se pudo leer (la lista de )?(tus )?colecciones/i
    );
    // Y NO pide elegir: no hay selector montado que pueda atender el pedido.
    expect(screen.queryByText(/elegí/i)).not.toBeInTheDocument();
    // Ninguna peticion de eventos: sin coleccion consultable no se pide nada.
    expect(mockApiClient).not.toHaveBeenCalled();
  });

  it("test_drive_sync_log_keeps_loading_failed_and_unlinked_as_three_distinct_states", async () => {
    // El test que se pone rojo si los tres vuelven a colapsar en el mismo DOM.
    // GIVEN reescrito: la seleccion es la de la bitacora ("Todas"), no el
    // store del chat.
    mockCollections({ data: undefined });
    const loading = render(<DriveSyncLogPage />);
    const loadingText = statusText();
    loading.unmount();

    mockCollectionsFailure();
    const failed = render(<DriveSyncLogPage />);
    const failedText = statusText();
    failed.unmount();

    mockCollections([UNLINKED]);
    const empty = render(<DriveSyncLogPage />);
    const emptyText = statusText();
    empty.unmount();

    for (const text of [loadingText, failedText, emptyText]) {
      expect(text.trim().length).toBeGreaterThan(0);
    }
    expect(new Set([loadingText, failedText, emptyText]).size).toBe(3);
  });
});

// ---------------------------------------------------------------------------
// la-pantalla-dice-cada-cuanto-corre-el-sincronizador
// ---------------------------------------------------------------------------

describe("drive-sync-log - la frecuencia del sincronizador", () => {
  it("test_drive_sync_log_keeps_run_header_and_schedule_under_a_filter_without_the_count", async () => {
    // "Última corrida" sale de `run_health`, que describe la UNIDAD y no la
    // página: un filtro por archivo ya no la oculta. Lo único condicional es el
    // conteo de "en esta página", que sólo vale en la primera página, sin
    // filtro ni bucket y con UNA colección. La frecuencia sigue visible.
    rememberSelection(["col-1"]);
    render(<DriveSyncLogPage />);
    const firstPage = await screen.findByTestId("drive-sync-run-header");
    expect(firstPage.textContent).toMatch(/2 eventos en esta página/);

    await userEvent.type(screen.getByLabelText(/Filtrar por Archivo/i), "abc");
    await waitFor(() => {
      const urls = mockApiClient.mock.calls.map((call) => call[0] as string);
      expect(urls.some((url) => url.includes("file_id=abc"))).toBe(true);
    });

    const filtered = await screen.findByTestId("drive-sync-run-header");
    expect(filtered.textContent).toContain("Última corrida");
    expect(filtered.textContent).toContain("run-2026-09-18");
    expect(filtered.textContent).not.toMatch(/en esta página/);
    expect(
      screen.getByText("Corre cada 15 min (a los :05, :20, :35 y :50)")
    ).toBeInTheDocument();
  });

  it("test_drive_sync_log_says_when_the_automatic_sync_is_off", async () => {
    mockApiClient.mockResolvedValue({
      ...PAGE,
      sync_schedule: { enabled: false, minutes_past_hour: [5, 20, 35, 50] },
    });

    render(<DriveSyncLogPage />);

    expect(
      await screen.findByText("La sincronización automática está apagada")
    ).toBeInTheDocument();
    expect(screen.queryByText(/Corre cada/i)).not.toBeInTheDocument();
  });

  it("test_drive_sync_log_says_nothing_about_the_schedule_without_a_response", () => {
    // Con la seleccion vacia no hay peticion, y sin respuesta no se afirma nada:
    // ni frecuencia, ni "Última corrida" (que sale de `run_health`), ni aviso.
    rememberSelection([]);

    render(<DriveSyncLogPage />);

    expect(mockApiClient).not.toHaveBeenCalled();
    expect(screen.queryByText(/Corre cada/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/sincronización automática/i)).not.toBeInTheDocument();
    expect(screen.queryByTestId("drive-sync-run-header")).not.toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// drive-sync-aislar-cambio-y-alertar — run_health: el aviso y "Última corrida"
// ---------------------------------------------------------------------------

const FAILING_SINCE = "2026-09-29T11:50:00Z";

/** Una página cuyos eventos son de `run-2026-09-18` y con el `run_health` dado. */
function pageWithHealth(runHealth: DriveSyncRunHealth[]): DriveSyncEventPage {
  return { ...PAGE, run_health: runHealth };
}

function failingHealth(overrides: Partial<DriveSyncRunHealth> = {}): DriveSyncRunHealth {
  return buildHealth({
    consecutive_failures: 2,
    failing_since: FAILING_SINCE,
    last_error_code: "DriveUnavailable",
    last_run_id: "run-fallida",
    last_run_at: "2026-09-29T12:05:00Z",
    last_outcome: "failed",
    failures_alerting: true,
    alerting: true,
    ...overrides,
  });
}

function healthAlert(): HTMLElement {
  return screen.getByTestId("drive-sync-run-health-alert");
}

describe("drive-sync-log - el aviso de corridas fallidas seguidas", () => {
  it("test_drive_sync_log_alerts_consecutive_failures_with_role_alert", async () => {
    mockApiClient.mockResolvedValue(
      pageWithHealth([failingHealth({ collection_ids: ["col-1"] })])
    );

    render(<DriveSyncLogPage />);

    const alert = await screen.findByRole("alert");
    expect(alert).toBe(healthAlert());
    expect(alert.textContent).toBe(
      `2 corridas fallidas seguidas desde ${formatEventMoment(FAILING_SINCE)} en Tienda Nube.` +
        " Último error: DriveUnavailable."
    );
    // Sin enlaces ni botones: el aviso informa, no navega ni muta.
    expect(within(alert).queryByRole("link")).not.toBeInTheDocument();
    expect(within(alert).queryByRole("button")).not.toBeInTheDocument();
  });

  it("test_drive_sync_log_alert_renders_one_line_per_failing_drive", async () => {
    mockApiClient.mockResolvedValue(
      pageWithHealth([
        failingHealth({ drive_id: "drive-a", collection_ids: ["col-1"] }),
        // El id sin nombre conocido cae al id; y sin código no hay "Último error".
        failingHealth({
          drive_id: "drive-b",
          collection_ids: ["col-2", "col-sin-nombre"],
          consecutive_failures: 3,
          last_error_code: null,
        }),
        buildHealth({ drive_id: "drive-c", collection_ids: ["col-3"] }),
      ])
    );

    render(<DriveSyncLogPage />);

    await screen.findByRole("alert");
    expect(screen.getAllByRole("alert")).toHaveLength(1);
    const lines = within(healthAlert()).getAllByTestId("drive-sync-run-health-alert-line");
    expect(lines.map((line) => line.textContent)).toEqual([
      `2 corridas fallidas seguidas desde ${formatEventMoment(FAILING_SINCE)} en Tienda Nube.` +
        " Último error: DriveUnavailable.",
      `3 corridas fallidas seguidas desde ${formatEventMoment(FAILING_SINCE)} en Manuales, col-sin-nombre.`,
    ]);
    expect(healthAlert().textContent).not.toContain("col-3");
  });

  it("test_drive_sync_log_alert_stays_on_older_pages_filters_and_the_bucket", async () => {
    mockApiClient.mockResolvedValue(
      pageWithHealth([failingHealth({ collection_ids: ["col-1"] })])
    );
    render(<DriveSyncLogPage />);
    await screen.findByTestId("drive-sync-run-health-alert");

    // Página 2: la respuesta NUEVA es la que manda, así que se espera su petición.
    await userEvent.click(screen.getByRole("button", { name: /más antiguos/i }));
    await waitFor(() => expect(mockApiClient).toHaveBeenCalledTimes(2));
    expect(await screen.findByTestId("drive-sync-run-health-alert")).toBeInTheDocument();

    // Con filtro por archivo.
    await userEvent.type(screen.getByLabelText(/Filtrar por Archivo/i), "abc");
    await waitFor(() => {
      const urls = mockApiClient.mock.calls.map((call) => call[0] as string);
      expect(urls.some((url) => url.includes("file_id=abc"))).toBe(true);
    });
    expect(await screen.findByTestId("drive-sync-run-health-alert")).toBeInTheDocument();

    // En el bucket sin colección.
    await userEvent.click(screen.getByLabelText("Fuera de toda carpeta vinculada"));
    await waitFor(() => {
      const urls = mockApiClient.mock.calls.map((call) => call[0] as string);
      expect(urls.some((url) => url.includes("unattributed=true"))).toBe(true);
    });
    expect(await screen.findByTestId("drive-sync-run-health-alert")).toBeInTheDocument();
  });

  it("test_drive_sync_log_shows_no_alert_while_every_drive_is_healthy", async () => {
    // El default de PAGE es una entrada sana: ningún `alert` en la pantalla.
    render(<DriveSyncLogPage />);
    await screen.findByTestId("drive-sync-run-header");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.queryByTestId("drive-sync-run-health-alert")).not.toBeInTheDocument();
  });
});

// Corrección RESILIENCE-001: un cursor retenido indefinidamente registra
// corridas `ok`, así que la racha de fallas nunca lo ve. El servidor decide
// CADA causa con su propia constante (`failures_alerting`, `held_alerting`);
// la pantalla no escribe ningún umbral.
const HELD_SINCE = "2026-09-29T08:05:00Z";

function heldHealth(overrides: Partial<DriveSyncRunHealth> = {}): DriveSyncRunHealth {
  return buildHealth({
    held_runs: 5,
    cursor_held_since: HELD_SINCE,
    held_alerting: true,
    alerting: true,
    ...overrides,
  });
}

const HELD_LINE = (names: string) =>
  `Cursor retenido desde ${formatEventMoment(HELD_SINCE)}: los cambios nuevos de Drive ` +
  `pueden no estar llegando a la ingesta (${names}).`;

describe("drive-sync-log - el aviso de cursor retenido", () => {
  it("test_drive_sync_log_alerts_a_held_cursor_with_its_own_line", async () => {
    mockApiClient.mockResolvedValue(pageWithHealth([heldHealth({ collection_ids: ["col-1"] })]));

    render(<DriveSyncLogPage />);

    const alert = await screen.findByRole("alert");
    expect(alert).toBe(healthAlert());
    const held = within(alert).getAllByTestId("drive-sync-run-health-held-line");
    expect(held.map((line) => line.textContent)).toEqual([HELD_LINE("Tienda Nube")]);
    // Sin racha: la línea de fallas no se inventa un "0 corridas fallidas".
    expect(within(alert).queryByTestId("drive-sync-run-health-alert-line")).not.toBeInTheDocument();
    expect(alert.textContent).not.toContain("corridas fallidas");
  });

  it("test_drive_sync_log_shows_both_lines_when_both_causes_alert", async () => {
    mockApiClient.mockResolvedValue(
      pageWithHealth([
        failingHealth({
          collection_ids: ["col-1"],
          held_runs: 4,
          cursor_held_since: HELD_SINCE,
          held_alerting: true,
        }),
      ])
    );

    render(<DriveSyncLogPage />);

    const alert = await screen.findByRole("alert");
    expect(within(alert).getAllByTestId("drive-sync-run-health-alert-line")).toHaveLength(1);
    expect(
      within(alert)
        .getAllByTestId("drive-sync-run-health-held-line")
        .map((line) => line.textContent)
    ).toEqual([HELD_LINE("Tienda Nube")]);
  });

  it("test_drive_sync_log_shows_no_held_line_below_the_server_threshold", async () => {
    // Tres corridas retenidas son un diferimiento normal: el servidor no avisa.
    // Y una racha de fallas con cursor retenido debajo del umbral muestra SOLO
    // la línea de fallas: la causa la dice `held_alerting`, no `alerting`.
    mockApiClient.mockResolvedValue(
      pageWithHealth([
        buildHealth({
          drive_id: "drive-a",
          collection_ids: ["col-1"],
          held_runs: 3,
          cursor_held_since: HELD_SINCE,
        }),
        failingHealth({
          drive_id: "drive-b",
          collection_ids: ["col-2"],
          held_runs: 3,
          cursor_held_since: HELD_SINCE,
        }),
      ])
    );

    render(<DriveSyncLogPage />);

    const alert = await screen.findByRole("alert");
    expect(within(alert).getAllByTestId("drive-sync-run-health-alert-line")).toHaveLength(1);
    expect(within(alert).queryByTestId("drive-sync-run-health-held-line")).not.toBeInTheDocument();
    expect(alert.textContent).not.toContain("Cursor retenido");
  });

  it("test_drive_sync_log_run_header_does_not_call_a_held_run_plainly_correct", async () => {
    mockApiClient.mockResolvedValue(pageWithHealth([heldHealth({ last_run_id: "run-retenida" })]));

    render(<DriveSyncLogPage />);

    const header = await screen.findByTestId("drive-sync-run-header");
    expect(header.textContent).toContain(
      `${formatEventMoment("2026-09-18T12:05:00Z")} · correcta, con el cursor retenido · ` +
        "identificador run-retenida"
    );
  });

  it("test_drive_sync_log_run_header_stays_plainly_correct_below_the_held_threshold", async () => {
    mockApiClient.mockResolvedValue(
      pageWithHealth([buildHealth({ held_runs: 3, cursor_held_since: HELD_SINCE })])
    );

    render(<DriveSyncLogPage />);

    const header = await screen.findByTestId("drive-sync-run-header");
    expect(header.textContent).toContain(" · correcta · identificador run-2026-09-18");
    expect(header.textContent).not.toContain("cursor retenido");
  });
});

describe("drive-sync-log - la última corrida sale de run_health", () => {
  it("test_drive_sync_log_run_header_comes_from_run_health_not_the_newest_event", async () => {
    // Los eventos de la página son de `run-2026-09-18`; la última corrida de la
    // unidad es otra, fallida. Es el incidente del 2026-09-29: el evento más
    // nuevo era de una corrida vieja y la tarjeta se veía sana.
    const lastRunAt = "2026-09-29T12:05:00Z";
    mockApiClient.mockResolvedValue(
      pageWithHealth([failingHealth({ last_run_id: "run-B", last_run_at: lastRunAt })])
    );

    render(<DriveSyncLogPage />);

    const header = await screen.findByTestId("drive-sync-run-header");
    expect(header.textContent).toContain(
      `${formatEventMoment(lastRunAt)} · fallida · identificador run-B`
    );
    expect(header.textContent).not.toContain("run-2026-09-18");
  });

  it("test_drive_sync_log_run_header_counts_the_events_of_the_run_it_shows", async () => {
    // D9: el conteo es de `last_run_id`, no del `run_id` de `events[0]`. Con
    // dos eventos de la corrida vieja arriba y uno de la mostrada, contar por
    // `events[0]` diría "2" junto al identificador de la otra corrida.
    rememberSelection(["col-1"]);
    mockApiClient.mockResolvedValue({
      ...PAGE,
      events: [
        buildEvent({ id: "ev-3", seq: 3, run_id: "run-A", occurred_at: "2026-09-29T12:30:00Z" }),
        buildEvent({ id: "ev-2", seq: 2, run_id: "run-A", occurred_at: "2026-09-29T12:25:00Z" }),
        buildEvent({ id: "ev-1", seq: 1, run_id: "run-B", occurred_at: "2026-09-29T12:10:00Z" }),
      ],
      run_health: [
        buildHealth({ collection_ids: ["col-1"], last_run_id: "run-B", last_run_at: "2026-09-29T12:05:00Z" }),
      ],
    });

    render(<DriveSyncLogPage />);

    const header = await screen.findByTestId("drive-sync-run-header");
    expect(header.textContent).toContain("identificador run-B");
    expect(header.textContent).toMatch(/ · 1 evento en esta página$/);
  });

  it("test_drive_sync_log_run_header_picks_the_most_recent_run_across_drives", async () => {
    // Ordenadas por `drive_id`, la PRIMERA es la más vieja: tomar `[0]` mostraría
    // la corrida equivocada.
    mockApiClient.mockResolvedValue(
      pageWithHealth([
        buildHealth({
          drive_id: "drive-a",
          collection_ids: ["col-1"],
          last_run_id: "run-vieja",
          last_run_at: "2026-09-29T10:05:00Z",
        }),
        buildHealth({
          drive_id: "drive-b",
          collection_ids: ["col-2"],
          last_run_id: "run-nueva",
          last_run_at: "2026-09-29T12:20:00Z",
        }),
      ])
    );

    render(<DriveSyncLogPage />);

    const header = await screen.findByTestId("drive-sync-run-header");
    expect(header.textContent).toContain(
      `${formatEventMoment("2026-09-29T12:20:00Z")} · correcta · identificador run-nueva`
    );
    expect(header.textContent).not.toContain("run-vieja");
  });

  it("test_drive_sync_log_hides_the_run_header_without_run_health", async () => {
    mockApiClient.mockResolvedValue(pageWithHealth([]));

    render(<DriveSyncLogPage />);

    // Los eventos SÍ llegaron: la ausencia es por `run_health`, no por la carga.
    await waitFor(() =>
      expect(screen.getAllByTestId("drive-sync-event-row")).toHaveLength(2)
    );
    expect(screen.queryByTestId("drive-sync-run-header")).not.toBeInTheDocument();
    expect(screen.queryByText("Última corrida")).not.toBeInTheDocument();
  });

  it("test_drive_sync_log_run_header_count_only_on_the_first_unfiltered_page", async () => {
    // La regla del conteo en los otros dos ejes: página vieja y bucket.
    rememberSelection(["col-1"]);
    const view = render(<DriveSyncLogPage />);
    expect((await screen.findByTestId("drive-sync-run-header")).textContent).toMatch(
      /2 eventos en esta página/
    );

    await userEvent.click(screen.getByRole("button", { name: /más antiguos/i }));
    await waitFor(() => expect(mockApiClient).toHaveBeenCalledTimes(2));
    const older = await screen.findByTestId("drive-sync-run-header");
    expect(older.textContent).toContain("run-2026-09-18");
    expect(older.textContent).not.toMatch(/en esta página/);
    view.unmount();

    render(<DriveSyncLogPage />);
    await screen.findByTestId("drive-sync-run-header");
    await userEvent.click(screen.getByLabelText("Fuera de toda carpeta vinculada"));
    await waitFor(() => {
      const urls = mockApiClient.mock.calls.map((call) => call[0] as string);
      expect(urls.some((url) => url.includes("unattributed=true"))).toBe(true);
    });
    const bucket = await screen.findByTestId("drive-sync-run-header");
    expect(bucket.textContent).toContain("run-2026-09-18");
    expect(bucket.textContent).not.toMatch(/en esta página/);
  });
});
