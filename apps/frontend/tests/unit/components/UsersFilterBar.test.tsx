/**
 * UsersFilterBar.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger D.1 ("usuarios - page", frame 943:23503). Verified
 * directly against the design context dump: exactly 2 dropdown "Text field"
 * controls — "Rol" (node I943:23517;...) and "Responsable" (node
 * I943:23518;...), each independently showing "Todos" as ITS OWN current
 * value — NOT three separate filter chips. Mirrors the exact simplification
 * `SourcesFilterBar.tsx` already applied to the analogous Figma dropdown
 * markup (plain `<label>` + `<select>`, not the Material text-field box).
 *
 * "Nuevo usuario": no create-user modal exists yet (ledger D.3/D.4, out of
 * scope for this sub-batch) — rendered disabled, same rationale as
 * `SourceTableRow.tsx`'s `SyncToggle`: a control with nothing real to do must
 * also LOOK and BEHAVE disabled, not fire a silent no-op.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { UsersFilterBar } from "@/components/molecules/UsersFilterBar";

function renderBar(overrides: Partial<Parameters<typeof UsersFilterBar>[0]> = {}) {
  const props = {
    roleFilter: "all" as const,
    onRoleFilterChange: vi.fn(),
    responsibleFilter: "all" as const,
    onResponsibleFilterChange: vi.fn(),
    responsibleOptions: ["Equipo Fundador", "Martín Gómez", "Sofía Ramírez"],
    ...overrides,
  };
  return { ...render(<UsersFilterBar {...props} />), props };
}

describe("UsersFilterBar — Rol dropdown", () => {
  it("test_filter_bar_renders_todos_plus_the_five_implemented_role_options", () => {
    renderBar();
    const select = screen.getByLabelText("Rol");
    const options = Array.from(select.querySelectorAll("option")).map((o) => o.textContent);
    expect(options).toEqual([
      "Todos",
      "Administrador",
      "Gerente de proyecto",
      "Analista",
      "QA",
      "Lector",
    ]);
  });

  it("test_filter_bar_selecting_a_role_calls_onRoleFilterChange", async () => {
    const user = userEvent.setup();
    const onRoleFilterChange = vi.fn();
    renderBar({ onRoleFilterChange });

    await user.selectOptions(screen.getByLabelText("Rol"), "qa");

    expect(onRoleFilterChange).toHaveBeenCalledWith("qa");
  });

  it("test_filter_bar_selecting_todos_calls_onRoleFilterChange_with_all", async () => {
    const user = userEvent.setup();
    const onRoleFilterChange = vi.fn();
    renderBar({ roleFilter: "qa", onRoleFilterChange });

    await user.selectOptions(screen.getByLabelText("Rol"), "Todos");

    expect(onRoleFilterChange).toHaveBeenCalledWith("all");
  });

  it("test_filter_bar_reflects_the_controlled_role_value", () => {
    renderBar({ roleFilter: "analyst" });
    expect(screen.getByLabelText("Rol")).toHaveValue("analyst");
  });
});

describe("UsersFilterBar — Responsable dropdown", () => {
  it("test_filter_bar_renders_todos_plus_the_supplied_responsible_options", () => {
    renderBar();
    const select = screen.getByLabelText("Responsable");
    const options = Array.from(select.querySelectorAll("option")).map((o) => o.textContent);
    expect(options).toEqual(["Todos", "Equipo Fundador", "Martín Gómez", "Sofía Ramírez"]);
  });

  it("test_filter_bar_selecting_a_responsible_calls_onResponsibleFilterChange", async () => {
    const user = userEvent.setup();
    const onResponsibleFilterChange = vi.fn();
    renderBar({ onResponsibleFilterChange });

    await user.selectOptions(screen.getByLabelText("Responsable"), "Martín Gómez");

    expect(onResponsibleFilterChange).toHaveBeenCalledWith("Martín Gómez");
  });

  it("test_filter_bar_selecting_todos_calls_onResponsibleFilterChange_with_all", async () => {
    const user = userEvent.setup();
    const onResponsibleFilterChange = vi.fn();
    renderBar({ responsibleFilter: "Martín Gómez", onResponsibleFilterChange });

    await user.selectOptions(screen.getByLabelText("Responsable"), "Todos");

    expect(onResponsibleFilterChange).toHaveBeenCalledWith("all");
  });

  it("test_filter_bar_reflects_the_controlled_responsible_value", () => {
    renderBar({ responsibleFilter: "Sofía Ramírez" });
    expect(screen.getByLabelText("Responsable")).toHaveValue("Sofía Ramírez");
  });
});

describe("UsersFilterBar — Nuevo usuario button (no create-user modal exists yet)", () => {
  it("test_filter_bar_renders_the_nuevo_usuario_button_disabled", () => {
    renderBar();
    expect(screen.getByRole("button", { name: "Nuevo usuario" })).toBeDisabled();
  });

  it("test_filter_bar_nuevo_usuario_click_has_no_effect", async () => {
    const user = userEvent.setup();
    renderBar();

    const button = screen.getByRole("button", { name: "Nuevo usuario" });
    await user.click(button);

    expect(button).toBeDisabled();
  });
});
