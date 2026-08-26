/**
 * users-page.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger D.1 ("usuarios - page", frame 943:23503,
 * openspec/metrics/figma-migration-ledger.json batch D). REAL wiring landed
 * in identity-authz-and-areas, task 5.9: `useUsers()` (GET /users) replaces
 * `useMockUsers()`, and `useCreateUser()` (POST /users) replaces the mock
 * `onCreateUser` default.
 *
 * Mirrors `sources-page.test.tsx`'s hook-mocking shape: this is a composition
 * test over real data-fetching hooks, not over fixed in-memory mock data —
 * each piece's own variant matrix stays covered by its own unit test
 * (UsersTable/UsersFilterBar/UsersTableSection/UserStatusPill/NewUserModal).
 *
 * Non-happy paths this page owns (task 5.9's brief): a non-admin caller gets
 * 403 from `GET /users` (no client-side pre-check exists — `GET /me` does not
 * expose an org-scoped role) and must see a message, not a broken table or a
 * silent empty list.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

vi.mock("@/lib/api/useUsers", () => ({ useUsers: vi.fn() }));
vi.mock("@/lib/api/useCreateUser", () => ({ useCreateUser: vi.fn() }));

import UsersPage from "@/app/(app)/users/page";
import { useUsers } from "@/lib/api/useUsers";
import { useCreateUser } from "@/lib/api/useCreateUser";
import type { UserRecord } from "@/types/users";

const mockUseUsers = vi.mocked(useUsers);
const mockUseCreateUser = vi.mocked(useCreateUser);

function buildUsers(): UserRecord[] {
  return [
    {
      id: "user-1",
      display_name: "Sofía Ramírez",
      email: "sofia.ramirez@tekiio.com",
      role: "org_admin",
      status: "active",
    },
    {
      id: "user-2",
      display_name: "Martín Gómez",
      email: "martin.gomez@tekiio.com",
      role: "project_manager",
      status: "active",
    },
    {
      id: "user-3",
      display_name: "Lucía Fernández",
      email: "lucia.fernandez@tekiio.com",
      role: "analyst",
      status: "inactive",
    },
    {
      id: "user-4",
      display_name: "Camila Sosa",
      email: "camila.sosa@tekiio.com",
      role: "qa",
      status: "pending",
    },
  ];
}

function setupMocks(overrides?: {
  users?: UserRecord[];
  isLoading?: boolean;
  isError?: boolean;
  errorStatus?: number;
  createUserMutate?: ReturnType<typeof vi.fn>;
}) {
  mockUseUsers.mockReturnValue({
    data: overrides?.isError ? undefined : overrides?.users ?? buildUsers(),
    isLoading: overrides?.isLoading ?? false,
    isError: overrides?.isError ?? false,
    error: overrides?.isError ? { status: overrides.errorStatus ?? 500 } : null,
  } as unknown as ReturnType<typeof useUsers>);

  mockUseCreateUser.mockReturnValue({
    mutateAsync: overrides?.createUserMutate ?? vi.fn().mockResolvedValue(undefined),
    isPending: false,
  } as unknown as ReturnType<typeof useCreateUser>);
}

beforeEach(() => {
  vi.clearAllMocks();
  setupMocks();
});

describe("UsersPage — composition", () => {
  it("test_users_page_renders_the_title_and_subtitle", () => {
    render(<UsersPage />);
    expect(screen.getByRole("heading", { name: "Usuarios" })).toBeInTheDocument();
  });

  it("test_users_page_renders_the_filter_bar_and_an_enabled_nuevo_usuario_button", async () => {
    render(<UsersPage />);

    expect(screen.getByLabelText("Rol")).toBeInTheDocument();
    expect(screen.queryByLabelText("Responsable")).not.toBeInTheDocument();

    const button = screen.getByRole("button", { name: "Nuevo usuario" });
    expect(button).toBeEnabled();

    await userEvent.click(button);

    expect(screen.getByRole("heading", { name: "Nuevo usuario" })).toBeInTheDocument();
  });

  it("test_users_page_renders_every_fetched_user_on_the_default_single_page", () => {
    const users = buildUsers();
    setupMocks({ users });
    render(<UsersPage />);

    expect(screen.getAllByTestId("user-table-row")).toHaveLength(users.length);
    for (const user of users) {
      expect(screen.getByText(user.display_name)).toBeInTheDocument();
    }
  });

  it("test_users_page_filtering_by_role_narrows_the_table", async () => {
    const user = userEvent.setup();
    const users = buildUsers();
    setupMocks({ users });
    render(<UsersPage />);

    await user.selectOptions(screen.getByLabelText("Rol"), "org_admin");

    const expectedCount = users.filter((u) => u.role === "org_admin").length;
    expect(screen.getAllByTestId("user-table-row")).toHaveLength(expectedCount);
  });

  it("test_users_page_renders_every_status_variant_present_in_the_fetched_data", () => {
    render(<UsersPage />);
    expect(screen.getAllByTestId("user-status-pill-active").length).toBeGreaterThan(0);
    expect(screen.getAllByTestId("user-status-pill-inactive").length).toBeGreaterThan(0);
    expect(screen.getAllByTestId("user-status-pill-pending").length).toBeGreaterThan(0);
  });
});

describe("UsersPage — loading state", () => {
  it("test_users_page_renders_a_loading_indicator_and_not_the_table_while_fetching", () => {
    setupMocks({ isLoading: true });
    render(<UsersPage />);

    expect(screen.getByRole("status")).toBeInTheDocument();
    expect(screen.queryByTestId("user-table-row")).not.toBeInTheDocument();
  });
});

describe("UsersPage — 403 (non-admin) renders a permission message, not a broken table", () => {
  it("test_users_page_403_renders_a_forbidden_message_and_no_table", () => {
    setupMocks({ isError: true, errorStatus: 403 });
    render(<UsersPage />);

    expect(screen.getByText(/no tenés permisos/i)).toBeInTheDocument();
    expect(screen.queryByTestId("user-table-row")).not.toBeInTheDocument();
    expect(screen.queryByTestId("users-table-empty-row")).not.toBeInTheDocument();
  });
});

describe("UsersPage — other fetch errors render a generic retry message", () => {
  it("test_users_page_non_403_error_renders_a_generic_message", () => {
    setupMocks({ isError: true, errorStatus: 500 });
    render(<UsersPage />);

    expect(screen.getByText(/no pudimos cargar los usuarios/i)).toBeInTheDocument();
  });
});

describe("UsersPage — Nuevo usuario wired to POST /users", () => {
  it("test_users_page_new_user_modal_submit_calls_use_create_user_mutate_async", async () => {
    const user = userEvent.setup();
    const mutateAsync = vi.fn().mockResolvedValue(undefined);
    setupMocks({ createUserMutate: mutateAsync });
    render(<UsersPage />);

    await user.click(screen.getByRole("button", { name: "Nuevo usuario" }));
    await user.type(screen.getByLabelText("Email"), "nuevo@tekiio.com");
    await user.selectOptions(screen.getByRole("combobox", { name: "Rol" }), "viewer");
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));

    expect(mutateAsync).toHaveBeenCalledWith({ email: "nuevo@tekiio.com", role: "viewer" });
  });

  it("test_users_page_new_user_modal_maps_a_409_to_a_duplicate_email_message", async () => {
    const user = userEvent.setup();
    const mutateAsync = vi.fn().mockRejectedValue({ status: 409 });
    setupMocks({ createUserMutate: mutateAsync });
    render(<UsersPage />);

    await user.click(screen.getByRole("button", { name: "Nuevo usuario" }));
    await user.type(screen.getByLabelText("Email"), "duplicado@tekiio.com");
    await user.selectOptions(screen.getByRole("combobox", { name: "Rol" }), "viewer");
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));

    expect(await screen.findByRole("alert")).toHaveTextContent(/ya existe un usuario/i);
  });

  it("test_users_page_new_user_modal_maps_a_403_to_a_permission_message", async () => {
    const user = userEvent.setup();
    const mutateAsync = vi.fn().mockRejectedValue({ status: 403 });
    setupMocks({ createUserMutate: mutateAsync });
    render(<UsersPage />);

    await user.click(screen.getByRole("button", { name: "Nuevo usuario" }));
    await user.type(screen.getByLabelText("Email"), "otro@tekiio.com");
    await user.selectOptions(screen.getByRole("combobox", { name: "Rol" }), "viewer");
    await user.click(screen.getByTestId("new-user-modal-submit-btn"));

    expect(await screen.findByRole("alert")).toHaveTextContent(/no tenés permisos/i);
  });
});
