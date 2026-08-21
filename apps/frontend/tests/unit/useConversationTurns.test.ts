/**
 * useConversationTurns.test.ts — Strict TDD (RED first).
 *
 * Mirrors useSources.ts (`lib/api/useSources.ts:24-36`): a plain useQuery
 * over a GET endpoint, no mutation.
 *
 * Spec: conversation-turns-load-from-server-on-mount.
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
  turns: [
    {
      id: "turn-1",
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
      () => useConversationTurns("proj-1", "conv-1"),
      { wrapper: makeWrapper() }
    );

    await waitFor(() => expect(result.current.isLoading).toBe(false));

    expect(result.current.data).toEqual(MOCK_DETAIL);
    expect(apiClient).toHaveBeenCalledWith(
      "/projects/proj-1/conversations/conv-1"
    );
  });

  it("test_use_conversation_turns_disabled_when_conversation_id_is_null", async () => {
    const { apiClient } = await import("@/lib/api/client");

    const { useConversationTurns } = await import(
      "@/lib/api/useConversationTurns"
    );
    const { result } = renderHook(
      () => useConversationTurns("proj-1", null),
      { wrapper: makeWrapper() }
    );

    await new Promise((r) => setTimeout(r, 50));

    expect(result.current.isPending).toBe(true);
    expect(result.current.isFetching).toBe(false);
    expect(apiClient).not.toHaveBeenCalled();
  });
});
