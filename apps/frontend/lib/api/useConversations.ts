/**
 * useConversations — TanStack Query hook for `GET /conversations`.
 *
 * THE PERSON'S HISTORY, NOT A COLLECTION'S. This is the sidebar's
 * `tipo=Agente de Soporte` list: every conversation the caller owns, from any
 * area and from General mode, most recent activity first.
 *
 * WHY THIS HOOK TAKES NO `projectId` — NOT EVEN AN OPTIONAL ONE
 * -------------------------------------------------------------
 * `POST /query` creates every conversation with `collection_id IS NULL`
 * (`api/routers/query.py`), so a collection-filtered listing CANNOT contain the
 * row the user just created — with cache or without it. That is the whole
 * defect: no conversation created from the UI came back in the sidebar, not
 * even on reload.
 *
 * The parameter is removed rather than made optional because an optional one
 * would let `useConversations(activeProjectId)` keep compiling and keep
 * filtering — the fix would survive the bug. Without the parameter every old
 * call site is a `tsc` error, which is the point.
 *
 * The key is `["conversations", "me"]`, with a literal discriminator so a
 * project id can never occupy the person-scoped slot, and so
 * `["conversations"]` stays ONE invalidation prefix covering the person
 * history, `latest`, and the personal-project-filtered lists.
 *
 * `enabled` is tied to the presence of the token in `authStore` — the same axis
 * as the `Bearer` header `client.ts` attaches. An unresolved session is a THIRD
 * state, distinct from a resolved-and-empty list.
 *
 * THERE IS NO COLLECTION-FILTERED LISTING ANY MORE, AND THAT IS A3.4, NOT AN
 * OMISSION. `useCollectionConversations.ts` is DELETED with this change:
 * `GET /conversations` no longer accepts a collection parameter, so a hook that
 * still sent one would produce a listing IDENTICAL to the unfiltered one — the
 * most expensive failure mode there is, because it looks like it works. No
 * area-filtered hook replaces it either: no requirement, use case or frame asks
 * for a history filtered by area, and the area travels as a per-ROW label.
 *
 * `GET /conversations` DOES accept a `project_id` filter — the PERSONAL
 * grouper, and the only filter left. This hook does NOT expose it, and that is
 * a scope decision: the sidebar shows the WHOLE history. An optional parameter
 * here would repeat the mistake this hook's own header documents — an optional
 * filter lets a call site keep narrowing the sidebar and the bug survives the
 * fix. That screen has its own hook with its own key,
 * `useProjectConversations`.
 *
 * Spec: use-conversations-list-hook-for-sidebar.
 */

import { useQuery } from "@tanstack/react-query";
import { useStore } from "zustand";
import { apiClient } from "@/lib/api/client";
import { authStore } from "@/stores/authStore";
import type { Conversation, ListConversationsResponse } from "@/types/api";

/** The person-scoped history's cache key. Exported so no caller re-types it. */
export const CONVERSATIONS_ME_QUERY_KEY = ["conversations", "me"] as const;

/**
 * useConversations — fetches the caller's OWN conversation history.
 *
 * @returns TanStack Query result with data typed as Conversation[].
 */
export function useConversations() {
  const accessToken = useStore(authStore, (s) => s.accessToken);

  return useQuery<Conversation[], Error>({
    queryKey: CONVERSATIONS_ME_QUERY_KEY,
    queryFn: async () => {
      const response =
        await apiClient<ListConversationsResponse>("/conversations");
      return response.conversations;
    },
    enabled: !!accessToken,
  });
}
