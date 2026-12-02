/**
 * useRenameUser.ts — TanStack Query mutation hook para
 * `PUT /users/{user_id}/display-name` (edit-user-display-name, OpenProject #55744).
 *
 * El cuerpo es EXACTAMENTE `{ display_name }` (`extra="forbid"`); el servidor
 * recorta los extremos antes de medir y responde la fila con la forma de
 * `GET /users`. Los errores (403, 404, 422 — ninguno con `code`) se relayan tal
 * cual; `UsersPage.handleRenameUser` los mapea por status.
 *
 * `onSuccess` A NIVEL HOOK, NUNCA POR LLAMADA
 * ---------------------------------------------
 * frontend-app-shell §el-modal-de-usuario-edita-el-nombre-con-su-propio-guardado.
 * Corre en el `MutationCache` y sobrevive al desmontaje del modal; un
 * `mutate(v, { onSuccess })` por llamada no, y TanStack lo descarta con el
 * siguiente `mutate`. Por eso lleva SOLO efectos que deben sobrevivir, y
 * ninguno de componente ni de aviso:
 *
 * 1. invalidar `["users"]` (la lista y el directorio);
 * 2. si el renombrado es quien está usando la aplicación, escribir el
 *    `display_name` de la RESPUESTA como nombre de la sesión
 *    (`authStore.setSessionName`), para que el topbar y el saludo lo muestren.
 *    Sin una segunda petición —no se relee `GET /me`—, así que no hay un modo
 *    de falla nuevo: si el `PUT` falla, la sesión no cambia. El efecto es de la
 *    SESIÓN, que pertenece a la aplicación y no al modal: que ocurra con el
 *    modal ya desmontado es lo correcto.
 *
 * "Uno mismo" se decide con `claims.sub`, leído del store al RESOLVER (no
 * capturado al lanzar), igual que `useSetAdminRole.ts`: si la sesión cambió de
 * dueño mientras el `PUT` estaba en vuelo, el nombre no se escribe sobre ella.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { authStore } from "@/stores/authStore";
import type { RenameUserRequest, UserManagementRow } from "@/types/api";

export interface RenameUserVariables {
  userId: string;
  /** El nombre pedido. El servidor lo recorta; la sesión toma el de la respuesta. */
  displayName: string;
}

export function useRenameUser() {
  const queryClient = useQueryClient();

  return useMutation<UserManagementRow, Error, RenameUserVariables>({
    mutationFn: ({ userId, displayName }) => {
      const body: RenameUserRequest = { display_name: displayName };
      return apiClient<UserManagementRow>(`/users/${userId}/display-name`, {
        method: "PUT",
        body: JSON.stringify(body),
      });
    },
    onSuccess: (row, { userId }) => {
      queryClient.invalidateQueries({ queryKey: ["users"] });
      const session = authStore.getState();
      if (userId === session.claims?.sub) {
        session.setSessionName(row.display_name);
      }
    },
  });
}
