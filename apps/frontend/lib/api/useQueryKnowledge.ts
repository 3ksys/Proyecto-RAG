/**
 * useQueryKnowledge.ts — TanStack Query mutation hook for POST /query.
 *
 * Architectural boundary: this is the ONLY place that calls apiClient for /query.
 * Components MUST NOT import apiClient directly — they use this hook.
 *
 * Design §3 (AD-B6-7): no streaming; /query responds complete; loading via isPending.
 * Bound by QUERY_TIMEOUT_MS (design.md D1, sources-debt-paydown) — 15x the
 * documented /query P95 SLA of 2000ms.
 * Spec: use-query-knowledge-mutation-solo-en-lib-api
 */

import { useMutation } from "@tanstack/react-query";
import { apiClient, QUERY_TIMEOUT_MS } from "@/lib/api/client";
import type { QueryResponse } from "@/types/api";

// ---------------------------------------------------------------------------
// Input type for the mutation (project_id + question; top_k is hardcoded)
// ---------------------------------------------------------------------------

export interface QueryInput {
  project_id: string;
  question: string;
  /**
   * Active conversation id, or `null` to create a new conversation
   * (figma-conversation-domain, slice b). `ChatPanel` sends `null` for the
   * first question of a panel session and the server-assigned
   * `conversation_id` from the previous response for every follow-up.
   */
  conversation_id: string | null;
}

// ---------------------------------------------------------------------------
// Hook
// ---------------------------------------------------------------------------

/**
 * useQueryKnowledge — TanStack Query useMutation wrapper for POST /query.
 *
 * Usage:
 *   const { mutate, isPending, data, error } = useQueryKnowledge();
 *   mutate({ project_id: 'proj-1', question: 'what is a chord?' });
 *
 * top_k is hardcoded to 10 per design §4 and spec (backend default = 10).
 * MUST NOT hardcode the URL base — apiClient prepends NEXT_PUBLIC_API_URL.
 */
interface UseQueryKnowledgeOptions {
  onSuccess?: (data: QueryResponse) => void;
}

export function useQueryKnowledge(options: UseQueryKnowledgeOptions = {}) {
  return useMutation<QueryResponse, Error, QueryInput>({
    mutationFn: async ({ project_id, question, conversation_id }) => {
      return apiClient<QueryResponse>(
        "/query",
        {
          method: "POST",
          body: JSON.stringify({
            project_id,
            question,
            top_k: 10,
            conversation_id,
          }),
        },
        QUERY_TIMEOUT_MS
      );
    },
    onSuccess: options.onSuccess,
  });
}
