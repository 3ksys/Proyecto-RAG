/**
 * citationHoldBack.test.ts — the pure half of the partial-citation hold-back
 * (chat-query §el-texto-streameado-se-muestra-y-el-final-lo-reemplaza, design.md D9).
 *
 * While deltas arrive, a citation marker can be cut in half: `[sour` now, `ce: a.pdf]`
 * later. Rendered as-is the reader would see raw marker text flash and then turn into a
 * chip. The tail from the last unclosed `[` (or an unclosed `(` that is becoming a
 * `(source:` / `(fuente:` marker) is held back until it closes; a held tail longer than
 * the limit is released as plain text, so a stray bracket never swallows the answer.
 */

import { describe, expect, it } from "vitest";
import { PARTIAL_CITATION_HOLD_LIMIT, holdBackPartialCitation } from "@/lib/citations";

describe("holdBackPartialCitation", () => {
  it("test_hold_back_cuts_the_tail_from_an_unclosed_bracket", () => {
    expect(holdBackPartialCitation("Sí, se configura en el panel [sour")).toBe(
      "Sí, se configura en el panel "
    );
  });

  it("test_hold_back_keeps_text_whose_brackets_are_all_closed", () => {
    const text = "Ver [source: guia.pdf] y luego [nota] final.";
    expect(holdBackPartialCitation(text)).toBe(text);
  });

  it("test_hold_back_cuts_a_parenthesized_marker_in_progress", () => {
    expect(holdBackPartialCitation("Se activa así (sourc")).toBe("Se activa así ");
    expect(holdBackPartialCitation("Se activa así (fuente: manual")).toBe("Se activa así ");
    expect(holdBackPartialCitation("Se activa así (")).toBe("Se activa así ");
  });

  it("test_hold_back_leaves_an_ordinary_open_parenthesis_alone", () => {
    const text = "Tres pasos (por ejemplo";
    expect(holdBackPartialCitation(text)).toBe(text);
  });

  it("test_hold_back_releases_a_tail_longer_than_the_limit", () => {
    const text = `Inicio [${"x".repeat(PARTIAL_CITATION_HOLD_LIMIT + 1)}`;
    expect(holdBackPartialCitation(text)).toBe(text);
    const atLimit = `Inicio [${"x".repeat(PARTIAL_CITATION_HOLD_LIMIT - 1)}`;
    expect(holdBackPartialCitation(atLimit)).toBe("Inicio ");
  });
});
