/**
 * RenamePersonalProjectModal.test.tsx — Strict TDD (RED first). PR6-E, E.14.
 *
 * Figma `2395:20631` (600×234): heading "Renombrar proyecto", one field
 * pre-filled with the current name, footer text-button "Cancelar" + a
 * success button with a `Check` icon — same shell/footer recipe
 * `NewPersonalProjectModal` already uses (E.15).
 *
 * No backend gap: `PATCH /personal-projects/{project_id}` already accepts
 * `name` (`personal_projects.py:322`).
 *
 * Spec: personal-projects §fijar-proyecto-es-personal-y-observable (same
 * capability that already owns the project's write surface).
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { RenamePersonalProjectModal } from "@/components/organisms/RenamePersonalProjectModal";

function renderModal(overrides?: { onRename?: (name: string) => Promise<void> }) {
  return render(
    <RenamePersonalProjectModal
      open
      onOpenChange={vi.fn()}
      currentName="Migración de datos"
      onRename={overrides?.onRename ?? vi.fn().mockResolvedValue(undefined)}
    />
  );
}

describe("RenamePersonalProjectModal", () => {
  it("test_rename_personal_project_modal_renders_the_heading_and_prefilled_name", () => {
    renderModal();

    expect(
      screen.getByRole("heading", { name: "Renombrar proyecto" })
    ).toBeInTheDocument();
    expect(screen.getByLabelText(/nombre/i)).toHaveValue("Migración de datos");
  });

  it("test_rename_personal_project_modal_submit_has_success_background_and_check_icon", () => {
    renderModal();

    const submitButton = screen.getByRole("button", { name: /guardar/i });
    expect(submitButton.className).toMatch(/bg-success/);
    expect(submitButton.querySelector("svg")).toBeInTheDocument();
  });

  it("test_rename_personal_project_modal_cancel_is_a_text_button_without_border", () => {
    renderModal();

    const cancelButton = screen.getByRole("button", { name: /cancelar/i });
    expect(cancelButton.className).not.toMatch(/\bborder\b/);
  });

  it("test_rename_personal_project_modal_submit_disabled_when_name_is_unchanged_or_blank", async () => {
    const user = userEvent.setup();
    renderModal();

    const submitButton = screen.getByRole("button", { name: /guardar/i });
    // Unchanged from currentName -> nothing to save.
    expect(submitButton).toBeDisabled();

    const input = screen.getByLabelText(/nombre/i);
    await user.clear(input);
    // Blank -> nothing to send either.
    expect(submitButton).toBeDisabled();

    await user.type(input, "   ");
    expect(submitButton).toBeDisabled();
  });

  it("test_rename_personal_project_modal_submits_the_trimmed_new_name", async () => {
    const user = userEvent.setup();
    const onRename = vi.fn().mockResolvedValue(undefined);
    renderModal({ onRename });

    const input = screen.getByLabelText(/nombre/i);
    await user.clear(input);
    await user.type(input, "  Nuevo nombre  ");
    await user.click(screen.getByRole("button", { name: /guardar/i }));

    expect(onRename).toHaveBeenCalledWith("Nuevo nombre");
  });

  it("test_rename_personal_project_modal_shows_the_error_and_stays_open_on_failure", async () => {
    const user = userEvent.setup();
    const onRename = vi.fn().mockRejectedValue(new Error("No se pudo renombrar el proyecto."));
    renderModal({ onRename });

    const input = screen.getByLabelText(/nombre/i);
    await user.clear(input);
    await user.type(input, "Otro nombre");
    await user.click(screen.getByRole("button", { name: /guardar/i }));

    expect(
      await screen.findByText("No se pudo renombrar el proyecto.")
    ).toBeInTheDocument();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });
});
