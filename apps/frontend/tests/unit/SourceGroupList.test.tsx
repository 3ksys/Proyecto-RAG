/**
 * SourceGroupList.test.tsx — Strict TDD (RED first)
 *
 * Tasks: T1-09 (RED) + T1-10 (turns GREEN), Fase 6 (WU-7a) task 6.1/6.3
 * Spec: R-CT-01, R-CT-02, R-CT-03, R-CT-04, R-CT-05,
 *       source-drawer-card-exposes-rest-and-hover-focus-states
 *
 * Tests:
 *   test_renders_correct_number_of_groups
 *   test_group_numbers_by_first_appearance
 *   test_label_fuentes_with_count
 *   test_empty_sources_no_label
 *   test_renders_without_provider_pure
 *   test_source_drawer_card_renders_rest_state_by_default (Fase 6)
 *   test_source_drawer_card_shows_solid_state_on_hover_or_focus (Fase 6)
 *
 * Fase 6 note: hover is implemented with onMouseEnter/onMouseLeave (React state), NOT
 * Tailwind's `hover:` pseudo-class alone — jsdom does not simulate `:hover` from mouse
 * events (no cursor position, no layout engine), so a CSS-only implementation would be
 * untestable. `userEvent.hover`/`unhover` exercise the JS-driven state directly.
 */

import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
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

  // Fase 6 (WU-7a) — source-drawer-card-exposes-rest-and-hover-focus-states
  it("test_source_drawer_card_renders_rest_state_by_default", () => {
    const sources: QuerySource[] = [
      { source_url: "s3://bucket/doc.pdf", chunk_index: 0 },
    ];
    render(<SourceGroupList sources={sources} />);
    const card = screen.getByTestId("source-group");

    // Rest state (Figma "Atenuada"): visible border, dimmed text — no solid fill yet.
    // rebrand-tekiio-ui: the visible rest border is Outline (support-agent-answer-experience
    // §panel-de-fuentes-contrato-visual-del-rebrand), was Surface Variant.
    expect(card.className).toMatch(/\bborder-input\b/);
    expect(card.className).toMatch(/text-muted-foreground/);
    expect(card.className).not.toMatch(/bg-card\b/);

    // Structural clamp-to-2-lines on the title — a class assertion, not a visual one
    // (jsdom has no layout engine to verify the actual line wrap).
    const title = screen.getByText("doc.pdf");
    expect(title.className).toMatch(/line-clamp-2/);
  });

  it("test_source_drawer_card_shows_solid_state_on_hover_or_focus", async () => {
    const user = userEvent.setup();
    const sources: QuerySource[] = [
      { source_url: "s3://bucket/doc.pdf", chunk_index: 0 },
    ];
    render(<SourceGroupList sources={sources} />);
    const card = screen.getByTestId("source-group");

    // Hover — JS-driven (onMouseEnter/onMouseLeave), not Tailwind `hover:` (jsdom does
    // not simulate CSS :hover from pointer events).
    await user.hover(card);
    expect(card.className).toMatch(/bg-card\b/);
    expect(card.className).toMatch(/text-foreground\b/);
    expect(screen.getByTestId("source-number")).toBeInTheDocument();

    await user.unhover(card);
    expect(card.className).not.toMatch(/bg-card\b/);

    // Keyboard focus produces the same solid state.
    await user.tab();
    expect(card).toHaveFocus();
    expect(card.className).toMatch(/bg-card\b/);
  });
});

describe("SourceGroupList — showHeading (RELI-005)", () => {
  const TWO = [
    { source_url: "s3://b/a.pdf", chunk_index: 0 },
    { source_url: "s3://b/b.pdf", chunk_index: 1 },
  ];

  it("test_show_heading_defaults_to_true_and_renders_the_fuentes_label", () => {
    render(<SourceGroupList sources={TWO} />);
    expect(screen.getByText("Fuentes (2)")).toBeInTheDocument();
  });

  it("test_show_heading_false_suppresses_the_label_only: the cards still render, so a caller with its own heading is not paying with lost content", () => {
    render(<SourceGroupList sources={TWO} showHeading={false} />);
    expect(screen.queryByText(/^Fuentes \(\d+\)$/)).not.toBeInTheDocument();
    expect(screen.getAllByTestId("source-group")).toHaveLength(2);
  });
});
