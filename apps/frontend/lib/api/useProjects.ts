/**
 * useProjects — TanStack Query hook for GET /projects.
 * Returns {id, name} for each project the current user has access to.
 */

import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { ProjectInfo } from "@/types/api";

export function useProjects() {
  return useQuery<ProjectInfo[], Error>({
    queryKey: ["projects"],
    queryFn: () => apiClient<ProjectInfo[]>("/projects"),
    staleTime: 5 * 60 * 1000,
  });
}
