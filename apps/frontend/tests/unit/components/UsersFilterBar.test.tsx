/**
 * UsersFilterBar.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger D.1 ("usuarios - page", frame 943:23503).
 *
 * CORRECTION (identity-authz-and-areas, task 5.9): the "Responsable" dropdown
 * is REMOVED. It filtered a mock-only field with no backend concept anywhere
 * — verified against the real `GET /users` response (`UserManagementRow`,
 * `types/api.ts`): no such concept exists. Only "Rol" remains, which the
 * real listing genuinely supports filtering on client-side.
 *
 * "Nuevo usuario": disabled ONLY when no `onNewUser` handler is supplied —
 * `NewUserModal` (ledger D.3, real-wired in task 5.9) is now mounted by the
 * page, so `renderBar`'s default (no handler) exercises the "nothing to do"
 * disabled state; a caller supplying `onNewUser` gets an enabled button.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { UsersFilterBar } from "@/components/molecules/UsersFilterBar";

function renderBar(overrides: Partial<Parameters<typeof UsersFilterBar>[0]> = {}) {
  const props = {
    roleFilter: "all" as const,
    onRoleFilterChange: vi.fn(),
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

  it("test_filter_bar_no_longer_renders_a_responsable_dropdown", () => {
    renderBar();
    expect(screen.queryByLabelText("Responsable")).not.toBeInTheDocument();
  });
});

describe("UsersFilterBar — Nuevo usuario button", () => {
  it("test_filter_bar_renders_the_nuevo_usuario_button_disabled_without_a_handler", () => {
    renderBar();
    expect(screen.getByRole("button", { name: "Nuevo usuario" })).toBeDisabled();
  });

  it("test_filter_bar_nuevo_usuario_click_has_no_effect_without_a_handler", async () => {
    const user = userEvent.setup();
    renderBar();

    const button = screen.getByRole("button", { name: "Nuevo usuario" });
    await user.click(button);

    expect(button).toBeDisabled();
  });

  it("test_filter_bar_renders_the_nuevo_usuario_button_enabled_when_a_handler_is_supplied", async () => {
    const user = userEvent.setup();
    const onNewUser = vi.fn();
    renderBar({ onNewUser });

    const button = screen.getByRole("button", { name: "Nuevo usuario" });
    expect(button).toBeEnabled();

    await user.click(button);
    expect(onNewUser).toHaveBeenCalledTimes(1);
  });
});
