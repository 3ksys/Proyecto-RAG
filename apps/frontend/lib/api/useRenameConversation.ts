/**
 * useRenameConversation.ts — TanStack Query useMutation hook for renaming a
 * conversation.
 *
 * Mirrors useDeleteSource.ts (`lib/api/useDeleteSource.ts:69-89`), which
 * invalidates on success. The ONLY module that calls
 * PATCH /projects/{projectId}/conversations/{conversationId}
 * (`api/routers/conversations.py:277-330`).
 *
 * The title is trimmed and bounded to 1..80 characters before the request
 * is sent (server-side bound: `api/schemas/conversations.py:153`,
 * `application/services/conversation_title.py:41`). A title that is empty
 * or whitespace-only after trimming is a client-side cancel, not a request
 * (proposal.md D8): the mutation resolves without calling apiClient and
 * without invalidating the list, since nothing changed server-side.
 *
 * Invalidates ["conversations", projectId] on success (conversation-
 * mutations-invalidate-sidebar-list-query) — under TanStack Query's default
 * non-exact key matching, this single call also invalidates
 * ["conversations", projectId, "latest"] (useLatestConversation.ts:28).
 *
 * Spec: use-rename-conversation-hook-commits-title-patch,
 * conversation-mutations-invalidate-sidebar-list-query.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { Conversation } from "@/types/api";

// ---------------------------------------------------------------------------
// Mutation variables
// ---------------------------------------------------------------------------

export interface RenameConversationVariables {
  conversationId: string;
  title: string;
}

// ---------------------------------------------------------------------------
// useRenameConversation — useMutation hook
// ---------------------------------------------------------------------------

/**
 * Mutation hook: PATCH /projects/{projectId}/conversations/{conversationId}.
 *
 * @param projectId - The project UUID the conversation belongs to.
 * @returns TanStack Query mutation. `mutate({ conversationId, title })`.
 * Resolves with the updated Conversation, or `null` when the title was
 * blank after trimming and no request was sent.
 */
export function useRenameConversation(projectId: string) {
  const queryClient = useQueryClient();

  return useMutation<Conversation | null, Error, RenameConversationVariables>({
    mutationFn: async ({ conversationId, title }) => {
      const trimmedTitle = title.trim();
      if (!trimmedTitle) {
        return null;
      }
      return apiClient<Conversation>(
        `/projects/${projectId}/conversations/${conversationId}`,
        {
          method: "PATCH",
          body: JSON.stringify({ title: trimmedTitle }),
        }
      );
    },
    onSuccess: (data) => {
      if (data === null) return;
      queryClient.invalidateQueries({ queryKey: ["conversations", projectId] });
    },
  });
}
