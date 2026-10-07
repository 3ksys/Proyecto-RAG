/**
 * MessageBubble-citations-before-markdown.test.tsx — Strict TDD (RED first).
 *
 * Change: `citas-antes-del-markdown`. Spec: chat-query
 * §render-answer-y-sources-como-citaciones ("Las citas se resuelven ANTES de
 * interpretar el markdown").
 *
 * THE DEFECT. `MessageBubble` ran react-markdown FIRST and only then looked for
 * citation markers in each rendered text node. A Drive filename such as
 * `Copia_de_Tekiio_-_Contrato_firmado_-_…pdf` holds `_…_` pairs that markdown
 * parses as emphasis: the marker was split between a text node and an `<em>`,
 * the underscores were consumed, and `CITATION_REGEX` never saw a whole marker.
 * The answer showed raw `[source:` text with italic fragments. Earlier tests used
 * names like `manual.pdf`, which have no emphasis pair — so every fixture here is
 * a real Drive-style name.
 */

import { describe, it, expect } from "vitest";
import { render } from "@testing-library/react";
import { MessageBubble } from "@/components/molecules/MessageBubble";
import type { QuerySource } from "@/types/api";

const CONTRATO = "Copia_de_Tekiio_-_Contrato_firmado_-_Propuesta_Comercial_Lopez_Hnos_1.pdf";
const SOLICITUD =
  "Copia_de_Tekiio_-_Solicitud_de_firma_-_Propuesta_Comercial_Grupo_Cordeiro-ecordeiro_grupocordeiro.com.ar.pdf";

const DRIVE_SOURCES: QuerySource[] = [
  { source_url: CONTRATO, chunk_index: 0 },
  { source_url: SOLICITUD, chunk_index: 3 },
];

function renderAnswer(answer: string, sources: QuerySource[] = DRIVE_SOURCES) {
  return render(<MessageBubble answer={answer} sources={sources} confidence={0.8} />);
}

/** The answer column (the markdown's container), excluding pill, badges and source cards. */
function answerColumn(container: HTMLElement): HTMLElement {
  const first = container.querySelector("p, ol, ul, h1, h2, h3, pre, table, blockquote");
  if (!first) throw new Error("no markdown rendered");
  return first.closest(".break-words") as HTMLElement;
}

describe("MessageBubble — citations are resolved before markdown (citas-antes-del-markdown)", () => {
  it.each([
    ["corchetes", (x: string) => `[source: ${x}]`],
    ["paréntesis", (x: string) => `(source: ${x})`],
  ])(
    "test_drive_filenames_with_underscore_pairs_become_chips_in_a_bold_numbered_list (%s)",
    (_form, marker) => {
      const { container } = renderAnswer(
        [
          "Estas son las últimas propuestas comerciales:",
          "",
          `1. **Lopez Hnos**: contrato firmado ${marker(CONTRATO)}`,
          `2. **Grupo Cordeiro**: solicitud de firma ${marker(SOLICITUD)}`,
        ].join("\n")
      );

      const items = Array.from(container.querySelectorAll("ol > li"));
      expect(items).toHaveLength(2);
      expect(items[0].querySelector('[data-testid="cite-chip-1"]')).not.toBeNull();
      expect(items[1].querySelector('[data-testid="cite-chip-2"]')).not.toBeNull();
      expect(items[0].querySelector("strong")).toHaveTextContent("Lopez Hnos");
      expect(items[1].querySelector("strong")).toHaveTextContent("Grupo Cordeiro");

      // The answer column only: the inline source cards legitimately show the filenames.
      const answer = answerColumn(container);
      const text = answer.textContent ?? "";
      expect(text).not.toContain("[source:");
      expect(text).not.toContain("(source:");
      expect(text).not.toContain("Tekiio");
      expect(text).not.toContain("Propuesta");
      expect(answer.querySelector("em")).toBeNull();
    }
  );

  // Decision pinned here: a token inside inline code or a code block is a chip too,
  // like in any other element (inline code already was; a top-level `pre` was not).
  it.each([
    ["título", `## Resumen [source: ${CONTRATO}]`, "h2"],
    ["celda", `| Doc | Estado |\n| --- | --- |\n| Lopez [source: ${CONTRATO}] | firmado |`, "td"],
    ["texto de enlace", `Ver [el contrato [source: ${CONTRATO}]](https://example.com/c).`, "a"],
    ["negrita", `Contrato **firmado [source: ${CONTRATO}]** ayer.`, "strong"],
    ["itálica", `Contrato *firmado [source: ${CONTRATO}]* ayer.`, "em"],
    ["cita", `> Firmado [source: ${CONTRATO}]`, "blockquote"],
    ["código en línea", `Ver \`[source: ${CONTRATO}]\` arriba.`, "p code"],
    ["bloque de código", `\`\`\`\nfirmado [source: ${CONTRATO}]\n\`\`\``, "pre"],
  ])("test_citation_token_becomes_a_chip_in_every_markdown_context (%s)", (_ctx, answer, selector) => {
    const { container } = renderAnswer(answer);
    const element = container.querySelector(selector);
    expect(element, selector).not.toBeNull();
    expect(element!.querySelector('[data-testid="cite-chip-1"]'), selector).not.toBeNull();
    const text = answerColumn(container).textContent ?? "";
    expect(text).not.toMatch(/[\u2E00\u2E01]/);
    expect(text).not.toContain("[source:");
    expect(text).not.toContain("Tekiio");
  });

  // The token delimiters are Unicode PUNCTUATION on purpose: CommonMark only closes
  // `_\u2026_` when the next character is punctuation or whitespace, and the original
  // marker opened with `[`. A Private Use delimiter turns `_importante_` into text.
  it("test_real_emphasis_next_to_a_citation_still_renders_as_markdown", () => {
    const { container } = renderAnswer(
      `Es _importante_[source: ${CONTRATO}] y *clave* (source: ${CONTRATO}).`
    );
    const answer = answerColumn(container);
    const emphasis = Array.from(answer.querySelectorAll("em")).map((em) => em.textContent);
    expect(emphasis).toEqual(["importante", "clave"]);
    expect(answer.querySelectorAll('[data-testid="cite-chip-1"]')).toHaveLength(2);
    expect(answer.textContent).not.toContain("_");
  });

  it.each([
    ["apertura suelta", "Texto \u2E00 suelto", "\u2E00 suelto"],
    ["cierre suelto", "Texto 7\u2E01 suelto", "7\u2E01 suelto"],
    ["token ajeno", "Texto \u2E0099\u2E01 ajeno", "\u2E0099\u2E01 ajeno"],
    ["token cero", "Texto \u2E000\u2E01 ajeno", "\u2E000\u2E01 ajeno"],
  ])("test_stray_delimiter_or_foreign_token_renders_as_text (%s)", (_case, prose, visible) => {
    const { container } = renderAnswer(`${prose} y [source: ${CONTRATO}].`);
    const answer = answerColumn(container);
    expect(answer.textContent).toContain(visible);
    // Only the real citation became a chip.
    expect(answer.querySelectorAll('[data-testid^="cite-chip-"]')).toHaveLength(1);
    expect(answer.querySelector('[data-testid="cite-chip-1"]')).not.toBeNull();
  });

  it("test_unresolved_markers_keep_their_rule_before_markdown", () => {
    const { container } = renderAnswer(
      "Ver (fuente: el manual del proveedor) y [source: ghost.pdf].",
      [{ source_url: "a.pdf", chunk_index: 0 }]
    );
    const answer = answerColumn(container);
    expect(answer.textContent).toContain("(fuente: el manual del proveedor)");
    expect(answer.textContent).not.toContain("ghost.pdf");
    expect(answer.textContent).not.toContain("[source:");
    expect(answer.querySelectorAll('[data-testid^="cite-chip-"]')).toHaveLength(0);
  });

  // An unresolved bracket marker is NOT deleted from the raw text: deleting it took
  // the punctuation `]`/`[` away from the emphasis delimiter next to it, and CommonMark
  // stopped treating `**…**` / `_…_` as emphasis. It becomes an unresolved token with
  // the same punctuation delimiters, which renders as nothing in prose.
  it.each([
    ["negrita", "Contrato **firmado [source: ghost.pdf]** ayer.", "strong", "firmado", "**"],
    ["itálica", "Es _importante_[source: ghost.pdf]x fin.", "em", "importante", "_"],
  ])(
    "test_emphasis_next_to_an_unresolved_marker_still_renders_as_markdown (%s)",
    (_case, prose, tag, emphasized, delimiter) => {
      const { container } = renderAnswer(prose);
      const answer = answerColumn(container);
      expect(answer.querySelector(tag), tag).not.toBeNull();
      expect(answer.querySelector(tag)!.textContent).toContain(emphasized);
      const text = answer.textContent ?? "";
      expect(text).not.toContain(delimiter);
      expect(text).not.toContain("ghost.pdf");
      expect(text).not.toMatch(/[⸀⸁]/);
      expect(answer.querySelectorAll('[data-testid^="cite-chip-"]')).toHaveLength(0);
    }
  );

  // Code shows what the answer said: an unresolved marker inside code stays verbatim
  // (as a top-level `pre` already did before this change); a resolved one in the same
  // code is still a chip.
  it.each([
    ["bloque cercado", `\`\`\`\nfirmado [source: ${CONTRATO}]\npendiente [source: ghost.pdf]\n\`\`\``, "pre"],
    ["bloque indentado", `Lista:\n\n    firmado [source: ${CONTRATO}]\n    pendiente [source: ghost.pdf]`, "pre"],
    ["código en línea", `Ver \`firmado [source: ${CONTRATO}] pendiente [source: ghost.pdf]\` arriba.`, "p code"],
  ])("test_unresolved_marker_inside_code_renders_verbatim (%s)", (_case, answerText, selector) => {
    const { container } = renderAnswer(answerText);
    const code = container.querySelector(selector);
    expect(code, selector).not.toBeNull();
    expect(code!.textContent).toContain("pendiente [source: ghost.pdf]");
    expect(code!.querySelector('[data-testid="cite-chip-1"]')).not.toBeNull();
    expect(code!.textContent).not.toContain("Tekiio");
    expect(answerColumn(container).textContent ?? "").not.toMatch(/[⸀⸁]/);
  });
});
