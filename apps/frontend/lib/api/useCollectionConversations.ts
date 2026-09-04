/**
 * useCollectionConversations — the COLLECTION-FILTERED conversation listing.
 *
 * A hook of its own, not a parameter of `useConversations`. The person's
 * history does not vary by collection, so a filter parameter there would
 * produce N cache entries for ONE resource; and `POST /query` creates every
 * conversation without a `collection_id`, so a mutation cannot know which
 * filtered lists it affects.
 *
 * The query param is the backend's own name: `GET /conversations` declares
 * `collection_id` (`api/routers/conversations.py`, `list_person_conversations`),
 * where absent means "the whole history, General conversations included".
 *
 * Key `["conversations", "collection", collectionId]`. The literal
 * `"collection"` discriminator exists so a collection id can never occupy the
 * position the person-scoped history uses, while `["conversations"]` stays one
 * invalidation prefix over both.
 *
 * NO PRODUCT CONSUMER IN THIS CHANGE — the project screen lands later. It is
 * built now because it is the half that NARROWS: without it the person-scoped
 * listing has no positive control, and a hook that silently ignored the filter
 * would satisfy "the new conversation appears" exactly like the correct one.
 *
 * Spec: collection-scoped-conversations-hook-is-a-separate-hook.
 */

import { useQuery } from "@tanstack/react-query";
import { useStore } from "zustand";
import { apiClient } from "@/lib/api/client";
import { authStore } from "@/stores/authStore";
import type { Conversation, ListConversationsResponse } from "@/types/api";

/** The cache key for one collection's filtered listing. */
export function collectionConversationsQueryKey(collectionId: string) {
  return ["conversations", "collection", collectionId] as const;
}

/**
 * useCollectionConversations — conversations of ONE collection.
 *
 * @param collectionId - The collection id to filter by. Empty disables the query.
 * @returns TanStack Query result with data typed as Conversation[].
 */
export function useCollectionConversations(collectionId: string) {
  const accessToken = useStore(authStore, (s) => s.accessToken);

  return useQuery<Conversation[], Error>({
    queryKey: collectionConversationsQueryKey(collectionId),
    queryFn: async () => {
      const response = await apiClient<ListConversationsResponse>(
        `/conversations?collection_id=${encodeURIComponent(collectionId)}`
      );
      return response.conversations;
    },
    enabled: !!accessToken && !!collectionId,
  });
}
