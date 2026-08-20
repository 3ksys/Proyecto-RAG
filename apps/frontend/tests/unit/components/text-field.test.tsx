/**
 * text-field.test.tsx — Strict TDD (RED first). Fase 5 (WU-5).
 *
 * `components/ui/text-field.tsx` is a NEW primitive (no Radix counterpart) built from
 * Figma's text-field structure (`1873:18829`): label, content, optional trailing icon,
 * optional supporting text. Landed with adoption DEFERRED (design.md Decision 2) — the
 * six hand-rolled input call sites are NOT touched in this batch.
 *
 * Spec requirement: textfield-primitive-lands-adoption-deferred
 */

import { readFileSync } from "fs";
import { resolve } from "path";
import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { createRef } from "react";
import { TextField } from "@/components/ui/text-field";

const ROOT = resolve(__dirname, "..", "..", "..");

// Scenario: TextField renderiza label, contenido e icono trailing opcional
// _Verificacion vitest:_ test_text_field_primitive_renders_label_and_trailing_icon
describe("TextField", () => {
  it("test_text_field_primitive_renders_label_and_trailing_icon", () => {
    render(
      <TextField
        label="Nombre"
        trailingIcon={<span data-testid="trailing-icon">*</span>}
      />
    );

    const input = screen.getByLabelText("Nombre");
    expect(input).toBeInTheDocument();
    expect(input.tagName).toBe("INPUT");
    expect(screen.getByTestId("trailing-icon")).toBeInTheDocument();
  });

  it("renders without a trailing icon when none is provided", () => {
    render(<TextField label="Sin icono" />);

    expect(screen.getByLabelText("Sin icono")).toBeInTheDocument();
    expect(screen.queryByTestId("trailing-icon")).not.toBeInTheDocument();
  });

  it("test_text_field_associates_supporting_text_via_aria_describedby", () => {
    render(<TextField label="Correo" supportingText="Nunca lo compartimos" />);

    const input = screen.getByLabelText("Correo");
    const supportingTextEl = screen.getByText("Nunca lo compartimos");

    expect(supportingTextEl.id).toBeTruthy();
    expect(input).toHaveAttribute("aria-describedby", supportingTextEl.id);
  });

  it("does not set aria-describedby when no supporting text is provided", () => {
    render(<TextField label="Sin ayuda" />);

    expect(screen.getByLabelText("Sin ayuda")).not.toHaveAttribute(
      "aria-describedby"
    );
  });

  it("test_text_field_sets_aria_invalid_when_invalid", () => {
    render(<TextField label="Campo invalido" invalid />);

    expect(screen.getByLabelText("Campo invalido")).toHaveAttribute(
      "aria-invalid",
      "true"
    );
  });

  it("does not set aria-invalid when the field is valid", () => {
    render(<TextField label="Campo valido" />);

    expect(screen.getByLabelText("Campo valido")).not.toHaveAttribute(
      "aria-invalid"
    );
  });

  it("test_text_field_forwards_ref_to_input_element", () => {
    const ref = createRef<HTMLInputElement>();
    render(<TextField label="Con ref" ref={ref} />);

    expect(ref.current).toBeInstanceOf(HTMLInputElement);
    expect(ref.current).toBe(screen.getByLabelText("Con ref"));
  });
});

// ---------------------------------------------------------------------------
// Scenario: los inputs artesanales existentes quedan intactos (adopción diferida)
// _Verificacion vitest:_ test_text_field_primitive_not_imported_by_legacy_inputs
// ---------------------------------------------------------------------------

/** The six hand-rolled input call sites `TextField` MUST NOT be adopted by yet. */
const LEGACY_INPUT_FILES = [
  "components/organisms/ChatPanel.tsx",
  "components/organisms/ChatComposer.tsx",
  "components/organisms/CreateSourceForm.tsx",
  "components/molecules/SourceConfigFields.tsx",
  "components/organisms/DocumentsSidebar.tsx",
  "components/molecules/DocSearchInput.tsx",
];

describe("TextField adoption deferred", () => {
  it("test_text_field_primitive_not_imported_by_legacy_inputs", () => {
    const offenders: string[] = [];

    for (const relPath of LEGACY_INPUT_FILES) {
      const content = readFileSync(resolve(ROOT, relPath), "utf-8");
      if (/text-field|TextField/.test(content)) {
        offenders.push(relPath);
      }
    }

    expect(offenders).toEqual([]);
  });
});
