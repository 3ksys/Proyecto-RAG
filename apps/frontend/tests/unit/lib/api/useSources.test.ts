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

// ---------------------------------------------------------------------------
// fuentes-carga-acotada — at most 4 sources requests in flight
// (sources-management §pedidos-de-fuentes-por-coleccion-con-concurrencia-acotada).
// The cap is asserted with the LITERAL 4, never the exported constant: a test that
// read the constant would keep passing if the constant itself were changed.
// ---------------------------------------------------------------------------

describe("sources fetches — bounded concurrency", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  /** Lets queued microtasks/timers run, so an over-eager dispatcher would show. */
  const settle = () => new Promise((resolve) => setTimeout(resolve, 20));

  function collectionsOf(count: number) {
    return Array.from({ length: count }, (_, i) => ({ id: `c${i}`, name: `Colección ${i}` }));
  }

  function makeRetrylessWrapper() {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    return function Wrapper({ children }: { children: ReactNode }) {
      return createElement(QueryClientProvider, { client: queryClient }, children);
    };
  }

  it("test_sources_fetches_never_exceed_four_in_flight_and_all_resolve", async () => {
    const { apiClient } = await import("@/lib/api/client");
    const release: Array<() => void> = [];
    let inFlight = 0;
    let maxInFlight = 0;
    vi.mocked(apiClient).mockImplementation(
      (path: string) =>
        new Promise((resolve) => {
          inFlight += 1;
          maxInFlight = Math.max(maxInFlight, inFlight);
          const collectionId = path.split("/")[2];
          release.push(() => {
            inFlight -= 1;
            resolve({ sources: [{ ...MOCK_SOURCES[0], id: `src-${collectionId}` }] });
          });
        })
    );

    const { useSourcesOfCollections } = await import("@/lib/api/useSources");
    const { unionCollectionSources } = await import("@/lib/collectionSources");
    const collections = collectionsOf(10);
    const { result } = renderHook(() => useSourcesOfCollections(collections), {
      wrapper: makeRetrylessWrapper(),
    });

    // The burst stops at 4: the other six wait for a slot.
    await waitFor(() => expect(apiClient).toHaveBeenCalledTimes(4));
    await settle();
    expect(apiClient).toHaveBeenCalledTimes(4);

    // Answer one at a time; each answer lets exactly one queued request start.
    for (let answered = 0; answered < 10; answered += 1) {
      await waitFor(() => expect(release.length).toBeGreaterThan(0));
      release.shift()!();
      await settle();
    }

    await waitFor(() => expect(result.current.every((r) => r.status === "success")).toBe(true));
    expect(maxInFlight).toBe(4);
    expect(apiClient).toHaveBeenCalledTimes(10);
    // The union is unchanged by the queueing: every collection's row, in set order.
    expect(unionCollectionSources(result.current).rows.map((row) => row.id)).toEqual(
      collections.map((collection) => `src-${collection.id}`)
    );
  });

  it("test_a_failed_sources_fetch_releases_its_slot", async () => {
    const { apiClient } = await import("@/lib/api/client");
    const reject: Array<() => void> = [];
    let calls = 0;
    vi.mocked(apiClient).mockImplementation((_path: string) => {
      calls += 1;
      if (calls <= 4) {
        return new Promise((_resolve, rejectFn) => {
          reject.push(() => rejectFn(new Error("boom")));
        });
      }
      return Promise.resolve({ sources: [] });
    });

    const { useSourcesOfCollections } = await import("@/lib/api/useSources");
    const { result } = renderHook(() => useSourcesOfCollections(collectionsOf(6)), {
      wrapper: makeRetrylessWrapper(),
    });

    await waitFor(() => expect(apiClient).toHaveBeenCalledTimes(4));
    await settle();
    expect(apiClient).toHaveBeenCalledTimes(4);

    // Four failures: if a failure kept its slot, the two queued would never start.
    for (const fail of reject) fail();

    await waitFor(() => expect(result.current.every((r) => r.status !== "pending")).toBe(true));
    expect(apiClient).toHaveBeenCalledTimes(6);
    expect(result.current.map((r) => r.status)).toEqual([
      "error",
      "error",
      "error",
      "error",
      "success",
      "success",
    ]);
  });

  it("test_queued_sources_fetches_start_in_arrival_order", async () => {
    const { apiClient } = await import("@/lib/api/client");
    const release: Array<() => void> = [];
    vi.mocked(apiClient).mockImplementation(
      (_path: string) =>
        new Promise((resolve) => {
          release.push(() => resolve({ sources: [] }));
        })
    );

    const { useSourcesOfCollections } = await import("@/lib/api/useSources");
    const collections = collectionsOf(10);
    const { result } = renderHook(() => useSourcesOfCollections(collections), {
      wrapper: makeRetrylessWrapper(),
    });

    await waitFor(() => expect(apiClient).toHaveBeenCalledTimes(4));

    // Free the slots one at a time: each one MUST go to the OLDEST waiter (FIFO), so the
    // request order equals the enqueue order. A LIFO hand-off would send c9 fifth.
    for (let answered = 0; answered < 10; answered += 1) {
      await waitFor(() => expect(release.length).toBeGreaterThan(0));
      release.shift()!();
      await settle();
    }

    await waitFor(() => expect(result.current.every((r) => r.status === "success")).toBe(true));
    expect(vi.mocked(apiClient).mock.calls.map(([path]) => path)).toEqual(
      collections.map((collection) => `/collections/${collection.id}/sources`)
    );
  });

  // A query cancelled while it waits for a slot (TanStack aborts its `signal`: cancelQueries,
  // an invalidation's refetch, or losing its last observer) leaves the queue: it never sends
  // its request and never takes a slot (RELIABILITY-002).

  it("test_a_sources_fetch_cancelled_while_queued_never_sends_its_request", async () => {
    const { apiClient } = await import("@/lib/api/client");
    const release: Array<() => void> = [];
    let inFlight = 0;
    let maxInFlight = 0;
    vi.mocked(apiClient).mockImplementation(
      (_path: string) =>
        new Promise((resolve) => {
          inFlight += 1;
          maxInFlight = Math.max(maxInFlight, inFlight);
          release.push(() => {
            inFlight -= 1;
            resolve({ sources: [] });
          });
        })
    );

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const wrapper = ({ children }: { children: ReactNode }) =>
      createElement(QueryClientProvider, { client: queryClient }, children);
    const { useSourcesOfCollections } = await import("@/lib/api/useSources");
    renderHook(() => useSourcesOfCollections(collectionsOf(14)), { wrapper });

    // Four in flight (c0..c3), ten queued (c4..c13). Cancel six of the queued ones,
    // interleaved with the four that stay.
    await waitFor(() => expect(apiClient).toHaveBeenCalledTimes(4));
    const cancelled = ["c4", "c6", "c8", "c10", "c11", "c13"];
    await Promise.all(
      cancelled.map((id) => queryClient.cancelQueries({ queryKey: ["sources", id] }))
    );
    await settle();

    // Answer whatever goes out, one at a time, until nothing is left in flight.
    while (release.length > 0) {
      release.shift()!();
      await settle();
    }

    const requested = vi.mocked(apiClient).mock.calls.map(([path]) => path);
    for (const id of cancelled) {
      expect(requested).not.toContain(`/collections/${id}/sources`);
    }
    // The four queued ones that were NOT cancelled still start, in arrival order.
    expect(requested).toEqual(
      ["c0", "c1", "c2", "c3", "c5", "c7", "c9", "c12"].map((id) => `/collections/${id}/sources`)
    );
    expect(maxInFlight).toBe(4);
  });

  it("test_a_fresh_sources_fetch_does_not_wait_behind_abandoned_ones", async () => {
    const { apiClient } = await import("@/lib/api/client");
    const release: Array<() => void> = [];
    vi.mocked(apiClient).mockImplementation(
      (_path: string) =>
        new Promise((resolve) => {
          release.push(() => resolve({ sources: [] }));
        })
    );

    const { useSourcesOfCollections } = await import("@/lib/api/useSources");
    const { result, rerender } = renderHook(
      ({ collections }: { collections: Array<{ id: string; name: string }> }) =>
        useSourcesOfCollections(collections),
      { initialProps: { collections: collectionsOf(10) }, wrapper: makeRetrylessWrapper() }
    );
    await waitFor(() => expect(apiClient).toHaveBeenCalledTimes(4));

    // "Todas las colecciones" → one collection: the ten queries lose their observers, so
    // TanStack aborts them. The four in flight keep their slots until they answer.
    rerender({ collections: [{ id: "fresh", name: "Nueva" }] });
    await settle();
    expect(apiClient).toHaveBeenCalledTimes(4);

    // The first slot that frees goes to the fresh query, not to an abandoned c4..c9.
    release.shift()!();
    await waitFor(() => expect(apiClient).toHaveBeenCalledTimes(5));
    expect(vi.mocked(apiClient).mock.calls[4][0]).toBe("/collections/fresh/sources");

    while (release.length > 0) {
      release.shift()!();
      await settle();
    }
    await waitFor(() => expect(result.current[0].status).toBe("success"));
    expect(apiClient).toHaveBeenCalledTimes(5);
  });

  it("test_a_sources_fetch_aborted_during_the_slot_hand_over_never_sends_its_request", async () => {
    const { apiClient } = await import("@/lib/api/client");
    const release: Array<() => void> = [];
    let inFlight = 0;
    let maxInFlight = 0;
    vi.mocked(apiClient).mockImplementation(
      (_path: string) =>
        new Promise((resolve) => {
          inFlight += 1;
          maxInFlight = Math.max(maxInFlight, inFlight);
          release.push(() => {
            inFlight -= 1;
            resolve({ sources: [] });
          });
        })
    );

    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const wrapper = ({ children }: { children: ReactNode }) =>
      createElement(QueryClientProvider, { client: queryClient }, children);
    const { useSourcesOfCollections } = await import("@/lib/api/useSources");
    renderHook(() => useSourcesOfCollections(collectionsOf(6)), { wrapper });

    // c0..c3 in flight, c4 and c5 queued.
    await waitFor(() => expect(apiClient).toHaveBeenCalledTimes(4));
    await settle();

    // The hand-over takes c4 off the queue, detaches its abort listener and only then wakes
    // it. Cancelling c4 right at that detach lands the abort AFTER it was granted the slot
    // and BEFORE it resumes: the queued-abort path can no longer catch it, only the re-check
    // after the hand-over can. (Aborting right after `release()` would still find c4 queued.)
    const realRemove = AbortSignal.prototype.removeEventListener;
    let abortsInHandOver = 0;
    let handedOverSignalAborted = false;
    const handOver = vi
      .spyOn(AbortSignal.prototype, "removeEventListener")
      .mockImplementation(function (
        this: AbortSignal,
        ...args: Parameters<AbortSignal["removeEventListener"]>
      ) {
        realRemove.apply(this, args);
        if (args[0] === "abort" && abortsInHandOver === 0) {
          abortsInHandOver += 1;
          void queryClient.cancelQueries({ queryKey: ["sources", "c4"] });
          // Proves the signal being handed the slot IS c4's, so the window was really hit.
          handedOverSignalAborted = this.aborted;
        }
      } as AbortSignal["removeEventListener"]);
    try {
      release.shift()!();
      await waitFor(() => expect(apiClient).toHaveBeenCalledTimes(5));
    } finally {
      handOver.mockRestore();
    }
    expect(abortsInHandOver).toBe(1);
    expect(handedOverSignalAborted).toBe(true);

    while (release.length > 0) {
      release.shift()!();
      await settle();
    }

    // c4 gave its slot straight to c5 without sending anything.
    expect(vi.mocked(apiClient).mock.calls.map(([path]) => path)).toEqual(
      ["c0", "c1", "c2", "c3", "c5"].map((id) => `/collections/${id}/sources`)
    );
    expect(maxInFlight).toBe(4);
  });
});
