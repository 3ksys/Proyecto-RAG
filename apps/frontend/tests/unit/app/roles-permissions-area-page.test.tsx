/**
 * roles-permissions-area-page.test.tsx — PR6-C ADICIONAL: client-side navigation
 * gate for `/roles-permissions/area/[areaId]`.
 *
 * Risk declared by the PR6-B-FE cluster and closed here: the backend already
 * responds 403 (`require_org(configurar_roles_y_permisos)`,
 * `roles_permissions.py` `get_level_config`), so there is no data leak — but a
 * non-Admin subject who navigates directly here hit a screen that crashed
 * (`RoleAreaDetail.tsx` had zero error handling for the failed fetch). This
 * gate is the client-side navigation half UserMenuClient's own gate does not
 * cover (the menu entry can be hidden and this route reached anyway, by URL).
 *
 * admin-acceso-completo-y-shell (D10): the gate is now `AdminSubjectGate`, keyed on
 * the SUBJECT SHAPE, not `canDo("configurar_roles_y_permisos")`. No reachable case is
 * lost: admin permissions are grantable only to the Admin subject and
 * `configurar_roles_y_permisos` is the Admin's non-removable minimum, so both
 * conditions coincide in every real state — and one mechanism cannot diverge from
 * itself (`frontend-app-shell §las-pantallas-de-administracion-son-solo-del-admin`).
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";

vi.mock("@/lib/auth/useAuth", () => ({ useAuth: vi.fn() }));
vi.mock("@/components/organisms/RoleAreaDetail", () => ({
  RoleAreaDetail: () => <div data-testid="role-area-detail">RoleAreaDetail</div>,
}));

import RoleAreaDetailPage from "@/app/(app)/roles-permissions/area/[areaId]/page";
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

describe("RoleAreaDetailPage — client-side navigation gate (Admin subject)", () => {
  it("test_role_area_detail_page_renders_the_screen_when_permitted", () => {
    mockClaims({ admin_permissions: ["configurar_roles_y_permisos"] });

    render(<RoleAreaDetailPage params={{ areaId: "a-1" }} />);

    expect(screen.getByTestId("role-area-detail")).toBeInTheDocument();
  });

  it("test_role_area_detail_page_shows_access_denied_to_a_non_admin_subject", () => {
    // A member with EVERY platform permission: the gate is the subject shape.
    mockClaims({
      is_admin: false,
      admin_permissions: [],
      platform_permissions: [
        "crear_proyectos",
        "compartir_conversaciones",
        "gestionar_fuentes_propias",
        "marcar_no_relevante",
        "ver_consumo",
      ],
    });

    render(<RoleAreaDetailPage params={{ areaId: "a-1" }} />);

    expect(screen.queryByTestId("role-area-detail")).not.toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent(/no tenés permisos/i);
  });
});
