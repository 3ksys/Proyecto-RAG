/**
 * useLevelConfig.ts — TanStack Query hook para
 * `GET /areas/{area_id}/levels/{level_number}` (PR6-B-FE, unidad B-FE.2/B-FE.3).
 *
 * La pantalla de configuración COMPLETA de un Nivel en un request: sus 5
 * permisos de plataforma, su acceso propio (P/R/C del área a la que
 * pertenece) y la tabla paginada/buscable de "acceso a otras áreas" (B-BE.5,
 * api-endpoints §get-configuracion-de-un-nivel).
 *
 * `search`/`page` viajan como query params, igual que el backend los declara
 * (`Query(default=None)` / `Query(default=1, ge=1)`). Cambiar cualquiera de
 * los dos MUST re-consultar: la tabla de "otras áreas" es lo único de esta
 * pantalla que pagina/busca (`areas-folders-levels`
 * §la-pantalla-de-acceso-a-otras-areas-escala-a-cien-areas).
 */

import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { GetLevelConfigResponse } from "@/types/api";

export interface UseLevelConfigOptions {
  search?: string;
  page?: number;
}

export function useLevelConfig(
  areaId: string,
  levelNumber: number,
  options?: UseLevelConfigOptions
) {
  const search = options?.search ?? "";
  const page = options?.page ?? 1;

  return useQuery<GetLevelConfigResponse, Error>({
    queryKey: ["levelConfig", areaId, levelNumber, search, page],
    queryFn: () => {
      const params = new URLSearchParams();
      if (search) params.set("search", search);
      params.set("page", String(page));
      return apiClient<GetLevelConfigResponse>(
        `/areas/${areaId}/levels/${levelNumber}?${params.toString()}`
      );
    },
    enabled: Boolean(areaId) && Number.isInteger(levelNumber) && levelNumber > 0,
  });
}
