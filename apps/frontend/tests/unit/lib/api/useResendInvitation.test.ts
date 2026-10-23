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
import { ApiError, ApiTimeoutError, USER_INVITATION_TIMEOUT_MS } from "@/lib/api/client";

// The REAL tiers and `ApiTimeoutError` (review RESILIENCE-001); only `apiClient` is faked.
vi.mock("@/lib/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/client")>()),
  apiClient: vi.fn(),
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
    expect(apiClient).toHaveBeenCalledWith(
      "/users/user-7/invitation",
      { method: "POST" },
      USER_INVITATION_TIMEOUT_MS
    );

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

  it("test_use_resend_invitation_bounds_the_call_by_the_invitation_tier_not_the_default", async () => {
    // Review RESILIENCE-001: the resend waits on SES (8 s ceiling) after the claim's
    // transaction; the default 10 s tier would cut a resend the server completes.
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce({ status: "sent", error: null });

    const { useResendInvitation } = await import("@/lib/api/useResendInvitation");
    const { Wrapper } = makeWrapper();
    const { result } = renderHook(() => useResendInvitation(), { wrapper: Wrapper });
    await result.current.mutateAsync({ userId: "user-8" });

    expect(vi.mocked(apiClient).mock.calls[0]?.[2]).toBe(20_000);
  });

  it("test_use_resend_invitation_invalidates_users_when_the_resend_times_out", async () => {
    // A timeout does not say the mail did NOT leave: the row's invitation state is
    // refreshed so the administrator can check it before resending.
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockRejectedValueOnce(new ApiTimeoutError(20_000));

    const { useResendInvitation } = await import("@/lib/api/useResendInvitation");
    const { client, Wrapper } = makeWrapper();
    const invalidateSpy = vi.spyOn(client, "invalidateQueries");
    const { result } = renderHook(() => useResendInvitation(), { wrapper: Wrapper });

    await expect(result.current.mutateAsync({ userId: "user-9" })).rejects.toBeInstanceOf(
      ApiTimeoutError
    );
    await waitFor(() => expect(invalidateSpy).toHaveBeenCalledTimes(1));
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["users"] });
  });

  it("test_use_resend_invitation_does_not_invalidate_users_on_a_server_rejection", async () => {
    // Triangulation: a 429 is a refused claim — nothing was sent, nothing changed.
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockRejectedValueOnce(new ApiError(429, "cooldown"));

    const { useResendInvitation } = await import("@/lib/api/useResendInvitation");
    const { client, Wrapper } = makeWrapper();
    const invalidateSpy = vi.spyOn(client, "invalidateQueries");
    const { result } = renderHook(() => useResendInvitation(), { wrapper: Wrapper });

    await expect(result.current.mutateAsync({ userId: "user-10" })).rejects.toBeInstanceOf(
      ApiError
    );
    expect(invalidateSpy).not.toHaveBeenCalled();
  });
});
