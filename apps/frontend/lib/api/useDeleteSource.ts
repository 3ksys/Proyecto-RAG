/**
 * useDeleteSource.ts — TanStack Query useMutation hook for deleting a source.
 *
 * Design §Interfaces (web-source-upload-and-delete, D6/D8/D9/D13, CF-2): the
 * ONLY module that calls DELETE /collections/{collection_id}/sources/{source_id}.
 * Requires Action.DELETE on the backend (org_admin + project_manager) — the
 * frontend tier gate itself lives in the SourcesPanel organism via
 * useIsAdminSubject(), NOT in this hook.
 *
 * Invalidates ["sources", collection_id] on success, and ALSO on an
 * `ApiTimeoutError` specifically (see the bound-by-DELETE_TIMEOUT_MS
 * paragraph below — R2-002 review correction: this is no longer "success
 * only", that claim went stale the moment the timeout invalidation was
 * added). Any OTHER error (a confirmed ApiError — 409, 500, ...) leaves the
 * list deliberately untouched (design.md D13): a purge failure or a 409
 * lock-timeout (CF-2) must keep the row visible so a retry can target the
 * same id. The thrown error is the real ApiError (status intact) — callers
 * (e.g. DeleteConfirmDialog, work unit 5) distinguish a 409 (retryable —
 * concurrent ingest holds the row lock) from any other failure by reading
 * `error.status`, never a flattened generic message.
 *
 * Bound by DELETE_TIMEOUT_MS (design.md D1, sources-debt-paydown) — the
 * delete fans out to Postgres, OpenSearch and S3, so it needs more room than
 * the default tier. On an ApiTimeoutError specifically (D5), the outcome is
 * genuinely UNKNOWN — the transaction may already have committed — so
 * `onError` invalidates the list as a targeted refetch, never as a retry:
 * no second DELETE is ever issued automatically (U2). A real ApiError
 * (e.g. a 409 lock-timeout or a 500 purge failure) does NOT invalidate,
 * preserving D13's existing guarantee that an errored row stays visible.
 *
 * Token is attached by lib/api/client.ts — this hook MUST NOT import
 * lib/auth/ directly. Architectural boundary: components MUST NOT import
 * lib/api/client.ts directly — they use this hook via its React interface.
 *
 * Spec requirement: delete-affordance-gated-by-delete-tier,
 * delete-source-action-delete-tier, delete-timeout-bounded-dialog-and-no-auto-retry
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient, DELETE_TIMEOUT_MS, isTimeoutError } from "@/lib/api/client";
import type { ApiRequestError } from "@/lib/api/client";

// ---------------------------------------------------------------------------
// Mutation variables — both ids go in the URL path, there is no body
// ---------------------------------------------------------------------------

export interface DeleteSourceVariables {
  collection_id: string;
  source_id: string;
}

// ---------------------------------------------------------------------------
// useDeleteSource — useMutation hook
// ---------------------------------------------------------------------------

/**
 * Mutation hook: DELETE /collections/{collection_id}/sources/{source_id}.
 *
 * Returns: void (204 No Content on success; also 204 on a repeat/idempotent
 * delete — see design.md D6).
 * Throws: ApiError on non-2xx — 404 (unknown/malformed id), 409 (a
 * concurrent ingest holds the row lock, retryable), 500 (purge failure),
 * 403, 401 — all relay through with their real HTTP status; or
 * ApiTimeoutError if the request does not settle within DELETE_TIMEOUT_MS.
 * Side effect: invalidates the `["sources", collection_id]` query on success,
 * AND on a timeout specifically (D5 — a refetch tells the truth either way,
 * this is not a retry). Any other error leaves the list untouched.
 */
export function useDeleteSource() {
  const queryClient = useQueryClient();

  return useMutation<void, ApiRequestError, DeleteSourceVariables>({
    mutationFn: async ({ collection_id, source_id }) => {
      await apiClient<void>(
        `/collections/${collection_id}/sources/${source_id}`,
        { method: "DELETE" },
        DELETE_TIMEOUT_MS
      );
    },
    onSuccess: (_data, { collection_id }) => {
      queryClient.invalidateQueries({ queryKey: ["sources", collection_id] });
    },
    onError: (error, { collection_id }) => {
      if (isTimeoutError(error)) {
        queryClient.invalidateQueries({ queryKey: ["sources", collection_id] });
      }
    },
  });
}
