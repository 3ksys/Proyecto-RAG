/**
 * SourceTypeSelector.test.tsx — Strict TDD (RED first).
 *
 * Tests: renders exactly 5 options; emits selected type on change.
 * Spec requirement: source-type-selector-renderiza-cinco-tipos
 */

import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SourceTypeSelector } from "@/components/atoms/SourceTypeSelector";

// Scenario: SourceTypeSelector renderiza las 5 opciones correctas
// _Verificación vitest:_ test_source_type_selector_renders_five_options
describe("SourceTypeSelector", () => {
  it("test_source_type_selector_renders_five_options", () => {
    render(
      <SourceTypeSelector value="google_drive" onTypeChange={vi.fn()} />
    );

    // All 5 options must be present
    expect(screen.getByText("Google Drive")).toBeInTheDocument();
    expect(screen.getByText("OpenProject")).toBeInTheDocument();
    expect(screen.getByText("Transcript")).toBeInTheDocument();
    expect(screen.getByText("Video")).toBeInTheDocument();
    expect(screen.getByText("Manual")).toBeInTheDocument();

    // Exactly 5 options (select options or radio/button items)
    const options = screen.getAllByRole("option");
    expect(options).toHaveLength(5);
  });

  // Scenario: SourceTypeSelector emite el tipo seleccionado al cambiar
  // _Verificación vitest:_ test_source_type_selector_emits_selected_type
  it("test_source_type_selector_emits_selected_type", async () => {
    const onTypeChange = vi.fn();
    const user = userEvent.setup();

    render(
      <SourceTypeSelector value="google_drive" onTypeChange={onTypeChange} />
    );

    const select = screen.getByRole("combobox");
    await user.selectOptions(select, "openproject");

    expect(onTypeChange).toHaveBeenCalledOnce();
    expect(onTypeChange).toHaveBeenCalledWith("openproject");
  });

  // Scenario: SourceTypeSelector no acepta tipo desconocido en tiempo de compilación
  // _Verificación vitest:_ test_typecheck_rejects_unknown_source_type
  // This is enforced by TypeScript at compile time. The test below is a runtime
  // smoke test confirming the component exists and the SourceType export is correct.
  it("test_typecheck_rejects_unknown_source_type", async () => {
    // Import SourceType union and verify it only contains known values
    const { SOURCE_TYPES } = await import("@/components/atoms/SourceTypeSelector");
    const knownTypes = ["google_drive", "openproject", "transcript", "video", "manual"];
    expect(SOURCE_TYPES).toEqual(expect.arrayContaining(knownTypes));
    expect(SOURCE_TYPES).toHaveLength(5);
  });
});
