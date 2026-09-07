/**
 * PersonalProjectCardMenu.test.tsx — Strict TDD (RED first). E.9/E.11/E.12.
 *
 * Figma `2395:20143` (unpinned) / `2395:20546` (pinned): kebab menu with
 * Desfijar|Fijar · Renombrar · Eliminar.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { PersonalProjectCardMenu } from "@/components/molecules/PersonalProjectCardMenu";

describe("PersonalProjectCardMenu", () => {
  it("test_personal_project_card_menu_renders_three_items_labeled_fijar_when_unpinned", () => {
    render(
      <PersonalProjectCardMenu
        projectName="Migración de datos"
        pinned={false}
        onTogglePin={vi.fn()}
        onRename={vi.fn()}
        onDelete={vi.fn()}
      />
    );

    const menu = screen.getByRole("menu", { name: 'Opciones de "Migración de datos"' });
    const items = screen.getAllByRole("menuitem");
    expect(items).toHaveLength(3);
    expect(items.map((i) => i.textContent)).toEqual(["Fijar", "Renombrar", "Eliminar"]);
    expect(menu).toBeInTheDocument();
  });

  it("test_personal_project_card_menu_labels_desfijar_when_pinned", () => {
    render(
      <PersonalProjectCardMenu
        projectName="Migración de datos"
        pinned
        onTogglePin={vi.fn()}
        onRename={vi.fn()}
        onDelete={vi.fn()}
      />
    );

    expect(screen.getAllByRole("menuitem").map((i) => i.textContent)).toEqual([
      "Desfijar",
      "Renombrar",
      "Eliminar",
    ]);
  });

  it("test_personal_project_card_menu_pin_item_calls_ontogglepin_with_the_opposite_state", () => {
    const onTogglePin = vi.fn();
    render(
      <PersonalProjectCardMenu
        projectName="X"
        pinned={false}
        onTogglePin={onTogglePin}
        onRename={vi.fn()}
        onDelete={vi.fn()}
      />
    );

    screen.getByRole("menuitem", { name: "Fijar" }).click();
    expect(onTogglePin).toHaveBeenCalledWith(true);
  });

  it("test_personal_project_card_menu_rename_and_delete_call_their_callbacks", () => {
    const onRename = vi.fn();
    const onDelete = vi.fn();
    render(
      <PersonalProjectCardMenu
        projectName="X"
        pinned={false}
        onTogglePin={vi.fn()}
        onRename={onRename}
        onDelete={onDelete}
      />
    );

    screen.getByRole("menuitem", { name: "Renombrar" }).click();
    screen.getByRole("menuitem", { name: "Eliminar" }).click();
    expect(onRename).toHaveBeenCalledTimes(1);
    expect(onDelete).toHaveBeenCalledTimes(1);
  });
});
