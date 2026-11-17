/**
 * useRetrySource.ts — TanStack Query mutation for retrying a failed source.
 *
 * reintentar-fuentes-fallidas. The ONLY module that calls
 * `POST /collections/{collection_id}/sources/{source_id}/retry`. The backend
 * gates it with `require_admin_subject()`; the frontend gate (the Admin subject,
 * same as delete) lives in `SourcesPanel`, NOT here.
 *
 * Contract (spec `api-endpoints §post-retry`):
 *   202 `{ source_id, job_id, status: "queued" }` — flipped to `queued` and enqueued;
 *   404 — unknown/deleted/foreign source;
 *   409 — not `failed`, or its failure code is not retryable;
 *   503 — the enqueue failed and the source was restored to `failed`.
 * The thrown error is the real `ApiError` (status intact); callers read
 * `error.status` to pick the copy, never a flattened message.
 *
 * INVALIDATION IS HOOK-LEVEL `onSettled`, deliberately (spec
 * `reintento-desde-el-panel-refresca-por-invalidacion`). Options passed to
 * `useMutation` are MUTATION options: the mutation runs them itself, so they
 * survive the observer unmounting (the row leaves the view) and a second
 * `mutate` (another row retried before the first resolves). Per-call
 * `mutate(vars, { onSuccess })` callbacks are OBSERVER callbacks and are dropped
 * in both cases — do not move the invalidation there. It runs on error too
 * (`onSettled`, not `onSuccess`): after a 409 or 503 the real state of the row
 * is unknown to this client, and a refetch tells the truth either way.
 *
 * NO POLLING. The row's new status comes from the refetch the invalidation
 * triggers (`queued` renders «En cola»); nothing here watches `/jobs/{job_id}`
 * and nothing writes an optimistic status.
 *
 * PER-ROW PENDING comes from TanStack's mutation cache, not from this hook's
 * `isPending` (which only reflects the observer's LATEST mutation): see
 * `useRetryingSourceIds`.
 *
 * Token is attached by lib/api/client.ts. Components MUST NOT import
 * lib/api/client.ts directly — they use these hooks.
 */

import { useMutation, useMutationState, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { ApiRequestError } from "@/lib/api/client";
import type { CreateSourceResponse } from "@/types/api";

/** Shared by the mutation and by `useRetryingSourceIds`'s cache filter. */
export const RETRY_SOURCE_MUTATION_KEY = ["retry-source"] as const;

/** Both ids go in the URL path; there is no body. */
export interface RetrySourceVariables {
  collection_id: string;
  source_id: string;
}

/**
 * Mutation hook: `POST /collections/{collection_id}/sources/{source_id}/retry`.
 * Side effect: invalidates `["sources", collection_id]` when it SETTLES
 * (success or error), from the hook level.
 */
export function useRetrySource() {
  const queryClient = useQueryClient();

  return useMutation<CreateSourceResponse, ApiRequestError, RetrySourceVariables>({
    mutationKey: RETRY_SOURCE_MUTATION_KEY,
    mutationFn: ({ collection_id, source_id }) =>
      apiClient<CreateSourceResponse>(
        `/collections/${collection_id}/sources/${source_id}/retry`,
        { method: "POST" }
      ),
    onSettled: (_data, _error, { collection_id }) => {
      void queryClient.invalidateQueries({ queryKey: ["sources", collection_id] });
    },
  });
}

/**
 * The ids of the sources whose retry is in flight right now, read from the
 * mutation cache (every pending `["retry-source"]` mutation, whichever observer
 * started it). Two rows retried at once each show their own pending state.
 */
export function useRetryingSourceIds(): ReadonlySet<string> {
  const ids = useMutationState<string | undefined>({
    filters: { mutationKey: RETRY_SOURCE_MUTATION_KEY, status: "pending" },
    select: (mutation) =>
      (mutation.state.variables as RetrySourceVariables | undefined)?.source_id,
  });
  return new Set(ids.filter((id): id is string => typeof id === "string"));
}
