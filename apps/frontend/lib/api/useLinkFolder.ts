/**
 * useLinkFolder.ts — TanStack Query mutation hook for
 * `PUT /areas/{area_id}/folders/{sensitivity}/link` (PR6-A-FE, unidades
 * A-FE.5/A-FE.6, `LinkFolderModal.tsx` y `EditFolderModal.tsx`).
 *
 * The ONLY module that calls this endpoint. Spec:
 * api-endpoints §put-carpetas-vincula-o-cambia-el-link-de-drive.
 *
 * UN SOLO ENDPOINT PARA VINCULAR Y PARA CAMBIAR EL LINK
 * -------------------------------------------------------
 * El backend (`areas.py::put_folder_link`) no distingue "vincular por primera
 * vez" de "cambiar un link ya vinculado" — es el MISMO `PUT`, sin chequeo de
 * estado previo (UC-A2). `LinkFolderModal` y `EditFolderModal` son dos
 * SUPERFICIES de Figma distintas para el mismo verbo, así que comparten este
 * único hook en vez de duplicar la llamada.
 *
 * `sensitivity` viaja en la URL como el código de matriz (`P`/`R`/`C`), igual
 * que `SENSITIVITY_BY_MATRIX_CODE` del backend espera — un valor fuera de ese
 * conjunto es 422, no una validación que este hook deba anticipar.
 *
 * Invalidates `["areas"]` on success: aunque `GET /areas` MUST NOT llevar el
 * link en sí (ver `Area.folders_linked_count` en `types/api.ts`), SÍ lleva el
 * conteo agregado que esta mutación cambia.
 *
 * También invalida `["areaDetail", areaId]` (A-FE.7/A-FE.8): ese SÍ lleva el
 * link y el `linked` por carpeta, así que sin esta invalidación
 * `AreaDetail.tsx` seguiría mostrando el estado anterior después de vincular
 * o cambiar un link.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { PutFolderLinkRequest, PutFolderLinkResponse } from "@/types/api";

export interface LinkFolderInput {
  areaId: string;
  sensitivity: string;
  driveLink: string;
}

export function useLinkFolder() {
  const queryClient = useQueryClient();

  return useMutation<PutFolderLinkResponse, Error, LinkFolderInput>({
    mutationFn: ({ areaId, sensitivity, driveLink }) => {
      const body: PutFolderLinkRequest = { drive_link: driveLink };
      return apiClient<PutFolderLinkResponse>(
        `/areas/${areaId}/folders/${sensitivity}/link`,
        { method: "PUT", body: JSON.stringify(body) }
      );
    },
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: ["areas"] });
      queryClient.invalidateQueries({ queryKey: ["areaDetail", variables.areaId] });
    },
  });
}
