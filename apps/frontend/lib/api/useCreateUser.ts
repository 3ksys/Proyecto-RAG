/**
 * useCreateUser.ts — TanStack Query mutation hook for `POST /users`
 * (identity-authz-and-areas, design.md §7 S3/S3b, task 5.9).
 *
 * The ONLY module that calls `POST /users`.
 *
 * PR3b: el cuerpo NO es `{email, role}` — es nombre, apellido, email y la
 * disyunción Administrador / Área+Nivel (+Sub-área opcional). `display_name`
 * sigue derivándose en el servidor, ahora de nombre + apellido; sigue sin haber
 * ningún campo de `active` (el usuario nace `pending` y se activa en su primer
 * login).
 *
 * El cuerpo se serializa TAL CUAL, sin limpiar ni completar nada. Los `null` de
 * Área/Sub-área/Nivel son SIGNIFICATIVOS —"sin sujeto"— y con `is_admin: true`
 * la diferencia es un 422: el servidor RECHAZA un administrador que trae
 * Área/Nivel, no los ignora. Un hook que "normalizara" el cuerpo mandaría algo
 * distinto de lo que el llamante armó.
 *
 * Invalidates `["users"]` on success, mirroring `useRenameConversation`'s
 * invalidate-on-success shape (`lib/api/useRenameConversation.ts`).
 *
 * Bounded by `USER_INVITATION_TIMEOUT_MS`, not the default tier: the server may
 * wait on SES after committing (review RESILIENCE-001). On a timeout it ALSO
 * invalidates `["users"]` — the creation may have happened — and the page shows
 * a copy that never invites a blind retry (`userActionTimeoutCopy`).
 *
 * 409 (a user with this email already exists) relays through as `ApiError`
 * with `.status === 409` — the caller (`NewUserModal.tsx`) renders tailored
 * copy for it, same idiom as `ConversationDeleteFlow.tsx`'s structural
 * `.status` read without importing `lib/api/client.ts`.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient, isTimeoutError, USER_INVITATION_TIMEOUT_MS } from "@/lib/api/client";
import type { CreateUserRequest, CreateUserResponse } from "@/types/api";

export function useCreateUser() {
  const queryClient = useQueryClient();

  return useMutation<CreateUserResponse, Error, CreateUserRequest>({
    mutationFn: (body) =>
      apiClient<CreateUserResponse>(
        "/users",
        { method: "POST", body: JSON.stringify(body) },
        USER_INVITATION_TIMEOUT_MS
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["users"] });
    },
    // Un corte por tiempo NO dice que el usuario no se creó: se refresca la lista
    // para que el administrador lo vea antes de reintentar. Un rechazo del
    // servidor sí dice que no se escribió nada, y no invalida.
    onError: (error) => {
      if (isTimeoutError(error)) {
        queryClient.invalidateQueries({ queryKey: ["users"] });
      }
    },
  });
}
