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
 * Bound by UPLOAD_TIMEOUT_MS (design.md D1/D2, sources-debt-paydown) — a
 * 25 MiB multipart upload must not share a bound with GET /projects; the
 * 180s figure assumes a ~1.16 Mbps minimum sustained uplink for the cap.
 * On a timeout the outcome is UNKNOWN (the file, source row and ingestion
 * job may already exist server-side, D5) — CreateSourceForm surfaces
 * non-committal copy, never a claim the upload did not happen (review
 * correction, SEV-UPLOAD-TIMEOUT-COMMITTAL). `onError` mirrors
 * useDeleteSource's equivalent guard: on an `ApiTimeoutError` specifically,
 * it invalidates `["sources", project_id]` as a targeted refetch — never a
 * retry, no second upload is ever issued — so a source that may already
 * exist server-side becomes visible instead of silently missing from the
 * list. A confirmed `ApiError` (413/415/422/...) does NOT invalidate: the
 * outcome there is CONFIRMED, not unknown, so there is nothing to refetch.
 *
 * Token is attached by lib/api/client.ts — this hook MUST NOT import
 * lib/auth/ directly. Architectural boundary: components MUST NOT import
 * this file's sibling client.ts directly — they use this hook via its React
 * interface.
 *
 * Spec requirement: use-upload-source-mutation-multipart,
 * upload-timeout-surfaces-distinct-non-committal-copy
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient, UPLOAD_TIMEOUT_MS, isTimeoutError } from "@/lib/api/client";
import type { ApiRequestError } from "@/lib/api/client";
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
 * message); or ApiTimeoutError if the request does not settle within
 * UPLOAD_TIMEOUT_MS.
 */
export function useUploadSource() {
  const queryClient = useQueryClient();

  return useMutation<CreateSourceResponse, ApiRequestError, UploadSourceVariables>({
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
        },
        UPLOAD_TIMEOUT_MS
      );
    },
    onError: (error, { project_id }) => {
      if (isTimeoutError(error)) {
        queryClient.invalidateQueries({ queryKey: ["sources", project_id] });
      }
    },
  });
}
