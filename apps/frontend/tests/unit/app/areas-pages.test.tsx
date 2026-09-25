/**
 * areas-pages.test.tsx — Strict TDD (RED first).
 *
 * `frontend-app-shell §las-pantallas-de-administracion-son-solo-del-admin`: `/areas` and
 * `/areas/[areaId]` had NO route gate — only the menu entry was hidden, and a member who
 * typed the URL mounted `AreasList`/`AreaDetail` and fired `GET /areas` /
 * `GET /areas/{id}` (the backend answered 403, so no data leaked, but the request
 * went out and the screen rendered its chrome).
 *
 * THE INSTRUMENT. The pages and their data hooks are REAL; only `lib/api/client` is
 * doubled, so "no request" means exactly that: the one function every request goes
 * through was never called. The Admin case is the positive control — without it a page
 * that never fetches anything would pass the negative.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactElement } from "react";

vi.mock("@/lib/api/client", () => ({ apiClient: vi.fn() }));

// `AreaDetail` usa `useRouter` (Eliminar área navega con `router.replace`,
// areas-eliminar-y-ordenar F4); fuera del App Router real hace falta un doble.
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

import AreasPage from "@/app/(app)/areas/page";
import AreaDetailPage from "@/app/(app)/areas/[areaId]/page";
import { apiClient } from "@/lib/api/client";
import { authStore } from "@/stores/authStore";
import type { Claims } from "@/types/api";

const mockApiClient = vi.mocked(apiClient);

const BASE_CLAIMS: Claims = { sub: "u-1", org_id: "org-1", jti: "jti-1", exp: 9999999999 };

const MEMBER_WITH_EVERY_PLATFORM_PERMISSION: Claims = {
  ...BASE_CLAIMS,
  is_admin: false,
  platform_permissions: [
    "crear_proyectos",
    "compartir_conversaciones",
    "gestionar_fuentes_propias",
    "marcar_no_relevante",
    "ver_consumo",
  ],
};

const ADMIN_CLAIMS: Claims = {
  ...BASE_CLAIMS,
  is_admin: true,
  admin_permissions: ["crear_editar_eliminar_areas", "vincular_carpetas_drive"],
};

function renderWithClient(ui: ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

const ROUTES: Array<{ route: string; ui: () => ReactElement }> = [
  { route: "/areas", ui: () => <AreasPage /> },
  { route: "/areas/[areaId]", ui: () => <AreaDetailPage params={{ areaId: "area-1" }} /> },
];

beforeEach(() => {
  vi.clearAllMocks();
  // Never resolves: the tests are about whether a request LEAVES, not about its answer.
  mockApiClient.mockImplementation(() => new Promise(() => {}));
});

describe("areas pages — only the Admin subject", () => {
  it.each(ROUTES)(
    "test_areas_pages_deny_a_member_without_requesting_areas ($route)",
    async ({ ui }) => {
      authStore.setState({
        accessToken: "tok",
        status: "authed",
        claims: MEMBER_WITH_EVERY_PLATFORM_PERMISSION,
      });

      renderWithClient(ui());

      expect(screen.getByRole("alert")).toHaveTextContent(
        /No tenés permisos para ver esta sección/
      );
      expect(screen.queryByRole("table")).not.toBeInTheDocument();
      expect(screen.queryByRole("heading")).not.toBeInTheDocument();
      // Let any effect-scheduled fetch run before asserting it never happened.
      await new Promise((resolve) => setTimeout(resolve, 0));
      expect(mockApiClient).not.toHaveBeenCalled();
    }
  );

  it.each(ROUTES)(
    "test_areas_pages_request_their_data_for_the_admin_subject ($route): positive control",
    async ({ ui }) => {
      authStore.setState({ accessToken: "tok", status: "authed", claims: ADMIN_CLAIMS });

      renderWithClient(ui());

      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
      await vi.waitFor(() => expect(mockApiClient).toHaveBeenCalled());
      const urls = mockApiClient.mock.calls.map((call) => String(call[0]));
      expect(urls.some((url) => url.startsWith("/areas"))).toBe(true);
    }
  );
});
