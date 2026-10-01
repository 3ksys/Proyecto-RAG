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
import { render, screen, within } from "@testing-library/react";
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

// ---------------------------------------------------------------------------
// rebrand-tekiio-ui B4 — areas-folders-levels §lista-de-areas-contrato-visual-del-rebrand
// and frontend-design-system §rebrand-escala-tipografica-space-grotesk-inter.
// ---------------------------------------------------------------------------

function classTokens(el: Element | null): string[] {
  return (el?.getAttribute("class") ?? "").split(/\s+/).filter(Boolean);
}

describe("AreasList — rebrand visual contract", () => {
  // Scenario: el estado de conexión se colorea por cantidad de carpetas vinculadas
  it("test_areas_list_connection_status_colors_by_linked_folder_count", () => {
    const [base] = buildAreas();
    setupMocks({
      areas: [
        { ...base, id: "a-3", name: "Tres", folders_linked_count: 3 },
        { ...base, id: "a-2", name: "Dos", folders_linked_count: 2 },
        { ...base, id: "a-0", name: "Cero", folders_linked_count: 0 },
      ],
    });
    render(<AreasList />);

    const toneOf = (areaId: string) => {
      const row = screen
        .getAllByTestId("area-table-row")
        .find((r) => r.getAttribute("data-area-id") === areaId)!;
      const dot = within(row).getByTestId("connection-status-dot");
      const text = dot.parentElement!;
      const dotTone = classTokens(dot).find((t) => t.startsWith("bg-"));
      const textTone = classTokens(text).find((t) => /^text-(success|warning|destructive)$/.test(t));
      return { dotTone, textTone, dotIsSixPx: classTokens(dot).includes("size-1.5") };
    };
    expect(toneOf("a-3")).toEqual({ dotTone: "bg-success", textTone: "text-success", dotIsSixPx: true });
    expect(toneOf("a-2")).toEqual({ dotTone: "bg-warning", textTone: "text-warning", dotIsSixPx: true });
    expect(toneOf("a-0")).toEqual({ dotTone: "bg-destructive", textTone: "text-destructive", dotIsSixPx: true });
  });

  // Scenario: Nueva área usa el par Secondary
  it("test_new_area_button_uses_secondary_pair", () => {
    render(<AreasList />);
    expect(classTokens(screen.getByRole("button", { name: "Nueva área" }))).toEqual(
      expect.arrayContaining(["bg-accent", "text-accent-foreground", "rounded-xl", "text-label-lg"])
    );
  });

  // Scenario: los títulos de página usan headline-md en la fuente display (Áreas)
  it("test_page_titles_use_headline_md_display", () => {
    render(<AreasList />);
    const title = screen.getByRole("heading", { level: 1, name: "Áreas" });
    expect(classTokens(title)).toContain("text-headline-md");
    expect(classTokens(title)).not.toContain("text-2xl");
    expect(classTokens(screen.getByText(/Visualiza y administra/))).toContain("text-title-md");
  });

  it("test_areas_list_table_sits_in_a_surface_container_with_shadow", () => {
    render(<AreasList />);
    const container = screen.getByRole("table").parentElement;
    expect(classTokens(container)).toEqual(
      expect.arrayContaining(["bg-card", "rounded-lg", "p-4", "shadow-container"])
    );
  });

  it("test_areas_filter_bar_has_leading_search_icon_and_floating_select_label", () => {
    render(<AreasList />);
    const search = screen.getByRole("textbox", { name: "Buscar" });
    const searchBox = search.parentElement!;
    expect(searchBox.firstElementChild?.tagName.toLowerCase()).toBe("svg");
    expect(classTokens(search)).toEqual(expect.arrayContaining(["h-[50px]", "rounded", "border-input"]));
    const select = screen.getByRole("combobox", { name: "Estado de conexión" });
    expect(classTokens(select)).toContain("h-[50px]");
    const label = document.querySelector('label[for="areas-filter-connection"]');
    expect(classTokens(label)).toContain("absolute");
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

describe("AreasList — orden por columna (areas-eliminar-y-ordenar G3)", () => {
  function area(id: string, name: string, subareas: number, linked: number): Area {
    return {
      id,
      name,
      levels: [],
      subareas: Array.from({ length: subareas }, (_, i) => ({ id: `${id}-s${i}`, name: `S${i}` })),
      folders_linked_count: linked,
    };
  }

  const SORTABLE = [
    area("a-norte", "Ventas Norte", 2, 0),
    area("a-mkt", "Marketing", 5, 3),
    area("a-sur", "Ventas Sur", 0, 3),
    area("a-centro", "ventas Centro", 1, 1),
  ];

  const rowIds = () =>
    screen.getAllByTestId("area-table-row").map((row) => row.getAttribute("data-area-id"));

  function headers() {
    const cells = screen.getAllByRole("columnheader");
    return {
      name: cells[0],
      subareas: cells[1],
      connection: cells[2],
      arrow: cells[3],
      all: cells,
    };
  }

  it("test_areas_list_default_order_is_name_ascending_with_aria_sort", () => {
    setupMocks({ areas: SORTABLE });
    render(<AreasList />);

    expect(rowIds()).toEqual(["a-mkt", "a-centro", "a-norte", "a-sur"]);
    const h = headers();
    expect(h.all).toHaveLength(4);
    expect(h.name).toHaveAttribute("aria-sort", "ascending");
    expect(h.subareas).toHaveAttribute("aria-sort", "none");
    expect(h.connection).toHaveAttribute("aria-sort", "none");
    expect(h.arrow).not.toHaveAttribute("aria-sort");
    // Un botón real dentro de cada celda ordenable; ninguno en la de la flecha.
    expect(within(h.name).getByRole("button", { name: "Nombre" })).toBeInTheDocument();
    expect(within(h.subareas).getByRole("button", { name: "Subáreas" })).toBeInTheDocument();
    expect(within(h.connection).getByRole("button", { name: "Estado de conexión" })).toBeInTheDocument();
    expect(within(h.arrow).queryByRole("button")).not.toBeInTheDocument();
  });

  it("test_areas_list_sort_header_toggles_and_respects_the_filter", async () => {
    const user = userEvent.setup();
    setupMocks({ areas: SORTABLE });
    render(<AreasList />);

    await user.type(screen.getByLabelText("Buscar"), "ventas");
    expect(rowIds()).toEqual(["a-centro", "a-norte", "a-sur"]);

    await user.click(screen.getByRole("button", { name: "Subáreas" }));
    expect(headers().subareas).toHaveAttribute("aria-sort", "ascending");
    expect(headers().name).toHaveAttribute("aria-sort", "none");
    expect(rowIds()).toEqual(["a-sur", "a-centro", "a-norte"]);

    await user.click(screen.getByRole("button", { name: "Subáreas" }));
    expect(headers().subareas).toHaveAttribute("aria-sort", "descending");
    expect(rowIds()).toEqual(["a-norte", "a-centro", "a-sur"]);

    await user.click(screen.getByRole("button", { name: "Nombre" }));
    expect(headers().name).toHaveAttribute("aria-sort", "ascending");
    expect(headers().subareas).toHaveAttribute("aria-sort", "none");
    expect(rowIds()).toEqual(["a-centro", "a-norte", "a-sur"]);

    // Sólo las filas que pasan el buscador, en todo momento.
    expect(screen.queryByText("Marketing")).not.toBeInTheDocument();
    expect(headers().arrow).not.toHaveAttribute("aria-sort");
  });

  it("test_areas_list_sorts_by_connection_count_with_name_ties", async () => {
    const user = userEvent.setup();
    setupMocks({ areas: SORTABLE });
    render(<AreasList />);

    await user.click(screen.getByRole("button", { name: "Estado de conexión" }));
    expect(headers().connection).toHaveAttribute("aria-sort", "ascending");
    expect(rowIds()).toEqual(["a-norte", "a-centro", "a-mkt", "a-sur"]);

    await user.click(screen.getByRole("button", { name: "Estado de conexión" }));
    expect(headers().connection).toHaveAttribute("aria-sort", "descending");
    // Empate en 3: Marketing antes que Ventas Sur también en descendente.
    expect(rowIds()).toEqual(["a-mkt", "a-sur", "a-centro", "a-norte"]);
  });
});
