/**
 * roles-permissions-admin-page.test.tsx — PR6-C ADICIONAL: client-side
 * navigation gate for `/roles-permissions/admin`.
 *
 * Same risk and same fix as `roles-permissions-area-page.test.tsx`: the
 * backend already authorizes writes with `configurar_roles_y_permisos`
 * (`roles_permissions.py`), but a non-Admin who navigates here directly hit an
 * unhandled crash rather than a message. Gated with the same permission.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";

vi.mock("@/lib/auth/useAuth", () => ({ useAuth: vi.fn() }));
vi.mock("@/components/organisms/RoleAdminDetail", () => ({
  RoleAdminDetail: () => <div data-testid="role-admin-detail">RoleAdminDetail</div>,
}));

import RoleAdminDetailPage from "@/app/(app)/roles-permissions/admin/page";
import { useAuth } from "@/lib/auth/useAuth";
import type { Claims } from "@/types/api";

function mockClaims(overrides: Partial<Claims> = {}) {
  vi.mocked(useAuth).mockReturnValue({
    isAuthed: true,
    claims: {
      sub: "u-1",
      org_id: "org-1",
      jti: "jti-1",
      exp: 9999999999,
      is_admin: true,
      admin_permissions: [],
      ...overrides,
    },
    logout: vi.fn(),
    login: vi.fn(),
    status: "authed",
  } as unknown as ReturnType<typeof useAuth>);
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("RoleAdminDetailPage — client-side navigation gate", () => {
  it("test_role_admin_detail_page_renders_the_screen_when_permitted", () => {
    mockClaims({ admin_permissions: ["configurar_roles_y_permisos"] });

    render(<RoleAdminDetailPage />);

    expect(screen.getByTestId("role-admin-detail")).toBeInTheDocument();
  });

  it("test_role_admin_detail_page_shows_a_permission_message_instead_of_crashing_without_the_permission", () => {
    mockClaims({ admin_permissions: [] });

    render(<RoleAdminDetailPage />);

    expect(screen.queryByTestId("role-admin-detail")).not.toBeInTheDocument();
    expect(screen.getByText(/no tenés permisos/i)).toBeInTheDocument();
  });
});
