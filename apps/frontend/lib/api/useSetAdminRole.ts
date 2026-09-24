/**
 * useSetAdminRole.ts — TanStack Query mutation hook para `PUT /users/{user_id}/admin`.
 *
 * Cambia el tipo de sujeto de una fila que ya existe: promover a Admin
 * (`isAdmin: true`) o quitar el rol (`isAdmin: false`). El cuerpo es
 * EXACTAMENTE `{ is_admin }` —obligatorio, sin default, `extra="forbid"`— y el
 * id viaja en la ruta (`api-endpoints §put-users-admin-cambia-el-tipo-de-sujeto`).
 * Los errores (403, 404, 409 del último Admin activo, 422) se relayan tal cual;
 * `UsersPage.handleSetAdminRole` los mapea por status.
 *
 * `onSuccess` A NIVEL HOOK, NUNCA POR LLAMADA (design D3)
 * ----------------------------------------------------------
 * Todo cambio de tipo sube el piso de revocación del afectado. Si quien se
 * quita el rol es quien está usando la aplicación, su `PUT` responde 200 y su
 * siguiente request sería 401; no se confía en que haya una siguiente, así que
 * la sesión se limpia acá (`frontend-auth §el-gate-de-acceso-del-frontend-define-acceso-por-tipo-de-sujeto`).
 *
 * Ese efecto es de la SESIÓN, no del componente: tiene que ocurrir aunque el
 * modal que lanzó la mutación ya se haya desmontado. El `onSuccess` de la
 * definición de la mutación corre en el `MutationCache` y sobrevive al
 * desmontaje; un `mutate(v, { onSuccess })` por llamada no, y además TanStack
 * lo descarta con el siguiente `mutate`. Por eso este `onSuccess` lleva SOLO
 * efectos que deben sobrevivir: refrescar `["users"]` y el `clear()`.
 *
 * "Uno mismo" se decide con `claims.sub`, leído del store al RESOLVER (no
 * capturado al lanzar): en modo sesión del backend `sub` es `users.id`. Un
 * no-op (`isAdmin: true` sobre uno mismo) o un error NO limpian nada.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { authStore } from "@/stores/authStore";
import type { SetAdminRoleRequest, UserManagementRow } from "@/types/api";

export interface SetAdminRoleVariables {
  userId: string;
  /** El tipo pedido: el OPUESTO al actual del usuario abierto. */
  isAdmin: boolean;
}

export function useSetAdminRole() {
  const queryClient = useQueryClient();

  return useMutation<UserManagementRow, Error, SetAdminRoleVariables>({
    mutationFn: ({ userId, isAdmin }) => {
      const body: SetAdminRoleRequest = { is_admin: isAdmin };
      return apiClient<UserManagementRow>(`/users/${userId}/admin`, {
        method: "PUT",
        body: JSON.stringify(body),
      });
    },
    onSuccess: (_row, { userId, isAdmin }) => {
      queryClient.invalidateQueries({ queryKey: ["users"] });
      const session = authStore.getState();
      if (!isAdmin && userId === session.claims?.sub) {
        session.clear();
      }
    },
  });
}
