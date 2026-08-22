/**
 * text-field.test.tsx — Strict TDD (RED first). Fase 5 (WU-5).
 *
 * `components/ui/text-field.tsx` is a NEW primitive (no Radix counterpart) built from
 * Figma's text-field structure (`1873:18829`): label, content, optional trailing icon,
 * optional supporting text. Landed with adoption DEFERRED (design.md Decision 2).
 *
 * Fase 4 (WU-5) adopted `TextField` in `ChatComposer.tsx` (D5) — it left the deferred list
 * below. `ChatPanel`, `CreateSourceForm`, `SourceConfigFields`, `DocumentsSidebar` and
 * `DocSearchInput` remain hand-rolled; the last two are deleted in Fase 8 (WU-8/D1), which
 * trims them from the list in the same unit as the deletion.
 *
 * Spec requirement: textfield-primitive-lands-adoption-deferred (MODIFIED)
 */

import { readFileSync } from "fs";
import { resolve } from "path";
import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { createRef } from "react";
import { TextField } from "@/components/ui/text-field";
import { stripComments } from "@/tests/unit/helpers/stripComments";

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

  // Scenario: la opcion oculta el label visualmente sin perder el nombre accesible
  // _Verificacion vitest:_ test_text_field_hides_label_visually_while_preserving_accessible_name
  it("test_text_field_hides_label_visually_while_preserving_accessible_name", () => {
    render(<TextField label="Pregunta" labelHidden />);

    const input = screen.getByRole("textbox", { name: /pregunta/i });
    expect(input).toBeInTheDocument();

    const label = screen.getByText("Pregunta");
    expect(label.tagName).toBe("LABEL");
    expect(label.className).toMatch(/sr-only/);
  });

  it("test_text_field_label_stays_visible_by_default_when_labelHidden_is_omitted", () => {
    render(<TextField label="Nombre" />);

    const label = screen.getByText("Nombre");
    expect(label.className).not.toMatch(/sr-only/);
  });
});

// ---------------------------------------------------------------------------
// Scenario: los call sites artesanales restantes quedan intactos
// _Verificacion vitest:_ test_text_field_primitive_not_imported_by_remaining_legacy_inputs
// ---------------------------------------------------------------------------

/**
 * The remaining hand-rolled input call sites `TextField` MUST NOT be adopted by yet.
 *
 * The list shrinks in this batch for three independent reasons (design.md/spec.md,
 * requirement `textfield-primitive-lands-adoption-deferred`, MODIFIED): `ChatComposer.tsx`
 * left it in Fase 4 (WU-5) because it adopted `TextField` (D5); `DocumentsSidebar.tsx` and
 * `DocSearchInput.tsx` leave it here in Fase 8 (WU-8) because D1 deletes both files
 * outright — not because they migrated; and `ChatPanel.tsx` leaves because its entry was
 * VACUOUS from the start (RELI-003 review finding RELI-006) — that file renders no input
 * at all, its composer field has always lived in `ChatComposer.tsx`. Verified against
 * e973a9e: zero `<input`/`TextField` matches in ChatPanel.tsx before this batch either.
 *
 * 6 original entries − 1 migrated − 2 deleted − 1 vacuous = the 2 that remain:
 * `CreateSourceForm.tsx` and `SourceConfigFields.tsx`. The companion guard
 * `test_every_legacy_input_entry_actually_has_a_hand_rolled_input` keeps a vacuous entry
 * from creeping back in.
 *
 * Spec: textfield-primitive-lands-adoption-deferred (MODIFIED)
 */
const LEGACY_INPUT_FILES = [
  "components/organisms/CreateSourceForm.tsx",
  "components/molecules/SourceConfigFields.tsx",
];

/**
 * Text-level core of `checkHasHandRolledInput`, exposed so the comment-stripping
 * behaviour can be asserted directly against a literal string — mirroring
 * `token-ledger.test.ts`'s own `hasLiveConsumerInText`/`hasLiveConsumer` split.
 *
 * FIXVAL-002 (GREEN): the `<input` check runs against `stripComments(content)`, not the
 * raw text, so a file whose only mention of `<input` lives inside a comment (prose
 * documenting a hand-rolled field, not an actual one) is correctly treated as vacuous —
 * mirroring `token-ledger.test.ts`'s own RELI-003 rule that prose must never count as a
 * real consumer.
 */
function hasHandRolledInputInText(content: string): boolean {
  return /<input/.test(stripComments(content));
}

/**
 * checkHasHandRolledInput — the read-and-check step behind
 * `test_every_legacy_input_entry_actually_has_a_hand_rolled_input`. Extracted (FIXVAL-001)
 * so a synthetically-missing path can be exercised directly, without mutating the shared
 * `LEGACY_INPUT_FILES` list another test also iterates.
 *
 * FIXVAL-001 (GREEN): a path that does not exist on disk is reported as a stale entry —
 * the same clean-failure shape `test_text_field_primitive_not_imported_by_remaining_legacy_inputs`
 * already uses just above — rather than letting `readFileSync` throw an uncaught fs
 * exception out of the test body.
 */
function checkHasHandRolledInput(relPath: string): string | null {
  let content: string;
  try {
    content = readFileSync(resolve(ROOT, relPath), "utf-8");
  } catch {
    return `${relPath} (file not found — stale LEGACY_INPUT_FILES entry)`;
  }
  if (!hasHandRolledInputInText(content)) {
    return `${relPath} (renders no input — the entry asserts nothing)`;
  }
  return null;
}

describe("TextField adoption deferred", () => {
  it("test_text_field_primitive_not_imported_by_remaining_legacy_inputs", () => {
    const offenders: string[] = [];

    for (const relPath of LEGACY_INPUT_FILES) {
      // A listed file that no longer exists would be a stale LEGACY_INPUT_FILES entry —
      // this guard MUST report the gap as a clean assertion failure, not crash with an
      // uncaught fs exception pointing nowhere near the actual cause (Fase 0/WU-1 fix,
      // exercised for real by D1's deletions until this batch trimmed the list).
      let content: string;
      try {
        content = readFileSync(resolve(ROOT, relPath), "utf-8");
      } catch {
        offenders.push(`${relPath} (file not found — stale LEGACY_INPUT_FILES entry)`);
        continue;
      }
      if (/text-field|TextField/.test(content)) {
        offenders.push(relPath);
      }
    }

    expect(offenders).toEqual([]);
  });

  it("test_every_legacy_input_entry_actually_has_a_hand_rolled_input: an entry whose file renders no input asserts nothing, so the list cannot be read as an inventory of adoption debt (RELI-006)", () => {
    // This guard is INVERTED: it enforces NON-adoption. An entry for a file that has no
    // hand-rolled input can never fail for the reason its name declares, and it misleads
    // anyone reading the list as remaining migration work. `ChatPanel.tsx` was such an
    // entry from the moment the list was written — its input has always lived in
    // `ChatComposer.tsx`, which adopted `TextField` in Fase 4 (verified against e973a9e:
    // zero `<input`/`TextField` matches in ChatPanel.tsx before this batch too).
    const vacuous = LEGACY_INPUT_FILES.map(checkHasHandRolledInput).filter(
      (entry): entry is string => entry !== null
    );
    expect(vacuous).toEqual([]);
  });

  // FIXVAL-001: a synthetically-missing entry must report a clean failure message, not
  // an uncaught fs exception escaping the test body.
  it("test_missing_legacy_input_file_reports_a_clean_assertion_failure_not_an_uncaught_exception", () => {
    const syntheticMissingPath = "components/organisms/DoesNotExistForFixval001.tsx";

    expect(() => checkHasHandRolledInput(syntheticMissingPath)).not.toThrow();
    expect(checkHasHandRolledInput(syntheticMissingPath)).toBe(
      `${syntheticMissingPath} (file not found — stale LEGACY_INPUT_FILES entry)`
    );
  });

  // FIXVAL-002: a file whose only `<input` text lives inside a comment must be treated
  // as vacuous (no real hand-rolled input), not as a real adopter.
  it("test_hand_rolled_input_check_ignores_input_mentions_inside_comments", () => {
    const commentOnlyInput = [
      "// legacy note: this component used to render <input type=\"text\" /> by hand",
      "export function Foo() {",
      "  return null;",
      "}",
    ].join("\n");
    expect(hasHandRolledInputInText(commentOnlyInput)).toBe(false);

    // Positive control: a real <input outside any comment is still detected — the fix
    // strips comments only, it does not blind the check entirely.
    expect(hasHandRolledInputInText('return <input type="text" />;')).toBe(true);
  });
});
