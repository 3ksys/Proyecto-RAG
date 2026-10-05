/**
 * useCreatePersonalProject.ts — `POST /personal-projects` (UC-P1).
 *
 * ONE field on the wire, and that is the requirement rather than a shortcut:
 * *"Crear un proyecto MUST requerir únicamente un nombre y MUST NOT tener paso
 * de configuración de compartido."* There is no visibility, area, level or
 * recipient key here because a request that cannot express sharing cannot open
 * a sharing path by accident — the same reason the backend's
 * `CreatePersonalProjectRequest` has exactly one field.
 *
 * The name is trimmed before it travels. The server bound is 1..200
 * (`api/schemas/personal_projects.py`), and a whitespace-only name would pass
 * a naive `min_length=1` check while naming nothing.
 *
 * THE HOOK'S `onSuccess` CARRIES ONLY `invalidateQueries` — NO NAVIGATION,
 * NO TOAST, NO CLOSING OF ANYTHING
 * -------------------------------------------------------------------------
 * A hook-level `onSuccess` belongs to the mutation observer, not to the
 * component that called `mutate()`, so it still runs after that component
 * unmounts. A `router.push` there navigates away from a screen the user
 * already left; this repo paid a CRITICAL for exactly that (25.5 min, 198k
 * tokens of correction). Component-scoped effects go in the PER-CALL
 * `onSuccess` — the second argument of `mutate()` — which dies with the
 * component. Same shape as `useDeleteConversation.ts`.
 *
 * Spec: personal-projects §crear-proyecto-nace-personal-y-esta-gateado-por-permiso.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { ApiRequestError } from "@/lib/api/client";
import { PERSONAL_PROJECTS_QUERY_KEY } from "@/lib/api/usePersonalProjects";
import type { PersonalProject } from "@/types/api";

export interface CreatePersonalProjectVariables {
  name: string;
}

/**
 * Mutation hook: `POST /personal-projects`.
 *
 * @returns TanStack Query mutation. `mutate({ name })`, resolving with the
 * created `PersonalProject`.
 * Throws: `ApiError` on any non-2xx — notably 403 when the caller is neither an
 * Admin nor holds `crear_proyectos` (the API half of the double gate,
 * `personal_projects.py::_can_create_personal_project`; the UI half is
 * `useCanCreatePersonalProject()` in `lib/auth/canCreatePersonalProject.ts`, the
 * same Admin-OR-permission predicate — `useCan("crear_proyectos")` alone is
 * `false` for an Admin).
 */
export function useCreatePersonalProject() {
  const queryClient = useQueryClient();

  return useMutation<
    PersonalProject,
    ApiRequestError,
    CreatePersonalProjectVariables
  >({
    mutationFn: ({ name }) =>
      apiClient<PersonalProject>("/personal-projects", {
        method: "POST",
        body: JSON.stringify({ name: name.trim() }),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: PERSONAL_PROJECTS_QUERY_KEY });
    },
  });
}
