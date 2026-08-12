/**
 * useUploadSource.ts — TanStack Query useMutation hook for uploading a
 * document file as a manual source.
 *
 * Design §Interfaces (web-source-upload-and-delete, D4/D7/D10): the ONLY
 * module that calls POST /projects/{project_id}/sources/upload. Builds a
 * FormData body with exactly the 3 parts the backend expects (name,
 * content_type, file) — NEVER sets a Content-Type header itself; client.ts's
 * isFormData branch (Phase 13) lets the browser generate the multipart
 * boundary.
 *
 * Token is attached by lib/api/client.ts — this hook MUST NOT import
 * lib/auth/ directly. Architectural boundary: components MUST NOT import
 * this file's sibling client.ts directly — they use this hook via its React
 * interface.
 *
 * Spec requirement: use-upload-source-mutation-multipart
 */

import { useMutation } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { ApiError } from "@/lib/api/client";
import type { CreateSourceResponse } from "@/types/api";

// ---------------------------------------------------------------------------
// Mutation variables — project_id goes in the URL path, NOT the FormData body
// ---------------------------------------------------------------------------

export interface UploadSourceVariables {
  project_id: string;
  name: string;
  content_type: string;
  file: File;
}

// ---------------------------------------------------------------------------
// useUploadSource — useMutation hook
// ---------------------------------------------------------------------------

/**
 * Mutation hook: POST /projects/{project_id}/sources/upload (multipart/form-data).
 *
 * FormData parts sent: name, content_type, file.
 * Returns: CreateSourceResponse { source_id, job_id, status: "queued" }.
 * Throws: ApiError on non-2xx — 413 (over the cap), 415 (unsupported
 * content_type), 422 (missing/invalid part), 403, 401 all relay through with
 * their real HTTP status on the thrown error (never flattened to a generic
 * message).
 */
export function useUploadSource() {
  return useMutation<CreateSourceResponse, ApiError, UploadSourceVariables>({
    mutationFn: async ({ project_id, name, content_type, file }) => {
      const body = new FormData();
      body.append("name", name);
      body.append("content_type", content_type);
      body.append("file", file);

      return apiClient<CreateSourceResponse>(
        `/projects/${project_id}/sources/upload`,
        {
          method: "POST",
          body,
        }
      );
    },
  });
}
