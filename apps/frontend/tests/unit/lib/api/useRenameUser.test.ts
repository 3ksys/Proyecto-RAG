/**
 * useRenameUser.test.ts — Strict TDD (RED first). edit-user-display-name, unidad 2.3.
 *
 * `PUT /users/{user_id}/display-name` con `{"display_name": …}`
 * (frontend-app-shell §el-modal-de-usuario-edita-el-nombre-con-su-propio-guardado).
 *
 * El `onSuccess` vive A NIVEL HOOK y sobrevive al desmontaje, así que sus dos
 * efectos tienen que ser correctos con el modal ya desmontado:
 *
 * - invalidar `["users"]`;
 * - si el renombrado es el propio llamante (`claims.sub`, leído AL RESOLVER),
 *   escribir el `display_name` de la RESPUESTA como nombre de la sesión. Sin una
 *   segunda petición: no hay modo de falla nuevo. El efecto es de la sesión, que
 *   pertenece a la aplicación y no al modal, así que aplicarse desmontado es lo
 *   correcto.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import type { ReactNode } from "react";
import { authStore } from "@/stores/authStore";
import type { Claims, UserManagementRow } from "@/types/api";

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

function row(id: string, displayName: string): UserManagementRow {
  return {
    id,
    email: "persona@tekiio.com",
    display_name: displayName,
    status: "active",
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

function signInAs(sub: string, name: string): Claims {
  const claims: Claims = {
    sub,
    org_id: "org-1",
    jti: "jti-1",
    exp: 9999999999,
    is_admin: true,
    name,
  };
  authStore.setState({ accessToken: "tok", status: "authed", claims });
  return claims;
}

describe("useRenameUser", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    authStore.setState({ accessToken: null, status: "anon", claims: null });
  });

  it("test_use_rename_user_puts_the_display_name_route_and_invalidates_users", async () => {
    const { apiClient } = await import("@/lib/api/client");
    const response = deferred<UserManagementRow>();
    vi.mocked(apiClient).mockReturnValueOnce(response.promise);
    const claims = signInAs("admin-1", "Admin");

    const { useRenameUser } = await import("@/lib/api/useRenameUser");
    const { client, Wrapper } = makeWrapper();
    const invalidateSpy = vi.spyOn(client, "invalidateQueries");
    const setDataSpy = vi.spyOn(client, "setQueryData");
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => {});
    const { result, unmount } = renderHook(() => useRenameUser(), { wrapper: Wrapper });

    // Renombrar a OTRO, y el componente se va ANTES de la respuesta.
    const settled = result.current.mutateAsync({ userId: "user-7", displayName: "Ana María" });
    await waitFor(() => expect(apiClient).toHaveBeenCalledTimes(1));
    expect(apiClient).toHaveBeenCalledWith("/users/user-7/display-name", {
      method: "PUT",
      body: JSON.stringify({ display_name: "Ana María" }),
    });
    unmount();
    response.resolve(row("user-7", "Ana María"));
    await settled;

    await waitFor(() => expect(invalidateSpy).toHaveBeenCalledTimes(1));
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["users"] });
    expect(setDataSpy).not.toHaveBeenCalled();
    // Ninguna otra petición, y la sesión del llamante no se tocó.
    expect(apiClient).toHaveBeenCalledTimes(1);
    expect(authStore.getState().claims).toBe(claims);
    expect(authStore.getState().claims?.name).toBe("Admin");
    expect(authStore.getState().status).toBe("authed");
    expect(consoleError).not.toHaveBeenCalled();
    consoleError.mockRestore();
  });

  it("test_use_rename_user_sets_the_session_name_from_the_response_only_for_the_caller", async () => {
    const { apiClient } = await import("@/lib/api/client");
    const response = deferred<UserManagementRow>();
    vi.mocked(apiClient).mockReturnValueOnce(response.promise);
    const before = signInAs("user-7", "Ana");

    const { useRenameUser } = await import("@/lib/api/useRenameUser");
    const { Wrapper } = makeWrapper();
    const statuses: string[] = [];
    const unsubscribe = authStore.subscribe((state) => statuses.push(state.status));
    const { result, unmount } = renderHook(() => useRenameUser(), { wrapper: Wrapper });

    // El cuerpo lleva lo que se pidió; la sesión toma lo que el SERVIDOR guardó.
    const settled = result.current.mutateAsync({ userId: "user-7", displayName: "  Ana María  " });
    await waitFor(() => expect(apiClient).toHaveBeenCalledTimes(1));
    // El modal se desmontó antes de la respuesta: el efecto es de la sesión y aplica igual.
    unmount();
    response.resolve(row("user-7", "Ana María"));
    await settled;

    await waitFor(() => expect(authStore.getState().claims?.name).toBe("Ana María"));
    expect(authStore.getState().claims).toEqual({ ...before, name: "Ana María" });
    expect(authStore.getState().accessToken).toBe("tok");
    expect(authStore.getState().status).toBe("authed");
    expect(statuses.every((status) => status === "authed")).toBe(true);
    // Una sola petición: el PUT. Nada relee /me.
    expect(apiClient).toHaveBeenCalledTimes(1);
    unsubscribe();

    // `claims.sub` se lee AL RESOLVER: si la sesión cambió de dueño mientras el
    // PUT estaba en vuelo, el nombre no se escribe sobre la sesión nueva.
    const late = deferred<UserManagementRow>();
    vi.mocked(apiClient).mockReturnValueOnce(late.promise);
    const second = renderHook(() => useRenameUser(), { wrapper: Wrapper });
    const inFlight = second.result.current.mutateAsync({ userId: "user-7", displayName: "Ana B" });
    await waitFor(() => expect(apiClient).toHaveBeenCalledTimes(2));
    const other = signInAs("admin-2", "Otra Persona");
    late.resolve(row("user-7", "Ana B"));
    await inFlight;
    await new Promise((r) => setTimeout(r, 0));
    expect(authStore.getState().claims).toBe(other);
  });

  it("test_use_rename_user_failure_leaves_the_session_untouched", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockRejectedValueOnce(Object.assign(new Error("boom"), { status: 500 }));
    const claims = signInAs("user-7", "Ana");

    const { useRenameUser } = await import("@/lib/api/useRenameUser");
    const { client, Wrapper } = makeWrapper();
    const invalidateSpy = vi.spyOn(client, "invalidateQueries");
    const { result } = renderHook(() => useRenameUser(), { wrapper: Wrapper });

    await expect(
      result.current.mutateAsync({ userId: "user-7", displayName: "Ana María" })
    ).rejects.toThrow("boom");

    expect(authStore.getState().claims).toBe(claims);
    expect(authStore.getState().accessToken).toBe("tok");
    expect(authStore.getState().status).toBe("authed");
    expect(invalidateSpy).not.toHaveBeenCalled();
    expect(apiClient).toHaveBeenCalledTimes(1);
  });
});
