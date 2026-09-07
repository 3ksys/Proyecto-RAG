/**
 * AreasList.test.tsx — Strict TDD (RED first). PR6-A-FE, unidad A-FE.1.
 *
 * Figma frame `2411:33336` — lista de Áreas: tabla Nombre / Subáreas / Estado
 * de conexión / →, con buscador, filtro por estado de conexión, y botón
 * "+ Nueva área". Consume el `GET /areas` AMPLIADO con `folders_linked_count`
 * (api-endpoints §get-areas-catalogo-asignable-con-niveles-y-subareas, "cada
 * Área lleva su estado de conexión de carpetas").
 *
 * Composition test over the real data-fetching hooks (`useAreas`,
 * `useCreateArea`), mirroring `users-page.test.tsx`'s hook-mocking shape.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

vi.mock("@/lib/api/useAreas", () => ({ useAreas: vi.fn() }));
vi.mock("@/lib/api/useCreateArea", () => ({ useCreateArea: vi.fn() }));

import { AreasList } from "@/components/organisms/AreasList";
import { useAreas } from "@/lib/api/useAreas";
import { useCreateArea } from "@/lib/api/useCreateArea";
import type { Area } from "@/types/api";

const mockUseAreas = vi.mocked(useAreas);
const mockUseCreateArea = vi.mocked(useCreateArea);

function buildAreas(): Area[] {
  return [
    {
      id: "a-tech",
      name: "Tecnología",
      levels: [{ id: "l-tech-1", level_number: 1, alias: null }],
      subareas: [{ id: "s-plataforma", name: "Plataforma" }],
      folders_linked_count: 1,
    },
    {
      id: "a-mkt",
      name: "Marketing",
      levels: [{ id: "l-mkt-1", level_number: 1, alias: null }],
      subareas: [],
      folders_linked_count: 3,
    },
  ];
}

function setupMocks(overrides?: {
  areas?: Area[];
  isLoading?: boolean;
  isError?: boolean;
  errorStatus?: number;
  createAreaMutate?: ReturnType<typeof vi.fn>;
}) {
  mockUseAreas.mockReturnValue({
    data: overrides?.isError ? undefined : (overrides?.areas ?? buildAreas()),
    isLoading: overrides?.isLoading ?? false,
    isError: overrides?.isError ?? false,
    error: overrides?.isError ? { status: overrides.errorStatus ?? 500 } : null,
  } as unknown as ReturnType<typeof useAreas>);

  mockUseCreateArea.mockReturnValue({
    mutateAsync: overrides?.createAreaMutate ?? vi.fn().mockResolvedValue(undefined),
    isPending: false,
  } as unknown as ReturnType<typeof useCreateArea>);
}

beforeEach(() => {
  vi.clearAllMocks();
  setupMocks();
});

describe("AreasList — composition", () => {
  it("test_areas_list_renders_the_title", () => {
    render(<AreasList />);
    expect(screen.getByRole("heading", { name: "Áreas" })).toBeInTheDocument();
  });

  it("test_areas_list_renders_connection_status_column", () => {
    render(<AreasList />);

    expect(screen.getByText("1 de 3")).toBeInTheDocument();
    expect(screen.getByText("3 de 3")).toBeInTheDocument();
  });

  it("test_areas_list_renders_one_row_per_area_with_its_subarea_count", () => {
    render(<AreasList />);

    const rows = screen.getAllByTestId("area-table-row");
    expect(rows).toHaveLength(2);
    expect(screen.getByText("Tecnología")).toBeInTheDocument();
    expect(screen.getByText("Marketing")).toBeInTheDocument();
  });
});

describe("AreasList — buscador", () => {
  it("test_areas_list_filters_by_search_term", async () => {
    const user = userEvent.setup();
    render(<AreasList />);

    await user.type(screen.getByLabelText("Buscar"), "Marketing");

    const rows = screen.getAllByTestId("area-table-row");
    expect(rows).toHaveLength(1);
    expect(screen.getByText("Marketing")).toBeInTheDocument();
    expect(screen.queryByText("Tecnología")).not.toBeInTheDocument();
  });
});

describe("AreasList — filtro por estado de conexión", () => {
  it("test_areas_list_filters_by_connection_status", async () => {
    const user = userEvent.setup();
    render(<AreasList />);

    await user.selectOptions(screen.getByLabelText("Estado de conexión"), "complete");

    const rows = screen.getAllByTestId("area-table-row");
    expect(rows).toHaveLength(1);
    expect(screen.getByText("Marketing")).toBeInTheDocument();
  });
});

describe("AreasList — loading state", () => {
  it("test_areas_list_renders_a_loading_indicator_and_not_the_table_while_fetching", () => {
    setupMocks({ isLoading: true });
    render(<AreasList />);

    expect(screen.getByRole("status")).toBeInTheDocument();
    expect(screen.queryByTestId("area-table-row")).not.toBeInTheDocument();
  });
});

describe("AreasList — error state", () => {
  it("test_areas_list_renders_a_generic_error_message_on_a_fetch_error", () => {
    setupMocks({ isError: true, errorStatus: 500 });
    render(<AreasList />);

    expect(screen.getByText(/no pudimos cargar las áreas/i)).toBeInTheDocument();
  });
});

describe("AreasList — Nueva área wired to POST /areas", () => {
  it("test_areas_list_new_area_button_opens_the_modal_and_wires_use_create_area", async () => {
    const user = userEvent.setup();
    const mutateAsync = vi.fn().mockResolvedValue(undefined);
    setupMocks({ createAreaMutate: mutateAsync });
    render(<AreasList />);

    await user.click(screen.getByRole("button", { name: "Nueva área" }));
    await user.type(screen.getByLabelText("Nombre"), "Operaciones");
    await user.click(screen.getByTestId("new-area-modal-submit-btn"));

    expect(mutateAsync).toHaveBeenCalledWith({ name: "Operaciones" });
  });
});

describe("AreasList — navegación al detalle", () => {
  it("test_areas_list_row_arrow_links_to_the_area_detail_route", () => {
    render(<AreasList />);

    const link = screen.getByRole("link", { name: "Tecnología" });
    expect(link).toHaveAttribute("href", "/areas/a-tech");
  });
});
