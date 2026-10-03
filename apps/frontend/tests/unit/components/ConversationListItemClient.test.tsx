/**
 * ConversationListItemClient.test.tsx — Strict TDD (RED first).
 *
 * F.25 — the sidebar conversation row's client wrapper: owns the chevron/kebab
 * menu's open/closed state (click-outside + Escape, mirroring
 * UserMenuClient.tsx's own pattern verbatim — "do not invent a second
 * interaction model for the same affordance"), the row's edit-mode toggle, and
 * its delete-dialog toggle. Renders the UNCHANGED, still-pure ConversationListItem
 * for the default row.
 *
 * ConversationInlineRenameField and ConversationDeleteFlow are mocked at the
 * module boundary: THIS component's own scope is "does it manage open/editing/
 * deleting state and hand each child the right props", not those children's own
 * internals (covered by their own dedicated test files). Mocking them also
 * means this suite needs no QueryClientProvider/router mock — exactly the
 * property that lets AppSidebarClient.test.tsx keep rendering rows unmodified.
 *
 * Spec: F.25 conversation chevron/kebab menu.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { screen } from "@testing-library/react";
// rebrand-tekiio-ui B8: rows/cards below read their copy through next-intl.
import { renderWithIntl as render } from "@/tests/unit/helpers/intl";
import userEvent from "@testing-library/user-event";
import { collectionStore } from "@/stores/collectionStore";
import { ConversationListItemClient } from "@/components/molecules/ConversationListItemClient";
import { useCan } from "@/lib/auth/useCan";

// level-access-grants §gating-de-controles-por-permiso-en-dos-capas
// (UC-R5): "Compartir" is gated by the named permission
// `compartir_conversaciones`, resolved via useCan -- mocked here at the
// module boundary exactly like CreateSourceForm.test.tsx's own
// `useCan`/`gestionar_fuentes_propias` gate, so this file never needs a real
// authStore claims shape.
vi.mock("@/lib/auth/useCan", () => ({
  useCan: vi.fn(),
}));

const mockUseCan = vi.mocked(useCan);

vi.mock("@/components/molecules/ConversationInlineRenameField", () => ({
  ConversationInlineRenameField: (props: {
    conversationId: string;
    initialTitle: string;
    onDone: (committedTitle?: string) => void;
  }) => (
    <div data-testid="inline-rename-field">
      <span data-testid="inline-rename-field-conversation-id">{props.conversationId}</span>
      <span data-testid="inline-rename-field-initial-title">{props.initialTitle}</span>
      <button type="button" onClick={() => props.onDone("Titulo renombrado")}>
        commit-stub
      </button>
      <button type="button" onClick={() => props.onDone()}>
        cancel-stub
      </button>
    </div>
  ),
}));

vi.mock("@/components/molecules/ConversationDeleteFlow", () => ({
  ConversationDeleteFlow: (props: {
    conversationId: string;
    conversationTitle: string;
    isActiveConversation: boolean;
    onClose: () => void;
  }) => (
    <div data-testid="delete-flow">
      <span data-testid="delete-flow-conversation-id">{props.conversationId}</span>
      <span data-testid="delete-flow-is-active">{String(props.isActiveConversation)}</span>
      <button type="button" onClick={props.onClose}>
        close-stub
      </button>
    </div>
  ),
}));

vi.mock("@/components/molecules/ShareConversationFlow", () => ({
  ShareConversationFlow: (props: {
    conversationId: string;
    conversationTitle: string;
    onClose: () => void;
  }) => (
    <div data-testid="share-flow">
      <span data-testid="share-flow-conversation-id">{props.conversationId}</span>
      <button type="button" onClick={props.onClose}>
        close-share-stub
      </button>
    </div>
  ),
}));

// PR4/UC-P2. Stubbed for the same reason as the three flows above: the real
// component calls `usePersonalProjects` and `useQueryClient`, and this file
// tests the ROW's mounting decisions, not the picker's behaviour (that is
// `ConversationProjectPickerFlow.test.tsx`).
vi.mock("@/components/molecules/ConversationProjectPickerFlow", () => ({
  ConversationProjectPickerFlow: (props: {
    conversationId: string;
    conversationTitle: string;
    onClose: () => void;
  }) => (
    <div data-testid="project-picker-flow">
      <span data-testid="project-picker-conversation-id">
        {props.conversationId}
      </span>
      <button type="button" onClick={props.onClose}>
        close-picker-stub
      </button>
    </div>
  ),
}));

// PR3c/UC-P3. Stubbed like the four flows above, and for the same reason: the
// real flow calls `useQueryClient()` and a mutation hook.
vi.mock("@/components/molecules/ConversationRemoveFromProjectFlow", () => ({
  ConversationRemoveFromProjectFlow: (props: {
    projectId: string;
    conversationId: string;
    conversationTitle: string;
    onClose: () => void;
  }) => (
    <div data-testid="remove-from-project-flow">
      <span data-testid="remove-from-project-conversation-id">
        {props.conversationId}
      </span>
      <span data-testid="remove-from-project-project-id">{props.projectId}</span>
      <button type="button" onClick={props.onClose}>
        close-remove-stub
      </button>
    </div>
  ),
}));

beforeEach(() => {
  // `activeCollectionId` is set to a value DELIBERATELY DIFFERENT from any row's
  // own `projectId` below. It is the value a wrong implementation would reach
  // for, so the tests can tell "read from the row" from "read from the store".
  collectionStore.setState({ activeCollectionId: "p-1" });
  // Default ON: every existing test in this file opens the menu and expects
  // "Compartir" to be there. Only the dedicated gate test below flips it off.
  mockUseCan.mockReturnValue(true);
});

describe("ConversationListItemClient", () => {
  it("test_closed_by_default_renders_the_row_and_no_menu_or_flows", () => {
    render(<ConversationListItemClient
        id="c-1"
        title="Una conversacion"
        isSelected={false}
        projectId={null}
        scopeKind="general"
        scopeEntries={[]}
        accessState="ok"
      />);

    expect(screen.getByRole("link", { name: "Una conversacion" })).toBeInTheDocument();
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(screen.queryByTestId("inline-rename-field")).not.toBeInTheDocument();
    expect(screen.queryByTestId("delete-flow")).not.toBeInTheDocument();
    expect(screen.queryByTestId("share-flow")).not.toBeInTheDocument();
    expect(screen.queryByTestId("project-picker-flow")).not.toBeInTheDocument();
  });

  it("test_clicking_the_trigger_opens_the_menu", async () => {
    const user = userEvent.setup();
    render(<ConversationListItemClient
        id="c-1"
        title="Una conversacion"
        isSelected={false}
        projectId={null}
        scopeKind="general"
        scopeEntries={[]}
        accessState="ok"
      />);

    await user.click(screen.getByRole("button", { name: /más opciones/i }));

    expect(screen.getByRole("menu")).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /renombrar/i })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /compartir/i })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /eliminar/i })).toBeInTheDocument();
  });

  it("test_escape_closes_the_open_menu", async () => {
    const user = userEvent.setup();
    render(<ConversationListItemClient
        id="c-1"
        title="Una conversacion"
        isSelected={false}
        projectId={null}
        scopeKind="general"
        scopeEntries={[]}
        accessState="ok"
      />);

    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    expect(screen.getByRole("menu")).toBeInTheDocument();

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
  });

  it("test_clicking_outside_closes_the_open_menu", async () => {
    const user = userEvent.setup();
    render(
      <div>
        <ConversationListItemClient
        id="c-1"
        title="Una conversacion"
        isSelected={false}
        projectId={null}
        scopeKind="general"
        scopeEntries={[]}
        accessState="ok"
      />
        <button type="button">outside</button>
      </div>
    );

    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    expect(screen.getByRole("menu")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "outside" }));
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
  });

  it("test_clicking_renombrar_closes_the_menu_and_mounts_the_rename_field", async () => {
    const user = userEvent.setup();
    render(<ConversationListItemClient
        id="c-1"
        title="Una conversacion"
        isSelected={false}
        projectId={null}
        scopeKind="general"
        scopeEntries={[]}
        accessState="ok"
      />);

    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    await user.click(screen.getByRole("menuitem", { name: /renombrar/i }));

    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(screen.getByTestId("inline-rename-field")).toBeInTheDocument();
    expect(screen.getByTestId("inline-rename-field-conversation-id").textContent).toBe("c-1");
    expect(screen.getByTestId("inline-rename-field-initial-title").textContent).toBe(
      "Una conversacion"
    );
  });

  // Scenario: renombrar una bloqueada edita el título, no la marca (Q3). The marker
  // is presentation only: the rename field starts from the ORIGINAL title.
  it("test_renaming_a_blocked_conversation_prefills_the_original_title", async () => {
    const user = userEvent.setup();
    render(<ConversationListItemClient
        id="c-blocked"
        title="Contrato Arcor 2025"
        isSelected={false}
        projectId={null}
        scopeKind="general"
        scopeEntries={[]}
        accessState="blocked"
      />);

    // Positive half: the row does show the marker before renaming.
    expect(screen.getByText(/Contrato Arcor 2025 \(Conversación no disponible\)/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    await user.click(screen.getByRole("menuitem", { name: /renombrar/i }));

    expect(screen.getByTestId("inline-rename-field-initial-title").textContent).toBe(
      "Contrato Arcor 2025"
    );
  });

  it("test_committing_a_rename_shows_the_new_title_and_restores_the_default_row", async () => {
    const user = userEvent.setup();
    render(<ConversationListItemClient
        id="c-1"
        title="Una conversacion"
        isSelected={false}
        projectId={null}
        scopeKind="general"
        scopeEntries={[]}
        accessState="ok"
      />);

    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    await user.click(screen.getByRole("menuitem", { name: /renombrar/i }));
    await user.click(screen.getByRole("button", { name: "commit-stub" }));

    expect(screen.queryByTestId("inline-rename-field")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Titulo renombrado" })).toBeInTheDocument();
  });

  it("test_cancelling_a_rename_restores_the_original_title", async () => {
    const user = userEvent.setup();
    render(<ConversationListItemClient
        id="c-1"
        title="Una conversacion"
        isSelected={false}
        projectId={null}
        scopeKind="general"
        scopeEntries={[]}
        accessState="ok"
      />);

    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    await user.click(screen.getByRole("menuitem", { name: /renombrar/i }));
    await user.click(screen.getByRole("button", { name: "cancel-stub" }));

    expect(screen.queryByTestId("inline-rename-field")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Una conversacion" })).toBeInTheDocument();
  });

  it("test_clicking_eliminar_closes_the_menu_and_mounts_the_delete_flow_with_active_state", async () => {
    const user = userEvent.setup();
    render(<ConversationListItemClient
        id="c-1"
        title="Una conversacion"
        isSelected
        projectId={null}
        scopeKind="general"
        scopeEntries={[]}
        accessState="ok"
      />);

    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    await user.click(screen.getByRole("menuitem", { name: /eliminar/i }));

    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(screen.getByTestId("delete-flow")).toBeInTheDocument();
    expect(screen.getByTestId("delete-flow-conversation-id").textContent).toBe("c-1");
    expect(screen.getByTestId("delete-flow-is-active").textContent).toBe("true");
  });

  it("test_closing_the_delete_flow_unmounts_it", async () => {
    const user = userEvent.setup();
    render(<ConversationListItemClient
        id="c-1"
        title="Una conversacion"
        isSelected={false}
        projectId={null}
        scopeKind="general"
        scopeEntries={[]}
        accessState="ok"
      />);

    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    await user.click(screen.getByRole("menuitem", { name: /eliminar/i }));
    expect(screen.getByTestId("delete-flow")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "close-stub" }));
    expect(screen.queryByTestId("delete-flow")).not.toBeInTheDocument();
  });

  it("test_clicking_compartir_closes_the_menu_and_mounts_the_share_flow", async () => {
    const user = userEvent.setup();
    render(<ConversationListItemClient
        id="c-1"
        title="Una conversacion"
        isSelected={false}
        projectId={null}
        scopeKind="general"
        scopeEntries={[]}
        accessState="ok"
      />);

    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    await user.click(screen.getByRole("menuitem", { name: /compartir/i }));

    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(screen.getByTestId("share-flow")).toBeInTheDocument();
    expect(screen.getByTestId("share-flow-conversation-id").textContent).toBe("c-1");
  });

  // level-access-grants §gating-de-controles-por-permiso-en-dos-capas (UC-R5):
  // "hides the share action in every conversation when the permission is off".
  // Three of the caller's own rows, three menus opened, none exposes
  // "Compartir" -- MUST NOT render, not merely render disabled or CSS-hidden
  // (the requirement rules both of those out explicitly), so the assertion is
  // `queryByRole` returning null, never a `disabled` check.
  it("test_hides_the_share_action_in_every_conversation_when_the_permission_is_off", async () => {
    mockUseCan.mockReturnValue(false);
    const user = userEvent.setup();
    render(
      <>
        <ConversationListItemClient
          id="c-1"
          title="Primera conversacion"
          isSelected={false}
          projectId={null}
          scopeKind="general"
          scopeEntries={[]}
          accessState="ok"
        />
        <ConversationListItemClient
          id="c-2"
          title="Segunda conversacion"
          isSelected={false}
          projectId={null}
          scopeKind="general"
          scopeEntries={[]}
          accessState="ok"
        />
        <ConversationListItemClient
          id="c-3"
          title="Tercera conversacion"
          isSelected={false}
          projectId={null}
          scopeKind="general"
          scopeEntries={[]}
          accessState="ok"
        />
      </>,
    );

    for (const title of ["Primera conversacion", "Segunda conversacion", "Tercera conversacion"]) {
      await user.click(screen.getByRole("button", { name: new RegExp(`más opciones.*${title}`, "i") }));
      expect(screen.getByRole("menu")).toBeInTheDocument();
      expect(screen.queryByRole("menuitem", { name: /compartir/i })).not.toBeInTheDocument();
      // Close this row's menu before opening the next one -- each row owns its
      // own open/closed state (containerRef-scoped), so nothing forces this,
      // but it keeps the DOM at "one open menu" between iterations.
      await user.click(screen.getByRole("button", { name: new RegExp(`más opciones.*${title}`, "i") }));
    }

    expect(mockUseCan).toHaveBeenCalledWith("compartir_conversaciones");
  });

  it("test_clicking_agregar_a_proyecto_closes_the_menu_and_mounts_the_picker", async () => {
    const user = userEvent.setup();
    render(<ConversationListItemClient
        id="c-1"
        title="Una conversacion"
        isSelected={false}
        projectId={null}
        scopeKind="general"
        scopeEntries={[]}
        accessState="ok"
      />);

    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    await user.click(screen.getByRole("menuitem", { name: /agregar a proyecto/i }));

    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(screen.getByTestId("project-picker-flow")).toBeInTheDocument();
    expect(screen.getByTestId("project-picker-conversation-id").textContent).toBe("c-1");
  });

  it("test_closing_the_project_picker_unmounts_it", async () => {
    const user = userEvent.setup();
    render(<ConversationListItemClient
        id="c-1"
        title="Una conversacion"
        isSelected={false}
        projectId={null}
        scopeKind="general"
        scopeEntries={[]}
        accessState="ok"
      />);

    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    await user.click(screen.getByRole("menuitem", { name: /agregar a proyecto/i }));
    expect(screen.getByTestId("project-picker-flow")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "close-picker-stub" }));
    expect(screen.queryByTestId("project-picker-flow")).not.toBeInTheDocument();
  });

  it("test_closing_the_share_flow_unmounts_it", async () => {
    const user = userEvent.setup();
    render(<ConversationListItemClient
        id="c-1"
        title="Una conversacion"
        isSelected={false}
        projectId={null}
        scopeKind="general"
        scopeEntries={[]}
        accessState="ok"
      />);

    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    await user.click(screen.getByRole("menuitem", { name: /compartir/i }));
    expect(screen.getByTestId("share-flow")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "close-share-stub" }));
    expect(screen.queryByTestId("share-flow")).not.toBeInTheDocument();
  });
});

/**
 * personal-projects §el-par-que-uc-p3-necesita-viaja-en-la-respuesta —
 * the WIRING half: the row hands the flow the pair it read from its own props.
 */
describe("ConversationListItemClient — UC-P3, remove from project", () => {
  it("test_a_grouped_row_offers_quitar_and_an_ungrouped_one_does_not", async () => {
    const user = userEvent.setup();
    const { unmount } = render(
      <ConversationListItemClient
        id="c-1"
        title="Agrupada"
        isSelected={false}
        projectId="pp-9"
        scopeKind="general"
        scopeEntries={[]}
        accessState="ok"
      />
    );
    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    expect(
      screen.getByRole("menuitem", { name: /quitar del proyecto/i })
    ).toBeInTheDocument();
    unmount();

    render(
      <ConversationListItemClient
        id="c-2"
        title="Sin agrupar"
        isSelected={false}
        projectId={null}
        scopeKind="general"
        scopeEntries={[]}
        accessState="ok"
      />
    );
    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    expect(
      screen.queryByRole("menuitem", { name: /quitar del proyecto/i })
    ).not.toBeInTheDocument();
  });

  it("test_the_flow_receives_the_pair_from_the_row_not_the_active_project", async () => {
    // `collectionStore.activeCollectionId` is "p-1" (see beforeEach) and this row's
    // own grouper is "pp-9". If the wrapper read the store instead of the row,
    // this assertion would report "p-1" — which is the exact lying-row defect
    // `chat-query` §sidebar-area-label-... rejects, and the reason the spec
    // requires the pair to be READ FROM THE ROW.
    const user = userEvent.setup();
    render(
      <ConversationListItemClient
        id="c-1"
        title="Agrupada"
        isSelected={false}
        projectId="pp-9"
        scopeKind="general"
        scopeEntries={[]}
        accessState="ok"
      />
    );

    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    await user.click(screen.getByRole("menuitem", { name: /quitar del proyecto/i }));

    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(screen.getByTestId("remove-from-project-project-id")).toHaveTextContent(
      "pp-9"
    );
    expect(
      screen.getByTestId("remove-from-project-conversation-id")
    ).toHaveTextContent("c-1");
  });

  it("test_closing_the_remove_from_project_flow_unmounts_it", async () => {
    const user = userEvent.setup();
    render(
      <ConversationListItemClient
        id="c-1"
        title="Agrupada"
        isSelected={false}
        projectId="pp-9"
        scopeKind="general"
        scopeEntries={[]}
        accessState="ok"
      />
    );

    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    await user.click(screen.getByRole("menuitem", { name: /quitar del proyecto/i }));
    await user.click(screen.getByRole("button", { name: "close-remove-stub" }));

    expect(screen.queryByTestId("remove-from-project-flow")).not.toBeInTheDocument();
  });

  it("test_the_remove_flow_is_not_mounted_by_default", () => {
    render(
      <ConversationListItemClient
        id="c-1"
        title="Agrupada"
        isSelected={false}
        projectId="pp-9"
        scopeKind="general"
        scopeEntries={[]}
        accessState="ok"
      />
    );

    // Same reason the other four flows stay unmounted: it calls
    // `useQueryClient()`, so mounting it on every row would make a
    // `QueryClientProvider` mandatory for every sidebar test file.
    expect(screen.queryByTestId("remove-from-project-flow")).not.toBeInTheDocument();
  });
});
