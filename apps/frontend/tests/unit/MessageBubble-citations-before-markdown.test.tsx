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
});
