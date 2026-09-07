/**
 * RolesList.test.tsx — Strict TDD (RED first). PR6-B-FE, unidad B-FE.1.
 *
 * Figma frame `943:23078` — lista de Roles y permisos por Área: banner
 * "¿Necesitás dar de alta una nueva área? Hacelo desde Áreas" (link a
 * `/areas`) y botón "⚙ Configuración Admin" (abre `/roles-permissions/admin`,
 * UC-R2b, B-FE.4).
 *
 * Reusa `useAreas()` (el mismo catálogo que `AreasList.tsx` consume) —
 * ninguna sensibilidad ni permiso viaja acá, sólo el nombre y el id de cada
 * Área, que es lo único que esta lista necesita para armar el link de
 * detalle (`/roles-permissions/area/{areaId}`).
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { vi } from "vitest";

vi.mock("@/lib/api/useAreas", () => ({ useAreas: vi.fn() }));

import { RolesList } from "@/components/organisms/RolesList";
import { useAreas } from "@/lib/api/useAreas";
import type { Area } from "@/types/api";

const mockUseAreas = vi.mocked(useAreas);

function buildAreas(): Area[] {
  return [
    { id: "a-tech", name: "Tecnología", levels: [], subareas: [], folders_linked_count: 0 },
    { id: "a-legal", name: "Legal", levels: [], subareas: [], folders_linked_count: 0 },
    { id: "a-hr", name: "Recursos Humanos", levels: [], subareas: [], folders_linked_count: 0 },
  ];
}

function setupMocks(overrides?: { areas?: Area[]; isLoading?: boolean; isError?: boolean }) {
  mockUseAreas.mockReturnValue({
    data: overrides?.isError ? undefined : (overrides?.areas ?? buildAreas()),
    isLoading: overrides?.isLoading ?? false,
    isError: overrides?.isError ?? false,
  } as unknown as ReturnType<typeof useAreas>);
}

describe("RolesList — composition", () => {
  it("test_roles_list_renders_one_row_per_area", () => {
    setupMocks();
    render(<RolesList />);

    expect(screen.getByText("Tecnología")).toBeInTheDocument();
    expect(screen.getByText("Legal")).toBeInTheDocument();
    expect(screen.getByText("Recursos Humanos")).toBeInTheDocument();
    expect(screen.getAllByTestId("roles-list-row")).toHaveLength(3);
  });

  it("test_roles_list_each_row_links_to_its_area_detail", () => {
    setupMocks();
    render(<RolesList />);

    const link = screen.getByRole("link", { name: /configurar.*tecnología/i });
    expect(link).toHaveAttribute("href", "/roles-permissions/area/a-tech");
  });

  it("test_roles_list_renders_the_new_area_banner_linking_to_areas", () => {
    setupMocks();
    render(<RolesList />);

    expect(screen.getByText(/¿necesitás dar de alta una nueva área\?/i)).toBeInTheDocument();
    const areasLink = screen.getByRole("link", { name: /áreas/i });
    expect(areasLink).toHaveAttribute("href", "/areas");
  });

  it("test_roles_list_renders_the_admin_configuration_button_linking_to_admin_screen", () => {
    setupMocks();
    render(<RolesList />);

    const adminLink = screen.getByRole("link", { name: /configuración admin/i });
    expect(adminLink).toHaveAttribute("href", "/roles-permissions/admin");
  });
});
