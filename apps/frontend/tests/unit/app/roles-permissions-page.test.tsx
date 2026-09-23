/**
 * roles-permissions-page.test.tsx — Strict TDD (RED first).
 *
 * `frontend-app-shell §las-pantallas-de-administracion-son-solo-del-admin`: the LIST
 * `/roles-permissions` had no route gate at all — `RolesList` mounted, fired
 * `GET /areas`, and the 403 fell into its generic banner. Its two subpages are covered
 * by `roles-permissions-admin-page.test.tsx` and `roles-permissions-area-page.test.tsx`.
 *
 * Same instrument as `areas-pages.test.tsx`: page and hooks REAL, only
 * `lib/api/client` doubled, with the Admin as the positive control.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

vi.mock("@/lib/api/client", () => ({ apiClient: vi.fn() }));

import RolesPermissionsPage from "@/app/(app)/roles-permissions/page";
import { apiClient } from "@/lib/api/client";
import { authStore } from "@/stores/authStore";
import type { Claims } from "@/types/api";

const mockApiClient = vi.mocked(apiClient);

const BASE_CLAIMS: Claims = { sub: "u-1", org_id: "org-1", jti: "jti-1", exp: 9999999999 };

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <RolesPermissionsPage />
    </QueryClientProvider>
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  mockApiClient.mockImplementation(() => new Promise(() => {}));
});

describe("roles-permissions list page — only the Admin subject", () => {
  it("test_roles_permissions_list_page_denies_a_member_without_requesting_areas", async () => {
    authStore.setState({
      accessToken: "tok",
      status: "authed",
      claims: {
        ...BASE_CLAIMS,
        is_admin: false,
        platform_permissions: [
          "crear_proyectos",
          "compartir_conversaciones",
          "gestionar_fuentes_propias",
          "marcar_no_relevante",
          "ver_consumo",
        ],
      },
    });

    renderPage();

    expect(screen.getByRole("alert")).toHaveTextContent(/No tenés permisos para ver esta sección/);
    expect(screen.queryByRole("heading")).not.toBeInTheDocument();
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(mockApiClient).not.toHaveBeenCalled();
  });

  it("test_roles_permissions_list_page_requests_areas_for_the_admin_subject: positive control", async () => {
    authStore.setState({
      accessToken: "tok",
      status: "authed",
      claims: { ...BASE_CLAIMS, is_admin: true, admin_permissions: ["configurar_roles_y_permisos"] },
    });

    renderPage();

    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    await vi.waitFor(() => expect(mockApiClient).toHaveBeenCalledWith("/areas"));
  });
});
