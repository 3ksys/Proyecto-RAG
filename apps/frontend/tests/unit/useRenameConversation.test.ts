/**
 * useRenameConversation.test.ts — Strict TDD (RED first).
 *
 * Mirrors useDeleteSource.ts (`lib/api/useDeleteSource.ts:69-89`), which
 * invalidates on success. Commits a title PATCH against
 * PATCH /projects/{projectId}/conversations/{conversationId}
 * (figma-conversation-chrome, slice a, unit 3).
 *
 * Spec: use-rename-conversation-hook-commits-title-patch,
 * conversation-mutations-invalidate-sidebar-list-query.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import type { ReactNode } from "react";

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

function makeWrapper(queryClient?: QueryClient) {
  const client =
    queryClient ??
    new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  return function Wrapper({ children }: { children: ReactNode }) {
    return createElement(QueryClientProvider, { client }, children);
  };
}

const MOCK_RENAMED = {
  id: "c-1",
  title: "New title",
  updated_at: "2026-08-21T12:00:00Z",
  message_count: 2,
};

describe("useRenameConversation", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("test_use_rename_conversation_sends_patch_with_trimmed_title", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce(MOCK_RENAMED);

    const { useRenameConversation } = await import(
      "@/lib/api/useRenameConversation"
    );
    const { result } = renderHook(() => useRenameConversation("proj-1"), {
      wrapper: makeWrapper(),
    });

    result.current.mutate({ conversationId: "c-1", title: "  New title  " });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(apiClient).toHaveBeenCalledWith(
      "/projects/proj-1/conversations/c-1",
      expect.objectContaining({
        method: "PATCH",
        body: JSON.stringify({ title: "New title" }),
      })
    );
  });

  it("test_use_rename_conversation_rejects_blank_title_without_a_request", async () => {
    const { apiClient } = await import("@/lib/api/client");

    const { useRenameConversation } = await import(
      "@/lib/api/useRenameConversation"
    );
    const { result } = renderHook(() => useRenameConversation("proj-1"), {
      wrapper: makeWrapper(),
    });

    result.current.mutate({ conversationId: "c-1", title: "   " });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(apiClient).not.toHaveBeenCalled();
  });

  it("test_rename_conversation_success_invalidates_the_whole_conversations_prefix", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce(MOCK_RENAMED);

    const queryClient = new QueryClient({
      defaultOptions: { mutations: { retry: false } },
    });
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const { useRenameConversation } = await import(
      "@/lib/api/useRenameConversation"
    );
    const { result } = renderHook(() => useRenameConversation("p1"), {
      wrapper: makeWrapper(queryClient),
    });

    result.current.mutate({ conversationId: "c-1", title: "New title" });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(invalidateSpy).toHaveBeenCalledWith(
      expect.objectContaining({ queryKey: ["conversations"] })
    );
  });
});
