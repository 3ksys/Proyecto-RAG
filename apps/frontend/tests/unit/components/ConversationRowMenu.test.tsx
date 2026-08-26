/**
 * ConversationRowMenu.test.tsx — Strict TDD (RED first).
 *
 * Pure presentational dropdown panel for the sidebar conversation row's
 * chevron/kebab menu (F.25/F.30). Visibility (open/closed) is the CALLER's
 * job — the caller conditionally mounts this component, mirroring
 * UserMenuClient.tsx's own `{open && (<div role="menu">...)}` pattern — so
 * this component itself has no `open` prop and no hooks.
 *
 * CORRECTION (identity-authz-and-areas, task 5.9, F.30): the ledger's own
 * major correction (`figma-migration-ledger.json:151`) found the real design
 * shows "Renombrar" + "Compartir" — this menu was mislabeled as "Opciones
 * proyecto" but is the conversation chevron menu. "Eliminar" stays (the user
 * explicitly asked for hard delete, already shipped with its own
 * authorization and tests); what was missing is "Compartir", added here as
 * the second item, ahead of the destructive "Eliminar".
 *
 * Spec: F.25/F.30 conversation chevron/kebab menu.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ConversationRowMenu } from "@/components/molecules/ConversationRowMenu";

function renderMenu(overrides: Partial<Parameters<typeof ConversationRowMenu>[0]> = {}) {
  const props = {
    title: "Una conversacion",
    onRename: vi.fn(),
    onShare: vi.fn(),
    onDelete: vi.fn(),
    ...overrides,
  };
  return { ...render(<ConversationRowMenu {...props} />), props };
}

describe("ConversationRowMenu", () => {
  it("test_renders_menu_role_labelled_by_the_conversation_title", () => {
    renderMenu({ title: "Como configuro una nota de credito" });

    expect(
      screen.getByRole("menu", { name: /como configuro una nota de credito/i })
    ).toBeInTheDocument();
  });

  it("test_renders_renombrar_compartir_and_eliminar_menu_items_in_that_order", () => {
    renderMenu();

    const items = screen.getAllByRole("menuitem").map((item) => item.textContent);
    expect(items).toEqual([
      expect.stringMatching(/renombrar/i),
      expect.stringMatching(/compartir/i),
      expect.stringMatching(/eliminar/i),
    ]);
  });

  it("test_eliminar_item_is_styled_as_a_destructive_action", () => {
    renderMenu();

    expect(screen.getByRole("menuitem", { name: /eliminar/i }).className).toMatch(
      /text-destructive/
    );
  });

  it("test_compartir_item_is_not_styled_as_a_destructive_action: sharing well is not an error", () => {
    renderMenu();

    expect(screen.getByRole("menuitem", { name: /compartir/i }).className).not.toMatch(
      /text-destructive/
    );
  });

  it("test_clicking_renombrar_calls_onRename", async () => {
    const user = userEvent.setup();
    const { props } = renderMenu();

    await user.click(screen.getByRole("menuitem", { name: /renombrar/i }));
    expect(props.onRename).toHaveBeenCalledOnce();
  });

  it("test_clicking_compartir_calls_onShare", async () => {
    const user = userEvent.setup();
    const { props } = renderMenu();

    await user.click(screen.getByRole("menuitem", { name: /compartir/i }));
    expect(props.onShare).toHaveBeenCalledOnce();
  });

  it("test_clicking_eliminar_calls_onDelete", async () => {
    const user = userEvent.setup();
    const { props } = renderMenu();

    await user.click(screen.getByRole("menuitem", { name: /eliminar/i }));
    expect(props.onDelete).toHaveBeenCalledOnce();
  });
});
