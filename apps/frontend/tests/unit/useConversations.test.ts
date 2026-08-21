/**
 * useConversations.test.ts — Strict TDD (RED first).
 *
 * Mirrors useSources.ts (`lib/api/useSources.ts:24-36`). Fetches the
 * conversation list for the active project so the sidebar's
 * `tipo=Agente de Soporte` variant can render it
 * (figma-conversation-chrome, slice a, unit 2).
 *
 * Spec: use-conversations-list-hook-for-sidebar.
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

const MOCK_CONVERSATIONS: Conversation[] = [
  {
    id: "conv-1",
    title: "Acordes de guitarra",
    updated_at: "2026-08-21T12:00:00Z",
    message_count: 3,
  },
  {
    id: "conv-2",
    title: "Untitled conversation",
    updated_at: "2026-08-20T09:00:00Z",
    message_count: 1,
  },
];

describe("useConversations", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("test_use_conversations_fetches_list_for_active_project", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce({ conversations: MOCK_CONVERSATIONS });

    const { useConversations } = await import("@/lib/api/useConversations");
    const { result } = renderHook(() => useConversations("proj-1"), {
      wrapper: makeWrapper(),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(apiClient).toHaveBeenCalledWith("/projects/proj-1/conversations");
    expect(result.current.data).toEqual(MOCK_CONVERSATIONS);
  });

  it("test_use_conversations_disabled_without_active_project_id", async () => {
    const { apiClient } = await import("@/lib/api/client");

    const { useConversations } = await import("@/lib/api/useConversations");
    const { result } = renderHook(() => useConversations(null), {
      wrapper: makeWrapper(),
    });

    await new Promise((r) => setTimeout(r, 50));

    expect(result.current.isPending).toBe(true);
    expect(result.current.isFetching).toBe(false);
    expect(apiClient).not.toHaveBeenCalled();
  });
});
