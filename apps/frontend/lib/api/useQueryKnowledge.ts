/**
 * useQueryKnowledge.ts — TanStack Query mutation hook for the chat's query request.
 *
 * Architectural boundary: this is the ONLY place that calls apiClient for /query, and
 * the only consumer of the stream reader. Components MUST NOT import either — they
 * use this hook.
 *
 * STREAMING (streaming-e-hilo-de-conversacion, design.md D8/D9). Still a `useMutation`
 * (chat-query §use-query-knowledge-mutation-solo-en-lib-api): the `mutationFn`
 * consumes `POST /query/stream` and RESOLVES WITH THE `final` EVENT's `QueryResponse`,
 * so `onSuccess(data, variables)` — and with it the canonicalization and the
 * abandonment contract the panel and the page build on — run only at the terminal
 * event, exactly as they ran at the JSON response before. What the stream adds is
 * exposed beside the mutation:
 *   - `streaming: {text, sources} | null` — what the in-flight stream delivered so far
 *     (`null` before `meta` and after the mutation settles or is aborted).
 *   - `abort()` — cancels the in-flight stream and resets the mutation. An abort is
 *     never an error the UI shows: the mutation is reset, not failed.
 * Every stream event is gated by an EMISSION TOKEN (bumped on each `mutate` and each
 * `abort`) and by a mounted ref, so an event of an older or abandoned stream can never
 * write state; the unmount cleanup aborts the stream too (async-after-unmount).
 *
 * Transport choice: `POST /query/stream` by default. `POST /query` (JSON, bounded by
 * QUERY_TIMEOUT_MS — 15x the documented /query P95 SLA of 2000ms) when the build flag
 * `NEXT_PUBLIC_QUERY_STREAMING=false` (kill switch for failures the server cannot see,
 * e.g. a buffering proxy), or when the server answered 503 `streaming-disabled` — then
 * the SAME body is re-sent by JSON and the fallback is remembered for the rest of the
 * tab session (module state, D8).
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
 * UPDATED (consulta-multi-area-coleccion, D2): the scope input is now a
 * `QuerySelection` (`lib/chat/querySelection.ts`) — General, or an ordered list of
 * area entries (a whole area, or explicit folders by sensitivity) — and the body
 * carries `scope_kind: "general" | "selection"` plus `entries` for a selection;
 * `scope_kind: "area"` + `area_id` is retired (the server answers it 403). A
 * FOLLOW-UP sends no scope at all: the server reads and re-authorizes the
 * persisted one. The paragraphs above describe the history of the axis.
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

import { useCallback, useEffect, useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient, QUERY_TIMEOUT_MS } from "@/lib/api/client";
import {
  StreamInterruptedError,
  StreamingDisabledError,
  streamQuery,
  type QueryStreamEvent,
} from "@/lib/api/queryStream";
import { conversationTurnsQueryKey } from "@/lib/api/useConversationTurns";
import { GENERAL_SELECTION, toWire, type QuerySelection } from "@/lib/chat/querySelection";
import type { QueryRequest, QueryResponse, QuerySource } from "@/types/api";

// ---------------------------------------------------------------------------
// Transport selection (design.md D8)
// ---------------------------------------------------------------------------

/**
 * Set once the server answered `streaming-disabled`: every later query of this tab goes
 * straight to `POST /query` instead of paying a refused round-trip each time.
 */
let streamingUnavailableForSession = false;

/** Test seam: module state outlives a test, so each test starts from a clean tab. */
export function resetStreamingFallbackForTests(): void {
  streamingUnavailableForSession = false;
}

function isStreamingEnabled(): boolean {
  // Read at call time (Next inlines the literal at build time; tests stub it).
  return process.env.NEXT_PUBLIC_QUERY_STREAMING !== "false" && !streamingUnavailableForSession;
}

function postJsonQuery(body: QueryRequest): Promise<QueryResponse> {
  return apiClient<QueryResponse>(
    "/query",
    { method: "POST", body: JSON.stringify(body) },
    QUERY_TIMEOUT_MS
  );
}

/** What the in-flight stream delivered so far. */
export interface StreamingAnswer {
  text: string;
  sources: QuerySource[];
}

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
   * The scope of a NEW conversation (consulta-multi-area-coleccion, D2/D12):
   * General, or an ordered selection of area entries. Optional and defaults to
   * General when omitted — declared EXPLICITLY in the body all the same, so an
   * accidental General and a chosen one are distinguishable in the request.
   *
   * READ ONLY WHEN `conversation_id === null`. A follow-up sends NO scope: the
   * server reads and re-authorizes the persisted one, so a scope in its body
   * would look like it decides something and would not. A caller may still pass
   * one; it never travels (the panel no longer does).
   *
   * An EMPTY selection is never sent: the mutation rejects without a request
   * (the composer is disabled for it, "Elegí al menos un área").
   */
  selection?: QuerySelection;
  /**
   * The draft of the NEW query that issued this mutation (`chatQueryDraftStore`,
   * design.md D14). CLIENT-SIDE ONLY, like `collection_id`: it never travels in the
   * body. The first-turn guard compares it, at RESOLVE time, against the draft that
   * is current THEN (`chatQueryDraftStore.getState().draftId`) — never against a
   * value captured in a closure — and drops the answer when "Nueva consulta" or a
   * home card started another draft in between. Omitted for follow-ups.
   */
  issuing_draft_id?: string;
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
  /**
   * Invoked after this hook's own invalidations when the CLIENT stopped waiting but the
   * server keeps the turn (chat-query §un-corte-del-stream-avisa-y-recarga-sin-navegar):
   * a cut stream, or a JSON query past `QUERY_TIMEOUT_MS`. NOT for an abort (the
   * user's own intent).
   *
   * `announcedConversationId` is the conversation the stream's `meta` named, `null` when
   * the cut came before `meta` or on the JSON transport (which announces nothing). It is
   * what lets a FIRST question cut mid-answer adopt the conversation the server persists
   * instead of opening a second one on the next question. Hook-level, like `onSuccess`:
   * it also runs after the caller unmounted, so the caller must check that itself.
   */
  onInterrupted?: (announcedConversationId: string | null, variables: QueryInput) => void;
}

/**
 * The client stopped waiting, the server did not: a cut stream (D4), or the JSON
 * transport's own time bound (`ApiTimeoutError`, read through its structural `timeout`
 * marker) — the server's turn is bounded by its own ceiling, not by this client.
 */
function isTurnKeptByTheServer(error: Error): boolean {
  return (
    error instanceof StreamInterruptedError ||
    (error as Error & { timeout?: unknown }).timeout === true
  );
}

export function useQueryKnowledge(options: UseQueryKnowledgeOptions = {}) {
  const queryClient = useQueryClient();
  const [streaming, setStreaming] = useState<StreamingAnswer | null>(null);
  // The emission token: bumped on every `mutate` and every `abort`. An event is
  // applied only if it carries the CURRENT token, so a late event of an older or
  // abandoned stream is dropped even if its reader ignored the signal.
  const emissionRef = useRef(0);
  const controllerRef = useRef<AbortController | null>(null);
  const mountedRef = useRef(false);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      emissionRef.current += 1;
      // Leaving the screen (or "Nueva consulta", which remounts the panel) stops
      // reading. The server keeps generating and persists the turn (D4).
      controllerRef.current?.abort();
      controllerRef.current = null;
    };
  }, []);

  const mutation = useMutation<QueryResponse, Error, QueryInput>({
    mutationFn: async ({ question, conversation_id, selection }) => {
      let body: QueryRequest;
      if (conversation_id !== null) {
        // A follow-up: no scope field at all — the server uses the persisted one.
        body = { question, top_k: 10, conversation_id };
      } else {
        // `toWire` builds General WITHOUT an `entries` key even if the caller's
        // object carried one, and returns `null` for an empty selection.
        const scope = toWire(selection ?? GENERAL_SELECTION);
        if (scope === null) {
          throw new Error("An empty selection cannot be sent: choose at least one area.");
        }
        body =
          scope.scope_kind === "general"
            ? { scope_kind: "general", question, top_k: 10, conversation_id }
            : { scope_kind: "selection", entries: scope.entries, question, top_k: 10, conversation_id };
      }
      if (!isStreamingEnabled()) return postJsonQuery(body);

      const token = ++emissionRef.current;
      controllerRef.current?.abort();
      const controller = new AbortController();
      controllerRef.current = controller;
      const isCurrent = () => mountedRef.current && emissionRef.current === token;
      const onEvent = (event: QueryStreamEvent) => {
        if (!isCurrent()) return;
        if (event.event === "meta") {
          setStreaming({ text: "", sources: [] });
        } else if (event.event === "sources") {
          const { sources } = event.data;
          setStreaming((prev) => ({ text: prev?.text ?? "", sources }));
        } else if (event.event === "delta") {
          const { text } = event.data;
          setStreaming((prev) => ({ text: (prev?.text ?? "") + text, sources: prev?.sources ?? [] }));
        }
        // `final` and `error` settle the mutation itself (resolve / reject).
      };
      try {
        return await streamQuery(body, { signal: controller.signal, onEvent });
      } catch (error) {
        if (error instanceof StreamingDisabledError) {
          streamingUnavailableForSession = true;
          return postJsonQuery(body);
        }
        throw error;
      } finally {
        if (controllerRef.current === controller) controllerRef.current = null;
        if (isCurrent()) setStreaming(null);
      }
    },
    onSuccess: (data, variables) => {
      // The COMPLETE prefix — see the module header. `variables.collection_id` is
      // deliberately NOT part of this key: the row `/query` just created has no
      // collection, so no narrower key can cover it.
      queryClient.invalidateQueries({ queryKey: ["conversations"] });
      options.onSuccess?.(data, variables);
    },
    onError: (error, variables) => {
      // A cut stream, a timed-out JSON query, or an abandoned stream (chat-query
      // §un-corte-del-stream-avisa-y-recarga-sin-navegar): the server keeps
      // generating and persists the turn, so the caches that would show it are
      // refreshed — never a retry, which would create another turn. Hook-level, so it
      // also runs after the panel unmounted; it writes cache only, never state.
      const keptByTheServer = isTurnKeptByTheServer(error);
      if (!keptByTheServer && error.name !== "AbortError") return;
      // A first question has no `conversation_id` of its own; the one `meta` announced
      // is where the server is writing the turn.
      const announcedConversationId =
        error instanceof StreamInterruptedError ? error.conversationId : null;
      const turnConversationId = variables.conversation_id ?? announcedConversationId;
      queryClient.invalidateQueries({ queryKey: ["conversations"] });
      if (turnConversationId !== null) {
        queryClient.invalidateQueries({
          queryKey: conversationTurnsQueryKey(turnConversationId),
        });
      }
      if (keptByTheServer) options.onInterrupted?.(announcedConversationId, variables);
    },
  });

  const { reset } = mutation;
  const abort = useCallback(() => {
    emissionRef.current += 1;
    controllerRef.current?.abort();
    controllerRef.current = null;
    setStreaming(null);
    // The aborted mutation rejects with an AbortError; resetting the observer means
    // that rejection never surfaces as `error` (an abort is not a failure to show).
    reset();
  }, [reset]);

  return { ...mutation, streaming, abort };
}
