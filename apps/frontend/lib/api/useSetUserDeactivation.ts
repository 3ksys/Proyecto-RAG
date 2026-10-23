/**
 * useSetUserDeactivation.ts — TanStack Query mutation hook para
 * `PUT /users/{user_id}/deactivation` (usuarios-invitacion-y-borrado, D5/D9).
 *
 * Desactivar (`deactivated: true`) y reactivar (`false`) son la MISMA ruta. El
 * cuerpo es EXACTAMENTE `{ deactivated }` —booleano estricto, obligatorio,
 * `extra="forbid"`— y la respuesta 200 es la fila con la forma de `GET /users`.
 * Los errores (`self_action_forbidden`, `last_active_admin`, 403, 404) se
 * relayan tal cual; el modal elige la copia por `problem.code`.
 *
 * `onSuccess` A NIVEL HOOK: SÓLO INVALIDA `["users"]` — mismo razonamiento que
 * `useDeleteUser.ts`: sobrevive al desmontaje, así que no toca estado de
 * componente ni avisa nada.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { DeactivationRequest, UserManagementRow } from "@/types/api";

export interface SetUserDeactivationVariables {
  userId: string;
  /** `true` desactiva; `false` reactiva. */
  deactivated: boolean;
}

export function useSetUserDeactivation() {
  const queryClient = useQueryClient();

  return useMutation<UserManagementRow, Error, SetUserDeactivationVariables>({
    mutationFn: ({ userId, deactivated }) => {
      const body: DeactivationRequest = { deactivated };
      return apiClient<UserManagementRow>(`/users/${userId}/deactivation`, {
        method: "PUT",
        body: JSON.stringify(body),
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["users"] });
    },
  });
}
