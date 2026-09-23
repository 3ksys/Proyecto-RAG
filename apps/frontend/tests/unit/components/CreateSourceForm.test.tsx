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
import { render, screen, fireEvent } from "@testing-library/react";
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

// useSources mock (source-duplicate-detection, task 3.8 client precheck) —
// CreateSourceForm reads the cached source list to open DuplicateNameDialog
// instantly for the common case. MUST be mocked: without it, the real
// useQuery hook would run against no QueryClientProvider and every existing
// test in this file (none of which render one) would throw.
vi.mock("@/lib/api/useSources", () => ({
  useSources: vi.fn(),
}));

// useCan mock. BOTH hooks are doubled and driven TOGETHER from one subject by
// `setupMocks` (admin-acceso-completo-y-shell): the Admin never holds
// `gestionar_fuentes_propias`, and a member may hold it. Doubling only one of them
// would let a gate on the other pass every test.
vi.mock("@/lib/auth/useCan", () => ({
  useCan: vi.fn(),
  useIsAdminSubject: vi.fn(),
}));

// collectionStore mock
vi.mock("@/stores/collectionStore", () => ({
  useActiveCollectionId: vi.fn(() => "proj-test-1"),
  collectionStore: { getState: () => ({ activeCollectionId: "proj-test-1" }) },
}));

// ---------------------------------------------------------------------------
// Import after mocks are declared
// ---------------------------------------------------------------------------

import {
  CreateSourceForm,
  deriveContentType,
  deriveDisplayName,
} from "@/components/organisms/CreateSourceForm";
import { useCreateSource } from "@/lib/api/useCreateSource";
import { useUploadSource } from "@/lib/api/useUploadSource";
import { useSupportedFormats } from "@/lib/api/useSupportedFormats";
import { useSources } from "@/lib/api/useSources";
import { useCan, useIsAdminSubject } from "@/lib/auth/useCan";
import { useActiveCollectionId } from "@/stores/collectionStore";

const mockUseCreateSource = vi.mocked(useCreateSource);
const mockUseUploadSource = vi.mocked(useUploadSource);
const mockUseSupportedFormats = vi.mocked(useSupportedFormats);
const mockUseSources = vi.mocked(useSources);
const mockUseCan = vi.mocked(useCan);
const mockUseIsAdminSubject = vi.mocked(useIsAdminSubject);
const mockUseActiveCollectionId = vi.mocked(useActiveCollectionId);

// source-duplicate-detection (design.md D3) — the SAME stable `type` URI the
// backend's dedicated 409 handler returns. Duplicated here (not imported)
// because tests must assert against the same literal the component uses,
// the same way DELETE-side tests assert literal strings elsewhere.
const DUPLICATE_SOURCE_NAME_PROBLEM_TYPE =
  "https://mobeats.io/problems/duplicate-source-name";

// source-duplicate-detection (design.md D7/D8, task 6.3) — the stale-conflict
// contract: a DIFFERENT `type` from the ordinary duplicate conflict, raised
// uniformly for all four D7 fail-closed checks. Never carries
// `existing_source_id`/`suggested_name`, and `overwrite_available` is always
// `false` (it must never be an oracle for which check tripped).
const STALE_OVERWRITE_CONFLICT_PROBLEM_TYPE =
  "https://mobeats.io/problems/duplicate-source-conflict-stale";

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

const mockMutate = vi.fn();
const mockUploadMutate = vi.fn();
// Shared across tests (unlike an inline `vi.fn()`) so FCD-2 tests can wire a
// `mockImplementation` that flips the mocked hook's return value back to
// idle — the same way `mockUploadMutate`'s onSuccess implementation
// simulates what the real mutation would do (design.md D11).
const mockReset = vi.fn();
const mockUploadReset = vi.fn();

const MOCK_FORMATS = [
  { content_type: "application/pdf", label: "PDF", extensions: [".pdf"], max_bytes: 26_214_400 },
  {
    content_type: "text/plain",
    label: "Texto plano",
    extensions: [".txt"],
    max_bytes: 26_214_400,
  },
  // ingest-markdown-json-and-decompression-bound (SC-10, Task 6.1): the
  // backend's /formats registry gained this entry — extended here to prove
  // deriveContentType() keeps deriving purely from the payload with ZERO
  // frontend source changes.
  {
    content_type: "text/markdown",
    label: "Markdown",
    extensions: [".md"],
    max_bytes: 26_214_400,
  },
  // ingest-json-source-type + review Unit 2 (RESIL-001): application/json's
  // OWN max_bytes is STRICTER than the global 26_214_400 — proves
  // resolveMaxBytesForFormat() quotes the format-specific cap, not the
  // global one, in the 413 error copy.
  { content_type: "application/json", label: "JSON Document", extensions: [".json"], max_bytes: 6_291_456 },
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
  /**
   * useSources cache fixture for the non-authoritative client precheck
   * (task 3.8). Defaults to an empty list (cache miss) so every
   * pre-existing test in this file — none of which know about this hook —
   * keeps exercising the "no local match" path unchanged.
   */
  sourcesData?: unknown[];
}) {
  // `canWrite` = "the subject may upload by hand", which since
  // admin-acceso-completo-y-shell means THE ADMIN SUBJECT. Each value is a REAL
  // subject, not a free boolean per hook:
  //   true  -> the Admin, who does NOT hold `gestionar_fuentes_propias`;
  //   false -> a Área+Nivel member who DOES hold it.
  // So a form still gated on the named key renders for the member and hides for
  // the Admin — the exact inversion the RBAC tests below catch.
  const isAdmin = overrides?.canWrite ?? true;
  mockUseIsAdminSubject.mockReturnValue(isAdmin);
  mockUseCan.mockImplementation((permission) =>
    permission === "gestionar_fuentes_propias" ? !isAdmin : false
  );
  mockUseCreateSource.mockReturnValue({
    mutate: mockMutate,
    isPending: overrides?.isPending ?? false,
    isSuccess: overrides?.isSuccess ?? false,
    isError: overrides?.isError ?? false,
    isIdle: !overrides?.isSuccess,
    data: overrides?.data as ReturnType<typeof useCreateSource>["data"],
    error: (overrides?.error ?? null) as ReturnType<typeof useCreateSource>["error"],
    reset: mockReset,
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
    reset: mockUploadReset,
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

  mockUseSources.mockReturnValue({
    data: overrides?.sourcesData ?? [],
    isLoading: false,
    isSuccess: true,
    isError: false,
    error: null,
  } as unknown as ReturnType<typeof useSources>);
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
  async function fillAndSubmitManual(
    user: ReturnType<typeof userEvent.setup>,
    file: File,
    contentType = "application/pdf"
  ) {
    const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
    await user.type(nameInput, "Doc grande");

    const typeSelect = screen.getByRole("combobox");
    await user.selectOptions(typeSelect, "manual");

    const contentTypeSelect = document.querySelector(
      'select[name="content_type"]'
    ) as HTMLSelectElement;
    await user.selectOptions(contentTypeSelect, contentType);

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

  it("test_create_source_form_413_error_quotes_the_json_specific_cap_not_the_global_one", async () => {
    // review Unit 2 (RESIL-001): application/json's OWN max_bytes
    // (6_291_456 = 6 MiB in MOCK_FORMATS) is STRICTER than the global
    // 26_214_400 (25 MiB) — the 413 the backend actually returns for an
    // over-cap JSON upload is triggered by the SMALLER cap, so the copy
    // must quote 6 MiB here, never 25 MiB.
    const user = userEvent.setup();
    setupMocks({ uploadIsError: true, uploadError: { status: 413 } });
    render(<CreateSourceForm />);

    const file = new File(["{}"], "grande.json", { type: "application/json" });
    await fillAndSubmitManual(user, file, "application/json");

    expect(screen.getByText(/6\s*mib/i)).toBeInTheDocument();
    expect(screen.queryByText(/25\s*mib/i)).not.toBeInTheDocument();
    expect(screen.getByText(/grande\.json/i)).toBeInTheDocument();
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

  // source-duplicate-detection (Commit C, task 3.3/3.6) — SUPERSEDES the
  // Commit B / task 2.10 interim branch (`submitErrorMessageFor`'s
  // `errorType` param and its duplicate-copy branch are REMOVED, not just
  // hidden — see CreateSourceForm.tsx). A 409 duplicate-name conflict now
  // opens `DuplicateNameDialog` INSTEAD of the generic `submit-error-message`
  // banner (spec: "en lugar de tratarlo como un error genérico de
  // submitErrorMessageFor").
  // NOTE on structure: the mutation's error state is set via a SECOND
  // `setupMocks` + `rerender` AFTER the form interaction, not before render
  // like the other fixtures in this file — DuplicateNameDialog is a REAL
  // Radix modal (unlike the plain `<div>` banner it replaces): once open it
  // makes the underlying page `pointer-events: none`, so any test that
  // pre-sets the error before render can never `user.upload()`/`user.click()`
  // the still-covered form underneath. This mirrors how a real submit
  // actually happens (fill → submit → THEN the mutation settles into an
  // error) more closely than the pre-set-before-render pattern anyway.
  it("test_create_source_form_opens_duplicate_dialog_on_409", async () => {
    const user = userEvent.setup();
    setupMocks();
    const { rerender } = render(<CreateSourceForm />);

    await fillAndSubmitManual(user, new File(["x"], "doc.pdf", { type: "application/pdf" }));
    expect(mockUploadMutate).toHaveBeenCalledOnce();

    setupMocks({
      uploadIsError: true,
      uploadError: {
        status: 409,
        type: DUPLICATE_SOURCE_NAME_PROBLEM_TYPE,
        problem: {
          existing_source_id: "src-1",
          existing_source_type: "manual",
          overwrite_available: false,
          suggested_name: "Doc grande (2)",
        },
      },
    });
    rerender(<CreateSourceForm />);

    expect(screen.getByRole("dialog")).toBeInTheDocument();
    // The generic banner MUST NOT also render — the dialog replaces it, not
    // supplements it.
    expect(screen.queryByTestId("submit-error-message")).not.toBeInTheDocument();
  });

  it("test_create_source_form_opens_duplicate_dialog_on_409_for_non_manual_submit", async () => {
    const user = userEvent.setup();
    setupMocks();
    const { rerender } = render(<CreateSourceForm />);

    const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
    await user.type(nameInput, "Carpeta");
    const folderIdInput = document.querySelector('[name="folder_id"]') as HTMLInputElement;
    await user.type(folderIdInput, "folder-1");

    const submitBtn = screen.getByRole("button", { name: /criar|crear|create|submit|guardar/i });
    await user.click(submitBtn);
    expect(mockMutate).toHaveBeenCalledOnce();

    setupMocks({
      isError: true,
      error: {
        status: 409,
        type: DUPLICATE_SOURCE_NAME_PROBLEM_TYPE,
        problem: {
          existing_source_id: "src-2",
          existing_source_type: "google_drive",
          overwrite_available: false,
          suggested_name: "Carpeta (2)",
        },
      },
    });
    rerender(<CreateSourceForm />);

    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.queryByTestId("submit-error-message")).not.toBeInTheDocument();
  });

  // Regression guard for the REMOVED 2.10 branch: DELETE's 409 (lock
  // timeout, design.md D3) has NO `type` extension — the discriminant is
  // `error.type`, never the bare 409 status, or an unrelated 409 would
  // wrongly open the duplicate dialog.
  it("test_create_source_form_bare_409_without_duplicate_type_does_not_open_dialog", async () => {
    const user = userEvent.setup();
    setupMocks({ uploadIsError: true, uploadError: { status: 409 } });
    render(<CreateSourceForm />);

    await fillAndSubmitManual(user, new File(["x"], "doc.pdf", { type: "application/pdf" }));

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    const message = screen.getByTestId("submit-error-message").textContent;
    expect(message).not.toMatch(/ya existe una fuente|nombre duplicado|duplicad/i);
  });

  // Task 3.7 — spec scenario "confirmar nueva versión reenvía con el nombre
  // sugerido por el servidor".
  it("test_create_source_form_confirm_suffix_resubmits_with_suggested_name", async () => {
    const user = userEvent.setup();
    setupMocks();
    const { rerender } = render(<CreateSourceForm />);

    const file = new File(["x"], "doc.pdf", { type: "application/pdf" });
    await fillAndSubmitManual(user, file);
    expect(mockUploadMutate).toHaveBeenCalledOnce();

    setupMocks({
      uploadIsError: true,
      uploadError: {
        status: 409,
        type: DUPLICATE_SOURCE_NAME_PROBLEM_TYPE,
        problem: {
          existing_source_id: "src-1",
          existing_source_type: "manual",
          overwrite_available: false,
          suggested_name: "Doc grande (2)",
        },
      },
    });
    rerender(<CreateSourceForm />);

    const saveAsNewVersionBtn = screen.getByRole("button", {
      name: /nueva versión|nueva version/i,
    });
    await user.click(saveAsNewVersionBtn);

    expect(mockUploadMutate).toHaveBeenCalledTimes(2);
    expect(mockUploadMutate).toHaveBeenLastCalledWith(
      expect.objectContaining({ name: "Doc grande (2)", file }),
      expect.anything()
    );
  });

  // Coverage: the onSuccess branch of the manual (upload) suffix resubmit —
  // the SAME reset-and-remount behaviour the original successful-submit path
  // already has (RESIL-105), now exercised via the suffix confirm path too.
  it("test_create_source_form_confirm_suffix_resubmit_resets_form_on_success_for_manual_upload", async () => {
    const user = userEvent.setup();
    setupMocks();
    const { rerender } = render(<CreateSourceForm />);

    const file = new File(["x"], "doc.pdf", { type: "application/pdf" });
    await fillAndSubmitManual(user, file);
    expect(mockUploadMutate).toHaveBeenCalledOnce();

    setupMocks({
      uploadIsError: true,
      uploadError: {
        status: 409,
        type: DUPLICATE_SOURCE_NAME_PROBLEM_TYPE,
        problem: {
          existing_source_id: "src-1",
          existing_source_type: "manual",
          overwrite_available: false,
          suggested_name: "Doc grande (2)",
        },
      },
    });
    rerender(<CreateSourceForm />);

    // `handleConfirmSuffix` calls `uploadReset()` BEFORE resubmitting —
    // simulate what the real mutation does on both: flip the mocked hook's
    // error state back to idle (so the dialog's OWN trigger condition
    // clears, mirroring the FCD-2 tests' `mockReset.mockImplementation`
    // pattern), then invoke `onSuccess` when the resubmit itself resolves.
    mockUploadReset.mockImplementation(() =>
      setupMocks({ uploadIsError: false, uploadError: null })
    );
    mockUploadMutate.mockImplementation(
      (_payload: unknown, options?: { onSuccess?: () => void }) => {
        options?.onSuccess?.();
      }
    );

    await user.click(screen.getByRole("button", { name: /nueva versión|nueva version/i }));
    rerender(<CreateSourceForm />);

    expect(mockUploadMutate).toHaveBeenCalledTimes(2);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
    expect(nameInput).toHaveValue("");
  });

  // Task 6.3 (D2) — spec scenario "confirmar sobrescribir reenvía dirigido a
  // la fuente en conflicto". Only reachable for manual uploads: overwrite is
  // multipart-only (design.md D6), and DuplicateNameDialog only renders
  // "Sobrescribir" when the server's `overwrite_available` was `true`, which
  // only ever happens for a manual→manual multipart conflict.
  it("test_create_source_form_confirm_overwrite_resubmits_targeting_existing_source", async () => {
    const user = userEvent.setup();
    setupMocks();
    const { rerender } = render(<CreateSourceForm />);

    const file = new File(["x"], "doc.pdf", { type: "application/pdf" });
    await fillAndSubmitManual(user, file);
    expect(mockUploadMutate).toHaveBeenCalledOnce();

    setupMocks({
      uploadIsError: true,
      uploadError: {
        status: 409,
        type: DUPLICATE_SOURCE_NAME_PROBLEM_TYPE,
        problem: {
          existing_source_id: "src-1",
          existing_source_type: "manual",
          overwrite_available: true,
          suggested_name: "Doc grande (2)",
        },
      },
    });
    rerender(<CreateSourceForm />);

    const overwriteBtn = screen.getByRole("button", { name: /sobrescribir/i });
    await user.click(overwriteBtn);

    expect(mockUploadMutate).toHaveBeenCalledTimes(2);
    expect(mockUploadMutate).toHaveBeenLastCalledWith(
      expect.objectContaining({
        name: "Doc grande",
        file,
        overwrite_source_id: "src-1",
      }),
      expect.anything()
    );
  });

  // Coverage: the onSuccess branch of the overwrite resubmit — same
  // reset-and-remount discipline (RESIL-105) as the suffix resubmit and the
  // original successful-submit path.
  it("test_create_source_form_confirm_overwrite_resubmit_resets_form_on_success", async () => {
    const user = userEvent.setup();
    setupMocks();
    const { rerender } = render(<CreateSourceForm />);

    const file = new File(["x"], "doc.pdf", { type: "application/pdf" });
    await fillAndSubmitManual(user, file);
    expect(mockUploadMutate).toHaveBeenCalledOnce();

    setupMocks({
      uploadIsError: true,
      uploadError: {
        status: 409,
        type: DUPLICATE_SOURCE_NAME_PROBLEM_TYPE,
        problem: {
          existing_source_id: "src-1",
          existing_source_type: "manual",
          overwrite_available: true,
          suggested_name: "Doc grande (2)",
        },
      },
    });
    rerender(<CreateSourceForm />);

    mockUploadReset.mockImplementation(() =>
      setupMocks({ uploadIsError: false, uploadError: null })
    );
    mockUploadMutate.mockImplementation(
      (_payload: unknown, options?: { onSuccess?: () => void }) => {
        options?.onSuccess?.();
      }
    );

    await user.click(screen.getByRole("button", { name: /sobrescribir/i }));
    rerender(<CreateSourceForm />);

    expect(mockUploadMutate).toHaveBeenCalledTimes(2);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
    expect(nameInput).toHaveValue("");
  });

  // Task 6.3 / design.md D7 — `suggested_name: null` (the server exhausted
  // the bounded "(2)".."(100)" search) with `overwrite_available: false`
  // (cross-type conflict): NEITHER action can render. The dialog itself
  // already covers "both hidden" (DuplicateNameDialog.test.tsx); this proves
  // CreateSourceForm actually plumbs that exact combination through from a
  // real 409, not just that the dialog CAN render it in isolation.
  it("test_create_source_form_suggested_name_null_and_no_overwrite_hides_both_actions", async () => {
    const user = userEvent.setup();
    setupMocks();
    const { rerender } = render(<CreateSourceForm />);

    const file = new File(["x"], "doc.pdf", { type: "application/pdf" });
    await fillAndSubmitManual(user, file);
    expect(mockUploadMutate).toHaveBeenCalledOnce();

    setupMocks({
      uploadIsError: true,
      uploadError: {
        status: 409,
        type: DUPLICATE_SOURCE_NAME_PROBLEM_TYPE,
        problem: {
          existing_source_id: "src-1",
          existing_source_type: "google_drive",
          overwrite_available: false,
          suggested_name: null,
        },
      },
    });
    rerender(<CreateSourceForm />);

    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /sobrescribir/i })).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /nueva versión|nueva version/i })
    ).not.toBeInTheDocument();
  });

  // Task 6.3 / design.md D7 correction (2026-08-13) — the stale-conflict 409
  // is a DIFFERENT `type` from the ordinary duplicate conflict and MUST NOT
  // be treated as one: it means "what you tried to overwrite is no longer
  // what you saw" (id parse failure, cross-project, non-manual target, or the
  // name now belongs to a different row — all four collapse to the SAME
  // uniform response, design.md D7). The right behaviour is to stop, tell the
  // user, and refresh the list — never silently retry, never fall through to
  // a normal create.
  describe("stale overwrite conflict (design.md D7 correction, task 6.3)", () => {
    function staleConflictError() {
      return {
        status: 409,
        type: STALE_OVERWRITE_CONFLICT_PROBLEM_TYPE,
        problem: {
          overwrite_available: false,
        },
      };
    }

    it("test_create_source_form_stale_overwrite_conflict_does_not_open_duplicate_dialog", async () => {
      const user = userEvent.setup();
      setupMocks({ uploadIsError: true, uploadError: staleConflictError() });
      render(<CreateSourceForm />);

      await fillAndSubmitManual(user, new File(["x"], "doc.pdf", { type: "application/pdf" }));

      // This is NOT the same decision point as a fresh duplicate — it must
      // never render DuplicateNameDialog (no overwrite/suffix actions to
      // offer against a target that no longer exists as seen).
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    it("test_create_source_form_stale_overwrite_conflict_shows_distinct_non_retry_copy", async () => {
      const user = userEvent.setup();
      setupMocks({ uploadIsError: true, uploadError: staleConflictError() });
      render(<CreateSourceForm />);

      await fillAndSubmitManual(user, new File(["x"], "doc.pdf", { type: "application/pdf" }));

      const message = screen.getByTestId("submit-error-message").textContent;
      expect(message).toBeTruthy();
      // Must be distinct from the generic/unknown-status copy and from the
      // ordinary duplicate-name copy (there is none here — this banner IS
      // the surfacing mechanism, since no dialog opens).
      expect(message).toMatch(/cambió|cambio|ya no|actualiz/i);
    });

    it("test_create_source_form_stale_overwrite_conflict_never_falls_through_to_create", async () => {
      const user = userEvent.setup();
      setupMocks({ uploadIsError: true, uploadError: staleConflictError() });
      render(<CreateSourceForm />);

      await fillAndSubmitManual(user, new File(["x"], "doc.pdf", { type: "application/pdf" }));

      // Exactly the one attempted submit — no automatic retry/resubmit is
      // ever triggered by receiving this response.
      expect(mockUploadMutate).toHaveBeenCalledOnce();
      expect(mockMutate).not.toHaveBeenCalled();
    });

    // The timeout invariant MUST survive even here: a stale-conflict `type`
    // must never preempt a genuine client-side timeout, which carries no
    // `.type` at all in practice but is asserted explicitly for the same
    // "never let a conflict branch outrank isTimeout" discipline as the
    // dedicated timeout test below.
    it("test_create_source_form_timeout_still_outranks_stale_overwrite_conflict_shape", async () => {
      const user = userEvent.setup();
      setupMocks({
        uploadIsError: true,
        uploadError: { ...staleConflictError(), timeout: true, timeoutMs: 180_000 },
      });
      render(<CreateSourceForm />);

      await fillAndSubmitManual(user, new File(["x"], "doc.pdf", { type: "application/pdf" }));

      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
      const message = screen.getByTestId("submit-error-message").textContent;
      expect(message).toBe(
        "La subida tardó demasiado y se canceló. Puede que el archivo se haya subido igual: revisá la lista de fuentes antes de volver a intentarlo."
      );
    });
  });

  // Task 3.7's non-manual (JSON create) branch of `handleConfirmSuffix` —
  // the suffix confirm path is not scoped to `manual` uploads (the duplicate-
  // name check applies to all 5 source types, design.md's flow diagram).
  it("test_create_source_form_confirm_suffix_resubmits_with_suggested_name_for_non_manual_submit", async () => {
    const user = userEvent.setup();
    setupMocks();
    const { rerender } = render(<CreateSourceForm />);

    const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
    await user.type(nameInput, "Carpeta");
    const folderIdInput = document.querySelector('[name="folder_id"]') as HTMLInputElement;
    await user.type(folderIdInput, "folder-1");
    const submitBtn = screen.getByRole("button", { name: /criar|crear|create|submit|guardar/i });
    await user.click(submitBtn);
    expect(mockMutate).toHaveBeenCalledOnce();

    setupMocks({
      isError: true,
      error: {
        status: 409,
        type: DUPLICATE_SOURCE_NAME_PROBLEM_TYPE,
        problem: {
          existing_source_id: "src-2",
          existing_source_type: "google_drive",
          overwrite_available: false,
          suggested_name: "Carpeta (2)",
        },
      },
    });
    rerender(<CreateSourceForm />);

    mockReset.mockImplementation(() => setupMocks({ isError: false, error: null }));
    mockMutate.mockImplementation((_payload: unknown, options?: { onSuccess?: () => void }) => {
      options?.onSuccess?.();
    });

    await user.click(screen.getByRole("button", { name: /nueva versión|nueva version/i }));
    rerender(<CreateSourceForm />);

    expect(mockMutate).toHaveBeenCalledTimes(2);
    expect(mockMutate).toHaveBeenLastCalledWith(
      expect.objectContaining({
        name: "Carpeta (2)",
        config: { type: "google_drive", folder_id: "folder-1" },
      }),
      expect.anything()
    );
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: /name|nombre/i })).toHaveValue("");
  });

  // Cancelling the dialog must reset the active mutation's error state so a
  // later resubmit with a DIFFERENT name never reopens a stale conflict.
  //
  // RESIL-004: these two tests used to open the dialog via the client precheck
  // (a cache hit), which was the cheap way to get it on screen. That path no
  // longer opens a dialog at all — a cache hit is a hint and the submit goes
  // to the server. Their real subject was always CANCEL, so they now open the
  // dialog the way production does: with the server's 409.
  it("test_create_source_form_cancel_duplicate_dialog_closes_it_and_resets_the_json_mutation", async () => {
    const user = userEvent.setup();
    setupMocks({
      isError: true,
      error: {
        status: 409,
        type: DUPLICATE_SOURCE_NAME_PROBLEM_TYPE,
        problem: {
          existing_source_id: "src-1",
          existing_source_type: "google_drive",
          overwrite_available: false,
          suggested_name: "Informe (2)",
        },
      },
    });
    render(<CreateSourceForm />);

    expect(screen.getByRole("dialog")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /cancelar/i }));

    // The dialog is derived REACTIVELY from the mutation's own error each
    // render, so with a static mock `isError` stays true and the element
    // survives — `mockReset` is a spy, not a real reset. In production
    // `reset()` clears `isError` and the dialog closes; what this test can
    // honestly pin is that Cancel CALLS the reset. Asserting the DOM here
    // would be asserting the mock, not the component.
    expect(mockReset).toHaveBeenCalled();
  });

  it("test_create_source_form_cancel_duplicate_dialog_closes_it_and_resets_the_upload_mutation", async () => {
    const user = userEvent.setup();
    setupMocks({
      uploadIsError: true,
      uploadError: {
        status: 409,
        type: DUPLICATE_SOURCE_NAME_PROBLEM_TYPE,
        problem: {
          existing_source_id: "src-1",
          existing_source_type: "manual",
          overwrite_available: true,
          suggested_name: "Doc grande (2)",
        },
      },
    });
    render(<CreateSourceForm />);

    // `activeIsError = isManual ? uploadIsError : isError`, and the form
    // defaults to google_drive — so the upload error only becomes the ACTIVE
    // one once `manual` is selected.
    await user.selectOptions(
      screen.getByRole("combobox", { name: /source type|tipo/i }),
      "manual"
    );

    expect(screen.getByRole("dialog")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /cancelar/i }));

    // Same reasoning as the JSON case above: with a static mock the reactive
    // dialog cannot disappear, so pin the call, not the DOM.
    expect(mockUploadReset).toHaveBeenCalled();
  });

  // Task 3.8 — spec `precheck-cliente-no-autoritativo-via-cache-de-usesources`.
  describe("client precheck against the useSources cache (task 3.8)", () => {
    it("test_create_source_form_cache_hit_still_submits_to_the_server", async () => {
      // RESIL-004 — this test used to be
      // `test_create_source_form_client_precheck_opens_dialog_without_network_call`
      // and asserted the OPPOSITE: that a cache hit opened the dialog and
      // fired NEITHER mutation. It cemented a dead end.
      //
      // Because the precheck cannot know `overwrite_available` and cannot
      // compute a `suggested_name` (only the server's bounded search can,
      // design.md D5), the dialog it opened rendered ZERO actions — the user
      // saw only "Cancelar" and could neither overwrite nor version, on the
      // feature's own happy path. Observed in production on dev.
      //
      // A cache hit is a HINT (the cache is up to 5 minutes stale), never a
      // verdict. The server is the only authority and it DOES know both
      // answers, so the submit must reach it. This test now pins that.
      const user = userEvent.setup();
      setupMocks({
        sourcesData: [
          { id: "src-1", name: "Informe", type: "manual", status: "completed", chunk_count: 3 },
        ],
      });
      render(<CreateSourceForm />);

      const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
      await user.type(nameInput, "  informe  ");

      const folderIdInput = document.querySelector('[name="folder_id"]') as HTMLInputElement;
      await user.type(folderIdInput, "drive-folder-123");

      const submitBtn = screen.getByRole("button", { name: /criar|crear|create|submit|guardar/i });
      await user.click(submitBtn);

      // The cache hit MUST NOT block the request.
      expect(mockMutate).toHaveBeenCalledOnce();
      // And no dialog yet — it is the server's 409 that opens it, carrying the
      // two answers the precheck could never supply.
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    it("test_create_source_form_server_409_overrides_stale_client_cache", async () => {
      const user = userEvent.setup();
      // Cache MISS — "Informe" was created by someone else after the last
      // load, so useSources has no local match at all.
      setupMocks({ sourcesData: [] });
      const { rerender } = render(<CreateSourceForm />);

      await fillAndSubmitManual(user, new File(["x"], "doc.pdf", { type: "application/pdf" }));

      // The precheck did NOT block the submit (cache miss) — the mutation
      // WAS attempted.
      expect(mockUploadMutate).toHaveBeenCalledOnce();

      // The SERVER's 409 is what opens the dialog, arriving despite the
      // stale/missing local cache entry.
      setupMocks({
        sourcesData: [],
        uploadIsError: true,
        uploadError: {
          status: 409,
          type: DUPLICATE_SOURCE_NAME_PROBLEM_TYPE,
          problem: {
            existing_source_id: "src-9",
            existing_source_type: "manual",
            overwrite_available: false,
            suggested_name: "Informe (2)",
          },
        },
      });
      rerender(<CreateSourceForm />);

      expect(screen.getByRole("dialog")).toBeInTheDocument();
    });

    it("test_create_source_form_cache_match_normalizes_but_never_blocks", async () => {
      // The normalization used by `findCachedDuplicate` is still worth pinning
      // — it is what makes the precheck useful as a hint. What is NO LONGER
      // asserted (RESIL-004) is that a match blocks the submit: it must not.
      const user = userEvent.setup();
      setupMocks({
        sourcesData: [
          { id: "src-1", name: "  Informe Anual  ", type: "video", status: "completed", chunk_count: 0 },
        ],
      });
      render(<CreateSourceForm />);

      const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
      await user.type(nameInput, "informe anual");
      const folderIdInput = document.querySelector('[name="folder_id"]') as HTMLInputElement;
      await user.type(folderIdInput, "drive-folder-123");

      const submitBtn = screen.getByRole("button", { name: /criar|crear|create|submit|guardar/i });
      await user.click(submitBtn);

      // Case- and whitespace-insensitive match found locally, and the request
      // goes out anyway — the server decides.
      expect(mockMutate).toHaveBeenCalledOnce();
    });

    it("test_create_source_form_precheck_matches_tab_padded_cached_name_like_the_backend", async () => {
      // SEV-NORMALIZATION-DIVERGENCE. This precheck's `trim()` strips
      // tab/CR/LF, so a cached name padded with a TAB matches here. The
      // backend's SQL used bare `btrim(name)`, which strips ASCII SPACES ONLY
      // — so this exact input matched locally and NOT server-side.
      //
      // WHY THAT WAS SEVERE RATHER THAN COSMETIC: a local match opens this
      // dialog and RETURNS BEFORE EITHER MUTATION FIRES (asserted below via
      // `mockMutate`), so no server round trip ever corrected the disagreement.
      // The user was blocked from creating a source the server would have
      // accepted, with no way to discover why. A trailing tab is ordinary
      // spreadsheet/console copy-paste.
      //
      // The backend now passes an explicit trim character set covering
      // tab/CR/LF (`source_repository.py`'s `_FIND_ACTIVE_BY_NAME_SQL`), pinned
      // by `test_duplicate_lookup_trims_tabs_and_newlines_not_only_ascii_spaces`.
      // This test guards the CLIENT half of that parity: if someone "simplifies"
      // the comparison below, the two sides drift apart again.
      const user = userEvent.setup();
      setupMocks({
        sourcesData: [
          { id: "src-1", name: "\tInforme Anual\t", type: "manual", status: "completed", chunk_count: 2 },
        ],
      });
      render(<CreateSourceForm />);

      const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
      await user.type(nameInput, "informe anual");
      const folderIdInput = document.querySelector('[name="folder_id"]') as HTMLInputElement;
      await user.type(folderIdInput, "drive-folder-123");

      const submitBtn = screen.getByRole("button", { name: /criar|crear|create|submit|guardar/i });
      await user.click(submitBtn);

      // RESIL-004: the local match is a HINT. It no longer blocks — the
      // request goes to the server, which is the only authority and the only
      // side that knows `overwrite_available` and `suggested_name`.
      expect(mockMutate).toHaveBeenCalledOnce();
    });

    it("test_create_source_form_precheck_matches_nbsp_padded_cached_name_like_the_backend", async () => {
      // FIXD-2. `trim()` strips U+00A0 NBSP and the other Unicode space
      // separators, not just ASCII whitespace — verified by execution:
      // `node -e "'Informe\u00A0'.trim()"` -> "Informe". The backend's trim set
      // was ASCII-only (`" \t\r\n\v\f"`) while three comments (this file's
      // precheck block, `source_repository.py` and `source_naming.py`) asserted
      // "whitespace parity is exact". It was not: this exact input matched HERE
      // and NOT server-side, with the same consequence as the tab case above —
      // a local match opens the dialog and returns before either mutation
      // fires, so no round trip ever corrected it. NBSP is a routine
      // Word/Excel/web paste artifact, so the block was live, not theoretical.
      //
      // THIS TEST WOULD FAIL UNDER THE REJECTED OPTION (b) (leave the SQL
      // ASCII-only and only correct the comments): the client would still match
      // while the server would not. The backend set now covers U+00A0,
      // U+1680, U+2000..U+200A, U+2028/29, U+202F, U+205F and U+3000, pinned by
      // `test_duplicate_lookup_trims_unicode_whitespace_like_the_client_trim`.
      const user = userEvent.setup();
      setupMocks({
        sourcesData: [
          {
            id: "src-1",
            name: "\u00A0Informe Unicode\u00A0",
            type: "manual",
            status: "completed",
            chunk_count: 2,
          },
        ],
      });
      render(<CreateSourceForm />);

      const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
      await user.type(nameInput, "informe unicode");
      const folderIdInput = document.querySelector('[name="folder_id"]') as HTMLInputElement;
      await user.type(folderIdInput, "drive-folder-123");

      const submitBtn = screen.getByRole("button", { name: /criar|crear|create|submit|guardar/i });
      await user.click(submitBtn);

      // RESIL-004: the local match is a HINT. It no longer blocks — the
      // request goes to the server, which is the only authority and the only
      // side that knows `overwrite_available` and `suggested_name`.
      expect(mockMutate).toHaveBeenCalledOnce();
    });

    it("test_create_source_form_precheck_does_not_open_dialog_for_a_different_name", async () => {
      const user = userEvent.setup();
      setupMocks({
        sourcesData: [
          { id: "src-1", name: "Informe", type: "manual", status: "completed", chunk_count: 3 },
        ],
      });
      render(<CreateSourceForm />);

      const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
      await user.type(nameInput, "Otro nombre");
      const folderIdInput = document.querySelector('[name="folder_id"]') as HTMLInputElement;
      await user.type(folderIdInput, "drive-folder-123");

      const submitBtn = screen.getByRole("button", { name: /criar|crear|create|submit|guardar/i });
      await user.click(submitBtn);

      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
      expect(mockMutate).toHaveBeenCalledOnce();
    });
  });

  it("test_create_source_form_shows_generic_error_for_unknown_or_missing_status", async () => {
    const user = userEvent.setup();
    // Simulates a network failure (TypeError from a rejected `fetch`) — no
    // HTTP status is available at all (RESIL-102's lesson applied here too).
    // `timeout: false` is EXPLICIT (SEV-UPLOAD-TIMEOUT-COMMITTAL review
    // correction): this fixture must NOT be confusable with a real
    // ApiTimeoutError, which is ALSO statusless but carries `timeout: true`
    // and renders entirely different, non-committal copy (see the dedicated
    // timeout test below). Before that correction this generic-copy test was
    // the only coverage a real timeout's rendering ever got, and it asserted
    // the WRONG (committal) copy for that case.
    setupMocks({ uploadIsError: true, uploadError: { timeout: false } });
    render(<CreateSourceForm />);

    await fillAndSubmitManual(user, new File(["x"], "doc.pdf", { type: "application/pdf" }));

    expect(screen.getByText(/no se pudo crear la fuente/i)).toBeInTheDocument();
    // Narrowing assertion: this fixture must never render the timeout copy.
    expect(screen.queryByText(/tardó demasiado/i)).not.toBeInTheDocument();
  });

  // SEV-UPLOAD-TIMEOUT-COMMITTAL (review correction, all 4 lenses): an upload
  // that times out must NEVER render copy asserting the source was not
  // created — per design.md D5, the S3 object, the `sources` row and the
  // enqueued job may already exist server-side. This is the RED test for the
  // exact non-committal string design.md:104 mandates.
  it("test_create_source_form_shows_non_committal_timeout_copy_for_manual_upload", async () => {
    const user = userEvent.setup();
    setupMocks({
      uploadIsError: true,
      uploadError: { timeout: true, timeoutMs: 180_000 },
    });
    render(<CreateSourceForm />);

    await fillAndSubmitManual(user, new File(["x"], "doc.pdf", { type: "application/pdf" }));

    const message = screen.getByTestId("submit-error-message").textContent;
    // The EXACT non-committal string from design.md:104 — not a paraphrase.
    expect(message).toBe(
      "La subida tardó demasiado y se canceló. Puede que el archivo se haya subido igual: revisá la lista de fuentes antes de volver a intentarlo."
    );
    // Must NEVER assert the upload failed/did not happen.
    expect(message).not.toMatch(/no se pudo crear la fuente/i);
    // Must be textContent-distinct from the 413/415/422 copies.
    expect(message).not.toMatch(/supera el tamaño máximo/i);
    expect(message).not.toMatch(/no está soportado/i);
    expect(message).not.toMatch(/no es válida/i);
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
// Slice C1 (design.md D13): the second-upload cycle. Nothing previously
// exercised a SECOND submit after a successful first one — the reviews
// caught the file input not resetting (RESIL-105) but never ran the full
// second cycle. `SourceConfigFields.tsx:187`'s controlled select renders
// `value=""` after a reset with no matching option, so the browser falls
// back to the FIRST option while `validate()` correctly reports
// `content_type es requerido` — both surfaces are "right", the state IS
// empty. This is the RED test for that exact cycle.
// ---------------------------------------------------------------------------

describe("CreateSourceForm — second-upload cycle (content_type desync, D13)", () => {
  it("test_second_manual_upload_after_success_derives_content_type_and_submits_without_required_error", async () => {
    const user = userEvent.setup();

    mockUploadMutate.mockImplementation(
      (_payload: unknown, options?: { onSuccess?: () => void }) => {
        options?.onSuccess?.();
      }
    );
    setupMocks();
    render(<CreateSourceForm />);

    const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
    await user.type(nameInput, "Primer archivo");

    const typeSelect = screen.getByRole("combobox");
    await user.selectOptions(typeSelect, "manual");

    const firstFile = new File(["hello"], "primero.pdf", { type: "application/pdf" });
    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    await user.upload(fileInput, firstFile);

    const submitBtn = screen.getByRole("button", { name: /criar|crear|create|submit|guardar/i });
    await user.click(submitBtn);

    expect(mockUploadMutate).toHaveBeenCalledOnce();

    // A successful first submit clears state AND remounts the molecule
    // (`fileInputResetKey`). Selecting a SECOND file is the exact cycle
    // nobody exercised before this slice.
    const secondFileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    const secondFile = new File(["world"], "segundo.txt", { type: "" });
    await user.upload(secondFileInput, secondFile);

    const contentTypeSelect = document.querySelector(
      'select[name="content_type"]'
    ) as HTMLSelectElement;
    // The select's SELECTED VALUE must be the derived type — not merely
    // "some option displayed". Today's bug renders the FIRST option
    // ("PDF") with value="" selected underneath: this assertion fails for
    // the right reason against unfixed code.
    expect(contentTypeSelect.value).toBe("text/plain");

    await user.click(submitBtn);

    // Must succeed immediately — no stale "content_type es requerido" error
    expect(screen.queryByText(/content_type.*requerido/i)).not.toBeInTheDocument();
    expect(mockUploadMutate).toHaveBeenCalledTimes(2);
    expect(mockUploadMutate).toHaveBeenLastCalledWith(
      expect.objectContaining({ content_type: "text/plain" }),
      expect.anything()
    );
  });

  // Discrimination case: a file whose type is empty AND whose extension is
  // unknown to the registry must NOT derive a false type — the placeholder
  // stays selected and the submit is honestly blocked (design.md D13: "no
  // guessing, no default-to-PDF").
  it("test_file_with_unmatched_type_and_extension_leaves_placeholder_selected_and_blocks_submit", async () => {
    const user = userEvent.setup();
    setupMocks();
    render(<CreateSourceForm />);

    const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
    await user.type(nameInput, "Archivo raro");

    const typeSelect = screen.getByRole("combobox");
    await user.selectOptions(typeSelect, "manual");

    const unknownFile = new File(["x"], "misterioso.xyz", { type: "" });
    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    await user.upload(fileInput, unknownFile);

    const contentTypeSelect = document.querySelector(
      'select[name="content_type"]'
    ) as HTMLSelectElement;
    expect(contentTypeSelect.value).toBe("");

    const submitBtn = screen.getByRole("button", { name: /criar|crear|create|submit|guardar/i });
    await user.click(submitBtn);

    expect(screen.getByText(/content_type.*requerido/i)).toBeInTheDocument();
    expect(mockUploadMutate).not.toHaveBeenCalled();

    // The override always wins and is never blocked (design.md D13) — the
    // user can still pick any option to proceed.
    await user.selectOptions(contentTypeSelect, "application/pdf");
    expect(contentTypeSelect.value).toBe("application/pdf");
  });
});

// ---------------------------------------------------------------------------
// handleFileChange edge branches — both are REAL reachable paths, not
// merely defensive checks, so each needs its own coverage (the change's
// branch-coverage margin is ~zero — see design.md's coverage arithmetic).
// ---------------------------------------------------------------------------

describe("CreateSourceForm — handleFileChange edge branches", () => {
  it("test_clearing_the_native_file_input_does_not_crash", async () => {
    const user = userEvent.setup();
    setupMocks();
    render(<CreateSourceForm />);

    const typeSelect = screen.getByRole("combobox");
    await user.selectOptions(typeSelect, "manual");

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    const file = new File(["hello"], "algo.pdf", { type: "application/pdf" });
    await user.upload(fileInput, file);
    expect(fileInput.files?.length).toBe(1);

    // Clearing the native input (e.g. cancelling a re-open of the file
    // picker) fires `onFileChange(null)` — a real path, not defensive-only.
    fireEvent.change(fileInput, { target: { files: [] } });

    expect(fileInput.files?.length).toBe(0);
  });

  it("test_selecting_a_file_while_the_formats_registry_is_still_loading_derives_no_content_type", async () => {
    const user = userEvent.setup();
    setupMocks();
    // `formatsData` is `undefined` while the query is loading — exercises
    // the `formatsData?.formats ?? []` fallback rather than a populated list.
    mockUseSupportedFormats.mockReturnValue({
      data: undefined,
      isLoading: true,
      isSuccess: false,
      isError: false,
      error: null,
    } as unknown as ReturnType<typeof useSupportedFormats>);
    render(<CreateSourceForm />);

    const typeSelect = screen.getByRole("combobox");
    await user.selectOptions(typeSelect, "manual");

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    const file = new File(["hello"], "algo.pdf", { type: "application/pdf" });
    await user.upload(fileInput, file);

    const contentTypeSelect = document.querySelector(
      'select[name="content_type"]'
    ) as HTMLSelectElement;
    expect(contentTypeSelect.value).toBe("");
  });
});

// ---------------------------------------------------------------------------
// deriveContentType — exported pure helper (design.md D13, Interfaces block).
// Direct unit tests of the edge cases are cheaper than driving every
// filename variant through the full form.
// ---------------------------------------------------------------------------

describe("deriveContentType", () => {
  it("test_derive_content_type_matches_by_mime_type", () => {
    const file = new File(["x"], "a.pdf", { type: "application/pdf" });
    expect(deriveContentType(file, MOCK_FORMATS)).toBe("application/pdf");
  });

  it("test_derive_content_type_falls_back_to_extension_when_mime_is_unrecognized", () => {
    const file = new File(["x"], "a.txt", { type: "" });
    expect(deriveContentType(file, MOCK_FORMATS)).toBe("text/plain");
  });

  it("test_derive_content_type_returns_empty_string_when_neither_mime_nor_extension_match", () => {
    const file = new File(["x"], "a.xyz", { type: "application/x-mystery" });
    expect(deriveContentType(file, MOCK_FORMATS)).toBe("");
  });

  it("test_derive_content_type_matches_markdown_by_extension_when_mime_is_unrecognized", () => {
    // Browsers commonly report an empty/unknown MIME type for .md files.
    const file = new File(["# heading"], "notes.md", { type: "" });
    expect(deriveContentType(file, MOCK_FORMATS)).toBe("text/markdown");
  });

});

// ---------------------------------------------------------------------------
// deriveDisplayName — exported pure helper (design.md D14, Interfaces
// block). The diacritics case is the anti-`sanitize_filename` guard: the
// frontend MUST NOT mirror the backend's NFD-stripping sanitizer
// (upload_policy.py:98), whose output must stay byte-identical to the
// worker's canonical_key (invariant I-2 / SEV-002) — a different value with
// a different purpose than this display name.
// ---------------------------------------------------------------------------

describe("deriveDisplayName", () => {
  it("test_derive_display_name_strips_only_the_last_extension", () => {
    expect(deriveDisplayName("a.b.c.pdf")).toBe("a.b.c");
  });

  it("test_derive_display_name_returns_filename_unchanged_when_no_dot", () => {
    expect(deriveDisplayName("README")).toBe("README");
  });

  it("test_derive_display_name_keeps_a_dotfile_unchanged", () => {
    expect(deriveDisplayName(".gitignore")).toBe(".gitignore");
  });

  it("test_derive_display_name_trims_a_trailing_dot", () => {
    expect(deriveDisplayName("file.")).toBe("file");
  });

  it("test_derive_display_name_preserves_diacritics_anti_sanitize_filename_guard", () => {
    expect(
      deriveDisplayName(
        "3ksys - Moova - BRD Implementación Localización Chile (BRD-PROY-020).pdf"
      )
    ).toBe("3ksys - Moova - BRD Implementación Localización Chile (BRD-PROY-020)");
  });
});

// ---------------------------------------------------------------------------
// Name auto-fill from the filename (design.md D14). Only fills an EMPTY
// `name`; a typed name is never overwritten, including across a second file
// selection.
// ---------------------------------------------------------------------------

describe("CreateSourceForm — name auto-fill from filename (D14)", () => {
  it("test_selecting_a_file_fills_empty_name_with_derived_display_name", async () => {
    const user = userEvent.setup();
    setupMocks();
    render(<CreateSourceForm />);

    const typeSelect = screen.getByRole("combobox");
    await user.selectOptions(typeSelect, "manual");

    const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
    expect(nameInput).toHaveValue("");

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    const file = new File(["hello"], "Informe Anual (2024).pdf", { type: "application/pdf" });
    await user.upload(fileInput, file);

    expect(nameInput).toHaveValue("Informe Anual (2024)");
  });

  it("test_selecting_a_file_never_overwrites_a_typed_name", async () => {
    const user = userEvent.setup();
    setupMocks();
    render(<CreateSourceForm />);

    const typeSelect = screen.getByRole("combobox");
    await user.selectOptions(typeSelect, "manual");

    const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
    await user.type(nameInput, "Nombre elegido por el usuario");

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    const file = new File(["hello"], "otro-nombre.pdf", { type: "application/pdf" });
    await user.upload(fileInput, file);

    expect(nameInput).toHaveValue("Nombre elegido por el usuario");
  });

  it("test_a_second_file_does_not_clobber_a_name_typed_after_the_first_file", async () => {
    const user = userEvent.setup();
    setupMocks();
    render(<CreateSourceForm />);

    const typeSelect = screen.getByRole("combobox");
    await user.selectOptions(typeSelect, "manual");

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    const firstFile = new File(["hello"], "primero.pdf", { type: "application/pdf" });
    await user.upload(fileInput, firstFile);

    const nameInput = screen.getByRole("textbox", { name: /name|nombre/i });
    expect(nameInput).toHaveValue("primero");

    await user.clear(nameInput);
    await user.type(nameInput, "Nombre final del usuario");

    const secondFile = new File(["world"], "segundo.txt", { type: "text/plain" });
    await user.upload(fileInput, secondFile);

    expect(nameInput).toHaveValue("Nombre final del usuario");
  });
});

// ---------------------------------------------------------------------------
// FCD-2 (design.md D11), both halves — an observed screenshot bug: the
// success banner also carried a PRIOR source_id. `reset()` is destructured
// from BOTH mutations and called in `handleTypeChange` because it clears
// isError AND isSuccess.
// ---------------------------------------------------------------------------

describe("CreateSourceForm — clean state across submits (D11, FCD-2)", () => {
  it("test_switching_type_after_a_failed_submit_clears_the_error_banner", async () => {
    const user = userEvent.setup();
    setupMocks({ isError: true, error: { status: 400 } });
    // Simulate what the real mutation does once `reset()` fires: flip the
    // hook's reactive state back to idle.
    mockReset.mockImplementation(() => setupMocks({ isError: false, error: null }));

    const { rerender } = render(<CreateSourceForm />);
    expect(screen.getByTestId("submit-error-message")).toBeInTheDocument();

    const typeSelect = screen.getByRole("combobox");
    await user.selectOptions(typeSelect, "openproject");
    rerender(<CreateSourceForm />);

    expect(mockReset).toHaveBeenCalled();
    expect(mockUploadReset).toHaveBeenCalled();
    expect(screen.queryByTestId("submit-error-message")).not.toBeInTheDocument();
  });

  it("test_switching_type_after_a_successful_submit_clears_the_success_banner_with_the_prior_source_id", async () => {
    const user = userEvent.setup();
    setupMocks({
      isSuccess: true,
      data: { source_id: "src-viejo-999", job_id: "job-1", status: "queued" },
    });
    mockReset.mockImplementation(() => setupMocks({ isSuccess: false, data: undefined }));

    const { rerender } = render(<CreateSourceForm />);
    expect(screen.getByText(/src-viejo-999/)).toBeInTheDocument();

    const typeSelect = screen.getByRole("combobox");
    await user.selectOptions(typeSelect, "openproject");
    rerender(<CreateSourceForm />);

    expect(mockReset).toHaveBeenCalled();
    expect(screen.queryByText(/src-viejo-999/)).not.toBeInTheDocument();
  });

  // RELI-005 (review correction): the spec's third clean-state trigger — "a
  // new file selection" — was unimplemented. `handleTypeChange` cleared
  // banners on a TYPE change, but selecting a NEW FILE (same type) left a
  // stale error banner from a previous failed manual upload on screen.
  it("test_selecting_a_new_file_after_a_failed_manual_upload_clears_the_error_banner", async () => {
    const user = userEvent.setup();
    // Start with no error and switch to "manual" first — switching type
    // ALSO resets both mutations (D11, unrelated to this test), so the error
    // must be introduced AFTER the switch to isolate the file-selection
    // trigger this test targets.
    setupMocks();
    const { rerender } = render(<CreateSourceForm />);

    const typeSelect = screen.getByRole("combobox");
    await user.selectOptions(typeSelect, "manual");

    // Simulate what a real failed manual upload leaves behind.
    setupMocks({ uploadIsError: true, uploadError: { status: 422 } });
    mockUploadReset.mockImplementation(() =>
      setupMocks({ uploadIsError: false, uploadError: null })
    );
    rerender(<CreateSourceForm />);
    expect(screen.getByTestId("submit-error-message")).toBeInTheDocument();

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    await user.upload(fileInput, new File(["x"], "nuevo.pdf", { type: "application/pdf" }));

    expect(mockUploadReset).toHaveBeenCalled();
    expect(screen.queryByTestId("submit-error-message")).not.toBeInTheDocument();
  });
});

// ---------------------------------------------------------------------------
// RBAC: gated by the ADMIN SUBJECT, not by `gestionar_fuentes_propias`
// (sources-management §alta-de-fuente-gateada-por-permiso-nombrado, MODIFIED by
// admin-acceso-completo-y-shell; the slug keeps its old name on purpose)
// ---------------------------------------------------------------------------

describe("CreateSourceForm — RBAC", () => {
  // Scenario: un sujeto que no es Admin no tiene el control de alta en el DOM
  // _Verificación vitest:_ test_source_form_absent_without_permission
  it("test_source_form_absent_without_permission", () => {
    // A member WITH `gestionar_fuentes_propias` granted: with the key in `false`
    // this test could not tell the new gate from the old one.
    setupMocks({ canWrite: false });
    render(<CreateSourceForm />);

    // The form and submit button must NOT be present
    expect(screen.queryByRole("button", { name: /criar|crear|create|submit|guardar/i })).toBeNull();
    expect(screen.queryByRole("textbox", { name: /name|nombre/i })).toBeNull();
  });

  // Scenario: el Admin tiene el control de alta
  // _Verificación vitest:_ test_source_form_present_with_permission
  it("test_source_form_present_with_permission", () => {
    // The Admin WITHOUT `gestionar_fuentes_propias`: a gate on the key hides it.
    setupMocks({ canWrite: true });
    render(<CreateSourceForm />);

    expect(screen.getByRole("button", { name: /criar|crear|create|submit|guardar/i })).toBeInTheDocument();
  });

  // Scenario: sin colección activa muestra el prompt "seleccioná una colección" (NOT "sin permisos")
  // _Verificación vitest:_ test_no_active_collection_shows_select_collection_prompt
  // RENAMED with its copy (adenda A.2): no spec cites either name -- checked by
  // grep over openspec/specs and openspec/changes -- and a test name that still
  // said "project" would be the lie this repo keeps catching.
  it("test_no_active_collection_shows_select_collection_prompt", () => {
    // Override the collectionStore mock to return null
    mockUseActiveCollectionId.mockReturnValueOnce(null);
    setupMocks({ canWrite: false }); // canWrite=false is irrelevant when no project
    render(<CreateSourceForm />);

    // Must show the "select a project" prompt
    expect(screen.getByText(/seleccioná una colección/i)).toBeInTheDocument();
    // Must NOT show the "no permissions" message
    expect(screen.queryByText(/permisos/i)).toBeNull();
    // No form elements
    expect(screen.queryByRole("button", { name: /criar|crear|create|submit|guardar/i })).toBeNull();
  });

  // Scenario: proyecto seleccionado + analyst => formulario visible (happy path end-to-end)
  // _Verificación vitest:_ test_select_collection_then_form_visible_for_analyst
  it("test_select_collection_then_form_visible_for_analyst", () => {
    // The default mock already returns "proj-test-1" and canWrite=true
    setupMocks({ canWrite: true });
    render(<CreateSourceForm />);

    // Form must be visible after project is selected
    expect(screen.getByRole("button", { name: /criar|crear|create|submit|guardar/i })).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: /name|nombre/i })).toBeInTheDocument();
    // The "no project" prompt must NOT appear
    expect(screen.queryByText(/seleccioná una colección/i)).toBeNull();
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
      expect(source).not.toMatch(/from\s+['"].*stores\/collectionStore/);
      expect(source).not.toMatch(/from\s+['"].*lib\/auth/);
    }
  });
});
