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
 * PR4 (personal-projects, UC-P2): a FOURTH item, "Agregar a proyecto", between
 * "Renombrar" and "Compartir". The order test below is renamed rather than
 * relaxed — its whole value is that it pins the exact set and sequence, and a
 * test that stopped naming them would stop noticing an item appearing or
 * vanishing. Grouping: the first two are personal operations on the caller's
 * own row, "Compartir" is the only one that leaves the caller, and "Eliminar"
 * stays last as the destructive one. No live requirement names the previous
 * set (grepped across `openspec/specs` and `openspec/changes`; only archived
 * changes mention it), so this is an addition, not a contradicted MUST.
 *
 * Spec: F.25/F.30 conversation chevron/kebab menu; personal-projects UC-P2.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ConversationRowMenu } from "@/components/molecules/ConversationRowMenu";

function renderMenu(overrides: Partial<Parameters<typeof ConversationRowMenu>[0]> = {}) {
  const props = {
    title: "Una conversacion",
    // UNGROUPED by default. `null` is a real state, not a placeholder: most
    // rows in the history are not in any personal project, so the default
    // fixture is the common case and every grouped assertion has to say so.
    projectId: null as string | null,
    onRename: vi.fn(),
    onAddToProject: vi.fn(),
    onRemoveFromProject: vi.fn(),
    onShare: vi.fn(),
    onDelete: vi.fn(),
    // Default ON: most existing tests in this file exercise "Compartir" as
    // present. The dedicated gate test below sets it to `false`.
    canShare: true,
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

  it("test_renders_renombrar_agregar_a_proyecto_compartir_and_eliminar_menu_items_in_that_order", () => {
    // An UNGROUPED row: exactly four items, and "Quitar del proyecto" is NOT
    // one of them. Asserted as an EQUALITY so an item appearing or vanishing is
    // noticed, which is the only reason this test exists.
    renderMenu();

    const items = screen.getAllByRole("menuitem").map((item) => item.textContent);
    expect(items).toEqual([
      expect.stringMatching(/renombrar/i),
      expect.stringMatching(/agregar a proyecto/i),
      expect.stringMatching(/compartir/i),
      expect.stringMatching(/eliminar/i),
    ]);
  });

  it("test_agregar_a_proyecto_item_invokes_its_callback", async () => {
    const user = userEvent.setup();
    const { props } = renderMenu();

    await user.click(screen.getByRole("menuitem", { name: /agregar a proyecto/i }));

    expect(props.onAddToProject).toHaveBeenCalledTimes(1);
    expect(props.onRename).not.toHaveBeenCalled();
    expect(props.onShare).not.toHaveBeenCalled();
    expect(props.onDelete).not.toHaveBeenCalled();
  });

  // level-access-grants §gating-de-controles-por-permiso-en-dos-capas (UC-R5):
  // `canShare={false}` MUST NOT render "Compartir" at all -- not disabled,
  // not present-but-hidden. Asserted by absence from the role query, and the
  // other three items MUST still be there so this is not "the whole menu
  // vanished".
  it("test_canShare_false_omits_the_compartir_item_entirely", () => {
    renderMenu({ canShare: false });

    expect(screen.queryByRole("menuitem", { name: /compartir/i })).not.toBeInTheDocument();
    const items = screen.getAllByRole("menuitem").map((item) => item.textContent);
    expect(items).toEqual([
      expect.stringMatching(/renombrar/i),
      expect.stringMatching(/agregar a proyecto/i),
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

/**
 * personal-projects §el-par-que-uc-p3-necesita-viaja-en-la-respuesta.
 *
 * The offer is a function of THE ROW's `project_id` and of nothing else. The
 * previous contract made this unbuildable: the listing projection had four
 * fields and none was the grouper, so a menu could only have guessed — and the
 * guess available was the client's "active project", which is the lying-row
 * defect already rejected for the area label.
 */
describe("ConversationRowMenu — UC-P3, remove from project", () => {
  it("remove from project is offered only for a grouped conversation", () => {
    // THE PAIR IS THE TEST. Each half alone is satisfied by a wrong
    // implementation: "always render it" passes the grouped case, "never render
    // it" passes the ungrouped one. Only both together pin the condition.
    const { unmount } = renderMenu({ projectId: "pp-1" });
    expect(
      screen.getByRole("menuitem", { name: /quitar del proyecto/i })
    ).toBeInTheDocument();
    unmount();

    renderMenu({ projectId: null });
    expect(
      screen.queryByRole("menuitem", { name: /quitar del proyecto/i })
    ).not.toBeInTheDocument();
  });

  it("test_quitar_del_proyecto_item_invokes_its_callback", async () => {
    const user = userEvent.setup();
    const { props } = renderMenu({ projectId: "pp-1" });

    await user.click(screen.getByRole("menuitem", { name: /quitar del proyecto/i }));

    expect(props.onRemoveFromProject).toHaveBeenCalledTimes(1);
  });

  it("test_a_grouped_row_renders_the_five_items_in_order", () => {
    // The grouped counterpart of the four-item order test. "Quitar del
    // proyecto" sits next to "Agregar a proyecto" because they are the same
    // axis — grouping — and both stay ahead of "Compartir", the only item that
    // leaves the caller, and of the destructive "Eliminar".
    renderMenu({ projectId: "pp-1" });

    const items = screen.getAllByRole("menuitem").map((item) => item.textContent);
    expect(items).toEqual([
      expect.stringMatching(/renombrar/i),
      expect.stringMatching(/agregar a proyecto/i),
      expect.stringMatching(/quitar del proyecto/i),
      expect.stringMatching(/compartir/i),
      expect.stringMatching(/eliminar/i),
    ]);
  });
});
