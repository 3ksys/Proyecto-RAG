/**
 * AreaDetail.test.tsx — Strict TDD (RED first). PR6-A-FE, unidad A-FE.2, y
 * A-FE.8 (cablear al detalle real, agregado el 2026-09-06).
 *
 * Figma frames `2413:35248` (estado mixto: una carpeta "Pendiente") y
 * `2422:45947` (las 3 "Vinculada") — EL MISMO COMPONENTE en dos estados, no
 * dos pantallas (tasks.md, cluster PR6-A-FE).
 *
 * A-FE.8 — YA NO HAY GAP DE BACKEND
 * -----------------------------------
 * `GET /areas/{area_id}` (A-FE.7, api-endpoints §get-detalle-de-area) ahora
 * expone el detalle por carpeta (sensitivity, drive_link, linked). Este
 * componente consume `useAreaDetail(areaId)` en vez de derivar el nombre y
 * las sub-áreas de `useAreas()` — y las 3 tarjetas reflejan el estado REAL de
 * cada carpeta, no un placeholder fijo.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

vi.mock("@/lib/api/useAreaDetail", () => ({ useAreaDetail: vi.fn() }));
vi.mock("@/lib/api/useCreateSubarea", () => ({ useCreateSubarea: vi.fn() }));
vi.mock("@/lib/api/useLinkFolder", () => ({ useLinkFolder: vi.fn() }));

import { AreaDetail } from "@/components/organisms/AreaDetail";
import { useAreaDetail } from "@/lib/api/useAreaDetail";
import { useCreateSubarea } from "@/lib/api/useCreateSubarea";
import { useLinkFolder } from "@/lib/api/useLinkFolder";
import type { AreaDetailResponse } from "@/types/api";

const mockUseAreaDetail = vi.mocked(useAreaDetail);
const mockUseCreateSubarea = vi.mocked(useCreateSubarea);
const mockUseLinkFolder = vi.mocked(useLinkFolder);

function buildDetail(overrides?: Partial<AreaDetailResponse>): AreaDetailResponse {
  return {
    id: "a-tech",
    name: "Tecnología",
    folders: [
      { id: "f-p", sensitivity: "publico_interno", drive_link: null, linked: false },
      { id: "f-r", sensitivity: "restringido", drive_link: null, linked: false },
      {
        id: "f-c",
        sensitivity: "confidencial",
        drive_link: "https://drive.google.com/drive/folders/tech-confidencial",
        linked: true,
      },
    ],
    subareas: [
      { id: "s-plataforma", name: "Plataforma" },
      { id: "s-datos", name: "Datos" },
    ],
    ...overrides,
  };
}

function setupMocks(overrides?: {
  detail?: AreaDetailResponse;
  isLoading?: boolean;
  isError?: boolean;
  errorStatus?: number;
  createSubareaMutate?: ReturnType<typeof vi.fn>;
  linkFolderMutate?: ReturnType<typeof vi.fn>;
}) {
  mockUseAreaDetail.mockReturnValue({
    data: overrides?.isError ? undefined : (overrides?.detail ?? buildDetail()),
    isLoading: overrides?.isLoading ?? false,
    isError: overrides?.isError ?? false,
    error: overrides?.isError
      ? { status: overrides?.errorStatus ?? 404, name: "ApiError" }
      : null,
  } as unknown as ReturnType<typeof useAreaDetail>);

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

describe("AreaDetail — real per-folder link state (A-FE.8)", () => {
  it("test_area_detail_renders_the_real_linked_state_of_each_folder", () => {
    render(<AreaDetail areaId="a-tech" />);

    const statuses = screen.getAllByTestId("area-folder-card-status");
    // Público interno, Restringido: Pendiente. Confidencial: Vinculada.
    expect(statuses[0]).toHaveTextContent("Pendiente");
    expect(statuses[1]).toHaveTextContent("Pendiente");
    expect(statuses[2]).toHaveTextContent("Vinculada");
  });

  it("test_area_detail_clicking_an_unlinked_folder_opens_link_folder_modal_in_unlinked_state", async () => {
    const user = userEvent.setup();
    render(<AreaDetail areaId="a-tech" />);

    const cards = screen.getAllByTestId("area-folder-card");
    await user.click(within(cards[0]).getByRole("button"));

    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByRole("heading", { name: "Vincular carpeta" })).toBeInTheDocument();
    expect(within(dialog).queryByText("Vinculada")).not.toBeInTheDocument();
  });

  it("test_area_detail_clicking_a_linked_folder_opens_edit_folder_modal_prefilled_with_the_real_link", async () => {
    const user = userEvent.setup();
    render(<AreaDetail areaId="a-tech" />);

    const cards = screen.getAllByTestId("area-folder-card");
    await user.click(within(cards[2]).getByRole("button"));

    expect(screen.getByRole("heading", { name: "Editar carpeta" })).toBeInTheDocument();
    expect(screen.getByDisplayValue("https://drive.google.com/drive/folders/tech-confidencial")).toBeInTheDocument();
  });
});

describe("AreaDetail — loading and not-found states", () => {
  it("test_area_detail_renders_a_loading_indicator_while_fetching", () => {
    setupMocks({ isLoading: true });
    render(<AreaDetail areaId="a-tech" />);
    expect(screen.getByRole("status")).toBeInTheDocument();
  });

  it("test_area_detail_renders_a_not_found_message_for_an_unknown_area_id", () => {
    setupMocks({ isError: true, errorStatus: 404 });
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
