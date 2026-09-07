/**
 * usePutLevelPlatformPermissions.ts — TanStack Query mutation hook for
 * `PUT /areas/{area_id}/levels/{level_number}/platform-permissions`
 * (PR6-B-BE.3, `PlatformPermissionsPanel.tsx` consumer).
 *
 * The body MUST carry all 5 keys (`extra="forbid"` on the backend) — a
 * partial toggle is composed by the caller from the level config already in
 * cache (`RoleAreaDetail.tsx`), never derived here: this hook has no
 * visibility into which key changed, only the resulting whole state.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { PlatformPermissionsRequest, PlatformPermissionsResponse } from "@/types/api";

export interface PutLevelPlatformPermissionsInput {
  areaId: string;
  levelNumber: number;
  state: PlatformPermissionsRequest;
}

export function usePutLevelPlatformPermissions() {
  const queryClient = useQueryClient();

  return useMutation<PlatformPermissionsResponse, Error, PutLevelPlatformPermissionsInput>({
    mutationFn: ({ areaId, levelNumber, state }) =>
      apiClient<PlatformPermissionsResponse>(
        `/areas/${areaId}/levels/${levelNumber}/platform-permissions`,
        { method: "PUT", body: JSON.stringify(state) }
      ),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({
        queryKey: ["levelConfig", variables.areaId, variables.levelNumber],
      });
    },
  });
}
