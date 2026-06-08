/**
 * SourceConfigFields.test.tsx — Strict TDD (RED first).
 *
 * Tests: each source type renders ONLY its own fields, matching the backend discriminated union.
 * Spec requirement: source-config-fields-condicionales-por-tipo
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { SourceConfigFields } from "@/components/molecules/SourceConfigFields";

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

  // Scenario: tipo manual muestra filename y content_type
  // _Verificación vitest:_ test_manual_fields_shows_filename_and_content_type
  it("test_manual_fields_shows_filename_and_content_type", () => {
    render(
      <SourceConfigFields sourceType="manual" onChange={vi.fn()} />
    );

    expect(document.querySelector('[name="filename"]')).toBeInTheDocument();
    expect(document.querySelector('[name="content_type"]')).toBeInTheDocument();

    expect(document.querySelector('[name="folder_id"]')).toBeNull();
    expect(document.querySelector('[name="project_identifier"]')).toBeNull();
    expect(document.querySelector('[name="api_url"]')).toBeNull();
    expect(document.querySelector('[name="meeting_id"]')).toBeNull();
    expect(document.querySelector('[name="video_url"]')).toBeNull();
  });
});
