/**
 * useProjectConversations.test.ts — Strict TDD (RED first). PR6.
 *
 * The PERSONAL-PROJECT-filtered conversation listing: the data half of the
 * project detail screen. A hook of its own, exactly like
 * `useCollectionConversations`, and for the reason `useConversations`'s own
 * header spells out — an optional filter parameter on the person-scoped hook
 * would let a call site keep narrowing the sidebar, so the bug would survive
 * the fix.
 *
 * The query param name is the backend's own: `GET /conversations` declares
 * `project_id` (`api/routers/conversations.py`, `list_person_conversations`),
 * a SECOND axis that composes with `collection_id` rather than replacing it.
 *
 * THE STUB HONORS THE FILTER, ON PURPOSE. A stub that returned everything
 * regardless would make the filtered hook and a hook that ignores the filter
 * indistinguishable — the vacuous shape this repo has already paid for.
 *
 * Spec: personal-projects §el-par-que-uc-p3-necesita-viaja-en-la-respuesta,
 * point 2 ("el conjunto de conversaciones de un proyecto MUST ser obtenible en
 * UNA peticion acotada por ese proyecto").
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

const IN_PROJECT: Conversation = {
  id: "conv-in-project",
  title: "Agrupada en el proyecto",
  updated_at: "2026-09-01T12:00:00Z",
  message_count: 4,
  project_id: "pp-1",
};
const IN_OTHER_PROJECT: Conversation = {
  id: "conv-other-project",
  title: "Agrupada en otro proyecto",
  updated_at: "2026-08-30T12:00:00Z",
  message_count: 2,
  project_id: "pp-2",
};
const UNGROUPED: Conversation = {
  id: "conv-ungrouped",
  title: "Sin agrupar",
  updated_at: "2026-09-02T12:00:00Z",
  message_count: 1,
  project_id: null,
};

/** A backend stub that HONORS the `project_id` filter. */
function stubBackend(apiClient: ReturnType<typeof vi.fn>) {
  apiClient.mockImplementation(async (path: string) => {
    const url = new URL(path, "http://test.local");
    const projectId = url.searchParams.get("project_id");
    const all = [UNGROUPED, IN_PROJECT, IN_OTHER_PROJECT];
    return {
      conversations: projectId
        ? all.filter((c) => c.project_id === projectId)
        : all,
    };
  });
}

describe("useProjectConversations", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    authStore.setState({ accessToken: "tok", claims: null, status: "authed" });
  });

  it("test_use_project_conversations_requests_the_project_scoped_list", async () => {
    const { apiClient } = await import("@/lib/api/client");
    stubBackend(vi.mocked(apiClient));

    const { useProjectConversations } = await import(
      "@/lib/api/useProjectConversations"
    );
    const { result } = renderHook(() => useProjectConversations("pp-1"), {
      wrapper: wrapperFor(makeQueryClient()),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(apiClient).toHaveBeenCalledWith("/conversations?project_id=pp-1");
    expect(result.current.data).toEqual([IN_PROJECT]);
  });

  it("test_use_project_conversations_never_requests_the_whole_history", async () => {
    const { apiClient } = await import("@/lib/api/client");
    stubBackend(vi.mocked(apiClient));

    const { useProjectConversations } = await import(
      "@/lib/api/useProjectConversations"
    );
    const { result } = renderHook(() => useProjectConversations("pp-1"), {
      wrapper: wrapperFor(makeQueryClient()),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    const conversationCalls = vi
      .mocked(apiClient)
      .mock.calls.map((call) => String(call[0]))
      .filter((path) => path.startsWith("/conversations"));

    // Positive control first: zero calls would satisfy the "none unscoped"
    // assertion below vacuously.
    expect(conversationCalls.length).toBeGreaterThan(0);
    for (const path of conversationCalls) {
      expect(
        new URL(path, "http://test.local").searchParams.get("project_id")
      ).toBe("pp-1");
    }
  });

  it("test_person_history_is_a_strict_superset_of_the_project_filtered_list", async () => {
    const { apiClient } = await import("@/lib/api/client");
    stubBackend(vi.mocked(apiClient));

    const queryClient = makeQueryClient();
    const { useConversations } = await import("@/lib/api/useConversations");
    const { useProjectConversations } = await import(
      "@/lib/api/useProjectConversations"
    );

    const person = renderHook(() => useConversations(), {
      wrapper: wrapperFor(queryClient),
    });
    const filtered = renderHook(() => useProjectConversations("pp-1"), {
      wrapper: wrapperFor(queryClient),
    });

    await waitFor(() => expect(person.result.current.isSuccess).toBe(true));
    await waitFor(() => expect(filtered.result.current.isSuccess).toBe(true));

    const personIds = (person.result.current.data ?? []).map((c) => c.id);
    const filteredIds = (filtered.result.current.data ?? []).map((c) => c.id);

    expect(personIds).toContain(UNGROUPED.id);
    expect(filteredIds).not.toContain(UNGROUPED.id);
    expect(filteredIds).not.toContain(IN_OTHER_PROJECT.id);
    for (const id of filteredIds) {
      expect(personIds).toContain(id);
    }
    expect(filteredIds.length).toBeLessThan(personIds.length);
  });

  it("test_project_collection_and_person_conversation_keys_do_not_collide", async () => {
    const { apiClient } = await import("@/lib/api/client");
    stubBackend(vi.mocked(apiClient));

    const queryClient = makeQueryClient();
    const { useConversations } = await import("@/lib/api/useConversations");
    const { useProjectConversations } = await import(
      "@/lib/api/useProjectConversations"
    );

    const person = renderHook(() => useConversations(), {
      wrapper: wrapperFor(queryClient),
    });
    const filtered = renderHook(() => useProjectConversations("pp-1"), {
      wrapper: wrapperFor(queryClient),
    });

    await waitFor(() => expect(person.result.current.isSuccess).toBe(true));
    await waitFor(() => expect(filtered.result.current.isSuccess).toBe(true));

    expect(
      queryClient.getQueryData<Conversation[]>(["conversations", "me"])
    ).toEqual([UNGROUPED, IN_PROJECT, IN_OTHER_PROJECT]);
    expect(
      queryClient.getQueryData<Conversation[]>([
        "conversations",
        "project",
        "pp-1",
      ])
    ).toEqual([IN_PROJECT]);
    // The personal grouper never lands in the COLLECTION slot: the two axes
    // compose, and a shared slot would let one overwrite the other's cache.
    expect(
      queryClient.getQueryData<Conversation[]>([
        "conversations",
        "collection",
        "pp-1",
      ])
    ).toBeUndefined();
  });

  it("test_use_project_conversations_does_not_fetch_without_a_project_id", async () => {
    const { apiClient } = await import("@/lib/api/client");
    stubBackend(vi.mocked(apiClient));

    const { useProjectConversations } = await import(
      "@/lib/api/useProjectConversations"
    );
    const { result } = renderHook(() => useProjectConversations(""), {
      wrapper: wrapperFor(makeQueryClient()),
    });

    await new Promise((r) => setTimeout(r, 50));

    expect(result.current.isFetching).toBe(false);
    expect(apiClient).not.toHaveBeenCalled();
  });

  it("test_use_project_conversations_encodes_the_project_id", async () => {
    const { apiClient } = await import("@/lib/api/client");
    stubBackend(vi.mocked(apiClient));

    const { useProjectConversations } = await import(
      "@/lib/api/useProjectConversations"
    );
    // A raw `&` in an unencoded id would silently truncate the filter into a
    // second parameter — the request would then be UNSCOPED and still look
    // like it carried a `project_id`.
    const { result } = renderHook(() => useProjectConversations("pp&limit=1"), {
      wrapper: wrapperFor(makeQueryClient()),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(apiClient).toHaveBeenCalledWith(
      "/conversations?project_id=pp%26limit%3D1"
    );
  });
});
