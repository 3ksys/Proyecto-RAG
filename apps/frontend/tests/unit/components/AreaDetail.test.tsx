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
import { render as rtlRender, screen, within, waitFor, act } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactElement, ReactNode } from "react";

vi.mock("@/lib/api/useAreaDetail", () => ({ useAreaDetail: vi.fn() }));
vi.mock("@/lib/api/useCreateSubarea", () => ({ useCreateSubarea: vi.fn() }));
vi.mock("@/lib/api/useLinkFolder", () => ({ useLinkFolder: vi.fn() }));
vi.mock("@/lib/auth/useCan", () => ({ useCan: vi.fn() }));

// areas-eliminar-y-ordenar F4: `useDeleteArea` es REAL (no se mockea el hook:
// el test de desmontaje depende de que TanStack descarte el `onSuccess` por
// llamada), así que se mockea la frontera HTTP.
vi.mock("@/lib/api/client", () => {
  class ApiError extends Error {
    status: number;
    problem?: Record<string, unknown>;
    constructor(
      status: number,
      detail: string,
      _type?: string,
      _title?: string,
      problem?: Record<string, unknown>
    ) {
      super(`HTTP ${status}: ${detail}`);
      this.name = "ApiError";
      this.status = status;
      this.problem = problem;
    }
  }
  class ApiTimeoutError extends Error {
    readonly timeout = true as const;
  }
  return {
    apiClient: vi.fn(),
    ApiError,
    ApiTimeoutError,
    isTimeoutError: (e: unknown) => e instanceof ApiTimeoutError,
    DELETE_TIMEOUT_MS: 30_000,
  };
});

const mockReplace = vi.fn();
const mockPush = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: mockReplace, push: mockPush }),
}));

import { AreaDetail } from "@/components/organisms/AreaDetail";
import { useAreaDetail } from "@/lib/api/useAreaDetail";
import { useCreateSubarea } from "@/lib/api/useCreateSubarea";
import { useLinkFolder } from "@/lib/api/useLinkFolder";
import { useCan } from "@/lib/auth/useCan";
import { apiClient, ApiError, ApiTimeoutError } from "@/lib/api/client";
import type { AreaDetailResponse } from "@/types/api";
import { IntlProvider } from "@/tests/unit/helpers/intl";

const mockUseAreaDetail = vi.mocked(useAreaDetail);
const mockUseCreateSubarea = vi.mocked(useCreateSubarea);
const mockUseLinkFolder = vi.mocked(useLinkFolder);
const mockUseCan = vi.mocked(useCan);
const mockApiClient = vi.mocked(apiClient);

let queryClient: QueryClient;

function render(ui: ReactElement) {
  function Wrapper({ children }: { children: ReactNode }) {
    return (
      <IntlProvider>
        <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
      </IntlProvider>
    );
  }
  return rtlRender(ui, { wrapper: Wrapper });
}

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
  mockUseCan.mockReturnValue(true);
  queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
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

// ---------------------------------------------------------------------------
// rebrand-tekiio-ui B4 — areas-folders-levels §detalle-de-area-contrato-visual-del-rebrand.
// The fixture has Confidencial linked and the other two pending.
// ---------------------------------------------------------------------------

function classTokens(el: Element | null): string[] {
  return (el?.getAttribute("class") ?? "").split(/\s+/).filter(Boolean);
}

describe("AreaDetail — rebrand visual contract", () => {
  // Scenario: los títulos de página usan headline-md en la fuente display (detalle)
  it("test_page_titles_use_headline_md_display", () => {
    render(<AreaDetail areaId="a-tech" />);
    const title = screen.getByRole("heading", { level: 1, name: "Tecnología" });
    expect(classTokens(title)).toContain("text-headline-md");
    expect(classTokens(title)).not.toContain("text-2xl");
  });

  // Scenario: el badge y la acción dependen de si la carpeta está vinculada
  it("test_area_detail_folder_card_badge_and_action_follow_link_state", () => {
    render(<AreaDetail areaId="a-tech" />);
    const cards = screen.getAllByTestId("area-folder-card");
    expect(cards).toHaveLength(3);

    const linked = cards[2];
    expect(within(linked).getByTestId("area-folder-card-status")).toHaveTextContent("Vinculada");
    const change = within(linked).getByRole("button", { name: /Cambiar/ });
    expect(classTokens(change)).toEqual(
      expect.arrayContaining(["w-full", "border", "border-on-primary-container", "text-on-primary-container", "rounded-xl"])
    );

    for (const pending of [cards[0], cards[1]]) {
      expect(within(pending).getByTestId("area-folder-card-status")).toHaveTextContent("Pendiente");
      const link = within(pending).getByRole("button", { name: /Vincular carpeta/ });
      expect(classTokens(link)).toEqual(expect.arrayContaining(["bg-primary", "text-primary-foreground"]));
      expect(within(pending).queryByRole("button", { name: /Cambiar/ })).toBeNull();
    }
  });

  // Scenario: los badges usan los pares de contenedor
  it("test_area_detail_badges_use_container_token_pairs", () => {
    render(<AreaDetail areaId="a-tech" />);
    const statuses = screen.getAllByTestId("area-folder-card-status");
    expect(classTokens(statuses[2])).toEqual(
      expect.arrayContaining(["bg-success-container", "text-on-success-container", "rounded-[20px]"])
    );
    for (const pending of [statuses[0], statuses[1]]) {
      expect(classTokens(pending)).toEqual(
        expect.arrayContaining(["bg-warning-container", "text-on-warning-container", "rounded-[20px]"])
      );
    }
    for (const card of screen.getAllByTestId("area-folder-card")) {
      expect(classTokens(card)).toEqual(
        expect.arrayContaining(["bg-input/8", "rounded-lg", "shadow-folder-card"])
      );
    }
  });

  // Scenario: cada card muestra el copy fijo de su nivel de sensibilidad. The copy is
  // NOT area data (decision 2026-10-01): it is fixed per level and lives in
  // messages/{es,en}.json, so the expected strings are the Figma copy verbatim, and the
  // en half proves the key exists in both catalogues (a missing key renders raw).
  it("test_area_detail_folder_cards_show_the_fixed_description_per_sensitivity_level", () => {
    render(<AreaDetail areaId="a-tech" />);
    const expected = [
      "Documentación que puede consultar cualquier persona de Tekiio, sin restricciones dentro de la empresa.",
      "Información sensible del área, visible solo para roles con acceso habilitado, por ej. datos de clientes, propuestas o configuraciones internas.",
      "Información crítica o de alto riesgo si se filtra, por ej. contratos, datos financieros o información legal. Acceso limitado al nivel más alto del área.",
    ];
    const cards = screen.getAllByTestId("area-folder-card");
    expect(cards).toHaveLength(3);
    cards.forEach((card, i) => {
      const description = within(card).getByTestId("area-folder-card-description");
      expect(description).toHaveTextContent(expected[i]);
      expect(classTokens(description)).toEqual(
        expect.arrayContaining(["text-body-md", "text-foreground"])
      );
    });
    // The three descriptions differ: a single shared string would satisfy a
    // per-card "has some description" check while losing the per-level copy.
    expect(new Set(cards.map((c) => c.textContent)).size).toBe(3);
  });

  it("test_area_detail_back_link_and_subareas_follow_rebrand_contract", () => {    render(<AreaDetail areaId="a-tech" />);
    expect(classTokens(screen.getByRole("link", { name: /volver a áreas/i }))).toEqual(
      expect.arrayContaining(["text-accent", "text-label-lg"])
    );
    const add = classTokens(screen.getByRole("button", { name: "Agregar subárea" }));
    expect(add).toContain("text-primary");
    expect(add).not.toContain("bg-accent");
    for (const row of screen.getAllByTestId("area-subarea-row")) {
      expect(classTokens(row)).toEqual(expect.arrayContaining(["min-h-[52px]", "border-b", "border-muted"]));
    }
    for (const name of ["Carpetas", "Subáreas"]) {
      const heading = screen.getByRole("heading", { level: 2, name });
      expect(classTokens(heading)).toContain("text-title-lg");
      expect(classTokens(heading.closest("section"))).toEqual(
        expect.arrayContaining(["bg-card", "rounded-lg", "p-4", "shadow-container"])
      );
    }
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

// RELIABILITY-001 (lote-chico-rutas-y-errores, corrección). `handleLinkFolder`
// envolvía TODO rechazo en `new Error("No se pudo vincular…")`, y con eso tiraba
// `status`, `problem` y la marca `timeout`: ningún mapeo de los modales era
// alcanzable en producción, y un timeout le decía al Admin que falló algo que
// pudo haberse guardado. Los tests de los modales inyectan el rechazo en la
// prop y se saltean el contenedor, así que no lo veían.
//
// Acá el hook es el REAL (`useLinkFolder`) y el rechazo nace en la frontera
// HTTP (`apiClient`), con la misma forma que `lib/api/client.ts` produce: si el
// contenedor vuelve a envolver, estos tests se ponen en rojo.
describe("AreaDetail — the folder modals map the real rejection of useLinkFolder", () => {
  const ALREADY_LINKED_TYPE = "https://mobeats.io/problems/drive-folder-already-linked";
  const REJECTED_TYPE = "https://mobeats.io/problems/drive-link-rejected";
  const ALREADY_LINKED_IN_VENTAS =
    "Esa carpeta de Drive ya está vinculada a Ventas — Confidencial. " +
    "Una carpeta de Drive solo puede estar vinculada una vez: usá otra carpeta.";
  const COULD_NOT_CONFIRM = /No pudimos confirmar si el enlace se guardó/;

  function alreadyLinkedInVentas() {
    const detail = "That Drive folder is already linked to another folder of this organization.";
    return new ApiError(409, detail, ALREADY_LINKED_TYPE, "Conflict", {
      type: ALREADY_LINKED_TYPE,
      title: "Conflict",
      status: 409,
      detail,
      linked_area_name: "Ventas",
      linked_sensitivity: "confidencial",
    });
  }

  function driveRejected(code: string, status: number) {
    return new ApiError(status, "fixed detail", REJECTED_TYPE, "Unprocessable Entity", {
      type: REJECTED_TYPE,
      status,
      detail: "fixed detail",
      code,
    });
  }

  beforeEach(async () => {
    const actual =
      await vi.importActual<typeof import("@/lib/api/useLinkFolder")>("@/lib/api/useLinkFolder");
    mockUseLinkFolder.mockImplementation(actual.useLinkFolder);
  });

  /** "Vincular carpeta" sobre Restringido (sin link). */
  async function submitLinkModal(user: ReturnType<typeof userEvent.setup>) {
    render(<AreaDetail areaId="a-tech" />);
    await user.click(within(screen.getAllByTestId("area-folder-card")[1]).getByRole("button"));
    const dialog = screen.getByRole("dialog");
    await user.type(
      within(dialog).getByLabelText("Enlace de Drive"),
      "https://drive.google.com/drive/folders/la-compartida"
    );
    await user.click(within(dialog).getByTestId("link-folder-modal-submit-btn"));
    expect(mockApiClient).toHaveBeenCalledWith(
      "/areas/a-tech/folders/R/link",
      expect.objectContaining({ method: "PUT" })
    );
    return dialog;
  }

  /** "Editar carpeta" sobre Confidencial (ya vinculada). */
  async function submitEditModal(user: ReturnType<typeof userEvent.setup>) {
    render(<AreaDetail areaId="a-tech" />);
    await user.click(within(screen.getAllByTestId("area-folder-card")[2]).getByRole("button"));
    const dialog = screen.getByRole("dialog");
    const input = within(dialog).getByLabelText("Enlace de Drive");
    await user.clear(input);
    await user.type(input, "https://drive.google.com/drive/folders/la-compartida");
    await user.click(within(dialog).getByTestId("edit-folder-modal-submit-btn"));
    expect(mockApiClient).toHaveBeenCalledWith(
      "/areas/a-tech/folders/C/link",
      expect.objectContaining({ method: "PUT" })
    );
    return dialog;
  }

  // vincular-carpeta-mensaje-de-duplicado: antes cualquier error decía
  // "Intentá de nuevo", y reintentar un duplicado nunca funciona.
  it("test_area_detail_link_folder_duplicate_names_where_the_drive_folder_is_linked", async () => {
    const user = userEvent.setup();
    mockApiClient.mockRejectedValueOnce(alreadyLinkedInVentas());

    const dialog = await submitLinkModal(user);

    const alert = await within(dialog).findByRole("alert");
    expect(alert).toHaveTextContent(ALREADY_LINKED_IN_VENTAS);
    expect(alert).not.toHaveTextContent(/intentá de nuevo/i);
  });

  it("test_area_detail_link_folder_other_errors_keep_the_generic_message", async () => {
    const user = userEvent.setup();
    mockApiClient.mockRejectedValueOnce(
      new ApiError(500, "Internal Server Error", "about:blank", "Internal Server Error", {
        type: "about:blank",
        status: 500,
      })
    );

    const dialog = await submitLinkModal(user);

    const alert = await within(dialog).findByRole("alert");
    expect(alert).toHaveTextContent("No se pudo vincular la carpeta. Intentá de nuevo.");
  });

  it("test_area_detail_link_folder_shows_the_reason_drive_rejected_the_link", async () => {
    const user = userEvent.setup();
    mockApiClient.mockRejectedValueOnce(driveRejected("access_denied", 422));

    const dialog = await submitLinkModal(user);

    const alert = await within(dialog).findByRole("alert");
    expect(alert).toHaveTextContent(
      "La cuenta de servicio no tiene acceso de lectura a esa carpeta."
    );
    expect(alert).not.toHaveTextContent(/HTTP/);
  });

  it("test_area_detail_link_folder_timeout_says_it_could_not_confirm_the_save", async () => {
    const user = userEvent.setup();
    mockApiClient.mockRejectedValueOnce(new ApiTimeoutError(30_000));

    const dialog = await submitLinkModal(user);

    const alert = await within(dialog).findByRole("alert");
    expect(alert).toHaveTextContent(COULD_NOT_CONFIRM);
    expect(alert).not.toHaveTextContent(/No se pudo vincular/);
  });

  it("test_area_detail_edit_folder_duplicate_names_where_the_drive_folder_is_linked", async () => {
    const user = userEvent.setup();
    mockApiClient.mockRejectedValueOnce(alreadyLinkedInVentas());

    const dialog = await submitEditModal(user);

    const alert = await within(dialog).findByRole("alert");
    expect(alert).toHaveTextContent(ALREADY_LINKED_IN_VENTAS);
    expect(alert).not.toHaveTextContent(/intentá de nuevo/i);
  });

  it("test_area_detail_edit_folder_shows_the_reason_drive_rejected_the_link", async () => {
    const user = userEvent.setup();
    mockApiClient.mockRejectedValueOnce(driveRejected("unavailable", 503));

    const dialog = await submitEditModal(user);

    const alert = await within(dialog).findByRole("alert");
    expect(alert).toHaveTextContent("No se pudo verificar el link: Drive no respondió. Reintentá.");
    expect(alert).not.toHaveTextContent(/No se pudo actualizar el enlace/);
  });

  it("test_area_detail_edit_folder_timeout_says_it_could_not_confirm_the_save", async () => {
    const user = userEvent.setup();
    mockApiClient.mockRejectedValueOnce(new ApiTimeoutError(30_000));

    const dialog = await submitEditModal(user);

    const alert = await within(dialog).findByRole("alert");
    expect(alert).toHaveTextContent(COULD_NOT_CONFIRM);
    expect(alert).not.toHaveTextContent(/No se pudo actualizar el enlace/);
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

    // rebrand-tekiio-ui: the trigger reads "Agregar subárea" (Figma 2422:45947); the
    // modal it opens keeps its "Nueva subárea" title.
    await user.click(screen.getByRole("button", { name: "Agregar subárea" }));
    await user.type(screen.getByLabelText("Nombre"), "Seguridad");
    await user.click(screen.getByTestId("new-subarea-modal-submit-btn"));

    expect(mutateAsync).toHaveBeenCalledWith({ areaId: "a-tech", name: "Seguridad" });
  });
});

describe("AreaDetail — Eliminar área (areas-eliminar-y-ordenar F4)", () => {
  function deferred() {
    let resolve!: (value: unknown) => void;
    const promise = new Promise((r) => {
      resolve = r;
    });
    return { promise, resolve };
  }

  async function openAndConfirm(user: ReturnType<typeof userEvent.setup>) {
    await user.click(screen.getByRole("button", { name: "Eliminar área" }));
    const dialog = screen.getByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: /^eliminar área$/i }));
  }

  it("test_area_detail_hides_delete_without_the_permission", () => {
    mockUseCan.mockReturnValue(false);
    render(<AreaDetail areaId="a-tech" />);

    expect(screen.queryByRole("button", { name: /eliminar área/i })).not.toBeInTheDocument();
    expect(mockUseCan).toHaveBeenCalledWith("crear_editar_eliminar_areas");
  });

  it("test_area_detail_shows_delete_in_the_header_with_the_permission", () => {
    render(<AreaDetail areaId="a-tech" />);

    const button = screen.getByRole("button", { name: "Eliminar área" });
    const heading = screen.getByRole("heading", { level: 1, name: "Tecnología" });
    // En el encabezado: comparte fila con el `<h1>`.
    expect(button.parentElement).toBe(heading.parentElement);
  });

  it("test_area_detail_opening_the_dialog_sends_no_request", async () => {
    const user = userEvent.setup();
    render(<AreaDetail areaId="a-tech" />);

    await user.click(screen.getByRole("button", { name: "Eliminar área" }));

    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent('¿Eliminar el área "Tecnología"?');
    // El Área del fixture tiene dos subáreas.
    expect(dialog).toHaveTextContent(/subáreas sin usuarios también se eliminan/i);
    expect(mockApiClient).not.toHaveBeenCalled();
  });

  it("test_delete_area_navigates_with_replace_and_invalidates_its_caches", async () => {
    const user = userEvent.setup();
    mockApiClient.mockResolvedValueOnce(undefined);
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");
    const removeSpy = vi.spyOn(queryClient, "removeQueries");
    render(<AreaDetail areaId="a-tech" />);

    await openAndConfirm(user);

    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith("/areas"));
    expect(mockReplace).toHaveBeenCalledTimes(1);
    expect(mockPush).not.toHaveBeenCalled();
    expect(mockApiClient.mock.calls[0][0]).toBe("/areas/a-tech");
    expect(mockApiClient.mock.calls[0][1]).toEqual(expect.objectContaining({ method: "DELETE" }));
    expect(invalidateSpy.mock.calls.map(([arg]) => arg)).toEqual([
      { queryKey: ["areas"] },
      { queryKey: ["collections"] },
      { queryKey: ["adminPermissions"] },
      { queryKey: ["areaDetail", "a-tech"], refetchType: "none" },
    ]);
    expect(removeSpy).not.toHaveBeenCalled();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("test_delete_area_does_not_navigate_after_unmount", async () => {
    const user = userEvent.setup();

    // Contraparte MONTADA con la misma respuesta diferida: navega. Sin esto, una
    // guarda que cortara siempre pasaría este test.
    const mounted = deferred();
    mockApiClient.mockReturnValueOnce(mounted.promise as Promise<unknown>);
    const first = render(<AreaDetail areaId="a-tech" />);
    await openAndConfirm(user);
    await act(async () => {
      mounted.resolve(undefined);
    });
    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith("/areas"));
    first.unmount();

    // Desmontada ANTES de que llegue la respuesta: no navega, pero invalida.
    mockReplace.mockClear();
    const late = deferred();
    mockApiClient.mockReturnValueOnce(late.promise as Promise<unknown>);
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");
    const second = render(<AreaDetail areaId="a-tech" />);
    await openAndConfirm(user);
    second.unmount();
    await act(async () => {
      late.resolve(undefined);
    });

    await waitFor(() =>
      expect(invalidateSpy).toHaveBeenCalledWith({
        queryKey: ["areaDetail", "a-tech"],
        refetchType: "none",
      })
    );
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["areas"] });
    expect(mockReplace).not.toHaveBeenCalled();
    expect(mockPush).not.toHaveBeenCalled();
  });

  it("test_delete_area_rejected_shows_the_reason_and_keeps_the_dialog_open", async () => {
    const user = userEvent.setup();
    mockApiClient.mockRejectedValueOnce(
      new ApiError(
        409,
        "The area is linked to other data and cannot be deleted.",
        "https://mobeats.io/problems/area-in-use",
        "Conflict",
        { code: "carpeta_drive" }
      )
    );
    render(<AreaDetail areaId="a-tech" />);

    await openAndConfirm(user);

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/carpeta vinculada con Google Drive/i);
    expect(alert).not.toHaveTextContent(/linked to other data/i);
    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(mockReplace).not.toHaveBeenCalled();

    // Cerrar y reabrir limpia el motivo anterior.
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: /^cancelar$/i }));
    await user.click(screen.getByRole("button", { name: "Eliminar área" }));
    expect(within(screen.getByRole("dialog")).queryByRole("alert")).not.toBeInTheDocument();
  });
});
