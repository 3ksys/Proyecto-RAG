/**
 * usePersonalProjects.ts — TanStack Query hook for `GET /personal-projects`.
 *
 * THE CALLER'S OWN PERSONAL PROJECTS. Not collections.
 *
 * WHY THIS IS A NEW HOOK AND NOT A REUSE OF `useCollections`
 * --------------------------------------------------------
 * `useCollections` serves `GET /collections`, which returns COLLECTIONS, and it
 * had five product call sites (`sources/page.tsx`, `CreateSourceModal`,
 * `ProjectTitleClient`, `chat/page.tsx`, `chat/[conversationId]/page.tsx`); the last
 * three were removed by hide-chat-collection-selector.
 * `CollectionInfo` and a personal project `{id, name}` shared the SAME SHAPE
 * until `has_linked_drive_folder` was added, so re-pointing any of them COMPILED
 * CLEAN and left the sources screen offering personal projects as an upload
 * destination — each of which 403s on upload. That extra field now catches ONE
 * direction of the swap by accident, which is not a guarantee to lean on: a
 * separate hook, a separate type and a separate cache key are what actually
 * hold, and the ones this hook keeps.
 *
 * THE ROOT KEY IS `["personal-projects"]`
 * -----------------------------------------
 * Never `["collections"]` (renamed from `["projects"]` by
 * adr-040-rename-restante). Under TanStack's default non-exact matching, sharing
 * the root would make every personal-project write refetch the collection list
 * and vice versa. The key is exported so no mutation re-types it.
 *
 * THE ORDER IS RE-DERIVED FROM THE PAYLOAD, ON PURPOSE
 * ------------------------------------------------------
 * The server already returns `ORDER BY updated_at DESC`. Sorting again here is
 * the requirement `el-orden-de-la-lista-viaja-en-la-respuesta`: *"Un orden que
 * el cliente no puede reproducir con los datos recibidos MUST NOT considerarse
 * implementado."* Rendering the arrival order would make the payload's
 * ordering field decorative, and this repo already shipped that once with a
 * `created_at DESC` the client never received.
 *
 * `enabled` is tied to the token in `authStore`, the same axis `client.ts`
 * attaches the `Bearer` header on — mirroring `useConversations`. An
 * unresolved session is a THIRD state, distinct from a resolved-empty list.
 *
 * Unpaginated, matching the endpoint: a personal grouping is a handful of rows
 * per person, and a `limit` here would imply a page the sidebar does not have.
 *
 * Spec: personal-projects §el-orden-de-la-lista-viaja-en-la-respuesta.
 */

import { useQuery } from "@tanstack/react-query";
import { useStore } from "zustand";
import { apiClient } from "@/lib/api/client";
import { authStore } from "@/stores/authStore";
import { byMostRecentlyUpdated } from "@/lib/personalProjects";
import type {
  ListPersonalProjectsResponse,
  PersonalProject,
} from "@/types/api";

/** The personal grouper's cache root. Exported so no caller re-types it. */
export const PERSONAL_PROJECTS_QUERY_KEY = ["personal-projects"] as const;

/**
 * usePersonalProjects — the caller's own projects, most recently updated first.
 *
 * @returns TanStack Query result with data typed as `PersonalProject[]`.
 */
export function usePersonalProjects() {
  const accessToken = useStore(authStore, (s) => s.accessToken);

  return useQuery<PersonalProject[], Error>({
    queryKey: PERSONAL_PROJECTS_QUERY_KEY,
    queryFn: async () => {
      const response = await apiClient<ListPersonalProjectsResponse>(
        "/personal-projects"
      );
      return byMostRecentlyUpdated(response.projects);
    },
    enabled: !!accessToken,
  });
}
