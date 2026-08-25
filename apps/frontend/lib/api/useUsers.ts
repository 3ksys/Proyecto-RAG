/**
 * useUsers.ts — TanStack Query hook for `GET /users` (identity-authz-and-areas,
 * design.md §7 S3/S3b, task 5.9).
 *
 * The admin management listing — `require_org(Action.ADMIN)` on the backend,
 * so a caller without an org-scoped ADMIN grant gets 403. There is no
 * client-side pre-check: `GET /me` (`types/api.ts`'s `MeResponse`) exposes
 * only PROJECT-scoped roles today, never an org-scoped one, so the frontend
 * has no signal to hide the "Usuarios" screen in advance. The 403 is relayed
 * as a query error and rendered by the page (`app/(app)/users/page.tsx`).
 *
 * Maps the wire response (`UserManagementRow`, `types/api.ts`) to the UI's
 * `UserRecord` (`types/users.ts`) — `grants` is dropped, nothing in this
 * screen renders it yet.
 */

import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { ListUsersResponse } from "@/types/api";
import type { UserRecord } from "@/types/users";

export function useUsers() {
  return useQuery<UserRecord[], Error>({
    queryKey: ["users"],
    queryFn: async () => {
      const response = await apiClient<ListUsersResponse>("/users");
      return response.users.map(
        (row): UserRecord => ({
          id: row.id,
          email: row.email,
          display_name: row.display_name,
          status: row.status as UserRecord["status"],
          role: row.role as UserRecord["role"],
        })
      );
    },
    staleTime: 60 * 1000,
  });
}
