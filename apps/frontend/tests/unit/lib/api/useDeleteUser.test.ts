/**
 * useDeleteUser.test.ts — Strict TDD (RED first). usuarios-invitacion-y-borrado, unidad 5.2.
 *
 * `DELETE /users/{user_id}` (204, sólo `pending`). El `onSuccess` del hook
 * sobrevive al desmontaje del componente que lanzó la mutación, así que lo único
 * que puede hacer es invalidar `["users"]`: ningún setter, ningún aviso, ninguna
 * escritura de caché (frontend-app-shell §el-modal-de-usuario-ofrece-invitacion-y-acceso-segun-el-estado,
 * "Los hooks de las tres mutaciones nuevas MUST limitarse a invalidar").
 * El test desmonta ANTES de que llegue la respuesta.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import type { ReactNode } from "react";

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

describe("useDeleteUser", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("test_use_delete_user_deletes_the_user_route_and_only_invalidates_users", async () => {
    const { apiClient } = await import("@/lib/api/client");
    const response = deferred<undefined>();
    vi.mocked(apiClient).mockReturnValueOnce(response.promise);

    const { useDeleteUser } = await import("@/lib/api/useDeleteUser");
    const { client, Wrapper } = makeWrapper();
    const invalidateSpy = vi.spyOn(client, "invalidateQueries");
    const setDataSpy = vi.spyOn(client, "setQueryData");
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => {});
    const { result, unmount } = renderHook(() => useDeleteUser(), { wrapper: Wrapper });

    const settled = result.current.mutateAsync({ userId: "user-7" });
    await waitFor(() => expect(apiClient).toHaveBeenCalledTimes(1));
    // Método y ruta exactos; sin cuerpo: el id viaja en la ruta.
    expect(apiClient).toHaveBeenCalledWith("/users/user-7", { method: "DELETE" });

    // El componente que lanzó la mutación se va ANTES de la respuesta.
    unmount();
    response.resolve(undefined);
    await settled;

    await waitFor(() => expect(invalidateSpy).toHaveBeenCalledTimes(1));
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["users"] });
    // Nada más: ni escritura de caché, ni un aviso sobre un componente que ya no está.
    expect(setDataSpy).not.toHaveBeenCalled();
    expect(consoleError).not.toHaveBeenCalled();
    consoleError.mockRestore();
  });
});
