/**
 * UsersFilterBar.test.tsx — Strict TDD (RED first).
 *
 * PR3b: el filtro "Rol" muere con el enum y lo reemplaza "Acceso" — el SUJETO.
 *
 * LAS OPCIONES LLEGAN COMO PROP, Y NO SE DERIVAN ACÁ
 * ---------------------------------------------------
 * Este componente es puro y no lee ningún hook, así que las opciones las
 * calcula el llamante con `subjectFilterOptions` sobre las filas cargadas. Eso
 * es correcto para FILTRAR —sólo se puede filtrar lo que se cargó— y sería
 * catastrófico para ASIGNAR: la primera persona de un Área no sería creable
 * nunca. Las opciones asignables del alta salen de `GET /areas`.
 *
 * "Nuevo usuario": deshabilitado SÓLO cuando no hay handler.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { UsersFilterBar } from "@/components/molecules/UsersFilterBar";
import type { SubjectFilterOption } from "@/lib/users/userSubject";
import type { UserStatusFilterOption } from "@/lib/users/usersFilter";

const OPTIONS: SubjectFilterOption[] = [
  { value: "all", label: "Todos" },
  { value: "admin", label: "Administrador" },
  { value: "unassigned", label: "Sin asignar" },
  { value: "area:a-mkt", label: "Marketing" },
  { value: "area:a-tech", label: "Tecnología" },
];

const STATUS_OPTIONS: UserStatusFilterOption[] = [
  { value: "all", label: "Todos los estados" },
  { value: "active", label: "Activo" },
  { value: "pending", label: "Pendiente" },
  { value: "inactive", label: "Inactivo" },
];

function renderBar(overrides: Partial<Parameters<typeof UsersFilterBar>[0]> = {}) {
  const props = {
    subjectFilter: "all" as const,
    subjectOptions: OPTIONS,
    onSubjectFilterChange: vi.fn(),
    searchValue: "",
    onSearchChange: vi.fn(),
    statusFilter: "all" as const,
    statusOptions: STATUS_OPTIONS,
    onStatusFilterChange: vi.fn(),
    ...overrides,
  };
  return { ...render(<UsersFilterBar {...props} />), props };
}

describe("UsersFilterBar — Acceso dropdown", () => {
  it("test_filter_bar_renders_exactly_the_options_it_is_given", () => {
    // Aserción sobre la lista COMPLETA y no sobre "contiene": un componente que
    // agregara opciones propias —los 5 roles del enum retirado, por ejemplo—
    // pasaría un `toContain` y ofrecería filtros que no filtran nada.
    renderBar();
    const select = screen.getByLabelText("Acceso");
    const options = Array.from(select.querySelectorAll("option")).map((o) => o.textContent);
    expect(options).toEqual([
      "Todos",
      "Administrador",
      "Sin asignar",
      "Marketing",
      "Tecnología",
    ]);
  });

  it("test_filter_bar_renders_only_todos_when_the_list_is_empty", () => {
    renderBar({ subjectOptions: [{ value: "all", label: "Todos" }] });
    const options = Array.from(
      screen.getByLabelText("Acceso").querySelectorAll("option")
    ).map((o) => o.textContent);
    expect(options).toEqual(["Todos"]);
  });

  it("test_filter_bar_selecting_an_area_calls_onSubjectFilterChange_with_its_prefixed_value", async () => {
    const user = userEvent.setup();
    const onSubjectFilterChange = vi.fn();
    renderBar({ onSubjectFilterChange });

    await user.selectOptions(screen.getByLabelText("Acceso"), "area:a-tech");

    expect(onSubjectFilterChange).toHaveBeenCalledWith("area:a-tech");
  });

  it("test_filter_bar_selecting_sin_asignar_calls_onSubjectFilterChange_with_unassigned", async () => {
    const user = userEvent.setup();
    const onSubjectFilterChange = vi.fn();
    renderBar({ onSubjectFilterChange });

    await user.selectOptions(screen.getByLabelText("Acceso"), "unassigned");

    expect(onSubjectFilterChange).toHaveBeenCalledWith("unassigned");
  });

  it("test_filter_bar_reflects_the_controlled_value", () => {
    renderBar({ subjectFilter: "area:a-mkt" });
    expect(screen.getByLabelText("Acceso")).toHaveValue("area:a-mkt");
  });

  it("test_filter_bar_no_longer_renders_a_rol_dropdown: el enum se retiró", () => {
    renderBar();
    expect(screen.queryByLabelText("Rol")).not.toBeInTheDocument();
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

describe("UsersFilterBar — buscador general (P-10)", () => {
  it("test_users_filter_bar_renders_the_global_search_box", () => {
    renderBar({ searchValue: "ana" });
    const box = screen.getByRole("textbox", { name: "Buscar en todas las columnas" });
    expect(box).toHaveAttribute("placeholder", "Buscar en todas las columnas");
    expect(box).toHaveValue("ana");
  });

  it("test_users_filter_bar_typing_calls_on_search_change", async () => {
    const user = userEvent.setup();
    const onSearchChange = vi.fn();
    renderBar({ onSearchChange });
    await user.type(screen.getByRole("textbox", { name: "Buscar en todas las columnas" }), "l");
    expect(onSearchChange).toHaveBeenCalledWith("l");
  });
});

describe("UsersFilterBar — Estado dropdown (RELIABILITY-002)", () => {
  it("test_users_filter_bar_renders_the_estado_dropdown_with_the_given_options", () => {
    renderBar();
    const options = Array.from(
      screen.getByRole("combobox", { name: "Estado" }).querySelectorAll("option")
    ).map((o) => [o.getAttribute("value"), o.textContent]);
    expect(options).toEqual([
      ["all", "Todos los estados"],
      ["active", "Activo"],
      ["pending", "Pendiente"],
      ["inactive", "Inactivo"],
    ]);
  });

  it("test_users_filter_bar_selecting_activo_calls_on_status_filter_change_with_active", async () => {
    const user = userEvent.setup();
    const onStatusFilterChange = vi.fn();
    renderBar({ onStatusFilterChange });
    await user.selectOptions(screen.getByRole("combobox", { name: "Estado" }), "active");
    expect(onStatusFilterChange).toHaveBeenCalledWith("active");
  });

  it("test_users_filter_bar_estado_reflects_the_controlled_value", () => {
    renderBar({ statusFilter: "inactive" });
    expect(screen.getByRole("combobox", { name: "Estado" })).toHaveValue("inactive");
  });
});
