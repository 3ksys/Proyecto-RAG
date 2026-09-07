/**
 * RoleAreaDetail.test.tsx — Strict TDD (RED first). PR6-B-FE, unidad B-FE.2,
 * Figma frame `943:23176`.
 *
 * Shell de tabs Nivel 1/2/3 + edición de P/R/C PROPIAS del Área (contra
 * `own_access` de `GET /areas/{area_id}/levels/{level_number}`, B-BE.5) +
 * `PlatformPermissionsPanel` (B-BE.3) + `ContentAccessMatrix` para OTRAS
 * áreas (B-BE.5 paginado).
 *
 * SUJETOS DISJUNTOS (§6.4): esta pantalla es de un Nivel, NUNCA ofrece los 6
 * permisos de administración como editables — sólo los 5 de plataforma y el
 * acceso propio/cruzado.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

vi.mock("@/lib/api/useLevelConfig", () => ({ useLevelConfig: vi.fn() }));
vi.mock("@/lib/api/usePutContentAccess", () => ({
  usePutLevelContentAccess: vi.fn(),
  usePutAdminContentAccess: vi.fn(),
}));
vi.mock("@/lib/api/usePutLevelPlatformPermissions", () => ({
  usePutLevelPlatformPermissions: vi.fn(),
}));

import { RoleAreaDetail } from "@/components/organisms/RoleAreaDetail";
import { useLevelConfig } from "@/lib/api/useLevelConfig";
import { usePutLevelContentAccess } from "@/lib/api/usePutContentAccess";
import { usePutLevelPlatformPermissions } from "@/lib/api/usePutLevelPlatformPermissions";
import type { GetLevelConfigResponse } from "@/types/api";

const mockUseLevelConfig = vi.mocked(useLevelConfig);
const mockUsePutLevelContentAccess = vi.mocked(usePutLevelContentAccess);
const mockUsePutLevelPlatformPermissions = vi.mocked(usePutLevelPlatformPermissions);

function buildConfig(overrides?: Partial<GetLevelConfigResponse>): GetLevelConfigResponse {
  return {
    level_id: "l-tech-1",
    area_id: "a-tech",
    level_number: 1,
    platform_permissions: {
      crear_proyectos: true,
      compartir_conversaciones: false,
      gestionar_fuentes_propias: true,
      marcar_no_relevante: false,
      ver_consumo: true,
    },
    own_access: { publico_interno: true, restringido: false, confidencial: false },
    other_areas: [
      {
        area_id: "a-legal",
        area_name: "Legal",
        access: { publico_interno: false, restringido: false, confidencial: false },
      },
    ],
    page: 1,
    page_size: 20,
    total: 1,
    ...overrides,
  };
}

function setupMocks(overrides?: {
  config?: GetLevelConfigResponse;
  isLoading?: boolean;
  contentAccessMutate?: ReturnType<typeof vi.fn>;
  platformPermissionsMutate?: ReturnType<typeof vi.fn>;
}) {
  mockUseLevelConfig.mockReturnValue({
    data: overrides?.config ?? buildConfig(),
    isLoading: overrides?.isLoading ?? false,
    isError: false,
  } as unknown as ReturnType<typeof useLevelConfig>);

  mockUsePutLevelContentAccess.mockReturnValue({
    mutate: overrides?.contentAccessMutate ?? vi.fn(),
  } as unknown as ReturnType<typeof usePutLevelContentAccess>);

  mockUsePutLevelPlatformPermissions.mockReturnValue({
    mutate: overrides?.platformPermissionsMutate ?? vi.fn(),
  } as unknown as ReturnType<typeof usePutLevelPlatformPermissions>);
}

beforeEach(() => {
  vi.clearAllMocks();
  setupMocks();
});

describe("RoleAreaDetail — tabs", () => {
  it("test_role_area_detail_tabs_switch_level_and_edit_own_prc", async () => {
    const user = userEvent.setup();
    render(<RoleAreaDetail areaId="a-tech" />);

    // Default tab is Nivel 1 — useLevelConfig called with level 1.
    expect(mockUseLevelConfig).toHaveBeenCalledWith("a-tech", 1, expect.anything());

    await user.click(screen.getByRole("tab", { name: "Nivel 2" }));
    expect(mockUseLevelConfig).toHaveBeenCalledWith("a-tech", 2, expect.anything());

    await user.click(screen.getByRole("tab", { name: "Nivel 3" }));
    expect(mockUseLevelConfig).toHaveBeenCalledWith("a-tech", 3, expect.anything());
  });

  it("test_role_area_detail_toggling_own_access_calls_the_content_access_mutation", async () => {
    const user = userEvent.setup();
    const mutate = vi.fn();
    setupMocks({ contentAccessMutate: mutate });
    render(<RoleAreaDetail areaId="a-tech" />);

    const ownSection = screen.getByTestId("own-access-panel");
    await user.click(within(ownSection).getByRole("switch", { name: /restringido/i }));

    expect(mutate).toHaveBeenCalledWith({
      areaId: "a-tech",
      levelNumber: 1,
      targetAreaId: "a-tech",
      sensitivity: "restringido",
      granted: true,
    });
  });

  it("test_role_area_detail_renders_platform_permissions_and_other_areas_matrix", () => {
    render(<RoleAreaDetail areaId="a-tech" />);

    expect(screen.getByText("Permisos de uso dentro del área")).toBeInTheDocument();
    expect(screen.getByText("Acceso a otras áreas")).toBeInTheDocument();
    expect(screen.getByText("Legal")).toBeInTheDocument();
  });
});
