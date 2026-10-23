/**
 * useSetUserDeactivation.test.ts — Strict TDD (RED first). usuarios-invitacion-y-borrado, unidad 5.2.
 *
 * `PUT /users/{user_id}/deactivation` con `{"deactivated": bool}` (booleano
 * estricto, `extra="forbid"`). Desactivar y reactivar son la MISMA ruta: el
 * test cubre los dos valores para que un cuerpo fijo no pase.
 *
 * El `onSuccess` del hook sobrevive al desmontaje, así que sólo invalida
 * `["users"]` (frontend-app-shell §el-modal-de-usuario-ofrece-invitacion-y-acceso-segun-el-estado).
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import type { ReactNode } from "react";
import type { UserManagementRow } from "@/types/api";

vi.mock("@/lib/api/client", () => ({ apiClient: vi.fn() }));

function makeWrapper() {
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  return {
    client,
    Wrapper: function Wrapper({ children }: { children: ReactNode }) {
      return createElement(QueryClientProvider, { client }, children);
    },
  };
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((res) => {
    resolve = res;
  });
  return { promise, resolve };
}

function row(status: string): UserManagementRow {
  return {
    id: "user-7",
    email: "persona@tekiio.com",
    display_name: "Persona",
    status,
    subject: {
      is_admin: false,
      area_id: null,
      area_name: null,
      subarea_id: null,
      subarea_name: null,
      level_id: null,
      level_number: null,
      level_alias: null,
    },
    invitation: null,
  };
}

describe("useSetUserDeactivation", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("test_use_set_user_deactivation_puts_the_deactivation_route_and_only_invalidates_users", async () => {
    const { apiClient } = await import("@/lib/api/client");
    const response = deferred<UserManagementRow>();
    vi.mocked(apiClient).mockResolvedValueOnce(row("active"));

    const { useSetUserDeactivation } = await import("@/lib/api/useSetUserDeactivation");
    const { client, Wrapper } = makeWrapper();
    const invalidateSpy = vi.spyOn(client, "invalidateQueries");
    const setDataSpy = vi.spyOn(client, "setQueryData");
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => {});
    const { result, unmount } = renderHook(() => useSetUserDeactivation(), { wrapper: Wrapper });

    // Reactivar primero, montado: el cuerpo lleva el valor pedido, no uno fijo.
    await result.current.mutateAsync({ userId: "user-7", deactivated: false });
    expect(apiClient).toHaveBeenNthCalledWith(1, "/users/user-7/deactivation", {
      method: "PUT",
      body: JSON.stringify({ deactivated: false }),
    });
    await waitFor(() => expect(invalidateSpy).toHaveBeenCalledTimes(1));
    invalidateSpy.mockClear();

    // Desactivar, y el componente se va ANTES de la respuesta.
    vi.mocked(apiClient).mockReturnValueOnce(response.promise);
    const settled = result.current.mutateAsync({ userId: "user-7", deactivated: true });
    await waitFor(() => expect(apiClient).toHaveBeenCalledTimes(2));
    expect(apiClient).toHaveBeenNthCalledWith(2, "/users/user-7/deactivation", {
      method: "PUT",
      body: JSON.stringify({ deactivated: true }),
    });
    unmount();
    response.resolve(row("inactive"));
    await settled;

    await waitFor(() => expect(invalidateSpy).toHaveBeenCalledTimes(1));
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["users"] });
    expect(setDataSpy).not.toHaveBeenCalled();
    expect(consoleError).not.toHaveBeenCalled();
    consoleError.mockRestore();
  });
});
