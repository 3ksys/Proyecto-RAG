/**
 * useDeleteSource.ts — TanStack Query useMutation hook for deleting a source.
 *
 * Design §Interfaces (web-source-upload-and-delete, D6/D8/D9/D13, CF-2): the
 * ONLY module that calls DELETE /projects/{project_id}/sources/{source_id}.
 * Requires Action.DELETE on the backend (org_admin + project_manager) — the
 * frontend tier gate itself lives in the SourcesPanel organism via
 * useCan("DELETE", projectId), NOT in this hook.
 *
 * Invalidates ["sources", projectId] on SUCCESS ONLY. On error the list is
 * deliberately left untouched (design.md D13): a purge failure or a 409
 * lock-timeout (CF-2) must keep the row visible so a retry can target the
 * same id. The thrown error is the real ApiError (status intact) — callers
 * (e.g. DeleteConfirmDialog, work unit 5) distinguish a 409 (retryable —
 * concurrent ingest holds the row lock) from any other failure by reading
 * `error.status`, never a flattened generic message.
 *
 * Token is attached by lib/api/client.ts — this hook MUST NOT import
 * lib/auth/ directly. Architectural boundary: components MUST NOT import
 * lib/api/client.ts directly — they use this hook via its React interface.
 *
 * Spec requirement: delete-affordance-gated-by-delete-tier,
 * delete-source-action-delete-tier
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { ApiError } from "@/lib/api/client";

// ---------------------------------------------------------------------------
// Mutation variables — both ids go in the URL path, there is no body
// ---------------------------------------------------------------------------

export interface DeleteSourceVariables {
  project_id: string;
  source_id: string;
}

// ---------------------------------------------------------------------------
// useDeleteSource — useMutation hook
// ---------------------------------------------------------------------------

/**
 * Mutation hook: DELETE /projects/{project_id}/sources/{source_id}.
 *
 * Returns: void (204 No Content on success; also 204 on a repeat/idempotent
 * delete — see design.md D6).
 * Throws: ApiError on non-2xx — 404 (unknown/malformed id), 409 (a
 * concurrent ingest holds the row lock, retryable), 500 (purge failure),
 * 403, 401 — all relay through with their real HTTP status.
 * Side effect: invalidates the `["sources", project_id]` query on success
 * only, never on error.
 */
export function useDeleteSource() {
  const queryClient = useQueryClient();

  return useMutation<void, ApiError, DeleteSourceVariables>({
    mutationFn: async ({ project_id, source_id }) => {
      await apiClient<void>(`/projects/${project_id}/sources/${source_id}`, {
        method: "DELETE",
      });
    },
    onSuccess: (_data, { project_id }) => {
      queryClient.invalidateQueries({ queryKey: ["sources", project_id] });
    },
  });
}
