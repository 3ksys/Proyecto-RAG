/**
 * useCollections — TanStack Query hook for GET /collections.
 * Returns {id, name, has_linked_drive_folder} for each collection the current
 * user has access to. The flag is derived server-side in the same query, so no
 * caller needs a request per collection to know which ones sync with Drive.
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
