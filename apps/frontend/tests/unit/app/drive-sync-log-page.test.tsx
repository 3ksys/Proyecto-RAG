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

// EL STORE VA REAL, NO MOCKEADO. La pantalla monta su PROPIO selector, y el
// selector ESCRIBE el store: con un doble sin reactividad, elegir una coleccion
// no cambia nada y `test_..._fetches_on_select` no podria fallar. El store es
// estado cliente puro -sin HTTP y sin token-, asi que usarlo de verdad no
// agrega ninguna frontera al test.
import DriveSyncLogPage from "@/app/(app)/drive-sync-log/page";
import { apiClient } from "@/lib/api/client";
import { useCollections } from "@/lib/api/useCollections";
import { collectionStore } from "@/stores/collectionStore";
import { authStore } from "@/stores/authStore";
import { EVENT_COPY } from "@/lib/driveSyncEventCopy";
import { DRIVE_SYNC_EVENTS_POLL_INTERVAL_MS } from "@/lib/api/useDriveSyncEvents";
import type { DriveSyncEvent, DriveSyncEventPage } from "@/types/api";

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

const BASE_CLAIMS = { sub: "u-1", org_id: "org-1", jti: "jti-1", exp: 9999999999 };

beforeEach(() => {
  vi.clearAllMocks();
  // `clearAllMocks` no toca un store real: la seleccion se restituye a mano.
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
    expect(screen.queryByLabelText(/seleccionar colección/i)).not.toBeInTheDocument();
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
// 6.1 / 6.2 / 6.3 - ningun control de la bitacora pide sin coleccion
// ---------------------------------------------------------------------------

describe("drive-sync-log - la guarda del refresco", () => {
  it("test_drive_sync_log_refresh_never_requests_without_a_collection", async () => {
    // `enabled: !!collectionId` NO es la guarda: un `refetch()` manual de
    // TanStack Query corre igual con `enabled` en falso, y eso es exactamente
    // lo que producia `GET /collections/null/drive-sync-events` -> 403 en dev.
    collectionStore.getState().clear();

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

// ---------------------------------------------------------------------------
// 5.1 / 5.2 / 5.4 - selector propio y estados honestos
// ---------------------------------------------------------------------------

/** El encabezado: el `<h1>` y su bajada. Es donde iba el `—` de relleno. */
function headerBlock(): HTMLElement {
  const heading = screen.getByRole("heading", { level: 1 });
  return heading.parentElement as HTMLElement;
}

describe("drive-sync-log - el selector propio y los estados honestos", () => {
  it("test_drive_sync_log_without_a_collection_asks_for_one_instead_of_claiming_there_are_no_events", async () => {
    collectionStore.getState().clear();

    render(<DriveSyncLogPage />);

    // La mitad POSITIVA: dice que hay que elegir. Se ancla en la copy de la
    // pantalla: el placeholder del selector tambien dice "Elegí una colección".
    expect(
      screen.getByText(/elegí una colección para ver sus eventos/i)
    ).toBeInTheDocument();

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
  });

  it("test_drive_sync_log_renders_its_own_collection_selector_and_fetches_on_select", async () => {
    // Compartir el `collectionStore` NO alcanza: el unico control que lo
    // escribe vive en `SourcesFilterBar`, dentro de `/sources`. Un usuario que
    // entra directo a la bitacora no tiene forma de elegir nada.
    collectionStore.getState().clear();

    render(<DriveSyncLogPage />);

    expect(mockApiClient).not.toHaveBeenCalled();

    const selector = screen.getByLabelText(/seleccionar colección/i);
    await userEvent.selectOptions(selector, "col-2");

    await waitFor(() => expect(mockApiClient).toHaveBeenCalledTimes(1));
    expect(mockApiClient.mock.calls[0][0] as string).toContain(
      "/collections/col-2/drive-sync-events"
    );
  });

  it("test_drive_sync_log_resets_the_cursor_stack_when_the_collection_changes", async () => {
    // Correccion del keyset, no usabilidad: un cursor tomado sobre una
    // secuencia apunta a una posicion que en otra secuencia no existe.
    render(<DriveSyncLogPage />);
    await waitFor(() => expect(mockApiClient).toHaveBeenCalledTimes(1));

    await userEvent.click(screen.getByRole("button", { name: /más antiguos/i }));
    await waitFor(() => expect(mockApiClient).toHaveBeenCalledTimes(2));
    expect(mockApiClient.mock.calls[1][0] as string).toContain("before=");

    await userEvent.selectOptions(
      screen.getByLabelText(/seleccionar colección/i),
      "col-2"
    );

    await waitFor(() => expect(mockApiClient).toHaveBeenCalledTimes(3));
    const thirdUrl = mockApiClient.mock.calls[2][0] as string;
    expect(thirdUrl).toContain("/collections/col-2/drive-sync-events");
    expect(thirdUrl).not.toContain("before=");
  });
});

// ---------------------------------------------------------------------------
// 6.4 / 6.5 / 6.6 - el selector de la bitacora ofrece solo lo vinculado
// ---------------------------------------------------------------------------

const LINKED = { id: "col-1", name: "Tienda Nube", has_linked_drive_folder: true };
const UNLINKED = { id: "col-2", name: "Manuales", has_linked_drive_folder: false };

/**
 * Los tres contenedores que montan el selector COMPARTIDO. Si alguno filtrara
 * por el booleano de vinculo, el filtro habria dejado de ser exclusivo de la
 * bitacora y `/sources` perderia colecciones legitimas.
 */
const SHARED_SELECTOR_PAGES = [
  "app/(app)/sources/page.tsx",
  "app/(app)/chat/page.tsx",
  "app/(app)/chat/[conversationId]/page.tsx",
  "components/molecules/CollectionSelector.tsx",
];

describe("drive-sync-log - solo colecciones con carpeta vinculada", () => {
  it("test_drive_sync_log_selector_offers_only_collections_with_a_linked_folder", async () => {
    mockCollections([LINKED, UNLINKED]);
    collectionStore.getState().setActiveCollectionId(LINKED.id);

    render(<DriveSyncLogPage />);

    // MITAD 1 - la bitacora ofrece exactamente la vinculada. Una coleccion sin
    // carpeta nunca va a tener eventos: ofrecerla es ofrecer un callejon sin
    // salida indistinguible de una carpeta rota.
    const options = within(
      screen.getByLabelText(/seleccionar colección/i)
    ).getAllByRole("option");
    expect(options.map((option) => (option as HTMLOptionElement).value)).toEqual([
      LINKED.id,
    ]);

    // MITAD 2 - y el filtro es EXCLUSIVO de esta pantalla. Sin esta mitad, el
    // mutante que filtra dentro del componente compartido -y rompe `/sources`,
    // donde una coleccion sin carpeta es una coleccion legitima a la que se le
    // van a cargar fuentes- sobrevive. Va en el MISMO test a proposito.
    const { readFileSync } = await import("fs");
    const { resolve } = await import("path");
    const shared = SHARED_SELECTOR_PAGES.map(
      (rel) => [rel, readFileSync(resolve(process.cwd(), rel), "utf-8")] as const
    );
    // Anclaje anti-vacuidad: un barrido que no leyo nada pasa siempre.
    expect(shared).toHaveLength(4);
    for (const [rel, source] of shared) {
      expect(source.length, rel).toBeGreaterThan(500);
      expect(source, rel).not.toContain("has_linked_drive_folder");
    }
  });

  it("test_drive_sync_log_explains_an_active_collection_without_a_linked_folder", async () => {
    mockCollections([LINKED, UNLINKED]);
    collectionStore.getState().setActiveCollectionId(UNLINKED.id);

    render(<DriveSyncLogPage />);

    expect(
      screen.getByText(/no tiene una carpeta de Drive vinculada/i)
    ).toBeInTheDocument();
    expect(
      screen.queryByText(/No hay eventos de sincronización para mostrar/i)
    ).not.toBeInTheDocument();
    // Y no se pide nada: la bitacora de una coleccion sin carpeta no existe.
    expect(mockApiClient).not.toHaveBeenCalled();
  });

  it("test_drive_sync_log_states_that_no_collection_has_a_linked_folder", async () => {
    mockCollections([UNLINKED]);
    collectionStore.getState().setActiveCollectionId(UNLINKED.id);

    render(<DriveSyncLogPage />);

    expect(
      screen.getByText(/ninguna de tus colecciones tiene una carpeta de Drive vinculada/i)
    ).toBeInTheDocument();
    // Ni un desplegable vacio sin explicacion...
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
    // ...ni el vacio del componente compartido, que dice "No hay colecciones
    // asignadas" y seria OTRA afirmacion falsa: colecciones hay, vinculadas no.
    expect(
      screen.queryByText(/No hay colecciones asignadas/i)
    ).not.toBeInTheDocument();
  });
});

describe("drive-sync-log - mientras `GET /collections` no resolvio", () => {
  it("test_drive_sync_log_does_not_claim_anything_about_the_link_while_collections_load", async () => {
    // Encontrado leyendo el GREEN de 6.6, no por una tarea: con `data`
    // todavia en `undefined` no se sabe NADA del vinculo, asi que las dos
    // explicaciones son afirmaciones sin respaldo. Es la misma familia de
    // defecto que el cambio entero viene a cerrar -afirmar sobre datos que no
    // se pidieron- solo que dura un frame.
    mockCollections({ data: undefined });
    collectionStore.getState().setActiveCollectionId("col-1");

    render(<DriveSyncLogPage />);

    expect(
      screen.queryByText(/no tiene una carpeta de Drive vinculada/i)
    ).not.toBeInTheDocument();
    expect(
      screen.queryByText(/ninguna de tus colecciones tiene una carpeta/i)
    ).not.toBeInTheDocument();
  });
});
// ---------------------------------------------------------------------------
// U1 - el fallo de `GET /collections` se anuncia como tal
// ---------------------------------------------------------------------------

/**
 * El mensaje de estado de la pantalla: el parrafo que explica POR QUE no hay
 * tabla. Se lo toma como el ultimo `<p>` del `<main>` -el primero es la bajada
 * del encabezado- y el anclaje de longitud existe para que un cambio de forma
 * rompa el test en vez de hacerlo leer otra cosa en silencio.
 */
function statusText(): string {
  const paragraphs = Array.from(screen.getByRole("main").querySelectorAll("p"));
  expect(paragraphs).toHaveLength(2);
  return paragraphs[paragraphs.length - 1].textContent ?? "";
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
    // "elegi una coleccion" nombrando un control que no existe, sin decir en
    // ningun lado que la peticion fallo. El `query.isError` que si se muestra
    // es el de EVENTOS, y esa query esta deshabilitada.
    mockCollectionsFailure();
    collectionStore.getState().setActiveCollectionId("col-1");

    render(<DriveSyncLogPage />);

    expect(screen.getByRole("alert").textContent).toMatch(
      /no se pudo leer (la lista de )?(tus )?colecciones/i
    );
    // Y NO pide elegir: no hay selector montado que pueda atender el pedido.
    expect(screen.queryByText(/elegí una colección/i)).not.toBeInTheDocument();
    // Ninguna peticion de eventos: sin coleccion consultable no se pide nada.
    expect(mockApiClient).not.toHaveBeenCalled();
  });

  it("test_drive_sync_log_keeps_loading_failed_and_unlinked_as_three_distinct_states", async () => {
    // El test que se pone rojo si los tres vuelven a colapsar en el mismo DOM.
    // Antes de U1, "cargando" y "fallo" renderizaban EXACTAMENTE el mismo
    // parrafo, asi que el test del estado de carga assertaba el DOM del fallo
    // sin distinguirlos.
    collectionStore.getState().setActiveCollectionId("col-1");

    mockCollections({ data: undefined });
    const loading = render(<DriveSyncLogPage />);
    const loadingText = statusText();
    loading.unmount();

    mockCollectionsFailure();
    const failed = render(<DriveSyncLogPage />);
    const failedText = statusText();
    failed.unmount();

    mockCollections([UNLINKED]);
    collectionStore.getState().setActiveCollectionId(UNLINKED.id);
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
// U2 - "Ultima corrida" no se afirma sobre un subconjunto filtrado
// ---------------------------------------------------------------------------

describe("drive-sync-log - el encabezado de corrida con un filtro activo", () => {
  it("test_drive_sync_log_hides_the_run_header_when_a_file_filter_narrows_the_page", async () => {
    // El encabezado se ocultaba SOLO al paginar hacia atras. Pero el handler
    // del filtro vacia la pila, asi que con un filtro activo volvia a montarse
    // presentando `events[0]` -el mas nuevo DEL SUBCONJUNTO- rotulado "Ultima
    // corrida", con su fecha y su identificador. Si el archivo filtrado no
    // participo de la corrida mas reciente, la pantalla afirma que una corrida
    // vieja es la ultima.
    render(<DriveSyncLogPage />);
    await waitFor(() =>
      expect(screen.getByTestId("drive-sync-run-header")).toBeInTheDocument()
    );

    await userEvent.type(screen.getByLabelText(/Filtrar por Archivo/i), "abc");

    await waitFor(() =>
      expect(screen.queryByTestId("drive-sync-run-header")).not.toBeInTheDocument()
    );
  });

  it("test_drive_sync_log_hides_the_run_header_in_the_unattributed_bucket", async () => {
    // El bucket sin coleccion es OTRA secuencia: su evento mas nuevo no es la
    // ultima corrida de la coleccion, y puede no ser la ultima de nada.
    render(<DriveSyncLogPage />);
    await waitFor(() =>
      expect(screen.getByTestId("drive-sync-run-header")).toBeInTheDocument()
    );

    await userEvent.click(
      screen.getByLabelText(/Fuera de toda carpeta vinculada/i)
    );

    await waitFor(() =>
      expect(screen.queryByTestId("drive-sync-run-header")).not.toBeInTheDocument()
    );
  });

  it("test_drive_sync_log_keeps_the_run_header_when_only_the_page_size_changes", async () => {
    // FRONTERA DELIBERADA, y es la mitad anti-regresion de las dos de arriba.
    // Cambiar el tamano de pagina tambien vacia la pila, pero NO recorta el
    // conjunto: la secuencia es la misma y `events[0]` sigue siendo el evento
    // mas nuevo de verdad. Ocultar el encabezado ahi seria esconder un dato
    // correcto, asi que la guarda mira el FILTRO, no el reseteo de la pila.
    render(<DriveSyncLogPage />);
    await waitFor(() =>
      expect(screen.getByTestId("drive-sync-run-header")).toBeInTheDocument()
    );

    await userEvent.selectOptions(
      screen.getByLabelText(/Eventos por página/i),
      "100"
    );

    await waitFor(() => expect(mockApiClient).toHaveBeenCalledTimes(2));
    expect(screen.getByTestId("drive-sync-run-header")).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// U3 - no se afirma nada del vinculo de una coleccion que el cliente no conoce
// ---------------------------------------------------------------------------

describe("drive-sync-log - una coleccion activa que no esta en el conjunto resuelto", () => {
  it("test_drive_sync_log_says_nothing_about_the_link_of_a_collection_it_does_not_know", async () => {
    // `activeCollectionIsUnlinked` era verdadero para CUALQUIER activa ausente
    // del conjunto de vinculadas, incluido el caso en que no esta en el
    // conjunto resuelto en absoluto: acceso revocado, coleccion borrada, o un
    // identificador persistido en `sessionStorage` que ya no es del usuario.
    // Ahi la pantalla afirmaba que NO TIENE CARPETA VINCULADA, que es una
    // afirmacion sobre el estado de vinculo de una coleccion de la que el
    // cliente no sabe nada. Es la misma familia que el cambio entero cierra.
    mockCollections([LINKED, UNLINKED]);
    collectionStore.getState().setActiveCollectionId("col-que-ya-no-existe");

    render(<DriveSyncLogPage />);

    expect(
      screen.queryByText(/no tiene una carpeta de Drive vinculada/i)
    ).not.toBeInTheDocument();
    // Lo unico que se puede decir con verdad: hay vinculadas, elegi una.
    expect(screen.getByText(/elegí una colección para ver sus eventos/i)).toBeInTheDocument();
    // Y el selector tampoco muestra como elegida a una coleccion que no lo esta:
    // el id persistido no esta en la lista, asi que se ve el placeholder
    // (chat-query §selector-de-coleccion-…, el caso del id ausente).
    const selector = screen.getByLabelText(/seleccionar colección/i) as HTMLSelectElement;
    expect(selector.value).toBe("");
    expect(selector.selectedOptions[0]?.textContent).toBe("Elegí una colección");
    expect(mockApiClient).not.toHaveBeenCalled();
  });

  it("test_drive_sync_log_still_explains_a_known_active_collection_without_a_folder", async () => {
    // Mitad anti-regresion: cuando la activa SI esta en el conjunto resuelto,
    // el cliente sabe que no tiene carpeta y lo dice. Sin esta mitad, borrar la
    // explicacion entera pasaria el test de arriba.
    mockCollections([LINKED, UNLINKED]);
    collectionStore.getState().setActiveCollectionId(UNLINKED.id);

    render(<DriveSyncLogPage />);

    expect(
      screen.getByText(/no tiene una carpeta de Drive vinculada/i)
    ).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// U4 - la guarda del refresco mira la coleccion CONSULTABLE, no la activa
// ---------------------------------------------------------------------------

describe("drive-sync-log - la guarda del refresco con una activa no vinculada", () => {
  it("test_drive_sync_log_refresh_is_disabled_when_the_active_collection_is_not_linked", async () => {
    // EL UNICO TEST DE LA GUARDA LIMPIABA EL STORE, y con el store vacio
    // `activeCollectionId` y `queryCollectionId` son los dos nulos: las dos
    // variantes se comportan igual, asi que volver a `disabled={!activeCollectionId}`
    // -un solo token- no ponia rojo nada. La divergencia entre "coleccion
    // activa" y "coleccion consultable" la introdujo este mismo cambio, y sin
    // este test su mutante sobrevive reproduciendo literalmente el 403 de dev:
    // `refetch()` corriendo con coleccion nula.
    mockCollections([LINKED, UNLINKED]);
    collectionStore.getState().setActiveCollectionId(UNLINKED.id);

    render(<DriveSyncLogPage />);

    const refresh = screen.getByRole("button", { name: /^Actualizar$/i });
    expect(refresh).toBeDisabled();

    await userEvent.click(refresh);
    await act(async () => {
      await Promise.resolve();
    });

    expect(mockApiClient).not.toHaveBeenCalled();
  });

  it("test_drive_sync_log_refresh_stays_enabled_when_the_active_collection_is_linked", async () => {
    // Mitad anti-regresion: la guarda nueva MUST NOT apagar el boton en el caso
    // normal. Sin ella, `disabled` en duro tambien pasaria el test de arriba.
    mockCollections([LINKED, UNLINKED]);
    collectionStore.getState().setActiveCollectionId(LINKED.id);

    render(<DriveSyncLogPage />);

    expect(screen.getByRole("button", { name: /^Actualizar$/i })).toBeEnabled();
  });
});

// ---------------------------------------------------------------------------
// la-pantalla-dice-cada-cuanto-corre-el-sincronizador
// ---------------------------------------------------------------------------

describe("drive-sync-log - la frecuencia del sincronizador", () => {
  it("test_drive_sync_log_shows_the_schedule_even_without_the_run_header", async () => {
    // El texto va FUERA de la condicion del encabezado: un filtro por archivo
    // oculta "Ultima corrida", y la frecuencia tiene que seguir visible.
    render(<DriveSyncLogPage />);
    await waitFor(() =>
      expect(screen.getByTestId("drive-sync-run-header")).toBeInTheDocument()
    );

    await userEvent.type(screen.getByLabelText(/Filtrar por Archivo/i), "abc");

    await waitFor(() =>
      expect(screen.queryByTestId("drive-sync-run-header")).not.toBeInTheDocument()
    );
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
    // Sin coleccion no hay peticion, y sin respuesta no se afirma nada.
    collectionStore.getState().clear();

    render(<DriveSyncLogPage />);

    expect(mockApiClient).not.toHaveBeenCalled();
    expect(screen.queryByText(/Corre cada/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/sincronización automática/i)).not.toBeInTheDocument();
  });
});
