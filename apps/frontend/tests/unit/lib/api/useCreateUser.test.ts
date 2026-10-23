/**
 * useCreateUser.test.ts — Strict TDD (RED first).
 *
 * TanStack Query mutation hook para `POST /users`.
 *
 * PR3b: el cuerpo NO es `{email, role}` — es nombre, apellido, email y la
 * disyunción Administrador / Área+Nivel (+Sub-área opcional). `display_name`
 * sigue derivándose en el servidor, ahora de nombre + apellido, y no hay ningún
 * campo de `status`/`active`: el usuario nace `pending` y se activa en su primer
 * login. Invalida `["users"]` al terminar bien, misma forma que
 * `useRenameConversation`.
 *
 * El cuerpo se serializa TAL CUAL, sin limpiar ni completar nada: los `null` de
 * Área/Sub-área/Nivel son significativos —"sin sujeto"— y convertirlos en `""`
 * o en campos ausentes cambiaría lo que el servidor entiende.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import type { ReactNode } from "react";
import type { CreateUserRequest, CreateUserResponse } from "@/types/api";
import { ApiTimeoutError, DEFAULT_TIMEOUT_MS, USER_INVITATION_TIMEOUT_MS } from "@/lib/api/client";

// The REAL timeout tiers, `ApiTimeoutError` and `isTimeoutError` (review
// RESILIENCE-001): the hook's per-call bound and its timeout branch are part of
// what these tests pin. Only `apiClient` and the `ApiError` fake are replaced.
vi.mock("@/lib/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/client")>()),
  apiClient: vi.fn(),
  ApiError: class ApiError extends Error {
    status: number;
    detail: string;
    type: string;
    title?: string;
    constructor(status: number, detail: string, type = "about:blank", title?: string) {
      super(`HTTP ${status}: ${detail}`);
      this.name = "ApiError";
      this.status = status;
      this.detail = detail;
      this.type = type;
      this.title = title;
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

describe("useCreateUser", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("test_use_create_user_posts_the_identity_and_the_member_subject", async () => {
    const { apiClient } = await import("@/lib/api/client");
    const created: CreateUserResponse = {
      id: "u-2",
      email: "nuevo@tekiio.com",
      display_name: "Nuevo Miembro",
      status: "pending",
      subject: {
        is_admin: false,
        area_id: "a-tech",
        area_name: "Tecnología",
        subarea_id: null,
        subarea_name: null,
        level_id: "l-tech-2",
        level_number: 2,
        level_alias: "Jefatura",
      },
      invitation: { status: "disabled" },
    };
    vi.mocked(apiClient).mockResolvedValueOnce(created);

    const { useCreateUser } = await import("@/lib/api/useCreateUser");
    const { Wrapper } = makeWrapper();
    const { result } = renderHook(() => useCreateUser(), { wrapper: Wrapper });

    const body: CreateUserRequest = {
      first_name: "Nuevo",
      last_name: "Miembro",
      email: "nuevo@tekiio.com",
      is_admin: false,
      area_id: "a-tech",
      subarea_id: null,
      level_id: "l-tech-2",
    };
    result.current.mutate(body);

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(apiClient).toHaveBeenCalledWith(
      "/users",
      { method: "POST", body: JSON.stringify(body) },
      USER_INVITATION_TIMEOUT_MS
    );
    expect(result.current.data).toEqual(created);
  });

  it("test_use_create_user_posts_the_three_subject_nulls_verbatim_when_there_is_no_subject", async () => {
    // Los `null` son significativos: "crear sin sujeto" es válido y deja a la
    // persona en el mismo estado que un auto-aprovisionado. Un hook que
    // limpiara los `null` mandaría un cuerpo distinto del que el llamante armó,
    // y con `is_admin: true` la diferencia es un 422 ("un administrador MUST NOT
    // traer Área ni Nivel" es un rechazo, no una omisión).
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce({
      id: "u-9",
      email: "sin.sujeto@tekiio.com",
      display_name: "Sin Sujeto",
      status: "pending",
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
    });

    const { useCreateUser } = await import("@/lib/api/useCreateUser");
    const { Wrapper } = makeWrapper();
    const { result } = renderHook(() => useCreateUser(), { wrapper: Wrapper });

    const body: CreateUserRequest = {
      first_name: "Sin",
      last_name: "Sujeto",
      email: "sin.sujeto@tekiio.com",
      is_admin: false,
      area_id: null,
      subarea_id: null,
      level_id: null,
    };
    result.current.mutate(body);

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(apiClient).toHaveBeenCalledWith(
      "/users",
      { method: "POST", body: JSON.stringify(body) },
      USER_INVITATION_TIMEOUT_MS
    );
  });

  it("test_use_create_user_invalidates_the_users_list_query_on_success", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce({
      id: "u-3",
      email: "otro@tekiio.com",
      display_name: "Otro Admin",
      status: "pending",
      subject: {
        is_admin: true,
        area_id: null,
        area_name: null,
        subarea_id: null,
        subarea_name: null,
        level_id: null,
        level_number: null,
        level_alias: null,
      },
    });

    const { useCreateUser } = await import("@/lib/api/useCreateUser");
    const { client, Wrapper } = makeWrapper();
    const invalidateSpy = vi.spyOn(client, "invalidateQueries");
    const { result } = renderHook(() => useCreateUser(), { wrapper: Wrapper });

    result.current.mutate({
      first_name: "Otro",
      last_name: "Admin",
      email: "otro@tekiio.com",
      is_admin: true,
      area_id: null,
      subarea_id: null,
      level_id: null,
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["users"] });
  });

  it("test_use_create_user_relays_409_duplicate_email", async () => {
    const { apiClient, ApiError } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockRejectedValueOnce(
      new ApiError(409, "A user with this email already exists.")
    );

    const { useCreateUser } = await import("@/lib/api/useCreateUser");
    const { Wrapper } = makeWrapper();
    const { result } = renderHook(() => useCreateUser(), { wrapper: Wrapper });

    result.current.mutate({
      first_name: "Duplicado",
      last_name: "Existente",
      email: "duplicado@tekiio.com",
      is_admin: false,
      area_id: null,
      subarea_id: null,
      level_id: null,
    });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect((result.current.error as InstanceType<typeof ApiError>).status).toBe(409);
  });

  it("test_use_create_user_bounds_the_call_by_the_invitation_tier_not_the_default", async () => {
    // Review RESILIENCE-001: `POST /users` may wait on SES (8 s ceiling) after two
    // database transactions. The default 10 s tier would report a timeout for a
    // creation that the server finishes.
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce({});

    const { useCreateUser } = await import("@/lib/api/useCreateUser");
    const { Wrapper } = makeWrapper();
    const { result } = renderHook(() => useCreateUser(), { wrapper: Wrapper });
    result.current.mutate(ADMIN_BODY);

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(vi.mocked(apiClient).mock.calls[0]?.[2]).toBe(20_000);
    expect(USER_INVITATION_TIMEOUT_MS).toBeGreaterThanOrEqual(8_000 + DEFAULT_TIMEOUT_MS);
  });

  it("test_use_create_user_invalidates_users_when_the_creation_times_out", async () => {
    // A timeout does not say the user was NOT created: the list is refreshed so
    // the administrator can see whether it was, before trying again.
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockRejectedValueOnce(new ApiTimeoutError(20_000));

    const { useCreateUser } = await import("@/lib/api/useCreateUser");
    const { client, Wrapper } = makeWrapper();
    const invalidateSpy = vi.spyOn(client, "invalidateQueries");
    const { result } = renderHook(() => useCreateUser(), { wrapper: Wrapper });
    result.current.mutate(ADMIN_BODY);

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(invalidateSpy).toHaveBeenCalledTimes(1);
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["users"] });
  });

  it("test_use_create_user_does_not_invalidate_users_on_a_server_rejection", async () => {
    // Triangulation: only the timeout is ambiguous. A 409 says nothing was written.
    const { apiClient, ApiError } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockRejectedValueOnce(new ApiError(409, "duplicate"));

    const { useCreateUser } = await import("@/lib/api/useCreateUser");
    const { client, Wrapper } = makeWrapper();
    const invalidateSpy = vi.spyOn(client, "invalidateQueries");
    const { result } = renderHook(() => useCreateUser(), { wrapper: Wrapper });
    result.current.mutate(ADMIN_BODY);

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(invalidateSpy).not.toHaveBeenCalled();
  });
});

const ADMIN_BODY: CreateUserRequest = {
  first_name: "Lenta",
  last_name: "Respuesta",
  email: "lenta@tekiio.com",
  is_admin: true,
  area_id: null,
  subarea_id: null,
  level_id: null,
};
