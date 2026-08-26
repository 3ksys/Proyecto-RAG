/**
 * useShareConversation.test.ts — Strict TDD (RED first).
 *
 * TanStack Query mutation hook for
 * `POST /projects/{projectId}/conversations/{conversationId}/share`
 * (identity-authz-and-areas, design.md D10, R11, task 5.9). Body is
 * `{recipient_user_id}` — a `users.id` (`/users/directory`'s own `id`), never
 * an email or OIDC subject. A 403 means the recipient does not have access to
 * that collection (R11) — this hook does NOT special-case it; the caller
 * (`ShareConversationModal.tsx`) renders R11-specific copy for `.status === 403`.
 *
 * No query invalidation on success: the copy belongs to the RECIPIENT's own
 * conversation list, not the sharer's — nothing in the sharer's own
 * `["conversations", projectId]` cache changes.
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

function makeWrapper() {
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  return function Wrapper({ children }: { children: ReactNode }) {
    return createElement(QueryClientProvider, { client }, children);
  };
}

describe("useShareConversation", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("test_use_share_conversation_posts_recipient_user_id_to_the_share_endpoint", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce({ id: "conv-copy-1" });

    const { useShareConversation } = await import("@/lib/api/useShareConversation");
    const { result } = renderHook(() => useShareConversation("proj-1"), {
      wrapper: makeWrapper(),
    });

    result.current.mutate({ conversationId: "conv-1", recipientUserId: "u-9" });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(apiClient).toHaveBeenCalledWith(
      "/projects/proj-1/conversations/conv-1/share",
      { method: "POST", body: JSON.stringify({ recipient_user_id: "u-9" }) }
    );
    expect(result.current.data).toEqual({ id: "conv-copy-1" });
  });

  it("test_use_share_conversation_relays_403_recipient_lacks_collection_access", async () => {
    const { apiClient, ApiError } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockRejectedValueOnce(new ApiError(403, "Forbidden"));

    const { useShareConversation } = await import("@/lib/api/useShareConversation");
    const { result } = renderHook(() => useShareConversation("proj-1"), {
      wrapper: makeWrapper(),
    });

    result.current.mutate({ conversationId: "conv-1", recipientUserId: "u-9" });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect((result.current.error as InstanceType<typeof ApiError>).status).toBe(403);
  });
});
