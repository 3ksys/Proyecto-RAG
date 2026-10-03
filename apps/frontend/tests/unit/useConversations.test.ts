/**
 * useConversations.test.ts — Strict TDD (RED first).
 *
 * PR3c, the conversation identity axis: the sidebar history is PER PERSON, not
 * per collection. `/query` creates every conversation with `collection_id IS
 * NULL`, so a collection-filtered listing cannot contain the row the user just
 * created — with cache or without it. The hook therefore calls the non-nested
 * `GET /conversations` and keys on `["conversations", "me"]`.
 *
 * Spec: use-conversations-list-hook-for-sidebar (chat-query delta).
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import type { ReactNode } from "react";
import type { Conversation } from "@/types/api";
import { authStore } from "@/stores/authStore";
import { collectionStore } from "@/stores/collectionStore";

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

function makeQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
}

function wrapperFor(queryClient: QueryClient) {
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
    project_id: null,
    scope_kind: "general",
    scope_entries: [],
    access_state: "ok",
  },
  {
    id: "conv-2",
    title: "Untitled conversation",
    updated_at: "2026-08-20T09:00:00Z",
    message_count: 1,
    project_id: null,
    scope_kind: "general",
    scope_entries: [],
    access_state: "ok",
  },
];

describe("useConversations", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    authStore.setState({ accessToken: "tok", claims: null, status: "authed" });
    collectionStore.setState({ activeCollectionId: null });
  });

  it("test_use_conversations_fetches_the_person_scoped_history", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce({ conversations: MOCK_CONVERSATIONS });

    const { useConversations } = await import("@/lib/api/useConversations");
    const { result } = renderHook(() => useConversations(), {
      wrapper: wrapperFor(makeQueryClient()),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(apiClient).toHaveBeenCalledWith("/conversations");
    expect(result.current.data).toEqual(MOCK_CONVERSATIONS);
  });

  // Negative control of the test above: without it, an implementation building
  // `/collections/undefined/conversations` satisfies "apiClient was called" and
  // fails in production exactly the way this change exists to fix.
  //
  // VACUOUS-GUARD FIX (adr-040-rename-restante): after the projects->collections
  // rename, `/collections/` — not `/projects/` — is the real collection-scoped
  // prefix. Asserting against the old literal would pass trivially forever
  // (this hook never built that string, before or after the rename), silently
  // stopping being a regression guard. The property that survives is "the
  // sidebar history hook never leaks the active collection into the request
  // URL"; the body below re-proves it against the CURRENT collection prefix.
  it("test_use_conversations_never_requests_a_collection_scoped_url", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValue({ conversations: MOCK_CONVERSATIONS });

    const { useConversations } = await import("@/lib/api/useConversations");

    // With no active collection...
    const first = renderHook(() => useConversations(), {
      wrapper: wrapperFor(makeQueryClient()),
    });
    await waitFor(() => expect(first.result.current.isSuccess).toBe(true));

    // ...and with one.
    collectionStore.setState({ activeCollectionId: "col-1" });
    const second = renderHook(() => useConversations(), {
      wrapper: wrapperFor(makeQueryClient()),
    });
    await waitFor(() => expect(second.result.current.isSuccess).toBe(true));

    const urls = vi.mocked(apiClient).mock.calls.map((call) => String(call[0]));
    expect(urls.length).toBeGreaterThan(0);
    for (const url of urls) {
      expect(url).not.toContain("/collections/");
    }
  });

  it("test_use_conversations_key_is_person_scoped_not_project_scoped", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValue({ conversations: MOCK_CONVERSATIONS });

    const queryClient = makeQueryClient();
    const { useConversations } = await import("@/lib/api/useConversations");

    collectionStore.setState({ activeCollectionId: "col-1" });
    const { result, rerender } = renderHook(() => useConversations(), {
      wrapper: wrapperFor(queryClient),
    });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    collectionStore.setState({ activeCollectionId: "col-2" });
    rerender();
    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    const keys = queryClient
      .getQueryCache()
      .getAll()
      .map((query) => query.queryKey);
    expect(keys).toEqual([["conversations", "me"]]);
    expect(
      queryClient.getQueryData<Conversation[]>(["conversations", "me"])
    ).toEqual(MOCK_CONVERSATIONS);
  });

  it("test_use_conversations_does_not_fetch_without_an_authenticated_session", async () => {
    const { apiClient } = await import("@/lib/api/client");
    authStore.setState({ accessToken: null, claims: null, status: "anon" });

    const { useConversations } = await import("@/lib/api/useConversations");
    const { result } = renderHook(() => useConversations(), {
      wrapper: wrapperFor(makeQueryClient()),
    });

    await new Promise((r) => setTimeout(r, 50));

    // An unresolved session is a THIRD state: neither loaded nor
    // resolved-and-empty. `data` must stay undefined, not become [].
    expect(result.current.isPending).toBe(true);
    expect(result.current.isFetching).toBe(false);
    expect(result.current.data).toBeUndefined();
    expect(apiClient).not.toHaveBeenCalled();
  });
});
