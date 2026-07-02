/**
 * SourceCitation.test.tsx — Strict TDD (RED first)
 *
 * Spec: render-answer-y-sources-como-citaciones
 * Tests:
 *   test_source_citation_link_opens_in_new_tab_with_rel_noreferrer
 *   --- T1-13: teal token restyle ---
 *   test_source_citation_no_hardcoded_blue_class
 *   test_source_citation_uses_primary_teal_token
 *   test_source_citation_is_pure_no_provider_needed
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

  // --- T1-13: No hardcoded blue classes ---

  it("test_source_citation_no_hardcoded_blue_class", () => {
    const { container } = render(
      <SourceCitation sourceUrl="https://example.com/doc.pdf" chunkIndex={1} />
    );
    const link = container.querySelector("a") as HTMLElement;
    expect(link?.className).not.toMatch(/blue-\d+/);
  });

  it("test_source_citation_uses_primary_teal_token", () => {
    const { container } = render(
      <SourceCitation sourceUrl="https://example.com/doc.pdf" chunkIndex={1} />
    );
    const link = container.querySelector("a") as HTMLElement;
    expect(link?.className).toMatch(/primary/);
  });

  it("test_source_citation_is_pure_no_provider_needed", () => {
    // Must render without any store/QueryClient provider
    expect(() =>
      render(
        <SourceCitation sourceUrl="https://example.com" chunkIndex={0} />
      )
    ).not.toThrow();
    expect(screen.getByRole("link")).toBeInTheDocument();
  });
});
