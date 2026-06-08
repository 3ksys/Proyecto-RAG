/**
 * useCreateSource.ts — TanStack Query useMutation hook for creating sources.
 *
 * Design §3 (AD-B6-1): the ONLY module that calls POST /projects/{project_id}/sources.
 * Token is attached by lib/api/client.ts — this hook MUST NOT import lib/auth/ directly.
 * Architectural boundary: components MUST NOT import this file directly — they use the
 * hook via its React interface.
 *
 * Spec requirement: use-create-source-mutation-http (B6.4)
 */

import { useMutation } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { CreateSourceResponse, SourceConfig } from "@/types/api";

// ---------------------------------------------------------------------------
// Mutation variables — project_id goes in the URL path, NOT the body
// ---------------------------------------------------------------------------

export interface CreateSourceVariables {
  project_id: string;
  name: string;
  config: SourceConfig;
}

// ---------------------------------------------------------------------------
// useCreateSource — useMutation hook
// ---------------------------------------------------------------------------

/**
 * Mutation hook: POST /projects/{project_id}/sources
 *
 * Body sent: { name, config } — project_id is in the URL path.
 * Returns: CreateSourceResponse { source_id, job_id, status: "queued" }.
 * Throws: ApiError on non-2xx (422 RFC 7807 is re-thrown as-is).
 */
export function useCreateSource() {
  return useMutation<CreateSourceResponse, Error, CreateSourceVariables>({
    mutationFn: async ({ project_id, name, config }: CreateSourceVariables) => {
      return apiClient<CreateSourceResponse>(
        `/projects/${project_id}/sources`,
        {
          method: "POST",
          body: JSON.stringify({ name, config }),
        }
      );
    },
  });
}
