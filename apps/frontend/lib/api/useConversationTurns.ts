/**
 * useConversationTurns — TanStack Query hook for
 * GET /projects/{projectId}/conversations/{conversationId}.
 * Returns the full persisted turn history for one conversation, used by
 * `ChatPanel` to seed the initial transcript instead of
 * `useState<ChatMessage[]>([])` (figma-conversation-domain, slice b).
 *
 * Mirrors useSources.ts:
 *   - queryKey: ['conversation', projectId, conversationId] — scoped per
 *     project + conversation for cache isolation.
 *   - enabled: !!projectId && !!conversationId — disabled until both ids
 *     are known (e.g. before useLatestConversation resolves one).
 *
 * Spec: conversation-turns-load-from-server-on-mount.
 */

import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { ConversationDetail } from "@/types/api";

/**
 * useConversationTurns — fetches the persisted turns for one conversation.
 *
 * @param projectId - The project UUID. Pass null/undefined to disable.
 * @param conversationId - The conversation id. Pass null/undefined to disable.
 * @returns TanStack Query result with data typed as ConversationDetail.
 */
export function useConversationTurns(
  projectId: string | null | undefined,
  conversationId: string | null | undefined
) {
  return useQuery<ConversationDetail, Error>({
    queryKey: ["conversation", projectId, conversationId],
    queryFn: async () => {
      return apiClient<ConversationDetail>(
        `/projects/${projectId}/conversations/${conversationId}`
      );
    },
    enabled: !!projectId && !!conversationId,
  });
}
