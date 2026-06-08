/**
 * SourceCitation.test.tsx — Strict TDD (RED first)
 *
 * Spec: render-answer-y-sources-como-citaciones
 * Tests:
 *   test_source_citation_link_opens_in_new_tab_with_rel_noreferrer
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { SourceCitation } from "@/components/molecules/SourceCitation";

describe("SourceCitation", () => {
  it("test_source_citation_link_opens_in_new_tab_with_rel_noreferrer", () => {
    render(
      <SourceCitation
        sourceUrl="https://drive.google.com/file/abc"
        chunkIndex={5}
      />
    );
    const link = screen.getByRole("link");
    expect(link).toHaveAttribute("href", "https://drive.google.com/file/abc");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link.getAttribute("rel")).toContain("noopener");
    expect(link.getAttribute("rel")).toContain("noreferrer");
    // chunk_index visible
    expect(screen.getByText(/5/)).toBeInTheDocument();
  });
});
