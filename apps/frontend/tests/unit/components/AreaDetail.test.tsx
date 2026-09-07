/**
 * AreaDetail.test.tsx — Strict TDD (RED first). PR6-A-FE, unidad A-FE.2.
 *
 * Figma frames `2413:35248` (estado mixto: una carpeta "Pendiente") y
 * `2422:45947` (las 3 "Vinculada") — EL MISMO COMPONENTE en dos estados, no
 * dos pantallas (tasks.md, cluster PR6-A-FE). 3 tarjetas de carpeta (P/R/C) +
 * lista de subáreas.
 *
 * GAP DE BACKEND DOCUMENTADO — leer antes de tocar este archivo
 * -----------------------------------------------------------------
 * No existe ningún endpoint `GET` que devuelva el `drive_link` o el estado
 * VINCULADA/PENDIENTE de una carpeta individual: `GET /areas`
 * (api-endpoints:814-816) declara explícitamente que MUST NOT llevar ese
 * detalle ("ese detalle es del endpoint de detalle de Área"), y
 * `apps/backend/src/mobeats_kb/api/routers/areas.py` no tiene ninguna ruta
 * `GET /areas/{area_id}` ni `GET .../folders` (verificado por grep de
 * `@router.` — sólo existen `GET/POST/PATCH/DELETE /areas`,
 * `POST/PATCH/DELETE /subareas` y `PUT .../folders/{sensitivity}/link`).
 * `AreaDetail.tsx` NO PUEDE reflejar el estado real de cada carpeta con los
 * datos de hoy: las 3 tarjetas se renderizan con un estado "Pendiente" fijo
 * hasta que exista una unidad de backend que lo exponga (reportado en el
 * apply-progress de este cluster). Este test verifica lo que SÍ es correcto
 * hoy — que las 3 tarjetas y la lista de subáreas renderizan — no el estado
 * de vinculación real de cada una.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

vi.mock("@/lib/api/useAreas", () => ({ useAreas: vi.fn() }));
vi.mock("@/lib/api/useCreateSubarea", () => ({ useCreateSubarea: vi.fn() }));
vi.mock("@/lib/api/useLinkFolder", () => ({ useLinkFolder: vi.fn() }));

import { AreaDetail } from "@/components/organisms/AreaDetail";
import { useAreas } from "@/lib/api/useAreas";
import { useCreateSubarea } from "@/lib/api/useCreateSubarea";
import { useLinkFolder } from "@/lib/api/useLinkFolder";
import type { Area } from "@/types/api";

const mockUseAreas = vi.mocked(useAreas);
const mockUseCreateSubarea = vi.mocked(useCreateSubarea);
const mockUseLinkFolder = vi.mocked(useLinkFolder);

function buildAreas(): Area[] {
  return [
    {
      id: "a-tech",
      name: "Tecnología",
      levels: [{ id: "l-tech-1", level_number: 1, alias: null }],
      subareas: [
        { id: "s-plataforma", name: "Plataforma" },
        { id: "s-datos", name: "Datos" },
      ],
      folders_linked_count: 1,
    },
  ];
}

function setupMocks(overrides?: {
  areas?: Area[];
  isLoading?: boolean;
  isError?: boolean;
  createSubareaMutate?: ReturnType<typeof vi.fn>;
  linkFolderMutate?: ReturnType<typeof vi.fn>;
}) {
  mockUseAreas.mockReturnValue({
    data: overrides?.isError ? undefined : (overrides?.areas ?? buildAreas()),
    isLoading: overrides?.isLoading ?? false,
    isError: overrides?.isError ?? false,
  } as unknown as ReturnType<typeof useAreas>);

  mockUseCreateSubarea.mockReturnValue({
    mutateAsync: overrides?.createSubareaMutate ?? vi.fn().mockResolvedValue(undefined),
    isPending: false,
  } as unknown as ReturnType<typeof useCreateSubarea>);

  mockUseLinkFolder.mockReturnValue({
    mutateAsync: overrides?.linkFolderMutate ?? vi.fn().mockResolvedValue(undefined),
    isPending: false,
  } as unknown as ReturnType<typeof useLinkFolder>);
}

beforeEach(() => {
  vi.clearAllMocks();
  setupMocks();
});

describe("AreaDetail — composition", () => {
  it("test_area_detail_renders_three_folder_cards_and_subareas", () => {
    render(<AreaDetail areaId="a-tech" />);

    expect(screen.getByText("Público interno")).toBeInTheDocument();
    expect(screen.getByText("Restringido")).toBeInTheDocument();
    expect(screen.getByText("Confidencial")).toBeInTheDocument();

    expect(screen.getByText("Plataforma")).toBeInTheDocument();
    expect(screen.getByText("Datos")).toBeInTheDocument();
  });

  it("test_area_detail_renders_the_area_name_as_heading", () => {
    render(<AreaDetail areaId="a-tech" />);
    expect(screen.getByRole("heading", { name: "Tecnología" })).toBeInTheDocument();
  });

  it("test_area_detail_renders_a_back_link_to_the_areas_list", () => {
    render(<AreaDetail areaId="a-tech" />);
    const backLink = screen.getByRole("link", { name: /volver a áreas/i });
    expect(backLink).toHaveAttribute("href", "/areas");
  });
});

describe("AreaDetail — loading and not-found states", () => {
  it("test_area_detail_renders_a_loading_indicator_while_fetching", () => {
    setupMocks({ isLoading: true });
    render(<AreaDetail areaId="a-tech" />);
    expect(screen.getByRole("status")).toBeInTheDocument();
  });

  it("test_area_detail_renders_a_not_found_message_for_an_unknown_area_id", () => {
    render(<AreaDetail areaId="not-a-real-id" />);
    expect(screen.getByText(/no encontramos esta área/i)).toBeInTheDocument();
  });
});

describe("AreaDetail — Nueva subárea wired to POST /areas/{area_id}/subareas", () => {
  it("test_area_detail_new_subarea_button_opens_the_modal_and_wires_use_create_subarea", async () => {
    const user = userEvent.setup();
    const mutateAsync = vi.fn().mockResolvedValue(undefined);
    setupMocks({ createSubareaMutate: mutateAsync });
    render(<AreaDetail areaId="a-tech" />);

    await user.click(screen.getByRole("button", { name: "Nueva subárea" }));
    await user.type(screen.getByLabelText("Nombre"), "Seguridad");
    await user.click(screen.getByTestId("new-subarea-modal-submit-btn"));

    expect(mutateAsync).toHaveBeenCalledWith({ areaId: "a-tech", name: "Seguridad" });
  });
});
