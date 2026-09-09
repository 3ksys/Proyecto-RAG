/**
 * useRemoveConversationFromProject.ts — UC-P3.
 * `DELETE /personal-projects/{projectId}/conversations/{conversationId}`.
 *
 * THE SIBLING OF `useAssignConversationToProject`, AND IT HANGS OFF THE SAME
 * PREFIX FOR THE SAME REASON
 * ---------------------------------------------------------------------------
 * `/collections/{id}` (renamed from `/projects/{id}` by
 * adr-040-rename-restante) already means COLLECTION in this codebase, and not
 * by convention: `_resolve_collection_id` (`api/dependencies/rbac.py`,
 * renamed from `_resolve_project_id`) reads that segment and hands it to
 * `rbac.authorize(collection_id=...)`. Before the rename, a hook that drifted
 * to `/projects` would 403 systematically, indistinguishable from a
 * permissions problem; after it, `/projects/{id}/...` is not a route at all
 * (the frontend's OWN `/projects` route means a personal project and never
 * reaches this backend path), so the same drift would now 404 instead.
 *
 * WHAT MADE THIS HOOK BUILDABLE
 * ------------------------------
 * The action needs TWO identifiers and the client can only ever have one of
 * them for free. Until `Conversation` carried `project_id`, the grouping half
 * was not discoverable from anything the API had returned, so this hook had no
 * honest caller: the only value available was the client's "active project",
 * which is the lying-row defect `chat-query`
 * §sidebar-area-label-requires-a-contract-that-today-does-not-exist rejects.
 * The pair now travels in the row (`personal-projects`
 * §el-par-que-uc-p3-necesita-viaja-en-la-respuesta), which is why the caller
 * passes both ids explicitly rather than reading either from a store.
 *
 * A 404 IS RELAYED, NOT SWALLOWED — AND THAT IS NOT SYMMETRIC WITH
 * `useDeletePersonalProject`
 * ---------------------------------------------------------------------------
 * There, a 404 means "the project you asked to delete is already gone", which
 * IS the outcome the user wanted. Here it means the pair did not resolve, so
 * the UNGROUPING DID NOT HAPPEN and the row is still in the project. Reporting
 * that as success would leave the user looking at a screen that disagrees with
 * the server. Same asymmetry `useAssignConversationToProject` documents.
 *
 * BOTH KEYS ARE INVALIDATED. `["conversations"]` because the row's own
 * `project_id` changed — and until the history refetches, the row keeps
 * offering a remove that would now 404. `["personal-projects"]` because the
 * write bumps the project's `updated_at`, which IS the list's ordering field;
 * skipping it leaves the projects list in an order the server no longer agrees
 * with.
 *
 * The hook's `onSuccess` carries ONLY `invalidateQueries`, never a toast and
 * never navigation: a hook-level `onSuccess` belongs to the mutation observer
 * and OUTLIVES the component that called `mutate()`. Component-scoped effects
 * go in the per-call `onSuccess`, which TanStack drops on unmount. That exact
 * defect already cost this repo a CRITICAL.
 *
 * Spec: personal-projects §quitar-o-eliminar-no-destruye-conversaciones,
 * §el-par-que-uc-p3-necesita-viaja-en-la-respuesta.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { ApiRequestError } from "@/lib/api/client";
import { PERSONAL_PROJECTS_QUERY_KEY } from "@/lib/api/usePersonalProjects";

export interface RemoveConversationFromProjectVariables {
  /** The project the conversation is currently grouped in — read from the ROW. */
  projectId: string;
  conversationId: string;
}

/**
 * Mutation hook: `DELETE /personal-projects/{projectId}/conversations/{conversationId}`.
 *
 * @returns TanStack Query mutation. `mutate({ projectId, conversationId })`.
 * Resolves on 204. Throws `ApiError` on any non-2xx, including 404.
 */
export function useRemoveConversationFromProject() {
  const queryClient = useQueryClient();

  return useMutation<
    void,
    ApiRequestError,
    RemoveConversationFromProjectVariables
  >({
    mutationFn: ({ projectId, conversationId }) =>
      apiClient<void>(
        `/personal-projects/${projectId}/conversations/${conversationId}`,
        { method: "DELETE" }
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: PERSONAL_PROJECTS_QUERY_KEY });
      queryClient.invalidateQueries({ queryKey: ["conversations"] });
    },
  });
}
