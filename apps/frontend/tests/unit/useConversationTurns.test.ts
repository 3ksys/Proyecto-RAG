/**
 * useConversationTurns.test.ts — Strict TDD (RED first).
 *
 * Mirrors useSources.ts (`lib/api/useSources.ts:24-36`): a plain useQuery
 * over a GET endpoint, no mutation.
 *
 * `conversationTurnsQueryOptions` (chat-url-canonicalization) is the SAME key +
 * queryFn the hook itself consumes, exported so an imperative caller
 * (`queryClient.prefetchQuery` in `app/(app)/chat/page.tsx`) warms the exact cache
 * entry this hook reads. The last test below proves that by cache identity, not by
 * comparing two literals — the anti-flash guarantee of the canonicalizing
 * navigation depends on the two keys being the same entry, so a drift between them
 * must fail here rather than surface as a loading flash in a browser.
 *
 * Spec: conversation-turns-load-from-server-on-mount,
 *       new-chat-url-is-canonicalized-after-first-answer.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import type { ReactNode } from "react";
import type { ConversationDetail } from "@/types/api";

vi.mock("@/lib/api/client", () => ({
  apiClient: vi.fn(),
  ApiError: class ApiError extends Error {
    status: number;
    detail: string;
    type: string;
    title?: string;
    constructor(status: number, detail: string, type = "about:blank", title?: string) {
      super(`HTTP ${status}: ${detail}`);
      this.name = "ApiError";
      this.status = status;
      this.detail = detail;
      this.type = type;
      this.title = title;
    }
  },
}));

function makeWrapper() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  return function Wrapper({ children }: { children: ReactNode }) {
    return createElement(QueryClientProvider, { client: queryClient }, children);
  };
}

const MOCK_DETAIL: ConversationDetail = {
  id: "conv-1",
  title: "First conversation",
  updated_at: "2026-08-21T00:01:00Z",
  access_state: "ok",
  scope: { kind: "general", entries: [] },
  turns: [
    {
      id: "turn-1",
      hidden: false,
      feedback: null,
      turn_index: 0,
      question: "¿qué es un acorde?",
      answer: "Un acorde es un conjunto de notas.",
      confidence: 0.82,
      retrieval_agreement: 0.82,
      sources: [{ source_url: "s3://bucket/doc.pdf", chunk_index: 1 }],
      usage: null,
      created_at: "2026-08-21T00:00:00Z",
    },
  ],
};

describe("useConversationTurns", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("test_use_conversation_turns_fetches_and_exposes_conversation_detail", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce(MOCK_DETAIL);

    const { useConversationTurns } = await import(
      "@/lib/api/useConversationTurns"
    );
    const { result } = renderHook(
      () => useConversationTurns("conv-1"),
      { wrapper: makeWrapper() }
    );

    await waitFor(() => expect(result.current.isLoading).toBe(false));

    expect(result.current.data).toEqual(MOCK_DETAIL);
    expect(apiClient).toHaveBeenCalledWith("/conversations/conv-1");
    // A3: the URL MUST NOT carry a collection segment. Asserting the exact
    // string already covers it, and this second assertion says WHY out loud so
    // a future edit that reintroduces `/collections/` reads as a regression
    // rather than as a fixture detail.
    //
    // VACUOUS-GUARD FIX (adr-040-rename-restante): `/collections/` is the real
    // collection prefix post-rename (it used to be `/projects/`, which is now
    // a personal-project frontend route, never a collection URL) — checking
    // the old literal here would pass no matter what this hook built.
    expect(vi.mocked(apiClient).mock.calls[0][0]).not.toContain("/collections/");
  });

  it("test_use_conversation_turns_disabled_when_conversation_id_is_null", async () => {
    const { apiClient } = await import("@/lib/api/client");

    const { useConversationTurns } = await import(
      "@/lib/api/useConversationTurns"
    );
    const { result } = renderHook(
      () => useConversationTurns(null),
      { wrapper: makeWrapper() }
    );

    await new Promise((r) => setTimeout(r, 50));

    expect(result.current.isPending).toBe(true);
    expect(result.current.isFetching).toBe(false);
    expect(apiClient).not.toHaveBeenCalled();
  });

  // -------------------------------------------------------------------------
  // chat-url-canonicalization — the shared query-options factory
  // -------------------------------------------------------------------------

  it("test_conversation_turns_query_options_request_the_same_endpoint_as_the_hook", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce(MOCK_DETAIL);

    const { conversationTurnsQueryOptions } = await import(
      "@/lib/api/useConversationTurns"
    );

    const options = conversationTurnsQueryOptions("conv-1");
    expect(options.queryKey).toEqual(["conversation", "conv-1"]);

    await expect(options.queryFn()).resolves.toEqual(MOCK_DETAIL);
    expect(apiClient).toHaveBeenCalledWith("/conversations/conv-1");
  });

  it("test_prefetching_with_the_query_options_warms_the_exact_entry_the_hook_reads", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValue(MOCK_DETAIL);

    const { useConversationTurns, conversationTurnsQueryOptions } = await import(
      "@/lib/api/useConversationTurns"
    );

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    function Wrapper({ children }: { children: ReactNode }) {
      return createElement(QueryClientProvider, { client: queryClient }, children);
    }

    // An imperative prefetch, exactly as `chat/page.tsx` performs it before the
    // canonicalizing `router.replace`.
    await queryClient.prefetchQuery(
      conversationTurnsQueryOptions("conv-1")
    );

    // The remounted panel's hook must find that entry ALREADY populated. `isLoading`
    // false on the very first render is the whole anti-flash guarantee: a cold cache
    // here is the loading state that would replace the answer the user is reading.
    const { result } = renderHook(() => useConversationTurns("conv-1"), {
      wrapper: Wrapper,
    });

    expect(result.current.isLoading).toBe(false);
    expect(result.current.data).toEqual(MOCK_DETAIL);
  });
});
