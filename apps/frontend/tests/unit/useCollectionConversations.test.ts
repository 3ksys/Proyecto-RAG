/**
 * useCollectionConversations.test.ts — Strict TDD (RED first).
 *
 * The collection-filtered listing, split OUT of `useConversations` rather than
 * kept as an optional parameter of it. It has no product consumer in this
 * change — the project screen lands later — and is specified now because it is
 * the half that NARROWS: without it the person-scoped listing has no positive
 * control, and a hook that ignored the filter would satisfy "the new
 * conversation appears" exactly like the correct one.
 *
 * The query param name is the backend's own: `GET /conversations` declares
 * `collection_id` (`api/routers/conversations.py`, `list_person_conversations`).
 *
 * Spec: collection-scoped-conversations-hook-is-a-separate-hook (chat-query delta).
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import type { ReactNode } from "react";
import type { Conversation } from "@/types/api";
import { authStore } from "@/stores/authStore";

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

const IN_COL_1: Conversation = {
  id: "conv-col-1",
  title: "En la colección 1",
  updated_at: "2026-08-21T12:00:00Z",
  message_count: 3,
  project_id: null,
};
const IN_COL_2: Conversation = {
  id: "conv-col-2",
  title: "En la colección 2",
  updated_at: "2026-08-20T12:00:00Z",
  message_count: 1,
  project_id: null,
};
const GENERAL_MODE: Conversation = {
  id: "conv-general",
  title: "Modo General, sin colección",
  updated_at: "2026-08-22T12:00:00Z",
  message_count: 2,
  project_id: null,
};

/**
 * A backend stub that HONORS the `collection_id` filter. A stub that returned
 * everything regardless would make the filtered hook and a broken one
 * indistinguishable — the exact vacuous shape this repo has already paid for.
 */
function stubBackend(apiClient: ReturnType<typeof vi.fn>) {
  apiClient.mockImplementation(async (path: string) => {
    const url = new URL(path, "http://test.local");
    const collectionId = url.searchParams.get("collection_id");
    const all = [GENERAL_MODE, IN_COL_1, IN_COL_2];
    const byCollection: Record<string, Conversation[]> = {
      "col-1": [IN_COL_1],
      "col-2": [IN_COL_2],
    };
    return {
      conversations: collectionId ? byCollection[collectionId] ?? [] : all,
    };
  });
}

describe("useCollectionConversations", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    authStore.setState({ accessToken: "tok", claims: null, status: "authed" });
  });

  it("test_use_collection_conversations_returns_only_that_collection", async () => {
    const { apiClient } = await import("@/lib/api/client");
    stubBackend(vi.mocked(apiClient));

    const { useCollectionConversations } = await import(
      "@/lib/api/useCollectionConversations"
    );
    const { result } = renderHook(() => useCollectionConversations("col-1"), {
      wrapper: wrapperFor(makeQueryClient()),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(apiClient).toHaveBeenCalledWith("/conversations?collection_id=col-1");
    expect(result.current.data).toEqual([IN_COL_1]);
  });

  it("test_person_history_is_a_strict_superset_of_the_collection_filtered_list", async () => {
    const { apiClient } = await import("@/lib/api/client");
    stubBackend(vi.mocked(apiClient));

    const queryClient = makeQueryClient();
    const { useConversations } = await import("@/lib/api/useConversations");
    const { useCollectionConversations } = await import(
      "@/lib/api/useCollectionConversations"
    );

    const person = renderHook(() => useConversations(), {
      wrapper: wrapperFor(queryClient),
    });
    const filtered = renderHook(() => useCollectionConversations("col-1"), {
      wrapper: wrapperFor(queryClient),
    });

    await waitFor(() => expect(person.result.current.isSuccess).toBe(true));
    await waitFor(() => expect(filtered.result.current.isSuccess).toBe(true));

    const personIds = (person.result.current.data ?? []).map((c) => c.id);
    const filteredIds = (filtered.result.current.data ?? []).map((c) => c.id);

    expect(personIds).toContain(GENERAL_MODE.id);
    expect(filteredIds).not.toContain(GENERAL_MODE.id);
    for (const id of filteredIds) {
      expect(personIds).toContain(id);
    }
    expect(filteredIds.length).toBeLessThan(personIds.length);
  });

  it("test_person_and_collection_conversation_keys_do_not_collide", async () => {
    const { apiClient } = await import("@/lib/api/client");
    stubBackend(vi.mocked(apiClient));

    const queryClient = makeQueryClient();
    const { useConversations } = await import("@/lib/api/useConversations");
    const { useCollectionConversations } = await import(
      "@/lib/api/useCollectionConversations"
    );

    const person = renderHook(() => useConversations(), {
      wrapper: wrapperFor(queryClient),
    });
    const filtered = renderHook(() => useCollectionConversations("col-1"), {
      wrapper: wrapperFor(queryClient),
    });

    await waitFor(() => expect(person.result.current.isSuccess).toBe(true));
    await waitFor(() => expect(filtered.result.current.isSuccess).toBe(true));

    expect(
      queryClient.getQueryData<Conversation[]>(["conversations", "me"])
    ).toEqual([GENERAL_MODE, IN_COL_1, IN_COL_2]);
    expect(
      queryClient.getQueryData<Conversation[]>([
        "conversations",
        "collection",
        "col-1",
      ])
    ).toEqual([IN_COL_1]);
  });

  it("test_use_collection_conversations_does_not_fetch_without_a_collection_id", async () => {
    const { apiClient } = await import("@/lib/api/client");
    stubBackend(vi.mocked(apiClient));

    const { useCollectionConversations } = await import(
      "@/lib/api/useCollectionConversations"
    );
    const { result } = renderHook(() => useCollectionConversations(""), {
      wrapper: wrapperFor(makeQueryClient()),
    });

    await new Promise((r) => setTimeout(r, 50));

    expect(result.current.isFetching).toBe(false);
    expect(apiClient).not.toHaveBeenCalled();
  });
});
