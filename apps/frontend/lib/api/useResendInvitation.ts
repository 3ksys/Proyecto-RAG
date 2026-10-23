/**
 * useResendInvitation.ts — TanStack Query mutation hook para
 * `POST /users/{user_id}/invitation` (usuarios-invitacion-y-borrado, D5/D9).
 *
 * SIN cuerpo: el destinatario es el email de la fila, nunca uno que mande el
 * cliente. La respuesta 200 `{status, error}` vuelve al llamante por
 * `mutateAsync`, y el modal muestra el resultado inline. Los rechazos
 * (`invitations_disabled`, `user_not_pending`, `email_domain_not_allowed`,
 * `invitation_cooldown`, `invitation_daily_limit`) se relayan tal cual: el 429
 * se explica por su `code`, no por el header `Retry-After`, que `ApiError` no
 * expone.
 *
 * `onSuccess` A NIVEL HOOK: SÓLO INVALIDA `["users"]` (el estado de invitación
 * de la fila cambió) — mismo razonamiento que `useDeleteUser.ts`.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { ResendInvitationResponse } from "@/types/api";

export interface ResendInvitationVariables {
  userId: string;
}

export function useResendInvitation() {
  const queryClient = useQueryClient();

  return useMutation<ResendInvitationResponse, Error, ResendInvitationVariables>({
    mutationFn: ({ userId }) =>
      apiClient<ResendInvitationResponse>(`/users/${userId}/invitation`, { method: "POST" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["users"] });
    },
  });
}
