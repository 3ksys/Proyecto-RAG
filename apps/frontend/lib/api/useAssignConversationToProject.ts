/**
 * useAssignConversationToProject.ts — UC-P2.
 * `PUT /personal-projects/{projectId}/conversations/{conversationId}`.
 *
 * WHY THIS HANGS OFF `/personal-projects` AND NOT OFF THE NESTED CONVERSATION
 * ROUTES
 * ---------------------------------------------------------------------------
 * A General conversation has no collection, so there is no legal value for the
 * `{project_id}` segment of the RETIRED `/projects/{project_id}/conversations/...`
 * (A3) and the
 * grouping would be unreachable through it. The spec requires exactly that
 * case: *"un proyecto agrupa conversaciones de distintas áreas, incluidas
 * conversaciones en modo General"*.
 *
 * `PUT` and not `POST`: the request names the membership itself, so it is
 * idempotent by construction — re-assigning a conversation to the project it
 * is already in is the same 204, not a duplicate row.
 *
 * A 404 is RELAYED here, unlike in `useDeletePersonalProject`. The two cases
 * are not symmetric: "the project you deleted is already gone" is the outcome
 * the user wanted, while "the project or conversation you are grouping into
 * does not exist for you" means the grouping did NOT happen and the caller
 * must say so.
 *
 * Both keys are invalidated. `["conversations"]` because the row moved, and
 * `["personal-projects"]` because the write bumps the project's `updated_at`,
 * which IS the list's ordering field — skipping it leaves the projects list in
 * an order the server no longer agrees with.
 *
 * The hook's `onSuccess` carries only `invalidateQueries` — see
 * `useCreatePersonalProject.ts`.
 *
 * Spec: personal-projects §el-proyecto-es-estrictamente-personal-y-no-compartible
 * (*"un proyecto agrupa conversaciones de distintas áreas y de General"*).
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { ApiRequestError } from "@/lib/api/client";
import { PERSONAL_PROJECTS_QUERY_KEY } from "@/lib/api/usePersonalProjects";

export interface AssignConversationToProjectVariables {
  projectId: string;
  conversationId: string;
}

/**
 * Mutation hook: `PUT /personal-projects/{projectId}/conversations/{conversationId}`.
 *
 * @returns TanStack Query mutation. `mutate({ projectId, conversationId })`.
 * Throws: `ApiError` — 404 when either id is not the caller's own.
 */
export function useAssignConversationToProject() {
  const queryClient = useQueryClient();

  return useMutation<
    void,
    ApiRequestError,
    AssignConversationToProjectVariables
  >({
    mutationFn: ({ projectId, conversationId }) =>
      apiClient<void>(
        `/personal-projects/${projectId}/conversations/${conversationId}`,
        { method: "PUT" }
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: PERSONAL_PROJECTS_QUERY_KEY });
      queryClient.invalidateQueries({ queryKey: ["conversations"] });
    },
  });
}
