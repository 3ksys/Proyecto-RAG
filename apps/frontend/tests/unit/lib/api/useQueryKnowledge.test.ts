/**
 * useQueryKnowledge.test.ts — Strict TDD (RED first)
 *
 * Spec: use-query-knowledge-mutation-solo-en-lib-api
 * Tests:
 *   test_use_query_knowledge_posts_to_query_with_correct_body
 *   test_use_query_knowledge_is_pending_during_request
 *   test_no_component_imports_api_client_directly
 *
 * streaming-e-hilo-de-conversacion: the hook has TWO transports — `POST /query/stream`
 * (`streamQuery`, the default) and `POST /query` (`apiClient`, when streaming is off or
 * the server answered `streaming-disabled`). Every body assertion reads the request
 * that was ACTUALLY emitted through `queryRequests()`, which sees both: a test that
 * watched only one endpoint would turn vacuous the day the client used the other
 * (chat-query §post-query-en-este-spec-designa-la-request-de-consulta).
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { renderHook, act, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import React from "react";

// Mock client.ts — the fetch wrapper
vi.mock("@/lib/api/client", () => ({
  apiClient: vi.fn(),
  QUERY_TIMEOUT_MS: 30_000,
  ApiError: class ApiError extends Error {
    constructor(
      public status: number,
      public detail: string,
      public type = "about:blank",
      public title?: string
    ) {
      super(`HTTP ${status}: ${detail}`);
      this.name = "ApiError";
    }
  },
}));

// The stream reader: only `streamQuery` is faked; the error classes stay real so the
// hook's `instanceof StreamingDisabledError` is exercised for real.
vi.mock("@/lib/api/queryStream", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api/queryStream")>();
  return { ...actual, streamQuery: vi.fn() };
});

import { apiClient } from "@/lib/api/client";
import { StreamingDisabledError, streamQuery } from "@/lib/api/queryStream";
import { resetStreamingFallbackForTests, useQueryKnowledge } from "@/lib/api/useQueryKnowledge";
import type { QueryResponse } from "@/types/api";
import type { QuerySelection } from "@/lib/chat/querySelection";

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function makeWrapper(queryClient?: QueryClient) {
  const client =
    queryClient ??
    new QueryClient({
      defaultOptions: { mutations: { retry: false } },
    });
  return ({ children }: { children: React.ReactNode }) =>
    React.createElement(QueryClientProvider, { client }, children);
}

const MOCK_RESPONSE: QueryResponse = {
  answer: "Un acorde es un conjunto de notas.",
  sources: [{ source_url: "s3://bucket/doc.pdf", chunk_index: 1 }],
  status: "ok",
  confidence: 0.82,
  usage: null,
  conversation_id: "conv-1",
  message_id: "msg-1",
  scope_notice: null,
};

/** Both transports answer with the same `QueryResponse` (the stream through `final`). */
function respondWith(response: QueryResponse) {
  vi.mocked(streamQuery).mockImplementationOnce(async (_body, { onEvent }) => {
    onEvent({ event: "final", data: response });
    return response;
  });
  vi.mocked(apiClient).mockResolvedValueOnce(response);
}

/** Every query request emitted, on either endpoint, with its parsed body. */
function queryRequests(): { path: string; body: Record<string, unknown> }[] {
  return [
    ...vi.mocked(streamQuery).mock.calls.map(([body]) => ({
      path: "/query/stream",
      body: body as unknown as Record<string, unknown>,
    })),
    ...vi
      .mocked(apiClient)
      .mock.calls.filter(([path]) => path === "/query")
      .map(([path, init]) => ({
        path,
        body: JSON.parse((init as RequestInit).body as string) as Record<string, unknown>,
      })),
  ];
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("useQueryKnowledge", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    // `mockReset`, not only `clearAllMocks`: `respondWith` queues a once-value on BOTH
    // transports and only one is consumed; a leftover must not answer the next test.
    vi.mocked(apiClient).mockReset();
    vi.mocked(streamQuery).mockReset();
    resetStreamingFallbackForTests();
  });

  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("test_use_query_knowledge_posts_to_query_with_correct_body", async () => {
    respondWith(MOCK_RESPONSE);

    const { result } = renderHook(() => useQueryKnowledge(), {
      wrapper: makeWrapper(),
    });

    await act(async () => {
      result.current.mutate({
        collection_id: "p1",
        question: "¿qué es un acorde?",
        conversation_id: null,
      });
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    // streaming-e-hilo-de-conversacion: the request is the STREAM, and `data` is the
    // `QueryResponse` its `final` event carried.
    expect(queryRequests()).toEqual([
      {
        path: "/query/stream",
        body: {
          scope_kind: "general",
          question: "¿qué es un acorde?",
          top_k: 10,
          conversation_id: null,
        },
      },
    ]);
    expect(result.current.data).toEqual(MOCK_RESPONSE);
  });

  it("test_use_query_knowledge_posts_to_json_query_when_streaming_is_off", async () => {
    vi.stubEnv("NEXT_PUBLIC_QUERY_STREAMING", "false");
    respondWith(MOCK_RESPONSE);

    const { result } = renderHook(() => useQueryKnowledge(), { wrapper: makeWrapper() });
    await act(async () => {
      result.current.mutate({ collection_id: "p1", question: "¿qué es un acorde?", conversation_id: null });
    });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(streamQuery).not.toHaveBeenCalled();
    expect(queryRequests()).toEqual([
      {
        path: "/query",
        body: { scope_kind: "general", question: "¿qué es un acorde?", top_k: 10, conversation_id: null },
      },
    ]);
    expect(result.current.data).toEqual(MOCK_RESPONSE);
  });

  it("test_streaming_disabled_falls_back_to_json_and_is_remembered_for_the_session", async () => {
    vi.mocked(streamQuery).mockRejectedValueOnce(new StreamingDisabledError());
    vi.mocked(apiClient).mockResolvedValueOnce(MOCK_RESPONSE);
    vi.mocked(apiClient).mockResolvedValueOnce({ ...MOCK_RESPONSE, message_id: "msg-2" });

    const { result } = renderHook(() => useQueryKnowledge(), { wrapper: makeWrapper() });
    await act(async () => {
      result.current.mutate({ collection_id: "p1", question: "primera", conversation_id: null });
    });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data).toEqual(MOCK_RESPONSE);

    await act(async () => {
      result.current.mutate({ collection_id: "p1", question: "segunda", conversation_id: "conv-1" });
    });
    await waitFor(() => expect(result.current.data?.message_id).toBe("msg-2"));

    // First question: stream, then the SAME body by JSON. Second: straight to JSON.
    expect(vi.mocked(streamQuery).mock.calls.map(([body]) => body.question)).toEqual(["primera"]);
    const jsonCalls = vi.mocked(apiClient).mock.calls.filter(([path]) => path === "/query");
    expect(jsonCalls.map(([, init]) => JSON.parse((init as RequestInit).body as string))).toEqual([
      vi.mocked(streamQuery).mock.calls[0][0],
      { question: "segunda", top_k: 10, conversation_id: "conv-1" },
    ]);
    expect(vi.mocked(streamQuery).mock.invocationCallOrder[0]).toBeLessThan(
      vi.mocked(apiClient).mock.invocationCallOrder[0]
    );
  });

  it("test_abort_cancels_the_in_flight_stream_and_resets_without_an_error", async () => {
    let signal!: AbortSignal;
    vi.mocked(streamQuery).mockImplementationOnce((_body, options) => {
      signal = options.signal;
      options.onEvent({ event: "delta", data: { text: "Primera parte" } });
      return new Promise((_resolve, reject) =>
        options.signal.addEventListener("abort", () =>
          reject(new DOMException("aborted", "AbortError"))
        )
      );
    });

    const { result } = renderHook(() => useQueryKnowledge(), { wrapper: makeWrapper() });
    act(() => {
      result.current.mutate({ collection_id: "p1", question: "q", conversation_id: null });
    });
    await waitFor(() => expect(result.current.streaming?.text).toBe("Primera parte"));

    act(() => result.current.abort());

    expect(signal.aborted).toBe(true);
    await waitFor(() => expect(result.current.isPending).toBe(false));
    expect(result.current.streaming).toBeNull();
    expect(result.current.error).toBeNull();
  });

  it("test_events_delivered_after_abort_never_reach_streaming", async () => {
    let onEvent!: (e: Parameters<Parameters<typeof streamQuery>[1]["onEvent"]>[0]) => void;
    vi.mocked(streamQuery).mockImplementationOnce((_body, options) => {
      onEvent = options.onEvent;
      return new Promise(() => {});
    });

    const { result } = renderHook(() => useQueryKnowledge(), { wrapper: makeWrapper() });
    act(() => {
      result.current.mutate({ collection_id: "p1", question: "q", conversation_id: null });
    });
    await waitFor(() => expect(streamQuery).toHaveBeenCalled());
    act(() => onEvent({ event: "delta", data: { text: "vieja" } }));
    expect(result.current.streaming?.text).toBe("vieja");

    act(() => result.current.abort());
    // A reader that ignored the signal: the hook's emission token still drops it.
    act(() => onEvent({ event: "delta", data: { text: " y tardía" } }));
    expect(result.current.streaming).toBeNull();
  });

  it("test_unmounting_the_hook_aborts_the_in_flight_stream", async () => {
    let signal!: AbortSignal;
    vi.mocked(streamQuery).mockImplementationOnce((_body, options) => {
      signal = options.signal;
      return new Promise(() => {});
    });

    const { result, unmount } = renderHook(() => useQueryKnowledge(), { wrapper: makeWrapper() });
    act(() => {
      result.current.mutate({ collection_id: "p1", question: "q", conversation_id: null });
    });
    await waitFor(() => expect(streamQuery).toHaveBeenCalled());
    expect(signal.aborted).toBe(false);

    unmount();
    expect(signal.aborted).toBe(true);
  });

  // figma-conversation-chrome, slice a, unit 4 — conversation-mutations-
  // invalidate-sidebar-list-query. Before this test, invalidateQueries
  // existed only for ["sources", ...] keys anywhere in the tree
  // (useDeleteSource.ts:81,85, useUploadSource.ts:107,111); a brand-new
  // conversation never reached the sidebar without this.
  it("test_query_knowledge_success_invalidates_the_whole_conversations_prefix", async () => {
    respondWith(MOCK_RESPONSE);

    const queryClient = new QueryClient({
      defaultOptions: { mutations: { retry: false } },
    });
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const { result } = renderHook(() => useQueryKnowledge(), {
      wrapper: makeWrapper(queryClient),
    });

    await act(async () => {
      result.current.mutate({
        collection_id: "p1",
        question: "¿qué es un acorde?",
        conversation_id: null,
      });
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    // The FULL prefix, with no second segment. `/query` creates the
    // conversation without a `collection_id`, so the mutation cannot know which
    // filtered lists it affects: any narrower key is unsound BY CONSTRUCTION,
    // not by oversight.
    expect(invalidateSpy).toHaveBeenCalledWith(
      expect.objectContaining({ queryKey: ["conversations"] })
    );
  });

  // Task 4.4 — the prefix invalidation MUST reach useLatestConversation's
  // cached query (["conversations", "me", "latest"]) too, under
  // TanStack Query's default non-exact key matching. This asserts through
  // the real onSuccess call site (useQueryKnowledge's own invalidation),
  // never by calling invalidateQueries directly — a direct call would only
  // prove TanStack's own prefix matching and pass vacuously regardless of
  // whether useQueryKnowledge invalidates anything at all.
  it("test_conversations_prefix_invalidation_reaches_latest_and_filtered_lists", async () => {
    respondWith(MOCK_RESPONSE);

    const queryClient = new QueryClient({
      defaultOptions: { mutations: { retry: false } },
    });
    const cachedConversation = {
      id: "conv-1",
      title: "Existing conversation",
      updated_at: "2026-08-21T10:00:00Z",
      message_count: 1,
    };
    queryClient.setQueryData(["conversations", "me"], [cachedConversation]);
    queryClient.setQueryData(["conversations", "me", "latest"], cachedConversation);
    queryClient.setQueryData(
      ["conversations", "collection", "col-1"],
      [cachedConversation]
    );

    const { result } = renderHook(() => useQueryKnowledge(), {
      wrapper: makeWrapper(queryClient),
    });

    await act(async () => {
      result.current.mutate({
        collection_id: "p1",
        question: "¿qué es un acorde?",
        conversation_id: null,
      });
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    for (const key of [
      ["conversations", "me"],
      ["conversations", "me", "latest"],
      ["conversations", "collection", "col-1"],
    ]) {
      expect(queryClient.getQueryState(key)?.isInvalidated).toBe(true);
    }
  });

  // Task 2.4 — /query has its own SLA-derived tier (design.md D1: 15x the
  // documented P95 of 2000ms), distinct from the generic default.
  // streaming-e-hilo-de-conversacion: the tier bounds the JSON transport only — the
  // stream is bounded by inactivity (`queryStream.ts`), never by total time.
  it("test_use_query_knowledge_passes_query_timeout_ms_to_api_client", async () => {
    const { QUERY_TIMEOUT_MS } = await import("@/lib/api/client");
    vi.stubEnv("NEXT_PUBLIC_QUERY_STREAMING", "false");
    respondWith(MOCK_RESPONSE);

    const { result } = renderHook(() => useQueryKnowledge(), {
      wrapper: makeWrapper(),
    });

    await act(async () => {
      result.current.mutate({
        collection_id: "p1",
        question: "q",
        conversation_id: null,
      });
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    const [, , timeoutMs] = vi.mocked(apiClient).mock.calls[0] as [
      string,
      RequestInit,
      number,
    ];
    expect(timeoutMs).toBe(QUERY_TIMEOUT_MS);
  });

  it("test_use_query_knowledge_is_pending_during_request", async () => {
    // A stream that delivered `meta` and one `delta` but no terminal yet.
    let resolveRequest!: (v: QueryResponse) => void;
    vi.mocked(streamQuery).mockImplementationOnce((_body, { onEvent }) => {
      onEvent({
        event: "meta",
        data: {
          protocol: 1,
          conversation_id: "conv-1",
          conversation_created: true,
          scope_notice: null,
          heartbeat_interval_s: 15,
        },
      });
      onEvent({ event: "delta", data: { text: "Un acorde es" } });
      return new Promise<QueryResponse>((res) => {
        resolveRequest = res;
      });
    });

    const { result } = renderHook(() => useQueryKnowledge(), {
      wrapper: makeWrapper(),
    });

    act(() => {
      result.current.mutate({
        collection_id: "p1",
        question: "q",
        conversation_id: null,
      });
    });

    // isPending should be true while request is in-flight
    await waitFor(() => expect(result.current.isPending).toBe(true));
    expect(result.current.streaming?.text).toBe("Un acorde es");

    // Cleanup — resolve to avoid memory leak in test runner
    resolveRequest(MOCK_RESPONSE);
  });

  // figma-conversation-domain, slice b, task 1.10 —
  // query-request-response-carries-conversation-and-message-id
  it("test_use_query_knowledge_sends_conversation_id_null_for_new_conversation", async () => {
    respondWith(MOCK_RESPONSE);

    const { result } = renderHook(() => useQueryKnowledge(), {
      wrapper: makeWrapper(),
    });

    await act(async () => {
      result.current.mutate({
        collection_id: "p1",
        question: "¿qué es un acorde?",
        conversation_id: null,
      });
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(queryRequests()).toEqual([
      {
        path: "/query/stream",
        body: { scope_kind: "general", question: "¿qué es un acorde?", top_k: 10, conversation_id: null },
      },
    ]);
  });

  it("test_follow_up_question_reuses_active_conversation_id", async () => {
    respondWith(MOCK_RESPONSE);

    const { result } = renderHook(() => useQueryKnowledge(), {
      wrapper: makeWrapper(),
    });

    await act(async () => {
      result.current.mutate({
        collection_id: "p1",
        question: "¿y después?",
        conversation_id: "conv-1",
      });
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    // consulta-multi-area-coleccion: a follow-up carries NO scope — the server
    // reads and re-authorizes the persisted one (D3).
    expect(queryRequests()).toEqual([
      {
        path: "/query/stream",
        body: { question: "¿y después?", top_k: 10, conversation_id: "conv-1" },
      },
    ]);
  });

  // -------------------------------------------------------------------------
  // chat-url-canonicalization / abandonment contract — WHICH `onSuccess` fires, and
  // WHICH variables it receives.
  //
  // This one test pins the two library facts the panel-side guard rests on, against
  // the real TanStack (no mocked mutation), because both are counter-intuitive and
  // invisible to a type check:
  //
  //   1. The `onSuccess` that runs is the LATEST RENDER's closure, not the one from
  //      the render `mutate()` was called in. `useMutation` pushes its options onto
  //      the observer on every render (`useMutation.js:20-21`), and while the mutation
  //      is pending the observer forwards them to the running mutation
  //      (`mutationObserver.js:34-35`), which then awaits `this.options.onSuccess`
  //      (`mutation.js:123`). So anything the callback reads from props or state is
  //      whatever those became AFTER the user navigated or switched project — a
  //      resolving mutation cannot identify its own issuing context from them.
  //   2. `variables` CAN identify it. `Mutation.execute(variables)` is called once
  //      with the arguments `mutate()` was given (`mutationObserver.js:61`) and passes
  //      that same object to `onSuccess` (`mutation.js:123`). It is immune to
  //      re-render, which is why `useQueryKnowledge` forwards it to the caller.
  //
  // `test_adoption_announces_the_project_the_mutation_was_issued_with` (ChatPanel) and
  // the three abandonment tests in `ChatPage.test.tsx` depend on both halves.
  it("test_caller_on_success_receives_the_variables_the_mutation_was_issued_with", async () => {
    let resolveRequest!: (v: QueryResponse) => void;
    vi.mocked(streamQuery).mockReturnValueOnce(
      new Promise<QueryResponse>((res) => {
        resolveRequest = res;
      })
    );

    // What each invocation saw: `renderMarker` comes from the closure (props/state),
    // `issuedProjectId` comes from the forwarded variables.
    // `issuedProjectId` mirrors `QueryInput['collection_id']`, which A5 widened to
    // `string | null` — the chat routes now mount with no selected collection, and
    // `null` is the honest value for a person whose `GET /collections` returns `[]`.
    const seen: Array<{ renderMarker: string; issuedProjectId: string | null }> = [];

    const { result, rerender } = renderHook(
      ({ renderMarker }: { renderMarker: string }) =>
        useQueryKnowledge({
          onSuccess: (_data, variables) => {
            seen.push({ renderMarker, issuedProjectId: variables.collection_id });
          },
        }),
      { wrapper: makeWrapper(), initialProps: { renderMarker: "render-at-submit" } }
    );

    act(() => {
      result.current.mutate({
        collection_id: "p-issuing",
        question: "q",
        conversation_id: null,
      });
    });

    // The user switches project / navigates while /query is still in flight: the
    // component re-renders, so a NEW `onSuccess` closure reaches the pending mutation.
    rerender({ renderMarker: "render-after-switch" });

    await act(async () => {
      resolveRequest(MOCK_RESPONSE);
    });
    await waitFor(() => expect(seen).toHaveLength(1));

    // Fact 1 — the closure is the post-switch one, so reading context from it lies.
    expect(seen[0].renderMarker).toBe("render-after-switch");
    // Fact 2 — the variables are still the ones the mutation was issued with.
    expect(seen[0].issuedProjectId).toBe("p-issuing");
  });

  // -------------------------------------------------------------------------
  // PR3c follow-up — THE SCOPE IS DECLARED, NOT INFERRED.
  //
  // PR3c moved POST /query's axis from a scalar collection id to the authorized
  // SCOPE (`apps/backend/src/mobeats_kb/api/schemas/query.py`): `scope_kind` is
  // "area" | "general" | absent, and ABSENT RESOLVES TO GENERAL. Pydantic drops
  // unknown keys, so the old `{collection_id, ...}` body kept returning 200 while
  // silently resolving to General — a WIDER scope than the one the user picked,
  // with nothing anywhere saying so.
  //
  // These two tests pin the declaration itself, and they are deliberately a PAIR:
  //   - the first asserts the value that IS sent;
  //   - the second asserts the key that is NOT.
  // Only the first would still pass if `collection_id` were left in the payload
  // beside `scope_kind`, and a leftover `collection_id` is exactly the shape that
  // looks like it decides something and does not.
  //
  // This declares General ON PURPOSE. It does NOT restore the user's intent —
  // that needs the "Área de consulta" selector (`general-query-scope`
  // §"el selector de área no ofrece áreas sin ninguna carpeta habilitada",
  // marked *a crear*), which is PR6a. What it buys is that an accidental General
  // and a correct one stop being indistinguishable.
  it("test_query_body_declares_general_scope_explicitly", async () => {
    respondWith(MOCK_RESPONSE);

    const { result } = renderHook(() => useQueryKnowledge(), {
      wrapper: makeWrapper(),
    });

    await act(async () => {
      result.current.mutate({
        collection_id: "p1",
        question: "q",
        conversation_id: null,
      });
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    const body = bodyOfFirstCall();
    expect(body.scope_kind).toBe("general");
  });

  it("test_query_body_does_not_carry_a_scalar_collection_id", async () => {
    respondWith(MOCK_RESPONSE);

    const { result } = renderHook(() => useQueryKnowledge(), {
      wrapper: makeWrapper(),
    });

    await act(async () => {
      result.current.mutate({
        collection_id: "p1",
        question: "q",
        conversation_id: null,
      });
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    const body = bodyOfFirstCall();
    // `collection_id` is still a mutation INPUT (it keys the cache and identifies the
    // issuing project for a late answer) — it is not a request FIELD.
    expect(Object.keys(body).sort()).toEqual(
      ["conversation_id", "question", "scope_kind", "top_k"].sort()
    );
  });

  // -------------------------------------------------------------------------
  // consulta-multi-area-coleccion (D2) — `mutationFn` is the ONLY place in the
  // frontend that builds `/query`'s body, and every component test mocks this hook
  // entirely, so these run the REAL `mutationFn`. A deliberate PAIR again: one
  // asserts what a selection DOES send, the other what a General query does NOT
  // send even when the caller (incorrectly) also passes entries. Replaces the
  // RELI-001 pair over the retired `scope_kind: "area"` + `area_id`.
  // -------------------------------------------------------------------------

  function bodyOfFirstCall(): Record<string, unknown> {
    const requests = queryRequests();
    expect(requests).toHaveLength(1);
    return requests[0].body;
  }

  it("test_query_body_sends_the_selection_as_area_entries", async () => {
    respondWith(MOCK_RESPONSE);

    const { result } = renderHook(() => useQueryKnowledge(), {
      wrapper: makeWrapper(),
    });

    await act(async () => {
      result.current.mutate({
        collection_id: "p1",
        question: "¿qué cubre esta selección?",
        conversation_id: null,
        selection: {
          kind: "selection",
          entries: [
            { areaId: "a-1", sensitivities: "all" },
            { areaId: "a-2", sensitivities: ["restringido", "confidencial"] },
          ],
        },
      });
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    const body = bodyOfFirstCall();
    expect(body.scope_kind).toBe("selection");
    expect(body.entries).toEqual([
      { area_id: "a-1", sensitivities: null },
      { area_id: "a-2", sensitivities: ["restringido", "confidencial"] },
    ]);
    expect(JSON.stringify(body)).not.toMatch(/collection/);
  });

  it("test_query_body_omits_entries_for_general_scope_even_if_the_caller_passed_them", async () => {
    respondWith(MOCK_RESPONSE);

    const { result } = renderHook(() => useQueryKnowledge(), {
      wrapper: makeWrapper(),
    });

    await act(async () => {
      result.current.mutate({
        collection_id: "p1",
        question: "q",
        conversation_id: null,
        // A caller bug the type forbids — the hook must not let it leak regardless.
        selection: {
          kind: "general",
          entries: [{ areaId: "a-1", sensitivities: "all" }],
        } as unknown as QuerySelection,
      });
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    const body = bodyOfFirstCall();
    expect(body.scope_kind).toBe("general");
    expect(body).not.toHaveProperty("entries");
  });

  it("test_follow_up_body_carries_no_scope", async () => {
    respondWith(MOCK_RESPONSE);

    const { result } = renderHook(() => useQueryKnowledge(), {
      wrapper: makeWrapper(),
    });

    await act(async () => {
      result.current.mutate({
        collection_id: "p1",
        question: "¿y después?",
        conversation_id: "c-1",
        // Present in the mutation INPUT, and still never in the body.
        selection: {
          kind: "selection",
          entries: [{ areaId: "a-1", sensitivities: "all" }],
        },
      });
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(Object.keys(bodyOfFirstCall()).sort()).toEqual(["conversation_id", "question", "top_k"]);
  });

  // D14: `issuing_draft_id` is client-only, like `collection_id` — the first-turn
  // guard reads it off the mutation's `variables`, and the server never sees it.
  it("test_issuing_draft_id_never_reaches_the_body", async () => {
    respondWith(MOCK_RESPONSE);

    const { result } = renderHook(() => useQueryKnowledge(), {
      wrapper: makeWrapper(),
    });

    await act(async () => {
      result.current.mutate({
        collection_id: "p1",
        question: "¿qué es un acorde?",
        conversation_id: null,
        selection: { kind: "general" },
        issuing_draft_id: "draft-7",
      });
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(Object.keys(bodyOfFirstCall()).sort()).toEqual([
      "conversation_id",
      "question",
      "scope_kind",
      "top_k",
    ]);
  });

  it("test_an_empty_selection_never_emits_a_request", async () => {
    const { result } = renderHook(() => useQueryKnowledge(), {
      wrapper: makeWrapper(),
    });

    await act(async () => {
      result.current.mutate({
        collection_id: "p1",
        question: "q",
        conversation_id: null,
        selection: { kind: "selection", entries: [] },
      });
    });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(apiClient).not.toHaveBeenCalled();
    expect(streamQuery).not.toHaveBeenCalled();
  });

  it("test_no_component_imports_api_client_directly", async () => {
    // Static analysis: no file under components/ or app/ should import lib/api/client
    const { readFileSync, readdirSync, statSync } = await import("fs");
    const { join } = await import("path");

    const frontendRoot = join(
      process.cwd().includes("frontend") ? process.cwd() : process.cwd(),
      ""
    );

    // Walk directory tree and check imports
    function getAllFiles(dir: string): string[] {
      const files: string[] = [];
      try {
        const entries = readdirSync(dir);
        for (const entry of entries) {
          if (entry === "node_modules" || entry.startsWith(".")) continue;
          const fullPath = join(dir, entry);
          try {
            if (statSync(fullPath).isDirectory()) {
              files.push(...getAllFiles(fullPath));
            } else if (/\.(ts|tsx)$/.test(entry)) {
              files.push(fullPath);
            }
          } catch {
            // ignore permission errors
          }
        }
      } catch {
        // ignore unreadable dirs
      }
      return files;
    }

    const componentsDir = join(frontendRoot, "components");
    const appDir = join(frontendRoot, "app");

    const violations: string[] = [];

    // Only match actual import statements (not comments or doc strings)
    // streaming-e-hilo-de-conversacion: the stream reader and its pieces are behind
    // the same boundary as `client.ts` (components use `useQueryKnowledge`).
    const importPattern =
      /^import\s+.*from\s+['"][@./]*lib\/api\/(client|queryStream|sse|authorizedFetch)['"]/m;

    for (const dir of [componentsDir, appDir]) {
      const files = getAllFiles(dir);
      for (const file of files) {
        try {
          const content = readFileSync(file, "utf-8");
          if (importPattern.test(content)) {
            violations.push(file);
          }
        } catch {
          // ignore
        }
      }
    }

    expect(violations).toEqual([]);
  });
});
