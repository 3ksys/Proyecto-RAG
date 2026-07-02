/**
 * SourceGroupList.test.tsx — Strict TDD (RED first)
 *
 * Tasks: T1-09 (RED) + T1-10 (turns GREEN)
 * Spec: R-CT-01, R-CT-02, R-CT-03, R-CT-04, R-CT-05
 *
 * Tests:
 *   test_renders_correct_number_of_groups
 *   test_group_numbers_by_first_appearance
 *   test_label_fuentes_with_count
 *   test_empty_sources_no_label
 *   test_renders_without_provider_pure
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { SourceGroupList } from "@/components/molecules/SourceGroupList";
import type { QuerySource } from "@/types/api";

const TWO_GROUPS: QuerySource[] = [
  { source_url: "s3://b/a.pdf", chunk_index: 1 },
  { source_url: "s3://b/b.pdf", chunk_index: 3 },
  { source_url: "s3://b/a.pdf", chunk_index: 5 }, // duplicate → same group as [0]
];

describe("SourceGroupList", () => {
  it("test_renders_correct_number_of_groups", () => {
    render(<SourceGroupList sources={TWO_GROUPS} />);
    // 3 sources but 2 unique URLs → 2 group elements
    const groups = screen.getAllByTestId("source-group");
    expect(groups).toHaveLength(2);
  });

  it("test_group_numbers_by_first_appearance", () => {
    render(<SourceGroupList sources={TWO_GROUPS} />);
    // numbered badge shows 1 for a.pdf (first), 2 for b.pdf (second)
    const badges = screen.getAllByTestId("source-number");
    expect(badges[0]).toHaveTextContent("1");
    expect(badges[1]).toHaveTextContent("2");
    expect(badges).toHaveLength(2); // no badge "3"
  });

  it("test_label_fuentes_with_count", () => {
    render(<SourceGroupList sources={TWO_GROUPS} />);
    // Label must say "Fuentes (2)"
    expect(screen.getByText(/Fuentes \(2\)/)).toBeInTheDocument();
  });

  it("test_empty_sources_no_label", () => {
    render(<SourceGroupList sources={[]} />);
    expect(screen.queryByText(/Fuentes/)).not.toBeInTheDocument();
  });

  it("test_renders_without_provider_pure", () => {
    // Must render without any context provider — pure molecule
    expect(() =>
      render(<SourceGroupList sources={TWO_GROUPS} />)
    ).not.toThrow();
  });

  it("test_single_source_renders_one_group", () => {
    const sources: QuerySource[] = [
      { source_url: "https://example.com/doc.pdf", chunk_index: 0 },
    ];
    render(<SourceGroupList sources={sources} />);
    const groups = screen.getAllByTestId("source-group");
    expect(groups).toHaveLength(1);
    expect(screen.getByText(/Fuentes \(1\)/)).toBeInTheDocument();
    // numbered badge shows "1" (no brackets in new card design)
    const badge = screen.getByTestId("source-number");
    expect(badge).toHaveTextContent("1");
  });

  it("test_group_renders_document_title", () => {
    const sources: QuerySource[] = [
      { source_url: "s3://bucket/meeting-notes-2024.pdf", chunk_index: 2 },
    ];
    render(<SourceGroupList sources={sources} />);
    expect(screen.getByText(/meeting-notes-2024\.pdf/)).toBeInTheDocument();
  });
});
