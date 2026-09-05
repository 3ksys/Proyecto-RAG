/**
 * usePersonalProject.ts — `GET /personal-projects/{id}`, ONE project.
 *
 * WHY NOT READ THE NAME OUT OF `usePersonalProjects()`
 * -----------------------------------------------------
 * `ConversationRemoveFromProjectFlow` does exactly that, correctly: there the
 * name is DECORATION on a dialog whose action needs only the two ids, so an
 * unresolved name must not block anything. Here the project is the SUBJECT of
 * the screen, and the two cases differ on the failure mode that matters:
 *
 *   - A detail screen opened by URL for an id that is not the caller's would
 *     find no entry in the list and render a nameless project with an empty
 *     conversation list — a screen that says "this project has nothing in it"
 *     about a project that does not exist. `GET /personal-projects/{id}`
 *     answers 404 for both "does not exist" and "belongs to somebody else" (by
 *     RLS, deliberately indistinguishable so the route is not an id oracle), so
 *     the screen can say so instead of inventing an empty one.
 *   - The list is unpaginated today, so deriving the name from it happens to
 *     work. That is a property of the endpoint's current shape, not of the
 *     contract, and a screen whose correctness depends on "the list is small"
 *     is the same bet this change's governing scenario exists to refuse.
 *
 * KEY: `["personal-projects", projectId]`, under the SAME root the list uses.
 * That is intentional and it is what makes the existing writes correct for free
 * — `useUpdatePersonalProject` and the two membership mutations already
 * invalidate `["personal-projects"]`, and TanStack's default non-exact matching
 * makes that cover this entry too. A separate root would leave a renamed or
 * re-pinned project stale on its own detail screen.
 *
 * `enabled` mirrors every sibling: the token in `authStore` (the axis
 * `client.ts` attaches `Bearer` on) AND a non-empty id, so an unresolved route
 * segment cannot fetch `/personal-projects/undefined`.
 *
 * Spec: personal-projects §el-proyecto-es-estrictamente-personal-y-no-compartible.
 */

import { useQuery } from "@tanstack/react-query";
import { useStore } from "zustand";
import { apiClient } from "@/lib/api/client";
import { authStore } from "@/stores/authStore";
import { PERSONAL_PROJECTS_QUERY_KEY } from "@/lib/api/usePersonalProjects";
import type { PersonalProject } from "@/types/api";

/** The cache key for ONE personal project, under the list's own root. */
export function personalProjectQueryKey(projectId: string) {
  return [...PERSONAL_PROJECTS_QUERY_KEY, projectId] as const;
}

/**
 * usePersonalProject — one of the caller's own projects.
 *
 * @param projectId - The project id. Empty disables the query.
 * @returns TanStack Query result with data typed as `PersonalProject`.
 */
export function usePersonalProject(projectId: string) {
  const accessToken = useStore(authStore, (s) => s.accessToken);

  return useQuery<PersonalProject, Error>({
    queryKey: personalProjectQueryKey(projectId),
    queryFn: () =>
      apiClient<PersonalProject>(
        `/personal-projects/${encodeURIComponent(projectId)}`
      ),
    enabled: !!accessToken && !!projectId,
  });
}
