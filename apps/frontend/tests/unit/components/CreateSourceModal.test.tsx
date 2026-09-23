/**
 * CreateSourceModal.test.tsx — Strict TDD (RED first).
 *
 * Figma migration ledger C.3 ("nueva fuente - modal"). See
 * components/organisms/CreateSourceModal.tsx for the documented deviations
 * from the Figma frame and the "Proyecto/s" backend-blocked rationale.
 *
 * This modal REUSES `CreateSourceForm` for every field/mutation/error path —
 * these tests therefore mock the same hook set `CreateSourceForm.test.tsx`
 * mocks, plus `useCollections` (new dependency, this modal only).
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

vi.mock("@/lib/api/useCreateSource", () => ({ useCreateSource: vi.fn() }));
vi.mock("@/lib/api/useUploadSource", () => ({ useUploadSource: vi.fn() }));
vi.mock("@/lib/api/useSupportedFormats", () => ({ useSupportedFormats: vi.fn() }));
vi.mock("@/lib/api/useSources", () => ({ useSources: vi.fn() }));
// Both hooks, driven together from one real subject (see `setupMocks`): since
// admin-acceso-completo-y-shell `CreateSourceForm` gates on `useIsAdminSubject`.
vi.mock("@/lib/auth/useCan", () => ({ useCan: vi.fn(), useIsAdminSubject: vi.fn() }));
vi.mock("@/lib/api/useCollections", () => ({ useCollections: vi.fn() }));
vi.mock("@/stores/collectionStore", () => ({
  useActiveCollectionId: vi.fn(() => "proj-test-1"),
  collectionStore: { getState: () => ({ activeCollectionId: "proj-test-1" }) },
}));

import { CreateSourceModal } from "@/components/organisms/CreateSourceModal";
import { useCreateSource } from "@/lib/api/useCreateSource";
import { useUploadSource } from "@/lib/api/useUploadSource";
import { useSupportedFormats } from "@/lib/api/useSupportedFormats";
import { useSources } from "@/lib/api/useSources";
import { useCan, useIsAdminSubject } from "@/lib/auth/useCan";
import { useCollections } from "@/lib/api/useCollections";
import { useActiveCollectionId } from "@/stores/collectionStore";

const mockUseCreateSource = vi.mocked(useCreateSource);
const mockUseUploadSource = vi.mocked(useUploadSource);
const mockUseSupportedFormats = vi.mocked(useSupportedFormats);
const mockUseSources = vi.mocked(useSources);
const mockUseCan = vi.mocked(useCan);
const mockUseIsAdminSubject = vi.mocked(useIsAdminSubject);
const mockUseProjects = vi.mocked(useCollections);
const mockUseActiveCollectionId = vi.mocked(useActiveCollectionId);

const mockMutate = vi.fn();
const mockUploadMutate = vi.fn();
const mockReset = vi.fn();
const mockUploadReset = vi.fn();

function setupMocks(overrides?: {
  isPending?: boolean;
  canWrite?: boolean;
  activeCollectionId?: string | null;
  projects?: { id: string; name: string }[];
}) {
  mockUseActiveCollectionId.mockReturnValue(
    overrides?.activeCollectionId === undefined ? "proj-test-1" : overrides.activeCollectionId
  );
  // `canWrite` true = the Admin (who does NOT hold `gestionar_fuentes_propias`);
  // false = a member who DOES hold it. Same convention as CreateSourceForm.test.tsx.
  const isAdmin = overrides?.canWrite ?? true;
  mockUseIsAdminSubject.mockReturnValue(isAdmin);
  mockUseCan.mockImplementation((permission) =>
    permission === "gestionar_fuentes_propias" ? !isAdmin : false
  );
  mockUseCreateSource.mockReturnValue({
    mutate: mockMutate,
    isPending: overrides?.isPending ?? false,
    isSuccess: false,
    isError: false,
    isIdle: true,
    data: undefined,
    error: null,
    reset: mockReset,
    mutateAsync: vi.fn(),
    status: "idle",
    variables: undefined,
    context: undefined,
    failureCount: 0,
    failureReason: null,
    isPaused: false,
    submittedAt: 0,
  } as unknown as ReturnType<typeof useCreateSource>);
  mockUseUploadSource.mockReturnValue({
    mutate: mockUploadMutate,
    isPending: false,
    isSuccess: false,
    isError: false,
    isIdle: true,
    data: undefined,
    error: null,
    reset: mockUploadReset,
    mutateAsync: vi.fn(),
    status: "idle",
    variables: undefined,
    context: undefined,
    failureCount: 0,
    failureReason: null,
    isPaused: false,
    submittedAt: 0,
  } as unknown as ReturnType<typeof useUploadSource>);
  mockUseSupportedFormats.mockReturnValue({
    data: { formats: [], max_bytes: 26_214_400 },
    isLoading: false,
    isSuccess: true,
    isError: false,
    error: null,
  } as unknown as ReturnType<typeof useSupportedFormats>);
  mockUseSources.mockReturnValue({
    data: [],
    isLoading: false,
    isSuccess: true,
    isError: false,
    error: null,
  } as unknown as ReturnType<typeof useSources>);
  mockUseProjects.mockReturnValue({
    data: overrides?.projects ?? [{ id: "proj-test-1", name: "Tienda Nube" }],
    isLoading: false,
    isSuccess: true,
    isError: false,
    error: null,
  } as unknown as ReturnType<typeof useCollections>);
}

beforeEach(() => {
  vi.resetAllMocks();
  setupMocks();
});

describe("CreateSourceModal — visibility", () => {
  it("test_create_source_modal_renders_nothing_when_closed", () => {
    render(<CreateSourceModal open={false} onOpenChange={vi.fn()} />);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("test_create_source_modal_renders_dialog_with_figma_title_when_open", () => {
    render(<CreateSourceModal open onOpenChange={vi.fn()} />);

    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("Cargar nueva fuente")).toBeInTheDocument();
  });
});

describe("CreateSourceModal — reuses CreateSourceForm without duplicating its chrome", () => {
  it("test_create_source_modal_hides_create_source_forms_own_heading", () => {
    render(<CreateSourceModal open onOpenChange={vi.fn()} />);

    // "Crear fuente" only survives as the footer button's label — the
    // internal <h2> CreateSourceForm renders standalone must be suppressed.
    expect(screen.queryByRole("heading", { name: "Crear fuente" })).not.toBeInTheDocument();
  });

  it("test_create_source_modal_renders_exactly_one_crear_fuente_control", () => {
    render(<CreateSourceModal open onOpenChange={vi.fn()} />);

    // Exactly one match — getByRole throws on 0 or 2+, which is the
    // regression this guards: a duplicated default submit button alongside
    // the footer's would break this.
    expect(
      screen.getByRole("button", { name: /crear fuente/i })
    ).toHaveAttribute("data-testid", "create-source-modal-submit-btn");
  });

  it("test_create_source_modal_renders_the_real_name_field_from_create_source_form", () => {
    render(<CreateSourceModal open onOpenChange={vi.fn()} />);

    expect(screen.getByRole("textbox", { name: /name|nombre/i })).toBeInTheDocument();
  });

  it("test_create_source_modal_submitting_the_footer_button_calls_the_real_mutation", async () => {
    const user = userEvent.setup();
    render(<CreateSourceModal open onOpenChange={vi.fn()} />);

    // google_drive is CreateSourceForm's default type — fill name + folder_id.
    const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
    await user.type(nameInput, "Carpeta Beats");
    const folderIdInput = document.querySelector('[name="folder_id"]') as HTMLInputElement;
    await user.type(folderIdInput, "1AbCdEfGh");

    await user.click(screen.getByTestId("create-source-modal-submit-btn"));

    expect(mockMutate).toHaveBeenCalledOnce();
    expect(mockMutate).toHaveBeenCalledWith(
      expect.objectContaining({
        name: "Carpeta Beats",
        config: { type: "google_drive", folder_id: "1AbCdEfGh" },
      }),
      expect.anything()
    );
  });

  it("test_create_source_modal_footer_submit_button_disables_while_pending", () => {
    setupMocks({ isPending: true });
    render(<CreateSourceModal open onOpenChange={vi.fn()} />);

    expect(screen.getByTestId("create-source-modal-submit-btn")).toBeDisabled();
  });
});

describe("CreateSourceModal — Cancelar", () => {
  it("test_create_source_modal_cancelar_calls_on_open_change_false", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    render(<CreateSourceModal open onOpenChange={onOpenChange} />);

    await user.click(screen.getByRole("button", { name: /cancelar/i }));

    expect(onOpenChange).toHaveBeenCalledWith(false);
    // Cancelar must never touch the create/upload mutations — it only
    // dismisses the shell.
    expect(mockMutate).not.toHaveBeenCalled();
    expect(mockUploadMutate).not.toHaveBeenCalled();
  });
});

describe("CreateSourceModal — Proyecto/s (backend-blocked, single-project honest field)", () => {
  it("test_create_source_modal_project_field_shows_the_active_projects_resolved_name", () => {
    render(<CreateSourceModal open onOpenChange={vi.fn()} />);

    expect(screen.getByLabelText("Proyecto/s")).toHaveValue("Tienda Nube");
  });

  it("test_create_source_modal_project_field_is_disabled_not_a_real_multiselect", () => {
    render(<CreateSourceModal open onOpenChange={vi.fn()} />);

    expect(screen.getByLabelText("Proyecto/s")).toBeDisabled();
  });

  it("test_create_source_modal_project_field_documents_the_single_project_limitation", () => {
    render(<CreateSourceModal open onOpenChange={vi.fn()} />);

    expect(
      screen.getByText(/proyecto activo únicamente/i)
    ).toBeInTheDocument();
  });

  it("test_create_source_modal_project_field_falls_back_to_the_raw_id_when_unresolved", () => {
    setupMocks({ projects: [] });
    render(<CreateSourceModal open onOpenChange={vi.fn()} />);

    expect(screen.getByLabelText("Proyecto/s")).toHaveValue("proj-test-1");
  });

  it("test_create_source_modal_project_field_shows_an_em_dash_when_no_active_project", () => {
    setupMocks({ activeCollectionId: null });
    render(<CreateSourceModal open onOpenChange={vi.fn()} />);

    expect(screen.getByLabelText("Proyecto/s")).toHaveValue("—");
  });
});

describe("CreateSourceModal — close control", () => {
  it("test_create_source_modal_close_button_icon_is_24px_per_figma", () => {
    render(<CreateSourceModal open onOpenChange={vi.fn()} />);

    const closeButton = screen.getByRole("button", { name: /close/i });
    const icon = closeButton.querySelector("svg");
    expect(icon?.getAttribute("class") ?? "").toContain("h-6");
    expect(icon?.getAttribute("class") ?? "").toContain("w-6");
  });
});
