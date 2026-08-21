/**
 * useLatestConversation.test.ts — Strict TDD (RED first).
 *
 * Mirrors useSources.ts (`lib/api/useSources.ts:24-36`). Resolves the most
 * recently updated conversation for a project via
 * GET /projects/{projectId}/conversations?limit=1 so a bare `/chat` visit
 * (no explicit conversationId) can resume it.
 *
 * Spec: bare-chat-resumes-latest-conversation.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import type { ReactNode } from "react";
import type { Conversation } from "@/types/api";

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

const MOCK_LATEST: Conversation = {
  id: "conv-2",
  title: "Most recent conversation",
  updated_at: "2026-08-21T12:00:00Z",
  message_count: 4,
};

describe("useLatestConversation", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("test_use_latest_conversation_returns_first_item_from_limit_one_list", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce({ conversations: [MOCK_LATEST] });

    const { useLatestConversation } = await import(
      "@/lib/api/useLatestConversation"
    );
    const { result } = renderHook(() => useLatestConversation("proj-1"), {
      wrapper: makeWrapper(),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(result.current.data).toEqual(MOCK_LATEST);
    expect(apiClient).toHaveBeenCalledWith(
      "/projects/proj-1/conversations?limit=1"
    );
  });

  it("test_use_latest_conversation_returns_null_when_list_is_empty", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce({ conversations: [] });

    const { useLatestConversation } = await import(
      "@/lib/api/useLatestConversation"
    );
    const { result } = renderHook(() => useLatestConversation("proj-empty"), {
      wrapper: makeWrapper(),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(result.current.data).toBeNull();
  });

  it("test_use_latest_conversation_disabled_when_no_project_id", async () => {
    const { apiClient } = await import("@/lib/api/client");

    const { useLatestConversation } = await import(
      "@/lib/api/useLatestConversation"
    );
    const { result } = renderHook(() => useLatestConversation(null), {
      wrapper: makeWrapper(),
    });

    await new Promise((r) => setTimeout(r, 50));

    expect(result.current.isPending).toBe(true);
    expect(result.current.isFetching).toBe(false);
    expect(apiClient).not.toHaveBeenCalled();
  });
});
