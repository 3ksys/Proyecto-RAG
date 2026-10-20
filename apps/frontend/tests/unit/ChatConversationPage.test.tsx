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
 *       chat-route-single-column-without-two-pane-layout,
 *       las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada
 */

import { readFileSync } from "fs";
import { resolve } from "path";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render as rtlRender, screen } from "@testing-library/react";
import React from "react";
import { ROOT } from "@/tests/unit/helpers/tsxScan";
import type { ConversationDetail } from "@/types/api";
import { IntlProvider } from "@/tests/unit/helpers/intl";

// rebrand-tekiio-ui B7: the route now mounts the "Área de consulta" selector (next-intl
// copy) and navigates when it changes (useRouter), so both get a test double.
function render(ui: React.ReactElement) {
  return rtlRender(ui, { wrapper: IntlProvider });
}
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
}));

vi.mock("@/lib/api/useQueryKnowledge");
// streaming-e-hilo-de-conversacion: this file mocks TanStack's client, so the vote
// mutation is replaced by an inert hook that shows the persisted vote as-is.
vi.mock("@/lib/api/useAnswerFeedback", () => ({
  useAnswerFeedback: () => ({
    vote: () => {},
    displayed: (_messageId: string, persisted: unknown) => persisted,
    isVoting: () => false,
    error: null,
  }),
}));
vi.mock("@/lib/auth/useAuth");
vi.mock("@/lib/api/useConversationTurns");
vi.mock("@/lib/api/useLatestConversation");
// general-query-scope §el-scope-de-conversacion-es-un-valor-persistido: ChatPanel
// looks the route's conversation up here to read its own persisted scope.
vi.mock("@/lib/api/useConversations");
// A5: mutable, and reset in `beforeEach`. `null` is the empty-set titleholder's
// PERMANENT state (`GET /collections` returns `[]` for ever), and this route is the worst
// half of the defect: the sidebar LISTS the conversation and the page refused to show
// it. A frozen "proj-test" literal cannot see that at all.
let activeCollectionId: string | null = "proj-test";
let projects: { id: string; name: string }[] = [
  { id: "proj-test", name: "Test Project" },
];
vi.mock("@/stores/collectionStore", () => ({
  useActiveCollectionId: () => activeCollectionId,
  collectionStore: { getState: () => ({ setActiveCollectionId: vi.fn() }) },
}));
vi.mock("@/lib/api/useCollections", () => ({
  useCollections: () => ({ data: projects }),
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
import { useConversations } from "@/lib/api/useConversations";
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
    abort: vi.fn(),
    streaming: null,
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

/**
 * TWO_TURN_CONVERSATION — the transcript the empty-set titleholder must see. Two
 * turns, so "shows the transcript" cannot be satisfied by a panel that renders only
 * the first row.
 */
const TWO_TURN_CONVERSATION: ConversationDetail = {
  id: "conv-1",
  title: "conversación de prueba",
  updated_at: "2026-08-20T00:00:00Z",
  access_state: "ok",
  scope: { kind: "general", entries: [] },
  turns: [
    {
      id: "turn-1",
      hidden: false,
      feedback: null,
      turn_index: 0,
      question: "primera pregunta del servidor",
      answer: "primera respuesta del servidor",
      confidence: 0.9,
      retrieval_agreement: 0.9,
      sources: [],
      usage: null,
      created_at: "2026-08-20T00:00:00Z",
    },
    {
      id: "turn-2",
      hidden: false,
      feedback: null,
      turn_index: 1,
      question: "segunda pregunta del servidor",
      answer: "segunda respuesta del servidor",
      confidence: 0.9,
      retrieval_agreement: 0.9,
      sources: [],
      usage: null,
      created_at: "2026-08-20T00:00:01Z",
    },
  ],
};

describe("chat/[conversationId]/page.tsx — conversation detail route (unit 11)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    activeCollectionId = "proj-test";
    projects = [{ id: "proj-test", name: "Test Project" }];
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
    vi.mocked(useConversations).mockReturnValue({
      data: [],
      isLoading: false,
    } as unknown as ReturnType<typeof useConversations>);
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

  // -------------------------------------------------------------------------
  // A5 — las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada
  // -------------------------------------------------------------------------

  it("test_chat_detail_page_renders_the_transcript_with_an_empty_project_catalogue", () => {
    // THE CRITICAL AS THE USER LIVES IT. `POST /query` persisted the conversation,
    // the sidebar lists it (`isPreconditionResolved={isAuthed}` — the person history's
    // precondition is the SESSION), and opening it showed "Seleccioná un proyecto
    // para comenzar." instead of the turns: the two halves of one screen disagreeing.
    //
    // A PAGE test, not a panel test. `ChatPanel.test.tsx`'s
    // `test_chat_panel_loads_the_transcript_with_no_active_project` mounts the panel
    // itself, so it cannot see a page that never mounts it — it stayed green with the
    // whole defect in place.
    activeCollectionId = null;
    projects = [];
    vi.mocked(useConversationTurns).mockReturnValue({
      data: TWO_TURN_CONVERSATION,
      isLoading: false,
      refetch: vi.fn(),
    } as unknown as ReturnType<typeof useConversationTurns>);

    render(<ChatConversationPage params={{ conversationId: "conv-1" }} />);

    expect(screen.getByText("primera respuesta del servidor")).toBeInTheDocument();
    expect(screen.getByText("segunda respuesta del servidor")).toBeInTheDocument();
    const question = screen.getByRole("textbox", { name: /pregunta/i });
    expect(question).toBeInTheDocument();
    expect(question).toBeEnabled();
  });
});
