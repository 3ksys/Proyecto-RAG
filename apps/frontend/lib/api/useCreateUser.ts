/**
 * useCreateUser.ts — TanStack Query mutation hook for `POST /users`
 * (identity-authz-and-areas, design.md §7 S3/S3b, task 5.9).
 *
 * The ONLY module that calls `POST /users`. Body is EXACTLY
 * `{email, role}` (`CreateUserRequest`, `types/api.ts`) — no `display_name`
 * (the handler derives it from the email's local part), no `active` (a
 * created user is always `status: "pending"`, never active at creation).
 *
 * Invalidates `["users"]` on success, mirroring `useRenameConversation`'s
 * invalidate-on-success shape (`lib/api/useRenameConversation.ts`).
 *
 * 409 (a user with this email already exists) relays through as `ApiError`
 * with `.status === 409` — the caller (`NewUserModal.tsx`) renders tailored
 * copy for it, same idiom as `ConversationDeleteFlow.tsx`'s structural
 * `.status` read without importing `lib/api/client.ts`.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { CreateUserRequest, CreateUserResponse } from "@/types/api";

export function useCreateUser() {
  const queryClient = useQueryClient();

  return useMutation<CreateUserResponse, Error, CreateUserRequest>({
    mutationFn: (body) =>
      apiClient<CreateUserResponse>("/users", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["users"] });
    },
  });
}
