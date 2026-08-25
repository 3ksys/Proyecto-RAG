/**
 * UsersTable.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger D.1 ("usuarios - page", frame 943:23503). Wraps the
 * Figma table header (Nombre/Email/Rol/Estado — verified column mapping, see
 * UserTableRow.tsx) around one `UserTableRow` per user, using the
 * `components/ui/table` primitive (reused unchanged from ledger batch C).
 *
 * CORRECTION (identity-authz-and-areas, task 5.9): `name` -> `display_name`,
 * `responsible` dropped (see UserTableRow.test.tsx for why).
 */

import { describe, it, expect } from "vitest";
import { render, screen, within } from "@testing-library/react";
import { UsersTable } from "@/components/molecules/UsersTable";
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

describe("UsersTable — header (verified Figma column mapping)", () => {
  it("test_users_table_renders_the_four_headers_in_document_order", () => {
    render(<UsersTable users={[]} />);

    const headerRow = screen.getAllByRole("row")[0];
    const headers = within(headerRow)
      .getAllByRole("columnheader")
      .map((cell) => cell.textContent);

    expect(headers).toEqual(["Nombre", "Email", "Rol", "Estado", "Acciones"]);
  });
});

describe("UsersTable — rows", () => {
  it("test_users_table_renders_one_row_per_user", () => {
    const users = [
      buildUser({ id: "1", display_name: "Usuario A" }),
      buildUser({ id: "2", display_name: "Usuario B" }),
      buildUser({ id: "3", display_name: "Usuario C" }),
    ];
    render(<UsersTable users={users} />);

    expect(screen.getAllByTestId("user-table-row")).toHaveLength(3);
    expect(screen.getByText("Usuario A")).toBeInTheDocument();
    expect(screen.getByText("Usuario B")).toBeInTheDocument();
    expect(screen.getByText("Usuario C")).toBeInTheDocument();
  });
});

describe("UsersTable — empty state (variant required by the apply bar)", () => {
  it("test_users_table_renders_an_in_table_empty_message_when_users_is_empty", () => {
    render(<UsersTable users={[]} />);

    expect(screen.getByTestId("users-table-empty-row")).toBeInTheDocument();
    expect(screen.queryAllByTestId("user-table-row")).toHaveLength(0);
  });

  it("test_users_table_empty_message_spans_every_visible_column", () => {
    render(<UsersTable users={[]} />);
    expect(screen.getByTestId("users-table-empty-row").querySelector("td")).toHaveAttribute(
      "colspan",
      "5"
    );
  });
});
