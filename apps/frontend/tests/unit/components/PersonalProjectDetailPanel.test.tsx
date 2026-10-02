/**
 * PersonalProjectDetailPanel.test.tsx — Strict TDD (RED first).
 * nueva-consulta-en-proyecto-personal.
 *
 * Two scenarios for the "Nueva consulta para este proyecto" bar (Figma
 * `2400:26376`, UC-P2), added by this change:
 *
 *   - repeated activation on the same URL MUST start a new chat every time
 *     (not the `<Link>`-to-current-URL no-op `SidebarPinnedProjects.tsx:23`
 *     already documents as a defect this repo reported twice).
 *   - activating the bar is the trigger for the grouping PUT — proven at the
 *     `chat-query` seam in `ChatPage.test.tsx`
 *     (`test_query_variables_capture_attach_project_id_at_issue_time_not_at_
 *     resolve_time` and its siblings); here the assertion is on the WIRING —
 *     the href the bar navigates to names this exact project.
 *
 * Spec: personal-projects
 *   §bar-de-nueva-consulta-en-el-detalle-de-proyecto-agrupa-la-conversacion-resultante
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { screen } from "@testing-library/react";
// rebrand-tekiio-ui B8: rows/cards below read their copy through next-intl.
import { renderWithIntl as render } from "@/tests/unit/helpers/intl";
import userEvent from "@testing-library/user-event";
import { PersonalProjectDetailPanel } from "@/components/organisms/PersonalProjectDetailPanel";
import { chatQueryDraftStore } from "@/stores/chatQueryDraftStore";
import { usePersonalProject } from "@/lib/api/usePersonalProject";
import { useProjectConversations } from "@/lib/api/useProjectConversations";
import type { PersonalProject, Conversation } from "@/types/api";

vi.mock("@/lib/api/usePersonalProject");
vi.mock("@/lib/api/useProjectConversations");

const routerSpies = { push: vi.fn(), replace: vi.fn() };
vi.mock("next/navigation", () => ({
  useRouter: () => routerSpies,
}));

const PROJECT: PersonalProject = {
  id: "pp-1",
  name: "Migración de datos",
  pinned: false,
  updated_at: "2026-08-15T10:00:00Z",
};

function mockProjectQuery(overrides: Partial<ReturnType<typeof usePersonalProject>> = {}) {
  vi.mocked(usePersonalProject).mockReturnValue({
    data: PROJECT,
    isLoading: false,
    isError: false,
    isSuccess: true,
    ...overrides,
  } as ReturnType<typeof usePersonalProject>);
}

function mockConversationsQuery(
  overrides: Partial<ReturnType<typeof useProjectConversations>> = {}
) {
  vi.mocked(useProjectConversations).mockReturnValue({
    data: [] as Conversation[],
    isLoading: false,
    isError: false,
    ...overrides,
  } as ReturnType<typeof useProjectConversations>);
}

describe("PersonalProjectDetailPanel — 'Nueva consulta para este proyecto' bar", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockProjectQuery();
    mockConversationsQuery();
  });

  it("test_activating_the_bar_twice_on_the_same_url_starts_two_distinct_chats", async () => {
    // The observable property, not the implementation: a control whose activation
    // resets panel state MUST fire a real navigation EVERY time, even repeated
    // clicks that would resolve to the same URL — the exact defect a `<Link>` to
    // the current URL produces (`SidebarPinnedProjects.tsx:23`). Asserted here as
    // "the navigation trigger was invoked twice, both times with the href that
    // starts a new chat for THIS project" — which survives a refactor from a
    // bare click handler to any other trigger, as long as it keeps firing.
    const user = userEvent.setup();
    render(<PersonalProjectDetailPanel projectId="pp-1" />);

    const bar = screen.getByRole("button", {
      name: /nueva consulta para este proyecto/i,
    });
    // consulta-multi-area-coleccion: each activation is also a NEW draft of the query
    // (`chatQueryDraftStore`), reset to `Todas` — the panel remounts on its `draftId`.
    chatQueryDraftStore.getState().setSelection({
      kind: "selection",
      entries: [{ areaId: "a-1", sensitivities: "all" }],
    });
    const before = chatQueryDraftStore.getState().draftId;
    await user.click(bar);
    const first = chatQueryDraftStore.getState();
    expect(first.draftId).not.toBe(before);
    expect(first.selection).toEqual({ kind: "general" });
    await user.click(bar);
    expect(chatQueryDraftStore.getState().draftId).not.toBe(first.draftId);

    expect(routerSpies.push).toHaveBeenCalledTimes(2);
    expect(routerSpies.push).toHaveBeenNthCalledWith(
      1,
      "/chat?new=1&attach_project_id=pp-1"
    );
    expect(routerSpies.push).toHaveBeenNthCalledWith(
      2,
      "/chat?new=1&attach_project_id=pp-1"
    );
  });

  it("test_activating_the_bar_groups_the_resulting_conversation_to_the_project", async () => {
    // The grouping PUT itself is proven at the chat-query seam (ChatPage.test.tsx);
    // this asserts the WIRING this screen owns — the href the bar produces names
    // exactly the project the panel is showing, which is what lets `/chat` capture
    // `attach_project_id` and, once the answer resolves, emit
    // `PUT /personal-projects/pp-1/conversations/{conversation_id}`.
    const user = userEvent.setup();
    render(<PersonalProjectDetailPanel projectId="pp-1" />);

    await user.click(
      screen.getByRole("button", { name: /nueva consulta para este proyecto/i })
    );

    expect(routerSpies.push).toHaveBeenCalledWith(
      "/chat?new=1&attach_project_id=pp-1"
    );
  });

  it("test_bar_is_not_a_link_to_the_current_url", () => {
    // NEGATIVE control of the mechanism: a bare `<Link>` to a fixed href is
    // exactly the shape `SidebarPinnedProjects.tsx:23` documents as producing a
    // same-URL no-op. The bar MUST be an actionable control (a button that always
    // fires a real navigation trigger), not a link.
    render(<PersonalProjectDetailPanel projectId="pp-1" />);
    expect(
      screen.queryByRole("link", { name: /nueva consulta para este proyecto/i })
    ).not.toBeInTheDocument();
  });
});
