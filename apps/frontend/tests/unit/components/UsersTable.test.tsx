/**
 * UsersTable.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger D.1 ("usuarios - page", frame 943:23503). Wraps the
 * Figma table header (Nombre/Email/Acceso/Estado — verified column mapping, see
 * UserTableRow.tsx) around one `UserTableRow` per user, using the
 * `components/ui/table` primitive (reused unchanged from ledger batch C).
 *
 * CORRECTION (identity-authz-and-areas, task 5.9): `name` -> `display_name`,
 * `responsible` dropped (see UserTableRow.test.tsx for why).
 *
 * PR3b: la columna "Rol" es ahora "Acceso" — el SUJETO. El enum se retiro y
 * `UserManagementItem` dejo de emitir `role`, asi que el encabezado nombraba una
 * columna cuyo contenido era `undefined` (celda vacia).
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { UsersTable } from "@/components/molecules/UsersTable";
import { DEFAULT_USERS_VIEW } from "@/lib/users/usersSort";
import type { UserRecord } from "@/types/users";
import type { UserSubject } from "@/types/api";

const EMPTY_SUBJECT: UserSubject = {
  is_admin: false,
  area_id: null,
  area_name: null,
  subarea_id: null,
  subarea_name: null,
  level_id: null,
  level_number: null,
  level_alias: null,
};

const ADMIN_SUBJECT: UserSubject = { ...EMPTY_SUBJECT, is_admin: true };

/** P-10: la tabla recibe la vista (orden) y avisa el cambio; acá, sin orden. */
const SORT_PROPS = { view: DEFAULT_USERS_VIEW, onViewChange: vi.fn() };

function buildUser(overrides: Partial<UserRecord> = {}): UserRecord {
  return {
    id: "user-1",
    display_name: "Sofía Ramírez",
    email: "sofia.ramirez@tekiio.com",
    subject: ADMIN_SUBJECT,
    status: "active",
    invitation: null,
    ...overrides,
  };
}

describe("UsersTable — header (verified Figma column mapping)", () => {
  it("test_users_table_renders_the_four_headers_in_document_order", () => {
    render(<UsersTable users={[]} {...SORT_PROPS} />);

    const headerRow = screen.getAllByRole("row")[0];
    const headers = within(headerRow)
      .getAllByRole("columnheader")
      .map((cell) => cell.textContent);

    expect(headers).toEqual(["Nombre", "Email", "Acceso", "Estado", "Acciones"]);
  });
});

describe("UsersTable — rows", () => {
  it("test_users_table_renders_one_row_per_user", () => {
    const users = [
      buildUser({ id: "1", display_name: "Usuario A" }),
      buildUser({ id: "2", display_name: "Usuario B" }),
      buildUser({ id: "3", display_name: "Usuario C" }),
    ];
    render(<UsersTable users={users} {...SORT_PROPS} />);

    expect(screen.getAllByTestId("user-table-row")).toHaveLength(3);
    expect(screen.getByText("Usuario A")).toBeInTheDocument();
    expect(screen.getByText("Usuario B")).toBeInTheDocument();
    expect(screen.getByText("Usuario C")).toBeInTheDocument();
  });
});

describe("UsersTable — onEditUser pass-through (PR3b unidad 5)", () => {
  it("test_users_table_forwards_onEditUser_to_the_row_that_was_clicked", async () => {
    const user = userEvent.setup();
    const onEditUser = vi.fn();
    const users = [
      buildUser({ id: "1", display_name: "Usuario A" }),
      buildUser({ id: "2", display_name: "Usuario B" }),
    ];
    render(<UsersTable users={users} onEditUser={onEditUser} {...SORT_PROPS} />);

    await user.click(screen.getByRole("button", { name: "Asignar acceso a Usuario B" }));

    expect(onEditUser).toHaveBeenCalledTimes(1);
    expect(onEditUser).toHaveBeenCalledWith(users[1]);
  });
});

describe("UsersTable — empty state (variant required by the apply bar)", () => {
  it("test_users_table_renders_an_in_table_empty_message_when_users_is_empty", () => {
    render(<UsersTable users={[]} {...SORT_PROPS} />);

    expect(screen.getByTestId("users-table-empty-row")).toBeInTheDocument();
    expect(screen.queryAllByTestId("user-table-row")).toHaveLength(0);
  });

  it("test_users_table_empty_message_spans_every_visible_column", () => {
    render(<UsersTable users={[]} {...SORT_PROPS} />);
    expect(screen.getByTestId("users-table-empty-row").querySelector("td")).toHaveAttribute(
      "colspan",
      "5"
    );
  });
});

describe("UsersTable — orden por columna (P-10)", () => {
  it("test_users_table_sets_aria_sort_only_on_sortable_columns", () => {
    render(
      <UsersTable
        users={[]}
        view={{ ...DEFAULT_USERS_VIEW, sortKey: "email", sortDirection: "desc" }}
        onViewChange={vi.fn()}
      />
    );
    const headers = within(screen.getAllByRole("row")[0]).getAllByRole("columnheader");
    expect(headers.map((h) => h.getAttribute("aria-sort"))).toEqual([
      "none",
      "descending",
      "none",
      "none",
      null,
    ]);
  });

  it("test_users_table_sort_header_click_requests_the_next_sort_state", async () => {
    const user = userEvent.setup();
    const onViewChange = vi.fn();
    render(
      <UsersTable
        users={[]}
        view={{ ...DEFAULT_USERS_VIEW, search: "ana" }}
        onViewChange={onViewChange}
      />
    );
    await user.click(screen.getByRole("button", { name: "Estado" }));
    expect(onViewChange).toHaveBeenCalledWith({
      search: "ana",
      sortKey: "status",
      sortDirection: "asc",
    });
  });
});
