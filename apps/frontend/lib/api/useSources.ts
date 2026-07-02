/**
 * useSources — TanStack Query hook for GET /projects/{projectId}/sources.
 * Returns SourceSummary[] for the given project (read-only, no mutation).
 *
 * Mirrors useProjects exactly:
 *   - queryKey: ['sources', projectId] — scoped per project for cache isolation
 *   - enabled: !!projectId — disabled when no project selected (R-DP-04)
 *   - staleTime: 5 minutes — avoids re-fetching on every focus
 *
 * Tasks: T2-09 (implementation for T2-08 RED tests)
 * Spec: R-DP-01 through R-DP-06, R-GS-07
 */

import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { SourceSummary, ListSourcesResponse } from "@/types/api";

/**
 * useSources — fetches the list of ingested sources for a project.
 *
 * @param projectId - The project UUID to query. Pass null/undefined to disable.
 * @returns TanStack Query result with data typed as SourceSummary[].
 */
export function useSources(projectId: string | null | undefined) {
  return useQuery<SourceSummary[], Error>({
    queryKey: ["sources", projectId],
    queryFn: async () => {
      const response = await apiClient<ListSourcesResponse>(
        `/projects/${projectId}/sources`
      );
      return response.sources;
    },
    enabled: !!projectId,
    staleTime: 5 * 60 * 1000,
  });
}
