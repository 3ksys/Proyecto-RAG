/**
 * ConversationRowMenu.test.tsx — Strict TDD (RED first).
 *
 * Pure presentational dropdown panel for the sidebar conversation row's
 * chevron/kebab menu (F.25). Visibility (open/closed) is the CALLER's job — the
 * caller conditionally mounts this component, mirroring UserMenuClient.tsx's own
 * `{open && (<div role="menu">...)}` pattern — so this component itself has no
 * `open` prop and no hooks.
 *
 * Spec: F.25 conversation chevron/kebab menu.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ConversationRowMenu } from "@/components/molecules/ConversationRowMenu";

describe("ConversationRowMenu", () => {
  it("test_renders_menu_role_labelled_by_the_conversation_title", () => {
    render(
      <ConversationRowMenu
        title="Como configuro una nota de credito"
        onRename={vi.fn()}
        onDelete={vi.fn()}
      />
    );

    expect(
      screen.getByRole("menu", { name: /como configuro una nota de credito/i })
    ).toBeInTheDocument();
  });

  it("test_renders_renombrar_and_eliminar_menu_items", () => {
    render(
      <ConversationRowMenu title="Una conversacion" onRename={vi.fn()} onDelete={vi.fn()} />
    );

    expect(screen.getByRole("menuitem", { name: /renombrar/i })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /eliminar/i })).toBeInTheDocument();
  });

  it("test_eliminar_item_is_styled_as_a_destructive_action", () => {
    render(
      <ConversationRowMenu title="Una conversacion" onRename={vi.fn()} onDelete={vi.fn()} />
    );

    expect(screen.getByRole("menuitem", { name: /eliminar/i }).className).toMatch(
      /text-destructive/
    );
  });

  it("test_clicking_renombrar_calls_onRename", async () => {
    const user = userEvent.setup();
    const onRename = vi.fn();
    render(
      <ConversationRowMenu title="Una conversacion" onRename={onRename} onDelete={vi.fn()} />
    );

    await user.click(screen.getByRole("menuitem", { name: /renombrar/i }));
    expect(onRename).toHaveBeenCalledOnce();
  });

  it("test_clicking_eliminar_calls_onDelete", async () => {
    const user = userEvent.setup();
    const onDelete = vi.fn();
    render(
      <ConversationRowMenu title="Una conversacion" onRename={vi.fn()} onDelete={onDelete} />
    );

    await user.click(screen.getByRole("menuitem", { name: /eliminar/i }));
    expect(onDelete).toHaveBeenCalledOnce();
  });
});
