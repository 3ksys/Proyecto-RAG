/**
 * sources-page.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger C.1 ("Gestion de fuentes - page",
 * openspec/metrics/figma-migration-ledger.json batch C). REPLACES the
 * pre-Figma `app/(app)/sources/page.tsx` (F3/AD-B6-4) with the Figma table,
 * while keeping every piece of REAL wiring the old page had: `useAuth`,
 * `useActiveCollectionId`, `CollectionSelector`-driven project switching,
 * `CreateSourceForm` (via `CreateSourceModal`), and `SourcesPanel`'s
 * fetch/RBAC/delete state machine (via its new `renderList` prop).
 *
 * Backend-blocked capabilities, handled honestly rather than faked:
 *   - Pagination: no `limit`/`offset` on `GET /collections/{collection_id}/sources`
 *     -> client-side over the real list (lib/pagination.ts).
 *   - "Proyecto" filter: the endpoint is per-project by path -> rendered as
 *     a real project SWITCHER (reuses `CollectionSelector`), not a decorative
 *     disabled field.
 *   - "Estado" filter: CAN work -> real client-side filter on `.status`.
 *
 * This is an INTEGRATION-level test over the composition; each piece's full
 * variant matrix is already covered by its own unit test
 * (SourcesTable/TablePagination/SourcesFilterBar/SourcesTableSection).
 *
 * selector-multiple-de-colecciones: the page no longer reads or writes the chat's
 * `activeCollectionId`. It keeps its OWN selection (`sourcesSelectionStore`,
 * default "Todas") and fans out one query per selected collection
 * (`useSourcesOfCollections`). Both stores are REAL here — the property under test
 * is precisely that one never touches the other. `useSourcesOfCollections` is
 * mocked to answer each collection from `sourcesByCollection`; the union, the
 * labels and the table are real.
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useQueryClient, type QueryClient } from "@tanstack/react-query";

// reintentar-fuentes-fallidas: the refresh/retry tests run the REAL
// `useSourcesOfCollections` and `useRetrySource` against the page's own
// QueryClient, with only the HTTP boundary doubled. Hoisted spy, partial mock:
// every other export of the client module stays real.
const { apiClient } = vi.hoisted(() => ({
  apiClient: vi.fn<(path: string, init?: RequestInit) => Promise<unknown>>(),
}));
vi.mock("@/lib/api/client", async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  apiClient,
}));

vi.mock("@/lib/auth/useAuth", () => ({ useAuth: vi.fn() }));
vi.mock("@/lib/api/useCollections", () => ({ useCollections: vi.fn() }));
vi.mock("@/lib/api/useSources", () => ({ useSources: vi.fn(), useSourcesOfCollections: vi.fn() }));
vi.mock("@/lib/api/useDeleteSource", () => ({ useDeleteSource: vi.fn() }));
vi.mock("@/lib/auth/useCan", async () => ({
  // The pure functions stay REAL: `AdminSubjectGate` (admin-acceso-completo-y-shell,
  // D10) decides with `isAdminSubject(claims)` over the claims `useAuth` returns, so a
  // doubled `isAdminSubject` would test the double, not the gate.
  ...(await vi.importActual<typeof import("@/lib/auth/useCan")>("@/lib/auth/useCan")),
  useCan: vi.fn(),
  // PR2b: `SourcesPanel` (montado por esta pagina) lee
  // `useIsAdminSubject` para el borrado. Sin exportarlo, vitest falla al
  // resolver el modulo y los 16 tests de la pagina mueren por el mock, no
  // por la pagina.
  useIsAdminSubject: vi.fn(),
}));
vi.mock("@/lib/api/useCreateSource", () => ({ useCreateSource: vi.fn() }));
vi.mock("@/lib/api/useUploadSource", () => ({ useUploadSource: vi.fn() }));
vi.mock("@/lib/api/useSupportedFormats", () => ({ useSupportedFormats: vi.fn() }));
// PR6 opcion A: el boton "+ Nueva fuente" ahora abre `NewAreaSourceModal`
// (V2), que compone `useAreas`/`useAreaDetail` ademas de `useUploadSource`.
vi.mock("@/lib/api/useAreas", () => ({ useAreas: vi.fn() }));
vi.mock("@/lib/api/useAreaDetail", () => ({ useAreaDetail: vi.fn() }));

import SourcesPage from "@/app/(app)/sources/page";
import { useAuth } from "@/lib/auth/useAuth";
import { collectionStore, COLLECTION_SESSION_STORAGE_KEY } from "@/stores/collectionStore";
import {
  sourcesSelectionStore,
  SOURCES_SELECTION_SESSION_STORAGE_KEY,
} from "@/stores/sourcesSelectionStore";
import type { SourcesCollectionSelection } from "@/lib/sourcesSelection";
import { useCollections } from "@/lib/api/useCollections";
import { useSources, useSourcesOfCollections } from "@/lib/api/useSources";
import { useDeleteSource } from "@/lib/api/useDeleteSource";
import { useCan, useIsAdminSubject } from "@/lib/auth/useCan";
import { useCreateSource } from "@/lib/api/useCreateSource";
import { useUploadSource } from "@/lib/api/useUploadSource";
import { useSupportedFormats } from "@/lib/api/useSupportedFormats";
import { useAreas } from "@/lib/api/useAreas";
import { useAreaDetail } from "@/lib/api/useAreaDetail";
import type { Claims, CollectionInfo, SourceSummary } from "@/types/api";

const mockUseAuth = vi.mocked(useAuth);
const mockUseCollections = vi.mocked(useCollections);
const mockUseSources = vi.mocked(useSources);
const mockUseSourcesOfCollections = vi.mocked(useSourcesOfCollections);
const mockUseDeleteSource = vi.mocked(useDeleteSource);
const mockUseCan = vi.mocked(useCan);
const mockUseIsAdminSubject = vi.mocked(useIsAdminSubject);
const mockUseCreateSource = vi.mocked(useCreateSource);
const mockUseUploadSource = vi.mocked(useUploadSource);
const mockUseSupportedFormats = vi.mocked(useSupportedFormats);
const mockUseAreas = vi.mocked(useAreas);
const mockUseAreaDetail = vi.mocked(useAreaDetail);

/**
 * El conjunto resuelto de `/sources`, con el contrato REAL de
 * `GET /collections`. Va MIXTO a proposito: `has_linked_drive_folder: false`
 * es una coleccion LEGITIMA en esta pantalla —se le van a cargar fuentes a
 * mano— y el tipo, no un cast, es lo que impide que el fixture vuelva a la
 * forma vieja y deje de representar lo que el servidor manda.
 */
const COLLECTIONS: CollectionInfo[] = [
  { id: "proj-1", name: "Tienda Nube", has_linked_drive_folder: true },
  { id: "proj-2", name: "Otro Proyecto", has_linked_drive_folder: false },
];

function buildSource(overrides: Partial<SourceSummary> = {}): SourceSummary {
  return {
    id: "src-1",
    name: "Propuesta Comercial",
    type: "manual",
    status: "completed",
    chunk_count: 8,
    ...overrides,
  };
}

const BASE_CLAIMS: Claims = { sub: "u-1", org_id: "org-1", jti: "jti-1", exp: 9999999999 };

/** The Admin subject: it never holds platform permissions (`access_resolution.py`). */
const ADMIN_CLAIMS: Claims = { ...BASE_CLAIMS, is_admin: true, admin_permissions: [] };

/**
 * A Área+Nivel member with EVERY platform permission granted: a gate keyed on
 * `gestionar_fuentes_propias` would let this subject through, the subject gate MUST NOT.
 */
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

function setupMocks(overrides?: {
  /** The rows of `proj-1`, the first collection; every other one answers `[]`. */
  sources?: SourceSummary[];
  /** Per-collection rows; wins over `sources`. */
  sourcesByCollection?: Record<string, SourceSummary[]>;
  canDelete?: boolean;
  /** The `/sources` selection in force at mount. Default: nothing remembered ("all"). */
  selection?: SourcesCollectionSelection;
  collections?: CollectionInfo[];
  collectionsError?: boolean;
  claims?: Claims | null;
}) {
  mockUseAuth.mockReturnValue({
    // admin-acceso-completo-y-shell: every scenario that renders `/sources` runs as the
    // ADMIN SUBJECT (`sources-management §la-pantalla-de-gestion-de-fuentes-es-solo-del-admin`,
    // "precedencia"). With member claims these tests would measure the access-denied
    // notice instead of their own contract.
    claims: overrides?.claims === undefined ? ADMIN_CLAIMS : overrides.claims,
    isAuthed: true,
    status: "authed",
    login: vi.fn(),
    logout: vi.fn(),
  });
  sourcesSelectionStore.setState({ selection: overrides?.selection ?? "all" });
  mockUseCollections.mockReturnValue(
    (overrides?.collectionsError
      ? { data: undefined, isLoading: false, isSuccess: false, isError: true, error: new Error("x") }
      : {
          data: overrides?.collections ?? COLLECTIONS,
          isLoading: false,
          isSuccess: true,
          isError: false,
          error: null,
        }) as unknown as ReturnType<typeof useCollections>
  );
  const byCollection = overrides?.sourcesByCollection ?? {
    "proj-1": overrides?.sources ?? [buildSource()],
  };
  mockUseSourcesOfCollections.mockImplementation((collections) =>
    collections.map((collection) => ({
      collection,
      status: "success" as const,
      data: byCollection[collection.id] ?? [],
      refetch: vi.fn(),
    }))
  );
  // PR2b: el borrado ya no es un `action` de `useCan` — lo gatea el SUJETO
  // Admin, en su propio hook. Desde admin-acceso-completo-y-shell el alta de
  // fuentes TAMBIEN (`useIsAdminSubject`), asi que `canDelete: false` esconde
  // los dos controles; `useCan` se sigue configurando como el sujeto real para
  // que un gate por `gestionar_fuentes_propias` no pase por un `true` en bloque.
  // admin-acceso-completo-y-shell: `useCan` answers like the REAL subject of the
  // claims (the Admin never holds a platform key), so a "Nueva fuente" still gated on
  // `gestionar_fuentes_propias` disappears for the Admin here instead of passing on
  // a blanket `true`.
  const claimsInForce = overrides?.claims === undefined ? ADMIN_CLAIMS : overrides.claims;
  mockUseCan.mockImplementation((permission) =>
    Boolean(claimsInForce && !claimsInForce.is_admin && claimsInForce.platform_permissions?.includes(permission))
  );
  mockUseIsAdminSubject.mockReturnValue(overrides?.canDelete ?? true);
  mockUseDeleteSource.mockReturnValue({
    mutate: vi.fn(),
    reset: vi.fn(),
    isPending: false,
    isError: false,
    error: null,
  } as unknown as ReturnType<typeof useDeleteSource>);
  mockUseCreateSource.mockReturnValue({
    mutate: vi.fn(),
    isPending: false,
    isSuccess: false,
    isError: false,
    isIdle: true,
    reset: vi.fn(),
  } as unknown as ReturnType<typeof useCreateSource>);
  mockUseUploadSource.mockReturnValue({
    mutate: vi.fn(),
    isPending: false,
    isSuccess: false,
    isError: false,
    isIdle: true,
    reset: vi.fn(),
  } as unknown as ReturnType<typeof useUploadSource>);
  mockUseSupportedFormats.mockReturnValue({
    data: { formats: [], max_bytes: 26_214_400 },
    isLoading: false,
    isSuccess: true,
    isError: false,
  } as unknown as ReturnType<typeof useSupportedFormats>);
  mockUseAreas.mockReturnValue({
    data: [],
    isLoading: false,
    isSuccess: true,
    isError: false,
  } as unknown as ReturnType<typeof useAreas>);
  mockUseAreaDetail.mockReturnValue({
    data: undefined,
    isLoading: false,
    isSuccess: false,
    isError: false,
  } as unknown as ReturnType<typeof useAreaDetail>);
}

beforeEach(() => {
  vi.clearAllMocks();
  sessionStorage.clear();
  collectionStore.setState({ activeCollectionId: null });
  setupMocks();
});

/** The ids of the collections the page asked sources for, on its LAST render. */
function lastRequestedCollectionIds(): string[] {
  const calls = mockUseSourcesOfCollections.mock.calls;
  return calls[calls.length - 1][0].map((collection) => collection.id);
}

function selectorTrigger() {
  return screen.getByRole("button", { name: /seleccionar colecciones/i });
}

describe("SourcesPage — title and layout", () => {
  it("test_sources_page_renders_the_figma_title_and_subtitle", () => {
    render(<SourcesPage />);

    expect(screen.getByRole("heading", { name: "Gestión de fuentes" })).toBeInTheDocument();
    expect(
      screen.getByText("Consultá qué documentos están disponibles y agregá nuevos.")
    ).toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// admin-acceso-completo-y-shell — `/sources` is only the Admin's
// (`sources-management §la-pantalla-de-gestion-de-fuentes-es-solo-del-admin`).
//
// "No request" is asserted at the only seam this test owns: the data hooks are never
// CALLED, so no observer exists and no query key can be enabled. The positive control
// (the Admin DOES call them) keeps the negative from passing on a page that never
// fetches anything.
// ---------------------------------------------------------------------------

describe("SourcesPage — only the Admin subject reaches the sources surface", () => {
  it("test_sources_page_denies_a_member_without_requesting_the_sources_surface", () => {
    setupMocks({ claims: MEMBER_WITH_EVERY_PLATFORM_PERMISSION });
    render(<SourcesPage />);

    expect(screen.getByRole("alert")).toHaveTextContent(/No tenés permisos para ver esta sección/);
    expect(screen.queryByRole("heading", { name: "Gestión de fuentes" })).not.toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/seleccionar colecci/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Nueva fuente" })).not.toBeInTheDocument();

    expect(mockUseCollections).not.toHaveBeenCalled();
    expect(mockUseSources).not.toHaveBeenCalled();
    expect(mockUseSourcesOfCollections).not.toHaveBeenCalled();
    expect(mockUseSupportedFormats).not.toHaveBeenCalled();
  });

  it("test_sources_page_requests_nothing_before_the_subject_resolves", () => {
    setupMocks({ claims: null });
    const { container } = render(<SourcesPage />);

    expect(container).toBeEmptyDOMElement();
    expect(mockUseCollections).not.toHaveBeenCalled();
    expect(mockUseSources).not.toHaveBeenCalled();
    expect(mockUseSourcesOfCollections).not.toHaveBeenCalled();
    expect(mockUseSupportedFormats).not.toHaveBeenCalled();
  });

  it("test_sources_page_admin_subject_reaches_the_sources_surface: positive control of the two above", () => {
    render(<SourcesPage />);

    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(mockUseCollections).toHaveBeenCalled();
    expect(mockUseSourcesOfCollections).toHaveBeenCalled();
  });
});

describe("SourcesPage — table renders real fetched data", () => {
  it("test_sources_page_renders_a_row_per_fetched_source", () => {
    setupMocks({ sources: [buildSource({ id: "1", name: "Doc A" }), buildSource({ id: "2", name: "Doc B" })] });
    render(<SourcesPage />);

    expect(screen.getByText("Doc A")).toBeInTheDocument();
    expect(screen.getByText("Doc B")).toBeInTheDocument();
  });

  it("test_sources_page_renders_each_rows_collection_name", () => {
    setupMocks({
      sourcesByCollection: {
        "proj-1": [buildSource({ id: "1", name: "Doc A" })],
        "proj-2": [buildSource({ id: "2", name: "Doc B" })],
      },
    });
    render(<SourcesPage />);

    const rowOf = (name: string) =>
      screen.getAllByTestId("source-table-row").find((row) => row.textContent?.includes(name))!;
    expect(within(rowOf("Doc A")).getByTitle("Tienda Nube")).toBeInTheDocument();
    expect(within(rowOf("Doc B")).getByTitle("Otro Proyecto")).toBeInTheDocument();
  });

  it("test_sources_page_empty_project_variant_renders_sourcespanels_own_prompt: no active collection -> inherited SourcesPanel message, not a broken table", () => {
    // KEPT UNDER ITS OLD NAME ON PURPOSE. `chat-query`
    // §las-rutas-de-chat-no-se-gatean-con-una-coleccion-seleccionada names this
    // test by name as the POSITIVE control of its scope ("/sources sigue pidiendo
    // un proyecto"), and that requirement is NOT modified by this change. Renaming
    // it would leave that MUST citing a test that does not exist -- the exact
    // defect class this repo has logged five times. Its property is that the
    // prompt EXISTS, not what its string is, so only the string moves.
    //
    // selector-multiple-de-colecciones: "no collection" is now the EMPTY `/sources`
    // selection, not a null `activeCollectionId` (which the page no longer reads).
    setupMocks({ selection: [] });
    render(<SourcesPage />);

    expect(
      screen.getByText("Seleccioná una colección para ver sus fuentes.")
    ).toBeInTheDocument();
  });

  it("test_sources_page_prompt_says_collection_and_still_skips_the_request", () => {
    // sources-management §la-copy-de-estados-vacios-de-fuentes-dice-coleccion.
    // Replaces the LITERAL assertion of the sibling above (the old copy), which is
    // what the delta asks for; the sibling itself stays because a spec cites it.
    //
    // The second half is the anti-vacuity control the delta asks for: with no
    // collection the page MUST NOT ask the server for sources. Asserted at the
    // only seam this test owns — `useSources` is never handed a collection id,
    // so no query key can ever be enabled. Without it, deleting the whole prompt
    // passes.
    //
    // selector-multiple-de-colecciones: the seam is now `useSourcesOfCollections`,
    // and "no id" is an EMPTY list — zero queries.
    setupMocks({ selection: [] });
    render(<SourcesPage />);

    const prompt = screen.getByText(/Seleccioná una colección para ver sus fuentes\./);
    expect(prompt).toBeInTheDocument();
    expect(prompt.textContent ?? "").not.toMatch(/proyectos?/i);

    expect(mockUseSourcesOfCollections).toHaveBeenCalled();
    for (const call of mockUseSourcesOfCollections.mock.calls) {
      expect(call[0]).toEqual([]);
    }
  });
});

describe("SourcesPage — its own collection selection (selector-multiple-de-colecciones)", () => {
  it("test_sources_page_defaults_to_all_collections_of_the_resolved_set", () => {
    // Nothing remembered: "Todas", linked to a Drive folder or not.
    sourcesSelectionStore.setState({ selection: "all" });
    setupMocks({
      sourcesByCollection: {
        "proj-1": [buildSource({ id: "1", name: "Doc Vinculada" })],
        "proj-2": [buildSource({ id: "2", name: "Doc Sin Carpeta" })],
      },
    });
    render(<SourcesPage />);

    expect(selectorTrigger()).toHaveTextContent("Todas las colecciones");
    expect(lastRequestedCollectionIds()).toEqual(["proj-1", "proj-2"]);
    expect(screen.getByText("Doc Vinculada")).toBeInTheDocument();
    expect(screen.getByText("Doc Sin Carpeta")).toBeInTheDocument();
  });

  it("test_sources_page_remembers_the_selection_for_the_session", async () => {
    const user = userEvent.setup();
    const first = render(<SourcesPage />);

    await user.click(selectorTrigger());
    await user.click(screen.getByRole("option", { name: "Tienda Nube" }));
    expect(lastRequestedCollectionIds()).toEqual(["proj-2"]);
    expect(
      JSON.parse(sessionStorage.getItem(SOURCES_SELECTION_SESSION_STORAGE_KEY)!).state
    ).toEqual({ selection: ["proj-2"] });
    first.unmount();

    // A new mount in the same session reads it back — nothing reset it to "all".
    render(<SourcesPage />);
    expect(selectorTrigger()).toHaveTextContent("Otro Proyecto");
    expect(lastRequestedCollectionIds()).toEqual(["proj-2"]);
  });

  it("test_sources_page_selection_never_changes_the_chat_active_collection", async () => {
    const user = userEvent.setup();
    collectionStore.getState().setActiveCollectionId("proj-1");
    const chatRawBefore = sessionStorage.getItem(COLLECTION_SESSION_STORAGE_KEY);
    render(<SourcesPage />);

    await user.click(selectorTrigger());
    await user.click(screen.getByRole("option", { name: "Tienda Nube" }));
    await user.click(screen.getByRole("option", { name: "Todas las colecciones" }));
    await user.click(screen.getByRole("option", { name: "Todas las colecciones" }));

    expect(collectionStore.getState().activeCollectionId).toBe("proj-1");
    expect(sessionStorage.getItem(COLLECTION_SESSION_STORAGE_KEY)).toBe(chatRawBefore);
  });

  it("test_sources_page_reports_when_the_collections_cannot_be_loaded", () => {
    setupMocks({ collectionsError: true });
    render(<SourcesPage />);

    expect(screen.getByRole("alert")).toHaveTextContent("No se pudieron cargar las colecciones");
    expect(screen.queryByText(/Seleccioná una colección/)).not.toBeInTheDocument();
    for (const call of mockUseSourcesOfCollections.mock.calls) {
      expect(call[0]).toEqual([]);
    }
  });

  it("test_sources_page_a_selection_change_resets_the_page_to_one", async () => {
    const user = userEvent.setup();
    setupMocks({
      sourcesByCollection: {
        "proj-1": Array.from({ length: 6 }, (_, i) =>
          buildSource({ id: `a${i}`, name: `Doc ${i}` })
        ),
      },
    });
    render(<SourcesPage />);
    await user.click(screen.getByRole("button", { name: /página siguiente/i }));
    expect(screen.getByText("5 - 6 de 6")).toBeInTheDocument();

    await user.click(selectorTrigger());
    await user.click(screen.getByRole("option", { name: "Otro Proyecto" }));

    expect(screen.getByText("1 - 4 de 6")).toBeInTheDocument();
  });
});

describe("SourcesPage — the Estado column filter and the global search narrow the visible rows", () => {
  it("test_sources_page_status_filter_narrows_the_rendered_rows", async () => {
    const user = userEvent.setup();
    setupMocks({
      sources: [
        buildSource({ id: "1", name: "Doc Completado", status: "completed" }),
        buildSource({ id: "2", name: "Doc Fallido", status: "failed" }),
      ],
    });
    render(<SourcesPage />);

    // The status filter lives in the "Estado" COLUMN now, not the toolbar —
    // one control per field.
    await user.selectOptions(screen.getByLabelText("Filtrar por Estado"), "failed");

    expect(screen.getByText("Doc Fallido")).toBeInTheDocument();
    expect(screen.queryByText("Doc Completado")).not.toBeInTheDocument();
  });

  it("test_sources_page_search_narrows_the_rendered_rows", async () => {
    const user = userEvent.setup();
    setupMocks({
      sources: [
        buildSource({ id: "1", name: "Propuesta Comercial" }),
        buildSource({ id: "2", name: "Reporte Anual" }),
      ],
    });
    render(<SourcesPage />);

    await user.type(
      screen.getByPlaceholderText("Buscar en todas las columnas"),
      "reporte"
    );

    expect(screen.getByText("Reporte Anual")).toBeInTheDocument();
    expect(screen.queryByText("Propuesta Comercial")).not.toBeInTheDocument();
  });

  it("test_sources_page_global_search_matches_a_non_name_column", async () => {
    // THE behaviour change in the toolbar search: "pdf" appears in no name,
    // only in a format label. Under the old name-only search this row was
    // invisible.
    const user = userEvent.setup();
    setupMocks({
      sources: [
        buildSource({ id: "1", name: "Reporte Anual", format_label: "PDF Document" }),
        buildSource({ id: "2", name: "Propuesta Comercial", format_label: "CSV Document" }),
      ],
    });
    render(<SourcesPage />);

    await user.type(screen.getByPlaceholderText("Buscar en todas las columnas"), "pdf");

    expect(screen.getByText("Reporte Anual")).toBeInTheDocument();
    expect(screen.queryByText("Propuesta Comercial")).not.toBeInTheDocument();
  });

  it("test_sources_page_toolbar_no_longer_carries_a_second_status_filter", () => {
    setupMocks();
    render(<SourcesPage />);

    // Exactly ONE control filters `.status`, and it is the column's.
    expect(screen.getAllByLabelText("Filtrar por Estado")).toHaveLength(1);
    expect(screen.queryByLabelText("Estado")).not.toBeInTheDocument();
  });
});

describe("SourcesPage — page resets to 1 on every view change", () => {
  /** 6 sources at the default page size of 4 means page 2 exists and holds 2 rows. */
  function sixSources() {
    return [
      buildSource({ id: "1", name: "Doc 1", status: "completed" }),
      buildSource({ id: "2", name: "Doc 2", status: "completed" }),
      buildSource({ id: "3", name: "Doc 3", status: "completed" }),
      buildSource({ id: "4", name: "Doc 4", status: "completed" }),
      buildSource({ id: "5", name: "Doc 5", status: "failed" }),
      buildSource({ id: "6", name: "Doc 6", status: "failed" }),
    ];
  }

  it("test_sources_page_resets_to_page_one_on_a_filter_change", async () => {
    const user = userEvent.setup();
    setupMocks({ sources: sixSources() });
    render(<SourcesPage />);

    await user.click(screen.getByRole("button", { name: /página siguiente/i }));
    expect(screen.getByText("5 - 6 de 6")).toBeInTheDocument();

    // Without the reset the user lands on page 2 of a 4-row result — an empty
    // page.
    await user.selectOptions(screen.getByLabelText("Filtrar por Estado"), "completed");

    expect(screen.getByText("1 - 4 de 4")).toBeInTheDocument();
  });

  it("test_sources_page_resets_to_page_one_on_a_sort_change", async () => {
    const user = userEvent.setup();
    setupMocks({ sources: sixSources() });
    render(<SourcesPage />);

    await user.click(screen.getByRole("button", { name: /página siguiente/i }));
    expect(screen.getByText("5 - 6 de 6")).toBeInTheDocument();

    const documentoHeader = within(screen.getAllByRole("row")[0])
      .getAllByRole("columnheader")
      .find((cell) => cell.textContent === "Documento");
    await user.click(within(documentoHeader!).getByRole("button"));

    expect(screen.getByText("1 - 4 de 6")).toBeInTheDocument();
  });

  it("test_sources_page_resets_to_page_one_on_a_global_search_change", async () => {
    const user = userEvent.setup();
    setupMocks({ sources: sixSources() });
    render(<SourcesPage />);

    await user.click(screen.getByRole("button", { name: /página siguiente/i }));
    expect(screen.getByText("5 - 6 de 6")).toBeInTheDocument();

    await user.type(screen.getByPlaceholderText("Buscar en todas las columnas"), "Doc 1");

    expect(screen.getByText("1 - 1 de 1")).toBeInTheDocument();
  });
});

describe("SourcesPage — Nueva fuente is the Admin subject's", () => {
  it("test_sources_page_shows_nueva_fuente_to_the_admin_subject", () => {
    // The Admin, who holds NO platform permission: the case that used to leave the
    // button out of the DOM for everyone who could actually upload.
    render(<SourcesPage />);

    expect(screen.getByRole("button", { name: "Nueva fuente" })).toBeInTheDocument();
  });
});

describe("SourcesPage — Nueva fuente opens the V2 area-source modal (opcion A wiring)", () => {
  // PR6 opcion A: el punto de entrada de alta de fuente pasa a
  // `NewAreaSourceModal` (por Area + Tipo de carpeta). `CreateSourceModal`
  // (el flujo por conector) queda retenido en el codigo pero sin punto de
  // entrada en esta pantalla — ver delta de `sources-management`.
  it("test_sources_page_nueva_fuente_button_opens_the_new_area_source_modal", async () => {
    const user = userEvent.setup();
    render(<SourcesPage />);

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Nueva fuente" }));

    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("Nueva fuente")).toBeInTheDocument();
    expect(within(dialog).getByLabelText("Área *")).toBeInTheDocument();
    expect(within(dialog).queryByText("Cargar nueva fuente")).not.toBeInTheDocument();
  });
});

describe("SourcesPage — delete affordance survives the migration (anti-regression)", () => {
  it("test_sources_page_renders_a_delete_button_when_the_role_has_delete_permission", () => {
    setupMocks({ canDelete: true });
    render(<SourcesPage />);

    expect(screen.getByRole("button", { name: /eliminar/i })).toBeInTheDocument();
  });

  it("test_sources_page_renders_no_delete_button_when_the_role_lacks_delete_permission", () => {
    setupMocks({ canDelete: false });
    render(<SourcesPage />);

    expect(screen.queryByRole("button", { name: /eliminar/i })).not.toBeInTheDocument();
  });
});

describe("SourcesPage — pagination readout (client-side, real counts)", () => {
  it("test_sources_page_renders_the_real_count_not_the_figma_literal_1_4_de_100", () => {
    setupMocks({ sources: [buildSource({ id: "1" }), buildSource({ id: "2" })] });
    render(<SourcesPage />);

    expect(screen.getByText("1 - 2 de 2")).toBeInTheDocument();
    expect(screen.queryByText("1 - 4 de 100")).not.toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// U5 - `/sources` conserva el conjunto RESUELTO completo (verificacion de
// conducta, no sintactica)
// ---------------------------------------------------------------------------

describe("sources - el selector conserva el conjunto resuelto completo", () => {
  it("test_sources_selector_offers_collections_without_a_linked_drive_folder", async () => {
    // La mitad "`/sources` sigue ofreciendo las dos" del escenario de
    // `en-la-bitacora-el-selector-ofrece-solo-colecciones-con-carpeta-vinculada`
    // estaba verificada por un BARRIDO TEXTUAL: cuatro archivos que no
    // contienen cierta cadena. Cualquier filtrado equivalente escrito sin esa
    // cadena literal -un helper importado, el nombre del campo armado- pasa el
    // barrido mientras `/sources` pierde colecciones legitimas. Aca se
    // verifica la CONDUCTA: con una vinculada y una sin vincular, el selector
    // de `/sources` ofrece las DOS.
    setupMocks({
      collections: [
        { id: "proj-1", name: "Tienda Nube", has_linked_drive_folder: true },
        { id: "proj-2", name: "Sin Carpeta", has_linked_drive_folder: false },
      ],
    });

    const user = userEvent.setup();
    render(<SourcesPage />);

    // selector-multiple-de-colecciones: el selector es ahora el listbox con checks;
    // la propiedad es la misma — ofrece las DOS, por nombre.
    await user.click(selectorTrigger());
    const names = within(screen.getByRole("listbox"))
      .getAllByRole("option")
      .map((option) => option.textContent);
    expect(names).toEqual(["Todas las colecciones", "Tienda Nube", "Sin Carpeta"]);
    // Y el nombre de la no vinculada se resuelve: si se cayera del mapa de
    // nombres, el selector la ofreceria con el id crudo.
    expect(names).not.toContain("proj-2");
    // Y por defecto se piden las dos: "Todas" no filtra por carpeta vinculada.
    expect(lastRequestedCollectionIds()).toEqual(["proj-1", "proj-2"]);
  });

  it("test_sources_can_switch_to_a_collection_without_a_linked_drive_folder", async () => {
    // Ofrecerla y no poder elegirla seria el mismo callejon sin salida con
    // otra forma: el escenario pide que el conjunto SIRVA, no que se dibuje.
    setupMocks({
      collections: [
        { id: "proj-1", name: "Tienda Nube", has_linked_drive_folder: true },
        { id: "proj-2", name: "Sin Carpeta", has_linked_drive_folder: false },
      ],
    });

    const user = userEvent.setup();
    render(<SourcesPage />);

    // Destildar la vinculada deja elegida SOLO la que no tiene carpeta.
    await user.click(selectorTrigger());
    await user.click(screen.getByRole("option", { name: "Tienda Nube" }));

    expect(lastRequestedCollectionIds()).toEqual(["proj-2"]);
    expect(selectorTrigger()).toHaveTextContent("Sin Carpeta");
  });
});

// ---------------------------------------------------------------------------
// reintentar-fuentes-fallidas (task 2.6): «Actualizar fuentes» and the retry,
// through the REAL query layer. Spec: sources-management
// §boton-actualizar-fuentes-en-la-barra,
// §reintento-desde-el-panel-refresca-por-invalidacion.
// ---------------------------------------------------------------------------

describe("SourcesPage — Actualizar fuentes and retry through the real query layer", () => {
  const THREE_COLLECTIONS: CollectionInfo[] = [
    { id: "proj-1", name: "Tienda Nube", has_linked_drive_folder: true },
    { id: "proj-2", name: "Otro Proyecto", has_linked_drive_folder: false },
    { id: "proj-3", name: "Legales", has_linked_drive_folder: false },
  ];

  /** What the server answers per collection; tests mutate it to simulate the backend. */
  let serverRows: Record<string, SourceSummary[]>;
  /** The page's own QueryClient, captured from inside its provider. */
  let pageClient: QueryClient | undefined;

  function sourcesGets(): string[] {
    return apiClient.mock.calls
      .filter(([path, init]) => init?.method === undefined && /\/sources$/.test(path))
      .map(([path]) => path);
  }

  async function wireRealQueryLayer(collections: CollectionInfo[] = COLLECTIONS) {
    const actual = await vi.importActual<typeof import("@/lib/api/useSources")>(
      "@/lib/api/useSources"
    );
    mockUseSourcesOfCollections.mockImplementation(actual.useSourcesOfCollections);
    // Capture the page's QueryClient from inside its provider (the page builds
    // its own; there is no other handle on it).
    function useCollectionsCapturingTheClient() {
      pageClient = useQueryClient();
      return {
        data: collections,
        isLoading: false,
        isSuccess: true,
        isError: false,
        error: null,
      } as unknown as ReturnType<typeof useCollections>;
    }
    mockUseCollections.mockImplementation(useCollectionsCapturingTheClient);
    apiClient.mockImplementation(async (path: string, init?: RequestInit) => {
      const retry = /^\/collections\/([^/]+)\/sources\/([^/]+)\/retry$/.exec(path);
      if (retry && init?.method === "POST") {
        const [, collectionId, sourceId] = retry;
        serverRows[collectionId] = serverRows[collectionId].map((row) =>
          row.id === sourceId ? { ...row, status: "queued", failure_code: null } : row
        );
        return { source_id: sourceId, job_id: "job-1", status: "queued" };
      }
      const list = /^\/collections\/([^/]+)\/sources$/.exec(path);
      if (list) return { sources: serverRows[list[1]] ?? [] };
      throw new Error(`unexpected request ${init?.method ?? "GET"} ${path}`);
    });
  }

  function refreshButton() {
    return screen.getByRole("button", { name: "Actualizar fuentes" });
  }

  beforeEach(() => {
    apiClient.mockReset();
    pageClient = undefined;
    serverRows = {};
  });

  it("test_refresh_invalidates_only_the_sources_queries", async () => {
    const user = userEvent.setup();
    serverRows = { "proj-1": [buildSource({ id: "a", name: "Doc A" })], "proj-2": [] };
    await wireRealQueryLayer();
    render(<SourcesPage />);
    expect(await screen.findByText("Doc A")).toBeInTheDocument();
    await waitFor(() => expect(refreshButton()).toBeEnabled());

    // Seed the cache with the neighbours the refresh must NOT touch, plus an
    // inactive sources query that only a PREFIX invalidation reaches.
    const client = pageClient!;
    client.setQueryData(["collections"], THREE_COLLECTIONS);
    client.setQueryData(["supported-formats", "proj-1"], { formats: [], max_bytes: 1 });
    client.setQueryData(["areas"], []);
    client.setQueryData(["sources", "proj-unmounted"], { sources: [] });
    const invalidate = vi.spyOn(client, "invalidateQueries");
    const getsBefore = sourcesGets().length;

    await user.click(refreshButton());

    expect(invalidate).toHaveBeenCalledTimes(1);
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["sources"] });
    expect(client.getQueryState(["sources", "proj-unmounted"])?.isInvalidated).toBe(true);
    expect(client.getQueryState(["collections"])?.isInvalidated).toBe(false);
    expect(client.getQueryState(["supported-formats", "proj-1"])?.isInvalidated).toBe(false);
    expect(client.getQueryState(["areas"])?.isInvalidated).toBe(false);
    // The mounted sources queries actually re-read the server.
    await waitFor(() => expect(sourcesGets().length).toBe(getsBefore + 2));
  });

  it("test_refresh_preserves_filters_page_and_selection", async () => {
    const user = userEvent.setup();
    // Two of three collections selected; 6 completed rows across them (+1 failed),
    // so with the Estado filter on "completed" there is a page 2 of 2 rows.
    serverRows = {
      "proj-1": [
        buildSource({ id: "1", name: "Doc 1" }),
        buildSource({ id: "2", name: "Doc 2" }),
        buildSource({ id: "3", name: "Doc 3" }),
        buildSource({ id: "4", name: "Doc 4" }),
        buildSource({ id: "f", name: "Doc Fallido", status: "failed", failure_code: "parse_failed" }),
      ],
      "proj-2": [buildSource({ id: "5", name: "Doc 5" }), buildSource({ id: "6", name: "Doc 6" })],
      "proj-3": [buildSource({ id: "7", name: "Doc 7" })],
    };
    setupMocks({ collections: THREE_COLLECTIONS, selection: ["proj-1", "proj-2"] });
    await wireRealQueryLayer(THREE_COLLECTIONS);
    render(<SourcesPage />);
    expect(await screen.findByText("Doc 1")).toBeInTheDocument();
    await waitFor(() => expect(refreshButton()).toBeEnabled());

    await user.selectOptions(screen.getByLabelText("Filtrar por Estado"), "completed");
    await user.click(screen.getByRole("button", { name: /página siguiente/i }));
    expect(screen.getByText("5 - 6 de 6")).toBeInTheDocument();
    const getsBefore = sourcesGets().length;

    await user.click(refreshButton());
    // The reload really happened (both selected collections, not the third)...
    await waitFor(() => expect(sourcesGets().length).toBe(getsBefore + 2));
    await waitFor(() => expect(refreshButton()).toBeEnabled());

    // ...and filter, page and selection are the same.
    expect(screen.getByLabelText("Filtrar por Estado")).toHaveValue("completed");
    expect(screen.getByText("5 - 6 de 6")).toBeInTheDocument();
    expect(sourcesSelectionStore.getState().selection).toEqual(["proj-1", "proj-2"]);
    expect(sourcesGets().slice(getsBefore).sort()).toEqual([
      "/collections/proj-1/sources",
      "/collections/proj-2/sources",
    ]);
  });

  it("test_with_the_failed_filter_a_retried_row_leaves_the_view_after_refetch", async () => {
    const user = userEvent.setup();
    serverRows = {
      "proj-1": [
        buildSource({ id: "r", name: "Manual de ventas", status: "failed", failure_code: "orphaned" }),
        buildSource({ id: "c", name: "Doc Completado" }),
      ],
      "proj-2": [],
    };
    await wireRealQueryLayer();
    render(<SourcesPage />);
    expect(await screen.findByText("Manual de ventas")).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Filtrar por Estado"), "failed");
    expect(screen.queryByText("Doc Completado")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Reintentar Manual de ventas" }));

    // The invalidation brings the row back `queued`, so the Fallido filter drops it...
    await waitFor(() => expect(screen.queryByText("Manual de ventas")).not.toBeInTheDocument());
    expect(screen.getByTestId("sources-table-empty-row")).toBeInTheDocument();
    // ...and the filter is NOT changed to keep it: it still says Fallido.
    const estado = screen.getByLabelText("Filtrar por Estado") as HTMLSelectElement;
    expect(estado).toHaveValue("failed");
    expect(estado.selectedOptions[0]?.textContent).toBe("Fallido");
    // No polling of the job either.
    expect(apiClient.mock.calls.some(([path]) => path.includes("/jobs/"))).toBe(false);
  });
});
