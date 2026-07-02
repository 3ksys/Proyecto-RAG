/**
 * SourceGroupList-numbered-cards.test.tsx — Strict TDD (RED first)
 *
 * Tasks: T3-03 (RED) — numbered source cards
 * Spec: SourceGroupList re-styled as numbered cards:
 *   - data-testid="source-group" preserved (existing tests still pass)
 *   - each card shows a numbered badge "[n]"
 *   - each card shows the document title (deriveSourceTitle)
 *   - each card shows a metadata line with chunk count ("N fragmentos")
 *
 * Cards must be numbered matching groupSources() index.
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { SourceGroupList } from "@/components/molecules/SourceGroupList";
import type { QuerySource } from "@/types/api";

describe("SourceGroupList — numbered cards (T3-03)", () => {
  const TWO_SOURCES: QuerySource[] = [
    { source_url: "s3://bucket/meeting-notes.pdf", chunk_index: 0 },
    { source_url: "s3://bucket/annual-report.pdf", chunk_index: 1 },
    { source_url: "s3://bucket/meeting-notes.pdf", chunk_index: 3 }, // same doc, 2nd chunk
  ];

  // T3-03-a: card numbered badge is a teal square with the index number
  it("test_card_shows_numbered_badge", () => {
    render(<SourceGroupList sources={TWO_SOURCES} />);
    // data-testid="source-number" for the badge on each card
    const badges = screen.getAllByTestId("source-number");
    expect(badges).toHaveLength(2);
    expect(badges[0]).toHaveTextContent("1");
    expect(badges[1]).toHaveTextContent("2");
  });

  // T3-03-b: card shows document title derived from source_url
  it("test_card_shows_document_title", () => {
    render(<SourceGroupList sources={TWO_SOURCES} />);
    expect(screen.getByText("meeting-notes.pdf")).toBeInTheDocument();
    expect(screen.getByText("annual-report.pdf")).toBeInTheDocument();
  });

  // T3-03-c: metadata line shows "N fragmentos" (chunk count)
  it("test_card_shows_fragment_count", () => {
    render(<SourceGroupList sources={TWO_SOURCES} />);
    // meeting-notes has 2 chunks; annual-report has 1 chunk
    expect(screen.getByText(/2 fragmentos/)).toBeInTheDocument();
    expect(screen.getByText(/1 fragmento/)).toBeInTheDocument();
  });

  // T3-03-d: existing data-testid="source-group" preserved
  it("test_source_group_testid_preserved", () => {
    render(<SourceGroupList sources={TWO_SOURCES} />);
    const groups = screen.getAllByTestId("source-group");
    expect(groups).toHaveLength(2);
  });

  // T3-03-e: Fuentes (N) label still present
  it("test_fuentes_label_preserved", () => {
    render(<SourceGroupList sources={TWO_SOURCES} />);
    expect(screen.getByText(/Fuentes \(2\)/)).toBeInTheDocument();
  });

  // T3-03-f: single source → "1 fragmento" (singular)
  it("test_single_fragment_singular", () => {
    const single: QuerySource[] = [
      { source_url: "s3://b/doc.pdf", chunk_index: 0 },
    ];
    render(<SourceGroupList sources={single} />);
    expect(screen.getByText(/1 fragmento/)).toBeInTheDocument();
  });
});
