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
 *   test_source_drawer_card_shows_solid_state_on_hover_or_focus (Fase 6; body modified by
 *     fragmentos-en-panel-de-fuentes: focus lands on the inner "Ver más", never the card)
 *   test_source_group_lists_each_fragment_text_clamped_to_three_lines
 *   test_fragment_toggle_expands_and_collapses_with_aria_expanded
 *   test_fragment_toggles_are_independent
 *   test_fragment_without_text_shows_the_legacy_fallback_copy
 *   test_fragment_with_empty_text_is_not_the_legacy_fallback
 *   test_fragment_text_renders_as_plain_text
 *
 * Fase 6 note: hover is implemented with onMouseEnter/onMouseLeave (React state), NOT
 * Tailwind's `hover:` pseudo-class alone — jsdom does not simulate `:hover` from mouse
 * events (no cursor position, no layout engine), so a CSS-only implementation would be
 * untestable. `userEvent.hover`/`unhover` exercise the JS-driven state directly.
 */

import { describe, it, expect } from "vitest";
import { render, screen, within } from "@testing-library/react";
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
    // chat-query §render-answer-y-sources-como-citaciones: source_url is a file name,
    // not a navigable URL, so no card is a link (was `<a target="_blank">`).
    for (const group of groups) {
      expect(group.tagName).not.toBe("A");
      expect(group).not.toHaveAttribute("href");
      expect(group).not.toHaveAttribute("target");
      expect(group.querySelector("a, [href], [target]")).toBeNull();
    }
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
      { source_url: "s3://bucket/doc.pdf", chunk_index: 0, text: "Un acorde mayor" },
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

    // Keyboard focus INSIDE the card produces the same solid state. The card is no
    // longer a link, so it never takes focus itself: the inner "Ver más" does.
    await user.tab();
    expect(screen.getByRole("button", { name: "Ver más" })).toHaveFocus();
    expect(card).not.toHaveFocus();
    expect(card.tabIndex).toBeLessThan(0);
    expect(card.className).toMatch(/bg-card\b/);

    // Focus leaving the card returns it to rest.
    await user.tab();
    expect(card.className).not.toMatch(/bg-card\b/);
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

// fragmentos-en-panel-de-fuentes — support-agent-answer-experience
// §el-panel-muestra-el-texto-de-cada-fragmento
describe("SourceGroupList — fragment text", () => {
  const LEGACY_COPY = "Texto no disponible para respuestas anteriores";

  it("test_source_group_lists_each_fragment_text_clamped_to_three_lines", () => {
    render(
      <SourceGroupList
        sources={[
          { source_url: "a.pdf", chunk_index: 1, text: "uno" },
          { source_url: "a.pdf", chunk_index: 4, text: "dos" },
        ]}
      />
    );
    const card = screen.getByTestId("source-group");
    const texts = within(card).getAllByTestId("source-fragment-text");

    expect(texts.map((t) => t.textContent)).toEqual(["uno", "dos"]);
    for (const text of texts) {
      expect(text).toHaveClass("line-clamp-3");
      expect(text).toHaveClass("break-words");
    }
  });

  it("test_fragment_toggle_expands_and_collapses_with_aria_expanded", async () => {
    const user = userEvent.setup();
    render(<SourceGroupList sources={[{ source_url: "a.pdf", chunk_index: 0, text: "uno" }]} />);
    const text = screen.getByTestId("source-fragment-text");
    const toggle = screen.getByRole("button", { name: "Ver más" });

    expect(toggle).toHaveAttribute("type", "button");
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(text.id).not.toBe("");
    expect(toggle).toHaveAttribute("aria-controls", text.id);

    await user.tab();
    expect(toggle).toHaveFocus();
    await user.keyboard("{Enter}");

    expect(toggle).toHaveTextContent("Ver menos");
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(text).not.toHaveClass("line-clamp-3");

    await user.keyboard("{Enter}");

    expect(toggle).toHaveTextContent("Ver más");
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(text).toHaveClass("line-clamp-3");
  });

  it("test_fragment_toggles_are_independent", async () => {
    const user = userEvent.setup();
    render(
      <SourceGroupList
        sources={[
          { source_url: "a.pdf", chunk_index: 1, text: "uno" },
          { source_url: "a.pdf", chunk_index: 4, text: "dos" },
        ]}
      />
    );
    const [first, second] = screen.getAllByRole("button", { name: "Ver más" });
    const [firstText, secondText] = screen.getAllByTestId("source-fragment-text");
    expect(first.getAttribute("aria-controls")).not.toBe(second.getAttribute("aria-controls"));

    await user.click(first);

    expect(first).toHaveAttribute("aria-expanded", "true");
    expect(firstText).not.toHaveClass("line-clamp-3");
    expect(second).toHaveAttribute("aria-expanded", "false");
    expect(second).toHaveTextContent("Ver más");
    expect(secondText).toHaveClass("line-clamp-3");
  });

  it("test_fragment_without_text_shows_the_legacy_fallback_copy", () => {
    render(<SourceGroupList sources={[{ source_url: "a.pdf", chunk_index: 1 }]} />);
    const card = screen.getByTestId("source-group");

    expect(within(card).getByText(LEGACY_COPY)).toBeInTheDocument();
    expect(within(card).queryByRole("button", { name: /Ver m/ })).not.toBeInTheDocument();
    expect(within(card).queryByTestId("source-fragment-text")).not.toBeInTheDocument();
  });

  // An empty string is NOT a legacy turn: `text` is present, it just has no
  // characters. Only an ABSENT `text` (turn persisted before the field existed)
  // earns the legacy copy. The empty fragment keeps the normal fragment path —
  // an empty clamped paragraph plus its toggle — so a falsy check
  // (`chunk.text ? … : fallback`) would mislabel a new turn as an old one.
  it("test_fragment_with_empty_text_is_not_the_legacy_fallback", () => {
    render(<SourceGroupList sources={[{ source_url: "a.pdf", chunk_index: 2, text: "" }]} />);
    const card = screen.getByTestId("source-group");

    expect(within(card).queryByText(LEGACY_COPY)).not.toBeInTheDocument();
    const fragment = within(card).getByTestId("source-fragment-text");
    expect(fragment.textContent).toBe("");
    expect(within(card).getByRole("button", { name: "Ver más" })).toBeInTheDocument();
  });

  it("test_fragment_text_renders_as_plain_text", () => {
    const raw = "**negrita** <b>x</b>";
    render(<SourceGroupList sources={[{ source_url: "a.pdf", chunk_index: 0, text: raw }]} />);
    const text = screen.getByTestId("source-fragment-text");

    expect(text.textContent).toBe(raw);
    expect(text.querySelector("strong, b")).toBeNull();
    expect(screen.getByTestId("source-group").querySelector("strong, b")).toBeNull();
  });
});
