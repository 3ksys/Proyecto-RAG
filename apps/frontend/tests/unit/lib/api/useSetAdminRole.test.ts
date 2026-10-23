/**
 * useSetAdminRole.test.ts — Strict TDD (RED first).
 *
 * TanStack Query mutation hook para `PUT /users/{user_id}/admin` — cambiar el
 * tipo de sujeto (`frontend-app-shell §el-modal-de-usuario-cambia-el-tipo-de-sujeto-con-confirmacion`,
 * `frontend-auth §el-gate-de-acceso-del-frontend-define-acceso-por-tipo-de-sujeto`).
 *
 * LA AUTODEGRADACIÓN ES UN EFECTO DE SESIÓN, NO DE COMPONENTE (design D3)
 * -------------------------------------------------------------------------
 * Todo cambio de tipo sube el piso de revocación del afectado. Si quien se
 * quita el rol es quien está usando la aplicación, su `PUT` responde 200 y su
 * SIGUIENTE request sería 401. No se confía en que haya una siguiente: el
 * `onSuccess` del hook limpia la sesión. Y tiene que ocurrir aunque el modal
 * que lanzó la mutación ya se haya desmontado cuando llega la respuesta — por
 * eso vive en la DEFINICIÓN de la mutación y nunca en un callback por llamada
 * (`mutate(v, { onSuccess })`), que TanStack descarta con el siguiente
 * `mutate`. El test de desmontaje desmonta ANTES de resolver.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import type { ReactNode } from "react";
import { authStore } from "@/stores/authStore";
import type { Claims, UserManagementRow, UserSubject } from "@/types/api";

vi.mock("@/lib/api/client", () => ({
  apiClient: vi.fn(),
  ApiError: class ApiError extends Error {
    status: number;
    detail: string;
    constructor(status: number, detail: string) {
      super(`HTTP ${status}: ${detail}`);
      this.name = "ApiError";
      this.status = status;
      this.detail = detail;
    }
  },
}));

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

const EMPTY_SUBJECT: UserSubject = {
  is_admin: false,
  area_id: null,
  area_name: null,
  subarea_id: null,
  subarea_name: null,
  level_id: null,
  level_number: null,
  level_alias: null,
};

function row(id: string, isAdmin: boolean): UserManagementRow {
  return {
    id,
    email: `${id}@tekiio.com`,
    display_name: id,
    status: "active",
    subject: { ...EMPTY_SUBJECT, is_admin: isAdmin },
    invitation: null,
  };
}

const SELF_ID = "admin-self";
const CLAIMS: Claims = {
  sub: SELF_ID,
  org_id: "org-1",
  jti: "jti-1",
  exp: 9999999999,
  is_admin: true,
};

function signInAsSelf() {
  authStore.setState({ accessToken: "tok", status: "authed", claims: CLAIMS });
}

describe("useSetAdminRole", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    signInAsSelf();
  });

  it("test_use_set_admin_role_puts_is_admin_to_the_admin_route", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce(row("user-2", true));

    const { useSetAdminRole } = await import("@/lib/api/useSetAdminRole");
    const { Wrapper } = makeWrapper();
    const { result } = renderHook(() => useSetAdminRole(), { wrapper: Wrapper });

    result.current.mutate({ userId: "user-2", isAdmin: true });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    // Cuerpo EXACTO: el endpoint declara `extra="forbid"` y `is_admin` es
    // obligatorio; el id va en la ruta, nunca en el cuerpo.
    expect(apiClient).toHaveBeenCalledWith("/users/user-2/admin", {
      method: "PUT",
      body: JSON.stringify({ is_admin: true }),
    });
    expect(result.current.data).toEqual(row("user-2", true));
  });

  it("test_use_set_admin_role_self_demotion_clears_the_session_even_after_unmount", async () => {
    const { apiClient } = await import("@/lib/api/client");
    const response = deferred<UserManagementRow>();
    vi.mocked(apiClient).mockReturnValueOnce(response.promise);

    const { useSetAdminRole } = await import("@/lib/api/useSetAdminRole");
    const { Wrapper } = makeWrapper();
    const { result, unmount } = renderHook(() => useSetAdminRole(), { wrapper: Wrapper });

    result.current.mutate({ userId: SELF_ID, isAdmin: false });
    await waitFor(() => expect(apiClient).toHaveBeenCalledTimes(1));

    // El componente que lanzó la mutación se va ANTES de que llegue la respuesta.
    unmount();
    expect(authStore.getState().status).toBe("authed");

    response.resolve(row(SELF_ID, false));

    await waitFor(() => expect(authStore.getState().status).toBe("anon"));
    expect(authStore.getState().claims).toBeNull();
    expect(authStore.getState().accessToken).toBeNull();
  });

  it("test_use_set_admin_role_demoting_another_user_does_not_clear_the_session", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce(row("user-2", false));

    const { useSetAdminRole } = await import("@/lib/api/useSetAdminRole");
    const { client, Wrapper } = makeWrapper();
    const invalidateSpy = vi.spyOn(client, "invalidateQueries");
    const { result } = renderHook(() => useSetAdminRole(), { wrapper: Wrapper });

    result.current.mutate({ userId: "user-2", isAdmin: false });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(authStore.getState().status).toBe("authed");
    expect(authStore.getState().claims).toEqual(CLAIMS);
    // Sin esto la fila sigue mostrando el tipo viejo después del cambio.
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["users"] });
  });

  it("test_use_set_admin_role_a_no_op_promotion_of_oneself_does_not_clear_the_session", async () => {
    // Mismo id que la sesión, pero `is_admin: true`: el backend responde 200
    // sin escribir ni subir el piso (no-op). Cerrar la sesión acá echaría al
    // único que puede administrar por un cambio que no ocurrió.
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce(row(SELF_ID, true));

    const { useSetAdminRole } = await import("@/lib/api/useSetAdminRole");
    const { Wrapper } = makeWrapper();
    const { result } = renderHook(() => useSetAdminRole(), { wrapper: Wrapper });

    result.current.mutate({ userId: SELF_ID, isAdmin: true });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(authStore.getState().status).toBe("authed");
  });

  it("test_use_set_admin_role_a_rejected_self_demotion_does_not_clear_the_session", async () => {
    // El 409 del último Admin activo: no cambió nada, la sesión sigue viva.
    const { apiClient, ApiError } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockRejectedValueOnce(new ApiError(409, "Conflict."));

    const { useSetAdminRole } = await import("@/lib/api/useSetAdminRole");
    const { Wrapper } = makeWrapper();
    const { result } = renderHook(() => useSetAdminRole(), { wrapper: Wrapper });

    result.current.mutate({ userId: SELF_ID, isAdmin: false });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect((result.current.error as InstanceType<typeof ApiError>).status).toBe(409);
    expect(authStore.getState().status).toBe("authed");
  });
});
