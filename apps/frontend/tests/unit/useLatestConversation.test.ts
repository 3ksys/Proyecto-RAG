/**
 * useLatestConversation.test.ts — Strict TDD (RED first).
 *
 * PR3c, the conversation identity axis: the most recent conversation of a
 * PERSON, resolved via the non-nested `GET /conversations?limit=1` and keyed
 * `["conversations", "me", "latest"]`. It takes no `projectId`, for the same
 * reason the history does not: the person's most recent conversation may belong
 * to another area or to General mode, and a collection-filtered listing makes it
 * unresolvable.
 *
 * Spec: bare-chat-resumes-latest-conversation (chat-query delta).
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

/** C1 is older than C2 — the server orders `updated_at DESC`, so C2 comes first. */
const C2_MOST_RECENT: Conversation = {
  id: "conv-2",
  title: "Most recent conversation",
  updated_at: "2026-08-21T12:00:00Z",
  message_count: 4,
  project_id: null,
  scope_kind: "general",
  scope_entries: [],
  access_state: "ok",
};

describe("useLatestConversation", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    authStore.setState({ accessToken: "tok", claims: null, status: "authed" });
    collectionStore.setState({ activeCollectionId: null });
  });

  it("test_bare_chat_resumes_the_latest_person_scoped_conversation", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce({ conversations: [C2_MOST_RECENT] });

    const { useLatestConversation } = await import(
      "@/lib/api/useLatestConversation"
    );
    const queryClient = makeQueryClient();
    const { result } = renderHook(() => useLatestConversation(), {
      wrapper: wrapperFor(queryClient),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(apiClient).toHaveBeenCalledWith("/conversations?limit=1");
    expect(result.current.data).toEqual(C2_MOST_RECENT);
    expect(
      queryClient
        .getQueryCache()
        .getAll()
        .map((query) => query.queryKey)
    ).toEqual([["conversations", "me", "latest"]]);
  });

  // The scenario that fails silently today: with a collection-filtered listing a
  // General conversation is never a candidate, and `/chat` falls into `empty`
  // while the person demonstrably has history.
  it("test_latest_conversation_can_be_a_general_mode_conversation", async () => {
    const generalMode: Conversation = {
      id: "conv-general",
      title: "Consulta en modo General",
      updated_at: "2026-08-22T08:00:00Z",
      message_count: 2,
      project_id: null,
      scope_kind: "general",
      scope_entries: [],
      access_state: "ok",
    };
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce({ conversations: [generalMode] });

    collectionStore.setState({ activeCollectionId: "col-1" });

    const { useLatestConversation } = await import(
      "@/lib/api/useLatestConversation"
    );
    const { result } = renderHook(() => useLatestConversation(), {
      wrapper: wrapperFor(makeQueryClient()),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    // Resolved even though it belongs to no collection, and the request carried
    // no collection segment that could have excluded it.
    //
    // VACUOUS-GUARD FIX (adr-040-rename-restante): `/collections/` — not the
    // pre-rename `/projects/` — is the real collection prefix now; the old
    // literal would never appear in any URL this hook builds, rename or not.
    expect(result.current.data).toEqual(generalMode);
    const urls = vi.mocked(apiClient).mock.calls.map((call) => String(call[0]));
    for (const url of urls) {
      expect(url).not.toContain("/collections/");
    }
  });

  it("test_use_latest_conversation_returns_null_when_list_is_empty", async () => {
    const { apiClient } = await import("@/lib/api/client");
    vi.mocked(apiClient).mockResolvedValueOnce({ conversations: [] });

    const { useLatestConversation } = await import(
      "@/lib/api/useLatestConversation"
    );
    const { result } = renderHook(() => useLatestConversation(), {
      wrapper: wrapperFor(makeQueryClient()),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(result.current.data).toBeNull();
  });

  it("test_use_latest_conversation_does_not_fetch_without_an_authenticated_session", async () => {
    const { apiClient } = await import("@/lib/api/client");
    authStore.setState({ accessToken: null, claims: null, status: "anon" });

    const { useLatestConversation } = await import(
      "@/lib/api/useLatestConversation"
    );
    const { result } = renderHook(() => useLatestConversation(), {
      wrapper: wrapperFor(makeQueryClient()),
    });

    await new Promise((r) => setTimeout(r, 50));

    expect(result.current.isPending).toBe(true);
    expect(result.current.isFetching).toBe(false);
    expect(apiClient).not.toHaveBeenCalled();
  });
});
