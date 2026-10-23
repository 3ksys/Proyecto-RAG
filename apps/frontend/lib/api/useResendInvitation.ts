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
 * Acotado por `USER_INVITATION_TIMEOUT_MS`, no por el tier por defecto: el
 * servidor puede esperar a SES después del reclamo (review RESILIENCE-001).
 * Ante un corte por tiempo también invalida `["users"]`: el mail pudo salir.
 *
 * `onSuccess` A NIVEL HOOK: SÓLO INVALIDA `["users"]` (el estado de invitación
 * de la fila cambió) — mismo razonamiento que `useDeleteUser.ts`.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient, isTimeoutError, USER_INVITATION_TIMEOUT_MS } from "@/lib/api/client";
import type { ResendInvitationResponse } from "@/types/api";

export interface ResendInvitationVariables {
  userId: string;
}

export function useResendInvitation() {
  const queryClient = useQueryClient();

  return useMutation<ResendInvitationResponse, Error, ResendInvitationVariables>({
    mutationFn: ({ userId }) =>
      apiClient<ResendInvitationResponse>(
        `/users/${userId}/invitation`,
        { method: "POST" },
        USER_INVITATION_TIMEOUT_MS
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["users"] });
    },
    // Un corte por tiempo NO dice que el mail no salió: se refresca el estado de
    // invitación de la fila. Un rechazo (429, 409, 422) no escribió nada.
    onError: (error) => {
      if (isTimeoutError(error)) {
        queryClient.invalidateQueries({ queryKey: ["users"] });
      }
    },
  });
}
