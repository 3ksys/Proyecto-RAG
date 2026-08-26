/**
 * useShareConversation.ts — TanStack Query mutation hook for
 * `POST /projects/{projectId}/conversations/{conversationId}/share`
 * (identity-authz-and-areas, design.md D10, R11, task 5.9).
 *
 * The ONLY module that calls this endpoint. `recipientUserId` is a `users.id`
 * — the SAME id `useUsersDirectory` returns — never an email or OIDC subject.
 * Response `{id}` is the newly created COPY's own conversation id, owned by
 * the recipient (D10: sharing is a snapshot, not shared access) — this hook
 * does not navigate anywhere with it; the caller decides what the success
 * copy says.
 *
 * A 403 means the recipient does not have the collection in their effective
 * grant set (R11) — relayed as `ApiError` with `.status === 403`, same
 * structural-cast idiom `ConversationDeleteFlow.tsx` uses, so this module
 * never needs importing by a component directly.
 *
 * No query invalidation: the copy lands in the RECIPIENT's own conversation
 * list, never the sharer's — nothing in `["conversations", projectId]`
 * (the sharer's own cache) changes as a result of this call.
 */

import { useMutation } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { ShareConversationRequest, ShareConversationResponse } from "@/types/api";

export interface ShareConversationVariables {
  conversationId: string;
  recipientUserId: string;
}

export function useShareConversation(projectId: string) {
  return useMutation<ShareConversationResponse, Error, ShareConversationVariables>({
    mutationFn: ({ conversationId, recipientUserId }) => {
      const body: ShareConversationRequest = { recipient_user_id: recipientUserId };
      return apiClient<ShareConversationResponse>(
        `/projects/${projectId}/conversations/${conversationId}/share`,
        { method: "POST", body: JSON.stringify(body) }
      );
    },
  });
}
