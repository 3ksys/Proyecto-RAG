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

    expect(apiClient).toHaveBeenCalledWith("/users/directory?purpose=share_recipients");
    expect(result.current.data).toEqual([
      { id: "u-1", display_name: "Valentina Castro", email: "valentina@tekiio.com" },
      { id: "u-2", display_name: "Martín Fernández", email: "martin@tekiio.com" },
    ]);
  });

  it("share modal delegates recipient filtering to the server", async () => {
    // spec conversation-sharing-area-level
    //   §el-buscador-de-destinatarios-filtra-server-side
    //
    // The requirement's own words are about what MUST NOT reach the browser:
    // the list of users from other areas and levels MUST NOT travel to it, "ni
    // siquiera marcado como no elegible". A client-side filter looks identical
    // in the UI and hands the org chart to anybody who opens the network tab.
    //
    // TWO ASSERTIONS, AND BOTH ARE NECESSARY. The first pins the REQUEST: the
    // recipient mode has to be asked for, or the server returns the unfiltered
    // directory and the whole server-side filter never runs in production. The
    // second pins the RESPONSE HANDLING: whatever the server returns is passed
    // through verbatim. If this hook ever grew an eligibility filter of its own,
    // it would be a second implementation of the rule — and the one that drifts
    // silently, because it would keep the UI looking right.
    const { apiClient } = await import("@/lib/api/client");
    const serverRows = [
      { id: "u-1", display_name: "Valentina Castro", email: "valentina@tekiio.com" },
      { id: "u-2", display_name: "Martín Fernández", email: "martin@tekiio.com" },
      { id: "u-3", display_name: "Lucía Gómez", email: "lucia@tekiio.com" },
    ];
    vi.mocked(apiClient).mockResolvedValueOnce({ users: serverRows });

    const { useUsersDirectory } = await import("@/lib/api/useUsersDirectory");
    const { result } = renderHook(() => useUsersDirectory(), { wrapper: makeWrapper() });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    const [url] = vi.mocked(apiClient).mock.calls[0] as [string];
    expect(url).toContain("purpose=share_recipients");
    expect(result.current.data).toEqual(serverRows);
  });
});
