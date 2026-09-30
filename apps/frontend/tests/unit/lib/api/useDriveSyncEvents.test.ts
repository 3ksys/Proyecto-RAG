/**
 * useDriveSyncEvents.test.ts — Strict TDD (RED first). drive-sync-event-log, unidad 6.1.
 *
 * TanStack Query hook para `GET /drive-sync-events?collection_id=…`, el ÚNICO
 * lugar del frontend que habla HTTP con la bitácora: `components/` y `app/`
 * tienen prohibido importar `lib/api/client`, ni siquiera type-only
 * (`test_drive_sync_log_screen_does_not_import_the_http_client`).
 *
 * EL TEST DEL INTERVALO USA TIMERS FALSOS, Y ESA ES LA ÚNICA FORMA DE QUE PUEDA
 * FALLAR (D15). Sin timers falsos, un test de "se refresca sola" pasa con
 * `refetchInterval` Y sin él — el intervalo real nunca vence dentro del test.
 * Es exactamente la familia de defecto que este ciclo lleva encontrada cinco
 * veces: un test que no puede fallar. Con timers falsos, borrar
 * `refetchInterval` deja el contador de llamadas en 1 y el test rojo.
 *
 * EL CURSOR VIAJA OPACO. El hook NO lo decodifica, NO lo parsea y NO lo
 * reconstruye: lo devuelve el servidor y vuelve tal cual en `before`. El test lo
 * fija con un cursor que contiene caracteres que `URLSearchParams` DEBE escapar,
 * porque un hook que lo concatenara a mano produciría una URL distinta.
 *
 * SIN MUTACIONES. La pantalla es de lectura pura (spec
 * `la-pantalla-es-una-sola-tabla-de-eventos-de-archivo`), así que este módulo no
 * puede declarar un `useMutation`: sin mutación no hay `onSuccess` de nivel hook
 * que sobreviva al desmontaje, que es el CRITICAL que este repo ya pagó.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { renderHook, waitFor, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import type { ReactNode } from "react";
import type { DriveSyncEventPage } from "@/types/api";

vi.mock("@/lib/api/client", () => ({
  apiClient: vi.fn(),
}));

import { apiClient } from "@/lib/api/client";
import {
  useDriveSyncEvents,
  DRIVE_SYNC_EVENTS_POLL_INTERVAL_MS,
  DEFAULT_DRIVE_SYNC_EVENTS_PAGE_SIZE,
  DRIVE_SYNC_EVENTS_MAX_COLLECTIONS,
  driveSyncEventsQueryKey,
} from "@/lib/api/useDriveSyncEvents";

const mockApiClient = vi.mocked(apiClient);

function makeWrapper() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return function Wrapper({ children }: { children: ReactNode }) {
    return createElement(QueryClientProvider, { client }, children);
  };
}

const SYNC_SCHEDULE = { enabled: true, minutes_past_hour: [5, 20, 35, 50] };

const EMPTY_PAGE: DriveSyncEventPage = {
  events: [],
  next_cursor: null,
  sync_schedule: SYNC_SCHEDULE,
  run_health: [],
};

beforeEach(() => {
  vi.clearAllMocks();
  mockApiClient.mockResolvedValue(EMPTY_PAGE);
});

describe("useDriveSyncEvents — la llamada", () => {
  it("test_use_drive_sync_events_requests_the_multi_collection_keyset_page", async () => {
    // La ruta bare de la selección: `collection_id` REPETIDO, uno por id. La
    // ruta colección-scopeada se retiró en el backend (D1) y ya responde 404.
    const page: DriveSyncEventPage = {
      events: [],
      next_cursor: "b3BhcXVl",
      sync_schedule: SYNC_SCHEDULE,
      run_health: [],
    };
    mockApiClient.mockResolvedValue(page);

    const { result } = renderHook(
      () => useDriveSyncEvents({ collectionIds: ["col-1", "col-2"] }),
      { wrapper: makeWrapper() }
    );

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(mockApiClient).toHaveBeenCalledTimes(1);
    const url = mockApiClient.mock.calls[0][0] as string;
    expect(url).toBe(
      `/drive-sync-events?collection_id=col-1&collection_id=col-2&limit=${DEFAULT_DRIVE_SYNC_EVENTS_PAGE_SIZE}`
    );
    expect(result.current.data).toEqual(page);
  });

  it("test_use_drive_sync_events_keys_the_same_set_the_same_way_in_any_order", async () => {
    // El mismo conjunto en otro orden es LA MISMA consulta: misma URL y misma
    // clave de caché. Sin ordenar, "Todas" resuelto en el orden del listado y
    // la misma lista tildada a mano serían dos entradas y dos requests.
    expect(driveSyncEventsQueryKey({ collectionIds: ["b", "a"] })).toEqual(
      driveSyncEventsQueryKey({ collectionIds: ["a", "b"] })
    );
    // Y conjuntos distintos, claves distintas.
    expect(driveSyncEventsQueryKey({ collectionIds: ["a"] })).not.toEqual(
      driveSyncEventsQueryKey({ collectionIds: ["a", "b"] })
    );

    const first = renderHook(() => useDriveSyncEvents({ collectionIds: ["b", "a"] }), {
      wrapper: makeWrapper(),
    });
    await waitFor(() => expect(first.result.current.isSuccess).toBe(true));
    const second = renderHook(() => useDriveSyncEvents({ collectionIds: ["a", "b"] }), {
      wrapper: makeWrapper(),
    });
    await waitFor(() => expect(second.result.current.isSuccess).toBe(true));

    expect(mockApiClient).toHaveBeenCalledTimes(2);
    const [urlBA, urlAB] = mockApiClient.mock.calls.map((call) => call[0] as string);
    expect(urlBA).toBe(urlAB);
    expect(urlAB).toContain("collection_id=a&collection_id=b");
  });

  it("test_use_drive_sync_events_passes_the_cursor_back_untouched", async () => {
    // Un cursor real es base64url de `(occurred_at, seq)`; se le agregan aquí
    // caracteres que OBLIGAN a escapar, para que una concatenación a mano
    // produzca una URL distinta de la de `URLSearchParams`.
    const cursor = "MjAyNi0wOS0xOFQxMDowMDowMFo=|42";

    const { result } = renderHook(
      () => useDriveSyncEvents({ collectionIds: ["col-1"], cursor }),
      { wrapper: makeWrapper() }
    );
    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    const url = mockApiClient.mock.calls[0][0] as string;
    expect(url).toContain(`before=${encodeURIComponent(cursor)}`);
    // El cursor no se parsea: nada de la URL contiene sus partes sueltas.
    expect(url).not.toContain("occurred_at");
    expect(url).not.toContain("seq=");
  });

  it("test_use_drive_sync_events_sends_file_id_only_when_filtering", async () => {
    const wrapper = makeWrapper();
    const withFilter = renderHook(
      () => useDriveSyncEvents({ collectionIds: ["col-1"], fileId: "drive-file-9" }),
      { wrapper }
    );
    await waitFor(() => expect(withFilter.result.current.isSuccess).toBe(true));
    expect(mockApiClient.mock.calls[0][0]).toContain("file_id=drive-file-9");

    mockApiClient.mockClear();
    const withoutFilter = renderHook(
      () => useDriveSyncEvents({ collectionIds: ["col-2"] }),
      { wrapper: makeWrapper() }
    );
    await waitFor(() => expect(withoutFilter.result.current.isSuccess).toBe(true));
    expect(mockApiClient.mock.calls[0][0]).not.toContain("file_id");
  });

  it("test_use_drive_sync_events_is_disabled_without_a_collection", async () => {
    // Vacía: no hay nada que pedir, y el servidor respondería 403.
    renderHook(() => useDriveSyncEvents({ collectionIds: [] }), {
      wrapper: makeWrapper(),
    });
    // Por encima del tope: el servidor respondería 422 (D3).
    const overTheCap = Array.from(
      { length: DRIVE_SYNC_EVENTS_MAX_COLLECTIONS + 1 },
      (_, i) => `col-${i}`
    );
    renderHook(() => useDriveSyncEvents({ collectionIds: overTheCap }), {
      wrapper: makeWrapper(),
    });
    await act(async () => {
      await Promise.resolve();
    });
    expect(mockApiClient).not.toHaveBeenCalled();

    // Mitad anti-vacuidad: exactamente en el tope SÍ pide. Sin ella, un
    // `enabled: false` en duro pasaría las dos de arriba.
    const atTheCap = overTheCap.slice(0, DRIVE_SYNC_EVENTS_MAX_COLLECTIONS);
    const { result } = renderHook(() => useDriveSyncEvents({ collectionIds: atTheCap }), {
      wrapper: makeWrapper(),
    });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(mockApiClient).toHaveBeenCalledTimes(1);
    expect(DRIVE_SYNC_EVENTS_MAX_COLLECTIONS).toBe(50);
  });

  it("test_use_drive_sync_events_honours_an_explicit_page_size", async () => {
    const { result } = renderHook(
      () => useDriveSyncEvents({ collectionIds: ["col-1"], limit: 10 }),
      { wrapper: makeWrapper() }
    );
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(mockApiClient.mock.calls[0][0]).toContain("limit=10");
  });
});

// ---------------------------------------------------------------------------
// D15 — frescura por polling. TIMERS FALSOS: sin ellos este test no puede fallar.
// ---------------------------------------------------------------------------

describe("useDriveSyncEvents — polling (D15)", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("test_use_drive_sync_events_refetches_on_the_polling_interval", async () => {
    vi.useFakeTimers();

    const { result } = renderHook(
      () => useDriveSyncEvents({ collectionIds: ["col-1"] }),
      { wrapper: makeWrapper() }
    );

    await vi.waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(mockApiClient).toHaveBeenCalledTimes(1);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(DRIVE_SYNC_EVENTS_POLL_INTERVAL_MS + 1);
    });

    // Mata al mutante que borra `refetchInterval`: sin él esto queda en 1.
    await vi.waitFor(() => expect(mockApiClient).toHaveBeenCalledTimes(2));
  });

  it("test_drive_sync_events_polling_interval_is_thirty_seconds", () => {
    // El VALOR, no el mecanismo: el mecanismo lo prueba el test de arriba con
    // timers falsos. Esta aserción sola sería vacua y por eso no va sola.
    expect(DRIVE_SYNC_EVENTS_POLL_INTERVAL_MS).toBe(30_000);
  });
});

// ---------------------------------------------------------------------------
// Lectura pura: sin mutaciones (D15)
// ---------------------------------------------------------------------------

describe("useDriveSyncEvents — frontera de lectura pura", () => {
  it("test_use_drive_sync_events_declares_no_mutation", async () => {
    const { readFileSync } = await import("fs");
    const { resolve } = await import("path");
    const source = readFileSync(
      resolve(process.cwd(), "lib/api/useDriveSyncEvents.ts"),
      "utf-8"
    );
    const code = source
      .split("\n")
      .filter((line) => !/^\s*(\*|\/\/)/.test(line))
      .join("\n");
    expect(code).not.toMatch(/useMutation/);
    expect(code).not.toMatch(/onSuccess/);
  });
});

// ---------------------------------------------------------------------------
// Corrección del review, U1 — el bucket sin colección
// ---------------------------------------------------------------------------

describe("useDriveSyncEvents — el bucket fuera de toda carpeta vinculada", () => {
  it("test_use_drive_sync_events_asks_for_the_unattributed_bucket_only_when_requested", async () => {
    const wrapper = makeWrapper();
    // Tres de los 25 códigos se emiten sin `collection_id` — `unattributed`,
    // `cursor_held` y `budget_starved` —, y en SQL una igualdad contra NULL
    // nunca es verdadera, así que el listado de la colección no puede
    // devolverlos NUNCA. Sin este parámetro la rama de la tabla que dice
    // "Fuera de toda carpeta vinculada" es código muerto.
    const asked = renderHook(
      () => useDriveSyncEvents({ collectionIds: ["col-1"], unattributed: true }),
      { wrapper }
    );
    await waitFor(() => expect(asked.result.current.isSuccess).toBe(true));
    expect(mockApiClient.mock.calls[0][0]).toContain("unattributed=true");

    mockApiClient.mockClear();
    const notAsked = renderHook(
      () => useDriveSyncEvents({ collectionIds: ["col-1"] }),
      { wrapper }
    );
    await waitFor(() => expect(notAsked.result.current.isSuccess).toBe(true));
    // NO se manda cuando no se pide: el default del endpoint es el listado de
    // la colección, y un `unattributed=false` explícito en la URL sería una
    // clave de caché distinta para la misma consulta.
    expect(mockApiClient.mock.calls[0][0]).not.toContain("unattributed");
  });

  it("test_use_drive_sync_events_keys_the_two_buckets_apart", () => {
    // La clave de caché las separa o la pantalla pinta el bucket anterior
    // mientras la request nueva viaja — el mismo motivo por el que la clave
    // lleva el cursor y el filtro.
    expect(driveSyncEventsQueryKey({ collectionIds: ["col-1"] })).not.toEqual(
      driveSyncEventsQueryKey({ collectionIds: ["col-1"], unattributed: true })
    );
  });
});
