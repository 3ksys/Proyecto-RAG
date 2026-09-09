/**
 * useDeleteConversation.ts — TanStack Query useMutation hook for deleting a
 * conversation.
 *
 * The ONLY module that calls
 * DELETE /conversations/{conversationId}
 * (`api/routers/conversations.py`).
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
 * Mirrors useDeleteSource.ts's invalidate-on-success shape, with ONE deliberate
 * divergence, backed by the router's own docstring rather than by symmetry with
 * sources: `delete_conversation` states "Not idempotent BY DESIGN: a second DELETE
 * of an already-deleted conversation is 404, never a second 204. A future UI
 * exposing this MUST treat 404 as success." So a 404 here resolves the mutation
 * (same outcome as a real 204) instead of rejecting it — every caller gets that
 * behavior for free instead of re-deriving it from a raw status code.
 *
 * No custom timeout tier: unlike sources (DELETE_TIMEOUT_MS — fans out to
 * Postgres + OpenSearch + S3), this delete is a single Postgres transaction (three
 * statements: lock, delete children, delete parent — see the router's own
 * docstring), so the default tier (DEFAULT_TIMEOUT_MS) is not under-provisioned
 * for it. Raising it without a documented reason would just be a guess.
 *
 * 409 (either the lock-timeout or the turn-committed-mid-delete case — both map to
 * the same HTTP status; see the router) is retryable and leaves the list
 * untouched, mirroring useDeleteSource's D13: an errored row must stay visible so
 * a retry can target the same id. A client-side timeout's outcome is genuinely
 * unknown (the transaction may have committed despite the client never seeing the
 * response), so — also mirroring useDeleteSource's D5 — it invalidates as a
 * targeted refetch, never a retry, while still surfacing as an error so the
 * caller can render non-committal copy.
 *
 * Spec: F.25 conversation chevron/kebab menu — delete capability wiring.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient, ApiError, isTimeoutError } from "@/lib/api/client";
import type { ApiRequestError } from "@/lib/api/client";

// ---------------------------------------------------------------------------
// Mutation variables. The conversation id is the WHOLE address now: A3 retired
// the collection segment, so there is no second id to bind at the hook call.
// ---------------------------------------------------------------------------

export interface DeleteConversationVariables {
  conversationId: string;
}

// ---------------------------------------------------------------------------
// useDeleteConversation — useMutation hook
// ---------------------------------------------------------------------------

/**
 * Mutation hook: DELETE /conversations/{conversationId}.
 *
 * @returns TanStack Query mutation. `mutate({ conversationId })`.
 * Resolves on 204, and ALSO on 404 (see file header — a repeat delete of an
 * already-gone conversation is treated as success).
 * Throws: ApiError on any other non-2xx — 409 (retryable: a lock timeout, or a
 * turn committed mid-delete), 500, 403, 401 — all relay through with their real
 * HTTP status; or ApiTimeoutError if the request does not settle in time.
 * Side effect: invalidates the complete `["conversations"]` prefix on success (including
 * the 404-as-success case) and on a timeout specifically. Any other error leaves
 * the list untouched.
 */
export function useDeleteConversation() {
  const queryClient = useQueryClient();

  return useMutation<void, ApiRequestError, DeleteConversationVariables>({
    mutationFn: async ({ conversationId }) => {
      try {
        await apiClient<void>(`/conversations/${conversationId}`, {
          method: "DELETE",
        });
      } catch (e) {
        if (e instanceof ApiError && e.status === 404) {
          return;
        }
        throw e;
      }
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["conversations"] });
    },
    onError: (error) => {
      if (isTimeoutError(error)) {
        queryClient.invalidateQueries({ queryKey: ["conversations"] });
      }
    },
  });
}
