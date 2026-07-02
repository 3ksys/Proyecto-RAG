/**
 * render-answer-citations.test.ts — Strict TDD (RED first)
 *
 * Tasks: T3-01 (RED) + T3-02 (turns GREEN after impl)
 * Spec: renderAnswerWithCitations — maps "[source: X]" / "[source_url: X]"
 *       markers in the answer to typed segments:
 *         { type: 'text', value: string }
 *       | { type: 'cite', n: number, sourceUrl: string }
 *
 * Matching rules (case-insensitive, spaces-tolerant):
 *   1. deriveSourceTitle(source_url) === X
 *   2. basename of source_url === X
 *   3. source_url includes X
 *   4. X includes basename
 * Matched marker → { type: 'cite', n: <1-based groupSources index>, sourceUrl }
 * Unmatched marker → DROPPED (not included in output)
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
      { type: "cite", n: 1, sourceUrl: "s3://bucket/report.pdf" },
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
      { type: "cite", n: 1, sourceUrl: "s3://b/a.pdf" },
      { type: "text", value: " and " },
      { type: "cite", n: 2, sourceUrl: "s3://b/b.pdf" },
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
      { type: "cite", n: 1, sourceUrl: "https://example.com/doc.pdf" },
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
      { type: "cite", n: 1, sourceUrl: "s3://b/actual.pdf" },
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
      { type: "cite", n: 1, sourceUrl: "s3://b/Report.PDF" },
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
    expect(segments).toContainEqual({ type: "cite", n: 1, sourceUrl: "s3://b/notes.pdf" });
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
      { type: "cite", n: 2, sourceUrl: "s3://b/a.pdf" },
      { type: "text", value: " then " },
      { type: "cite", n: 1, sourceUrl: "s3://b/z.pdf" },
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
    expect(segments).toContainEqual({ type: "cite", n: 1, sourceUrl: "https://example.com/files/annual-report-2024.pdf" });
  });
});
