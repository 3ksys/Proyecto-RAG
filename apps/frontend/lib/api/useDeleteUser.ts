/**
 * useDeleteUser.ts — TanStack Query mutation hook para `DELETE /users/{user_id}`
 * (usuarios-invitacion-y-borrado, D5/D9).
 *
 * Borra un usuario `pending` (204). Un `active`/`inactive` responde 409
 * `user_not_pending`, uno mismo 422 `self_action_forbidden` y una fila
 * referenciada 409 `user_referenced`: los errores se relayan tal cual y el modal
 * elige la copia por `problem.code` (`lib/users/userActionErrors.ts`).
 *
 * `onSuccess` A NIVEL HOOK: SÓLO INVALIDA `["users"]`
 * -----------------------------------------------------
 * El `onSuccess` de la definición corre en el `MutationCache` y sobrevive al
 * desmontaje del modal que lanzó la mutación. Por eso no lleva estado de
 * componente ni avisos: refrescar la lista es seguro sin componente, y lo que el
 * modal muestra lo decide el modal con la promesa de `mutateAsync`, atada a su
 * intento (`frontend-app-shell §el-modal-de-usuario-ofrece-invitacion-y-acceso-segun-el-estado`).
 * Invalidar `["users"]` refetchea la LISTA: nada pide el id borrado.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

export interface DeleteUserVariables {
  userId: string;
}

export function useDeleteUser() {
  const queryClient = useQueryClient();

  return useMutation<void, Error, DeleteUserVariables>({
    mutationFn: ({ userId }) => apiClient<void>(`/users/${userId}`, { method: "DELETE" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["users"] });
    },
  });
}
