/**
 * useDeleteArea.ts — `DELETE /areas/{areaId}` (areas-eliminar-y-ordenar, unidad F2).
 *
 * Misma forma que `useDeletePersonalProject.ts`.
 *
 * A 404 RESOLVES INSTEAD OF REJECTING
 * -------------------------------------
 * Un Área que ya no existe es el estado que se pidió. Todo otro status se
 * relaya con su código real; el 409 trae el motivo en `problem.code`
 * (`lib/areas/areaDeleteErrors.ts` lo convierte en texto).
 *
 * QUÉ SE INVALIDA, Y POR QUÉ EN ÉXITO EL DETALLE NO SE QUITA NI SE VUELVE A PEDIR
 * --------------------------------------------------------------------------------
 * `["areas"]` (la lista deja de mostrar el Área), `["collections"]` (sus tres
 * carpetas eran colecciones) y `["adminPermissions"]` (se borran los grants
 * del Admin sobre ella). El detalle `["areaDetail", areaId]` se marca obsoleto
 * con `refetchType: "none"`:
 *
 * - `removeQueries` le quitaría los datos a un observador MONTADO — el propio
 *   `AreaDetail` que disparó el borrado —, que pasaría a cargar, pediría de
 *   nuevo, recibiría 404 y mostraría "No encontramos esta área" antes de que
 *   la navegación lo desmonte.
 * - Un `invalidateQueries` con refetch activo produce el mismo parpadeo.
 *
 * Marcado obsoleto y sin refetch, el detalle no se vuelve a pedir mientras
 * se navega, y cualquier montaje futuro de esa clave lo pedirá de nuevo.
 *
 * EN TIEMPO AGOTADO, EN CAMBIO, EL DETALLE SÍ SE VUELVE A PEDIR
 * (`refetchType: "active"`). El resultado es desconocido, el diálogo sigue
 * abierto y no hay navegación que un 404 pueda adelantar: el texto promete
 * "Estamos actualizando su información" y el spec exige que se refresque.
 * Si el borrado ocurrió, el 404 del refetch lleva a `AreaDetail` a su rama
 * "No encontramos esta área. Puede que haya sido eliminada" — que es la
 * verdad, no un parpadeo. Si no ocurrió, el refetch conserva los datos
 * mientras corre (`isFetching`, nunca `isLoading`).
 *
 * La invalidación vive en el `onSuccess` DEL HOOK, que TanStack ejecuta aunque
 * el componente se haya desmontado: la lista igual tiene que dejar de mostrar
 * el Área. La NAVEGACIÓN no vive acá: va en el `onSuccess` por llamada de
 * `AreaDetail`, que TanStack descarta si el observador ya no está, para no
 * mover a quien ya navegó a otra pantalla.
 *
 * Spec: areas-folders-levels §el-detalle-de-area-permite-eliminarla-y-explica-el-rechazo.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { QueryClient } from "@tanstack/react-query";
import { apiClient, ApiError, DELETE_TIMEOUT_MS, isTimeoutError } from "@/lib/api/client";
import type { ApiRequestError } from "@/lib/api/client";

export interface DeleteAreaVariables {
  areaId: string;
}

function invalidateEverythingThisDeleteTouched(
  queryClient: QueryClient,
  areaId: string,
  detailRefetch: "none" | "active"
) {
  queryClient.invalidateQueries({ queryKey: ["areas"] });
  queryClient.invalidateQueries({ queryKey: ["collections"] });
  queryClient.invalidateQueries({ queryKey: ["adminPermissions"] });
  queryClient.invalidateQueries({ queryKey: ["areaDetail", areaId], refetchType: detailRefetch });
}

/**
 * Mutation hook: `DELETE /areas/{areaId}`.
 *
 * @returns TanStack Query mutation. `mutate({ areaId })`.
 * Resolves on 204 and ALSO on 404. Throws `ApiError` on any other non-2xx, or
 * `ApiTimeoutError` on a client-side timeout — whose outcome is UNKNOWN, so it
 * invalidates while still surfacing as an error.
 */
export function useDeleteArea() {
  const queryClient = useQueryClient();

  return useMutation<void, ApiRequestError, DeleteAreaVariables>({
    mutationFn: async ({ areaId }) => {
      try {
        await apiClient<void>(`/areas/${areaId}`, { method: "DELETE" }, DELETE_TIMEOUT_MS);
      } catch (e) {
        if (e instanceof ApiError && e.status === 404) {
          return;
        }
        throw e;
      }
    },
    onSuccess: (_data, { areaId }) => {
      invalidateEverythingThisDeleteTouched(queryClient, areaId, "none");
    },
    onError: (error, { areaId }) => {
      if (isTimeoutError(error)) {
        invalidateEverythingThisDeleteTouched(queryClient, areaId, "active");
      }
    },
  });
}
