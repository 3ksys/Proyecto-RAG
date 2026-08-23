/**
 * UsersTableSection.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger D.1. Pure molecule: applies the Rol/Responsable
 * filters (`lib/users/usersFilter.ts`) and client-side pagination
 * (`lib/pagination.ts`, reused unchanged from ledger batch C) to the RAW
 * `users` list the mock container supplies, then renders `UsersTable` +
 * `TablePagination` for the result.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { UsersTableSection } from "@/components/molecules/UsersTableSection";
import type { UserRecord } from "@/types/users";

function buildUsers(
  count: number,
  overrides: (i: number) => Partial<UserRecord> = () => ({})
): UserRecord[] {
  return Array.from({ length: count }, (_, i) => ({
    id: `user-${i + 1}`,
    name: `Usuario ${i + 1}`,
    email: `usuario${i + 1}@tekiio.com`,
    role: "viewer",
    status: "active",
    responsible: "Equipo Fundador",
    ...overrides(i),
  }));
}

function renderSection(overrides: Partial<Parameters<typeof UsersTableSection>[0]> = {}) {
  const props = {
    users: buildUsers(10),
    roleFilter: "all" as const,
    responsibleFilter: "all" as const,
    page: 1,
    pageSize: 4,
    onPageChange: vi.fn(),
    onPageSizeChange: vi.fn(),
    ...overrides,
  };
  return { ...render(<UsersTableSection {...props} />), props };
}

describe("UsersTableSection — pagination over the raw list", () => {
  it("test_users_table_section_renders_only_pageSize_rows_on_the_first_page", () => {
    renderSection();
    expect(screen.getAllByTestId("user-table-row")).toHaveLength(4);
    expect(screen.getByText("Usuario 1")).toBeInTheDocument();
    expect(screen.getByText("Usuario 4")).toBeInTheDocument();
    expect(screen.queryByText("Usuario 5")).not.toBeInTheDocument();
  });

  it("test_users_table_section_renders_the_correct_slice_on_a_middle_page", () => {
    renderSection({ page: 2 });
    expect(screen.getByText("Usuario 5")).toBeInTheDocument();
    expect(screen.getByText("Usuario 8")).toBeInTheDocument();
    expect(screen.queryByText("Usuario 4")).not.toBeInTheDocument();
    expect(screen.queryByText("Usuario 9")).not.toBeInTheDocument();
  });

  it("test_users_table_section_renders_a_partial_last_page_without_dropping_the_boundary_item", () => {
    renderSection({ page: 3 });
    expect(screen.getByText("Usuario 9")).toBeInTheDocument();
    expect(screen.getByText("Usuario 10")).toBeInTheDocument();
    expect(screen.getAllByTestId("user-table-row")).toHaveLength(2);
  });

  it("test_users_table_section_renders_the_range_label_and_page_count", () => {
    renderSection({ page: 1 });
    expect(screen.getByText("1 - 4 de 10")).toBeInTheDocument();
  });

  it("test_users_table_section_single_page_variant_when_pageSize_covers_everything: the production default (7 mock users, pageSize 10)", () => {
    renderSection({ users: buildUsers(7), pageSize: 10, page: 1 });
    expect(screen.getAllByTestId("user-table-row")).toHaveLength(7);
    expect(screen.getByText("1 - 7 de 7")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /página siguiente/i })).toBeDisabled();
  });

  it("test_users_table_section_calls_onPageChange_when_the_pagination_control_is_used", async () => {
    const user = userEvent.setup();
    const onPageChange = vi.fn();
    renderSection({ onPageChange });

    await user.click(screen.getByRole("button", { name: /página siguiente/i }));

    expect(onPageChange).toHaveBeenCalledWith(2);
  });
});

describe("UsersTableSection — filtering (Rol + Responsable) applied before pagination", () => {
  it("test_users_table_section_filters_by_role_then_paginates_the_filtered_set", () => {
    const users = buildUsers(10, (i) => (i === 6 ? { role: "qa" } : { role: "viewer" }));
    renderSection({ users, roleFilter: "qa", page: 1, pageSize: 4 });

    expect(screen.getAllByTestId("user-table-row")).toHaveLength(1);
    expect(screen.getByText("Usuario 7")).toBeInTheDocument();
    expect(screen.getByText("1 - 1 de 1")).toBeInTheDocument();
  });

  it("test_users_table_section_filters_by_responsible", () => {
    const users = buildUsers(10, (i) =>
      i % 2 === 0 ? { responsible: "Martín Gómez" } : { responsible: "Equipo Fundador" }
    );
    renderSection({ users, responsibleFilter: "Martín Gómez", page: 1, pageSize: 4 });

    expect(screen.getAllByTestId("user-table-row")).toHaveLength(4);
    expect(screen.getByText("1 - 4 de 5")).toBeInTheDocument();
  });

  it("test_users_table_section_empty_variant_when_the_filter_matches_nothing", () => {
    const users = buildUsers(10, () => ({ role: "viewer" }));
    renderSection({ users, roleFilter: "org_admin" });

    expect(screen.getByTestId("users-table-empty-row")).toBeInTheDocument();
    expect(screen.getByText("0 - 0 de 0")).toBeInTheDocument();
  });

  it("test_users_table_section_clamps_the_page_when_a_filter_shrinks_the_total_below_the_current_page: page 3 of an unfiltered 10 becomes page 1 once only 2 rows match", () => {
    const users = buildUsers(10, (i) => (i < 2 ? { role: "qa" } : { role: "viewer" }));
    renderSection({ users, roleFilter: "qa", page: 3, pageSize: 4 });

    expect(screen.getAllByTestId("user-table-row")).toHaveLength(2);
    expect(screen.getByText("1 - 2 de 2")).toBeInTheDocument();
  });
});
