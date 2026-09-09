/**
 * useQueryKnowledge.ts — TanStack Query mutation hook for POST /query.
 *
 * Architectural boundary: this is the ONLY place that calls apiClient for /query.
 * Components MUST NOT import apiClient directly — they use this hook.
 *
 * Design §3 (AD-B6-7): no streaming; /query responds complete; loading via isPending.
 * Bound by QUERY_TIMEOUT_MS (design.md D1, sources-debt-paydown) — 15x the
 * documented /query P95 SLA of 2000ms.
 *
 * THE SCOPE IS DECLARED, AND IT IS A VALUE THE CALLER CHOOSES
 * ---------------------------------------------------------------------------
 * PR3c moved POST /query's axis from a scalar collection id to the authorized
 * SCOPE: the body is `scope_kind` ("area" | "general") plus `area_id` iff
 * `scope_kind === "area"`, and an ABSENT `scope_kind` RESOLVES TO GENERAL.
 *
 * This hook used to send `{project_id, ...}` and declare no scope. Pydantic
 * drops unknown keys, so every request kept returning 200 while resolving to
 * General — WIDER than the scope the user picked, with nothing saying so. Not a
 * leak (General is still bounded by the caller's own grants), but a silent
 * regression: an accidental General was indistinguishable from a correct one.
 *
 * UPDATED (areas-niveles-proyectos-mvp1, PR6-C): `scope_kind`/`area_id` are now
 * mutation INPUTS (`QueryInput`), not a hardcoded literal. The note that used
 * to live here said restoring the user's choice needed a not-yet-built "Área de
 * consulta" SELECTOR screen (PR6a) — that mechanism never shipped. PR6-C's home
 * cards (`HomeClient.tsx`) preselect the scope instead: each card's `href`
 * already carries `scope=general` or `scope=area&area_id=...`, and `chat/page.tsx`
 * reads those params and forwards them through `ChatPanel` into this hook. The
 * condition the old note was waiting on is satisfied by a different mechanism
 * than the one it named, so the note is updated rather than left claiming a
 * pending selector that no code path still needs. `scope_kind` still defaults
 * to `"general"` here when the caller omits it (e.g. bare `/chat`, which has no
 * scope in its URL) — same conservative default the backend itself documents.
 *
 * On success, invalidates ["conversations"] — the COMPLETE prefix, with no
 * second segment (conversation-mutations-invalidate-sidebar-list-query). Under
 * TanStack Query's default non-exact key matching that one call reaches
 * ["conversations", "me"], ["conversations", "me", "latest"] and any cached
 * ["conversations", "collection", ...].
 *
 * WHY NO NARROWER KEY IS EVEN EXPRESSIBLE
 * ---------------------------------------------------------------------------
 * `/query` creates the conversation WITHOUT a `collection_id`, Area mode and
 * General mode alike (`api/routers/query.py`). The mutation therefore has no
 * way to know which collection-filtered lists it affects: a key carrying
 * `collection_id` is not an optimization, it is an invalidation that
 * demonstrably does not cover the case that motivates it.
 *
 * PR3c also fixed what the refetch READS. Both listing hooks used to call
 * `GET /collections/{id}/conversations`, which filters on `collection_id`
 * (`collection_id = :cid` against NULL is never true), so a brand-new
 * conversation did not appear in the sidebar even after a full reload. They now
 * call the non-nested `GET /conversations` — the person's own history.
 *
 * The per-person listing that DOES see it (`GET /conversations`) exists in the
 * backend and nothing in this app calls it. Repointing the two hooks there
 * changes the sidebar axis from per-project to per-person — a product decision,
 * not a cache fix — so it is left to PR6a and recorded in tasks.md.
 *
 * Spec: use-query-knowledge-mutation-solo-en-lib-api,
 * conversation-mutations-invalidate-sidebar-list-query
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient, QUERY_TIMEOUT_MS } from "@/lib/api/client";
import type { QueryResponse } from "@/types/api";

// ---------------------------------------------------------------------------
// Input type for the mutation. NOTE: these are the MUTATION's inputs, not the
// request body — `collection_id` never leaves the client. top_k is hardcoded.
// ---------------------------------------------------------------------------

export interface QueryInput {
  /**
   * The collection this question is asked FROM. It is a CLIENT-SIDE value only.
   *
   * WHAT IT IS FOR:
   *   - it identifies the issuing collection for a late answer, forwarded to the
   *     caller's `onSuccess` so `ChatPanel` can announce an adoption against the
   *     collection the mutation was ISSUED with rather than the current one.
   *
   * WHAT IT IS NOT: it does NOT travel in the request body, and it decides
   * NOTHING about authorization or retrieval. PR3c removed `project_id` from
   * `QueryRequest` (`apps/backend/src/mobeats_kb/api/schemas/query.py`) because
   * a scope is 0..N collections and a scalar cannot name that. Sending it would
   * be a field that looks like it decides something and does not — Pydantic
   * drops unknown keys, so it would be discarded in silence.
   *
   * `| null` since A5: the chat routes mount without any selected collection
   * (`las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada`), and a person
   * whose `GET /collections` returns `[]` has no id to name. `null` and not `""`:
   * the page compares this value against the current `activeCollectionId`, and an
   * empty string would fail that comparison against `null` and silently suppress
   * the canonicalizing navigation for exactly that person.
   */
  collection_id: string | null;
  question: string;
  /**
   * Active conversation id, or `null` to create a new conversation
   * (figma-conversation-domain, slice b). `ChatPanel` sends `null` for the
   * first question of a panel session and the server-assigned
   * `conversation_id` from the previous response for every follow-up.
   */
  conversation_id: string | null;
  /**
   * The declared query scope — "area" (with `area_id`) or "general".
   * Optional and defaults to `"general"` when omitted, mirroring the
   * backend's own documented default (`QueryRequest.scope_kind`, absent
   * resolves to General) — a caller with no scope to declare (bare `/chat`,
   * which carries no `scope` URL param) gets the same conservative behavior
   * it already had before this field existed.
   */
  scope_kind?: "area" | "general";
  /**
   * The area to scope this query to. Only sent when `scope_kind === "area"` —
   * see the mutationFn below. Passing it alongside `scope_kind: "general"` (or
   * omitted `scope_kind`) is a caller bug: the body would carry `area_id`
   * without the `scope_kind` that makes it meaningful, a shape the backend
   * contract does not describe (`QueryRequest`'s own docstring).
   */
  area_id?: string | null;
  /**
   * The personal project to GROUP the resulting conversation into, once it
   * receives a server-assigned id — nueva-consulta-en-proyecto-personal
   * (chat-query §attach-project-id-se-captura-al-emitir-la-consulta-no-al-
   * resolverla). CLIENT-SIDE ONLY, same treatment as `collection_id`: it MUST
   * NOT travel in `/query`'s request body (`QueryRequest` carries no such
   * field), and grouping happens AFTER the answer, via the already-existing
   * `PUT /personal-projects/{project_id}/conversations/{conversation_id}`.
   *
   * Captured here — in the mutation's own `variables` — for the same reason
   * `collection_id` is: the caller reads it back from `onSuccess`'s SECOND
   * argument, which TanStack freezes at the moment `mutate()` was called and
   * never rewrites. Re-reading the intended project from `searchParams` at
   * resolve time instead would let a second "Nueva consulta" bar activated
   * while this question is still in flight steal the grouping — `/query` runs
   * an LLM pipeline, so that window is seconds wide.
   *
   * `undefined`/omitted (not `null`) is the ordinary "Nueva consulta" path with
   * no project to group into — the bar this field exists for is the only
   * caller that ever sets it.
   */
  attach_project_id?: string | null;
}

// ---------------------------------------------------------------------------
// Hook
// ---------------------------------------------------------------------------

/**
 * useQueryKnowledge — TanStack Query useMutation wrapper for POST /query.
 *
 * Usage:
 *   const { mutate, isPending, data, error } = useQueryKnowledge();
 *   mutate({ collection_id: 'col-1', question: 'what is a chord?', conversation_id: null });
 *
 * `collection_id` is a client-side cache/navigation key — it is NOT sent. See
 * `QueryInput.collection_id`.
 *
 * top_k is hardcoded to 10 per design §4 and spec (backend default = 10).
 * MUST NOT hardcode the URL base — apiClient prepends NEXT_PUBLIC_API_URL.
 */
interface UseQueryKnowledgeOptions {
  /**
   * Invoked after this hook's own cache invalidation.
   *
   * `variables` is the SECOND argument on purpose: it is the only thing a resolving
   * mutation carries that identifies the context it was ISSUED with. TanStack keeps it
   * per mutation — `Mutation.execute(variables)` is called once and hands that same
   * object to `onSuccess` (`mutation.js:123`) — whereas the CALLBACK is re-read from
   * the latest render on every re-render while the mutation is pending
   * (`useMutation.js:20-21` -> `mutationObserver.js:34-35`). So anything the callback
   * closes over is post-navigation, post-project-switch state; `variables` is not.
   *
   * `ChatPanel` needs exactly that to tell the chat page which project a late answer
   * belongs to (see `new-chat-url-is-canonicalized-after-first-answer`'s abandonment
   * contract). Pinned against the real library by
   * `test_caller_on_success_receives_the_variables_the_mutation_was_issued_with`.
   */
  onSuccess?: (data: QueryResponse, variables: QueryInput) => void;
}

export function useQueryKnowledge(options: UseQueryKnowledgeOptions = {}) {
  const queryClient = useQueryClient();

  return useMutation<QueryResponse, Error, QueryInput>({
    mutationFn: async ({ question, conversation_id, scope_kind, area_id }) => {
      // Defaults to General when the caller declares no scope — same
      // conservative default the backend documents for an absent
      // `scope_kind`, made explicit here instead of left to Pydantic.
      const resolvedScopeKind = scope_kind ?? "general";
      return apiClient<QueryResponse>(
        "/query",
        {
          method: "POST",
          body: JSON.stringify({
            scope_kind: resolvedScopeKind,
            // `area_id` travels IFF the scope is "area" — never a bare
            // `area_id` beside `scope_kind: "general"`, which is a shape the
            // backend contract does not describe (`QueryRequest`'s own
            // docstring). This is also why the exact-key assertions in
            // useQueryKnowledge.test.ts (general scope) see no `area_id` key
            // at all, not even `null`.
            ...(resolvedScopeKind === "area" ? { area_id } : {}),
            question,
            top_k: 10,
            conversation_id,
          }),
        },
        QUERY_TIMEOUT_MS
      );
    },
    onSuccess: (data, variables) => {
      // The COMPLETE prefix — see the module header. `variables.collection_id` is
      // deliberately NOT part of this key: the row `/query` just created has no
      // collection, so no narrower key can cover it.
      queryClient.invalidateQueries({ queryKey: ["conversations"] });
      options.onSuccess?.(data, variables);
    },
  });
}
