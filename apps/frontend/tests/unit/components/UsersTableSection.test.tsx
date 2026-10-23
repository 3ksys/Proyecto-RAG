/**
 * UsersTableSection.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger D.1. Pure molecule: applies the "Acceso" filter
 * (`lib/users/usersFilter.ts`) and client-side pagination (`lib/pagination.ts`,
 * reused unchanged from ledger batch C) to the RAW `users` list the real
 * `useUsers()` hook supplies, then renders `UsersTable` + `TablePagination`
 * for the result.
 *
 * CORRECTION (identity-authz-and-areas, task 5.9): `responsibleFilter` prop
 * and every "Responsable" scenario are REMOVED (see `usersFilter.test.ts` for
 * why), and `name` -> `display_name`.
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { UsersTableSection } from "@/components/molecules/UsersTableSection";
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

function memberSubject(areaId: string, areaName: string): UserSubject {
  return {
    ...EMPTY_SUBJECT,
    area_id: areaId,
    area_name: areaName,
    level_id: `${areaId}-level-2`,
    level_number: 2,
  };
}

function buildUsers(
  count: number,
  overrides: (i: number) => Partial<UserRecord> = () => ({})
): UserRecord[] {
  return Array.from({ length: count }, (_, i) => ({
    id: `user-${i + 1}`,
    display_name: `Usuario ${i + 1}`,
    email: `usuario${i + 1}@tekiio.com`,
    subject: memberSubject("a-tech", "Tecnología"),
    status: "active",
    invitation: null,
    ...overrides(i),
  }));
}

function renderSection(overrides: Partial<Parameters<typeof UsersTableSection>[0]> = {}) {
  const props = {
    users: buildUsers(10),
    subjectFilter: "all" as const,
    statusFilter: "all" as const,
    view: DEFAULT_USERS_VIEW,
    onViewChange: vi.fn(),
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

describe("UsersTableSection — onEditUser pass-through (PR3b unidad 5)", () => {
  it("test_users_table_section_forwards_onEditUser_down_to_the_row", async () => {
    const user = userEvent.setup();
    const onEditUser = vi.fn();
    const users = buildUsers(2);
    renderSection({ users, pageSize: 10, onEditUser });

    await user.click(screen.getByRole("button", { name: "Asignar acceso a Usuario 1" }));

    expect(onEditUser).toHaveBeenCalledTimes(1);
    expect(onEditUser).toHaveBeenCalledWith(users[0]);
  });
});

describe("UsersTableSection — filtering (Acceso) applied before pagination", () => {
  it("test_users_table_section_filters_by_subject_then_paginates_the_filtered_set", () => {
    const users = buildUsers(10, (i) =>
      i === 6 ? { subject: memberSubject("a-mkt", "Marketing") } : {}
    );
    renderSection({ users, subjectFilter: "area:a-mkt", page: 1, pageSize: 4 });

    expect(screen.getAllByTestId("user-table-row")).toHaveLength(1);
    expect(screen.getByText("Usuario 7")).toBeInTheDocument();
    expect(screen.getByText("1 - 1 de 1")).toBeInTheDocument();
  });

  it("test_users_table_section_filters_by_status_then_paginates_the_filtered_set", () => {
    // RELIABILITY-002: "Estado" se aplica antes de paginar, por valor exacto.
    const users = buildUsers(10, (i) => (i < 7 ? { status: "inactive" } : {}));
    renderSection({ users, statusFilter: "active", page: 1, pageSize: 4 });

    expect(screen.getAllByTestId("user-table-row")).toHaveLength(3);
    expect(screen.getByText("Usuario 8")).toBeInTheDocument();
    expect(screen.getByText("1 - 3 de 3")).toBeInTheDocument();
  });

  it("test_users_table_section_empty_variant_when_the_filter_matches_nothing", () => {
    renderSection({ users: buildUsers(10), subjectFilter: "area:a-mkt" });

    expect(screen.getByTestId("users-table-empty-row")).toBeInTheDocument();
    expect(screen.getByText("0 - 0 de 0")).toBeInTheDocument();
  });

  it("test_users_table_section_filters_the_users_without_a_subject: la lista de trabajo del administrador", () => {
    const users = buildUsers(10, (i) => (i < 3 ? { subject: EMPTY_SUBJECT } : {}));
    renderSection({ users, subjectFilter: "unassigned", page: 1, pageSize: 4 });

    expect(screen.getAllByTestId("user-table-row")).toHaveLength(3);
    expect(screen.getByText("1 - 3 de 3")).toBeInTheDocument();
  });

  it("test_users_table_section_clamps_the_page_when_a_filter_shrinks_the_total_below_the_current_page: page 3 of an unfiltered 10 becomes page 1 once only 2 rows match", () => {
    const users = buildUsers(10, (i) => (i < 2 ? { subject: ADMIN_SUBJECT } : {}));
    renderSection({ users, subjectFilter: "admin", page: 3, pageSize: 4 });

    expect(screen.getAllByTestId("user-table-row")).toHaveLength(2);
    expect(screen.getByText("1 - 2 de 2")).toBeInTheDocument();
  });
});

describe("UsersTableSection — búsqueda y orden antes de paginar (P-10)", () => {
  it("test_users_table_section_sorts_the_whole_list_before_paginating", () => {
    // Descendente por nombre: la página 1 tiene que empezar por "Usuario 9"
    // (collator numérico: 10 > 9), no por el último de la primera página.
    renderSection({
      view: { ...DEFAULT_USERS_VIEW, sortKey: "display_name", sortDirection: "desc" },
    });
    const names = screen.getAllByTestId("user-table-row").map((r) => r.firstChild?.textContent);
    expect(names).toEqual(["Usuario 10", "Usuario 9", "Usuario 8", "Usuario 7"]);
  });

  it("test_users_table_section_search_and_subject_filter_combine", () => {
    const users = buildUsers(4, (i) =>
      i === 0 ? { subject: ADMIN_SUBJECT } : {}
    );
    // Acceso=admin deja solo a Usuario 1; "usuario2" solo matchea a Usuario 2.
    // Con AND no queda nadie; ignorar cualquiera de los dos dejaría una fila.
    renderSection({
      users,
      subjectFilter: "admin",
      view: { ...DEFAULT_USERS_VIEW, search: "usuario2" },
    });
    expect(screen.queryAllByTestId("user-table-row")).toHaveLength(0);
  });
});
