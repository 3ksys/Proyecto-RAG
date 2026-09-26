/**
 * useDeleteArea.test.ts — Strict TDD (RED first). areas-eliminar-y-ordenar, unidad F2.
 *
 * Se mockea `@/lib/api/client`, NUNCA el hook (misma regla que
 * `useLinkFolder.test.ts`): un test que mockea el hook pasa con cualquier
 * juego de claves de invalidación.
 *
 * LO QUE ESTE ARCHIVO FIJA
 * -------------------------
 * 1. 204 y 404 terminan en éxito (404 = "ya no existe", el estado pedido).
 * 2. El éxito invalida `["areas"]`, `["collections"]`, `["adminPermissions"]` y
 *    marca obsoleto `["areaDetail", id]` con `refetchType: "none"`. NO
 *    `removeQueries`, y NO un refetch del detalle: el detalle montado recibiría
 *    404 y parpadearía "No encontramos esta área" antes de navegar. Esto se
 *    verifica por los ARGUMENTOS (espía) y por la CONDUCTA (un observador
 *    montado del detalle cuyo `queryFn` no debe volver a correr).
 * 3. El tiempo agotado es un error (resultado desconocido) que igual invalida,
 *    y ahí el detalle SÍ se vuelve a pedir (`refetchType: "active"`): el texto
 *    dice "Estamos actualizando su información" y el spec exige que se
 *    refresque. No hay navegación en curso que un 404 pueda adelantar: si el
 *    borrado ocurrió, el 404 del refetch es la verdad ("ya no existe"), no un
 *    parpadeo (RELIABILITY-002 del 4R).
 * 4. Un 409 es un error y no invalida nada: el servidor no borró.
 *
 * Spec: areas-folders-levels §el-detalle-de-area-permite-eliminarla-y-explica-el-rechazo.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { createElement } from "react";
import type { ReactNode } from "react";

vi.mock("@/lib/api/client", () => {
  class ApiError extends Error {
    status: number;
    detail: string;
    type: string;
    title?: string;
    problem?: Record<string, unknown>;
    constructor(
      status: number,
      detail: string,
      type = "about:blank",
      title?: string,
      problem?: Record<string, unknown>
    ) {
      super(`HTTP ${status}: ${detail}`);
      this.name = "ApiError";
      this.status = status;
      this.detail = detail;
      this.type = type;
      this.title = title;
      this.problem = problem;
    }
  }
  class ApiTimeoutError extends Error {
    readonly timeout = true as const;
    constructor(public readonly timeoutMs: number) {
      super(`Request timed out after ${timeoutMs}ms`);
      this.name = "ApiTimeoutError";
    }
  }
  return {
    apiClient: vi.fn(),
    ApiError,
    ApiTimeoutError,
    isTimeoutError: (e: unknown) => e instanceof ApiTimeoutError,
    DELETE_TIMEOUT_MS: 30_000,
  };
});

import { apiClient, ApiError, ApiTimeoutError } from "@/lib/api/client";
import { useDeleteArea } from "@/lib/api/useDeleteArea";

const AREA_ID = "a-1";

function makeClient() {
  return new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
}

function makeWrapper(client: QueryClient) {
  return function Wrapper({ children }: { children: ReactNode }) {
    return createElement(QueryClientProvider, { client }, children);
  };
}

const EXPECTED_INVALIDATIONS = [
  { queryKey: ["areas"] },
  { queryKey: ["collections"] },
  { queryKey: ["adminPermissions"] },
  { queryKey: ["areaDetail", AREA_ID], refetchType: "none" },
];

const EXPECTED_TIMEOUT_INVALIDATIONS = [
  { queryKey: ["areas"] },
  { queryKey: ["collections"] },
  { queryKey: ["adminPermissions"] },
  { queryKey: ["areaDetail", AREA_ID], refetchType: "active" },
];

beforeEach(() => {
  vi.clearAllMocks();
});

describe("useDeleteArea", () => {
  it("test_use_delete_area_calls_delete_on_the_area_route", async () => {
    vi.mocked(apiClient).mockResolvedValueOnce(undefined);
    const client = makeClient();
    const { result } = renderHook(() => useDeleteArea(), { wrapper: makeWrapper(client) });

    result.current.mutate({ areaId: AREA_ID });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(apiClient).toHaveBeenCalledTimes(1);
    expect(vi.mocked(apiClient).mock.calls[0][0]).toBe(`/areas/${AREA_ID}`);
    expect(vi.mocked(apiClient).mock.calls[0][1]).toEqual(
      expect.objectContaining({ method: "DELETE" })
    );
  });

  it("test_use_delete_area_invalidates_its_caches_and_marks_the_detail_stale_without_refetching", async () => {
    vi.mocked(apiClient).mockResolvedValueOnce(undefined);
    const client = makeClient();
    const invalidateSpy = vi.spyOn(client, "invalidateQueries");
    const removeSpy = vi.spyOn(client, "removeQueries");

    // Un observador MONTADO del detalle, como el de `AreaDetail`.
    const detailQueryFn = vi.fn().mockResolvedValue({ id: AREA_ID, name: "Ventas" });
    const { result } = renderHook(
      () => ({
        detail: useQuery({ queryKey: ["areaDetail", AREA_ID], queryFn: detailQueryFn }),
        del: useDeleteArea(),
      }),
      { wrapper: makeWrapper(client) }
    );
    await waitFor(() => expect(result.current.detail.isSuccess).toBe(true));
    expect(detailQueryFn).toHaveBeenCalledTimes(1);

    result.current.del.mutate({ areaId: AREA_ID });
    await waitFor(() => expect(result.current.del.isSuccess).toBe(true));

    expect(invalidateSpy.mock.calls.map(([arg]) => arg)).toEqual(EXPECTED_INVALIDATIONS);
    expect(removeSpy).not.toHaveBeenCalled();

    // Conducta, no sólo argumentos: el detalle queda obsoleto, conserva sus
    // datos, y su `queryFn` NO vuelve a correr.
    const state = client.getQueryState(["areaDetail", AREA_ID]);
    expect(state?.isInvalidated).toBe(true);
    expect(client.getQueryData(["areaDetail", AREA_ID])).toEqual({ id: AREA_ID, name: "Ventas" });
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(detailQueryFn).toHaveBeenCalledTimes(1);
  });

  it("test_use_delete_area_treats_404_as_already_deleted", async () => {
    vi.mocked(apiClient).mockRejectedValueOnce(new ApiError(404, "Not Found"));
    const client = makeClient();
    const invalidateSpy = vi.spyOn(client, "invalidateQueries");
    const { result } = renderHook(() => useDeleteArea(), { wrapper: makeWrapper(client) });

    result.current.mutate({ areaId: AREA_ID });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(result.current.error).toBeNull();
    expect(invalidateSpy.mock.calls.map(([arg]) => arg)).toEqual(EXPECTED_INVALIDATIONS);
  });

  it("test_use_delete_area_invalidates_on_timeout", async () => {
    vi.mocked(apiClient).mockRejectedValueOnce(new ApiTimeoutError(30_000));
    const client = makeClient();
    const invalidateSpy = vi.spyOn(client, "invalidateQueries");

    // Un observador MONTADO del detalle. Tras el timeout el borrado SÍ ocurrió:
    // el refetch recibe 404.
    const detailQueryFn = vi
      .fn()
      .mockResolvedValueOnce({ id: AREA_ID, name: "Ventas" })
      .mockRejectedValueOnce(new ApiError(404, "Not Found"));
    const { result } = renderHook(
      () => ({
        detail: useQuery({ queryKey: ["areaDetail", AREA_ID], queryFn: detailQueryFn }),
        del: useDeleteArea(),
      }),
      { wrapper: makeWrapper(client) }
    );
    await waitFor(() => expect(result.current.detail.isSuccess).toBe(true));
    expect(detailQueryFn).toHaveBeenCalledTimes(1);

    result.current.del.mutate({ areaId: AREA_ID });
    await waitFor(() => expect(result.current.del.isError).toBe(true));

    expect((result.current.del.error as { timeout?: boolean } | null)?.timeout).toBe(true);
    expect(invalidateSpy.mock.calls.map(([arg]) => arg)).toEqual(EXPECTED_TIMEOUT_INVALIDATIONS);

    // Conducta: el detalle se volvió a pedir, y su 404 es lo que `AreaDetail`
    // lee para mostrar "No encontramos esta área. Puede que haya sido eliminada".
    await waitFor(() => expect(detailQueryFn).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(result.current.detail.isError).toBe(true));
    expect((result.current.detail.error as { status?: number } | null)?.status).toBe(404);
  });

  it("test_use_delete_area_timeout_refetch_keeps_the_detail_when_the_area_survived", async () => {
    vi.mocked(apiClient).mockRejectedValueOnce(new ApiTimeoutError(30_000));
    const client = makeClient();
    const detailQueryFn = vi
      .fn()
      .mockResolvedValueOnce({ id: AREA_ID, name: "Ventas" })
      .mockResolvedValueOnce({ id: AREA_ID, name: "Ventas" });
    const { result } = renderHook(
      () => ({
        detail: useQuery({ queryKey: ["areaDetail", AREA_ID], queryFn: detailQueryFn }),
        del: useDeleteArea(),
      }),
      { wrapper: makeWrapper(client) }
    );
    await waitFor(() => expect(result.current.detail.isSuccess).toBe(true));

    result.current.del.mutate({ areaId: AREA_ID });
    await waitFor(() => expect(result.current.del.isError).toBe(true));

    // Se refrescó y el Área sigue: el detalle conserva datos y nunca pasó a
    // "cargando" (un refetch con datos es `isFetching`, no `isLoading`).
    await waitFor(() => expect(detailQueryFn).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(result.current.detail.isFetching).toBe(false));
    expect(result.current.detail.isLoading).toBe(false);
    expect(result.current.detail.isSuccess).toBe(true);
    expect(result.current.detail.data).toEqual({ id: AREA_ID, name: "Ventas" });
  });

  it("test_use_delete_area_relays_a_409_without_invalidating", async () => {
    vi.mocked(apiClient).mockRejectedValueOnce(
      new ApiError(409, "The area is linked to other data and cannot be deleted.",
        "https://mobeats.io/problems/area-in-use", "Conflict", { code: "documentos" })
    );
    const client = makeClient();
    const invalidateSpy = vi.spyOn(client, "invalidateQueries");
    const { result } = renderHook(() => useDeleteArea(), { wrapper: makeWrapper(client) });

    result.current.mutate({ areaId: AREA_ID });
    await waitFor(() => expect(result.current.isError).toBe(true));

    const error = result.current.error as { status?: number; problem?: { code?: string } } | null;
    expect(error?.status).toBe(409);
    expect(error?.problem?.code).toBe("documentos");
    expect(invalidateSpy).not.toHaveBeenCalled();
  });
});
