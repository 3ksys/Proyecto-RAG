/**
 * useAdminPermissions.ts — TanStack Query hooks for `GET`/`PUT /admin/permissions`
 * (PR6-B-BE.4/B-BE.6, `RoleAdminDetail`, UC-R2b).
 *
 * `GET /admin/permissions` is DELIBERATELY NOT gated by `configurar_roles_y_permisos`
 * on the backend (api-endpoints §get-permisos-de-administracion): an Admin who
 * unchecked every other admin permission still has a way back to re-enable
 * one. That is a backend authorization decision, not something this hook
 * re-implements — it only reads/writes the shape.
 *
 * `usePutAdminPermissions` sends exactly the 5 destildable keys
 * (`AdminPermissionsRequest`) — `configurar_roles_y_permisos` (the minimum,
 * D5) has NO field on the request type, so it is structurally impossible to
 * name it here, matching the backend's own `extra="forbid"` guard.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { AdminPermissionsRequest, AdminPermissionsResponse } from "@/types/api";

export function useAdminPermissions() {
  return useQuery<AdminPermissionsResponse, Error>({
    queryKey: ["adminPermissions"],
    queryFn: () => apiClient<AdminPermissionsResponse>("/admin/permissions"),
  });
}

export function usePutAdminPermissions() {
  const queryClient = useQueryClient();

  return useMutation<AdminPermissionsResponse, Error, AdminPermissionsRequest>({
    mutationFn: (body) =>
      apiClient<AdminPermissionsResponse>("/admin/permissions", {
        method: "PUT",
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["adminPermissions"] });
    },
  });
}
