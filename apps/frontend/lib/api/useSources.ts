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
 */

import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { SourceSummary, ListSourcesResponse } from "@/types/api";

/**
 * useSources — fetches the list of ingested sources for a collection.
 *
 * @param collectionId - The collection UUID to query. Pass null/undefined to disable.
 * @returns TanStack Query result with data typed as SourceSummary[].
 */
export function useSources(collectionId: string | null | undefined) {
  return useQuery<SourceSummary[], Error>({
    queryKey: ["sources", collectionId],
    queryFn: async () => {
      const response = await apiClient<ListSourcesResponse>(
        `/collections/${collectionId}/sources`
      );
      return response.sources;
    },
    enabled: !!collectionId,
    staleTime: 5 * 60 * 1000,
  });
}
