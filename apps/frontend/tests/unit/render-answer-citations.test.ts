/**
 * render-answer-citations.test.ts — Strict TDD (RED first)
 *
 * Tasks: T3-01 (RED) + T3-02 (turns GREEN after impl)
 * Spec: renderAnswerWithCitations — maps "[source: X]" / "[source_url: X]"
 *       markers in the answer to typed segments:
 *         { type: 'text', value: string }
 *       | { type: 'cite', n: number }
 *
 * Matching rules (case-insensitive, spaces-tolerant):
 *   1. deriveSourceTitle(source_url) === X
 *   2. basename of source_url === X
 *   3. source_url includes X
 *   4. X includes basename
 * Matched marker → { type: 'cite', n: <1-based groupSources index> }
 * Unmatched bracket marker → DROPPED (not included in output)
 * Parenthesized net "(source|source_url|fuente: X)": a chip when X resolves,
 *   otherwise left as plain text, verbatim (citas-con-parentesis; last describe)
 * Plain text between markers → { type: 'text', value }
 * Numbering MUST agree with groupSources() order.
 */

import { describe, it, expect } from "vitest";
import { renderAnswerWithCitations } from "@/lib/citations";
import type { QuerySource } from "@/types/api";

describe("renderAnswerWithCitations", () => {
  // T3-01-a: single [source: X] marker matched by title
  it("test_single_marker_matched_by_title", () => {
    const sources: QuerySource[] = [
      { source_url: "s3://bucket/report.pdf", chunk_index: 0 },
    ];
    const answer = "See the findings [source: report.pdf] for details.";
    const segments = renderAnswerWithCitations(answer, sources);
    expect(segments).toEqual([
      { type: "text", value: "See the findings " },
      { type: "cite", n: 1 },
      { type: "text", value: " for details." },
    ]);
  });

  // T3-01-b: multiple markers → each resolves to correct n
  it("test_multiple_markers_resolve_correct_n", () => {
    const sources: QuerySource[] = [
      { source_url: "s3://b/a.pdf", chunk_index: 0 },
      { source_url: "s3://b/b.pdf", chunk_index: 0 },
    ];
    const answer = "From [source: a.pdf] and [source: b.pdf] we conclude.";
    const segments = renderAnswerWithCitations(answer, sources);
    expect(segments).toEqual([
      { type: "text", value: "From " },
      { type: "cite", n: 1 },
      { type: "text", value: " and " },
      { type: "cite", n: 2 },
      { type: "text", value: " we conclude." },
    ]);
  });

  // T3-01-c: [source_url: X] variant (alternative marker format from LLM)
  it("test_source_url_variant_matched", () => {
    const sources: QuerySource[] = [
      { source_url: "https://example.com/doc.pdf", chunk_index: 1 },
    ];
    const answer = "Details [source_url: doc.pdf] here.";
    const segments = renderAnswerWithCitations(answer, sources);
    expect(segments).toEqual([
      { type: "text", value: "Details " },
      { type: "cite", n: 1 },
      { type: "text", value: " here." },
    ]);
  });

  // T3-01-d: unmatched marker → DROPPED (not included in output)
  it("test_unmatched_marker_dropped", () => {
    const sources: QuerySource[] = [
      { source_url: "s3://b/actual.pdf", chunk_index: 0 },
    ];
    const answer = "No match here [source: ghost.pdf] and matched [source: actual.pdf].";
    const segments = renderAnswerWithCitations(answer, sources);
    // ghost.pdf → no match → dropped; actual.pdf → matched
    expect(segments).toEqual([
      { type: "text", value: "No match here " },
      // ghost.pdf marker is dropped entirely (no segment for it)
      { type: "text", value: " and matched " },
      { type: "cite", n: 1 },
      { type: "text", value: "." },
    ]);
  });

  // T3-01-e: no markers in answer → single text segment
  it("test_no_markers_returns_single_text_segment", () => {
    const sources: QuerySource[] = [
      { source_url: "s3://b/doc.pdf", chunk_index: 0 },
    ];
    const answer = "There are no citations here at all.";
    const segments = renderAnswerWithCitations(answer, sources);
    expect(segments).toEqual([
      { type: "text", value: "There are no citations here at all." },
    ]);
  });

  // T3-01-f: empty sources → all markers dropped
  it("test_empty_sources_all_markers_dropped", () => {
    const sources: QuerySource[] = [];
    const answer = "See [source: something.pdf] for details.";
    const segments = renderAnswerWithCitations(answer, sources);
    // marker dropped; surrounding text kept
    expect(segments).toEqual([
      { type: "text", value: "See " },
      { type: "text", value: " for details." },
    ]);
  });

  // T3-01-g: case-insensitive matching
  it("test_case_insensitive_source_marker", () => {
    const sources: QuerySource[] = [
      { source_url: "s3://b/Report.PDF", chunk_index: 0 },
    ];
    // LLM may emit lowercase title, match should succeed
    const answer = "Result [SOURCE: report.pdf] done.";
    const segments = renderAnswerWithCitations(answer, sources);
    expect(segments).toEqual([
      { type: "text", value: "Result " },
      { type: "cite", n: 1 },
      { type: "text", value: " done." },
    ]);
  });

  // T3-01-h: spaces tolerant (extra spaces around colon or inside brackets)
  it("test_spaces_tolerant_marker", () => {
    const sources: QuerySource[] = [
      { source_url: "s3://b/notes.pdf", chunk_index: 0 },
    ];
    const answer = "[ source :  notes.pdf ] content.";
    const segments = renderAnswerWithCitations(answer, sources);
    expect(segments).toContainEqual({ type: "cite", n: 1 });
  });

  // T3-01-i: numbering agrees with groupSources (first-appearance order)
  it("test_numbering_agrees_with_group_sources_order", () => {
    const sources: QuerySource[] = [
      { source_url: "s3://b/z.pdf", chunk_index: 0 },
      { source_url: "s3://b/a.pdf", chunk_index: 0 },
    ];
    // z.pdf is index 1, a.pdf is index 2 (by first appearance)
    const answer = "[source: a.pdf] then [source: z.pdf].";
    const segments = renderAnswerWithCitations(answer, sources);
    expect(segments).toEqual([
      { type: "cite", n: 2 },
      { type: "text", value: " then " },
      { type: "cite", n: 1 },
      { type: "text", value: "." },
    ]);
  });

  // T3-01-j: source_url include X matching (X is a substring of source_url)
  it("test_source_url_substring_match", () => {
    const sources: QuerySource[] = [
      { source_url: "https://example.com/files/annual-report-2024.pdf", chunk_index: 0 },
    ];
    // X = "annual-report" is a substring of source_url
    const answer = "See [source: annual-report-2024.pdf].";
    const segments = renderAnswerWithCitations(answer, sources);
    expect(segments).toContainEqual({ type: "cite", n: 1 });
  });
});

/**
 * citas-con-parentesis — chat-query
 * §las-citas-inline-aceptan-corchetes-y-parentesis-resueltos.
 *
 * The generator is told to cite with `[source: <source_url>]` (rag-graph
 * §generator-grounding-estricto-cita-fuentes). Answers persisted before that fix
 * carry `(source: X)`; the parenthesized net turns those into chips ONLY when X
 * resolves, and otherwise leaves the original text untouched.
 */
describe("renderAnswerWithCitations — bracket contract and parenthesized net", () => {
  const tekiio: QuerySource[] = [
    { source_url: "Copia_de_PRIMERO_PASOS_TEKIIO.pdf", chunk_index: 0 },
  ];

  it("test_parses_the_exact_marker_the_generator_is_told_to_emit", () => {
    const segments = renderAnswerWithCitations(
      "Paso uno [source: Copia_de_PRIMERO_PASOS_TEKIIO.pdf].",
      tekiio
    );
    expect(segments).toEqual([
      { type: "text", value: "Paso uno " },
      { type: "cite", n: 1 },
      { type: "text", value: "." },
    ]);
  });

  it.each(["source", "source_url", "fuente"])(
    "test_parenthesized_marker_that_resolves_becomes_a_cite [%s]",
    (keyword) => {
      const segments = renderAnswerWithCitations(
        `Paso uno (${keyword}: Copia_de_PRIMERO_PASOS_TEKIIO.pdf).`,
        tekiio
      );
      expect(segments).toEqual([
        { type: "text", value: "Paso uno " },
        { type: "cite", n: 1 },
        { type: "text", value: "." },
      ]);
    }
  );

  it("test_unresolved_parenthesized_marker_stays_as_plain_text", () => {
    const sources: QuerySource[] = [{ source_url: "a.pdf", chunk_index: 0 }];
    const segments = renderAnswerWithCitations(
      "Ver el manual (fuente: el manual del proveedor) y [source: ghost.pdf].",
      sources
    );
    const text = segments
      .map((s) => (s.type === "text" ? s.value : `<cite ${s.n}>`))
      .join("");
    // The parenthesized marker survives verbatim; the unresolved bracket is dropped.
    expect(text).toBe("Ver el manual (fuente: el manual del proveedor) y .");
    expect(segments.some((s) => s.type === "cite")).toBe(false);
  });

  // "".includes("") is true for every group, so an empty X used to resolve to group 1.
  it.each(["x [source: ] y", "x [source:    ] y", "x (source: ) y"])(
    "test_empty_marker_value_never_resolves [%s]",
    (answer) => {
      const sources: QuerySource[] = [{ source_url: "a.pdf", chunk_index: 0 }];
      const segments = renderAnswerWithCitations(answer, sources);
      expect(segments.some((s) => s.type === "cite")).toBe(false);
    }
  );

  it("test_parenthesized_marker_with_balanced_parentheses_in_the_name", () => {
    const sources: QuerySource[] = [
      { source_url: "informe (1).pdf", chunk_index: 0 },
    ];
    const segments = renderAnswerWithCitations(
      "Dato (source: informe (1).pdf).",
      sources
    );
    expect(segments).toEqual([
      { type: "text", value: "Dato " },
      { type: "cite", n: 1 },
      { type: "text", value: "." },
    ]);
  });

  // An earlier group that only matches loosely (source_url includes X) used to beat a
  // later group whose title IS X: "copia_de_manual.pdf".includes("manual.pdf").
  it.each(["[source: manual.pdf]", "(source: manual.pdf)"])(
    "test_exact_title_match_beats_an_earlier_substring_match [%s]",
    (marker) => {
      const sources: QuerySource[] = [
        { source_url: "Copia_de_manual.pdf", chunk_index: 0 },
        { source_url: "manual.pdf", chunk_index: 0 },
      ];
      const segments = renderAnswerWithCitations(`Ver ${marker}.`, sources);
      expect(segments).toEqual([
        { type: "text", value: "Ver " },
        { type: "cite", n: 2 },
        { type: "text", value: "." },
      ]);
    }
  );
});
