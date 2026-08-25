/**
 * useUsersDirectory.ts — TanStack Query hook for `GET /users/directory`
 * (identity-authz-and-areas, design.md §7 S3b, R10, task 5.9).
 *
 * The recipient picker's data source (`RecipientPickerList.tsx`,
 * `ShareConversationModal.tsx`). Authenticated-only on the backend — no
 * `require_org(Action.ADMIN)` — so any signed-in caller, including a viewer,
 * can resolve share recipients. Response is `{id, display_name, email}` per
 * row, by construction (`UserDirectoryEntry`, `types/api.ts`) — never
 * `role`/`status`/`idp_subject`.
 */

import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { ListUsersDirectoryResponse, UserDirectoryEntry } from "@/types/api";

export function useUsersDirectory() {
  return useQuery<UserDirectoryEntry[], Error>({
    queryKey: ["users", "directory"],
    queryFn: async () => {
      const response = await apiClient<ListUsersDirectoryResponse>("/users/directory");
      return response.users;
    },
    staleTime: 60 * 1000,
  });
}
