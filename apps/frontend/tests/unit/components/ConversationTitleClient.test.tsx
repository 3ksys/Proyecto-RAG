/**
 * ConversationTitleClient.test.tsx — Strict TDD (RED first).
 *
 * figma-conversation-chrome, slice a, unit 9 (navbar-conversation-title-renders-in-
 * left-slot, conversation-title-fallback-renders-verbatim-english-declared-deviation)
 * and unit 10 (navbar-inline-rename-commits-on-enter-or-blur-cancels-on-escape).
 *
 * Mocking convention mirrors `AppSidebarClient.test.tsx` (same "mock the hook, not
 * the component" rule): `usePathname`/`useSearchParams` are `vi.hoisted` mock
 * functions so individual tests can switch routes, and the three data hooks
 * (`useConversations`, `useLatestConversation`, `useRenameConversation`) are mocked
 * at the module boundary. The one exception is
 * `test_committed_rename_reorders_conversation_to_top_of_sidebar_list`, which needs
 * the REAL hooks + a real QueryClient to exercise unit 4's invalidation-driven
 * refetch — see that test for why.
 *
 * Which conversation is "active" is derived the same way
 * `AppSidebarClient.tsx` derives `activeConversationId` (design decision recorded in
 * apply-progress.md, slice 2): a `/chat/{id}` pathname segment names it explicitly;
 * bare `/chat` (no segment, no `?new=1`) resumes the latest conversation
 * (`useLatestConversation`, mirrors `ChatPanel.tsx`'s own resume-latest default);
 * `/chat?new=1` with no id segment renders no title (nothing to rename yet).
 *
 * Spec: navbar-conversation-title-renders-in-left-slot,
 * conversation-title-fallback-renders-verbatim-english-declared-deviation,
 * navbar-inline-rename-commits-on-enter-or-blur-cancels-on-escape.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { screen, fireEvent, waitFor } from "@testing-library/react";
// rebrand-tekiio-ui B8: rows/cards below read their copy through next-intl.
import { renderWithIntl as render } from "@/tests/unit/helpers/intl";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { collectionStore } from "@/stores/collectionStore";
import { authStore } from "@/stores/authStore";
import { ConversationTitleClient } from "@/components/organisms/ConversationTitleClient";
import { useConversations } from "@/lib/api/useConversations";
import { useLatestConversation } from "@/lib/api/useLatestConversation";
import { useRenameConversation } from "@/lib/api/useRenameConversation";
import type { Conversation } from "@/types/api";

const { mockUsePathname, mockUseSearchParams } = vi.hoisted(() => ({
  mockUsePathname: vi.fn<() => string>(() => "/chat/c-1"),
  mockUseSearchParams: vi.fn<() => URLSearchParams>(() => new URLSearchParams()),
}));

vi.mock("next/navigation", () => ({
  usePathname: () => mockUsePathname(),
  useSearchParams: () => mockUseSearchParams(),
}));

vi.mock("@/lib/api/useConversations");
vi.mock("@/lib/api/useLatestConversation");
vi.mock("@/lib/api/useRenameConversation");

// Only the reorder integration test (last in the describe block below) unmocks
// `useConversations`/`useRenameConversation` down to their real implementations; it
// still needs the network boundary itself mocked, mirroring
// `useRenameConversation.test.ts`'s own declaration.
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

function mockConversationsList(conversations: Conversation[]) {
  vi.mocked(useConversations).mockReturnValue({
    data: conversations,
    isLoading: false,
  } as unknown as ReturnType<typeof useConversations>);
}

function mockLatest(conversation: Conversation | null) {
  vi.mocked(useLatestConversation).mockReturnValue({
    data: conversation,
    isLoading: false,
  } as unknown as ReturnType<typeof useLatestConversation>);
}

function mockRename(mutate = vi.fn()) {
  vi.mocked(useRenameConversation).mockReturnValue({
    mutate,
  } as unknown as ReturnType<typeof useRenameConversation>);
  return mutate;
}

const RENAME_TRIGGER_NAME = /Renombrar conversación/i;

beforeEach(() => {
  vi.clearAllMocks();
  collectionStore.setState({ activeCollectionId: "p-1" });
  // PR3c: the real `useConversations` is gated on the session token, not on the
  // active project — the integration test below drives the real hook.
  authStore.setState({ accessToken: "test-token", claims: null, status: "authed" });
  mockUsePathname.mockReturnValue("/chat/c-1");
  mockUseSearchParams.mockReturnValue(new URLSearchParams());
  mockConversationsList([]);
  mockLatest(null);
  mockRename();
});

describe("ConversationTitleClient", () => {
  it("test_navbar_renders_active_conversation_title_in_left_slot", () => {
    mockUsePathname.mockReturnValue("/chat/c-1");
    mockConversationsList([
      { id: "c-1", title: "Acordes de guitarra", updated_at: "2026-08-21T10:00:00Z", message_count: 2, project_id: null, scope_kind: "general", scope_entries: [], access_state: "ok" },
    ]);

    render(<ConversationTitleClient />);

    expect(screen.getByText("Acordes de guitarra")).toBeInTheDocument();
  });

  it("test_activating_navbar_title_switches_to_edit_mode", () => {
    mockConversationsList([
      { id: "c-1", title: "Acordes de guitarra", updated_at: "2026-08-21T10:00:00Z", message_count: 2, project_id: null, scope_kind: "general", scope_entries: [], access_state: "ok" },
    ]);

    render(<ConversationTitleClient />);

    const trigger = screen.getByRole("button", { name: RENAME_TRIGGER_NAME });

    // An unrelated key must NOT activate edit mode (branch guard: only Enter/Space do).
    fireEvent.keyDown(trigger, { key: "a" });
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();

    trigger.focus();
    fireEvent.keyDown(trigger, { key: "Enter" });

    const input = screen.getByRole("textbox");
    expect(input).toHaveValue("Acordes de guitarra");
  });

  it("test_navbar_renders_no_title_before_first_conversation_is_created", () => {
    mockUsePathname.mockReturnValue("/chat");
    mockUseSearchParams.mockReturnValue(new URLSearchParams("new=1"));

    const { container } = render(<ConversationTitleClient />);

    expect(container).toBeEmptyDOMElement();
  });

  it("test_navbar_conversation_title_renders_fallback_title_verbatim_in_english", () => {
    mockConversationsList([
      { id: "c-1", title: "Untitled conversation", updated_at: "2026-08-21T10:00:00Z", message_count: 0, project_id: null, scope_kind: "general", scope_entries: [], access_state: "ok" },
    ]);

    render(<ConversationTitleClient />);

    expect(screen.getByText("Untitled conversation")).toBeInTheDocument();
  });

  // -------------------------------------------------------------------------
  // Unit 10 — navbar-inline-rename-commits-on-enter-or-blur-cancels-on-escape
  // -------------------------------------------------------------------------

  it("test_navbar_rename_enter_commits_new_title", () => {
    mockConversationsList([
      { id: "c-1", title: "Old title", updated_at: "2026-08-21T10:00:00Z", message_count: 1, project_id: null, scope_kind: "general", scope_entries: [], access_state: "ok" },
    ]);
    const mutate = mockRename();

    render(<ConversationTitleClient />);
    fireEvent.click(screen.getByRole("button", { name: RENAME_TRIGGER_NAME }));
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "New title" } });

    // An unrelated key must neither commit nor cancel (branch guard).
    fireEvent.keyDown(input, { key: "a" });
    expect(mutate).not.toHaveBeenCalled();

    fireEvent.keyDown(input, { key: "Enter" });

    expect(mutate).toHaveBeenCalledTimes(1);
    expect(mutate).toHaveBeenCalledWith({ conversationId: "c-1", title: "New title" });
    expect(screen.getByText("New title")).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  });

  it("test_navbar_rename_commits_with_no_active_project", () => {
    // spec (frontend-app-shell) §Scenario: el rename funciona sin ningún proyecto
    // activo (A3).
    //
    // WITHOUT THIS THE UNNESTING OF THE NAVBAR HAS NO KILLER: with an active
    // project available, an implementation that keeps reading one passes the six
    // scenarios above unchanged. `useRenameConversation()` no longer takes a
    // project, and the navbar MUST NOT reintroduce it on its own — for the
    // titleholder whose authorized set is empty (`conversation-endpoints` A3.2)
    // there is no value to pass, and demanding one would put renaming what is
    // theirs behind a project they do not have.
    collectionStore.setState({ activeCollectionId: null });
    mockConversationsList([
      { id: "c-1", title: "Old title", updated_at: "2026-08-21T10:00:00Z", message_count: 1, project_id: null, scope_kind: "general", scope_entries: [], access_state: "ok" },
    ]);
    const mutate = mockRename();

    render(<ConversationTitleClient />);
    fireEvent.click(screen.getByRole("button", { name: RENAME_TRIGGER_NAME }));
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "Renamed with no project" } });
    fireEvent.keyDown(input, { key: "Enter" });

    expect(mutate).toHaveBeenCalledTimes(1);
    expect(mutate).toHaveBeenCalledWith({
      conversationId: "c-1",
      title: "Renamed with no project",
    });
    expect(screen.getByText("Renamed with no project")).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    // And the hook was constructed WITHOUT arguments: the `?? ""` this replaces
    // would have kept the rename compiling while sending a project id that is
    // not one.
    expect(vi.mocked(useRenameConversation).mock.calls.every((c) => c.length === 0)).toBe(
      true
    );
  });

  it("test_navbar_rename_blur_commits_edited_title", () => {
    mockConversationsList([
      { id: "c-1", title: "Old title", updated_at: "2026-08-21T10:00:00Z", message_count: 1, project_id: null, scope_kind: "general", scope_entries: [], access_state: "ok" },
    ]);
    const mutate = mockRename();

    render(<ConversationTitleClient />);
    fireEvent.click(screen.getByRole("button", { name: RENAME_TRIGGER_NAME }));
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "Edited via blur" } });
    fireEvent.blur(input);

    expect(mutate).toHaveBeenCalledTimes(1);
    expect(mutate).toHaveBeenCalledWith({ conversationId: "c-1", title: "Edited via blur" });
    expect(screen.getByText("Edited via blur")).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  });

  it("test_navbar_rename_escape_cancels_without_request", () => {
    mockConversationsList([
      { id: "c-1", title: "Old title", updated_at: "2026-08-21T10:00:00Z", message_count: 1, project_id: null, scope_kind: "general", scope_entries: [], access_state: "ok" },
    ]);
    const mutate = mockRename();

    render(<ConversationTitleClient />);
    fireEvent.click(screen.getByRole("button", { name: RENAME_TRIGGER_NAME }));
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "Discarded edit" } });
    fireEvent.keyDown(input, { key: "Escape" });

    expect(mutate).not.toHaveBeenCalled();
    expect(screen.getByText("Old title")).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  });

  it("test_navbar_rename_empty_title_cancels_instead_of_erroring", () => {
    mockConversationsList([
      { id: "c-1", title: "Old title", updated_at: "2026-08-21T10:00:00Z", message_count: 1, project_id: null, scope_kind: "general", scope_entries: [], access_state: "ok" },
    ]);
    const mutate = mockRename();

    render(<ConversationTitleClient />);
    fireEvent.click(screen.getByRole("button", { name: RENAME_TRIGGER_NAME }));
    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "   " } });
    fireEvent.keyDown(input, { key: "Enter" });

    expect(mutate).not.toHaveBeenCalled();
    expect(screen.getByText("Old title")).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  });

  it("test_navbar_rename_input_caps_at_eighty_characters", () => {
    mockConversationsList([
      { id: "c-1", title: "Old title", updated_at: "2026-08-21T10:00:00Z", message_count: 1, project_id: null, scope_kind: "general", scope_entries: [], access_state: "ok" },
    ]);
    mockRename();

    render(<ConversationTitleClient />);
    fireEvent.click(screen.getByRole("button", { name: RENAME_TRIGGER_NAME }));
    const input = screen.getByRole("textbox") as HTMLInputElement;
    fireEvent.change(input, { target: { value: "a".repeat(100) } });

    expect(input.value).toHaveLength(80);
  });

  it("test_committed_rename_reorders_conversation_to_top_of_sidebar_list", async () => {
    // Integration exception (see file header): real `useConversations` +
    // `useRenameConversation`, a real QueryClient, and `apiClient` mocked only at
    // the network boundary — the only way to exercise unit 4's invalidation-driven
    // REFETCH (not just assert `invalidateQueries` was called, already proven by
    // `useQueryKnowledge.test.ts`/`useRenameConversation.test.ts`). This unit does
    // not touch `AppSidebarClient`/`ConversationListItem`, so the assertion below is
    // on the query CACHE (what the sidebar reads), not on a rendered sidebar row —
    // the sidebar's own rendering of this order is unit 7's territory, untouched here.
    const actualConversations = await vi.importActual<
      typeof import("@/lib/api/useConversations")
    >("@/lib/api/useConversations");
    const actualRename = await vi.importActual<
      typeof import("@/lib/api/useRenameConversation")
    >("@/lib/api/useRenameConversation");
    vi.mocked(useConversations).mockImplementation(actualConversations.useConversations);
    vi.mocked(useRenameConversation).mockImplementation(actualRename.useRenameConversation);

    const { apiClient } = await import("@/lib/api/client");
    const beforeRename: Conversation[] = [
      { id: "c-3", title: "Third", updated_at: "2026-08-21T12:00:00Z", message_count: 1, project_id: null, scope_kind: "general", scope_entries: [], access_state: "ok" },
      { id: "c-2", title: "Second", updated_at: "2026-08-21T11:00:00Z", message_count: 1, project_id: null, scope_kind: "general", scope_entries: [], access_state: "ok" },
      { id: "c-1", title: "Old title", updated_at: "2026-08-21T10:00:00Z", message_count: 1, project_id: null, scope_kind: "general", scope_entries: [], access_state: "ok" },
    ];
    const afterRename: Conversation[] = [
      { id: "c-1", title: "New title", updated_at: "2026-08-21T13:00:00Z", message_count: 1, project_id: null, scope_kind: "general", scope_entries: [], access_state: "ok" },
      { id: "c-3", title: "Third", updated_at: "2026-08-21T12:00:00Z", message_count: 1, project_id: null, scope_kind: "general", scope_entries: [], access_state: "ok" },
      { id: "c-2", title: "Second", updated_at: "2026-08-21T11:00:00Z", message_count: 1, project_id: null, scope_kind: "general", scope_entries: [], access_state: "ok" },
    ];

    vi.mocked(apiClient)
      .mockResolvedValueOnce({ conversations: beforeRename }) // initial GET
      .mockResolvedValueOnce({
        id: "c-1",
        title: "New title",
        updated_at: "2026-08-21T13:00:00Z",
        message_count: 1,
      }) // PATCH
      .mockResolvedValueOnce({ conversations: afterRename }); // invalidation-driven refetch GET

    mockUsePathname.mockReturnValue("/chat/c-1");
    const queryClient = new QueryClient();

    render(
      createElement(
        QueryClientProvider,
        { client: queryClient },
        createElement(ConversationTitleClient)
      )
    );

    await waitFor(() => expect(screen.getByText("Old title")).toBeInTheDocument());

    fireEvent.click(screen.getByRole("button", { name: RENAME_TRIGGER_NAME }));
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "New title" } });
    fireEvent.keyDown(screen.getByRole("textbox"), { key: "Enter" });

    await waitFor(() => {
      // PR3c: the person-scoped key. `["conversations", "p-1"]` no longer exists.
      const cached = queryClient.getQueryData<Conversation[]>(["conversations", "me"]);
      expect(cached?.[0]).toEqual(
        expect.objectContaining({ id: "c-1", title: "New title" })
      );
    });
  });
});
