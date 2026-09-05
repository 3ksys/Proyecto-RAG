/**
 * useUpdatePersonalProject.ts — `PATCH /personal-projects/{projectId}`.
 *
 * Rename and pin, one hook, because they are one write to one row under one
 * policy — the same reason the backend exposes one endpoint instead of two.
 *
 * `pinned` IS SENT AS `boolean | undefined`, NEVER DEFAULTED
 * -----------------------------------------------------------
 * `false` is a legal value that MUST reach the wire (it is how a project gets
 * unpinned) and `undefined` means "not part of this write". A truthiness check
 * collapses those two, and the collapse is silent: every unpin would return
 * 200 with the row untouched. The body below is built key by key for that
 * reason, and the hook's own test asserts the `pinned: false` case separately
 * from the `pinned: true` one.
 *
 * Pinning is NOT gated by a platform permission — *"Fijar un proyecto MUST ser
 * una capacidad libre del dueño: MUST NOT ser un permiso de plataforma"* — so
 * there is no `useCan` anywhere near this hook, deliberately.
 *
 * `updated_at` is NOT sent: the database trigger owns it. That is what keeps a
 * future writer from forgetting it and freezing the list order.
 *
 * The hook's `onSuccess` carries only `invalidateQueries` — see
 * `useCreatePersonalProject.ts` for the full reasoning.
 *
 * Spec: personal-projects §fijar-proyecto-es-personal-y-observable.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { ApiRequestError } from "@/lib/api/client";
import { PERSONAL_PROJECTS_QUERY_KEY } from "@/lib/api/usePersonalProjects";
import type { PersonalProject } from "@/types/api";

export interface UpdatePersonalProjectVariables {
  projectId: string;
  /** Omit to leave the name untouched. Trimmed before it travels. */
  name?: string;
  /** Omit to leave the pin untouched. `false` is a real value, not "absent". */
  pinned?: boolean;
}

/**
 * Mutation hook: `PATCH /personal-projects/{projectId}`.
 *
 * @returns TanStack Query mutation. `mutate({ projectId, name?, pinned? })`,
 * resolving with the updated `PersonalProject`.
 * Throws: `ApiError` — 404 when the project is not the caller's (RLS makes
 * "not yours" and "does not exist" the same answer, on purpose), or 422 when
 * neither field was sent.
 */
export function useUpdatePersonalProject() {
  const queryClient = useQueryClient();

  return useMutation<
    PersonalProject,
    ApiRequestError,
    UpdatePersonalProjectVariables
  >({
    mutationFn: ({ projectId, name, pinned }) => {
      const body: { name?: string; pinned?: boolean } = {};
      if (name !== undefined) body.name = name.trim();
      if (pinned !== undefined) body.pinned = pinned;

      return apiClient<PersonalProject>(`/personal-projects/${projectId}`, {
        method: "PATCH",
        body: JSON.stringify(body),
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: PERSONAL_PROJECTS_QUERY_KEY });
    },
  });
}
