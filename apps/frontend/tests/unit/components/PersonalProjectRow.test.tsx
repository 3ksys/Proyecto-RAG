/**
 * PersonalProjectRow.test.tsx — Strict TDD (RED first). E.9/E.11/E.12.
 *
 * Figma `2392:16824`'s card (373×118): name + pin glyph beside the name
 * (ONLY when pinned) + kebab top-right + `LastUpdatedLabel` below. REPLACES
 * the two always-visible icon buttons (Pin/PinOff, Trash2) with a single
 * kebab that opens `PersonalProjectCardMenu` (Desfijar|Fijar · Renombrar ·
 * Eliminar) — the two-icon-button row was a `<li>` layout this card retires.
 *
 * Spec: personal-projects
 *   §fijar-proyecto-es-personal-y-observable
 *   §quitar-o-eliminar-no-destruye-conversaciones
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { PersonalProjectRow } from "@/components/molecules/PersonalProjectRow";
import type { PersonalProject } from "@/types/api";

function project(overrides: Partial<PersonalProject> = {}): PersonalProject {
  return {
    id: "pp-1",
    name: "Migración de datos",
    pinned: false,
    updated_at: "2026-08-15T10:00:00Z",
    ...overrides,
  };
}

function renderRow(overrides?: {
  project?: PersonalProject;
  onTogglePin?: (pinned: boolean) => void;
  onRequestDelete?: () => void;
  onRequestRename?: () => void;
}) {
  return render(
    <PersonalProjectRow
      project={overrides?.project ?? project()}
      onTogglePin={overrides?.onTogglePin ?? vi.fn()}
      onRequestDelete={overrides?.onRequestDelete ?? vi.fn()}
      onRequestRename={overrides?.onRequestRename ?? vi.fn()}
    />
  );
}

describe("PersonalProjectRow — card", () => {
  it("test_personal_project_row_links_to_its_detail_screen", () => {
    renderRow();
    expect(screen.getByRole("link", { name: /Migración de datos/ })).toHaveAttribute(
      "href",
      "/projects/pp-1"
    );
  });

  it("test_personal_project_row_renders_the_last_updated_date", () => {
    renderRow();
    expect(screen.getByText("15/08/2026")).toBeInTheDocument();
  });

  it("test_personal_project_row_shows_no_pin_glyph_when_unpinned", () => {
    renderRow({ project: project({ pinned: false }) });
    expect(screen.queryByTestId("personal-project-pin-glyph")).not.toBeInTheDocument();
  });

  // rebrand-tekiio-ui, personal-projects §pantalla-de-proyectos-contrato-visual-del-rebrand:
  // Surface card, 1px On Secondary border, radius 12; title-lg title, more_vert 24, date
  // body-lg in Outline.
  it("test_project_card_follows_rebrand_contract", () => {
    const { container } = renderRow();
    const card = (container.firstElementChild?.getAttribute("class") ?? "").split(/\s+/);
    expect(card).toEqual(
      expect.arrayContaining(["bg-card", "border", "border-accent-foreground", "rounded-xl", "px-5", "py-6", "gap-4"])
    );
    const title = (screen.getByTestId("personal-project-name").getAttribute("class") ?? "").split(/\s+/);
    expect(title).toContain("text-title-lg");
    const date = (screen.getByText("15/08/2026").getAttribute("class") ?? "").split(/\s+/);
    expect(date).toEqual(expect.arrayContaining(["text-body-lg", "text-input"]));
    const kebabIcon = screen.getByRole("button", { name: /Más opciones/ }).querySelector("svg");
    expect(kebabIcon?.getAttribute("class")?.split(/\s+/)).toEqual(expect.arrayContaining(["h-6", "w-6"]));
  });

  it("test_personal_project_row_shows_a_pin_glyph_beside_the_name_when_pinned", () => {
    renderRow({ project: project({ pinned: true }) });
    expect(screen.getByTestId("personal-project-pin-glyph")).toBeInTheDocument();
  });

  it("test_personal_project_row_kebab_opens_the_card_menu", async () => {
    const user = userEvent.setup();
    renderRow();

    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    expect(screen.getByRole("menu")).toBeInTheDocument();
  });

  it("test_personal_project_row_menu_rename_calls_onrequestrename_and_closes_the_menu", async () => {
    const user = userEvent.setup();
    const onRequestRename = vi.fn();
    renderRow({ onRequestRename });

    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    await user.click(screen.getByRole("menuitem", { name: "Renombrar" }));

    expect(onRequestRename).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
  });

  it("test_personal_project_row_menu_delete_calls_onrequestdelete_and_closes_the_menu", async () => {
    const user = userEvent.setup();
    const onRequestDelete = vi.fn();
    renderRow({ onRequestDelete });

    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    await user.click(screen.getByRole("menuitem", { name: "Eliminar" }));

    expect(onRequestDelete).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
  });

  it("test_personal_project_row_menu_pin_calls_ontogglepin_and_closes_the_menu", async () => {
    const user = userEvent.setup();
    const onTogglePin = vi.fn();
    renderRow({ project: project({ pinned: false }), onTogglePin });

    await user.click(screen.getByRole("button", { name: /más opciones/i }));
    await user.click(screen.getByRole("menuitem", { name: "Fijar" }));

    expect(onTogglePin).toHaveBeenCalledWith(true);
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
  });

  it("test_personal_project_row_no_longer_renders_the_old_always_visible_icon_buttons", () => {
    renderRow();
    expect(screen.queryByRole("button", { name: /^Fijar "/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Eliminar "/ })).not.toBeInTheDocument();
  });
});
