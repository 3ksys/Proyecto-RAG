/**
 * DeletePersonalProjectDialog.test.tsx — Strict TDD (RED first). PR6-D,
 * unidad E.16 — AUDIT ONLY, sin cambio de código.
 *
 * Figma pinta el botón de confirmación como `Button - Success` (verde) para
 * una acción DESTRUCTIVA — casi seguro un error de diseño. El código ya usa
 * `bg-destructive`, que es lo correcto para "Eliminar". Decisión: se
 * conserva el título específico del código (`¿Eliminar "{projectName}"?`)
 * en vez del genérico "Eliminar proyecto" de Figma. Este test sólo BLOQUEA
 * una regresión futura a verde — no cambia comportamiento.
 *
 * Tests:
 *   test_delete_personal_project_dialog_confirm_button_stays_destructive_not_green
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { DeletePersonalProjectDialog } from "@/components/molecules/DeletePersonalProjectDialog";

describe("DeletePersonalProjectDialog — audit E.16 (Figma pinta el botón verde, el código no debe seguirlo)", () => {
  it("test_delete_personal_project_dialog_confirm_button_stays_destructive_not_green", () => {
    render(
      <DeletePersonalProjectDialog
        open
        projectName="Migración Q3"
        onConfirm={vi.fn()}
        onOpenChange={vi.fn()}
      />
    );

    const confirmButton = screen.getByRole("button", { name: /^eliminar$/i });
    expect(confirmButton.className).toMatch(/bg-destructive/);
    expect(confirmButton.className).not.toMatch(/bg-success/);
  });
});
