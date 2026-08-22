/**
 * useDeleteConversation.test.ts — Strict TDD (RED first).
 *
 * Tests: DELETE /projects/{projectId}/conversations/{conversationId} via apiClient.
 * Mirrors useDeleteSource.ts's invalidate-on-success shape, with ONE deliberate
 * divergence backed by the router's own docstring
 * (`api/routers/conversations.py::delete_conversation`): "Not idempotent BY DESIGN:
 * a second DELETE of an already-deleted conversation is 404, never a second 204. A
 * future UI exposing this MUST treat 404 as success." So a 404 here resolves the
 * mutation instead of rejecting it — unlike useDeleteSource, where a 404 is a real,
 * surfaced failure.
 *
 * F.25 (conversation chevron/kebab menu) — delete capability wiring.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import type { ReactNode } from "react";

vi.mock("@/lib/api/client", () => {
  class ApiTimeoutError extends Error {
    readonly timeout = true as const;
    timeoutMs: number;
    constructor(timeoutMs: number) {
      super(`Request timed out after ${timeoutMs}ms`);
      this.name = "ApiTimeoutError";
      this.timeoutMs = timeoutMs;
    }
  }
  return {
    apiClient: vi.fn(),
    DEFAULT_TIMEOUT_MS: 10_000,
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
    ApiTimeoutError,
    isTimeoutError: (e: unknown): e is InstanceType<typeof ApiTimeoutError> =>
      e instanceof ApiTimeoutError,
  };
});

function makeWrapper(queryClient?: QueryClient) {
  const client =
    queryClient ?? new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  return function Wrapper({ children }: { children: ReactNode }) {
    return createElement(QueryClientProvider, { client }, children);
  };
}

describe("useDeleteConversation — HTTP contract", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("test_use_delete_conversation_calls_delete_on_correct_path", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce(undefined);

    const { useDeleteConversation } = await import("@/lib/api/useDeleteConversation");
    const { result } = renderHook(() => useDeleteConversation("proj-1"), {
      wrapper: makeWrapper(),
    });

    result.current.mutate({ conversationId: "c-1" });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(apiClient).toHaveBeenCalledWith(
      "/projects/proj-1/conversations/c-1",
      expect.objectContaining({ method: "DELETE" })
    );
  });

  it("test_delete_conversation_success_invalidates_conversations_query", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce(undefined);

    const queryClient = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const { useDeleteConversation } = await import("@/lib/api/useDeleteConversation");
    const { result } = renderHook(() => useDeleteConversation("p1"), {
      wrapper: makeWrapper(queryClient),
    });

    result.current.mutate({ conversationId: "c-1" });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(invalidateSpy).toHaveBeenCalledWith(
      expect.objectContaining({ queryKey: ["conversations", "p1"] })
    );
  });

  // The backend docstring's explicit MUST: a 404 (already gone) resolves as success.
  it("test_delete_conversation_404_resolves_as_success_and_invalidates", async () => {
    const { apiClient, ApiError } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockRejectedValueOnce(new ApiError(404, "Conversation not found."));

    const queryClient = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const { useDeleteConversation } = await import("@/lib/api/useDeleteConversation");
    const { result } = renderHook(() => useDeleteConversation("p1"), {
      wrapper: makeWrapper(queryClient),
    });

    result.current.mutate({ conversationId: "c-1" });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.isError).toBe(false);
    expect(invalidateSpy).toHaveBeenCalledWith(
      expect.objectContaining({ queryKey: ["conversations", "p1"] })
    );
  });

  // 409 (lock timeout, or a turn committed mid-delete) is retryable — surfaced as a
  // real error, list left untouched (mirrors useDeleteSource's D13 for any non-404
  // failure: an errored row must stay visible so a retry can target the same id).
  it("test_delete_conversation_409_does_not_invalidate_and_surfaces_status", async () => {
    const { apiClient, ApiError } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockRejectedValueOnce(
      new ApiError(409, "Timed out waiting for a concurrent operation to finish.")
    );

    const queryClient = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const { useDeleteConversation } = await import("@/lib/api/useDeleteConversation");
    const { result } = renderHook(() => useDeleteConversation("p1"), {
      wrapper: makeWrapper(queryClient),
    });

    result.current.mutate({ conversationId: "c-1" });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect((result.current.error as { status?: number } | null)?.status).toBe(409);
    expect(invalidateSpy).not.toHaveBeenCalled();
  });

  // A client-side timeout's outcome is unknown (the transaction may have committed
  // anyway) — mirrors useDeleteSource's D5: invalidate as a targeted refetch, never a
  // retry, and still surface the error (isTimeout) so the caller shows non-committal copy.
  it("test_delete_conversation_timeout_invalidates_and_surfaces_as_error", async () => {
    const { apiClient, ApiTimeoutError } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockRejectedValueOnce(new ApiTimeoutError(10_000));

    const queryClient = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    const { useDeleteConversation } = await import("@/lib/api/useDeleteConversation");
    const { result } = renderHook(() => useDeleteConversation("p1"), {
      wrapper: makeWrapper(queryClient),
    });

    result.current.mutate({ conversationId: "c-1" });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect((result.current.error as { timeout?: boolean } | null)?.timeout).toBe(true);
    expect(invalidateSpy).toHaveBeenCalledWith(
      expect.objectContaining({ queryKey: ["conversations", "p1"] })
    );
  });
});
