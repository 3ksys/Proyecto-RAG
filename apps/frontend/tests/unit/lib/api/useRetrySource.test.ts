/**
 * useRetrySource.test.ts — Strict TDD (reintentar-fuentes-fallidas, task 2.3).
 *
 * Spec: sources-management §reintento-desde-el-panel-refresca-por-invalidacion.
 *
 * Both tests run the REAL hook against a REAL `QueryClient`; only the HTTP
 * boundary (`apiClient`) is mocked. That is the point of the second test: the
 * invalidation must live in the hook-level `onSettled` (a mutation option, run
 * by the mutation itself), not in a per-call `mutate(vars, { onSuccess })`
 * callback, which TanStack drops when the observer unmounts or when the next
 * `mutate` replaces it. A `vi.fn()` double of the hook could never tell the two
 * apart.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { act, renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import type { ReactNode } from "react";

const { apiClient } = vi.hoisted(() => ({
  apiClient: vi.fn<(path: string, init?: RequestInit) => Promise<unknown>>(),
}));
vi.mock("@/lib/api/client", () => ({ apiClient }));

import { useRetrySource, useRetryingSourceIds } from "@/lib/api/useRetrySource";

function makeClient() {
  return new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
}

function makeWrapper(queryClient: QueryClient) {
  return function Wrapper({ children }: { children: ReactNode }) {
    return createElement(QueryClientProvider, { client: queryClient }, children);
  };
}

/** A promise the test resolves or rejects by hand. */
function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

function httpError(status: number): Error & { status: number } {
  return Object.assign(new Error(`HTTP ${status}`), { status });
}

const ACCEPTED = { source_id: "src-1", job_id: "job-1", status: "queued" };

describe("useRetrySource", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("test_use_retry_source_posts_to_the_retry_route_and_invalidates_that_collections_sources", async () => {
    apiClient.mockResolvedValueOnce(ACCEPTED);
    const queryClient = makeClient();
    // Seed two collections: only the retried one may be invalidated.
    queryClient.setQueryData(["sources", "col-1"], { sources: [] });
    queryClient.setQueryData(["sources", "col-2"], { sources: [] });

    const { result } = renderHook(() => useRetrySource(), {
      wrapper: makeWrapper(queryClient),
    });
    act(() => {
      result.current.mutate({ collection_id: "col-1", source_id: "src-1" });
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(apiClient).toHaveBeenCalledTimes(1);
    const [path, init] = apiClient.mock.calls[0];
    expect(path).toBe("/collections/col-1/sources/src-1/retry");
    expect(init?.method).toBe("POST");
    expect(result.current.data).toEqual(ACCEPTED);

    expect(queryClient.getQueryState(["sources", "col-1"])?.isInvalidated).toBe(true);
    expect(queryClient.getQueryState(["sources", "col-2"])?.isInvalidated).toBe(false);
  });

  it("test_use_retry_source_invalidates_on_409_and_for_every_overlapping_mutate", async () => {
    const first = deferred<unknown>();
    const second = deferred<unknown>();
    apiClient.mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise);

    const queryClient = makeClient();
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");

    const { result } = renderHook(() => useRetrySource(), {
      wrapper: makeWrapper(queryClient),
    });

    // Two overlapping retries from the SAME observer: the second `mutate`
    // replaces the observer's current mutation before the first settles.
    act(() => {
      result.current.mutate({ collection_id: "col-1", source_id: "src-1" });
    });
    act(() => {
      result.current.mutate({ collection_id: "col-2", source_id: "src-2" });
    });

    // The FIRST one fails with 409 — the real state is unknown, so it must
    // still invalidate; then the second is accepted.
    await act(async () => {
      first.reject(httpError(409));
      await first.promise.catch(() => undefined);
    });
    await act(async () => {
      second.resolve({ ...ACCEPTED, source_id: "src-2" });
      await second.promise;
    });

    await waitFor(() => expect(invalidate).toHaveBeenCalledTimes(2));
    const keys = invalidate.mock.calls.map(([filters]) => filters?.queryKey);
    expect(keys).toEqual(
      expect.arrayContaining([
        ["sources", "col-1"],
        ["sources", "col-2"],
      ])
    );
  });

  it("test_use_retry_source_still_invalidates_after_the_observer_unmounts", async () => {
    const pending = deferred<unknown>();
    apiClient.mockReturnValueOnce(pending.promise);
    const queryClient = makeClient();
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");

    const { result, unmount } = renderHook(() => useRetrySource(), {
      wrapper: makeWrapper(queryClient),
    });
    act(() => {
      result.current.mutate({ collection_id: "col-1", source_id: "src-1" });
    });
    // The row (and the panel) can be gone by the time the request resolves.
    unmount();
    await act(async () => {
      pending.resolve(ACCEPTED);
      await pending.promise;
    });

    await waitFor(() =>
      expect(invalidate).toHaveBeenCalledWith({ queryKey: ["sources", "col-1"] })
    );
  });

  it("test_use_retrying_source_ids_lists_only_the_rows_whose_retry_is_in_flight", async () => {
    const first = deferred<unknown>();
    const second = deferred<unknown>();
    apiClient.mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise);
    const queryClient = makeClient();

    const { result } = renderHook(
      () => ({ retry: useRetrySource(), retrying: useRetryingSourceIds() }),
      { wrapper: makeWrapper(queryClient) }
    );
    expect(Array.from(result.current.retrying)).toEqual([]);

    act(() => {
      result.current.retry.mutate({ collection_id: "col-1", source_id: "src-1" });
    });
    act(() => {
      result.current.retry.mutate({ collection_id: "col-1", source_id: "src-2" });
    });
    await waitFor(() => expect(Array.from(result.current.retrying).sort()).toEqual(["src-1", "src-2"]));

    await act(async () => {
      first.resolve(ACCEPTED);
      await first.promise;
    });
    await waitFor(() => expect(Array.from(result.current.retrying)).toEqual(["src-2"]));

    await act(async () => {
      second.reject(httpError(503));
      await second.promise.catch(() => undefined);
    });
    await waitFor(() => expect(Array.from(result.current.retrying)).toEqual([]));
  });
});
