/**
 * useAreaDetail.ts — TanStack Query hook para `GET /areas/{area_id}`
 * (PR6-A-FE, unidad A-FE.7/A-FE.8).
 *
 * El detalle por carpeta que `useAreas()`/`GET /areas` MUST NOT llevar
 * (api-endpoints §get-areas-catalogo-asignable-con-niveles-y-subareas): por
 * cada una de las 3 carpetas fijas, su `sensitivity`, su `drive_link`
 * (`string | null`, NUNCA opcional) y el booleano `linked` derivado.
 *
 * ÚNICO CONSUMIDOR: `AreaDetail.tsx`. Antes de que este endpoint existiera
 * (A-FE.7), `AreaDetail.tsx` derivaba nombre y sub-áreas de `useAreas()` y
 * renderizaba las 3 tarjetas con `linked={false}` fijo — un placeholder
 * honesto documentado extensamente, ahora reemplazado por la lectura real.
 *
 * `enabled: Boolean(areaId)` — evita un request con un id vacío durante el
 * primer render de una ruta dinámica.
 */

import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { AreaDetailResponse } from "@/types/api";

export function useAreaDetail(areaId: string) {
  return useQuery<AreaDetailResponse, Error>({
    queryKey: ["areaDetail", areaId],
    queryFn: () => apiClient<AreaDetailResponse>(`/areas/${areaId}`),
    enabled: Boolean(areaId),
  });
}
