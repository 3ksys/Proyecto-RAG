/**
 * useUsers.test.ts — Strict TDD (RED first).
 *
 * TanStack Query hook for `GET /users` (identity-authz-and-areas, task 5.9). The
 * admin management listing — `require_org(Action.ADMIN)` on the backend, so a
 * non-admin caller gets 403, which this hook must simply relay (no client-side
 * pre-check exists: `GET /me` does not expose an org-scoped role today, see
 * `types/api.ts`'s `MeResponse`, so the UI cannot know in advance).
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
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return function Wrapper({ children }: { children: ReactNode }) {
    return createElement(QueryClientProvider, { client }, children);
  };
}

describe("useUsers", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("test_use_users_fetches_get_users_and_maps_to_user_record: display_name/email/status/role survive, grants is dropped", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce({
      users: [
        {
          id: "u-1",
          email: "sofia@tekiio.com",
          display_name: "Sofía Ramírez",
          status: "active",
          role: "org_admin",
          grants: [{ scope_type: "org", scope_id: null, role: "org_admin" }],
        },
      ],
    });

    const { useUsers } = await import("@/lib/api/useUsers");
    const { result } = renderHook(() => useUsers(), { wrapper: makeWrapper() });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(apiClient).toHaveBeenCalledWith("/users");
    expect(result.current.data).toEqual([
      {
        id: "u-1",
        email: "sofia@tekiio.com",
        display_name: "Sofía Ramírez",
        status: "active",
        role: "org_admin",
      },
    ]);
  });

  it("test_use_users_relays_a_403_as_a_query_error: no client-side admin pre-check exists", async () => {
    const { apiClient, ApiError } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockRejectedValueOnce(new ApiError(403, "Forbidden"));

    const { useUsers } = await import("@/lib/api/useUsers");
    const { result } = renderHook(() => useUsers(), { wrapper: makeWrapper() });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect((result.current.error as InstanceType<typeof ApiError>).status).toBe(403);
  });
});
