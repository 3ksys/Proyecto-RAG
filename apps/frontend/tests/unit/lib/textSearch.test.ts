/**
 * textSearch.test.ts — Strict TDD (RED first).
 *
 * P-10: el normalizador de búsqueda, escrito UNA vez. Pliega mayúsculas y
 * acentos para que "lucia" encuentre "Lucía" y "tecnologia" encuentre
 * "Tecnología".
 */

import { describe, it, expect } from "vitest";
import { normalizeSearchText, includesSearchTerm } from "@/lib/textSearch";

describe("normalizeSearchText", () => {
  it("test_normalize_search_text_folds_accents_and_case", () => {
    expect(normalizeSearchText("Lucía FERNÁNDEZ")).toBe("lucia fernandez");
    expect(normalizeSearchText("Ñandú Pingüino")).toBe("nandu pinguino");
  });

  it("test_normalize_search_text_trims_and_keeps_plain_text_unchanged", () => {
    expect(normalizeSearchText("  martin.gomez@tekiio.com ")).toBe("martin.gomez@tekiio.com");
    expect(normalizeSearchText("")).toBe("");
  });
});

describe("includesSearchTerm", () => {
  it("test_includes_search_term_matches_regardless_of_accents_on_either_side", () => {
    expect(includesSearchTerm("Tecnología — Nivel 2", "tecnologia")).toBe(true);
    expect(includesSearchTerm("Tecnologia", "TECNOLOGÍA")).toBe(true);
    expect(includesSearchTerm("Marketing", "tecno")).toBe(false);
  });
});
