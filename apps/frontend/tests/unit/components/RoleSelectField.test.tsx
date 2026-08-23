/**
 * RoleSelectField.test.tsx — Strict TDD (RED first).
 *
 * Shared "Rol" dropdown for ledger D.3 (Nuevo usuario) and D.4/D.5 (Editar usuario).
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { RoleSelectField } from "@/components/molecules/RoleSelectField";

describe("RoleSelectField", () => {
  it("test_role_select_field_renders_the_placeholder_option_when_value_is_empty", () => {
    render(<RoleSelectField value="" onChange={vi.fn()} />);

    expect(screen.getByRole("combobox", { name: "Rol" })).toHaveValue("");
    expect(screen.getByText("Seleccionar rol")).toBeInTheDocument();
  });

  it("test_role_select_field_renders_all_five_implemented_roles_plus_the_placeholder", () => {
    render(<RoleSelectField value="" onChange={vi.fn()} />);

    expect(screen.getAllByRole("option")).toHaveLength(6);
    expect(screen.getByRole("option", { name: "Administrador" })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "Gerente de proyecto" })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "Analista" })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "QA" })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "Lector" })).toBeInTheDocument();
  });

  it("test_role_select_field_shows_the_current_value", () => {
    render(<RoleSelectField value="analyst" onChange={vi.fn()} />);

    expect(screen.getByRole("combobox", { name: "Rol" })).toHaveValue("analyst");
  });

  it("test_role_select_field_calls_on_change_with_the_selected_role", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<RoleSelectField value="" onChange={onChange} />);

    await user.selectOptions(screen.getByRole("combobox", { name: "Rol" }), "qa");

    expect(onChange).toHaveBeenCalledWith("qa");
  });

  it("test_role_select_field_disabled_marks_the_select_disabled", () => {
    render(<RoleSelectField value="" onChange={vi.fn()} disabled />);

    expect(screen.getByRole("combobox", { name: "Rol" })).toBeDisabled();
  });
});
