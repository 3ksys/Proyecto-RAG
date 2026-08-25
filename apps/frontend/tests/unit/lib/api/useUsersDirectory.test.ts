/**
 * useUsersDirectory.test.ts — Strict TDD (RED first).
 *
 * TanStack Query hook for `GET /users/directory` (identity-authz-and-areas,
 * design.md §7 S3b, R10, task 5.9) — the recipient picker's data source.
 * Authenticated-only on the backend (no ADMIN required), so this hook is
 * safe to call for any signed-in caller, including a viewer choosing a share
 * recipient.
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

describe("useUsersDirectory", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("test_use_users_directory_fetches_get_users_directory", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce({
      users: [
        { id: "u-1", display_name: "Valentina Castro", email: "valentina@tekiio.com" },
        { id: "u-2", display_name: "Martín Fernández", email: "martin@tekiio.com" },
      ],
    });

    const { useUsersDirectory } = await import("@/lib/api/useUsersDirectory");
    const { result } = renderHook(() => useUsersDirectory(), { wrapper: makeWrapper() });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(apiClient).toHaveBeenCalledWith("/users/directory");
    expect(result.current.data).toEqual([
      { id: "u-1", display_name: "Valentina Castro", email: "valentina@tekiio.com" },
      { id: "u-2", display_name: "Martín Fernández", email: "martin@tekiio.com" },
    ]);
  });
});
