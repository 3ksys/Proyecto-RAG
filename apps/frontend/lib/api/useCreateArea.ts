/**
 * useCreateArea.ts — TanStack Query mutation hook for `POST /areas` (PR6-A-FE,
 * unidad A-FE.3, `NewAreaModal.tsx`).
 *
 * The ONLY module that calls `POST /areas`. Spec:
 * api-endpoints §post-areas-crea-area-con-tres-carpetas-y-tres-niveles.
 *
 * El cuerpo es únicamente `{name}` (UC-A1): el Área nace con sus 3 carpetas sin
 * vincular y sus 3 Niveles sin permisos configurados, en una sola transacción
 * del lado del servidor. Un nombre repetido responde 409 — el llamante
 * (`NewAreaModal.tsx`) traduce eso a una copia específica, mismo idioma que
 * `useCreateUser.ts`/`NewUserModal.tsx`.
 *
 * Invalidates `["areas"]` on success: la lista de Áreas (`useAreas`) y la
 * pantalla de Usuarios (que también consume `useAreas` para el catálogo
 * asignable) deben ver el Área nueva sin un refresco manual.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { CreateAreaRequest, CreateAreaResponse } from "@/types/api";

export function useCreateArea() {
  const queryClient = useQueryClient();

  return useMutation<CreateAreaResponse, Error, CreateAreaRequest>({
    mutationFn: (body) =>
      apiClient<CreateAreaResponse>("/areas", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["areas"] });
    },
  });
}
