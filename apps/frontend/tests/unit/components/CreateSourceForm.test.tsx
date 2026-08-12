/**
 * CreateSourceForm.test.tsx — Strict TDD (RED first).
 *
 * Tests: client validation, mutate call, loading state, RBAC viewer/analyst,
 *        queued status display, no polling, no direct api client import.
 *
 * `manual` now routes through `useUploadSource` (FormData) instead of the
 * JSON `useCreateSource` mutation (design.md D5/D11) — the other 4 types are
 * unaffected. `CreateSourceForm` owns `useSupportedFormats()` and passes
 * `formats` down to `SourceConfigFields`.
 *
 * Spec requirements:
 *   - create-source-form-validacion-cliente-espeja-discriminador
 *   - queued-status-renderizado-sin-polling
 *   - rbac-viewer-no-ve-el-form
 *   - frontera-arquitectonica-componentes-puros
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

// ---------------------------------------------------------------------------
// Hoisted mocks — vi.mock is hoisted by Vitest; factory must use vi.fn() only
// ---------------------------------------------------------------------------

// useCreateSource mock
vi.mock("@/lib/api/useCreateSource", () => ({
  useCreateSource: vi.fn(),
}));

// useUploadSource mock
vi.mock("@/lib/api/useUploadSource", () => ({
  useUploadSource: vi.fn(),
}));

// useSupportedFormats mock
vi.mock("@/lib/api/useSupportedFormats", () => ({
  useSupportedFormats: vi.fn(),
}));

// useCan mock
vi.mock("@/lib/auth/useCan", () => ({
  useCan: vi.fn(),
}));

// projectStore mock
vi.mock("@/stores/projectStore", () => ({
  useActiveProjectId: vi.fn(() => "proj-test-1"),
  projectStore: { getState: () => ({ activeProjectId: "proj-test-1" }) },
}));

// ---------------------------------------------------------------------------
// Import after mocks are declared
// ---------------------------------------------------------------------------

import { CreateSourceForm } from "@/components/organisms/CreateSourceForm";
import { useCreateSource } from "@/lib/api/useCreateSource";
import { useUploadSource } from "@/lib/api/useUploadSource";
import { useSupportedFormats } from "@/lib/api/useSupportedFormats";
import { useCan } from "@/lib/auth/useCan";
import { useActiveProjectId } from "@/stores/projectStore";

const mockUseCreateSource = vi.mocked(useCreateSource);
const mockUseUploadSource = vi.mocked(useUploadSource);
const mockUseSupportedFormats = vi.mocked(useSupportedFormats);
const mockUseCan = vi.mocked(useCan);
const mockUseActiveProjectId = vi.mocked(useActiveProjectId);

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

const mockMutate = vi.fn();
const mockUploadMutate = vi.fn();

const MOCK_FORMATS = [
  { content_type: "application/pdf", label: "PDF", extensions: [".pdf"] },
  { content_type: "text/plain", label: "Texto plano", extensions: [".txt"] },
];

function setupMocks(overrides?: {
  isPending?: boolean;
  isSuccess?: boolean;
  data?: unknown;
  canWrite?: boolean;
  uploadIsPending?: boolean;
  uploadIsSuccess?: boolean;
  uploadData?: unknown;
  isError?: boolean;
  error?: unknown;
  uploadIsError?: boolean;
  uploadError?: unknown;
}) {
  mockUseCan.mockReturnValue(overrides?.canWrite ?? true);
  mockUseCreateSource.mockReturnValue({
    mutate: mockMutate,
    isPending: overrides?.isPending ?? false,
    isSuccess: overrides?.isSuccess ?? false,
    isError: overrides?.isError ?? false,
    isIdle: !overrides?.isSuccess,
    data: overrides?.data as ReturnType<typeof useCreateSource>["data"],
    error: (overrides?.error ?? null) as ReturnType<typeof useCreateSource>["error"],
    reset: vi.fn(),
    mutateAsync: vi.fn(),
    status: overrides?.isSuccess ? "success" : "idle",
    variables: undefined,
    context: undefined,
    failureCount: 0,
    failureReason: null,
    isPaused: false,
    submittedAt: 0,
  } as unknown as ReturnType<typeof useCreateSource>);

  mockUseUploadSource.mockReturnValue({
    mutate: mockUploadMutate,
    isPending: overrides?.uploadIsPending ?? false,
    isSuccess: overrides?.uploadIsSuccess ?? false,
    isError: overrides?.uploadIsError ?? false,
    isIdle: !overrides?.uploadIsSuccess,
    data: overrides?.uploadData as ReturnType<typeof useUploadSource>["data"],
    error: (overrides?.uploadError ?? null) as ReturnType<typeof useUploadSource>["error"],
    reset: vi.fn(),
    mutateAsync: vi.fn(),
    status: overrides?.uploadIsSuccess ? "success" : "idle",
    variables: undefined,
    context: undefined,
    failureCount: 0,
    failureReason: null,
    isPaused: false,
    submittedAt: 0,
  } as unknown as ReturnType<typeof useUploadSource>);

  mockUseSupportedFormats.mockReturnValue({
    data: { formats: MOCK_FORMATS, max_bytes: 26_214_400 },
    isLoading: false,
    isSuccess: true,
    isError: false,
    error: null,
  } as unknown as ReturnType<typeof useSupportedFormats>);
}

beforeEach(() => {
  // resetAllMocks (not clearAllMocks): `vi.clearAllMocks()` only clears call
  // history — it does NOT remove a `mockImplementation` set by an earlier
  // test. Without a full reset, `mockUploadMutate`/`mockMutate`'s leftover
  // onSuccess-invoking implementation (see the "resets on success" tests
  // below) leaked into later tests that call the same mock expecting no
  // side effect, silently firing a reset the test never asked for.
  vi.resetAllMocks();
  setupMocks();
});

// ---------------------------------------------------------------------------
// Scenario: submit sin name muestra error de validación sin llamar al hook
// _Verificación vitest:_ test_create_source_form_shows_name_required_error
// ---------------------------------------------------------------------------

describe("CreateSourceForm — client-side validation", () => {
  it("test_create_source_form_shows_name_required_error", async () => {
    const user = userEvent.setup();
    setupMocks();
    render(<CreateSourceForm />);

    // google_drive is default — fill folder_id but leave name empty
    const folderIdInput = document.querySelector('[name="folder_id"]') as HTMLInputElement;
    await user.type(folderIdInput, "drive-folder-123");

    const submitBtn = screen.getByRole("button", { name: /criar|crear|create|submit|guardar/i });
    await user.click(submitBtn);

    // Error must appear
    expect(screen.getByText(/name.*requerido|name.*required|nombre.*requerido/i)).toBeInTheDocument();

    // mutate must NOT be called
    expect(mockMutate).not.toHaveBeenCalled();
  });

  // Scenario: submit sin campo requerido del tipo activo muestra error sin llamar al hook
  // _Verificación vitest:_ test_create_source_form_shows_config_field_required_error
  it("test_create_source_form_shows_config_field_required_error", async () => {
    const user = userEvent.setup();
    setupMocks();
    render(<CreateSourceForm />);

    // Type name
    const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
    await user.type(nameInput, "Mi fuente");

    // Switch to openproject
    const typeSelect = screen.getByRole("combobox");
    await user.selectOptions(typeSelect, "openproject");

    // Fill project_identifier but leave api_url empty
    const projIdentInput = document.querySelector('[name="project_identifier"]') as HTMLInputElement;
    await user.type(projIdentInput, "proj-identifier");
    // api_url is empty

    const submitBtn = screen.getByRole("button", { name: /criar|crear|create|submit|guardar/i });
    await user.click(submitBtn);

    // Error for api_url
    expect(screen.getByText(/api_url.*requerido|api_url.*required/i)).toBeInTheDocument();
    expect(mockMutate).not.toHaveBeenCalled();
  });

  // Scenario: submit con datos válidos llama al hook con el payload correcto
  // _Verificación vitest:_ test_create_source_form_calls_mutate_with_correct_payload
  it("test_create_source_form_calls_mutate_with_correct_payload", async () => {
    const user = userEvent.setup();
    setupMocks();
    render(<CreateSourceForm />);

    // Fill name
    const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
    await user.clear(nameInput);
    await user.type(nameInput, "Carpeta Beats");

    // google_drive is default — fill folder_id
    const folderIdInput = document.querySelector('[name="folder_id"]') as HTMLInputElement;
    await user.type(folderIdInput, "1AbCdEfGh");

    const submitBtn = screen.getByRole("button", { name: /criar|crear|create|submit|guardar/i });
    await user.click(submitBtn);

    expect(mockMutate).toHaveBeenCalledOnce();
    expect(mockMutate).toHaveBeenCalledWith(
      expect.objectContaining({
        name: "Carpeta Beats",
        config: { type: "google_drive", folder_id: "1AbCdEfGh" },
      }),
      expect.anything()
    );
  });

  // Scenario: botón de submit muestra estado de carga mientras la mutación está pendiente
  // _Verificación vitest:_ test_create_source_form_disables_submit_while_pending
  it("test_create_source_form_disables_submit_while_pending", () => {
    setupMocks({ isPending: true });
    render(<CreateSourceForm />);

    // The button text changes to "Cargando..." when pending
    const submitBtn = screen.getByRole("button", { name: /cargando|loading/i });
    expect(submitBtn).toBeDisabled();
  });

  // Scenario: buildConfig openproject branch — covers the switch arm
  // _Verificación vitest:_ test_create_source_form_calls_mutate_openproject_branch
  it("test_create_source_form_calls_mutate_openproject_branch", async () => {
    const user = userEvent.setup();
    setupMocks();
    render(<CreateSourceForm />);

    const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
    await user.type(nameInput, "Mi OpenProject");

    const typeSelect = screen.getByRole("combobox");
    await user.selectOptions(typeSelect, "openproject");

    const projInput = document.querySelector('[name="project_identifier"]') as HTMLInputElement;
    await user.type(projInput, "my-proj");

    const apiUrlInput = document.querySelector('[name="api_url"]') as HTMLInputElement;
    await user.type(apiUrlInput, "https://op.example.com");

    const submitBtn = screen.getByRole("button", { name: /criar|crear|create|submit|guardar/i });
    await user.click(submitBtn);

    expect(mockMutate).toHaveBeenCalledOnce();
    expect(mockMutate).toHaveBeenCalledWith(
      expect.objectContaining({
        name: "Mi OpenProject",
        config: {
          type: "openproject",
          project_identifier: "my-proj",
          api_url: "https://op.example.com",
        },
      }),
      expect.anything()
    );
  });

  // Scenario: buildConfig transcript branch — exact payload shape
  // (RELI-004: backward compat was only proven for google_drive/openproject —
  // transcript/video were missing exact-shape assertions).
  // _Verificación vitest:_ test_create_source_form_calls_mutate_transcript_branch
  it("test_create_source_form_calls_mutate_transcript_branch", async () => {
    const user = userEvent.setup();
    setupMocks();
    render(<CreateSourceForm />);

    const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
    await user.type(nameInput, "Mi Transcript");

    const typeSelect = screen.getByRole("combobox");
    await user.selectOptions(typeSelect, "transcript");

    const meetingIdInput = document.querySelector('[name="meeting_id"]') as HTMLInputElement;
    await user.type(meetingIdInput, "meet-123");

    const submitBtn = screen.getByRole("button", { name: /criar|crear|create|submit|guardar/i });
    await user.click(submitBtn);

    expect(mockMutate).toHaveBeenCalledOnce();
    expect(mockMutate).toHaveBeenCalledWith(
      expect.objectContaining({
        name: "Mi Transcript",
        config: { type: "transcript", meeting_id: "meet-123" },
      }),
      expect.anything()
    );
  });

  // Scenario: buildConfig video branch — exact payload shape
  // _Verificación vitest:_ test_create_source_form_calls_mutate_video_branch
  it("test_create_source_form_calls_mutate_video_branch", async () => {
    const user = userEvent.setup();
    setupMocks();
    render(<CreateSourceForm />);

    const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
    await user.type(nameInput, "Mi Video");

    const typeSelect = screen.getByRole("combobox");
    await user.selectOptions(typeSelect, "video");

    const videoUrlInput = document.querySelector('[name="video_url"]') as HTMLInputElement;
    await user.type(videoUrlInput, "https://video.example.com/v/1");

    const submitBtn = screen.getByRole("button", { name: /criar|crear|create|submit|guardar/i });
    await user.click(submitBtn);

    expect(mockMutate).toHaveBeenCalledOnce();
    expect(mockMutate).toHaveBeenCalledWith(
      expect.objectContaining({
        name: "Mi Video",
        config: { type: "video", video_url: "https://video.example.com/v/1" },
      }),
      expect.anything()
    );
  });

  // Scenario: un submit manual sin archivo seleccionado muestra error y no
  // llama a ninguna mutación (spec: create-source-form-validacion-cliente-espeja-discriminador)
  // _Verificación vitest:_ test_manual_submit_without_file_shows_error_and_calls_neither_mutation
  it("test_manual_submit_without_file_shows_error_and_calls_neither_mutation", async () => {
    const user = userEvent.setup();
    setupMocks();
    render(<CreateSourceForm />);

    const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
    await user.type(nameInput, "Mi manual");

    const typeSelect = screen.getByRole("combobox");
    await user.selectOptions(typeSelect, "manual");

    const contentTypeSelect = document.querySelector(
      'select[name="content_type"]'
    ) as HTMLSelectElement;
    await user.selectOptions(contentTypeSelect, "application/pdf");
    // No file chosen

    const submitBtn = screen.getByRole("button", { name: /criar|crear|create|submit|guardar/i });
    await user.click(submitBtn);

    expect(screen.getByText(/archivo.*requerido|file.*required/i)).toBeInTheDocument();
    expect(mockMutate).not.toHaveBeenCalled();
    expect(mockUploadMutate).not.toHaveBeenCalled();
  });

  // Scenario: un submit manual con content_type y archivo llama a la mutación
  // de upload con un FormData — la mutación JSON nunca se llama
  // _Verificación vitest:_ test_manual_submit_with_content_type_and_file_calls_upload_mutation_not_json
  it("test_manual_submit_with_content_type_and_file_calls_upload_mutation_not_json", async () => {
    const user = userEvent.setup();
    setupMocks();
    render(<CreateSourceForm />);

    const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
    await user.type(nameInput, "Mi manual");

    const typeSelect = screen.getByRole("combobox");
    await user.selectOptions(typeSelect, "manual");

    const contentTypeSelect = document.querySelector(
      'select[name="content_type"]'
    ) as HTMLSelectElement;
    await user.selectOptions(contentTypeSelect, "application/pdf");

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    const file = new File(["hello"], "spec.pdf", { type: "application/pdf" });
    await user.upload(fileInput, file);

    const submitBtn = screen.getByRole("button", { name: /criar|crear|create|submit|guardar/i });
    await user.click(submitBtn);

    expect(mockUploadMutate).toHaveBeenCalledOnce();
    expect(mockUploadMutate).toHaveBeenCalledWith(
      expect.objectContaining({
        name: "Mi manual",
        content_type: "application/pdf",
        file,
      }),
      expect.anything()
    );
    expect(mockMutate).not.toHaveBeenCalled();
  });
});

// ---------------------------------------------------------------------------
// Scenario: tras submit exitoso se muestra source_id y status queued
// _Verificación vitest:_ test_create_source_form_shows_queued_status_after_success
// ---------------------------------------------------------------------------

describe("CreateSourceForm — queued status display", () => {
  it("test_create_source_form_shows_queued_status_after_success", () => {
    setupMocks({
      isSuccess: true,
      data: { source_id: "src-abc-123", job_id: "job-xyz-789", status: "queued" },
    });
    render(<CreateSourceForm />);

    expect(screen.getByText(/src-abc-123/)).toBeInTheDocument();
    // Multiple elements may match (status value + label) — at least one must be present
    const queuedEls = screen.getAllByText(/queued|en cola/i);
    expect(queuedEls.length).toBeGreaterThan(0);
  });

  // Scenario: onSuccess callback resets the form (name cleared, no errors shown)
  // _Verificación vitest:_ test_create_source_form_resets_on_success
  it("test_create_source_form_resets_on_success", async () => {
    const user = userEvent.setup();

    // mockMutate calls the onSuccess callback synchronously to simulate a successful submit
    mockMutate.mockImplementation((_payload: unknown, options?: { onSuccess?: () => void }) => {
      options?.onSuccess?.();
    });
    setupMocks();
    render(<CreateSourceForm />);

    const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
    await user.type(nameInput, "Fuente a resetear");

    const folderIdInput = document.querySelector('[name="folder_id"]') as HTMLInputElement;
    await user.type(folderIdInput, "folder-xyz");

    const submitBtn = screen.getByRole("button", { name: /criar|crear|create|submit|guardar/i });
    await user.click(submitBtn);

    // After onSuccess the name field must be cleared
    expect(nameInput).toHaveValue("");
  });

  // Scenario: onSuccess callback resets the form after a manual (upload) submit too
  // _Verificación vitest:_ test_manual_submit_resets_form_on_upload_success
  it("test_manual_submit_resets_form_on_upload_success", async () => {
    const user = userEvent.setup();

    mockUploadMutate.mockImplementation(
      (_payload: unknown, options?: { onSuccess?: () => void }) => {
        options?.onSuccess?.();
      }
    );
    setupMocks();
    render(<CreateSourceForm />);

    const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
    await user.type(nameInput, "Fuente a resetear");

    const typeSelect = screen.getByRole("combobox");
    await user.selectOptions(typeSelect, "manual");

    const contentTypeSelect = document.querySelector(
      'select[name="content_type"]'
    ) as HTMLSelectElement;
    await user.selectOptions(contentTypeSelect, "application/pdf");

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    await user.upload(fileInput, new File(["hello"], "spec.pdf", { type: "application/pdf" }));

    const submitBtn = screen.getByRole("button", { name: /criar|crear|create|submit|guardar/i });
    await user.click(submitBtn);

    // After onSuccess the name field must be cleared
    expect(nameInput).toHaveValue("");
  });

  // Scenario: tras submit exitoso NO se inicia ninguna llamada de polling a /jobs
  // _Verificación vitest:_ test_create_source_form_does_not_poll_jobs_endpoint
  it("test_create_source_form_does_not_poll_jobs_endpoint", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");

    setupMocks({
      isSuccess: true,
      data: { source_id: "src-abc-123", job_id: "job-xyz-789", status: "queued" },
    });
    render(<CreateSourceForm />);

    // Wait a tick to catch any async polling setup
    await new Promise((r) => setTimeout(r, 50));

    // fetch must NOT have been called with /jobs/
    const jobsCalls = fetchSpy.mock.calls.filter(([url]) =>
      String(url).includes("/jobs/")
    );
    expect(jobsCalls).toHaveLength(0);

    fetchSpy.mockRestore();
  });
});

// ---------------------------------------------------------------------------
// Mutation error surfacing (RELI-001 + RESIL-101): every upload/create
// failure MUST render distinct, status-specific, user-visible copy — a
// rejected submission must never be indistinguishable from a no-op.
// ---------------------------------------------------------------------------

describe("CreateSourceForm — mutation error surfacing", () => {
  async function fillAndSubmitManual(user: ReturnType<typeof userEvent.setup>, file: File) {
    const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
    await user.type(nameInput, "Doc grande");

    const typeSelect = screen.getByRole("combobox");
    await user.selectOptions(typeSelect, "manual");

    const contentTypeSelect = document.querySelector(
      'select[name="content_type"]'
    ) as HTMLSelectElement;
    await user.selectOptions(contentTypeSelect, "application/pdf");

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    await user.upload(fileInput, file);

    const submitBtn = screen.getByRole("button", { name: /criar|crear|create|submit|guardar/i });
    await user.click(submitBtn);
  }

  it("test_create_source_form_shows_413_error_quoting_max_bytes_and_keeps_selected_file", async () => {
    const user = userEvent.setup();
    setupMocks({ uploadIsError: true, uploadError: { status: 413 } });
    render(<CreateSourceForm />);

    const file = new File(["hello"], "grande.pdf", { type: "application/pdf" });
    await fillAndSubmitManual(user, file);

    // The 413's client-visible signal must render, quoting the size cap
    // (formatsData.max_bytes = 26_214_400 bytes = 25 MiB in MOCK setup).
    expect(screen.getByText(/25\s*mib/i)).toBeInTheDocument();
    // The selected file must remain selected so a retry is one click away
    expect(screen.getByText(/grande\.pdf/i)).toBeInTheDocument();
  });

  it("test_create_source_form_shows_415_unsupported_type_error", async () => {
    const user = userEvent.setup();
    setupMocks({ uploadIsError: true, uploadError: { status: 415 } });
    render(<CreateSourceForm />);

    await fillAndSubmitManual(user, new File(["x"], "raro.exe", { type: "application/x-msdownload" }));

    expect(screen.getByText(/no está soportado|no soportado|unsupported/i)).toBeInTheDocument();
  });

  it("test_create_source_form_shows_422_invalid_request_error_for_manual_upload", async () => {
    const user = userEvent.setup();
    setupMocks({ uploadIsError: true, uploadError: { status: 422 } });
    render(<CreateSourceForm />);

    await fillAndSubmitManual(user, new File(["x"], "doc.pdf", { type: "application/pdf" }));

    expect(screen.getByText(/no es válida|inválida|invalid/i)).toBeInTheDocument();
  });

  it("test_create_source_form_shows_400_invalid_request_error_for_non_manual_submit", async () => {
    const user = userEvent.setup();
    setupMocks({ isError: true, error: { status: 400 } });
    render(<CreateSourceForm />);

    const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
    await user.type(nameInput, "Carpeta");
    const folderIdInput = document.querySelector('[name="folder_id"]') as HTMLInputElement;
    await user.type(folderIdInput, "folder-1");

    const submitBtn = screen.getByRole("button", { name: /criar|crear|create|submit|guardar/i });
    await user.click(submitBtn);

    expect(screen.getByText(/no es válida|inválida|invalid/i)).toBeInTheDocument();
  });

  it("test_create_source_form_shows_403_permission_error_for_non_manual_submit", async () => {
    const user = userEvent.setup();
    setupMocks({ isError: true, error: { status: 403 } });
    render(<CreateSourceForm />);

    const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
    await user.type(nameInput, "Carpeta");
    const folderIdInput = document.querySelector('[name="folder_id"]') as HTMLInputElement;
    await user.type(folderIdInput, "folder-1");

    const submitBtn = screen.getByRole("button", { name: /criar|crear|create|submit|guardar/i });
    await user.click(submitBtn);

    expect(screen.getByText(/no tenés permisos/i)).toBeInTheDocument();
  });

  it("test_create_source_form_shows_401_permission_error_for_manual_upload", async () => {
    const user = userEvent.setup();
    setupMocks({ uploadIsError: true, uploadError: { status: 401 } });
    render(<CreateSourceForm />);

    await fillAndSubmitManual(user, new File(["x"], "doc.pdf", { type: "application/pdf" }));

    expect(screen.getByText(/no tenés permisos/i)).toBeInTheDocument();
  });

  it("test_create_source_form_shows_generic_error_for_unknown_or_missing_status", async () => {
    const user = userEvent.setup();
    // Simulates a network failure (TypeError from a rejected `fetch`) — no
    // HTTP status is available at all (RESIL-102's lesson applied here too).
    setupMocks({ uploadIsError: true, uploadError: {} });
    render(<CreateSourceForm />);

    await fillAndSubmitManual(user, new File(["x"], "doc.pdf", { type: "application/pdf" }));

    expect(screen.getByText(/no se pudo crear la fuente/i)).toBeInTheDocument();
  });

  it("test_create_source_form_shows_no_error_message_when_not_errored", () => {
    setupMocks();
    render(<CreateSourceForm />);
    expect(screen.queryByTestId("submit-error-message")).not.toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// RESIL-105: after a successful manual upload the native (uncontrolled) file
// input must not keep displaying the previous filename.
// ---------------------------------------------------------------------------

describe("CreateSourceForm — file input reset after successful upload", () => {
  it("test_manual_upload_success_resets_native_file_input_value", async () => {
    const user = userEvent.setup();

    mockUploadMutate.mockImplementation(
      (_payload: unknown, options?: { onSuccess?: () => void }) => {
        options?.onSuccess?.();
      }
    );
    setupMocks();
    render(<CreateSourceForm />);

    const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
    await user.type(nameInput, "Fuente a resetear");

    const typeSelect = screen.getByRole("combobox");
    await user.selectOptions(typeSelect, "manual");

    const contentTypeSelect = document.querySelector(
      'select[name="content_type"]'
    ) as HTMLSelectElement;
    await user.selectOptions(contentTypeSelect, "application/pdf");

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    await user.upload(fileInput, new File(["hello"], "spec.pdf", { type: "application/pdf" }));
    expect(fileInput.files?.length).toBe(1);

    const submitBtn = screen.getByRole("button", { name: /criar|crear|create|submit|guardar/i });
    await user.click(submitBtn);

    // The native file input must no longer report the previously selected
    // file — a stale filename displayed by the browser would contradict the
    // now-empty `selectedFile` state.
    const fileInputAfter = document.querySelector('input[type="file"]') as HTMLInputElement;
    expect(fileInputAfter.value).toBe("");
  });
});

// ---------------------------------------------------------------------------
// RBAC: viewer cannot see form, analyst can
// ---------------------------------------------------------------------------

describe("CreateSourceForm — RBAC", () => {
  // Scenario: usuario viewer no ve el formulario de alta de fuente
  // _Verificación vitest:_ test_viewer_cannot_see_create_source_form
  it("test_viewer_cannot_see_create_source_form", () => {
    setupMocks({ canWrite: false }); // viewer: no WRITE
    render(<CreateSourceForm />);

    // The form and submit button must NOT be present
    expect(screen.queryByRole("button", { name: /criar|crear|create|submit|guardar/i })).toBeNull();
    expect(screen.queryByRole("textbox", { name: /name|nombre/i })).toBeNull();
  });

  // Scenario: usuario analyst ve el formulario de alta de fuente
  // _Verificación vitest:_ test_analyst_can_see_create_source_form
  it("test_analyst_can_see_create_source_form", () => {
    setupMocks({ canWrite: true }); // analyst: WRITE allowed
    render(<CreateSourceForm />);

    expect(screen.getByRole("button", { name: /criar|crear|create|submit|guardar/i })).toBeInTheDocument();
  });

  // Scenario: sin proyecto activo muestra el prompt "seleccioná un proyecto" (NOT "sin permisos")
  // _Verificación vitest:_ test_no_active_project_shows_select_project_prompt
  it("test_no_active_project_shows_select_project_prompt", () => {
    // Override the projectStore mock to return null
    mockUseActiveProjectId.mockReturnValueOnce(null);
    setupMocks({ canWrite: false }); // canWrite=false is irrelevant when no project
    render(<CreateSourceForm />);

    // Must show the "select a project" prompt
    expect(screen.getByText(/seleccioná un proyecto/i)).toBeInTheDocument();
    // Must NOT show the "no permissions" message
    expect(screen.queryByText(/permisos/i)).toBeNull();
    // No form elements
    expect(screen.queryByRole("button", { name: /criar|crear|create|submit|guardar/i })).toBeNull();
  });

  // Scenario: proyecto seleccionado + analyst => formulario visible (happy path end-to-end)
  // _Verificación vitest:_ test_select_project_then_form_visible_for_analyst
  it("test_select_project_then_form_visible_for_analyst", () => {
    // The default mock already returns "proj-test-1" and canWrite=true
    setupMocks({ canWrite: true });
    render(<CreateSourceForm />);

    // Form must be visible after project is selected
    expect(screen.getByRole("button", { name: /criar|crear|create|submit|guardar/i })).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: /name|nombre/i })).toBeInTheDocument();
    // The "no project" prompt must NOT appear
    expect(screen.queryByText(/seleccioná un proyecto/i)).toBeNull();
    // The "no permissions" message must NOT appear
    expect(screen.queryByText(/permisos/i)).toBeNull();
  });
});

// ---------------------------------------------------------------------------
// Architectural boundary: no direct api client import
// _Verificación vitest:_ test_create_source_form_does_not_import_api_client_directly
// _Verificación vitest:_ test_atom_components_do_not_import_global_stores
// ---------------------------------------------------------------------------

describe("CreateSourceForm — architectural boundary", () => {
  it("test_create_source_form_does_not_import_api_client_directly", async () => {
    const { readFileSync } = await import("fs");
    const { resolve } = await import("path");
    const filePath = resolve(process.cwd(), "components/organisms/CreateSourceForm.tsx");
    const source = readFileSync(filePath, "utf-8");
    expect(source).not.toMatch(/from\s+['"].*lib\/api\/client/);
    // Match actual call: fetch( as a statement (not inside a comment)
    // Exclude comment lines by checking lines that aren't * or //
    const nonCommentLines = source
      .split("\n")
      .filter((l) => !/^\s*(\*|\/\/)/.test(l))
      .join("\n");
    expect(nonCommentLines).not.toMatch(/\bfetch\s*\(/);
  });

  it("test_atom_components_do_not_import_global_stores", async () => {
    const { readFileSync } = await import("fs");
    const { resolve } = await import("path");

    const selectorPath = resolve(process.cwd(), "components/atoms/SourceTypeSelector.tsx");
    const fieldsPath = resolve(process.cwd(), "components/molecules/SourceConfigFields.tsx");

    for (const filePath of [selectorPath, fieldsPath]) {
      const source = readFileSync(filePath, "utf-8");
      expect(source).not.toMatch(/from\s+['"].*stores\/authStore/);
      expect(source).not.toMatch(/from\s+['"].*stores\/projectStore/);
      expect(source).not.toMatch(/from\s+['"].*lib\/auth/);
    }
  });
});
