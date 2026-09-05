/**
 * ChatConversationPage.test.tsx — Strict TDD (RED first). figma-conversation-chrome,
 * slice a, unit 11 (conversation-route-intent-resolves-panel-state,
 * chat-route-single-column-without-two-pane-layout).
 *
 * Mirrors `ChatPage.test.tsx`'s mocking shape (same hooks, same reasons) — this route
 * shares the identical auth/project-selector shell, differing only in how it resolves
 * `ChatPanel.conversationId`: from the dynamic route segment, never from resume-latest.
 *
 * `useConversationTurns`/`useLatestConversation` are spy-based mocks (automock +
 * `mockReturnValue`, not a static factory) so a test can assert WHICH arguments
 * `ChatPanel` derived from the `conversationId` prop it received — the same "mock the
 * hook, not the component" convention `AppSidebarClient.test.tsx`/
 * `AppTopBarClient.test.tsx` already established: `ChatPanel`'s own tri-state logic
 * (`ChatPanel.test.tsx`) is not re-tested here, only that this PAGE feeds it the route
 * param.
 *
 * Spec: conversation-route-intent-resolves-panel-state,
 *       chat-route-single-column-without-two-pane-layout
 */

import { readFileSync } from "fs";
import { resolve } from "path";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render } from "@testing-library/react";
import React from "react";
import { ROOT } from "@/tests/unit/helpers/tsxScan";

vi.mock("@/lib/api/useQueryKnowledge");
vi.mock("@/lib/auth/useAuth");
vi.mock("@/lib/api/useConversationTurns");
vi.mock("@/lib/api/useLatestConversation");
vi.mock("@/stores/projectStore", () => ({
  useActiveProjectId: () => "proj-test",
  projectStore: { getState: () => ({ setActiveProjectId: vi.fn() }) },
}));
vi.mock("@/lib/api/useProjects", () => ({
  useProjects: () => ({ data: [{ id: "proj-test", name: "Test Project" }] }),
}));
vi.mock("@tanstack/react-query", async () => {
  const actual = await vi.importActual<typeof import("@tanstack/react-query")>(
    "@tanstack/react-query"
  );
  return {
    ...actual,
    QueryClient: class {
      constructor() {}
      getDefaultOptions() {
        return {};
      }
    },
    QueryClientProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
  };
});

import { useQueryKnowledge } from "@/lib/api/useQueryKnowledge";
import { useAuth } from "@/lib/auth/useAuth";
import { useConversationTurns } from "@/lib/api/useConversationTurns";
import { useLatestConversation } from "@/lib/api/useLatestConversation";
import ChatConversationPage from "@/app/(app)/chat/[conversationId]/page";

type UseQueryKnowledgeReturn = ReturnType<typeof useQueryKnowledge>;

function mockQueryKnowledge(overrides: Partial<UseQueryKnowledgeReturn> = {}) {
  vi.mocked(useQueryKnowledge).mockReturnValue({
    mutate: vi.fn(),
    isPending: false,
    isSuccess: false,
    data: undefined,
    error: null,
    reset: vi.fn(),
    ...overrides,
  } as UseQueryKnowledgeReturn);
}

function mockAuth() {
  vi.mocked(useAuth).mockReturnValue({
    claims: {
      sub: "user-1",
      org_id: "org-1",
      jti: "jti-1",
      exp: 9999999999,
    },
    isAuthed: true,
    status: "authed",
    login: async () => {},
    logout: async () => {},
  } as ReturnType<typeof useAuth>);
}

describe("chat/[conversationId]/page.tsx — conversation detail route (unit 11)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockQueryKnowledge();
    mockAuth();
    vi.mocked(useConversationTurns).mockReturnValue({
      data: undefined,
      isLoading: false,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useConversationTurns>);
    // A latest conversation that RESOLVES — a `null` here would make the
    // "never resumes it" assertion below pass vacuously.
    vi.mocked(useLatestConversation).mockReturnValue({
      data: {
        id: "c-latest",
        title: "La mas reciente",
        updated_at: "2026-08-22T10:00:00Z",
        message_count: 1,
      },
      isLoading: false,
    } as unknown as ReturnType<typeof useLatestConversation>);
  });

  it("test_conversation_detail_page_passes_route_param_as_conversation_id", () => {
    render(<ChatConversationPage params={{ conversationId: "c-1" }} />);

    // conversationId="c-1" (a real route id) must never resume the latest
    // conversation. PR3c removed the hook's `projectId` parameter and A3 removed
    // the collection segment it addressed, so the hook now takes the
    // conversation id ALONE — and the property is still asserted where it is
    // observable: the route id is what the panel loads, and the resolved latest
    // conversation is never loaded.
    expect(useConversationTurns).toHaveBeenCalledWith("c-1");
    expect(useConversationTurns).not.toHaveBeenCalledWith("c-latest");
  });

  it("test_chat_detail_page_does_not_import_two_pane_layout_or_documents_sidebar", () => {
    // Scoped to the IMPORT GRAPH, mirroring ChatPage.test.tsx's identical guard for
    // chat/page.tsx — this route must satisfy the SAME single-column invariant.
    const source = readFileSync(
      resolve(ROOT, "app/(app)/chat/[conversationId]/page.tsx"),
      "utf-8"
    );
    const importLines = source
      .split("\n")
      .filter((line) => /^\s*import\b/.test(line))
      .join("\n");
    expect(importLines).not.toMatch(/ChatTwoPaneLayout/);
    expect(importLines).not.toMatch(/DocumentsSidebar/);
    expect(importLines).not.toMatch(/DocSearchInput/);
    expect(importLines).not.toMatch(/SourceFilterChips/);
  });
});
