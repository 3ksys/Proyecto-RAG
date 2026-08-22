/**
 * useConversations — TanStack Query hook for
 * GET /projects/{projectId}/conversations.
 * Returns the full conversation list for a project so the sidebar's
 * `tipo=Agente de Soporte` variant can render it, most recent first
 * (figma-conversation-chrome, slice a).
 *
 * Mirrors useSources.ts exactly:
 *   - queryKey: ['conversations', projectId] — scoped per project for cache
 *     isolation, and the same prefix used by useLatestConversation
 *     (['conversations', projectId, 'latest']) so a single invalidation on
 *     this prefix reaches both queries (conversation-mutations-invalidate-
 *     sidebar-list-query).
 *   - enabled: !!projectId — disabled when no project is selected.
 *
 * Spec: use-conversations-list-hook-for-sidebar.
 */

import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { Conversation, ListConversationsResponse } from "@/types/api";

/**
 * useConversations — fetches the conversation list for a project.
 *
 * @param projectId - The project UUID to query. Pass null/undefined to disable.
 * @returns TanStack Query result with data typed as Conversation[].
 */
export function useConversations(projectId: string | null | undefined) {
  return useQuery<Conversation[], Error>({
    queryKey: ["conversations", projectId],
    queryFn: async () => {
      const response = await apiClient<ListConversationsResponse>(
        `/projects/${projectId}/conversations`
      );
      return response.conversations;
    },
    enabled: !!projectId,
  });
}
