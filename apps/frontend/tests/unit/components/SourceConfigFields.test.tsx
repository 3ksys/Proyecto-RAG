/**
 * SourceConfigFields.test.tsx — Strict TDD (RED first).
 *
 * Tests: each source type renders ONLY its own fields, matching the backend discriminated union.
 * `manual` no longer renders free-text filename/content_type inputs (SEV-004,
 * design.md D11) — it renders a content_type <select> sourced from the
 * `formats` prop plus a native file input, and selecting a file calls
 * `onFileChange` with the File instance, NEVER `onChange` with a path string.
 * Spec requirement: source-config-fields-condicionales-por-tipo
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SourceConfigFields } from "@/components/molecules/SourceConfigFields";
import type { SupportedFormat } from "@/types/api";

const MOCK_FORMATS: SupportedFormat[] = [
  { content_type: "application/pdf", label: "PDF", extensions: [".pdf"], max_bytes: 26_214_400 },
  {
    content_type: "text/plain",
    label: "Texto plano",
    extensions: [".txt"],
    max_bytes: 26_214_400,
  },
];

// Helper: assert a label/placeholder/name is NOT in the document
function expectFieldAbsent(text: string) {
  expect(screen.queryByLabelText(text)).toBeNull();
  expect(screen.queryByPlaceholderText(text)).toBeNull();
  // Also check by test-id name pattern
  expect(document.querySelector(`[name="${text}"]`)).toBeNull();
}

// Scenario: tipo google_drive muestra solo folder_id
// _Verificación vitest:_ test_google_drive_fields_shows_only_folder_id
describe("SourceConfigFields", () => {
  it("test_google_drive_fields_shows_only_folder_id", () => {
    render(
      <SourceConfigFields sourceType="google_drive" onChange={vi.fn()} />
    );

    // folder_id must exist
    expect(document.querySelector('[name="folder_id"]')).toBeInTheDocument();

    // Others must NOT exist
    expect(document.querySelector('[name="project_identifier"]')).toBeNull();
    expect(document.querySelector('[name="api_url"]')).toBeNull();
    expect(document.querySelector('[name="meeting_id"]')).toBeNull();
    expect(document.querySelector('[name="video_url"]')).toBeNull();
    expect(document.querySelector('[name="filename"]')).toBeNull();
    expect(document.querySelector('[name="content_type"]')).toBeNull();
  });

  // Scenario: tipo openproject muestra project_identifier y api_url
  // _Verificación vitest:_ test_openproject_fields_shows_project_identifier_and_api_url
  it("test_openproject_fields_shows_project_identifier_and_api_url", () => {
    render(
      <SourceConfigFields sourceType="openproject" onChange={vi.fn()} />
    );

    expect(document.querySelector('[name="project_identifier"]')).toBeInTheDocument();
    expect(document.querySelector('[name="api_url"]')).toBeInTheDocument();

    expect(document.querySelector('[name="folder_id"]')).toBeNull();
    expect(document.querySelector('[name="meeting_id"]')).toBeNull();
    expect(document.querySelector('[name="video_url"]')).toBeNull();
    expect(document.querySelector('[name="filename"]')).toBeNull();
    expect(document.querySelector('[name="content_type"]')).toBeNull();
  });

  // Scenario: tipo transcript muestra solo meeting_id
  // _Verificación vitest:_ test_transcript_fields_shows_only_meeting_id
  it("test_transcript_fields_shows_only_meeting_id", () => {
    render(
      <SourceConfigFields sourceType="transcript" onChange={vi.fn()} />
    );

    expect(document.querySelector('[name="meeting_id"]')).toBeInTheDocument();

    expect(document.querySelector('[name="folder_id"]')).toBeNull();
    expect(document.querySelector('[name="project_identifier"]')).toBeNull();
    expect(document.querySelector('[name="api_url"]')).toBeNull();
    expect(document.querySelector('[name="video_url"]')).toBeNull();
    expect(document.querySelector('[name="filename"]')).toBeNull();
    expect(document.querySelector('[name="content_type"]')).toBeNull();
  });

  // Scenario: tipo video muestra solo video_url
  // _Verificación vitest:_ test_video_fields_shows_only_video_url
  it("test_video_fields_shows_only_video_url", () => {
    render(
      <SourceConfigFields sourceType="video" onChange={vi.fn()} />
    );

    expect(document.querySelector('[name="video_url"]')).toBeInTheDocument();

    expect(document.querySelector('[name="folder_id"]')).toBeNull();
    expect(document.querySelector('[name="project_identifier"]')).toBeNull();
    expect(document.querySelector('[name="api_url"]')).toBeNull();
    expect(document.querySelector('[name="meeting_id"]')).toBeNull();
    expect(document.querySelector('[name="filename"]')).toBeNull();
    expect(document.querySelector('[name="content_type"]')).toBeNull();
  });

  // Scenario: manual muestra un select de content_type y un input de archivo,
  // no campos de texto libre (SEV-004, design.md D11)
  // _Verificación vitest:_ test_manual_shows_content_type_select_and_file_input_not_text_fields
  it("test_manual_shows_content_type_select_and_file_input_not_text_fields", () => {
    render(
      <SourceConfigFields
        sourceType="manual"
        onChange={vi.fn()}
        formats={MOCK_FORMATS}
      />
    );

    // A content_type select must exist
    const contentTypeSelect = document.querySelector('select[name="content_type"]');
    expect(contentTypeSelect).toBeInTheDocument();

    // A native file input must exist
    const fileInput = document.querySelector('input[type="file"]');
    expect(fileInput).toBeInTheDocument();

    // NO free-text filename/content_type inputs
    expect(document.querySelector('input[name="filename"]')).toBeNull();
    expect(document.querySelector('input[name="content_type"]')).toBeNull();

    expect(document.querySelector('[name="folder_id"]')).toBeNull();
    expect(document.querySelector('[name="project_identifier"]')).toBeNull();
    expect(document.querySelector('[name="api_url"]')).toBeNull();
    expect(document.querySelector('[name="meeting_id"]')).toBeNull();
    expect(document.querySelector('[name="video_url"]')).toBeNull();
  });

  // Scenario: el select de content_type deriva sus opciones EXCLUSIVAMENTE de la
  // prop formats — nunca hardcodeadas (spec use-supported-formats-query)
  // _Verificación vitest:_ test_manual_content_type_options_come_from_formats_prop_only
  it("test_manual_content_type_options_come_from_formats_prop_only", () => {
    render(
      <SourceConfigFields
        sourceType="manual"
        onChange={vi.fn()}
        formats={MOCK_FORMATS}
      />
    );

    expect(screen.getByRole("option", { name: "PDF" })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "Texto plano" })).toBeInTheDocument();
    // The two formats provided, PLUS the always-present placeholder
    // (design.md D13) — no hardcoded extra MIME type.
    const contentTypeSelect = document.querySelector(
      'select[name="content_type"]'
    ) as HTMLSelectElement;
    expect(contentTypeSelect.options.length).toBe(MOCK_FORMATS.length + 1);
  });

  // Scenario: la opción vacía es SIEMPRE estructural, no condicional a un
  // registro vacío (design.md D13 — safety net so an empty state can never
  // render a lie again, even if the derivation logic changes later).
  // _Verificación vitest:_ test_placeholder_option_is_always_present_even_when_formats_are_available
  it("test_placeholder_option_is_always_present_even_when_formats_are_available", () => {
    render(
      <SourceConfigFields sourceType="manual" onChange={vi.fn()} formats={MOCK_FORMATS} />
    );

    const contentTypeSelect = document.querySelector(
      'select[name="content_type"]'
    ) as HTMLSelectElement;
    const placeholderOption = Array.from(contentTypeSelect.options).find(
      (opt) => opt.value === ""
    );
    expect(placeholderOption).toBeDefined();
    expect(placeholderOption?.textContent).toMatch(/seleccioná un tipo/i);
  });

  // RESIL-103 preserved: the empty-registry label must stay distinct even
  // though the placeholder option is now always rendered.
  // _Verificación vitest:_ test_placeholder_label_stays_the_empty_registry_message_when_formats_is_empty
  it("test_placeholder_label_stays_the_empty_registry_message_when_formats_is_empty", () => {
    render(<SourceConfigFields sourceType="manual" onChange={vi.fn()} formats={[]} />);

    const contentTypeSelect = document.querySelector(
      'select[name="content_type"]'
    ) as HTMLSelectElement;
    expect(contentTypeSelect.options.length).toBe(1);
    expect(contentTypeSelect.options[0]?.textContent).toBe("No hay formatos disponibles");
  });

  // Scenario: elegir un archivo llama a onFileChange con la instancia File,
  // nunca a onChange con un string de path del filesystem (SEV-004 proof)
  // _Verificación vitest:_ test_selecting_a_file_calls_onFileChange_never_onChange_with_path_string
  it("test_selecting_a_file_calls_onFileChange_never_onChange_with_path_string", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    const onFileChange = vi.fn();

    render(
      <SourceConfigFields
        sourceType="manual"
        onChange={onChange}
        onFileChange={onFileChange}
        formats={MOCK_FORMATS}
      />
    );

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    const file = new File(["hello"], "document.pdf", { type: "application/pdf" });
    await user.upload(fileInput, file);

    expect(onFileChange).toHaveBeenCalledWith(file);

    // onChange must NEVER receive a filesystem path string (e.g. "C:\\fakepath\\document.pdf")
    for (const call of onChange.mock.calls) {
      const arg = call[0] as Record<string, unknown>;
      for (const value of Object.values(arg)) {
        expect(String(value)).not.toMatch(/fakepath/i);
      }
    }
  });

  // Scenario: renderiza sin romperse cuando la prop formats está ausente (CF-4)
  // _Verificación vitest:_ test_manual_renders_without_breaking_when_formats_prop_omitted
  it("test_manual_renders_without_breaking_when_formats_prop_omitted", () => {
    expect(() =>
      render(<SourceConfigFields sourceType="manual" onChange={vi.fn()} />)
    ).not.toThrow();

    const contentTypeSelect = document.querySelector('select[name="content_type"]');
    expect(contentTypeSelect).toBeInTheDocument();
  });

  // RESIL-103: loading / failed / genuinely-empty registry states must NOT
  // all collapse to the same silent disabled-empty-select rendering.
  describe("SourceConfigFields — formats registry degraded states (RESIL-103)", () => {
    it("test_manual_shows_loading_copy_while_formats_are_loading", () => {
      render(
        <SourceConfigFields
          sourceType="manual"
          onChange={vi.fn()}
          formats={[]}
          formatsLoading
        />
      );
      expect(screen.getByText(/cargando/i)).toBeInTheDocument();
      const contentTypeSelect = document.querySelector(
        'select[name="content_type"]'
      ) as HTMLSelectElement;
      expect(contentTypeSelect).toBeDisabled();
    });

    it("test_manual_shows_error_copy_when_formats_fetch_failed", () => {
      render(
        <SourceConfigFields
          sourceType="manual"
          onChange={vi.fn()}
          formats={[]}
          formatsError
        />
      );
      expect(screen.getByText(/no se pudieron cargar|error/i)).toBeInTheDocument();
    });

    it("test_manual_shows_empty_registry_copy_distinct_from_loading_and_error", () => {
      render(
        <SourceConfigFields sourceType="manual" onChange={vi.fn()} formats={[]} />
      );
      // The genuinely-empty case keeps its existing distinct copy — and must
      // NOT also render the loading/error copy.
      expect(screen.getByText(/no hay formatos disponibles/i)).toBeInTheDocument();
      expect(screen.queryByText(/cargando/i)).not.toBeInTheDocument();
      expect(screen.queryByText(/no se pudieron cargar/i)).not.toBeInTheDocument();
    });

    it("test_manual_shows_no_degraded_copy_when_formats_are_ready", () => {
      render(
        <SourceConfigFields
          sourceType="manual"
          onChange={vi.fn()}
          formats={MOCK_FORMATS}
        />
      );
      expect(screen.queryByText(/cargando/i)).not.toBeInTheDocument();
      expect(screen.queryByText(/no se pudieron cargar/i)).not.toBeInTheDocument();
      expect(screen.queryByText(/no hay formatos disponibles/i)).not.toBeInTheDocument();
    });
  });

  // Scenario: los campos de los otros 4 tipos no cambian — onFileChange nunca interviene
  // _Verificación vitest:_ test_non_manual_types_never_call_onFileChange
  it("test_non_manual_types_never_call_onFileChange", async () => {
    const user = userEvent.setup();
    const onFileChange = vi.fn();

    render(
      <SourceConfigFields
        sourceType="google_drive"
        onChange={vi.fn()}
        onFileChange={onFileChange}
      />
    );

    const folderIdInput = document.querySelector('[name="folder_id"]') as HTMLInputElement;
    await user.type(folderIdInput, "drive-folder-123");

    expect(onFileChange).not.toHaveBeenCalled();
  });
});
