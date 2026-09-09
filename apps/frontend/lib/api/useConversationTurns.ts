/**
 * useConversationTurns — TanStack Query hook for
 * GET /conversations/{conversationId}.
 * Returns the full persisted turn history for one conversation, used by
 * `ChatPanel` to seed the initial transcript instead of
 * `useState<ChatMessage[]>([])` (figma-conversation-domain, slice b).
 *
 * THE `projectId` IS GONE, AND IT IS NOT OPTIONAL EITHER (conversation-endpoints
 * Addendum 3). The route lost its collection segment because there was no legal
 * value for it: a titleholder whose authorized set is empty — §5.3's Miembro,
 * correctly provisioned — has no project to name and `GET /collections` returns
 * none. Removing the parameter turns every stale call site into a compile
 * error; leaving it optional would let the defect survive the fix.
 *
 * Mirrors useSources.ts:
 *   - queryKey: ['conversation', conversationId] — one entry per conversation.
 *     The project segment left the key with the URL: a conversation is
 *     identified by its own id, so keying by a second axis would have produced
 *     N cache entries for one resource.
 *   - enabled: !!conversationId — disabled until the id is known (e.g. before
 *     useLatestConversation resolves one).
 *
 * `conversationTurnsQueryOptions` exposes that SAME key and fetcher to imperative
 * callers (chat-url-canonicalization): `app/(app)/chat/page.tsx` must warm this exact
 * cache entry via `queryClient.prefetchQuery` BEFORE it canonicalizes `/chat?new=1`
 * to `/chat/{id}`, because those are two different page files — the navigation
 * remounts `ChatPanel`, and a cold cache would make `turnsQuery.isLoading` true and
 * replace the answer the user is reading with a loading state.
 *
 * ONE definition, consumed twice, on purpose: the hook below is nothing but that
 * factory plus `enabled`. A copied key literal (or a copied URL) at the prefetch site
 * would warm a NEIGHBOURING cache entry the moment either side drifted, and the
 * failure mode is a loading flash in a real browser — invisible to a type check and
 * to every test that mocks this module.
 *
 * Spec: conversation-turns-load-from-server-on-mount,
 *       new-chat-url-is-canonicalized-after-first-answer.
 */

import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { ConversationDetail } from "@/types/api";

/**
 * The cache key for one conversation's turns. Nullable ids are accepted so the hook's
 * disabled state keys through the same function: TanStack never fetches a disabled
 * query, but it still registers it under this key.
 */
export function conversationTurnsQueryKey(
  conversationId: string | null | undefined
) {
  return ["conversation", conversationId] as const;
}

/**
 * conversationTurnsQueryOptions — key + fetcher for one conversation's turns, shared
 * by the hook and by imperative `prefetchQuery`/`fetchQuery` callers.
 *
 * A nullable id is permitted only because the hook passes its own (possibly not yet
 * resolved) id straight through; an imperative caller MUST pass a real one.
 */
export function conversationTurnsQueryOptions(
  conversationId: string | null | undefined
) {
  return {
    queryKey: conversationTurnsQueryKey(conversationId),
    queryFn: async (): Promise<ConversationDetail> =>
      apiClient<ConversationDetail>(`/conversations/${conversationId}`),
  };
}

/**
 * useConversationTurns — fetches the persisted turns for one conversation.
 *
 * @param conversationId - The conversation id. Pass null/undefined to disable.
 * @returns TanStack Query result with data typed as ConversationDetail.
 */
export function useConversationTurns(
  conversationId: string | null | undefined
) {
  return useQuery<ConversationDetail, Error>({
    ...conversationTurnsQueryOptions(conversationId),
    enabled: !!conversationId,
  });
}
