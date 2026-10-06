/**
 * citation-helpers.test.ts — Strict TDD (RED first)
 *
 * Tasks: T1-06 (deriveSourceTitle) + T1-08 (groupSources)
 * Spec: R-CT-01, R-CT-02, R-CT-03, R-CT-04, R-CT-05
 *
 * Contract: groupSources keeps each QuerySource whole, so `text` survives;
 * re-projecting to { source_url, chunk_index } would drop it. Nothing links to
 * source_url: it keys the grouping and feeds the derived title.
 * Citation titles derived client-side from source_url basename. NEVER read title/excerpt/page.
 */

import { describe, it, expect } from "vitest";
import { deriveSourceTitle, groupSources } from "@/lib/citations";
import type { QuerySource } from "@/types/api";

// ---------------------------------------------------------------------------
// deriveSourceTitle tests (T1-06)
// ---------------------------------------------------------------------------

describe("deriveSourceTitle", () => {
  it("test_s3_url_returns_basename", () => {
    expect(deriveSourceTitle("s3://my-bucket/docs/meeting-notes-2024.pdf")).toBe(
      "meeting-notes-2024.pdf"
    );
  });

  it("test_http_url_returns_basename", () => {
    expect(deriveSourceTitle("https://example.com/files/report.docx")).toBe(
      "report.docx"
    );
  });

  it("test_google_drive_url_returns_basename", () => {
    expect(
      deriveSourceTitle(
        "https://drive.google.com/file/d/1abc/view"
      )
    ).toBe("view");
  });

  it("test_url_encoded_basename_is_decoded", () => {
    expect(
      deriveSourceTitle(
        "https://example.com/files/acta%20reuni%C3%B3n%202024.pdf"
      )
    ).toBe("acta reunión 2024.pdf");
  });

  it("test_query_string_is_stripped", () => {
    expect(
      deriveSourceTitle("https://example.com/files/doc.pdf?version=3&ts=1234")
    ).toBe("doc.pdf");
  });

  it("test_url_with_trailing_slash_falls_back_to_host", () => {
    // pathname is "/" → split gives ["", ""] → pop gives "" → fallback to hostname
    expect(deriveSourceTitle("https://example.com/")).toBe("example.com");
  });

  it("test_non_url_string_returned_as_is", () => {
    // A plain string that is not a valid URL → return as-is
    expect(deriveSourceTitle("plain-document-name")).toBe("plain-document-name");
  });

  it("test_url_without_path_returns_hostname", () => {
    expect(deriveSourceTitle("https://example.com")).toBe("example.com");
  });
});

// ---------------------------------------------------------------------------
// groupSources tests (T1-08)
// ---------------------------------------------------------------------------

describe("groupSources", () => {
  it("test_empty_array_returns_empty_array", () => {
    const result = groupSources([]);
    expect(result).toEqual([]);
  });

  it("test_single_source_returns_one_group", () => {
    const sources: QuerySource[] = [
      { source_url: "s3://b/doc.pdf", chunk_index: 1 },
    ];
    const groups = groupSources(sources);
    expect(groups).toHaveLength(1);
    expect(groups[0].index).toBe(1);
    expect(groups[0].source_url).toBe("s3://b/doc.pdf");
    expect(groups[0].chunks).toHaveLength(1);
    expect(groups[0].chunks[0].chunk_index).toBe(1);
  });

  it("test_three_sources_two_same_url_returns_two_groups", () => {
    const sources: QuerySource[] = [
      { source_url: "s3://b/a.pdf", chunk_index: 1 },
      { source_url: "s3://b/b.pdf", chunk_index: 3 },
      { source_url: "s3://b/a.pdf", chunk_index: 5 },
    ];
    const groups = groupSources(sources);
    expect(groups).toHaveLength(2);
    // a.pdf appeared first → index 1
    expect(groups[0].source_url).toBe("s3://b/a.pdf");
    expect(groups[0].index).toBe(1);
    expect(groups[0].chunks).toHaveLength(2);
    expect(groups[0].chunks.map((c) => c.chunk_index)).toEqual([1, 5]);
    // b.pdf appeared second → index 2
    expect(groups[1].source_url).toBe("s3://b/b.pdf");
    expect(groups[1].index).toBe(2);
    expect(groups[1].chunks).toHaveLength(1);
    expect(groups[1].chunks[0].chunk_index).toBe(3);
  });

  it("test_first_appearance_ordering_preserved", () => {
    const sources: QuerySource[] = [
      { source_url: "s3://b/c.pdf", chunk_index: 2 },
      { source_url: "s3://b/a.pdf", chunk_index: 1 },
      { source_url: "s3://b/b.pdf", chunk_index: 4 },
      { source_url: "s3://b/a.pdf", chunk_index: 7 },
    ];
    const groups = groupSources(sources);
    expect(groups).toHaveLength(3);
    expect(groups[0].source_url).toBe("s3://b/c.pdf");
    expect(groups[0].index).toBe(1);
    expect(groups[1].source_url).toBe("s3://b/a.pdf");
    expect(groups[1].index).toBe(2);
    expect(groups[2].source_url).toBe("s3://b/b.pdf");
    expect(groups[2].index).toBe(3);
  });

  it("test_index_starts_at_one", () => {
    const sources: QuerySource[] = [
      { source_url: "s3://b/x.pdf", chunk_index: 0 },
    ];
    const groups = groupSources(sources);
    expect(groups[0].index).toBe(1);
  });

  it("test_groups_only_read_source_url_and_chunk_index", () => {
    // The title comes from the source_url basename, never from a title/excerpt/page
    // field of the source.
    const sources: QuerySource[] = [
      { source_url: "s3://b/doc.pdf", chunk_index: 2 },
    ];
    const groups = groupSources(sources);
    // The group must have title derived (from deriveSourceTitle), not from a 'title' field
    expect(groups[0].title).toBe("doc.pdf");
    // source_url preserved: it keys the group (nothing links to it)
    expect(groups[0].source_url).toBe("s3://b/doc.pdf");
  });

  // chat-query §query-source-transporta-el-texto-opcional-y-la-agrupacion-lo-conserva
  it("test_group_sources_preserves_fragment_text_per_chunk", () => {
    const sources: QuerySource[] = [
      { source_url: "a.pdf", chunk_index: 1, text: "uno" },
      { source_url: "b.pdf", chunk_index: 0, text: "dos" },
      { source_url: "a.pdf", chunk_index: 4, text: "tres" },
    ];
    const groups = groupSources(sources);

    expect(groups.map((g) => g.index)).toEqual([1, 2]);
    expect(groups[0].source_url).toBe("a.pdf");
    expect(groups[0].chunks.map((c) => c.text)).toEqual(["uno", "tres"]);
    expect(groups[0].chunks.map((c) => c.chunk_index)).toEqual([1, 4]);
    expect(groups[1].source_url).toBe("b.pdf");
    expect(groups[1].chunks.map((c) => c.text)).toEqual(["dos"]);
  });

  it("test_group_sources_keeps_text_absent_for_legacy_chunks", () => {
    const sources: QuerySource[] = [{ source_url: "a.pdf", chunk_index: 1 }];
    const groups = groupSources(sources);

    expect(groups).toHaveLength(1);
    expect(groups[0].index).toBe(1);
    expect(groups[0].chunks).toHaveLength(1);
    // Absent, not an invented "": the fallback copy keys off absence.
    expect("text" in groups[0].chunks[0]).toBe(false);
  });
});
