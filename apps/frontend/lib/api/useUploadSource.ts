/**
 * useUploadSource.ts — TanStack Query useMutation hook for uploading a
 * document file as a manual source.
 *
 * Design §Interfaces (web-source-upload-and-delete, D4/D7/D10): the ONLY
 * module that calls POST /collections/{collection_id}/sources/upload. Builds a
 * FormData body with exactly the 3 parts the backend expects (name,
 * content_type, file) — NEVER sets a Content-Type header itself; client.ts's
 * isFormData branch (Phase 13) lets the browser generate the multipart
 * boundary.
 *
 * Bound by UPLOAD_TIMEOUT_MS (design.md D1/D2, sources-debt-paydown) — a
 * 25 MiB multipart upload must not share a bound with GET /collections; the
 * 180s figure assumes a ~1.16 Mbps minimum sustained uplink for the cap.
 * On a timeout the outcome is UNKNOWN (the file, source row and ingestion
 * job may already exist server-side, D5) — CreateSourceForm surfaces
 * non-committal copy, never a claim the upload did not happen (review
 * correction, SEV-UPLOAD-TIMEOUT-COMMITTAL). `onError` mirrors
 * useDeleteSource's equivalent guard: on an `ApiTimeoutError` specifically,
 * it invalidates `["sources", collection_id]` as a targeted refetch — never a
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
 * source-duplicate-detection (design.md D2/D7, task 6.1): an optional 4th
 * FormData part, `overwrite_source_id`, carries the confirmed target's id
 * when the caller (CreateSourceForm) resubmits after the user picked
 * "Sobrescribir" in DuplicateNameDialog. Appended ONLY when present — its
 * ABSENCE, not an empty string, is what tells the router "this is a normal
 * create/suffix resubmit" (the router reads it with `form.get(...)`, never
 * `Form(...)`, design.md D7/SEV-001). On success this hook invalidates
 * `["sources", collection_id]` (mirrors useDeleteSource's own success
 * invalidation) — an overwrite reuses the existing source_id and triggers
 * re-ingestion, so the cached list must reflect the new state either way.
 *
 * Spec requirement: use-upload-source-mutation-multipart,
 * upload-timeout-surfaces-distinct-non-committal-copy
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient, UPLOAD_TIMEOUT_MS, isTimeoutError } from "@/lib/api/client";
import type { ApiRequestError } from "@/lib/api/client";
import type { CreateSourceResponse } from "@/types/api";

// ---------------------------------------------------------------------------
// Mutation variables — collection_id goes in the URL path, NOT the FormData body
// ---------------------------------------------------------------------------

export interface UploadSourceVariables {
  collection_id: string;
  name: string;
  content_type: string;
  file: File;
  /**
   * The existing source's id to overwrite (source-duplicate-detection,
   * design.md D7) — set ONLY when the user confirmed "Sobrescribir" on
   * DuplicateNameDialog. Omit entirely for a normal create or a suffix
   * resubmit; do not pass an empty string.
   */
  overwrite_source_id?: string;
}

// ---------------------------------------------------------------------------
// useUploadSource — useMutation hook
// ---------------------------------------------------------------------------

/**
 * Mutation hook: POST /collections/{collection_id}/sources/upload (multipart/form-data).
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
    mutationFn: async ({ collection_id, name, content_type, file, overwrite_source_id }) => {
      const body = new FormData();
      body.append("name", name);
      body.append("content_type", content_type);
      body.append("file", file);
      if (overwrite_source_id) {
        body.append("overwrite_source_id", overwrite_source_id);
      }

      return apiClient<CreateSourceResponse>(
        `/collections/${collection_id}/sources/upload`,
        {
          method: "POST",
          body,
        },
        UPLOAD_TIMEOUT_MS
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
