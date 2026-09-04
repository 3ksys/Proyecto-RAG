/**
 * useLatestConversation — TanStack Query hook for
 * `GET /conversations?limit=1`.
 *
 * Resolves the caller's most recently updated conversation so a bare `/chat`
 * visit (no explicit `conversationId`) can resume it (D2 — resume-latest).
 * Returns the first conversation, or `null` when the person has none yet: an
 * empty list MUST resolve to the `empty` phase without error, not to a
 * thrown/rejected state.
 *
 * NO `projectId`, for the same reason as `useConversations` (see that file's
 * header): the person's most recent conversation may belong to another area or
 * to General mode — which has no collection at all — and a collection-filtered
 * listing makes it unresolvable. That is the case that failed silently: `/chat`
 * fell into `empty` while the person demonstrably had history.
 *
 * Key `["conversations", "me", "latest"]` — under `["conversations"]`, the
 * single invalidation prefix (conversation-mutations-invalidate-sidebar-list-query).
 *
 * Spec: bare-chat-resumes-latest-conversation.
 */

import { useQuery } from "@tanstack/react-query";
import { useStore } from "zustand";
import { apiClient } from "@/lib/api/client";
import { authStore } from "@/stores/authStore";
import type { Conversation, ListConversationsResponse } from "@/types/api";

/** The latest-conversation cache key. Exported so no caller re-types it. */
export const LATEST_CONVERSATION_QUERY_KEY = [
  "conversations",
  "me",
  "latest",
] as const;

/**
 * useLatestConversation — fetches the caller's most recently updated conversation.
 *
 * @returns TanStack Query result with data typed as Conversation | null.
 */
export function useLatestConversation() {
  const accessToken = useStore(authStore, (s) => s.accessToken);

  return useQuery<Conversation | null, Error>({
    queryKey: LATEST_CONVERSATION_QUERY_KEY,
    queryFn: async () => {
      const response = await apiClient<ListConversationsResponse>(
        "/conversations?limit=1"
      );
      return response.conversations[0] ?? null;
    },
    enabled: !!accessToken,
  });
}
