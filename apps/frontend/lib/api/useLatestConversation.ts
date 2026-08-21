/**
 * useLatestConversation — TanStack Query hook for
 * GET /projects/{projectId}/conversations?limit=1.
 * Resolves the most recently updated conversation for a project so a bare
 * `/chat` visit (no explicit `conversationId`) can resume it
 * (figma-conversation-domain, slice b, D2 — resume-latest).
 *
 * Mirrors useSources.ts. Returns the first conversation, or `null` when the
 * project has no conversations yet (bare-chat-resumes-latest-conversation:
 * an empty list MUST resolve to the `empty` phase without error, not a
 * thrown/rejected state).
 *
 * Spec: bare-chat-resumes-latest-conversation.
 */

import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { Conversation, ListConversationsResponse } from "@/types/api";

/**
 * useLatestConversation — fetches the most recently updated conversation.
 *
 * @param projectId - The project UUID to query. Pass null/undefined to disable.
 * @returns TanStack Query result with data typed as Conversation | null.
 */
export function useLatestConversation(projectId: string | null | undefined) {
  return useQuery<Conversation | null, Error>({
    queryKey: ["conversations", projectId, "latest"],
    queryFn: async () => {
      const response = await apiClient<ListConversationsResponse>(
        `/projects/${projectId}/conversations?limit=1`
      );
      return response.conversations[0] ?? null;
    },
    enabled: !!projectId,
  });
}
