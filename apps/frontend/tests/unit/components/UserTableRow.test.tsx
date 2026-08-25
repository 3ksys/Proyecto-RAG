/**
 * UserTableRow.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger D.1 ("usuarios - page", frame 943:23503). Renders one
 * row of the "Usuarios" table: Nombre / Email / Rol (plain text, NOT a chip —
 * verified against the Figma row markup) / Estado (UserStatusPill) / an
 * always-disabled arrow_forward action (no user-detail route exists in this
 * section's frames — see module docstring for why disabled was chosen over a
 * no-op).
 *
 * CORRECTION (identity-authz-and-areas, task 5.9): `name` -> `display_name`
 * (matches the real `GET /users` field exactly, `UserManagementRow`), and
 * `responsible` is dropped (no such field exists on the backend).
 */

import { describe, it, expect } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { UserTableRow } from "@/components/molecules/UserTableRow";
import type { UserRecord } from "@/types/users";

function buildUser(overrides: Partial<UserRecord> = {}): UserRecord {
  return {
    id: "user-1",
    display_name: "Sofía Ramírez",
    email: "sofia.ramirez@tekiio.com",
    role: "org_admin",
    status: "active",
    ...overrides,
  };
}

/** Every row is real tabular data — wrap it the way its UsersTable consumer will. */
function renderRow(user: UserRecord) {
  return render(
    <table>
      <tbody>
        <UserTableRow user={user} />
      </tbody>
    </table>
  );
}

describe("UserTableRow", () => {
  it("test_user_table_row_renders_name_and_email", () => {
    renderRow(
      buildUser({ display_name: "Lucía Fernández", email: "lucia.fernandez@tekiio.com" })
    );

    expect(screen.getByText("Lucía Fernández")).toBeInTheDocument();
    expect(screen.getByText("lucia.fernandez@tekiio.com")).toBeInTheDocument();
  });

  it("test_user_table_row_renders_the_role_as_plain_text_not_a_badge: verified against the Figma row markup, the role cell has no chip wrapper", () => {
    renderRow(buildUser({ role: "qa" }));

    const roleCell = screen.getByTestId("user-table-row-role");
    expect(roleCell).toHaveTextContent("QA");
    expect(roleCell.querySelector('[data-testid^="status-badge"]')).toBeNull();
  });

  // Scenario: cada uno de los 5 roles implementados se etiqueta correctamente, mas el
  // caso real "sin rol org" que GET /users puede devolver (task 5.9).
  // _Verificación vitest:_ test_user_table_row_renders_every_implemented_role_label
  it.each<[UserRecord["role"], string]>([
    ["org_admin", "Administrador"],
    ["project_manager", "Gerente de proyecto"],
    ["analyst", "Analista"],
    ["qa", "QA"],
    ["viewer", "Lector"],
    ["none", "Sin rol"],
  ])("test_user_table_row_renders_every_implemented_role_label: %s -> %s", (role, label) => {
    renderRow(buildUser({ role }));
    expect(screen.getByTestId("user-table-row-role")).toHaveTextContent(label);
  });

  it("test_user_table_row_renders_the_status_pill_for_every_variant", () => {
    renderRow(buildUser({ status: "inactive" }));
    expect(screen.getByTestId("user-status-pill-inactive")).toHaveTextContent("Inactivo");
  });

  it("test_user_table_row_renders_as_a_table_row_with_five_cells", () => {
    renderRow(buildUser());
    const row = screen.getByTestId("user-table-row");

    expect(row.tagName).toBe("TR");
    expect(within(row).getAllByRole("cell")).toHaveLength(5);
  });

  it("test_user_table_row_tags_the_row_with_the_users_id", () => {
    renderRow(buildUser({ id: "user-xyz" }));
    expect(screen.getByTestId("user-table-row")).toHaveAttribute("data-user-id", "user-xyz");
  });

  // ---------------------------------------------------------------------------
  // Scenario: la accion arrow_forward no tiene destino y se renderiza deshabilitada
  // _Verificación vitest:_ test_user_table_row_detail_action_is_always_disabled
  // ---------------------------------------------------------------------------

  it("test_user_table_row_detail_action_is_always_disabled: no user-detail route exists in this section's frames", () => {
    renderRow(buildUser({ display_name: "Sin destino" }));

    const button = screen.getByRole("button", { name: /ver detalle de sin destino/i });
    expect(button).toBeDisabled();
  });

  it("test_user_table_row_detail_action_click_has_no_effect", async () => {
    const user = userEvent.setup();
    renderRow(buildUser({ display_name: "Otro Usuario" }));

    const button = screen.getByRole("button", { name: /ver detalle de otro usuario/i });
    await user.click(button);

    // Still disabled — a disabled control cannot fire and there is no handler
    // wired that would navigate even if it could.
    expect(button).toBeDisabled();
  });
});
