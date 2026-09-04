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
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { projectStore } from "@/stores/projectStore";
import { ConversationListItemClient } from "@/components/molecules/ConversationListItemClient";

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

beforeEach(() => {
  projectStore.setState({ activeProjectId: "p-1" });
});

describe("ConversationListItemClient", () => {
  it("test_closed_by_default_renders_the_row_and_no_menu_or_flows", () => {
    render(<ConversationListItemClient id="c-1" title="Una conversacion" isSelected={false} />);

    expect(screen.getByRole("link", { name: "Una conversacion" })).toBeInTheDocument();
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(screen.queryByTestId("inline-rename-field")).not.toBeInTheDocument();
    expect(screen.queryByTestId("delete-flow")).not.toBeInTheDocument();
    expect(screen.queryByTestId("share-flow")).not.toBeInTheDocument();
    expect(screen.queryByTestId("project-picker-flow")).not.toBeInTheDocument();
  });

  it("test_clicking_the_trigger_opens_the_menu", async () => {
    const user = userEvent.setup();
    render(<ConversationListItemClient id="c-1" title="Una conversacion" isSelected={false} />);

    await user.click(screen.getByRole("button", { name: /más opciones/i }));

    expect(screen.getByRole("menu")).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /renombrar/i })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /compartir/i })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /eliminar/i })).toBeInTheDocument();
  });

  it("test_escape_closes_the_open_menu", async () => {
    const user = userEvent.setup();
    render(<ConversationListItemClient id="c-1" title="Una conversacion" isSelected={false} />);

    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    expect(screen.getByRole("menu")).toBeInTheDocument();

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
  });

  it("test_clicking_outside_closes_the_open_menu", async () => {
    const user = userEvent.setup();
    render(
      <div>
        <ConversationListItemClient id="c-1" title="Una conversacion" isSelected={false} />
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
    render(<ConversationListItemClient id="c-1" title="Una conversacion" isSelected={false} />);

    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    await user.click(screen.getByRole("menuitem", { name: /renombrar/i }));

    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(screen.getByTestId("inline-rename-field")).toBeInTheDocument();
    expect(screen.getByTestId("inline-rename-field-conversation-id").textContent).toBe("c-1");
    expect(screen.getByTestId("inline-rename-field-initial-title").textContent).toBe(
      "Una conversacion"
    );
  });

  it("test_committing_a_rename_shows_the_new_title_and_restores_the_default_row", async () => {
    const user = userEvent.setup();
    render(<ConversationListItemClient id="c-1" title="Una conversacion" isSelected={false} />);

    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    await user.click(screen.getByRole("menuitem", { name: /renombrar/i }));
    await user.click(screen.getByRole("button", { name: "commit-stub" }));

    expect(screen.queryByTestId("inline-rename-field")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Titulo renombrado" })).toBeInTheDocument();
  });

  it("test_cancelling_a_rename_restores_the_original_title", async () => {
    const user = userEvent.setup();
    render(<ConversationListItemClient id="c-1" title="Una conversacion" isSelected={false} />);

    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    await user.click(screen.getByRole("menuitem", { name: /renombrar/i }));
    await user.click(screen.getByRole("button", { name: "cancel-stub" }));

    expect(screen.queryByTestId("inline-rename-field")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Una conversacion" })).toBeInTheDocument();
  });

  it("test_clicking_eliminar_closes_the_menu_and_mounts_the_delete_flow_with_active_state", async () => {
    const user = userEvent.setup();
    render(<ConversationListItemClient id="c-1" title="Una conversacion" isSelected />);

    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    await user.click(screen.getByRole("menuitem", { name: /eliminar/i }));

    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(screen.getByTestId("delete-flow")).toBeInTheDocument();
    expect(screen.getByTestId("delete-flow-conversation-id").textContent).toBe("c-1");
    expect(screen.getByTestId("delete-flow-is-active").textContent).toBe("true");
  });

  it("test_closing_the_delete_flow_unmounts_it", async () => {
    const user = userEvent.setup();
    render(<ConversationListItemClient id="c-1" title="Una conversacion" isSelected={false} />);

    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    await user.click(screen.getByRole("menuitem", { name: /eliminar/i }));
    expect(screen.getByTestId("delete-flow")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "close-stub" }));
    expect(screen.queryByTestId("delete-flow")).not.toBeInTheDocument();
  });

  it("test_clicking_compartir_closes_the_menu_and_mounts_the_share_flow", async () => {
    const user = userEvent.setup();
    render(<ConversationListItemClient id="c-1" title="Una conversacion" isSelected={false} />);

    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    await user.click(screen.getByRole("menuitem", { name: /compartir/i }));

    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(screen.getByTestId("share-flow")).toBeInTheDocument();
    expect(screen.getByTestId("share-flow-conversation-id").textContent).toBe("c-1");
  });

  it("test_clicking_agregar_a_proyecto_closes_the_menu_and_mounts_the_picker", async () => {
    const user = userEvent.setup();
    render(<ConversationListItemClient id="c-1" title="Una conversacion" isSelected={false} />);

    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    await user.click(screen.getByRole("menuitem", { name: /agregar a proyecto/i }));

    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(screen.getByTestId("project-picker-flow")).toBeInTheDocument();
    expect(screen.getByTestId("project-picker-conversation-id").textContent).toBe("c-1");
  });

  it("test_closing_the_project_picker_unmounts_it", async () => {
    const user = userEvent.setup();
    render(<ConversationListItemClient id="c-1" title="Una conversacion" isSelected={false} />);

    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    await user.click(screen.getByRole("menuitem", { name: /agregar a proyecto/i }));
    expect(screen.getByTestId("project-picker-flow")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "close-picker-stub" }));
    expect(screen.queryByTestId("project-picker-flow")).not.toBeInTheDocument();
  });

  it("test_closing_the_share_flow_unmounts_it", async () => {
    const user = userEvent.setup();
    render(<ConversationListItemClient id="c-1" title="Una conversacion" isSelected={false} />);

    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    await user.click(screen.getByRole("menuitem", { name: /compartir/i }));
    expect(screen.getByTestId("share-flow")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "close-share-stub" }));
    expect(screen.queryByTestId("share-flow")).not.toBeInTheDocument();
  });
});
