/**
 * useQueryKnowledge.test.ts — Strict TDD (RED first)
 *
 * Spec: use-query-knowledge-mutation-solo-en-lib-api
 * Tests:
 *   test_use_query_knowledge_posts_to_query_with_correct_body
 *   test_use_query_knowledge_is_pending_during_request
 *   test_no_component_imports_api_client_directly
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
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

import { apiClient } from "@/lib/api/client";
import { useQueryKnowledge } from "@/lib/api/useQueryKnowledge";
import type { QueryResponse } from "@/types/api";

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
};

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("useQueryKnowledge", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("test_use_query_knowledge_posts_to_query_with_correct_body", async () => {
    vi.mocked(apiClient).mockResolvedValueOnce(MOCK_RESPONSE);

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

    expect(apiClient).toHaveBeenCalledWith(
      "/query",
      {
        method: "POST",
        body: JSON.stringify({
          scope_kind: "general",
          question: "¿qué es un acorde?",
          top_k: 10,
          conversation_id: null,
        }),
      },
      expect.any(Number)
    );
  });

  // figma-conversation-chrome, slice a, unit 4 — conversation-mutations-
  // invalidate-sidebar-list-query. Before this test, invalidateQueries
  // existed only for ["sources", ...] keys anywhere in the tree
  // (useDeleteSource.ts:81,85, useUploadSource.ts:107,111); a brand-new
  // conversation never reached the sidebar without this.
  it("test_query_knowledge_success_invalidates_the_whole_conversations_prefix", async () => {
    vi.mocked(apiClient).mockResolvedValueOnce(MOCK_RESPONSE);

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
  // cached query (["conversations", projectId, "latest"]) too, under
  // TanStack Query's default non-exact key matching. This asserts through
  // the real onSuccess call site (useQueryKnowledge's own invalidation),
  // never by calling invalidateQueries directly — a direct call would only
  // prove TanStack's own prefix matching and pass vacuously regardless of
  // whether useQueryKnowledge invalidates anything at all.
  it("test_conversations_prefix_invalidation_reaches_latest_and_filtered_lists", async () => {
    vi.mocked(apiClient).mockResolvedValueOnce(MOCK_RESPONSE);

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
  it("test_use_query_knowledge_passes_query_timeout_ms_to_api_client", async () => {
    const { QUERY_TIMEOUT_MS } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce(MOCK_RESPONSE);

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
    // Return a promise that never resolves — keeps mutation in pending state
    let resolveRequest!: (v: QueryResponse) => void;
    const pendingPromise = new Promise<QueryResponse>((res) => {
      resolveRequest = res;
    });
    vi.mocked(apiClient).mockReturnValueOnce(pendingPromise);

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

    // Cleanup — resolve to avoid memory leak in test runner
    resolveRequest(MOCK_RESPONSE);
  });

  // figma-conversation-domain, slice b, task 1.10 —
  // query-request-response-carries-conversation-and-message-id
  it("test_use_query_knowledge_sends_conversation_id_null_for_new_conversation", async () => {
    vi.mocked(apiClient).mockResolvedValueOnce(MOCK_RESPONSE);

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

    expect(apiClient).toHaveBeenCalledWith(
      "/query",
      {
        method: "POST",
        body: JSON.stringify({
          scope_kind: "general",
          question: "¿qué es un acorde?",
          top_k: 10,
          conversation_id: null,
        }),
      },
      expect.any(Number)
    );
  });

  it("test_follow_up_question_reuses_active_conversation_id", async () => {
    vi.mocked(apiClient).mockResolvedValueOnce(MOCK_RESPONSE);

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

    expect(apiClient).toHaveBeenCalledWith(
      "/query",
      {
        method: "POST",
        body: JSON.stringify({
          scope_kind: "general",
          question: "¿y después?",
          top_k: 10,
          conversation_id: "conv-1",
        }),
      },
      expect.any(Number)
    );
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
    vi.mocked(apiClient).mockReturnValueOnce(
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
    vi.mocked(apiClient).mockResolvedValueOnce(MOCK_RESPONSE);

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

    const [, init] = vi.mocked(apiClient).mock.calls[0] as [string, RequestInit, number];
    const body = JSON.parse(init.body as string);
    expect(body.scope_kind).toBe("general");
  });

  it("test_query_body_does_not_carry_a_scalar_collection_id", async () => {
    vi.mocked(apiClient).mockResolvedValueOnce(MOCK_RESPONSE);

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

    const [, init] = vi.mocked(apiClient).mock.calls[0] as [string, RequestInit, number];
    const body = JSON.parse(init.body as string);
    // `collection_id` is still a mutation INPUT (it keys the cache and identifies the
    // issuing project for a late answer) — it is not a request FIELD.
    expect(Object.keys(body).sort()).toEqual(
      ["conversation_id", "question", "scope_kind", "top_k"].sort()
    );
  });

  // -------------------------------------------------------------------------
  // RELI-001 — line 183's `resolvedScopeKind === "area" ? { area_id } : {}`
  // is the ONLY place in the frontend that builds `/query`'s body, and until
  // now nothing exercised it with `scope_kind: "area"` against the REAL
  // `mutationFn` (every component test mocks this hook entirely). These two
  // are a deliberate PAIR, same shape as the "general" pair above (`test_
  // query_body_declares_general_scope_explicitly` / `test_query_body_does_
  // not_carry_a_scalar_collection_id`): one asserts what an Area query DOES
  // send, the other asserts what a General query does NOT send even when the
  // caller (incorrectly) also passes an `area_id`. Together they kill both
  // directions of the line-183 mutation this unit's correction brief names:
  // inverting the condition to `!== "area"` fails the first (an Area body
  // would lose `area_id`) and fails the second (a General body would gain
  // one); deleting the ternary and always sending `area_id` fails the second
  // alone.
  // -------------------------------------------------------------------------

  it("test_query_body_sends_area_id_when_scope_kind_is_area", async () => {
    vi.mocked(apiClient).mockResolvedValueOnce(MOCK_RESPONSE);

    const { result } = renderHook(() => useQueryKnowledge(), {
      wrapper: makeWrapper(),
    });

    await act(async () => {
      result.current.mutate({
        collection_id: "p1",
        question: "¿qué cubre esta área?",
        conversation_id: null,
        scope_kind: "area",
        area_id: "area-1",
      });
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    const [, init] = vi.mocked(apiClient).mock.calls[0] as [string, RequestInit, number];
    const body = JSON.parse(init.body as string);
    expect(body.scope_kind).toBe("area");
    expect(body.area_id).toBe("area-1");
  });

  it("test_query_body_omits_area_id_for_general_scope_even_if_the_caller_passed_one", async () => {
    vi.mocked(apiClient).mockResolvedValueOnce(MOCK_RESPONSE);

    const { result } = renderHook(() => useQueryKnowledge(), {
      wrapper: makeWrapper(),
    });

    await act(async () => {
      result.current.mutate({
        collection_id: "p1",
        question: "q",
        conversation_id: null,
        scope_kind: "general",
        // A caller bug per QueryInput.area_id's own docstring — the hook must
        // not let it leak into the request body regardless.
        area_id: "area-should-not-travel",
      });
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    const [, init] = vi.mocked(apiClient).mock.calls[0] as [string, RequestInit, number];
    const body = JSON.parse(init.body as string);
    expect(body.scope_kind).toBe("general");
    expect(body).not.toHaveProperty("area_id");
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
    const importPattern = /^import\s+.*from\s+['"][@./]*lib\/api\/client['"]/m;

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
