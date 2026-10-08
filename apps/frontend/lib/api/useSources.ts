/**
 * useSources — TanStack Query hook for GET /collections/{collectionId}/sources.
 * Returns SourceSummary[] for the given collection (read-only, no mutation).
 *
 * Mirrors useCollections exactly:
 *   - queryKey: ['sources', collectionId] — scoped per collection for cache isolation
 *   - enabled: !!collectionId — disabled when no collection selected (R-DP-04)
 *   - staleTime: 5 minutes — avoids re-fetching on every focus
 *
 * Tasks: T2-09 (implementation for T2-08 RED tests)
 * Spec: R-DP-01 through R-DP-06, R-GS-07
 *
 * `useSourcesOfCollections` (selector-multiple-de-colecciones) fans the SAME query out
 * over several collections for `/sources`: one query per collection, built from the same
 * `sourcesQueryOptions`, so its keys ARE `['sources', id]` and every existing
 * invalidation (delete, upload, timeout) keeps refreshing exactly the collection it
 * touched. No hook-level `onSuccess`: results only land in the cache, so a query that
 * resolves after `/sources` unmounted runs nothing.
 * Spec: sources-management §union-de-fuentes-por-coleccion-con-fallo-parcial-visible
 *
 * Every fetch of that family goes through ONE module-level slot limiter
 * (`SOURCES_FETCH_CONCURRENCY`), so the cap holds across both hooks, remounts and any
 * other consumer of `sourcesQueryOptions`. Keys, retry and union are unchanged.
 */

import { useQueries, useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { CollectionRef, CollectionSourcesResult } from "@/lib/collectionSources";
import type { SourceSummary, ListSourcesResponse } from "@/types/api";

/**
 * At most this many `GET /collections/{id}/sources` in flight at once, across every
 * query of the `['sources', id]` family (fuentes-carga-acotada). It REDUCES the burst
 * against the backend's SQLAlchemy pool; it does not guarantee that no overflow
 * connection opens: the backend has 2 engines, one request showed ~3 `connect` spans,
 * and the cap is per browser tab, shared with every other user of the backend. A burst
 * of ~40 requests ("Todas las colecciones") was measured in signoz-dev opening fresh TLS
 * connections to RDS (`connect` 627 ms in a burst against ≈1 ms alone); the real effect
 * of this cap is measured after deploy (tasks 4.1), not asserted here.
 * Spec: sources-management §pedidos-de-fuentes-por-coleccion-con-concurrencia-acotada
 */
export const SOURCES_FETCH_CONCURRENCY = 4;

let sourcesFetchesInFlight = 0;
const sourcesFetchQueue: Array<() => void> = [];

/**
 * Runs `fetchFn` once a slot is free (FIFO). The slot is released in `finally`, so a
 * failed fetch never shrinks the cap. It wraps only the LEAF request: nothing queued
 * here waits on another sources fetch, so it cannot deadlock.
 *
 * `signal` is TanStack's query signal. A waiter whose signal aborts while it is still
 * queued (cancelQueries, an invalidation's refetch, the query losing its last observer)
 * LEAVES the queue and rejects with the abort reason: it never takes a slot and never
 * sends its request, so a fresh query does not wait behind abandoned ones. A request
 * already in flight is not aborted (`apiClient` owns its own AbortController and does
 * not accept a signal); it keeps its slot until it settles.
 */
async function withSourcesFetchSlot<T>(
  fetchFn: () => Promise<T>,
  signal?: AbortSignal
): Promise<T> {
  if (signal?.aborted) throw signal.reason;
  if (sourcesFetchesInFlight >= SOURCES_FETCH_CONCURRENCY) {
    // The releaser hands its slot over directly, so the count never drops and re-rises.
    await new Promise<void>((resolve, reject) => {
      const onAbort = () => {
        const index = sourcesFetchQueue.indexOf(grant);
        if (index !== -1) sourcesFetchQueue.splice(index, 1);
        reject(signal?.reason);
      };
      const grant = () => {
        signal?.removeEventListener("abort", onAbort);
        resolve();
      };
      sourcesFetchQueue.push(grant);
      signal?.addEventListener("abort", onAbort, { once: true });
    });
  } else {
    sourcesFetchesInFlight += 1;
  }
  try {
    // Aborted between the hand-off and now: give the slot back without sending.
    if (signal?.aborted) throw signal.reason;
    return await fetchFn();
  } finally {
    const next = sourcesFetchQueue.shift();
    if (next) next();
    else sourcesFetchesInFlight -= 1;
  }
}

/** The ONE definition of the sources query — shared by both hooks below. */
function sourcesQueryOptions(collectionId: string | null | undefined) {
  return {
    queryKey: ["sources", collectionId] as const,
    queryFn: async ({ signal }: { signal: AbortSignal }) => {
      const response = await withSourcesFetchSlot(
        () => apiClient<ListSourcesResponse>(`/collections/${collectionId}/sources`),
        signal
      );
      return response.sources;
    },
    staleTime: 5 * 60 * 1000,
  };
}

/**
 * useSources — fetches the list of ingested sources for a collection.
 *
 * @param collectionId - The collection UUID to query. Pass null/undefined to disable.
 * @returns TanStack Query result with data typed as SourceSummary[].
 */
export function useSources(collectionId: string | null | undefined) {
  return useQuery<SourceSummary[], Error>({
    ...sourcesQueryOptions(collectionId),
    enabled: !!collectionId,
  });
}

/**
 * useSourcesOfCollections — one sources query per collection, in the given order.
 *
 * An empty list issues no request at all (the `/sources` prompt state). Each result
 * carries its own `refetch`, so the panel's "Reintentar" re-requests only the collection
 * that failed.
 */
export function useSourcesOfCollections(collections: CollectionRef[]): CollectionSourcesResult[] {
  const results = useQueries({
    queries: collections.map((collection) => sourcesQueryOptions(collection.id)),
  });
  return collections.map((collection, index) => {
    const query = results[index];
    return {
      collection,
      status: query.status,
      data: query.data,
      refetch: () => {
        void query.refetch();
      },
    };
  });
}
