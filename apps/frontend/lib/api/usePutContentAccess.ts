/**
 * usePutContentAccess.ts — TanStack Query mutation hooks for the two
 * `PUT .../content-access/...` endpoints (PR6-B-BE.1/B-BE.2, PR6-B-FE consumer).
 *
 * TWO ENDPOINTS, TWO HOOKS — NOT ONE WITH A "SUBJECT" FLAG
 * ------------------------------------------------------------
 * `PUT /areas/{area_id}/levels/{level_number}/content-access/{target_area_id}/{sensitivity}`
 * (a Level subject) and `PUT /admin/content-access/{target_area_id}/{sensitivity}`
 * (the Admin subject, global to the role) are DIFFERENT URLs with a
 * DIFFERENT path shape — a Level needs `(area_id, level_number)` to identify
 * itself, Admin needs neither. Branching inside one hook would make the
 * caller pass a shape half of which is always irrelevant; two hooks keep
 * each call site honest about which subject it is writing.
 *
 * `granted: true` MUST create the row if absent (idempotent no-op if
 * present); `granted: false` MUST delete the row if present. The row is
 * NEVER written as `false` (`level-access-grants`
 * §MUST-NOT-materializarse-filas-en-false) — this hook only carries the
 * caller's already-correct intent, it does not decide it.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type {
  ContentAccessRequest,
  ContentAccessResponse,
  SensitivityAccessState,
} from "@/types/api";

/**
 * The backend resolves the last path segment with `_sensitivity_from_path`, which
 * accepts ONLY the matrix codes `P`, `R`, `C` and answers 422 to anything else.
 * The screens speak in `SensitivityAccessState` keys; the translation lives HERE,
 * once, so no caller can put a key in the URL. Typing the input as the key (not
 * `string`) makes the compiler reject any other value.
 */
const SENSITIVITY_PATH_CODE: Record<keyof SensitivityAccessState, "P" | "R" | "C"> = {
  publico_interno: "P",
  restringido: "R",
  confidencial: "C",
};

export interface PutLevelContentAccessInput {
  areaId: string;
  levelNumber: number;
  targetAreaId: string;
  sensitivity: keyof SensitivityAccessState;
  granted: boolean;
}

export function usePutLevelContentAccess() {
  const queryClient = useQueryClient();

  return useMutation<ContentAccessResponse, Error, PutLevelContentAccessInput>({
    mutationFn: ({ areaId, levelNumber, targetAreaId, sensitivity, granted }) => {
      const body: ContentAccessRequest = { granted };
      return apiClient<ContentAccessResponse>(
        `/areas/${areaId}/levels/${levelNumber}/content-access/${targetAreaId}/${SENSITIVITY_PATH_CODE[sensitivity]}`,
        { method: "PUT", body: JSON.stringify(body) }
      );
    },
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({
        queryKey: ["levelConfig", variables.areaId, variables.levelNumber],
      });
    },
  });
}

export interface PutAdminContentAccessInput {
  targetAreaId: string;
  sensitivity: keyof SensitivityAccessState;
  granted: boolean;
}

export function usePutAdminContentAccess() {
  const queryClient = useQueryClient();

  return useMutation<ContentAccessResponse, Error, PutAdminContentAccessInput>({
    mutationFn: ({ targetAreaId, sensitivity, granted }) => {
      const body: ContentAccessRequest = { granted };
      return apiClient<ContentAccessResponse>(
        `/admin/content-access/${targetAreaId}/${SENSITIVITY_PATH_CODE[sensitivity]}`,
        { method: "PUT", body: JSON.stringify(body) }
      );
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["adminPermissions"] });
    },
  });
}
