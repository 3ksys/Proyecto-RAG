/**
 * NewAreaSourceModal.test.tsx — Strict TDD (RED first). PR6-D, unidad D.1
 * ("la más grande, y es SOLO frontend"); formatos del backend desde
 * `alta-de-fuente-formatos-del-backend` (UAT-54777).
 *
 * Figma `2448:20195` (600×448) — ADITIVO, no reemplaza `CreateSourceModal.tsx`
 * (los otros 4 conectores quedan intactos). Campos: `Área *` (select),
 * `Tipo de carpeta *` (select con los 3 valores de sensibilidad vía
 * `LevelLabel`), dropzone 536×124 ("Adjuntar archivo" / "Arrastrá tu archivo
 * acá o seleccioná desde tu computadora" / texto de formatos DERIVADO de
 * `GET /collections/{collection_id}/sources/formats`). Submit "✓ Crear fuente".
 *
 * "Área + Tipo de carpeta" resuelve a EXACTAMENTE una colección (`GET
 * /areas/{area_id}`'s `folders[].id` === `collection_id`), de donde sale el
 * `collection_id` de `POST /collections/{collection_id}/sources/upload`
 * (`useUploadSource`) y el de `useSupportedFormats`. El backend NO cambia.
 *
 * `useSupportedFormats` se mockea como lo hace el backend real: sin
 * colección, la query está deshabilitada y no hay `data`; con colección,
 * llegan los formatos. Así "los formatos llegan cuando se elige la carpeta"
 * se ejercita de verdad, no se da por supuesto.
 *
 * Tests:
 *   test_new_area_source_modal_renders_area_and_folder_type_selects_and_dropzone
 *   test_new_area_source_modal_folder_type_select_disabled_until_area_chosen
 *   test_new_area_source_modal_submit_disabled_until_area_folder_and_file_are_set
 *   test_new_area_source_modal_submits_with_the_folder_id_as_collection_id
 *   test_new_area_source_modal_shows_an_error_message_on_upload_failure
 *   test_new_area_source_modal_shows_a_size_message_without_retry_on_413
 *   test_new_area_source_modal_shows_non_committal_copy_on_upload_timeout
 *   test_new_area_source_modal_uploads_pdf_docx_and_xlsx_with_their_own_content_type
 *   test_new_area_source_modal_uploads_an_xls_with_the_ms_excel_content_type
 *   test_new_area_source_modal_rejects_an_unregistered_extension_listing_the_accepted_ones
 *   test_new_area_source_modal_enforces_the_cap_of_the_matched_format
 *   test_new_area_source_modal_accepts_a_file_of_exactly_the_format_cap
 *   test_new_area_source_modal_derives_the_dropzone_copy_from_the_formats
 *   test_new_area_source_modal_revalidates_a_file_chosen_before_the_formats_arrived
 *   test_new_area_source_modal_keeps_submit_disabled_until_the_formats_load
 *   test_new_area_source_modal_keeps_submit_disabled_when_the_formats_fail
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NewAreaSourceModal } from "@/components/organisms/NewAreaSourceModal";
import { useAreas } from "@/lib/api/useAreas";
import { useAreaDetail } from "@/lib/api/useAreaDetail";
import { useUploadSource } from "@/lib/api/useUploadSource";
import { useSupportedFormats } from "@/lib/api/useSupportedFormats";
import type { Area, AreaDetailResponse, SupportedFormatsResponse } from "@/types/api";

vi.mock("@/lib/api/useAreas");
vi.mock("@/lib/api/useAreaDetail");
vi.mock("@/lib/api/useUploadSource");
vi.mock("@/lib/api/useSupportedFormats");

const MIB = 1024 * 1024;

const AREAS: Area[] = [
  { id: "a-tech", name: "Tecnología", levels: [], subareas: [], folders_linked_count: 0 },
  { id: "a-legal", name: "Legal", levels: [], subareas: [], folders_linked_count: 0 },
];

const AREA_DETAIL: AreaDetailResponse = {
  id: "a-tech",
  name: "Tecnología",
  subareas: [],
  folders: [
    { id: "col-p", sensitivity: "publico_interno", drive_link: null, linked: true },
    { id: "col-r", sensitivity: "restringido", drive_link: null, linked: true },
    { id: "col-c", sensitivity: "confidencial", drive_link: null, linked: false },
  ],
};

const DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
const XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
const XLS = "application/vnd.ms-excel";
const PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation";

/** Mirrors the real backend registry (`api/schemas/formats.py`) and caps (`settings.py`). */
const BACKEND_FORMATS: SupportedFormatsResponse = {
  max_bytes: 25 * MIB,
  formats: [
    { content_type: "application/pdf", label: "PDF Document", extensions: [".pdf"], max_bytes: 25 * MIB },
    { content_type: DOCX, label: "Word Document (DOCX)", extensions: [".docx"], max_bytes: 25 * MIB },
    { content_type: "text/plain", label: "Plain Text", extensions: [".txt"], max_bytes: 25 * MIB },
    { content_type: "text/markdown", label: "Markdown", extensions: [".md"], max_bytes: 25 * MIB },
    { content_type: "application/json", label: "JSON Document", extensions: [".json"], max_bytes: 6 * MIB },
    { content_type: XLSX, label: "Excel Spreadsheet (XLSX)", extensions: [".xlsx"], max_bytes: 12 * MIB },
    { content_type: "text/csv", label: "CSV Document", extensions: [".csv"], max_bytes: 6 * MIB },
    // ingesta-pptx: no format-specific cap, so the global one.
    { content_type: PPTX, label: "PowerPoint Presentation (PPTX)", extensions: [".pptx"], max_bytes: 25 * MIB },
    // ingesta-xls: `.xlt` shares the MIME; xls_max_upload_bytes = 12 MiB.
    { content_type: XLS, label: "Excel 97-2003 (XLS)", extensions: [".xls", ".xlt"], max_bytes: 12 * MIB },
  ],
};

type FormatsState = { data?: SupportedFormatsResponse; isLoading?: boolean; isError?: boolean };

/** The formats query only has data once a collection id is passed — like the real hook. */
function mockFormats(whenCollectionResolved: FormatsState) {
  vi.mocked(useSupportedFormats).mockImplementation(
    (collectionId) =>
      (collectionId
        ? { isLoading: false, isError: false, ...whenCollectionResolved }
        : { data: undefined, isLoading: false, isError: false }) as unknown as ReturnType<
        typeof useSupportedFormats
      >
  );
}

function buildFile(name: string, sizeBytes = 1024, type = ""): File {
  const file = new File(["x"], name, { type });
  // Size is overridden instead of allocated: a 20 MiB buffer per case only
  // slows the suite down and proves nothing extra about the comparison.
  Object.defineProperty(file, "size", { value: sizeBytes });
  return file;
}

function buildCsvFile(name = "clientes.csv", sizeBytes = 1024): File {
  return buildFile(name, sizeBytes, "text/csv");
}

let mutateAsync: ReturnType<typeof vi.fn>;

beforeEach(() => {
  vi.clearAllMocks();
  mutateAsync = vi.fn().mockResolvedValue({ source_id: "s1", job_id: "j1", status: "queued" });

  vi.mocked(useAreas).mockReturnValue({
    data: AREAS,
    isLoading: false,
    isError: false,
  } as unknown as ReturnType<typeof useAreas>);

  vi.mocked(useAreaDetail).mockReturnValue({
    data: undefined,
    isLoading: false,
    isError: false,
  } as unknown as ReturnType<typeof useAreaDetail>);

  vi.mocked(useUploadSource).mockReturnValue({
    mutateAsync,
    isPending: false,
  } as unknown as ReturnType<typeof useUploadSource>);

  mockFormats({ data: BACKEND_FORMATS });
});

function withAreaDetail() {
  vi.mocked(useAreaDetail).mockReturnValue({
    data: AREA_DETAIL,
    isLoading: false,
    isError: false,
  } as unknown as ReturnType<typeof useAreaDetail>);
}

function renderModal() {
  return render(<NewAreaSourceModal open onOpenChange={vi.fn()} />);
}

async function chooseFolder(user: ReturnType<typeof userEvent.setup>, sensitivity = "publico_interno") {
  await user.selectOptions(screen.getByLabelText(/área/i), "a-tech");
  await user.selectOptions(screen.getByLabelText(/tipo de carpeta/i), sensitivity);
}

function fileInput() {
  return screen.getByTestId("new-area-source-modal-file-input");
}

function submitButton() {
  return screen.getByRole("button", { name: /crear fuente/i });
}

describe("NewAreaSourceModal", () => {
  it("test_new_area_source_modal_renders_area_and_folder_type_selects_and_dropzone", () => {
    renderModal();

    expect(screen.getByLabelText(/área/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/tipo de carpeta/i)).toBeInTheDocument();
    expect(screen.getByText("Adjuntar archivo")).toBeInTheDocument();
    expect(
      screen.getByText(/arrastrá tu archivo acá o/i)
    ).toBeInTheDocument();
    // Before Área + Tipo de carpeta resolve there is no collection to ask, so
    // the hint says where the formats come from instead of guessing them.
    expect(screen.getByText(/para ver los formatos aceptados/i)).toBeInTheDocument();
    expect(screen.queryByText(/solo archivos \.csv/i)).not.toBeInTheDocument();
  });

  it("test_new_area_source_modal_folder_type_select_disabled_until_area_chosen", () => {
    renderModal();
    expect(screen.getByLabelText(/tipo de carpeta/i)).toBeDisabled();
  });

  it("test_new_area_source_modal_submit_disabled_until_area_folder_and_file_are_set", () => {
    renderModal();
    expect(submitButton()).toBeDisabled();
  });

  it("test_new_area_source_modal_submits_with_the_folder_id_as_collection_id", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    withAreaDetail();
    render(<NewAreaSourceModal open onOpenChange={onOpenChange} />);

    await chooseFolder(user, "restringido");
    // The formats are asked for the SAME collection the upload goes to.
    expect(vi.mocked(useSupportedFormats)).toHaveBeenLastCalledWith("col-r");

    await user.upload(fileInput(), buildCsvFile("clientes.csv"));
    await user.click(submitButton());

    await waitFor(() => expect(mutateAsync).toHaveBeenCalledTimes(1));
    expect(mutateAsync).toHaveBeenCalledWith(
      expect.objectContaining({
        collection_id: "col-r",
        name: "clientes.csv",
        content_type: "text/csv",
      })
    );
    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
  });

  it("test_new_area_source_modal_shows_an_error_message_on_upload_failure", async () => {
    const user = userEvent.setup();
    mutateAsync.mockRejectedValueOnce(new Error("boom"));
    withAreaDetail();
    renderModal();

    await chooseFolder(user, "confidencial");
    await user.upload(fileInput(), buildCsvFile());
    await user.click(submitButton());

    expect(await screen.findByRole("alert")).toHaveTextContent(/no se pudo/i);
  });

  // RELIABILITY-001 (review correction): the global cap applies to the WHOLE
  // multipart body server-side (sources.py: Content-Length pre-reject +
  // `assert_within_limit(len(buf), limit)`), so a file a few hundred bytes
  // under it passes the client check and still gets a 413. Retrying the same
  // file fails identically, so the copy names the size and never invites a
  // retry. No client-side overhead margin is invented: the server decides.
  it("test_new_area_source_modal_shows_a_size_message_without_retry_on_413", async () => {
    const user = userEvent.setup();
    mutateAsync.mockRejectedValueOnce(
      Object.assign(new Error("HTTP 413: Upload exceeds the configured size limit."), { status: 413 })
    );
    withAreaDetail();
    renderModal();

    await chooseFolder(user);
    await user.upload(fileInput(), buildFile("manual.pdf", 25 * MIB - 100));
    await user.click(submitButton());

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/supera el tamaño máximo que acepta el servidor/i);
    expect(alert).not.toHaveTextContent(/intentá de nuevo/i);
  });

  // RESI-001 (review correction) — SEV-UPLOAD-TIMEOUT-COMMITTAL reintroduced:
  // this modal is a NEW caller of useUploadSource and had regressed to a
  // generic catch that invites a retry over an UNKNOWN outcome. On a timeout
  // the file/source row/ingestion job MAY already exist server-side
  // (useUploadSource.ts:15-24), so the copy must be non-committal and
  // textContent-distinct from the confirmed-rejection copy above — never
  // "Intentá de nuevo" over an unknown result.
  it("test_new_area_source_modal_shows_non_committal_copy_on_upload_timeout", async () => {
    const user = userEvent.setup();
    mutateAsync.mockRejectedValueOnce({ timeout: true, timeoutMs: 180_000 });
    withAreaDetail();
    renderModal();

    await chooseFolder(user, "confidencial");
    await user.upload(fileInput(), buildCsvFile());
    await user.click(submitButton());

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/puede que el archivo se haya subido igual/i);
    expect(alert).not.toHaveTextContent(/intentá de nuevo\./i);
  });

  // -------------------------------------------------------------------------
  // alta-por-area-valida-contra-los-formatos-del-backend (UAT-54777)
  // -------------------------------------------------------------------------

  it("test_new_area_source_modal_uploads_pdf_docx_and_xlsx_with_their_own_content_type", async () => {
    withAreaDetail();
    const cases: Array<[File, string]> = [
      // The browser-reported `type` is deliberately empty or misleading: the
      // content_type MUST come from the matched registry entry, not from it.
      [buildFile("informe.pdf", 3 * MIB), "application/pdf"],
      [buildFile("Contrato.DOCX", 2 * MIB, "application/octet-stream"), DOCX],
      [buildFile("ventas.xlsx", 11 * MIB), XLSX],
    ];

    for (const [file, contentType] of cases) {
      const user = userEvent.setup();
      mutateAsync.mockClear();
      const { unmount } = renderModal();

      await chooseFolder(user);
      await user.upload(fileInput(), file);
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
      await user.click(submitButton());

      await waitFor(() => expect(mutateAsync).toHaveBeenCalledTimes(1));
      expect(mutateAsync).toHaveBeenCalledWith(
        expect.objectContaining({ collection_id: "col-p", name: file.name, content_type: contentType })
      );
      unmount();
    }
  });

  it("test_new_area_source_modal_uploads_an_xls_with_the_ms_excel_content_type", async () => {
    withAreaDetail();
    const user = userEvent.setup();
    renderModal();

    await chooseFolder(user);
    // The browser often reports `.xls` as the XLSX type or as nothing at all:
    // the content_type MUST come from the matched registry entry.
    await user.upload(fileInput(), buildFile("ventas.xls", 11 * MIB, XLSX));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    await user.click(submitButton());

    await waitFor(() => expect(mutateAsync).toHaveBeenCalledTimes(1));
    expect(mutateAsync).toHaveBeenCalledWith(
      expect.objectContaining({ collection_id: "col-p", name: "ventas.xls", content_type: XLS })
    );
    expect(mutateAsync).not.toHaveBeenCalledWith(expect.objectContaining({ content_type: XLSX }));
  });

  it("test_new_area_source_modal_rejects_an_unregistered_extension_listing_the_accepted_ones", async () => {
    withAreaDetail();
    for (const name of ["acta.doc", "video.mp4"]) {
      // `applyAccept: false` — the input's own `accept` would otherwise make
      // user-event silently DROP the file before any change event fires, and
      // the test would pass without ever reaching this component's validation.
      const user = userEvent.setup({ applyAccept: false });
      const { unmount } = renderModal();

      await chooseFolder(user);
      await user.upload(fileInput(), buildFile(name));

      const alert = screen.getByRole("alert");
      expect(alert).toHaveTextContent(/solo se aceptan archivos/i);
      for (const ext of [".pdf", ".docx", ".txt", ".md", ".json", ".xlsx", ".csv", ".pptx", ".xls", ".xlt"]) {
        // Not a bare substring: ".xls" is a prefix of ".xlsx" and would match it.
        expect(alert).toHaveTextContent(new RegExp(`\\${ext}(?![a-z])`));
      }
      expect(submitButton()).toBeDisabled();
      unmount();
    }
  });

  it("test_new_area_source_modal_enforces_the_cap_of_the_matched_format", async () => {
    withAreaDetail();
    const user = userEvent.setup();
    renderModal();
    await chooseFolder(user);

    // 12 MiB + 1 is under the 25 MiB global cap: only the XLSX cap rejects it.
    await user.upload(fileInput(), buildFile("ventas.xlsx", 12 * MIB + 1));
    expect(screen.getByRole("alert")).toHaveTextContent(/12 MiB/);
    expect(submitButton()).toBeDisabled();

    // Same size class, other format: a 20 MiB PDF is under its own (global) cap.
    await user.upload(fileInput(), buildFile("manual.pdf", 20 * MIB));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(submitButton()).toBeEnabled();
  });

  // RELIABILITY-002 (review correction): the cap is inclusive — the spec says
  // "menor o igual" and the backend's per-format check is a strict `>`
  // (sources.py `len(raw_bytes) > format_cap`). Without a file of EXACTLY the
  // cap, a `>=` comparison passes every other test in this file.
  it("test_new_area_source_modal_accepts_a_file_of_exactly_the_format_cap", async () => {
    withAreaDetail();
    const user = userEvent.setup();
    renderModal();
    await chooseFolder(user);

    // A format with its own cap (.xlsx, 12 MiB) and a format that only has the
    // global one (.pdf, 25 MiB): both are accepted at exactly their cap.
    for (const file of [buildFile("ventas.xlsx", 12 * MIB), buildFile("manual.pdf", 25 * MIB)]) {
      await user.upload(fileInput(), file);
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
      expect(submitButton()).toBeEnabled();
    }

    // One byte over is the first rejected size.
    await user.upload(fileInput(), buildFile("manual.pdf", 25 * MIB + 1));
    expect(screen.getByRole("alert")).toHaveTextContent(/25 MiB/);
    expect(submitButton()).toBeDisabled();
  });

  it("test_new_area_source_modal_derives_the_dropzone_copy_from_the_formats", async () => {
    withAreaDetail();
    const user = userEvent.setup();
    const { unmount } = renderModal();
    await chooseFolder(user);

    const hint = screen.getByTestId("new-area-source-modal-formats-hint");
    expect(hint).toHaveTextContent(".pdf, .docx, .txt, .md, .json, .xlsx, .csv, .pptx, .xls, .xlt");
    expect(hint).toHaveTextContent(/máximo 25 MiB/i);
    expect(hint).toHaveTextContent(".json: 6 MiB");
    expect(hint).toHaveTextContent(".xlsx: 12 MiB");
    expect(hint).toHaveTextContent(".csv: 6 MiB");
    expect(hint).toHaveTextContent(".xls: 12 MiB, .xlt: 12 MiB");
    expect(hint).not.toHaveTextContent(".pdf:");
    expect(hint).not.toHaveTextContent(".pptx:");
    expect(screen.queryByText(/solo archivos \.csv/i)).not.toBeInTheDocument();
    expect(fileInput()).toHaveAttribute("accept", ".pdf,.docx,.txt,.md,.json,.xlsx,.csv,.pptx,.xls,.xlt");
    unmount();

    // Triangulation: a different registry yields a different copy, so nothing
    // above can be satisfied by a hardcoded string.
    mockFormats({
      data: {
        max_bytes: 10 * MIB,
        formats: [
          { content_type: "application/pdf", label: "PDF Document", extensions: [".pdf"], max_bytes: 10 * MIB },
          { content_type: "text/markdown", label: "Markdown", extensions: [".md", ".markdown"], max_bytes: 10 * MIB },
        ],
      },
    });
    renderModal();
    await chooseFolder(user);

    const otherHint = screen.getByTestId("new-area-source-modal-formats-hint");
    expect(otherHint).toHaveTextContent(".pdf, .md, .markdown");
    expect(otherHint).toHaveTextContent(/máximo 10 MiB/i);
    expect(otherHint).not.toHaveTextContent(".csv");
    expect(otherHint).not.toHaveTextContent("(");
  });

  it("test_new_area_source_modal_revalidates_a_file_chosen_before_the_formats_arrived", async () => {
    withAreaDetail();
    const user = userEvent.setup({ applyAccept: false });
    const { unmount } = renderModal();

    // No collection yet: no formats, so nothing can be judged.
    await user.upload(fileInput(), buildFile("acta.doc"));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();

    await chooseFolder(user);
    expect(screen.getByRole("alert")).toHaveTextContent(/solo se aceptan archivos/i);
    expect(submitButton()).toBeDisabled();
    unmount();

    // And a valid file chosen early becomes submittable once they arrive.
    renderModal();
    await user.upload(fileInput(), buildFile("informe.pdf"));
    expect(submitButton()).toBeDisabled();
    await chooseFolder(user);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(submitButton()).toBeEnabled();
  });

  it("test_new_area_source_modal_keeps_submit_disabled_until_the_formats_load", async () => {
    withAreaDetail();
    mockFormats({ data: undefined, isLoading: true });
    const user = userEvent.setup();
    renderModal();

    await chooseFolder(user);
    await user.upload(fileInput(), buildCsvFile());

    expect(screen.getByText(/cargando formatos aceptados/i)).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(submitButton()).toBeDisabled();
  });

  it("test_new_area_source_modal_keeps_submit_disabled_when_the_formats_fail", async () => {
    withAreaDetail();
    mockFormats({ data: undefined, isError: true });
    const user = userEvent.setup();
    renderModal();

    await chooseFolder(user);
    await user.upload(fileInput(), buildCsvFile());

    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent(/no se pudieron obtener los formatos aceptados/i);
    // No silent fallback: nothing claims which extensions would be accepted.
    expect(screen.queryByTestId("new-area-source-modal-formats-hint")).not.toBeInTheDocument();
    expect(screen.queryByText(/\.pdf|solo archivos \.csv/i)).not.toBeInTheDocument();
    expect(submitButton()).toBeDisabled();
  });
});
