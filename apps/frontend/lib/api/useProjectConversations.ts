/**
 * useProjectConversations — the PERSONAL-PROJECT-filtered conversation listing.
 *
 * The data half of the project detail screen. `GET /conversations?project_id=`
 * is a SECOND, independent axis that composes with `collection_id`: one is the
 * caller's own grouper, the other is where the content lives
 * (`api/routers/conversations.py`, `list_person_conversations`).
 *
 * WHY A THIRD HOOK AND NOT A PARAMETER OF `useConversations`
 * -----------------------------------------------------------
 * The same reason `useCollectionConversations` exists, stated in
 * `useConversations`'s own header and now cashed in: the person's history does
 * not vary by grouper, so a filter parameter there would produce N cache
 * entries for ONE resource, and an OPTIONAL one would let a call site keep
 * narrowing the sidebar — the fix would survive the bug. Every filtered axis
 * gets its own hook and its own key.
 *
 * WHY THE FILTER IS NOT DONE IN THE CLIENT — THIS IS THE REQUIREMENT, NOT A
 * PREFERENCE
 * ---------------------------------------------------------------------------
 * *"El conjunto de conversaciones de un proyecto MUST ser obtenible en UNA
 * peticion acotada por ese proyecto, y MUST NOT depender de pedir el historial
 * completo y filtrarlo en el cliente"* (`personal-projects`
 * §el-par-que-uc-p3-necesita-viaja-en-la-respuesta, point 2). The listing has a
 * hard maximum page of 100 rows and NO cursor pagination, so a client-side
 * filter starts omitting conversations in silence past that ceiling — and it
 * looks perfect on every small account until then. Verified empirically on the
 * server side: the filtered plan walks `ix_conversations_project_activity` and
 * reads half the rows of the unfiltered one.
 *
 * KEY: `["conversations", "project", projectId]`
 * -----------------------------------------------
 * Chosen to sit beside the two that already exist — `["conversations", "me"]`,
 * `["conversations", "me", "latest"]` and
 * `["conversations", "collection", collectionId]`. Three properties come out of
 * that shape and all three are load-bearing:
 *
 *   1. The literal `"project"` discriminator means a personal-project id can
 *      never occupy the slot a COLLECTION id uses. The two axes are different
 *      things with the same `string` shape, so a shared slot would let one
 *      overwrite the other's cached list with no type error anywhere — the same
 *      class of silent aliasing `usePersonalProjects` avoids by refusing the
 *      `["projects"]` root.
 *   2. `["conversations"]` stays ONE invalidation prefix over the person
 *      history, `latest`, the collection lists and this one. That is what makes
 *      `useRemoveConversationFromProject`'s existing
 *      `invalidateQueries({ queryKey: ["conversations"] })` refresh THIS screen
 *      without knowing it exists — ungrouping a row must remove it from here.
 *   3. It is NOT under `["personal-projects"]`, even though it is keyed by a
 *      personal project. That root is the PROJECT resource; these are
 *      conversations. Filing them there would make every pin toggle refetch
 *      conversation lists and every ungrouping refetch nothing.
 *
 * `enabled` is tied to the token in `authStore` — the same axis `client.ts`
 * attaches the `Bearer` header on — AND to a non-empty id, so a route segment
 * that has not resolved yet cannot emit `?project_id=undefined`, which the
 * server would read as "no filter" and answer with the whole history.
 *
 * The id is `encodeURIComponent`-ed. An unencoded `&` would truncate the filter
 * into a second parameter, producing an UNSCOPED request that still looks like
 * it carried one.
 *
 * Spec: personal-projects §el-par-que-uc-p3-necesita-viaja-en-la-respuesta.
 */

import { useQuery } from "@tanstack/react-query";
import { useStore } from "zustand";
import { apiClient } from "@/lib/api/client";
import { authStore } from "@/stores/authStore";
import type { Conversation, ListConversationsResponse } from "@/types/api";

/** The cache key for one personal project's conversation listing. */
export function projectConversationsQueryKey(projectId: string) {
  return ["conversations", "project", projectId] as const;
}

/**
 * useProjectConversations — conversations grouped in ONE personal project.
 *
 * @param projectId - The personal project id to filter by. Empty disables the query.
 * @returns TanStack Query result with data typed as Conversation[].
 */
export function useProjectConversations(projectId: string) {
  const accessToken = useStore(authStore, (s) => s.accessToken);

  return useQuery<Conversation[], Error>({
    queryKey: projectConversationsQueryKey(projectId),
    queryFn: async () => {
      const response = await apiClient<ListConversationsResponse>(
        `/conversations?project_id=${encodeURIComponent(projectId)}`
      );
      return response.conversations;
    },
    enabled: !!accessToken && !!projectId,
  });
}
