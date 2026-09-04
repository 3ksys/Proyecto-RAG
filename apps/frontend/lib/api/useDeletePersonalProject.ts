/**
 * useDeletePersonalProject.ts — `DELETE /personal-projects/{projectId}` (UC-P4).
 *
 * DELETING A PROJECT DELETES THE GROUPING AND NOTHING ELSE. Every conversation
 * returns to the general history, intact, and that guarantee belongs to the
 * DATABASE (`ON DELETE SET NULL (project_id)` on the composite foreign key) —
 * there is no second request here that touches conversations, and adding one
 * would be one refactor away from becoming a content deletion.
 *
 * TWO KEYS ARE INVALIDATED, AND THE SECOND ONE IS NOT DECORATION
 * ----------------------------------------------------------------
 * `["personal-projects"]` because the project is gone, and `["conversations"]`
 * because its conversations just changed rows server-side. Skipping the second
 * leaves the sidebar rendering a history the server no longer agrees with, and
 * the staleness is invisible: the rows still exist, so nothing looks broken.
 *
 * A 404 RESOLVES INSTEAD OF REJECTING
 * -------------------------------------
 * A repeat DELETE of an already-deleted project reaches the same end state the
 * user asked for. `useDeleteConversation.ts` documents and implements the same
 * rule for the same reason. Every other status relays through with its real
 * HTTP code so the dialog can render copy the user can act on.
 *
 * The hook's `onSuccess` carries only `invalidateQueries` — no navigation, no
 * dialog closing. See `useCreatePersonalProject.ts` for why.
 *
 * Spec: personal-projects §quitar-o-eliminar-no-destruye-conversaciones.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient, ApiError, isTimeoutError } from "@/lib/api/client";
import type { ApiRequestError } from "@/lib/api/client";
import { PERSONAL_PROJECTS_QUERY_KEY } from "@/lib/api/usePersonalProjects";

export interface DeletePersonalProjectVariables {
  projectId: string;
}

function invalidateEverythingThisDeleteTouched(queryClient: {
  invalidateQueries: (filters: { queryKey: readonly unknown[] }) => unknown;
}) {
  queryClient.invalidateQueries({ queryKey: PERSONAL_PROJECTS_QUERY_KEY });
  queryClient.invalidateQueries({ queryKey: ["conversations"] });
}

/**
 * Mutation hook: `DELETE /personal-projects/{projectId}`.
 *
 * @returns TanStack Query mutation. `mutate({ projectId })`.
 * Resolves on 204 and ALSO on 404 (see file header).
 * Throws: `ApiError` on any other non-2xx, or `ApiTimeoutError` on a
 * client-side timeout — whose outcome is genuinely UNKNOWN, so it invalidates
 * (a targeted refetch, never a retry) while still surfacing as an error, the
 * same shape `useDeleteConversation.ts` uses.
 */
export function useDeletePersonalProject() {
  const queryClient = useQueryClient();

  return useMutation<void, ApiRequestError, DeletePersonalProjectVariables>({
    mutationFn: async ({ projectId }) => {
      try {
        await apiClient<void>(`/personal-projects/${projectId}`, {
          method: "DELETE",
        });
      } catch (e) {
        if (e instanceof ApiError && e.status === 404) {
          return;
        }
        throw e;
      }
    },
    onSuccess: () => {
      invalidateEverythingThisDeleteTouched(queryClient);
    },
    onError: (error) => {
      if (isTimeoutError(error)) {
        invalidateEverythingThisDeleteTouched(queryClient);
      }
    },
  });
}
