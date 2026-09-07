/**
 * useCreateSubarea.ts — TanStack Query mutation hook for
 * `POST /areas/{area_id}/subareas` (PR6-A-FE, unidad A-FE.4, `NewSubareaModal.tsx`).
 *
 * The ONLY module that calls `POST /areas/{area_id}/subareas`. Spec:
 * api-endpoints §subareas-crud-sin-impacto-de-acceso.
 *
 * `areaId` viaja en la URL, no en el cuerpo (`{name}` únicamente, UC-A3): una
 * Sub-área no tiene impacto de acceso, así que crearla no toca ningún grant.
 *
 * Invalidates `["areas"]` on success — misma razón que `useCreateArea.ts`: la
 * lista de subáreas del Área viaja anidada dentro de `GET /areas`.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { CreateSubareaRequest, SubareaWriteResponse } from "@/types/api";

export interface CreateSubareaInput {
  areaId: string;
  name: string;
}

export function useCreateSubarea() {
  const queryClient = useQueryClient();

  return useMutation<SubareaWriteResponse, Error, CreateSubareaInput>({
    mutationFn: ({ areaId, name }) => {
      const body: CreateSubareaRequest = { name };
      return apiClient<SubareaWriteResponse>(`/areas/${areaId}/subareas`, {
        method: "POST",
        body: JSON.stringify(body),
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["areas"] });
    },
  });
}
