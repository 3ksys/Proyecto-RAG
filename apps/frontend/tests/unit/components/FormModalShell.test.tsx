/**
 * FormModalShell.test.tsx — Strict TDD (RED first).
 *
 * Extracted from `CreateSourceModal.tsx` (ledger C.3) so `NewUserModal`/`EditUserModal`
 * (ledger D.3/D.4/D.5) reuse the same chrome instead of forking a copy of it. This
 * shell's own regression cover is intentionally thin — `CreateSourceModal.test.tsx`
 * (pre-existing, UNMODIFIED) already exercises the exact recipe end-to-end now that
 * this component is wired in as its implementation.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { FormModalShell } from "@/components/organisms/FormModalShell";

describe("FormModalShell", () => {
  it("test_form_modal_shell_renders_nothing_when_closed", () => {
    render(
      <FormModalShell open={false} onOpenChange={vi.fn()} title="Título">
        <p>contenido</p>
      </FormModalShell>
    );

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("test_form_modal_shell_renders_title_and_children_when_open", () => {
    render(
      <FormModalShell open onOpenChange={vi.fn()} title="Nuevo usuario">
        <p>contenido de prueba</p>
      </FormModalShell>
    );

    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("Nuevo usuario")).toBeInTheDocument();
    expect(within(dialog).getByText("contenido de prueba")).toBeInTheDocument();
  });

  it("test_form_modal_shell_close_button_calls_on_open_change_false", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    render(
      <FormModalShell open onOpenChange={onOpenChange} title="Nuevo usuario">
        <p>contenido</p>
      </FormModalShell>
    );

    await user.click(screen.getByRole("button", { name: /close/i }));

    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  it("test_form_modal_shell_close_icon_is_24px_per_figma", () => {
    render(
      <FormModalShell open onOpenChange={vi.fn()} title="Nuevo usuario">
        <p>contenido</p>
      </FormModalShell>
    );

    const closeButton = screen.getByRole("button", { name: /close/i });
    const icon = closeButton.querySelector("svg");
    expect(icon?.getAttribute("class") ?? "").toContain("h-6");
    expect(icon?.getAttribute("class") ?? "").toContain("w-6");
  });
});
