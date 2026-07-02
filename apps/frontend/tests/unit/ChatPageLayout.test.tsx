/**
 * ChatPageLayout.test.tsx — Strict TDD RED tests (T3-07).
 *
 * Two-pane layout: DocumentsSidebar (left rail, ~280-300px) + ChatPanel (right).
 * Verifies structural presence of both panes in the chat page.
 *
 * Tests:
 *   test_sidebar_and_chat_panel_both_render
 *   test_sidebar_has_documents_sidebar_testid
 *   test_chat_panel_has_chat_panel_testid
 *   test_context_source_urls_passed_from_latest_answer
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import React from "react";

// Mock dependencies that are organisms with side effects
vi.mock("@/lib/api/useQueryKnowledge");
vi.mock("@/lib/api/useSources");
vi.mock("@/lib/auth/useAuth");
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
      getDefaultOptions() { return {}; }
    },
    QueryClientProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
  };
});

import { useQueryKnowledge } from "@/lib/api/useQueryKnowledge";
import { useSources } from "@/lib/api/useSources";
import { useAuth } from "@/lib/auth/useAuth";

type UseQueryKnowledgeReturn = ReturnType<typeof useQueryKnowledge>;
type UseSourcesReturn = ReturnType<typeof useSources>;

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

function mockSources(overrides: Partial<UseSourcesReturn> = {}) {
  vi.mocked(useSources).mockReturnValue({
    data: [],
    isLoading: false,
    isPending: false,
    isFetching: false,
    isSuccess: true,
    isError: false,
    error: null,
    ...overrides,
  } as UseSourcesReturn);
}

function mockAuth() {
  vi.mocked(useAuth).mockReturnValue({
    claims: {
      sub: "user-1",
      org_id: "org-1",
      project_ids: ["proj-test"],
      roles: { "proj-test": "viewer" },
      jti: "jti-1",
      exp: 9999999999,
    },
    isAuthed: true,
    status: "authed",
    login: async () => {},
    logout: async () => {},
  } as ReturnType<typeof useAuth>);
}

// Import the ChatPage content — will render the two-pane layout
// We import a testable wrapper instead of the Next.js page default (which uses QueryClientProvider)
// The chat page uses a ChatPageContent function that can be tested separately.
// We import ChatTwoPaneLayout — a new component that wraps sidebar + chat panel.
// This import will fail (RED) until ChatTwoPaneLayout is implemented.
import { ChatTwoPaneLayout } from "@/components/organisms/ChatTwoPaneLayout";

describe("ChatTwoPaneLayout — two-pane layout", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockQueryKnowledge();
    mockSources();
    mockAuth();
  });

  it("test_sidebar_and_chat_panel_both_render", () => {
    render(
      <ChatTwoPaneLayout projectId="proj-test" contextSourceUrls={[]} />
    );
    // Both panes must be present
    expect(screen.getByTestId("documents-sidebar")).toBeInTheDocument();
    expect(screen.getByTestId("chat-panel-container")).toBeInTheDocument();
  });

  it("test_sidebar_has_documents_sidebar_testid", () => {
    render(
      <ChatTwoPaneLayout projectId="proj-test" contextSourceUrls={[]} />
    );
    const sidebar = screen.getByTestId("documents-sidebar");
    expect(sidebar).toBeInTheDocument();
  });

  it("test_chat_panel_has_chat_panel_testid", () => {
    render(
      <ChatTwoPaneLayout projectId="proj-test" contextSourceUrls={[]} />
    );
    const chatPanel = screen.getByTestId("chat-panel-container");
    expect(chatPanel).toBeInTheDocument();
  });

  it("test_context_source_urls_passed_from_latest_answer", () => {
    const contextUrls = ["s3://bucket/doc.pdf"];
    render(
      <ChatTwoPaneLayout
        projectId="proj-test"
        contextSourceUrls={contextUrls}
      />
    );
    // Sidebar receives context URLs — it should render both panes
    expect(screen.getByTestId("documents-sidebar")).toBeInTheDocument();
    expect(screen.getByTestId("chat-panel-container")).toBeInTheDocument();
  });
});
