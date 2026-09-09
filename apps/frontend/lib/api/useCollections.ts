/**
 * useCollections — TanStack Query hook for GET /collections.
 * Returns {id, name} for each collection the current user has access to.
 */

import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { CollectionInfo } from "@/types/api";

export function useCollections() {
  return useQuery<CollectionInfo[], Error>({
    queryKey: ["collections"],
    queryFn: () => apiClient<CollectionInfo[]>("/collections"),
    staleTime: 5 * 60 * 1000,
  });
}
