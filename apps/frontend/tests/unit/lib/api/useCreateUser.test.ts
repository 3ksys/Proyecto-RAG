/**
 * useCreateUser.test.ts — Strict TDD (RED first).
 *
 * TanStack Query mutation hook for `POST /users` (identity-authz-and-areas,
 * task 5.9). Body is EXACTLY `{email, role}` (`CreateUserRequest`,
 * `types/api.ts`) — no `display_name`, no `active`, see that type's own
 * docstring for why. Invalidates `["users"]` on success, mirroring
 * `useRenameConversation`'s invalidate-on-success shape.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import type { ReactNode } from "react";

vi.mock("@/lib/api/client", () => ({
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

  it("test_use_create_user_posts_exactly_email_and_role", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce({
      id: "u-2",
      email: "nuevo@tekiio.com",
      display_name: "nuevo",
      status: "pending",
      role: "viewer",
    });

    const { useCreateUser } = await import("@/lib/api/useCreateUser");
    const { Wrapper } = makeWrapper();
    const { result } = renderHook(() => useCreateUser(), { wrapper: Wrapper });

    result.current.mutate({ email: "nuevo@tekiio.com", role: "viewer" });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(apiClient).toHaveBeenCalledWith("/users", {
      method: "POST",
      body: JSON.stringify({ email: "nuevo@tekiio.com", role: "viewer" }),
    });
    expect(result.current.data).toEqual({
      id: "u-2",
      email: "nuevo@tekiio.com",
      display_name: "nuevo",
      status: "pending",
      role: "viewer",
    });
  });

  it("test_use_create_user_invalidates_the_users_list_query_on_success", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce({
      id: "u-3",
      email: "otro@tekiio.com",
      display_name: "otro",
      status: "pending",
      role: "analyst",
    });

    const { useCreateUser } = await import("@/lib/api/useCreateUser");
    const { client, Wrapper } = makeWrapper();
    const invalidateSpy = vi.spyOn(client, "invalidateQueries");
    const { result } = renderHook(() => useCreateUser(), { wrapper: Wrapper });

    result.current.mutate({ email: "otro@tekiio.com", role: "analyst" });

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

    result.current.mutate({ email: "duplicado@tekiio.com", role: "viewer" });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect((result.current.error as InstanceType<typeof ApiError>).status).toBe(409);
  });
});
