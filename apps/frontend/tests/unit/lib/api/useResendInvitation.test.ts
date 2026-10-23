/**
 * useResendInvitation.test.ts — Strict TDD (RED first). usuarios-invitacion-y-borrado, unidad 5.2.
 *
 * `POST /users/{user_id}/invitation` SIN cuerpo: el destinatario es el email de
 * la fila, nunca uno que mande el cliente (api-endpoints). La respuesta 200
 * `{status, error}` vuelve al llamante; el `onSuccess` del hook sobrevive al
 * desmontaje, así que sólo invalida `["users"]` (el estado de invitación de la
 * fila cambió).
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import type { ReactNode } from "react";
import type { ResendInvitationResponse } from "@/types/api";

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

describe("useResendInvitation", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("test_use_resend_invitation_posts_the_invitation_route_and_only_invalidates_users", async () => {
    const { apiClient } = await import("@/lib/api/client");
    const response = deferred<ResendInvitationResponse>();
    vi.mocked(apiClient).mockReturnValueOnce(response.promise);

    const { useResendInvitation } = await import("@/lib/api/useResendInvitation");
    const { client, Wrapper } = makeWrapper();
    const invalidateSpy = vi.spyOn(client, "invalidateQueries");
    const setDataSpy = vi.spyOn(client, "setQueryData");
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => {});
    const { result, unmount } = renderHook(() => useResendInvitation(), { wrapper: Wrapper });

    const settled = result.current.mutateAsync({ userId: "user-7" });
    await waitFor(() => expect(apiClient).toHaveBeenCalledTimes(1));
    // Sin cuerpo: ni `body`, ni un destinatario.
    expect(apiClient).toHaveBeenCalledWith("/users/user-7/invitation", { method: "POST" });

    unmount();
    response.resolve({ status: "failed", error: "throttled" });
    // El resultado vuelve al llamante tal cual: el modal decide qué mostrar.
    await expect(settled).resolves.toEqual({ status: "failed", error: "throttled" });

    await waitFor(() => expect(invalidateSpy).toHaveBeenCalledTimes(1));
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["users"] });
    expect(setDataSpy).not.toHaveBeenCalled();
    expect(consoleError).not.toHaveBeenCalled();
    consoleError.mockRestore();
  });
});
