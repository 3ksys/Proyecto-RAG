/**
 * useSources.test.ts — Strict TDD (RED first, then GREEN via T2-09).
 *
 * Tests: GET /collections/{collectionId}/sources via apiClient;
 * mirrors useCollections pattern.
 * Spec: R-DP-01 through R-DP-06 (useSources hook contract).
 *
 * Tasks: T2-08 (RED), T2-09 (IMPL makes this GREEN).
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import type { ReactNode } from "react";
import type { SourceSummary } from "@/types/api";

// ---------------------------------------------------------------------------
// Mock lib/api/client.ts — MUST NOT let real fetch run
// ---------------------------------------------------------------------------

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

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function makeWrapper() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  return function Wrapper({ children }: { children: ReactNode }) {
    return createElement(QueryClientProvider, { client: queryClient }, children);
  };
}

const MOCK_SOURCES: SourceSummary[] = [
  { id: "src-1", name: "Meeting Notes Q1", type: "manual", status: "completed", chunk_count: 12 },
  { id: "src-2", name: "Product Specs", type: "google_drive", status: "queued", chunk_count: 0 },
];

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("useSources — HTTP contract (mirrors useCollections)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  // Scenario: returns SourceSummary[] on success
  // _Verificación vitest:_ test_use_sources_returns_source_summary_array_on_success
  it("test_use_sources_returns_source_summary_array_on_success", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce({ sources: MOCK_SOURCES });

    const { useSources } = await import("@/lib/api/useSources");
    const { result } = renderHook(() => useSources("proj-1"), {
      wrapper: makeWrapper(),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(result.current.data).toEqual(MOCK_SOURCES);
    expect(apiClient).toHaveBeenCalledWith("/collections/proj-1/sources");
  });

  // Scenario: returns empty array when backend returns empty sources list
  // _Verificación vitest:_ test_use_sources_returns_empty_array_when_no_sources
  it("test_use_sources_returns_empty_array_when_no_sources", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce({ sources: [] });

    const { useSources } = await import("@/lib/api/useSources");
    const { result } = renderHook(() => useSources("proj-empty"), {
      wrapper: makeWrapper(),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(result.current.data).toEqual([]);
  });

  // Scenario: propagates error when apiClient rejects
  // _Verificación vitest:_ test_use_sources_propagates_error_on_failure
  it("test_use_sources_propagates_error_on_failure", async () => {
    const { apiClient, ApiError } = await import("@/lib/api/client");
    const networkError = new ApiError(500, "Internal Server Error");
    vi.mocked(apiClient).mockRejectedValueOnce(networkError);

    const { useSources } = await import("@/lib/api/useSources");
    const { result } = renderHook(() => useSources("proj-fail"), {
      wrapper: makeWrapper(),
    });

    await waitFor(() => expect(result.current.isError).toBe(true));

    expect(result.current.error).toBeDefined();
  });

  // Scenario: disabled (enabled:false) when collectionId is null — no HTTP call
  // _Verificación vitest:_ test_use_sources_disabled_when_no_project_id
  it("test_use_sources_disabled_when_no_project_id", async () => {
    const { apiClient } = await import("@/lib/api/client");

    const { useSources } = await import("@/lib/api/useSources");
    const { result } = renderHook(() => useSources(null), {
      wrapper: makeWrapper(),
    });

    // Give it a tick to potentially fire — it should NOT fire
    await new Promise((r) => setTimeout(r, 50));

    // Hook should be in idle state (not loading, not success, not error)
    expect(result.current.isPending).toBe(true);
    expect(result.current.isFetching).toBe(false);
    expect(apiClient).not.toHaveBeenCalled();
  });

  // Scenario: query key includes collectionId for cache isolation
  // _Verificación vitest:_ test_use_sources_query_key_includes_project_id
  it("test_use_sources_query_key_includes_project_id", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient)
      .mockResolvedValueOnce({ sources: MOCK_SOURCES })
      .mockResolvedValueOnce({ sources: [] });

    const { useSources } = await import("@/lib/api/useSources");

    // Two hooks with different projectIds should make two distinct calls
    const wrapper = makeWrapper();
    const { result: r1 } = renderHook(() => useSources("proj-A"), { wrapper });
    const { result: r2 } = renderHook(() => useSources("proj-B"), { wrapper });

    await waitFor(() => expect(r1.current.isSuccess).toBe(true));
    await waitFor(() => expect(r2.current.isSuccess).toBe(true));

    expect(apiClient).toHaveBeenCalledWith("/collections/proj-A/sources");
    expect(apiClient).toHaveBeenCalledWith("/collections/proj-B/sources");
  });
});
