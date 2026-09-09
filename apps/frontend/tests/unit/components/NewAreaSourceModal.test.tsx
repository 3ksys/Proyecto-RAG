/**
 * NewAreaSourceModal.test.tsx — Strict TDD (RED first). PR6-D, unidad D.1
 * ("la más grande, y es SOLO frontend").
 *
 * Figma `2448:20195` (600×448) — ADITIVO, no reemplaza `CreateSourceModal.tsx`
 * (los otros 4 conectores quedan intactos). Campos: `Área *` (select),
 * `Tipo de carpeta *` (select con los 3 valores de sensibilidad vía
 * `LevelLabel`), dropzone 536×124 ("Adjuntar archivo" / "Arrastrá tu archivo
 * acá o seleccioná desde tu computadora" / "Solo archivos .csv · Máximo 5 MB").
 * Submit "✓ Crear fuente".
 *
 * "Área + Tipo de carpeta" resuelve a EXACTAMENTE una colección (`GET
 * /areas/{area_id}`'s `folders[].id` === `collection_id`), de donde sale el
 * `collection_id` de `POST /collections/{collection_id}/sources/upload`
 * (`useUploadSource`). El backend NO cambia — este componente compone
 * `useAreas` + `useAreaDetail` + `useUploadSource`.
 *
 * Tests:
 *   test_new_area_source_modal_renders_area_and_folder_type_selects_and_dropzone
 *   test_new_area_source_modal_folder_type_select_disabled_until_area_chosen
 *   test_new_area_source_modal_submit_disabled_until_area_folder_and_file_are_set
 *   test_new_area_source_modal_rejects_a_non_csv_file
 *   test_new_area_source_modal_rejects_a_file_over_5mb
 *   test_new_area_source_modal_submits_with_the_folder_id_as_collection_id
 *   test_new_area_source_modal_shows_an_error_message_on_upload_failure
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { NewAreaSourceModal } from "@/components/organisms/NewAreaSourceModal";
import { useAreas } from "@/lib/api/useAreas";
import { useAreaDetail } from "@/lib/api/useAreaDetail";
import { useUploadSource } from "@/lib/api/useUploadSource";
import type { Area, AreaDetailResponse } from "@/types/api";

vi.mock("@/lib/api/useAreas");
vi.mock("@/lib/api/useAreaDetail");
vi.mock("@/lib/api/useUploadSource");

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

function buildCsvFile(name = "clientes.csv", sizeBytes = 1024): File {
  const content = new Uint8Array(sizeBytes);
  return new File([content], name, { type: "text/csv" });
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
});

function renderModal() {
  return render(<NewAreaSourceModal open onOpenChange={vi.fn()} />);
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
    expect(screen.getByText(/solo archivos \.csv/i)).toBeInTheDocument();
  });

  it("test_new_area_source_modal_folder_type_select_disabled_until_area_chosen", () => {
    renderModal();
    expect(screen.getByLabelText(/tipo de carpeta/i)).toBeDisabled();
  });

  it("test_new_area_source_modal_submit_disabled_until_area_folder_and_file_are_set", () => {
    renderModal();
    expect(screen.getByRole("button", { name: /crear fuente/i })).toBeDisabled();
  });

  it("test_new_area_source_modal_rejects_a_non_csv_file", async () => {
    // `applyAccept: false` — the input's own `accept=".csv"` would otherwise
    // make user-event silently DROP a non-.csv file before any change event
    // fires, which would make this test pass for the wrong reason (never
    // reaching this component's own validation at all).
    const user = userEvent.setup({ applyAccept: false });
    vi.mocked(useAreaDetail).mockReturnValue({
      data: AREA_DETAIL,
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAreaDetail>);
    renderModal();

    await user.selectOptions(screen.getByLabelText(/área/i), "a-tech");
    await user.selectOptions(screen.getByLabelText(/tipo de carpeta/i), "publico_interno");

    const fileInput = screen.getByTestId("new-area-source-modal-file-input");
    const badFile = new File(["x"], "clientes.txt", { type: "text/plain" });
    await user.upload(fileInput, badFile);

    expect(screen.getByRole("alert")).toHaveTextContent(/\.csv/i);
    expect(screen.getByRole("button", { name: /crear fuente/i })).toBeDisabled();
  });

  it("test_new_area_source_modal_rejects_a_file_over_5mb", async () => {
    const user = userEvent.setup();
    vi.mocked(useAreaDetail).mockReturnValue({
      data: AREA_DETAIL,
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAreaDetail>);
    renderModal();

    await user.selectOptions(screen.getByLabelText(/área/i), "a-tech");
    await user.selectOptions(screen.getByLabelText(/tipo de carpeta/i), "publico_interno");

    const fileInput = screen.getByTestId("new-area-source-modal-file-input");
    const bigFile = buildCsvFile("grande.csv", 5 * 1024 * 1024 + 1);
    await user.upload(fileInput, bigFile);

    expect(screen.getByRole("alert")).toHaveTextContent(/5 mb/i);
    expect(screen.getByRole("button", { name: /crear fuente/i })).toBeDisabled();
  });

  it("test_new_area_source_modal_submits_with_the_folder_id_as_collection_id", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    vi.mocked(useAreaDetail).mockReturnValue({
      data: AREA_DETAIL,
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAreaDetail>);
    render(<NewAreaSourceModal open onOpenChange={onOpenChange} />);

    await user.selectOptions(screen.getByLabelText(/área/i), "a-tech");
    await user.selectOptions(screen.getByLabelText(/tipo de carpeta/i), "restringido");

    const fileInput = screen.getByTestId("new-area-source-modal-file-input");
    await user.upload(fileInput, buildCsvFile("clientes.csv"));

    await user.click(screen.getByRole("button", { name: /crear fuente/i }));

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
    vi.mocked(useAreaDetail).mockReturnValue({
      data: AREA_DETAIL,
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAreaDetail>);
    renderModal();

    await user.selectOptions(screen.getByLabelText(/área/i), "a-tech");
    await user.selectOptions(screen.getByLabelText(/tipo de carpeta/i), "confidencial");

    const fileInput = screen.getByTestId("new-area-source-modal-file-input");
    await user.upload(fileInput, buildCsvFile());

    await user.click(screen.getByRole("button", { name: /crear fuente/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/no se pudo/i);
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
    vi.mocked(useAreaDetail).mockReturnValue({
      data: AREA_DETAIL,
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAreaDetail>);
    renderModal();

    await user.selectOptions(screen.getByLabelText(/área/i), "a-tech");
    await user.selectOptions(screen.getByLabelText(/tipo de carpeta/i), "confidencial");

    const fileInput = screen.getByTestId("new-area-source-modal-file-input");
    await user.upload(fileInput, buildCsvFile());

    await user.click(screen.getByRole("button", { name: /crear fuente/i }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/puede que el archivo se haya subido igual/i);
    expect(alert).not.toHaveTextContent(/intentá de nuevo\./i);
  });
});
