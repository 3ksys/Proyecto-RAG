/**
 * useShareConversation.ts — TanStack Query mutation hook for
 * `POST /conversations/{conversationId}/share`
 * (identity-authz-and-areas, design.md D10, task 5.9).
 *
 * THE `projectId` PARAMETER IS GONE (conversation-endpoints Addendum 3), AND IT
 * IS NOT LEFT OPTIONAL. The route lost its collection segment because there was
 * no legal value for it: a titleholder whose authorized set is empty — §5.3's
 * Miembro, correctly provisioned and with an Area and a Level — has no project
 * to name, and `GET /collections` returns none. Removing the parameter turns every
 * stale call site into a compile error, which is the cheapest lever available
 * here; leaving it optional would let the arrangement that produced the defect
 * survive the fix.
 *
 * The ONLY module that calls this endpoint. `recipientUserId` is a `users.id`
 * — the SAME id `useUsersDirectory` returns — never an email or OIDC subject.
 * Response `{id}` is the newly created COPY's own conversation id, owned by
 * the recipient (D10: sharing is a snapshot, not shared access) — this hook
 * does not navigate anywhere with it; the caller decides what the success
 * copy says.
 *
 * A 403 means either that the caller lacks `compartir_conversaciones` or that
 * the recipient's Area and Level do not match the caller's EXACTLY
 * (`conversation-sharing-area-level`; PR5 replaced the old collection check,
 * and A4 retired the last mention of it). The body is deliberately generic —
 * `rbac-authorization` forbids naming the Area, the Level or the permission —
 * so the client cannot and MUST NOT try to distinguish the two. Relayed as
 * `ApiError` with `.status === 403`, same structural-cast idiom
 * `ConversationDeleteFlow.tsx` uses, so this module never needs importing by a
 * component directly.
 *
 * No query invalidation: the copy lands in the RECIPIENT's own conversation
 * list, never the sharer's — nothing in `["conversations"]`
 * (the sharer's own cache) changes as a result of this call.
 */

import { useMutation } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { ShareConversationRequest, ShareConversationResponse } from "@/types/api";

export interface ShareConversationVariables {
  conversationId: string;
  recipientUserId: string;
}

export function useShareConversation() {
  return useMutation<ShareConversationResponse, Error, ShareConversationVariables>({
    mutationFn: ({ conversationId, recipientUserId }) => {
      const body: ShareConversationRequest = { recipient_user_id: recipientUserId };
      return apiClient<ShareConversationResponse>(
        `/conversations/${conversationId}/share`,
        { method: "POST", body: JSON.stringify(body) }
      );
    },
  });
}
