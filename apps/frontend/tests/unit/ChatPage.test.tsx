/**
 * ChatPage.test.tsx — Strict TDD (RED first). Fase 8 (WU-8), task 8.1.
 *
 * Retires `tests/unit/ChatPageLayout.test.tsx`. That file was the de-facto test of the
 * two-pane layout — named after the PAGE, not the component, and asserting
 * `DocumentsSidebar` + `ChatPanel` both render (chat-query spec.md's own annotation:
 * "no son cuatro componentes y sus cuatro tests" — it is 4 components + 3 homonymous
 * tests + that one layout test). `ChatTwoPaneLayout.tsx` itself never had its own test.
 *
 * `chat/page.tsx` now renders a single column: `ChatPanel` directly, no
 * `ChatTwoPaneLayout` and no `DocumentsSidebar`/`DocSearchInput`/`SourceFilterChips`
 * anywhere in its import graph. Path is NEW (not a rewrite of `ChatPageLayout.test.tsx`
 * in place) so the file name always describes what it currently asserts — a file
 * called `ChatPageLayout` that flipped from asserting two panes to asserting one column
 * would be a name that no longer describes its own content.
 *
 * Spec: chat-route-single-column-without-two-pane-layout
 */

import { readFileSync, existsSync } from "fs";
import { resolve } from "path";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import React from "react";
import { ROOT } from "@/tests/unit/helpers/tsxScan";

// Mock dependencies that are organisms with side effects — same shape as the retired
// ChatPageLayout.test.tsx, minus `useSources` (ChatPanel never called it; that hook
// belonged to the now-deleted DocumentsSidebar).
vi.mock("@/lib/api/useQueryKnowledge");
vi.mock("@/lib/auth/useAuth");
// ChatPanel (rendered by ChatPage) also calls these two hooks directly (added in
// slice (b), Phase 1/2). They were never mocked here, so — once the mocked
// QueryClientProvider below stops providing a real react-query context — a real
// `useQuery` call inside them throws "No QueryClient set". Mocked with the same
// shape TanStack Query returns, mirroring `mockQueryKnowledge` below.
vi.mock("@/lib/api/useConversationTurns", () => ({
  useConversationTurns: () => ({
    data: undefined,
    isLoading: false,
    refetch: vi.fn(),
  }),
}));
vi.mock("@/lib/api/useLatestConversation", () => ({
  useLatestConversation: () => ({
    data: null,
    isLoading: false,
  }),
}));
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
import ChatPage from "@/app/(app)/chat/page";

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

describe("chat/page.tsx — single-column layout (Fase 8/WU-8)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockQueryKnowledge();
    mockAuth();
  });

  it("test_chat_page_does_not_import_two_pane_layout_or_documents_sidebar", () => {
    // Scoped to the IMPORT GRAPH (the spec scenario's exact wording), not to prose —
    // the file's own header comment may still narrate the retirement by name.
    const source = readFileSync(resolve(ROOT, "app/(app)/chat/page.tsx"), "utf-8");
    const importLines = source
      .split("\n")
      .filter((line) => /^\s*import\b/.test(line))
      .join("\n");
    expect(importLines).not.toMatch(/ChatTwoPaneLayout/);
    expect(importLines).not.toMatch(/DocumentsSidebar/);
    expect(importLines).not.toMatch(/DocSearchInput/);
    expect(importLines).not.toMatch(/SourceFilterChips/);
  });

  it("test_two_pane_layout_files_and_their_tests_are_deleted: the eight retired paths no longer exist on disk", () => {
    const retiredPaths = [
      "components/organisms/ChatTwoPaneLayout.tsx",
      "components/organisms/DocumentsSidebar.tsx",
      "components/molecules/DocSearchInput.tsx",
      "components/molecules/SourceFilterChips.tsx",
      "tests/unit/ChatPageLayout.test.tsx",
      "tests/unit/DocumentsSidebar.test.tsx",
      "tests/unit/DocSearchInput.test.tsx",
      "tests/unit/SourceFilterChips.test.tsx",
    ];
    for (const relPath of retiredPaths) {
      expect(existsSync(resolve(ROOT, relPath))).toBe(false);
    }
  });

  it("test_chat_page_renders_chat_panel_directly_without_documents_sidebar", () => {
    render(<ChatPage />);
    // ChatPanel's composer renders directly — no two-pane wrapper, no sidebar.
    expect(screen.getByRole("textbox", { name: /pregunta/i })).toBeInTheDocument();
    expect(screen.queryByTestId("documents-sidebar")).not.toBeInTheDocument();
    expect(screen.queryByTestId("sidebar-rail")).not.toBeInTheDocument();
  });

  // Req: single-query-client-for-app — the app MUST use a single QueryClient (mounted
  // in app/providers.tsx). chat/page.tsx MUST NOT instantiate/mount a second one.
  it("test_chat_page_does_not_mount_a_nested_query_client_provider", () => {
    const source = readFileSync(resolve(ROOT, "app/(app)/chat/page.tsx"), "utf-8");
    expect(source).not.toMatch(/QueryClientProvider/);
    expect(source).not.toMatch(/new QueryClient\(/);
    expect(source).not.toMatch(/@tanstack\/react-query/);
  });

  // Req: chat-page-comment-does-not-claim-removed-search-capability (VER-007). The
  // header docblock MUST NOT describe /sources (or DocumentsSidebar in that same
  // comment) as having search/filter capability — RELI-002 removed it.
  it("test_chat_page_docblock_does_not_claim_search_capability_at_sources", () => {
    const source = readFileSync(resolve(ROOT, "app/(app)/chat/page.tsx"), "utf-8");
    const docblockMatch = source.match(/\/\*\*[\s\S]*?\*\//);
    expect(docblockMatch).not.toBeNull();
    const docblock = docblockMatch![0];
    expect(docblock).not.toMatch(/search/i);
    expect(docblock).not.toMatch(/filter/i);
    expect(docblock).not.toMatch(/buscar/i);
    expect(docblock).not.toMatch(/filtrar/i);
  });
});
