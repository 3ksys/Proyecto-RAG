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
        project_id: "p1",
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
          project_id: "p1",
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
  it("test_query_knowledge_success_invalidates_conversations_query", async () => {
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
        project_id: "p1",
        question: "¿qué es un acorde?",
        conversation_id: null,
      });
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(invalidateSpy).toHaveBeenCalledWith(
      expect.objectContaining({ queryKey: ["conversations", "p1"] })
    );
  });

  // Task 4.4 — the prefix invalidation MUST reach useLatestConversation's
  // cached query (["conversations", projectId, "latest"]) too, under
  // TanStack Query's default non-exact key matching. This asserts through
  // the real onSuccess call site (useQueryKnowledge's own invalidation),
  // never by calling invalidateQueries directly — a direct call would only
  // prove TanStack's own prefix matching and pass vacuously regardless of
  // whether useQueryKnowledge invalidates anything at all.
  it("test_conversations_prefix_invalidation_reaches_latest_query", async () => {
    vi.mocked(apiClient).mockResolvedValueOnce(MOCK_RESPONSE);

    const queryClient = new QueryClient({
      defaultOptions: { mutations: { retry: false } },
    });
    queryClient.setQueryData(["conversations", "p1", "latest"], {
      id: "conv-1",
      title: "Existing conversation",
      updated_at: "2026-08-21T10:00:00Z",
      message_count: 1,
    });

    const { result } = renderHook(() => useQueryKnowledge(), {
      wrapper: makeWrapper(queryClient),
    });

    await act(async () => {
      result.current.mutate({
        project_id: "p1",
        question: "¿qué es un acorde?",
        conversation_id: null,
      });
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(
      queryClient.getQueryState(["conversations", "p1", "latest"])?.isInvalidated
    ).toBe(true);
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
        project_id: "p1",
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
        project_id: "p1",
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
        project_id: "p1",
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
          project_id: "p1",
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
        project_id: "p1",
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
          project_id: "p1",
          question: "¿y después?",
          top_k: 10,
          conversation_id: "conv-1",
        }),
      },
      expect.any(Number)
    );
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
