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

// ---------------------------------------------------------------------------
// useSourcesOfCollections — one query per selected collection, on the SAME key
// (sources-management §union-de-fuentes-por-coleccion-con-fallo-parcial-visible)
// ---------------------------------------------------------------------------

describe("useSourcesOfCollections — fan-out over the shared ['sources', id] key", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  function makeClientAndWrapper() {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    function Wrapper({ children }: { children: ReactNode }) {
      return createElement(QueryClientProvider, { client: queryClient }, children);
    }
    return { queryClient, wrapper: Wrapper };
  }

  it("test_use_sources_of_collections_uses_one_sources_query_per_collection_on_the_shared_key", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockImplementation(async (path: string) => ({
      sources: path.includes("/c1/") ? [MOCK_SOURCES[0]] : [MOCK_SOURCES[1]],
    }));

    const { useSourcesOfCollections } = await import("@/lib/api/useSources");
    const { queryClient, wrapper } = makeClientAndWrapper();
    const collections = [
      { id: "c1", name: "Tienda Nube" },
      { id: "c2", name: "Otro Proyecto" },
    ];
    const { result } = renderHook(() => useSourcesOfCollections(collections), { wrapper });

    await waitFor(() => expect(result.current.every((r) => r.status === "success")).toBe(true));

    expect(apiClient).toHaveBeenCalledTimes(2);
    expect(apiClient).toHaveBeenCalledWith("/collections/c1/sources");
    expect(apiClient).toHaveBeenCalledWith("/collections/c2/sources");
    // The SAME key `useSources` uses — so the delete/upload invalidations still reach it.
    expect(queryClient.getQueryData(["sources", "c1"])).toEqual([MOCK_SOURCES[0]]);
    expect(queryClient.getQueryData(["sources", "c2"])).toEqual([MOCK_SOURCES[1]]);
    expect(result.current.map((r) => r.collection.id)).toEqual(["c1", "c2"]);

    // Invalidating ONE collection's key refetches exactly that collection.
    await queryClient.invalidateQueries({ queryKey: ["sources", "c2"] });
    await waitFor(() => expect(apiClient).toHaveBeenCalledTimes(3));
    expect(vi.mocked(apiClient).mock.calls[2][0]).toBe("/collections/c2/sources");
  });

  it("test_use_sources_of_collections_reports_a_failed_collection_without_dropping_the_others", async () => {
    const { apiClient } = await import("@/lib/api/client");
    let c2Fails = true;
    vi.mocked(apiClient).mockImplementation(async (path: string) => {
      if (path.includes("/c2/") && c2Fails) throw new Error("boom");
      return { sources: path.includes("/c1/") ? [MOCK_SOURCES[0]] : [MOCK_SOURCES[1]] };
    });

    const { useSourcesOfCollections } = await import("@/lib/api/useSources");
    const { wrapper } = makeClientAndWrapper();
    const collections = [
      { id: "c1", name: "Tienda Nube" },
      { id: "c2", name: "Otro Proyecto" },
    ];
    const { result } = renderHook(() => useSourcesOfCollections(collections), { wrapper });

    await waitFor(() => expect(result.current[1].status).toBe("error"));
    expect(result.current[0].status).toBe("success");
    expect(result.current[0].data).toEqual([MOCK_SOURCES[0]]);

    // One request per collection so far.
    expect(vi.mocked(apiClient).mock.calls.map((call) => call[0])).toEqual([
      "/collections/c1/sources",
      "/collections/c2/sources",
    ]);

    // `refetch` retries exactly the failed collection: ONE more request, for c2 only.
    // The healthy c1 MUST NOT be requested again (RELIABILITY-002).
    c2Fails = false;
    result.current[1].refetch();
    await waitFor(() => expect(result.current[1].status).toBe("success"));
    expect(result.current[1].data).toEqual([MOCK_SOURCES[1]]);
    expect(vi.mocked(apiClient).mock.calls.map((call) => call[0])).toEqual([
      "/collections/c1/sources",
      "/collections/c2/sources",
      "/collections/c2/sources",
    ]);
  });

  it("test_use_sources_of_collections_requests_nothing_for_an_empty_selection", async () => {
    const { apiClient } = await import("@/lib/api/client");
    const { useSourcesOfCollections } = await import("@/lib/api/useSources");
    const { result } = renderHook(() => useSourcesOfCollections([]), {
      wrapper: makeWrapper(),
    });

    expect(result.current).toEqual([]);
    expect(apiClient).not.toHaveBeenCalled();
  });
});
