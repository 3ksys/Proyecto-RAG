/**
 * NewPersonalProjectModal.test.tsx — Strict TDD (RED first). PR6-D, unidad
 * E.15, Figma frame V2 (estilo únicamente).
 *
 * Cambios de estilo puro, sin tocar comportamiento:
 *   - Ícono `Check` en el submit.
 *   - `bg-success` en vez de `bg-accent`.
 *   - "Cancelar" como text button (sin borde), consistente con `NewUserModal`.
 *
 * La descripción de compartido del frame de Figma NO se implementa — el
 * spec `personal-projects` fija que el proyecto es estrictamente personal y
 * no compartible; ese texto de Figma está mal y no se toca acá.
 *
 * Tests:
 *   test_new_personal_project_modal_submit_button_has_success_background
 *   test_new_personal_project_modal_submit_button_renders_a_check_icon
 *   test_new_personal_project_modal_cancel_button_has_no_border_classes
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { NewPersonalProjectModal } from "@/components/organisms/NewPersonalProjectModal";

function renderModal() {
  return render(
    <NewPersonalProjectModal
      open
      onOpenChange={vi.fn()}
      onCreate={vi.fn().mockResolvedValue(undefined)}
    />
  );
}

describe("NewPersonalProjectModal — estilo V2 (E.15)", () => {
  it("test_new_personal_project_modal_submit_button_has_success_background", () => {
    renderModal();
    const submitButton = screen.getByRole("button", { name: /crear proyecto/i });
    expect(submitButton.className).toMatch(/bg-success/);
    expect(submitButton.className).not.toMatch(/bg-accent/);
  });

  it("test_new_personal_project_modal_submit_button_renders_a_check_icon", () => {
    renderModal();
    const submitButton = screen.getByRole("button", { name: /crear proyecto/i });
    expect(submitButton.querySelector("svg")).toBeInTheDocument();
  });

  it("test_new_personal_project_modal_cancel_button_has_no_border_classes", () => {
    renderModal();
    const cancelButton = screen.getByRole("button", { name: /cancelar/i });
    expect(cancelButton.className).not.toMatch(/\bborder\b/);
  });
});
